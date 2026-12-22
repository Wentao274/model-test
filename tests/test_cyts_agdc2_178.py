"""词元探索 AGDC2-178 协议兼容性 18 项失败场景复验套件。

来源：客户报告 kimi-k3.1-pro-20261214-155727-desensitized.md、
kimi_functional_test.py 与 pony_cases.json。请求形态按原脚本保留，model 仅
在合法模型场景随 api_client 配置注入；不存在的模型名与缺失 model 不替换。

产品经理整改口径：Messages top_p=0.9/1.0 应 200；非法工具名与裸 base64
应 400；Responses input cache_control=bogus 应 200；Messages/Responses
不存在模型分别 404/400；compact 缺 model 400；正常 compact 固定 404；
reasoning_effort 字符中位数目标为 low/medium/high/max=178/242/757/378；
dynamic tools 两种形态每轮均调用；partial 仅续写后缀。

PM 标记“暂不修改”的项目于 2026-12-21 使用 kimi_official 凭证重新请求
Moonshot 官方 api.moonshot.cn 并据实固化预期：
- KS-RE-001/002 Chat reasoning_effort=none：官方均为 200、finish=length、
  completion_tokens=1；流式有独立 usage 帧和 [DONE]。
- HS1E-ERR-001 Chat 不存在模型：官方 404 resource_not_found_error。
- Responses reasoning.effort=none：官方 400 invalid_request_error，错误信息
  明确 reasoning.effort value "none" is not supported。
- 两类 bill_interrupt 原始请求：官方均因 temperature=0.6 返回 400
  invalid_request_error（only 1 is allowed），并未进入有效 SSE 中断阶段；
  本套件只验证该官方协议行为，不宣称已核对实际账单。
- 2026-12-22 补充复核：HS1E-ERR-007 与 RESP-019 官方均为 404
  url.not_found、code=5、message=没找到对象、status=false；007 兼容现有
  type=error 业务错误体，019 按 /v1/responses/compact 路由错误断言。

TOL-051 为 PM 别名，客户素材 canonical ID 为 HS1E-TOL-015。MM-113 的 PM
“40”按原报告明确期望及上下文解释为 HTTP 400。所有 18 项独立记录全轮次
请求、响应摘要、原始报文、HTTP 和耗时；报告由
base/cyts_agdc2_178_html_report.py 生成。默认收集排除，不进 SPECIFIC_TEST。
"""

import copy
import json
import statistics
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CYTS178_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""

_PATHS = {
    "chat": "/v1/chat/completions",
    "messages": "/v1/messages",
    "responses": "/v1/responses",
    "compact": "/v1/responses/compact",
}
_OFFICIAL = "Moonshot官方2026-12-21复核（api.moonshot.cn/kimi-k3.1-pro）"
_OFFICIAL_ROUTE_20261222 = "Moonshot官方2026-12-22复核（api.moonshot.cn；url.not_found）"
_BARE_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAfElEQVR4nNXOQREAMAjAsK7+"
    "PTMRPLhGQd7QJnESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3"
    "ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3ESJ3"
    "ES53Vg6wNShQF/fRSLfgAAAABJRU5ErkJggg=="
)
_CALCULATOR = {
    "type": "function",
    "function": {
        "name": "Calculator",
        "description": "计算器，只支持单个算术表达式的求值",
        "parameters": {
            "type": "object",
            "properties": {"expr": {"type": "string"}},
            "required": ["expr"],
        },
    },
}
_PARAS = [
    "A morning commute becomes a lesson in how systems actually behave: a delayed train, a changed routine, a tool that saves time for one person while creating invisible work for another.",
    "Institutions rarely fail all at once. They drift, accumulate exceptions, and ask ordinary people to carry the cost of decisions that were never described in the plan.",
    "The question is not whether change is good or bad in general. It is who gains capacity, who loses voice, who carries the hidden cost, and who is invited to design the new arrangement.",
    "Attention is not a personal resource alone. It is shaped by incentives, interfaces, deadlines, and the quiet expectations that colleagues place on one another every day.",
    "A dashboard can look clean while the work beneath it remains messy. Maintenance, repair, and care are easy to omit from the story because they rarely produce a dramatic chart.",
    "Long transformations are usually experienced first as small changes in language: a new word for a task, a new queue, a new form, a new reason to explain oneself.",
    "Trust accumulates slowly through reliable routines and is spent quickly when a system asks for information it cannot protect or a commitment it cannot keep.",
    "The most useful question about a new tool is often modest: what does it make easier, for whom, and what does it quietly make harder or less visible?",
    "Communities remember what institutions forget. Local knowledge sits in kitchens, warehouses, clinics, and classrooms, waiting to be consulted rather than extracted.",
    "A responsible account of the future starts with description before prescription, because prescriptions built on thin descriptions tend to solve the wrong problem well.",
]


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "messages":
        return f"{api_client.api_prefix}/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    if endpoint == "compact":
        return f"{api_client.api_prefix}/responses/compact"
    return f"{api_client.api_prefix}/chat/completions"


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "body_type": (out.get("data") or {}).get("type"),
            "finish": out.get("finish"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:500],
            "tool_calls": out.get("tool_calls"),
            "error": out.get("error"),
            "done": out.get("done"),
            "saw_output": out.get("saw_output"),
            "closed": out.get("closed"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _headers(api_client: ModelAPIClient) -> Dict[str, str]:
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "anthropic-version": "2023-06-01",
    }
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
        headers["x-api-key"] = api_client.api_key
    return headers


def _parse_json_response(out: Dict[str, Any], data: Any, endpoint: str) -> None:
    if not isinstance(data, dict):
        return
    out["data"] = data
    out["request_id"] = out.get("request_id") or data.get("id")
    out["usage"] = data.get("usage") or {}
    out["error"] = data.get("error")
    if endpoint == "chat":
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["tool_calls"] = message.get("tool_calls") or []
            out["finish"] = choices[0].get("finish_reason")
    elif endpoint == "messages":
        for block in data.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                out["content"] += str(block.get("text") or "")
            elif block.get("type") == "thinking":
                out["reasoning"] += str(block.get("thinking") or "")
        out["finish"] = data.get("stop_reason")
    elif endpoint == "responses":
        out["finish"] = data.get("status")
        for item in data.get("output") or []:
            if not isinstance(item, dict):
                continue
            for block in item.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    out["content"] += str(block.get("text") or "")


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], timeout: Optional[int] = None) -> Dict[str, Any]:
    stream = bool(payload.get("stream"))
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "usage": {},
        "content": "", "reasoning": "", "tool_calls": [], "finish": None,
        "error": None, "done": False, "saw_output": False, "closed": False,
        "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            _url(endpoint, api_client), json=payload, headers=_headers(api_client),
            timeout=timeout or api_client.timeout, stream=stream,
        )
        out["status"] = response.status_code
        out["request_id"] = response.headers.get("x-request-id")
        if not stream or response.status_code != 200:
            out["text"] = response.text
            try:
                data = response.json()
            except ValueError:
                data = None
            _parse_json_response(out, data, endpoint)
        else:
            raw_lines = []
            for raw in response.iter_lines():
                if not raw:
                    continue
                line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                raw_lines.append(line)
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    out["done"] = True
                    continue
                try:
                    frame = json.loads(data_str)
                except ValueError:
                    continue
                if not isinstance(frame, dict):
                    continue
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                if frame.get("error") is not None:
                    out["error"] = frame["error"]
                choices = frame.get("choices") or []
                if not choices or not isinstance(choices[0], dict):
                    continue
                delta = choices[0].get("delta") or {}
                content = str(delta.get("content") or "")
                reasoning = str(delta.get("reasoning_content") or "")
                out["content"] += content
                out["reasoning"] += reasoning
                if content or reasoning:
                    out["saw_output"] = True
                if choices[0].get("finish_reason"):
                    out["finish"] = choices[0]["finish_reason"]
                if delta.get("tool_calls"):
                    out["tool_calls"].extend(delta["tool_calls"])
            out["text"] = "\n".join(raw_lines)
    except requests.RequestException as exc:
        out["text"] = str(exc)
    finally:
        if response is not None:
            response.close()
        out["closed"] = True
    out["elapsed"] = time.time() - started
    _append_round(endpoint, payload, out)
    return out


def _send_interrupt(api_client: ModelAPIClient, payload: Dict[str, Any],
                    after_content: bool) -> Dict[str, Any]:
    """保留原脚本两类客户端中断；非200时读取错误体用于官方行为断言。"""
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "usage": {},
        "content": "", "reasoning": "", "tool_calls": [], "finish": None,
        "error": None, "done": False, "saw_output": False, "closed": False,
        "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            _url("chat", api_client), json=payload, headers=_headers(api_client),
            timeout=(10, 60), stream=True,
        )
        out["status"] = response.status_code
        out["request_id"] = response.headers.get("x-request-id")
        if response.status_code != 200:
            out["text"] = response.text
            try:
                data = response.json()
            except ValueError:
                data = None
            _parse_json_response(out, data, "chat")
        elif after_content:
            raw_lines = []
            for raw in response.iter_lines():
                if not raw:
                    continue
                line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                raw_lines.append(line)
                if not line.startswith("data:"):
                    continue
                try:
                    frame = json.loads(line[5:].strip())
                except ValueError:
                    continue
                choices = frame.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = str(delta.get("content") or "")
                reasoning = str(delta.get("reasoning_content") or "")
                out["content"] += content
                out["reasoning"] += reasoning
                if content or reasoning:
                    out["saw_output"] = True
                    break
            out["text"] = "\n".join(raw_lines)
    except requests.RequestException as exc:
        out["text"] = str(exc)
    finally:
        if response is not None:
            response.close()
        out["closed"] = True
    out["elapsed"] = time.time() - started
    _append_round("chat", payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, scene: str,
         endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    log_messages = payload.get("messages")
    if log_messages is None:
        input_value = payload.get("input")
        log_messages = input_value if isinstance(input_value, list) else [payload]
    TestLogger.log_request(
        test_logger, log_messages,
        {"endpoint": _PATHS[endpoint], "stream": bool(payload.get("stream")), "scene": scene},
    )
    return _send(api_client, endpoint, payload)


def _run_interrupt(api_client: ModelAPIClient, test_logger, scene: str,
                   payload: Dict[str, Any], after_content: bool) -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": _PATHS["chat"], "stream": True, "scene": scene},
    )
    return _send_interrupt(api_client, payload, after_content)


def _error_message(result: Dict[str, Any]) -> str:
    error = result.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or "")
    return str(error or "")


def _error_type(result: Dict[str, Any]) -> str:
    error = result.get("error")
    return str(error.get("type") or "") if isinstance(error, dict) else ""


def _reasoning_tokens(usage: Any) -> Optional[int]:
    if isinstance(usage, dict):
        for key, value in usage.items():
            if (key in ("reasoning_tokens", "thinking_tokens", "thoughts_tokens")
                    and isinstance(value, int) and not isinstance(value, bool)):
                return value
            found = _reasoning_tokens(value)
            if found is not None:
                return found
    elif isinstance(usage, list):
        for value in usage:
            found = _reasoning_tokens(value)
            if found is not None:
                return found
    return None


def _check_status(result: Dict[str, Any], expected: int, label: str,
                  failures: List[str]) -> None:
    if result.get("status") != expected:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 {expected}），"
            f"响应={result.get('text', '')[:300]!r}"
        )


def _check_error_message(result: Dict[str, Any], label: str,
                         failures: List[str]) -> None:
    if not _error_message(result).strip():
        failures.append(f"[{label}] error.message 应为非空，实际={result.get('error')!r}")


def _finish(title: str, ref: str, expect: str, failures: List[str],
            test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CYTS178_RECORDER.append({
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
    if failures:
        test_logger.info("AGDC2-178 验证失败（软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _build_doc(target_words: int, salt: str) -> str:
    """复用原脚本段落；本地无tiktoken时按词数构造同形态长文。"""
    parts = [salt + "\n\n"]
    index = 0
    while len(" ".join(parts).split()) < target_words:
        parts.append(f"Section {index}: {_PARAS[index % len(_PARAS)]}\n\n")
        index += 1
    return "".join(parts)


def _bill_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "stream": True,
        "max_tokens": 512,
        "temperature": 0.6,
        "messages": [{
            "role": "user",
            "content": "Write a 200-word paragraph about the ocean.",
        }],
    }


@pytest.mark.cyts_agdc2_178
class TestCytsAGDC2_178:
    """客户报告18个失败项逐项独立复验，不合并dynamic/partial或两类中断。"""

    @pytest.mark.parametrize("top_p", [0.9, 1.0], ids=["HS1E-048", "HS1E-049"])
    def test_01_messages_top_p_common_values_accepted(self, api_client, test_logger, top_p):
        cid = "HS1E-048" if top_p == 0.9 else "HS1E-049"
        title = f"{cid} Messages top_p={top_p} 应接受"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_tokens": 32,
            "messages": [{"role": "user", "content": "hi"}], "top_p": top_p,
        }
        result = _run(api_client, test_logger, title, "messages", payload)
        _check_status(result, 200, cid, failures)
        _finish(title, f"AGDC2-178 {cid}；PM优先整改", "HTTP 200", failures, test_logger)

    def test_02_invalid_tool_name_rejected(self, api_client, test_logger):
        cid = "HS1E-TOL-015（PM别名TOL-051）"
        title = f"{cid} 非法工具名应400"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_completion_tokens": 4096,
            "reasoning_effort": "low",
            "messages": [{"role": "user", "content": "你好"}],
            "tools": [{"type": "function", "function": {
                "name": "bad name!",
                "parameters": {"type": "object", "properties": {}},
            }}],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 400, cid, failures)
        _finish(title, f"AGDC2-178 {cid}", "HTTP 400；不得200放行", failures, test_logger)

    def test_03_bare_base64_image_rejected(self, api_client, test_logger):
        cid = "MM-113"
        title = f"{cid} 裸base64缺少data前缀应400"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_completion_tokens": 200,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": _BARE_PNG_BASE64}},
                {"type": "text", "text": "描述图片"},
            ]}],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 400, cid, failures)
        _check_error_message(result, cid, failures)
        _finish(title, "AGDC2-178 MM-113；PM“40”按原报告解释为400",
                "HTTP 400且error.message非空", failures, test_logger)

    def test_04_chat_reasoning_none_nonstream_official(self, api_client, test_logger):
        cid = "KS-RE-001"
        title = f"{cid} Chat reasoning_effort=none非流式按官方200"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_completion_tokens": 1,
            "reasoning_effort": "none",
            "messages": [{"role": "user", "content": "请介绍一下你自己，并说明你能帮助用户做什么。"}],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 200, cid, failures)
        if result.get("finish") != "length":
            failures.append(f"[{cid}] finish_reason={result.get('finish')!r}（官方为length）")
        if (result.get("usage") or {}).get("completion_tokens") != 1:
            failures.append(f"[{cid}] completion_tokens={result.get('usage')}（官方为1）")
        if not result.get("content"):
            failures.append(f"[{cid}] 官方200时有非空正文，实际={result.get('content')!r}")
        if _reasoning_tokens(result.get("usage")) not in (None, 0):
            failures.append(f"[{cid}] none不应产生reasoning_tokens：{result.get('usage')}")
        _finish(title, f"AGDC2-178 {cid}；{_OFFICIAL}",
                "HTTP 200、finish=length、completion=1、正文非空、reasoning_tokens缺省或0",
                failures, test_logger)

    def test_05_chat_reasoning_none_stream_official(self, api_client, test_logger):
        cid = "KS-RE-002"
        title = f"{cid} Chat reasoning_effort=none流式按官方200"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_completion_tokens": 1,
            "reasoning_effort": "none", "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": "请介绍一下你自己，并说明你能帮助用户做什么。"}],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 200, cid, failures)
        if not result.get("saw_output"):
            failures.append(f"[{cid}] 官方流式有正文分片，实际无")
        if result.get("finish") != "length":
            failures.append(f"[{cid}] finish_reason={result.get('finish')!r}（官方为length）")
        if (result.get("usage") or {}).get("completion_tokens") != 1:
            failures.append(f"[{cid}] 流式最终usage completion_tokens应为1：{result.get('usage')}")
        if not result.get("done"):
            failures.append(f"[{cid}] 流式应以[DONE]结束")
        if _reasoning_tokens(result.get("usage")) not in (None, 0):
            failures.append(f"[{cid}] none不应产生reasoning_tokens：{result.get('usage')}")
        _finish(title, f"AGDC2-178 {cid}；{_OFFICIAL}",
                "HTTP 200、正文分片、finish=length、最终usage=1、[DONE]、无思考量",
                failures, test_logger)

    def test_06_responses_cache_control_bogus_accepted(self, api_client, test_logger):
        cid = "responses_cache_param_validation"
        title = "Responses input cache_control=bogus按PM应200"
        failures: List[str] = []
        doc = _build_doc(1000, "RESP-VALID-" + uuid.uuid4().hex[:8])
        payload = {
            "model": api_client.model_name, "max_output_tokens": 32,
            "stream": False, "store": False,
            "input": [{"role": "user", "content": [{
                "type": "input_text", "text": "只回复ok\n" + doc,
                "cache_control": {"type": "bogus"},
            }]}],
        }
        result = _run(api_client, test_logger, title, "responses", payload)
        _check_status(result, 200, cid, failures)
        _finish(title, "AGDC2-178 Responses input cache_control；PM整改口径",
                "HTTP 200；不得再按Messages同类规则返回400", failures, test_logger)

    def test_07_chat_unknown_model_official_404(self, api_client, test_logger):
        cid = "HS1E-ERR-001"
        title = f"{cid} Chat不存在模型按官方404"
        failures: List[str] = []
        payload = {
            "model": "no-such-model-hs1e", "max_completion_tokens": 4096,
            "reasoning_effort": "low",
            "messages": [{"role": "user", "content": "用一句话介绍你自己。"}],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 404, cid, failures)
        _check_error_message(result, cid, failures)
        if _error_type(result) != "resource_not_found_error":
            failures.append(f"[{cid}] error.type={_error_type(result)!r}（官方resource_not_found_error）")
        _finish(title, f"AGDC2-178 {cid}；{_OFFICIAL}",
                "HTTP 404、resource_not_found_error、error.message非空", failures, test_logger)

    def test_08_messages_unknown_model_404(self, api_client, test_logger):
        cid = "HS1E-ERR-007"
        title = f"{cid} Messages不存在模型按官方404兼容错误结构"
        failures: List[str] = []
        payload = {
            "model": "no-such-model-hs1e", "max_tokens": 4096,
            "output_config": {"effort": "low"},
            "messages": [{"role": "user", "content": "用一句话介绍你自己。"}],
        }
        result = _run(api_client, test_logger, title, "messages", payload)
        _check_status(result, 404, cid, failures)
        data = result.get("data") or {}
        if data.get("type") == "error":
            if not _error_type(result):
                failures.append(f"[{cid}] 业务错误体 error.type应非空：{result.get('error')!r}")
        else:
            official_route = (
                data.get("error") == "url.not_found"
                and data.get("code") == 5
                and data.get("message") == "没找到对象"
                and data.get("status") is False
                and data.get("url") == "/v1/messages"
            )
            if not official_route:
                failures.append(
                    f"[{cid}] 应兼容业务type=error或官方url.not_found结构，"
                    f"实际={data!r}")
        _check_error_message(result, cid, failures)
        _finish(
            title, f"AGDC2-178 {cid}；{_OFFICIAL_ROUTE_20261222}",
            "HTTP 404；兼容官方url.not_found（code=5、message=没找到对象、"
            "status=false、url=/v1/messages）或现有type=error+error.type/message非空",
            failures, test_logger)

    def test_09_responses_unknown_model_400(self, api_client, test_logger):
        cid = "HS1E-ERR-004"
        title = f"{cid} Responses不存在模型应400"
        failures: List[str] = []
        payload = {
            "model": "no-such-model-hs1e", "input": "用一句话介绍你自己。",
            "max_output_tokens": 4096, "reasoning": {"effort": "low"},
        }
        result = _run(api_client, test_logger, title, "responses", payload)
        _check_status(result, 400, cid, failures)
        _check_error_message(result, cid, failures)
        _finish(title, f"AGDC2-178 {cid}；PM整改口径",
                "HTTP 400且error.message非空", failures, test_logger)

    def test_10_compact_missing_model_official_404(self, api_client, test_logger):
        cid = "RESP-019"
        title = f"{cid} compact缺少model按官方404 url.not_found"
        failures: List[str] = []
        payload = {"input": [{
            "content": "Compact this conversation.", "role": "user", "type": "message",
        }]}
        assert "model" not in payload
        result = _run(api_client, test_logger, title, "compact", payload)
        _check_status(result, 404, cid, failures)
        data = result.get("data") or {}
        expected = {
            "error": "url.not_found",
            "code": 5,
            "message": "没找到对象",
            "url": "/v1/responses/compact",
        }
        for key, value in expected.items():
            if data.get(key) != value:
                failures.append(f"[{cid}] {key}={data.get(key)!r}（官方为 {value!r}）")
        if data.get("status") is not False:
            failures.append(f"[{cid}] status={data.get('status')!r}（官方为 false）")
        _finish(
            title, f"AGDC2-178 {cid}；{_OFFICIAL_ROUTE_20261222}",
            "HTTP 404、url.not_found、code=5、message=没找到对象、status=false、"
            "url=/v1/responses/compact；官方路由错误而非model业务校验",
            failures, test_logger)

    def test_11_responses_reasoning_none_official_400(self, api_client, test_logger):
        cid = "responses_thinking_switch"
        title = "Responses reasoning.effort=none按官方400"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "max_output_tokens": 4096,
            "stream": False, "store": False,
            "input": [{"role": "user", "content": "请分析：甲比乙高，乙比丙高，谁最高？最后用一句话回答。"}],
            "reasoning": {"effort": "none"},
        }
        result = _run(api_client, test_logger, title, "responses", payload)
        _check_status(result, 400, cid, failures)
        message = _error_message(result)
        if "reasoning.effort" not in message or "not supported" not in message.lower():
            failures.append(f"[{cid}] 错误信息未明确none不受支持：{message!r}")
        if _error_type(result) != "invalid_request_error":
            failures.append(f"[{cid}] error.type={_error_type(result)!r}（官方invalid_request_error）")
        _finish(title, f"AGDC2-178 Responses reasoning.effort=none；{_OFFICIAL}",
                "HTTP 400、invalid_request_error、错误信息明确none不受支持", failures, test_logger)

    def test_12_compact_response_fixed_404(self, api_client, test_logger):
        cid = "RESP-018"
        title = f"{cid} compact-response固定404"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "prompt_cache_key": "openresponses-compact-test",
            "input": [
                {"content": "We agreed to launch on Tuesday and notify support first.",
                 "role": "user", "type": "message"},
                {"content": "Understood. The launch is Tuesday",
                 "role": "assistant", "type": "message",
                 "with support notified beforehand.": None},
            ],
        }
        result = _run(api_client, test_logger, title, "compact", payload)
        _check_status(result, 404, cid, failures)
        _finish(title, f"AGDC2-178 {cid}；PM整改口径",
                "HTTP 404；保留原脚本assistant额外键，不漂移为501/503", failures, test_logger)

    def test_13_reasoning_effort_target_character_medians(self, api_client, test_logger):
        cid = "feature_probe/kimi_k3_reasoning_effort"
        title = "reasoning_effort四档字符中位数按PM目标"
        failures: List[str] = []
        expected = [178, 242, 757, 378]
        actual: List[float] = []
        for level, target in zip(("low", "medium", "high", "max"), expected):
            lengths = []
            for repetition in range(1, 4):
                scene = f"{title} {level} 第{repetition}次"
                payload = {
                    "model": api_client.model_name, "stream": False,
                    "max_completion_tokens": 8192, "reasoning_effort": level,
                    "messages": [{"role": "user", "content": "求最小正整数：除7余3，除11余5，除13余7。只输出最终数字。"}],
                }
                result = _run(api_client, test_logger, scene, "chat", payload)
                _check_status(result, 200, f"{cid}/{level}#{repetition}", failures)
                if "423" not in (result.get("content") or "").strip()[:20]:
                    failures.append(
                        f"[{cid}/{level}#{repetition}] 正文前20字应含423：{result.get('content')!r}"
                    )
                lengths.append(len(result.get("reasoning") or ""))
            actual.append(statistics.median(lengths))
        if actual != expected:
            failures.append(f"[{cid}] 思考字符中位数={actual}（PM目标={expected}；不要求单调）")
        _finish(title, f"AGDC2-178 {cid}；PM目标178/242/757/378",
                "12次均200且答案含423；low/medium/high/max字符中位数精确为178/242/757/378",
                failures, test_logger)

    def test_14_dynamic_tools_every_round(self, api_client, test_logger):
        cid = "feature_probe/kimi_k3_dynamic_tools"
        title = "dynamic_tools两种入口每轮均返回tool_calls"
        failures: List[str] = []
        base_messages = [
            {"role": "system", "content": "你是一个乐于助人的助手。"},
            {"role": "user", "content": "帮我计算一下 23 * 47 的结果。"},
        ]
        variants = [
            ("system内嵌tools", base_messages + [{"role": "system", "tools": [_CALCULATOR]}], False),
            ("顶层tools", base_messages, True),
        ]
        for variant_name, messages, top_level in variants:
            for repetition in range(1, 4):
                payload = {
                    "model": api_client.model_name, "stream": False,
                    "max_completion_tokens": 8192, "reasoning_effort": "low",
                    "messages": copy.deepcopy(messages),
                }
                if top_level:
                    payload["tools"] = [_CALCULATOR]
                scene = f"{title} {variant_name} 第{repetition}次"
                result = _run(api_client, test_logger, scene, "chat", payload)
                label = f"{cid}/{variant_name}#{repetition}"
                _check_status(result, 200, label, failures)
                if not result.get("tool_calls"):
                    failures.append(f"[{label}] 未返回tool_calls")
                if result.get("finish") != "tool_calls":
                    failures.append(f"[{label}] finish={result.get('finish')!r}（应tool_calls）")
        _finish(title, f"AGDC2-178 {cid}",
                "system内嵌与顶层tools各3次均200、存在tool_calls且finish=tool_calls；不添加tool_choice",
                failures, test_logger)

    def test_15_partial_mode_returns_suffix_only(self, api_client, test_logger):
        cid = "feature_probe/kimi_k3_partial_mode"
        title = "partial模式仅续写OK且不重复BEGIN"
        failures: List[str] = []
        payload = {
            "model": api_client.model_name, "stream": False,
            "max_completion_tokens": 8192,
            "messages": [
                {"role": "user", "content": "请只输出BEGIN:OK。"},
                {"role": "assistant", "content": "BEGIN:", "partial": True},
            ],
        }
        result = _run(api_client, test_logger, title, "chat", payload)
        _check_status(result, 200, cid, failures)
        content = (result.get("content") or "").strip()
        if "OK" not in content or content.startswith("BEGIN"):
            failures.append(f"[{cid}] 应包含OK且不得以BEGIN开头，实际={content!r}")
        _finish(title, f"AGDC2-178 {cid}",
                "HTTP 200；正文包含OK且不以BEGIN开头；不注入reasoning_effort",
                failures, test_logger)

    def test_16_bill_interrupt_after_content_official_400(self, api_client, test_logger):
        cid = "bill_interrupt_after_content"
        title = "输出前中断原始请求按官方400"
        failures: List[str] = []
        result = _run_interrupt(
            api_client, test_logger, title, _bill_payload(api_client), after_content=True,
        )
        _check_status(result, 400, cid, failures)
        if result.get("saw_output"):
            failures.append(f"[{cid}] 官方400前不应有有效输出分片")
        message = _error_message(result)
        if "temperature" not in message.lower() or "only 1" not in message.lower():
            failures.append(f"[{cid}] 官方错误应指出temperature仅允许1：{message!r}")
        if _error_type(result) != "invalid_request_error":
            failures.append(f"[{cid}] error.type={_error_type(result)!r}（官方invalid_request_error）")
        if not result.get("closed"):
            failures.append(f"[{cid}] 响应连接未关闭")
        _finish(title, f"AGDC2-178 {cid}；{_OFFICIAL}",
                "HTTP 400 invalid_request_error（temperature仅允许1）、无输出分片、连接关闭；不宣称账单已核对",
                failures, test_logger)

    def test_17_bill_interrupt_after_headers_official_400(self, api_client, test_logger):
        cid = "bill_interrupt_after_headers"
        title = "收到响应头即中断按官方400"
        failures: List[str] = []
        result = _run_interrupt(
            api_client, test_logger, title, _bill_payload(api_client), after_content=False,
        )
        _check_status(result, 400, cid, failures)
        if not result.get("closed"):
            failures.append(f"[{cid}] 收到响应头后未立即关闭连接")
        _finish(title, f"AGDC2-178 {cid}；{_OFFICIAL}",
                "HTTP 400并在响应头后关闭连接；不读取SSE、不宣称账单已核对",
                failures, test_logger)
