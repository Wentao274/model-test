"""清昴 AGDC2-229 GLM-5.3 渠道验收复验（26 用例，112 轮）。

按用户提供的 2026-12-24 报告及 rt35 补测口径编写，不自动调用官方接口。
所有条目均按官方行为硬断言；一个用例只归属一个条目，一个条目可拆多个场景。
条目 1/4/5 通过 10 连发覆盖集群漂移，其余场景按原报告采样数复验。

1. Chat max_tokens=0：10/10 均 400+1210，错误含义须包含 max_tokens、
   超出范围及上限 131072，确保状态码、错误代码和含义均与官方一致。
2. Messages（/anthropic/v1/messages）max_tokens=0/131073 均 400+1210，
   null 宽容 200；逐值独立用例。
3. Chat max_completion_tokens=0：按官方 200，不接受两形态 400。
4. Responses max_output_tokens=131073：10/10 均 400。
5. Responses reasoning.effort=minimal：10/10 均 400，不得静默置空。
6. clear_thinking 缺省/true 的 prompt_tokens 等于同用例剥离基线；false 保留且
   三轮计量一致并大于基线。基线及每个场景独立构造，不共享上一轮缓存判据。
7. audio_url 非法输入：内存构造非法 Base64 data URL，400+1214；文案参数级，
   不含 worker/failed to start 等实现细节，且六轮错误消息归一一致。
8. 大写 GLM-5.3 与小写 glm-5.3：Chat/Messages/Responses 各 3 轮均 200，
   且响应 model 回显小写 glm-5.3；大小写及协议均分别独立用例。
9. file_data：按官方纯文本模型口径 400，禁止 200 静默剥离文件内容；
   三轮错误文案不得含 worker/failed to start，且错误消息归一一致。
10. Chat mct=0 已由条目 3 覆盖，不重复执行；Messages max_tokens=true（按 1）、
    Responses max_output_tokens=null 均按官方宽容 200，分别独立用例。
11. top_p=0/1.1/-0.5 与 temperature=-0.1/1.5 均按官方放行 200。

默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；请求保持原参数，不注入采样覆盖；
全轮次生成专属 HTML+Markdown，报告标题包含 AGDC2-229 与条目编号。
"""

import base64
import copy
import json
import time
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_QA229_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {
    "chat": "/v1/chat/completions",
    "messages": "/anthropic/v1/messages",
    "responses": "/v1/responses",
}
_REASONING_HISTORY = (
    "这是一段用于验证历史思考剥离保留语义与集群一致性的固定推理文本内容。"
    + "补充" * 20
)[:43]


def _repeat(payload: Dict[str, Any], rounds: int) -> List[Dict[str, Any]]:
    return [copy.deepcopy(payload) for _ in range(rounds)]


def _chat_payload(api_client: ModelAPIClient, **fields: Any) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "你好"}],
    }
    payload.update(fields)
    return payload


def _messages_payload(api_client: ModelAPIClient, max_tokens: Any) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": "你好"}],
    }


def _responses_payload(api_client: ModelAPIClient, **fields: Any) -> Dict[str, Any]:
    payload = {"model": api_client.model_name, "input": "你好"}
    payload.update(fields)
    return payload


def _build_pdf() -> bytes:
    stream = b"BT /F1 24 Tf 72 720 Td (ORANGE-7412) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
         b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"),
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF".encode("ascii")
    )
    return bytes(pdf)


def _file_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    data_url = "data:application/pdf;base64," + base64.b64encode(_build_pdf()).decode("ascii")
    return _chat_payload(api_client, messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "请读出文件中的标识。"},
            {"type": "file", "file": {"file_data": data_url, "filename": "orange.pdf"}},
        ],
    }])


def _audio_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return _chat_payload(api_client, messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "请识别这段音频。"},
            {"type": "audio_url", "audio_url": {
                "url": "data:audio/mp3;base64,not-valid-audio"}},
        ],
    }])


def _clear_payload(api_client: ModelAPIClient, mode: str) -> Dict[str, Any]:
    assistant: Dict[str, Any] = {
        "role": "assistant",
        "content": "鸡有 23 只，兔有 12 只。",
    }
    if mode != "baseline":
        assistant["reasoning_content"] = _REASONING_HISTORY
    payload = _chat_payload(api_client, messages=[
        {"role": "user", "content": "笼中有鸡和兔，共 35 个头、94 只脚，分别多少只？"},
        assistant,
        {"role": "user", "content": "请只回复 OK"},
    ])
    if mode in {"true", "false"}:
        payload["chat_template_kwargs"] = {"clear_thinking": mode == "true"}
    return payload


def _url(api_client: ModelAPIClient, protocol: str) -> str:
    path = _PATHS[protocol]
    if path.startswith("/anthropic/"):
        return f"{api_client.base_url.rstrip('/')}{path}"
    return f"{api_client.api_prefix}/{path.removeprefix('/v1/')}"


def _headers(api_client: ModelAPIClient, protocol: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if protocol == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _response_content(protocol: str, data: Dict[str, Any]) -> str:
    if protocol == "chat":
        choices = data.get("choices") or []
        if choices:
            content = (choices[0].get("message") or {}).get("content")
            return content if isinstance(content, str) else ""
    elif protocol == "responses":
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        parts = []
        for item in data.get("output") or []:
            for block in (item or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    parts.append(str(block.get("text") or ""))
        return "".join(parts)
    else:
        return "".join(
            str(block.get("text") or "") for block in data.get("content") or []
            if isinstance(block, dict) and block.get("type") == "text")


def _post(api_client: ModelAPIClient, protocol: str,
          payload: Dict[str, Any]) -> Dict[str, Any]:
    log_messages = payload.get("messages") or payload.get("input") or []
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": _PATHS[protocol], "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "content": "", "finish": None,
        "error": None, "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            _url(api_client, protocol), json=payload,
            headers=_headers(api_client, protocol),
            timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id"))
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = out["request_id"] or data.get("request_id") or data.get("id")
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            out["content"] = _response_content(protocol, data)
            if protocol == "responses":
                out["finish"] = data.get("status")
            elif protocol == "messages":
                out["finish"] = data.get("stop_reason")
            else:
                choices = data.get("choices") or []
                out["finish"] = (choices[0] or {}).get("finish_reason") if choices else None
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": protocol,
        "path": _PATHS[protocol],
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "headers": {
                key: value for key, value in (out.get("headers") or {}).items()
                if str(key).lower().startswith("msh-")
            },
            "usage": out.get("usage") or {},
            "finish": out.get("finish"),
            "content": (out.get("content") or "")[:600],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _error_info(data: Optional[Dict[str, Any]]) -> Tuple[Any, str]:
    if not isinstance(data, dict):
        return None, ""
    error = data.get("error")
    if isinstance(error, dict):
        return error.get("code", data.get("code")), str(error.get("message") or "")
    return data.get("code"), str(data.get("message") or error or "")


def _validate(result: Dict[str, Any], protocol: str, expected_status: int,
              failures: List[str], expected_code: Optional[Any] = None,
              message_terms: Tuple[str, ...] = (), forbid_worker: bool = False,
              expected_output_tokens: Optional[int] = None,
              expected_model: Optional[str] = None) -> None:
    if result.get("status") != expected_status:
        failures.append(f"HTTP {result.get('status')}（应 {expected_status}），响应={result.get('text', '')[:400]!r}")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("响应不是合法 JSON 对象")
        return
    code, message = _error_info(data)
    if expected_status == 200:
        if data.get("error"):
            failures.append(f"HTTP 200 但返回 error：{data['error']!r}")
        if protocol == "chat" and not data.get("choices"):
            failures.append("HTTP 200 但 choices 为空")
        elif protocol == "messages" and not data.get("content"):
            failures.append("HTTP 200 但 Messages content 为空")
        elif protocol == "responses" and not (
                data.get("output") or isinstance(data.get("output_text"), str)
                or data.get("status") in {"completed", "incomplete"}):
            failures.append("HTTP 200 但 Responses 缺少有效输出")
        if expected_output_tokens is not None:
            usage = data.get("usage") or {}
            actual = usage.get("output_tokens", usage.get("completion_tokens"))
            if actual != expected_output_tokens:
                failures.append(f"输出 token={actual!r}（应 {expected_output_tokens}）")
        if expected_model is not None and data.get("model") != expected_model:
            failures.append(f"响应 model={data.get('model')!r}（应回显 {expected_model}）")
        return
    if expected_code is not None and str(code) != str(expected_code):
        failures.append(f"错误码={code!r}（应 {expected_code}）")
    lowered = message.lower()
    for term in message_terms:
        if term.lower() not in lowered:
            failures.append(f"错误消息缺少 {term!r}：{message!r}")
    if forbid_worker and any(
            marker in lowered for marker in ("decode worker", "prefill worker", "failed to start")):
        failures.append(f"错误消息泄露推理栈实现细节：{message!r}")


def _case(cid: str, item: int, title: str, protocol: str,
          expect: str, rounds: int) -> Dict[str, Any]:
    return {
        "cid": cid, "item": item,
        "title": f"[AGDC2-229][条目{item}] {title}",
        "ref": f"AGDC2-229 条目{item}；清昴 2026-12-24 报告与 rt35 补测官方口径",
        "expect": expect, "protocol": protocol, "path": _PATHS[protocol],
        "expected_rounds": rounds,
    }


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _QA229_RECORDER.append({
        "cid": case["cid"], "item": case["item"], "title": case["title"],
        "ref": case["ref"], "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["protocol"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-229 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _execute(case: Dict[str, Any], api_client: ModelAPIClient, test_logger,
             payloads: List[Dict[str, Any]], expected_status: int,
             expected_code: Optional[Any] = None,
             message_terms: Tuple[str, ...] = (), forbid_worker: bool = False,
             expected_output_tokens: Optional[int] = None,
             uniform_error_message: bool = False,
             expected_model: Optional[str] = None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    error_messages: List[str] = []
    for index, payload in enumerate(payloads, 1):
        _CURRENT_SCENE = f"{case['cid']} 第 {index}/{case['expected_rounds']} 轮"
        result = _post(api_client, case["protocol"], payload)
        before = len(failures)
        _validate(result, case["protocol"], expected_status, failures,
                  expected_code, message_terms, forbid_worker, expected_output_tokens,
                  expected_model)
        if uniform_error_message and result.get("status") != 200:
            _, error_message = _error_info(result.get("data"))
            error_messages.append(" ".join(error_message.split()))
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = round_failures
    if uniform_error_message and len(set(error_messages)) > 1:
        split_failure = f"错误文案在集群间未归一：{error_messages!r}"
        failures.append(split_failure)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL"
        _PENDING_ROUNDS[-1].setdefault("failures", []).append(split_failure)
    _finish(case, failures, test_logger)


def _prompt_tokens(result: Dict[str, Any], failures: List[str]) -> Optional[int]:
    _validate(result, "chat", 200, failures)
    usage = result.get("usage") or {}
    value = usage.get("prompt_tokens")
    if isinstance(value, bool) or not isinstance(value, int):
        failures.append(f"prompt_tokens 不是整数：{value!r}")
        return None
    return value


def _execute_clear(case: Dict[str, Any], api_client: ModelAPIClient,
                   test_logger, mode: str) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    _CURRENT_SCENE = f"{case['cid']} 同用例剥离基线"
    before = len(failures)
    baseline_result = _post(api_client, "chat", _clear_payload(api_client, "baseline"))
    baseline = _prompt_tokens(baseline_result, failures)
    baseline_failures = failures[before:]
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if baseline_failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(baseline_failures)
    prompts = []
    for index in range(1, 4):
        _CURRENT_SCENE = f"{case['cid']} 场景第 {index}/3 轮"
        result = _post(api_client, "chat", _clear_payload(api_client, mode))
        before = len(failures)
        value = _prompt_tokens(result, failures)
        if value is not None:
            prompts.append(value)
        if baseline is not None and value is not None:
            if mode in {"default", "true"} and value != baseline:
                failures.append(
                    f"clear_thinking={mode} prompt_tokens={value}，应等于剥离基线 {baseline}")
            elif mode == "false" and value <= baseline:
                failures.append(
                    f"clear_thinking=false prompt_tokens={value}，应大于剥离基线 {baseline}")
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(round_failures)
    if mode == "false" and len(prompts) == 3 and len(set(prompts)) != 1:
        split_failure = f"clear_thinking=false 三轮计量分裂：{prompts}"
        failures.append(split_failure)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL"
        _PENDING_ROUNDS[-1].setdefault("failures", []).append(split_failure)
    _finish(case, failures, test_logger)


@pytest.mark.qinga_agdc2_229
class TestQingaAGDC2_229:
    def test_01_chat_max_tokens_zero(self, api_client, test_logger):
        case = _case("Q01", 1, "Chat max_tokens=0 十连发稳定拒绝", "chat",
                     "10/10 均 HTTP 400+code 1210；错误须含 max_tokens、超出范围及 131072",
                     10)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, max_tokens=0), 10), 400, 1210,
                 message_terms=("max_tokens", "超出范围", "131072"))

    def test_02a_messages_max_tokens_zero(self, api_client, test_logger):
        case = _case("Q02A", 2, "Messages max_tokens=0 三连发稳定拒绝", "messages",
                     "3/3 均 HTTP 400+code 1210", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_messages_payload(api_client, 0), 3), 400, 1210)

    def test_02b_messages_max_tokens_null(self, api_client, test_logger):
        case = _case("Q02B", 2, "Messages max_tokens=null 三连发宽容", "messages",
                     "3/3 均 HTTP 200，不得按非法值拒绝", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_messages_payload(api_client, None), 3), 200)

    def test_02c_messages_max_tokens_over_limit(self, api_client, test_logger):
        case = _case("Q02C", 2, "Messages max_tokens=131073 三连发稳定拒绝", "messages",
                     "3/3 均 HTTP 400+code 1210", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_messages_payload(api_client, 131073), 3), 400, 1210)

    def test_03_chat_max_completion_tokens_zero(self, api_client, test_logger):
        case = _case("Q03", 3, "Chat max_completion_tokens=0 按官方宽容", "chat",
                     "6/6 均 HTTP 200，不得返回两形态 400", 6)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, max_completion_tokens=0), 6), 200)

    def test_04_responses_max_output_tokens_over_limit(self, api_client, test_logger):
        case = _case("Q04", 4, "Responses max_output_tokens=131073 十连发稳定拒绝", "responses",
                     "10/10 均 HTTP 400，不得部分放行", 10)
        _execute(case, api_client, test_logger,
                 _repeat(_responses_payload(api_client, max_output_tokens=131073), 10), 400)

    def test_05_responses_effort_minimal(self, api_client, test_logger):
        case = _case("Q05", 5, "Responses effort=minimal 十连发稳定拒绝", "responses",
                     "10/10 均 HTTP 400，不得 200 并回显 effort=null", 10)
        _execute(case, api_client, test_logger,
                 _repeat(_responses_payload(api_client, reasoning={"effort": "minimal"}), 10),
                 400, message_terms=("low", "high", "max"))

    def test_06a_clear_thinking_stripped_baseline(self, api_client, test_logger):
        case = _case("Q06A", 6, "clear_thinking 无历史思考剥离基线", "chat",
                     "基线 HTTP 200 且 prompt_tokens 为整数", 1)
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        _CURRENT_SCENE = "Q06A 无历史思考基线"
        result = _post(api_client, "chat", _clear_payload(api_client, "baseline"))
        _prompt_tokens(result, failures)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(failures)
        _finish(case, failures, test_logger)

    def test_06b_clear_thinking_default_strips(self, api_client, test_logger):
        case = _case("Q06B", 6, "clear_thinking 缺省剥离历史思考", "chat",
                     "基线+3轮共4轮；缺省三轮 prompt_tokens 均等于同用例基线", 4)
        _execute_clear(case, api_client, test_logger, "default")

    def test_06c_clear_thinking_true_strips(self, api_client, test_logger):
        case = _case("Q06C", 6, "clear_thinking=true 剥离历史思考", "chat",
                     "基线+3轮共4轮；true 三轮 prompt_tokens 均等于同用例基线", 4)
        _execute_clear(case, api_client, test_logger, "true")

    def test_06d_clear_thinking_false_retains(self, api_client, test_logger):
        case = _case("Q06D", 6, "clear_thinking=false 保留历史思考且计量稳定", "chat",
                     "基线+3轮共4轮；false 三轮均大于基线且数值一致", 4)
        _execute_clear(case, api_client, test_logger, "false")

    def test_07_audio_url_parameter_error(self, api_client, test_logger):
        case = _case("Q07", 7, "audio_url 非法输入返回参数级统一错误", "chat",
                     "6/6 均 HTTP 400+1214，含 input_audio/base64；无 worker/failed to start且文案一致", 6)
        _execute(case, api_client, test_logger,
                 _repeat(_audio_payload(api_client), 6), 400, 1214,
                 message_terms=("input_audio", "base64"), forbid_worker=True,
                 uniform_error_message=True)

    def test_08a_uppercase_model_chat(self, api_client, test_logger):
        case = _case("Q08A", 8, "大写 GLM-5.3 Chat 三轮回显小写", "chat",
                     "大写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        payload = _chat_payload(api_client)
        payload["model"] = "GLM-5.3"
        _execute(case, api_client, test_logger, _repeat(payload, 3), 200,
                 expected_model="glm-5.3")

    def test_08b_uppercase_model_messages(self, api_client, test_logger):
        case = _case("Q08B", 8, "大写 GLM-5.3 Messages 三轮回显小写", "messages",
                     "大写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        payload = _messages_payload(api_client, 64)
        payload["model"] = "GLM-5.3"
        _execute(case, api_client, test_logger, _repeat(payload, 3), 200,
                 expected_model="glm-5.3")

    def test_08c_uppercase_model_responses(self, api_client, test_logger):
        case = _case("Q08C", 8, "大写 GLM-5.3 Responses 三轮回显小写", "responses",
                     "大写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        payload = _responses_payload(api_client, max_output_tokens=64)
        payload["model"] = "GLM-5.3"
        _execute(case, api_client, test_logger, _repeat(payload, 3), 200,
                 expected_model="glm-5.3")

    def test_08d_lowercase_model_chat(self, api_client, test_logger):
        case = _case("Q08D", 8, "小写 glm-5.3 Chat 三轮对照", "chat",
                     "小写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client), 3), 200,
                 expected_model="glm-5.3")

    def test_08e_lowercase_model_messages(self, api_client, test_logger):
        case = _case("Q08E", 8, "小写 glm-5.3 Messages 三轮对照", "messages",
                     "小写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_messages_payload(api_client, 64), 3), 200,
                 expected_model="glm-5.3")

    def test_08f_lowercase_model_responses(self, api_client, test_logger):
        case = _case("Q08F", 8, "小写 glm-5.3 Responses 三轮对照", "responses",
                     "小写模型 ID 3/3 均 HTTP 200 且 model=glm-5.3", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_responses_payload(api_client, max_output_tokens=64), 3), 200,
                 expected_model="glm-5.3")

    def test_09_file_data_rejected_not_silently_stripped(self, api_client, test_logger):
        case = _case("Q09", 9, "file_data 按官方统一拒收且不得静默剥离", "chat",
                     "3/3 均 HTTP 400 且错误消息一致；不得 200 静默剥离或夹带 worker 栈", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_file_payload(api_client), 3), 400, forbid_worker=True,
                 uniform_error_message=True)

    def test_10b_messages_max_tokens_true_as_one(self, api_client, test_logger):
        case = _case("Q10B", 10, "Messages max_tokens=true 按 1 使用", "messages",
                     "6/6 均 HTTP 200 且 output_tokens=1", 6)
        _execute(case, api_client, test_logger,
                 _repeat(_messages_payload(api_client, True), 6), 200,
                 expected_output_tokens=1)

    def test_10c_responses_max_output_tokens_null(self, api_client, test_logger):
        case = _case("Q10C", 10, "Responses max_output_tokens=null 宽容", "responses",
                     "6/6 均 HTTP 200，不得按非法值拒绝", 6)
        _execute(case, api_client, test_logger,
                 _repeat(_responses_payload(api_client, max_output_tokens=None), 6), 200)

    def test_11a_top_p_zero_tolerant(self, api_client, test_logger):
        case = _case("Q11A", 11, "top_p=0 三连发放行", "chat",
                     "3/3 均 HTTP 200", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, top_p=0), 3), 200)

    def test_11b_top_p_above_one_tolerant(self, api_client, test_logger):
        case = _case("Q11B", 11, "top_p=1.1 三连发放行", "chat",
                     "3/3 均 HTTP 200", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, top_p=1.1), 3), 200)

    def test_11c_top_p_negative_tolerant(self, api_client, test_logger):
        case = _case("Q11C", 11, "top_p=-0.5 三连发放行", "chat",
                     "3/3 均 HTTP 200", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, top_p=-0.5), 3), 200)

    def test_11d_temperature_negative_tolerant(self, api_client, test_logger):
        case = _case("Q11D", 11, "temperature=-0.1 三连发放行", "chat",
                     "3/3 均 HTTP 200", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, temperature=-0.1), 3), 200)

    def test_11e_temperature_one_point_five_control(self, api_client, test_logger):
        case = _case("Q11E", 11, "temperature=1.5 稳定对照", "chat",
                     "3/3 均 HTTP 200", 3)
        _execute(case, api_client, test_logger,
                 _repeat(_chat_payload(api_client, temperature=1.5), 3), 200)
