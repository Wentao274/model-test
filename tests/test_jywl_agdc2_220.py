"""界云网络 AGDC2-220 三协议零写入缓存计量复验（3 用例，66 轮）。

客户问题：缓存热读命中且写入量为 0 时，Msh-Usage-Cache-Write-Tokens-5m/-1h
间歇性同时缺失；Messages 的 usage.cache_creation 两个 ephemeral 分档同步缺失。
官方相同场景 20/20 均稳定下发双 Write 头及 Messages 分档，值均为 0。

每个协议使用独立唯一前缀，依次执行：长输入冷写 1 次、完全相同请求热读
20 次、不会触发缓存的短输入 1 次，共 22 轮；三个协议共 66 轮。冷写要求
5m 写入量>0、1h=0 且头体一致；热读要求缓存读取>0、双 Write 头及正文写入量
均存在且为 0；短输入要求双 Write 头及正文写入量均存在且为 0。Messages 额外
逐轮要求 cache_creation.ephemeral_5m/1h_input_tokens 存在并符合上述值。
缺字段与字段值为 0 严格区分，任一轮缺失、类型非法或值不符即 FAIL。

Messages 生产侧保留原工单 /v1/messages、system 文本块 cache_control=5m；
官方对照使用 /anthropic/v1/messages；Chat/Responses 使用
prompt_cache_options={mode:implicit,ttl:5m}。模型名由运行配置注入，不注入采样参数。
2026-12-24 使用 Moonshot 官方 api.moonshot.cn/kimi-k3.1-pro 按三协议各
冷写 1+热读 20+短输入 1 实测，66/66 均 HTTP 200，60/60 热读真实命中且
双 Write 头、正文零写入字段和 Messages 双分档稳定；另有首轮 15 次形态预检，
合计 81 份官方响应逐条通过本套件当前断言。官方 Responses 在 max_output_tokens=32
时可返回 status=incomplete，Chat 冷写/短输入可不返回 cached_tokens，二者均不得
被误加为本缓存门禁。默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次生成
CYTS 风格 HTML+Markdown。套件自身只请求运行配置的接入点，不自动调用官方。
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

_JYWL220_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {
    "chat": "/v1/chat/completions",
    "responses": "/v1/responses",
    "messages": "/v1/messages",
}
_WRITE_HEADERS = {
    "5m": "Msh-Usage-Cache-Write-Tokens-5m",
    "1h": "Msh-Usage-Cache-Write-Tokens-1h",
}
_HOT_ROUNDS = 20
_EXPECTED_ROUNDS = 1 + _HOT_ROUNDS + 1
_OFFICIAL = (
    "Moonshot官方2026-12-24 api.moonshot.cn/kimi-k3.1-pro：三协议各冷写1+"
    "热读20+短输入1共66/66成功，60/60热读字段稳定；两轮81份响应均通过当前断言"
)


def _case(protocol: str) -> Dict[str, Any]:
    body_rule = (
        "cache_creation_input_tokens 及 ephemeral_5m/1h_input_tokens"
        if protocol == "messages" else "cache_write_tokens")
    return {
        "cid": f"JY220-{protocol.upper()}",
        "title": f"{protocol.capitalize()} 冷写/热读/短输入零写入计量完整性",
        "expect": (
            "22 轮均 HTTP 200；冷写 5m 写入>0、1h=0 且头体一致；20 次热读均缓存"
            f"读取>0，双 Write 头及 {body_rule} 全部存在且为 0；短输入同样零写入"
            "字段齐全；任何一轮缺头、缺分档、类型非法或值不符均 FAIL"),
        "expected_rounds": _EXPECTED_ROUNDS,
        "endpoint": protocol,
        "path": _PATHS[protocol],
    }


def _record_text() -> str:
    return "\n".join(
        f"record-{index:03d} | zero-write-cache | seq={index:03d} | "
        "payload=0123456789abcdef0123"
        for index in range(1, 281)
    )


def _payload(api_client: ModelAPIClient, protocol: str, text: str) -> Dict[str, Any]:
    if protocol == "messages":
        return {
            "model": api_client.model_name,
            "max_tokens": 32,
            "stream": False,
            "system": [{
                "type": "text",
                "text": text,
                "cache_control": {"type": "ephemeral", "ttl": "5m"},
            }],
            "messages": [{"role": "user", "content": "用一句话概括上文"}],
        }
    if protocol == "chat":
        return {
            "model": api_client.model_name,
            "max_tokens": 32,
            "stream": False,
            "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
            "messages": [{
                "role": "user",
                "content": [{"type": "text", "text": text}],
            }, {"role": "user", "content": "用一句话概括上文"}],
        }
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "max_output_tokens": 32,
            "stream": False,
            "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
            "input": [{
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            }, {"role": "user", "content": "用一句话概括上文"}],
        }
    raise ValueError(f"未知协议: {protocol}")


def _url(api_client: ModelAPIClient, protocol: str) -> str:
    return f"{api_client.api_prefix}/{_PATHS[protocol].removeprefix('/v1/')}"


def _headers(api_client: ModelAPIClient, protocol: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if protocol == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _display_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: value for key, value in headers.items()
        if str(key).lower().startswith("msh-")
    }


def _response_content(protocol: str, data: Dict[str, Any]) -> str:
    if protocol == "chat":
        choices = data.get("choices") or []
        if choices:
            return str((choices[0].get("message") or {}).get("content") or "")
    elif protocol == "messages":
        return "".join(
            str(block.get("text") or "") for block in data.get("content") or []
            if isinstance(block, dict) and block.get("type") == "text")
    else:
        parts = []
        for item in data.get("output") or []:
            for block in (item or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    parts.append(str(block.get("text") or ""))
        if not parts and isinstance(data.get("output_text"), str):
            parts.append(data["output_text"])
        return "".join(parts)
    return ""


def _post(api_client: ModelAPIClient, protocol: str,
          payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or payload.get("input") or [],
        {"endpoint": _PATHS[protocol], "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "content": "", "finish": None,
        "error": None, "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            _url(api_client, protocol), json=payload,
            headers=_headers(api_client, protocol),
            timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id"))
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = out["request_id"] or data.get("request_id") or data.get("id")
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            out["content"] = _response_content(protocol, data)
            if protocol == "responses":
                out["finish"] = data.get("status")
            elif protocol == "messages":
                out["finish"] = data.get("stop_reason")
            else:
                choices = data.get("choices") or []
                out["finish"] = (choices[0] or {}).get("finish_reason") if choices else None
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": protocol,
        "path": _PATHS[protocol],
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "msh_headers": _display_headers(out.get("headers") or {}),
            "usage": out.get("usage") or {},
            "finish": out.get("finish"),
            "content": (out.get("content") or "")[:600],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _nonnegative_int(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    return parsed if parsed >= 0 else None


def _header_int(headers: Dict[str, Any], name: str) -> Tuple[bool, Optional[int], Any]:
    for key, value in headers.items():
        if str(key).lower() == name.lower():
            return True, _nonnegative_int(value), value
    return False, None, None


def _body_container(out: Dict[str, Any], protocol: str) -> Optional[Dict[str, Any]]:
    usage = out.get("usage")
    if not isinstance(usage, dict):
        return None
    if protocol == "messages":
        return usage
    key = "prompt_tokens_details" if protocol == "chat" else "input_tokens_details"
    details = usage.get(key)
    return details if isinstance(details, dict) else None


def _body_write(out: Dict[str, Any], protocol: str) -> Tuple[bool, Optional[int], Any]:
    usage = out.get("usage")
    if not isinstance(usage, dict):
        return False, None, None
    if protocol == "messages":
        raw = usage.get("cache_creation_input_tokens")
        return "cache_creation_input_tokens" in usage, _nonnegative_int(raw), raw
    container = _body_container(out, protocol)
    if container is None:
        return False, None, None
    raw = container.get("cache_write_tokens")
    return "cache_write_tokens" in container, _nonnegative_int(raw), raw


def _cached_tokens(out: Dict[str, Any], protocol: str) -> Optional[int]:
    usage = out.get("usage")
    if not isinstance(usage, dict):
        return None
    if protocol == "messages":
        return _nonnegative_int(usage.get("cache_read_input_tokens"))
    container = _body_container(out, protocol)
    return _nonnegative_int(container.get("cached_tokens")) if container is not None else None


def _check_headers(out: Dict[str, Any], label: str, scene: str,
                   failures: List[str]) -> Dict[str, int]:
    values = {}
    for ttl, name in _WRITE_HEADERS.items():
        present, value, raw = _header_int(out.get("headers") or {}, name)
        if not present:
            failures.append(f"[{label}] {scene} 缺少响应头 {name}，缺失不得按 0 处理")
        elif value is None:
            failures.append(f"[{label}] {scene} 响应头 {name} 不是非负整数: {raw!r}")
        else:
            values[ttl] = value
            expected = ">0" if scene == "冷写" and ttl == "5m" else 0
            if expected == ">0" and value <= 0:
                failures.append(f"[{label}] 冷写 {name} 应 >0，实际={value}")
            elif expected != ">0" and value != expected:
                failures.append(f"[{label}] {scene} {name} 应为 0，实际={value}")
    return values


def _check_messages_groups(out: Dict[str, Any], label: str, scene: str,
                           failures: List[str]) -> Dict[str, int]:
    usage = out.get("usage") or {}
    creation = usage.get("cache_creation")
    values = {}
    if not isinstance(creation, dict):
        failures.append(f"[{label}] {scene} 缺少 usage.cache_creation 分档对象: {creation!r}")
        return values
    for ttl in ("5m", "1h"):
        name = f"ephemeral_{ttl}_input_tokens"
        raw = creation.get(name)
        value = _nonnegative_int(raw)
        if name not in creation:
            failures.append(f"[{label}] {scene} 缺少 usage.cache_creation.{name}")
        elif value is None:
            failures.append(f"[{label}] {scene} usage.cache_creation.{name} 不是非负整数: {raw!r}")
        else:
            values[ttl] = value
            expected = ">0" if scene == "冷写" and ttl == "5m" else 0
            if expected == ">0" and value <= 0:
                failures.append(f"[{label}] 冷写 {name} 应 >0，实际={value}")
            elif expected != ">0" and value != expected:
                failures.append(f"[{label}] {scene} {name} 应为 0，实际={value}")
    return values


def _validate_round(out: Dict[str, Any], protocol: str, scene: str,
                    label: str) -> List[str]:
    failures: List[str] = []
    if out.get("status") != 200:
        failures.append(f"[{label}] {scene} HTTP {out.get('status')}（应 200），error={out.get('error')!r}")
        return failures
    if not isinstance(out.get("data"), dict):
        failures.append(f"[{label}] {scene} 响应不是合法 JSON 对象")
        return failures
    if out.get("error"):
        failures.append(f"[{label}] {scene} 返回 error: {out['error']!r}")
    if not isinstance(out.get("usage"), dict) or not out.get("usage"):
        failures.append(f"[{label}] {scene} 缺少 usage 对象")
        return failures
    header_values = _check_headers(out, label, scene, failures)
    present, body_write, raw = _body_write(out, protocol)
    if not present:
        failures.append(f"[{label}] {scene} 正文缓存写入总量字段缺失")
    elif body_write is None:
        failures.append(f"[{label}] {scene} 正文缓存写入总量不是非负整数: {raw!r}")
    else:
        if scene == "冷写" and body_write <= 0:
            failures.append(f"[{label}] 冷写正文缓存写入总量应 >0，实际={body_write}")
        elif scene != "冷写" and body_write != 0:
            failures.append(f"[{label}] {scene} 正文缓存写入总量应为 0，实际={body_write}")
        if "5m" in header_values and header_values["5m"] != body_write:
            failures.append(
                f"[{label}] {scene} 5m Write 头={header_values['5m']} 与正文写入={body_write} 不一致")
    group_values = {}
    if protocol == "messages":
        group_values = _check_messages_groups(out, label, scene, failures)
        if body_write is not None and "5m" in group_values and group_values["5m"] != body_write:
            failures.append(
                f"[{label}] {scene} ephemeral_5m={group_values['5m']} 与写入总量={body_write} 不一致")
    if scene == "热读":
        cached = _cached_tokens(out, protocol)
        if cached is None or cached <= 0:
            failures.append(f"[{label}] 热读缓存读取量应 >0，实际={cached!r}；未形成有效热读命中")
    return failures


def _round_verdict(failures: List[str]) -> None:
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(failures)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _JYWL220_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-220 条目1/条目2；PM 修改方案；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["endpoint"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-220 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _execute_protocol(api_client: ModelAPIClient, protocol: str, test_logger) -> None:
    global _CURRENT_LOGGER, _CURRENT_SCENE
    _CURRENT_LOGGER = test_logger
    case = _case(protocol)
    failures: List[str] = []
    unique = f"AGDC2-220-{protocol}-{uuid.uuid4().hex}"
    long_text = f"{unique}\n{_record_text()}"
    long_payload = _payload(api_client, protocol, long_text)

    _CURRENT_SCENE = f"{case['cid']} 冷写（唯一前缀）"
    result = _post(api_client, protocol, long_payload)
    round_failures = _validate_round(result, protocol, "冷写", case["cid"])
    failures.extend(round_failures)
    _round_verdict(round_failures)

    for number in range(1, _HOT_ROUNDS + 1):
        _CURRENT_SCENE = f"{case['cid']} 热读 第 {number}/{_HOT_ROUNDS} 轮（同请求零写入）"
        result = _post(api_client, protocol, long_payload)
        round_failures = _validate_round(
            result, protocol, "热读", f"{case['cid']}-HOT{number:02d}")
        failures.extend(round_failures)
        _round_verdict(round_failures)

    _CURRENT_SCENE = f"{case['cid']} 短输入（不触发缓存，零写入）"
    short_payload = _payload(
        api_client, protocol, f"AGDC2-220-short-{uuid.uuid4().hex}：只返回 OK。")
    result = _post(api_client, protocol, short_payload)
    round_failures = _validate_round(result, protocol, "短输入", case["cid"])
    failures.extend(round_failures)
    _round_verdict(round_failures)
    _finish(case, failures, test_logger)


@pytest.mark.jywl_agdc2_220
class TestJywlAGDC2_220:
    """AGDC2-220：三协议零写入响应头与 body 分档不得间歇缺失。"""

    def test_01_chat_cold_hot_short_zero_write_headers(
            self, api_client: ModelAPIClient, test_logger):
        _execute_protocol(api_client, "chat", test_logger)

    def test_02_responses_cold_hot_short_zero_write_headers(
            self, api_client: ModelAPIClient, test_logger):
        _execute_protocol(api_client, "responses", test_logger)

    def test_03_messages_cold_hot_short_zero_write_headers_and_groups(
            self, api_client: ModelAPIClient, test_logger):
        _execute_protocol(api_client, "messages", test_logger)
