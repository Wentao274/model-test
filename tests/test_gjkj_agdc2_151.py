"""共济科技 AGDC2-151 产品经理修复口径验证套件（5 用例）。

来源：ones工单/共济科技/AGDC2-151/ 下四份客户复测 Markdown、image1-image7
及产品经理后续反馈。请求体按客户原报告构造，仅 model 由环境注入；Messages
使用原报告 /v1/messages，不改写为其他路径。每项只采用产品经理最新预期：

1. Responses created/completed：补齐 completed_at、background、conversation、
   max_tool_calls、presence_penalty、frequency_penalty、top_logprobs、
   prompt_cache_key、safety_identifier、service_tier；created 保留 user，
   completed 保留 user 和 prompt_cache_options，其他多余字段不去除。
2. Messages 流式：首帧 message_start.usage 与尾帧 message_delta.usage 均含
   cache_creation，且含 ephemeral_5m/1h 两档整数明细。
3. Chat 流式：finish 帧后紧邻的最终数据帧应为独立 usage-only 帧
   （choices=[]），全流任意帧不得根级和 choices[] 同时携带 usage；最终 usage 帧去除
   prompt_cache_options，流中不新增 system_fingerprint。
4. Chat 不支持的 video_url：按官 key 与产品经理口径返回 HTTP 400。
5. Chat tool_choice=allowed_tools：HTTP 200 且 message.tool_calls 非空。

明确不纳入：stop_sequence=null（与官方一致不改）、Messages 媒体 token 归属、
远程 JPEG 计量波动（诉求待明确）、minimal 与短前缀缓存（复测已恢复）、
Responses 工具参数 item_id（产品经理本次未提及）。

录制与报告：每用例记录请求体、关键响应帧、HTTP 和耗时；conftest 会话末导出
 gjkj_agdc2_151_records.json，并由 base/gjkj_agdc2_151_html_report.py 生成
CYTS 同风格 HTML+MD 至 --summary-report-dir。Jenkins 仅 marker 执行，不进
SPECIFIC_TEST；HTML/MD 沿用现有报告拉取与 emailext 通配符附件链路。
"""

import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_GJKJ_AGDC2_151_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""

_RESPONSE_REQUIRED_FIELDS = (
    "completed_at", "background", "conversation", "max_tool_calls",
    "presence_penalty", "frequency_penalty", "top_logprobs",
    "prompt_cache_key", "safety_identifier", "service_tier",
)


# ---------------------------------------------------------------- 请求引擎


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    if endpoint == "anthropic":
        return f"{api_client.api_prefix}/messages"
    return f"{api_client.api_prefix}/chat/completions"


def _key_events(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """保留报告判定所需帧，避免把全部正文增量重复写入 records。"""
    selected: List[Dict[str, Any]] = []
    for event in events:
        kind = event.get("type")
        if kind in {
            "response.created", "response.completed", "response.failed",
            "response.incomplete", "message_start", "message_delta",
            "message_stop", "error",
        }:
            selected.append(event)
            continue
        if "usage" in event or "prompt_cache_options" in event:
            selected.append(event)
            continue
        choices = event.get("choices") or []
        if any(isinstance(choice, dict) and (
                choice.get("finish_reason") is not None
                or "usage" in choice) for choice in choices):
            selected.append(event)
    return selected


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "event_types": out.get("event_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "tool_calls": out.get("tool_calls"),
            "error": out.get("error"),
            "key_events": _key_events(out.get("events") or []),
            "parse_errors": out.get("parse_errors"),
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], stream: bool) -> Dict[str, Any]:
    """发送原报告请求；流式保留事件对象供协议形态断言。"""
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if stream else "application/json",
    }
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"

    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "usage": {},
        "content": "", "tool_calls": [], "finish": None, "events": [],
        "event_types": [], "parse_errors": [], "elapsed": 0,
    }
    resp = None
    try:
        resp = api_client.session.post(
            _url(endpoint, api_client), json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream)
        out["status"] = resp.status_code
        out["headers"] = dict(resp.headers)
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
                choices = data.get("choices") or []
                if choices and isinstance(choices[0], dict):
                    message = choices[0].get("message") or {}
                    out["content"] = str(message.get("content") or "")
                    out["tool_calls"] = message.get("tool_calls") or []
                    out["finish"] = choices[0].get("finish_reason")
        else:
            raw_lines: List[str] = []
            for raw in resp.iter_lines():
                if raw:
                    raw_lines.append(
                        raw.decode("utf-8", errors="replace")
                        if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(raw_lines)
            for line in raw_lines:
                if not line.startswith("data:"):
                    continue
                data_text = line[5:].strip()
                if not data_text or data_text == "[DONE]":
                    continue
                try:
                    event = json.loads(data_text)
                except (ValueError, TypeError) as exc:
                    out["parse_errors"].append(f"{exc}: {data_text[:200]!r}")
                    continue
                if not isinstance(event, dict):
                    out["parse_errors"].append(f"SSE data 非对象: {event!r}")
                    continue
                out["events"].append(event)
                kind = event.get("type")
                out["event_types"].append(
                    kind or ("chat.completion.chunk" if endpoint == "chat" else kind))
                if isinstance(event.get("usage"), dict):
                    out["usage"] = event["usage"]
                if event.get("error") is not None:
                    out["error"] = event["error"]
                if endpoint == "anthropic":
                    if kind == "message_start":
                        message = event.get("message") or {}
                        if isinstance(message.get("usage"), dict):
                            out["usage"] = message["usage"]
                    elif kind == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            out["content"] += str(delta.get("text") or "")
                    elif kind == "message_delta":
                        out["finish"] = (event.get("delta") or {}).get("stop_reason")
                elif endpoint == "responses":
                    if kind == "response.output_text.delta":
                        out["content"] += str(event.get("delta") or "")
                    elif kind in {"response.completed", "response.incomplete",
                                  "response.failed"}:
                        response_obj = event.get("response") or {}
                        out["finish"] = response_obj.get("status")
                        if isinstance(response_obj.get("usage"), dict):
                            out["usage"] = response_obj["usage"]
                else:
                    choices = event.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        choice = choices[0]
                        delta = choice.get("delta") or {}
                        out["content"] += str(delta.get("content") or "")
                        if choice.get("finish_reason") is not None:
                            out["finish"] = choice["finish_reason"]
                        if isinstance(choice.get("usage"), dict):
                            out["usage"] = choice["usage"]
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
    messages = payload.get("messages")
    if messages is None:
        input_value = payload.get("input")
        messages = ([{"role": "user", "content": input_value}]
                    if isinstance(input_value, str) else input_value)
    TestLogger.log_request(
        test_logger, messages or [payload],
        {"endpoint": {"chat": "/v1/chat/completions",
                      "anthropic": "/v1/messages",
                      "responses": "/v1/responses"}[endpoint],
         "stream": stream, "scene": scene},
    )


# ---------------------------------------------------------------- 用例基座


def _record(title: str, failures: List[str], ref: str, expect: str) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _GJKJ_AGDC2_151_RECORDER.append({
        "title": title, "ref": ref, "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"), "elapsed": last.get("elapsed"),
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
        + "\n".join(f"  - {failure}" for failure in failures))


def _status_failure(result: Dict[str, Any], expected: int, tag: str) -> List[str]:
    if result["status"] == expected:
        return []
    return [f"[{tag}] HTTP {result['status']}（应 {expected}），"
            f"响应: {result['text'][:400]}"]


def _parse_failures(result: Dict[str, Any], tag: str) -> List[str]:
    return [f"[{tag}] SSE 解析失败: {error}"
            for error in result.get("parse_errors") or []]


def _check_cache_creation(failures: List[str], tag: str,
                          usage: Any) -> None:
    if not isinstance(usage, dict) or not isinstance(usage.get("cache_creation"), dict):
        failures.append(f"[{tag}] usage 缺少 cache_creation 明细对象")
        return
    creation = usage["cache_creation"]
    for key in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
        value = creation.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            failures.append(f"[{tag}] cache_creation.{key} 应为非负整数，"
                            f"实际={value!r}")


class TestGjkjAGDC2_151:
    """AGDC2-151：仅验证产品经理要求修改的 5 个场景。"""

    @pytest.mark.gjkj_agdc2_151
    def test_01_responses_documented_attributes_created_and_completed(
            self, api_client: ModelAPIClient, test_logger):
        title = "D05 Responses created/completed 补齐文档属性并保留扩展字段"
        expect = ("created/completed 均含 10 个指定属性；created 保留 user，"
                  "completed 保留 user 和 prompt_cache_options；其他多余字段不去除")
        payload = {
            "model": api_client.model_name,
            "max_output_tokens": 1024,
            "stream": True,
            "input": "Reply with exactly: OK",
        }
        _log_payload(test_logger, title, payload, "responses", True)
        result = _send(api_client, "responses", payload, True)
        test_logger.info(f"[{title}] HTTP {result['status']}, "
                         f"事件={result['event_types']!r}")
        failures = _status_failure(result, 200, title) + _parse_failures(result, title)
        created = next((event for event in result["events"]
                        if event.get("type") == "response.created"), None)
        completed = next((event for event in reversed(result["events"])
                          if event.get("type") == "response.completed"), None)
        for label, event in (("response.created", created),
                             ("response.completed", completed)):
            if event is None:
                failures.append(f"[{title}] 缺少 {label} 帧")
                continue
            response_obj = event.get("response") or {}
            missing = [key for key in _RESPONSE_REQUIRED_FIELDS
                       if key not in response_obj]
            if missing:
                failures.append(f"[{title}] {label}.response 缺字段: {missing}")
        if created is not None and "user" not in (created.get("response") or {}):
            failures.append(f"[{title}] response.created 不应删除扩展字段 user")
        if completed is not None:
            response_obj = completed.get("response") or {}
            for key in ("user", "prompt_cache_options"):
                if key not in response_obj:
                    failures.append(
                        f"[{title}] response.completed 不应删除扩展字段 {key}")
        _finish(title, failures, test_logger, "AGDC2-151 D05 / image3-image4", expect)

    @pytest.mark.gjkj_agdc2_151
    def test_02_messages_stream_cache_creation_start_and_delta(
            self, api_client: ModelAPIClient, test_logger):
        title = "D06 Messages 流式首帧与尾帧均含 cache_creation 明细"
        expect = ("首帧 message_start.usage 与尾帧 message_delta.usage 均含 "
                  "cache_creation.ephemeral_5m/1h_input_tokens 非负整数明细")
        payload = {
            "model": api_client.model_name,
            "max_tokens": 1024,
            "stream": True,
            "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        }
        _log_payload(test_logger, title, payload, "anthropic", True)
        result = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[{title}] HTTP {result['status']}, "
                         f"事件={result['event_types']!r}")
        failures = _status_failure(result, 200, title) + _parse_failures(result, title)
        events = result["events"]
        if not events or events[0].get("type") != "message_start":
            failures.append(f"[{title}] 流式首帧应为 message_start")
            start = next((event for event in events
                          if event.get("type") == "message_start"), None)
        else:
            start = events[0]
        if start is None:
            failures.append(f"[{title}] 缺少 message_start")
        else:
            _check_cache_creation(failures, title + " 首帧",
                                  (start.get("message") or {}).get("usage"))
        deltas = [event for event in events if event.get("type") == "message_delta"]
        if not deltas:
            failures.append(f"[{title}] 缺少尾帧 message_delta")
        else:
            _check_cache_creation(failures, title + " 尾帧",
                                  deltas[-1].get("usage"))
        _finish(title, failures, test_logger, "AGDC2-151 D06 / image5", expect)

    @pytest.mark.gjkj_agdc2_151
    def test_03_chat_stream_usage_split_final_frames(
            self, api_client: ModelAPIClient, test_logger):
        title = "D07 Chat 流式终帧 usage 拆帧与字段形态校验"
        expect = ("finish 后紧邻的最终数据帧为独立 usage-only 帧 choices=[]；"
                  "全流任意帧不得根级与 choices[] 双 usage；最终 usage 帧无 "
                  "prompt_cache_options，流中无 system_fingerprint")
        payload = {
            "model": api_client.model_name,
            "max_tokens": 1024,
            "stream": True,
            "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        }
        _log_payload(test_logger, title, payload, "chat", True)
        result = _send(api_client, "chat", payload, True)
        test_logger.info(f"[{title}] HTTP {result['status']}, "
                         f"事件={result['event_types']!r}")
        failures = _status_failure(result, 200, title) + _parse_failures(result, title)
        events = result["events"]
        finish_indexes = []
        usage_indexes = []
        for index, event in enumerate(events):
            choices = event.get("choices") or []
            if any(isinstance(choice, dict)
                   and choice.get("finish_reason") is not None
                   for choice in choices):
                finish_indexes.append(index)
            if isinstance(event.get("usage"), dict):
                usage_indexes.append(index)
            choice_has_usage = any(
                isinstance(choice, dict) and isinstance(choice.get("usage"), dict)
                for choice in choices)
            if isinstance(event.get("usage"), dict) and choice_has_usage:
                failures.append(
                    f"[{title}] 第 {index} 帧根级与 choices[] 不得同时含 usage")
            if "system_fingerprint" in event:
                failures.append(f"[{title}] 第 {index} 帧不应新增 system_fingerprint")
        if not finish_indexes:
            failures.append(f"[{title}] 未找到 finish_reason 帧")
        if not usage_indexes:
            failures.append(f"[{title}] 未找到根级 usage 帧")
        if finish_indexes and usage_indexes:
            finish_index = finish_indexes[-1]
            usage_index = usage_indexes[-1]
            if usage_index != finish_index + 1:
                failures.append(
                    f"[{title}] usage-only 帧必须紧邻 finish 帧之后："
                    f"finish_index={finish_index}, usage_index={usage_index}")
            if usage_index != len(events) - 1:
                failures.append(
                    f"[{title}] usage-only 帧必须是最后一个数据帧，"
                    f"实际最后索引={len(events) - 1}, usage_index={usage_index}")
            usage_frame = events[usage_index]
            if usage_frame.get("choices") != []:
                failures.append(
                    f"[{title}] 最终 usage-only 帧 choices 应为 []，"
                    f"实际={usage_frame.get('choices')!r}")
            if "prompt_cache_options" in usage_frame:
                failures.append(f"[{title}] 最终 usage 帧应去除 prompt_cache_options")
        _finish(title, failures, test_logger, "AGDC2-151 D07 / image6", expect)

    @pytest.mark.gjkj_agdc2_151
    def test_04_chat_unsupported_video_url_returns_400(
            self, api_client: ModelAPIClient, test_logger):
        title = "D11 Chat 不支持的 video_url 应返回 400"
        expect = "HTTP 400（官 key 与产品经理口径；不得放大为 500）"
        payload = {
            "max_tokens": 64,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "video_url",
                     "video_url": {"url": "https://example.com/sample.mp4"}},
                    {"type": "text", "text": "视频里有什么?"},
                ],
            }],
            "model": api_client.model_name,
        }
        _log_payload(test_logger, title, payload, "chat", False)
        result = _send(api_client, "chat", payload, False)
        test_logger.info(f"[{title}] HTTP {result['status']}, "
                         f"响应={result['text'][:400]!r}")
        failures = _status_failure(result, 400, title)
        _finish(title, failures, test_logger, "AGDC2-151 D11 / image7", expect)

    @pytest.mark.gjkj_agdc2_151
    def test_05_chat_tool_choice_allowed_tools_returns_tool_calls(
            self, api_client: ModelAPIClient, test_logger):
        title = "D03 Chat tool_choice=allowed_tools 应返回工具调用"
        expect = "HTTP 200 且 choices[0].message.tool_calls 非空"
        payload = {
            "max_tokens": 1024,
            "tools": [
                {"type": "function", "function": {
                    "name": "get_weather", "description": "获取指定城市的当前天气",
                    "parameters": {
                        "type": "object",
                        "properties": {"location": {"type": "string"}},
                        "required": ["location"],
                    }}},
                {"type": "function", "function": {
                    "name": "calculate", "description": "计算数学表达式",
                    "parameters": {
                        "type": "object",
                        "properties": {"expr": {"type": "string"}},
                        "required": ["expr"],
                    }}},
            ],
            "tool_choice": {
                "type": "allowed_tools", "mode": "auto",
                "tools": [{"type": "function", "name": "get_weather"}],
            },
            "messages": [{"role": "user", "content": "北京天气怎么样"}],
            "model": api_client.model_name,
        }
        _log_payload(test_logger, title, payload, "chat", False)
        result = _send(api_client, "chat", payload, False)
        test_logger.info(f"[{title}] HTTP {result['status']}, "
                         f"tool_calls={result['tool_calls']!r}")
        failures = _status_failure(result, 200, title)
        if result["status"] == 200 and not result["tool_calls"]:
            failures.append(f"[{title}] HTTP 200 但 tool_calls 为空")
        _finish(title, failures, test_logger, "AGDC2-151 D03 / image2", expect)
