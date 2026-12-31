"""九天智算 AGDC2-198 官方行为复验套件（11 个失败场景）。

全部场景于 2026-12-23 使用 zhipu_official 直连实测：
- #34 stream="true"、#35 stream=1：Chat SSE HTTP 200 且收到 [DONE]。
- #36 stream=0：Chat 非流式 HTTP 200 且正文非空。
- #37 Messages stream=1：平台端点 /anthropic/v1/messages 返回 message_start/message_stop
  （官方直连路径为 /api/anthropic/v1/messages，平台网关未挂载该路径，2026-12-31 实测 404；
  同日平台复测 200 且 message_stop 正常，SSE 聚合补齐标准 text_delta/thinking_delta）。
- #42 空 content：HTTP 400、code=1213、提示未正常接收到 prompt 参数。
- #75 max_completion_tokens=131073：超上限仍 HTTP 200；与 max_tokens=50
  并存时 completion_tokens<=50，不固定 PM 示例中的具体 finish/数值。
- #67 reasoning_effort=medium/minimal：官方 2026-12-31 复验均 HTTP 400、code=1210、
  文案"该模型始终思考，不支持关闭思考；请使用 low、high 或 max。"；按官方响应码断言，
  文案语义校验兼容双方措辞；平台 minimal 实测 200 接受（与官方分歧，按 400 口径上报）。
- #44 Responses 无效 Token：HTTP 401；提示令牌无效/过期语义（官方"令牌已过期或验证
  不正确"、平台"无效的令牌"均可命中）；error.code 不强制（官方=401，平台缺失）。
- #39 缺 model、#40 model=null、#41 空 JSON：官方为 HTTP 200+包体 error(code=500)，
  按用户指定保留供应商标准 4xx+结构化错误作为预期，不跟随官方伪 200。

除 model 随运行配置注入外，请求保持原始结构，不注入采样参数，不添加 P0/P1，
不进 SPECIFIC_TEST。默认收集排除，仅显式 marker/文件/节点执行。全轮次
recorder 保存原始 JSON/SSE、HTTP、耗时和错误语义，专属 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_JTZS198_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_OFFICIAL = "智谱官方 2026-12-23 直连复核（zhipu_official）"
_INVALID_TOKEN = "definitely-invalid-token-agdc2-198"


def _case(cid: str, title: str, expect: str, endpoint: str = "chat") -> Dict[str, Any]:
    paths = {
        "chat": "/v1/chat/completions",
        "responses": "/v1/responses",
        "messages": "/anthropic/v1/messages",
    }
    return {"cid": cid, "title": title, "expect": expect,
            "endpoint": endpoint, "path": paths[endpoint]}


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": case["endpoint"],
        "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "finish": out.get("finish"),
            "done": out.get("done"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:400],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _headers(case: Dict[str, Any], api_client: ModelAPIClient,
             invalid_token: bool = False) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    key = _INVALID_TOKEN if invalid_token else api_client.api_key
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any], stream: bool,
          invalid_token: bool = False) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "done": False, "error": None, "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{case['path']}", json=payload,
            headers=_headers(case, api_client, invalid_token),
            timeout=api_client.timeout, stream=stream)
        out["status"] = response.status_code
        out["request_id"] = response.headers.get("x-request-id")
        out["text"] = response.text or ""
        out["elapsed"] = time.time() - started
        if not stream:
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["request_id"] = out["request_id"] or data.get("id")
                out["usage"] = data.get("usage") or {}
                out["error"] = data.get("error")
                if case["endpoint"] == "responses":
                    out["finish"] = data.get("status")
                else:
                    choices = data.get("choices") or []
                    if choices:
                        message = choices[0].get("message") or {}
                        out["content"] = str(message.get("content") or "")
                        out["reasoning"] = str(message.get("reasoning_content") or "")
                        out["finish"] = choices[0].get("finish_reason")
        else:
            for line in out["text"].splitlines():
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
                event = frame.get("type")
                if event == "message_stop":
                    out["done"] = True
                if isinstance(frame.get("usage"), dict):
                    out["usage"].update(frame["usage"])
                if event in ("content_block_start", "content_block_delta"):
                    block = frame.get("content_block") or {}
                    if block.get("type") == "text":
                        out["content"] += str(block.get("text") or "")
                    elif block.get("type") == "thinking":
                        out["reasoning"] += str(block.get("thinking") or "")
                    delta = frame.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        out["content"] += str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        out["reasoning"] += str(delta.get("thinking") or "")
                for choice in frame.get("choices") or []:
                    delta = choice.get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choice.get("finish_reason"):
                        out["finish"] = choice["finish_reason"]
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
        out["elapsed"] = time.time() - started
    if not stream:
        out["done"] = out["status"] == 200
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _JTZS198_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-198 {case['cid']}；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["endpoint"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-198 验证失败（软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _chat_payload(api_client: ModelAPIClient, content: str,
                  stream: Any = False) -> Dict[str, Any]:
    return {"model": api_client.model_name, "stream": stream,
            "messages": [{"role": "user", "content": content}]}


def _require_stream_success(result: Dict[str, Any], cid: str,
                            failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{cid}] HTTP {result.get('status')}（官方为 200）")
    if not result.get("done"):
        failures.append(f"[{cid}] 流式未正常结束")
    if not (result.get("content") or result.get("reasoning")):
        failures.append(f"[{cid}] 未收到有效流式内容")


def _require_nonstream_success(result: Dict[str, Any], cid: str,
                               failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"[{cid}] HTTP {result.get('status')}（官方为 200）")
    if not result.get("done"):
        failures.append(f"[{cid}] 响应未正常完成")
    if not (result.get("content") or "").strip():
        failures.append(f"[{cid}] 正文为空")


def _require_error(result: Dict[str, Any], cid: str, status: int,
                   code: Any, message_part: str,
                   failures: List[str]) -> None:
    if result.get("status") != status:
        failures.append(f"[{cid}] HTTP {result.get('status')}（应为 {status}）")
        return
    data = result.get("data") or {}
    error = data.get("error") or {}
    actual_code = error.get("code", data.get("code"))
    if actual_code != code:
        failures.append(f"[{cid}] error.code={actual_code!r}（应为 {code!r}）")
    message = str(error.get("message") or data.get("msg") or data.get("message") or "")
    if message_part not in message:
        failures.append(f"[{cid}] 错误信息应包含 {message_part!r}：{message[:400]!r}")


def _require_effort_values(result: Dict[str, Any], cid: str,
                           failures: List[str]) -> None:
    """#67 语义校验：提示需同时包含 low/high/max 三个允许值，分隔与措辞不限。"""
    if result.get("status") != 400:
        failures.append(f"[{cid}] HTTP {result.get('status')}（应为 400）")
        return
    data = result.get("data") or {}
    error = data.get("error") or {}
    actual_code = error.get("code", data.get("code"))
    if actual_code != "1210":
        failures.append(f"[{cid}] error.code={actual_code!r}（应为 '1210'）")
    message = str(error.get("message") or data.get("msg") or data.get("message") or "")
    missing = [value for value in ("low", "high", "max") if value not in message.lower()]
    if missing:
        failures.append(
            f"[{cid}] 错误信息应包含允许值 low/high/max（缺 {missing}）：{message[:400]!r}")


def _require_invalid_token(result: Dict[str, Any], cid: str,
                           failures: List[str]) -> None:
    """#44 语义校验：401 硬断言；文案官方/平台任一命中；code 不强制。"""
    if result.get("status") != 401:
        failures.append(f"[{cid}] HTTP {result.get('status')}（应为 401）")
        return
    data = result.get("data") or {}
    error = data.get("error") or {}
    actual_code = error.get("code", data.get("code"))
    if actual_code is not None and actual_code not in (401, "401"):
        failures.append(f"[{cid}] error.code={actual_code!r}（应为 401，允许缺失）")
    message = str(error.get("message") or data.get("msg") or data.get("message") or "")
    if ("令牌已过期或验证不正确" not in message) and ("无效的令牌" not in message):
        failures.append(
            f"[{cid}] 错误信息应为令牌无效/过期语义，实际：{message[:400]!r}")


def _require_supplier_4xx(result: Dict[str, Any], cid: str,
                          failures: List[str]) -> None:
    status = result.get("status")
    if not isinstance(status, int) or not 400 <= status < 500:
        failures.append(f"[{cid}] 按用户指定应保留供应商标准 4xx，实际={status}")
        return
    error = (result.get("data") or {}).get("error") or {}
    if not str(error.get("message") or "").strip():
        failures.append(f"[{cid}] 供应商 4xx 应有明确错误信息，实际={error!r}")


@pytest.mark.jtzs_agdc2_198
class TestJtzsAGDC2_198:
    """AGDC2-198：11 个失败场景的官方行为与指定预期复验。"""

    def test_01_stream_string_true(self, api_client, test_logger):
        case = _case("#34", "chat stream=字符串true 官方接受", "HTTP 200、Chat SSE 正常结束并收到 [DONE]")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#34 stream 字符串 true"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_payload(api_client, "hi", "true"), True)
        failures: List[str] = []
        _require_stream_success(result, "#34", failures)
        _finish(case, failures, test_logger)

    def test_02_stream_number_one(self, api_client, test_logger):
        case = _case("#35", "chat stream=1 官方接受", "HTTP 200、Chat SSE 正常结束并收到 [DONE]")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#35 stream 数字 1"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_payload(api_client, "hi", 1), True)
        failures: List[str] = []
        _require_stream_success(result, "#35", failures)
        _finish(case, failures, test_logger)

    def test_03_stream_zero(self, api_client, test_logger):
        case = _case("#36", "chat stream=0 官方接受", "HTTP 200、非流式正文非空")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#36 stream 数字 0"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_payload(api_client, "hi", 0), False)
        failures: List[str] = []
        _require_nonstream_success(result, "#36", failures)
        _finish(case, failures, test_logger)

    def test_04_messages_stream_one(self, api_client, test_logger):
        case = _case("#37", "messages stream=数字1 官方接受",
                     "HTTP 200、Anthropic Messages 流式收到 message_start 和 message_stop", "messages")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#37 Messages stream 数字 1"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_payload(api_client, "Hello, ZHIPU", 1), True)
        failures: List[str] = []
        _require_stream_success(result, "#37", failures)
        _finish(case, failures, test_logger)

    def test_05_empty_content_rejected(self, api_client, test_logger):
        case = _case("#42", "messages[0].content 空字符串按官方拒绝",
                     "HTTP 400、code=1213、错误含义为未正常接收到 prompt 参数")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#42 content 空字符串"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, _chat_payload(api_client, ""), False)
        failures: List[str] = []
        _require_error(result, "#42", 400, "1213", "未正常接收到prompt参数", failures)
        _finish(case, failures, test_logger)

    def test_06_over_max_completion_tokens(self, api_client, test_logger):
        case = _case("#75", "max_completion_tokens=131073 超上限仍接受",
                     "超上限 HTTP 200 正常出话；与 max_tokens=50 并存时 completion_tokens<=50")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        failures: List[str] = []
        _CURRENT_SCENE = "#75 max_completion_tokens 超上限"
        _CURRENT_LOGGER = test_logger
        payload = _chat_payload(api_client, "hi, one word answer")
        payload["max_completion_tokens"] = 131073
        first = _post(api_client, case, payload, False)
        _require_nonstream_success(first, "#75 超上限", failures)
        _CURRENT_SCENE = "#75 超上限与 max_tokens=50 并存"
        second_payload = copy.deepcopy(payload)
        second_payload["max_tokens"] = 50
        second = _post(api_client, case, second_payload, False)
        if second.get("status") != 200:
            failures.append(f"[#75 max_tokens=50] HTTP {second.get('status')}（应为 200）")
        usage = second.get("usage") or {}
        completion = usage.get("completion_tokens")
        if not isinstance(completion, int) or isinstance(completion, bool) or completion <= 0 or completion > 50:
            failures.append(f"[#75 max_tokens=50] completion_tokens 应为 1..50，实际={completion!r}")
        _finish(case, failures, test_logger)

    def test_07_reasoning_effort_medium_rejected(self, api_client, test_logger):
        case = _case("#67", "reasoning_effort=medium 按官方拒绝",
                     "HTTP 400、code=1210、错误提示仅允许 low/high/max")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        failures: List[str] = []
        for effort in ("medium", "minimal"):
            _CURRENT_SCENE = f"#67 reasoning_effort={effort}"
            _CURRENT_LOGGER = test_logger
            payload = _chat_payload(api_client, "hi, one word answer")
            payload["reasoning_effort"] = effort
            result = _post(api_client, case, payload, False)
            _require_effort_values(result, f"#67 {effort}", failures)
        _finish(case, failures, test_logger)

    def test_08_missing_model_supplier_4xx(self, api_client, test_logger):
        case = _case("#39", "缺失 model 保留供应商标准 4xx",
                     "官方为 200+error.code=500；按用户指定保留供应商标准 4xx 和明确错误信息")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#39 缺失 model"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, {"messages": [{"role": "user", "content": "hi"}]}, False)
        failures: List[str] = []
        _require_supplier_4xx(result, "#39", failures)
        _finish(case, failures, test_logger)

    def test_09_null_model_supplier_4xx(self, api_client, test_logger):
        case = _case("#40", "model=null 保留供应商标准 4xx",
                     "官方为 200+error.code=500；按用户指定保留供应商标准 4xx 和明确错误信息")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#40 model=null"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, {"model": None, "messages": [{"role": "user", "content": "hi"}]}, False)
        failures: List[str] = []
        _require_supplier_4xx(result, "#40", failures)
        _finish(case, failures, test_logger)

    def test_10_empty_json_supplier_4xx(self, api_client, test_logger):
        case = _case("#41", "空 JSON 请求体保留供应商标准 4xx",
                     "官方为 200+error.code=500；按用户指定保留供应商标准 4xx 和明确错误信息")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#41 空 JSON"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, {}, False)
        failures: List[str] = []
        _require_supplier_4xx(result, "#41", failures)
        _finish(case, failures, test_logger)

    def test_11_responses_invalid_token(self, api_client, test_logger):
        case = _case("#44", "Responses 无效 Token 按官方 401 拒绝",
                     "HTTP 401；提示令牌无效/过期语义（官方与平台文案均可）；code 不强制", "responses")
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "#44 Responses 无效 Token"
        _CURRENT_LOGGER = test_logger
        result = _post(api_client, case, {"model": api_client.model_name, "input": "hi"}, False,
                       invalid_token=True)
        failures: List[str] = []
        _require_invalid_token(result, "#44", failures)
        _finish(case, failures, test_logger)
