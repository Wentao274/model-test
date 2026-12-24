"""智象未来 AGDC2-205 前两个工具兼容性问题复验（3 用例，6 轮）。

仅覆盖原差异清单前两项，不纳入模型不存在、通用错误格式等其他问题：
1. tools input_schema.properties="city"（字符串，非对象），不得前置 400；
2. tool_choice={"type":"tool","name":"no_such_tool"}，不得前置 400。

2026-12-23 使用 zhipu_official 按用户给定 max_tokens=512 直连复核：
- 问题1 两轮均 HTTP 200，content 含 thinking+tool_use，name=get_weather，
  stop_reason=tool_use；
- 问题2 两轮均 HTTP 200，忽略无效指定并调用 get_weather，stop_reason=tool_use；
- PM 自测的另一种 {"type":"function","function":{"name":"nonexistent_tool"}}
  当前官方同样两轮 200+get_weather，和 PM 当时记录的 400 不同。按用户补充
  要求，该变体新增为第三个场景，仍按当前官方行为断言。

按用户指定以当前官方行为硬断言：每轮 HTTP 200、content 恰好一个
get_weather tool_use、input 为含非空 city 的对象、stop_reason=tool_use。
模型名由运行配置注入，其余请求保持原结构，不注入采样参数。默认收集排除，
不添加 P0/P1，不进 SPECIFIC_TEST；全轮次生成 HTML+Markdown。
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
_OFFICIAL = "智谱官方 2026-12-23 直连复核（zhipu_official）"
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
    _ZXWL205_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-205 {case['cid']}；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "messages", "path": _MESSAGES_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-205 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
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


@pytest.mark.zxwl_agdc2_205
class TestZxwlAGDC2_205:
    """AGDC2-205：前两个 Anthropic 工具兼容性问题。"""

    def test_01_invalid_properties_schema_accepted(self, api_client, test_logger):
        case = _case(
            "P01", "input_schema.properties 为字符串时仍正常调用工具",
            "2/2 均 HTTP 200；content 含 get_weather tool_use；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "invalid_properties")

    def test_02_nonexistent_tool_choice_ignored(self, api_client, test_logger):
        case = _case(
            "P02", "tool_choice 指向未定义工具名时忽略并正常调用",
            "2/2 均 HTTP 200；忽略 no_such_tool 并调用 get_weather；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "nonexistent_tool")

    def test_03_pm_function_nonexistent_tool_choice_ignored(
            self, api_client, test_logger):
        case = _case(
            "P02-PM", "PM function 变体指向未定义工具名时忽略并正常调用",
            "2/2 均 HTTP 200；忽略 function.nonexistent_tool 并调用 get_weather；stop_reason=tool_use")
        _execute(api_client, test_logger, case, "pm_function_nonexistent")
