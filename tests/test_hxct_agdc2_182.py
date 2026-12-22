"""华信创天 AGDC2-182 Responses developer 角色官方行为复验套件（6 用例）。

来源：客户反馈 /v1/responses 支持 developer 角色及 PM 工具组合验收要求。
所有场景于 2026-12-22 使用 Moonshot 官方 kimi-k3.1-pro 同形态实测：

- R01 Responses input developer：HTTP 200、status=completed、正文“收到”。
- R02 Messages 按用户指定采用官方 /anthropic/v1/messages：developer 返回
  HTTP 400 + invalid_request_error（role 'developer' is not allowed），不把
  /v1/messages 的 url.not_found 混作 developer 业务校验。
- R03 Chat Completions developer：与官方一致返回 HTTP 400，不做支持整改。
- R04 Responses developer+tools 默认工具选择：返回一个 calculate function_call。
- R05 Responses 两轮 function_call_output 回填：第二轮正文包含 1081 且不
  再调用工具；第一轮失败时不伪造第二轮调用历史。
- R06 Responses developer+tool_choice=auto：正常返回 calculate function_call。

Responses 工具参数只接受 expression=23*47 的合法 JSON；官方不支持
`tool_choice="required"`，本套件全部使用 auto。请求不注入采样参数，不添加
P0/P1，不进 SPECIFIC_TEST。默认收集排除，仅显式 marker/文件/节点执行。

全轮次 recorder 保存请求、完整原始响应、HTTP、耗时、工具调用和错误体；
base/hxct_agdc2_182_html_report.py 生成 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_HXCT182_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_OFFICIAL = "Moonshot官方2026-12-22实测（api.moonshot.cn/kimi-k3.1-pro）"
_CALCULATE_TOOL = {
    "type": "function",
    "name": "calculate",
    "description": "计算算术表达式",
    "parameters": {
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
}


def _case(cid: str, endpoint: str, title: str, expect: str) -> Dict[str, Any]:
    paths = {
        "responses": "/v1/responses",
        "chat": "/v1/chat/completions",
        "messages": "/anthropic/v1/messages",
    }
    return {
        "cid": cid,
        "endpoint": endpoint,
        "path": paths[endpoint],
        "title": title,
        "expect": expect,
    }


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": case["endpoint"],
        "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "finish": out.get("finish"),
            "done": out.get("done"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:500],
            "function_calls": out.get("function_calls") or [],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _url(case: Dict[str, Any], api_client: ModelAPIClient) -> str:
    # case.path 已含 /v1 或 /anthropic/v1，不能再用含版本段的 api_prefix。
    return f"{api_client.base_url}{case['path']}"


def _headers(case: Dict[str, Any], api_client: ModelAPIClient) -> Dict[str, str]:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None,
        "request_id": None,
        "text": "",
        "data": None,
        "usage": {},
        "content": "",
        "reasoning": "",
        "function_calls": [],
        "finish": None,
        "done": False,
        "error": None,
        "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            _url(case, api_client), json=payload,
            headers=_headers(case, api_client),
            timeout=api_client.timeout,
        )
        out["status"] = response.status_code
        out["request_id"] = response.headers.get("x-request-id")
        out["text"] = response.text or ""
        out["elapsed"] = time.time() - started
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = out["request_id"] or data.get("id")
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            if case["endpoint"] == "responses":
                out["finish"] = data.get("status")
                for item in data.get("output") or []:
                    if not isinstance(item, dict):
                        continue
                    if item.get("type") == "function_call":
                        out["function_calls"].append(item)
                    for block in item.get("content") or []:
                        if isinstance(block, dict) and block.get("type") == "output_text":
                            out["content"] += str(block.get("text") or "")
            elif case["endpoint"] == "chat":
                choices = data.get("choices") or []
                if choices:
                    message = choices[0].get("message") or {}
                    out["content"] = str(message.get("content") or "")
                    out["reasoning"] = str(message.get("reasoning_content") or "")
                    out["finish"] = choices[0].get("finish_reason")
            else:
                out["finish"] = data.get("stop_reason")
                for block in data.get("content") or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text":
                        out["content"] += str(block.get("text") or "")
                    elif block.get("type") == "thinking":
                        out["reasoning"] += str(block.get("thinking") or "")
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
        out["elapsed"] = time.time() - started
    out["done"] = out["status"] == 200
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _HXCT182_RECORDER.append({
        "cid": case["cid"],
        "title": case["title"],
        "ref": f"AGDC2-182 {case['cid']}；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": case["endpoint"],
        "path": case["path"],
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-182 验证失败（软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _developer_input() -> List[Dict[str, str]]:
    return [
        {"role": "developer", "content": "You are a helpful assistant."},
        {"role": "user", "content": "回复两个字：收到"},
    ]


def _tool_input() -> List[Dict[str, str]]:
    return [
        {"role": "developer", "content": "You are a helpful assistant."},
        {"role": "user", "content": "请调用 calculate 工具计算 23 * 47，必须调用工具。"},
    ]


def _responses_tool_payload(api_client: ModelAPIClient,
                            explicit_auto: bool = False) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "reasoning": {"effort": "low"},
        "input": _tool_input(),
        "tools": [copy.deepcopy(_CALCULATE_TOOL)],
        "max_output_tokens": 2048,
    }
    if explicit_auto:
        payload["tool_choice"] = "auto"
    return payload


def _validate_calculate_call(result: Dict[str, Any], cid: str,
                             failures: List[str]) -> Optional[Dict[str, Any]]:
    if result.get("status") != 200:
        failures.append(f"[{cid}] HTTP {result.get('status')}（官方为 200），"
                        f"响应={result.get('text', '')[:400]!r}")
        return None
    data = result.get("data") or {}
    if data.get("status") != "completed":
        failures.append(f"[{cid}] status={data.get('status')!r}（官方为 completed）")
    calls = result.get("function_calls") or []
    if len(calls) != 1:
        failures.append(f"[{cid}] 应恰好返回一个 function_call，实际={calls!r}")
        return None
    call = calls[0]
    if call.get("type") != "function_call":
        failures.append(f"[{cid}] 工具条目 type={call.get('type')!r}（应为 function_call）")
    if call.get("name") != "calculate":
        failures.append(f"[{cid}] 工具名={call.get('name')!r}（应为 calculate）")
    if call.get("status") != "completed":
        failures.append(f"[{cid}] function_call.status={call.get('status')!r}（应为 completed）")
    if not call.get("call_id"):
        failures.append(f"[{cid}] function_call.call_id 为空")
    try:
        arguments = json.loads(call.get("arguments") or "")
    except (TypeError, ValueError):
        arguments = None
    expression = arguments.get("expression") if isinstance(arguments, dict) else None
    normalized = "".join(expression.split()) if isinstance(expression, str) else ""
    if normalized not in {"23*47", "23×47", "23x47", "23X47"}:
        failures.append(f"[{cid}] arguments 应为 expression=23*47，实际={call.get('arguments')!r}")
    return call


def _check_developer_rejection(result: Dict[str, Any], cid: str,
                               failures: List[str], require_body_type: bool) -> None:
    if result.get("status") != 400:
        failures.append(f"[{cid}] HTTP {result.get('status')}（官方为 400），"
                        f"响应={result.get('text', '')[:400]!r}")
        return
    data = result.get("data") or {}
    error = data.get("error") or {}
    if require_body_type and data.get("type") != "error":
        failures.append(f"[{cid}] 顶层 type={data.get('type')!r}（官方为 error）")
    if error.get("type") != "invalid_request_error":
        failures.append(f"[{cid}] error.type={error.get('type')!r}（官方为 invalid_request_error）")
    message = str(error.get("message") or "")
    if "role 'developer' is not allowed" not in message:
        failures.append(f"[{cid}] 错误信息应明确拒绝 developer：{message[:400]!r}")


@pytest.mark.hxct_agdc2_182
class TestHxctAGDC2_182:
    """AGDC2-182：Responses developer 与 Messages/Chat 官方行为对照。"""

    def test_01_responses_developer_accepted(self, api_client, test_logger):
        case = _case(
            "R01", "responses", "Responses input developer 按官方接受",
            "HTTP 200、status=completed、正文=收到；developer 按 system 语义处理")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R01 Responses developer 基础输入"
        _CURRENT_LOGGER = test_logger
        payload = {
            "model": api_client.model_name,
            "reasoning": {"effort": "low"},
            "input": _developer_input(),
        }
        result = _post(api_client, case, payload)
        failures: List[str] = []
        if result.get("status") != 200:
            failures.append(f"[R01] HTTP {result.get('status')}（官方为 200）")
        if (result.get("data") or {}).get("status") != "completed":
            failures.append(f"[R01] status={(result.get('data') or {}).get('status')!r}（应为 completed）")
        if (result.get("content") or "").strip() != "收到":
            failures.append(f"[R01] 正文={result.get('content')!r}（应为收到）")
        _finish(case, failures, test_logger)

    def test_02_messages_developer_rejected_official(self, api_client, test_logger):
        case = _case(
            "R02", "messages", "Messages developer 按官方 anthropic 路径拒绝",
            "HTTP 400、顶层 type=error、invalid_request_error；错误含 role 'developer' is not allowed")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R02 Messages developer 官方 anthropic 路径"
        _CURRENT_LOGGER = test_logger
        payload = {
            "model": api_client.model_name,
            "max_tokens": 2048,
            "output_config": {"effort": "low"},
            "messages": _developer_input(),
        }
        result = _post(api_client, case, payload)
        failures: List[str] = []
        _check_developer_rejection(result, "R02", failures, require_body_type=True)
        _finish(case, failures, test_logger)

    def test_03_chat_developer_rejected_official(self, api_client, test_logger):
        case = _case(
            "R03", "chat", "Chat Completions developer 按官方拒绝",
            "HTTP 400、invalid_request_error；错误含 role 'developer' is not allowed；不做支持整改")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R03 Chat developer 官方拒绝"
        _CURRENT_LOGGER = test_logger
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 2048,
            "reasoning_effort": "low",
            "messages": _developer_input(),
        }
        result = _post(api_client, case, payload)
        failures: List[str] = []
        _check_developer_rejection(result, "R03", failures, require_body_type=False)
        _finish(case, failures, test_logger)

    def test_04_responses_developer_tools_function_call(self, api_client, test_logger):
        case = _case(
            "R04", "responses", "Responses developer+tools 返回 function_call",
            "HTTP 200；恰好一个 completed calculate function_call，arguments.expression=23*47")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R04 Responses developer+tools 默认工具选择"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _responses_tool_payload(api_client))
        failures: List[str] = []
        _validate_calculate_call(result, "R04", failures)
        _finish(case, failures, test_logger)

    def test_05_responses_developer_multiturn_function_output(self, api_client, test_logger):
        case = _case(
            "R05", "responses", "Responses developer 多轮 function_call_output 回填",
            "第一轮 calculate 调用成功；第二轮同一 call_id 回填 1081，正文含 1081 且不再调用工具")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        failures: List[str] = []
        _CURRENT_SCENE = "R05 第1轮 developer+tools 获取 function_call"
        _CURRENT_LOGGER = test_logger
        first = _post(api_client, case, _responses_tool_payload(api_client, explicit_auto=True))
        call = _validate_calculate_call(first, "R05 第1轮", failures)
        if failures or call is None:
            _finish(case, failures, test_logger)
            return
        second_payload = _responses_tool_payload(api_client, explicit_auto=True)
        second_payload["input"] = _tool_input() + [copy.deepcopy(call), {
            "type": "function_call_output",
            "call_id": call["call_id"],
            "output": "1081",
        }]
        _CURRENT_SCENE = "R05 第2轮 function_call_output 回填"
        second = _post(api_client, case, second_payload)
        if second.get("status") != 200:
            failures.append(f"[R05 第2轮] HTTP {second.get('status')}（官方为 200）")
        if (second.get("data") or {}).get("status") != "completed":
            failures.append(f"[R05 第2轮] status={(second.get('data') or {}).get('status')!r}（应为 completed）")
        if "1081" not in (second.get("content") or ""):
            failures.append(f"[R05 第2轮] 正文应包含 1081，实际={second.get('content')!r}")
        if second.get("function_calls"):
            failures.append(f"[R05 第2轮] 回填后不应再次调用工具，实际={second['function_calls']!r}")
        _finish(case, failures, test_logger)

    def test_06_responses_developer_tool_choice_auto(self, api_client, test_logger):
        case = _case(
            "R06", "responses", "Responses developer+tool_choice=auto 正常执行",
            "tool_choice=auto；HTTP 200；恰好一个 completed calculate function_call，expression=23*47")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R06 Responses developer+tool_choice=auto"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _responses_tool_payload(api_client, explicit_auto=True))
        failures: List[str] = []
        _validate_calculate_call(result, "R06", failures)
        _finish(case, failures, test_logger)
