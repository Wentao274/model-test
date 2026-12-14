"""派欧云 AGDC2-148 全量 37 用例重放与官号一致性核验。

数据源 tests/data/pioy_agdc2_148_cases.json 包含 vendor-report-kimi-k3.1-
2026-12-07.html 结构化提取的 35 用例、65 个请求步骤，保留原始请求体、
流式标记、分组与断言（含 class=空的跳过断言）；另含 P36/P37 两个
非客户原始报告问题的补充工单场景，共 37 用例、67 个请求步骤。本套件
不是只回放失败 4 例，而是全部执行；报告 CSS 与
template-group/case-group/details.case 结构直接复刻 vendor HTML。

执行器支持 http_status、jsonpath_eq/gt/gte/contains/exists/not_exists/
not_empty/len_gt、finish_reason、usage_range、json_object、json_schema、
sse_done/sse_has_chunks 与 assertion_expression（具体断言聚合求值）。
流式响应聚合为 Chat Completion 形态后复用同一 JSONPath 逻辑；class 为空
的断言只留证不判（对应原报告跳过项）。

Jenkins：仅 marker 执行（pioy_agdc2_148，不进 SPECIFIC_TEST；默认收集
排除，显式点名执行）。报告由 base/pioy_agdc2_148_html_report.py 生成，
样式与原 vendor HTML 一致。
"""

import copy
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_DATA_PATH = Path(__file__).parent / "data" / "pioy_agdc2_148_cases.json"
_CASES = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
_PIOY_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_MISSING = object()


# ---------------------------------------------------------------- 请求引擎


def _append_round(case: Dict[str, Any], step: Dict[str, Any],
                  result: Dict[str, Any]) -> None:
    msh_headers = {
        k: v for k, v in (result.get("headers") or {}).items()
        if k.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": "/v1/chat/completions",
        "req_body": step["request"],
        "resp_body": {
            "status": result.get("status"),
            "finish": result.get("finish"),
            "done": result.get("done"),
            "usage": result.get("usage"),
            "content": (result.get("content") or "")[:600],
            "reasoning": (result.get("reasoning") or "")[:300],
            "text_head": (result.get("text") or "")[:500],
            "raw_response": result.get("text") or "",
            "block_types": result.get("block_types"),
            "tool_calls": result.get("tool_calls"),
            "header_count": len(result.get("headers") or {}),
            "msh_headers": msh_headers,
            "chunks": result.get("chunks"),
            "assertions": result.get("evaluated", []),
        },
        "status": result.get("status"),
        "elapsed": round(result.get("elapsed") or 0, 3),
    })


def _send(api_client: ModelAPIClient, step: Dict[str, Any]) -> Dict[str, Any]:
    payload = copy.deepcopy(step["request"])
    payload["model"] = api_client.model_name
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": "/v1/chat/completions", "stream": step["stream"],
         "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=step["stream"])
    except Exception as exc:
        result = {"status": None, "headers": {}, "text": str(exc),
                  "usage": {}, "json": None, "content": "", "reasoning": "",
                  "finish": None, "done": False, "elapsed": time.time() - started,
                  "tool_calls": [], "block_types": [], "chunks": [],
                  "error": str(exc)}
        _append_round(step, step, result)
        return result
    elapsed = time.time() - started
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": resp.text, "usage": {}, "json": None, "content": "",
        "reasoning": "", "finish": None, "done": False, "elapsed": elapsed,
        "tool_calls": [], "block_types": [], "chunks": [], "error": None,
    }
    if not step["stream"]:
        try:
            data = resp.json()
        except ValueError:
            _append_round(step, step, out)
            return out
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
            out["tool_calls"] = message.get("tool_calls") or []
            out["logprobs"] = message.get("logprobs")
        out["done"] = resp.status_code == 200
        _append_round(step, step, out)
        return out

    # SSE：若是错误 JSON 而非事件流，按普通 JSON 错误体留证。
    text = resp.text or ""
    if "text/event-stream" not in (resp.headers.get("Content-Type") or "").lower() \
            and not text.lstrip().startswith("data:"):
        try:
            out["json"] = resp.json()
        except ValueError:
            pass
        _append_round(step, step, out)
        return out
    tool_by_index: Dict[int, Dict[str, Any]] = {}
    for raw in resp.iter_lines():
        if not raw:
            continue
        line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            out["done"] = True
            continue
        try:
            frame = json.loads(data_str)
        except ValueError:
            continue
        out["chunks"].append(data_str)
        out["json"] = frame
        choices = frame.get("choices") or []
        usage = frame.get("usage")
        if not isinstance(usage, dict) and choices:
            usage = choices[0].get("usage")
        if isinstance(usage, dict) and usage:
            out["usage"].update(usage)
        for choice in choices:
            delta = choice.get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            for call in delta.get("tool_calls") or []:
                idx = call.get("index", 0)
                target = tool_by_index.setdefault(idx, {
                    "id": call.get("id"), "type": call.get("type"),
                    "function": {"name": None, "arguments": ""},
                })
                if call.get("id"):
                    target["id"] = call["id"]
                if call.get("type"):
                    target["type"] = call["type"]
                fn = call.get("function") or {}
                if fn.get("name"):
                    target["function"]["name"] = fn["name"]
                target["function"]["arguments"] = (
                    target["function"].get("arguments") or "") + str(
                        fn.get("arguments") or "")
            if choice.get("finish_reason"):
                out["finish"] = choice["finish_reason"]
            if choice.get("logprobs") is not None:
                out["logprobs"] = choice["logprobs"]
    out["tool_calls"] = [tool_by_index[k] for k in sorted(tool_by_index)]
    if out["tool_calls"]:
        out["block_types"].append("tool_calls")
    # 聚合为 Chat Completion 结构，供原 JSONPath 断言复用。
    if out["json"] is None:
        out["json"] = {}
    out["json"]["choices"] = [{
        "index": 0,
        "message": {
            "role": "assistant",
            "content": out["content"],
            "reasoning_content": out["reasoning"],
            "tool_calls": out["tool_calls"],
            "logprobs": out.get("logprobs"),
        },
        "finish_reason": out["finish"],
    }]
    out["json"]["usage"] = out["usage"]
    _append_round(step, step, out)
    return out


# ---------------------------------------------------------------- JSONPath 与断言


def _path_value(obj: Any, path: str) -> Any:
    current = obj
    if not path.startswith("$."):
        return _MISSING
    for key, index in re.findall(r"([^\.\[\]]+)|\[(\d+)\]", path[2:]):
        if key:
            if not isinstance(current, dict) or key not in current:
                return _MISSING
            current = current[key]
        else:
            idx = int(index)
            if not isinstance(current, list) or idx >= len(current):
                return _MISSING
            current = current[idx]
    return current


def _expected(raw: str) -> Any:
    value = raw.strip()
    lowered = value.lower()
    if lowered in ("null", "nil", "<nil>"):
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _expected_from_text(text: str, kind: str) -> Tuple[str, Any]:
    if kind == "http_status":
        match = re.search(r"status=(\d+) 期望 (\d+)", text)
        return "status", int(match.group(2)) if match else 200
    if kind == "finish_reason":
        return "finish", text.rsplit(" ", 1)[-1].strip()
    if kind == "usage_range":
        path = re.search(r"(usage\.[a-zA-Z0-9_\.]+)=", text)
        bounds = re.search(r"∈\[(\d+),(\d+)\]", text)
        return (f"$.{path.group(1)}" if path else "",
                (int(bounds.group(1)), int(bounds.group(2))))
    if kind in ("jsonpath_gt", "jsonpath_gte", "jsonpath_len_gt"):
        path = re.search(r"(\$\.[A-Za-z0-9_\[\]\.]+)", text)
        numbers = list(re.finditer(r"(?:>=?|≥|＞|大于等于|大于)\s*(\d+)", text))
        number = numbers[-1] if numbers else None
        return (path.group(1) if path else "",
                int(number.group(1)) if number else None)
    if kind == "jsonpath_contains":
        path = re.search(r"(\$\.[A-Za-z0-9_\[\]\.]+)", text)
        phrase = re.search(r'"([^"]+)"', text)
        return (path.group(1) if path else "",
                phrase.group(1) if phrase else "")
    match = re.search(r"(\$\.[A-Za-z0-9_\[\]\.]+)=([^=]*?) 期望 (.*)$", text)
    if match:
        return match.group(1), _expected(match.group(3))
    path_match = re.search(r"(\$\.[A-Za-z0-9_\[\]\.]+)", text)
    return path_match.group(1) if path_match else "", None


def _eval_assertion(assertion: Dict[str, Any], result: Dict[str, Any],
                    request: Dict[str, Any]) -> Tuple[bool, str, bool]:
    kind = assertion["kind"]
    text = assertion["text"]
    path, expected = _expected_from_text(text, kind)
    actual = _path_value(result.get("json"), path) if path else None
    ok = True
    detail = "<缺失>" if actual is _MISSING else actual
    if kind == "http_status":
        ok = result["status"] == expected
        detail = result["status"]
    elif kind == "finish_reason":
        ok = result.get("finish") == expected
        detail = result.get("finish")
    elif kind == "jsonpath_eq":
        ok = actual == expected
    elif kind == "jsonpath_gt":
        ok = isinstance(actual, (int, float)) and actual > expected
    elif kind == "jsonpath_gte":
        ok = isinstance(actual, (int, float)) and actual >= expected
    elif kind == "jsonpath_contains":
        ok = isinstance(actual, str) and str(expected) in actual
    elif kind == "jsonpath_exists":
        ok = actual is not _MISSING and actual is not None
    elif kind == "jsonpath_not_exists":
        ok = actual is _MISSING or actual is None
    elif kind == "jsonpath_not_empty":
        ok = actual is not _MISSING and actual not in (None, "", [], {})
    elif kind == "jsonpath_len_gt":
        ok = actual is not _MISSING and len(str(actual)) > expected
    elif kind == "usage_range":
        lo, hi = expected
        ok = isinstance(actual, (int, float)) and lo <= actual <= hi
    elif kind == "json_object":
        try:
            parsed = json.loads(result.get("content") or "")
            ok = isinstance(parsed, dict)
            detail = parsed
        except (ValueError, TypeError):
            ok = False
            detail = result.get("content")
    elif kind == "json_schema":
        schema = (((request.get("response_format") or {}).get("json_schema") or {})
                  .get("schema") or {})
        try:
            parsed = json.loads(result.get("content") or "")
            ok = _validate_schema(parsed, schema)
            detail = parsed
        except (ValueError, TypeError):
            ok = False
            detail = result.get("content")
    elif kind == "sse_done":
        ok = result.get("done") is True
        detail = result.get("done")
    elif kind == "sse_has_chunks":
        ok = len(result.get("chunks") or []) > 0
        detail = len(result.get("chunks") or [])
    elif kind == "assertion_expression":
        # 原报告抽象 A-F 无字段映射，以本步骤其他具体断言的聚合结果求值。
        ok = True
        detail = "具体断言聚合"
    else:
        ok = False
        detail = f"未支持断言类型 {kind}"
    return ok, detail, False


def _validate_schema(value: Any, schema: Dict[str, Any]) -> bool:
    if not schema:
        return True
    stype = schema.get("type")
    if stype == "object":
        if not isinstance(value, dict):
            return False
        for key in schema.get("required") or []:
            if key not in value:
                return False
        properties = schema.get("properties") or {}
        if schema.get("additionalProperties") is False:
            if any(key not in properties for key in value):
                return False
        for key, child in properties.items():
            if key in value and not _validate_schema(value[key], child):
                return False
        return True
    if stype == "array":
        if not isinstance(value, list):
            return False
        items = schema.get("items")
        return not items or all(_validate_schema(item, items) for item in value)
    if stype == "string":
        if not isinstance(value, str):
            return False
    elif stype == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False
    elif stype == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
    elif stype == "boolean":
        if not isinstance(value, bool):
            return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    return True


# ---------------------------------------------------------------- 用例执行


def _execute_case(case: Dict[str, Any], api_client: ModelAPIClient,
                  test_logger) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    failures: List[str] = []
    case_start = time.time()
    for step in case["steps"]:
        _CURRENT_SCENE = f"P{case['index']:02d} {step['name']}"
        _CURRENT_LOGGER = test_logger
        result = _send(api_client, step)
        test_logger.info(f"[{case['index']:02d} {step['name']}] HTTP "
                         f"{result['status']}，耗时={result['elapsed']:.2f}s")
        evaluated: List[Dict[str, Any]] = []
        for assertion in step["assertions"]:
            if not assertion.get("class"):
                # 原报告 class 为空 = 跳过，只留证不判。
                evaluated.append({**assertion, "skipped": True})
                continue
            if assertion["kind"] == "assertion_expression":
                # 在全部具体断言之后求值：有失败则表达式不成立。
                ok = not failures
                detail = "具体断言聚合"
            else:
                ok, detail, _ = _eval_assertion(assertion, result,
                                                step["request"])
            evaluated.append({**assertion, "ok": ok, "actual": detail,
                              "skipped": False})
            if not ok:
                failures.append(
                    f"[P{case['index']:02d} {step['name']}] "
                    f"{assertion['text']}（实测 {detail!r}）")
        result["evaluated"] = evaluated
        _PENDING_ROUNDS[-1]["resp_body"]["assertions"] = evaluated
        # 原配置 waiting_time=5 的 max/high 交替场景，步骤间等待 5s。
        if case["index"] == 15:
            time.sleep(5)
    _finish_case(case, failures, test_logger, case_start)


def _finish_case(case: Dict[str, Any], failures: List[str], test_logger,
                 case_start: float) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    _PIOY_RECORDER.append({
        "cid": f"P{case['index']:02d}",
        "rule": case["group"],
        "title": case["name"],
        "protocol": "chat",
        "path": "/v1/chat/completions",
        "expect": case["description"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": "chat",
        "req_body": rounds[-1]["req_body"] if rounds else None,
        "resp_body": rounds[-1]["resp_body"] if rounds else None,
        "status": rounds[-1]["status"] if rounds else None,
        "elapsed": round(time.time() - case_start, 3),
        "template": case["template"],
        "group": case["group"],
        "index": case["index"],
        "source_note": case.get("source_note", ""),
    })
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[P{case['index']:02d}] {case['name']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


@pytest.mark.pioy_agdc2_148
@pytest.mark.parametrize("case", _CASES,
                         ids=lambda c: f"P{c['index']:02d}")
def test_vendor_case(case: Dict[str, Any], api_client: ModelAPIClient,
                     test_logger) -> None:
    """执行 vendor 单用例（全部请求步骤后统一收口）。"""
    _execute_case(case, api_client, test_logger)
