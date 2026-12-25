"""共济科技 AGDC2-93 问题 1/4/5/6/7 全场景复验（75 用例，79 轮）。

只按工单 Markdown 与用户确认口径，不调用官方：
- 问题1：原文未明确官方预期，按 Kimi 官方实测：三协议流式均须有
  5m/1h 双 Write 头，冷写5m>0、1h=0；Chat 未传 include_usage 时允许无
  usage 帧，若 body 有写入则须与头一致；Responses 的 completed/incomplete
  均为合法终态并解析 usage；Messages 保持头体写入一致。
- 问题4：Responses 默认/显式 auto 正常调用 get_weather；none/required/
  指定函数/type=required/裸字符串全部 400。
- 问题5：三协议 TTL 仅允许 5m/1h；2m/15m/60m 及其他非法值均 400。
  Messages 四组独立前缀读写中，同档命中且创建为 0，跨档读取必须为 0。
- 问题6：思考开启时 temperature 仅 1 合法，0/0.6/其他值均 400；top_p
  仅 0.95 合法，其余表列值均 400。
- 问题7：Messages 思考请求 usage.output_tokens_details.thinking_tokens
  必须存在、为正整数且不超过 output_tokens。

客户报告明确预期的场景一律按客户口径断言，不因官方行为不同而放宽；
未明确预期的场景才使用 Kimi 官方实测行为作为补充判据。
P4/P5/P6 的不同请求形态均拆为独立 pytest 参数化节点；仅跨档缓存的
“先写后读”两轮保留在同一节点，因为它们是同一测试点的必要连续步骤。
P1 Chat/Responses 不设置输出预算，Messages 按协议必填要求设置 max_tokens=128；
P5 将 Messages 原文 max_tokens=64 按协议
等价映射为 Chat max_completion_tokens=64、Messages max_tokens=64、
Responses max_output_tokens=64，不视作额外添加参数。
非流式场景不额外添加 stream=false；问题6不添加原文未给出的输出预算，
问题7仅按原文保留 max_tokens=512。所有协议请求键集合均以原文为上限。
模型名由运行配置注入，不注入未列采样参数。默认收集排除，不添加 P0/P1，
不进 SPECIFIC_TEST；全轮次生成 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_GJKJ93_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_LOGGER = None
_PATHS = {"chat": "/v1/chat/completions", "responses": "/v1/responses", "messages": "/v1/messages"}
_WRITE_HEADERS = {"5m": "Msh-Usage-Cache-Write-Tokens-5m", "1h": "Msh-Usage-Cache-Write-Tokens-1h"}
_TOOL = {
    "type": "function", "name": "get_weather", "description": "Get weather",
    "parameters": {
        "type": "object", "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
}
_TOOL_VARIANTS = [
    ("默认 auto", None, "tool_auto", 200, False),
    ("显式 auto", "auto", "tool_auto", 200, False),
    ("none", "none", "expect400", 400, False),
    ("required", "required", "expect400", 400, False),
    ("指定 function", {"type": "function", "function": {"name": "get_weather"}}, "expect400", 400, True),
    ("type=required", {"type": "required"}, "expect400", 400, False),
    ("裸字符串 get_weather", "get_weather", "expect400", 400, False),
]
_TOOL_IDS = ["default-auto", "explicit-auto", "none", "required", "function-object", "type-required", "bare-string"]
_TTL_VALUES = [
    ("5m", 200), ("1h", 200), ("2m", 400), ("15m", 400), ("60m", 400),
    ("61m", 400), ("90m", 400), ("24h", 400), ("5M", 400), ("1H", 400),
    ("0m", 400), ("-1m", 400), ("none", 400), ("1d", 400), ("abc", 400), ("", 400),
]
_TTL_PARAMS = [(endpoint, ttl, expected)
               for endpoint in ("chat", "messages", "responses")
               for ttl, expected in _TTL_VALUES]
_TTL_IDS = [f"{endpoint}-{ttl or 'empty'}" for endpoint, ttl, _ in _TTL_PARAMS]


def _long_text(prefix: str, records: int = 160) -> str:
    return prefix + "\n" + "\n".join(
        f"record-{index:03d} | agdc2-93-cache | seq={index:03d} | payload=0123456789abcdef0123"
        for index in range(1, records + 1)
    )


def _cache_payload(api_client: ModelAPIClient, endpoint: str, ttl: str,
                   text: str, stream: bool = False, user: str = "hi",
                   message_budget: bool = False) -> Dict[str, Any]:
    if endpoint == "messages":
        payload = {
            "model": api_client.model_name,
            "system": [{"type": "text", "text": text,
                        "cache_control": {"type": "ephemeral", "ttl": ttl}}],
            "messages": [{"role": "user", "content": user}],
        }
        if stream:
            payload["stream"] = True
        if message_budget:
            payload["max_tokens"] = 64
        return payload
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
    }
    if stream:
        payload["stream"] = True
    if endpoint == "chat":
        payload.update({
            "messages": [{"role": "system", "content": text},
                         {"role": "user", "content": user}],
        })
    else:
        payload.update({
            "input": [{"role": "system", "content": text},
                      {"role": "user", "content": user}],
        })
    if message_budget:
        budget_field = "max_completion_tokens" if endpoint == "chat" else "max_output_tokens"
        payload[budget_field] = 64
    return payload


def _tool_payload(api_client: ModelAPIClient, choice: Any,
                  thinking: bool = False) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "input": [{"role": "user", "content": "调用 get_weather 查询北京天气，只调用一次"}],
        "tools": [copy.deepcopy(_TOOL)],
    }
    if choice is not None:
        payload["tool_choice"] = copy.deepcopy(choice)
    if thinking:
        payload["thinking"] = {"type": "enabled"}
    return payload


def _sampling_payload(api_client: ModelAPIClient, field: str, value: Any) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "有三个连续整数，它们的乘积等于它们的和的6倍，求这三个数。"}],
        "thinking": {"type": "enabled"}, field: value,
    }


def _headers(api_client: ModelAPIClient, endpoint: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if endpoint == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _msh_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in headers.items() if str(key).lower().startswith("msh-")}


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool = False) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or payload.get("input") or [payload],
        {"endpoint": _PATHS[endpoint], "stream": stream, "scene": "AGDC2-93"})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "choices": [], "content": "",
        "function_calls": [], "events": [], "done": False, "error": None,
        "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_PATHS[endpoint]}", json=payload,
            headers=_headers(api_client, endpoint), timeout=api_client.timeout,
            stream=stream)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = response.headers.get("Msh-Request-Id") or response.headers.get("x-request-id")
        if stream and response.status_code == 200:
            lines = []
            for raw in response.iter_lines():
                if raw:
                    lines.append(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(lines)
            for line in lines:
                if not line.startswith("data:"):
                    continue
                data_text = line[5:].strip()
                if data_text == "[DONE]":
                    out["done"] = True
                    out["events"].append("[DONE]")
                    continue
                try:
                    frame = json.loads(data_text)
                except (TypeError, ValueError):
                    continue
                if not isinstance(frame, dict):
                    continue
                event = frame.get("type")
                if event:
                    out["events"].append(event)
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                if endpoint == "responses":
                    if event in ("response.completed", "response.incomplete"):
                        out["done"] = True
                        completed = frame.get("response") or {}
                        out["data"] = completed
                        out["usage"] = completed.get("usage") or out["usage"]
                        out["function_calls"].extend([
                            item for item in completed.get("output") or []
                            if isinstance(item, dict) and item.get("type") == "function_call"])
                    elif event == "response.output_text.delta":
                        out["content"] += str(frame.get("delta") or "")
                elif endpoint == "messages":
                    if event == "message_stop":
                        out["done"] = True
                        out["data"] = frame
                else:
                    for choice in frame.get("choices") or []:
                        delta = choice.get("delta") or {}
                        out["content"] += str(delta.get("content") or "")
        else:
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
                if endpoint == "chat":
                    out["choices"] = data.get("choices") or []
                    if out["choices"]:
                        message = out["choices"][0].get("message") or {}
                        out["content"] = str(message.get("content") or "")
                        out["function_calls"] = message.get("tool_calls") or []
                elif endpoint == "responses":
                    out["function_calls"] = [
                        item for item in data.get("output") or []
                        if isinstance(item, dict) and item.get("type") == "function_call"]
                    for item in data.get("output") or []:
                        for block in (item or {}).get("content") or []:
                            if isinstance(block, dict) and block.get("type") == "output_text":
                                out["content"] += str(block.get("text") or "")
                else:
                    for block in data.get("content") or []:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "text":
                            out["content"] += str(block.get("text") or "")
                        elif block.get("type") == "tool_use":
                            out["function_calls"].append(block)
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    return out


def _int_value(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for key, value in headers.items():
        if str(key).lower() == name.lower():
            return _int_value(value)
    return None


def _body_write(out: Dict[str, Any], endpoint: str, ttl: str = "5m") -> Optional[int]:
    usage = out.get("usage") or {}
    if endpoint == "messages":
        creation = usage.get("cache_creation") or {}
        return _int_value(creation.get(f"ephemeral_{ttl}_input_tokens"))
    key = "prompt_tokens_details" if endpoint == "chat" else "input_tokens_details"
    return _int_value((usage.get(key) or {}).get("cache_write_tokens"))


def _check_write(out: Dict[str, Any], endpoint: str, ttl: str,
                 failures: List[str]) -> None:
    other = "1h" if ttl == "5m" else "5m"
    header = _header_int(out["headers"], _WRITE_HEADERS[ttl])
    other_header = _header_int(out["headers"], _WRITE_HEADERS[other])
    body = _body_write(out, endpoint, ttl)
    if header is None or header <= 0:
        failures.append(f"{_WRITE_HEADERS[ttl]} 应 >0，实际={header!r}")
    if other_header != 0:
        failures.append(f"{_WRITE_HEADERS[other]} 应为 0，实际={other_header!r}")
    if body is None or body <= 0:
        failures.append(f"body {ttl} 缓存写入应 >0，实际={body!r}")
    if header is not None and body is not None and header != body:
        failures.append(f"{ttl} Write 头={header} 与 body 写入={body} 不一致")


def _validate(spec: Dict[str, Any], out: Dict[str, Any]) -> List[str]:
    kind = spec["kind"]
    expected = spec["expected"]
    failures: List[str] = []
    if out.get("status") != expected:
        return [f"HTTP {out.get('status')}（应 {expected}），error={out.get('error')!r}，响应={out.get('text', '')[:400]!r}"]
    if expected == 400:
        data = out.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("error"), dict):
            failures.append(f"400 响应缺少 error 对象：{data!r}")
        elif not str(data["error"].get("message") or "").strip():
            failures.append(f"400 error.message 为空：{data['error']!r}")
        return failures
    if not isinstance(out.get("data"), dict) and not spec.get("stream"):
        failures.append("200 响应不是合法 JSON 对象")
        return failures
    if kind == "expect400":
        return failures
    if kind == "stream_cache":
        if not out.get("done"):
            failures.append(f"流式未正常结束：events={out.get('events')!r}")
        if spec["endpoint"] == "chat":
            # 原文未明确 usage 预期；按官方实测：未传 include_usage 时允许无 usage 帧，
            # 但双 Write 头必须齐全；若服务主动返回 body 写入，则仍须与响应头一致。
            header_5m = _header_int(out["headers"], _WRITE_HEADERS["5m"])
            header_1h = _header_int(out["headers"], _WRITE_HEADERS["1h"])
            if header_5m is None or header_5m <= 0:
                failures.append(f"{_WRITE_HEADERS['5m']} 应 >0，实际={header_5m!r}")
            if header_1h != 0:
                failures.append(f"{_WRITE_HEADERS['1h']} 应为 0，实际={header_1h!r}")
            body_write = _body_write(out, "chat", "5m")
            if body_write is not None and header_5m != body_write:
                failures.append(f"5m Write 头={header_5m} 与 body 写入={body_write} 不一致")
        else:
            _check_write(out, spec["endpoint"], "5m", failures)
    elif kind in {"ttl_valid", "cache_write"}:
        _check_write(out, spec["endpoint"], spec["ttl"], failures)
    elif kind == "tool_auto":
        calls = out.get("function_calls") or []
        if len(calls) != 1 or calls[0].get("name") != "get_weather":
            failures.append(f"auto 应恰好调用一次 get_weather，实际={calls!r}")
    elif kind in {"cache_hit", "cache_miss"}:
        usage = out.get("usage") or {}
        cached = _int_value(usage.get("cache_read_input_tokens"))
        created = _int_value(usage.get("cache_creation_input_tokens"))
        if kind == "cache_hit":
            if cached is None or cached <= 0:
                failures.append(f"同档读取 cache_read_input_tokens 应 >0，实际={cached!r}")
            if created != 0:
                failures.append(f"同档命中不应重复写入，cache_creation={created!r}")
        elif cached != 0:
            failures.append(f"跨档读取必须不命中，cache_read_input_tokens 应为 0，实际={cached!r}")
    elif kind == "chat_success":
        if not out.get("choices"):
            failures.append("Chat 合法采样参数应返回非空 choices")
    elif kind == "thinking_usage":
        usage = out.get("usage") or {}
        details = usage.get("output_tokens_details")
        if not isinstance(details, dict):
            failures.append("Messages usage 缺 output_tokens_details 对象")
        else:
            thinking = _int_value(details.get("thinking_tokens"))
            output = _int_value(usage.get("output_tokens"))
            if thinking is None or thinking <= 0:
                failures.append(f"thinking_tokens 应为正整数，实际={details.get('thinking_tokens')!r}")
            if output is not None and thinking is not None and thinking > output:
                failures.append(f"thinking_tokens={thinking} 不得超过 output_tokens={output}")
    return failures


def _run_case(api_client: ModelAPIClient, case: Dict[str, Any], test_logger) -> None:
    global _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for spec in case["requests"]:
        out = _send(api_client, spec["endpoint"], spec["payload"], spec.get("stream", False))
        round_failures = _validate(spec, out)
        failures.extend(round_failures)
        _PENDING_ROUNDS.append({
            "scene": spec["scene"], "endpoint": spec["endpoint"], "path": _PATHS[spec["endpoint"]],
            "expected_status": spec["expected"], "req_body": copy.deepcopy(spec["payload"]),
            "resp_body": {
                "status": out.get("status"), "request_id": out.get("request_id"),
                "msh_headers": _msh_headers(out.get("headers") or {}),
                "usage": out.get("usage") or {}, "content": (out.get("content") or "")[:600],
                "function_calls": out.get("function_calls") or [], "events": out.get("events") or [],
                "done": out.get("done"), "error": out.get("error"),
                "text_head": (out.get("text") or "")[:500], "raw_response": out.get("text") or "",
            },
            "status": out.get("status"), "elapsed": round(out.get("elapsed") or 0, 3),
            "verdict": "FAIL" if round_failures else "PASS", "failures": round_failures,
        })
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != len(case["requests"]):
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {len(case['requests'])} 轮")
    last = rounds[-1] if rounds else {}
    _GJKJ93_RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds, "endpoint": last.get("endpoint"),
        "path": last.get("path"), "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"), "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-93 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, f"{case['title']} 断言失败:\n" + "\n".join(failures)


def _case(cid: str, title: str, ref: str, expect: str,
          requestspecs: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"cid": cid, "title": title, "ref": ref, "expect": expect, "requests": requestspecs}


def _stream_case(api_client: ModelAPIClient, endpoint: str) -> Dict[str, Any]:
    text = _long_text(f"AGDC2-93-P1-{endpoint}-{uuid.uuid4().hex}")
    payload = _cache_payload(api_client, endpoint, "5m", text, True, "翻译hello")
    if endpoint == "messages":
        # Messages 协议要求 max_tokens 必须存在且 >=1；128 是协议必填项，
        # 不是额外输出预算。Chat/Responses 仍不设置输出预算。
        payload["max_tokens"] = 128
    return _case(
        f"P1-{endpoint.upper()}", f"AGDC2-93 问题1：{endpoint} 流式必须返回双 Write 头",
        "问题1；用户确认流式响应必须有双头",
        "HTTP 200；5m Write>0、1h=0；SSE 正常结束且 body 写入与 5m 头一致",
        [{"kind": "stream_cache", "endpoint": endpoint, "payload": payload,
          "stream": True, "expected": 200, "scene": f"{endpoint} 流式冷写"}])


def _tool_case(api_client: ModelAPIClient, variant) -> Dict[str, Any]:
    scene, choice, kind, expected, thinking = variant
    spec = {
        "kind": kind, "endpoint": "responses",
        "payload": _tool_payload(api_client, choice, thinking),
        "expected": expected, "scene": scene,
    }
    return _case(
        f"P4-{scene}", f"AGDC2-93 问题4：Responses tool_choice={scene}",
        "问题4 用户期望 none/required 及非法形态均 400",
        "auto 恰好调用一次 get_weather" if expected == 200 else "该 tool_choice 形态必须 HTTP 400",
        [spec])


def _ttl_case(api_client: ModelAPIClient, endpoint: str, ttl: str,
              expected: int) -> Dict[str, Any]:
    text = _long_text(f"AGDC2-93-P5-{endpoint}-{ttl or 'empty'}-{uuid.uuid4().hex}")
    spec = {
        "kind": "ttl_valid" if expected == 200 else "expect400",
        "endpoint": endpoint, "ttl": ttl,
        "payload": _cache_payload(
            api_client, endpoint, ttl, text, message_budget=True),
        "expected": expected, "scene": f"{endpoint} ttl={ttl!r}",
    }
    return _case(
        f"P5-{endpoint}-ttl-{ttl or 'empty'}", f"AGDC2-93 问题5：{endpoint} ttl={ttl!r}",
        "问题5 TTL 拦截明细；客户要求仅 5m/1h 放行",
        "合法 TTL 冷写对应桶>0、另一桶=0且头体一致" if expected == 200 else "非法 TTL 必须 HTTP 400",
        [spec])


def _cache_isolation_case(api_client: ModelAPIClient, write_ttl: str,
                          read_ttl: str, hit: bool) -> Dict[str, Any]:
    text = _long_text(f"AGDC2-93-P5-{write_ttl}-{read_ttl}-{uuid.uuid4().hex}")
    specs = [{
        "kind": "cache_write", "endpoint": "messages", "ttl": write_ttl,
        "payload": _cache_payload(
            api_client, "messages", write_ttl, text, message_budget=True),
        "expected": 200, "scene": f"{write_ttl} 独立前缀写入",
    }, {
        "kind": "cache_hit" if hit else "cache_miss", "endpoint": "messages", "ttl": read_ttl,
        "payload": _cache_payload(
            api_client, "messages", read_ttl, text, message_budget=True),
        "expected": 200, "scene": f"{write_ttl} 写入后以 {read_ttl} 读取（{'应命中' if hit else '应不命中'}）",
    }]
    return _case(
        f"P5-{write_ttl}-to-{read_ttl}", f"AGDC2-93 问题5：{write_ttl} 写入后以 {read_ttl} 读取",
        "问题5 跨档命中矩阵；用户要求跨档不命中",
        "同档读取>0且创建为0" if hit else "跨档 cache_read_input_tokens 必须为0", specs)


def _temperature_case(api_client: ModelAPIClient, value: Any,
                      expected: int) -> Dict[str, Any]:
    spec = {
        "kind": "chat_success" if expected == 200 else "expect400", "endpoint": "chat",
        "payload": _sampling_payload(api_client, "temperature", value),
        "expected": expected, "scene": f"thinking enabled temperature={value}",
    }
    return _case(
        f"P6-temperature-{value}", f"AGDC2-93 问题6：思考开启 temperature={value}",
        "问题6 用户关注官方 thinking enabled 仅支持 1",
        "合法值返回 200 且 choices 非空" if expected == 200 else "该 temperature 必须 HTTP 400",
        [spec])


def _top_p_case(api_client: ModelAPIClient, value: Any,
                expected: int) -> Dict[str, Any]:
    spec = {
        "kind": "chat_success" if expected == 200 else "expect400", "endpoint": "chat",
        "payload": _sampling_payload(api_client, "top_p", value),
        "expected": expected, "scene": f"top_p={value}",
    }
    return _case(
        f"P6-top-p-{value}", f"AGDC2-93 问题6：top_p={value}",
        "问题6 top_p 明细；仅 0.95 合法",
        "top_p=0.95 返回 200 且 choices 非空" if expected == 200 else "该 top_p 必须 HTTP 400",
        [spec])


def _thinking_case(api_client: ModelAPIClient) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "求最小正整数：除7余3，除11余5，除13余7。只输出数字。"}],
        "thinking": {"type": "enabled"}, "max_tokens": 512,
    }
    return _case(
        "P7-THINKING-USAGE", "AGDC2-93 问题7：Messages usage 必须拆分 thinking_tokens",
        "问题7 思考 token 字段对齐",
        "HTTP 200；output_tokens_details.thinking_tokens 为正整数且不超过 output_tokens",
        [{"kind": "thinking_usage", "endpoint": "messages", "payload": payload,
          "expected": 200, "scene": "Messages thinking enabled"}])


@pytest.mark.gjkj_agdc2_93
class TestGjkjAGDC2_93:
    def test_01_chat_stream_has_cache_write_headers(self, api_client, test_logger):
        _run_case(api_client, _stream_case(api_client, "chat"), test_logger)

    def test_02_messages_stream_has_cache_write_headers(self, api_client, test_logger):
        _run_case(api_client, _stream_case(api_client, "messages"), test_logger)

    def test_03_responses_stream_has_cache_write_headers(self, api_client, test_logger):
        _run_case(api_client, _stream_case(api_client, "responses"), test_logger)

    @pytest.mark.parametrize("variant", _TOOL_VARIANTS, ids=_TOOL_IDS)
    def test_04_responses_tool_choice_only_auto_allowed(
            self, api_client, test_logger, variant):
        _run_case(api_client, _tool_case(api_client, variant), test_logger)

    @pytest.mark.parametrize("endpoint,ttl,expected", _TTL_PARAMS, ids=_TTL_IDS)
    def test_05_ttl_only_5m_or_1h_allowed_across_protocols(
            self, api_client, test_logger, endpoint, ttl, expected):
        _run_case(api_client, _ttl_case(api_client, endpoint, ttl, expected), test_logger)

    @pytest.mark.parametrize("write_ttl,read_ttl,hit", [
        ("1h", "1h", True), ("1h", "5m", False),
        ("5m", "5m", True), ("5m", "1h", False),
    ], ids=["1h-to-1h-hit", "1h-to-5m-miss", "5m-to-5m-hit", "5m-to-1h-miss"])
    def test_06_cache_hit_isolated_by_ttl(
            self, api_client, test_logger, write_ttl, read_ttl, hit):
        _run_case(api_client, _cache_isolation_case(
            api_client, write_ttl, read_ttl, hit), test_logger)

    @pytest.mark.parametrize("value,expected", [
        (1, 200), (0, 400), (0.6, 400), (0.5, 400),
        (0.9, 400), (1.5, 400), (2.0, 400),
    ], ids=["temp-1", "temp-0", "temp-0.6", "temp-0.5", "temp-0.9", "temp-1.5", "temp-2.0"])
    def test_07_temperature_thinking_enabled_only_one(
            self, api_client, test_logger, value, expected):
        _run_case(api_client, _temperature_case(api_client, value, expected), test_logger)

    @pytest.mark.parametrize("value,expected", [
        (0.95, 200), (0, 400), (0.5, 400), (1.0, 400), (1.5, 400),
    ], ids=["top-p-0.95", "top-p-0", "top-p-0.5", "top-p-1.0", "top-p-1.5"])
    def test_08_top_p_only_095_allowed(
            self, api_client, test_logger, value, expected):
        _run_case(api_client, _top_p_case(api_client, value, expected), test_logger)

    def test_09_messages_usage_has_thinking_tokens(self, api_client, test_logger):
        _run_case(api_client, _thinking_case(api_client), test_logger)
