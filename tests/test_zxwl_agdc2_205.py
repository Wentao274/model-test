"""智象未来 AGDC2-205/AGDC2-221 兼容性复验（5 用例，12 轮）。

AGDC2-205 既有三用例（每例 2 轮）保持原判据：
1. tools input_schema.properties="city"（字符串，非对象），不得前置 400；
2. tool_choice={"type":"tool","name":"no_such_tool"}，不得前置 400；
3. PM function 变体按当前官方行为同样 200+get_weather tool_use。
2026-12-23 智谱官方复核基线为 HTTP 200、恰好一个 get_weather tool_use、
input 含非空 city、stop_reason=tool_use。

AGDC2-221 新增 Responses 顶层 instructions 两例（每例 3 轮）：
- 带值时，功能注入不得回退，最终 output_text 规范化后必须为【星球助手】2，
  且响应体顶层 instructions 必须逐字回显请求原文，不得为 null；
- 不带 instructions 时，顶层字段必须存在且为空字符串 ""，字段缺失或 null
  均 FAIL； Responses 200 无 request_id 不作为失败条件。
请求保留工单结构，不额外注入 stream、max_output_tokens 或采样参数。

模型名由运行配置注入。默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；
全轮次生成 HTML+Markdown。套件自身只请求运行配置接入点，不自动调用官方。
"""

import copy
import json
import time
from typing import Any, Dict, List

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_ZXWL205_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_MESSAGES_PATH = "/anthropic/v1/messages"
_RESPONSES_PATH = "/v1/responses"
_OFFICIAL = "智谱官方 2026-12-23 直连复核（zhipu_official）"
_OFFICIAL_221 = "智谱官方对照（AGDC2-221 用户提供的双端实测口径）"
_INSTRUCTIONS = (
    "You MUST start every answer with the marker 【星球助手】 and answer in English, "
    "regardless of the language of the question."
)
_VALID_TOOL = {
    "name": "get_weather",
    "description": "Get weather",
    "input_schema": {
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
}
_INVALID_SCHEMA_TOOL = {
    "name": "get_weather",
    "description": "Get weather",
    "input_schema": {"type": "object", "properties": "city"},
}


def _case(cid: str, title: str, expect: str) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "expect": expect,
        "expected_rounds": 2, "endpoint": "messages", "path": _MESSAGES_PATH,
    }


def _responses_case(cid: str, title: str, expect: str,
                    with_instructions: bool) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "expect": expect,
        "expected_rounds": 3, "endpoint": "responses", "path": _RESPONSES_PATH,
        "ticket": "AGDC2-221", "with_instructions": with_instructions,
    }


def _payload(api_client: ModelAPIClient, scenario: str) -> Dict[str, Any]:
    if scenario == "invalid_properties":
        tool = copy.deepcopy(_INVALID_SCHEMA_TOOL)
        tool_choice = {"type": "tool", "name": "get_weather"}
    elif scenario == "nonexistent_tool":
        tool = copy.deepcopy(_VALID_TOOL)
        tool_choice = {"type": "tool", "name": "no_such_tool"}
    elif scenario == "pm_function_nonexistent":
        tool = copy.deepcopy(_VALID_TOOL)
        tool_choice = {
            "type": "function", "function": {"name": "nonexistent_tool"},
        }
    else:
        raise ValueError(f"未知场景: {scenario}")
    return {
        "model": api_client.model_name,
        "max_tokens": 512,
        "tools": [tool],
        "tool_choice": tool_choice,
        "messages": [{"role": "user", "content": "Weather in Beijing?"}],
    }


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _MESSAGES_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "block_types": [], "tool_uses": [],
        "stop_reason": None, "error": None, "elapsed": 0,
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
            out["stop_reason"] = data.get("stop_reason")
            out["error"] = data.get("error")
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                out["block_types"].append(block.get("type"))
                if block.get("type") == "tool_use":
                    out["tool_uses"].append({
                        "name": block.get("name"),
                        "input": block.get("input"),
                        "id": block.get("id"),
                    })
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
            "stop_reason": out.get("stop_reason"),
            "done": out.get("status") == 200,
            "usage": out.get("usage") or {},
            "block_types": out.get("block_types") or [],
            "tool_uses": out.get("tool_uses") or [],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _validate_tool_use(result: Dict[str, Any], label: str,
                       failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（官方为 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    data = result.get("data") or {}
    if data.get("error"):
        failures.append(f"[{label}] HTTP 200 但包含 error：{data['error']!r}")
    if result.get("stop_reason") != "tool_use":
        failures.append(
            f"[{label}] stop_reason={result.get('stop_reason')!r}（应为 tool_use）")
    calls = result.get("tool_uses") or []
    if len(calls) != 1:
        failures.append(
            f"[{label}] content 应恰好一个 tool_use，实际={calls!r}")
        return
    call = calls[0]
    if call.get("name") != "get_weather":
        failures.append(
            f"[{label}] tool_use.name={call.get('name')!r}（应为 get_weather）")
    arguments = call.get("input")
    if not isinstance(arguments, dict) or not str(arguments.get("city") or "").strip():
        failures.append(
            f"[{label}] tool_use.input 应为含非空 city 的对象，实际={arguments!r}")


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(
            f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    ticket = case.get("ticket", "AGDC2-205")
    official = _OFFICIAL_221 if ticket == "AGDC2-221" else _OFFICIAL
    _ZXWL205_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"{ticket} {case['cid']}；{official}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["endpoint"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("%s 验证失败（逐轮软收集汇总）: 共 %s 项", ticket, len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _execute(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
             scenario: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    payload = _payload(api_client, scenario)
    for number in range(1, case["expected_rounds"] + 1):
        _CURRENT_SCENE = f"{case['cid']} 第 {number}/{case['expected_rounds']} 轮"
        result = _post(api_client, case, copy.deepcopy(payload))
        before = len(failures)
        _validate_tool_use(result, f"{case['cid']} 第{number}轮", failures)
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = round_failures
    _finish(case, failures, test_logger)


def _responses_payload(api_client: ModelAPIClient,
                       with_instructions: bool) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "input": "1+1等于几？只回答阿拉伯数字。",
    }
    if with_instructions:
        payload["instructions"] = _INSTRUCTIONS
    return payload


def _post_responses(api_client: ModelAPIClient, case: Dict[str, Any],
                    payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, [payload],
        {"endpoint": _RESPONSES_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "usage": {}, "content": "", "finish": None, "error": None,
        "instructions_present": False, "instructions": None, "elapsed": 0,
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
            # 工单明确 Responses 200 可无 request_id，仅记录，不作门禁。
            out["request_id"] = out["request_id"] or data.get("request_id") or data.get("id")
            out["usage"] = data.get("usage") or {}
            out["finish"] = data.get("status")
            out["error"] = data.get("error")
            out["instructions_present"] = "instructions" in data
            out["instructions"] = data.get("instructions")
            parts = []
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                for block in item.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "output_text":
                        parts.append(str(block.get("text") or ""))
            if not parts and isinstance(data.get("output_text"), str):
                parts.append(data["output_text"])
            out["content"] = "".join(parts)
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
            "finish": out.get("finish"),
            "done": out.get("status") == 200,
            "usage": out.get("usage") or {},
            "instructions_present": out.get("instructions_present"),
            "instructions": out.get("instructions"),
            "content": (out.get("content") or "")[:1200],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _validate_instructions(result: Dict[str, Any], with_instructions: bool,
                           label: str, failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append(f"[{label}] 响应不是合法 JSON 对象")
        return
    if data.get("error"):
        failures.append(f"[{label}] HTTP 200 但包含 error：{data['error']!r}")
    expected = _INSTRUCTIONS if with_instructions else ""
    if "instructions" not in data:
        failures.append(f"[{label}] 响应体顶层缺少 instructions 字段（应回显 {expected!r}）")
    elif data.get("instructions") != expected:
        failures.append(
            f"[{label}] 顶层 instructions 回显错误：实际={data.get('instructions')!r}，"
            f"应={expected!r}；null 与空字符串不等价")
    content = result.get("content") or ""
    if with_instructions:
        normalized = "".join(content.split())
        if normalized != "【星球助手】2":
            failures.append(
                f"[{label}] instructions 功能注入回退或答案不符：规范化 output_text="
                f"{normalized!r}，应为 '【星球助手】2'")
    elif not content.strip():
        failures.append(f"[{label}] 不带 instructions 时正文为空，无法确认正常生成")


def _execute_responses(api_client: ModelAPIClient, test_logger,
                       case: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    with_instructions = case["with_instructions"]
    payload = _responses_payload(api_client, with_instructions)
    for number in range(1, case["expected_rounds"] + 1):
        _CURRENT_SCENE = f"{case['cid']} 第 {number}/{case['expected_rounds']} 轮"
        result = _post_responses(api_client, case, copy.deepcopy(payload))
        before = len(failures)
        _validate_instructions(
            result, with_instructions, f"{case['cid']} 第{number}轮", failures)
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = round_failures
    _finish(case, failures, test_logger)


@pytest.mark.zxwl_agdc2_205
class TestZxwlAGDC2_205:
    """AGDC2-205 工具兼容性及 AGDC2-221 Responses instructions 回显。"""

    def test_01_invalid_properties_schema_accepted(self, api_client, test_logger):
        case = _case(
            "P01", "AGDC2-205 P01：input_schema.properties 为字符串时仍正常调用工具",
            "2/2 均 HTTP 200；content 含 get_weather tool_use；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "invalid_properties")

    def test_02_nonexistent_tool_choice_ignored(self, api_client, test_logger):
        case = _case(
            "P02", "AGDC2-205 P02：tool_choice 指向未定义工具名时忽略并正常调用",
            "2/2 均 HTTP 200；忽略 no_such_tool 并调用 get_weather；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "nonexistent_tool")

    def test_03_pm_function_nonexistent_tool_choice_ignored(
            self, api_client, test_logger):
        case = _case(
            "P02-PM", "AGDC2-205 P02-PM：function 变体指向未定义工具名时忽略并正常调用",
            "2/2 均 HTTP 200；忽略 function.nonexistent_tool 并调用 get_weather；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "pm_function_nonexistent")

    def test_04_agdc2_221_instructions_present_echo_and_injection(
            self, api_client, test_logger):
        case = _responses_case(
            "I01", "AGDC2-221 I01：Responses 带 instructions 回显原文且功能注入不回退",
            "3/3 均 HTTP 200；顶层 instructions 逐字等于请求原文且不为 null；"
            "最终 output_text 去除空白后为【星球助手】2；不要求 200 响应携带 request_id",
            True)
        _execute_responses(api_client, test_logger, case)

    def test_05_agdc2_221_instructions_absent_echo_empty_string(
            self, api_client, test_logger):
        case = _responses_case(
            "I02", "AGDC2-221 I02：Responses 不带 instructions 回显空字符串",
            "3/3 均 HTTP 200；请求不含 instructions；响应顶层 instructions 字段存在且==''，"
            "字段缺失或 null 均 FAIL；正文非空；不要求 200 响应携带 request_id",
            False)
        _execute_responses(api_client, test_logger, case)
