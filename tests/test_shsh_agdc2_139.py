"""数式 AGDC2-139 失败场景与官 key 行为核验套件（5 用例）。

来源：ones工单/数式/AGDC2-139/kimi-k3.1测试用例.md、两份 HTML 报告
及 image1/image2 等证据。仅覆盖用户指定的 5 个场景：

1. Chat 截断时的工具调用：write + required + thinking.disabled + 流式，
   max_completion_tokens=96。官 key truncate-call 通过、HTTP 200；即使
   长 content 参数被预算截断，也必须发出 write 工具调用并携带 path/
   content 参数。截断造成的不完整 JSON 不强求可解析，path 原文必须保留。
2. Chat 动态工具加载：尾部 system 无 content、仅内嵌 record_probe，
   流式 required。应恰好一次 record_probe，参数严格为 city=Beijing、
   count=0、enabled=false，无额外字段，finish_reason=tool_calls。
3. Responses 鉴权失败：无效 Authorization 应 HTTP 401，响应体 code
   仍为 401，不能把鉴权拒绝包装成 HTTP 200。
4. Responses 空 input：input="" 应 HTTP 400，不得返回模型生成结果；
   若响应带 usage，output/completion tokens 必须为 0，避免空调用消耗。
5. 文件输入 PDF：Chat 与 Responses 双协议流式矩阵（同一 pytest 用例）。
   内存构造含 TANK WARS 的最小合法 PDF，filename=word-input-test.pdf；
   官 key 预期 HTTP 200、至少 1 个 SSE 数据帧且模型正文含 TANK WARS。

默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。

录制与报告：每次请求记录 scene/endpoint/请求体/响应摘要/HTTP/耗时，
conftest 会话末导出 shsh_records.json，并由 base/shsh_html_report.py
生成 CYTS 同款专属 HTML+MD 至 --summary-report-dir；Jenkins 现有
通配符拉取报告并作为邮件附件发送。
"""

import base64
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SHSH_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""


# ---------------------------------------------------------------- 请求引擎


def _url(api_client: ModelAPIClient, endpoint: str) -> str:
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _headers(api_client: ModelAPIClient,
             authorization: Optional[str] = None) -> Dict[str, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if authorization is not None:
        headers["Authorization"] = authorization
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _append_round(endpoint: str, payload: Dict[str, Any],
                  result: Dict[str, Any], stream: bool) -> None:
    data = result.get("data")
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": result.get("status"),
            "stream": stream,
            "finish": result.get("finish"),
            "response_status": result.get("response_status"),
            "frames": result.get("frames"),
            "done": result.get("done"),
            "code": _error_code(data),
            "tool_calls": result.get("tool_calls"),
            "usage": result.get("usage"),
            "content": (result.get("content") or "")[:600],
            "reasoning": (result.get("reasoning") or "")[:300],
            "text_head": (result.get("text") or "")[:400],
            "raw_response": result.get("text") or "",
        },
        "status": result.get("status"),
        "elapsed": round(result.get("elapsed") or 0, 2),
    })


def _post(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          authorization: Optional[str] = None) -> Dict[str, Any]:
    started = time.time()
    try:
        resp = api_client.session.post(
            _url(api_client, endpoint), json=payload,
            headers=_headers(api_client, authorization),
            timeout=api_client.timeout)
    except requests.RequestException as exc:
        result = {"status": None, "text": str(exc), "data": None,
                  "elapsed": time.time() - started}
        _append_round(endpoint, payload, result, False)
        return result
    try:
        data = resp.json()
    except ValueError:
        data = None
    result = {"status": resp.status_code, "text": resp.text, "data": data,
              "elapsed": time.time() - started}
    _append_round(endpoint, payload, result, False)
    return result


def _empty_stream_result(status: Optional[int], text: str,
                         elapsed: float) -> Dict[str, Any]:
    return {"status": status, "text": text, "elapsed": elapsed, "frames": 0,
            "done": False, "content": "", "reasoning": "", "tool_calls": [],
            "finish": None, "usage": {}, "response_status": None}


def _post_stream(api_client: ModelAPIClient, endpoint: str,
                 payload: Dict[str, Any]) -> Dict[str, Any]:
    """发送 SSE 请求；Chat 按 index 重组工具参数，Responses 聚合正文。"""
    started = time.time()
    try:
        resp = api_client.session.post(
            _url(api_client, endpoint), json=payload,
            headers=_headers(api_client), timeout=api_client.timeout,
            stream=True)
    except requests.RequestException as exc:
        result = _empty_stream_result(None, str(exc), time.time() - started)
        _append_round(endpoint, payload, result, True)
        return result
    elapsed = time.time() - started
    if resp.status_code != 200:
        result = _empty_stream_result(resp.status_code, resp.text, elapsed)
        _append_round(endpoint, payload, result, True)
        return result

    raw_lines: List[str] = []
    for raw in resp.iter_lines():
        if raw:
            raw_lines.append(raw.decode("utf-8")
                             if isinstance(raw, bytes) else raw)
    out = _empty_stream_result(resp.status_code, "\n".join(raw_lines), elapsed)
    tool_slots: Dict[int, Dict[str, Any]] = {}
    for line in raw_lines:
        if not line.startswith("data:"):
            continue
        data_text = line[5:].strip()
        if data_text == "[DONE]":
            out["done"] = True
            continue
        try:
            frame = json.loads(data_text)
        except (ValueError, TypeError):
            continue
        if not isinstance(frame, dict):
            continue
        out["frames"] += 1
        if isinstance(frame.get("usage"), dict):
            out["usage"].update(frame["usage"])

        if endpoint == "responses":
            event_type = frame.get("type") or ""
            if event_type == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
            elif event_type.startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
            elif event_type == "response.completed":
                response = frame.get("response") or {}
                out["response_status"] = response.get("status")
                if isinstance(response.get("usage"), dict):
                    out["usage"].update(response["usage"])
            continue

        choices = frame.get("choices") or []
        if not choices:
            continue
        choice = choices[0]
        delta = choice.get("delta") or {}
        out["content"] += str(delta.get("content") or "")
        out["reasoning"] += str(delta.get("reasoning_content") or "")
        if choice.get("finish_reason"):
            out["finish"] = choice["finish_reason"]
        for position, call in enumerate(delta.get("tool_calls") or []):
            if not isinstance(call, dict):
                continue
            index = call.get("index")
            if not isinstance(index, int):
                index = position
            slot = tool_slots.setdefault(
                index, {"id": None, "name": None, "arguments": ""})
            if call.get("id"):
                slot["id"] = call["id"]
            function = call.get("function") or {}
            if function.get("name"):
                slot["name"] = function["name"]
            if function.get("arguments") is not None:
                slot["arguments"] += str(function["arguments"])
    out["tool_calls"] = [tool_slots[index] for index in sorted(tool_slots)]
    _append_round(endpoint, payload, out, True)
    return out


def _log_request(test_logger, scene: str, payload: Dict[str, Any],
                 endpoint: str, stream: bool) -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    messages = payload.get("messages")
    if messages is None:
        input_value = payload.get("input")
        if isinstance(input_value, list):
            messages = input_value
        elif input_value is not None:
            messages = [{"role": "user", "content": input_value}]
        else:
            messages = [payload]
    TestLogger.log_request(
        test_logger, messages,
        {"endpoint": "/v1/responses" if endpoint == "responses"
         else "/v1/chat/completions", "stream": stream, "scene": scene},
    )


def _record(title: str, failures: List[str], ref: str, expect: str) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _SHSH_RECORDER.append({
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


def _error_code(data: Any) -> Any:
    if not isinstance(data, dict):
        return None
    error = data.get("error")
    if isinstance(error, dict) and error.get("code") is not None:
        return error["code"]
    return data.get("code")


def _build_pdf() -> bytes:
    """内存构造含 TANK WARS 的最小合法单页 PDF，无临时文件。"""
    stream = b"BT /F1 24 Tf 72 720 Td (TANK WARS) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
         b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (index, body)
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n"
            b"%%EOF\n" % (len(objects) + 1, xref_at))
    return bytes(out)


class TestShshAGDC2_139:
    """数式 AGDC2-139：5 个指定失败场景，预期与官 key 行为一致。"""

    @pytest.mark.shsh_agdc2_139
    def test_01_chat_truncated_tool_call_official_shape(
            self, api_client: ModelAPIClient, test_logger):
        """流式截断仍应发出 write 工具调用（官 key HTTP 200）。"""
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "tools": [{
                "type": "function",
                "function": {
                    "name": "write",
                    "parameters": {
                        "type": "object",
                        "required": ["path", "content"],
                        "properties": {
                            "path": {"type": "string",
                                     "description": "Target path"},
                            "content": {"type": "string",
                                        "description": "File content"},
                        },
                    },
                    "description": "Write content to a path.",
                },
            }],
            "stream": True,
            "messages": [{
                "role": "user",
                "content": ("Call the write tool: path is /tmp/a.txt, content "
                            "is a 2000-word essay about the ocean. Do not "
                            "reply with text."),
            }],
            "thinking": {"type": "disabled"},
            "tool_choice": "required",
            "stream_options": {"include_usage": True},
            "max_completion_tokens": 96,
        }
        _log_request(test_logger, "Chat 截断时的工具调用", payload, "chat", True)
        result = _post_stream(api_client, "chat", payload)
        test_logger.info(f"[截断工具] HTTP {result['status']}, frames="
                         f"{result['frames']}, finish={result['finish']!r}, "
                         f"tool_calls={result['tool_calls']!r}")
        if result["status"] != 200:
            failures.append(f"[截断工具] HTTP {result['status']}（官 key 应 "
                            f"200），响应: {result['text'][:400]}")
        else:
            calls = result["tool_calls"]
            if len(calls) != 1:
                failures.append(f"[截断工具] 工具调用数={len(calls)}（应恰好 "
                                "1 次 write；未发起工具调用=原失败复现）")
            else:
                call = calls[0]
                if call.get("name") != "write":
                    failures.append(f"[截断工具] 工具名={call.get('name')!r}"
                                    "（应 write）")
                arguments = call.get("arguments") or ""
                parsed: Optional[Dict[str, Any]] = None
                try:
                    candidate = json.loads(arguments)
                    if isinstance(candidate, dict):
                        parsed = candidate
                except (ValueError, TypeError):
                    # 96 token 截断可留下不完整 JSON；工具与已发参数片段仍须存在。
                    pass
                if parsed is not None:
                    if parsed.get("path") != "/tmp/a.txt":
                        failures.append(f"[截断工具] path={parsed.get('path')!r}"
                                        "（应 /tmp/a.txt）")
                    if not isinstance(parsed.get("content"), str):
                        failures.append("[截断工具] content 缺失或不是字符串")
                else:
                    if "/tmp/a.txt" not in arguments:
                        failures.append("[截断工具] 截断参数片段缺少 /tmp/a.txt")
                    if '"content"' not in arguments:
                        failures.append("[截断工具] 截断参数片段缺少 content 键")
        _finish("Chat 截断时的工具调用应与官 key 一致", failures, test_logger,
                "AGDC2-139 case.accept.openai_chat.tool_truncation_shape / image1",
                "HTTP 200；恰好一次 write，path=/tmp/a.txt 且含 content；"
                "允许参数 JSON 因 96 token 截断不完整")

    @pytest.mark.shsh_agdc2_139
    def test_02_chat_dynamic_tool_exact_arguments(
            self, api_client: ModelAPIClient, test_logger):
        """动态 record_probe 只能调用一次且三参数逐值精确。"""
        failures: List[str] = []
        payload = {
            "model": api_client.model_name,
            "stream": True,
            "messages": [{
                "role": "user",
                "content": ("Call the record_probe tool now with city=Beijing, "
                            "count=0, enabled=false. Do not call any other "
                            "tool and do not reply with text."),
            }, {
                "role": "system",
                "tools": [{
                    "type": "function",
                    "function": {
                        "name": "record_probe",
                        "strict": True,
                        "parameters": {
                            "type": "object",
                            "required": ["city", "count", "enabled"],
                            "properties": {
                                "city": {"type": "string"},
                                "count": {"type": "integer"},
                                "enabled": {"type": "boolean"},
                            },
                            "additionalProperties": False,
                        },
                        "description": ("Record the exact supplied probe; "
                                        "never infer missing data."),
                    },
                }],
            }],
            "tool_choice": "required",
            "stream_options": {"include_usage": True},
        }
        _log_request(test_logger, "Chat 动态工具加载", payload, "chat", True)
        result = _post_stream(api_client, "chat", payload)
        test_logger.info(f"[动态工具] HTTP {result['status']}, frames="
                         f"{result['frames']}, done={result['done']}, "
                         f"finish={result['finish']!r}, "
                         f"tool_calls={result['tool_calls']!r}")
        if result["status"] != 200:
            failures.append(f"[动态工具] HTTP {result['status']}（应 200），"
                            f"响应: {result['text'][:400]}")
        else:
            calls = result["tool_calls"]
            if len(calls) != 1:
                failures.append(f"[动态工具] 工具调用数={len(calls)}（应 1）")
            else:
                call = calls[0]
                if call.get("name") != "record_probe":
                    failures.append(f"[动态工具] 工具名={call.get('name')!r}"
                                    "（应 record_probe）")
                try:
                    arguments = json.loads(call.get("arguments") or "")
                except (ValueError, TypeError) as exc:
                    failures.append(f"[动态工具] arguments 不是合法 JSON: {exc}")
                    arguments = None
                if isinstance(arguments, dict):
                    expected = {"city": "Beijing", "count": 0, "enabled": False}
                    if arguments != expected:
                        failures.append(f"[动态工具] 参数={arguments!r}（应严格 "
                                        f"为 {expected!r}，无额外字段）")
                    if type(arguments.get("count")) is not int:
                        failures.append("[动态工具] count 应为整数 0")
                    if arguments.get("enabled") is not False:
                        failures.append("[动态工具] enabled 应为布尔 false")
                elif arguments is not None:
                    failures.append("[动态工具] arguments 应为 JSON 对象")
            if result["finish"] != "tool_calls":
                failures.append(f"[动态工具] finish_reason={result['finish']!r}"
                                "（应 tool_calls）")
            if result["frames"] < 1:
                failures.append("[动态工具] 未收到任何 SSE 数据帧")
            if not result["done"]:
                failures.append("[动态工具] 未收到 [DONE]")
        _finish("Chat 动态工具加载及参数规则应与官 key 一致", failures,
                test_logger,
                "AGDC2-139 case.kimi.dynamic_tool.openai_chat / image2",
                "HTTP 200；恰好一次 record_probe，city=Beijing、count=0、"
                "enabled=false；finish_reason=tool_calls，SSE 帧 ≥1 且有 [DONE]")

    @pytest.mark.shsh_agdc2_139
    def test_03_responses_invalid_auth_returns_401(
            self, api_client: ModelAPIClient, test_logger):
        """Responses 无效凭据应 HTTP 401 且响应体 code 保持 401。"""
        failures: List[str] = []
        payload = {"input": "Reply with the single word pong.",
                   "model": api_client.model_name, "stream": False}
        _log_request(test_logger, "Responses 鉴权未通过", payload,
                     "responses", False)
        result = _post(api_client, "responses", payload,
                       authorization="invalid-agdc2-139-token")
        test_logger.info(f"[鉴权失败] HTTP {result['status']}, "
                         f"code={_error_code(result['data'])!r}, "
                         f"响应截400={result['text'][:400]!r}")
        if result["status"] != 401:
            failures.append(f"[鉴权失败] HTTP {result['status']}（应与官 key "
                            "一致为 401，不得包装成 200）")
        code = _error_code(result["data"])
        if str(code) != "401":
            failures.append(f"[鉴权失败] 响应体 code={code!r}（应保持 401）")
        _finish("Responses 鉴权失败应返回 HTTP/code 双 401", failures,
                test_logger,
                "AGDC2-139 case.reject.openai_responses.auth_unauthorized",
                "HTTP 401 且响应体 code=401")

    @pytest.mark.shsh_agdc2_139
    def test_04_responses_empty_input_rejected_before_model(
            self, api_client: ModelAPIClient, test_logger):
        """空 input 应 400 且无模型生成结果或输出 token 消耗。"""
        failures: List[str] = []
        payload = {"input": "", "model": api_client.model_name, "stream": False}
        _log_request(test_logger, "Responses 空 input", payload,
                     "responses", False)
        result = _post(api_client, "responses", payload)
        test_logger.info(f"[空 input] HTTP {result['status']}, "
                         f"响应截400={result['text'][:400]!r}")
        if result["status"] != 400:
            failures.append(f"[空 input] HTTP {result['status']}（应 400；200 "
                            "接受并生成=白烧 token 缺陷复现）")
        data = result["data"]
        if isinstance(data, dict):
            if data.get("choices") or data.get("output"):
                failures.append("[空 input] 400 请求不应包含模型生成结果")
            usage = data.get("usage")
            if isinstance(usage, dict):
                for key in ("output_tokens", "completion_tokens"):
                    value = usage.get(key)
                    if value not in (None, 0):
                        failures.append(f"[空 input] usage.{key}={value!r}（应 "
                                        "0/缺失，不得发生模型输出消耗）")
        _finish("Responses 空 input 应在模型调用前返回 400", failures,
                test_logger,
                "AGDC2-139 case.reject.openai_responses.empty_input",
                "HTTP 400；无 choices/output，output/completion tokens 为 0 或缺失")

    @pytest.mark.shsh_agdc2_139
    def test_05_pdf_file_input_chat_and_responses_official_200(
            self, api_client: ModelAPIClient, test_logger):
        """PDF 双协议流式输入均应 200 且正文读出 TANK WARS。"""
        failures: List[str] = []
        pdf_b64 = base64.b64encode(_build_pdf()).decode("ascii")
        data_url = f"data:application/pdf;base64,{pdf_b64}"
        prompt = "只输出文件中的文字，不要添加其他内容。"
        payloads = {
            "chat": {
                "model": api_client.model_name,
                "stream": True,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "file", "file": {
                            "filename": "word-input-test.pdf",
                            "file_data": data_url,
                        }},
                    ],
                }],
                "stream_options": {"include_usage": True},
            },
            "responses": {
                "model": api_client.model_name,
                "stream": True,
                "input": [{
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_file",
                         "filename": "word-input-test.pdf",
                         "file_data": data_url},
                    ],
                }],
            },
        }
        for endpoint in ("chat", "responses"):
            payload = payloads[endpoint]
            _log_request(test_logger, f"PDF 文件输入 {endpoint}", payload,
                         endpoint, True)
            result = _post_stream(api_client, endpoint, payload)
            test_logger.info(f"[PDF {endpoint}] HTTP {result['status']}, "
                             f"frames={result['frames']}, done={result['done']}, "
                             f"content={result['content'][:200]!r}")
            if result["status"] != 200:
                failures.append(f"[PDF {endpoint}] HTTP {result['status']}（官 "
                                f"key 应 200），响应: {result['text'][:400]}")
                continue
            if result["frames"] < 1:
                failures.append(f"[PDF {endpoint}] 未收到 SSE 数据帧（应 ≥1）")
            if "TANK WARS" not in result["content"]:
                failures.append(f"[PDF {endpoint}] 模型正文未含 TANK WARS（文 "
                                "件可能未读取或被静默丢弃），实际正文截200="
                                f"{result['content'][:200]!r}")
        _finish("PDF 文件输入 Chat/Responses 应符合官 key 200 并读取文件",
                failures, test_logger,
                "AGDC2-139 case.basic.file_input.pdf.openai_chat + openai_responses",
                "Chat/Responses 均 HTTP 200、SSE 数据帧 ≥1，且模型正文含 TANK WARS")
