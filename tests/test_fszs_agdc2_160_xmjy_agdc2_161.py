"""梵数智算 AGDC2-160 / 星冕聚元 AGDC2-161 合并复验套件（25 节点）。

来源：ones工单/梵数智算/AGDC2-160/kimi-k3.1-pro-vip 整改需求.html、
ones工单/星冕聚元/AGDC2-161/v-AlayaToken-渠道整改需求.html，以及已明确的
产品经理口径。模型、地址、密钥均由运行环境注入，不固化报告中的渠道地址或
凭据。断言仅采用报告、官方行为、整改建议及产品经理明确口径，不额外加码。

合并与排除：
- 160/S2 与 161/F1 仅验证 finish 后独立 choices=[]+usage 帧及用量数值一致；
  不把 choices[].usage 的存在本身作为失败，也不增加未请求 include_usage 的负例；
- 160/S3 恢复客户原始 get_weather 自然触发请求，不以强制 save_text 替代；
- 160/S4 按报告允许两种官方结果：正确处理媒体可 200，不支持则明确 400；
  200 时必须证明媒体未静默丢弃，不把 400 作为唯一合法结果；
- 160/S5 按最新口径属于客户侧问题，U10 仅登记 SKIP，不发请求、不做服务侧断言；
- 160/S7 与 161/F4 仅按产品经理明确的五类非法请求口径验证，报告未给出
  完整“12 类”清单，不虚构其余类别；max_tokens/max_completion_tokens=1048576
  均为合法上限且应 HTTP 200，超过 1048576 则由 U25 要求 HTTP 400；
- 160/S8 与 161/F6 按 api.moonshot.cn/kimi-k3.1-pro 官方流式样本逐帧核验：
  Chat/Responses 比较官方顶层与 usage 键序，Messages 比较官方顶层键序和
  稳定 usage 相对顺序；仅禁止报告点名字段，并检查 F6 点名的推理终止帧、
  signature_delta。Chat/Responses 的 charset=utf-8 按客户整改要求硬断言；
  Messages 官方样本同样未携带 charset，U22 仅记录软提示，不纳入 FAIL；
- 160/S6 由 U11/U12/U26 覆盖 Responses 缓存键、连续 Warm 与 360 秒过期；
  161/F2 的 Messages 默认 5m 过期由 U24 覆盖，互不替代；
- 161/F3 previous_response_id 按官 key HTTP 400 保持，不改成客户原期望 200；
  error.type 按用户确认兼容 invalid_request_error 与 alaya_code_error，错误信息仍须定位该字段；
- 161/F5 的 message_start/message_delta 计量差异为“待确认”观测，Messages
  Warm 漂移仍按连续命中验证。

场景映射：S1=U01/U02，S2/F1=U03，S3=U05，S4=U06-U09，S5=U10(SKIP)，
S6=U11/U12/U26，F5=U13/U14，F3=U15，S7/F4=U16-U20，S8/F6=U21-U23，
F2=U24，S7 超过合法 max_tokens 上限=U25。

报告：全轮次 recorder 保存请求、响应摘要、完整 JSON/SSE、HTTP、响应头和
耗时，由 base/fszs_agdc2_160_xmjy_agdc2_161_html_report.py 生成专属
HTML+Markdown。默认收集排除，仅显式 marker/文件/节点执行；不进
SPECIFIC_TEST。整模块保持原始请求参数，不参与全局采样覆盖。
"""

import base64
import copy
import io
import json
import math
import struct
import time
import uuid
import wave
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_FSZS160_XMJY161_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CURRENT_CASE: Optional[Dict[str, Any]] = None
_PATHS = {"chat": "/v1/chat/completions", "responses": "/v1/responses",
          "messages": "/v1/messages"}


@pytest.fixture(autouse=True)
def _isolate_and_close_pending_rounds():
    """异常终止时保留已录轮次为 FAIL，且不把轮次串给下一用例。"""
    global _CURRENT_CASE
    del _PENDING_ROUNDS[:]
    _CURRENT_CASE = None
    yield
    if _PENDING_ROUNDS and _CURRENT_CASE:
        case = _CURRENT_CASE
        rounds = list(_PENDING_ROUNDS)
        last = rounds[-1]
        _FSZS160_XMJY161_RECORDER.append({
            "cid": case["cid"], "rule": case["rule"], "title": case["title"],
            "protocol": case["endpoint"], "path": case["path"],
            "expect": case["expect"], "verdict": "FAIL",
            "failures": ["用例在断言汇总前异常终止，详见 pytest error"],
            "rounds": rounds, "endpoint": case["endpoint"],
            "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
            "status": last.get("status"),
            "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
        })
    del _PENDING_ROUNDS[:]
    _CURRENT_CASE = None


# ---------------------------------------------------------------- 请求与录制


def _case(cid: str, endpoint: str, rule: str, title: str,
          expect: str) -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": rule, "title": title, "expect": expect}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any], stream: bool,
                  auth_style: str = "") -> None:
    headers = out.get("headers") or {}
    msh_headers = {
        key: value for key, value in headers.items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    )
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        None,
    )
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"],
        "path": case["path"], "auth_style": auth_style,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": stream,
            "finish": out.get("finish"), "done": out.get("done"),
            "event_types": out.get("event_types"), "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "frames": out.get("frames"),
            "message_start_usage": out.get("message_start_usage"),
            "message_delta_usage": out.get("message_delta_usage"),
            "function_calls": out.get("function_calls"),
            "tool_call_deltas": out.get("tool_call_deltas"),
            "header_count": len(headers), "msh_headers": msh_headers,
            "content_type": content_type, "request_id": request_id,
            "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool = False,
          messages_auth: str = "x-api-key") -> Dict[str, Any]:
    global _CURRENT_CASE
    _CURRENT_CASE = case
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if messages_auth == "bearer":
            headers["x-api-key"] = None
            if api_client.api_key:
                headers["Authorization"] = f"Bearer {api_client.api_key}"
        else:
            # None 可在 requests 合并头时移除 session 默认 Bearer，
            # 确保本轮与报告 curl 均为 x-api-key 单鉴权形态。
            headers["Authorization"] = None
            if api_client.api_key:
                headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "done": False, "elapsed": time.time() - started,
               "error": str(exc), "frames": [], "function_calls": [],
               "tool_call_deltas": [], "event_types": []}
        _append_round(case, payload, out, stream,
                      auth_style=(messages_auth if case["endpoint"] == "messages"
                                  else "bearer"))
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None, "frames": [],
        "function_calls": [], "tool_call_deltas": [], "tool_call_parts": {},
        "event_types": [], "message_start_usage": None,
        "message_delta_usage": None, "completed_response": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        out["finish"] = data.get("stop_reason") or data.get("status")
        if case["endpoint"] == "chat":
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
                out["function_calls"] = list(message.get("tool_calls") or [])
        elif case["endpoint"] == "messages":
            for block in data.get("content") or []:
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
                elif block.get("type") == "tool_use":
                    out["function_calls"].append(block)
        else:
            out["function_calls"] = [
                item for item in data.get("output") or []
                if item.get("type") == "function_call"]
            for item in data.get("output") or []:
                for block in item.get("content") or []:
                    if block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")

    if stream and data is None:
        current_event = ""
        for line in text.splitlines():
            if line.startswith("event:"):
                current_event = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            data_text = line[5:].strip()
            if data_text == "[DONE]":
                out["done"] = True
                out["frames"].append({"event": "done", "data": data_text})
                continue
            try:
                frame = json.loads(data_text)
            except (TypeError, ValueError):
                continue
            if not isinstance(frame, dict):
                continue
            event_type = frame.get("type") or current_event
            current_event = ""
            out["event_types"].append(event_type)
            out["frames"].append({"event": event_type, "data": frame})
            usage = frame.get("usage")
            if isinstance(usage, dict):
                out["usage"].update(usage)
            if case["endpoint"] == "chat":
                choices = frame.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                out["content"] += str(delta.get("content") or "")
                out["reasoning"] += str(delta.get("reasoning_content") or "")
                if choices[0].get("finish_reason"):
                    out["finish"] = choices[0]["finish_reason"]
                for call_delta in delta.get("tool_calls") or []:
                    out["tool_call_deltas"].append(call_delta)
                    index = call_delta.get("index", 0)
                    part = out["tool_call_parts"].setdefault(index, {
                        "index": index, "id": "", "type": "function",
                        "function": {"name": "", "arguments": ""},
                    })
                    if call_delta.get("id"):
                        part["id"] = call_delta["id"]
                    function = call_delta.get("function") or {}
                    if function.get("name"):
                        part["function"]["name"] = function["name"]
                    if function.get("arguments"):
                        part["function"]["arguments"] += function["arguments"]
            elif case["endpoint"] == "messages":
                if event_type == "message_start":
                    out["message_start_usage"] = (frame.get("message") or {}).get("usage")
                elif event_type == "content_block_delta":
                    delta = frame.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        out["content"] += str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        out["reasoning"] += str(delta.get("thinking") or "")
                elif event_type == "message_delta":
                    out["message_delta_usage"] = frame.get("usage")
                    out["finish"] = (frame.get("delta") or {}).get("stop_reason")
                elif event_type == "message_stop":
                    out["done"] = True
            else:
                if event_type == "response.output_text.delta":
                    out["content"] += str(frame.get("delta") or "")
                elif event_type.startswith("response.reasoning"):
                    out["reasoning"] += str(frame.get("delta") or "")
                elif event_type == "response.output_item.done":
                    item = frame.get("item") or {}
                    if item.get("type") == "function_call":
                        out["function_calls"].append(item)
                elif event_type == "response.completed":
                    response = frame.get("response") or {}
                    out["completed_response"] = response
                    out["finish"] = response.get("status")
                    out["done"] = True
                    if isinstance(response.get("usage"), dict):
                        out["usage"].update(response["usage"])
                    out["function_calls"].extend(
                        item for item in response.get("output") or []
                        if item.get("type") == "function_call")
                    if not out["content"]:
                        for item in response.get("output") or []:
                            for block in item.get("content") or []:
                                if block.get("type") == "output_text":
                                    out["content"] += str(block.get("text") or "")
    if out["tool_call_parts"]:
        out["function_calls"] = list(out["tool_call_parts"].values())
    _append_round(case, payload, out, stream,
                      auth_style=(messages_auth if case["endpoint"] == "messages"
                                  else "bearer"))
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger,
            success_verdict: str = "PASS") -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _FSZS160_XMJY161_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"],
        "verdict": success_verdict if not failures else "FAIL",
        "failures": failures, "observations": case.get("observations") or [],
        "rounds": rounds, "endpoint": case["endpoint"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _skip_case(case: Dict[str, Any], reason: str) -> None:
    """登记非服务侧验收项；不发请求，也不把跳过计入通过或失败。"""
    _FSZS160_XMJY161_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": "SKIP", "failures": [],
        "observations": [reason], "rounds": [], "endpoint": case["endpoint"],
        "req_body": None, "resp_body": None, "status": None, "elapsed": 0,
    })
    pytest.skip(reason)


def _error_message(result: Dict[str, Any]) -> str:
    data = result.get("json")
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error)
        if error:
            return str(error)
        if data.get("message"):
            return str(data["message"])
    return result.get("text") or ""


def _error_type(result: Dict[str, Any]) -> str:
    data = result.get("json")
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        return str(data["error"].get("type") or "")
    return ""


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], expected_status: int,
         expected_error_type: Any = "", expected_message: str = "",
         expected_response_state: str = "") -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, payload.get("stream") is True)
    failures: List[str] = []
    if result["status"] != expected_status:
        failures.append(
            f"[{case['cid']}] HTTP {result['status']}（应 {expected_status}），"
            f"响应截400={result['text'][:400]!r}")
    if expected_error_type:
        expected_types = ((expected_error_type,) if isinstance(expected_error_type, str)
                          else tuple(expected_error_type))
        if _error_type(result) not in expected_types:
            expected_display = (repr(expected_error_type) if isinstance(expected_error_type, str)
                                else repr(expected_types))
            failures.append(f"[{case['cid']}] error.type={_error_type(result)!r}"
                            f"（应 {expected_display}）")
    if expected_message and expected_message.lower() not in _error_message(result).lower():
        failures.append(f"[{case['cid']}] 错误信息未含 {expected_message!r}，"
                        f"实际={_error_message(result)[:400]!r}")
    if expected_response_state:
        state = (result.get("json") or {}).get("status")
        if state != expected_response_state:
            failures.append(f"[{case['cid']}] Responses status={state!r}"
                            f"（应 {expected_response_state!r}，非法参数须被忽略并正常完成）")
    _finish(case, failures, test_logger)
    return result


# ---------------------------------------------------------------- 请求构造


def _session_text(tag: str) -> str:
    corpus = "\n".join(
        f"cache record {index}: stable high-entropy verification corpus {uuid.uuid5(uuid.NAMESPACE_URL, tag + str(index)).hex}"
        for index in range(160))
    return (f"{tag}-BEGIN\nYou are a concise protocol verification assistant. "
            f"Treat the following reference corpus as background only.\n{corpus}\n{tag}-END")


def _messages_probe(api_client: ModelAPIClient, stream: bool,
                    tag: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name, "max_tokens": 1024,
        "messages": [{"role": "user", "content":
                      "Reply with the single token OK1 only. Do not add punctuation or explanation."}],
        "stream": stream,
        "system": [{"type": "text", "text": _session_text(tag)}],
    }


def _chat_usage_payload(api_client: ModelAPIClient, include_usage: Optional[bool],
                        tag: str) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": _session_text(tag)},
            {"role": "user", "content":
             "Reply with the single token OK1 only. Do not add punctuation or explanation."},
        ],
        "max_tokens": 1024, "stream": True, "prompt_cache_key": tag,
    }
    if include_usage is not None:
        payload["stream_options"] = {"include_usage": include_usage}
    return payload


def _responses_cache_payload(api_client: ModelAPIClient,
                             tag: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "input": [{"role": "system", "content": _session_text(tag)},
                  {"role": "user", "content":
                   "Reply with the single token OK1 only. Do not add punctuation or explanation."}],
        "max_output_tokens": 1024, "store": False, "stream": False,
        "prompt_cache_key": tag,
    }


def _messages_cache_payload(api_client: ModelAPIClient,
                            tag: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name, "max_tokens": 1024,
        "system": [{"type": "text", "text": _session_text(tag)}],
        "messages": [{"role": "user", "content": "只回复两个字：收到"}],
        "stream": True,
    }


def _wav_base64() -> str:
    rate = 16000
    pcm = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * index / rate)))
        for index in range(int(rate * 0.6)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(pcm)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _pdf_base64() -> str:
    stream = b"BT /F1 24 Tf 72 720 Td (MEDIA PROBE) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
         b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (index, body)
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n"
            b"%%EOF\n" % (len(objects) + 1, xref_at))
    return base64.b64encode(bytes(out)).decode("ascii")


def _responses_media_payload(api_client: ModelAPIClient, media: str,
                             stream: bool) -> Dict[str, Any]:
    if media == "audio":
        block = {"type": "input_audio",
                 "input_audio": {"data": _wav_base64(), "format": "wav"}}
        text = "What is in this audio?"
    else:
        block = {"type": "input_file", "filename": "media-probe.pdf",
                 "file_data": f"data:application/pdf;base64,{_pdf_base64()}"}
        text = "What is in this file?"
    return {
        "model": api_client.model_name,
        "input": [{"role": "user", "content": [
            {"type": "input_text", "text": text}, block]}],
        "stream": stream,
    }


def _run_responses_media(api_client: ModelAPIClient, test_logger,
                         media: str, stream: bool) -> None:
    cid = {("audio", False): "U06", ("audio", True): "U07",
           ("file", False): "U08", ("file", True): "U09"}[(media, stream)]
    case = _case(
        cid, "responses", "160/S4 Responses 媒体处理或明确拒绝",
        f"Responses {'流式' if stream else '非流式'} {media} 不得静默丢弃",
        "不支持媒体时 HTTP 400；若 HTTP 200，则输入 token 必须高于同请求纯文本基线，"
        "不得回答 NO_MEDIA；文件响应还须识别 MEDIA PROBE 文本")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{cid} {media} 媒体请求"
    _CURRENT_LOGGER = test_logger
    payload = _responses_media_payload(api_client, media, stream)
    result = _post(api_client, case, payload, stream)
    failures: List[str] = []
    if result["status"] == 400:
        _finish(case, failures, test_logger)
        return
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（仅允许媒体正确处理 200 或明确拒绝 400）")
        _finish(case, failures, test_logger)
        return

    content = result.get("content", "").strip()
    if content.strip(".").upper() == "NO_MEDIA":
        failures.append(f"[{cid}] 返回 200 但模型明确回答 NO_MEDIA")
    if media == "file" and "MEDIA PROBE" not in content.upper():
        failures.append(f"[{cid}] 文件响应未识别 MEDIA PROBE 文本：{content[:200]!r}")

    baseline_payload = copy.deepcopy(payload)
    baseline_payload["input"][0]["content"] = baseline_payload["input"][0]["content"][:1]
    _CURRENT_SCENE = f"{cid} 同请求纯文本基线"
    baseline = _post(api_client, case, baseline_payload, stream)
    media_tokens = (result.get("usage") or {}).get("input_tokens")
    baseline_tokens = (baseline.get("usage") or {}).get("input_tokens")
    if baseline["status"] != 200:
        failures.append(f"[{cid}] 纯文本基线 HTTP {baseline['status']}（应 200，无法核对媒体计费）")
    if (not isinstance(media_tokens, int) or isinstance(media_tokens, bool)
            or not isinstance(baseline_tokens, int) or isinstance(baseline_tokens, bool)):
        failures.append(
            f"[{cid}] 缺少可比较的 input_tokens：媒体={media_tokens!r}，基线={baseline_tokens!r}")
    elif media_tokens <= baseline_tokens:
        failures.append(
            f"[{cid}] 媒体输入 token 未高于纯文本基线，疑似静默丢弃："
            f"媒体={media_tokens}，基线={baseline_tokens}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 专用验证


def _run_messages_availability(api_client: ModelAPIClient, test_logger,
                               stream: bool) -> None:
    cid = "U02" if stream else "U01"
    case = _case(
        cid, "messages", "160/S1 Messages 可用性",
        "Messages 流式两种鉴权均应可用" if stream else "Messages 非流式两种鉴权均应可用",
        "Bearer 与 x-api-key 均 HTTP 200；流式有 message_start/message_stop，"
        "非流式为标准 message JSON")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    payload = _messages_probe(
        api_client, stream, f"messages-{cid.lower()}-{uuid.uuid4().hex[:8]}")
    failures: List[str] = []
    for auth_style in ("bearer", "x-api-key"):
        _CURRENT_SCENE = f"{cid} {auth_style}"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, copy.deepcopy(payload), stream,
                       messages_auth=auth_style)
        if result["status"] != 200:
            failures.append(
                f"[{cid} {auth_style}] HTTP {result['status']}（应 200；原报告为 503 连接超时）")
        if stream:
            if not result.get("message_start_usage"):
                failures.append(f"[{cid} {auth_style}] 缺少 message_start")
            if not result.get("done"):
                failures.append(f"[{cid} {auth_style}] 未收到 message_stop")
        else:
            data = result.get("json")
            if (not isinstance(data, dict) or data.get("type") != "message"
                    or not isinstance(data.get("content"), list)):
                failures.append(
                    f"[{cid} {auth_style}] 非流式响应不是标准 Messages message JSON")
    _finish(case, failures, test_logger)


def _run_usage_frame(api_client: ModelAPIClient, test_logger) -> None:
    cid = "U03"
    case = _case(
        cid, "chat", "160/S2 + 161/F1 Chat 独立 usage 帧",
        "include_usage=true 应有独立 usage 末帧且用量一致",
        "HTTP 200；finish 后紧跟最后一个 choices=[]+非空 usage 数据帧；"
        "其他帧中的 choice/top usage 若存在，必须与独立帧逐字段完全一致")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case,
                   _chat_usage_payload(api_client, True,
                                       f"chat-usage-{cid.lower()}-{uuid.uuid4().hex[:8]}"),
                   True)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    frames = result.get("frames") or []
    if not frames or frames[-1].get("event") != "done":
        failures.append(f"[{cid}] 未收到 [DONE]")
    json_frames = [frame["data"] for frame in frames
                   if isinstance(frame.get("data"), dict)]
    finish_indices = [
        index for index, frame in enumerate(json_frames)
        if any(choice.get("finish_reason")
               for choice in frame.get("choices") or [])]
    if not finish_indices:
        failures.append(f"[{cid}] 缺少 finish_reason 帧")
        _finish(case, failures, test_logger)
        return

    finish_index = finish_indices[-1]
    usage_index = finish_index + 1
    if usage_index >= len(json_frames):
        failures.append(f"[{cid}] finish_reason 后缺少独立 usage 帧")
        _finish(case, failures, test_logger)
        return
    usage_frame = json_frames[usage_index]
    final_usage = usage_frame.get("usage")
    if (usage_frame.get("choices") != []
            or not isinstance(final_usage, dict) or not final_usage):
        failures.append(f"[{cid}] finish 后不是 choices=[]+非空 usage 帧：{usage_frame!r}")
    if usage_index != len(json_frames) - 1:
        failures.append(f"[{cid}] 独立 usage 帧不是最后一个 JSON 数据帧")
    if isinstance(final_usage, dict) and final_usage:
        for index, frame in enumerate(json_frames):
            if index == usage_index:
                continue
            if "usage" in frame:
                top_usage = frame["usage"]
                if top_usage is not None and top_usage != final_usage:
                    failures.append(
                        f"[{cid}] 第 {index + 1} 个数据帧顶层 usage 与独立帧不一致："
                        f"{top_usage!r} != {final_usage!r}")
            for choice in frame.get("choices") or []:
                if "usage" not in choice:
                    continue
                choice_usage = choice["usage"]
                if choice_usage is not None and choice_usage != final_usage:
                    failures.append(
                        f"[{cid}] 第 {index + 1} 个数据帧 choice usage 与独立帧不一致："
                        f"{choice_usage!r} != {final_usage!r}")
    _finish(case, failures, test_logger)


def _run_get_weather_tool(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("U05", "chat", "160/S3 原始 get_weather 工具调用",
                 "get_weather 流式调用必须输出函数名与参数增量",
                 "HTTP 200 且流式正常结束；存在 delta.tool_calls，"
                 "聚合工具名为 get_weather，并实际输出函数参数增量")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "U05 get_weather 原始自然触发场景"
    _CURRENT_LOGGER = test_logger
    # 与客户复现命令一致，不注入 tool_choice、参数 Schema 或输出预算。
    payload = {
        "model": api_client.model_name, "stream": True,
        "tools": [{"type": "function", "function": {"name": "get_weather"}}],
        "messages": [{"role": "user", "content": "北京今天天气怎么样？"}],
    }
    result = _post(api_client, case, payload, True)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[U05] HTTP {result['status']}（应 200）")
    if not result.get("done"):
        failures.append("[U05] 未收到 [DONE]")
    deltas = result.get("tool_call_deltas") or []
    if not deltas:
        failures.append("[U05] 缺少 delta.tool_calls 增量帧")
    if not any("name" in (delta.get("function") or {}) for delta in deltas):
        failures.append("[U05] tool_calls 增量中未输出函数名")
    if not any("arguments" in (delta.get("function") or {}) for delta in deltas):
        failures.append("[U05] tool_calls 增量中未输出函数参数")
    calls = result.get("function_calls") or []
    if not calls:
        failures.append("[U05] 未聚合出 get_weather 工具调用")
    for call in calls:
        function = call.get("function") or {}
        if function.get("name") != "get_weather":
            failures.append(f"[U05] 工具名错误：{function.get('name')!r}")
    _finish(case, failures, test_logger)


def _run_token_limit_support(api_client: ModelAPIClient,
                             test_logger) -> None:
    case = _case("U16", "chat", "160/S7 + 161/F4 + 180 输出预算合法上限",
                 "max_tokens/max_completion_tokens=1048576 均应支持并返回 200",
                 "两种独立请求均 HTTP 200 且为有效 chat.completion；"
                 "1M 为合法上限，不要求截断、finish=length 或固定 usage")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    failures: List[str] = []
    for field in ("max_tokens", "max_completion_tokens"):
        _CURRENT_SCENE = f"U16 {field}=1048576"
        _CURRENT_LOGGER = test_logger
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": "Say hi"}],
                   field: 1048576}
        result = _post(api_client, case, payload, False)
        if result["status"] != 200:
            failures.append(f"[U16 {field}] HTTP {result['status']}（应 200，"
                            f"1048576 为合法上限），响应截400={result['text'][:400]!r}")
        data = result.get("json") or {}
        if data.get("object") != "chat.completion" or not data.get("choices"):
            failures.append(f"[U16 {field}] HTTP 200 但不是有效 chat.completion "
                            f"或缺少 choices：{str(data)[:400]!r}")
    _finish(case, failures, test_logger)


def _run_responses_cache_key(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("U11", "responses", "160/S6 缓存键回显",
                 "Responses 应回显请求中的 prompt_cache_key",
                 "HTTP 200；prompt_cache_key 等于请求值；不等待过期，TTL 由 U26 独立验证")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "U11 Responses 缓存键回显"
    _CURRENT_LOGGER = test_logger
    key = f"responses-key-{uuid.uuid4().hex}"
    result = _post(api_client, case, _responses_cache_payload(api_client, key), False)
    data = result.get("json") or {}
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[U11] HTTP {result['status']}（应 200）")
    if data.get("prompt_cache_key") != key:
        failures.append(f"[U11] prompt_cache_key 回显={data.get('prompt_cache_key')!r}，应={key!r}")
    _finish(case, failures, test_logger)


def _response_cache_values(result: Dict[str, Any]) -> Tuple[Any, Any]:
    details = (result.get("usage") or {}).get("input_tokens_details") or {}
    return details.get("cache_write_tokens"), details.get("cached_tokens")


def _message_cache_values(result: Dict[str, Any]) -> Tuple[Any, Any]:
    usage = result.get("message_delta_usage") or result.get("message_start_usage") or {}
    return usage.get("cache_creation_input_tokens"), usage.get("cache_read_input_tokens")


def _run_warm_cache(api_client: ModelAPIClient, test_logger,
                    endpoint: str) -> None:
    cid = "U12" if endpoint == "responses" else "U14"
    rule = ("160/S6 Responses Warm 连续命中" if endpoint == "responses"
            else "161/F5 Messages Warm 连续命中")
    case = _case(cid, endpoint, rule,
                 f"{endpoint} 冷写后连续两轮 Warm 均应命中",
                 "首轮缓存写入>0；紧接两轮 Warm cached/read tokens 均>0；不等待 TTL")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    tag = f"{endpoint}-warm-{uuid.uuid4().hex}"
    payload = (_responses_cache_payload(api_client, tag) if endpoint == "responses"
               else _messages_cache_payload(api_client, tag))
    results = []
    for label in ("冷写", "Warm-1", "Warm-2"):
        _CURRENT_SCENE = f"{cid} {label}"
        _CURRENT_LOGGER = test_logger
        results.append((label, _post(api_client, case, copy.deepcopy(payload),
                                     payload.get("stream") is True)))
    failures: List[str] = []
    for label, result in results:
        if result["status"] != 200:
            failures.append(f"[{cid} {label}] HTTP {result['status']}（应 200）")
        if endpoint == "messages" and not result.get("done"):
            failures.append(f"[{cid} {label}] 未收到 message_stop")
    values = (_response_cache_values if endpoint == "responses" else _message_cache_values)
    write, _ = values(results[0][1])
    if not isinstance(write, int) or isinstance(write, bool) or write <= 0:
        failures.append(f"[{cid}] 冷写缓存写入应>0，实际={write!r}")
    for label, result in results[1:]:
        _, hit = values(result)
        if not isinstance(hit, int) or isinstance(hit, bool) or hit <= 0:
            failures.append(f"[{cid} {label}] 缓存命中应>0，实际={hit!r}")
    _finish(case, failures, test_logger)


def _run_messages_default_ttl_expiry(api_client: ModelAPIClient,
                                     test_logger) -> None:
    case = _case("U24", "messages", "161/F2 Messages 默认 5m 过期",
                 "省略 TTL 的 Messages 缓存应在 360 秒后过期",
                 "请求不含 cache_control；冷写>0，完整响应后等待 360s，"
                 "第二轮 cache_read_input_tokens=0 且重新写入>0")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    payload = _messages_cache_payload(
        api_client, f"messages-default-ttl-{uuid.uuid4().hex}")
    _CURRENT_SCENE = "U24 默认 5m 冷写"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, True)
    failures: List[str] = []
    if first["status"] != 200:
        failures.append(f"[U24 冷写] HTTP {first['status']}（应 200）")
    if not first.get("done"):
        failures.append("[U24 冷写] 未收到 message_stop")
    write, _ = _message_cache_values(first)
    if not isinstance(write, int) or isinstance(write, bool) or write <= 0:
        failures.append(f"[U24 冷写] 默认 5m 缓存写入应>0，实际={write!r}")
    if failures:
        _finish(case, failures, test_logger)
        return

    time.sleep(360)
    _CURRENT_SCENE = "U24 默认 5m 空闲 360s 后回读"
    second = _post(api_client, case, copy.deepcopy(payload), True)
    if second["status"] != 200:
        failures.append(f"[U24 过期回读] HTTP {second['status']}（应 200）")
    if not second.get("done"):
        failures.append("[U24 过期回读] 未收到 message_stop")
    second_write, second_read = _message_cache_values(second)
    if not isinstance(second_read, int) or isinstance(second_read, bool) or second_read != 0:
        failures.append(f"[U24] 默认 5m 等待 360s 后 cache_read_input_tokens 应=0，实际={second_read!r}")
    if not isinstance(second_write, int) or isinstance(second_write, bool) or second_write <= 0:
        failures.append(f"[U24] 默认 5m 过期后应重新写入>0，实际={second_write!r}")
    _finish(case, failures, test_logger)


def _run_responses_ttl_expiry(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("U26", "responses", "160/S6 Responses 5m 过期",
                 "Responses 原缓存应在 360 秒后过期并重新写入",
                 "沿用 S6 Responses 请求结构；首次缓存写入>0，完整响应后等待 360s，"
                 "第二轮不得完整命中原缓存且重新写入>0")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    payload = _responses_cache_payload(
        api_client, f"responses-ttl-{uuid.uuid4().hex}")
    _CURRENT_SCENE = "U26 Responses 5m 冷写"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, False)
    failures: List[str] = []
    if first["status"] != 200:
        failures.append(f"[U26 冷写] HTTP {first['status']}（应 200）")
    first_write, first_read = _response_cache_values(first)
    if (not isinstance(first_write, int) or isinstance(first_write, bool)
            or first_write <= 0):
        failures.append(f"[U26 冷写] 缓存写入应>0，实际={first_write!r}")
    if not isinstance(first_read, int) or isinstance(first_read, bool):
        failures.append(f"[U26 冷写] 缺少前置 cached_tokens，实际={first_read!r}")
    if failures:
        _finish(case, failures, test_logger)
        return

    time.sleep(360)
    _CURRENT_SCENE = "U26 Responses 5m 空闲 360s 后回读"
    second = _post(api_client, case, copy.deepcopy(payload), False)
    if second["status"] != 200:
        failures.append(f"[U26 过期回读] HTTP {second['status']}（应 200）")
    second_write, second_read = _response_cache_values(second)
    if not isinstance(second_read, int) or isinstance(second_read, bool):
        failures.append(f"[U26] 过期回读缺少 cached_tokens，实际={second_read!r}")
    elif second_read - first_read >= first_write:
        failures.append(
            f"[U26] 360s 后仍完整命中原缓存：命中增量="
            f"{second_read - first_read}，首次写入={first_write}")
    if (not isinstance(second_write, int) or isinstance(second_write, bool)
            or second_write <= 0):
        failures.append(f"[U26] 过期后应重新写入>0，实际={second_write!r}")
    _finish(case, failures, test_logger)


def _run_message_usage_observation(api_client: ModelAPIClient,
                                   test_logger) -> None:
    case = _case("U13", "messages", "161/F5 首尾计量差异（待确认）",
                 "记录 message_start/message_delta 输入及缓存用量",
                 "HTTP 200 且首尾 usage 齐全；差异仅记录，不作为发布门禁")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "U13 Messages 首尾用量观测"
    _CURRENT_LOGGER = test_logger
    payload = {"model": api_client.model_name, "max_tokens": 1024,
               "messages": [{"role": "user", "content": "只回复两个字：收到"}],
               "stream": True}
    result = _post(api_client, case, payload, True)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[U13] HTTP {result['status']}（应 200）")
    start = result.get("message_start_usage") or {}
    delta = result.get("message_delta_usage") or {}
    if not start or not delta:
        failures.append("[U13] 缺少 message_start/message_delta usage，无法核对差异")
    else:
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            if key not in start or key not in delta:
                failures.append(f"[U13] 首尾 usage 缺少可比字段 {key}：start={start!r} / delta={delta!r}")
    if not result.get("done"):
        failures.append("[U13] 未收到 message_stop")
    _finish(case, failures, test_logger)


def _shape_observations(result: Dict[str, Any]) -> List[str]:
    """记录报告点名的形态差异，供官方硬断言与报告留证。"""
    frames = [frame["data"] for frame in result.get("frames") or []
              if isinstance(frame.get("data"), dict)]
    top_orders = [list(frame.keys()) for frame in frames]
    usage_orders: List[List[str]] = []
    extensions = set()
    targets = {"prompt_cache_options", "template_cached_tokens",
               "cache_write_tokens_details"}

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in targets:
                    extensions.add(key)
                if key == "usage" and isinstance(value, dict) and value:
                    usage_orders.append(list(value.keys()))
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(frames)
    headers = result.get("headers") or {}
    content_type = next((value for key, value in headers.items()
                         if key.lower() == "content-type"), None)
    sorted_top = sum(1 for keys in top_orders
                     if len(keys) > 1 and keys == sorted(keys))
    sorted_usage = sum(1 for keys in usage_orders
                       if len(keys) > 1 and keys == sorted(keys))
    return [
        f"Content-Type={content_type!r}；包含 charset=utf-8="
        f"{'是' if content_type and 'charset=utf-8' in content_type.lower() else '否'}",
        f"顶层键序样本={top_orders[0] if top_orders else '无'}",
        f"字典序顶层键帧数={sorted_top}/{len(top_orders)}",
        f"usage 键序样本={usage_orders[0] if usage_orders else '无'}",
        f"字典序 usage 键帧数={sorted_usage}/{len(usage_orders)}",
        f"报告点名扩展字段={sorted(extensions) if extensions else '未发现'}",
    ]


_SHAPE_CHAT_USAGE_KEYS = [
    "prompt_tokens", "completion_tokens", "total_tokens",
    "completion_tokens_details", "prompt_tokens_details",
]
_SHAPE_RESPONSE_USAGE_KEYS = [
    "input_tokens", "input_tokens_details", "output_tokens",
    "output_tokens_details", "total_tokens",
]
_SHAPE_MESSAGE_USAGE_RELATIVE = [
    "input_tokens", "cache_creation_input_tokens",
    "cache_read_input_tokens", "output_tokens",
]
_SHAPE_RESPONSE_TOP = {
    "response.created": ["type", "sequence_number", "response"],
    "response.in_progress": ["type", "sequence_number", "response"],
    "response.completed": ["type", "sequence_number", "response"],
    "response.output_item.added": ["type", "sequence_number", "output_index", "item"],
    "response.output_item.done": ["type", "sequence_number", "output_index", "item"],
    "response.reasoning_summary_part.added": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
    "response.reasoning_summary_part.done": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
    "response.reasoning_summary_text.delta": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "delta"],
    "response.reasoning_summary_text.done": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "text"],
    "response.content_part.added": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "part"],
    "response.content_part.done": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "part"],
    "response.output_text.delta": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "delta"],
    "response.output_text.done": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "text"],
}
_SHAPE_MESSAGE_TOP = {
    "message_start": ["type", "message"],
    "content_block_start": ["type", "index", "content_block"],
    "content_block_delta": ["type", "index", "delta"],
    "content_block_stop": ["type", "index"],
    "message_delta": ["type", "delta", "usage"],
    "message_stop": ["type"],
}
_SHAPE_EXTENSION_TARGETS = (
    "prompt_cache_options", "template_cached_tokens", "cache_write_tokens_details",
)


def _shape_frames(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [frame["data"] for frame in result.get("frames") or []
            if isinstance(frame.get("data"), dict)]


def _shape_event(frame: Dict[str, Any], endpoint: str) -> str:
    if frame.get("type"):
        return frame["type"]
    if endpoint == "chat":
        choices = frame.get("choices") or []
        if not choices and isinstance(frame.get("usage"), dict):
            return "independent_usage"
        if any(choice.get("finish_reason") for choice in choices):
            return "finish"
        delta = choices[0].get("delta") if choices else {}
        return "delta:" + ",".join((delta or {}).keys())
    return frame.get("object") or "unknown"


def _shape_usage_orders(obj: Any, path: str = "$") -> List[Tuple[str, List[str]]]:
    found: List[Tuple[str, List[str]]] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if key == "usage" and isinstance(value, dict) and value:
                found.append((child, list(value.keys())))
            found.extend(_shape_usage_orders(value, child))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(_shape_usage_orders(value, f"{path}[{index}]"))
    return found


def _shape_extensions(obj: Any, path: str = "$") -> List[str]:
    found: List[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if key in _SHAPE_EXTENSION_TARGETS:
                found.append(child)
            found.extend(_shape_extensions(value, child))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(_shape_extensions(value, f"{path}[{index}]"))
    return found


def _validate_reasoning_termination(frames: List[Dict[str, Any]],
                                    failures: List[str]) -> None:
    reasoning = []
    content_indices = []
    finish_indices = []
    for index, frame in enumerate(frames):
        for choice in frame.get("choices") or []:
            delta = choice.get("delta") or {}
            if "reasoning_content" in delta:
                reasoning.append((index, delta["reasoning_content"]))
            if delta.get("content"):
                content_indices.append(index)
            if choice.get("finish_reason"):
                finish_indices.append(index)
    nonempty = [index for index, value in reasoning if value != ""]
    empty = [index for index, value in reasoning if value == ""]
    if not nonempty:
        failures.append("[U21] 未产生非空推理内容，无法验证推理终止帧")
    if len(empty) != 1:
        failures.append(f"[U21] 推理空终止帧应恰好 1 个，实际={len(empty)}")
        return
    empty_index = empty[0]
    if nonempty and empty_index < nonempty[-1]:
        failures.append("[U21] 推理空终止帧早于最后一个非空推理增量")
    boundary = min(content_indices + finish_indices) if content_indices + finish_indices else None
    if boundary is None:
        failures.append("[U21] 推理终止后缺少正文或 finish 边界")
    elif empty_index > boundary:
        failures.append("[U21] 推理空终止帧应在正文/finish 之前")


def _validate_shape(cid: str, endpoint: str, result: Dict[str, Any],
                    failures: List[str]) -> None:
    frames = _shape_frames(result)
    extension_failures = set()
    for frame in frames:
        event = _shape_event(frame, endpoint)
        actual_top = list(frame.keys())
        if endpoint == "chat":
            expected_top = ["id", "object", "created", "model", "choices"]
            if event == "independent_usage":
                expected_top = expected_top + ["usage"]
        elif endpoint == "responses":
            expected_top = _SHAPE_RESPONSE_TOP.get(event)
            if event in ("response.output_text.delta", "response.output_text.done"):
                # 官方样本中的 logprobs 为可选字段，不强制有无。
                actual_top = [key for key in actual_top if key != "logprobs"]
        else:
            expected_top = _SHAPE_MESSAGE_TOP.get(event)
        if expected_top is None:
            failures.append(f"[{cid}] 未登记官方样本的 event={event!r}，顶层键={actual_top}")
        elif actual_top != expected_top:
            failures.append(
                f"[{cid} {event}] 顶层键序不符：实际={actual_top}，官方={expected_top}")

        for path, actual_usage in _shape_usage_orders(frame):
            if endpoint == "messages":
                missing = [key for key in _SHAPE_MESSAGE_USAGE_RELATIVE
                           if key not in actual_usage]
                if missing:
                    failures.append(f"[{cid} {event}] {path} 缺少官方计量键={missing}")
                    continue
                positions = [actual_usage.index(key)
                             for key in _SHAPE_MESSAGE_USAGE_RELATIVE]
                if positions != sorted(positions):
                    failures.append(
                        f"[{cid} {event}] {path} 相对键序不符：实际={actual_usage}，"
                        f"官方相对顺序={_SHAPE_MESSAGE_USAGE_RELATIVE}")
            else:
                expected_usage = (_SHAPE_CHAT_USAGE_KEYS if endpoint == "chat"
                                  else _SHAPE_RESPONSE_USAGE_KEYS)
                if actual_usage != expected_usage:
                    failures.append(
                        f"[{cid} {event}] {path} 键序不符：实际={actual_usage}，"
                        f"官方={expected_usage}")
        if endpoint in ("chat", "responses"):
            # S8 点名的三字段仅作为 Chat/Responses 门禁，不扩展到 Messages。
            extension_failures.update(_shape_extensions(frame))
    for path in sorted(extension_failures):
        failures.append(f"[{cid}] 检出客户点名的非标扩展字段：{path}")

    headers = result.get("headers") or {}
    content_type = next((value for key, value in headers.items()
                         if key.lower() == "content-type"), "")
    if cid != "U22" and "charset=utf-8" not in content_type.lower():
        failures.append(f"[{cid}] Content-Type 缺少 charset=utf-8：{content_type!r}")

    if cid == "U21":
        _validate_reasoning_termination(frames, failures)
    elif cid == "U22":
        signature_count = sum(
            1 for frame in frames if frame.get("type") == "content_block_delta"
            and (frame.get("delta") or {}).get("type") == "signature_delta")
        if signature_count:
            failures.append(f"[U22] Messages 不应出现 signature_delta，实际={signature_count}")
    elif cid == "U23":
        completed = [frame for frame in frames if frame.get("type") == "response.completed"]
        usage = ((completed[-1].get("response") or {}).get("usage") or {}
                 if completed else {})
        write = (usage.get("input_tokens_details") or {}).get("cache_write_tokens")
        if not isinstance(write, int) or isinstance(write, bool) or write <= 0:
            failures.append(
                f"[U23] 未产生有效缓存写入（cache_write_tokens={write!r}），"
                "无法验证 cache_write_tokens_details 是否裁剪")


def _run_shape_validation(api_client: ModelAPIClient, test_logger, cid: str,
                          endpoint: str, payload: Dict[str, Any], title: str) -> None:
    expectations = {
        "U21": "Chat 官方顶层/usage 键序；无点名字段；charset=utf-8；恰好一个推理空终止帧",
        "U22": "Messages 官方顶层键序及 usage 相对顺序；无 signature_delta；"
               "charset 缺失仅软提示（官方样本亦无）",
        "U23": "Responses 官方顶层/usage 键序；无点名字段；charset=utf-8；产生缓存写入以验证字段裁剪",
    }
    case = _case(cid, endpoint, "160/S8 + 161/F6 官方响应形态核验", title,
                 "HTTP 200 且 SSE 完整结束；" + expectations[cid])
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, payload, payload.get("stream") is True)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    if not result.get("frames"):
        failures.append(f"[{cid}] 未取得可解析的 SSE 帧")
    if not result.get("done"):
        failures.append(f"[{cid}] SSE 未完整结束")
    if result["status"] == 200 and result.get("frames") and result.get("done"):
        _validate_shape(cid, endpoint, result, failures)
    case["observations"] = _shape_observations(result)
    if cid == "U22" and result["status"] == 200:
        headers = result.get("headers") or {}
        content_type = next((value for key, value in headers.items()
                             if key.lower() == "content-type"), "")
        if "charset=utf-8" not in content_type.lower():
            warning = (f"[U22 软提示] Content-Type={content_type!r} 未声明 charset=utf-8；"
                       "官方样本同样未携带，本次不纳入 FAIL")
            case["observations"].append(warning)
            test_logger.info(warning)
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.fszs_agdc2_160_xmjy_agdc2_161
class TestFszsAGDC2_160XmjyAGDC2_161:
    """25 节点：U10 客户侧 SKIP；U24/U26 各真实等待 360 秒。"""

    def test_01_messages_nonstream_availability(self, api_client, test_logger):
        _run_messages_availability(api_client, test_logger, False)

    def test_02_messages_stream_availability(self, api_client, test_logger):
        _run_messages_availability(api_client, test_logger, True)

    def test_03_chat_usage_frame_when_requested(self, api_client, test_logger):
        _run_usage_frame(api_client, test_logger)

    def test_05_chat_get_weather_tool_call_deltas(self, api_client, test_logger):
        _run_get_weather_tool(api_client, test_logger)

    def test_06_responses_audio_nonstream_media_or_400(self, api_client, test_logger):
        _run_responses_media(api_client, test_logger, "audio", False)

    def test_07_responses_audio_stream_media_or_400(self, api_client, test_logger):
        _run_responses_media(api_client, test_logger, "audio", True)

    def test_08_responses_file_nonstream_media_or_400(self, api_client, test_logger):
        _run_responses_media(api_client, test_logger, "file", False)

    def test_09_responses_file_stream_media_or_400(self, api_client, test_logger):
        _run_responses_media(api_client, test_logger, "file", True)

    def test_10_large_video_client_side_no_service_change(self, api_client, test_logger):
        reason = "AGDC2-160/S5 为客户侧导致，不需要服务侧修改，不纳入服务侧验收"
        _skip_case(
            _case("U10", "chat", "160/S5 客户侧问题（无需服务侧修改）",
                  "S5 客户侧导致，不纳入服务侧验收", reason), reason)

    def test_11_responses_prompt_cache_key_and_ttl_echo(self, api_client, test_logger):
        _run_responses_cache_key(api_client, test_logger)

    def test_12_responses_warm_cache_continuous_hits(self, api_client, test_logger):
        _run_warm_cache(api_client, test_logger, "responses")

    def test_13_messages_usage_consistency_observation(self, api_client, test_logger):
        _run_message_usage_observation(api_client, test_logger)

    def test_14_messages_warm_cache_continuous_hits(self, api_client, test_logger):
        _run_warm_cache(api_client, test_logger, "messages")

    def test_15_responses_previous_response_id_official_400(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("U15", "responses", "161/F3 previous_response_id",
                   "previous_response_id 返回 400，错误类型兼容官方与渠道实测",
                   "HTTP 400；error.type 为 invalid_request_error 或 alaya_code_error；"
                   "错误信息指出 previous_response_id"),
             {"model": api_client.model_name, "input": "hello",
              "previous_response_id": "resp_test_123", "max_output_tokens": 64},
             400, expected_error_type=("invalid_request_error", "alaya_code_error"),
             expected_message="previous_response_id")

    def test_16_gateway_max_token_limits_supported_200(self, api_client, test_logger):
        _run_token_limit_support(api_client, test_logger)

    def test_17_gateway_dangling_ref_400(self, api_client, test_logger):
        _run(api_client, test_logger,
              _case("U17", "chat", "160/S7 + 161/F4 悬空 $ref",
                   "dangling #/$defs/MissingDef 应 400",
                   "HTTP 400 + invalid_request_error（悬空 Schema 引用）"),
              {"model": api_client.model_name,
               "messages": [{"role": "user", "content": "Return JSON"}],
               "response_format": {"type": "json_schema", "json_schema": {
                   "name": "bad", "strict": True,
                   "schema": {"$ref": "#/$defs/MissingDef"}}}}, 400,
              expected_error_type="invalid_request_error")

    def test_18_gateway_empty_tool_missing_call_id_400(self, api_client, test_logger):
        payload = {
            "model": api_client.model_name,
            "tools": [{"type": "function", "function": {
                "name": "get_time", "description": "Get current time",
                "parameters": {"type": "object", "properties": {}}}}],
            "messages": [
                {"role": "user", "content": "What time is it?"},
                {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "call_empty_check_1", "type": "function",
                    "function": {"name": "get_time", "arguments": "{}"}}]},
                {"role": "tool", "content": ""},
            ],
        }
        _run(api_client, test_logger,
              _case("U18", "chat", "160/S7 + 161/F4 空 tool/缺 tool_call_id",
                   "空 tool content 且缺 tool_call_id 应 400",
                   "HTTP 400 + invalid_request_error（工具结果缺 tool_call_id 且 content 为空）"),
              payload, 400, expected_error_type="invalid_request_error")

    def test_19_gateway_invalid_reasoning_effort_ignored_200(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("U19", "responses", "160/S7 + 161/F4 非法 reasoning.effort",
                   "非法 reasoning.effort 应 200 并忽略", "HTTP 200 且 Responses status=completed，非法 reasoning.effort 不触发 400"),
             {"model": api_client.model_name, "input": "Say hi",
              "reasoning": {"effort": "invalid_effort"}}, 200,
             expected_response_state="completed")

    def test_20_gateway_invalid_thinking_type_400(self, api_client, test_logger):
        _run(api_client, test_logger,
              _case("U20", "messages", "160/S7 + 161/F4 非法 thinking.type",
                   "Messages 非法 thinking.type 应 400",
                   "HTTP 400 + invalid_request_error（非法 thinking.type）"),
              {"model": api_client.model_name, "max_tokens": 1024,
               "messages": [{"role": "user", "content": "Say hi"}],
               "thinking": {"type": "invalid"}}, 400,
              expected_error_type="invalid_request_error")

    def test_21_chat_official_response_shape(self, api_client, test_logger):
        _run_shape_validation(
            api_client, test_logger, "U21", "chat",
            _chat_usage_payload(api_client, True,
                                f"chat-shape-{uuid.uuid4().hex[:8]}"),
            "Chat 官方键序/扩展字段/charset/reasoning 终止帧核验")

    def test_22_messages_official_response_shape(self, api_client, test_logger):
        _run_shape_validation(api_client, test_logger, "U22", "messages",
                              {"model": api_client.model_name, "max_tokens": 1024,
                               "messages": [{"role": "user", "content": "只回复两个字：收到"}],
                               "stream": True},
                              "Messages 官方键序/usage 相对顺序/charset/signature_delta 核验")

    def test_23_responses_official_response_shape(self, api_client, test_logger):
        payload = _responses_cache_payload(
            api_client, f"responses-shape-{uuid.uuid4().hex}")
        payload["stream"] = True
        _run_shape_validation(api_client, test_logger, "U23", "responses", payload,
                              "Responses 官方键序/扩展字段/charset 核验")

    @pytest.mark.slow_ttl
    def test_24_messages_default_ttl_expires_at_360s(self, api_client, test_logger):
        _run_messages_default_ttl_expiry(api_client, test_logger)

    def test_25_gateway_max_tokens_above_limit_rejected(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("U25", "chat", "160/S7 超过合法 max_tokens 上限",
                   "max_tokens=1048577 超过合法上限应拦截",
                   "HTTP 400 + invalid_request_error（合法上限为 1048576）"),
             {"model": api_client.model_name,
              "messages": [{"role": "user", "content": "Say hi"}],
              "max_tokens": 1048577}, 400,
             expected_error_type="invalid_request_error")

    @pytest.mark.slow_ttl
    def test_26_responses_ttl_5m_expires_at_360s(self, api_client, test_logger):
        _run_responses_ttl_expiry(api_client, test_logger)
