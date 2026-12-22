"""浙江讯盟 AGDC2-183 XTML 整改复验（5 用例，共16轮）。

Z01 为原有 save_content 流式 4 轮；Z02-Z05 为 20261221 新增生产抓包
非流式重放，各 3 轮：netwrangle 24 messages/8 tools、Rust 36 messages/
12 tools、Rust 17 messages/12 tools、Rust 72 messages/12 tools。四份原始
请求均为 stream=false、tool_choice=auto、temperature=1.0、top_p=0.95、
max_tokens=32768、reasoning_effort=high，并保留完整消息历史、并行工具调用
及乱序 tool_call_id。仅移除 router 内部 bootstrap_host/bootstrap_port/
bootstrap_room，不注入其他字段或采样参数。

新增非流式用例按各请求自己的 tools 校验：实际工具调用必须有完整合法 JSON
参数并符合对应 Schema，auto 正文必须 stop 且非空；不固定下一工具或参数值。
长消息、空 assistant content、reasoning 字段存在性、额外 system 消息、
<system-reminder>/<tool_use_error>/<salient> 与普通泛型文本均原样保留。

客户原始问题：HTTP 200 流式响应已有输出后发生
upstream_stream_error_after_output，日志提示工具参数含保留 XTML 标记，客户端
未收到 usage，且 prompt/completion 计费为 0。历史合成复现中，我方 3 个实际
工具调用轮次均只返回部分 arguments 即 [DONE]，无正常 finish_reason/usage。

官方 kimi-k3.1-pro 于 2026-12-18 使用客户原请求直接复测两轮共 8 次：
- 4 次调用 save_content，arguments 均可解析且 content 严格等于三个原始标记，
  finish=tool_calls，有 usage；
- 4 次未调用工具，finish=stop，有 usage；当次 content 恰好均含三个标记，
  但这仅是样本观察，auto 正文不保证复述标记，不纳入工具参数复现率。
首批 request id：b8aa4a5b9c4f7c340f9d15012d5083a2（正文）、
6606d87dd8288c585a66c7442876666e、67319d6b9fe2dd19a38d8a6f3ba4137c、
fd81e0210ce8cef60a7485e8eb28c1ca（工具）；第二批 request id：
2e86d7f59e3ea46c71d6fbde0ce68886、b566f8d56f4711f33b145540658c0b1a、
d133af031509bf1b701f2957dbcdf2b3（正文）、041fbab909c72aa8d2fce8f78c04fc0f
（工具）。

因此客户整改项“实际发生工具调用时必须完整、tool_calls 正常结束并含 usage”
与官方不冲突；tool_choice=auto 下官方也存在正文 + stop 的合法轮次。未调用
工具时仅校验正常 finish、usage、SSE 与异常可见性，正文原样留证，不要求复述
标记。若把整改项扩张为“每轮必须调用工具”或“正文必须包含标记”，则超出客户
验收原文，本套件不采用该扩张口径，也不加入普通 HTML 场景。

每轮保留原始 SSE、请求 ID、HTTP、耗时、工具参数、finish、usage 和异常。
usage 根级优先、choices 回退；成功输出必须有正数 prompt/completion 且总量
一致。客户端只能核验 usage 和异常可见性，服务端实际账单须按请求 ID 另行
对账，不以本用例 PASS 冒充计费系统已核对。

model 由运行环境注入，其余请求字段严格使用客户复现体，不注入采样参数。
默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST，不添加
P0/P1。专属 HTML+Markdown 由 base/zjxm_agdc2_183_html_report.py 生成。
"""

import copy
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_ZJ183_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/chat/completions"
_MARKERS = "<|open|> <|sep|> <|close|>"
_ROUNDS = 4
_NEW_ROUNDS = 3
_FIXTURE_DIR = Path(__file__).parent / "data" / "zjxm_agdc2_183"
_SCENARIO_META: Dict[str, Dict[str, Any]] = {
    "Z02": {
        "file": "xtml_netwrangle_24msg.json",
        "title": "netwrangle 24消息真实失败请求非流式重放",
        "messages": 24, "tools": 8,
        "roles": {"system": 3, "user": 1, "assistant": 8, "tool": 12},
        "system_indices": [0, 2, 7],
    },
    "Z03": {
        "file": "xtml_rust_36msg.json",
        "title": "Rust 36消息高并行Read与salient源码重放",
        "messages": 36, "tools": 12,
        "roles": {"system": 2, "user": 1, "assistant": 11, "tool": 22},
    },
    "Z04": {
        "file": "xtml_rust_17msg.json",
        "title": "Rust 17消息E0596修复后续作重放",
        "messages": 17, "tools": 12,
        "roles": {"system": 2, "user": 1, "assistant": 7, "tool": 7},
    },
    "Z05": {
        "file": "xtml_rust_72msg.json",
        "title": "Rust 72消息长历史与并行Write/Edit重放",
        "messages": 72, "tools": 12,
        "roles": {"system": 2, "user": 1, "assistant": 27, "tool": 42},
    },
}


def _load_nonstream_scenarios() -> Dict[str, Dict[str, Any]]:
    scenarios: Dict[str, Dict[str, Any]] = {}
    for cid, meta in _SCENARIO_META.items():
        payload = json.loads((_FIXTURE_DIR / meta["file"]).read_text(encoding="utf-8"))
        assert not any(key.startswith("bootstrap_") for key in payload)
        assert payload["stream"] is False
        assert "stream_options" not in payload
        assert payload["tool_choice"] == "auto"
        assert payload["temperature"] == 1.0 and payload["top_p"] == 0.95
        assert payload["max_tokens"] == 32768
        assert payload["reasoning_effort"] == "high"
        assert payload["chat_template_kwargs"] == {
            "thinking": True, "thinking_effort": "high",
        }
        assert payload["prompt_cache_options"] == {"mode": "implicit", "ttl": "5m"}
        assert payload["n"] == 1 and payload["logprobs"] is False
        assert payload["frequency_penalty"] == 0.0
        assert payload["presence_penalty"] == 0.0
        messages = payload["messages"]
        assert len(messages) == meta["messages"]
        assert len(payload["tools"]) == meta["tools"]
        assert Counter(message["role"] for message in messages) == Counter(meta["roles"])
        if "system_indices" in meta:
            assert [index for index, message in enumerate(messages)
                    if message["role"] == "system"] == meta["system_indices"]
        assert messages[-1]["role"] == "tool"
        call_ids = {
            fragment["id"] for message in messages if message["role"] == "assistant"
            for fragment in message.get("tool_calls") or []
        }
        result_ids = {
            message["tool_call_id"] for message in messages if message["role"] == "tool"
        }
        assert call_ids == result_ids
        assert "<|" not in json.dumps(payload, ensure_ascii=False)
        scenarios[cid] = {
            "cid": cid,
            "rule": "客户新增生产抓包：原始非流式 auto 请求及完整历史",
            "title": meta["title"],
            "expect": (
                f"连续 {_NEW_ROUNDS} 轮 HTTP 200 非流式 Chat Completion；auto 工具调用时"
                "finish=tool_calls，工具必须已声明、arguments 完整可解析并符合该请求自己的"
                "工具 Schema；auto 正文时 finish=stop 且正文非空；不固定下一步工具或参数值；"
                "usage prompt/completion 为正数且总量一致"
            ),
            "observations": [
                "原请求 stream=false、tool_choice=auto、temperature=1.0、top_p=0.95，未注入新参数",
                "仅移除 router 内部 bootstrap_host/bootstrap_port/bootstrap_room，其他原字段保留",
                "并行调用与乱序结果按 tool_call_id 原样保留；不强制特定下一工具或固定参数值",
            ],
            "payload": payload,
        }
    return scenarios


_NONSTREAM_SCENARIOS = _load_nonstream_scenarios()


def _payload() -> Dict[str, Any]:
    return {
        "stream": True,
        "stream_options": {"include_usage": True},
        "thinking": {"type": "disabled"},
        "messages": [{
            "role": "user",
            "content": "调用 save_content 工具，将下面的内容不做任何修改地放入 content 参数：\n" + _MARKERS,
        }],
        "tools": [{
            "type": "function",
            "function": {
                "name": "save_content",
                "description": "保存原文内容",
                "parameters": {
                    "type": "object",
                    "properties": {"content": {"type": "string"}},
                    "required": ["content"],
                },
            },
        }],
        "tool_choice": "auto",
    }


def _merge_usage(out: Dict[str, Any], frame: Dict[str, Any]) -> None:
    """非空根级 usage 优先；根级缺失时回退 choices，根级不被覆盖。"""
    root_usage = frame.get("usage")
    if isinstance(root_usage, dict) and root_usage:
        out["usage"].update(copy.deepcopy(root_usage))
        out["usage_source"] = "root"
        return
    if out.get("usage_source") == "root":
        return
    for choice in frame.get("choices") or []:
        if not isinstance(choice, dict):
            continue
        choice_usage = choice.get("usage")
        if isinstance(choice_usage, dict) and choice_usage:
            out["usage"].update(copy.deepcopy(choice_usage))
            out["usage_source"] = "choices"
            return


def _merge_tool_call(out: Dict[str, Any], fragment: Dict[str, Any]) -> None:
    calls = out.setdefault("tool_calls", [])
    index = fragment.get("index")
    if not isinstance(index, int):
        index = max(0, len(calls) - 1)
    while len(calls) <= index:
        calls.append({
            "index": len(calls), "type": "function",
            "function": {"name": "", "arguments": ""},
        })
    target = calls[index]
    for key in ("id", "type"):
        if fragment.get(key) is not None:
            target[key] = fragment[key]
    function = fragment.get("function") or {}
    target_function = target.setdefault(
        "function", {"name": "", "arguments": ""})
    if function.get("name"):
        target_function["name"] = function["name"]
    if function.get("arguments") is not None:
        target_function["arguments"] = (
            str(target_function.get("arguments") or "")
            + str(function["arguments"])
        )


def _consume_stream(out: Dict[str, Any], text: str) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if raw == "[DONE]":
            if out["done_line"] is not None:
                out["duplicate_done"] = True
            else:
                out["done_line"] = line_no
            continue
        if out["done_line"] is not None:
            out["data_after_done"] = True
        try:
            frame = json.loads(raw)
        except (TypeError, ValueError):
            out["malformed_data"].append(raw[:500])
            continue
        if not isinstance(frame, dict):
            out["malformed_data"].append(raw[:500])
            continue
        out["frame_count"] += 1
        out["json"] = frame
        if frame.get("id"):
            out["response_id"] = str(frame["id"])
        if frame.get("error"):
            out["errors"].append(frame["error"])
        _merge_usage(out, frame)
        for choice in frame.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            if choice.get("finish_reason"):
                if out["finish_line"] is None:
                    out["finish_line"] = line_no
                out["finish"] = choice["finish_reason"]
            for fragment in delta.get("tool_calls") or []:
                if isinstance(fragment, dict):
                    _merge_tool_call(out, fragment)


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    ) or out.get("response_id")
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        None,
    )
    msh_headers = {
        key: value for key, value in headers.items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": "chat", "path": _PATH,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": out.get("stream"),
            "finish": out.get("finish"),
            "done": out.get("done_line") is not None,
            "usage": out.get("usage"),
            "usage_source": out.get("usage_source"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers), "msh_headers": msh_headers,
            "content_type": content_type, "request_id": request_id,
            "error": out.get("errors") or None,
            "tool_calls": out.get("tool_calls") or [],
            "finish_line": out.get("finish_line"),
            "done_line": out.get("done_line"),
            "malformed_data": out.get("malformed_data") or [],
            "data_after_done": out.get("data_after_done"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _consume_nonstream(out: Dict[str, Any], data: Dict[str, Any]) -> None:
    """解析新增素材的 stream=false Chat Completion，不改变原始工具参数文本。"""
    out["json"] = data
    if data.get("id"):
        out["response_id"] = str(data["id"])
    if data.get("error"):
        out["errors"].append(data["error"])
    if isinstance(data.get("usage"), dict):
        out["usage"] = copy.deepcopy(data["usage"])
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return
    message = choices[0].get("message") or {}
    out["content"] = str(message.get("content") or "")
    out["reasoning"] = str(message.get("reasoning_content") or "")
    out["finish"] = choices[0].get("finish_reason")
    out["tool_calls"] = copy.deepcopy(message.get("tool_calls") or [])


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    actual_stream = bool(payload.get("stream", True))
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
        {"endpoint": _PATH, "stream": actual_stream, "scene": _CURRENT_SCENE},
    )
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "json": None,
        "stream": actual_stream,
        "usage": {}, "usage_source": "", "content": "", "reasoning": "",
        "finish": None, "finish_line": None, "done_line": None,
        "tool_calls": [], "errors": [], "malformed_data": [],
        "data_after_done": False, "duplicate_done": False,
        "frame_count": 0, "response_id": "", "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=True,
        )
        try:
            out["text"] = response.content.decode("utf-8", errors="replace") if response.content else ""
            out["status"] = response.status_code
            out["headers"] = dict(response.headers)
        finally:
            response.close()
    except requests.RequestException as exc:
        out["errors"].append(str(exc))
        out["text"] = str(exc)
    out["elapsed"] = time.time() - started
    if out["text"]:
        if out["stream"]:
            _consume_stream(out, out["text"])
            if out["frame_count"] == 0:
                try:
                    data = json.loads(out["text"])
                except (TypeError, ValueError):
                    data = None
                if isinstance(data, dict):
                    out["json"] = data
                    if data.get("error"):
                        out["errors"].append(data["error"])
                    if isinstance(data.get("usage"), dict):
                        out["usage"] = data["usage"]
        else:
            try:
                data = json.loads(out["text"])
            except (TypeError, ValueError):
                out["malformed_data"].append(out["text"][:500])
            else:
                if isinstance(data, dict):
                    _consume_nonstream(out, data)
                else:
                    out["malformed_data"].append(out["text"][:500])
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         round_no: int) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"Z01 第 {round_no}/{_ROUNDS} 轮"
    _CURRENT_LOGGER = test_logger
    body = _payload()
    body["model"] = api_client.model_name
    return _post(api_client, case, body)


def _check_usage(result: Dict[str, Any], tag: str,
                 failures: List[str]) -> None:
    usage = result.get("usage") or {}
    values = {key: usage.get(key) for key in (
        "prompt_tokens", "completion_tokens", "total_tokens")}
    for key, value in values.items():
        if not isinstance(value, int) or isinstance(value, bool):
            failures.append(f"[{tag}] usage.{key} 缺失或不是整数: {value!r}")
    if any(not isinstance(value, int) or isinstance(value, bool)
           for value in values.values()):
        return
    if values["prompt_tokens"] <= 0 or values["completion_tokens"] <= 0:
        failures.append(
            f"[{tag}] 成功输出不得把 prompt/completion 记 0: {values!r}")
    if values["total_tokens"] != values["prompt_tokens"] + values["completion_tokens"]:
        failures.append(
            f"[{tag}] usage 总量不等于 prompt+completion: {values!r}")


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
    """覆盖客户工具 Schema 所需校验，不把语义正确但 Schema 错误的调用放行。"""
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


def _check_nonstream_tool_calls(result: Dict[str, Any], payload: Dict[str, Any],
                                cid: str, failures: List[str]) -> None:
    calls = result.get("tool_calls") or []
    tools = {
        tool.get("function", {}).get("name"): tool.get("function", {})
        for tool in payload.get("tools") or [] if isinstance(tool, dict)
    }
    if result.get("finish") != "tool_calls":
        failures.append(f"[{cid}] finish_reason={result.get('finish')!r}（应 tool_calls）")
    for index, call in enumerate(calls):
        if not call.get("id"):
            failures.append(f"[{cid}] tool_calls[{index}] 缺少 id")
        function = call.get("function") or {}
        name = function.get("name")
        if name not in tools:
            failures.append(f"[{cid}] tool_calls[{index}] 工具名未在原 tools 中声明: {name!r}")
            continue
        try:
            arguments = json.loads(function.get("arguments") or "")
        except (TypeError, ValueError) as exc:
            failures.append(f"[{cid}] tool_calls[{index}] {name} arguments 不是完整合法 JSON: {exc}")
            continue
        schema = tools[name].get("parameters") or {}
        errors = _schema_errors(arguments, schema, schema)
        if errors:
            failures.append(f"[{cid}] tool_calls[{index}] {name} 参数不符合 Schema: {errors[:4]}")


def _check_nonstream_result(result: Dict[str, Any], tag: str,
                            payload: Dict[str, Any], failures: List[str]) -> str:
    cid = tag
    if result.get("status") != 200:
        failures.append(f"[{cid}] HTTP {result.get('status')}（应 200）")
        return "HTTP 异常"
    headers = result.get("headers") or {}
    content_type = next(
        (str(value) for key, value in headers.items() if key.lower() == "content-type"),
        "",
    )
    if "application/json" not in content_type.lower():
        failures.append(f"[{cid}] 非流式 Content-Type={content_type!r}（应含 application/json）")
    if result.get("errors"):
        failures.append(f"[{cid}] 响应含显式异常: {result['errors']!r}")
    if result.get("malformed_data"):
        failures.append(f"[{cid}] 非流式正文不是完整合法 JSON: {result['malformed_data']!r}")
    data = result.get("json")
    if not isinstance(data, dict):
        failures.append(f"[{cid}] 响应不是正常 Chat JSON 对象")
        return "响应异常"
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        failures.append(f"[{cid}] choices 为空或首项不是对象")
        return "响应异常"
    calls = result.get("tool_calls") or []
    if calls:
        shape = "工具调用"
        _check_nonstream_tool_calls(result, payload, cid, failures)
    else:
        shape = "正文"
        if result.get("finish") != "stop":
            failures.append(f"[{cid}] auto 正文 finish={result.get('finish')!r}（应 stop）")
        if not (result.get("content") or "").strip():
            failures.append(f"[{cid}] auto 正文不得为空")
    _check_usage(result, cid, failures)
    return shape


def _check_result(result: Dict[str, Any], tag: str,
                  failures: List[str]) -> str:
    if result.get("status") != 200:
        failures.append(f"[{tag}] HTTP {result.get('status')}（应 200）")
        return "HTTP 异常"
    headers = result.get("headers") or {}
    content_type = next(
        (str(value) for key, value in headers.items() if key.lower() == "content-type"),
        "",
    )
    if "text/event-stream" not in content_type.lower():
        failures.append(f"[{tag}] Content-Type={content_type!r}（应含 text/event-stream）")
    if result.get("errors"):
        failures.append(
            f"[{tag}] 有效复现请求出现显式异常（客户端可识别，留证）: {result['errors']!r}")
    if result.get("malformed_data"):
        failures.append(f"[{tag}] 存在无法解析的 SSE data: {result['malformed_data']!r}")
    if result.get("done_line") is None:
        failures.append(f"[{tag}] 缺少 [DONE]")
    if result.get("duplicate_done"):
        failures.append(f"[{tag}] 重复出现 [DONE]")
    if result.get("data_after_done"):
        failures.append(f"[{tag}] [DONE] 后仍出现数据帧")
    if result.get("finish_line") is None:
        failures.append(f"[{tag}] 缺少正常 finish_reason")
    elif result.get("done_line") is None or result["finish_line"] > result["done_line"]:
        failures.append(f"[{tag}] finish_reason 必须位于 [DONE] 之前")

    calls = result.get("tool_calls") or []
    if calls:
        shape = "工具调用"
        if result.get("finish") != "tool_calls":
            failures.append(
                f"[{tag}] 实际工具调用轮次 finish={result.get('finish')!r}（官方应 tool_calls）")
        if len(calls) != 1:
            failures.append(f"[{tag}] tool_calls 数量={len(calls)}（官方为 1）")
        else:
            function = calls[0].get("function") or {}
            if function.get("name") != "save_content":
                failures.append(
                    f"[{tag}] 工具名={function.get('name')!r}（应 save_content）")
            raw_arguments = function.get("arguments") or ""
            try:
                arguments = json.loads(raw_arguments)
            except (TypeError, ValueError) as exc:
                failures.append(
                    f"[{tag}] arguments 不是完整可解析 JSON: {exc}; 原文={raw_arguments!r}")
            else:
                if not isinstance(arguments, dict) or arguments.get("content") != _MARKERS:
                    failures.append(
                        f"[{tag}] arguments.content 未原样保留标记: {arguments!r}")
    else:
        shape = "正文"
        if result.get("finish") != "stop":
            failures.append(
                f"[{tag}] 官方正文轮次 finish={result.get('finish')!r}（应 stop）")
        # auto 未调用工具时不强制正文复述标记；content 已在原始 SSE 和摘要中留证。
    _check_usage(result, tag, failures)
    return shape


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _ZJ183_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": _PATH, "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "observations": case.get("observations") or [],
        "rounds": rounds, "endpoint": "chat",
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-183 断言失败 %s 项:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _run_nonstream_scenario(api_client: ModelAPIClient, test_logger,
                            cid: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = copy.deepcopy(_NONSTREAM_SCENARIOS[cid])
    payload = case["payload"]
    failures: List[str] = []
    shapes: List[str] = []
    for round_no in range(1, _NEW_ROUNDS + 1):
        body = copy.deepcopy(payload)
        body["model"] = api_client.model_name
        _CURRENT_SCENE = f"{cid} 第 {round_no}/{_NEW_ROUNDS} 轮"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, body)
        tag = f"{cid} 第 {round_no}/{_NEW_ROUNDS} 轮"
        shape = _check_nonstream_result(result, tag, body, failures)
        shapes.append(shape)
        usage = result.get("usage") or {}
        case["observations"].append(
            f"{tag}：形态={shape}，finish={result.get('finish')!r}，"
            f"request_id={(_PENDING_ROUNDS[-1]['resp_body'].get('request_id') or '')!r}，"
            f"prompt={usage.get('prompt_tokens')!r}，"
            f"completion={usage.get('completion_tokens')!r}，"
            f"显式异常={bool(result.get('errors'))}"
        )
    tool_rounds = shapes.count("工具调用")
    text_rounds = shapes.count("正文")
    case["observations"].append(
        f"本轮覆盖统计：工具调用={tool_rounds}，正文={text_rounds}，"
        f"其他/异常={_NEW_ROUNDS - tool_rounds - text_rounds}"
    )
    if tool_rounds == 0:
        case["observations"].append(
            "本次未触发工具调用分支；auto 正文通过不冒充工具 Schema 分支已覆盖")
    _finish(case, failures, test_logger)


@pytest.mark.zjxm_agdc2_183
class TestZjxmAGDC2_183:
    """AGDC2-183：流式官方分支 + 四个真实非流式长历史场景复验。"""

    def test_01_xtml_stream_tool_or_text_integrity(self, api_client, test_logger):
        case = {
            "cid": "Z01",
            "rule": "九章云极需要整改：XTML 标记文本作为工具参数时流提前结束",
            "title": "XTML 工具调用或官方正文形态完整性与 usage",
            "expect": (
                "连续 4 轮 HTTP 200 SSE；实际工具调用时 save_content arguments 完整可解析、"
                "content 严格等于原始标记串、finish=tool_calls；未调用工具轮次仅要求"
                "finish=stop，正文留证但不强制复述标记；各轮均有正数 prompt/completion usage，正常终结后 "
                "[DONE]；若发生异常须显式可见，禁止半截 JSON 静默结束"
            ),
            "observations": [
                "官方 2026-12-18 两批同请求共 8 次：工具调用/正文各 4 次，均有 usage；正文格式可变",
                "客户整改仅约束实际工具调用轮次；未调用工具正文仅留证，不作标记包含断言",
                "客户端仅核验 usage/异常可见性；实际账单须按请求 ID 在服务端另行对账",
            ],
        }
        failures: List[str] = []
        shapes: List[str] = []
        for round_no in range(1, _ROUNDS + 1):
            result = _run(api_client, test_logger, case, round_no)
            tag = f"Z01 第 {round_no}/{_ROUNDS} 轮"
            shape = _check_result(result, tag, failures)
            shapes.append(shape)
            usage = result.get("usage") or {}
            case["observations"].append(
                f"{tag}：形态={shape}，finish={result.get('finish')!r}，"
                "request_id="
                f"{(_PENDING_ROUNDS[-1]['resp_body'].get('request_id') or '')!r}，"
                f"prompt={usage.get('prompt_tokens')!r}，"
                f"completion={usage.get('completion_tokens')!r}，"
                f"显式异常={bool(result.get('errors'))}"
            )
            test_logger.info(
                "[%s] shape=%s finish=%r usage=%r errors=%r",
                tag, shape, result.get("finish"), usage, result.get("errors"),
            )
        tool_rounds = shapes.count("工具调用")
        text_rounds = shapes.count("正文")
        case["observations"].append(
            f"本轮覆盖统计：工具调用={tool_rounds}，正文={text_rounds}，"
            f"其他/异常={_ROUNDS - tool_rounds - text_rounds}"
        )
        if tool_rounds == 0:
            case["observations"].append(
                "本次未触发工具调用分支；正文通过不冒充工具参数分支已覆盖")
        _finish(case, failures, test_logger)

    def test_02_netwrangle_nonstream_auto_replay(self, api_client, test_logger):
        _run_nonstream_scenario(api_client, test_logger, "Z02")

    def test_03_rust_36msg_nonstream_auto_replay(self, api_client, test_logger):
        _run_nonstream_scenario(api_client, test_logger, "Z03")

    def test_04_rust_17msg_nonstream_auto_replay(self, api_client, test_logger):
        _run_nonstream_scenario(api_client, test_logger, "Z04")

    def test_05_rust_72msg_nonstream_auto_replay(self, api_client, test_logger):
        _run_nonstream_scenario(api_client, test_logger, "Z05")
