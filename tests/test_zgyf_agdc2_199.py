"""中工宇飞 AGDC2-199 Chat/Messages/Responses TTL 缓存复验（6 用例，12 轮）。

Chat 条目：原始流式 request=2026121817072549587060750790153 缺
Msh-Usage-Cache-Write-Ttl-Seconds 与 Msh-Usage-Template-Cached-Tokens；
非流式 request=2026121817063247160137035190712 曾返回这两个扩展头。
2026-12-25 Moonshot 官方 /v1/chat/completions 使用 kimi-k3.1-pro 按本套件
原请求复核：text 块 cache_control 无论 ttl=5m/1h，冷写均写 5m 桶且 1h=0，
热读双桶写入均为 0、body cached_tokens>0；实际写入量由 body 动态读取。
官方 5m 冷写 request=24eaed2d-0046-11f2-9b84-8abf811259e4，1h 冷写
request=2d0ca6ef-0046-11f2-9ead-428f55f2d9d4。官方流式/非流式均不返回
Msh-Usage-Cached-Tokens、Msh-Usage-Prompt-Tokens、Ttl-Seconds、
Template-Cached-Tokens，因此这些头及生产额外扩展头均不作为门禁；
过滤上述扩展头后，仍比较同模式流式/非流式的其余 Msh 头名称集合；
必须校验 Request-Id、双 Write 头、body 写入量及热读命中。

Messages 条目：按客户原始 /v1/messages 非流式冷写，max_tokens=64，
cache_control 保留在 text 块内，240 条同构记录，分别覆盖 ttl=1h/5m。
2026-12-23 Moonshot 官方 /anthropic/v1/messages 当前实测：1h 请求同样
降档写 5m（request=b9454c11-feac-11f1-b7b3-aaa8cddd0bbe），5m 请求
（request=bcdede7f-feac-11f1-8d3c-768332af22f2）行为相同；两者均为
Msh-Usage-Cache-Write-Tokens-5m=5120、1h=0，body cache_creation_input_tokens=
5120、ephemeral_5m=5120、ephemeral_1h=0。按用户指定以当前官方行为硬断言：
两种请求均写 5m，且实际写入量由 body 动态读取，不写死 5120；不断言历史
文档目标的 1h 桶，也不断言 Responses/Messages 的 Msh-Usage-Cached-Tokens。

产品经理截图补充场景：Chat 与 Responses 顶层 prompt_cache_options=
{mode:implicit,ttl:1h}，官方与供应商均写 1h 桶。各执行一次独立前缀冷写，
按 body 实际 cache_write_tokens 断言 Msh 1h 写入头相等且 5m=0；不写死截图
中的 7168 或其他样本值，不与 text 块 cache_control 降档混用。2026-12-25
官方 Chat 冷写 request=32d82dbc-0046-11f2-ab06-c6ecf66f5e3f 未返回
cached_tokens，故 Chat 允许该字段缺失或为 0；Responses 仍要求显式为 0。
官方流式 usage 位于 choices[0].usage，解析时兼容该位置和 frame.usage。

模型名由运行配置注入，不注入 temperature/top_p/seed。默认收集排除，不添加
P0/P1，不进 SPECIFIC_TEST；全轮次生成 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_ZGYF199_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CHAT_PATH = "/v1/chat/completions"
_MESSAGES_PATH = "/v1/messages"
_RESPONSES_PATH = "/v1/responses"
_REQUIRED_MSH_HEADERS = (
    "Msh-Request-Id",
    "Msh-Usage-Cache-Write-Tokens-1h",
    "Msh-Usage-Cache-Write-Tokens-5m",
)
_HEADER_SET_IGNORE = frozenset({
    "msh-usage-cached-tokens",
    "msh-usage-prompt-tokens",
    "msh-usage-cache-write-ttl-seconds",
    "msh-usage-template-cached-tokens",
})
_OFFICIAL = (
    "Moonshot 官方 2026-12-25 Chat cache_control/prompt_cache_options 复核；"
    "2026-12-23 Messages 桶行为复核"
)


def _case(ttl: str) -> Dict[str, Any]:
    return {
        "cid": f"CHAT-TTL-{ttl}",
        "title": f"Chat {ttl} cache_control 流式/非流式官方缓存行为",
        "expect": (
            "非流式/流式冷写及热读均 HTTP 200；按 2026-12-25 官方行为，"
            "请求 5m/1h 的冷写均写 5m 桶且 1h=0，热读双桶写入均为 0；"
            "body 实际写入量与响应头一致，热读 cached_tokens>0；"
            "官方未返回的 Cached/Prompt/Ttl/Template 头不作门禁；"
            "过滤上述扩展头后，同模式双形态其余 Msh 头名称集合一致"),
        "expected_rounds": 4,
        "ttl": ttl,
        "endpoint": "chat",
        "path": _CHAT_PATH,
    }


def _record_text() -> str:
    return "\n".join(
        f"record-{index:03d} | ttl-cache | seq={index:03d} | "
        "payload=0123456789abcdef0123"
        for index in range(1, 241)
    )


def _payload(api_client: ModelAPIClient, ttl: str, stream: bool,
             prefix: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_tokens": 64,
        "stream": stream,
        "messages": [{
            "role": "user",
            "content": [{
                "type": "text",
                "text": f"{prefix}\n{_record_text()}",
                "cache_control": {"type": "ephemeral", "ttl": ttl},
            }],
        }],
    }


def _messages_case(ttl: str) -> Dict[str, Any]:
    title = (f"Messages {ttl} 冷写按官方当前行为写入 5m 桶" if ttl == "1h"
             else "Messages 5m 冷写行为保持不变")
    return {
        "cid": f"MESSAGES-TTL-{ttl}",
        "title": title,
        "expect": (
            "HTTP 200；body cache_creation_input_tokens>0；响应头5m写入量等于body实际"
            "写入量、1h=0；body ephemeral_5m等于实际写入量、ephemeral_1h=0"),
        "expected_rounds": 1,
        "ttl": ttl,
        "endpoint": "messages",
        "path": _MESSAGES_PATH,
    }


def _messages_payload(api_client: ModelAPIClient, ttl: str,
                      prefix: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_tokens": 64,
        "messages": [{
            "role": "user",
            "content": [{
                "type": "text",
                "text": f"{prefix}\n{_record_text()}",
                "cache_control": {"type": "ephemeral", "ttl": ttl},
            }],
        }],
    }


def _cache_options_case(protocol: str) -> Dict[str, Any]:
    if protocol not in {"chat", "responses"}:
        raise ValueError(f"未知 prompt_cache_options 协议: {protocol}")
    path = _CHAT_PATH if protocol == "chat" else _RESPONSES_PATH
    return {
        "cid": f"{protocol.upper()}-PCO-1h",
        "title": f"{protocol.capitalize()} prompt_cache_options 1h 冷写入 1h 桶",
        "expect": (
            "HTTP 200；body cache_write_tokens>0；Chat cached_tokens 缺失或为 0，"
            "Responses cached_tokens=0；Msh 1h写入头等于body实际写入量、5m=0；"
            "实际写入量动态读取"),
        "expected_rounds": 1,
        "ttl": "1h",
        "endpoint": protocol,
        "path": path,
    }


def _chat_cache_options_payload(api_client: ModelAPIClient,
                                prefix: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_tokens": 64,
        "stream": False,
        "prompt_cache_options": {"mode": "implicit", "ttl": "1h"},
        "messages": [{
            "role": "user",
            "content": [{"type": "text", "text": f"{prefix}\n{_record_text()}"}],
        }],
    }


def _responses_cache_options_payload(api_client: ModelAPIClient,
                                     prefix: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "stream": False,
        "input": [{
            "role": "user",
            "content": [{
                "type": "input_text",
                "text": f"{prefix}\n{_record_text()}",
            }],
        }],
        "prompt_cache_options": {"mode": "implicit", "ttl": "1h"},
    }


def _msh_names(headers: Dict[str, Any]) -> List[str]:
    return sorted(str(key) for key in headers if str(key).lower().startswith("msh-"))


def _display_msh_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    displayed = {}
    for key, value in headers.items():
        lowered = str(key).lower()
        if (lowered == "msh-request-id" or lowered.startswith("msh-usage-")
                or lowered.startswith("msh-context-cache-")):
            displayed[key] = value
    return displayed


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _CHAT_PATH, "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": False, "error": None, "elapsed": 0,
        "header_elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_CHAT_PATH}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=stream)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
        )
        out["header_elapsed"] = time.time() - started
        if stream:
            raw_lines = []
            for raw in response.iter_lines():
                if raw:
                    raw_lines.append(
                        raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(raw_lines)
            if response.status_code == 200:
                for line in raw_lines:
                    if not line.startswith("data:"):
                        continue
                    data_text = line[5:].strip()
                    if data_text == "[DONE]":
                        out["done"] = True
                        continue
                    try:
                        frame = json.loads(data_text)
                    except (TypeError, ValueError):
                        continue
                    if not isinstance(frame, dict):
                        continue
                    if isinstance(frame.get("usage"), dict) and frame["usage"]:
                        out["usage"].update(frame["usage"])
                    choices = frame.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0] or {}
                    choice_usage = choice.get("usage")
                    if isinstance(choice_usage, dict) and choice_usage:
                        out["usage"].update(choice_usage)
                    delta = choice.get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choice.get("finish_reason"):
                        out["finish"] = choice["finish_reason"]
        else:
            out["text"] = response.text or ""
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["request_id"] = (
                    out["request_id"] or data.get("request_id") or data.get("id"))
                out["usage"] = data.get("usage") or {}
                out["error"] = data.get("error")
                choices = data.get("choices") or []
                if choices:
                    choice = choices[0] or {}
                    message = choice.get("message") or {}
                    out["content"] = str(message.get("content") or "")
                    out["reasoning"] = str(message.get("reasoning_content") or "")
                    out["finish"] = choice.get("finish_reason")
            out["done"] = response.status_code == 200
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": _CHAT_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "msh_headers": _display_msh_headers(out.get("headers") or {}),
            "msh_header_names": _msh_names(out.get("headers") or {}),
            "finish": out.get("finish"),
            "done": out.get("done"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:800],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
        "header_elapsed": round(out.get("header_elapsed") or 0, 3),
    })
    return out


def _post_messages(api_client: ModelAPIClient, case: Dict[str, Any],
                   payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _MESSAGES_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "block_types": [], "content": "",
        "reasoning": "", "error": None, "elapsed": 0,
    }
    headers = {
        "Content-Type": "application/json",
        "anthropic-version": "2023-06-01",
    }
    if api_client.api_key:
        headers["x-api-key"] = api_client.api_key
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_MESSAGES_PATH}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
        )
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = (
                out["request_id"] or data.get("request_id") or data.get("id"))
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                block_type = block.get("type")
                out["block_types"].append(block_type)
                if block_type == "text":
                    out["content"] += str(block.get("text") or "")
                elif block_type == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "messages",
        "path": _MESSAGES_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "msh_headers": _display_msh_headers(out.get("headers") or {}),
            "msh_header_names": _msh_names(out.get("headers") or {}),
            "done": out.get("status") == 200,
            "usage": out.get("usage") or {},
            "block_types": out.get("block_types") or [],
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:800],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _post_responses(api_client: ModelAPIClient, case: Dict[str, Any],
                    payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("input") or [payload],
        {"endpoint": _RESPONSES_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "finish": None, "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_RESPONSES_PATH}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
        )
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = (
                out["request_id"] or data.get("request_id") or data.get("id"))
            out["usage"] = data.get("usage") or {}
            out["finish"] = data.get("status")
            out["error"] = data.get("error")
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "responses",
        "path": _RESPONSES_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "msh_headers": _display_msh_headers(out.get("headers") or {}),
            "msh_header_names": _msh_names(out.get("headers") or {}),
            "finish": out.get("finish"),
            "done": out.get("status") == 200 and out.get("finish") == "completed",
            "usage": out.get("usage") or {},
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _header_value(headers: Dict[str, Any], name: str) -> Any:
    return next((value for key, value in headers.items()
                 if str(key).lower() == name.lower()), None)


def _header_int(headers: Dict[str, Any], name: str) -> Tuple[bool, Optional[int]]:
    raw = _header_value(headers, name)
    if raw is None:
        return False, None
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return True, None
    return True, value


def _validate_round(result: Dict[str, Any], label: str, ttl: str, mode: str,
                    stream: bool, failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    if stream and not result.get("done"):
        failures.append(f"[{label}] 流式响应未正常收到 [DONE]")
    if not (result.get("content") or result.get("reasoning")):
        failures.append(f"[{label}] 未收到正文或思考内容")
    headers = result.get("headers") or {}
    for name in _REQUIRED_MSH_HEADERS:
        if _header_value(headers, name) is None:
            failures.append(f"[{label}] 缺少响应头 {name}")
    if not str(_header_value(headers, "Msh-Request-Id") or "").strip():
        failures.append(f"[{label}] Msh-Request-Id 应为非空")

    usage = result.get("usage")
    details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
    if not isinstance(details, dict):
        failures.append(f"[{label}] 缺少 usage.prompt_tokens_details 对象")
        return
    write = details.get("cache_write_tokens")
    if isinstance(write, bool) or not isinstance(write, int) or write < 0:
        failures.append(
            f"[{label}] cache_write_tokens 应为非负整数，实际={write!r}")
        return
    cached_present = "cached_tokens" in details or "cached_tokens" in usage
    cached = (details.get("cached_tokens") if "cached_tokens" in details
              else usage.get("cached_tokens"))
    if mode == "cold":
        if write <= 0:
            failures.append(f"[{label}] 冷写 cache_write_tokens 应大于 0")
        if cached_present and (
                isinstance(cached, bool) or not isinstance(cached, int) or cached != 0):
            failures.append(
                f"[{label}] 冷写 cached_tokens 应缺失或为 0，实际={cached!r}")
        expected_headers = {"5m": write, "1h": 0}
    else:
        if write != 0:
            failures.append(f"[{label}] 热读 cache_write_tokens 应为 0，实际={write!r}")
        if (not cached_present or isinstance(cached, bool)
                or not isinstance(cached, int) or cached <= 0):
            failures.append(
                f"[{label}] 热读 body cached_tokens 应为正整数，实际={cached!r}")
        expected_headers = {"5m": 0, "1h": 0}

    for bucket, expected in expected_headers.items():
        name = f"Msh-Usage-Cache-Write-Tokens-{bucket}"
        has_write, header_write = _header_int(headers, name)
        if not has_write:
            continue
        if header_write is None or header_write < 0:
            failures.append(
                f"[{label}] {bucket} 写入头应为非负整数，实际={header_write!r}")
        elif header_write != expected:
            failures.append(
                f"[{label}] 按官方行为 {bucket} 写入头应为 {expected}，"
                f"实际={header_write!r}")


def _validate_messages_write(result: Dict[str, Any], label: str,
                             failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    usage = (result.get("data") or {}).get("usage")
    if not isinstance(usage, dict):
        failures.append(f"[{label}] 缺少 body usage 对象")
        return
    write = usage.get("cache_creation_input_tokens")
    if isinstance(write, bool) or not isinstance(write, int) or write <= 0:
        failures.append(
            f"[{label}] cache_creation_input_tokens 应为正整数，实际={write!r}")
        return
    if usage.get("cache_read_input_tokens") != 0:
        failures.append(
            f"[{label}] 独立前缀冷写 cache_read_input_tokens 应为 0，"
            f"实际={usage.get('cache_read_input_tokens')!r}")
    creation = usage.get("cache_creation")
    if not isinstance(creation, dict):
        failures.append(f"[{label}] 缺少 usage.cache_creation 对象")
        return
    write_5m = creation.get("ephemeral_5m_input_tokens")
    write_1h = creation.get("ephemeral_1h_input_tokens")
    if write_5m != write or write_1h != 0:
        failures.append(
            f"[{label}] body 桶映射应为 ephemeral_5m={write}、ephemeral_1h=0，"
            f"实际 5m={write_5m!r}、1h={write_1h!r}")
    headers = result.get("headers") or {}
    has_5m, header_5m = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-5m")
    has_1h, header_1h = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-1h")
    if not has_5m or not has_1h:
        failures.append(
            f"[{label}] 缺少缓存写入头：5m存在={has_5m}、1h存在={has_1h}")
        return
    if header_5m != write or header_1h != 0:
        failures.append(
            f"[{label}] 响应头桶映射应为 5m={write}、1h=0，"
            f"实际 5m={header_5m!r}、1h={header_1h!r}")


def _validate_cache_options_write(result: Dict[str, Any], label: str,
                                  protocol: str,
                                  failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    if protocol == "responses" and result.get("finish") != "completed":
        failures.append(
            f"[{label}] Responses status={result.get('finish')!r}（应为 completed）")
    usage = (result.get("data") or {}).get("usage")
    if not isinstance(usage, dict):
        failures.append(f"[{label}] 缺少 body usage 对象")
        return
    detail_key = "prompt_tokens_details" if protocol == "chat" else "input_tokens_details"
    details = usage.get(detail_key)
    if not isinstance(details, dict):
        failures.append(f"[{label}] 缺少 usage.{detail_key} 对象")
        return
    write = details.get("cache_write_tokens")
    if isinstance(write, bool) or not isinstance(write, int) or write <= 0:
        failures.append(
            f"[{label}] usage.{detail_key}.cache_write_tokens 应为正整数，"
            f"实际={write!r}")
        return
    cached_present = "cached_tokens" in details
    cached = details.get("cached_tokens")
    if protocol == "chat":
        if cached_present and (
                isinstance(cached, bool) or not isinstance(cached, int) or cached != 0):
            failures.append(
                f"[{label}] 独立前缀冷写 cached_tokens 应缺失或为 0，"
                f"实际={cached!r}")
    elif (not cached_present or isinstance(cached, bool)
            or not isinstance(cached, int) or cached != 0):
        failures.append(
            f"[{label}] 独立前缀冷写 cached_tokens 应为 0，实际={cached!r}")
    headers = result.get("headers") or {}
    has_5m, header_5m = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-5m")
    has_1h, header_1h = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-1h")
    if not has_5m or not has_1h:
        failures.append(
            f"[{label}] 缺少缓存写入头：5m存在={has_5m}、1h存在={has_1h}")
        return
    if header_1h != write or header_5m != 0:
        failures.append(
            f"[{label}] prompt_cache_options 1h 应写 1h={write}、5m=0，"
            f"实际 1h={header_1h!r}、5m={header_5m!r}")


def _compare_header_sets(results: Dict[Tuple[bool, str], Dict[str, Any]],
                         round_map: Dict[Tuple[bool, str], Dict[str, Any]],
                         ttl: str, failures: List[str]) -> None:
    for mode in ("cold", "hit"):
        nonstream = results[(False, mode)]
        stream = results[(True, mode)]
        nonstream_names = {
            name.lower() for name in _msh_names(nonstream.get("headers") or {})
            if name.lower() not in _HEADER_SET_IGNORE
        }
        stream_names = {
            name.lower() for name in _msh_names(stream.get("headers") or {})
            if name.lower() not in _HEADER_SET_IGNORE
        }
        missing = sorted(nonstream_names - stream_names)
        extra = sorted(stream_names - nonstream_names)
        if missing or extra:
            failure = (
                f"[{ttl} {mode}] 过滤非官方必需扩展头后，流式与非流式其余 "
                f"Msh 头名称集合不一致；流式缺少={missing}，流式多出={extra}")
            failures.append(failure)
            round_map[(True, mode)]["failures"].append(failure)
            round_map[(True, mode)]["verdict"] = "FAIL"


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(
            f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _ZGYF199_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-199 {case['endpoint']}；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["endpoint"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-199 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _execute_ttl(api_client: ModelAPIClient, test_logger, ttl: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(ttl)
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    results: Dict[Tuple[bool, str], Dict[str, Any]] = {}
    round_map: Dict[Tuple[bool, str], Dict[str, Any]] = {}
    for stream in (False, True):
        shape = "stream" if stream else "nonstream"
        prefix = f"AGDC2-199 {ttl} {shape} {uuid.uuid4().hex}"
        payload = _payload(api_client, ttl, stream, prefix)
        for mode in ("cold", "hit"):
            _CURRENT_SCENE = f"{ttl} {shape} {mode}"
            result = _post(api_client, case, copy.deepcopy(payload), stream)
            before = len(failures)
            label = f"{ttl} {shape} {mode}"
            _validate_round(result, label, ttl, mode, stream, failures)
            round_failures = failures[before:]
            current_round = _PENDING_ROUNDS[-1]
            current_round["verdict"] = "FAIL" if round_failures else "PASS"
            current_round["failures"] = round_failures
            results[(stream, mode)] = result
            round_map[(stream, mode)] = current_round
    _compare_header_sets(results, round_map, ttl, failures)
    _finish(case, failures, test_logger)


def _execute_messages_ttl(api_client: ModelAPIClient, test_logger,
                          ttl: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _messages_case(ttl)
    _CURRENT_LOGGER = test_logger
    _CURRENT_SCENE = f"Messages {ttl} cold"
    prefix = f"AGDC2-199 Messages {ttl} {uuid.uuid4().hex}"
    payload = _messages_payload(api_client, ttl, prefix)
    result = _post_messages(api_client, case, payload)
    failures: List[str] = []
    _validate_messages_write(result, f"Messages {ttl} cold", failures)
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(failures)
    _finish(case, failures, test_logger)


def _execute_cache_options(api_client: ModelAPIClient, test_logger,
                           protocol: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _cache_options_case(protocol)
    _CURRENT_LOGGER = test_logger
    _CURRENT_SCENE = f"{protocol} prompt_cache_options 1h cold"
    prefix = f"AGDC2-199 {protocol} prompt_cache_options 1h {uuid.uuid4().hex}"
    failures: List[str] = []
    if protocol == "chat":
        payload = _chat_cache_options_payload(api_client, prefix)
        result = _post(api_client, case, payload, False)
    else:
        payload = _responses_cache_options_payload(api_client, prefix)
        result = _post_responses(api_client, case, payload)
    _validate_cache_options_write(
        result, f"{protocol} prompt_cache_options 1h cold", protocol, failures)
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(failures)
    _finish(case, failures, test_logger)


@pytest.mark.zgyf_agdc2_199
class TestZgyfAGDC2_199:
    """AGDC2-199：Chat/Messages/Responses TTL 与缓存桶映射。"""

    def test_01_chat_5m_stream_matches_nonstream(self, api_client, test_logger):
        _execute_ttl(api_client, test_logger, "5m")

    def test_02_chat_1h_stream_matches_nonstream(self, api_client, test_logger):
        _execute_ttl(api_client, test_logger, "1h")

    def test_03_messages_1h_official_5m_bucket(self, api_client, test_logger):
        _execute_messages_ttl(api_client, test_logger, "1h")

    def test_04_messages_5m_bucket_unchanged(self, api_client, test_logger):
        _execute_messages_ttl(api_client, test_logger, "5m")

    def test_05_chat_prompt_cache_options_1h_bucket(self, api_client, test_logger):
        _execute_cache_options(api_client, test_logger, "chat")

    def test_06_responses_prompt_cache_options_1h_bucket(self, api_client, test_logger):
        _execute_cache_options(api_client, test_logger, "responses")
