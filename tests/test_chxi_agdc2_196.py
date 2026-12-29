"""辰希科技 AGDC2-196 平台差异官方行为复验套件（6 用例）。

来源：ones工单/辰希科技/AGDC2-196/Kimi-K3.1-平台差异-POC功能复核报告-
20261217.html。仅使用报告中的 OpenAI Chat Completions、Responses 与 Anthropic
Messages 协议，不加入 Responses 流式事件等附加场景；Chat id 前缀仅作软提示，
不作为独立用例或硬断言，不添加 P0/P1 优先级 marker。

断言只采用报告与产品经理明确口径：
1. Messages 两个 get_weather 必须 HTTP 400 且提示 duplicate/duplicated；
2. Responses 回显请求 prompt_cache_key；
3. Responses 非流式补齐官方 10 字段及默认值，移除 prompt_cache_options/user；
4. Chat 非流式不得返回 prompt_cache_options 或 choices[].logprobs；
5. Messages thinking 不含空 signature，usage 对齐官方 12 字段及默认值；
6. 约 4.9k tokens 前缀冷发后等待 380 秒，重发不得命中且必须重新写入>0。
缓存数值仅记录，不将 4608/4864/6400 等绝对值作为硬断言。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON、HTTP、耗时、预期
与失败原因，由 base/chxi_agdc2_196_html_report.py 生成专属 HTML+Markdown。
默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块保持
原始请求参数，不参与全局采样覆盖。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CHXI196_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {
    "chat": "/v1/chat/completions",
    "responses": "/v1/responses",
    "messages": "/v1/messages",
}
_RESPONSE_DEFAULTS = {
    "background": False,
    "conversation": None,
    "max_tool_calls": None,
    "presence_penalty": 0,
    "frequency_penalty": 0,
    "top_logprobs": 0,
    "safety_identifier": None,
    "service_tier": "default",
    "temperature": 1,
    "top_p": 0.95,
    "metadata": None,
}
_MESSAGE_USAGE_FIELDS = {
    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
    "output_tokens", "cache_creation", "output_tokens_details", "service_tier",
    "inference_geo", "prompt_tokens", "cached_tokens", "completion_tokens",
    "total_tokens",
}


def _case(cid: str, endpoint: str, title: str, expect: str) -> Dict[str, Any]:
    return {
        "cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
        "rule": "AGDC2-196 官方行为对齐", "title": title, "expect": expect,
        "observations": [],
    }


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    )
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        None,
    )
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"], "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") == 200,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers), "content_type": content_type,
            "request_id": request_id, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers.update({"anthropic-version": "2023-06-01", "Authorization": None})
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    else:
        headers["x-api-key"] = None
        if api_client.api_key:
            headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    log_messages = payload.get("messages") or payload.get("input") or [payload]
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": case["path"], "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=False)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        if case["endpoint"] == "chat":
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
        elif case["endpoint"] == "responses":
            out["finish"] = data.get("status")
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "reasoning":
                    out["reasoning"] += str(item.get("summary") or "")
                for block in item.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "output_text":
                        out["content"] += str(block.get("text") or "")
        else:
            out["finish"] = data.get("stop_reason")
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    return _post(api_client, case, payload)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CHXI196_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "observations": case.get("observations") or [],
        "rounds": rounds, "endpoint": case["endpoint"],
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


def _cache_values(result: Dict[str, Any]) -> Tuple[Any, Any]:
    usage = result.get("usage") or result.get("json", {}).get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    write = details.get("cache_write_tokens")
    hit = usage.get("cached_tokens", details.get("cached_tokens", 0))
    return write, hit


def _cache_prefix(marker: str) -> str:
    return "".join(
        f"缓存四态复测固定文本，用于验证提示缓存的写入与命中。 序号{index} 前缀标记 {marker}；"
        for index in range(160)
    )


@pytest.mark.chxi_agdc2_196
class TestChxiAGDC2_196:
    """AGDC2-196：六个官方行为复验场景，不含附加协议或数值硬编码。"""

    def test_01_messages_duplicate_tool_names(self, api_client, test_logger):
        case = _case("C01", "messages", "Messages 同名工具唯一性校验",
                     "HTTP 400；invalid_request_error；提示 get_weather duplicate/duplicated")
        payload = {
            "max_tokens": 64,
            "messages": [{"role": "user", "content": "请只回复 OK"}],
            "tools": [
                {"name": "get_weather", "description": "查询天气",
                 "input_schema": {"type": "object", "properties": {"city": {"type": "string"}},
                                  "required": ["city"]}},
                {"name": "get_weather", "description": "查询天气2",
                 "input_schema": {"type": "object", "properties": {"city": {"type": "string"}},
                                  "required": ["city"]}},
            ],
        }
        result = _run(api_client, test_logger, case, payload)
        failures = []
        data = result.get("json") or {}
        if result["status"] != 400:
            failures.append(f"[C01] HTTP {result['status']}（应 400，官方拒绝同名工具）")
        error = data.get("error") or {}
        if error.get("type") != "invalid_request_error":
            failures.append(f"[C01] error.type={error.get('type')!r}（应 invalid_request_error）")
        message = str(error.get("message") or "")
        if "get_weather" not in message or "duplicate" not in message.lower():
            failures.append(f"[C01] 错误信息未包含 get_weather duplicate/duplicated：{message!r}")
        _finish(case, failures, test_logger)

    def test_02_responses_prompt_cache_key_echo(self, api_client, test_logger):
        key = f"chxi196-{uuid.uuid4().hex[:14]}"
        case = _case("C02", "responses", "Responses 原样回显 prompt_cache_key",
                     "HTTP 200；prompt_cache_key 与请求值严格一致")
        payload = {
            "max_output_tokens": 128, "store": False,
            "input": [{"role": "user", "content": "请只回复 OK"}],
            "prompt_cache_key": key,
        }
        result = _run(api_client, test_logger, case, payload)
        failures = []
        data = result.get("json") or {}
        if result["status"] != 200:
            failures.append(f"[C02] HTTP {result['status']}（应 200）")
        if data.get("prompt_cache_key") != key:
            failures.append(f"[C02] prompt_cache_key={data.get('prompt_cache_key')!r}，应={key!r}")
        _finish(case, failures, test_logger)

    def test_03_responses_response_fields_and_defaults(self, api_client, test_logger):
        key = f"chxi196-{uuid.uuid4().hex[:14]}"
        case = _case("C03", "responses", "Responses 非流式字段集及默认值对齐",
                     "HTTP 200；官方 10 字段及默认值一致；prompt_cache_options/user 不出现")
        payload = {
            "max_output_tokens": 128, "store": False,
            "input": [{"role": "user", "content": "请只回复 OK"}],
            "prompt_cache_key": key,
        }
        result = _run(api_client, test_logger, case, payload)
        failures = []
        data = result.get("json") or {}
        if result["status"] != 200:
            failures.append(f"[C03] HTTP {result['status']}（应 200）")
        if "completed_at" not in data:
            failures.append("[C03] 缺少 completed_at")
        if data.get("prompt_cache_key") != key:
            failures.append(f"[C03] prompt_cache_key={data.get('prompt_cache_key')!r}，应={key!r}")
        for field, expected in _RESPONSE_DEFAULTS.items():
            if field not in data:
                failures.append(f"[C03] 缺少官方字段 {field}")
            elif data[field] != expected:
                failures.append(f"[C03] {field}={data[field]!r}（官方默认应为 {expected!r}）")
        for field in ("prompt_cache_options", "user"):
            if field in data:
                failures.append(f"[C03] 多余字段 {field} 不应出现")
        _finish(case, failures, test_logger)

    def test_04_chat_response_structure(self, api_client, test_logger):
        case = _case("C04", "chat", "Chat 非流式响应字段对齐官方",
                     "HTTP 200；不出现 prompt_cache_options 或 choices[].logprobs；id 前缀仅软提示")
        payload = {
            "max_tokens": 2048, "stream": False,
            "messages": [{"role": "user", "content": "请只回复 OK"}],
        }
        result = _run(api_client, test_logger, case, payload)
        failures = []
        data = result.get("json") or {}
        if result["status"] != 200:
            failures.append(f"[C04] HTTP {result['status']}（应 200）")
        if "prompt_cache_options" in data:
            failures.append("[C04] 顶层不应出现 prompt_cache_options")
        for index, choice in enumerate(data.get("choices") or []):
            if isinstance(choice, dict) and "logprobs" in choice:
                failures.append(f"[C04] choices[{index}] 不应出现 logprobs（包括 null）")
        chat_id = data.get("id")
        if not isinstance(chat_id, str) or not chat_id.startswith("chatcmpl-"):
            observation = f"[C04 软提示] id 未使用 chatcmpl- 前缀，实际={chat_id!r}"
            case["observations"].append(observation)
            test_logger.info(observation)
        _finish(case, failures, test_logger)

    def test_05_messages_thinking_and_usage(self, api_client, test_logger):
        case = _case("C05", "messages", "Messages thinking 与 usage 字段对齐官方",
                     "HTTP 200；thinking 不含 signature；usage 为官方 12 字段及默认值")
        payload = {
            "max_tokens": 64,
            "messages": [{"role": "user", "content": "请只回复 OK"}],
        }
        result = _run(api_client, test_logger, case, payload)
        failures = []
        data = result.get("json") or {}
        if result["status"] != 200:
            failures.append(f"[C05] HTTP {result['status']}（应 200）")
        for block in data.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "thinking" and "signature" in block:
                failures.append("[C05] thinking 块不应出现 signature（包括空字符串）")
        usage = data.get("usage") or {}
        missing = sorted(_MESSAGE_USAGE_FIELDS - set(usage))
        if missing:
            failures.append(f"[C05] usage 缺少官方字段: {missing}")
        if usage.get("service_tier") != "standard":
            failures.append(f"[C05] usage.service_tier={usage.get('service_tier')!r}（应 standard）")
        if usage.get("inference_geo") != "not_available":
            failures.append(f"[C05] usage.inference_geo={usage.get('inference_geo')!r}（应 not_available）")
        if usage.get("prompt_tokens") != usage.get("input_tokens"):
            failures.append("[C05] prompt_tokens 应等于 input_tokens")
        if usage.get("completion_tokens") != usage.get("output_tokens"):
            failures.append("[C05] completion_tokens 应等于 output_tokens")
        if usage.get("total_tokens") != usage.get("input_tokens", 0) + usage.get("output_tokens", 0):
            failures.append("[C05] total_tokens 应等于 input_tokens + output_tokens")
        if usage.get("cached_tokens") != 0:
            failures.append(f"[C05] cached_tokens={usage.get('cached_tokens')!r}（应 0）")
        creation = usage.get("cache_creation") or {}
        for field in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
            value = creation.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                failures.append(f"[C05] cache_creation.{field} 应为非负整数，实际={value!r}")
        _finish(case, failures, test_logger)

    @pytest.mark.slow_ttl
    def test_06_cache_expiry_rebuild(self, api_client, test_logger):
        case = _case("C06", "chat", "缓存 5 分钟过期后重建与写入计量",
                     "首次写入>0；380 秒后重发命中=0且重新写入>0；不固定缓存绝对数值")
        marker = uuid.uuid4().hex[:14]
        payload = {
            "max_tokens": 16, "stream": False,
            "messages": [
                {"role": "system", "content": _cache_prefix(marker)},
                {"role": "user", "content": "只回复 OK"},
            ],
        }
        first = _run(api_client, test_logger, case, payload)
        failures = []
        if first["status"] != 200:
            failures.append(f"[C06 冷发] HTTP {first['status']}（应 200）")
        first_write, first_hit = _cache_values(first)
        test_logger.info("[C06] 冷发 cache_write_tokens=%r, cached_tokens=%r", first_write, first_hit)
        if not isinstance(first_write, int) or isinstance(first_write, bool) or first_write <= 0:
            failures.append(f"[C06 冷发] 首次缓存写入应>0，实际={first_write!r}")
        if first_hit != 0:
            failures.append(f"[C06 冷发] 首次命中应为 0，实际={first_hit!r}")
        if failures:
            _finish(case, failures, test_logger)
            return
        time.sleep(380)
        second = _run(api_client, test_logger, case, copy.deepcopy(payload))
        if second["status"] != 200:
            failures.append(f"[C06 重发] HTTP {second['status']}（应 200）")
        second_write, second_hit = _cache_values(second)
        test_logger.info("[C06] 380s 后重发 cache_write_tokens=%r, cached_tokens=%r",
                         second_write, second_hit)
        if not isinstance(second_write, int) or isinstance(second_write, bool) or second_write <= 0:
            failures.append(f"[C06 重发] 过期后应重新写入>0，实际={second_write!r}")
        if second_hit != 0:
            failures.append(f"[C06 重发] 过期后仍命中原缓存，cached_tokens={second_hit!r}（应 0）")
        _finish(case, failures, test_logger)
