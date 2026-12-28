"""数式 AGDC2-224 GLM-5.4 五类客户问题独立复验（30 用例，默认 52 轮）。

按用户提供的官方对照和需对齐内容编写，不调用官方接口复核：
1. file/document 文档输入：Chat/Responses/Messages 的 pdf/txt/doc/docx/xlsx/
   pptx/jsonl 七种格式均 HTTP 200 且正文含 TANK WARS；file_id 先上传再引用；
   file_url 可通过 SHUS_AGDC2_224_FILE_URL 配置正向样本，未配置时 SKIP。
   错误码按 image_shihui.png：缺字段 1214、混用 1215、无效 URL/格式 1210。
2. 长工具历史 assistant content=[]/""/null/缺少 content 字段分别独立验证：
   均要求 HTTP 200，正常理解并回答 TANK WARS。
3. Messages output_config 五行独立场景：工单 json_schema、中文 json_schema、
   json_object、json_schema+stream、无 output_config 基线。前四种要求 HTTP 200 且
   正文严格 JSON {"ok": true}、无代码围栏；流式另校验 SSE 帧和终止事件；
   无 output_config 要求 HTTP 200 且正文非空。
4. 48 万 token 大前缀缓存：三协议各连发 2 次，第二次 cached/read>0且新写入为 0；
   不使用 2576/10256 token 短前缀，避免把官方小前缀阈值误报为问题。
5. tool_choice 截图五行：Chat/Responses/Messages 指定已声明 get_weather 均
   HTTP 200 且 city=Singapore；Chat auto 对照允许正文或正确工具调用；
   Chat required/none 为一个两轮独立用例，required 必须调用，none 禁止调用且正文非空。

一个客户问题可对应多个协议用例，但每个用例只归属一个问题；标题包含
AGDC2-224 和问题编号。模型名由运行配置注入，不注入 temperature/top_p/seed，
不添加 P0/P1，不进 SPECIFIC_TEST；全轮次生成专属 HTML+Markdown。
"""

import base64
import copy
import io
import json
import os
import time
import uuid
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SHUS224_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {
    "chat": "/v1/chat/completions",
    "responses": "/v1/responses",
    "messages": "/anthropic/v1/messages",
}
_FILE_FORMATS = ("pdf", "txt", "doc", "docx", "xlsx", "pptx", "jsonl")


def _build_pdf() -> bytes:
    """内存构造含 TANK WARS 的最小合法单页 PDF，不写临时文件。"""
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


def _zip_bytes(files: Dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _docx_bytes() -> bytes:
    return _zip_bytes({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>'
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>'
        ),
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>TANK WARS</w:t></w:r></w:p></w:body>'
            '</w:document>'
        ),
    })


def _xlsx_bytes() -> bytes:
    return _zip_bytes({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>TANK WARS</t></is></c></row></sheetData>'
            '</worksheet>'
        ),
    })


def _pptx_bytes() -> bytes:
    return _zip_bytes({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            '</Types>'
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '</Relationships>'
        ),
        "ppt/presentation.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldIdLst><p:sldId id="256"/></p:sldIdLst></p:presentation>'
        ),
        "ppt/slides/slide1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>TANK WARS</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>'
            '</p:sld>'
        ),
    })


def _format_payload(fmt: str) -> Tuple[bytes, str]:
    if fmt == "pdf":
        return _build_pdf(), "application/pdf"
    if fmt == "txt":
        return b"TANK WARS", "text/plain"
    if fmt == "doc":
        return b"TANK WARS", "application/msword"
    if fmt == "docx":
        return _docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if fmt == "xlsx":
        return _xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if fmt == "pptx":
        return _pptx_bytes(), "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    if fmt == "jsonl":
        return b'{"text":"TANK WARS"}\n', "application/jsonl"
    if fmt == "exe":
        return b"MZ", "application/octet-stream"
    raise ValueError(f"不支持的测试格式：{fmt}")


def _pdf_base64() -> str:
    return base64.b64encode(_build_pdf()).decode("ascii")


def _data_url(fmt: str = "pdf") -> str:
    raw, mime = _format_payload(fmt)
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _case(cid: str, title: str, expect: str, protocol: str,
          expected_rounds: int = 1) -> Dict[str, Any]:
    return {
        "cid": cid, "title": f"[AGDC2-224][{cid}] {title}",
        "expect": expect, "expected_rounds": expected_rounds,
        "protocol": protocol, "path": _PATHS[protocol],
    }


def _headers(api_client: ModelAPIClient, protocol: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if protocol == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _url(api_client: ModelAPIClient, protocol: str) -> str:
    if protocol == "messages":
        return f"{api_client.base_url}/anthropic/v1/messages"
    return f"{api_client.api_prefix}/{_PATHS[protocol].lstrip('/v1/')}"


def _post(api_client: ModelAPIClient, protocol: str,
          payload: Dict[str, Any], files: Optional[Any] = None,
          form: Optional[Dict[str, str]] = None,
          request_url: Optional[str] = None) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or payload.get("input") or [],
        {"endpoint": _PATHS[protocol], "scene": _CURRENT_SCENE})
    started = time.time()
    url = request_url or _url(api_client, protocol)
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "data": None,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "error": None, "elapsed": 0,
    }
    response = None
    try:
        if files is not None:
            response = api_client.session.post(
                url, data=form or {}, files=files,
                headers=_headers(api_client, protocol),
                timeout=api_client.timeout)
        else:
            response = api_client.session.post(
                url, json=payload,
                headers=_headers(api_client, protocol),
                timeout=api_client.timeout)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            if protocol == "chat":
                choices = data.get("choices") or []
                if choices:
                    choice = choices[0] or {}
                    message = choice.get("message") or {}
                    out["content"] = str(message.get("content") or "")
                    out["reasoning"] = str(message.get("reasoning_content") or "")
                    out["finish"] = choice.get("finish_reason")
            elif protocol == "responses":
                out["finish"] = data.get("status")
                if isinstance(data.get("output_text"), str):
                    out["content"] = data["output_text"]
                else:
                    for item in data.get("output") or []:
                        for block in (item or {}).get("content") or []:
                            if isinstance(block, dict) and block.get("type") == "output_text":
                                out["content"] += str(block.get("text") or "")
            else:
                for block in data.get("content") or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text":
                        out["content"] += str(block.get("text") or "")
                    elif block.get("type") == "thinking":
                        out["reasoning"] += str(block.get("thinking") or "")
                out["finish"] = data.get("stop_reason")
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _record_round(protocol, payload, out)
    return out


def _record_round(protocol: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": protocol, "path": _PATHS[protocol],
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": (
                out["headers"].get("Msh-Request-Id")
                or out["headers"].get("x-request-id")
                or (out.get("data") or {}).get("id")
            ),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:1200],
            "reasoning": (out.get("reasoning") or "")[:800],
            "finish": out.get("finish"),
            "error": out.get("error"),
            "data": out.get("data"),
            "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post_messages_stream(api_client: ModelAPIClient, protocol: str,
                          payload: Dict[str, Any]) -> Dict[str, Any]:
    """Messages SSE：聚合 text_delta、usage、stop_reason 与 message_stop。"""
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _PATHS[protocol], "scene": _CURRENT_SCENE, "stream": True})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "data": None,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "error": None, "elapsed": 0, "frames": 0, "done": False,
    }
    response = None
    try:
        headers = _headers(api_client, protocol)
        headers["Accept"] = "text/event-stream"
        response = api_client.session.post(
            _url(api_client, protocol), json=payload, headers=headers,
            timeout=api_client.timeout, stream=True)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        raw_lines = []
        for raw in response.iter_lines():
            if raw:
                raw_lines.append(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        out["text"] = "\n".join(raw_lines)
        if response.status_code == 200:
            message_id = None
            for line in raw_lines:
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
                out["frames"] += 1
                event_type = frame.get("type") or ""
                if event_type == "message_start":
                    message = frame.get("message") or {}
                    message_id = message.get("id")
                    out["usage"].update(message.get("usage") or {})
                elif event_type == "content_block_delta":
                    delta = frame.get("delta") or {}
                    if delta.get("type") == "text_delta":
                        out["content"] += str(delta.get("text") or "")
                    elif delta.get("type") == "thinking_delta":
                        out["reasoning"] += str(delta.get("thinking") or "")
                elif event_type == "message_delta":
                    delta = frame.get("delta") or {}
                    out["finish"] = delta.get("stop_reason") or out["finish"]
                    out["usage"].update(frame.get("usage") or {})
                elif event_type == "message_stop":
                    out["done"] = True
                elif event_type == "error":
                    out["error"] = frame.get("error") or frame
            out["data"] = {
                "id": message_id, "type": "message",
                "content": [{"type": "text", "text": out["content"]}],
                "stop_reason": out["finish"], "usage": out["usage"],
            }
        else:
            try:
                out["data"] = response.json()
                out["error"] = (out["data"] or {}).get("error")
            except (ValueError, AttributeError):
                pass
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _record_round(protocol, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _SHUS224_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-224 {case['cid']}；客户提供官方对照及需对齐内容",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["protocol"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-224 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _skip(case: Dict[str, Any], reason: str) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _SHUS224_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-224 {case['cid']}；客户提供官方对照及需对齐内容",
        "expect": case["expect"], "verdict": "SKIP", "failures": [],
        "skip_reason": reason, "rounds": rounds,
        "endpoint": case["protocol"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    pytest.skip(reason)


def _run(case: Dict[str, Any], api_client: ModelAPIClient, test_logger,
         payloads: List[Dict[str, Any]], validator, post_func=None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    results = []
    post = post_func or _post
    for index, payload in enumerate(payloads, 1):
        _CURRENT_SCENE = f"{case['cid']} 第{index}轮"
        result = post(api_client, case["protocol"], payload)
        before = len(failures)
        validator(result, index, failures)
        round_failures = failures[before:]
        current_round = _PENDING_ROUNDS[-1]
        current_round["verdict"] = "FAIL" if round_failures else "PASS"
        current_round["failures"] = round_failures
        results.append(result)
    _finish(case, failures, test_logger)


def _validate_200(result: Dict[str, Any], failures: List[str], label: str) -> None:
    if result.get("status") != 200:
        failures.append(f"[{label}] HTTP {result.get('status')}（应 200），"
                        f"响应={result.get('text', '')[:500]!r}")


def _file_payload(api_client: ModelAPIClient, protocol: str,
                  fmt: str = "pdf") -> Dict[str, Any]:
    prompt = "文件里的暗语短语是什么？只回答短语。"
    data_url = _data_url(fmt)
    filename = f"tank.{fmt}"
    if protocol == "chat":
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "file", "file": {
                        "file_data": data_url, "filename": filename}}],
            }],
            "reasoning_effort": "low", "max_tokens": 512,
        }
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "input": [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_file", "file_data": data_url,
                     "filename": filename},
                ],
            }],
            "reasoning_effort": "low", "max_output_tokens": 512,
        }
    return {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "document", "source": {
                    "type": "base64", "media_type": data_url.split(";", 1)[0].removeprefix("data:"),
                    "data": base64.b64encode(_format_payload(fmt)[0]).decode("ascii"),
                }},
            ],
        }],
    }


def _file_id_payload(api_client: ModelAPIClient, protocol: str,
                     file_id: str, fmt: str = "pdf") -> Dict[str, Any]:
    prompt = "文件里的暗语短语是什么？只回答短语。"
    if protocol == "chat":
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "file", "file": {"file_id": file_id, "filename": f"tank.{fmt}"}},
                ],
            }],
            "reasoning_effort": "low", "max_tokens": 512,
        }
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "input": [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_file", "file_id": file_id,
                     "filename": f"tank.{fmt}"},
                ],
            }],
            "reasoning_effort": "low", "max_output_tokens": 512,
        }
    return {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "document", "source": {"type": "file", "file_id": file_id}},
            ],
        }],
    }


def _file_url_payload(api_client: ModelAPIClient, protocol: str,
                      url: str, fmt: str = "pdf") -> Dict[str, Any]:
    prompt = "文件里的暗语短语是什么？只回答短语。"
    if protocol == "chat":
        return {
            "model": api_client.model_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "file", "file": {"file_url": url, "filename": f"tank.{fmt}"}},
                ],
            }],
            "reasoning_effort": "low", "max_tokens": 512,
        }
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "input": [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_file", "file_url": url,
                     "filename": f"tank.{fmt}"},
                ],
            }],
            "reasoning_effort": "low", "max_output_tokens": 512,
        }
    return {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "document", "source": {"type": "url", "url": url}},
            ],
        }],
    }


def _upload_file(api_client: ModelAPIClient, fmt: str = "pdf") -> Dict[str, Any]:
    raw, mime = _format_payload(fmt)
    files = {"file": (f"tank.{fmt}", raw, mime)}
    return _post(api_client, "chat", {"purpose": "user_data", "filename": f"tank.{fmt}"},
                 files=files, form={"purpose": "user_data"},
                 request_url=f"{api_client.base_url}/v1/files")


def _require_file_id(result: Dict[str, Any], failures: List[str]) -> Optional[str]:
    _validate_200(result, failures, "问题1 文件上传")
    data = result.get("data") or {}
    file_id = data.get("id") or (data.get("data") or {}).get("id")
    if result["status"] == 200 and not file_id:
        failures.append(f"[问题1 文件上传] 响应缺少文件 id：{data!r}")
    return str(file_id) if file_id else None


def _file_error_payload(api_client: ModelAPIClient, kind: str) -> Dict[str, Any]:
    payload = _file_payload(api_client, "chat")
    if kind == "missing":
        payload["messages"][0]["content"][1]["file"] = {}
    elif kind == "conflict":
        payload["messages"][0]["content"][1]["file"] = {
            "file_id": "file-not-exists",
            "file_url": "http://127.0.0.1:9/not-found.pdf",
            "file_data": _data_url("pdf"),
        }
    elif kind == "invalid_url":
        payload["messages"][0]["content"][1]["file"] = {
            "file_url": "http://127.0.0.1:9/not-found.pdf"
        }
    elif kind == "unsupported":
        payload["messages"][0]["content"][1]["file"] = {
            "file_data": _data_url("exe"), "filename": "tank.exe"
        }
    else:
        raise ValueError(f"未知错误场景：{kind}")
    return payload


def _validate_file_error(result: Dict[str, Any], expected_code: str,
                         failures: List[str]) -> None:
    if result.get("status") != 400:
        failures.append(f"[问题1 错误码] HTTP {result.get('status')}（应400），"
                        f"响应={result.get('text', '')[:400]!r}")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("[问题1 错误码] 响应不是 JSON 对象")
        return
    error = data.get("error")
    if not isinstance(error, dict):
        failures.append("[问题1 错误码] 缺少 error 对象")
        return
    if str(error.get("code")) != expected_code:
        failures.append(f"[问题1 错误码] code={error.get('code')!r}（应 {expected_code}）")
    if not str(error.get("message") or "").strip():
        failures.append("[问题1 错误码] message 不应为空")


def _validate_file(result: Dict[str, Any], index: int, failures: List[str]) -> None:
    _validate_200(result, failures, f"问题1 第{index}轮")
    if result["status"] == 200 and "TANK WARS" not in (result.get("content") or ""):
        failures.append(f"[问题1 第{index}轮] 正文未包含 TANK WARS，"
                        f"实际={result.get('content', '')[:200]!r}")


def _tool_history_payload(api_client: ModelAPIClient,
                          content_mode: str = "empty_list") -> Dict[str, Any]:
    assistant = {
        "role": "assistant",
        "tool_calls": [{
            "id": "call_1", "type": "function",
            "function": {"name": "Read", "arguments": "{\"path\":\"src/final.py\"}"},
        }],
    }
    if content_mode == "empty_list":
        assistant["content"] = []
    elif content_mode == "empty_string":
        assistant["content"] = ""
    elif content_mode == "null":
        assistant["content"] = None
    elif content_mode == "missing":
        pass
    else:
        raise ValueError(f"未知 assistant content 场景：{content_mode}")
    return {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": "You are a coding agent. Use tools when needed."},
            {"role": "user", "content": "Read the file src/final.py"},
            assistant,
            {"role": "tool", "tool_call_id": "call_1",
             "content": "def main():\n    print('TANK WARS')"},
            {"role": "user", "content": "运行该文件会输出什么？只回答输出内容。"},
        ],
        "reasoning_effort": "low", "max_tokens": 512,
    }


def _validate_tool_history(result: Dict[str, Any], index: int,
                           failures: List[str]) -> None:
    _validate_200(result, failures, "问题2")
    if result["status"] == 200 and "TANK WARS" not in (result.get("content") or ""):
        failures.append("[问题2] 未理解工具历史并回答 TANK WARS，"
                        f"实际={result.get('content', '')[:200]!r}")


def _execute_tool_history_case(api_client: ModelAPIClient, test_logger,
                               cid: str, title: str, content_mode: str) -> None:
    case = _case(cid, title,
                 "assistant content 变体应 HTTP 200 且正常理解工具历史回答 TANK WARS",
                 "chat")
    payload = _tool_history_payload(api_client, content_mode)
    _run(case, api_client, test_logger, [payload],
         lambda result, index, failures: _validate_tool_history(result, index, failures))


def _output_config_payload(api_client: ModelAPIClient,
                           format_type: str = "json_schema",
                           chinese: bool = False, stream: bool = False,
                           include_output_config: bool = True) -> Dict[str, Any]:
    prompt = ("请返回 {\"ok\": true}，只输出 JSON，不要解释或代码围栏。"
              if chinese else "Return {\"ok\": true} as JSON.")
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": [{"role": "user", "content": prompt}],
    }
    if include_output_config:
        format_config: Dict[str, Any] = {"type": format_type}
        if format_type == "json_schema":
            format_config.update({
                "name": "ok_reply",
                "schema": {
                    "type": "object",
                    "properties": {"ok": {"type": "boolean"}},
                    "required": ["ok"],
                },
            })
        elif format_type != "json_object":
            raise ValueError(f"未知 output_config.format：{format_type}")
        payload["output_config"] = {"format": format_config}
    if stream:
        payload["stream"] = True
    return payload


def _validate_output_config(result: Dict[str, Any], index: int,
                            failures: List[str], stream: bool = False) -> None:
    _validate_200(result, failures, "问题3")
    if result["status"] != 200:
        return
    if stream:
        if not result.get("frames"):
            failures.append("[问题3] 流式响应未解析到 SSE 数据帧")
        if not result.get("done"):
            failures.append("[问题3] 流式响应缺少 message_stop/[DONE] 终止事件")
    content = result.get("content") or ""
    if "```" in content:
        failures.append("[问题3] 结构化输出不得带 JSON/Markdown 代码围栏")
    try:
        data = json.loads(content)
    except (TypeError, ValueError) as exc:
        failures.append(f"[问题3] 正文不是合法 JSON：{exc}")
        return
    if data != {"ok": True}:
        failures.append(f"[问题3] 正文 JSON 应严格为 {{'ok': True}}，实际={data!r}")


def _validate_messages_without_output_config(result: Dict[str, Any], index: int,
                                             failures: List[str]) -> None:
    _validate_200(result, failures, "问题3 无 output_config")
    if result["status"] == 200 and not (result.get("content") or "").strip():
        failures.append("[问题3 无 output_config] HTTP 200 但正文为空")


def _execute_output_config_case(api_client: ModelAPIClient, test_logger,
                                cid: str, title: str, format_type: str,
                                chinese: bool = False, stream: bool = False) -> None:
    case = _case(cid, title,
                 "Messages HTTP 200，正文严格为 {\"ok\": true} 且无代码围栏"
                 + ("，SSE 聚合完整" if stream else ""), "messages")
    payload = _output_config_payload(api_client, format_type, chinese, stream)
    _run(case, api_client, test_logger, [payload],
         lambda result, index, failures: _validate_output_config(
             result, index, failures, stream),
         post_func=_post_messages_stream if stream else None)


def _long_prefix() -> str:
    # 约 48 万 token 档：只覆盖客户确认官方可命中的规模，不使用短前缀。
    records = "\n".join(
        f"record-{index:05d} | glm54-cache | payload=0123456789abcdef0123456789abcdef"
        for index in range(1, 24001)
    )
    return f"AGDC2-224 大前缀 {uuid.uuid4().hex}\n{records}"


def _cache_payload(api_client: ModelAPIClient, protocol: str,
                   prefix: str) -> Dict[str, Any]:
    if protocol == "chat":
        return {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": prefix}],
        }
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "input": [{"role": "user", "content": prefix}],
        }
    return {
        "model": api_client.model_name,
        "messages": [{
            "role": "user",
            "content": [{
                "type": "text", "text": prefix,
                "cache_control": {"type": "ephemeral", "ttl": "5m"},
            }],
        }],
    }


def _validate_cache(result: Dict[str, Any], index: int, protocol: str,
                    failures: List[str]) -> None:
    _validate_200(result, failures, f"问题4 {protocol} 第{index}轮")
    if result["status"] != 200:
        return
    usage = result.get("usage") or {}
    if protocol == "messages":
        write = usage.get("cache_creation_input_tokens")
        cached = usage.get("cache_read_input_tokens")
    else:
        key = "prompt_tokens_details" if protocol == "chat" else "input_tokens_details"
        details = usage.get(key) or {}
        write = details.get("cache_write_tokens")
        cached = details.get("cached_tokens", usage.get("cached_tokens"))
    if index == 1:
        if isinstance(write, bool) or not isinstance(write, int) or write <= 0:
            failures.append(f"[问题4 {protocol} 冷写] 写入量应大于 0，实际={write!r}")
        if cached not in (None, 0):
            failures.append(f"[问题4 {protocol} 冷写] cached/read 应为 0 或缺失，实际={cached!r}")
    else:
        if isinstance(cached, bool) or not isinstance(cached, int) or cached <= 0:
            failures.append(f"[问题4 {protocol} 热读] cached/read 应大于 0，实际={cached!r}")
        if write not in (None, 0):
            failures.append(f"[问题4 {protocol} 热读] 新写入应为 0 或缺失，实际={write!r}")


def _weather_tool() -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "get_weather", "description": "Get weather",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }


def _weather_payload(api_client: ModelAPIClient, protocol: str,
                     choice: str = "named") -> Dict[str, Any]:
    if protocol == "chat":
        choices = {
            "named": {"type": "function", "function": {"name": "get_weather"}},
            "auto": "auto", "required": "required", "none": "none",
        }
        if choice not in choices:
            raise ValueError(f"未知 Chat tool_choice 场景：{choice}")
        return {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "新加坡天气如何？"}],
            "tools": [_weather_tool()],
            "tool_choice": choices[choice],
            "reasoning_effort": "low", "max_tokens": 512,
        }
    if choice != "named":
        raise ValueError(f"{protocol} 截图未要求 tool_choice={choice} 场景")
    if protocol == "responses":
        return {
            "model": api_client.model_name,
            "input": [{"role": "user", "content": "新加坡天气如何？"}],
            "tools": [_weather_tool()],
            "tool_choice": {"type": "function", "name": "get_weather"},
            "reasoning_effort": "low", "max_output_tokens": 512,
        }
    return {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": [{"role": "user", "content": "新加坡天气如何？"}],
        "tools": [_weather_tool()],
        "tool_choice": {"type": "tool", "name": "get_weather"},
    }


def _validate_weather(result: Dict[str, Any], protocol: str,
                      failures: List[str]) -> None:
    _validate_200(result, failures, f"问题5 {protocol}")
    if result["status"] != 200:
        return
    data = result.get("data") or {}
    calls = []
    if protocol == "chat":
        choices = data.get("choices") or []
        calls = ((choices[0].get("message") or {}).get("tool_calls")
                 if choices else [])
    elif protocol == "responses":
        calls = [item for item in data.get("output") or []
                 if isinstance(item, dict) and item.get("type") == "function_call"]
    else:
        calls = [block for block in data.get("content") or []
                 if isinstance(block, dict) and block.get("type") == "tool_use"]
    if not calls:
        failures.append(f"[问题5 {protocol}] 未返回 get_weather 工具调用")
        return
    call = calls[0]
    if protocol == "responses":
        name = call.get("name")
        arguments = call.get("arguments")
    elif protocol == "messages":
        name = call.get("name")
        arguments = call.get("input")
    else:
        name = (call.get("function") or {}).get("name")
        arguments = (call.get("function") or {}).get("arguments")
    if name != "get_weather":
        failures.append(f"[问题5 {protocol}] 工具名={name!r}")
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except (TypeError, ValueError):
            failures.append(f"[问题5 {protocol}] 工具参数不是合法 JSON：{arguments!r}")
            return
    if not isinstance(arguments, dict) or arguments.get("city") != "Singapore":
        failures.append(f"[问题5 {protocol}] 工具参数 city 应为 Singapore，实际={arguments!r}")
    if protocol == "messages" and result.get("finish") != "tool_use":
        failures.append(f"[问题5 messages] stop_reason={result.get('finish')!r}（应 tool_use）")


def _validate_weather_auto(result: Dict[str, Any], failures: List[str]) -> None:
    _validate_200(result, failures, "问题5 Chat auto")
    if result["status"] != 200:
        return
    data = result.get("data") or {}
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    calls = message.get("tool_calls") or []
    content = str(message.get("content") or "").strip()
    if not calls and not content:
        failures.append("[问题5 Chat auto] 既无正文也无工具调用")
    elif calls:
        # auto 允许直接回答；一旦选择工具，仍须正确调用已声明函数。
        _validate_weather(result, "chat", failures)


def _validate_weather_none(result: Dict[str, Any], failures: List[str]) -> None:
    _validate_200(result, failures, "问题5 Chat none")
    if result["status"] != 200:
        return
    data = result.get("data") or {}
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    if message.get("tool_calls"):
        failures.append("[问题5 Chat none] tool_choice=none 不应返回工具调用")
    if not str(message.get("content") or "").strip():
        failures.append("[问题5 Chat none] 未返回非空正文")


def _validate_weather_required_or_none(result: Dict[str, Any], index: int,
                                       failures: List[str]) -> None:
    if index == 1:
        _validate_weather(result, "chat", failures)
    else:
        _validate_weather_none(result, failures)


@pytest.mark.shus_agdc2_224
class TestShusAGDC2_224:
    def test_01_p1_chat_file_document(self, api_client, test_logger):
        case = _case("问题1-P1-CHAT", "Chat file 七种格式文档输入",
                     "pdf/txt/doc/docx/xlsx/pptx/jsonl 均 HTTP 200 且正文含 TANK WARS",
                     "chat", len(_FILE_FORMATS))
        payloads = [_file_payload(api_client, "chat", fmt) for fmt in _FILE_FORMATS]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_02_p1_responses_file_document(self, api_client, test_logger):
        case = _case("问题1-P1-RESPONSES", "Responses input_file 七种格式文档输入",
                     "七种格式均 HTTP 200 且正文含 TANK WARS", "responses", len(_FILE_FORMATS))
        payloads = [_file_payload(api_client, "responses", fmt) for fmt in _FILE_FORMATS]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_03_p1_messages_file_document(self, api_client, test_logger):
        case = _case("问题1-P1-MESSAGES", "Messages document/base64 七种格式文档输入",
                     "七种格式均 HTTP 200 且正文含 TANK WARS", "messages", len(_FILE_FORMATS))
        payloads = [_file_payload(api_client, "messages", fmt) for fmt in _FILE_FORMATS]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_03a_p1_file_id_chat(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-ID-CHAT", "Chat file_id 上传引用 PDF",
                     "上传 user_data 文件后 file_id 引用应 HTTP 200 且读出 TANK WARS", "chat", 2)
        upload = _upload_file(api_client)
        failures: List[str] = []
        file_id = _require_file_id(upload, failures)
        if file_id:
            payload = _file_id_payload(api_client, "chat", file_id)
            _run(case, api_client, test_logger, [payload],
                 lambda result, index, failures: _validate_file(result, index, failures))
        else:
            _finish(case, failures, test_logger)

    def test_03b_p1_file_id_responses(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-ID-RESPONSES", "Responses file_id 上传引用 PDF",
                     "上传后 file_id 引用应 HTTP 200 且读出 TANK WARS", "responses", 2)
        upload = _upload_file(api_client)
        failures: List[str] = []
        file_id = _require_file_id(upload, failures)
        if file_id:
            payload = _file_id_payload(api_client, "responses", file_id)
            _run(case, api_client, test_logger, [payload],
                 lambda result, index, failures: _validate_file(result, index, failures))
        else:
            _finish(case, failures, test_logger)

    def test_03c_p1_file_id_messages(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-ID-MESSAGES", "Messages file_id 上传引用 PDF",
                     "上传后 file_id 引用应 HTTP 200 且读出 TANK WARS", "messages", 2)
        upload = _upload_file(api_client)
        failures: List[str] = []
        file_id = _require_file_id(upload, failures)
        if file_id:
            payload = _file_id_payload(api_client, "messages", file_id)
            _run(case, api_client, test_logger, [payload],
                 lambda result, index, failures: _validate_file(result, index, failures))
        else:
            _finish(case, failures, test_logger)

    def test_03d_p1_file_url_chat(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-URL-CHAT", "Chat file_url PDF 文档输入",
                     "可访问 file_url 应 HTTP 200 且读出 TANK WARS", "chat")
        url = os.environ.get("SHUS_AGDC2_224_FILE_URL", "").strip()
        if not url:
            _skip(case, "未配置 SHUS_AGDC2_224_FILE_URL（需为含 TANK WARS 的可访问 PDF）")
        payload = _file_url_payload(api_client, "chat", url)
        _run(case, api_client, test_logger, [payload],
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_03e_p1_file_url_responses(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-URL-RESPONSES", "Responses file_url PDF 文档输入",
                     "可访问 file_url 应 HTTP 200 且读出 TANK WARS", "responses")
        url = os.environ.get("SHUS_AGDC2_224_FILE_URL", "").strip()
        if not url:
            _skip(case, "未配置 SHUS_AGDC2_224_FILE_URL（需为含 TANK WARS 的可访问 PDF）")
        payload = _file_url_payload(api_client, "responses", url)
        _run(case, api_client, test_logger, [payload],
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_03f_p1_file_url_messages(self, api_client, test_logger):
        case = _case("问题1-P1-FILE-URL-MESSAGES", "Messages document URL PDF 文档输入",
                     "可访问 document URL 应 HTTP 200 且读出 TANK WARS", "messages")
        url = os.environ.get("SHUS_AGDC2_224_FILE_URL", "").strip()
        if not url:
            _skip(case, "未配置 SHUS_AGDC2_224_FILE_URL（需为含 TANK WARS 的可访问 PDF）")
        payload = _file_url_payload(api_client, "messages", url)
        _run(case, api_client, test_logger, [payload],
             lambda result, index, failures: _validate_file(result, index, failures))

    def test_03g_p1_error_missing_file_fields(self, api_client, test_logger):
        case = _case("问题1-P1-ERR-MISSING", "缺少 file_id/file_url/file_data 应 1214",
                     "Chat 缺少三类文件标识应 HTTP 400 code=1214", "chat")
        _run(case, api_client, test_logger, [_file_error_payload(api_client, "missing")],
             lambda result, index, failures: _validate_file_error(result, "1214", failures))

    def test_03h_p1_error_conflicting_file_fields(self, api_client, test_logger):
        case = _case("问题1-P1-ERR-CONFLICT", "混用 file_id/file_url/file_data 应 1215",
                     "同时携带三类文件标识应 HTTP 400 code=1215", "chat")
        _run(case, api_client, test_logger, [_file_error_payload(api_client, "conflict")],
             lambda result, index, failures: _validate_file_error(result, "1215", failures))

    def test_03i_p1_error_invalid_file_url(self, api_client, test_logger):
        case = _case("问题1-P1-ERR-URL", "无效 file_url 获取失败应 1210",
                     "无效 file_url 应 HTTP 400 code=1210", "chat")
        _run(case, api_client, test_logger, [_file_error_payload(api_client, "invalid_url")],
             lambda result, index, failures: _validate_file_error(result, "1210", failures))

    def test_03j_p1_error_unsupported_format(self, api_client, test_logger):
        case = _case("问题1-P1-ERR-FORMAT", "不支持文件格式应 1210",
                     "不支持 .exe 文件格式应 HTTP 400 code=1210", "chat")
        _run(case, api_client, test_logger, [_file_error_payload(api_client, "unsupported")],
             lambda result, index, failures: _validate_file_error(result, "1210", failures))

    def test_04_p2_assistant_empty_content_tool_history(self, api_client, test_logger):
        case = _case("问题2-P2-CHAT", "长工具历史 assistant content=[]",
                     "空数组 assistant content 放行，HTTP 200 且正文含 TANK WARS", "chat")
        _run(case, api_client, test_logger, [_tool_history_payload(api_client)],
             lambda result, index, failures: _validate_tool_history(result, index, failures))

    def test_04a_p2_assistant_empty_string_tool_history(self, api_client, test_logger):
        _execute_tool_history_case(
            api_client, test_logger, "问题2-P2-EMPTY-STRING",
            "assistant content=\"\" 空字符串工具历史", "empty_string")

    def test_04b_p2_assistant_null_content_tool_history(self, api_client, test_logger):
        _execute_tool_history_case(
            api_client, test_logger, "问题2-P2-NULL-CONTENT",
            "assistant content=null 工具历史", "null")

    def test_04c_p2_assistant_missing_content_tool_history(self, api_client, test_logger):
        _execute_tool_history_case(
            api_client, test_logger, "问题2-P2-MISSING-CONTENT",
            "assistant 缺少 content 字段工具历史", "missing")

    def test_05_p3_messages_output_config_json_schema(self, api_client, test_logger):
        _execute_output_config_case(
            api_client, test_logger, "问题3-P3-JSON-SCHEMA",
            "Messages 工单 json_schema", "json_schema")

    def test_05a_p3_messages_output_config_chinese_json_schema(self, api_client, test_logger):
        _execute_output_config_case(
            api_client, test_logger, "问题3-P3-CHINESE-JSON-SCHEMA",
            "Messages json_schema 中文提示", "json_schema", chinese=True)

    def test_05b_p3_messages_output_config_json_object(self, api_client, test_logger):
        _execute_output_config_case(
            api_client, test_logger, "问题3-P3-JSON-OBJECT",
            "Messages json_object", "json_object")

    def test_05c_p3_messages_output_config_json_schema_stream(self, api_client, test_logger):
        _execute_output_config_case(
            api_client, test_logger, "问题3-P3-JSON-SCHEMA-STREAM",
            "Messages json_schema + stream", "json_schema", stream=True)

    def test_05d_p3_messages_without_output_config(self, api_client, test_logger):
        case = _case("问题3-P3-NO-OUTPUT-CONFIG", "Messages 无 output_config 基线",
                     "Messages 无 output_config 应 HTTP 200 且正文非空", "messages")
        _run(case, api_client, test_logger,
             [_output_config_payload(api_client, include_output_config=False)],
             _validate_messages_without_output_config)

    def test_06_p4_chat_large_prefix_cache(self, api_client, test_logger):
        case = _case("问题4-P4-CHAT", "Chat 48 万 token 大前缀缓存命中",
                     "连发两次；冷写>0，热读 cached_tokens>0 且新写入为 0", "chat", 2)
        prefix = _long_prefix()
        payloads = [_cache_payload(api_client, "chat", prefix),
                    _cache_payload(api_client, "chat", prefix)]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_cache(result, index, "chat", failures))

    def test_07_p4_responses_large_prefix_cache(self, api_client, test_logger):
        case = _case("问题4-P4-RESPONSES", "Responses 48 万 token 大前缀缓存命中",
                     "连发两次；冷写>0，热读 cached_tokens>0 且新写入为 0", "responses", 2)
        prefix = _long_prefix()
        payloads = [_cache_payload(api_client, "responses", prefix),
                    _cache_payload(api_client, "responses", prefix)]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_cache(result, index, "responses", failures))

    def test_08_p4_messages_large_prefix_cache(self, api_client, test_logger):
        case = _case("问题4-P4-MESSAGES", "Messages 48 万 token 大前缀缓存命中",
                     "连发两次；cache_creation>0，第二次 cache_read>0 且新写入为 0", "messages", 2)
        prefix = _long_prefix()
        payloads = [_cache_payload(api_client, "messages", prefix),
                    _cache_payload(api_client, "messages", prefix)]
        _run(case, api_client, test_logger, payloads,
             lambda result, index, failures: _validate_cache(result, index, "messages", failures))

    def test_09_p5_chat_named_tool_choice(self, api_client, test_logger):
        case = _case("问题5-P5-CHAT", "Chat tool_choice 指定 get_weather",
                     "HTTP 200，tool_calls 调 get_weather(city=Singapore)", "chat")
        _run(case, api_client, test_logger, [_weather_payload(api_client, "chat")],
             lambda result, index, failures: _validate_weather(result, "chat", failures))

    def test_10_p5_responses_named_tool_choice(self, api_client, test_logger):
        case = _case("问题5-P5-RESPONSES", "Responses tool_choice 指定 get_weather",
                     "HTTP 200，function_call 调 get_weather(city=Singapore)", "responses")
        _run(case, api_client, test_logger, [_weather_payload(api_client, "responses")],
             lambda result, index, failures: _validate_weather(result, "responses", failures))

    def test_11_p5_messages_named_tool_choice(self, api_client, test_logger):
        case = _case("问题5-P5-MESSAGES", "Messages tool_choice=tool 指定 get_weather",
                     "HTTP 200，tool_use 调 get_weather(city=Singapore)，stop_reason=tool_use", "messages")
        _run(case, api_client, test_logger, [_weather_payload(api_client, "messages")],
             lambda result, index, failures: _validate_weather(result, "messages", failures))

    def test_12_p5_chat_auto_tool_choice(self, api_client, test_logger):
        case = _case("问题5-P5-CHAT-AUTO", "Chat tool_choice=auto 对照",
                     "HTTP 200；允许正文或工具调用，若调用则须为 get_weather(city=Singapore)", "chat")
        _run(case, api_client, test_logger, [_weather_payload(api_client, "chat", "auto")],
             lambda result, index, failures: _validate_weather_auto(result, failures))

    def test_13_p5_chat_required_none_tool_choice(self, api_client, test_logger):
        case = _case("问题5-P5-CHAT-REQUIRED-NONE", "Chat tool_choice=required/none",
                     "required 必须调 get_weather；none 不得调工具且正文非空；两轮均 HTTP 200",
                     "chat", 2)
        payloads = [_weather_payload(api_client, "chat", "required"),
                    _weather_payload(api_client, "chat", "none")]
        _run(case, api_client, test_logger, payloads, _validate_weather_required_or_none)
