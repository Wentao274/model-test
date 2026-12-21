"""香港云杰 AGDC2-140 断言失败场景回放套件（10 用例）。

来源：ones工单/香港云杰/AGDC2-140/
compat-20261204_064214-e3a24369-kimi-k3_1-pro-self-hosted-full.pdf。
原报告共 30 用例（20 通过、10 断言失败），本套件覆盖全部 10 个失败点：

- 非 TTL 3 例：R18975-02（Messages tool_choice=none 禁调用）、
  R18968-18（Chat assistant 前缀严格续写）、R18968-05（Chat 动态
  Calculator 注入应 200）。PDF 未含原请求正文，仅构造直接触发失败
  断言的最小请求，不猜测原始步骤映射。
- TTL 7 例：R18975-04/R18968-15（Messages/Chat 1h 写入与暖读）、
  R18975-05/R18968-16（Messages/Chat 非法 TTL/mode 均 400）、
  R18975-06/R18968-17/R18975-12（三协议流式 5m 写入响应头存在且非负）。
  统一使用运行时唯一长前缀直接验证失败断言，不冒充原始请求文本。

录制与报告：每用例全轮次记录 scene/endpoint/请求体/响应摘要/HTTP/
耗时；conftest 会话末导出 xgyj_records.json，并由
base/xgyj_html_report.py 生成 CYTS 同风格 HTML+MD 至
--summary-report-dir。Jenkins 仅 marker 执行，不进 SPECIFIC_TEST；
HTML/MD 经现有通配符拉取并作为邮件附件发送。
"""

import copy
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_XGYJ_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""

_MESSAGES_TOOL = {
    "name": "Calculator",
    "description": "计算四则运算表达式并返回结果",
    "input_schema": {
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
}

_CHAT_CALCULATOR_TOOL = {
    "type": "function",
    "function": {
        "name": "Calculator",
        "description": "计算器，只支持单个算术表达式的求值",
        "parameters": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "算术表达式，使用 javascript 语法",
                },
            },
            "required": ["expr"],
        },
    },
}


# ---------------------------------------------------------------- 引擎


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "tool_uses": out.get("tool_uses"),
            "tool_calls": out.get("tool_calls"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], timeout: Optional[int] = None) -> Dict[str, Any]:
    """发送一个非流式 Chat/Messages 请求并聚合报告所需字段。"""
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"

    started = time.time()
    out: Dict[str, Any] = {
        "status": None,
        "text": "",
        "usage": {},
        "content": "",
        "reasoning": "",
        "block_types": [],
        "tool_uses": [],
        "tool_calls": [],
        "finish": None,
        "elapsed": 0,
    }
    try:
        resp = api_client.session.post(
            _url(endpoint, api_client), json=payload, headers=headers,
            timeout=timeout or api_client.timeout)
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["elapsed"] = time.time() - started
        _append_round(endpoint, payload, out)
        return out

    out["status"] = resp.status_code
    out["headers"] = dict(resp.headers)
    out["text"] = resp.text
    out["elapsed"] = time.time() - started
    try:
        data = resp.json()
    except ValueError:
        _append_round(endpoint, payload, out)
        return out
    if not isinstance(data, dict):
        _append_round(endpoint, payload, out)
        return out

    out["data"] = data
    out["usage"] = data.get("usage") or {}
    if endpoint == "anthropic":
        for block in data.get("content") or []:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            out["block_types"].append(block_type)
            if block_type == "text":
                out["content"] += str(block.get("text") or "")
            elif block_type == "thinking":
                out["reasoning"] += str(block.get("thinking") or "")
            elif block_type == "tool_use":
                out["tool_uses"].append({
                    "id": block.get("id"),
                    "name": block.get("name"),
                    "input": block.get("input"),
                })
        out["finish"] = data.get("stop_reason")
    else:
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["tool_calls"] = message.get("tool_calls") or []
            out["finish"] = choices[0].get("finish_reason")
    _append_round(endpoint, payload, out)
    return out


def _log_payload(test_logger, scene: str, payload: Dict[str, Any],
                 endpoint: str) -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    TestLogger.log_request(
        test_logger, payload.get("messages") or [payload],
        {"endpoint": "/anthropic/v1/messages" if endpoint == "anthropic"
         else "/v1/chat/completions", "stream": False, "scene": scene},
    )


# ---------------------------------------------------------------- 缓存场景辅助


def _cache_payload(api_client: ModelAPIClient, endpoint: str,
                   stream: bool, ttl: str) -> Dict[str, Any]:
    """PDF 不含原请求正文：以运行时唯一长前缀直接验证失败断言。"""
    tag = uuid.uuid4().hex
    corpus = "\n".join(f"cache record {index}: stable prefix verification."
                       for index in range(160))
    prefix = f"{tag}\n{corpus}"
    if endpoint == "chat":
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "system", "content": prefix},
                         {"role": "user", "content": "Reply with exactly: OK"}],
            "max_tokens": 64,
            "prompt_cache_key": tag,
            "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
        }
        if stream:
            payload.update(stream=True, stream_options={"include_usage": True})
        return payload
    if endpoint == "responses":
        payload = {
            "model": api_client.model_name,
            "input": [{"role": "system", "content": prefix},
                      {"role": "user", "content": "Reply with exactly: OK"}],
            "max_output_tokens": 64,
            "prompt_cache_key": tag,
            "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
        }
        if stream:
            payload["stream"] = True
        return payload
    payload = {
        "model": api_client.model_name,
        "system": [{"type": "text", "text": prefix}],
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        "max_tokens": 64,
        "cache_control": {"type": "ephemeral", "ttl": ttl},
    }
    if stream:
        payload["stream"] = True
    return payload


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for key, value in (headers or {}).items():
        if key.lower() == name.lower():
            try:
                return int(str(value).strip())
            except (TypeError, ValueError):
                return None
    return None


def _cache_read(endpoint: str, out: Dict[str, Any]) -> Optional[int]:
    usage = out.get("usage") or {}
    if endpoint == "anthropic":
        value = usage.get("cache_read_input_tokens")
    else:
        value = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _run_ttl_write_read(api_client: ModelAPIClient, test_logger,
                        title: str, ref: str, endpoint: str) -> None:
    expect = "HTTP 200；1h 写入档位>0；同前缀暖读 cached/read>0"
    failures: List[str] = []
    payload = _cache_payload(api_client, endpoint, False, "1h")
    _log_payload(test_logger, f"{title} 冷写", payload, endpoint)
    cold = _send(api_client, endpoint, payload)
    if cold["status"] != 200:
        failures.append(f"[{ref}] 冷写 HTTP {cold['status']}（应 200）")
    else:
        write_1h = _header_int(cold.get("headers") or {},
                               "Msh-Usage-Cache-Write-Tokens-1h")
        if write_1h is None or write_1h <= 0:
            failures.append(f"[{ref}] TTL=1h 写入档位应>0，实际={write_1h!r}")
    _log_payload(test_logger, f"{title} 暖读", payload, endpoint)
    warm = _send(api_client, endpoint, payload)
    if warm["status"] != 200:
        failures.append(f"[{ref}] 暖读 HTTP {warm['status']}（应 200）")
    else:
        cached = _cache_read(endpoint, warm)
        if cached is None or cached <= 0:
            failures.append(f"[{ref}] 暖读 cached/read 应>0，实际={cached!r}")
    _finish(title, failures, test_logger, ref, expect)


def _run_ttl_stream_header(api_client: ModelAPIClient, test_logger,
                           title: str, ref: str, endpoint: str) -> None:
    expect = "HTTP 200；msh-usage-cache-write-tokens-5m 存在且为非负整数"
    failures: List[str] = []
    payload = _cache_payload(api_client, endpoint, True, "5m")
    _log_payload(test_logger, f"{title} 流式写入", payload, endpoint)
    out = _send(api_client, endpoint, payload)
    if out["status"] != 200:
        failures.append(f"[{ref}] 流式写入 HTTP {out['status']}（应 200）")
    else:
        value = _header_int(out.get("headers") or {},
                            "Msh-Usage-Cache-Write-Tokens-5m")
        if value is None or value < 0:
            failures.append(f"[{ref}] 响应头 5m 应为非负整数，实际={value!r}")
    _finish(title, failures, test_logger, ref, expect)


def _run_invalid_ttl(api_client: ModelAPIClient, test_logger,
                     title: str, ref: str, endpoint: str) -> None:
    expect = "非法 mode/type 与非法 TTL 均 HTTP 400"
    failures: List[str] = []
    base = _cache_payload(api_client, endpoint, False, "5m")
    variants = []
    invalid_mode = copy.deepcopy(base)
    invalid_ttl = copy.deepcopy(base)
    if endpoint == "anthropic":
        invalid_mode["cache_control"]["type"] = "not-a-mode"
        invalid_ttl["cache_control"]["ttl"] = "not-a-ttl"
    else:
        invalid_mode["prompt_cache_options"]["mode"] = "not-a-mode"
        invalid_ttl["prompt_cache_options"]["ttl"] = "not-a-ttl"
    variants.extend((("非法 mode/type", invalid_mode), ("非法 TTL", invalid_ttl)))
    for label, payload in variants:
        _log_payload(test_logger, f"{title} {label}", payload, endpoint)
        out = _send(api_client, endpoint, payload)
        if out["status"] != 400:
            failures.append(f"[{ref}] {label} HTTP {out['status']}（应 400）")
    _finish(title, failures, test_logger, ref, expect)


# ---------------------------------------------------------------- 用例基座


def _record(title: str, failures: List[str], ref: str, expect: str) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _XGYJ_RECORDER.append({
        "title": title,
        "ref": ref,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": last.get("elapsed"),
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
        + "\n".join(f"  - {failure}" for failure in failures)
    )


class TestXgyjAGDC2_140:
    """香港云杰 AGDC2-140：全部 10 个断言失败场景，正向断言预期行为。"""

    @pytest.mark.xgyj_agdc2_140
    def test_01_messages_tool_choice_none_no_tool_call(
            self, api_client: ModelAPIClient, test_logger):
        """R18975-02：Messages none 应正常文本作答且不得调用工具。"""
        title = "Messages tool_choice=none 应禁止工具调用"
        expect = ("HTTP 200；响应无 tool_use，stop_reason != tool_use，"
                  "且正文非空")
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "max_tokens": 256,
            "messages": [{
                "role": "user",
                "content": "请用 Calculator 计算 12*7+5",
            }],
            "tools": [_MESSAGES_TOOL],
            "tool_choice": {"type": "none"},
            "stream": False,
        }
        _log_payload(test_logger, "Messages none 禁止工具调用",
                     payload, "anthropic")
        result = _send(api_client, "anthropic", payload)
        test_logger.info(
            f"[R18975-02] HTTP {result['status']}, "
            f"stop_reason={result['finish']!r}, "
            f"tool_uses={result['tool_uses']!r}, "
            f"content={result['content'][:200]!r}")
        if result["status"] != 200:
            failures.append(
                f"[R18975-02] HTTP {result['status']}（应 200），"
                f"响应: {result['text'][:400]}")
        else:
            if result["tool_uses"]:
                failures.append(
                    "[R18975-02] tool_choice=none 仍返回 tool_use："
                    f"{result['tool_uses']!r}")
            if result["finish"] == "tool_use":
                failures.append(
                    "[R18975-02] tool_choice=none 但 stop_reason=tool_use")
            if not result["content"].strip():
                failures.append("[R18975-02] HTTP 200 但正文为空")
        _finish(title, failures, test_logger,
                "AGDC2-140 R18975-02（PDF 用例与步骤结果/失败详情）",
                expect)

    @pytest.mark.xgyj_agdc2_140
    def test_02_chat_assistant_partial_prefix_continuation(
            self, api_client: ModelAPIClient, test_logger):
        """R18968-18：assistant 非空前缀后只能续写 OK。"""
        title = "Chat assistant 非空前缀应仅从断点续写"
        expect = "HTTP 200；choices[0].message.content 严格等于 OK"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "messages": [
                {"role": "user", "content": "请只输出BEGIN:OK。"},
                {"role": "assistant", "content": "BEGIN:", "partial": True},
            ],
            "stream": False,
            "max_completion_tokens": 8192,
        }
        _log_payload(test_logger, "Chat assistant BEGIN: 前缀续写",
                     payload, "chat")
        result = _send(api_client, "chat", payload)
        test_logger.info(
            f"[R18968-18] HTTP {result['status']}, "
            f"content={result['content']!r}, "
            f"reasoning={result['reasoning'][:200]!r}")
        if result["status"] != 200:
            failures.append(
                f"[R18968-18] HTTP {result['status']}（应 200），"
                f"响应: {result['text'][:400]}")
        elif result["content"] != "OK":
            failures.append(
                "[R18968-18] assistant 前缀 BEGIN: 后本轮正文应严格为 "
                f"OK，实际 {result['content']!r}（BEGIN:OK=重复前缀缺陷）")
        _finish(title, failures, test_logger,
                "AGDC2-140 R18968-18（PDF 用例与步骤结果/失败详情）",
                expect)

    @pytest.mark.xgyj_agdc2_140
    def test_03_chat_dynamic_calculator_injection(
            self, api_client: ModelAPIClient, test_logger):
        """R18968-05：消息级动态 Calculator 注入应返回 HTTP 200。"""
        title = "Chat 消息级动态注入 Calculator 应正常接受"
        expect = "HTTP 200；502 bad_gateway 或其他非 200 均为缺陷复现"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "messages": [
                {"role": "system", "content": "你是数学助手。"},
                {"role": "user", "content": "帮我计算一下 23 * 47 的结果。"},
                {"role": "system", "tools": [_CHAT_CALCULATOR_TOOL]},
            ],
            "stream": False,
        }
        _log_payload(test_logger, "Chat system.tools 动态 Calculator",
                     payload, "chat")
        result = _send(api_client, "chat", payload)
        test_logger.info(
            f"[R18968-05] HTTP {result['status']}, "
            f"finish={result['finish']!r}, "
            f"tool_calls={result['tool_calls']!r}, "
            f"content={result['content'][:200]!r}, "
            f"响应截400={result['text'][:400]!r}")
        if result["status"] != 200:
            failures.append(
                f"[R18968-05] 动态注入 Calculator 预期 HTTP 200，实际 "
                f"HTTP {result['status']}，响应: {result['text'][:400]}")
        _finish(title, failures, test_logger,
                "AGDC2-140 R18968-05（PDF 用例与步骤结果/失败详情）",
                expect)

    @pytest.mark.xgyj_agdc2_140
    def test_04_messages_ttl_write_read_1h(self, api_client, test_logger):
        """R18975-04：Messages 1h 冷写与暖读。"""
        _run_ttl_write_read(api_client, test_logger,
                            "Messages TTL=1h 写入与回读",
                            "AGDC2-140 R18975-04", "anthropic")

    @pytest.mark.xgyj_agdc2_140
    def test_05_messages_ttl_invalid_mode_and_value(self, api_client, test_logger):
        """R18975-05：Messages 非法 cache_control mode/type 与 TTL。"""
        _run_invalid_ttl(api_client, test_logger,
                         "Messages TTL/mode 非法参数应拒绝",
                         "AGDC2-140 R18975-05", "anthropic")

    @pytest.mark.xgyj_agdc2_140
    def test_06_messages_stream_ttl_header_5m(self, api_client, test_logger):
        """R18975-06：Messages 流式 5m 写入响应头不得缺失。"""
        _run_ttl_stream_header(api_client, test_logger,
                               "Messages 流式缓存 TTL 5m 响应头",
                               "AGDC2-140 R18975-06", "anthropic")

    @pytest.mark.xgyj_agdc2_140
    def test_07_chat_stream_ttl_header_5m(self, api_client, test_logger):
        """R18968-17：Chat 流式 5m 写入响应头不得缺失。"""
        _run_ttl_stream_header(api_client, test_logger,
                               "Chat 流式缓存 TTL 5m 响应头",
                               "AGDC2-140 R18968-17", "chat")

    @pytest.mark.xgyj_agdc2_140
    def test_08_chat_ttl_invalid_mode_and_value(self, api_client, test_logger):
        """R18968-16：Chat 非法 prompt_cache_options mode 与 TTL。"""
        _run_invalid_ttl(api_client, test_logger,
                         "Chat TTL/mode 非法参数应拒绝",
                         "AGDC2-140 R18968-16", "chat")

    @pytest.mark.xgyj_agdc2_140
    def test_09_chat_ttl_write_read_1h(self, api_client, test_logger):
        """R18968-15：Chat 1h 冷写与暖读。"""
        _run_ttl_write_read(api_client, test_logger,
                            "Chat TTL=1h 写入与回读",
                            "AGDC2-140 R18968-15", "chat")

    @pytest.mark.xgyj_agdc2_140
    def test_10_responses_stream_ttl_header_5m(self, api_client, test_logger):
        """R18975-12：Responses 流式 5m 写入响应头不得缺失。"""
        _run_ttl_stream_header(api_client, test_logger,
                               "Responses 流式缓存 TTL 5m 响应头",
                               "AGDC2-140 R18975-12", "responses")
