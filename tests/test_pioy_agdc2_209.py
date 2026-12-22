"""派欧云 AGDC2-209 工具结果 content 兼容性复验套件（6 用例）。

客户问题：工具消息 content 为空导致 HTTP 400。原始构造请求保留
user→assistant(tool_calls)→tool 的触发链路和 call_123/get_weather，非流式。
产品经理要求分别覆盖：空串、null、缺 content、纯空白和正常非空结果；
不同形态分别断言，不把正常文本风格或具体 token 数硬编码为通过条件。
空字符串场景按用户确认拆为两部分：P209-01 在原 256 预算下只验证协议
准入 HTTP 200，避免把推理预算耗尽误判为协议拒绝；P209-01B 将预算提高
到 4096，独立验证续写能力并要求正文非空。

套件采用独立 recorder 全轮次记录请求、响应摘要、原始 JSON、HTTP 和耗时。
base/pioy_agdc2_209_html_report.py 生成 CYTS 风格专属 HTML+Markdown；
默认收集排除，仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
"""

import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_PIOY209_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""

_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "查询天气",
        "parameters": {"type": "object", "properties": {}},
    },
}

_EMPTY_TERMS = (
    "空", "无数据", "没有数据", "没有返回", "未返回", "未提供", "无法获取",
    "没有结果", "无结果", "empty", "no data", "not available", "unavailable",
)
_RETRY_TERMS = ("重试", "重新尝试", "再次尝试", "再试", "重新查询", "再次查询", "retry", "try again")


def _append_round(payload: Dict[str, Any], out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "tool_calls": out.get("tool_calls"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:800],
            "reasoning": (out.get("reasoning") or "")[:400],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _send(api_client: ModelAPIClient, payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "text": "", "usage": {}, "content": "",
        "reasoning": "", "tool_calls": [], "finish": None, "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers, timeout=api_client.timeout)
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["elapsed"] = time.time() - started
        _append_round(payload, out)
        return out
    out["status"] = response.status_code
    out["text"] = response.text
    out["elapsed"] = time.time() - started
    try:
        data = response.json()
    except ValueError:
        _append_round(payload, out)
        return out
    if isinstance(data, dict):
        out["data"] = data
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["tool_calls"] = message.get("tool_calls") or []
            out["finish"] = choices[0].get("finish_reason")
    _append_round(payload, out)
    return out


def _payload(api_client: ModelAPIClient, variant: str,
             max_tokens: int = 256) -> Dict[str, Any]:
    messages: List[Dict[str, Any]] = [
        {"role": "user", "content": "调用工具查询天气。"},
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_123", "type": "function",
            "function": {"name": "get_weather", "arguments": "{}"}
        }]},
    ]
    tool_message: Dict[str, Any] = {"role": "tool", "tool_call_id": "call_123"}
    if variant == "empty":
        tool_message["content"] = ""
    elif variant == "null":
        tool_message["content"] = None
    elif variant == "whitespace":
        tool_message["content"] = " \n\t "
    elif variant == "normal":
        tool_message["content"] = '{"location":"北京","weather":"晴","temperature":23}'
    # missing 场景刻意不添加 content 字段。
    messages.append(tool_message)
    return {
        "model": api_client.model_name,
        "messages": messages,
        "tools": [_TOOL],
        "stream": False,
        "max_tokens": max_tokens,
    }


def _contains_any(content: str, terms) -> bool:
    text = content.lower()
    return any(term.lower() in text for term in terms)


def _run_case(api_client: ModelAPIClient, test_logger, cid: str,
              variant: str, title: str, expect: str,
              max_tokens: int = 256, require_content: bool = True) -> None:
    global _CURRENT_SCENE
    failures: List[str] = []
    payload = _payload(api_client, variant, max_tokens=max_tokens)
    _CURRENT_SCENE = f"{cid} {title}"
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": _CURRENT_SCENE})
    result = _send(api_client, payload)
    if result["status"] != 200:
        failures.append(f"[{cid}] HTTP {result['status']}（应 200），响应={result['text'][:400]!r}")
    else:
        content = result["content"].strip()
        if require_content and not content:
            failures.append(f"[{cid}] HTTP 200 但正文为空，未按空结果续写")
        if variant in ("null", "whitespace") and not _contains_any(content, _EMPTY_TERMS):
            failures.append(f"[{cid}] 响应未说明工具返回为空/无数据：{content[:160]!r}")
        if variant == "whitespace" and not _contains_any(content, _RETRY_TERMS):
            failures.append(f"[{cid}] 纯空白结果未给出重试建议：{content[:160]!r}")
        if variant == "normal":
            for term in ("北京", "晴", "23"):
                if term not in content:
                    failures.append(f"[{cid}] 正常非空结果未保留 {term!r}：{content[:160]!r}")
    _PIOY209_RECORDER.append({
        "title": title,
        "ref": "AGDC2-209 工具结果 content 兼容性（产品经理口径）",
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": list(_PENDING_ROUNDS),
        "endpoint": "chat",
        "req_body": _PENDING_ROUNDS[-1].get("req_body") if _PENDING_ROUNDS else payload,
        "resp_body": _PENDING_ROUNDS[-1].get("resp_body") if _PENDING_ROUNDS else None,
        "status": result["status"],
        "elapsed": result["elapsed"],
    })
    del _PENDING_ROUNDS[:]
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: %s", failures)
    assert not failures, f"{title} 断言失败：{failures}"


@pytest.mark.pioy_agdc2_209
class TestPioyAGDC2_209:
    """AGDC2-209：五种 content 形态 + 空字符串 4096 续写独立验证。"""

    def test_01_empty_string_tool_content_accepted(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-01", "empty",
                  "工具 content 空字符串协议准入",
                  "HTTP 200 即通过；256 预算下的空正文只反映预算耗尽，不判协议失败",
                  require_content=False)

    def test_01b_empty_string_tool_content_continuation_4096(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-01B", "empty",
                  "工具 content 空字符串在4096预算下应续写",
                  "HTTP 200；max_tokens=4096 时正文必须非空",
                  max_tokens=4096, require_content=True)

    def test_02_null_tool_content_reports_empty(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-02", "null",
                  "工具 content=null 应允许并提示返回为空",
                  "HTTP 200；content=null 不得返回 400，响应说明工具返回为空/无数据")

    def test_03_missing_tool_content_accepted(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-03", "missing",
                  "工具消息缺 content 字段应允许并按空结果续写",
                  "HTTP 200；缺少 content 字段不得返回 400，模型应按空结果续写非空正文")

    def test_04_whitespace_tool_content_suggests_retry(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-04", "whitespace",
                  "工具 content 仅空白应说明无数据并建议重试",
                  "HTTP 200；纯空白 content 应说明无数据，并给出重试/重新查询建议")

    def test_05_normal_tool_content_used(self, api_client, test_logger):
        _run_case(api_client, test_logger, "P209-05", "normal",
                  "正常非空工具结果应正常转述",
                  "HTTP 200；正常工具结果正常转述，保留北京、晴、23 等关键数据")
