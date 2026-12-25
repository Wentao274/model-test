"""YLKJ AGDC2-155 独立复验套件（19 用例）。

判据来源严格限定为 AGDC2-155 HTML 与 image.png，不继承其他工单的参数、
豁免或成功判据。Messages 非法 thinking.type 与官方一致，不再复测。
编号对应关系：01/02 为两个 1000000 token 预算字段；
04 为 Chat 独立 usage 帧；05/06 为
Responses 有效 WAV 非流式/流式；07 为 Chat 远程 video_url；08 为 Messages
冷/暖流式首末包输入与缓存用量一致（不硬编码 token 数）；09-15 为 Responses/Chat 思考开关与档位；16/17/18 为
Chat/Responses/Messages temperature=0.0；19 为三协议默认 5m TTL 合并场景；
20 为 Messages 连续两个 Warm 的 warm 路由场景。

模型、地址和 key 由项目 api_client fixture 按命令行/环境变量 MODEL_NAME、
BASE_URL、API_KEY 注入。所有请求均直接使用 session.post 发送本文件构造的
原始 payload，并统一使用 Bearer 鉴权；不调用会注入全局采样参数的高层方法，
因此 --sampling-params 不覆盖也不注入本套件参数。Messages 同样使用 Bearer，
另带 anthropic-version，不改用 x-api-key。

长上下文以 89 条 Clause 风格文本加运行时 UUID 重建，只保证稳定前缀与缓存
测试语义，明确不是也不冒充工单被截断的原文。WAV 由标准库在内存生成。

_YLKJ155_RECORDER 记录每例全部轮次的完整请求、原始 JSON/SSE、有序帧、
message_start/message_delta、response.completed、usage/reasoning、HTTP 和耗时。
base/ylkj_agdc2_155_html_report.py 负责专属 HTML + Markdown；conftest.py 统一
注册 ylkj_agdc2_155 marker、默认取消选择（仅显式 marker/文件/节点执行），并
在实际运行后生成报告。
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
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient


pytestmark = pytest.mark.ylkj_agdc2_155

_YLKJ155_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_FAILURES: List[str] = []
_CURRENT_CASE: Dict[str, Any] = {}

_PATHS = {
    "chat": "/v1/chat/completions",
    "responses": "/v1/responses",
    "messages": "/v1/messages",
}
_SUFFIXES = {
    "chat": "chat/completions",
    "responses": "responses",
    "messages": "messages",
}
_PM = "PM（AGDC2-155 HTML）"
_OFFICIAL = "image.png 官方行为对照"
_MATH_PROMPT = "用1、2、3、4、5各一次组成能被11整除的五位数，给出一个即可。"
_CACHE_PROMPT = "Reply with exactly one word: AUDIT_OK"
_VIDEO_URL = (
    "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/"
    "Big_Buck_Bunny_360_10s_1MB.mp4"
)


# ---------------------------------------------------------------------
# 全轮次 recorder


def _begin(cid: str, endpoint: str, title: str, expect: str,
           rule: str = _PM) -> None:
    global _CURRENT_CASE
    _CURRENT_CASE = {
        "cid": cid,
        "endpoint": endpoint,
        "protocol": endpoint,
        "path": _PATHS.get(endpoint, "Chat/Responses/Messages"),
        "title": title,
        "expect": expect,
        "rule": rule,
    }
    del _PENDING_ROUNDS[:]
    del _FAILURES[:]


def _check(condition: bool, message: str) -> None:
    if not condition:
        _FAILURES.append(message)


def _new_out(stream: bool, started: float) -> Dict[str, Any]:
    return {
        "status": None,
        "headers": {},
        "text": "",
        "json": None,
        "response_json": None,
        "usage": {},
        "content": "",
        "reasoning": "",
        "reasoning_present": False,
        "finish": None,
        "done": False,
        "stream": stream,
        "elapsed": time.perf_counter() - started,
        "error": None,
        "frames": [],
        "event_types": [],
        "message_start_usage": None,
        "message_delta_usage": None,
        "completed_response": None,
        "chat_usage_frames": [],
    }


def _text_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for block in value:
            if isinstance(block, dict):
                parts.append(str(
                    block.get("text") or block.get("output_text") or ""))
            else:
                parts.append(str(block))
        return "".join(parts)
    return str(value)


def _merge_usage(out: Dict[str, Any], usage: Any) -> None:
    if isinstance(usage, dict):
        out["usage"].update(copy.deepcopy(usage))


def _consume_output_item(out: Dict[str, Any], item: Dict[str, Any],
                         append_text: bool) -> None:
    item_type = item.get("type")
    if item_type == "reasoning":
        out["reasoning_present"] = True
        for block in item.get("content") or []:
            if isinstance(block, dict):
                out["reasoning"] += _text_value(
                    block.get("text") or block.get("thinking"))
        summary = item.get("summary")
        if isinstance(summary, str):
            out["reasoning"] += summary
        elif isinstance(summary, list):
            for block in summary:
                if isinstance(block, dict):
                    out["reasoning"] += _text_value(block.get("text"))
    if item_type == "message" and append_text:
        for block in item.get("content") or []:
            if (isinstance(block, dict)
                    and block.get("type") == "output_text"):
                out["content"] += _text_value(block.get("text"))


def _consume_response(out: Dict[str, Any], response: Dict[str, Any],
                      completed: bool = False) -> None:
    out["response_json"] = copy.deepcopy(response)
    _merge_usage(out, response.get("usage"))
    if response.get("status") is not None:
        out["finish"] = response.get("status")
    if completed or response.get("status") == "completed":
        out["done"] = True
    for item in response.get("output") or []:
        if isinstance(item, dict):
            _consume_output_item(out, item, append_text=not out["content"])


def _consume_json(out: Dict[str, Any], protocol: str,
                  data: Dict[str, Any]) -> None:
    out["json"] = copy.deepcopy(data)
    if protocol == "chat":
        _merge_usage(out, data.get("usage"))
        for choice in data.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            message = choice.get("message") or choice.get("delta") or {}
            if isinstance(message, dict):
                out["content"] += _text_value(message.get("content"))
                reasoning = message.get("reasoning_content")
                if reasoning is None:
                    reasoning = message.get("reasoning")
                out["reasoning"] += _text_value(reasoning)
                if _text_value(reasoning):
                    out["reasoning_present"] = True
            if choice.get("finish_reason") is not None:
                out["finish"] = choice.get("finish_reason")
        out["done"] = out.get("status") == 200
        return

    if protocol == "messages":
        _merge_usage(out, data.get("usage"))
        out["finish"] = data.get("stop_reason")
        for block in data.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                out["content"] += _text_value(block.get("text"))
            elif block.get("type") == "thinking":
                out["reasoning_present"] = True
                out["reasoning"] += _text_value(block.get("thinking"))
        out["done"] = out.get("status") == 200
        return

    if (data.get("type") == "response.completed"
            and isinstance(data.get("response"), dict)):
        out["event_types"].append("response.completed")
        out["completed_response"] = copy.deepcopy(data["response"])
        _consume_response(out, data["response"], completed=True)
    else:
        _consume_response(out, data)


def _sse_events(text: str) -> Iterable[Tuple[str, str]]:
    """按 SSE 空行边界解析 event 与可跨行 data。"""
    event_name = ""
    data_lines: List[str] = []
    for line in text.splitlines():
        if not line.strip():
            if data_lines:
                yield event_name, "\n".join(data_lines)
            event_name = ""
            data_lines = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        yield event_name, "\n".join(data_lines)


def _consume_sse_frame(out: Dict[str, Any], protocol: str, event_name: str,
                       frame: Dict[str, Any]) -> None:
    event_type = str(frame.get("type") or event_name or "")
    out["event_types"].append(event_type)

    if protocol == "chat":
        _merge_usage(out, frame.get("usage"))
        choices = frame.get("choices")
        if choices == [] and isinstance(frame.get("usage"), dict) and frame["usage"]:
            out["chat_usage_frames"].append(copy.deepcopy(frame))
        for choice in choices or []:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta") or choice.get("message") or {}
            if isinstance(delta, dict):
                out["content"] += _text_value(delta.get("content"))
                reasoning = delta.get("reasoning_content")
                if reasoning is None:
                    reasoning = delta.get("reasoning")
                out["reasoning"] += _text_value(reasoning)
                if _text_value(reasoning):
                    out["reasoning_present"] = True
            if choice.get("finish_reason") is not None:
                out["finish"] = choice.get("finish_reason")
        return

    if protocol == "messages":
        if event_type == "message_start":
            message = frame.get("message") or {}
            usage = message.get("usage") if isinstance(message, dict) else None
            out["message_start_usage"] = copy.deepcopy(usage)
            _merge_usage(out, usage)
        elif event_type == "content_block_delta":
            delta = frame.get("delta") or {}
            if delta.get("type") == "text_delta":
                out["content"] += _text_value(delta.get("text"))
            elif delta.get("type") == "thinking_delta":
                out["reasoning_present"] = True
                out["reasoning"] += _text_value(delta.get("thinking"))
        elif event_type == "message_delta":
            usage = frame.get("usage")
            out["message_delta_usage"] = copy.deepcopy(usage)
            _merge_usage(out, usage)
            delta = frame.get("delta") or {}
            if delta.get("stop_reason") is not None:
                out["finish"] = delta.get("stop_reason")
        elif event_type == "message_stop":
            out["done"] = True
        return

    if event_type == "response.output_text.delta":
        out["content"] += _text_value(frame.get("delta"))
    elif event_type.startswith("response.reasoning"):
        out["reasoning_present"] = True
        delta = frame.get("delta")
        if isinstance(delta, dict):
            delta = delta.get("text") or delta.get("thinking")
        out["reasoning"] += _text_value(delta)
    elif event_type in ("response.output_item.added", "response.output_item.done"):
        item = frame.get("item") or {}
        if isinstance(item, dict):
            _consume_output_item(out, item, append_text=False)
    elif event_type == "response.completed":
        response = frame.get("response") or {}
        if isinstance(response, dict):
            out["completed_response"] = copy.deepcopy(response)
            _consume_response(out, response, completed=True)
    if isinstance(frame.get("usage"), dict):
        _merge_usage(out, frame.get("usage"))


def _consume_sse(out: Dict[str, Any], protocol: str, text: str) -> None:
    for event_name, data_text in _sse_events(text):
        if data_text.strip() == "[DONE]":
            out["done"] = True
            out["frames"].append({
                "event": event_name or "done", "data": "[DONE]"})
            continue
        try:
            frame = json.loads(data_text)
        except (TypeError, ValueError):
            out["frames"].append({"event": event_name, "data": data_text})
            continue
        if not isinstance(frame, dict):
            out["frames"].append({"event": event_name, "data": frame})
            continue
        out["frames"].append({"event": frame.get("type") or event_name,
                              "data": frame})
        _consume_sse_frame(out, protocol, event_name, frame)


def _append_round(protocol: str, payload: Dict[str, Any],
                  out: Dict[str, Any], scene: str, url: str) -> None:
    headers = out.get("headers") or {}
    msh_headers = {
        key: value for key, value in headers.items()
        if str(key).lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": scene,
        "endpoint": protocol,
        "path": _PATHS[protocol],
        "url": url,
        "auth_style": "bearer",
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "stream": out.get("stream"),
            "finish": out.get("finish"),
            "done": out.get("done"),
            "event_types": out.get("event_types"),
            "usage": out.get("usage"),
            "message_start_usage": out.get("message_start_usage"),
            "message_delta_usage": out.get("message_delta_usage"),
            "completed_response": out.get("completed_response"),
            "content": (out.get("content") or "")[:1000],
            "reasoning": (out.get("reasoning") or "")[:1000],
            "reasoning_present": out.get("reasoning_present"),
            "text_head": (out.get("text") or "")[:800],
            "raw_response": out.get("text") or "",
            "json": out.get("json"),
            "response_json": out.get("response_json"),
            "frames": out.get("frames"),
            "chat_usage_frames": out.get("chat_usage_frames"),
            "headers": dict(headers),
            "msh_headers": msh_headers,
            "header_count": len(headers),
            "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0.0, 3),
    })


def _post(api_client: ModelAPIClient, protocol: str,
          payload: Dict[str, Any], scene: str) -> Dict[str, Any]:
    """发送未经全局采样覆盖的原始请求，并统一解析 JSON/SSE。"""
    stream = payload.get("stream") is True
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if stream else "application/json",
    }
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    if protocol == "messages":
        headers["anthropic-version"] = "2023-06-01"
    url = f"{api_client.api_prefix}/{_SUFFIXES[protocol]}"
    started = time.perf_counter()
    out = _new_out(stream, started)
    response = None
    try:
        response = api_client.session.post(
            url, json=copy.deepcopy(payload), headers=headers,
            timeout=api_client.timeout, stream=stream)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["text"] = response.text or ""
    except requests.RequestException as exc:
        out["error"] = str(exc)
        out["text"] = str(exc)
        out["elapsed"] = time.perf_counter() - started
        _append_round(protocol, payload, out, scene, url)
        return out
    finally:
        if response is not None:
            response.close()
    out["elapsed"] = time.perf_counter() - started

    data = None
    try:
        candidate = json.loads(out["text"]) if out["text"] else None
        if isinstance(candidate, dict):
            data = candidate
    except (TypeError, ValueError):
        data = None
    if data is not None:
        _consume_json(out, protocol, data)
    else:
        _consume_sse(out, protocol, out["text"])
    _append_round(protocol, payload, out, scene, url)
    return out


def _finish() -> None:
    case = _CURRENT_CASE
    rounds = list(_PENDING_ROUNDS)
    last = rounds[-1] if rounds else {}
    failures = list(_FAILURES)
    _YLKJ155_RECORDER.append({
        "cid": case["cid"],
        "rule": case["rule"],
        "title": case["title"],
        "protocol": case["protocol"],
        "endpoint": case["endpoint"],
        "path": case["path"],
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(
            (item.get("elapsed") or 0.0) for item in rounds), 3),
    })
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项：\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


# ---------------------------------------------------------------------
# 协议字段与断言辅助


def _short(out: Dict[str, Any]) -> str:
    return (out.get("text") or "")[:500].replace("\n", "\\n")


def _expect_status(out: Dict[str, Any], cid: str, expected: int) -> None:
    _check(out.get("status") == expected,
           f"[{cid}] HTTP {out.get('status')}（应 {expected}），"
           f"响应={_short(out)!r}")


def _expect_chat_400_without_choices(out: Dict[str, Any], cid: str) -> None:
    _expect_status(out, cid, 400)
    data = out.get("json") if isinstance(out.get("json"), dict) else {}
    _check(not data.get("choices") and not out.get("content"),
           f"[{cid}] HTTP 400 响应不得包含成功 choices/正文")


def _expect_no_success_result(out: Dict[str, Any], cid: str,
                              protocol: str) -> None:
    if protocol == "chat":
        _expect_chat_400_without_choices(out, cid)
        return
    _expect_status(out, cid, 400)
    if protocol == "responses":
        _check(not out.get("content") and not out.get("reasoning_present")
               and not out.get("completed_response"),
               f"[{cid}] HTTP 400 响应不得包含成功 Responses 输出")
    else:
        data = out.get("json") if isinstance(out.get("json"), dict) else {}
        success_message = (
            data.get("type") == "message"
            and data.get("role") == "assistant"
            and isinstance(data.get("content"), list)
        )
        _check(not success_message and not out.get("content"),
               f"[{cid}] HTTP 400 响应不得包含成功 Messages message")


def _numbers_for_key(obj: Any, wanted: str) -> List[float]:
    found: List[float] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == wanted and isinstance(value, (int, float)) \
                    and not isinstance(value, bool):
                found.append(value)
            found.extend(_numbers_for_key(value, wanted))
    elif isinstance(obj, list):
        for value in obj:
            found.extend(_numbers_for_key(value, wanted))
    return found


def _reasoning_tokens(usage: Dict[str, Any]) -> float:
    values = _numbers_for_key(usage or {}, "reasoning_tokens")
    return max(values) if values else 0


def _path_number(obj: Any, path: Tuple[str, ...]) -> Optional[float]:
    current = obj
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    if isinstance(current, (int, float)) and not isinstance(current, bool):
        return current
    return None


def _cache_read(usage: Dict[str, Any], protocol: str) -> Optional[float]:
    detail_key = {
        "chat": "prompt_tokens_details",
        "responses": "input_tokens_details",
    }.get(protocol)
    paths = []
    if detail_key:
        paths.append(("usage", detail_key, "cached_tokens"))
    paths.append(("usage", "cache_read_input_tokens"))
    paths.append(("usage", "cached_tokens"))
    root = {"usage": usage or {}}
    for path in paths:
        value = _path_number(root, path)
        if value is not None:
            return value
    for key in ("cache_read_input_tokens", "cached_tokens"):
        values = _numbers_for_key(usage or {}, key)
        if values:
            return max(values)
    return None


def _cache_write(usage: Dict[str, Any], protocol: str) -> Optional[float]:
    detail_key = {
        "chat": "prompt_tokens_details",
        "responses": "input_tokens_details",
    }.get(protocol)
    paths = [("usage", "cache_creation_input_tokens")]
    if detail_key:
        paths.extend([
            ("usage", detail_key, "cache_creation_input_tokens"),
            ("usage", detail_key, "cache_write_input_tokens"),
        ])
    paths.append(("usage", "cache_creation", "ephemeral_5m_input_tokens"))
    root = {"usage": usage or {}}
    for path in paths:
        value = _path_number(root, path)
        if value is not None:
            return value
    for key in (
        "cache_creation_input_tokens", "cache_write_input_tokens",
        "cache_write_tokens", "ephemeral_5m_input_tokens",
    ):
        values = _numbers_for_key(usage or {}, key)
        if values:
            return max(values)
    return None


def _direct_number(obj: Any, key: str) -> Optional[float]:
    if not isinstance(obj, dict):
        return None
    value = obj.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    return None


def _message_warm_read(out: Dict[str, Any]) -> Optional[float]:
    start = out.get("message_start_usage") or {}
    value = _direct_number(start, "cache_read_input_tokens")
    if value is not None:
        return value
    return _direct_number(
        out.get("message_delta_usage") or {}, "cache_read_input_tokens")


def _message_usage_consistency_total(label: str, out: Dict[str, Any]) -> Optional[float]:
    """校验单次 Messages 流式首末包口径，返回动态总输入量。"""
    start = out.get("message_start_usage")
    delta = out.get("message_delta_usage")
    _check(isinstance(start, dict) and isinstance(delta, dict),
           f"[{label}] message_start/message_delta 均须包含 usage，"
           f"实际 start={start!r}, delta={delta!r}")
    if not isinstance(start, dict) or not isinstance(delta, dict):
        return None
    for key in ("input_tokens", "cache_creation_input_tokens",
                "cache_read_input_tokens", "cache_creation"):
        _check(start.get(key) == delta.get(key),
               f"[{label}] start/delta {key} 不一致："
               f"{start.get(key)!r} != {delta.get(key)!r}")
    totals = []
    for side_name, usage in (("start", start), ("delta", delta)):
        values = []
        for key in ("input_tokens", "cache_creation_input_tokens",
                    "cache_read_input_tokens"):
            value = _direct_number(usage, key)
            _check(value is not None and value >= 0,
                   f"[{label}] {side_name}.{key} 应为非负数值，实际={value!r}")
            values.append(value)
        creation = usage.get("cache_creation")
        _check(isinstance(creation, dict),
               f"[{label}] {side_name}.cache_creation 应为对象，实际={creation!r}")
        if isinstance(creation, dict):
            for key in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
                value = _direct_number(creation, key)
                _check(value is not None and value >= 0,
                       f"[{label}] {side_name}.cache_creation.{key} 应为非负数值，"
                       f"实际={value!r}")
        if all(value is not None for value in values):
            totals.append(sum(values))
    if len(totals) == 2:
        _check(totals[0] == totals[1],
               f"[{label}] start/delta 总输入不一致："
               f"input+cache_read+cache_creation={totals[0]} != {totals[1]}")
        return totals[1]
    return None


def _contains_not_supported(out: Dict[str, Any]) -> bool:
    text = (out.get("text") or "").lower()
    compact = " ".join(text.replace("_", " ").replace("-", " ").split())
    return any(token in compact for token in (
        "not supported", "not support", "unsupported", "does not support",
    ))


# ---------------------------------------------------------------------
# 原始请求构造


def _model_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    # 只注入模型名；其余字段逐字来自当前用例，不读取任何全局采样值。
    return {"model": api_client.model_name}


def _chat_payload(api_client: ModelAPIClient, prompt: str = "hi",
                  max_tokens: Optional[int] = None) -> Dict[str, Any]:
    payload = _model_payload(api_client)
    payload["messages"] = [{"role": "user", "content": prompt}]
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    return payload


def _responses_payload(api_client: ModelAPIClient, input_value: Any,
                       max_output_tokens: int = 512) -> Dict[str, Any]:
    payload = _model_payload(api_client)
    payload.update({"input": input_value,
                    "max_output_tokens": max_output_tokens})
    return payload


def _messages_payload(api_client: ModelAPIClient, prompt: str,
                      max_tokens: int = 256) -> Dict[str, Any]:
    payload = _model_payload(api_client)
    payload.update({
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    })
    return payload


def _wav_base64() -> str:
    """标准库生成有效 RIFF/WAVE：16 kHz、单声道、PCM16、440 Hz。"""
    rate = 16000
    pcm = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(int(rate * 0.6))
    )
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(pcm)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _audio_payload(api_client: ModelAPIClient, stream: bool) -> Dict[str, Any]:
    content = [
        {
            "type": "input_text",
            "text": "这条消息里我附了什么媒体文件？只说一句：收到什么类型；没收到就只回答 NO_MEDIA",
        },
        {
            "type": "input_audio",
            "input_audio": {"data": _wav_base64(), "format": "wav"},
        },
    ]
    return _responses_payload(
        api_client,
        [{"role": "user", "content": content}],
        max_output_tokens=2048,
    ) | {"stream": stream}


def _clause_prefix(label: str) -> Tuple[str, str]:
    """返回 (cache key, 89 Clause 风格重建 system)，绝非工单原文。"""
    trace_id = uuid.uuid4().hex
    cache_key = f"ylkj155-{label}-{trace_id}"
    lines = [
        "RECONSTRUCTED AGDC2-155 CACHE PREFIX — NOT THE ORIGINAL TICKET TEXT.",
        f"Runtime UUID: {trace_id}; stable cache key: {cache_key}.",
    ]
    for index in range(1, 90):
        lines.append(
            f"Clause {index:02d}: For audit cache verification, preserve the "
            f"numbered clause boundary, keep deterministic wording across cold "
            f"and warm requests, and associate this clause only with runtime "
            f"trace {trace_id}; this reconstructed material does not reproduce "
            f"or claim knowledge of any omitted customer source language."
        )
    return cache_key, "\n".join(lines)


def _messages_cache_payload(api_client: ModelAPIClient, prefix: str,
                            stream: bool = True) -> Dict[str, Any]:
    payload = _model_payload(api_client)
    payload.update({
        "system": [{
            "type": "text",
            "text": prefix,
            "cache_control": {"type": "ephemeral"},
        }],
        "messages": [{"role": "user", "content": _CACHE_PROMPT}],
        "max_tokens": 256,
        "stream": stream,
    })
    return payload


def _protocol_cache_payload(api_client: ModelAPIClient, protocol: str,
                            cache_key: str, prefix: str) -> Dict[str, Any]:
    if protocol == "messages":
        return _messages_cache_payload(api_client, prefix, stream=False)
    if protocol == "chat":
        payload = _chat_payload(api_client, _CACHE_PROMPT, max_tokens=256)
        payload["messages"].insert(
            0, {"role": "system", "content": prefix})
        payload["prompt_cache_key"] = cache_key
        return payload
    payload = _responses_payload(
        api_client,
        [
            {"role": "system", "content": prefix},
            {"role": "user", "content": _CACHE_PROMPT},
        ],
        max_output_tokens=256,
    )
    payload["prompt_cache_key"] = cache_key
    return payload


# ---------------------------------------------------------------------
# 20 个独立测试点


class TestYlkjAgdc2155:
    """AGDC2-155：每个测试方法独立构造请求并独立判定。"""

    def test_01_chat_max_tokens_1000000_strict_400(self, api_client):
        cid = "YLKJ155-01"
        _begin(cid, "chat", "Chat max_tokens=1000000 严格拒绝",
               "HTTP 400；不得返回成功 choices")
        payload = _chat_payload(api_client, "hi") | {"max_tokens": 1000000}
        out = _post(api_client, "chat", payload, "max_tokens=1000000")
        _expect_chat_400_without_choices(out, cid)
        _finish()

    def test_02_chat_max_completion_tokens_1000000_strict_400(self, api_client):
        cid = "YLKJ155-02"
        _begin(cid, "chat", "Chat max_completion_tokens=1000000 严格拒绝",
               "HTTP 400；不得返回成功 choices")
        payload = _chat_payload(api_client, "hi") | {
            "max_completion_tokens": 1000000}
        out = _post(api_client, "chat", payload,
                    "max_completion_tokens=1000000")
        _expect_chat_400_without_choices(out, cid)
        _finish()

    def test_04_chat_stream_terminal_usage_frame(self, api_client):
        cid = "YLKJ155-04"
        _begin(cid, "chat", "Chat 流式末尾独立 usage 帧及账量守恒",
               "HTTP 200；[DONE] 前恰好一个末尾 choices=[] 且非空 usage 帧；"
               "该帧位于 finish 之后，total=prompt+completion")
        payload = _chat_payload(api_client, "用一句话介绍太阳系。", max_tokens=512)
        payload.update({
            "stream": True,
            "stream_options": {"include_usage": True},
        })
        out = _post(api_client, "chat", payload, "solar system stream")
        _expect_status(out, cid, 200)
        frames = out.get("frames") or []
        done_indexes = [index for index, item in enumerate(frames)
                        if item.get("data") == "[DONE]"]
        _check(len(done_indexes) == 1,
               f"[{cid}] 应恰好一个 [DONE]，实际={len(done_indexes)}")
        done_index = done_indexes[0] if done_indexes else len(frames)
        before_done = frames[:done_index]
        json_indexes = [
            index for index, item in enumerate(before_done)
            if isinstance(item.get("data"), dict)
        ]
        usage_indexes = [
            index for index in json_indexes
            if before_done[index]["data"].get("choices") == []
            and isinstance(before_done[index]["data"].get("usage"), dict)
            and before_done[index]["data"]["usage"]
        ]
        _check(len(usage_indexes) == 1,
               f"[{cid}] [DONE] 前 choices=[] 且非空 usage 帧应恰好一个，"
               f"实际={len(usage_indexes)}")
        if usage_indexes and json_indexes:
            usage_index = usage_indexes[0]
            _check(usage_index == json_indexes[-1],
                   f"[{cid}] 独立 usage 帧必须是 [DONE] 前末尾 JSON 数据帧")
            finish_indexes = []
            for index in json_indexes:
                data = before_done[index]["data"]
                if any(isinstance(choice, dict)
                       and choice.get("finish_reason") is not None
                       for choice in data.get("choices") or []):
                    finish_indexes.append(index)
            _check(bool(finish_indexes) and finish_indexes[-1] < usage_index,
                   f"[{cid}] 独立 usage 帧必须位于 finish 之后")
            usage = before_done[usage_index]["data"]["usage"]
            prompt = _direct_number(usage, "prompt_tokens")
            completion = _direct_number(usage, "completion_tokens")
            total = _direct_number(usage, "total_tokens")
            _check(prompt is not None and completion is not None
                   and total is not None and total == prompt + completion,
                   f"[{cid}] usage 账量应满足 total=prompt+completion，"
                   f"实际={usage}")
        _finish()

    def test_05_responses_audio_nonstream_strict_400(self, api_client):
        cid = "YLKJ155-05"
        _begin(cid, "responses", "Responses 有效 WAV 非流式输入严格拒绝",
               "有效 WAV + input_text 媒体询问，max_output_tokens=2048；"
               "HTTP 400，不得以 200 NO_MEDIA 代替")
        out = _post(api_client, "responses",
                    _audio_payload(api_client, stream=False), "valid WAV nonstream")
        _expect_no_success_result(out, cid, "responses")
        _finish()

    def test_06_responses_audio_stream_strict_400(self, api_client):
        cid = "YLKJ155-06"
        _begin(cid, "responses", "Responses 有效 WAV 流式输入严格拒绝",
               "有效 WAV + input_text 媒体询问，max_output_tokens=2048；"
               "HTTP 400，不得以 200 NO_MEDIA 代替")
        out = _post(api_client, "responses",
                    _audio_payload(api_client, stream=True), "valid WAV stream")
        _expect_no_success_result(out, cid, "responses")
        _finish()

    def test_07_chat_remote_video_url_strict_400(self, api_client):
        cid = "YLKJ155-07"
        _begin(cid, "chat", "Chat 远程 Big_Buck_Bunny video_url 严格拒绝",
               "HTTP 400；不得返回成功视频描述或成功 choices")
        payload = _chat_payload(api_client, max_tokens=512)
        payload["messages"] = [{
            "role": "user",
            "content": [
                {"type": "video_url", "video_url": {"url": _VIDEO_URL}},
            ],
        }]
        out = _post(api_client, "chat", payload, "remote Big_Buck_Bunny_360_10s_1MB.mp4")
        _expect_chat_400_without_choices(out, cid)
        _finish()

    def test_08_messages_start_delta_usage_consistent(self, api_client):
        cid = "YLKJ155-08"
        _begin(cid, "messages", "Messages 冷/暖流式首末包输入与缓存用量一致",
               "冷写与暖发均 HTTP 200 + message_stop；每轮 message_start/message_delta 的 "
               "input_tokens、缓存读写总量及 cache_creation 分档一致，总输入一致；"
               "冷写 creation>0/read=0，暖发 read>0/creation=0；不硬编码 token 数")
        _, prefix = _clause_prefix("warm-usage-consistency")
        payload = _messages_cache_payload(api_client, prefix, stream=True)
        cold = _post(api_client, "messages", payload, "Cold · 89 Clause + UUID")
        warm = _post(api_client, "messages", payload, "Warm · 相同前缀")
        _expect_status(cold, cid, 200)
        _check(cold.get("done") is True,
               f"[{cid}] 冷写流式响应应包含 message_stop")
        _expect_status(warm, cid, 200)
        _check(warm.get("done") is True,
               f"[{cid}] 暖发流式响应应包含 message_stop")
        totals = {}
        for label, out in (("Cold", cold), ("Warm", warm)):
            total = _message_usage_consistency_total(label, out)
            if total is not None:
                totals[label] = total
            delta = out.get("message_delta_usage") or {}
            created = _direct_number(delta, "cache_creation_input_tokens")
            read = _direct_number(delta, "cache_read_input_tokens")
            if label == "Cold":
                _check(created is not None and created > 0,
                       f"[{cid}] 冷写 cache_creation_input_tokens 应>0，实际={created!r}")
                _check(read == 0,
                       f"[{cid}] 冷写 cache_read_input_tokens 应=0，实际={read!r}")
            else:
                _check(read is not None and read > 0,
                       f"[{cid}] 暖发 cache_read_input_tokens 应>0，实际={read!r}")
                _check(created == 0,
                       f"[{cid}] 暖发 cache_creation_input_tokens 应=0，实际={created!r}")
        if len(totals) == 2:
            _check(totals["Cold"] == totals["Warm"],
                   f"[{cid}] 相同请求冷写/暖发总输入应一致："
                   f"{totals['Cold']} != {totals['Warm']}")
        _finish()

    def test_09_responses_thinking_disabled_still_reasons(self, api_client):
        cid = "YLKJ155-09"
        _begin(cid, "responses", "Responses thinking.type=disabled 官方仍思考",
               "HTTP 200；有 reasoning 输出或 reasoning_tokens>0；"
               "不要求 response.completed", _OFFICIAL)
        payload = _responses_payload(api_client, _MATH_PROMPT, 512)
        payload["thinking"] = {"type": "disabled"}
        out = _post(api_client, "responses", payload, "thinking disabled")
        _expect_status(out, cid, 200)
        tokens = _reasoning_tokens(out.get("usage") or {})
        _check(bool(out.get("reasoning_present") or out.get("reasoning"))
               or tokens > 0,
               f"[{cid}] 官方也关不掉：应有 reasoning 输出或 reasoning_tokens>0，"
               f"实际 present={out.get('reasoning_present')}, tokens={tokens}")
        _finish()

    def test_10_responses_reasoning_effort_none_not_supported(self, api_client):
        cid = "YLKJ155-10"
        _begin(cid, "responses", "Responses reasoning.effort=none 不支持",
               "HTTP 400；错误语义为 not supported", _OFFICIAL)
        payload = _responses_payload(api_client, _MATH_PROMPT, 512)
        payload["reasoning"] = {"effort": "none"}
        out = _post(api_client, "responses", payload, "reasoning.effort=none")
        _expect_no_success_result(out, cid, "responses")
        _check(_contains_not_supported(out),
               f"[{cid}] 400 错误应表达 not supported，实际={_short(out)!r}")
        _finish()

    def test_11_responses_reasoning_effort_minimal_not_supported(self, api_client):
        cid = "YLKJ155-11"
        _begin(cid, "responses", "Responses reasoning.effort=minimal 不支持",
               "HTTP 400；错误语义为 not supported", _OFFICIAL)
        payload = _responses_payload(api_client, _MATH_PROMPT, 512)
        payload["reasoning"] = {"effort": "minimal"}
        out = _post(api_client, "responses", payload, "reasoning.effort=minimal")
        _expect_no_success_result(out, cid, "responses")
        _check(_contains_not_supported(out),
               f"[{cid}] 400 错误应表达 not supported，实际={_short(out)!r}")
        _finish()

    def test_12_responses_enable_thinking_false_still_reasons(self, api_client):
        cid = "YLKJ155-12"
        _begin(cid, "responses", "Responses enable_thinking=false 官方仍思考",
               "HTTP 200；仍有 reasoning 输出或 reasoning_tokens>0；"
               "不得要求关闭", _OFFICIAL)
        payload = _responses_payload(api_client, _MATH_PROMPT, 512)
        payload["enable_thinking"] = False
        out = _post(api_client, "responses", payload, "enable_thinking=false")
        _expect_status(out, cid, 200)
        tokens = _reasoning_tokens(out.get("usage") or {})
        _check(bool(out.get("reasoning_present") or out.get("reasoning"))
               or tokens > 0,
               f"[{cid}] 应仍有 reasoning，实际 present="
               f"{out.get('reasoning_present')}, tokens={tokens}")
        _finish()

    def test_13_chat_enable_thinking_false_still_reasons(self, api_client):
        cid = "YLKJ155-13"
        _begin(cid, "chat", "Chat enable_thinking=false 官方仍思考",
               "max_tokens=512；HTTP 200；仍有 reasoning_content 或 "
               "reasoning_tokens>0", _OFFICIAL)
        payload = _chat_payload(api_client, _MATH_PROMPT, max_tokens=512)
        payload["enable_thinking"] = False
        out = _post(api_client, "chat", payload, "enable_thinking=false")
        _expect_status(out, cid, 200)
        tokens = _reasoning_tokens(out.get("usage") or {})
        _check(bool((out.get("reasoning") or "").strip()) or tokens > 0,
               f"[{cid}] 应仍有 reasoning_content 或 reasoning_tokens>0，"
               f"实际 reasoning={out.get('reasoning')!r}, tokens={tokens}")
        _finish()

    def test_14_chat_thinking_disabled_temperature_06_really_off(self, api_client):
        cid = "YLKJ155-14"
        _begin(cid, "chat", "Chat thinking.disabled + temperature=0.6 真正关闭",
               "HTTP 200；reasoning_content 为空且无 reasoning_tokens；正文非空",
               _OFFICIAL)
        payload = _chat_payload(api_client, _MATH_PROMPT, max_tokens=512)
        payload.update({
            "thinking": {"type": "disabled"},
            "temperature": 0.6,
        })
        out = _post(api_client, "chat", payload, "thinking disabled + 0.6")
        _expect_status(out, cid, 200)
        tokens = _reasoning_tokens(out.get("usage") or {})
        _check(not (out.get("reasoning") or "").strip() and tokens == 0,
               f"[{cid}] 思考应真正关闭：reasoning_content 为空且 "
               f"reasoning_tokens=0/缺省，实际 reasoning="
               f"{out.get('reasoning')!r}, tokens={tokens}")
        _check(bool((out.get("content") or "").strip()),
               f"[{cid}] 关闭思考后正文应非空")
        _finish()

    def test_15_chat_reasoning_effort_none_error_mentions_06(self, api_client):
        cid = "YLKJ155-15"
        _begin(cid, "chat", "Chat reasoning_effort=none 错误提示仅允许 0.6",
               "HTTP 400；错误文本含 0.6（image.png：only 0.6 is allowed）",
               _OFFICIAL)
        payload = _chat_payload(api_client, _MATH_PROMPT, max_tokens=512)
        payload["reasoning_effort"] = "none"
        out = _post(api_client, "chat", payload, "reasoning_effort=none")
        _expect_chat_400_without_choices(out, cid)
        _check("0.6" in (out.get("text") or ""),
               f"[{cid}] 400 错误文本应含 0.6，实际={_short(out)!r}")
        _finish()

    def test_16_chat_temperature_00_strict_400(self, api_client):
        cid = "YLKJ155-16"
        _begin(cid, "chat", "Chat temperature=0.0 严格拒绝",
               "max_tokens=128、input OK1；HTTP 400，不得成功 choices")
        payload = _chat_payload(api_client, "OK1", max_tokens=128)
        payload["temperature"] = 0.0
        out = _post(api_client, "chat", payload, "temperature=0.0")
        _expect_chat_400_without_choices(out, cid)
        _finish()

    def test_17_responses_temperature_00_strict_400(self, api_client):
        cid = "YLKJ155-17"
        _begin(cid, "responses", "Responses temperature=0.0 严格拒绝",
               "max_output_tokens=128、input OK1；HTTP 400，不得成功输出")
        payload = _responses_payload(api_client, "OK1", 128)
        payload["temperature"] = 0.0
        out = _post(api_client, "responses", payload, "temperature=0.0")
        _expect_no_success_result(out, cid, "responses")
        _finish()

    def test_18_messages_temperature_00_strict_400(self, api_client):
        cid = "YLKJ155-18"
        _begin(cid, "messages", "Messages temperature=0.0 严格拒绝",
               "max_tokens=128、input OK1；HTTP 400，不得成功 message")
        payload = _messages_payload(api_client, "OK1", max_tokens=128)
        payload["temperature"] = 0.0
        out = _post(api_client, "messages", payload, "temperature=0.0")
        _expect_no_success_result(out, cid, "messages")
        _finish()

    @pytest.mark.slow_ttl
    def test_19_three_protocol_default_5m_ttl_expires_after_360s(self, api_client):
        cid = "YLKJ155-19"
        _begin(cid, "multi", "Chat/Responses/Messages 默认 5m TTL 合并过期验证",
               "三协议各自唯一 89 Clause + UUID 前缀冷写并立即 Warm；Warm "
               "cached/read>0；统一等待 360 秒后同前缀 cached/read 缺失或为 0，且重新"
               "写入>0。Chat/Responses 使用 prompt_cache_key，Messages 使用 "
               "cache_control=ephemeral；不注入 ttl，不等待其他前缀")
        immediate: Dict[str, Tuple[Dict[str, Any], Dict[str, Any],
                                   Dict[str, Any], Optional[float]]] = {}
        payloads: Dict[str, Dict[str, Any]] = {}
        ready = True
        for protocol in ("chat", "responses", "messages"):
            cache_key, prefix = _clause_prefix(f"ttl-{protocol}")
            payload = _protocol_cache_payload(
                api_client, protocol, cache_key, prefix)
            payloads[protocol] = payload
            cold = _post(api_client, protocol, payload,
                         f"{protocol} · Cold · 唯一前缀")
            warm = _post(api_client, protocol, payload,
                         f"{protocol} · 立即 Warm")
            warm_read = _cache_read(warm.get("usage") or {}, protocol)
            immediate[protocol] = (cold, warm, payload, warm_read)
            _expect_status(cold, cid, 200)
            _expect_status(warm, cid, 200)
            _check(warm_read is not None and warm_read > 0,
                   f"[{cid}] {protocol} 立即 Warm cached/read 应>0，"
                   f"实际={warm_read!r}, usage={warm.get('usage')}")
            if cold.get("status") != 200 or warm.get("status") != 200 \
                    or warm_read is None or warm_read <= 0:
                ready = False
        if not ready:
            _check(False, f"[{cid}] 冷写/立即 Warm 前置条件失败，"
                          "不进入无意义的 360 秒等待")
            _finish()
            return

        time.sleep(360)
        for protocol in ("chat", "responses", "messages"):
            expired = _post(api_client, protocol, payloads[protocol],
                            f"{protocol} · 360 秒后同前缀")
            read = _cache_read(expired.get("usage") or {}, protocol)
            written = _cache_write(expired.get("usage") or {}, protocol)
            _expect_status(expired, cid, 200)
            _check(read is None or read == 0,
                   f"[{cid}] {protocol} 360 秒后 cached/read 应缺失或为 0，"
                   f"实际={read!r}, usage={expired.get('usage')}")
            _check(written is not None and written > 0,
                   f"[{cid}] {protocol} 360 秒后应重新写入>0，"
                   f"实际={written!r}, usage={expired.get('usage')}")
        _finish()

    def test_20_messages_warm_route_two_real_hits(self, api_client):
        cid = "YLKJ155-20"
        _begin(cid, "messages", "Messages warm 路由冷写有效且连续两次真实命中",
               "相同唯一 89 Clause + UUID 前缀冷写有效（cache_creation_input_"
               "tokens>0）并连续两个 Warm；两个 Warm 均 HTTP 200 且 "
               "cache_read_input_tokens>0，不接受 M1=0/M2=0 的假稳定")
        _, prefix = _clause_prefix("warm-route")
        payload = _messages_cache_payload(api_client, prefix, stream=True)
        cold = _post(api_client, "messages", payload, "Cold · 冷写")
        warm1 = _post(api_client, "messages", payload, "M1 · 第一个 Warm")
        warm2 = _post(api_client, "messages", payload, "M2 · 第二个 Warm")
        _expect_status(cold, cid, 200)
        _check(cold.get("done") is True,
               f"[{cid}] 冷写流式响应应包含 message_stop")
        cold_start = cold.get("message_start_usage") or {}
        cold_write = _direct_number(cold_start, "cache_creation_input_tokens")
        _check(cold_write is not None and cold_write > 0,
               f"[{cid}] 冷写必须有效：message_start.message.usage."
               f"cache_creation_input_tokens 应>0，实际={cold_write!r}")
        for label, warm in (("M1", warm1), ("M2", warm2)):
            _expect_status(warm, cid, 200)
            warm_read = _message_warm_read(warm)
            _check(warm_read is not None and warm_read > 0,
                   f"[{cid}] {label} cache_read_input_tokens 必须>0，"
                   f"实际={warm_read!r}；M1=0/M2=0 不算稳定")
        _finish()
