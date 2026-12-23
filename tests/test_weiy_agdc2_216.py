"""唯元 AGDC2-216 Responses namespace 工具兼容性复验套件（3 用例）。

客户问题：Responses type="namespace" 工具被网关静默丢弃，200 响应没有
function_call。验收以智谱官方返回形态为准：内嵌函数 name 不带前缀，
独立 namespace 字段保留命名空间。

- R01 非流式：原始 probe_ns.probe_lookup 请求必须返回 function_call，
  name="probe_lookup"、namespace="probe_ns"、arguments.slot="alpha"。
- R02 流式：同一请求逐帧返回，response.completed 中可按 call_id 去重还原
  同一个 function_call，namespace 与参数要求不变。
- R03 混合 tools：namespace 与 calculate 普通 function 同时声明，第一轮
  定向调用 probe_lookup，第二轮定向调用 calculate，分别证明两类工具可用；
  不要求模型在一次响应中同时调用两类工具。

除 model 随运行配置注入外，请求保持客户原始结构，不注入采样参数，不添加
P0/P1，不进 SPECIFIC_TEST。默认收集排除，仅显式 marker/文件/节点执行。
全轮次 recorder 保存原始 JSON/SSE、HTTP、耗时和 function_call，专属
base/weiy_agdc2_216_html_report.py 生成 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_WEIY216_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_OFFICIAL = "智谱官方 Responses namespace 返回形态（客户提供对照证据）"
_NAMESPACE_TOOL = {
    "type": "namespace",
    "name": "probe_ns",
    "description": "Synthetic probe tools.",
    "tools": [{
        "type": "function",
        "name": "probe_lookup",
        "description": "Read the synthetic probe value.",
        "parameters": {
            "type": "object",
            "properties": {"slot": {"type": "string"}},
            "required": ["slot"],
            "additionalProperties": False,
        },
    }],
}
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


def _case(cid: str, title: str, expect: str) -> Dict[str, Any]:
    return {
        "cid": cid,
        "title": title,
        "expect": expect,
        "endpoint": "responses",
        "path": "/v1/responses",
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
            "terminal_event": out.get("terminal_event"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:300],
            "function_calls": out.get("function_calls") or [],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "frames": out.get("frames") or [],
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _headers(api_client: ModelAPIClient) -> Dict[str, str]:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _function_calls_from_output(output: Any) -> List[Dict[str, Any]]:
    if not isinstance(output, list):
        return []
    return [item for item in output
            if isinstance(item, dict) and item.get("type") == "function_call"]


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, [payload],
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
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
        "frames": [],
        "finish": None,
        "done": False,
        "terminal_event": None,
        "error": None,
        "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{case['path']}", json=payload,
            headers=_headers(api_client), timeout=api_client.timeout,
            stream=stream,
        )
        out["status"] = response.status_code
        out["request_id"] = response.headers.get("x-request-id")
        out["text"] = response.text or ""
        out["elapsed"] = time.time() - started
        if not stream:
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["request_id"] = out["request_id"] or data.get("id")
                out["usage"] = data.get("usage") or {}
                out["error"] = data.get("error")
                out["finish"] = data.get("status")
                out["function_calls"] = _function_calls_from_output(data.get("output"))
                for item in data.get("output") or []:
                    if not isinstance(item, dict):
                        continue
                    for block in item.get("content") or []:
                        if isinstance(block, dict) and block.get("type") == "output_text":
                            out["content"] += str(block.get("text") or "")
        else:
            for line in out["text"].splitlines():
                if not line.startswith("data:"):
                    continue
                data_text = line[5:].strip()
                if data_text == "[DONE]":
                    out["done"] = True
                    out["terminal_event"] = "[DONE]"
                    continue
                try:
                    frame = json.loads(data_text)
                except (TypeError, ValueError):
                    continue
                if not isinstance(frame, dict):
                    continue
                out["frames"].append(frame)
                event = frame.get("type")
                if event == "response.completed":
                    out["done"] = True
                    out["terminal_event"] = "response.completed"
                    completed = frame.get("response") or {}
                    out["data"] = completed
                    out["request_id"] = out["request_id"] or completed.get("id")
                    out["usage"] = completed.get("usage") or out["usage"]
                    out["finish"] = completed.get("status")
                    out["function_calls"].extend(
                        _function_calls_from_output(completed.get("output")))
                if event in ("response.output_item.added", "response.output_item.done"):
                    item = frame.get("item") or {}
                    if item.get("type") == "function_call":
                        out["function_calls"].append(item)
                if event == "response.output_text.delta":
                    out["content"] += str(frame.get("delta") or "")
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                if frame.get("error") is not None:
                    out["error"] = frame["error"]
            unique = {}
            for call in out["function_calls"]:
                key = (call.get("call_id") or call.get("id")
                       or (call.get("name"), call.get("arguments")))
                unique[key] = call
            out["function_calls"] = list(unique.values())
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
        out["elapsed"] = time.time() - started
    if not stream:
        out["done"] = out["status"] == 200
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _WEIY216_RECORDER.append({
        "cid": case["cid"],
        "title": case["title"],
        "ref": f"AGDC2-216 {case['cid']}；{_OFFICIAL}",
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
        test_logger.info("AGDC2-216 验证失败（软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _namespace_payload(api_client: ModelAPIClient, stream: bool) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "input": "Call the tool probe_ns.probe_lookup with slot=\"alpha\" and report the value.",
        "max_output_tokens": 1000,
        "stream": stream,
        "tools": [copy.deepcopy(_NAMESPACE_TOOL)],
    }


def _mixed_payload(api_client: ModelAPIClient, prompt: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "input": prompt,
        "max_output_tokens": 1000,
        "stream": False,
        "tools": [copy.deepcopy(_NAMESPACE_TOOL), copy.deepcopy(_CALCULATE_TOOL)],
    }


def _validate_namespace_call(result: Dict[str, Any], cid: str,
                             failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{cid}] HTTP {result.get('status')}（应 200），"
                        f"响应={result.get('text', '')[:400]!r}")
        return
    if not result.get("done"):
        failures.append(f"[{cid}] 响应未正常完成")
    data = result.get("data") or {}
    if data.get("status") != "completed":
        failures.append(f"[{cid}] status={data.get('status')!r}（应为 completed）")
    calls = result.get("function_calls") or []
    if len(calls) != 1:
        failures.append(f"[{cid}] 应恰好返回一个 namespace function_call，实际={calls!r}")
        return
    call = calls[0]
    if call.get("type") != "function_call":
        failures.append(f"[{cid}] 工具条目 type={call.get('type')!r}（应为 function_call）")
    if call.get("name") != "probe_lookup":
        failures.append(f"[{cid}] name={call.get('name')!r}（应为不带前缀的 probe_lookup）")
    if call.get("namespace") != "probe_ns":
        failures.append(f"[{cid}] 独立 namespace={call.get('namespace')!r}（应为 probe_ns）")
    try:
        arguments = json.loads(call.get("arguments") or "")
    except (TypeError, ValueError):
        arguments = None
    if not isinstance(arguments, dict) or arguments.get("slot") != "alpha":
        failures.append(f"[{cid}] arguments.slot 应为 alpha，实际={call.get('arguments')!r}")


def _validate_ordinary_call(result: Dict[str, Any], failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[R03 普通function] HTTP {result.get('status')}（应 200）")
        return
    data = result.get("data") or {}
    if data.get("status") != "completed":
        failures.append(f"[R03 普通function] status={data.get('status')!r}（应为 completed）")
    calls = result.get("function_calls") or []
    if len(calls) != 1:
        failures.append(f"[R03 普通function] 应恰好一个普通 function_call，实际={calls!r}")
        return
    call = calls[0]
    if call.get("type") != "function_call":
        failures.append(f"[R03 普通function] type={call.get('type')!r}（应为 function_call）")
    if call.get("name") != "calculate":
        failures.append(f"[R03 普通function] name={call.get('name')!r}（应为 calculate）")
    try:
        arguments = json.loads(call.get("arguments") or "")
    except (TypeError, ValueError):
        arguments = None
    expression = arguments.get("expression") if isinstance(arguments, dict) else None
    normalized = "".join(expression.split()) if isinstance(expression, str) else ""
    if normalized not in {"23*47", "23×47", "23x47", "23X47"}:
        failures.append(f"[R03 普通function] expression 应为 23*47，实际={call.get('arguments')!r}")


@pytest.mark.weiy_agdc2_216
class TestWeiyAGDC2_216:
    """AGDC2-216：Responses namespace 工具可见性与返回形态。"""

    def test_01_namespace_nonstream_function_call(self, api_client, test_logger):
        case = _case(
            "R01", "Responses 非流式 namespace 工具可见并返回 function_call",
            "HTTP 200；name=probe_lookup、独立 namespace=probe_ns、slot=alpha；name 不带前缀")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R01 Responses 非流式 namespace"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _namespace_payload(api_client, False), False)
        failures: List[str] = []
        _validate_namespace_call(result, "R01", failures)
        _finish(case, failures, test_logger)

    def test_02_namespace_stream_function_call(self, api_client, test_logger):
        case = _case(
            "R02", "Responses 流式 namespace 工具可见并返回 function_call",
            "HTTP 200+response.completed；去重后 name=probe_lookup、namespace=probe_ns、slot=alpha")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "R02 Responses 流式 namespace"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _namespace_payload(api_client, True), True)
        failures: List[str] = []
        _validate_namespace_call(result, "R02", failures)
        _finish(case, failures, test_logger)

    def test_03_mixed_namespace_and_ordinary_function(self, api_client, test_logger):
        case = _case(
            "R03", "Responses namespace 与普通 function 混合 tools 均可用",
            "同一混合 tools 列表：第一轮 probe_lookup+namespace=probe_ns；第二轮 calculate(23*47)")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        failures: List[str] = []
        _CURRENT_SCENE = "R03 混合 tools 第1轮 namespace 定向调用"
        _CURRENT_LOGGER = test_logger
        first = _post(api_client, case, _mixed_payload(
            api_client,
            "Call the tool probe_ns.probe_lookup with slot=\"alpha\" and report the value.",
        ), False)
        _validate_namespace_call(first, "R03 namespace", failures)

        _CURRENT_SCENE = "R03 混合 tools 第2轮普通 function 定向调用"
        second = _post(api_client, case, _mixed_payload(
            api_client,
            "Call the tool calculate with expression=\"23 * 47\" and report the value.",
        ), False)
        _validate_ordinary_call(second, failures)
        _finish(case, failures, test_logger)
