"""深空数能 AGDC2-211 四个客户问题复验（5 用例，37 轮）。

只按产品经理验收标准与官方对比行为设计，不调用官方接口：
- L20：logprobs=true+top_logprobs=20，正文恰好 4 帧且结束帧也含
  top_logprobs=20 的完整候选，覆盖 2026-12-07 OOM 事故场景不得再现。
- TN：嵌套 arguments.contents 的 4016 字符 HTML 至少覆盖 349 个 SSE 帧；
  TF：扁平 contents 至少覆盖 342 帧；参数 JSON 与 HTML 原文完全一致，
  finish_reason=tool_calls，且不得混入异常正文帧。
- IO：image_url.detail=original 与 auto/low/high 全部 HTTP 200，正常理解
  1x1 红色 PNG，不得进入 assistant 工具调用校验路径。
- SDIS/KDISALL：disabled effort=high 与 keep=all 各 15 轮，响应任何层级
  均不得出现 reasoning_content 键；reasoning_tokens 若存在必须为 0。

模型名由运行配置注入，其余请求字段按原资料保留，不注入采样参数。
默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import base64
import copy
import json
import re
import struct
import time
import zlib
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SKSN211_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CHAT_PATH = "/v1/chat/completions"
_LOGPROBS_PROMPT = "Reply exactly with this line: The lake is blue and the trees are green."
_LOGPROBS_EXPECTED_CONTENT = "The lake is blue and the trees are green."
_NESTED_MIN_HITS = 349
_FLAT_MIN_HITS = 342
_REFUSAL_PATTERNS = (
    "没有收到", "未收到", "无法观看", "无法识别", "不支持图片", "不能处理图片",
    "cannot see", "can't see", "not supported", "no image",
)


def _case(cid: str, title: str, expect: str, rounds: int) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "expect": expect,
        "expected_rounds": rounds, "endpoint": "chat", "path": _CHAT_PATH,
    }


def _html() -> str:
    prefix = "<!doctype html><html><head><title>Library</title></head><body><table>\n"
    rows = "".join(
        f'<tr data-id="B{index:03d}"><td>Book {index:03d}</td>'
        f'<td>Shelf {index % 9 + 1}</td><td>{index % 17 + 1} copies</td></tr>\n'
        for index in range(1, 53)
    )
    return prefix + rows + "</table></body></html>"


def _red_png_data_url() -> str:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    raw = b"\x00\xff\x00\x00\xff"
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def _payload(api_client: ModelAPIClient, scenario: str) -> Dict[str, Any]:
    if scenario == "logprobs":
        return {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": _LOGPROBS_PROMPT}],
            "stream": True,
            "thinking": {"type": "disabled"},
            "max_tokens": 128,
            "logprobs": True,
            "top_logprobs": 20,
        }
    if scenario in {"nested", "flat"}:
        html = _html()
        if scenario == "nested":
            tool_name = "CallMcpTool"
            prompt = (
                "Call CallMcpTool exactly once. Do not output explanations. "
                "Set server to \"demo\" and toolName to \"write_html\". "
                "Copy the entire HTML below verbatim into arguments.contents, "
                "preserving all rows, newlines and quotes. Do not abbreviate or use placeholders.\n"
            )
            tool = {
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": "Accept the complete HTML page for a local test.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "server": {"type": "string"},
                            "toolName": {"type": "string"},
                            "arguments": {
                                "type": "object",
                                "properties": {"contents": {"type": "string"}},
                                "required": ["contents"],
                            },
                        },
                        "required": ["server", "toolName", "arguments"],
                    },
                },
            }
        else:
            tool_name = "write_html"
            prompt = (
                "Call write_html exactly once. Do not output explanations. "
                "Copy the entire HTML below verbatim into contents, preserving all rows, "
                "newlines and quotes. Do not abbreviate or use placeholders.\n"
            )
            tool = {
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": "Accept the complete HTML page for a local test.",
                    "parameters": {
                        "type": "object",
                        "properties": {"contents": {"type": "string"}},
                        "required": ["contents"],
                    },
                },
            }
        return {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": prompt + html}],
            "stream": True,
            "thinking": {"type": "disabled"},
            "max_tokens": 8192,
            "tools": [tool],
        }
    if scenario == "image":
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reply with one word naming the color of this image."},
                    {"type": "image_url", "image_url": {"url": _red_png_data_url(), "detail": "original"}},
                ],
            }],
            "stream": True,
            "max_tokens": 1024,
        }
    if scenario in {"effort_high", "keep_all"}:
        thinking = ({"type": "disabled", "effort": "high"} if scenario == "effort_high"
                    else {"type": "disabled", "keep": "all"})
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": "笼中有鸡和兔，共有35个头、94只脚。鸡和兔分别有多少只？请给出计算过程和答案。",
            }],
            "max_tokens": 4096,
            "thinking": thinking,
        }
    raise ValueError(f"未知场景: {scenario}")


def _post(api_client: ModelAPIClient, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _CHAT_PATH, "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "frames": [], "done": False, "content": "",
        "finish": None, "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_CHAT_PATH}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=stream)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
        )
        if stream:
            lines = []
            for raw in response.iter_lines():
                if raw:
                    lines.append(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(lines)
            index = 0
            for line in lines:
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
                out["frames"].append({"index": index, "data": frame})
                index += 1
                if frame.get("error") is not None:
                    out["error"] = frame["error"]
                for choice in frame.get("choices") or []:
                    delta = choice.get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    if choice.get("finish_reason") is not None:
                        out["finish"] = choice["finish_reason"]
        else:
            out["text"] = response.text or ""
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["request_id"] = (
                    out["request_id"] or data.get("request_id") or data.get("id"))
                out["error"] = data.get("error")
            out["done"] = response.status_code == 200
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": _CHAT_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "done": out.get("done"),
            "finish": out.get("finish"),
            "content": (out.get("content") or "")[:1200],
            "frame_count": len(out.get("frames") or []),
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _append_details(details: Dict[str, Any]) -> None:
    if _PENDING_ROUNDS:
        _PENDING_ROUNDS[-1]["resp_body"].update(details)


def _round_fail(failures: List[str]) -> None:
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(failures)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(
            f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _SKSN211_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-211 {case['cid']}；按产品经理验收标准与官方对比行为",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-211 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _validate_logprobs(result: Dict[str, Any], failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[L20] HTTP {result.get('status')}（应 200，不得复现 OOM/SIGQUIT）")
        return
    if not result.get("done"):
        failures.append("[L20] 未收到 [DONE]")
    content_frames = []
    final_choices = []
    for item in result.get("frames") or []:
        frame = item["data"]
        for choice in frame.get("choices") or []:
            delta = choice.get("delta") or {}
            if delta.get("content"):
                content_frames.append((item["index"], choice))
            if choice.get("finish_reason") is not None:
                final_choices.append((item["index"], choice))
    if len(content_frames) != 4:
        failures.append(f"[L20] 正文帧数={len(content_frames)}（官方为 4，禁止整句粗粒度合并）")
    if result.get("content") != _LOGPROBS_EXPECTED_CONTENT:
        failures.append(f"[L20] 合并正文与指定句不符: {result.get('content')!r}")
    if not final_choices or final_choices[-1][1].get("finish_reason") != "stop":
        failures.append(f"[L20] 结束帧 finish_reason 应为 stop，实际={final_choices!r}")
    for index, choice in content_frames + final_choices[-1:]:
        logprobs = choice.get("logprobs")
        if not isinstance(logprobs, dict):
            failures.append(f"[L20] 第 {index} 帧缺少 logprobs 对象")
            continue
        items = logprobs.get("content")
        if not isinstance(items, list) or not items:
            failures.append(f"[L20] 第 {index} 帧 logprobs.content 缺失或为空")
            continue
        for candidate in items:
            top = candidate.get("top_logprobs")
            if not isinstance(top, list) or len(top) != 20:
                failures.append(
                    f"[L20] 第 {index} 帧 top_logprobs 候选数={len(top) if isinstance(top, list) else top!r}（应 20）")
                break
            if not isinstance(candidate.get("logprob"), (int, float)) or isinstance(candidate.get("logprob"), bool):
                failures.append(f"[L20] 第 {index} 帧 logprob 非数值: {candidate.get('logprob')!r}")
                break
            if not str(candidate.get("token") or ""):
                failures.append(f"[L20] 第 {index} 帧 token 为空")
                break
    _append_details({"content_frame_count": len(content_frames),
                     "final_choice_count": len(final_choices)})


def _tool_argument_analysis(result: Dict[str, Any], scenario: str,
                            failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{scenario}] HTTP {result.get('status')}（应 200）")
        return
    if not result.get("done"):
        failures.append(f"[{scenario}] 未收到 [DONE]")
    expected_name = "CallMcpTool" if scenario == "nested" else "write_html"
    parts: List[Tuple[int, str]] = []
    abnormal_frames = []
    finish_reasons = []
    for item in result.get("frames") or []:
        for choice in (item["data"].get("choices") or []):
            delta = choice.get("delta") or {}
            if delta.get("content"):
                abnormal_frames.append(item["index"])
            for call in delta.get("tool_calls") or []:
                function = call.get("function") or {}
                name = function.get("name")
                if name not in (None, "", expected_name):
                    failures.append(f"[{scenario}] 工具名冲突: {name!r}")
                arguments = function.get("arguments")
                if arguments:
                    parts.append((item["index"], arguments))
            if choice.get("finish_reason") is not None:
                finish_reasons.append(choice["finish_reason"])
    if abnormal_frames:
        failures.append(f"[{scenario}] 混入异常正文帧: {abnormal_frames}")
    if not finish_reasons or finish_reasons[-1] != "tool_calls":
        failures.append(f"[{scenario}] 结束 finish_reason 应为 tool_calls，实际={finish_reasons!r}")
    if not parts:
        failures.append(f"[{scenario}] 未收到 {expected_name} 参数分片")
        return
    full_arguments = "".join(argument for _, argument in parts)
    try:
        decoded = json.loads(full_arguments)
    except (TypeError, ValueError) as exc:
        failures.append(f"[{scenario}] 拼接 arguments 不是合法 JSON: {exc}")
        return
    expected_html = _html()
    if scenario == "nested":
        if decoded.get("server") != "demo":
            failures.append(f"[TN] server={decoded.get('server')!r}（应 demo）")
        if decoded.get("toolName") != "write_html":
            failures.append(f"[TN] toolName={decoded.get('toolName')!r}（应 write_html）")
        contents = (decoded.get("arguments") or {}).get("contents")
    else:
        contents = decoded.get("contents")
    if contents != expected_html:
        failures.append(f"[{scenario}] arguments.contents 未逐字保留 4016 字符 HTML")
    match = re.search(r'"contents"\s*:\s*"', full_arguments)
    if not match:
        failures.append(f"[{scenario}] 无法定位 contents 字符串区间")
        return
    try:
        value, end = json.JSONDecoder().raw_decode(full_arguments, match.end() - 1)
    except (TypeError, ValueError) as exc:
        failures.append(f"[{scenario}] contents 字符串解码失败: {exc}")
        return
    start = match.end()
    end -= 1
    bounds = []
    offset = 0
    for index, argument in parts:
        bounds.append((index, offset, offset + len(argument)))
        offset += len(argument)
    hits = {index for index, left, right in bounds if max(start, left) < min(end, right)}
    minimum = _NESTED_MIN_HITS if scenario == "nested" else _FLAT_MIN_HITS
    if len(hits) < minimum:
        failures.append(
            f"[{scenario}] contents 覆盖帧数={len(hits)}（应至少 {minimum}，不得单帧或粗粒度输出）")
    _append_details({
        "contents_hit_frames": len(hits),
        "minimum_hit_frames": minimum,
        "contents_decoded_length": len(value) if isinstance(value, str) else None,
        "argument_fragment_count": len(parts),
        "abnormal_content_frames": abnormal_frames,
    })


def _validate_image(result: Dict[str, Any], detail: str,
                    failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[IO detail={detail}] HTTP {result.get('status')}（应 200）")
        return
    if not result.get("done"):
        failures.append(f"[IO detail={detail}] 未收到 [DONE]")
    content = result.get("content") or ""
    if not content.strip():
        failures.append(f"[IO detail={detail}] 正文为空")
    lowered = content.lower()
    for pattern in _REFUSAL_PATTERNS:
        if pattern in lowered:
            failures.append(f"[IO detail={detail}] 正文自述未理解图片: {content[:160]!r}")
            break
    if "red" not in lowered and "红" not in content:
        failures.append(f"[IO detail={detail}] 未识别 1x1 红色 PNG: {content[:160]!r}")


def _validate_disabled(result: Dict[str, Any], label: str,
                       failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{label}] HTTP {result.get('status')}（应 200）")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append(f"[{label}] 响应不是合法 JSON 对象")
        return
    if data.get("error"):
        failures.append(f"[{label}] 返回 error: {data['error']!r}")
    if not isinstance(data.get("choices"), list) or not data["choices"]:
        failures.append(f"[{label}] choices 为空")
    def walk(value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "reasoning_content":
                    failures.append(f"[{label}] 禁用思考仍出现 reasoning_content: {path}.{key}")
                elif key == "reasoning_tokens" and item != 0:
                    failures.append(f"[{label}] reasoning_tokens 应为 0，实际={item!r}: {path}.{key}")
                else:
                    walk(item, f"{path}.{key}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}[{index}]")
    walk(data)


@pytest.mark.sksn_agdc2_211
class TestSksnAGDC2_211:
    """AGDC2-211：logprobs、工具长串分帧、图片 detail 与 disabled 泄漏。"""

    def test_01_logprobs_top20_stream_fields_and_granularity(
            self, api_client, test_logger):
        global _CURRENT_LOGGER
        case = _case(
            "L20", "流式 logprobs 全帧字段与官方粒度",
            "HTTP 200+[DONE]；正文恰好 4 帧，正文和结束帧均有 logprobs 且每 token top 20", 1)
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        result = _post(api_client, _payload(api_client, "logprobs"), True)
        _validate_logprobs(result, failures)
        _round_fail(failures)
        _finish(case, failures, test_logger)

    def test_02_nested_tool_long_string_token_fragments(
            self, api_client, test_logger):
        global _CURRENT_LOGGER
        case = _case(
            "TN", "嵌套工具参数长字符串按 token 分帧",
            "4016 字符 HTML 原文完整；至少覆盖 349 帧；无异常正文帧；finish=tool_calls", 1)
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        result = _post(api_client, _payload(api_client, "nested"), True)
        _tool_argument_analysis(result, "nested", failures)
        _round_fail(failures)
        _finish(case, failures, test_logger)

    def test_03_flat_tool_long_string_token_fragments(
            self, api_client, test_logger):
        global _CURRENT_LOGGER
        case = _case(
            "TF", "扁平工具参数长字符串按 token 分帧",
            "4016 字符 HTML 原文完整；至少覆盖 342 帧；无异常正文帧；finish=tool_calls", 1)
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        result = _post(api_client, _payload(api_client, "flat"), True)
        _tool_argument_analysis(result, "flat", failures)
        _round_fail(failures)
        _finish(case, failures, test_logger)

    def test_04_image_detail_original_and_standard_values(
            self, api_client, test_logger):
        global _CURRENT_LOGGER, _CURRENT_SCENE
        case = _case(
            "IO", "image_url.detail=original 及标准枚举均正常理解",
            "original/auto/low/high 均 HTTP 200+[DONE]，正文非空且识别红色", 4)
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        for detail in ("original", "auto", "low", "high"):
            _CURRENT_SCENE = f"IO detail={detail}"
            payload = _payload(api_client, "image")
            payload["messages"][0]["content"][1]["image_url"]["detail"] = detail
            result = _post(api_client, payload, True)
            before = len(failures)
            _validate_image(result, detail, failures)
            _round_fail(failures[before:])
        _finish(case, failures, test_logger)

    def test_05_disabled_reasoning_never_leaks(self, api_client, test_logger):
        global _CURRENT_LOGGER, _CURRENT_SCENE
        case = _case(
            "SDIS/KDISALL", "禁用思考两种变体连续 30 轮不得泄漏",
            "effort=high/keep=all 各 15 轮均 HTTP 200，任何层级不得出现 reasoning_content", 30)
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        for scenario in ("effort_high", "keep_all"):
            for number in range(1, 16):
                _CURRENT_SCENE = f"{scenario} 第 {number}/15 轮"
                result = _post(api_client, _payload(api_client, scenario), False)
                before = len(failures)
                _validate_disabled(result, f"{scenario} 第{number}轮", failures)
                _round_fail(failures[before:])
        _finish(case, failures, test_logger)
