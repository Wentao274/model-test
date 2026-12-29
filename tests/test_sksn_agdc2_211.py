"""深空数能 AGDC2-211 客户原始框架复验（10 用例，54 轮）。

请求体以 Kimi_通道差异反馈_20261221/requests/current 为准，仅模型名由运行配置注入。
五个反馈项与五个辅助对照各自独立建用例：L20/TN/IO/S6/K6/L0/TF/IA/IL/IH。
L20/TN/IO/L0/TF/IA/IL/IH 各执行 3 轮；S6/K6 为间歇性泄漏各执行 15 轮。

判定严格采用客户原始口径：
- L20：正文帧和结束帧均含 logprobs，每个 token 有 20 个候选；纯 role 帧豁免。
- TN/TF：工具 JSON 和 4016 字符 HTML 完整，contents 至少覆盖 2 个非空增量帧。
- IO/IA/IL/IH：HTTP 200、有效流式 choices 和非空正文，不评估颜色或内部缩放。
- S6/K6：disabled 时正文非空，reasoning_content 只允许缺失、null 或空字符串。
- L0：省略概率参数时不得返回 logprobs。

TN/TF 的非空正文帧只作观察，不与原始 contents 单帧问题混合判定。
默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import json
import re
import time
from typing import Any, Dict, List, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SKSN211_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CHAT_PATH = "/v1/chat/completions"
_DEFAULT_ROUNDS = 3
_DISABLED_ROUNDS = 15
_LOGPROBS_PROMPT = "Reply exactly with this line: The lake is blue and the trees are green."
_LOGPROBS_EXPECTED_CONTENT = "The lake is blue and the trees are green."
_IMAGE_DATA_URL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNg6PgPAAITAYhlp1sPAAAAAElFTkSuQmCC"
)

_CASE_META = {
    "L20": (
        "流式 logprobs 正文帧与结束帧",
        "HTTP 200+[DONE]；正文和 stop 正确；正文帧及结束帧均含 logprobs，每 token top 20",
        "第 7 行 · P1.17",
    ),
    "TN": (
        "嵌套工具 arguments.contents 不得单帧返回",
        "CallMcpTool 正常结束；JSON/原始 HTML 完整；contents 至少覆盖 2 帧",
        "第 8 行 · P1.18",
    ),
    "IO": (
        "图片 detail=original 协议复验",
        "HTTP 200+[DONE]；有效 choices、非空正文和 stop；不评估颜色答案",
        "第 9 行 · P1.21",
    ),
    "S6": (
        "disabled + effort=high 不得泄漏思考",
        "连续 15 轮 HTTP 200、正文非空；reasoning_content 仅允许缺失/null/空串",
        "第 5 行 · 自测 06（SDIS）",
    ),
    "K6": (
        "disabled + keep=all 不得泄漏思考",
        "连续 15 轮 HTTP 200、正文非空；reasoning_content 仅允许缺失/null/空串",
        "第 3 行 · keep（KDISALL）",
    ),
    "L0": (
        "对照：省略概率参数不得返回 logprobs",
        "HTTP 200+[DONE]；正文和 stop 正确；所有 choices 均无 logprobs",
        "客户原始辅助对照 L0",
    ),
    "TF": (
        "对照：扁平工具 contents 分帧与完整性",
        "write_html 正常结束；JSON/原始 HTML 完整；contents 至少覆盖 2 帧",
        "客户原始辅助对照 TF",
    ),
    "IA": (
        "对照：图片 detail=auto 协议复验",
        "HTTP 200+[DONE]；有效 choices、非空正文和 stop；不评估颜色答案",
        "客户原始辅助对照 IA",
    ),
    "IL": (
        "对照：图片 detail=low 协议复验",
        "HTTP 200+[DONE]；有效 choices、非空正文和 stop；不评估颜色答案",
        "客户原始辅助对照 IL",
    ),
    "IH": (
        "对照：图片 detail=high 协议复验",
        "HTTP 200+[DONE]；有效 choices、非空正文和 stop；不评估颜色答案",
        "客户原始辅助对照 IH",
    ),
}


def _html() -> str:
    prefix = "<!doctype html><html><head><title>Library</title></head><body><table>\n"
    rows = "".join(
        f'<tr data-id="B{index:03d}"><td>Book {index:03d}</td>'
        f'<td>Shelf {index % 9 + 1}</td><td>{index % 17 + 1} copies</td></tr>\n'
        for index in range(1, 53)
    )
    return prefix + rows + "</table></body></html>"


def _payload(api_client: ModelAPIClient, case_id: str) -> Dict[str, Any]:
    if case_id in {"L20", "L0"}:
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": _LOGPROBS_PROMPT}],
            "stream": True,
            "thinking": {"type": "disabled"},
            "max_tokens": 128,
        }
        if case_id == "L20":
            payload.update({"logprobs": True, "top_logprobs": 20})
        return payload
    if case_id in {"TN", "TF"}:
        html = _html()
        if case_id == "TN":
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
    if case_id in {"IO", "IA", "IL", "IH"}:
        detail = {"IO": "original", "IA": "auto", "IL": "low", "IH": "high"}[case_id]
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reply with one word naming the color of this image."},
                    {"type": "image_url", "image_url": {"url": _IMAGE_DATA_URL, "detail": detail}},
                ],
            }],
            "stream": True,
            "max_tokens": 1024,
        }
    if case_id in {"S6", "K6"}:
        thinking = ({"type": "disabled", "effort": "high"} if case_id == "S6"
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
    raise ValueError(f"未知客户场景：{case_id}")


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
                choices = data.get("choices") or []
                if choices:
                    out["content"] = str((choices[0].get("message") or {}).get("content") or "")
                    out["finish"] = choices[0].get("finish_reason")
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
        "ref": case["ref"], "expect": case["expect"],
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


def _execute(case_id: str, rounds: int, api_client: ModelAPIClient,
             test_logger, validator) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    title, expect, ref = _CASE_META[case_id]
    case = {
        "cid": case_id,
        "title": f"[AGDC2-211][{case_id}] {title}",
        "expect": expect,
        "ref": f"AGDC2-211 {ref}；客户 Kimi_通道差异反馈_20261221 原始口径",
        "expected_rounds": rounds,
    }
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for number in range(1, rounds + 1):
        _CURRENT_SCENE = f"{case_id} 第 {number}/{rounds} 轮"
        result = _post(api_client, _payload(api_client, case_id),
                       case_id not in {"S6", "K6"})
        before = len(failures)
        validator(result, failures)
        _round_fail(failures[before:])
    _finish(case, failures, test_logger)


def _stream_choices(result: Dict[str, Any]):
    for item in result.get("frames") or []:
        for choice in item["data"].get("choices") or []:
            yield item["index"], choice


def _validate_stream_start(result: Dict[str, Any], case_id: str,
                           failures: List[str]) -> bool:
    if result.get("status") != 200:
        failures.append(f"[{case_id}] HTTP {result.get('status')}（应 200）")
        return False
    if not result.get("done"):
        failures.append(f"[{case_id}] 未收到 [DONE]")
    if not result.get("frames"):
        failures.append(f"[{case_id}] 未解析到有效流式数据帧")
        return False
    if result.get("error"):
        failures.append(f"[{case_id}] 流内返回 error：{result['error']!r}")
    return True


def _validate_logprob_choice(case_id: str, index: int, choice: Dict[str, Any],
                             failures: List[str]) -> None:
    logprobs = choice.get("logprobs")
    if not isinstance(logprobs, dict):
        failures.append(f"[{case_id}] 第 {index} 帧缺少 logprobs 对象")
        return
    items = logprobs.get("content")
    if not isinstance(items, list) or not items:
        failures.append(f"[{case_id}] 第 {index} 帧 logprobs.content 缺失或为空")
        return
    for candidate in items:
        top = candidate.get("top_logprobs")
        if not isinstance(top, list) or len(top) != 20:
            failures.append(
                f"[{case_id}] 第 {index} 帧 top_logprobs 候选数="
                f"{len(top) if isinstance(top, list) else top!r}（应 20）")
            break
        if (not isinstance(candidate.get("logprob"), (int, float))
                or isinstance(candidate.get("logprob"), bool)):
            failures.append(f"[{case_id}] 第 {index} 帧 logprob 非数值")
            break
        if not str(candidate.get("token") or ""):
            failures.append(f"[{case_id}] 第 {index} 帧 token 为空")
            break


def _validate_l20(result: Dict[str, Any], failures: List[str]) -> None:
    if not _validate_stream_start(result, "L20", failures):
        return
    if result.get("content") != _LOGPROBS_EXPECTED_CONTENT:
        failures.append(f"[L20] 合并正文与指定句不符：{result.get('content')!r}")
    content_frames = 0
    final_choices = []
    for index, choice in _stream_choices(result):
        delta = choice.get("delta") or {}
        finish = choice.get("finish_reason")
        if delta.get("content"):
            content_frames += 1
        if finish is not None:
            final_choices.append((index, choice))
        # 纯 role/空 delta 帧不要求 logprobs；正文帧和结束帧必须提供。
        if delta.get("content") or finish is not None:
            _validate_logprob_choice("L20", index, choice, failures)
    if not final_choices or final_choices[-1][1].get("finish_reason") != "stop":
        failures.append(f"[L20] 结束帧 finish_reason 应为 stop，实际={final_choices!r}")
    _append_details({"content_frame_count": content_frames,
                     "final_choice_count": len(final_choices)})


def _validate_l0(result: Dict[str, Any], failures: List[str]) -> None:
    if not _validate_stream_start(result, "L0", failures):
        return
    if result.get("content") != _LOGPROBS_EXPECTED_CONTENT:
        failures.append(f"[L0] 合并正文与指定句不符：{result.get('content')!r}")
    content_frames = 0
    final_choices = []
    for index, choice in _stream_choices(result):
        delta = choice.get("delta") or {}
        if delta.get("content"):
            content_frames += 1
        if choice.get("finish_reason") is not None:
            final_choices.append((index, choice))
        if choice.get("logprobs") is not None:
            failures.append(f"[L0] 第 {index} 帧省略概率参数仍返回 logprobs")
    if not final_choices or final_choices[-1][1].get("finish_reason") != "stop":
        failures.append(f"[L0] 结束帧 finish_reason 应为 stop，实际={final_choices!r}")
    _append_details({"content_frame_count": content_frames,
                     "final_choice_count": len(final_choices)})


def _validate_tool(result: Dict[str, Any], case_id: str,
                   failures: List[str]) -> None:
    if not _validate_stream_start(result, case_id, failures):
        return
    expected_name = "CallMcpTool" if case_id == "TN" else "write_html"
    calls: Dict[Tuple[int, int], List[Tuple[int, Any, Any]]] = {}
    finishes: Dict[int, List[Tuple[int, Any]]] = {}
    nonempty_content_frames = []
    for index, choice in _stream_choices(result):
        ci = choice.get("index", 0)
        delta = choice.get("delta") or {}
        if delta.get("content"):
            nonempty_content_frames.append(index)
        for position, call in enumerate(delta.get("tool_calls") or []):
            ti = call.get("index", position)
            function = call.get("function") or {}
            calls.setdefault((ci, ti), []).append(
                (index, function.get("name"), function.get("arguments", "")))
        if choice.get("finish_reason") is not None:
            finishes.setdefault(ci, []).append((index, choice["finish_reason"]))
    target_calls = {
        key: parts for key, parts in calls.items()
        if any(name == expected_name for _, name, _ in parts)
    }
    if len(target_calls) != 1:
        failures.append(
            f"[{case_id}] 应恰好调用一次 {expected_name}，实际目标调用数={len(target_calls)}")
    all_hits = []
    total_parts = 0
    decoded_lengths = []
    for (ci, _), parts in target_calls.items():
        if any(name not in (None, "", expected_name) for _, name, _ in parts):
            failures.append(f"[{case_id}] 同一工具 index 的名称冲突")
            continue
        chunks = []
        for index, _, argument in parts:
            if not isinstance(argument, str):
                failures.append(f"[{case_id}] 第 {index} 帧 arguments 不是字符串")
                return
            if argument:
                chunks.append((index, argument))
        total_parts += len(chunks)
        full_arguments = "".join(argument for _, argument in chunks)
        try:
            decoded = json.loads(full_arguments)
        except (TypeError, ValueError) as exc:
            failures.append(f"[{case_id}] 拼接 arguments 不是合法 JSON：{exc}")
            continue
        if not isinstance(decoded, dict):
            failures.append(f"[{case_id}] 拼接 arguments 不是 JSON 对象")
            continue
        if case_id == "TN":
            if decoded.get("server") != "demo":
                failures.append(f"[TN] server={decoded.get('server')!r}（应 demo）")
            if decoded.get("toolName") != "write_html":
                failures.append(f"[TN] toolName={decoded.get('toolName')!r}（应 write_html）")
            nested = decoded.get("arguments")
            contents = nested.get("contents") if isinstance(nested, dict) else None
        else:
            contents = decoded.get("contents")
        if contents != _html():
            failures.append(f"[{case_id}] contents 未逐字保留 4016 字符原始 HTML")
        match = re.search(r'"contents"\s*:\s*"', full_arguments)
        if not match:
            failures.append(f"[{case_id}] 无法定位 contents 字符串区间")
            continue
        try:
            value, end = json.JSONDecoder().raw_decode(full_arguments, match.end() - 1)
        except (TypeError, ValueError) as exc:
            failures.append(f"[{case_id}] contents 字符串解码失败：{exc}")
            continue
        decoded_lengths.append(len(value) if isinstance(value, str) else None)
        start = match.end()
        end -= 1
        bounds = []
        offset = 0
        for index, argument in chunks:
            bounds.append((index, offset, offset + len(argument)))
            offset += len(argument)
        hits = {index for index, left, right in bounds if max(start, left) < min(end, right)}
        all_hits.append(len(hits))
        if len(hits) < 2:
            failures.append(
                f"[{case_id}] contents 覆盖帧数={len(hits)}（客户原始要求至少 2 帧）")
        finish = finishes.get(ci, [])
        if (len(finish) != 1 or finish[0][1] != "tool_calls"
                or not parts or finish[0][0] < parts[-1][0]):
            failures.append(f"[{case_id}] 工具调用未正常以 tool_calls 结束：{finish!r}")
    _append_details({
        "contents_hit_frames": all_hits[0] if len(all_hits) == 1 else all_hits,
        "minimum_hit_frames": 2,
        "contents_decoded_length": (
            decoded_lengths[0] if len(decoded_lengths) == 1 else decoded_lengths),
        "argument_fragment_count": total_parts,
        "nonempty_content_frames": nonempty_content_frames,
    })


def _validate_image(result: Dict[str, Any], case_id: str,
                    failures: List[str]) -> None:
    if not _validate_stream_start(result, case_id, failures):
        return
    choices = list(_stream_choices(result))
    if not choices:
        failures.append(f"[{case_id}] 流式响应缺少 choices")
    if not (result.get("content") or "").strip():
        failures.append(f"[{case_id}] 正文为空（本项不评估颜色答案）")
    final = [(index, choice) for index, choice in choices
             if choice.get("finish_reason") is not None]
    if not final or final[-1][1].get("finish_reason") != "stop":
        failures.append(f"[{case_id}] 结束帧 finish_reason 应为 stop，实际={final!r}")
    _append_details({
        "choice_count": len(choices),
        "content_frame_count": sum(
            1 for _, choice in choices if (choice.get("delta") or {}).get("content")),
    })


def _validate_disabled(result: Dict[str, Any], case_id: str,
                       failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{case_id}] HTTP {result.get('status')}（应 200）")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append(f"[{case_id}] 响应不是合法 JSON 对象")
        return
    if data.get("error"):
        failures.append(f"[{case_id}] 返回 error：{data['error']!r}")
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        failures.append(f"[{case_id}] choices 为空")
        return
    if not isinstance(choices[0], dict):
        failures.append(f"[{case_id}] choices[0] 不是对象")
        return
    content = (choices[0].get("message") or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        failures.append(f"[{case_id}] 正文为空")
    nonempty_reasoning = []
    observed_reasoning_tokens = []

    def walk(value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "reasoning_content" and item not in (None, ""):
                    nonempty_reasoning.append(path + "." + key)
                elif key == "reasoning_tokens":
                    observed_reasoning_tokens.append(item)
                else:
                    walk(item, path + "." + key)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}[{index}]")

    walk(data)
    if nonempty_reasoning:
        failures.append(
            f"[{case_id}] disabled 仍返回非空 reasoning_content：{nonempty_reasoning}")
    _append_details({
        "reasoning_content_nonempty_count": len(nonempty_reasoning),
        "reasoning_tokens_observed": observed_reasoning_tokens,
    })


@pytest.mark.sksn_agdc2_211
class TestSksnAGDC2_211:
    """严格按客户原始请求与验收口径复验五个反馈项和五个对照项。"""

    def test_01_l20_logprobs_stream_fields(self, api_client, test_logger):
        _execute("L20", _DEFAULT_ROUNDS, api_client, test_logger, _validate_l20)

    def test_02_tn_nested_tool_contents_fragments(self, api_client, test_logger):
        _execute("TN", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_tool(result, "TN", failures))

    def test_03_io_image_detail_original(self, api_client, test_logger):
        _execute("IO", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_image(result, "IO", failures))

    def test_04_s6_disabled_effort_high(self, api_client, test_logger):
        _execute("S6", _DISABLED_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_disabled(result, "S6", failures))

    def test_05_k6_disabled_keep_all(self, api_client, test_logger):
        _execute("K6", _DISABLED_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_disabled(result, "K6", failures))

    def test_06_l0_logprobs_omitted_control(self, api_client, test_logger):
        _execute("L0", _DEFAULT_ROUNDS, api_client, test_logger, _validate_l0)

    def test_07_tf_flat_tool_contents_fragments(self, api_client, test_logger):
        _execute("TF", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_tool(result, "TF", failures))

    def test_08_ia_image_detail_auto(self, api_client, test_logger):
        _execute("IA", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_image(result, "IA", failures))

    def test_09_il_image_detail_low(self, api_client, test_logger):
        _execute("IL", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_image(result, "IL", failures))

    def test_10_ih_image_detail_high(self, api_client, test_logger):
        _execute("IH", _DEFAULT_ROUNDS, api_client, test_logger,
                 lambda result, failures: _validate_image(result, "IH", failures))
