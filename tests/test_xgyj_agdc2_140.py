"""香港云杰 AGDC2-140 非 TTL 失败用例回放套件（3 用例）。

来源：ones工单/香港云杰/AGDC2-140/
compat-20261204_064214-e3a24369-kimi-k3_1-pro-self-hosted-full.pdf。
原报告共 30 用例（20 通过、10 断言失败）；排除 7 个 TTL 失败用例及
全部已通过用例，仅回放以下 3 个非 TTL 失败点：

- R18975-02（Messages）：tool_choice=none 不应产生工具调用。PDF 未含
  原三步请求正文，本套件只构造直接触发已确认失败断言的最小请求，
  不猜测原三步映射。顶层 Calculator + 工具诱导提示 + none，预期
  HTTP 200、无 tool_use、stop_reason != tool_use 且正文非空。
- R18968-18（Chat）：assistant content="BEGIN:"、partial=true 后，
  本轮正文应严格等于 OK，不得重复前缀返回 BEGIN:OK。请求采用仓库
  已有同形模板（max_completion_tokens=8192、stream=false）。
- R18968-05（Chat）：尾部 system 消息无 content、仅内嵌 Calculator
  tools 的动态注入请求应 HTTP 200；502 bad_gateway 为缺陷复现。
  按 PDF 仅将 HTTP 200 作为硬断言，工具调用与参数仅观察留证；不注入
  tool_choice=required，不改挂点重试，不以重试成功掩盖原始 502。

录制与报告：每用例全轮次记录 scene/endpoint/请求体/响应摘要/HTTP/
耗时；conftest 会话末导出 xgyj_records.json，并由
base/xgyj_html_report.py 生成 CYTS 同风格 HTML+MD 至
--summary-report-dir。Jenkins 仅 marker 执行，不进 SPECIFIC_TEST；
HTML/MD 经现有通配符拉取并作为邮件附件发送。
"""

import time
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
    """香港云杰 AGDC2-140：仅 3 个非 TTL 失败点，正向断言预期行为。"""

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
