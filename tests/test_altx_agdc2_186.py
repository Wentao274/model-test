"""安通联讯 AGDC2-186 图片、OpenClaw 消息与缓存命中复验套件（21 节点）。

覆盖用户确认的四个专题：
- A01-A16：user/tool 及原始远程附件中的字符串 image_url 必须支持；
- A17-A18：user/tool 的 HEIF/HEIC 对象输入应成功解码并回答 red；
- A19：81 条 OpenClaw-006 历史消息中的 assistant/tool 空字符串 content 宽容接受，
  保留原始工具调用关系，单次续写不执行工具；
- A21：171 条 OpenClaw-021 历史消息、25 个工具及 63 个 assistant/tool 空 content
  按原始证据独立复验，finish=tool_calls 且参数符合原 Schema，不执行工具；
- A20：不带 prompt_cache_options 的流式隐式缓存，同前缀第二次请求的
  usage.cached_tokens 与 usage.prompt_tokens_details.cached_tokens 均须一致且大于 0，
  并按官方行为上报 cache_write_tokens=0。示例中的 9728 仅作证据，不写死。

请求数据来自 AGDC2-186 原始 HTML，保存于 tests/data/altx_agdc2_186_cases.json。
图片和缓存的 model 由运行环境注入；OpenClaw 按最新确认骨架保留 kimi-k3.1。
不添加 P0/P1 优先级 marker；整模块保持原始采样参数，不参与全局采样覆盖。
默认收集排除，仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。

全轮次 recorder 保存请求、响应摘要、完整原始响应、HTTP、耗时、预期与失败原因，
由 base/altx_agdc2_186_html_report.py 生成专属 HTML+Markdown。
"""

import copy
import json
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_DATA = json.loads(
    (Path(__file__).parent / "data" / "altx_agdc2_186_cases.json")
    .read_text(encoding="utf-8")
)
_OPENCLAW_021 = json.loads(
    (Path(__file__).parent / "data" / "altx_agdc2_186_openclaw_021.json")
    .read_text(encoding="utf-8")
)
_IMAGE_CASES = sorted(_DATA["image_cases"], key=lambda case: case["cid"])
_STRING_CASES = [case for case in _IMAGE_CASES if not case["object"]]
_OBJECT_CASES = [case for case in _IMAGE_CASES if case["object"]]
_ALTX186_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/chat/completions"


def _case(case: Dict[str, Any], rule: str = "AGDC2-186 官方行为对齐") -> Dict[str, Any]:
    return {
        "cid": case["cid"],
        "title": case["title"],
        "expect": case["expect"],
        "format": case.get("format"),
        "vendor": case.get("vendor", False),
        "rule": rule,
        "endpoint": "chat",
        "path": _PATH,
        "observations": [],
    }


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(
            str(part.get("text") or "") for part in value
            if isinstance(part, dict)
        )
    return "" if value is None else str(value)


def _merge_stream_tool_call(out: Dict[str, Any], fragment: Dict[str, Any]) -> None:
    calls = out.setdefault("tool_calls", [])
    index = fragment.get("index")
    if not isinstance(index, int):
        index = max(0, len(calls) - 1)
    while len(calls) <= index:
        calls.append({"index": len(calls), "type": "function", "function": {"name": "", "arguments": ""}})
    target = calls[index]
    for key in ("id", "type"):
        if fragment.get(key) is not None:
            target[key] = fragment[key]
    function = fragment.get("function") or {}
    target_function = target.setdefault("function", {"name": "", "arguments": ""})
    if function.get("name"):
        target_function["name"] = function["name"]
    if function.get("arguments") is not None:
        arguments = function["arguments"]
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments, ensure_ascii=False)
        target_function["arguments"] = str(target_function.get("arguments") or "") + arguments


def _consume_json(out: Dict[str, Any], data: Any) -> None:
    if not isinstance(data, dict):
        return
    out["json"] = data
    out["usage"] = data.get("usage") or {}
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return
    choice = choices[0]
    message = choice.get("message") or {}
    out["content"] = _text(message.get("content"))
    out["reasoning"] = _text(message.get("reasoning_content"))
    out["finish"] = choice.get("finish_reason")
    out["tool_calls"] = copy.deepcopy(message.get("tool_calls") or [])


def _consume_stream(out: Dict[str, Any], text: str) -> None:
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if not raw or raw == "[DONE]":
            continue
        try:
            frame = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(frame, dict):
            continue
        out["frame_count"] += 1
        out["json"] = frame
        if isinstance(frame.get("usage"), dict):
            out["usage"] = frame["usage"]
        choices = frame.get("choices") or []
        for choice in choices:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta") or {}
            out["content"] += _text(delta.get("content"))
            out["reasoning"] += _text(delta.get("reasoning_content"))
            if choice.get("finish_reason"):
                out["finish"] = choice["finish_reason"]
            for fragment in delta.get("tool_calls") or []:
                if isinstance(fragment, dict):
                    _merge_stream_tool_call(out, fragment)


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
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "stream": out.get("stream"),
            "finish": out.get("finish"),
            "done": out.get("status") == 200,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers),
            "content_type": content_type,
            "request_id": request_id,
            "error": out.get("error"),
            "tool_calls": out.get("tool_calls") or [],
            "frame_count": out.get("frame_count", 0),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    stream = payload.get("stream") is True
    url = f"{api_client.api_prefix}/chat/completions"
    log_messages = payload.get("messages") or [payload]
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
        text = response.text or ""
        status = response.status_code
        response_headers = dict(response.headers)
    except requests.RequestException as exc:
        out = {
            "status": None, "headers": {}, "text": str(exc), "json": None,
            "usage": {}, "content": "", "reasoning": "", "finish": None,
            "tool_calls": [], "frame_count": 0, "stream": stream,
            "elapsed": time.time() - started, "error": str(exc),
        }
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "tool_calls": [], "frame_count": 0,
        "stream": stream, "elapsed": time.time() - started, "error": None,
    }
    if stream:
        _consume_stream(out, text)
        if out["json"] is None and text:
            try:
                _consume_json(out, json.loads(text))
            except (TypeError, ValueError):
                pass
    else:
        try:
            _consume_json(out, json.loads(text) if text else None)
        except (TypeError, ValueError):
            pass
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], scene: Optional[str] = None,
         preserve_model: bool = False) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = scene or f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    body = copy.deepcopy(payload)
    if not preserve_model:
        body["model"] = api_client.model_name
    return _post(api_client, case, body)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _ALTX186_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": case["path"], "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL", "failures": failures,
        "observations": case.get("observations") or [], "rounds": rounds,
        "endpoint": "chat", "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"), "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-186 断言失败 %s 项:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _check_chat_200(result: Dict[str, Any], case: Dict[str, Any],
                    failures: List[str]) -> bool:
    cid = case["cid"]
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
        return False
    if result.get("stream"):
        if not result.get("frame_count"):
            failures.append(f"[{cid}] 流式响应没有可解析的 SSE JSON 帧")
            return False
        return True
    data = result.get("json")
    if not isinstance(data, dict):
        failures.append(f"[{cid}] 响应不是正常 Chat JSON 对象")
        return False
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        failures.append(f"[{cid}] choices 为空或首项不是对象")
        return False
    return True


def _schema_ref(root: Dict[str, Any], ref: str) -> Optional[Dict[str, Any]]:
    if not ref.startswith("#/"):
        return None
    value: Any = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value if isinstance(value, dict) else None


def _schema_errors(value: Any, schema: Dict[str, Any], root: Dict[str, Any],
                   path: str = "$", depth: int = 0) -> List[str]:
    """覆盖原始工具 Schema 所需的轻量 JSON Schema 校验，不引入新依赖。"""
    if not isinstance(schema, dict) or depth > 40:
        return []
    if "$ref" in schema:
        resolved = _schema_ref(root, schema["$ref"])
        return _schema_errors(value, resolved or {}, root, path, depth + 1)
    errors: List[str] = []
    if "allOf" in schema:
        for branch in schema["allOf"]:
            errors.extend(_schema_errors(value, branch, root, path, depth + 1))
    for keyword, exactly_one in (("anyOf", False), ("oneOf", True)):
        branches = schema.get(keyword)
        if isinstance(branches, list) and branches:
            matches = [
                not _schema_errors(value, branch, root, path, depth + 1)
                for branch in branches
            ]
            if (sum(matches) != 1 if exactly_one else not any(matches)):
                errors.append(f"{path} 不满足 {keyword}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}={value!r} 不在 enum 中")
    expected_type = schema.get("type")
    if expected_type:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        type_checks = {
            "object": lambda item: isinstance(item, dict),
            "array": lambda item: isinstance(item, list),
            "string": lambda item: isinstance(item, str),
            "boolean": lambda item: isinstance(item, bool),
            "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
            "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
            "null": lambda item: item is None,
        }
        if not any(type_checks.get(kind, lambda item: True)(value) for kind in types):
            errors.append(f"{path} 类型应为 {expected_type}，实际={type(value).__name__}")
            return errors
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path} 长度小于 minLength={schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path} 长度大于 maxLength={schema['maxLength']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path} 小于 minimum={schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path} 大于 maximum={schema['maximum']}")
    if isinstance(value, dict):
        properties = schema.get("properties") or {}
        for key in schema.get("required") or []:
            if key not in value:
                errors.append(f"{path} 缺少必需字段 {key}")
        for key, item in value.items():
            if key in properties:
                errors.extend(_schema_errors(item, properties[key], root, f"{path}.{key}", depth + 1))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path} 不允许额外字段 {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(_schema_errors(item, schema["additionalProperties"], root, f"{path}.{key}", depth + 1))
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            errors.extend(_schema_errors(item, schema["items"], root, f"{path}[{index}]", depth + 1))
    return errors


def _check_tool_calls(result: Dict[str, Any], payload: Dict[str, Any],
                      case: Dict[str, Any], failures: List[str]) -> None:
    cid = case["cid"]
    if result.get("finish") != "tool_calls":
        failures.append(f"[{cid}] finish_reason={result.get('finish')!r}（应 tool_calls）")
    calls = result.get("tool_calls") or []
    if not calls:
        failures.append(f"[{cid}] 没有返回工具调用")
        return
    tools = {
        tool.get("function", {}).get("name"): tool.get("function", {})
        for tool in payload.get("tools") or [] if isinstance(tool, dict)
    }
    for index, call in enumerate(calls):
        function = call.get("function") or {}
        name = function.get("name")
        if name not in tools:
            failures.append(f"[{cid}] tool_calls[{index}] 工具名未在原 tools 中声明: {name!r}")
            continue
        try:
            arguments = json.loads(function.get("arguments") or "")
        except (TypeError, ValueError) as exc:
            failures.append(f"[{cid}] tool_calls[{index}] arguments 不是合法 JSON: {exc}")
            continue
        schema = tools[name].get("parameters") or {}
        errors = _schema_errors(arguments, schema, schema)
        if errors:
            failures.append(f"[{cid}] tool_calls[{index}] {name} 参数不符合 Schema: {errors[:4]}")


def _check_image(result: Dict[str, Any], case: Dict[str, Any],
                 failures: List[str]) -> None:
    if not _check_chat_200(result, case, failures):
        return
    content = (result.get("content") or "").strip()
    if not content:
        failures.append(f"[{case['cid']}] 正常响应但正文为空")
    if case["format"] == "heif" and content.lower() != "red":
        failures.append(f"[{case['cid']}] HEIF 正文={content!r}（应 red）")


def _cache_payload(payload: Dict[str, Any], original_nonce: str,
                   marker: str) -> Dict[str, Any]:
    body = copy.deepcopy(payload)
    system = body["messages"][0]["content"]
    body["messages"][0]["content"] = system.replace(
        original_nonce, f"DG prefix-cache measurement {marker}", 1,
    )
    return body


@pytest.mark.altx_agdc2_186
class TestAltxAGDC2_186:
    """AGDC2-186：21 个按最新客户与官方口径验收的独立节点。"""

    @pytest.mark.parametrize("case", _STRING_CASES, ids=[case["cid"] for case in _STRING_CASES])
    def test_01_string_image_url(self, api_client, test_logger, case):
        registered = _case(case)
        payload = case["payload"]
        result = _run(api_client, test_logger, registered, payload)
        failures: List[str] = []
        if case.get("vendor"):
            if _check_chat_200(result, registered, failures):
                _check_tool_calls(result, payload, registered, failures)
        else:
            _check_image(result, registered, failures)
        _finish(registered, failures, test_logger)

    @pytest.mark.parametrize("case", _OBJECT_CASES, ids=[case["cid"] for case in _OBJECT_CASES])
    def test_02_heif_object_decoding(self, api_client, test_logger, case):
        registered = _case(case)
        result = _run(api_client, test_logger, registered, case["payload"])
        failures: List[str] = []
        _check_image(result, registered, failures)
        _finish(registered, failures, test_logger)

    def test_03_openclaw_empty_assistant_and_tool_content(self, api_client, test_logger):
        source = _DATA["openclaw"]
        registered = _case(source, "AGDC2-186 OpenClaw 空 content 官方兼容")
        payload = source["payload"]
        empty_indices = [
            index for index, message in enumerate(payload["messages"])
            if message.get("content") == "" and message.get("role") in ("assistant", "tool")
        ]
        assert empty_indices == source["empty_content_indices"]
        result = _run(
            api_client, test_logger, registered, payload,
            preserve_model=True,
        )
        failures: List[str] = []
        if _check_chat_200(result, registered, failures):
            _check_tool_calls(result, payload, registered, failures)
        _finish(registered, failures, test_logger)

    def test_03b_openclaw_021_empty_content(self, api_client, test_logger):
        source = _OPENCLAW_021
        registered = _case(source, "AGDC2-186 OpenClaw 空 content 官方兼容")
        payload = source["payload"]
        empty_indices = [
            index for index, message in enumerate(payload["messages"])
            if message.get("content") == "" and message.get("role") in ("assistant", "tool")
        ]
        assert len(payload["messages"]) == 171
        assert empty_indices == source["empty_content_indices"]
        result = _run(
            api_client, test_logger, registered, payload,
            preserve_model=True,
        )
        failures: List[str] = []
        if _check_chat_200(result, registered, failures):
            _check_tool_calls(result, payload, registered, failures)
        _finish(registered, failures, test_logger)

    def test_04_stream_implicit_cache_usage(self, api_client, test_logger):
        source = _DATA["cache"]
        registered = _case(source, "AGDC2-186 流式隐式缓存 usage 官方对齐")
        marker = uuid.uuid4().hex
        payloads = [
            _cache_payload(payload, source["prefix_nonce"], marker)
            for payload in source["payloads"]
        ]
        assert all("prompt_cache_options" not in payload for payload in payloads)
        assert payloads[0]["messages"][0]["content"] == payloads[1]["messages"][0]["content"]
        first = _run(
            api_client, test_logger, registered, payloads[0],
            scene="A20 首次流式隐式缓存请求",
        )
        second = _run(
            api_client, test_logger, registered, payloads[1],
            scene="A20 同前缀第二次流式隐式缓存请求",
        )
        failures: List[str] = []
        if first["status"] != 200:
            failures.append(f"[A20 首次请求] HTTP {first['status']}（应 200）")
        if second["status"] != 200:
            failures.append(f"[A20 第二次请求] HTTP {second['status']}（应 200）")
        else:
            usage = second.get("usage") or {}
            details = usage.get("prompt_tokens_details") or {}
            top = usage.get("cached_tokens")
            nested = details.get("cached_tokens")
            for label, value in (("usage.cached_tokens", top), ("usage.prompt_tokens_details.cached_tokens", nested)):
                if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                    failures.append(f"[A20 第二次请求] {label} 应为正整数缓存命中，实际={value!r}")
            if isinstance(top, int) and isinstance(nested, int) and top != nested:
                failures.append(f"[A20 第二次请求] 顶层 cached_tokens={top} 与嵌套={nested} 不一致")
            if details.get("cache_write_tokens") != 0:
                failures.append(f"[A20 第二次请求] cache_write_tokens={details.get('cache_write_tokens')!r}（官方命中时应为 0）")
        _finish(registered, failures, test_logger)
