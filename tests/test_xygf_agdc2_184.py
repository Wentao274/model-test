"""象元工坊 AGDC2-184 function name 入口校验套件（14 节点）。

客户原始问题：Kimi 官方拒绝非法函数名，而我方返回 200 或在 required 场景
落入 decode 500。按产品经理无冲突的补充口径实现：
- 字母开头，仅允许 [A-Za-z0-9_-]，长度不得超过 128 字符；
- 10/128 字符及 get_weather/get-weather 合法名保持 HTTP 200；
- 129/1000 字符返回 400 + invalid_request_error，文案包含
  function name too long (max 128)；
- 9abc、_xxx、get@weather、get.weather、获取天气返回 400 +
  invalid_request_error，并包含官方格式说明；
- auto 与 required 都必须在模型/decode 前拒绝，禁止 500；
- legacy functions[] 仅在明确支持时执行同规则验证；明确不支持时 SKIP，
  其他异常不视为不支持。

所有 tools 请求保留客户原始 max_completion_tokens=8、strict=true、
additionalProperties=false 和 parameters 结构，model 由运行环境注入。
仅使用非流式 Chat Completions，不扩展 Anthropic 或未提供的采样参数。
不添加 P0/P1 marker；整模块不参与全局采样覆盖。

全轮次 recorder 保存请求、完整原始响应、HTTP、耗时、预期及失败原因，
由 base/xygf_agdc2_184_html_report.py 生成专属 HTML+Markdown。
默认收集排除，仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_XYG184_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/chat/completions"
_TOO_LONG_MESSAGE = "function name too long (max 128)"
_INVALID_NAME_MESSAGE = (
    "function name is invalid, must start with a letter and can contain letters, "
    "numbers, underscores, and dashes"
)


def _function(name: str) -> Dict[str, Any]:
    return {
        "name": name,
        "description": "Return a short value",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
            "additionalProperties": False,
        },
    }


def _payload(name: str, tool_choice: str = "auto") -> Dict[str, Any]:
    return {
        "messages": [{"role": "user", "content": "只回复 OK"}],
        "max_completion_tokens": 8,
        "tools": [{"type": "function", "function": _function(name)}],
        "tool_choice": tool_choice,
    }


def _legacy_payload(name: str) -> Dict[str, Any]:
    return {
        "messages": [{"role": "user", "content": "只回复 OK"}],
        "max_completion_tokens": 8,
        "functions": [_function(name)],
        "tool_choice": "auto",
    }


def _spec(cid: str, title: str, payload: Dict[str, Any], status: int,
          error_message: str = "") -> Dict[str, Any]:
    if status == 200:
        expect = "HTTP 200；返回正常 Chat Completions 响应"
    else:
        expect = f"HTTP 400 + invalid_request_error；文案包含 {error_message}"
    return {
        "cid": cid,
        "rule": "AGDC2-184 function name 入口校验官方对齐",
        "title": title,
        "payload": payload,
        "expect": expect,
        "status": status,
        "error_message": error_message,
        "endpoint": "chat",
        "path": _PATH,
        "observations": [],
    }


_CASES = [
    _spec("X01", "客户原始请求：129 个 a 应入口 400",
          _payload("a" * 129), 400, _TOO_LONG_MESSAGE),
    _spec("X02", "1000 个 a 超过长度上限应入口 400",
          _payload("a" * 1000), 400, _TOO_LONG_MESSAGE),
    _spec("X03", "10 个 a 合法名称应保持 200",
          _payload("a" * 10), 200),
    _spec("X04", "128 个 a 为合法长度边界应保持 200",
          _payload("a" * 128), 200),
    _spec("X05", "数字开头 9abc 应入口 400",
          _payload("9abc"), 400, _INVALID_NAME_MESSAGE),
    _spec("X06", "非法字符 get@weather 应入口 400",
          _payload("get@weather"), 400, _INVALID_NAME_MESSAGE),
    _spec("X07", "非法点号 get.weather 应入口 400",
          _payload("get.weather"), 400, _INVALID_NAME_MESSAGE),
    _spec("X08", "中文函数名获取天气应入口 400",
          _payload("获取天气"), 400, _INVALID_NAME_MESSAGE),
    _spec("X09", "下划线开头 _xxx 默认按官 key 入口 400",
          _payload("_xxx"), 400, _INVALID_NAME_MESSAGE),
    _spec("X10", "required + 数字开头应在入口 400 而非 decode 500",
          _payload("9abc", tool_choice="required"), 400, _INVALID_NAME_MESSAGE),
    _spec("X11", "required + 129 个 a 应在入口 400 而非 decode 500",
          _payload("a" * 129, tool_choice="required"), 400, _TOO_LONG_MESSAGE),
    _spec("X12", "get_weather 含下划线合法名称应保持 200",
          _payload("get_weather"), 200),
    _spec("X13", "get-weather 含中划线合法名称应保持 200",
          _payload("get-weather"), 200),
]
assert len(_CASES) == 13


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
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "stream": False,
            "finish": out.get("finish"),
            "done": out.get("status") is not None,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers),
            "content_type": content_type,
            "request_id": request_id,
            "error": out.get("error"),
            "error_type": out.get("error_type"),
            "error_message": out.get("error_message"),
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
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": False, "scene": _CURRENT_SCENE},
    )
    started = time.time()
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=False,
        )
        text = response.text or ""
        status = response.status_code
        response_headers = dict(response.headers)
    except requests.RequestException as exc:
        out = {
            "status": None, "headers": {}, "text": str(exc), "json": None,
            "usage": {}, "content": "", "reasoning": "", "finish": None,
            "error_type": "", "error_message": "",
            "elapsed": time.time() - started, "error": str(exc),
        }
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "error_type": "", "error_message": "",
        "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        error = data.get("error") or {}
        if isinstance(error, dict):
            out["error_type"] = str(error.get("type") or "")
            out["error_message"] = str(error.get("message") or "")
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], scene: Optional[str] = None) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = scene or f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    body = copy.deepcopy(payload)
    body["model"] = api_client.model_name
    return _post(api_client, case, body)


def _finish(case: Dict[str, Any], failures: List[str], test_logger,
            skip_reason: str = "") -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    verdict = "SKIP" if skip_reason else ("PASS" if not failures else "FAIL")
    observations = list(case.get("observations") or [])
    if skip_reason:
        observations.append(skip_reason)
    _XYG184_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": case["path"], "expect": case["expect"],
        "verdict": verdict, "failures": failures, "observations": observations,
        "rounds": rounds, "endpoint": "chat",
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if skip_reason:
        pytest.skip(skip_reason)
    if failures:
        test_logger.info("AGDC2-184 断言失败 %s 项:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _check_result(case: Dict[str, Any], result: Dict[str, Any],
                  failures: List[str]) -> None:
    cid = case["cid"]
    expected_status = case["status"]
    if result["status"] != expected_status:
        failures.append(f"[{cid}] HTTP {result['status']}（应 {expected_status}）")
        return
    data = result.get("json")
    if not isinstance(data, dict):
        failures.append(f"[{cid}] 响应不是 JSON 对象")
        return
    if expected_status == 200:
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            failures.append(f"[{cid}] HTTP 200 但 choices 为空或首项不是对象")
        return
    error = data.get("error") or {}
    if not isinstance(error, dict) or error.get("type") != "invalid_request_error":
        failures.append(f"[{cid}] error.type={result.get('error_type')!r}（应 invalid_request_error）")
    expected_message = case["error_message"]
    actual_message = result.get("error_message") or ""
    if expected_message not in actual_message:
        failures.append(f"[{cid}] 错误文案不符合预期：应包含 {expected_message!r}，实际={actual_message!r}")


def _legacy_unsupported(result: Dict[str, Any]) -> bool:
    if result.get("status") not in (400, 404, 405, 422):
        return False
    message = (result.get("error_message") or result.get("text") or "").lower()
    markers = (
        "unknown", "unsupported", "not support", "unrecognized",
        "additional propert", "extra field", "unknown field", "不支持", "未支持", "未知字段",
    )
    return "function" in message and any(marker in message for marker in markers)


@pytest.mark.xygf_agdc2_184
class TestXygfAGDC2_184:
    """AGDC2-184：函数名长度、字符集、入口及 legacy 兼容校验。"""

    @pytest.mark.parametrize("case", _CASES, ids=[case["cid"] for case in _CASES])
    def test_01_tools_function_name_validation(self, api_client, test_logger, case):
        result = _run(api_client, test_logger, case, case["payload"])
        failures: List[str] = []
        _check_result(case, result, failures)
        _finish(case, failures, test_logger)

    def test_02_legacy_functions_validation_if_supported(self, api_client, test_logger):
        valid_case = _spec(
            "X14", "legacy functions[] 合法名能力探测",
            _legacy_payload("get_weather"), 200,
        )
        invalid_case = _spec(
            "X14", "legacy functions[] 若支持则 129 个 a 应入口 400",
            _legacy_payload("a" * 129), 400, _TOO_LONG_MESSAGE,
        )
        invalid_case["expect"] = (
            "若支持 legacy functions[]：合法名 200，129 个 a 返回 400 + "
            "invalid_request_error + function name too long (max 128)；明确不支持时 SKIP"
        )
        valid = _run(
            api_client, test_logger, valid_case, valid_case["payload"],
            scene="X14 legacy functions[] 合法名能力探测",
        )
        if _legacy_unsupported(valid):
            _finish(
                invalid_case, [], test_logger,
                skip_reason="服务明确不支持 legacy functions[]，按 PM 条件不强制新增支持",
            )
            return
        failures: List[str] = []
        _check_result(valid_case, valid, failures)
        if failures:
            _finish(invalid_case, failures, test_logger)
            return
        invalid = _run(
            api_client, test_logger, invalid_case, invalid_case["payload"],
            scene="X14 legacy functions[] 129 个 a 入口校验",
        )
        _check_result(invalid_case, invalid, failures)
        _finish(invalid_case, failures, test_logger)
