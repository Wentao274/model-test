"""杭州灵通云 AGDC2-177 整改核验套件（10 用例）。

来源：ones工单/杭州灵通云/AGDC2-177/lynxtoncloud_整改需求.html 与产品经理口径。
纳入 R2/R4/R6/R7/R8/R11；R1/R3/R5/R9/R10 与官方一致或暂不修改，不添加。

- R02/R04 流式 usage 与键序：唯一长前缀两发，finish 后必须有独立 choices=[]+usage
  帧，choice/top usage 同时存在须一致；命中时顶层与嵌套 cached_tokens>0 且相等，
  未命中时两处 cached_tokens 缺失；所有 chunk 无 template_cached_tokens/logprobs；
  全响应体无 prompt_cache_options；顶层与 usage 键序符合官方样本。冷写计量仅观察。
- R04A/B Chat/Responses 非流式均要求 HTTP 200，且响应体及嵌套字段中不得出现
  prompt_cache_options；R04C Responses 流式按 Moonshot 官方 2026-12-22 样本
  以 response.completed 为最后 JSON 帧（不要求[DONE]），校验顶层/usage 键序、
  非空 usage 仅出现一次，并移除 prompt_cache_options/cache_creation。
- R06 Files：purpose=video 的真实 MP4 multipart POST 要 400；GET /v1/files 要 200。
- R07 长输入：A×1,000,000 + 固定后缀（实测 1,000,013 字符），非流式与
  流式各发一次；均要求 HTTP 200、总完成耗时<=70s、content.strip()==OK，
  记录响应头、首字节、完成和网络块到达时间；流式另要求有效 SSE+[DONE]
  且无传输异常，并记录最大块间隔。不调用官方接口做对比。
- R08 TTL：同前缀冷写后真实等待 390s，两发均要求顶层回显请求的
  prompt_cache_key；首发未命中+有效写入，第二轮 cached_tokens=0或缺失且
  重新写入>0。TTL 与 KEY 分类判定，首轮 KEY 失败不阻断有效基线的复测。
  标记 slow_ttl。
- R11 system 完全无 content 且内嵌 tools：Moonshot 官方 2026-12-22 原始请求
  两发均 HTTP 200+stop+正文1081、无 tool_calls；套件同样两发，每发允许直接
  回答1081或合法 calculate(23*47) 工具调用，不强制工具选择或缓存命中。

报告：全轮次 recorder 保存请求、完整原始响应、HTTP 和耗时，由
base/lty_agdc2_177_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块采样参数豁免。
"""

import codecs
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
            **({"timing_metrics": out["timing_metrics"]}
               if out.get("timing_metrics") else {}),
            "finish": out.get("finish"), "done": out.get("done"),
            "terminal_event": out.get("terminal_event"),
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
                out["terminal_event"] = "[DONE]"
                out["frames"].append({"event": "done", "data": data_text})
                continue
            try:
                frame = json.loads(data_text)
            except (TypeError, ValueError):
                continue
            if isinstance(frame, dict):
                out["frames"].append({"event": frame.get("type") or "", "data": frame})
                out["event_types"].append(frame.get("type") or "")
                # Chat 以 [DONE] 结束；Responses 官方以 response.completed 结束。
                if frame.get("type") == "response.completed":
                    out["done"] = True
                    out["terminal_event"] = "response.completed"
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


_R07_TIME_LIMIT_SECONDS = 70.0
_R07_EXPECTED_CONTENT = "OK"


def _parse_r07_stream_line(line: str, out: Dict[str, Any]) -> None:
    """增量解析一行 Chat SSE，并累计真实正文块数。"""
    if not line.startswith("data:"):
        return
    data_text = line[5:].strip()
    if data_text == "[DONE]":
        out["done"] = True
        out["frames"].append({"event": "done", "data": data_text})
        return
    try:
        frame = json.loads(data_text)
    except (TypeError, ValueError):
        return
    if not isinstance(frame, dict):
        return
    out["frames"].append({"event": frame.get("type") or "", "data": frame})
    out["event_types"].append(frame.get("type") or "")
    out["timing_metrics"]["stream_frame_count"] += 1
    if isinstance(frame.get("usage"), dict):
        out["usage"].update(frame["usage"])
    for choice in frame.get("choices") or []:
        delta = choice.get("delta") or {}
        content = str(delta.get("content") or "")
        if content:
            out["timing_metrics"]["content_chunk_count"] += 1
        out["content"] += content
        out["reasoning"] += str(delta.get("reasoning_content") or "")
        if choice.get("finish_reason"):
            out["finish"] = choice["finish_reason"]


def _post_r07_timed(api_client: ModelAPIClient, case: Dict[str, Any],
                    payload: Dict[str, Any], stream: bool) -> Dict[str, Any]:
    """R07 专用实时传输：首字节、完成及网络块间隔均有客户端时间证据。"""
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
    started = time.perf_counter()
    metrics: Dict[str, Any] = {
        "transport_mode": "sse" if stream else "nonstream",
        "request_character_count": len(payload["messages"][0]["content"]),
        "time_limit_seconds": _R07_TIME_LIMIT_SECONDS,
        "response_headers_elapsed": None,
        "first_byte_elapsed": None,
        "completion_elapsed": None,
        "network_chunk_count": 0,
        "stream_frame_count": 0,
        "content_chunk_count": 0,
        "max_inter_chunk_gap_elapsed": None,
        "chunk_arrival_elapsed": [],
    }
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "json": None,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "done": False, "elapsed": 0, "error": None, "frames": [],
        "event_types": [], "error_type": "", "error_message": "",
        "timing_metrics": metrics,
    }
    response = None
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    text_parts: List[str] = []
    stream_buffer = ""
    previous_chunk_at = None
    max_gap = None
    try:
        # HTTP 层始终流式读取，非流式用例也能分别记录首字节与完整响应时间。
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=_R07_TIME_LIMIT_SECONDS, stream=True)
        metrics["response_headers_elapsed"] = round(time.perf_counter() - started, 3)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        for chunk in response.iter_content(chunk_size=None):
            if not chunk:
                continue
            chunk_at = time.perf_counter()
            elapsed = chunk_at - started
            if metrics["first_byte_elapsed"] is None:
                metrics["first_byte_elapsed"] = round(elapsed, 3)
            if previous_chunk_at is not None:
                gap = chunk_at - previous_chunk_at
                max_gap = gap if max_gap is None else max(max_gap, gap)
            previous_chunk_at = chunk_at
            metrics["network_chunk_count"] += 1
            metrics["chunk_arrival_elapsed"].append(round(elapsed, 3))
            decoded = decoder.decode(chunk)
            text_parts.append(decoded)
            if stream:
                stream_buffer += decoded
                while "\n" in stream_buffer:
                    line, stream_buffer = stream_buffer.split("\n", 1)
                    _parse_r07_stream_line(line.rstrip("\r"), out)
        text_parts.append(decoder.decode(b"", final=True))
        if stream and stream_buffer:
            _parse_r07_stream_line(stream_buffer.rstrip("\r"), out)
        if not stream:
            out["done"] = out["status"] == 200
    except requests.RequestException as exc:
        out["error"] = str(exc)
        out["done"] = False
    finally:
        if response is not None:
            response.close()
        out["elapsed"] = time.perf_counter() - started
        metrics["completion_elapsed"] = round(out["elapsed"], 3)
        if max_gap is not None:
            metrics["max_inter_chunk_gap_elapsed"] = round(max_gap, 3)
    out["text"] = "".join(text_parts) or (out["error"] or "")
    if not stream and out["error"] is None:
        try:
            data = json.loads(out["text"]) if out["text"] else None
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
    _append_round(case, payload, out, stream)
    return out


def _run_long_input(api_client: ModelAPIClient, test_logger,
                    stream: bool) -> None:
    mode = "流式" if stream else "非流式"
    content = "A" * 1000000 + "。以上内容请只回答 OK。"
    payload = {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": content}],
        "max_completion_tokens": 128,
    }
    if stream:
        payload["stream"] = True
    expect = (
        f"HTTP 200；总完成耗时<=70s；content.strip()==OK；记录响应头、首字节、"
        f"完成时间及网络块到达时间"
        + ("；持续读取 SSE 且收到[DONE]、无传输异常，记录最大块间隔" if stream else "")
    )
    case = _case("R07", "R7 1M 字符单消息",
                 f"约100万字符{mode}输入应70秒内返回200并输出OK", expect)
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"R07 {mode} 1M 字符单消息"
    _CURRENT_LOGGER = test_logger
    result = _post_r07_timed(api_client, case, payload, stream)
    failures = []
    if result["status"] != 200:
        failures.append(f"[R07 {mode}] HTTP {result['status']}（应 200），"
                        f"响应截400={result['text'][:400]!r}")
    if result.get("error"):
        failures.append(f"[R07 {mode}] 传输异常：{result['error']}")
    if result["elapsed"] > _R07_TIME_LIMIT_SECONDS:
        failures.append(
            f"[R07 {mode}] 总完成耗时 {result['elapsed']:.3f}s 超过 "
            f"{_R07_TIME_LIMIT_SECONDS:.0f}s")
    actual_content = (result.get("content") or "").strip()
    if actual_content != _R07_EXPECTED_CONTENT:
        failures.append(f"[R07 {mode}] content.strip() 应为 OK，实际={actual_content[:200]!r}")
    if stream:
        if not result.get("done"):
            failures.append("[R07 流式] 未收到 [DONE]，流式响应未正常结束")
        if result["timing_metrics"]["stream_frame_count"] <= 0:
            failures.append("[R07 流式] 未解析到有效 SSE JSON 数据帧")
    _finish(case, failures, test_logger)


def _check_r08_no_cache_hit(result: Dict[str, Any], label: str,
                            failures: List[str]) -> None:
    """缺失与显式 0 均为未命中；顶层和嵌套任一非零都判 TTL 失败。"""
    usage = result.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    top = usage.get("cached_tokens")
    nested = details.get("cached_tokens")
    for location, value in (("顶层", top), ("嵌套", nested)):
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value != 0:
            failures.append(
                f"[{label} TTL] {location} cached_tokens 应为0或缺失（未命中），"
                f"实际={value!r}")
    if (isinstance(top, int) and not isinstance(top, bool)
            and isinstance(nested, int) and not isinstance(nested, bool)
            and top != nested):
        failures.append(
            f"[{label} TTL] 顶层与嵌套 cached_tokens 不一致："
            f"顶层={top}，嵌套={nested}")


def _check_r08_prompt_cache_key(result: Dict[str, Any], expected_key: str,
                                label: str, failures: List[str]) -> None:
    body = result.get("json")
    echoed = body.get("prompt_cache_key") if isinstance(body, dict) else None
    if echoed != expected_key:
        actual = ("字段缺失" if not isinstance(body, dict)
                  or "prompt_cache_key" not in body else repr(echoed))
        failures.append(
            f"[{label} KEY] 响应顶层 prompt_cache_key 应回显 {expected_key!r}，"
            f"实际={actual}")


def _run_ttl_expiry(api_client: ModelAPIClient, test_logger) -> None:
    case = _case(
        "R08", "R8 默认 5m TTL 过期",
        "同前缀390秒后未命中、重新写入且两发回显prompt_cache_key",
        "两发HTTP200且顶层prompt_cache_key==请求键；首发未命中+写入>0；"
        "390s后cached_tokens为0或缺失且重新写入>0")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    nonce = uuid.uuid4().hex[:6]
    cache_key = f"ttl-{nonce}"
    document = f"cache ttl {nonce}. " + ("fixed prefix for cache test. " * 200)
    payload = {"model": api_client.model_name,
               "messages": [{"role": "system", "content": document},
                            {"role": "user", "content": "hi"}],
               "max_completion_tokens": 64, "prompt_cache_key": cache_key}
    failures: List[str] = []
    _CURRENT_SCENE = "R08 首次写入"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, stream=False)
    first_details = (first.get("usage") or {}).get("prompt_tokens_details") or {}
    first_write = first_details.get("cache_write_tokens")
    baseline_valid = True
    if first["status"] != 200:
        failures.append(f"[R08 TTL 首次] HTTP {first['status']}（应 200）")
        baseline_valid = False
    if not isinstance(first_write, int) or isinstance(first_write, bool) or first_write <= 0:
        failures.append(f"[R08 TTL 首次] 有效写入应>0，实际={first_write!r}")
        baseline_valid = False
    if first["status"] == 200:
        _check_r08_no_cache_hit(first, "R08 首次", failures)
        _check_r08_prompt_cache_key(first, cache_key, "R08 首次", failures)
    if not baseline_valid:
        _finish(case, failures, test_logger)
        return

    # KEY 回显失败不掩盖独立 TTL 结论；有效冷写基线仍真实等待 390 秒。
    time.sleep(390)
    _CURRENT_SCENE = "R08 390 秒后回读"
    second = _post(api_client, case, copy.deepcopy(payload), stream=False)
    second_details = (second.get("usage") or {}).get("prompt_tokens_details") or {}
    second_write = second_details.get("cache_write_tokens")
    if second["status"] != 200:
        failures.append(f"[R08 TTL 回读] HTTP {second['status']}（应 200）")
    else:
        _check_r08_no_cache_hit(second, "R08 回读", failures)
        _check_r08_prompt_cache_key(second, cache_key, "R08 回读", failures)
    if not isinstance(second_write, int) or isinstance(second_write, bool) or second_write <= 0:
        failures.append(f"[R08 TTL 回读] 过期后应重新写入>0，实际={second_write!r}")
    _finish(case, failures, test_logger)


def _validate_r11_official_result(result: Dict[str, Any], round_number: int,
                                  failures: List[str]) -> None:
    """官方接受 system.tools：允许直接算答或合法 calculate 工具调用。"""
    label = f"R11 第{round_number}发"
    if result["status"] != 200:
        failures.append(f"[{label}] HTTP {result['status']}（官方为 200），"
                        f"响应截400={result['text'][:400]!r}")
        return
    body = result.get("json") or {}
    choices = body.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    tool_calls = message.get("tool_calls") or []
    finish = result.get("finish")
    content = (result.get("content") or "").strip()
    if not tool_calls:
        if finish != "stop":
            failures.append(f"[{label}] 直接回答时 finish_reason={finish!r}（官方为 stop）")
        if "1081" not in content:
            failures.append(f"[{label}] 直接回答正文应包含 1081，实际={content[:200]!r}")
        return
    if finish != "tool_calls":
        failures.append(f"[{label}] 工具调用时 finish_reason={finish!r}（应为 tool_calls）")
    if len(tool_calls) != 1:
        failures.append(f"[{label}] 应仅调用一次 calculate，实际 tool_calls={len(tool_calls)}")
        return
    call = tool_calls[0]
    function = call.get("function") or {}
    if call.get("type") != "function":
        failures.append(f"[{label}] tool_call.type={call.get('type')!r}（应为 function）")
    if function.get("name") != "calculate":
        failures.append(f"[{label}] 工具名={function.get('name')!r}（应为 calculate）")
    arguments = function.get("arguments")
    try:
        parsed = json.loads(arguments) if isinstance(arguments, str) else None
    except (TypeError, ValueError):
        parsed = None
    expression = parsed.get("expression") if isinstance(parsed, dict) else None
    normalized = "".join(expression.split()) if isinstance(expression, str) else ""
    if normalized not in {"23*47", "23×47", "23x47", "23X47"}:
        failures.append(
            f"[{label}] calculate.arguments 应为合法 expression=23*47，"
            f"实际={arguments!r}")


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
    case = _case(
        "R11", "R11 system 完全无 content",
        "system仅tools无content按官方200接受并正确处理",
        "两发均HTTP200；每发允许stop+正文含1081，或tool_calls+合法"
        "calculate(23*47)；不强制工具调用或缓存命中（Moonshot官方"
        "2026-12-22两发均直接回答）")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    failures = []
    for round_number in (1, 2):
        _CURRENT_SCENE = f"R11 system 完全无 content 第{round_number}发"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, copy.deepcopy(payload), stream=False)
        _validate_r11_official_result(result, round_number, failures)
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
        "Responses 流式键序与官方一致且全响应体无 prompt_cache_options/cache_creation",
        "HTTP 200且最后JSON帧为response.completed；所有帧无prompt_cache_options/"
        "cache_creation；非空usage仅在response.completed出现一次；顶层与usage"
        "键序符合Moonshot官方2026-12-22样本", path="/v1/responses")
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
        frames = [frame["data"] for frame in result.get("frames") or []
                  if isinstance(frame.get("data"), dict)]
        completed_indices = [index for index, frame in enumerate(frames)
                             if frame.get("type") == "response.completed"]
        if not completed_indices or completed_indices[-1] != len(frames) - 1:
            failures.append("[R04C] response.completed 应是最后一个 JSON 数据帧")
        usage_occurrences = []
        for frame in frames:
            for path, _ in _shape_usage_orders(frame):
                usage_occurrences.append((frame.get("type"), path))
        if len(usage_occurrences) != 1:
            failures.append(
                f"[R04C] 非空 usage 应仅在 response.completed 出现一次，"
                f"实际={usage_occurrences!r}")
        elif usage_occurrences[0] != ("response.completed", "$.response.usage"):
            failures.append(
                f"[R04C] 非空 usage 位置不符官方样本：{usage_occurrences[0]!r}")
        _validate_official_shape("R04C", "responses", result, failures)
        for frame in frames:
            for forbidden in ("prompt_cache_options", "cache_creation"):
                for path in _find_key_paths(frame, forbidden):
                    failures.append(f"[R04C] 响应体应移除 {forbidden}：{path}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.lty_agdc2_177
class TestLtyAGDC2_177:
    """AGDC2-177：仅实现 PM 要求整改的 10 个场景。"""

    def test_r2_stream_usage_and_extension_cleanup(self, api_client, test_logger):
        _run_r2(api_client, test_logger)

    def test_r6_files_post_rejected_400(self, api_client, test_logger):
        _run_files(api_client, test_logger, "POST", 400)

    def test_r6_files_get_available_200(self, api_client, test_logger):
        _run_files(api_client, test_logger, "GET", 200)

    def test_r7_nonstream_one_million_characters_returns_ok_within_70s(
            self, api_client, test_logger):
        _run_long_input(api_client, test_logger, stream=False)

    def test_r7_stream_one_million_characters_returns_ok_within_70s(
            self, api_client, test_logger):
        _run_long_input(api_client, test_logger, stream=True)

    @pytest.mark.slow_ttl
    def test_r8_default_ttl_expires_after_390s(self, api_client, test_logger):
        _run_ttl_expiry(api_client, test_logger)

    def test_r11_system_without_content_official_acceptance(self, api_client, test_logger):
        _run_system_without_content(api_client, test_logger)

    def test_r4_chat_nonstream_prompt_cache_options_removed(self, api_client, test_logger):
        _run_r4_nonstream(api_client, test_logger, "chat")

    def test_r4_responses_nonstream_prompt_cache_options_removed(self, api_client, test_logger):
        _run_r4_nonstream(api_client, test_logger, "responses")

    def test_r4_responses_stream_official_shape_and_prompt_cache_options_removed(
            self, api_client, test_logger):
        _run_r4_responses_stream(api_client, test_logger)
