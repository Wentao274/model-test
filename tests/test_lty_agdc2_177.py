"""杭州灵通云 AGDC2-177 整改核验套件（9 用例）。

来源：ones工单/杭州灵通云/AGDC2-177/lynxtoncloud_整改需求.html 与产品经理口径。
纳入 R2/R4/R6/R7/R8/R11；R1/R3/R5/R9/R10 与官方一致或暂不修改，不添加。

- R02/R04 流式 usage 与键序：唯一长前缀两发，finish 后必须有独立 choices=[]+usage
  帧，choice/top usage 同时存在须一致；命中时顶层与嵌套 cached_tokens>0 且相等，
  未命中时两处 cached_tokens 缺失；所有 chunk 无 template_cached_tokens/logprobs；
  全响应体无 prompt_cache_options；顶层与 usage 键序符合官方样本。冷写计量仅观察。
- R04A/B Chat/Responses 非流式均要求 HTTP 200，且响应体及嵌套字段中不得出现
  prompt_cache_options；R04C Responses 流式另按官方 event 样本校验顶层与 usage 键序。
- R06 Files：purpose=video 的真实 MP4 multipart POST 要 400；GET /v1/files 要 200。
- R07 长输入：A×1,000,000 + 固定后缀（约 1,000,018 字符）要求 HTTP 200，
  记录实际耗时，不额外限制生成内容。
- R08 TTL：同前缀冷写后真实等待 390s，第二轮 cached_tokens=0 且重新写入>0；
  不检查 prompt_cache_key 回显。标记 slow_ttl。
- R11 system 完全无 content 且内嵌 tools：要求 HTTP 400 + invalid_request_error，
  错误信息含 missing field content。

报告：全轮次 recorder 保存请求、完整原始响应、HTTP 和耗时，由
base/lty_agdc2_177_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块采样参数豁免。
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

_LTY177_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_VIDEO_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "videos" / "Big_Buck_Bunny_360_10s_1MB.mp4"


# ---------------------------------------------------------------- 请求与录制


def _case(cid: str, rule: str, title: str, expect: str,
          path: str = "/v1/chat/completions") -> Dict[str, Any]:
    return {"cid": cid, "rule": rule, "title": title, "expect": expect,
            "path": path, "endpoint": "chat" if path != "/v1/files" else "files"}


def _append_round(case: Dict[str, Any], payload: Any, out: Dict[str, Any],
                  stream: bool) -> None:
    headers = out.get("headers") or {}
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"], "path": case["path"],
        "req_body": payload if isinstance(payload, dict) else {"multipart": payload},
        "resp_body": {
            "status": out.get("status"), "stream": stream,
            "finish": out.get("finish"), "done": out.get("done"),
            "event_types": out.get("event_types"), "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "", "frames": out.get("frames"),
            "header_count": len(headers),
            "msh_headers": {key: value for key, value in headers.items()
                            if key.lower().startswith(("msh-", "x-msh-"))},
            "content_type": next((value for key, value in headers.items()
                                  if key.lower() == "content-type"), None),
            "error": out.get("error"),
        },
        "status": out.get("status"), "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any], payload: Dict[str, Any],
          stream: bool = False, timeout: Optional[int] = None) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=timeout or api_client.timeout, stream=stream)
        text = response.text or ""
        status = response.status_code
        response_headers = dict(response.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "usage": {},
               "content": "", "reasoning": "", "finish": None, "done": False,
               "elapsed": time.time() - started, "error": str(exc), "frames": []}
        _append_round(case, payload, out, stream)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None, "frames": [],
        "event_types": [], "error_type": "", "error_message": "",
    }
    data = None
    if not stream:
        try:
            data = json.loads(text) if text else None
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            out["json"] = data
            out["usage"] = data.get("usage") or {}
            out["finish"] = data.get("stop_reason")
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
            error = data.get("error")
            if isinstance(error, dict):
                out["error_type"] = str(error.get("type") or "")
                out["error_message"] = str(error.get("message") or "")
    else:
        for line in text.splitlines():
            if not line.startswith("data:"):
                continue
            data_text = line[5:].strip()
            if data_text == "[DONE]":
                out["done"] = True
                out["frames"].append({"event": "done", "data": data_text})
                continue
            try:
                frame = json.loads(data_text)
            except (TypeError, ValueError):
                continue
            if isinstance(frame, dict):
                out["frames"].append({"event": frame.get("type") or "", "data": frame})
                out["event_types"].append(frame.get("type") or "")
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                for choice in frame.get("choices") or []:
                    delta = choice.get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choice.get("finish_reason"):
                        out["finish"] = choice["finish_reason"]
    _append_round(case, payload, out, stream)
    return out


def _post_files(api_client: ModelAPIClient, case: Dict[str, Any],
                method: str) -> Dict[str, Any]:
    headers = {}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/files"
    started = time.time()
    payload: Any = {"method": method, "path": case["path"]}
    try:
        if method == "POST":
            payload = {"purpose": "video", "filename": _VIDEO_PATH.name}
            with _VIDEO_PATH.open("rb") as video:
                response = api_client.session.post(
                    url, data={"purpose": "video"},
                    files={"file": (_VIDEO_PATH.name, video, "video/mp4")},
                    headers=headers, timeout=api_client.timeout)
        else:
            response = api_client.session.get(url, headers=headers,
                                              timeout=api_client.timeout)
        text = response.text or ""
        status = response.status_code
        response_headers = dict(response.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "usage": {},
               "content": "", "reasoning": "", "finish": None, "done": False,
               "elapsed": time.time() - started, "error": str(exc), "frames": []}
        _append_round(case, payload, out, False)
        return out
    out = {"status": status, "headers": response_headers, "text": text,
           "json": None, "usage": {}, "content": "", "reasoning": "",
           "finish": None, "done": status is not None,
           "elapsed": time.time() - started, "error": None, "frames": [],
           "event_types": [], "error_type": "", "error_message": ""}
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        error = data.get("error")
        if isinstance(error, dict):
            out["error_type"] = str(error.get("type") or "")
            out["error_message"] = str(error.get("message") or "")
    _append_round(case, payload, out, False)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _LTY177_RECORDER.append({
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


def _run_status(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
                payload: Dict[str, Any], expected_status: int,
                stream: bool = False, timeout: Optional[int] = None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, payload, stream=stream, timeout=timeout)
    failures = []
    if result["status"] != expected_status:
        failures.append(f"[{case['cid']}] HTTP {result['status']}（应 {expected_status}），"
                        f"响应截400={result['text'][:400]!r}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- R02 流式 usage


def _find_key_paths(obj: Any, target: str, path: str = "$") -> List[str]:
    if isinstance(obj, dict):
        found = []
        for key, value in obj.items():
            child = f"{path}.{key}"
            if key == target:
                found.append(child)
            found.extend(_find_key_paths(value, target, child))
        return found
    if isinstance(obj, list):
        return [item for index, value in enumerate(obj)
                for item in _find_key_paths(value, target, f"{path}[{index}]")]
    return []


def _usage_objects(obj: Any) -> List[Dict[str, Any]]:
    found = []
    if isinstance(obj, dict):
        if isinstance(obj.get("prompt_tokens_details"), dict):
            found.append(obj)
        for value in obj.values():
            found.extend(_usage_objects(value))
    elif isinstance(obj, list):
        for value in obj:
            found.extend(_usage_objects(value))
    return found


_SHAPE_CHAT_USAGE_KEYS = [
    "prompt_tokens", "completion_tokens", "total_tokens",
    "completion_tokens_details", "prompt_tokens_details",
]
_SHAPE_RESPONSE_USAGE_KEYS = [
    "input_tokens", "input_tokens_details", "output_tokens",
    "output_tokens_details", "total_tokens",
]
_SHAPE_RESPONSE_TOP = {
    "response.created": ["type", "sequence_number", "response"],
    "response.in_progress": ["type", "sequence_number", "response"],
    "response.completed": ["type", "sequence_number", "response"],
    "response.output_item.added": ["type", "sequence_number", "output_index", "item"],
    "response.output_item.done": ["type", "sequence_number", "output_index", "item"],
    "response.reasoning_summary_part.added": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
    "response.reasoning_summary_part.done": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
    "response.reasoning_summary_text.delta": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "delta"],
    "response.reasoning_summary_text.done": [
        "type", "sequence_number", "item_id", "output_index", "summary_index", "text"],
    "response.content_part.added": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "part"],
    "response.content_part.done": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "part"],
    "response.output_text.delta": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "delta"],
    "response.output_text.done": [
        "type", "sequence_number", "item_id", "output_index", "content_index", "text"],
}


def _shape_event(frame: Dict[str, Any], endpoint: str) -> str:
    if frame.get("type"):
        return frame["type"]
    if endpoint == "chat":
        choices = frame.get("choices") or []
        if not choices and isinstance(frame.get("usage"), dict):
            return "independent_usage"
        if any(choice.get("finish_reason") for choice in choices):
            return "finish"
        delta = choices[0].get("delta") if choices else {}
        return "delta:" + ",".join((delta or {}).keys())
    return frame.get("object") or "unknown"


def _shape_usage_orders(obj: Any, path: str = "$") -> List[Tuple[str, List[str]]]:
    found: List[Tuple[str, List[str]]] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if key == "usage" and isinstance(value, dict) and value:
                found.append((child, list(value.keys())))
            found.extend(_shape_usage_orders(value, child))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(_shape_usage_orders(value, f"{path}[{index}]"))
    return found


def _validate_official_shape(cid: str, endpoint: str,
                             result: Dict[str, Any], failures: List[str],
                             hit: bool = False) -> None:
    frames = [frame["data"] for frame in result.get("frames") or []
              if isinstance(frame.get("data"), dict)]
    for frame in frames:
        event = _shape_event(frame, endpoint)
        actual_top = list(frame.keys())
        if endpoint == "chat":
            expected_top = ["id", "object", "created", "model", "choices"]
            if event == "independent_usage":
                expected_top = expected_top + ["usage"]
        else:
            expected_top = _SHAPE_RESPONSE_TOP.get(event)
            if event in ("response.output_text.delta", "response.output_text.done"):
                actual_top = [key for key in actual_top if key != "logprobs"]
        if expected_top is None:
            failures.append(f"[{cid}] 未登记官方样本 event={event!r}，顶层键={actual_top}")
        elif actual_top != expected_top:
            failures.append(f"[{cid} {event}] 顶层键序不符：实际={actual_top}，"
                            f"官方={expected_top}")
        expected_usage = list(_SHAPE_CHAT_USAGE_KEYS if endpoint == "chat"
                              else _SHAPE_RESPONSE_USAGE_KEYS)
        if endpoint == "chat" and hit:
            # PM：命中时 usage 顶层 cached_tokens 位于 total_tokens 之后、details 之前。
            expected_usage.insert(3, "cached_tokens")
        for path, actual_usage in _shape_usage_orders(frame):
            if actual_usage != expected_usage:
                failures.append(f"[{cid} {event}] {path} 键序不符：实际={actual_usage}，"
                                f"官方={expected_usage}")


def _validate_r2_result(result: Dict[str, Any], hit: bool, failures: List[str]) -> None:
    frames = [frame["data"] for frame in result.get("frames") or []
              if isinstance(frame.get("data"), dict)]
    if result["status"] != 200:
        failures.append(f"[R02] HTTP {result['status']}（应 200）")
    if not result.get("done"):
        failures.append("[R02] 未收到 [DONE]")
    finish_indices = [index for index, frame in enumerate(frames)
                      if any(choice.get("finish_reason")
                             for choice in frame.get("choices") or [])]
    if not finish_indices:
        failures.append("[R02] 缺少 finish_reason 帧")
        return
    independent = [index for index, frame in enumerate(frames)
                   if (frame.get("choices") == []
                       and isinstance(frame.get("usage"), dict))]
    if not independent:
        failures.append("[R02] finish 后缺少 choices=[] 独立 usage 帧")
    else:
        usage_index = independent[-1]
        if usage_index != len(frames) - 1:
            failures.append("[R02] 独立 usage 帧不是最后一个 JSON 数据帧")

    for frame in frames:
        for path in _find_key_paths(frame, "prompt_cache_options"):
            failures.append(f"[R02] 响应体应移除 prompt_cache_options：{path}")
        for path in _find_key_paths(frame, "template_cached_tokens"):
            failures.append(f"[R02] 应移除 template_cached_tokens：{path}")
        for path in _find_key_paths(frame, "logprobs"):
            failures.append(f"[R02] chunk 应移除 logprobs：{path}")
        top_usage = frame.get("usage")
        choice_usages = [choice.get("usage") for choice in frame.get("choices") or []
                         if isinstance(choice.get("usage"), dict)]
        if isinstance(top_usage, dict) and choice_usages:
            for choice_usage in choice_usages:
                if choice_usage != top_usage:
                    failures.append("[R02] choices[].usage 与顶层 usage 数值不一致："
                                    f"choice={choice_usage!r} / top={top_usage!r}")

    for usage in _usage_objects(frames):
        details = usage.get("prompt_tokens_details") or {}
        nested = details.get("cached_tokens")
        top = usage.get("cached_tokens")
        if hit:
            if not isinstance(nested, int) or isinstance(nested, bool) or nested <= 0:
                failures.append(f"[R02] 命中时 prompt_tokens_details.cached_tokens 应>0，实际={nested!r}")
            if not isinstance(top, int) or isinstance(top, bool) or top != nested:
                failures.append("[R02] 命中时顶层 cached_tokens 缺失或与嵌套值不一致："
                                f"顶层={top!r}, 嵌套={nested!r}")
        else:
            if "cached_tokens" in usage:
                failures.append("[R02] 未命中时顶层 cached_tokens 应移除")
            if "cached_tokens" in details:
                failures.append("[R02] 未命中时 prompt_tokens_details.cached_tokens 应移除")
    if result["status"] == 200 and result.get("done") and frames:
        _validate_official_shape("R02", "chat", result, failures, hit=hit)


def _run_r2(api_client: ModelAPIClient, test_logger) -> None:
    case = _case(
        "R02", "R2 流式独立 usage 与字段清理",
        "finish 后独立 usage、命中 cached_tokens 一致且扩展字段移除",
        "两发均 200+[DONE]；独立 choices=[]+usage 为末帧；choice/top 一致；"
        "命中顶层/嵌套 cached_tokens>0 且相等；未命中移除；"
        "无 template_cached_tokens/logprobs；全响应体无 prompt_cache_options；"
        "顶层与 usage 键序符合官方样本")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    nonce = uuid.uuid4().hex
    document = f"cache ttl {nonce}. " + ("fixed prefix for cache test. " * 200)
    payload = {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": document},
            {"role": "user", "content": "Reply OK"},
        ],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_completion_tokens": 64,
        "prompt_cache_key": f"ttl-{nonce}",
    }
    failures: List[str] = []
    for hit in (False, True):
        _CURRENT_SCENE = "R02 缓存命中" if hit else "R02 冷写"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, copy.deepcopy(payload), stream=True)
        _validate_r2_result(result, hit=hit, failures=failures)
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 其他场景


def _run_files(api_client: ModelAPIClient, test_logger, method: str,
               expected_status: int) -> None:
    case = _case("R06", "R6 Files API 状态整改",
                 f"Files {method} 应返回 {expected_status}",
                 f"HTTP {expected_status}（按 PM 最新口径）", path="/v1/files")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"R06 Files {method}"
    _CURRENT_LOGGER = test_logger
    result = _post_files(api_client, case, method)
    failures = []
    if result["status"] != expected_status:
        failures.append(f"[R06 {method}] HTTP {result['status']}（应 {expected_status}），"
                        f"响应截400={result['text'][:400]!r}")
    _finish(case, failures, test_logger)


def _run_long_input(api_client: ModelAPIClient, test_logger) -> None:
    payload = {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "A" * 1000000 + "。以上内容请只回答 OK。"}],
        "max_completion_tokens": 128,
    }
    case = _case("R07", "R7 1M 字符单消息",
                 "约 1000018 字符输入应 HTTP 200 并记录耗时",
                 "HTTP 200（PM 目标约 70s；仅记录实际耗时，不限制生成内容）")
    _run_status(api_client, test_logger, case, payload, 200, timeout=180)


def _run_ttl_expiry(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("R08", "R8 默认 5m TTL 过期",
                 "同前缀 390 秒后 cached_tokens=0 且重新写入>0",
                 "首发有效写入>0；390s 后 cached_tokens=0 且重新写入>0")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    nonce = uuid.uuid4().hex[:6]
    document = f"cache ttl {nonce}. " + ("fixed prefix for cache test. " * 200)
    payload = {"model": api_client.model_name,
               "messages": [{"role": "system", "content": document},
                            {"role": "user", "content": "hi"}],
               "max_completion_tokens": 64, "prompt_cache_key": f"ttl-{nonce}"}
    failures: List[str] = []
    _CURRENT_SCENE = "R08 首次写入"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, stream=False)
    first_details = (first.get("usage") or {}).get("prompt_tokens_details") or {}
    first_write = first_details.get("cache_write_tokens")
    if first["status"] != 200:
        failures.append(f"[R08 首次] HTTP {first['status']}（应 200）")
    if not isinstance(first_write, int) or isinstance(first_write, bool) or first_write <= 0:
        failures.append(f"[R08 首次] 有效写入应>0，实际={first_write!r}")
    if failures:
        _finish(case, failures, test_logger)
        return
    time.sleep(390)
    _CURRENT_SCENE = "R08 390 秒后回读"
    second = _post(api_client, case, copy.deepcopy(payload), stream=False)
    second_details = (second.get("usage") or {}).get("prompt_tokens_details") or {}
    second_cached = second_details.get("cached_tokens")
    second_write = second_details.get("cache_write_tokens")
    if second["status"] != 200:
        failures.append(f"[R08 回读] HTTP {second['status']}（应 200）")
    if second_cached != 0:
        failures.append(f"[R08] 390s 后 cached_tokens 应=0，实际={second_cached!r}")
    if not isinstance(second_write, int) or isinstance(second_write, bool) or second_write <= 0:
        failures.append(f"[R08] 过期后应重新写入>0，实际={second_write!r}")
    _finish(case, failures, test_logger)


def _run_system_without_content(api_client: ModelAPIClient, test_logger) -> None:
    payload = {
        "model": api_client.model_name,
        "messages": [
            {"role": "user", "content": "计算 23 乘以 47。"},
            {"role": "system", "tools": [{"type": "function", "function": {
                "name": "calculate", "description": "计算算术表达式",
                "parameters": {"type": "object", "properties": {
                    "expression": {"type": "string"}}, "required": ["expression"]}}}]},
        ],
        "max_completion_tokens": 2048,
    }
    case = _case("R11", "R11 system 完全无 content",
                 "system 仅 tools 无 content 应 HTTP 400",
                 "HTTP 400 + invalid_request_error，错误信息含 missing field content")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "R11 system 完全无 content"
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, payload, stream=False)
    failures = []
    if result["status"] != 400:
        failures.append(f"[R11] HTTP {result['status']}（应 400），响应截400={result['text'][:400]!r}")
    if result["error_type"] != "invalid_request_error":
        failures.append(f"[R11] error.type={result['error_type']!r}（应 invalid_request_error）")
    if "missing field `content`" not in result["error_message"]:
        failures.append(f"[R11] 错误信息应含 missing field `content`：{result['error_message'][:400]!r}")
    _finish(case, failures, test_logger)


def _responses_probe_payload(api_client: ModelAPIClient,
                             stream: bool) -> Dict[str, Any]:
    nonce = uuid.uuid4().hex
    document = f"cache ttl {nonce}. " + ("fixed prefix for cache test. " * 200)
    return {
        "model": api_client.model_name,
        "input": [
            {"role": "system", "content": document},
            {"role": "user", "content": "Reply OK"},
        ],
        "max_output_tokens": 64,
        "store": False,
        "stream": stream,
        "prompt_cache_key": f"ttl-{nonce}",
    }


def _run_r4_nonstream(api_client: ModelAPIClient, test_logger,
                      endpoint: str) -> None:
    cid = "R04A" if endpoint == "chat" else "R04B"
    case = _case(
        cid, "R4 非流式响应体扩展字段清理",
        f"{endpoint} 非流式响应不得出现 prompt_cache_options",
        "HTTP 200；响应体及嵌套字段中不得出现 prompt_cache_options",
        path=("/v1/chat/completions" if endpoint == "chat" else "/v1/responses"))
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{cid} {endpoint} 非流式"
    _CURRENT_LOGGER = test_logger
    payload = (_single_tool_payload_for_r4(api_client, endpoint)
               if endpoint == "chat" else _responses_probe_payload(api_client, False))
    result = _post(api_client, case, payload, stream=False)
    failures = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    else:
        for path in _find_key_paths(result.get("json"), "prompt_cache_options"):
            failures.append(f"[{cid}] 响应体应移除 prompt_cache_options：{path}")
    _finish(case, failures, test_logger)


def _single_tool_payload_for_r4(api_client: ModelAPIClient,
                                endpoint: str) -> Dict[str, Any]:
    nonce = uuid.uuid4().hex
    document = f"cache ttl {nonce}. " + ("fixed prefix for cache test. " * 200)
    return {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": document},
            {"role": "user", "content": "Reply OK"},
        ],
        "max_completion_tokens": 64,
        "prompt_cache_key": f"ttl-{nonce}",
    }


def _run_r4_responses_stream(api_client: ModelAPIClient, test_logger) -> None:
    case = _case(
        "R04C", "R4 Responses 流式键序与扩展字段清理",
        "Responses 流式键序与官方一致且全响应体无 prompt_cache_options",
        "HTTP 200 且正常结束；所有帧及嵌套字段无 prompt_cache_options；"
        "顶层与 usage 键序符合官方样本", path="/v1/responses")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "R04C Responses 流式"
    _CURRENT_LOGGER = test_logger
    payload = _responses_probe_payload(api_client, True)
    result = _post(api_client, case, payload, stream=True)
    failures = []
    if result["status"] != 200:
        failures.append(f"[R04C] HTTP {result['status']}（应 200）")
    if not result.get("done"):
        failures.append("[R04C] 流式未正常结束")
    if result["status"] == 200 and result.get("done"):
        _validate_official_shape("R04C", "responses", result, failures)
        for frame in result.get("frames") or []:
            for path in _find_key_paths(frame["data"], "prompt_cache_options"):
                failures.append(f"[R04C] 响应体应移除 prompt_cache_options：{path}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.lty_agdc2_177
class TestLtyAGDC2_177:
    """AGDC2-177：仅实现 PM 要求整改的 9 个场景。"""

    def test_r2_stream_usage_and_extension_cleanup(self, api_client, test_logger):
        _run_r2(api_client, test_logger)

    def test_r6_files_post_rejected_400(self, api_client, test_logger):
        _run_files(api_client, test_logger, "POST", 400)

    def test_r6_files_get_available_200(self, api_client, test_logger):
        _run_files(api_client, test_logger, "GET", 200)

    def test_r7_one_million_characters_returns_200(self, api_client, test_logger):
        _run_long_input(api_client, test_logger)

    @pytest.mark.slow_ttl
    def test_r8_default_ttl_expires_after_390s(self, api_client, test_logger):
        _run_ttl_expiry(api_client, test_logger)

    def test_r11_system_without_content_rejected_400(self, api_client, test_logger):
        _run_system_without_content(api_client, test_logger)

    def test_r4_chat_nonstream_prompt_cache_options_removed(self, api_client, test_logger):
        _run_r4_nonstream(api_client, test_logger, "chat")

    def test_r4_responses_nonstream_prompt_cache_options_removed(self, api_client, test_logger):
        _run_r4_nonstream(api_client, test_logger, "responses")

    def test_r4_responses_stream_official_shape_and_prompt_cache_options_removed(
            self, api_client, test_logger):
        _run_r4_responses_stream(api_client, test_logger)
