"""词元探索 AGDC2-154 kimi-k3.1 对接问题回放套件（6 用例）。

来源：ones工单/词元探索/AGDC2-154/
kimi-k3.1-问题反馈-研发6项-20261208.md。请求体按工单原样构造，仅 model
随当前 api_client 配置注入；Messages 端点沿用 AGDC2-98 的仓库网关布局
/anthropic/v1/messages。每项独立验证客户明确给出的预期行为：

1. assistant content=[123]：应 400/422 + invalid_request_error，错误信息
   明确指出 content 类型非法，不得返回 500。
2. system content=[123]：同问题 1，独立请求、独立断言。
3. developer 角色：应 400/422，明确提示不支持 developer 角色（或建议
   改用 system），不得把上游 500 透传给调用方。
4. assistant.tool_calls 缺少对应 tool 结果：入口应返回 400/422；不得按
   宽容模式返回 200 并重新调用工具。
5. Messages output_config.format=json_schema 非流式：HTTP 200 且正文是
   严格符合所给 schema 的 JSON。
6. 同问题 5 的流式形态：聚合 text_delta 后严格符合 schema，且不得带
   Markdown 代码块包裹。

断言仅依据各问题“期望行为”正文；期望响应示例中的 param、code 和固定
英文文案不作为额外强制条件（用户确认 2026-12-10）。

schema 校验覆盖本工单使用的 type/properties/required/additionalProperties/
enum/items，不只做示例值或语义内容比对，也不引入额外第三方依赖。

录制与报告：每用例记录完整请求轮次（scene/endpoint/请求体/响应摘要/
HTTP/耗时），conftest 会话末导出 cyts_agdc2_154_records.json，并由
base/cyts_agdc2_154_html_report.py 生成 CYTS 同风格 HTML+MD 至
--summary-report-dir。Jenkins 仅 marker 执行，不进 SPECIFIC_TEST；HTML/MD
沿用现有报告拉取与 emailext 通配符附件链路。
"""

import json
import time
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CYTS_AGDC2_154_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""


# ---------------------------------------------------------------- 请求引擎


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    return f"{api_client.api_prefix}/chat/completions"


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:300],
            "tool_calls": out.get("tool_calls"),
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], stream: bool = False,
          timeout: Optional[int] = None) -> Dict[str, Any]:
    """发送 Chat/Messages 请求并聚合非流式或流式响应。"""
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"

    started = time.time()
    out: Dict[str, Any] = {
        "status": None,
        "text": "",
        "usage": {},
        "content": "",
        "reasoning": "",
        "block_types": [],
        "tool_calls": [],
        "finish": None,
        "elapsed": 0,
    }
    resp = None
    try:
        resp = api_client.session.post(
            _url(endpoint, api_client), json=payload, headers=headers,
            timeout=timeout or api_client.timeout, stream=stream)
        out["status"] = resp.status_code
        if not stream:
            out["text"] = resp.text
            try:
                data = resp.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["usage"] = data.get("usage") or {}
                out["error"] = data.get("error")
                if endpoint == "anthropic":
                    for block in data.get("content") or []:
                        if not isinstance(block, dict):
                            continue
                        block_type = block.get("type")
                        out["block_types"].append(block_type)
                        if block_type == "text":
                            out["content"] += str(block.get("text") or "")
                        elif block_type == "thinking":
                            out["reasoning"] += str(
                                block.get("thinking") or "")
                    out["finish"] = data.get("stop_reason")
                else:
                    choices = data.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        message = choices[0].get("message") or {}
                        out["content"] = str(message.get("content") or "")
                        out["reasoning"] = str(
                            message.get("reasoning_content") or "")
                        out["tool_calls"] = message.get("tool_calls") or []
                        out["finish"] = choices[0].get("finish_reason")
        else:
            raw_lines = []
            for raw in resp.iter_lines():
                if raw:
                    raw_lines.append(
                        raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(raw_lines)
            for line in raw_lines:
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    continue
                try:
                    frame = json.loads(data_str)
                except ValueError:
                    continue
                if not isinstance(frame, dict):
                    continue
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                if frame.get("error") is not None:
                    out["error"] = frame["error"]
                event_type = frame.get("type")
                if endpoint == "anthropic":
                    if event_type == "message_start":
                        message = frame.get("message") or {}
                        if isinstance(message.get("usage"), dict):
                            out["usage"].update(message["usage"])
                    elif event_type == "content_block_start":
                        block = frame.get("content_block") or {}
                        out["block_types"].append(block.get("type"))
                    elif event_type == "content_block_delta":
                        delta = frame.get("delta") or {}
                        delta_type = delta.get("type")
                        if delta_type == "text_delta":
                            out["content"] += str(delta.get("text") or "")
                        elif delta_type == "thinking_delta":
                            out["reasoning"] += str(
                                delta.get("thinking") or "")
                    elif event_type == "message_delta":
                        delta = frame.get("delta") or {}
                        out["finish"] = delta.get("stop_reason")
                        if isinstance(frame.get("usage"), dict):
                            out["usage"].update(frame["usage"])
                else:
                    choices = frame.get("choices") or []
                    if not choices or not isinstance(choices[0], dict):
                        continue
                    delta = choices[0].get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(
                        delta.get("reasoning_content") or "")
                    if choices[0].get("finish_reason"):
                        out["finish"] = choices[0]["finish_reason"]
                    if delta.get("tool_calls"):
                        out["tool_calls"].extend(delta["tool_calls"])
    except requests.RequestException as exc:
        out["text"] = str(exc)
    finally:
        if resp is not None:
            resp.close()
    out["elapsed"] = time.time() - started
    _append_round(endpoint, payload, out)
    return out


def _log_payload(test_logger, scene: str, payload: Dict[str, Any],
                 endpoint: str, stream: bool) -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    TestLogger.log_request(
        test_logger, payload.get("messages") or [payload],
        {"endpoint": "/anthropic/v1/messages" if endpoint == "anthropic"
         else "/v1/chat/completions", "stream": stream, "scene": scene},
    )


# ---------------------------------------------------------------- 用例基座


def _record(title: str, failures: List[str], ref: str, expect: str) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CYTS_AGDC2_154_RECORDER.append({
        "title": title,
        "ref": ref,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": last.get("elapsed"),
    })


def _finish(title: str, failures: List[str], test_logger,
            ref: str, expect: str) -> None:
    _record(title, failures, ref, expect)
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


# ---------------------------------------------------------------- 4xx 断言


def _invalid_request_failures(
        result: Dict[str, Any], tag: str,
        expected_error_type: Optional[str] = "invalid_request_error",
        validate_error_body: bool = True) -> Tuple[List[str], str]:
    """按客户期望校验 400/422，以及可选的错误类型和 message。"""
    failures: List[str] = []
    if result["status"] not in (400, 422):
        failures.append(
            f"[{tag}] HTTP {result['status']}（应 400/422，不得返回 5xx "
            f"或以 200 放行），响应: {result['text'][:400]}")
    if not validate_error_body:
        return failures, ""
    data = result.get("data")
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        failures.append(f"[{tag}] 响应缺少 JSON error 对象")
        return failures, ""
    if (expected_error_type is not None
            and error.get("type") != expected_error_type):
        failures.append(
            f"[{tag}] error.type={error.get('type')!r}（应 "
            f"{expected_error_type}）")
    message = error.get("message")
    if not isinstance(message, str) or not message.strip():
        failures.append(f"[{tag}] error.message 缺失或为空")
        return failures, ""
    return failures, message


def _check_message_semantics(failures: List[str], tag: str, message: str,
                             required_terms: Tuple[str, ...],
                             any_terms: Tuple[str, ...], any_label: str) -> None:
    if not message:
        return
    lowered = message.lower()
    for term in required_terms:
        if term.lower() not in lowered:
            failures.append(f"[{tag}] 错误信息未明确定位 {term!r}: {message}")
    if not any(term.lower() in lowered for term in any_terms):
        failures.append(f"[{tag}] 错误信息缺少{any_label}: {message}")


def _run_invalid_case(
        api_client: ModelAPIClient, test_logger,
        title: str, ref: str, expect: str,
        payload: Dict[str, Any], required_terms: Tuple[str, ...],
        any_terms: Tuple[str, ...], any_label: str,
        expected_error_type: Optional[str] = "invalid_request_error",
        validate_error_body: bool = True) -> None:
    _log_payload(test_logger, title, payload, "chat", False)
    result = _send(api_client, "chat", payload, False)
    test_logger.info(f"[{title}] HTTP {result['status']}, "
                     f"响应: {result['text'][:400]}")
    failures, message = _invalid_request_failures(
        result, title, expected_error_type, validate_error_body)
    if validate_error_body:
        _check_message_semantics(failures, title, message, required_terms,
                                 any_terms, any_label)
    _finish(title, failures, test_logger, ref, expect)


# ---------------------------------------------------------- JSON Schema 断言


def _person_schema() -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer"},
            "level": {"enum": ["gold", "silver"], "type": "string"},
            "address": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "zip": {"type": "string"},
                },
                "required": ["city", "zip"],
            },
            "tags": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["name", "age", "level", "address", "tags"],
        "additionalProperties": False,
    }


def _structured_payload(api_client: ModelAPIClient,
                        stream: bool) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "max_tokens": 4096,
        "messages": [{
            "role": "user",
            "content": "张三，28 岁，会员级别 gold，住北京，邮编 100000，"
                       "标签 a 和 b。按要求输出这个人的 JSON。",
        }],
        "output_config": {
            "effort": "low",
            "format": {"type": "json_schema", "schema": _person_schema()},
        },
    }
    if stream:
        payload["stream"] = True
    return payload


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return True


def _schema_errors(value: Any, schema: Dict[str, Any],
                   path: str = "$") -> List[str]:
    """校验工单 schema 用到的 JSON Schema 子集并给出字段路径。"""
    expected_type = schema.get("type")
    if expected_type and not _matches_type(value, expected_type):
        return [f"{path} 应为 {expected_type}，实际为 {type(value).__name__}"]
    errors: List[str] = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}={value!r} 不在枚举 {schema['enum']!r} 中")
    if isinstance(value, dict):
        properties = schema.get("properties") or {}
        for key in schema.get("required") or []:
            if key not in value:
                errors.append(f"{path} 缺少必填字段 {key}")
        if schema.get("additionalProperties") is False:
            for key in sorted(set(value) - set(properties)):
                errors.append(f"{path} 含未定义字段 {key}")
        for key, child_schema in properties.items():
            if key in value:
                errors.extend(_schema_errors(
                    value[key], child_schema, f"{path}.{key}"))
    elif isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            errors.extend(_schema_errors(
                item, schema["items"], f"{path}[{index}]"))
    return errors


def _run_structured_case(api_client: ModelAPIClient, test_logger,
                         title: str, ref: str, stream: bool) -> None:
    expect = ("HTTP 200；输出为严格符合工单 JSON Schema 的 JSON"
              + ("；流式聚合文本不得带 Markdown 代码块" if stream else ""))
    payload = _structured_payload(api_client, stream)
    _log_payload(test_logger, title, payload, "anthropic", stream)
    result = _send(api_client, "anthropic", payload, stream)
    test_logger.info(f"[{title}] HTTP {result['status']}, "
                     f"块序列={result['block_types']!r}, "
                     f"正文={result['content'][:500]!r}")
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{title}] HTTP {result['status']}（应 200），"
                        f"响应: {result['text'][:400]}")
    elif not result["content"].strip():
        failures.append(f"[{title}] HTTP 200 但文本内容为空")
    else:
        text = result["content"].strip()
        if stream and "```" in text:
            failures.append(f"[{title}] 流式输出带 Markdown 代码块: {text[:300]}")
        try:
            structured = json.loads(text)
        except (json.JSONDecodeError, TypeError) as exc:
            failures.append(f"[{title}] 正文不是独立合法的 JSON: {exc}；"
                            f"正文: {text[:400]}")
        else:
            for error in _schema_errors(structured, _person_schema()):
                failures.append(f"[{title}] JSON Schema 校验失败: {error}")
    _finish(title, failures, test_logger, ref, expect)


# ---------------------------------------------------------------- 套件类


class TestCytsAGDC2_154:
    """词元探索 AGDC2-154：6 个客户反馈问题分别独立回放。"""

    @pytest.mark.cyts_agdc2_154
    def test_01_assistant_content_invalid_list(self, api_client, test_logger):
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 1024,
            "messages": [
                {"role": "assistant", "content": [123]},
                {"role": "user", "content": "继续"},
            ],
        }
        _run_invalid_case(
            api_client, test_logger,
            "问题1 assistant content 非法 list 应返回参数错误",
            "AGDC2-154 问题 1",
            "HTTP 400/422 + invalid_request_error；明确指出 content 类型非法",
            payload, ("content",),
            ("type", "expected", "类型", "应为"), "content 类型非法语义")

    @pytest.mark.cyts_agdc2_154
    def test_02_system_content_invalid_list(self, api_client, test_logger):
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 1024,
            "messages": [
                {"role": "system", "content": [123]},
                {"role": "user", "content": "你好"},
            ],
        }
        _run_invalid_case(
            api_client, test_logger,
            "问题2 system content 非法 list 应返回参数错误",
            "AGDC2-154 问题 2",
            "HTTP 400/422 + invalid_request_error；明确指出 content 类型非法",
            payload, ("content",),
            ("type", "expected", "类型", "应为"), "content 类型非法语义")

    @pytest.mark.cyts_agdc2_154
    def test_03_developer_role_unsupported(self, api_client, test_logger):
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 64,
            "messages": [
                {"role": "developer",
                 "content": "你是一个助手，请用中文简短回答用户的问题。"},
                {"role": "user", "content": "介绍一下你自己"},
            ],
        }
        _run_invalid_case(
            api_client, test_logger,
            "问题3 developer 角色不支持应返回参数错误",
            "AGDC2-154 问题 3",
            "HTTP 400/422；明确提示不支持 developer 角色（或建议改用 system）",
            payload, ("developer",),
            ("unsupported role", "not support", "unknown role",
             "invalid role", "不支持", "非法角色", "未知角色"),
            "不支持角色语义", expected_error_type=None)

    @pytest.mark.cyts_agdc2_154
    def test_04_tool_calls_without_tool_result(self, api_client, test_logger):
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 16000,
            "reasoning_effort": "low",
            "messages": [
                {"role": "user", "content": "北京今天天气怎么样？必须调用工具查询。"},
                {"role": "assistant", "content": None,
                 "reasoning_content": "需要查天气",
                 "tool_calls": [{
                     "function": {"arguments": "{\"city\":\"北京\"}",
                                  "name": "get_weather"},
                     "id": "call_real", "type": "function",
                 }]},
                {"role": "user", "content": "继续"},
            ],
            "tools": [
                {"type": "function", "function": {
                    "name": "get_weather", "description": "查询城市天气",
                    "parameters": {
                        "type": "object",
                        "properties": {"city": {"type": "string",
                                                 "description": "城市名"}},
                        "required": ["city"],
                    }}},
                {"type": "function", "function": {
                    "name": "get_time", "description": "查询城市当前时间",
                    "parameters": {
                        "type": "object",
                        "properties": {"city": {"type": "string"}},
                        "required": ["city"],
                    }}},
            ],
        }
        _run_invalid_case(
            api_client, test_logger,
            "问题4 tool_calls 缺工具结果应入口拒绝",
            "AGDC2-154 问题 4",
            "HTTP 400/422（入口拒绝缺少对应 tool 结果的请求）",
            payload, (), (), "", validate_error_body=False)

    @pytest.mark.cyts_agdc2_154
    def test_05_messages_json_schema_non_stream(self, api_client, test_logger):
        _run_structured_case(
            api_client, test_logger,
            "问题5 Messages json_schema 非流式应严格生效",
            "AGDC2-154 问题 5", False)

    @pytest.mark.cyts_agdc2_154
    def test_06_messages_json_schema_stream(self, api_client, test_logger):
        _run_structured_case(
            api_client, test_logger,
            "问题6 Messages json_schema 流式应严格生效",
            "AGDC2-154 问题 6", True)
