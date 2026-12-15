"""杭州灵通云 AGDC2-158 官方行为对比复验套件（3 用例）。

来源：ones工单/杭州灵通云/AGDC2-158/九章云极_测试结果对比.html。
报告完整给出 RESP-014、HS1E-031、HS1E-048 三组的请求、官方响应、
目标实测与预期。断言只覆盖这些明确行为，不增强也不减弱：

- RESP-014：HTTP 200、status=completed、completed_at/incomplete_details/
  error/tools 键存在；顶层 tools 非空且包含 get_weather，输出中有对应已完成
  function_call。completed_at 仅要求键存在，不附加类型、格式或固定时间值。
- HS1E-031：user 内容块含 thinking 时精确 HTTP 400，不得返回正常 assistant
  message；不要求复刻官方 tokenization failed 文案或 request_id。
- HS1E-048：Messages top_p=0.9 应 HTTP 200 并返回正常 assistant message，
  不得返回 only/allowed 0.95 的采样锁定错误；不添加其他 top_p 数值。

证据边界：结论中的 max_tokens≥1、内容块类型枚举、tool_result.content、
tool_call_id、description 和未知类型校验，以及 top_p=1.0/负值/超界，均缺
具体请求值和原始响应，故不虚构为自动化用例。目标 curl 的模型名与“实际
传参”不一致，模型统一由运行环境注入，不断言报告中的模型名差异。HS1E-048
官方页面与 curl 的 /anthropic 路径也不一致，本套件按目标 /v1/messages 执行。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON、HTTP 和耗时，
由 base/lxy_agdc2_158_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块保持原始请求参数，
不参与全局采样覆盖。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_LXY158_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {"responses": "/v1/responses", "messages": "/v1/messages"}


def _case(cid: str, endpoint: str, title: str, expect: str) -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": "AGDC2-158 官方行为对齐", "title": title, "expect": expect}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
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
        "path": case["path"], "req_body": payload, "auth_style": "bearer",
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") == 200,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "function_calls": out.get("function_calls"),
            "header_count": len(headers), "content_type": content_type,
            "request_id": request_id, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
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
               "elapsed": time.time() - started, "error": str(exc),
               "function_calls": []}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
        "function_calls": [],
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        out["finish"] = data.get("stop_reason") or data.get("status")
        if case["endpoint"] == "responses":
            out["function_calls"] = [
                item for item in data.get("output") or []
                if isinstance(item, dict) and item.get("type") == "function_call"]
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "reasoning":
                    out["reasoning"] += str(item.get("summary") or "")
                for block in item.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")
        else:
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _LXY158_RECORDER.append({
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
         payload: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    return _post(api_client, case, payload)


@pytest.mark.lxy_agdc2_158
class TestLxyAGDC2_158:
    """AGDC2-158：三个有完整证据的官方案例。"""

    def test_resp_014_required_response_fields_and_tools(
            self, api_client: ModelAPIClient, test_logger):
        case = _case(
            "RESP-014", "responses", "Responses completed 响应字段与工具回显",
            "HTTP 200、status=completed；completed_at/incomplete_details/error/tools 键存在；"
            "tools 非空且含 get_weather，输出有已完成调用；不限制 completed_at 类型或时间值")
        payload = {
            "model": api_client.model_name,
            "input": "What's the weather like in San Francisco?",
            "tools": [{
                "type": "function", "name": "get_weather",
                "description": "Get the current weather for a location",
                "parameters": {"type": "object", "properties": {
                    "location": {"type": "string"}},
                               "required": ["location"]},
            }],
            "max_output_tokens": 2048,
        }
        result = _run(api_client, test_logger, case, payload)
        data = result.get("json")
        failures: List[str] = []
        if result["status"] != 200:
            failures.append(f"[RESP-014] HTTP {result['status']}（应 200）")
        if not isinstance(data, dict):
            failures.append("[RESP-014] 响应不是 JSON 对象")
            _finish(case, failures, test_logger)
            return
        if data.get("status") != "completed":
            failures.append(f"[RESP-014] status={data.get('status')!r}（应 'completed'）")
        for key in ("completed_at", "incomplete_details", "error", "tools"):
            if key not in data:
                failures.append(f"[RESP-014] 顶层缺少 {key} 字段")
        tools = data.get("tools")
        if not isinstance(tools, list) or not tools:
            failures.append(f"[RESP-014] 顶层 tools 应为非空数组，实际={tools!r}")
        elif not any(isinstance(tool, dict) and tool.get("name") == "get_weather"
                     for tool in tools):
            failures.append("[RESP-014] 顶层 tools 未包含本次声明的 get_weather")
        calls = result.get("function_calls") or []
        if not any(call.get("name") == "get_weather" and call.get("status") == "completed"
                   for call in calls):
            failures.append("[RESP-014] output 缺少已完成的 get_weather function_call")
        else:
            for call in calls:
                if call.get("name") != "get_weather":
                    continue
                try:
                    arguments = json.loads(call.get("arguments") or "")
                except (TypeError, ValueError) as exc:
                    failures.append(f"[RESP-014] function_call.arguments 非合法 JSON：{exc}")
                    continue
                if not isinstance(arguments, dict) or arguments.get("location") != "San Francisco":
                    failures.append(f"[RESP-014] function_call 地点错误：{arguments!r}")
        _finish(case, failures, test_logger)

    def test_hs1e_031_user_thinking_rejected(
            self, api_client: ModelAPIClient, test_logger):
        case = _case(
            "HS1E-031", "messages", "user 内容块中的 thinking 应被拒绝",
            "精确 HTTP 400；不得返回正常 assistant message；不要求固定错误文案")
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": [
                {"type": "thinking", "thinking": "let me think"},
                {"type": "text", "text": "help"},
            ]}],
            "max_tokens": 32,
        }
        result = _run(api_client, test_logger, case, payload)
        data = result.get("json")
        failures: List[str] = []
        if result["status"] != 400:
            failures.append(f"[HS1E-031] HTTP {result['status']}（官方同类输入应精确 400）")
        if isinstance(data, dict) and data.get("type") == "message" and data.get("role") == "assistant":
            failures.append("[HS1E-031] 非法 user thinking 被接受并返回正常 assistant message")
        _finish(case, failures, test_logger)

    def test_hs1e_048_top_p_09_allowed(
            self, api_client: ModelAPIClient, test_logger):
        case = _case(
            "HS1E-048", "messages", "top_p=0.9 不应被锁定拒绝",
            "HTTP 200 且返回正常 assistant message；不得返回 only/allowed 0.95 采样锁定错误")
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 32,
            "top_p": 0.9,
        }
        result = _run(api_client, test_logger, case, payload)
        data = result.get("json")
        failures: List[str] = []
        if result["status"] != 200:
            failures.append(f"[HS1E-048] HTTP {result['status']}（官方 top_p=0.9 应 200）")
        if not isinstance(data, dict):
            failures.append("[HS1E-048] 响应不是正常 Messages JSON 对象")
        else:
            if data.get("type") != "message" or data.get("role") != "assistant":
                failures.append(f"[HS1E-048] 未返回正常 assistant message：{str(data)[:400]!r}")
            if data.get("error"):
                failures.append(f"[HS1E-048] HTTP 200 仍返回错误对象：{data['error']!r}")
        lowered = result["text"].lower()
        if "allowed: 0.95" in lowered or "only 0.95" in lowered:
            failures.append("[HS1E-048] 仍存在 top_p 仅允许 0.95 的采样锁定错误")
        _finish(case, failures, test_logger)
