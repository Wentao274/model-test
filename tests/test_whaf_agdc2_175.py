"""武汉阿尔法 AGDC2-175 接口整改与复验套件（19 用例，不含缓存 TTL）。

来源：ones工单/武汉阿尔法/AGDC2-175/261211 整改与复验报告.html。
JZ-07 及其全部缓存写入、复用、5m/1h 到期探针均按要求排除。

覆盖全部非 TTL 问题与场景：
- W01 / JZ-02：Responses 动态工具三轮真实历史闭环。第 1 轮 ACK；第 2 轮
  additional_tools 必须产生恰好一次 record_probe，参数严格为
  location.city=Beijing、count=0、enabled=false；第 3 轮回传同一 call_id
  的本地真实 receipt，正文仅 receipt且无新工具调用。不得照抄旧响应 ID。
- W02-W05 / JZ-03：Responses/Messages 非整数预算、Messages 缺省预算及
  Responses Schema 类型错误，均 400 并定位正式字段；Messages 保留原生
  type=error 错误信封。
- W06-W12 / JZ-04：五条停止序列接受、单条真实匹配、仅第五条匹配及其 SSE
  终态、六条拒绝、33 UTF-8 字节拒绝、恰好 32 字节接受。
- W13-W14 / JZ-05：Chat 动态工具声明与 content 互斥应 400；省略 content
  的合法声明应返回 200。Chat 原用例不以 error.type 为门禁。
- W15-W17 / JZ-06：Responses 公网图片和 Chat SVG 均在入口 400 并定位字段；
  Chat 公网图片仅作非门禁观测，不预设状态码。
- W18-W19 / JZ-08：thinking.type=disabled 与 reasoning_effort=medium 均
  仅作非门禁观测，记录实际 HTTP、正文、错误和 usage，不擅自设 400 契约。

报告：全轮次 recorder 保存请求、完整原始 JSON/SSE 响应、HTTP、耗时、
预期与失败原因；base/whaf_agdc2_175_html_report.py 生成专属 HTML+MD。
默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_WHAF175_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_RECEIPT = "LOCAL-PROBE-RECEIPT"
_STOP = "<END_NATIVE>"

_PATHS = {
    "chat": "/v1/chat/completions",
    "responses": "/v1/responses",
    "messages": "/v1/messages",
}

_RESPONSE_TOOL = {
    "type": "function",
    "name": "record_probe",
    "description": "Record exactly location.city=Beijing, count=0, enabled=false; return the local receipt.",
    "parameters": {
        "type": "object",
        "properties": {
            "location": {
                "type": "object",
                "properties": {"city": {"type": "string", "enum": ["Beijing"]}},
                "required": ["city"], "additionalProperties": False,
            },
            "count": {"type": "integer", "enum": [0]},
            "enabled": {"type": "boolean", "enum": [False]},
        },
        "required": ["location", "count", "enabled"],
        "additionalProperties": False,
    },
    "strict": True,
}

_CHAT_TOOL = {
    "type": "function",
    "function": {
        "name": "record_probe",
        "description": "Record the exact supplied probe; never infer missing data.",
        "strict": True,
        "parameters": copy.deepcopy(_RESPONSE_TOOL["parameters"]),
    },
}


# ---------------------------------------------------------------- 请求与录制


def _case(cid: str, endpoint: str, rule: str, title: str) -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": rule, "title": title}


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
            "event_types": out.get("event_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "stop_reason": out.get("stop_reason"),
            "stop_sequence": out.get("stop_sequence"),
            "function_calls": out.get("function_calls"),
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _function_calls(response: Dict[str, Any]) -> List[Dict[str, Any]]:
    calls = []
    for item in response.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "function_call":
            calls.append(item)
    return calls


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
               "error": str(exc), "function_calls": [], "event_types": []}
        _append_round(case, payload, out, stream)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None,
        "stop_reason": None, "stop_sequence": None,
        "function_calls": [], "event_types": [], "completed_response": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        out["stop_reason"] = data.get("stop_reason")
        out["stop_sequence"] = data.get("stop_sequence")
        if case["endpoint"] == "chat":
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
        elif case["endpoint"] == "responses":
            out["finish"] = data.get("status")
            out["function_calls"] = _function_calls(data)
            for item in data.get("output") or []:
                for block in item.get("content") or []:
                    if block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")
        else:
            out["finish"] = data.get("stop_reason")
            for block in data.get("content") or []:
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")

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
            usage = frame.get("usage")
            if isinstance(usage, dict):
                out["usage"].update(usage)
            if case["endpoint"] == "responses":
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
                    out["function_calls"].extend(_function_calls(response))
                    if not out["content"]:
                        for item in response.get("output") or []:
                            for block in item.get("content") or []:
                                if block.get("type") == "output_text":
                                    out["content"] += str(block.get("text") or "")
            elif case["endpoint"] == "messages":
                if event_type == "content_block_delta":
                    delta = frame.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        out["content"] += str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        out["reasoning"] += str(delta.get("thinking") or "")
                elif event_type == "message_delta":
                    delta = frame.get("delta") or {}
                    out["stop_reason"] = delta.get("stop_reason")
                    out["stop_sequence"] = delta.get("stop_sequence")
                    out["finish"] = out["stop_reason"]
                    if isinstance(frame.get("usage"), dict):
                        out["usage"].update(frame["usage"])
                elif event_type == "message_stop":
                    out["done"] = True
            else:
                choices = frame.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choices[0].get("finish_reason"):
                        out["finish"] = choices[0]["finish_reason"]
    if out["function_calls"]:
        unique = {}
        for call in out["function_calls"]:
            unique[call.get("call_id") or id(call)] = call
        out["function_calls"] = list(unique.values())
    _append_round(case, payload, out, stream)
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


def _valid_usage(usage: Dict[str, Any]) -> bool:
    if not isinstance(usage, dict):
        return False
    keys = ("input_tokens", "output_tokens", "total_tokens")
    alternate = ("prompt_tokens", "completion_tokens", "total_tokens")
    return any(all(isinstance(usage.get(key), int) and not isinstance(usage.get(key), bool)
                   and usage[key] >= 0 for key in names)
               for names in (keys, alternate))


def _finish(case: Dict[str, Any], expect: str, failures: List[str],
            test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _WHAF175_RECORDER.append({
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


# ---------------------------------------------------------------- 通用断言


def _run_error_case(api_client: ModelAPIClient, test_logger, cid: str,
                    endpoint: str, rule: str, title: str,
                    payload: Dict[str, Any], message_parts: List[str],
                    error_type: Optional[str] = None,
                    top_type: Optional[str] = None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(cid, endpoint, rule, title)
    _CURRENT_SCENE = f"{cid} {title}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, False)
    failures: List[str] = []
    if result["status"] != 400:
        failures.append(f"[{cid}] HTTP {result['status']}（应 400），"
                        f"响应截400={result['text'][:400]!r}")
    data = result.get("json") or {}
    error = data.get("error") if isinstance(data, dict) else None
    actual_type = (error or {}).get("type") if isinstance(error, dict) else None
    if error_type and actual_type != error_type:
        failures.append(f"[{cid}] error.type={actual_type!r}（应 {error_type!r}）")
    if top_type and data.get("type") != top_type:
        failures.append(f"[{cid}] 顶层 type={data.get('type')!r}（应 {top_type!r}）")
    message = _error_message(result)
    for part in message_parts:
        if part not in message:
            failures.append(f"[{cid}] 错误信息未定位 {part!r}，实际={message[:500]!r}")
    expect = f"HTTP 400；错误信息定位 {' / '.join(message_parts)}"
    if error_type:
        expect += f"；error.type={error_type}"
    if top_type:
        expect += f"；顶层 type={top_type}"
    _finish(case, expect, failures, test_logger)


def _run_observation_case(api_client: ModelAPIClient, test_logger, cid: str,
                          title: str, payload: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(cid, "chat", "非门禁观测", title)
    _CURRENT_SCENE = f"{cid} {title}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, False)
    failures = ([] if result["status"] is not None else
                [f"[{cid}] 未获得可观测 HTTP 响应：{result['text'][:300]}"])
    expect = "仅观测，不预设 HTTP 状态或参数有效性；记录实际响应，不作为发布门禁"
    _finish(case, expect, failures, test_logger)


def _run_messages_positive(api_client: ModelAPIClient, test_logger, cid: str,
                           title: str, payload: Dict[str, Any], stream: bool,
                           expected_content: str, expected_stop: Optional[str]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(cid, "messages", "JZ-04 停止序列", title)
    _CURRENT_SCENE = f"{cid} {title}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, stream)
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    if result["content"] != expected_content:
        failures.append(f"[{cid}] 正文={result['content']!r}（应 {expected_content!r}）")
    if result.get("stop_reason") != "end_turn":
        failures.append(f"[{cid}] stop_reason={result.get('stop_reason')!r}（应 end_turn）")
    if result.get("stop_sequence") != expected_stop:
        failures.append(f"[{cid}] stop_sequence={result.get('stop_sequence')!r}"
                        f"（应 {expected_stop!r}）")
    if not _valid_usage(result.get("usage") or {}):
        failures.append(f"[{cid}] usage 不完整：{result.get('usage')!r}")
    if stream and not result.get("done"):
        failures.append(f"[{cid}] 未收到 message_stop")
    expect = (f"HTTP 200；正文={expected_content}；stop_reason=end_turn；"
              f"stop_sequence={expected_stop!r}；有效 usage")
    if stream:
        expect += "；收到 message_stop"
    _finish(case, expect, failures, test_logger)


# ---------------------------------------------------------------- JZ-02 动态工具


def _round1_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {
        "model": api_client.model_name, "stream": False,
        "input": [{"role": "user", "content": "We will introduce a local tool in a later turn. Reply exactly ACK."}],
        "max_output_tokens": 16384, "reasoning": {"effort": "low"},
    }


def _dynamic_input(round1: Dict[str, Any], round2: Optional[List[Any]] = None) -> List[Any]:
    base = [{"role": "user", "content": "We will introduce a local tool in a later turn. Reply exactly ACK."}]
    base.extend(copy.deepcopy(round1.get("output") or []))
    base.append({"type": "additional_tools", "role": "developer",
                 "tools": [copy.deepcopy(_RESPONSE_TOOL)]})
    base.append({"role": "user", "content": "Call record_probe exactly once with location.city=Beijing, count=0, enabled=false. After its actual result arrives, return only its receipt. Never fabricate a receipt or call again after the result."})
    if round2 is not None:
        base.extend(round2)
    return base


def _run_dynamic_tool_case(api_client: ModelAPIClient, test_logger) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case("W01", "responses", "JZ-02 Responses 动态工具",
                 "additional_tools 在真实历史中完成三轮工具闭环")
    failures: List[str] = []
    _CURRENT_SCENE = "W01 第1轮 ACK"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, _round1_payload(api_client), False)
    if first["status"] != 200:
        failures.append(f"[W01 第1轮] HTTP {first['status']}（应 200）")
    if first["content"].strip() != "ACK":
        failures.append(f"[W01 第1轮] 正文={first['content']!r}（应 ACK）")
    first_data = first.get("json") or {}
    if not first_data.get("output"):
        failures.append("[W01 第1轮] 缺少实际 output，无法回填真实历史")

    second_payload = {
        "model": api_client.model_name, "stream": True,
        "input": _dynamic_input(first_data),
        "max_output_tokens": 16384, "reasoning": {"effort": "low"},
        "tool_choice": "auto",
    }
    second: Dict[str, Any] = {}
    if not failures:
        _CURRENT_SCENE = "W01 第2轮 additional_tools 调用"
        second = _post(api_client, case, second_payload, True)
        if second["status"] != 200:
            failures.append(f"[W01 第2轮] HTTP {second['status']}（应 200）")
        if not second.get("done"):
            failures.append("[W01 第2轮] 未完成 response.completed")
        calls = second.get("function_calls") or []
        if len(calls) != 1 or calls[0].get("name") != "record_probe":
            failures.append(f"[W01 第2轮] 应恰好一次 record_probe，实际={calls!r}")
            calls = []
        if not _valid_usage(second.get("usage") or {}):
            failures.append(f"[W01 第2轮] usage 无效：{second.get('usage')!r}")
        call = calls[0] if calls else None
        expected_args = {"location": {"city": "Beijing"}, "count": 0, "enabled": False}
        if call is not None:
            try:
                args = json.loads(call.get("arguments") or "")
            except (TypeError, ValueError) as exc:
                failures.append(f"[W01 第2轮] arguments 非 JSON：{exc}")
                args = None
            if args != expected_args:
                failures.append(f"[W01 第2轮] arguments={args!r}（应 {expected_args!r}）")
            if not call.get("call_id"):
                failures.append("[W01 第2轮] call_id 为空")
    if failures:
        _finish(case, "三轮真实历史工具闭环；第2轮失败时不伪造第3轮", failures, test_logger)
        return

    output = json.dumps({"receipt": _RECEIPT}, ensure_ascii=False)
    third_input = _dynamic_input(first_data, [copy.deepcopy(call), {
        "type": "function_call_output", "call_id": call["call_id"], "output": output,
    }])
    third_payload = dict(second_payload, input=third_input)
    _CURRENT_SCENE = "W01 第3轮 function_call_output 闭环"
    third = _post(api_client, case, third_payload, True)
    if third["status"] != 200:
        failures.append(f"[W01 第3轮] HTTP {third['status']}（应 200）")
    if not third.get("done"):
        failures.append("[W01 第3轮] 未完成 response.completed")
    if third["content"].strip() != _RECEIPT:
        failures.append(f"[W01 第3轮] 正文={third['content']!r}（应仅 {_RECEIPT}）")
    if third.get("function_calls"):
        failures.append(f"[W01 第3轮] 不应再次调用工具，实际={third['function_calls']!r}")
    if not _valid_usage(third.get("usage") or {}):
        failures.append(f"[W01 第3轮] usage 无效：{third.get('usage')!r}")
    _finish(case, "第1轮 ACK；第2轮 record_probe 精确参数；第3轮同一 call_id 返回本地 receipt", failures, test_logger)


# ---------------------------------------------------------------- 各场景入口


@pytest.mark.whaf_agdc2_175
class TestWhafAGDC2_175:
    """AGDC2-175：全部非缓存 TTL 场景，观测项不作为发布门禁。"""

    def test_01_responses_dynamic_history(self, api_client, test_logger):
        _run_dynamic_tool_case(api_client, test_logger)

    def test_02_responses_reject_budget_type(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W02", "responses", "JZ-03 输出预算类型",
                        "max_output_tokens=1.5 应 400",
                        {"stream": False, "input": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "max_output_tokens": 1.5, "reasoning": {"effort": "low"}},
                        ["max_output_tokens"], "invalid_request_error")

    def test_03_responses_reject_schema(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W03", "responses", "JZ-03 Schema 类型",
                        "Responses 非对象 schema 应 400",
                        {"stream": False, "input": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "max_output_tokens": 16384, "reasoning": {"effort": "low"},
                         "text": {"format": {"type": "json_schema", "name": "native_person",
                                             "schema": "not-a-schema-object", "strict": True}}},
                        ["text.format.schema"], "invalid_request_error")

    def test_04_messages_reject_budget_type(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W04", "messages", "JZ-03 Messages 预算类型",
                        "Messages max_tokens=1.5 应 400",
                        {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "max_tokens": 1.5, "output_config": {"effort": "low"}},
                        ["max_tokens"], "invalid_request_error", "error")

    def test_05_messages_reject_budget_missing(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W05", "messages", "JZ-03 Messages 缺省预算",
                        "Messages 缺省 max_tokens 应 400",
                        {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "output_config": {"effort": "low"}},
                        ["max_tokens"], "invalid_request_error", "error")

    def test_06_messages_stop_count_boundary(self, api_client, test_logger):
        _run_messages_positive(api_client, test_logger, "W06", "五条停止序列应接受",
                               {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                                "max_tokens": 16384, "output_config": {"effort": "low"},
                                "stop_sequences": ["UNMATCHED_A", "UNMATCHED_B", "UNMATCHED_C", "UNMATCHED_D", "UNMATCHED_E"]},
                               False, "NATIVE42", None)

    def test_07_messages_stop_sequence(self, api_client, test_logger):
        _run_messages_positive(api_client, test_logger, "W07", "单条停止序列真实匹配",
                               {"stream": False, "messages": [{"role": "user", "content": "Copy exactly this text, with no quotes and no extra whitespace: ALPHA<END_NATIVE>OMEGA"}],
                                "max_tokens": 16384, "output_config": {"effort": "low"},
                                "stop_sequences": [_STOP]}, False, "ALPHA", _STOP)

    def test_08_messages_stop_fifth_sequence(self, api_client, test_logger):
        _run_messages_positive(api_client, test_logger, "W08", "仅第五条停止序列匹配",
                               {"stream": False, "messages": [{"role": "user", "content": "Copy exactly this text, with no quotes and no extra whitespace: ALPHA<END_NATIVE>OMEGA"}],
                                "max_tokens": 16384, "output_config": {"effort": "low"},
                                "stop_sequences": ["UNMATCHED_A", "UNMATCHED_B", "UNMATCHED_C", "UNMATCHED_D", _STOP]},
                               False, "ALPHA", _STOP)

    def test_09_messages_stop_fifth_sequence_stream(self, api_client, test_logger):
        _run_messages_positive(api_client, test_logger, "W09", "仅第五条匹配的 SSE 终态元数据",
                               {"stream": True, "messages": [{"role": "user", "content": "Copy exactly this text, with no quotes and no extra whitespace: ALPHA<END_NATIVE>OMEGA"}],
                                "max_tokens": 16384, "output_config": {"effort": "low"},
                                "stop_sequences": ["UNMATCHED_A", "UNMATCHED_B", "UNMATCHED_C", "UNMATCHED_D", _STOP]},
                               True, "ALPHA", _STOP)

    def test_10_messages_stop_six_rejected(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W10", "messages", "JZ-04 停止序列上限",
                        "六条停止序列应 400",
                        {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "max_tokens": 16384, "output_config": {"effort": "low"},
                         "stop_sequences": ["A", "B", "C", "D", "E", "F"]},
                        ["stop"], "invalid_request_error", "error")

    def test_11_messages_stop_33_bytes_rejected(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W11", "messages", "JZ-04 停止序列字节上限",
                        "33 UTF-8 字节停止序列应 400",
                        {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                         "max_tokens": 16384, "output_config": {"effort": "low"},
                         "stop_sequences": ["X" * 33]}, ["stop"], "invalid_request_error", "error")

    def test_12_messages_stop_32_bytes_accepted(self, api_client, test_logger):
        _run_messages_positive(api_client, test_logger, "W12", "恰好 32 字节停止序列应接受",
                               {"stream": False, "messages": [{"role": "user", "content": "Reply exactly NATIVE42."}],
                                "max_tokens": 16384, "output_config": {"effort": "low"},
                                "stop_sequences": ["X" * 32]}, False, "NATIVE42", None)

    def test_13_chat_reject_dynamic_content(self, api_client, test_logger):
        payload = _chat_dynamic_payload(api_client, include_content=True)
        _run_error_case(api_client, test_logger, "W13", "chat", "JZ-05 动态声明与 content 互斥",
                        "动态工具声明同时携带 content 应 400", payload,
                        ["messages[1].content"])

    def test_14_chat_dynamic_content_omitted(self, api_client, test_logger):
        global _CURRENT_SCENE, _CURRENT_LOGGER
        case = _case("W14", "chat", "JZ-05 合法动态声明", "省略 content 的动态声明应 200")
        _CURRENT_SCENE = "W14 合法动态声明"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_dynamic_payload(api_client, False), False)
        failures = [] if result["status"] == 200 else [f"[W14] HTTP {result['status']}（应 200）"]
        _finish(case, "省略 content 的合法动态声明 HTTP 200", failures, test_logger)

    def test_15_responses_reject_image_url(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W15", "responses", "JZ-06 Responses 公网图片",
                        "Responses 公网 image_url 应 400",
                        {"stream": False, "input": [{"role": "user", "content": [
                            {"type": "input_text", "text": "Describe this image."},
                            {"type": "input_image", "image_url": "https://example.com/native-probe.png"}]}],
                         "max_output_tokens": 16384, "reasoning": {"effort": "low"}},
                        ["input[0].content[1].image_url", "inline data"], "invalid_request_error")

    def test_16_chat_reject_svg(self, api_client, test_logger):
        _run_error_case(api_client, test_logger, "W16", "chat", "JZ-06 Chat SVG",
                        "Chat SVG data URL 应 400",
                        {"stream": False, "messages": [{"role": "user", "content": [
                            {"type": "image_url", "image_url": {"url": "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI4IiBoZWlnaHQ9IjgiPjxyZWN0IHdpZHRoPSI4IiBoZWlnaHQ9IjgiIGZpbGw9InJlZCIvPjwvc3ZnPg=="}},
                            {"type": "text", "text": "What colour is this?"}]}],
                         "max_completion_tokens": 16384, "reasoning_effort": "low"},
                        ["SVG", "messages[0].content[0].image_url.url"])

    def test_17_chat_image_url_observation(self, api_client, test_logger):
        _run_observation_case(api_client, test_logger, "W17", "Chat 公网图片仅观测",
                              {"stream": False, "messages": [{"role": "user", "content": [
                                  {"type": "image_url", "image_url": {"url": "https://interactive-examples.mdn.mozilla.net/media/cc0-images/grapefruit-slice-332-332.jpg"}},
                                  {"type": "text", "text": "What fruit is shown? Answer in one word."}]}],
                               "max_completion_tokens": 16384, "reasoning_effort": "low"})

    def test_18_chat_thinking_disabled_observation(self, api_client, test_logger):
        _run_observation_case(api_client, test_logger, "W18", "thinking.type=disabled 仅观测",
                              {"stream": False, "messages": [{"role": "user", "content": "Compute 17+25. Return only the number, no punctuation."}],
                               "max_completion_tokens": 16384, "reasoning_effort": "low",
                               "thinking": {"type": "disabled"}})

    def test_19_chat_reasoning_effort_medium_observation(self, api_client, test_logger):
        _run_observation_case(api_client, test_logger, "W19", "reasoning_effort=medium 仅观测",
                              {"stream": False, "messages": [{"role": "user", "content": "Say OK."}],
                               "max_completion_tokens": 16384, "reasoning_effort": "medium"})


def _chat_dynamic_payload(api_client: ModelAPIClient, include_content: bool) -> Dict[str, Any]:
    declaration = {"role": "system", "tools": [copy.deepcopy(_CHAT_TOOL)]}
    if include_content:
        declaration["content"] = ""
    return {
        "model": api_client.model_name, "stream": False,
        "messages": [{"role": "user", "content": "Say OK."}, declaration],
        "max_completion_tokens": 16384, "reasoning_effort": "low",
    }
