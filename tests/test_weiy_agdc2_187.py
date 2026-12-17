"""唯元 AGDC2-187 required 工具调用与函数名整改套件（25 用例）。

来源：客户提供的三类问题、产品经理口径及 image1/image2 截图。
仅使用非流式 Chat 请求，model 由运行环境注入，不注入采样参数或 auto 对照。

用例矩阵：
- W01-W09 多轮工具历史预算 16/32/48/64/96/128/192/256/512，均要求
  HTTP 200；W01/W02（16/32）另按 PM 预算不足口径要求 finish_reason=length
  且 tool_calls 缺失或为 null，其他预算不限制 finish 或工具调用内容。
- W10/W11 为 assistant 带 reasoning_content 的同构历史，分别覆盖 32/96；
  W10 同样要求 length+tool_calls 缺失或为 null，W11 仅要求 200。
- W12 strict:true 按 image1 官 key 实测要求 HTTP 200+finish_reason=length；
  W13 无 parameters、W14 parameters={}、W15 anyOf、W16 get-weather 均仅要求 200。
- W17-W21 非法名称 get.weather、获取天气、9abc、get@weather、129 个 a，
  均要求 400+invalid_request_error，并包含官方非法函数名文案。
- W22-W25 合法名称 10 个 a、128 个 a、get_weather、get-weather，均仅要求
  HTTP 200，不额外限制工具调用内容。

报告：全轮次 recorder 保存请求、响应摘要、完整原始响应、HTTP 和耗时，
由 base/weiy_agdc2_187_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import copy
import json
import time
from typing import Any, Dict, List

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_WEIY187_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_INVALID_NAME_MESSAGE = (
    "function name is invalid, must start with a letter and can contain letters, "
    "numbers, underscores, and dashes"
)


# ---------------------------------------------------------------- 请求构造


def _standard_parameters() -> Dict[str, Any]:
    return {"type": "object", "properties": {"city": {"type": "string"}},
            "required": ["city"]}


def _tool(name: str, variant: str = "standard") -> Dict[str, Any]:
    function: Dict[str, Any] = {"name": name, "description": "测试工具"}
    if variant != "no_parameters":
        function["parameters"] = _standard_parameters()
    if variant == "empty_parameters":
        function["parameters"] = {}
    elif variant == "anyOf":
        function["parameters"] = {
            "type": "object",
            "anyOf": [
                {"properties": {"city": {"type": "string"}}},
                {"properties": {"province": {"type": "string"}}},
            ],
        }
    elif variant == "strict":
        function["strict"] = True
    return {"type": "function", "function": function}


def _single_tool_payload(name: str, variant: str = "standard") -> Dict[str, Any]:
    return {
        "messages": [{"role": "user", "content": "北京今天天气怎么样？"}],
        "tools": [_tool(name, variant)],
        "tool_choice": "required",
        "max_completion_tokens": 32,
    }


def _multi_history_payload(budget: int, with_reasoning: bool = False) -> Dict[str, Any]:
    assistant: Dict[str, Any] = {
        "role": "assistant", "content": "",
        "tool_calls": [{"id": "c1", "type": "function", "function": {
            "name": "get_weather", "arguments": '{"city":"北京"}'}}],
    }
    if with_reasoning:
        assistant["reasoning_content"] = "我先查询北京天气，再回答后续城市。"
    return {
        "messages": [
            {"role": "user", "content": "天气怎么样"},
            assistant,
            {"role": "tool", "tool_call_id": "c1", "content": "晴"},
            {"role": "user", "content": "上海呢"},
        ],
        "tools": [{"type": "function", "function": {
            "name": "get_weather", "description": "测试工具",
            "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}],
        "tool_choice": "required",
        "max_completion_tokens": budget,
    }


def _spec(cid: str, rule: str, title: str, payload: Dict[str, Any],
          expect: str, status: int = 200, finish: str = "",
          tool_calls_none: bool = False, error_type: str = "",
          error_message: str = "") -> Dict[str, Any]:
    return {
        "cid": cid, "rule": rule, "title": title, "payload": payload,
        "expect": expect, "status": status, "finish": finish,
        "tool_calls_none": tool_calls_none, "error_type": error_type,
        "error_message": error_message,
    }


_MULTI_CASES = [
    _spec(
        f"W{index:02d}", "条目1 required + 多轮工具历史",
        f"多轮历史预算 {budget} 应正常返回",
        _multi_history_payload(budget),
        ("HTTP 200；预算不足时 finish_reason=length 且 tool_calls 缺失或为 null"
         if budget in (16, 32) else "HTTP 200（不限制 finish 或工具调用内容）"),
        finish="length" if budget in (16, 32) else "",
        tool_calls_none=budget in (16, 32),
    )
    for index, budget in enumerate((16, 32, 48, 64, 96, 128, 192, 256, 512), 1)
]
_MULTI_CASES.extend([
    _spec("W10", "条目1 required + assistant reasoning_content",
          "带推理历史预算 32 应 length 且无完整工具调用",
          _multi_history_payload(32, with_reasoning=True),
          "HTTP 200；finish_reason=length 且 tool_calls 缺失或为 null",
          finish="length", tool_calls_none=True),
    _spec("W11", "条目1 required + assistant reasoning_content",
          "带推理历史预算 96 应正常返回",
          _multi_history_payload(96, with_reasoning=True),
          "HTTP 200（不限制 finish 或工具调用内容）"),
])
_SCHEMA_CASES = [
    _spec("W12", "条目2 strict:true / image1", "strict:true 预算 32 应对齐官 key length",
          _single_tool_payload("get_weather", "strict"),
          "HTTP 200 + finish_reason=length（image1 官 key 行为）",
          finish="length"),
    _spec("W13", "条目2 无 parameters", "省略 parameters 应正常返回",
          _single_tool_payload("get_weather", "no_parameters"), "HTTP 200"),
    _spec("W14", "条目2 parameters 空对象", "parameters={} 应正常返回",
          _single_tool_payload("get_weather", "empty_parameters"), "HTTP 200"),
    _spec("W15", "条目2 anyOf Schema", "anyOf 嵌套 Schema 应正常返回",
          _single_tool_payload("get_weather", "anyOf"), "HTTP 200"),
    _spec("W16", "条目2 连字符函数名", "get-weather 为合法名称应返回 200",
          _single_tool_payload("get-weather"), "HTTP 200"),
]
_INVALID_NAME_CASES = [
    _spec(cid, "条目3 非法函数名入口校验", title,
          _single_tool_payload(name),
          "HTTP 400 + invalid_request_error + 官方非法函数名文案",
          status=400, error_type="invalid_request_error",
          error_message=_INVALID_NAME_MESSAGE)
    for cid, title, name in [
        ("W17", "含点 get.weather 应入口 400", "get.weather"),
        ("W18", "中文函数名应入口 400", "获取天气"),
        ("W19", "数字开头 9abc 应入口 400", "9abc"),
        ("W20", "非法字符 get@weather 应入口 400", "get@weather"),
        ("W21", "129 个 a 超过 128 字符应入口 400", "a" * 129),
    ]
]
_LEGAL_NAME_CASES = [
    _spec(cid, "条目3 合法函数名边界", title,
          _single_tool_payload(name), "HTTP 200（合法名称，不限制工具调用内容）")
    for cid, title, name in [
        ("W22", "10 个 a 纯字母名称应 200", "a" * 10),
        ("W23", "128 个 a 为长度边界合法名称", "a" * 128),
        ("W24", "get_weather 下划线名称应 200", "get_weather"),
        ("W25", "get-weather 连字符名称应 200", "get-weather"),
    ]
]


# ---------------------------------------------------------------- 请求与录制


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": "chat",
        "path": case["path"], "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") is not None,
            "usage": out.get("usage"), "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "tool_calls_present": out.get("tool_calls_present"),
            "tool_calls": out.get("tool_calls"),
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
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
        out = {"status": None, "headers": {}, "text": str(exc), "usage": {},
               "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "elapsed": time.time() - started, "error": None,
        "tool_calls_present": False, "tool_calls": None,
        "error_type": "", "error_message": "",
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
            out["tool_calls_present"] = "tool_calls" in message
            out["tool_calls"] = message.get("tool_calls")
        error = data.get("error")
        if isinstance(error, dict):
            out["error_type"] = str(error.get("type") or "")
            out["error_message"] = str(error.get("message") or "")
        elif error:
            out["error_message"] = str(error)
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _WEIY187_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds, "endpoint": "chat",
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


def _run_spec(api_client: ModelAPIClient, test_logger,
              spec: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = {"cid": spec["cid"], "path": "/v1/chat/completions",
            "rule": spec["rule"], "title": spec["title"],
            "expect": spec["expect"]}
    _CURRENT_SCENE = f"{spec['cid']} {spec['title']}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(spec["payload"])
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload)
    failures: List[str] = []
    if result["status"] != spec["status"]:
        failures.append(f"[{spec['cid']}] HTTP {result['status']}（应 {spec['status']}），"
                        f"响应截400={result['text'][:400]!r}")
    if spec["finish"] and result["finish"] != spec["finish"]:
        failures.append(f"[{spec['cid']}] finish_reason={result['finish']!r}"
                        f"（应 {spec['finish']!r}）")
    if spec["tool_calls_none"] and result["tool_calls"] is not None:
        # 字段缺失或显式 tool_calls: null 均视为未形成完整工具调用。
        failures.append(
            f"[{spec['cid']}] 预算不足时不应形成完整工具调用，"
            f"实际 present={result['tool_calls_present']}, value={result['tool_calls']!r}")
    if spec["error_type"] and result["error_type"] != spec["error_type"]:
        failures.append(f"[{spec['cid']}] error.type={result['error_type']!r}"
                        f"（应 {spec['error_type']!r}）")
    if (spec["error_message"]
            and spec["error_message"].lower() not in result["error_message"].lower()):
        failures.append(f"[{spec['cid']}] 错误信息未含官方文案：{result['error_message'][:500]!r}")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.weiy_agdc2_187
class TestWeiyAGDC2_187:
    """AGDC2-187：required 历史/Schema 与函数名边界共 25 用例。"""

    @pytest.mark.parametrize("spec", _MULTI_CASES, ids=lambda item: item["cid"])
    def test_multi_turn_required_budget(self, spec, api_client, test_logger):
        _run_spec(api_client, test_logger, spec)

    @pytest.mark.parametrize("spec", _SCHEMA_CASES, ids=lambda item: item["cid"])
    def test_required_schema_variants(self, spec, api_client, test_logger):
        _run_spec(api_client, test_logger, spec)

    @pytest.mark.parametrize("spec", _INVALID_NAME_CASES, ids=lambda item: item["cid"])
    def test_invalid_function_name_rejected_at_gateway(self, spec, api_client, test_logger):
        _run_spec(api_client, test_logger, spec)

    @pytest.mark.parametrize("spec", _LEGAL_NAME_CASES, ids=lambda item: item["cid"])
    def test_legal_function_name_accepted(self, spec, api_client, test_logger):
        _run_spec(api_client, test_logger, spec)
