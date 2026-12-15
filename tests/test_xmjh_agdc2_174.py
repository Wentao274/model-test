"""厦门嘉恒 AGDC2-174 参数校验与缓存 TTL 兼容性套件（5 用例）。

来源：ones工单/厦门嘉恒/AGDC2-174/厦门嘉恒-Kimi-K3.1-参数校验-POC功能复核报告.html
及客户原始描述。HTML 的 4 个非流式场景全部保留原请求与预期，不增删断言；
另按客户原始描述补充 1 个 Messages 缓存写入/立即重发场景。

1. X01 Chat thinking={"type":"enabled","keep":"not_a_valid_value"}：
   当前 200，预期 HTTP 400 + invalid_request_error，错误信息包含
   「invalid value for thinking keep: not_a_valid_value」。
   追溯 Request ID：2026121410423637704499494577471。
2. X02 Chat prediction={"type":"not_a_valid_value","content":"Hi"}：
   当前 200，预期 HTTP 400 + invalid_request_error，错误信息包含
   「prediction.type must be 'content'」。
   追溯 Request ID：2026121410423690900460610438672。
3. X03 Responses text={"format":"json_object"}：当前 200，预期 HTTP 400 +
   invalid_request_error，错误信息包含官方类型错误
   「cannot unmarshal string into Go struct field ResponseCreateParams.text.format
   of type responses.ResponseFormatTextConfig」。
   追溯 Request ID：2026121410423725695532717295473。
4. X04 Responses background=true：当前 200，预期 HTTP 400 +
   invalid_request_error，错误信息包含
   「background: true is not supported: only synchronous execution is available」。
   追溯 Request ID：2026121410423834517026781584803。
5. X05 Messages 内容块 cache_control={"type":"ephemeral","ttl":"1h"}：
   使用同语义长文本与唯一前缀，原报告 512 tokens 仅作追溯，不硬编码。
   首次写入量必须>0且全部计入 ephemeral_5m，ephemeral_1h=0；立即重发
   命中量必须==首次写入量，且不再写入。这样同时验证客户要求的实际生效
   TTL/计量映射与“首次写入、立即重发命中”行为，不增加响应头或等待断言。
   追溯 Request ID：2026121410423928254292988476814；重发为
   2026121410423985684808317431396。

报告：全轮次 recorder 保存完整原始响应（非流式 decoded 文本），并由
base/xmjh_agdc2_174_html_report.py 生成专属 HTML+Markdown，包含逐轮请求、
响应摘要、完整响应、curl 复现、实测、期望及失败原因。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_XMJH174_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None

_VALIDATION_CASES = [
    {
        "cid": "X01", "endpoint": "chat", "path": "/v1/chat/completions",
        "rule": "Chat thinking.keep 值校验",
        "title": "非法 thinking.keep 应返回 400",
        "overrides": {"thinking": {"type": "enabled", "keep": "not_a_valid_value"}},
        "expected_message": "invalid value for thinking keep: not_a_valid_value",
        "request_id": "2026121410423637704499494577471",
    },
    {
        "cid": "X02", "endpoint": "chat", "path": "/v1/chat/completions",
        "rule": "Chat prediction.type 校验",
        "title": "非法 prediction.type 应返回 400",
        "overrides": {"prediction": {"type": "not_a_valid_value", "content": "Hi"}},
        "expected_message": "prediction.type must be 'content'",
        "request_id": "2026121410423690900460610438672",
    },
    {
        "cid": "X03", "endpoint": "responses", "path": "/v1/responses",
        "rule": "Responses text.format 类型校验",
        "title": "字符串 text.format 应返回 400",
        "overrides": {"text": {"format": "json_object"}},
        "expected_message": ("cannot unmarshal string into Go struct field "
                             "ResponseCreateParams.text.format of type "
                             "responses.ResponseFormatTextConfig"),
        "request_id": "2026121410423725695532717295473",
    },
    {
        "cid": "X04", "endpoint": "responses", "path": "/v1/responses",
        "rule": "Responses background 校验",
        "title": "background=true 应返回 400",
        "overrides": {"background": True},
        "expected_message": ("background: true is not supported: only synchronous "
                             "execution is available"),
        "request_id": "2026121410423834517026781584803",
    },
]


# ---------------------------------------------------------------- 请求与录制


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": case["endpoint"],
        "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "stream": False,
            "finish": out.get("finish"),
            "done": out.get("status") is not None,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers,
            "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    relative_path = case["path"].removeprefix("/v1/")
    url = f"{api_client.api_prefix}/{relative_path}"
    log_messages = payload.get("messages") or [payload.get("input") or payload]
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
    else:
        log_messages = [
            {"role": "user", "content": item} if isinstance(item, str) else item
            for item in log_messages
        ]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": case["path"], "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=False)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
        elif case["endpoint"] == "responses":
            out["finish"] = data.get("status")
            for item in data.get("output") or []:
                for block in item.get("content") or []:
                    if block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")
        elif case["endpoint"] == "messages":
            out["finish"] = data.get("stop_reason")
            for block in data.get("content") or []:
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
    _append_round(case, payload, out)
    return out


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


def _finish(case: Dict[str, Any], expect: str, failures: List[str],
            test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _XMJH174_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"], "expect": expect,
        "verdict": "PASS" if not failures else "FAIL", "failures": failures,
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


# ---------------------------------------------------------------- 参数校验


def _run_validation_case(api_client: ModelAPIClient, test_logger,
                         case: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    if case["endpoint"] == "chat":
        payload: Dict[str, Any] = {
            "model": api_client.model_name, "stream": False,
            "messages": [{"role": "user", "content": "Reply with Hi."}],
        }
    else:
        payload = {
            "model": api_client.model_name, "stream": False,
            "input": "Reply with Hi.",
        }
    payload.update(copy.deepcopy(case["overrides"]))
    result = _post(api_client, case, payload)
    failures: List[str] = []
    if result["status"] != 400:
        failures.append(f"[{case['cid']}] HTTP {result['status']}（应 400），"
                        f"响应截400={result['text'][:400]!r}")
    data = result.get("json") or {}
    error = data.get("error") if isinstance(data, dict) else None
    error_type = (error or {}).get("type") if isinstance(error, dict) else None
    if error_type != "invalid_request_error":
        failures.append(f"[{case['cid']}] error.type={error_type!r}"
                        f"（应 invalid_request_error）")
    actual_message = _error_message(result)
    if case["expected_message"] not in actual_message:
        failures.append(f"[{case['cid']}] 错误信息未含 {case['expected_message']!r}，"
                        f"实际={actual_message[:500]!r}")
    test_logger.info("[%s] HTTP %s，错误信息=%r", case["cid"],
                     result["status"], actual_message[:400])
    expect = (f"HTTP 400 + invalid_request_error，错误信息包含 "
              f"{case['expected_message']}；追溯 Request ID {case['request_id']}")
    _finish(case, expect, failures, test_logger)


# ---------------------------------------------------------------- 缓存场景


def _cache_payload(api_client: ModelAPIClient, tag: str) -> Dict[str, Any]:
    records = "\n".join(
        f"Cache record {index:03d}: warehouse inventory and delivery check complete."
        for index in range(180))
    return {
        "model": api_client.model_name,
        "max_tokens": 32,
        "stream": False,
        "system": [{
            "type": "text",
            "text": f"{tag}\n{records}",
            "cache_control": {"type": "ephemeral", "ttl": "1h"},
        }],
        "messages": [{"role": "user", "content": "Reply with Hi."}],
    }


def _cache_values(result: Dict[str, Any], key: str) -> Any:
    usage = result.get("usage") or {}
    if key in ("5m", "1h"):
        return (usage.get("cache_creation") or {}).get(
            f"ephemeral_{key}_input_tokens")
    return usage.get(key)


def _run_cache_case(api_client: ModelAPIClient, test_logger) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = {
        "cid": "X05", "endpoint": "messages", "path": "/v1/messages",
        "rule": "Messages cache_control TTL 与计量映射",
        "title": "内容块 ttl=1h 按官方行为计入 5m 并立即命中",
    }
    payload = _cache_payload(api_client, uuid.uuid4().hex)
    _CURRENT_SCENE = "X05 首次写入"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload)
    failures: List[str] = []
    if first["status"] != 200:
        failures.append(f"[X05 首次写入] HTTP {first['status']}（应 200）")
    first_write = _cache_values(first, "cache_creation_input_tokens")
    first_5m = _cache_values(first, "5m")
    first_1h = _cache_values(first, "1h")
    first_read = _cache_values(first, "cache_read_input_tokens")
    if not isinstance(first_write, int) or isinstance(first_write, bool) or first_write <= 0:
        failures.append(f"[X05 首次写入] cache_creation_input_tokens 应>0，实际={first_write!r}")
    if first_5m != first_write:
        failures.append(f"[X05 首次写入] ephemeral_5m 应==总写入 {first_write!r}，实际={first_5m!r}")
    if first_1h != 0:
        failures.append(f"[X05 首次写入] ephemeral_1h 应==0，实际={first_1h!r}")
    if first_read != 0:
        failures.append(f"[X05 首次写入] 唯一前缀应无缓存读取，实际={first_read!r}")

    _CURRENT_SCENE = "X05 立即重发"
    second = _post(api_client, case, copy.deepcopy(payload))
    if second["status"] != 200:
        failures.append(f"[X05 立即重发] HTTP {second['status']}（应 200）")
    second_read = _cache_values(second, "cache_read_input_tokens")
    if isinstance(first_write, int) and not isinstance(first_write, bool) and first_write > 0:
        if second_read != first_write:
            failures.append(f"[X05 立即重发] 命中量应==首次写入 {first_write}，实际={second_read!r}")
    for key, label in (("cache_creation_input_tokens", "总写入"),
                       ("5m", "ephemeral_5m"), ("1h", "ephemeral_1h")):
        value = _cache_values(second, key)
        if value != 0:
            failures.append(f"[X05 立即重发] {label} 应==0（纯命中不重写），实际={value!r}")
    expect = ("首次写入>0且全部计入 ephemeral_5m、ephemeral_1h=0；立即重发命中量==首次写入量，"
              "不再写入；512 tokens 仅作原文追溯不硬编码；追溯 Request ID "
              "2026121410423928254292988476814 / 2026121410423985684808317431396")
    _finish(case, expect, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.xmjh_agdc2_174
class TestXmjhAGDC2_174:
    """AGDC2-174：HTML 4 项参数校验 + 客户补充缓存场景。"""

    def test_01_chat_thinking_keep_invalid(self, api_client, test_logger):
        """X01：非法 thinking.keep 应返回 400 及官方错误文案。"""
        _run_validation_case(api_client, test_logger, _VALIDATION_CASES[0])

    def test_02_chat_prediction_type_invalid(self, api_client, test_logger):
        """X02：非法 prediction.type 应返回 400 及官方错误文案。"""
        _run_validation_case(api_client, test_logger, _VALIDATION_CASES[1])

    def test_03_responses_text_format_string_invalid(self, api_client,
                                                     test_logger):
        """X03：字符串 text.format 应返回 400 及官方类型错误。"""
        _run_validation_case(api_client, test_logger, _VALIDATION_CASES[2])

    def test_04_responses_background_true_rejected(self, api_client,
                                                   test_logger):
        """X04：background=true 应返回 400 及同步执行限制文案。"""
        _run_validation_case(api_client, test_logger, _VALIDATION_CASES[3])

    def test_05_messages_cache_control_ttl_mapping(self, api_client, test_logger):
        """X05：首次写入 5m 桶、立即重发命中且不重复写入。"""
        _run_cache_case(api_client, test_logger)
