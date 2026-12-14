"""词元宝 AGDC2-165 渠道准入问题复验套件（34 用例）。

来源：ones工单/词元宝/AGDC2-165/kimi-k3.1-pro整改交接单.html。报告共 35 发，
F7-1 Responses previous_response_id 按产品经理“与官 key 一致、不修改”排除；
其余 34 个请求场景全部覆盖。

特别口径：G01 的 max_tokens/max_completion_tokens=1048576 是合法上限，按报告
更正要求验证 HTTP 200，不误判为非法值。F9（响应头/字段告知）和 F10（流式
键序/块序观察）仅记录完整报文，不将告知/观察升级为发布门禁。

场景映射：F1 参数校验 12、F2 Responses input_audio 4、F3 Chat 独立 usage
帧 2、F9 响应头观测 1、F10 三协议流式观测 3、F4 结构化工具参数 5、
F8 Messages JSON 合法性 1、F5 message_start/message_delta 用量一致 2、
F6 冷写热读 3、F7-2 非法 thinking 1。报告长前缀以同语义唯一前缀重建，
保留稳定复用与流式字段语义；WAV 由标准库内存生成，不落临时文件。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON/SSE、HTTP 和耗时，
由 base/cyb_agdc2_165_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import base64
import copy
import io
import json
import math
import struct
import time
import wave
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CYB165_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {"chat": "/v1/chat/completions", "responses": "/v1/responses",
          "messages": "/v1/messages"}


# ---------------------------------------------------------------- 请求与录制


def _case(cid: str, endpoint: str, rule: str, title: str,
          expect: str) -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": rule, "title": title, "expect": expect}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any], stream: bool) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"],
        "path": case["path"], "req_body": payload,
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
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool = False) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    relative_path = case["path"].removeprefix("/v1/")
    url = f"{api_client.api_prefix}/{relative_path}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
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
               "event_types": []}
        _append_round(case, payload, out, stream)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None, "frames": [],
        "function_calls": [], "event_types": [], "message_start_usage": None,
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
                out["function_calls"] = [
                    dict(call,
                         name=(call.get("function") or {}).get("name"),
                         arguments=(call.get("function") or {}).get("arguments"))
                    for call in message.get("tool_calls") or []
                ]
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
                if choices:
                    delta = choices[0].get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choices[0].get("finish_reason"):
                        out["finish"] = choices[0]["finish_reason"]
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
                    delta = frame.get("delta") or {}
                    out["finish"] = delta.get("stop_reason")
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
    if out["function_calls"]:
        unique = {}
        for call in out["function_calls"]:
            unique[call.get("call_id") or call.get("id") or id(call)] = call
        out["function_calls"] = list(unique.values())
    _append_round(case, payload, out, stream)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CYB165_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds, "endpoint": case["endpoint"],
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


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], expected_status: int) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, bool(payload.get("stream") is True))
    failures = [] if result["status"] == expected_status else [
        f"[{case['cid']}] HTTP {result['status']}（应 {expected_status}），"
        f"响应截400={result['text'][:400]!r}"]
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 场景构造


def _chat_base(api_client: ModelAPIClient, prompt: str = "hi") -> Dict[str, Any]:
    return {"model": api_client.model_name, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 64, "stream": False}


def _responses_base(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_output_tokens": 2048,
            "input": "Reply with exactly: OK"}


def _messages_base(api_client: ModelAPIClient, prompt: str = "Reply with exactly: OK") -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}]}


def _audio_payload(api_client: ModelAPIClient, valid: bool, stream: bool) -> Dict[str, Any]:
    data = _wav_base64() if valid else "AAAA"
    text_part = {"type": "input_text", "text": "这条消息里我附了什么媒体文件？只说一句：收到什么类型；没收到就只回答 NO_MEDIA"}
    audio_part = {"type": "input_audio", "input_audio": {"data": data, "format": "wav"}}
    return {
        "model": api_client.model_name, "max_output_tokens": 2048,
        "input": [{"role": "user", "content": [text_part, audio_part]}],
        "stream": stream,
    }


def _wav_base64() -> str:
    rate = 16000
    pcm_parts = []
    for i in range(int(rate * 0.6)):
        pcm_parts.append(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))))
    pcm = b"".join(pcm_parts)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(pcm)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _session_payload(api_client: ModelAPIClient, endpoint: str, tag: str,
                     prompt: str) -> Dict[str, Any]:
    corpus = "\n".join(f"session record {index}: stable cache verification corpus."
                       for index in range(160))
    text = f"{tag}-BEGIN\n{corpus}\n{tag}-END"
    if endpoint == "chat":
        return {"model": api_client.model_name, "max_tokens": 1024,
                "messages": [{"role": "system", "content": text},
                             {"role": "user", "content": prompt}],
                "stream": True, "stream_options": {"include_usage": True},
                "prompt_cache_key": tag}
    if endpoint == "responses":
        return {"model": api_client.model_name, "max_output_tokens": 1024,
                "input": [{"role": "system", "content": text},
                          {"role": "user", "content": prompt}], "stream": True}
    return {"model": api_client.model_name, "max_tokens": 1024,
            "system": [{"type": "text", "text": text}],
            "messages": [{"role": "user", "content": prompt}], "stream": True}


def _structured_payloads(api_client: ModelAPIClient) -> List[Dict[str, Any]]:
    tool_responses = {"type": "function", "name": "get_weather",
                      "description": "查询指定城市的天气",
                      "parameters": {"type": "object", "properties": {
                          "loc": {"type": "string"},
                          "unit": {"type": "string", "enum": ["c", "f"]}},
                          "required": ["loc", "unit"], "additionalProperties": False},
                      "strict": True}
    tool_chat = {"type": "function", "function": {
        "name": "get_weather", "description": "查询指定城市的天气",
        "parameters": copy.deepcopy(tool_responses["parameters"])}}
    tool_messages = {"name": "get_weather", "description": "查询指定城市的天气",
                     "input_schema": copy.deepcopy(tool_responses["parameters"])}
    return [
        ("responses", dict(_responses_base(api_client), **{
            "input": [{"role": "user", "content": "杭州现在多少度？请用工具查。"},
                      {"type": "function_call", "call_id": "fc_1", "name": "get_weather",
                       "arguments": '{"loc":"Hangzhou","unit":"c"}'},
                      {"type": "function_call_output", "call_id": "fc_1", "output": '{"temp_c":23}'}],
            "tools": [tool_responses], "tool_choice": "auto"})),
        ("chat", dict(_chat_base(api_client, "你好，今天过得怎么样？"),
                      tools=[tool_chat], tool_choice="auto")),
        ("messages", dict(_messages_base(api_client, "你好，今天过得怎么样？"),
                          tools=[tool_messages], tool_choice={"type": "auto"})),
        ("responses", dict(_responses_base(api_client), **{
            "input": [{"role": "user", "content": "你好，今天过得怎么样？"}],
            "tools": [tool_responses], "tool_choice": "auto"})),
        ("chat", dict(_chat_base(api_client, "杭州现在多少度？请用工具查。"),
                      tools=[tool_chat],
                      messages=[{"role": "user", "content": "杭州现在多少度？请用工具查。"},
                                {"role": "assistant", "content": None, "tool_calls": [
                                    {"id": "dup_1", "type": "function", "function": {
                                        "name": "get_weather", "arguments": '{"loc":"Hangzhou","unit":"c"}'}}]},
                                {"role": "tool", "tool_call_id": "dup_1", "content": '{"temp_c":23}'},
                                {"role": "assistant", "content": None, "tool_calls": [
                                    {"id": "dup_1", "type": "function", "function": {
                                        "name": "get_weather", "arguments": '{"loc":"Beijing","unit":"c"}'}}]},
                                {"role": "tool", "tool_call_id": "dup_1", "content": '{"temp_c":19}'},
                                {"role": "user", "content": "两个城市差多少度？"}])),
    ]


# ---------------------------------------------------------------- 专用断言


def _run_usage_frame(api_client: ModelAPIClient, test_logger, cid: str,
                     prompt: str) -> None:
    case = _case(cid, "chat", "F3 独立 usage 帧", "末尾必须有 choices=[] 的独立 usage 帧",
                 "HTTP 200；[DONE] 前最后一条数据帧 choices=[] 且 usage 为完整对象")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, _session_payload(api_client, "chat", "probe-chat_stream-774c8b2120ac", prompt), True)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    frames = result.get("frames") or []
    if not frames or frames[-1].get("event") != "done":
        failures.append(f"[{cid}] 未收到 [DONE]")
    json_frames = [frame for frame in frames if isinstance(frame.get("data"), dict)]
    if not json_frames:
        failures.append(f"[{cid}] 没有可解析的 SSE JSON 帧")
    else:
        last = json_frames[-1]["data"]
        if last.get("choices") != [] or not isinstance(last.get("usage"), dict):
            failures.append(f"[{cid}] 最后一帧不是独立 choices=[] usage 帧：{last!r}")
    _finish(case, failures, test_logger)


def _run_structured(api_client: ModelAPIClient, test_logger, cid: str,
                    endpoint: str, payload: Dict[str, Any]) -> None:
    case = _case(cid, endpoint, "F4 结构化工具参数", "工具调用 arguments 必须为合法 JSON",
                 "HTTP 200；get_weather 调用 arguments 为合法 JSON 对象且 loc/unit 有效")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, payload, bool(payload.get("stream") is True))
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    calls = result.get("function_calls") or []
    if not calls:
        failures.append(f"[{cid}] 未收到 get_weather 工具调用")
    for call in calls:
        if call.get("name") != "get_weather":
            failures.append(f"[{cid}] 工具名错误：{call.get('name')!r}")
        raw_args = call.get("arguments") or call.get("input")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except (TypeError, ValueError) as exc:
            failures.append(f"[{cid}] arguments 非合法 JSON：{exc}")
            continue
        if not isinstance(args, dict) or not isinstance(args.get("loc"), str) or args.get("unit") not in ("c", "f"):
            failures.append(f"[{cid}] arguments 缺 loc 或 unit 非法：{args!r}")
    _finish(case, failures, test_logger)


def _run_message_usage_consistency(api_client: ModelAPIClient, test_logger,
                                   cid: str, prompt: str) -> None:
    case = _case(cid, "messages", "F5 message_start/message_delta 用量一致",
                 "message_start 与 message_delta 的输入及缓存用量必须一致",
                 "input_tokens、cache_creation_input_tokens、cache_read_input_tokens 与 cache_creation 分档字段全一致")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, _session_payload(api_client, "messages", f"session-{cid.lower()}", prompt), True)
    start = result.get("message_start_usage") or {}
    delta = result.get("message_delta_usage") or {}
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    if not start or not delta:
        failures.append(f"[{cid}] 缺少 message_start/message_delta usage：{start!r} / {delta!r}")
    else:
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "cache_creation"):
            if start.get(key) != delta.get(key):
                failures.append(f"[{cid}] {key} 不一致：{start.get(key)!r} != {delta.get(key)!r}")
    if not result.get("done"):
        failures.append(f"[{cid}] 未收到 message_stop")
    _finish(case, failures, test_logger)


def _run_cache_case(api_client: ModelAPIClient, test_logger, cid: str,
                    endpoint: str, prompt: str) -> None:
    case = _case(cid, endpoint, "F6 冷写热读", "同前缀冷写后紧接热读应命中",
                 "首次写入>0；紧接同请求热读 cached/read tokens>0，且 HTTP 200/SSE 完整")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    payload = _session_payload(api_client, endpoint, f"cache-{cid.lower()}", prompt)
    _CURRENT_SCENE = f"{cid} 冷写"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, True)
    _CURRENT_SCENE = f"{cid} 紧接热读"
    second = _post(api_client, case, copy.deepcopy(payload), True)
    failures: List[str] = []
    for label, result in (("冷写", first), ("热读", second)):
        if result["status"] != 200:
            failures.append(f"[{cid} {label}] HTTP {result['status']}（应 200）")
        if not result.get("done"):
            failures.append(f"[{cid} {label}] SSE 未完整结束")
    if endpoint == "messages":
        write = (first.get("usage") or {}).get("cache_creation_input_tokens")
        hit = (second.get("usage") or {}).get("cache_read_input_tokens")
    else:
        details = (first.get("usage") or {}).get("prompt_tokens_details" if endpoint == "chat" else "input_tokens_details") or {}
        write = details.get("cache_write_tokens")
        hit = ((second.get("usage") or {}).get("prompt_tokens_details" if endpoint == "chat" else "input_tokens_details") or {}).get("cached_tokens")
    if not isinstance(write, int) or write <= 0:
        failures.append(f"[{cid}] 冷写缓存写入应>0，实际={write!r}")
    if not isinstance(hit, int) or hit <= 0:
        failures.append(f"[{cid}] 紧接热读缓存命中应>0，实际={hit!r}")
    _finish(case, failures, test_logger)


def _run_valid_messages_json(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("W28", "messages", "F8 Messages JSON 合法性", "Messages 响应必须为合法 JSON 消息",
                 "HTTP 200；type=message、content 为数组、input/output/total tokens 均为非负整数")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "W28 Messages JSON 合法性"
    _CURRENT_LOGGER = test_logger
    payload = _messages_base(api_client, "鸡兔同笼：共 35 个头、94 只脚，各多少？请先推理再回答。")
    payload["max_tokens"] = 4096
    result = _post(api_client, case, payload, False)
    failures: List[str] = []
    data = result.get("json")
    if result["status"] != 200:
        failures.append(f"[W28] HTTP {result['status']}（应 200）")
    if not isinstance(data, dict) or data.get("type") != "message" or not isinstance(data.get("content"), list):
        failures.append(f"[W28] 响应不是合法 Messages JSON 消息：{data!r}")
    usage = data.get("usage") if isinstance(data, dict) else {}
    for key in ("input_tokens", "output_tokens"):
        if not isinstance(usage.get(key), int) or isinstance(usage.get(key), bool) or usage[key] < 0:
            failures.append(f"[W28] usage.{key} 非负整数缺失：{usage.get(key)!r}")
    _finish(case, failures, test_logger)


def _run_observation(api_client: ModelAPIClient, test_logger, cid: str,
                     endpoint: str, payload: Dict[str, Any], title: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(cid, endpoint, "告知/观察（非门禁）", title,
                 "仅记录完整响应、响应头、键序与块序，不预设状态码，不作为发布门禁")
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, bool(payload.get("stream") is True))
    failures = [] if result["status"] is not None else [f"[{cid}] 未获得可观测响应"]
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.cyb_agdc2_165
class TestCybAGDC2_165:
    """AGDC2-165：34 个非 previous_response_id 场景。"""

    def test_01_g01_max_tokens_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W01", "chat", "F1/G01 合法上限", "max_tokens=1048576 非流式应 200", "HTTP 200（合法上限非超限）"),
             dict(_chat_base(api_client), max_tokens=1048576), 200)

    def test_02_g01_max_completion_tokens_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W02", "chat", "F1/G01 合法上限", "max_completion_tokens=1048576 非流式应 200", "HTTP 200（合法上限非超限）"),
             dict(_chat_base(api_client), max_completion_tokens=1048576), 200)

    def test_03_g01_max_tokens_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W03", "chat", "F1/G01 合法上限", "max_tokens=1048576 流式应 200", "HTTP 200（合法上限非超限）"),
             dict(_chat_base(api_client), max_tokens=1048576, stream=True,
                  stream_options={"include_usage": True}), 200)

    def test_04_g01_max_completion_tokens_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W04", "chat", "F1/G01 合法上限", "max_completion_tokens=1048576 流式应 200", "HTTP 200（合法上限非超限）"),
             dict(_chat_base(api_client), max_completion_tokens=1048576, stream=True,
                  stream_options={"include_usage": True}), 200)

    def test_05_g02_dangling_defs_nonstream(self, api_client, test_logger):
        tool = {"type": "function", "function": {"name": "set_cookies", "description": "Set browser cookies",
                "parameters": {"type": "object", "properties": {"cookies": {"type": "array", "items": {"$ref": "#/$defs/SetCookieParam"}}}, "required": ["cookies"]}}}
        _run(api_client, test_logger,
             _case("W05", "chat", "F1/G02 悬空 Schema", "缺失 $defs 的 $ref 应 400", "HTTP 400（悬空 Schema 引用）"),
             dict(_chat_base(api_client, "check cookie"), tools=[tool]), 400)

    def test_06_g02_dangling_defs_stream(self, api_client, test_logger):
        tool = {"type": "function", "function": {"name": "set_cookies", "description": "Set browser cookies",
                "parameters": {"type": "object", "properties": {"cookies": {"type": "array", "items": {"$ref": "#/$defs/SetCookieParam"}}}, "required": ["cookies"]}}}
        _run(api_client, test_logger,
             _case("W06", "chat", "F1/G02 悬空 Schema", "缺失 $defs 的流式 $ref 应 400", "HTTP 400（悬空 Schema 引用）"),
             dict(_chat_base(api_client, "check cookie"), tools=[tool], stream=True,
                  stream_options={"include_usage": True}), 400)

    def test_07_g03_empty_tool_content_nonstream(self, api_client, test_logger):
        payload = dict(_chat_base(api_client, "What time is it?"), tools=[{
            "type": "function", "function": {"name": "get_time", "description": "Get current time",
                                             "parameters": {"type": "object", "properties": {}}}}],
            messages=[{"role": "user", "content": "What time is it?"},
                      {"role": "assistant", "content": "", "tool_calls": [{"id": "call_empty_check_1", "type": "function", "function": {"name": "get_time", "arguments": "{}"}}]},
                      {"role": "tool", "tool_call_id": "call_empty_check_1", "content": ""}])
        _run(api_client, test_logger,
             _case("W07", "chat", "F1/G03 空 tool 内容", "空 tool content 应 400", "HTTP 400（空 tool 消息内容）"), payload, 400)

    def test_08_g03_empty_tool_content_stream(self, api_client, test_logger):
        payload = dict(_chat_base(api_client, "What time is it?"), tools=[{
            "type": "function", "function": {"name": "get_time", "description": "Get current time",
                                             "parameters": {"type": "object", "properties": {}}}}],
            messages=[{"role": "user", "content": "What time is it?"},
                      {"role": "assistant", "content": "", "tool_calls": [{"id": "call_empty_check_1", "type": "function", "function": {"name": "get_time", "arguments": "{}"}}]},
                      {"role": "tool", "tool_call_id": "call_empty_check_1", "content": ""}],
            stream=True, stream_options={"include_usage": True})
        _run(api_client, test_logger,
             _case("W08", "chat", "F1/G03 空 tool 内容", "流式空 tool content 应 400", "HTTP 400（空 tool 消息内容）"), payload, 400)

    def test_09_g04_reasoning_effort_medium_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W09", "chat", "F1/G04 非法思考参数", "reasoning_effort=medium 应 400", "HTTP 400（非法 reasoning_effort）"),
             dict(_chat_base(api_client, "1+1=?"), reasoning_effort="medium"), 400)

    def test_10_g04_thinking_disabled_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W10", "chat", "F1/G04 非法思考参数", "thinking.type=disabled 应 400", "HTTP 400（禁用思考参数）"),
             dict(_chat_base(api_client, "1+1=?"), thinking={"type": "disabled"}), 400)

    def test_11_g04_reasoning_effort_medium_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W11", "chat", "F1/G04 非法思考参数", "流式 reasoning_effort=medium 应 400", "HTTP 400（非法 reasoning_effort）"),
             dict(_chat_base(api_client, "1+1=?"), reasoning_effort="medium", stream=True,
                  stream_options={"include_usage": True}), 400)

    def test_12_g04_thinking_disabled_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W12", "chat", "F1/G04 非法思考参数", "流式 thinking.type=disabled 应 400", "HTTP 400（禁用思考参数）"),
             dict(_chat_base(api_client, "1+1=?"), thinking={"type": "disabled"}, stream=True,
                  stream_options={"include_usage": True}), 400)

    def test_13_f2_audio_valid_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W13", "responses", "F2 Responses input_audio", "完整 WAV input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, True, False), 400)

    def test_14_f2_audio_empty_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W14", "responses", "F2 Responses input_audio", "短 data input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, False, False), 400)

    def test_15_f2_audio_valid_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W15", "responses", "F2 Responses input_audio", "流式完整 WAV input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, True, True), 400)

    def test_16_f2_audio_empty_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W16", "responses", "F2 Responses input_audio", "流式短 data input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, False, True), 400)

    def test_17_f3_usage_frame_ok1(self, api_client, test_logger):
        _run_usage_frame(api_client, test_logger, "W17", "Reply with the single token OK1 only. Do not add punctuation or explanation.")

    def test_18_f3_usage_frame_ok2(self, api_client, test_logger):
        _run_usage_frame(api_client, test_logger, "W18", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_19_f9_response_header_observation(self, api_client, test_logger):
        _run_observation(api_client, test_logger, "W19", "chat",
                         _session_payload(api_client, "chat", "probe-chat_stream-774c8b2120ac", "Reply with the single token OK1 only. Do not add punctuation or explanation."),
                         "F9 响应头 charset 与扩展字段告知观测")

    def test_20_f10_chat_shape_observation(self, api_client, test_logger):
        _run_observation(api_client, test_logger, "W20", "chat",
                         dict(_chat_base(api_client, "Reply with the single token OK1 only. Do not add punctuation or explanation."),
                              max_tokens=1024, stream=True, stream_options={"include_usage": True}),
                         "F10 Chat 顶层键序/usage 键集/块序观测")

    def test_21_f10_messages_shape_observation(self, api_client, test_logger):
        _run_observation(api_client, test_logger, "W21", "messages",
                         dict(_messages_base(api_client, "Reply with the single token OK2 only. Do not add punctuation or explanation."),
                              max_tokens=1024, stream=True),
                         "F10 Messages 顶层键序/usage 键集/块序观测")

    def test_22_f10_responses_shape_observation(self, api_client, test_logger):
        _run_observation(api_client, test_logger, "W22", "responses",
                         dict(_responses_base(api_client), stream=True),
                         "F10 Responses 顶层键序/usage 键集/块序观测")

    def test_23_f4_responses_tool_history(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W23", "responses", _structured_payloads(api_client)[0][1])

    def test_24_f4_chat_tool_call(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W24", "chat", _structured_payloads(api_client)[1][1])

    def test_25_f4_messages_tool_use(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W25", "messages", _structured_payloads(api_client)[2][1])

    def test_26_f4_responses_tool_call(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W26", "responses", _structured_payloads(api_client)[3][1])

    def test_27_f4_chat_multi_round_tools(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W27", "chat", _structured_payloads(api_client)[4][1])

    def test_28_f8_messages_json_valid(self, api_client, test_logger):
        _run_valid_messages_json(api_client, test_logger)

    def test_29_f5_message_usage_consistency_ok1(self, api_client, test_logger):
        _run_message_usage_consistency(api_client, test_logger, "W29", "Reply with the single token OK1 only. Do not add punctuation or explanation.")

    def test_30_f5_message_usage_consistency_ok2(self, api_client, test_logger):
        _run_message_usage_consistency(api_client, test_logger, "W30", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_31_f6_chat_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W31", "chat", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_32_f6_responses_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W32", "responses", "Reply with the single token OK1 only. Do not add punctuation or explanation.")

    def test_33_f6_messages_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W33", "messages", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_34_f7_messages_invalid_thinking(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W34", "messages", "F7-2 非法 thinking", "Messages zqx_bogus_thinking 应 400", "HTTP 400（非法 thinking.type）"),
             dict(_messages_base(api_client), thinking={"type": "zqx_bogus_thinking", "budget_tokens": 1024}), 400)
