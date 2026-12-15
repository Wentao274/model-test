"""永沐科技 AGDC2-156 问题复验套件（26 用例：10 非 TTL + 16 TTL）。

来源：ones工单/永沐科技/AGDC2-156/pipeline_run_19977_report.md 及同目录
image1.png、image2.png、image3.png。Messages tools 按官 key 行为验证：any、
none、非法选择器、指定函数思考开关、auto、省略 tool_choice、重复工具名，
以及首轮 tool_use 后回传受控 receipt 并得到最终回答。

Messages cache 按原场景执行 fixed_prefix/multi_turn 各 10 轮，间隔 0.2 秒，
命中定义为 usage.cache_read_input_tokens>0，目标命中率>=0.9。报告未公开其
汇总命中率的其他计算公式，本套件明确只采用上述可复核定义，不把大量缓存
读取误写成完全未命中。长前缀补足为精确 12000 字符并按 SESSION/编号风格
重建，多轮历史仅最近 assistant 保留 cache_control，被省略的中部不冒充原文。

新增 16 个 TTL 用例：Messages/Responses 各含非流式 5m/1h、合法与非法参数
校验 4 例、流式 5m/1h。覆盖 cache_creation 分档、Responses input_tokens_details
缓存写入明细、Msh 双档写入头、message_start.message.usage、response.completed
的 response.usage，以及非法 cache_control.type/ttl 和 prompt_cache_options.mode/ttl。
TTL 原始长文中部被截断，按可见 Cache TTL/仓库记录风格以运行时唯一前缀重建，
不声称逐字恢复原文。Messages/Responses 均环境注入 model 并使用 Bearer 鉴权；
header 名大小写不敏感，字段缺失与数值 0 分开判定。

报告：全轮次 recorder 保存完整请求、原始响应/聚合 JSON、全部响应头、Msh 头、
HTTP 和耗时，由 base/ymkj_agdc2_156_html_report.py 生成专属 HTML+Markdown。
默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块保持
原始请求参数，不参与全局采样覆盖。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_YMKJ156_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/messages"
_PATHS = {"messages": _PATH, "responses": "/v1/responses"}
_MISSING = object()


def _case(cid: str, title: str, expect: str, endpoint: str = "messages",
          rule: str = "AGDC2-156 非 TTL 官方行为对齐") -> Dict[str, Any]:
    return {"cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
            "rule": rule, "title": title, "expect": expect}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    endpoint = case.get("endpoint", "messages")
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    )
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        None,
    )
    msh_headers = {
        key: value for key, value in headers.items()
        if str(key).lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": endpoint,
        "path": case.get("path", _PATHS[endpoint]),
        "req_body": payload, "auth_style": "bearer",
        "resp_body": {
            "status": out.get("status"), "stream": out.get("stream", False),
            "finish": out.get("finish"),
            "done": (out["done"] if "done" in out
                     else out.get("status") == 200),
            "usage": out.get("usage"),
            "message_start_usage": out.get("message_start_usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "json": out.get("json"), "response_json": out.get("response_json"),
            "event_types": out.get("event_types"),
            "tool_uses": out.get("tool_uses"),
            "headers": dict(headers), "msh_headers": msh_headers,
            "header_count": len(headers), "content_type": content_type,
            "request_id": request_id, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    # Messages 非流式继续走原路径；仅 Responses/流式进入扩展解析。
    if case.get("endpoint") != "messages" or payload.get("stream"):
        return _post_protocol(api_client, case, payload)
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": _PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            f"{api_client.api_prefix}/messages", json=payload, headers=headers,
            timeout=api_client.timeout, stream=False)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc), "tool_uses": [],
               "content_blocks": []}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
        "tool_uses": [], "content_blocks": [],
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        out["finish"] = data.get("stop_reason")
        out["content_blocks"] = data.get("content") or []
        for block in out["content_blocks"]:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                out["content"] += str(block.get("text") or "")
            elif block.get("type") == "thinking":
                out["reasoning"] += str(block.get("thinking") or "")
            elif block.get("type") == "tool_use":
                out["tool_uses"].append(block)
    _append_round(case, payload, out)
    return out


def _consume_responses_object(out: Dict[str, Any], response: Dict[str, Any],
                              include_content: bool,
                              completed: bool = False) -> None:
    """提取 Responses 对象；completed 可来自 SSE 帧或聚合 JSON。"""
    out["response_json"] = response
    usage = response.get("usage")
    if isinstance(usage, dict):
        out["usage"].update(usage)
    if response.get("status") is not None:
        out["finish"] = response.get("status")
    if completed or response.get("status") == "completed":
        out["done"] = True
    if not include_content:
        return
    for item in response.get("output") or []:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        out["content_blocks"].append(item)
        if item_type == "message":
            for block in item.get("content") or []:
                if (isinstance(block, dict)
                        and block.get("type") == "output_text"):
                    out["content"] += str(block.get("text") or "")
        elif item_type == "reasoning":
            for block in item.get("content") or []:
                if isinstance(block, dict):
                    out["reasoning"] += str(block.get("text") or "")
            summary = item.get("summary")
            if isinstance(summary, str):
                out["reasoning"] += summary
            elif isinstance(summary, list):
                for block in summary:
                    if isinstance(block, dict):
                        out["reasoning"] += str(block.get("text") or "")


def _consume_protocol_json(out: Dict[str, Any], endpoint: str,
                           data: Dict[str, Any],
                           include_content: bool = True) -> None:
    """解析非流式 JSON 或流式请求返回的单个聚合 JSON。"""
    out["json"] = data
    if endpoint == "responses":
        if (data.get("type") == "response.completed"
                and isinstance(data.get("response"), dict)):
            out["event_types"].append("response.completed")
            _consume_responses_object(
                out, data["response"], include_content, completed=True)
        else:
            _consume_responses_object(out, data, include_content)
        return

    out["usage"] = data.get("usage") or {}
    out["finish"] = data.get("stop_reason")
    out["done"] = out.get("status") == 200
    for block in data.get("content") or []:
        if not isinstance(block, dict):
            continue
        out["content_blocks"].append(block)
        if block.get("type") == "text":
            out["content"] += str(block.get("text") or "")
        elif block.get("type") == "thinking":
            out["reasoning"] += str(block.get("thinking") or "")
        elif block.get("type") == "tool_use":
            out["tool_uses"].append(block)


def _post_protocol(api_client: ModelAPIClient, case: Dict[str, Any],
                   payload: Dict[str, Any]) -> Dict[str, Any]:
    """Messages/Responses 扩展收发：非流式 JSON、SSE 与聚合 JSON。"""
    endpoint = case.get("endpoint", "messages")
    path = case.get("path", _PATHS[endpoint])
    stream = bool(payload.get("stream"))
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    log_input = payload.get("messages") or payload.get("input") or [payload]
    if isinstance(log_input, str):
        log_input = [{"role": "user", "content": log_input}]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_input,
        {"endpoint": path, "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            f"{api_client.api_prefix}/{endpoint}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=stream)
        status = resp.status_code
        response_headers = dict(resp.headers)
        if stream and status == 200:
            raw_lines = [
                raw.decode("utf-8") if isinstance(raw, bytes) else raw
                for raw in resp.iter_lines() if raw
            ]
            text = "\n".join(raw_lines)
        else:
            raw_lines = []
            text = resp.text or ""
    except requests.RequestException as exc:
        out = {
            "status": None, "headers": {}, "text": str(exc), "json": None,
            "response_json": None, "usage": {}, "message_start_usage": {},
            "content": "", "reasoning": "", "finish": None,
            "elapsed": time.time() - started, "error": str(exc),
            "tool_uses": [], "content_blocks": [], "event_types": [],
            "stream": stream, "done": False,
        }
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "response_json": None, "usage": {},
        "message_start_usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": 0, "error": None, "tool_uses": [],
        "content_blocks": [], "event_types": [], "stream": stream,
        "done": False,
    }
    if not stream:
        try:
            data = json.loads(text) if text else None
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            _consume_protocol_json(out, endpoint, data)
        out["elapsed"] = time.time() - started
        _append_round(case, payload, out)
        return out

    current_event = ""
    for line in raw_lines:
        if line.startswith("event:"):
            current_event = line[6:].strip()
            continue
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
        event_type = frame.get("type") or current_event
        if event_type:
            out["event_types"].append(event_type)
        frame_usage = frame.get("usage")
        if isinstance(frame_usage, dict):
            out["usage"].update(frame_usage)

        if endpoint == "responses":
            if event_type == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
            elif str(event_type).startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
            elif (event_type == "response.completed"
                  and isinstance(frame.get("response"), dict)):
                _consume_responses_object(
                    out, frame["response"], include_content=False,
                    completed=True)
            elif frame.get("status") == "completed":
                # 某些网关将最终 Response 对象直接作为 SSE data 返回。
                _consume_responses_object(
                    out, frame, include_content=False, completed=True)
            continue

        if event_type == "message_start":
            message = frame.get("message") or {}
            usage = message.get("usage")
            if isinstance(usage, dict):
                # 断言必须锁定 message_start.message.usage，不能误取后续帧。
                out["message_start_usage"] = copy.deepcopy(usage)
                out["usage"].update(usage)
        elif event_type == "content_block_start":
            block = frame.get("content_block") or {}
            out["content_blocks"].append(block)
            if block.get("type") == "tool_use":
                out["tool_uses"].append(block)
        elif event_type == "content_block_delta":
            delta = frame.get("delta") or {}
            if delta.get("type") == "text_delta":
                out["content"] += str(delta.get("text") or "")
            elif delta.get("type") == "thinking_delta":
                out["reasoning"] += str(delta.get("thinking") or "")
        elif event_type == "message_delta":
            out["finish"] = (frame.get("delta") or {}).get("stop_reason")
        elif event_type == "message_stop":
            out["done"] = True

    if endpoint == "responses" and out.get("response_json") is None:
        # 兼容 stream=true 但网关直接返回完整 JSON（可为格式化多行）。
        try:
            aggregate = json.loads(text) if text else None
        except (TypeError, ValueError):
            aggregate = None
        if isinstance(aggregate, dict):
            _consume_protocol_json(
                out, endpoint, aggregate,
                include_content=not bool(out.get("content")))
    out["elapsed"] = time.time() - started
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    endpoint = case.get("endpoint", "messages")
    _YMKJ156_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": endpoint, "path": case.get("path", _PATHS[endpoint]),
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL", "failures": failures,
        "rounds": rounds, "endpoint": endpoint,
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
         payload: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    return _post(api_client, case, payload)


def _tool() -> Dict[str, Any]:
    return {
        "name": "zqx_lookup_receipt",
        "description": "查询指定 key 的回执。最终仅原样回复工具结果中的 receipt，不添加其他文字。",
        "input_schema": {
            "type": "object", "properties": {
                "key": {"type": "string", "enum": ["LCM-42"]}},
            "required": ["key"], "additionalProperties": False,
        },
    }


def _payload(api_client: ModelAPIClient, prompt: str,
             choice: Any = _MISSING, thinking: Any = _MISSING) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": api_client.model_name, "max_tokens": 4096, "stream": False,
        "messages": [{"role": "user", "content": prompt}],
        "tools": [_tool()],
    }
    if choice is not _MISSING:
        payload["tool_choice"] = choice
    if thinking is not _MISSING:
        payload["thinking"] = thinking
    return payload


def _status_failure(case: Dict[str, Any], result: Dict[str, Any],
                    expected: int) -> List[str]:
    if result["status"] == expected:
        return []
    return [f"[{case['cid']}] HTTP {result['status']}（应 {expected}），"
            f"响应截400={result['text'][:400]!r}"]


def _check_single_tool_key(case: Dict[str, Any], result: Dict[str, Any],
                           failures: List[str]) -> None:
    calls = result.get("tool_uses") or []
    if len(calls) != 1:
        failures.append(f"[{case['cid']}] 工具调用总数应恰好为 1，实际={len(calls)}：{calls!r}")
        return
    if calls[0].get("name") != "zqx_lookup_receipt":
        failures.append(f"[{case['cid']}] 工具名错误：{calls[0].get('name')!r}")
        return
    arguments = calls[0].get("input")
    if not isinstance(arguments, dict) or arguments.get("key") != "LCM-42":
        failures.append(f"[{case['cid']}] 工具参数 key 应为 LCM-42，实际={arguments!r}")


def _long_system(tag: str) -> Dict[str, Any]:
    prefix = (f"这是用于验证提示词缓存的稳定公共前缀。本次测试标识：{tag}。"
              "请完整保留并理解以下编号内容：")
    unit = "缓存协议校验-0123456789；"
    text = prefix + unit * (12000 // len(unit) + 1)
    return {"type": "text", "text": text[:12000],
            "cache_control": {"type": "ephemeral"}}


def _run_cache_mode(api_client: ModelAPIClient, test_logger,
                    multi_turn: bool) -> None:
    cid = "CACHE-MULTI" if multi_turn else "CACHE-FIXED"
    mode = "多轮上下文" if multi_turn else "固定前缀"
    case = _case(cid, f"Messages {mode}缓存命中率应达到 90%",
                 "10 轮均 HTTP 200 且正文为当前数字；cache_read_input_tokens>0 计命中，命中率>=0.9")
    global _CURRENT_SCENE, _CURRENT_LOGGER
    tag = uuid.uuid4().hex
    system = _long_system(tag)
    history: List[Dict[str, Any]] = []
    hits = 0
    failures: List[str] = []
    for index in range(1, 11):
        if multi_turn:
            user = f"多轮上下文缓存测试第 {index} 轮，只回复数字 {index}。"
        else:
            user = f"固定前缀缓存测试第 {index} 轮，只回复数字 {index}。"
        if multi_turn:
            history.append({"role": "user", "content": user})
            assistant_indices = [index for index, message in enumerate(history)
                                 if message["role"] == "assistant"]
            # 报告仅最近一条 assistant 保留 cache_control；更早 assistant
            # 恢复为普通字符串，避免断点随轮次累积。
            for assistant_index in assistant_indices[:-1]:
                content = history[assistant_index]["content"]
                if isinstance(content, list):
                    history[assistant_index]["content"] = "".join(
                        str(block.get("text") or "") for block in content
                        if isinstance(block, dict) and block.get("type") == "text")
            messages = copy.deepcopy(history)
        else:
            messages = [{"role": "user", "content": user}]
        payload = {"model": api_client.model_name, "max_tokens": 2048,
                   "stream": False, "messages": messages, "system": [system]}
        _CURRENT_SCENE = f"{cid} 第 {index}/10 轮"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, payload)
        if result["status"] != 200:
            failures.append(f"[{cid} 第{index}轮] HTTP {result['status']}（应 200）")
        if result.get("content", "").strip() != str(index):
            failures.append(f"[{cid} 第{index}轮] 正文={result.get('content')!r}（应 {index!r}）")
        if result.get("finish") != "end_turn":
            failures.append(f"[{cid} 第{index}轮] stop_reason={result.get('finish')!r}（应 end_turn）")
        cached = (result.get("usage") or {}).get("cache_read_input_tokens")
        if isinstance(cached, int) and not isinstance(cached, bool) and cached > 0:
            hits += 1
        if multi_turn:
            history.append({"role": "assistant", "content": [{
                "type": "text", "text": result.get("content") or str(index),
                "cache_control": {"type": "ephemeral"}}]})
        if index < 10:
            time.sleep(0.2)
    hit_rate = hits / 10
    if hit_rate < 0.9:
        failures.append(f"[{cid}] 命中率={hit_rate:.1%}（{hits}/10，应>=90%）")
    test_logger.info("[%s] 缓存命中 %d/10，命中率 %.1f%%", cid, hits, hit_rate * 100)
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- TTL 请求与断言

_TTL_RULE = "AGDC2-156 Messages/Responses TTL 分档、流式计量与参数校验"


def _ttl_cache_text() -> str:
    """重建唯一 Cache TTL 长前缀，不将被截断的重建内容冒充原文。"""
    prefix = "".join(chr(65 + byte % 26) for byte in uuid.uuid4().bytes[:10])
    records = "\n".join(
        f"记录 {index:04d}：仓库资料编号、库存核对和运输检查均已完成。"
        for index in range(320))
    return (f"{prefix}Cache TTL 写入验证。以下是合成测试资料：\n"
            f"{records}\n请只回复 OK。")


def _messages_ttl_payload(api_client: ModelAPIClient, ttl: str,
                          stream: bool) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_tokens": 4096 if stream else 256,
        "stream": stream,
        "messages": [{"role": "user", "content": _ttl_cache_text()}],
        "cache_control": {"type": "ephemeral", "ttl": ttl},
    }


def _messages_validation_payload(api_client: ModelAPIClient, cache_type: str,
                                 ttl: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name, "max_tokens": 256,
        "stream": False,
        "messages": [{"role": "user", "content": _ttl_cache_text()}],
        "cache_control": {"type": cache_type, "ttl": ttl},
    }


def _responses_ttl_payload(api_client: ModelAPIClient, ttl: str,
                           stream: bool) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_output_tokens": 4096 if stream else 256,
        "stream": stream,
        "store": False,
        "instructions": "请简洁回答。",
        "input": [{"role": "user", "content": _ttl_cache_text()}],
        "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
    }


def _responses_validation_payload(api_client: ModelAPIClient, mode: str,
                                  ttl: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name, "max_output_tokens": 256,
        "stream": False, "store": False,
        "input": [{"role": "user", "content": _ttl_cache_text()}],
        "prompt_cache_options": {"mode": mode, "ttl": ttl},
    }


def _header_raw(headers: Dict[str, Any], name: str) -> Any:
    for key, value in (headers or {}).items():
        if str(key).lower() == name.lower():
            return value
    return _MISSING


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    raw = _header_raw(headers, name)
    if raw is _MISSING:
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def _assert_write_headers(case: Dict[str, Any], result: Dict[str, Any],
                          failures: List[str], ttls=("5m", "1h"),
                          exact: Optional[Dict[str, int]] = None) -> None:
    """响应头名大小写不敏感；缺失、畸形、0 和精确值分别处理。"""
    exact = exact or {}
    for ttl in ttls:
        name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
        raw = _header_raw(result.get("headers") or {}, name)
        if raw is _MISSING:
            failures.append(f"[{case['cid']}] 响应头 {name} 缺失（不得按 0 处理）")
            continue
        value = _header_int(result.get("headers") or {}, name)
        if value is None or value < 0:
            failures.append(f"[{case['cid']}] 响应头 {name} 应为非负整数，"
                            f"实际={raw!r}")
            continue
        if ttl in exact and value != exact[ttl]:
            failures.append(f"[{case['cid']}] 响应头 {name}={value}，"
                            f"应精确为 {exact[ttl]}")


def _assert_message_creation(case: Dict[str, Any], result: Dict[str, Any],
                             failures: List[str], ttl: str,
                             stream: bool) -> None:
    if stream:
        usage = result.get("message_start_usage")
        usage_path = "message_start.message.usage"
    else:
        usage = result.get("usage")
        usage_path = "usage"
    if not isinstance(usage, dict):
        failures.append(f"[{case['cid']}] {usage_path} 缺失或不是对象")
        return
    creation = usage.get("cache_creation")
    if not isinstance(creation, dict):
        failures.append(f"[{case['cid']}] {usage_path}.cache_creation 缺失或不是对象")
        return

    fields = (ttl,) if stream else ("5m", "1h")
    for field_ttl in fields:
        name = f"ephemeral_{field_ttl}_input_tokens"
        if name not in creation:
            failures.append(f"[{case['cid']}] {usage_path}.cache_creation.{name} "
                            "字段缺失（不得按 0 处理）")
            continue
        value = creation[name]
        if stream and field_ttl == "1h":
            # M-STREAM-02 只要求 1h 字段存在，不硬编码其实测值。
            continue
        expected = 5376 if field_ttl == ttl else 0
        if isinstance(value, bool) or not isinstance(value, int):
            failures.append(f"[{case['cid']}] {usage_path}.cache_creation.{name}"
                            f" 应为整数 {expected}，实际={value!r}")
        elif value != expected:
            failures.append(f"[{case['cid']}] {usage_path}.cache_creation.{name}"
                            f"={value}，应精确为 {expected}")


def _response_object(result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    response = result.get("response_json")
    if isinstance(response, dict):
        return response
    data = result.get("json")
    if isinstance(data, dict):
        nested = data.get("response")
        if isinstance(nested, dict):
            return nested
        return data
    return None


def _response_details(case: Dict[str, Any], result: Dict[str, Any],
                      failures: List[str]) -> Optional[Dict[str, Any]]:
    usage = result.get("usage")
    if not isinstance(usage, dict):
        failures.append(f"[{case['cid']}] Responses usage 缺失或不是对象")
        return None
    details = usage.get("input_tokens_details")
    if not isinstance(details, dict):
        failures.append(f"[{case['cid']}] usage.input_tokens_details 缺失或不是对象")
        return None
    return details


def _response_write_details(case: Dict[str, Any], result: Dict[str, Any],
                            failures: List[str]) -> Optional[Dict[str, Any]]:
    details = _response_details(case, result, failures)
    if details is None:
        return None
    write = details.get("cache_write_tokens", _MISSING)
    if write is _MISSING:
        failures.append(f"[{case['cid']}] usage.input_tokens_details."
                        "cache_write_tokens 字段缺失（不得按 0 处理）")
    elif isinstance(write, bool) or not isinstance(write, int) or write != 5376:
        failures.append(f"[{case['cid']}] usage.input_tokens_details."
                        f"cache_write_tokens 应为整数 5376，实际={write!r}")
    return details


def _assert_response_ttl_echo(case: Dict[str, Any], result: Dict[str, Any],
                              failures: List[str], ttl: str) -> None:
    response = _response_object(result)
    options = response.get("prompt_cache_options") if response else None
    if not isinstance(options, dict) or "ttl" not in options:
        failures.append(f"[{case['cid']}] response.prompt_cache_options.ttl 缺失")
        return
    if options["ttl"] != ttl:
        failures.append(f"[{case['cid']}] response.prompt_cache_options.ttl="
                        f"{options['ttl']!r}（应 {ttl!r}）")


def _assert_response_1h_details(case: Dict[str, Any], details: Dict[str, Any],
                                failures: List[str]) -> None:
    write_details = details.get("cache_write_tokens_details")
    if not isinstance(write_details, dict):
        failures.append(f"[{case['cid']}] usage.input_tokens_details."
                        "cache_write_tokens_details 缺失或不是对象")
        return
    value = write_details.get("ttl_1h_tokens")
    if isinstance(value, bool) or not isinstance(value, int) or value != 5376:
        failures.append(f"[{case['cid']}] usage.input_tokens_details."
                        f"cache_write_tokens_details.ttl_1h_tokens 应为整数 5376，实际={value!r}")
    if "ttl_5m_tokens" in write_details:
        value = write_details["ttl_5m_tokens"]
        if isinstance(value, bool) or not isinstance(value, int) or value != 0:
            failures.append(f"[{case['cid']}] 1h 请求的 cache_write_tokens_details."
                            f"ttl_5m_tokens 应缺失或为整数 0，实际={value!r}")


def _run_messages_ttl_case(api_client: ModelAPIClient, test_logger,
                           cid: str, ttl: str, stream: bool) -> None:
    shape = "流式" if stream else "非流式"
    case = _case(
        cid, f"Messages {shape} TTL {ttl} 缓存写入",
        (f"HTTP 200；{ttl} 档 cache_creation 按矩阵核验；Msh 写入头按矩阵核验"
         + ("；message_stop 且 message_start.message.usage 提供分档字段"
            if stream else "")),
        rule=_TTL_RULE)
    result = _run(api_client, test_logger, case,
                  _messages_ttl_payload(api_client, ttl, stream))
    failures = _status_failure(case, result, 200)
    if stream and "message_stop" not in (result.get("event_types") or []):
        failures.append(f"[{cid}] 流式响应缺少 message_stop")
    _assert_message_creation(case, result, failures, ttl, stream)
    if stream:
        _assert_write_headers(
            case, result, failures, ttls=(ttl,),
            exact={ttl: 5376} if ttl == "5m" else None)
    else:
        _assert_write_headers(case, result, failures)
    test_logger.info("[%s] HTTP %s，usage=%r，message_start_usage=%r",
                     cid, result.get("status"), result.get("usage"),
                     result.get("message_start_usage"))
    _finish(case, failures, test_logger)


def _run_messages_validation_case(api_client: ModelAPIClient, test_logger,
                                  cid: str, cache_type: str, ttl: str,
                                  expected_status: int,
                                  error_text: str = "") -> None:
    title = f"Messages validation cache_control.type={cache_type}, ttl={ttl}"
    expect = f"HTTP {expected_status}"
    if error_text:
        expect += f"，错误含 {error_text}"
    elif expected_status == 200:
        expect += "（合法参数仅要求请求成功）"
    case = _case(cid, title, expect, rule=_TTL_RULE)
    result = _run(api_client, test_logger, case,
                  _messages_validation_payload(api_client, cache_type, ttl))
    failures = _status_failure(case, result, expected_status)
    if error_text and error_text not in result.get("text", ""):
        failures.append(f"[{cid}] 错误文本未含 {error_text!r}，"
                        f"实际={result.get('text', '')[:400]!r}")
    _finish(case, failures, test_logger)


def _run_responses_ttl_case(api_client: ModelAPIClient, test_logger,
                            cid: str, ttl: str, stream: bool) -> None:
    shape = "流式" if stream else "非流式"
    case = _case(
        cid, f"Responses {shape} TTL {ttl} 缓存写入",
        (f"HTTP 200；正文 cache_write_tokens=5376；Msh 双档写入头按矩阵核验；"
         f"{ttl} 分档明细与回显按矩阵核验"
         + ("；response.completed/status=completed" if stream else "")),
        endpoint="responses", rule=_TTL_RULE)
    result = _run(api_client, test_logger, case,
                  _responses_ttl_payload(api_client, ttl, stream))
    failures = _status_failure(case, result, 200)
    if stream:
        has_completed = (
            "response.completed" in (result.get("event_types") or [])
            or (isinstance(result.get("response_json"), dict)
                and result.get("finish") == "completed"))
        if not has_completed:
            failures.append(f"[{cid}] 缺少 response.completed 或聚合 completed JSON")
        if result.get("finish") != "completed":
            failures.append(f"[{cid}] response.status={result.get('finish')!r}"
                            "（应 'completed'）")

    details = _response_write_details(case, result, failures)
    _assert_write_headers(case, result, failures, exact={ttl: 5376})
    _assert_response_ttl_echo(case, result, failures, ttl)

    if details is not None and ttl == "1h":
        _assert_response_1h_details(case, details, failures)
    elif details is not None and not stream:
        write_details = details.get("cache_write_tokens_details")
        if not isinstance(write_details, dict) or "ttl_5m_tokens" not in write_details:
            failures.append(f"[{cid}] usage.input_tokens_details.cache_write_tokens_details."
                            "ttl_5m_tokens 字段缺失（不得按 0 处理）")
        else:
            value = write_details["ttl_5m_tokens"]
            write = details.get("cache_write_tokens")
            if (isinstance(value, bool) or not isinstance(value, int)
                    or not isinstance(write, int) or isinstance(write, bool)
                    or value != write):
                failures.append(f"[{cid}] usage.input_tokens_details.cache_write_tokens_details."
                                f"ttl_5m_tokens={value!r}，应等于 cache_write_tokens={write!r}")
    test_logger.info("[%s] HTTP %s，status=%r，usage=%r，headers=%r",
                     cid, result.get("status"), result.get("finish"),
                     result.get("usage"), result.get("headers"))
    _finish(case, failures, test_logger)


def _run_responses_validation_case(api_client: ModelAPIClient, test_logger,
                                   cid: str, mode: str, ttl: str,
                                   expected_status: int,
                                   error_text: str = "") -> None:
    title = f"Responses validation prompt_cache_options.mode={mode}, ttl={ttl}"
    expect = f"HTTP {expected_status}"
    if error_text:
        expect += f"，错误文本含 {error_text}"
    else:
        expect += "（合法参数仅要求请求成功）"
    case = _case(cid, title, expect, endpoint="responses", rule=_TTL_RULE)
    result = _run(api_client, test_logger, case,
                  _responses_validation_payload(api_client, mode, ttl))
    failures = _status_failure(case, result, expected_status)
    if error_text and error_text not in result.get("text", ""):
        failures.append(f"[{cid}] Responses 错误文本未含 {error_text!r}，"
                        f"实际={result.get('text', '')[:400]!r}")
    _finish(case, failures, test_logger)


@pytest.mark.ymkj_agdc2_156
class TestYmkjAGDC2_156:
    """AGDC2-156：10 个 Messages 工具/缓存用例 + 16 个双协议 TTL 用例。"""

    def test_01_tool_any_and_result_roundtrip(self, api_client, test_logger):
        case = _case("TOOLS-01", "any 强制工具调用及 receipt 回传",
                     "首轮恰好一次 key=LCM-42 的 tool_use；回传后仅回复受控 receipt 值")
        first = _run(api_client, test_logger, case, _payload(
            api_client,
            "必须调用 zqx_lookup_receipt，key 为 LCM-42。收到工具结果后只回复 receipt 的值。",
            {"type": "any"}))
        failures = _status_failure(case, first, 200)
        _check_single_tool_key(case, first, failures)
        calls = first.get("tool_uses") or []
        if calls and calls[0].get("id"):
            tool_use = calls[0]
            # 回传阶段省略 tool_choice，让模型生成最终回答，不再强制 any。
            second_payload = _payload(
                api_client,
                "必须调用 zqx_lookup_receipt，key 为 LCM-42。收到工具结果后只回复 receipt 的值。")
            assistant_blocks = copy.deepcopy(first.get("content_blocks") or [])
            if not assistant_blocks:
                assistant_blocks = [{
                    "type": "tool_use", "id": tool_use["id"],
                    "name": "zqx_lookup_receipt", "input": {"key": "LCM-42"}}]
            second_payload["messages"] = [
                {"role": "user", "content":
                 "必须调用 zqx_lookup_receipt，key 为 LCM-42。收到工具结果后只回复 receipt 的值。"},
                {"role": "assistant", "content": assistant_blocks},
                {"role": "user", "content": [{
                    "type": "tool_result", "tool_use_id": tool_use["id"],
                    "content": [{"type": "text", "text": '{"receipt":"R-42"}'}]}]},
            ]
            second = _run(api_client, test_logger, case, second_payload)
            failures.extend(_status_failure(case, second, 200))
            if second.get("content", "").strip() != "R-42":
                failures.append(f"[{case['cid']}] 回传后正文={second.get('content')!r}（应 'R-42'）")
            if second.get("tool_uses"):
                failures.append(f"[{case['cid']}] 回传后不应再次调用工具：{second['tool_uses']!r}")
        else:
            failures.append(f"[{case['cid']}] 首轮缺 tool_use.id，无法执行工具结果回传")
        _finish(case, failures, test_logger)

    def test_02_tool_choice_none(self, api_client, test_logger):
        case = _case("TOOLS-02", "tool_choice=none 禁止工具调用",
                     "HTTP 200、无 tool_use、正文 OK、stop_reason=end_turn")
        result = _run(api_client, test_logger, case, _payload(
            api_client, "只回复 OK，不要调用任何工具。", {"type": "none"}))
        failures = _status_failure(case, result, 200)
        if result.get("tool_uses"):
            failures.append(f"[{case['cid']}] none 仍返回工具调用：{result['tool_uses']!r}")
        if result.get("content", "").strip() != "OK":
            failures.append(f"[{case['cid']}] 正文={result.get('content')!r}（应 'OK'）")
        if result.get("finish") != "end_turn":
            failures.append(f"[{case['cid']}] stop_reason={result.get('finish')!r}（应 end_turn）")
        _finish(case, failures, test_logger)

    def test_03_invalid_tool_choice_400(self, api_client, test_logger):
        case = _case("TOOLS-03", "非法 tool_choice 应 400",
                     "tool_choice.type=zqx_bogus_choice 应 HTTP 400；不绑定重复工具名等无关文案")
        result = _run(api_client, test_logger, case, _payload(
            api_client, "只回复 OK。", {"type": "zqx_bogus_choice"}))
        _finish(case, _status_failure(case, result, 400), test_logger)

    def test_04_specified_tool_thinking_enabled_400(self, api_client, test_logger):
        case = _case("TOOLS-04", "指定函数且 thinking enabled 应 400",
                     "HTTP 400，错误含 tool_choice 'specified' is incompatible with thinking enabled")
        result = _run(api_client, test_logger, case, _payload(
            api_client, "请查询 key=LCM-42 的回执，按工具选择参数响应。",
            {"type": "tool", "name": "zqx_lookup_receipt"},
            {"type": "enabled"}))
        failures = _status_failure(case, result, 400)
        expected = "tool_choice 'specified' is incompatible with thinking enabled"
        if expected not in result["text"]:
            failures.append(f"[{case['cid']}] 错误未含官方指定函数/思考不兼容文案 {expected!r}，"
                            f"实际={result['text'][:400]!r}")
        _finish(case, failures, test_logger)

    def test_05_specified_tool_thinking_disabled(self, api_client, test_logger):
        case = _case("TOOLS-05", "指定函数且 thinking disabled 应调用工具",
                     "HTTP 200，恰好一次 key=LCM-42 的 zqx_lookup_receipt tool_use")
        result = _run(api_client, test_logger, case, _payload(
            api_client, "请查询 key=LCM-42 的回执，按工具选择参数响应。",
            {"type": "tool", "name": "zqx_lookup_receipt"},
            {"type": "disabled"}))
        failures = _status_failure(case, result, 200)
        _check_single_tool_key(case, result, failures)
        _finish(case, failures, test_logger)

    def test_06_tool_choice_auto(self, api_client, test_logger):
        case = _case("TOOLS-06", "tool_choice=auto 自动选择",
                     "HTTP 200；有效工具调用或最终正文至少其一")
        result = _run(api_client, test_logger, case, _payload(
            api_client,
            "请按需要自行决定是否调用工具；可以直接回复 OK，也可以查询 key=LCM-42。",
            {"type": "auto"}))
        failures = _status_failure(case, result, 200)
        if result.get("tool_uses"):
            _check_single_tool_key(case, result, failures)
        elif not result.get("content", "").strip():
            failures.append(f"[{case['cid']}] auto 既没有工具调用也没有最终正文")
        _finish(case, failures, test_logger)

    def test_07_tool_choice_omitted(self, api_client, test_logger):
        case = _case("TOOLS-07", "省略 tool_choice 缺省选择",
                     "HTTP 200；有效工具调用或最终正文至少其一")
        result = _run(api_client, test_logger, case, _payload(
            api_client,
            "请按需要自行决定是否调用工具；可以直接回复 OK，也可以查询 key=LCM-42。"))
        failures = _status_failure(case, result, 200)
        if result.get("tool_uses"):
            _check_single_tool_key(case, result, failures)
        elif not result.get("content", "").strip():
            failures.append(f"[{case['cid']}] 缺省选择既没有工具调用也没有最终正文")
        _finish(case, failures, test_logger)

    def test_08_duplicate_tool_name_400(self, api_client, test_logger):
        case = _case("TOOLS-08", "两个同名工具应返回重复定义 400",
                     "HTTP 400，错误含 function name zqx_lookup_receipt is duplicated")
        payload = _payload(api_client, "只回复 OK。")
        payload["tools"] = [_tool(), _tool()]
        result = _run(api_client, test_logger, case, payload)
        failures = _status_failure(case, result, 400)
        expected = "function name zqx_lookup_receipt is duplicated"
        if expected not in result["text"]:
            failures.append(f"[{case['cid']}] 错误未含 {expected!r}，实际={result['text'][:400]!r}")
        _finish(case, failures, test_logger)

    def test_09_fixed_prefix_cache_hit_rate(self, api_client, test_logger):
        _run_cache_mode(api_client, test_logger, False)

    def test_10_multi_turn_cache_hit_rate(self, api_client, test_logger):
        _run_cache_mode(api_client, test_logger, True)

    # ------------------------------------------------------ Messages TTL（8 例）

    def test_11_m_ttl_01_messages_non_stream_5m(self, api_client, test_logger):
        _run_messages_ttl_case(api_client, test_logger, "M-TTL-01", "5m", False)

    def test_12_m_ttl_02_messages_non_stream_1h(self, api_client, test_logger):
        _run_messages_ttl_case(api_client, test_logger, "M-TTL-02", "1h", False)

    def test_13_m_val_01_messages_ephemeral_5m(self, api_client, test_logger):
        _run_messages_validation_case(
            api_client, test_logger, "M-VAL-01", "ephemeral", "5m", 200)

    def test_14_m_val_02_messages_readonly_5m_400(self, api_client, test_logger):
        _run_messages_validation_case(
            api_client, test_logger, "M-VAL-02", "readonly", "5m", 400,
            "cache_control.type: must be ephemeral")

    def test_15_m_val_03_messages_ephemeral_1h(self, api_client, test_logger):
        _run_messages_validation_case(
            api_client, test_logger, "M-VAL-03", "ephemeral", "1h", 200)

    def test_16_m_val_04_messages_invalid_30m_400(self, api_client, test_logger):
        _run_messages_validation_case(
            api_client, test_logger, "M-VAL-04", "ephemeral", "30M", 400,
            "cache_control.ttl: must be 5m or 1h")

    def test_17_m_stream_01_messages_stream_5m(self, api_client, test_logger):
        _run_messages_ttl_case(api_client, test_logger, "M-STREAM-01", "5m", True)

    def test_18_m_stream_02_messages_stream_1h(self, api_client, test_logger):
        _run_messages_ttl_case(api_client, test_logger, "M-STREAM-02", "1h", True)

    # ------------------------------------------------------ Responses TTL（8 例）

    def test_19_r_ttl_01_responses_non_stream_5m(self, api_client, test_logger):
        _run_responses_ttl_case(api_client, test_logger, "R-TTL-01", "5m", False)

    def test_20_r_ttl_02_responses_non_stream_1h(self, api_client, test_logger):
        _run_responses_ttl_case(api_client, test_logger, "R-TTL-02", "1h", False)

    def test_21_r_val_01_responses_implicit_5m(self, api_client, test_logger):
        _run_responses_validation_case(
            api_client, test_logger, "R-VAL-01", "implicit", "5m", 200)

    def test_22_r_val_02_responses_ephemeral_5m_400(self, api_client, test_logger):
        _run_responses_validation_case(
            api_client, test_logger, "R-VAL-02", "ephemeral", "5m", 400, "mode")

    def test_23_r_val_03_responses_implicit_1h(self, api_client, test_logger):
        _run_responses_validation_case(
            api_client, test_logger, "R-VAL-03", "implicit", "1h", 200)

    def test_24_r_val_04_responses_invalid_30m_400(self, api_client, test_logger):
        _run_responses_validation_case(
            api_client, test_logger, "R-VAL-04", "implicit", "30M", 400, "ttl")

    def test_25_r_stream_01_responses_stream_5m(self, api_client, test_logger):
        _run_responses_ttl_case(api_client, test_logger, "R-STREAM-01", "5m", True)

    def test_26_r_stream_02_responses_stream_1h(self, api_client, test_logger):
        _run_responses_ttl_case(api_client, test_logger, "R-STREAM-02", "1h", True)
