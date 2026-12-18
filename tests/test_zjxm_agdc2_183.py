"""浙江讯盟 AGDC2-183 XTML 流式工具参数整改复验（1 用例，4 轮）。

客户原始问题：HTTP 200 流式响应已有输出后发生
upstream_stream_error_after_output，日志提示工具参数含保留 XTML 标记，客户端
未收到 usage，且 prompt/completion 计费为 0。历史合成复现中，我方 3 个实际
工具调用轮次均只返回部分 arguments 即 [DONE]，无正常 finish_reason/usage。

官方 kimi-k3.1-pro 于 2026-12-18 使用客户原请求直接复测两轮共 8 次：
- 4 次调用 save_content，arguments 均可解析且 content 严格等于三个原始标记，
  finish=tool_calls，有 usage；
- 4 次未调用工具，content 均完整包含三个标记，finish=stop，有 usage。正文
  可能去掉标记间空格或增加包装文字，不能固定全文、空格或包装形式。
首批 request id：b8aa4a5b9c4f7c340f9d15012d5083a2（正文）、
6606d87dd8288c585a66c7442876666e、67319d6b9fe2dd19a38d8a6f3ba4137c、
fd81e0210ce8cef60a7485e8eb28c1ca（工具）；第二批 request id：
2e86d7f59e3ea46c71d6fbde0ce68886、b566f8d56f4711f33b145540658c0b1a、
d133af031509bf1b701f2957dbcdf2b3（正文）、041fbab909c72aa8d2fce8f78c04fc0f
（工具）。

因此客户整改项“实际发生工具调用时必须完整、tool_calls 正常结束并含 usage”
与官方不冲突；tool_choice=auto 下官方也存在正文 + stop 的合法轮次。若把
整改项扩张为“每轮必须调用工具、禁止正文”或“正文必须逐字等于标记串”，才与
官方实测冲突，本套件不采用该扩张口径，也不加入普通 HTML 场景。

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
from typing import Any, Dict, List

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
_MARKER_TOKENS = ("<|open|>", "<|sep|>", "<|close|>")
_ROUNDS = 4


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
            "status": out.get("status"), "stream": True,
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


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
        {"endpoint": _PATH, "stream": True, "scene": _CURRENT_SCENE},
    )
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "json": None,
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
        content = result.get("content") or ""
        missing = [token for token in _MARKER_TOKENS if token not in content]
        if missing:
            failures.append(
                f"[{tag}] 官方正文轮次须完整包含三个标记，缺失={missing!r}，"
                f"实际 content={content!r}")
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


@pytest.mark.zjxm_agdc2_183
class TestZjxmAGDC2_183:
    """AGDC2-183：按官方两种合法流式形态复验 XTML 整改。"""

    def test_01_xtml_stream_tool_or_text_integrity(self, api_client, test_logger):
        case = {
            "cid": "Z01",
            "rule": "九章云极需要整改：XTML 标记文本作为工具参数时流提前结束",
            "title": "XTML 工具调用或官方正文形态完整性与 usage",
            "expect": (
                "连续 4 轮 HTTP 200 SSE；实际工具调用时 save_content arguments 完整可解析、"
                "content 严格等于原始标记串、finish=tool_calls；官方允许的未调用工具轮次"
                "正文完整包含三个标记、finish=stop；各轮均有正数 prompt/completion usage，正常终结后 "
                "[DONE]；若发生异常须显式可见，禁止半截 JSON 静默结束"
            ),
            "observations": [
                "官方 2026-12-18 两批同请求共 8 次：工具调用/正文各 4 次，均有 usage；正文格式可变",
                "客户整改仅约束实际工具调用轮次，与官方 auto 正文轮次不冲突",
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
