"""深空数能 AGDC2-112 强制工具、Partial Mode 与 Responses 校验套件（9 节点）。

来源：九章云极_kimi-k3.1_通道问题反馈报告_20261130.md。排除视频输入问题，
完整覆盖其余三个问题及报告验收矩阵：
- S01/S02：Chat 标准 get_weather + required，非流式/流式；
- S03/S04：Chat system.tools 动态 Calculator + required + low，非流式/流式；
- S05/S06：Messages zqx_lookup_receipt + tool_choice={"type":"any"}，非流式/流式；
  六个工具场景各执行 3 轮，要求 HTTP 200、精确合法参数、无 <|close|>/<|sep|>/<|open|>，
  无 length/max_tokens 空转、无 {} 丢参；token 计量字段必须为整数、非负且
  思考量不得超过总量。精确差值仅作软提示：Kimi 官方 2026-12-18 同请求复测
  为 S01/S02=50、S03=51、S04=60、S05/S06=55，证明差值随响应变化，不能硬编码 9。
- S07/S08：partial=true 的 "答案：" 与 "BEGIN:" 前缀，只返回 "7"/"OK" 后缀，
  reasoning_content 为空，reasoning_tokens 为 0 或缺失。
- S09：Responses reasoning.summary="none" 必须 HTTP 400 + invalid_request_error；
  错误文案仅留证不作硬断言。

system.tools 场景报告未附完整原始 JSON，按报告明确的 system 动态 Calculator、
expr 必填、required、low 重建；非流式 max_completion_tokens=8192、流式为 4096，
其余请求字段按报告原值。
model 均由运行环境注入，不注入采样参数。默认收集排除，仅显式 marker/文件/节点执行；
不进 SPECIFIC_TEST，不添加 P0/P1 优先级 marker。

全轮次 recorder 保存请求、完整响应、HTTP、耗时、预期与失败原因，由
base/sksn_agdc2_112_html_report.py 生成专属 HTML+Markdown。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SKSN112_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CONTROL_TOKENS = ("<|close|>", "<|sep|>", "<|open|>")
_PATHS = {"chat": "/v1/chat/completions", "raw_messages": "/v1/messages"}


def _weather_payload(stream: bool) -> Dict[str, Any]:
    payload = {
        "messages": [{"role": "user", "content": "请调用 get_weather 查询北京天气。"}],
        "tools": [{
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "查询城市天气",
                "parameters": {
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                    "additionalProperties": False,
                },
            },
        }],
        "tool_choice": "required",
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _calculator_payload(stream: bool, max_completion_tokens: int = 8192) -> Dict[str, Any]:
    payload = {
        "messages": [
            {"role": "system", "content": "你是数学助手。"},
            {"role": "user", "content": "帮我计算一下 23 * 47 的结果。"},
            {
                "role": "system",
                "tools": [{
                    "type": "function",
                    "function": {
                        "name": "Calculator",
                        "description": "计算器，只支持单个算术表达式的求值",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "expr": {"type": "string", "description": "算术表达式，使用 javascript 语法"},
                            },
                            "required": ["expr"],
                        },
                    },
                }],
            },
        ],
        "tool_choice": "required",
        "reasoning_effort": "low",
        "max_completion_tokens": max_completion_tokens,
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _receipt_payload(stream: bool) -> Dict[str, Any]:
    return {
        "max_tokens": 4096,
        "stream": stream,
        "tools": [{
            "name": "zqx_lookup_receipt",
            "description": "查询指定 key 的回执。最终仅原样回复工具结果中的 receipt，不添加其他文字。",
            "input_schema": {
                "type": "object",
                "properties": {"key": {"type": "string", "enum": ["LCM-42"]}},
                "required": ["key"],
                "additionalProperties": False,
            },
        }],
        "messages": [{
            "role": "user",
            "content": "必须调用 zqx_lookup_receipt，key 为 LCM-42。收到工具结果后只回复 receipt 的值。",
        }],
        "tool_choice": {"type": "any"},
    }


def _tool_case(cid: str, protocol: str, title: str, payload: Dict[str, Any],
               tool_name: str, expected_args: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "cid": cid, "rule": "问题1 强制工具调用解码与解析", "title": title,
        "protocol": protocol, "path": _PATHS[protocol], "payload": payload,
        "tool_name": tool_name, "expected_args": expected_args,
        "observations": [],
        "expect": "连续 3 轮 HTTP 200 + 精确合法参数 + 无控制符/空转/丢参；计量字段为非负整数且思考量≤总量，精确差值仅软提示",
    }


_TOOL_CASES = [
    _tool_case("S01", "chat", "Chat 标准 tools + required 非流式",
               _weather_payload(False), "get_weather", {"city": "北京"}),
    _tool_case("S02", "chat", "Chat 标准 tools + required 流式",
               _weather_payload(True), "get_weather", {"city": "北京"}),
    _tool_case("S03", "chat", "Chat system.tools Calculator + required + low 非流式",
               _calculator_payload(False), "Calculator", {"expr": "23 * 47"}),
    _tool_case("S04", "chat", "Chat system.tools Calculator + required + low 流式",
               _calculator_payload(True, max_completion_tokens=4096), "Calculator", {"expr": "23 * 47"}),
    _tool_case("S05", "raw_messages", "Messages zqx_lookup_receipt + any 非流式",
               _receipt_payload(False), "zqx_lookup_receipt", {"key": "LCM-42"}),
    _tool_case("S06", "raw_messages", "Messages zqx_lookup_receipt + any 流式",
               _receipt_payload(True), "zqx_lookup_receipt", {"key": "LCM-42"}),
]
assert len(_TOOL_CASES) == 6


def _merge_chat_tool_call(out: Dict[str, Any], fragment: Dict[str, Any]) -> None:
    calls = out.setdefault("tool_calls", [])
    index = fragment.get("index")
    if not isinstance(index, int):
        index = max(0, len(calls) - 1)
    while len(calls) <= index:
        calls.append({"index": len(calls), "type": "function",
                      "function": {"name": "", "arguments": ""}})
    target = calls[index]
    for key in ("id", "type"):
        if fragment.get(key) is not None:
            target[key] = fragment[key]
    function = fragment.get("function") or {}
    target_function = target.setdefault("function", {"name": "", "arguments": ""})
    if function.get("name"):
        target_function["name"] = function["name"]
    if function.get("arguments") is not None:
        target_function["arguments"] = str(target_function.get("arguments") or "") + str(function["arguments"])


def _merge_usage(out: Dict[str, Any], frame: Dict[str, Any]) -> None:
    """根级 usage 优先；缺失/空值时回退 choices[].usage，根级不被覆盖。"""
    root_usage = frame.get("usage")
    if isinstance(root_usage, dict) and root_usage:
        out["usage"].update(root_usage)
        out["usage_source"] = "root"
        return
    if out.get("usage_source") == "root":
        return
    for choice in frame.get("choices") or []:
        if not isinstance(choice, dict):
            continue
        choice_usage = choice.get("usage")
        if isinstance(choice_usage, dict) and choice_usage:
            out["usage"].update(choice_usage)
            out["usage_source"] = "choices"
            return


def _consume_chat_json(out: Dict[str, Any], data: Any) -> None:
    if not isinstance(data, dict):
        return
    out["json"] = data
    out["usage"] = data.get("usage") or {}
    choices = data.get("choices") or []
    if choices and isinstance(choices[0], dict):
        choice = choices[0]
        message = choice.get("message") or {}
        out["content"] = str(message.get("content") or "")
        out["reasoning"] = str(message.get("reasoning_content") or "")
        out["finish"] = choice.get("finish_reason")
        out["tool_calls"] = copy.deepcopy(message.get("tool_calls") or [])


def _consume_messages_json(out: Dict[str, Any], data: Any) -> None:
    if not isinstance(data, dict):
        return
    out["json"] = data
    out["usage"] = data.get("usage") or {}
    out["finish"] = data.get("stop_reason")
    for block in data.get("content") or []:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "text":
            out["content"] += str(block.get("text") or "")
        elif block_type == "thinking":
            out["reasoning"] += str(block.get("thinking") or "")
        elif block_type == "tool_use":
            out["tool_uses"].append(copy.deepcopy(block))


def _consume_stream(out: Dict[str, Any], protocol: str, text: str) -> None:
    tool_parts: Dict[int, Dict[str, Any]] = {}
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if raw == "[DONE]":
            out["done"] = True
            continue
        try:
            frame = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(frame, dict):
            continue
        out["json"] = frame
        _merge_usage(out, frame)
        if protocol == "chat":
            for choice in frame.get("choices") or []:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta") or {}
                out["content"] += str(delta.get("content") or "")
                out["reasoning"] += str(delta.get("reasoning_content") or "")
                if choice.get("finish_reason"):
                    out["finish"] = choice["finish_reason"]
                for fragment in delta.get("tool_calls") or []:
                    if isinstance(fragment, dict):
                        _merge_chat_tool_call(out, fragment)
            continue
        event_type = frame.get("type")
        if event_type == "content_block_start":
            index = frame.get("index", 0)
            block = frame.get("content_block") or {}
            tool_parts[index] = {
                "id": block.get("id"), "name": block.get("name"),
                "type": block.get("type"), "input": block.get("input"),
                "partial_json": "",
            }
        elif event_type == "content_block_delta":
            index = frame.get("index", 0)
            delta = frame.get("delta") or {}
            delta_type = delta.get("type")
            if delta_type == "text_delta":
                out["content"] += str(delta.get("text") or "")
            elif delta_type == "thinking_delta":
                out["reasoning"] += str(delta.get("thinking") or "")
            elif delta_type == "input_json_delta":
                part = tool_parts.setdefault(index, {"partial_json": ""})
                part["partial_json"] = str(part.get("partial_json") or "") + str(delta.get("partial_json") or "")
        elif event_type == "message_delta":
            out["finish"] = (frame.get("delta") or {}).get("stop_reason") or out["finish"]
        elif event_type == "message_stop":
            out["done"] = True
    if protocol == "raw_messages":
        for index in sorted(tool_parts):
            part = tool_parts[index]
            partial = part.pop("partial_json", "")
            if partial:
                try:
                    part["input"] = json.loads(partial)
                except (TypeError, ValueError):
                    part["input"] = partial
            if part.get("type") == "tool_use":
                out["tool_uses"].append(part)


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    )
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"), None,
    )
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["protocol"], "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": payload.get("stream") is True,
            "finish": out.get("finish"), "done": out.get("done"),
            "usage": out.get("usage"), "usage_source": out.get("usage_source"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers), "content_type": content_type,
            "request_id": request_id, "error": out.get("error"),
            "tool_calls": out.get("tool_calls") or [],
            "tool_uses": out.get("tool_uses") or [],
        },
        "status": out.get("status"), "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    protocol = case["protocol"]
    headers = {"Content-Type": "application/json"}
    if protocol == "raw_messages":
        headers.update({"anthropic-version": "2023-06-01", "Authorization": None})
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    else:
        headers["x-api-key"] = None
        if api_client.api_key:
            headers["Authorization"] = f"Bearer {api_client.api_key}"
    stream = payload.get("stream") is True
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE},
    )
    started = time.time()
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream,
        )
        text = response.content.decode("utf-8", errors="replace") if response.content else ""
        status = response.status_code
        response_headers = dict(response.headers)
    except requests.RequestException as exc:
        out = {
            "status": None, "headers": {}, "text": str(exc), "json": None,
            "usage": {}, "content": "", "reasoning": "", "finish": None,
            "tool_calls": [], "tool_uses": [], "done": False,
            "elapsed": time.time() - started, "error": str(exc),
        }
        _append_round(case, payload, out)
        return out
    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "tool_calls": [], "tool_uses": [],
        "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None,
    }
    if stream:
        _consume_stream(out, protocol, text)
        if out["json"] is None and text:
            try:
                data = json.loads(text)
            except (TypeError, ValueError):
                data = None
            if protocol == "chat":
                _consume_chat_json(out, data)
            else:
                _consume_messages_json(out, data)
    else:
        try:
            data = json.loads(text) if text else None
        except (TypeError, ValueError):
            data = None
        if protocol == "chat":
            _consume_chat_json(out, data)
        else:
            _consume_messages_json(out, data)
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], scene: Optional[str] = None) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = scene or f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    body = copy.deepcopy(payload)
    body["model"] = api_client.model_name
    return _post(api_client, case, body)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _SKSN112_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["protocol"], "path": case["path"], "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL", "failures": failures,
        "observations": case.get("observations") or [], "rounds": rounds,
        "endpoint": case["protocol"], "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"), "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-112 断言失败 %s 项:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _check_control_and_usage(result: Dict[str, Any], protocol: str,
                             failures: List[str], tag: str,
                             observations: Optional[List[str]] = None) -> None:
    for token in _CONTROL_TOKENS:
        if token in (result.get("text") or ""):
            failures.append(f"[{tag}] 响应泄露控制符 {token}")
    usage = result.get("usage") or {}
    if protocol == "chat":
        total = usage.get("completion_tokens")
        details = usage.get("completion_tokens_details") or {}
        thinking = details.get("reasoning_tokens")
    else:
        total = usage.get("output_tokens")
        details = usage.get("output_tokens_details") or {}
        thinking = details.get("thinking_tokens")
    if not isinstance(total, int) or isinstance(total, bool) or not isinstance(thinking, int) or isinstance(thinking, bool):
        failures.append(f"[{tag}] token 计量缺失或不是整数: total={total!r}, thinking={thinking!r}")
        return
    if total < 0 or thinking < 0:
        failures.append(f"[{tag}] token 计量不得为负: total={total}, thinking={thinking}")
    elif thinking > total:
        failures.append(f"[{tag}] 思考计量大于总输出，计量异常: total={total}, thinking={thinking}")
    elif total - thinking != 9:
        note = (f"[{tag}] 软提示：token 差值={total - thinking}（历史报告正常值为 9；"
                "Kimi 官方同请求复测也存在 50/51/55/60，仅观察不判）")
        if observations is not None:
            observations.append(note)
        if _CURRENT_LOGGER is not None:
            _CURRENT_LOGGER.warning(note)


def _check_tool_result(case: Dict[str, Any], result: Dict[str, Any],
                       failures: List[str], tag: str) -> None:
    protocol = case["protocol"]
    if result["status"] != 200:
        failures.append(f"[{tag}] HTTP {result['status']}（应 200）")
        return
    if case["payload"].get("stream") and not result.get("done"):
        failures.append(f"[{tag}] 流式响应未正常结束")
    _check_control_and_usage(result, protocol, failures, tag,
                             case.get("observations"))
    if protocol == "chat":
        if result.get("finish") != "tool_calls":
            failures.append(f"[{tag}] finish_reason={result.get('finish')!r}（应 tool_calls，禁止 length）")
        calls = result.get("tool_calls") or []
        if len(calls) != 1:
            failures.append(f"[{tag}] tool_calls 数量={len(calls)}（应恰好 1）")
            return
        function = calls[0].get("function") or {}
        if function.get("name") != case["tool_name"]:
            failures.append(f"[{tag}] 工具名={function.get('name')!r}（应 {case['tool_name']}）")
        try:
            arguments = json.loads(function.get("arguments") or "")
        except (TypeError, ValueError) as exc:
            failures.append(f"[{tag}] arguments 不是合法 JSON: {exc}")
            return
        if arguments != case["expected_args"]:
            failures.append(f"[{tag}] arguments={arguments!r}（应精确为 {case['expected_args']!r}，禁止 {{}} 丢参）")
        return
    if result.get("finish") != "tool_use":
        failures.append(f"[{tag}] stop_reason={result.get('finish')!r}（应 tool_use，禁止 max_tokens）")
    uses = result.get("tool_uses") or []
    if len(uses) != 1:
        failures.append(f"[{tag}] tool_use 数量={len(uses)}（应恰好 1）")
        return
    use = uses[0]
    if use.get("name") != case["tool_name"]:
        failures.append(f"[{tag}] 工具名={use.get('name')!r}（应 {case['tool_name']}）")
    if use.get("input") != case["expected_args"]:
        failures.append(f"[{tag}] tool_use.input={use.get('input')!r}（应精确为 {case['expected_args']!r}，禁止 {{}} 丢参）")


def _partial_case(cid: str, title: str, user: str, prefix: str,
                  suffix: str) -> Dict[str, Any]:
    return {
        "cid": cid, "rule": "问题3 Partial Mode 续写", "title": title,
        "protocol": "chat", "path": _PATHS["chat"],
        "payload": {
            "messages": [
                {"role": "user", "content": user},
                {"role": "assistant", "content": prefix, "partial": True},
            ],
            "stream": False,
            "max_completion_tokens": 8192,
        },
        "suffix": suffix,
        "expect": f"HTTP 200；content 仅为续写后缀 {suffix!r}；无 reasoning_content，reasoning_tokens 为 0 或缺失",
    }


_PARTIAL_CASES = [
    _partial_case("S07", "Partial 数值前缀仅续写 7", "计算3+4，请只输出：答案：7", "答案：", "7"),
    _partial_case("S08", "Partial BEGIN 前缀仅续写 OK", "请只输出BEGIN:OK。", "BEGIN:", "OK"),
]


def _check_partial(case: Dict[str, Any], result: Dict[str, Any],
                   failures: List[str]) -> None:
    cid = case["cid"]
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
        return
    if result.get("content") != case["suffix"]:
        failures.append(f"[{cid}] content={result.get('content')!r}（应仅为 {case['suffix']!r}，不得重复前缀）")
    if result.get("reasoning"):
        failures.append(f"[{cid}] partial=true 仍返回思维链: {result['reasoning'][:200]!r}")
    usage = result.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    reasoning_tokens = details.get("reasoning_tokens")
    if reasoning_tokens not in (None, 0):
        failures.append(f"[{cid}] reasoning_tokens={reasoning_tokens!r}（应 0 或不上报）")


@pytest.mark.sksn_agdc2_112
class TestSksnAGDC2_112:
    """AGDC2-112：三个非视频问题的官方行为复验。"""

    @pytest.mark.parametrize("case", _TOOL_CASES, ids=lambda item: item["cid"])
    def test_01_forced_tool_call_integrity(self, api_client, test_logger, case):
        failures: List[str] = []
        for round_no in range(1, 4):
            result = _run(
                api_client, test_logger, case, case["payload"],
                scene=f"{case['cid']} 第 {round_no}/3 轮",
            )
            _check_tool_result(case, result, failures, f"{case['cid']} 第 {round_no}/3 轮")
        _finish(case, failures, test_logger)

    @pytest.mark.parametrize("case", _PARTIAL_CASES, ids=lambda item: item["cid"])
    def test_02_partial_mode_suffix_only(self, api_client, test_logger, case):
        result = _run(api_client, test_logger, case, case["payload"])
        failures: List[str] = []
        _check_partial(case, result, failures)
        _finish(case, failures, test_logger)

    def test_03_responses_reasoning_summary_none_rejected(self, api_client, test_logger):
        case = {
            "cid": "S09", "rule": "问题4 Responses reasoning.summary 非法枚举",
            "title": "Responses reasoning.summary=none 应 400",
            "protocol": "chat", "path": "/v1/responses",
            "payload": {
                "max_output_tokens": 4096,
                "stream": False,
                "store": False,
                "instructions": "请简洁回答。",
                "input": [{"role": "user", "content": "只回复：好"}],
                "reasoning": {"summary": "none"},
            },
            "expect": "HTTP 400 + error.type/code=invalid_request_error；错误文案仅留证不判",
        }
        result = _run(api_client, test_logger, case, case["payload"])
        failures: List[str] = []
        if result["status"] != 400:
            failures.append(f"[S09] HTTP {result['status']}（官方应 400，200 静默忽略为缺陷）")
        data = result.get("json")
        if not isinstance(data, dict):
            failures.append("[S09] 400 响应不是合法 JSON 对象")
        else:
            error = data.get("error") or {}
            if not isinstance(error, dict):
                failures.append(f"[S09] error 不是对象: {error!r}")
            else:
                if error.get("type") != "invalid_request_error":
                    failures.append(f"[S09] error.type={error.get('type')!r}（应 invalid_request_error）")
                if error.get("code") != "invalid_request_error":
                    failures.append(f"[S09] error.code={error.get('code')!r}（应 invalid_request_error）")
                test_logger.info("[S09] error.message（仅留证不判）: %s", error.get("message"))
        _finish(case, failures, test_logger)
