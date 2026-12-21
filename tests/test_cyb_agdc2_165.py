"""词元宝 AGDC2-165 渠道准入问题复验套件（35 用例）。

来源：ones工单/词元宝/AGDC2-165/kimi-k3.1-pro整改交接单.html。报告共 35 发，
F7-1 Responses previous_response_id 按官方 400 纳入，W45 首轮获取真实响应 id、次轮串联验证；
原始 35 发场景均建立验收口径；
F4 另派生 5 发启用 json_schema 请求。

特别口径：G01 原始 1048576 按用户要求统一替换为 1048577；当前内网供应商
明确限制上限 1048576，四轮均返回 400 + invalid_request_error，W01 按供应商实测断言。
F9 的 W19/W43/W44 按客户要求强制 charset=utf-8，其余 F9/F10 场景按当前官方样本硬断言；
F9 对齐三协议 SSE 响应头与字段，F10 对齐顶层键序、usage 键序与 chunk 块序。

场景映射：F1 参数校验 4（G01-G04 共 12 发；G05 按用户确认不补充）、F2 Responses input_audio 4、F3 Chat 独立 usage
帧 1（两个原始请求仅 OK1/OK2 不同，测试点相同）、F9 三协议 SSE 响应头/字段 3、F10 三协议键序/块序 3、F4 三协议结构化输出 10（原始 5 + 启用 json_schema 5）、
F8 Messages JSON 合法性 1、F5 message_start/message_delta 用量一致 1（冷/热两轮）、
F6 三协议流式冷写热读 3、非流式冷写热读 3（W35-W37）、F7 参数契约 2（Responses previous_response_id 400、Messages 非法 thinking 200/end_turn/OK）。
F5 W29 内部共用每次运行唯一长前缀，顺序执行 Messages 冷发/热发两轮；
不硬编码客户实测 token 数，仅验证两事件输入及缓存字段一致和动态冷写/热读语义。
F6 唯一预期是三协议在流式/非流式下同前缀热读均稳定命中；六组前缀按协议、模式和用例 ID 隔离，
每组仅一次冷写、一次热发，第二次未命中即失败，不做第三次请求；Responses store=false 语义保留。
2026-12-21 官方全量实测同步修正历史预期：G01 官方直连为 200+stop，但当前
供应商对 1048577 返回 400，W01 按供应商实测；G02 悬空引用为 400+invalid_request_error，
G03 空 tool content 为 200+length、G04 思考参数为 200；
F4 按报告原始请求及官方 kimi-k3.1-pro 复测，未启用/启用 json_schema
各 5 发均为 200 且无新工具调用，启用组正文仅含 answer 字符串字段；
F3 两个官方样本均为末尾独立 choices=[] usage 帧后接 [DONE]；F3-2 的 cached_tokens
差异属于缓存状态，不改变测试点，故保留 W17 单用例并允许该字段按状态出现；
F9 官方当前 Content-Type 无 charset，但 W19/W43/W44 按客户要求统一强制 charset=utf-8；
Chat 空 reasoning 终止符、Responses 回显及 usage 扩展字段断言不变；
F10 三协议顶层键序、usage 键集/顺序和 chunk 块序列以 2026-12-21 官方样本为基线；
F6-2 Responses store=false 第二次命中且 cache_write_tokens=0（首次冷写>0）。
报告长前缀以同语义唯一前缀重建，
保留稳定复用与流式字段语义；WAV 由标准库内存生成，不落临时文件。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON/SSE、HTTP 和耗时，
由 base/cyb_agdc2_165_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import base64
import copy
import io
import json
import math
import struct
import time
import wave
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CYB165_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {"chat": "/v1/chat/completions", "responses": "/v1/responses",
          "messages": "/v1/messages"}


# ---------------------------------------------------------------- 请求与录制


def _case(cid: str, endpoint: str, rule: str, title: str,
          expect: str) -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": rule, "title": title, "expect": expect}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any], stream: bool) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"],
        "path": case["path"], "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": stream,
            "finish": out.get("finish"), "done": out.get("done"),
            "event_types": out.get("event_types"), "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "frames": out.get("frames"),
            "message_start_usage": out.get("message_start_usage"),
            "message_delta_usage": out.get("message_delta_usage"),
            "function_calls": out.get("function_calls"),
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool = False) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    relative_path = case["path"].removeprefix("/v1/")
    url = f"{api_client.api_prefix}/{relative_path}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream)
        text = resp.content.decode("utf-8", errors="replace") if resp.content else ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "done": False, "elapsed": time.time() - started,
               "error": str(exc), "frames": [], "function_calls": [],
               "event_types": []}
        _append_round(case, payload, out, stream)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None, "frames": [],
        "function_calls": [], "event_types": [], "message_start_usage": None,
        "message_delta_usage": None, "completed_response": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["error"] = data.get("error")
        out["usage"] = data.get("usage") or {}
        out["finish"] = data.get("stop_reason") or data.get("status")
        if case["endpoint"] == "chat":
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
                out["function_calls"] = [
                    dict(call,
                         name=(call.get("function") or {}).get("name"),
                         arguments=(call.get("function") or {}).get("arguments"))
                    for call in message.get("tool_calls") or []
                ]
        elif case["endpoint"] == "messages":
            for block in data.get("content") or []:
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
                elif block.get("type") == "tool_use":
                    out["function_calls"].append(block)
        else:
            out["function_calls"] = [
                item for item in data.get("output") or []
                if item.get("type") == "function_call"]
            for item in data.get("output") or []:
                for block in item.get("content") or []:
                    if block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")

    if stream and data is None:
        current_event = ""
        for line in text.splitlines():
            if line.startswith("event:"):
                current_event = line[6:].strip()
                continue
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
            if not isinstance(frame, dict):
                continue
            event_type = frame.get("type") or current_event
            current_event = ""
            out["event_types"].append(event_type)
            out["frames"].append({"event": event_type, "data": frame})
            usage = frame.get("usage")
            if isinstance(usage, dict):
                out["usage"].update(usage)
            if case["endpoint"] == "chat":
                choices = frame.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choices[0].get("finish_reason"):
                        out["finish"] = choices[0]["finish_reason"]
            elif case["endpoint"] == "messages":
                if event_type == "message_start":
                    out["message_start_usage"] = (frame.get("message") or {}).get("usage")
                elif event_type == "content_block_delta":
                    delta = frame.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        out["content"] += str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        out["reasoning"] += str(delta.get("thinking") or "")
                elif event_type == "message_delta":
                    out["message_delta_usage"] = frame.get("usage")
                    delta = frame.get("delta") or {}
                    out["finish"] = delta.get("stop_reason")
                elif event_type == "message_stop":
                    out["done"] = True
            else:
                if event_type == "response.output_text.delta":
                    out["content"] += str(frame.get("delta") or "")
                elif event_type.startswith("response.reasoning"):
                    out["reasoning"] += str(frame.get("delta") or "")
                elif event_type == "response.output_item.done":
                    item = frame.get("item") or {}
                    if item.get("type") == "function_call":
                        out["function_calls"].append(item)
                elif event_type == "response.completed":
                    response = frame.get("response") or {}
                    out["completed_response"] = response
                    out["finish"] = response.get("status")
                    out["done"] = True
                    if isinstance(response.get("usage"), dict):
                        out["usage"].update(response["usage"])
                    out["function_calls"].extend(
                        item for item in response.get("output") or []
                        if item.get("type") == "function_call")
                    if not out["content"]:
                        for item in response.get("output") or []:
                            for block in item.get("content") or []:
                                if block.get("type") == "output_text":
                                    out["content"] += str(block.get("text") or "")
    if out["function_calls"]:
        unique = {}
        for call in out["function_calls"]:
            unique[call.get("call_id") or call.get("id") or id(call)] = call
        out["function_calls"] = list(unique.values())
    _append_round(case, payload, out, stream)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CYB165_RECORDER.append({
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


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], expected_status: int,
         expected_content: Optional[str] = None,
         expected_stop: Optional[str] = None,
         expected_error_type: Optional[str] = None,
         expect_no_tool_calls: bool = False) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload, bool(payload.get("stream") is True))
    failures = [] if result["status"] == expected_status else [
        f"[{case['cid']}] HTTP {result['status']}（应 {expected_status}），"
        f"响应截400={result['text'][:400]!r}"]
    if expected_content is not None and result.get("content") != expected_content:
        failures.append(
            f"[{case['cid']}] 正文={result.get('content')!r}（应 {expected_content!r}）")
    if expected_stop is not None and result.get("finish") != expected_stop:
        failures.append(
            f"[{case['cid']}] stop_reason={result.get('finish')!r}（应 {expected_stop!r}）")
    if expected_error_type is not None:
        error = result.get("error")
        if not isinstance(error, dict) or error.get("type") != expected_error_type:
            failures.append(
                f"[{case['cid']}] error.type={error!r}（应 {expected_error_type!r}）")
    if expect_no_tool_calls and result.get("function_calls"):
        failures.append(
            f"[{case['cid']}] 官方当前未发起工具调用，实际工具调用={result['function_calls']!r}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 场景构造


def _chat_base(api_client: ModelAPIClient, prompt: str = "hi") -> Dict[str, Any]:
    return {"model": api_client.model_name, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 64, "stream": False}


def _responses_base(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_output_tokens": 2048,
            "input": [{"role": "user", "content": "Reply with exactly: OK"}]}


def _f7_previous_response_payload(api_client: ModelAPIClient,
                                  previous_response_id: Optional[str] = None) -> Dict[str, Any]:
    payload = {"model": api_client.model_name, "max_output_tokens": 1024,
               "input": "Reply with exactly: OK"}
    if previous_response_id is not None:
        payload["previous_response_id"] = previous_response_id
    return payload


def _messages_base(api_client: ModelAPIClient, prompt: str = "Reply with exactly: OK") -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}]}


def _f1_payloads(api_client: ModelAPIClient) -> Dict[str, List[Tuple[str, Dict[str, Any]]]]:
    g01_second = dict(_chat_base(api_client), max_completion_tokens=1048577)
    g01_second.pop("max_tokens", None)
    g01_fourth = dict(_chat_base(api_client), max_completion_tokens=1048577,
                      stream=True, stream_options={"include_usage": True})
    g01_fourth.pop("max_tokens", None)
    g02_tool = {"type": "function", "function": {
        "name": "set_cookies", "description": "Set browser cookies",
        "parameters": {"type": "object", "properties": {"cookies": {"type": "array", "items": {
            "$ref": "#/$defs/SetCookieParam"}}}, "required": ["cookies"]}}}
    g03_messages = [
        {"role": "user", "content": "What time is it?"},
        {"role": "assistant", "content": "", "tool_calls": [{
            "id": "call_empty_check_1", "type": "function",
            "function": {"name": "get_time", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_empty_check_1", "content": ""},
    ]
    g03_tools = [{"type": "function", "function": {
        "name": "get_time", "description": "Get current time",
        "parameters": {"type": "object", "properties": {}}}}]
    return {
        "G01": [
            ("F1-1", dict(_chat_base(api_client), max_tokens=1048577)),
            ("F1-2", g01_second),
            ("F1-3", dict(_chat_base(api_client), max_tokens=1048577,
                          stream=True, stream_options={"include_usage": True})),
            ("F1-4", g01_fourth),
        ],
        "G02": [
            ("F1-5", dict(_chat_base(api_client, "check cookie"), tools=[g02_tool])),
            ("F1-6", dict(_chat_base(api_client, "check cookie"), tools=[g02_tool],
                          stream=True, stream_options={"include_usage": True})),
        ],
        "G03": [
            ("F1-7", dict(_chat_base(api_client), max_tokens=64, stream=False,
                          tools=g03_tools, messages=copy.deepcopy(g03_messages))),
            ("F1-8", dict(_chat_base(api_client), max_tokens=64, stream=True,
                          stream_options={"include_usage": True}, tools=g03_tools,
                          messages=copy.deepcopy(g03_messages))),
        ],
        "G04": [
            ("F1-9", dict(_chat_base(api_client, "1+1=?"), reasoning_effort="medium")),
            ("F1-10", dict(_chat_base(api_client, "1+1=?"), thinking={"type": "disabled"})),
            ("F1-11", dict(_chat_base(api_client, "1+1=?"), reasoning_effort="medium",
                           stream=True, stream_options={"include_usage": True})),
            ("F1-12", dict(_chat_base(api_client, "1+1=?"), thinking={"type": "disabled"},
                           stream=True, stream_options={"include_usage": True})),
        ],
    }


def _audio_payload(api_client: ModelAPIClient, valid: bool, stream: bool) -> Dict[str, Any]:
    data = _wav_base64() if valid else "AAAA"
    text_part = {"type": "input_text", "text": "这条消息里我附了什么媒体文件？只说一句：收到什么类型；没收到就只回答 NO_MEDIA"}
    audio_part = {"type": "input_audio", "input_audio": {"data": data, "format": "wav"}}
    return {
        "model": api_client.model_name, "max_output_tokens": 2048,
        "input": [{"role": "user", "content": [text_part, audio_part]}],
        "stream": stream,
    }


def _wav_base64() -> str:
    rate = 16000
    pcm_parts = []
    for i in range(int(rate * 0.6)):
        pcm_parts.append(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))))
    pcm = b"".join(pcm_parts)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(pcm)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _session_payload(api_client: ModelAPIClient, endpoint: str, tag: str,
                     prompt: str) -> Dict[str, Any]:
    corpus = "\n".join(f"session record {index}: stable cache verification corpus."
                       for index in range(160))
    text = f"{tag}-BEGIN\n{corpus}\n{tag}-END"
    if endpoint == "chat":
        return {"model": api_client.model_name, "max_tokens": 1024,
                "messages": [{"role": "system", "content": text},
                             {"role": "user", "content": prompt}],
                "stream": True, "stream_options": {"include_usage": True},
                "prompt_cache_key": tag}
    if endpoint == "responses":
        return {"model": api_client.model_name, "max_output_tokens": 1024,
                "input": [{"role": "system", "content": text},
                          {"role": "user", "content": prompt}], "stream": True}
    return {"model": api_client.model_name, "max_tokens": 1024,
            "system": [{"type": "text", "text": text}],
            "messages": [{"role": "user", "content": prompt}], "stream": True}


def _structured_payloads(api_client: ModelAPIClient) -> List[Dict[str, Any]]:
    tool_responses = {"type": "function", "name": "get_weather",
                      "description": "查询指定城市的天气",
                      "parameters": {"type": "object", "properties": {
                          "loc": {"type": "string"},
                          "unit": {"type": "string", "enum": ["c", "f"]}},
                          "required": ["loc", "unit"], "additionalProperties": False},
                      "strict": True}
    tool_chat = {"type": "function", "function": {
        "name": "get_weather", "description": "查询指定城市的天气",
        "parameters": copy.deepcopy(tool_responses["parameters"])}}
    tool_messages = {"name": "get_weather", "description": "查询指定城市的天气",
                     "input_schema": copy.deepcopy(tool_responses["parameters"])}
    return [
        ("responses", dict(_responses_base(api_client), **{
            "input": [{"role": "user", "content": "杭州现在多少度？请用工具查。"},
                      {"type": "function_call", "call_id": "fc_1", "name": "get_weather",
                       "arguments": '{"loc":"Hangzhou","unit":"c"}'},
                      {"type": "function_call_output", "call_id": "fc_1", "output": '{"temp_c":23}'}],
            "tools": [tool_responses], "tool_choice": "auto"})),
        ("chat", dict(_chat_base(api_client, "你好，今天过得怎么样？"),
                      max_tokens=2048, tools=[tool_chat], tool_choice="auto")),
        ("messages", dict(_messages_base(api_client, "你好，今天过得怎么样？"),
                          tools=[tool_messages], tool_choice={"type": "auto"})),
        ("responses", dict(_responses_base(api_client), **{
            "input": [{"role": "user", "content": "你好，今天过得怎么样？"}],
            "tools": [tool_responses], "tool_choice": "auto"})),
        ("chat", dict(_chat_base(api_client, "杭州现在多少度？请用工具查。"),
                      max_tokens=2048, tools=[tool_chat],
                      messages=[{"role": "user", "content": "杭州现在多少度？请用工具查。"},
                                {"role": "assistant", "content": None, "tool_calls": [
                                    {"id": "dup_1", "type": "function", "function": {
                                        "name": "get_weather", "arguments": '{"loc":"Hangzhou","unit":"c"}'}}]},
                                {"role": "tool", "tool_call_id": "dup_1", "content": '{"temp_c":23}'},
                                {"role": "assistant", "content": None, "tool_calls": [
                                    {"id": "dup_1", "type": "function", "function": {
                                        "name": "get_weather", "arguments": '{"loc":"Beijing","unit":"c"}'}}]},
                                {"role": "tool", "tool_call_id": "dup_1", "content": '{"temp_c":19}'},
                                {"role": "user", "content": "两个城市差多少度？"}])),
    ]


# ---------------------------------------------------------------- 专用断言


def _run_f1_group(api_client: ModelAPIClient, test_logger, cid: str,
                  group: str, expected_status: int,
                  finishes: Tuple[str, ...] = (),
                  error_type: Optional[str] = None,
                  expect_no_tool_calls: bool = False) -> None:
    titles = {"G01": "输出预算 1048577", "G02": "悬空 Schema 引用",
              "G03": "空 tool 消息", "G04": "非法思考参数"}
    basis = "当前供应商实测" if group == "G01" else "2026-12-21 官方 kimi-k3.1-pro 实测"
    case = _case(cid, "chat", f"F1/{group} 参数契约", titles[group],
                 f"按{basis}：HTTP {expected_status}；"
                 f"finish 集合={finishes or '不断言'}；error.type={error_type or '不断言'}")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for fid, payload in _f1_payloads(api_client)[group]:
        _CURRENT_SCENE = f"{cid} {fid}"
        result = _post(api_client, case, payload, bool(payload.get("stream") is True))
        if result["status"] != expected_status:
            failures.append(f"[{cid} {fid}] HTTP {result['status']}（应 {expected_status}），"
                            f"响应截400={result.get('text', '')[:400]!r}")
        if expected_status == 200 and not result.get("done"):
            failures.append(f"[{cid} {fid}] 响应未完整结束")
        if finishes and result.get("finish") not in finishes:
            failures.append(f"[{cid} {fid}] finish={result.get('finish')!r}（允许值={finishes!r}）")
        if error_type is not None:
            error = result.get("error")
            if not isinstance(error, dict) or error.get("type") != error_type:
                failures.append(f"[{cid} {fid}] error.type={error!r}（应 {error_type}）")
        if expect_no_tool_calls and result.get("function_calls"):
            failures.append(f"[{cid} {fid}] 不应调用工具，实际={result['function_calls']!r}")
    _finish(case, failures, test_logger)


def _f3_usage_frame_failures(frames: List[Dict[str, Any]]) -> List[str]:
    failures: List[str] = []
    if not frames or frames[-1].get("event") != "done":
        failures.append("最后一帧不是 data: [DONE]")
    json_frames = [frame for frame in frames if isinstance(frame.get("data"), dict)]
    if not json_frames:
        return failures + ["没有可解析的 SSE JSON 帧"]
    last = json_frames[-1]["data"]
    usage = last.get("usage")
    if last.get("choices") != [] or not isinstance(usage, dict):
        failures.append(f"[DONE] 前最后一个 JSON 数据帧不是 choices=[] + usage：{last!r}")
        return failures
    independent = [frame["data"] for frame in json_frames
                   if frame["data"].get("choices") == [] and isinstance(frame["data"].get("usage"), dict)]
    if len(independent) != 1:
        failures.append(f"独立 choices=[] usage 帧应恰好 1 个，实际={len(independent)}")

    core_keys = ["prompt_tokens", "completion_tokens", "total_tokens",
                 "completion_tokens_details", "prompt_tokens_details"]
    actual_core = [key for key in usage if key in core_keys]
    if actual_core != core_keys:
        failures.append(f"usage 核心键缺失或顺序错误：{actual_core!r} != {core_keys!r}")
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            failures.append(f"usage.{key} 应为非负整数，实际={value!r}")
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    total = usage.get("total_tokens")
    if all(isinstance(value, int) and not isinstance(value, bool)
           for value in (prompt, completion, total)) and total != prompt + completion:
        failures.append(f"total_tokens 应等于 prompt+completion，实际={prompt}+{completion}!={total}")
    if "cached_tokens" in usage and (
            not isinstance(usage["cached_tokens"], int) or isinstance(usage["cached_tokens"], bool)
            or usage["cached_tokens"] < 0):
        failures.append(f"usage.cached_tokens 应为非负整数，实际={usage['cached_tokens']!r}")

    completion_details = usage.get("completion_tokens_details")
    if not isinstance(completion_details, dict) or list(completion_details) != ["reasoning_tokens"]:
        failures.append(f"completion_tokens_details 键集/顺序错误：{completion_details!r}")
    else:
        reasoning = completion_details["reasoning_tokens"]
        if not isinstance(reasoning, int) or isinstance(reasoning, bool) or reasoning < 0:
            failures.append(f"reasoning_tokens 应为非负整数，实际={reasoning!r}")
    prompt_details = usage.get("prompt_tokens_details")
    if not isinstance(prompt_details, dict) or "cache_write_tokens" not in prompt_details:
        failures.append(f"prompt_tokens_details 缺 cache_write_tokens：{prompt_details!r}")
    else:
        for key in ("cache_write_tokens", "cached_tokens"):
            if key not in prompt_details:
                continue
            value = prompt_details[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                failures.append(f"prompt_tokens_details.{key} 应为非负整数，实际={value!r}")
    return failures


def _run_usage_frame(api_client: ModelAPIClient, test_logger, cid: str) -> None:
    case = _case(cid, "chat", "F3 独立 usage 帧", "末尾必须有 choices=[] 的独立完整 usage 帧",
                 "HTTP 200；[DONE] 前最后一个 JSON 数据帧为 choices=[] + 完整 usage；"
                 "核心键有序、数值自洽，cached_tokens 按官方缓存状态可选")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, _f9_payload(api_client, "chat"), True)
    failures = [] if result["status"] == 200 else [f"[{cid}] HTTP {result['status']}（应 200）"]
    failures.extend(_f3_usage_frame_failures(result.get("frames") or []))
    _finish(case, failures, test_logger)


def _with_structured_format(endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """仅在原始请求上增加官方协议对应的 json_schema 配置。"""
    payload = copy.deepcopy(payload)
    schema = {"type": "object", "properties": {"answer": {"type": "string"}},
              "required": ["answer"], "additionalProperties": False}
    if endpoint == "responses":
        payload["text"] = {"format": {"type": "json_schema", "name": "structured_answer",
                                      "schema": schema, "strict": True}}
    elif endpoint == "messages":
        payload["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    else:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "structured_answer", "schema": schema, "strict": True},
        }
    return payload


def _run_structured(api_client: ModelAPIClient, test_logger, cid: str,
                    fid: str, endpoint: str, payload: Dict[str, Any],
                    enabled: bool) -> None:
    mode = "启用 json_schema" if enabled else "未启用结构化约束"
    expect = ("HTTP 200、正文非空、无新工具调用；未启用结构化约束，不要求正文为 JSON"
              if not enabled else
              "HTTP 200、无新工具调用；正文为仅含 answer 字符串字段且符合 Schema 的 JSON Object")
    case = _case(cid, endpoint, "F4 三协议结构化输出", f"{fid} {mode}", expect)
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{cid} {fid} {mode}"
    _CURRENT_LOGGER = test_logger
    request = _with_structured_format(endpoint, payload) if enabled else copy.deepcopy(payload)
    request["model"] = api_client.model_name
    result = _post(api_client, case, request, bool(request.get("stream") is True))
    failures: List[str] = []
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200）")
    content = result.get("content") or ""
    if not content.strip():
        failures.append(f"[{cid}] 正文为空")
    calls = result.get("function_calls") or []
    if calls:
        failures.append(f"[{cid}] 官方当前场景无新工具调用，实际={calls!r}")
    if enabled and content.strip():
        try:
            document = json.loads(content)
        except (TypeError, ValueError) as exc:
            failures.append(f"[{cid}] 启用 json_schema 后正文非合法 JSON：{exc}")
        else:
            if not isinstance(document, dict) or set(document) != {"answer"}:
                failures.append(f"[{cid}] JSON 必须仅含 answer 字段，实际={document!r}")
            elif not isinstance(document["answer"], str):
                failures.append(f"[{cid}] answer 必须为字符串，实际={document['answer']!r}")
    _finish(case, failures, test_logger)


def _run_message_usage_consistency(api_client: ModelAPIClient, test_logger,
                                   cid: str, cold_prompt: str,
                                   hot_prompt: str) -> None:
    case = _case(cid, "messages", "F5 message_start/message_delta 用量一致",
                 "Messages 流式冷/热发的输入及缓存用量必须一致",
                 "仅两发：冷发 cache_creation>0/cache_read=0；热发 cache_read>0/cache_creation=0；"
                 "每轮 HTTP 200、message_start/message_delta 输入及缓存字段全一致并收到 message_stop")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    session_tag = f"session-f5-{time.time_ns()}"
    failures: List[str] = []
    rounds = (("冷发", cold_prompt, False), ("热发", hot_prompt, True))
    for phase, prompt, hot in rounds:
        _CURRENT_SCENE = f"{cid} {phase}"
        payload = _session_payload(api_client, "messages", session_tag, prompt)
        result = _post(api_client, case, payload, True)
        start = result.get("message_start_usage") or {}
        delta = result.get("message_delta_usage") or {}
        label = f"[{cid} {phase}]"
        if result["status"] != 200:
            failures.append(f"{label} HTTP {result['status']}（应 200）")
        if not start or not delta:
            failures.append(f"{label} 缺少 message_start/message_delta usage：{start!r} / {delta!r}")
        else:
            for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "cache_creation"):
                if start.get(key) != delta.get(key):
                    failures.append(f"{label} {key} 不一致：{start.get(key)!r} != {delta.get(key)!r}")
            created = delta.get("cache_creation_input_tokens")
            read = delta.get("cache_read_input_tokens")
            if hot:
                if not isinstance(read, int) or isinstance(read, bool) or read <= 0:
                    failures.append(f"{label} cache_read_input_tokens 应>0，实际={read!r}")
                if not isinstance(created, int) or isinstance(created, bool) or created != 0:
                    failures.append(f"{label} cache_creation_input_tokens 应=0，实际={created!r}")
            else:
                if not isinstance(created, int) or isinstance(created, bool) or created <= 0:
                    failures.append(f"{label} cache_creation_input_tokens 应>0，实际={created!r}")
                if not isinstance(read, int) or isinstance(read, bool) or read != 0:
                    failures.append(f"{label} cache_read_input_tokens 应=0，实际={read!r}")
        if not result.get("done"):
            failures.append(f"{label} 未收到 message_stop")
    _finish(case, failures, test_logger)


def _run_cache_case(api_client: ModelAPIClient, test_logger, cid: str,
                    endpoint: str, prompt: str,
                    store: Optional[bool] = None,
                    stream: bool = True) -> None:
    mode = "流式" if stream else "非流式"
    case = _case(cid, endpoint, "F6 冷写热读",
                 f"{mode}同前缀冷写后紧接热读应稳定命中",
                 "仅两发：首次冷写>0；第二次同前缀热读 cached/read tokens>0；HTTP 200 且响应完整")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    mode_key = "stream" if stream else "nonstream"
    # 每次运行、每个协议/流式模式组合均使用全新前缀，保证首发为冷写。
    prefix = f"cache-{endpoint}-{mode_key}-{cid.lower()}-{time.time_ns()}"
    payload = _session_payload(api_client, endpoint, prefix, prompt)
    if store is not None:
        payload["store"] = store
    if not stream:
        payload.pop("stream", None)
        payload.pop("stream_options", None)
    _CURRENT_SCENE = f"{cid} 冷写"
    _CURRENT_LOGGER = test_logger
    first = _post(api_client, case, payload, stream)
    _CURRENT_SCENE = f"{cid} 紧接热读"
    second = _post(api_client, case, copy.deepcopy(payload), stream)
    failures: List[str] = []
    for label, result in (("冷写", first), ("热读", second)):
        if result["status"] != 200:
            failures.append(f"[{cid} {label}] HTTP {result['status']}（应 200）")
        if not result.get("done"):
            completion = "SSE 未完整结束" if stream else "非流式响应未完整结束"
            failures.append(f"[{cid} {label}] {completion}")
    if endpoint == "messages":
        write = (first.get("usage") or {}).get("cache_creation_input_tokens")
        hit = (second.get("usage") or {}).get("cache_read_input_tokens")
    else:
        details = (first.get("usage") or {}).get("prompt_tokens_details" if endpoint == "chat" else "input_tokens_details") or {}
        write = details.get("cache_write_tokens")
        hit = ((second.get("usage") or {}).get("prompt_tokens_details" if endpoint == "chat" else "input_tokens_details") or {}).get("cached_tokens")
    if not isinstance(write, int) or write <= 0:
        failures.append(f"[{cid}] 冷写缓存写入应>0，实际={write!r}")
    if not isinstance(hit, int) or hit <= 0:
        failures.append(f"[{cid}] 紧接热读缓存命中应>0，实际={hit!r}")
    _finish(case, failures, test_logger)


def _run_valid_messages_json(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("W28", "messages", "F8 Messages JSON 合法性", "Messages 响应必须为合法 JSON 消息",
                 "HTTP 200；type=message、content 为数组、input/output/total tokens 均为非负整数")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = "W28 Messages JSON 合法性"
    _CURRENT_LOGGER = test_logger
    payload = _messages_base(api_client, "鸡兔同笼：共 35 个头、94 只脚，各多少？请先推理再回答。")
    payload["max_tokens"] = 4096
    result = _post(api_client, case, payload, False)
    failures: List[str] = []
    data = result.get("json")
    if result["status"] != 200:
        failures.append(f"[W28] HTTP {result['status']}（应 200）")
    if not isinstance(data, dict) or data.get("type") != "message" or not isinstance(data.get("content"), list):
        failures.append(f"[W28] 响应不是合法 Messages JSON 消息：{data!r}")
    usage = data.get("usage") if isinstance(data, dict) else {}
    for key in ("input_tokens", "output_tokens"):
        if not isinstance(usage.get(key), int) or isinstance(usage.get(key), bool) or usage[key] < 0:
            failures.append(f"[W28] usage.{key} 非负整数缺失：{usage.get(key)!r}")
    _finish(case, failures, test_logger)


_F9_CACHE_KEY = "probe-chat_stream-774c8b2120ac"


def _f9_payload(api_client: ModelAPIClient, endpoint: str) -> Dict[str, Any]:
    payload = _session_payload(
        api_client, endpoint, "SESSION-774c8b2120ac",
        "Reply with the single token OK1 only. Do not add punctuation or explanation.")
    if endpoint in ("chat", "responses"):
        payload["prompt_cache_key"] = _F9_CACHE_KEY
    return payload


def _f9_forbidden_fields(value: Any, path: str = "usage") -> List[str]:
    found: List[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key in ("template_cached_tokens", "ttl_5m_tokens"):
                found.append(child_path)
            found.extend(_f9_forbidden_fields(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_f9_forbidden_fields(child, f"{path}[{index}]"))
    return found


def _f9_failures(endpoint: str, result: Dict[str, Any],
                 require_charset: bool = False) -> List[str]:
    failures: List[str] = []
    headers = result.get("headers") or {}
    content_type = next((value for key, value in headers.items()
                         if key.lower() == "content-type"), None)
    if require_charset:
        parts = [part.strip().lower() for part in (content_type or "").split(";")]
        if parts[0] != "text/event-stream" or "charset=utf-8" not in parts[1:]:
            failures.append(f"Content-Type={content_type!r}，客户要求必须包含 charset=utf-8")
    elif content_type != "text/event-stream":
        failures.append(f"Content-Type={content_type!r}，官方当前为 'text/event-stream'（无 charset）")
    frames = result.get("frames") or []
    if endpoint == "chat":
        terminators: List[int] = []
        reasoning_indexes: List[int] = []
        content_indexes: List[int] = []
        usages = []
        for index, frame in enumerate(frames):
            data = frame.get("data")
            if not isinstance(data, dict):
                continue
            choices = data.get("choices") or []
            if not choices:
                if isinstance(data.get("usage"), dict):
                    usages.append(("独立 usage 帧", data.get("usage")))
                continue
            choice = choices[0]
            delta = choice.get("delta") or {}
            if delta.get("reasoning_content"):
                reasoning_indexes.append(index)
            if "reasoning_content" in delta and delta["reasoning_content"] == "":
                terminators.append(index)
            if delta.get("content"):
                content_indexes.append(index)
            if choice.get("finish_reason") is not None:
                usages.append(("finish choices[0].usage", choice.get("usage")))
        if len(terminators) != 1:
            failures.append(f"空 reasoning_content 终止符应恰好 1 个，实际位置={terminators}")
        elif not reasoning_indexes or not content_indexes or not (
                reasoning_indexes[-1] < terminators[0] < content_indexes[0]):
            failures.append(f"空 reasoning_content 终止符位置错误：reasoning={reasoning_indexes}，"
                            f"terminator={terminators}，content={content_indexes}")
        if len(usages) != 2:
            failures.append(f"Chat 应有 finish 与独立帧两处 usage，实际={len(usages)} 处")
        for label, usage in usages:
            if not isinstance(usage, dict):
                failures.append(f"Chat {label} 缺少 usage 对象")
                continue
            forbidden = _f9_forbidden_fields(usage)
            if forbidden:
                failures.append(f"Chat {label} 含官方当前不存在的扩展字段：{forbidden}")
    elif endpoint == "responses":
        expected_events = ["response.created", "response.in_progress", "response.completed"]
        echo_events = []
        completed_usage = None
        for frame in frames:
            data = frame.get("data")
            if not isinstance(data, dict):
                continue
            response = data.get("response")
            if isinstance(response, dict):
                event = frame.get("event") or data.get("type")
                echo_events.append(event)
                if response.get("prompt_cache_key") != _F9_CACHE_KEY:
                    failures.append(f"{event} prompt_cache_key 回显错误：{response.get('prompt_cache_key')!r}")
            if (frame.get("event") or data.get("type")) == "response.completed":
                completed_usage = response.get("usage") if isinstance(response, dict) else None
        if echo_events != expected_events:
            failures.append(f"Responses 含 response 对象的事件序列错误：{echo_events!r} != {expected_events!r}")
        if not isinstance(completed_usage, dict):
            failures.append("Responses response.completed 缺少 usage")
        else:
            forbidden = _f9_forbidden_fields(completed_usage)
            if forbidden:
                failures.append(f"Responses usage 含官方当前不存在的扩展字段：{forbidden}")
    return failures


def _run_f9(api_client: ModelAPIClient, test_logger, cid: str, endpoint: str) -> None:
    require_charset = cid in ("W19", "W43", "W44")
    header_expect = ("必须包含 charset=utf-8（客户强制要求）" if require_charset
                     else "精确为 text/event-stream（无 charset）")
    case = _case(cid, endpoint, "F9 三协议 SSE 响应头与字段",
                 "SSE 响应头及协议特定回显/终止符与官方当前行为一致",
                 f"Content-Type {header_expect}；Chat 空 reasoning 终止符位置正确；"
                 "Responses 回显 prompt_cache_key；Chat/Responses usage 无 template_cached_tokens/ttl_5m_tokens")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    result = _post(api_client, case, _f9_payload(api_client, endpoint), True)
    failures = [] if result["status"] == 200 else [f"[{cid}] HTTP {result['status']}（应 200）"]
    if not result.get("done"):
        failures.append(f"[{cid}] 流式响应未完整结束")
    failures.extend(_f9_failures(endpoint, result, require_charset=require_charset))
    _finish(case, failures, test_logger)


def _f10_normalized_shapes(endpoint: str, frames: List[Dict[str, Any]]):
    normalized = []
    block_types: Dict[Any, str] = {}
    for frame in frames:
        data = frame.get("data")
        event = frame.get("event") or (data.get("type") if isinstance(data, dict) else "")
        if endpoint == "chat":
            if event == "done":
                shape = "done"
            elif not isinstance(data, dict):
                shape = "invalid"
            else:
                choices = data.get("choices") or []
                if not choices:
                    shape = "usage_empty_choices" if isinstance(data.get("usage"), dict) else "empty_choices"
                else:
                    choice = choices[0]
                    delta = choice.get("delta") or {}
                    if choice.get("finish_reason") is not None:
                        shape = "finish"
                    elif delta.get("role"):
                        shape = "role"
                    elif "reasoning_content" in delta:
                        shape = "reasoning" if delta["reasoning_content"] else "reasoning_end"
                    elif "content" in delta:
                        shape = "content" if delta["content"] else "content_empty"
                    else:
                        shape = "empty"
        elif endpoint == "messages":
            if not isinstance(data, dict):
                shape = "invalid"
            elif event == "content_block_start":
                index = data.get("index")
                block_type = (data.get("content_block") or {}).get("type") or "unknown"
                block_types[index] = block_type
                shape = f"{block_type}_start"
            elif event == "content_block_stop":
                block_type = block_types.get(data.get("index"), "unknown")
                shape = f"{block_type}_stop"
            elif event == "content_block_delta":
                shape = (data.get("delta") or {}).get("type") or "unknown_delta"
            else:
                shape = event or "unknown"
        else:
            shape = event or "unknown"
        normalized.append((shape, frame))
    return normalized


def _f10_check_usage(failures: List[str], label: str, usage: Any,
                     keys: List[str], nested: Dict[str, List[str]]) -> None:
    if not isinstance(usage, dict):
        failures.append(f"{label} 缺少 usage 对象：{usage!r}")
        return
    if list(usage) != keys:
        failures.append(f"{label} usage 键集/顺序不符：{list(usage)!r} != {keys!r}")
    for key, expected in nested.items():
        value = usage.get(key)
        if not isinstance(value, dict) or list(value) != expected:
            actual = list(value) if isinstance(value, dict) else value
            failures.append(f"{label} {key} 键集/顺序不符：{actual!r} != {expected!r}")


def _f10_shape_failures(endpoint: str, frames: List[Dict[str, Any]]) -> List[str]:
    sequences = {
        "chat": [("role", False), ("reasoning", True), ("reasoning_end", False),
                 ("content", True), ("finish", False), ("usage_empty_choices", False), ("done", False)],
        "messages": [("message_start", False), ("thinking_start", False),
                     ("thinking_delta", True), ("thinking_stop", False),
                     ("text_start", False), ("text_delta", True), ("text_stop", False),
                     ("message_delta", False), ("message_stop", False)],
        "responses": [("response.created", False), ("response.in_progress", False),
                      ("response.output_item.added", False), ("response.reasoning_summary_part.added", False),
                      ("response.reasoning_summary_text.delta", True), ("response.reasoning_summary_text.done", False),
                      ("response.reasoning_summary_part.done", False), ("response.output_item.done", False),
                      ("response.output_item.added", False), ("response.content_part.added", False),
                      ("response.output_text.delta", True), ("response.output_text.done", False),
                      ("response.content_part.done", False), ("response.output_item.done", False),
                      ("response.completed", False)],
    }
    normalized = _f10_normalized_shapes(endpoint, frames)
    collapsed = []
    for shape, _ in normalized:
        if collapsed and collapsed[-1][0] == shape:
            collapsed[-1][1] += 1
        else:
            collapsed.append([shape, 1])
    expected = sequences[endpoint]
    sequence_ok = [item[0] for item in collapsed] == [item[0] for item in expected]
    if sequence_ok:
        sequence_ok = all(count >= 1 if repeatable else count == 1
                          for (_, count), (_, repeatable) in zip(collapsed, expected))
    failures: List[str] = []
    if not sequence_ok:
        actual_text = " -> ".join(f"{name}*{count}" for name, count in collapsed)
        expected_text = " -> ".join(name + ("+" if repeatable else "*1") for name, repeatable in expected)
        failures.append(f"chunk 块序列不符：{actual_text}；官方应为 {expected_text}")

    chat_keys = ["id", "object", "created", "model", "choices"]
    message_keys = {
        "message_start": ["type", "message"],
        "content_block_start": ["type", "index", "content_block"],
        "content_block_delta": ["type", "index", "delta"],
        "content_block_stop": ["type", "index"],
        "message_delta": ["type", "delta", "usage"],
        "message_stop": ["type"],
    }
    response_keys = {
        "response.created": ["type", "sequence_number", "response"],
        "response.in_progress": ["type", "sequence_number", "response"],
        "response.output_item.added": ["type", "sequence_number", "output_index", "item"],
        "response.reasoning_summary_part.added": ["type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
        "response.reasoning_summary_text.delta": ["type", "sequence_number", "item_id", "output_index", "summary_index", "delta"],
        "response.reasoning_summary_text.done": ["type", "sequence_number", "item_id", "output_index", "summary_index", "text"],
        "response.reasoning_summary_part.done": ["type", "sequence_number", "item_id", "output_index", "summary_index", "part"],
        "response.output_item.done": ["type", "sequence_number", "output_index", "item"],
        "response.content_part.added": ["type", "sequence_number", "item_id", "output_index", "content_index", "part"],
        "response.output_text.delta": ["type", "sequence_number", "item_id", "output_index", "content_index", "delta", "logprobs"],
        "response.output_text.done": ["type", "sequence_number", "item_id", "output_index", "content_index", "text", "logprobs"],
        "response.content_part.done": ["type", "sequence_number", "item_id", "output_index", "content_index", "part"],
        "response.completed": ["type", "sequence_number", "response"],
    }
    for shape, frame in normalized:
        data = frame.get("data")
        if endpoint == "chat":
            if shape == "done":
                continue
            expected_keys = chat_keys + (["usage"] if shape == "usage_empty_choices" else [])
        else:
            event = frame.get("event") or (data.get("type") if isinstance(data, dict) else "")
            expected_keys = (message_keys if endpoint == "messages" else response_keys).get(event)
        if expected_keys is None:
            failures.append(f"未知帧类型，无法核对顶层键序：event={frame.get('event')!r}, shape={shape!r}")
        elif not isinstance(data, dict) or list(data) != expected_keys:
            actual = list(data) if isinstance(data, dict) else data
            failures.append(f"{shape} 顶层键集/顺序不符：{actual!r} != {expected_keys!r}")

    chat_usage_keys = ["prompt_tokens", "completion_tokens", "total_tokens",
                       "completion_tokens_details", "prompt_tokens_details"]
    chat_nested = {"completion_tokens_details": ["reasoning_tokens"],
                   "prompt_tokens_details": ["cache_write_tokens"]}
    message_start_keys = ["input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                          "output_tokens", "cache_creation", "service_tier", "inference_geo",
                          "prompt_tokens", "cached_tokens"]
    message_delta_keys = ["input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                          "output_tokens", "cache_creation", "output_tokens_details", "prompt_tokens",
                          "completion_tokens", "total_tokens", "cached_tokens"]
    cache_nested = {"cache_creation": ["ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"]}
    for shape, frame in normalized:
        data = frame.get("data")
        if not isinstance(data, dict):
            continue
        if endpoint == "chat" and shape == "finish":
            choices = data.get("choices") or []
            usage = choices[0].get("usage") if choices else None
            _f10_check_usage(failures, "Chat finish choices[0].usage", usage, chat_usage_keys, chat_nested)
        elif endpoint == "chat" and shape == "usage_empty_choices":
            _f10_check_usage(failures, "Chat 独立 usage 帧", data.get("usage"), chat_usage_keys, chat_nested)
        elif endpoint == "messages" and shape == "message_start":
            _f10_check_usage(failures, "Messages message_start", (data.get("message") or {}).get("usage"),
                             message_start_keys, cache_nested)
        elif endpoint == "messages" and shape == "message_delta":
            nested = dict(cache_nested, output_tokens_details=["thinking_tokens"])
            _f10_check_usage(failures, "Messages message_delta", data.get("usage"), message_delta_keys, nested)
        elif endpoint == "responses" and shape == "response.completed":
            keys = ["input_tokens", "input_tokens_details", "output_tokens", "output_tokens_details", "total_tokens"]
            nested = {"input_tokens_details": ["cache_write_tokens", "cached_tokens"],
                      "output_tokens_details": ["reasoning_tokens"]}
            _f10_check_usage(failures, "Responses response.completed", (data.get("response") or {}).get("usage"), keys, nested)
    return failures


def _run_f10_shape(api_client: ModelAPIClient, test_logger, cid: str,
                   endpoint: str, payload: Dict[str, Any]) -> None:
    case = _case(cid, endpoint, "F10 三协议流式键序与块序",
                 "顶层键序、usage 键集/顺序及 chunk 块序列与官方直连一致",
                 "HTTP 200；按 2026-12-21 官方 kimi-k3.1-pro 原始请求样本逐事件断言键序和阶段序列；delta 数量不固定")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = cid
    _CURRENT_LOGGER = test_logger
    request = copy.deepcopy(payload)
    request["model"] = api_client.model_name
    result = _post(api_client, case, request, True)
    failures = [] if result["status"] == 200 else [f"[{cid}] HTTP {result['status']}（应 200）"]
    if not result.get("done"):
        failures.append(f"[{cid}] 流式响应未完整结束")
    failures.extend(_f10_shape_failures(endpoint, result.get("frames") or []))
    _finish(case, failures, test_logger)


def _run_f7_previous_response(api_client: ModelAPIClient, test_logger) -> None:
    case = _case("W45", "responses", "F7-1 previous_response_id",
                 "真实 response ID 串联仍按官方 stateless 契约返回 400",
                 "第一轮普通请求 HTTP 200 并取得真实响应 id；第二轮以其作为 previous_response_id，"
                 "按官方 stateless 契约返回 HTTP 400 + invalid_request_error")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    _CURRENT_SCENE = "W45 获取真实 response_id"
    first = _post(api_client, case, _f7_previous_response_payload(api_client), False)
    response_id = None
    if first["status"] != 200:
        failures.append(f"[W45 第一轮] HTTP {first['status']}（应 200）")
    else:
        data = first.get("json")
        candidate = data.get("id") if isinstance(data, dict) else None
        if not isinstance(candidate, str) or not candidate.strip():
            failures.append(f"[W45 第一轮] 响应 JSON 缺少非空 id：{data!r}")
        else:
            response_id = candidate
    if response_id is None:
        _finish(case, failures, test_logger)
        return
    _CURRENT_SCENE = "W45 使用真实 previous_response_id"
    second = _post(api_client, case,
                   _f7_previous_response_payload(api_client, response_id), False)
    if second["status"] != 400:
        failures.append(f"[W45 第二轮] HTTP {second['status']}（真实 ID 串联应 400）")
    error = second.get("error")
    if not isinstance(error, dict) or error.get("type") != "invalid_request_error":
        failures.append(f"[W45 第二轮] error.type={error!r}（应 invalid_request_error）")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.cyb_agdc2_165
class TestCybAGDC2_165:
    """AGDC2-165：35 个用例（含 F7-1 previous_response_id）；F5 单用例包含冷/热两轮。"""

    def test_01_f1_g01_output_budget(self, api_client, test_logger):
        _run_f1_group(api_client, test_logger, "W01", "G01", 400,
                      error_type="invalid_request_error")

    def test_02_f1_g02_dangling_defs(self, api_client, test_logger):
        _run_f1_group(api_client, test_logger, "W02", "G02", 400,
                      error_type="invalid_request_error")

    def test_03_f1_g03_empty_tool_content(self, api_client, test_logger):
        _run_f1_group(api_client, test_logger, "W03", "G03", 200,
                      finishes=("length",), expect_no_tool_calls=True)

    def test_04_f1_g04_invalid_thinking(self, api_client, test_logger):
        _run_f1_group(api_client, test_logger, "W04", "G04", 200,
                      finishes=("stop", "length"))

    def test_13_f2_audio_valid_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W13", "responses", "F2 Responses input_audio", "完整 WAV input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, True, False), 400)

    def test_14_f2_audio_empty_nonstream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W14", "responses", "F2 Responses input_audio", "短 data input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, False, False), 400)

    def test_15_f2_audio_valid_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W15", "responses", "F2 Responses input_audio", "流式完整 WAV input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, True, True), 400)

    def test_16_f2_audio_empty_stream(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W16", "responses", "F2 Responses input_audio", "流式短 data input_audio 应 400", "HTTP 400（unsupported input_audio）"),
             _audio_payload(api_client, False, True), 400)

    def test_17_f3_usage_frame(self, api_client, test_logger):
        _run_usage_frame(api_client, test_logger, "W17")

    def test_19_f9_chat_sse_headers_and_fields(self, api_client, test_logger):
        _run_f9(api_client, test_logger, "W19", "chat")

    def test_43_f9_messages_sse_headers(self, api_client, test_logger):
        _run_f9(api_client, test_logger, "W43", "messages")

    def test_44_f9_responses_sse_headers_and_fields(self, api_client, test_logger):
        _run_f9(api_client, test_logger, "W44", "responses")

    def test_20_f10_chat_shape_order(self, api_client, test_logger):
        _run_f10_shape(api_client, test_logger, "W20", "chat", {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "只回复两个字：收到"}],
            "max_completion_tokens": 1024, "stream": True,
            "stream_options": {"include_usage": True},
        })

    def test_21_f10_messages_shape_order(self, api_client, test_logger):
        _run_f10_shape(api_client, test_logger, "W21", "messages", {
            "model": api_client.model_name, "max_tokens": 1024,
            "messages": [{"role": "user", "content": "只回复两个字：收到"}],
            "stream": True,
        })

    def test_22_f10_responses_shape_order(self, api_client, test_logger):
        _run_f10_shape(api_client, test_logger, "W22", "responses", {
            "model": api_client.model_name, "input": "只回复两个字：收到",
            "max_output_tokens": 1024, "stream": True,
        })

    def test_23_f4_responses_tool_history(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W23", "F4-1", "responses",
                        _structured_payloads(api_client)[0][1], False)

    def test_24_f4_chat_tool_call(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W24", "F4-2", "chat",
                        _structured_payloads(api_client)[1][1], False)

    def test_25_f4_messages_tool_use(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W25", "F4-3", "messages",
                        _structured_payloads(api_client)[2][1], False)

    def test_26_f4_responses_tool_call(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W26", "F4-4", "responses",
                        _structured_payloads(api_client)[3][1], False)

    def test_27_f4_chat_multi_round_tools(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W27", "F4-5", "chat",
                        _structured_payloads(api_client)[4][1], False)

    def test_38_f4_1_responses_tool_history_json_schema(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W38", "F4-1", "responses",
                        _structured_payloads(api_client)[0][1], True)

    def test_39_f4_2_chat_json_schema(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W39", "F4-2", "chat",
                        _structured_payloads(api_client)[1][1], True)

    def test_40_f4_3_messages_json_schema(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W40", "F4-3", "messages",
                        _structured_payloads(api_client)[2][1], True)

    def test_41_f4_4_responses_json_schema(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W41", "F4-4", "responses",
                        _structured_payloads(api_client)[3][1], True)

    def test_42_f4_5_chat_multi_round_json_schema(self, api_client, test_logger):
        _run_structured(api_client, test_logger, "W42", "F4-5", "chat",
                        _structured_payloads(api_client)[4][1], True)

    def test_28_f8_messages_json_valid(self, api_client, test_logger):
        _run_valid_messages_json(api_client, test_logger)

    def test_29_f5_message_usage_consistency_cold_hot(self, api_client, test_logger):
        _run_message_usage_consistency(
            api_client, test_logger, "W29",
            "Reply with the single token OK1 only. Do not add punctuation or explanation.",
            "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_31_f6_chat_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W31", "chat", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_32_f6_responses_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W32", "responses", "Reply with the single token OK1 only. Do not add punctuation or explanation.", store=False)

    def test_33_f6_messages_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W33", "messages", "Reply with the single token OK2 only. Do not add punctuation or explanation.")

    def test_35_f6_chat_nonstream_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W35", "chat", "Reply with the single token OK1 only. Do not add punctuation or explanation.", stream=False)

    def test_36_f6_responses_nonstream_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W36", "responses", "Reply with the single token OK1 only. Do not add punctuation or explanation.", store=False, stream=False)

    def test_37_f6_messages_nonstream_cache_hit(self, api_client, test_logger):
        _run_cache_case(api_client, test_logger, "W37", "messages", "Reply with the single token OK1 only. Do not add punctuation or explanation.", stream=False)

    def test_34_f7_messages_bogus_thinking_accepted(self, api_client, test_logger):
        _run(api_client, test_logger,
             _case("W34", "messages", "F7-2 非法 thinking",
                   "Messages zqx_bogus_thinking 按当前官方行为返回 200",
                   "HTTP 200 + end_turn + content=OK（当前官方接受 zqx_bogus_thinking）"),
             dict(_messages_base(api_client), thinking={"type": "zqx_bogus_thinking", "budget_tokens": 1024}),
             200, expected_content="OK", expected_stop="end_turn")

    def test_45_f7_1_responses_previous_response_id_stateless(self, api_client, test_logger):
        _run_f7_previous_response(api_client, test_logger)
