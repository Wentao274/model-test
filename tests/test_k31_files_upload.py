"""Kimi K3.1 Files API 功能验收（仅功能，不含性能场景）。

覆盖五种图片格式、MP4/MOV、purpose/格式/损坏文件、100 MiB、500 秒总时长、
删除/下载/引用安全、账号隔离及上传频率限制。Responses/Anthropic Messages 请求示例
尚未确认，不在本套件硬编码；过期、存储回收和多节点内部机制不做黑盒断言。

默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import io
import json
import os
import re
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import pytest
import requests

from base.api_client import ModelAPIClient

_RECORDER: List[Dict[str, Any]] = []
_PENDING: List[Dict[str, Any]] = []
_FIXTURES = Path(__file__).parent / "fixtures" / "files_upload"
_REAL_AI_AGENT_IMAGE = Path(__file__).parent.parent / "fixtures" / "images" / "AI_Agent.png"
_MIB = 104857600
_SECONDARY_KEY_ENV = "K31_FILES_SECONDARY_API_KEY"
_INACTIVE_KEY_ENV = "K31_FILES_INACTIVE_API_KEY"
_LIMIT_ENV = "K31_FILES_RUN_LIMIT_TESTS"
_RATE_KEY_ENV = "K31_FILES_RATE_API_KEY"
_QUOTA_KEY_ENV = "K31_FILES_QUOTA_API_KEY"
_LONG_TESTS_ENV = "K31_FILES_RUN_LONG_TESTS"
_EXPIRED_FILE_ID_ENV = "K31_FILES_EXPIRED_FILE_ID"
_IMAGE_REFERENCE_PARAM = "messages[0].content[0].image_url.url"
_STORAGE_LEAK_RE = re.compile(
    r"s3://|oss://|cos://|minio://|file://|x-amz-signature|x-amz-credential|"
    r"presigned_url|signed_url|storage_url|storage_path|bucket_name|object_key|"
    r"amazonaws\.com|myqcloud\.com|aliyuncs\.com|/mnt/|/var/lib/",
    re.IGNORECASE,
)


def _fixture(name: str) -> bytes:
    return (_FIXTURES / name).read_bytes()


def _client(api_client: ModelAPIClient, key: str, key_env: str) -> ModelAPIClient:
    clone = copy.copy(api_client)
    clone.api_key = key
    clone._k31_key_env = key_env
    clone.session = requests.Session()
    clone.session.headers.update({
        key: value for key, value in api_client.session.headers.items()
        if key.lower() != "authorization"
    })
    return clone


def _request(api_client: ModelAPIClient, method: str, path: str, scene: str,
             payload: Optional[Dict[str, Any]] = None,
             multipart: Optional[Dict[str, Any]] = None,
             stream_body: Any = None,
             request_headers: Optional[Dict[str, Optional[str]]] = None) -> Dict[str, Any]:
    url = f"{api_client.base_url}{path}"
    started = time.time()
    response = None
    out: Dict[str, Any] = {
        "status": None, "headers": {}, "text": "", "data": None,
        "request_id": None, "elapsed": 0.0, "path": path, "method": method,
    }
    headers: Dict[str, Optional[str]] = {}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    if multipart is not None and stream_body is None:
        # Session 默认携带 application/json；None 让 requests 删除该头并生成 multipart 边界。
        headers["Content-Type"] = None
    if request_headers:
        headers.update(request_headers)
    try:
        if stream_body is not None:
            response = api_client.session.post(
                url, data=stream_body, headers=headers, timeout=api_client.timeout)
        elif multipart is not None:
            response = api_client.session.post(
                url, data=multipart["data"], files=multipart["files"],
                headers=headers, timeout=api_client.timeout)
        elif method == "POST":
            response = api_client.session.post(
                url, json=payload, headers=headers, timeout=api_client.timeout)
        else:
            sender = getattr(api_client.session, method.lower())
            response = sender(url, headers=headers, timeout=api_client.timeout)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id"))
        out["text"] = response.text or ""
        try:
            out["data"] = response.json()
        except ValueError:
            out["data"] = None
    except requests.RequestException as exc:
        out["text"] = str(exc)
    finally:
        out["elapsed"] = round(time.time() - started, 3)
        if response is not None:
            response.close()
        if multipart is not None:
            file_meta = multipart["files"]["file"]
            req_body = {
                "multipart": {
                    "purpose": multipart["data"].get("purpose", "<omitted>"),
                    "file": {"filename": file_meta[0], "bytes": multipart["file_bytes"]},
                }
            }
        else:
            req_body = payload
        round_data = {
            "scene": scene, "endpoint": "files" if path.startswith("/v1/files") else "chat",
            "method": method, "path": path, "req_body": req_body,
            "auth_env": getattr(api_client, "_k31_key_env", "API_KEY"),
            "resp_body": {
                "status": out["status"], "request_id": out["request_id"],
                "data": out["data"], "text_head": out["text"][:800],
                "raw_response": out["text"], "elapsed": out["elapsed"],
            },
            "status": out["status"], "elapsed": out["elapsed"],
            "verdict": "FAIL", "failures": ["尚未执行断言"],
        }
        _PENDING.append(round_data)
        out["_round"] = round_data
    return out


def _upload(api_client: ModelAPIClient, filename: str, raw: bytes,
            purpose: Optional[str], scene: str) -> Dict[str, Any]:
    data = {} if purpose is None else {"purpose": purpose}
    multipart = {
        "data": data,
        "files": {"file": (filename, raw, "application/octet-stream")},
        "file_bytes": len(raw),
    }
    return _request(api_client, "POST", "/v1/files", scene, multipart=multipart)


def _upload_stream(api_client: ModelAPIClient, filename: str, stream: Any,
                   purpose: str, size: int, scene: str) -> Dict[str, Any]:
    """用生成器真正分块上传；requests 的 files= 会一次性 read()，不适用于慢流。"""
    boundary = f"----K31Files{time.time_ns()}{threading.get_ident()}"
    prefix = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="purpose"\r\n\r\n{purpose}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8")
    suffix = f"\r\n--{boundary}--\r\n".encode("ascii")

    def generate():
        yield prefix
        while True:
            chunk = stream.read(8192)
            if not chunk:
                break
            yield chunk
        yield suffix

    multipart = {
        "data": {"purpose": purpose},
        "files": {"file": (filename, stream, "application/octet-stream")},
        "file_bytes": size,
    }
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(prefix) + size + len(suffix)),
    }
    return _request(
        api_client, "POST", "/v1/files", scene, multipart=multipart,
        stream_body=generate(), request_headers=headers)


def _chat(api_client: ModelAPIClient, payload: Dict[str, Any], scene: str) -> Dict[str, Any]:
    return _request(api_client, "POST", "/v1/chat/completions", scene, payload)


def _get(api_client: ModelAPIClient, path: str, scene: str) -> Dict[str, Any]:
    return _request(api_client, "GET", path, scene)


def _delete(api_client: ModelAPIClient, file_id: str, scene: str) -> Dict[str, Any]:
    return _request(api_client, "DELETE", f"/v1/files/{file_id}", scene)


def _check(out: Dict[str, Any], failures: List[str],
           validator: Callable[[Dict[str, Any], List[str]], Any]) -> Any:
    local: List[str] = []
    try:
        result = validator(out, local)
    except Exception as exc:  # 断言异常也软收集，继续后续独立轮次。
        result = None
        local.append(f"断言执行异常：{type(exc).__name__}: {exc}")
    round_data = out.get("_round") or _PENDING[-1]
    failures.extend(f"{round_data['scene']}：{failure}" for failure in local)
    round_data["verdict"] = "FAIL" if local else "PASS"
    round_data["failures"] = local
    return result


def _track_created(out: Dict[str, Any], created: Set[str]) -> Optional[str]:
    data = out.get("data") or {}
    file_id = data.get("id") if isinstance(data, dict) else None
    if isinstance(file_id, str) and file_id:
        created.add(file_id)
        return file_id
    return None


def _error_info(out: Dict[str, Any]) -> tuple[Any, Any, str, Any, Optional[dict]]:
    data = out.get("data") or {}
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        return None, None, "", None, None
    return (
        error.get("code"), error.get("param"),
        str(error.get("message") or ""), error.get("type"), error,
    )


def _expect_status(out: Dict[str, Any], expected: int, failures: List[str]) -> None:
    if out.get("status") != expected:
        failures.append(f"HTTP {out.get('status')}（应 {expected}），响应={out.get('text', '')[:400]!r}")


def _expect_error(out: Dict[str, Any], failures: List[str], expected_status: int,
                  code: Optional[Any] = None, param: Optional[str] = None,
                  message_terms: tuple[str, ...] = (), *,
                  error_type: Optional[str] = None,
                  require_code_empty: bool = False,
                  message_equals: Optional[str] = None) -> bool:
    _expect_status(out, expected_status, failures)
    if failures:
        return False
    actual_code, actual_param, message, actual_type, error = _error_info(out)
    if error is None:
        failures.append(f"错误响应必须包含 error 对象，实际={out.get('data')!r}")
        return False
    if not message.strip():
        failures.append(f"error.message 必须为非空字符串：{error!r}")
    if not isinstance(actual_type, str) or not actual_type.strip():
        failures.append(f"error.type 必须为非空字符串：{error!r}")
    if code is not None and str(actual_code) != str(code):
        failures.append(f"错误码={actual_code!r}（应 {code}），message={message!r}")
    if require_code_empty and actual_code not in (None, ""):
        failures.append(f"code={actual_code!r}（按文档应无 code），message={message!r}")
    if param is not None and actual_param != param:
        failures.append(f"param={actual_param!r}（应 {param}），message={message!r}")
    if error_type is not None and actual_type != error_type:
        failures.append(f"error.type={actual_type!r}（应 {error_type}），message={message!r}")
    if message_equals is not None and message != message_equals:
        failures.append(f"message={message!r}（应精确为 {message_equals!r}）")
    lowered = message.lower()
    for term in message_terms:
        if term.lower() not in lowered:
            failures.append(f"错误消息缺少 {term!r}：{message!r}")
    return not failures


def _expect_upload(out: Dict[str, Any], failures: List[str], filename: str,
                   purpose: str, expected_bytes: Optional[int] = None) -> Optional[str]:
    _expect_status(out, 200, failures)
    if failures:
        return None
    data = out.get("data") or {}
    if data.get("object") != "file":
        failures.append(f"object 应为 file：{data!r}")
    file_id = data.get("id")
    if not isinstance(file_id, str) or not file_id.strip():
        failures.append(f"缺少有效文件 id：{data!r}")
        return None
    if data.get("filename") != filename:
        failures.append(f"filename={data.get('filename')!r}（应 {filename}）")
    if data.get("purpose") != purpose:
        failures.append(f"purpose={data.get('purpose')!r}（应 {purpose}）")
    expected_size = len(_fixture(filename)) if expected_bytes is None else expected_bytes
    if data.get("bytes") != expected_size:
        failures.append(f"bytes={data.get('bytes')!r}（应 {expected_size}）")
    if data.get("status") != "ok":
        failures.append(f"status={data.get('status')!r}（应 ok）")
    if not isinstance(data.get("created_at"), int):
        failures.append(f"created_at 不是整数：{data.get('created_at')!r}")
    if data.get("status_details") not in (None, ""):
        failures.append(f"status_details 应为空：{data.get('status_details')!r}")
    return file_id


def _expect_get(out: Dict[str, Any], failures: List[str], file_id: str,
                purpose: str) -> None:
    _expect_status(out, 200, failures)
    if failures:
        return
    data = out.get("data") or {}
    if data.get("id") != file_id:
        failures.append(f"查询 id={data.get('id')!r}（应 {file_id}）")
    if data.get("purpose") != purpose:
        failures.append(f"查询 purpose={data.get('purpose')!r}（应 {purpose}）")


def _expect_list(out: Dict[str, Any], failures: List[str],
                 expected_ids: Set[str], purpose: str,
                 expected_count: Optional[int] = None) -> None:
    _expect_status(out, 200, failures)
    if failures:
        return
    data = out.get("data")
    items = data if isinstance(data, list) else (data.get("data") or data.get("files") or [])
    listed = {item.get("id"): item for item in items if isinstance(item, dict)}
    missing = expected_ids - set(listed)
    if missing:
        failures.append(f"purpose={purpose} 列表缺少文件：{sorted(missing)}")
    if expected_count is not None and len(items) != expected_count:
        failures.append(f"purpose={purpose} 列表数量={len(items)}（应 {expected_count}）")
    for file_id, item in listed.items():
        if item.get("purpose") != purpose:
            failures.append(
                f"purpose={purpose} 过滤后的列表仍含 {file_id}，实际 purpose={item.get('purpose')!r}")


def _expect_reference(out: Dict[str, Any], failures: List[str],
                      expected_text: Optional[str] = None,
                      forbidden_terms: tuple[str, ...] = ()) -> None:
    _expect_status(out, 200, failures)
    if failures:
        return
    data = out.get("data") or {}
    if data.get("error"):
        failures.append(f"引用响应包含 error：{data['error']!r}")
    choices = data.get("choices") or []
    if not choices:
        failures.append("引用响应 choices 为空")
        return
    content = (choices[0].get("message") or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        failures.append("引用响应正文为空")
        return
    if expected_text:
        normalized = content.strip().strip(" `\"'*_").rstrip("。.!！")
        if normalized.lower() != expected_text.lower():
            failures.append(f"颜色应答应为单词 {expected_text!r}，实际={content[:200]!r}")
    lowered = content.lower()
    for term in forbidden_terms:
        if term.lower() in lowered:
            failures.append(f"引用响应包含图片不可用/不可读表述 {term!r}：{content[:300]!r}")


def _expect_stream_reference(out: Dict[str, Any], failures: List[str],
                             expected_text: Optional[str] = None) -> None:
    """解析 Chat SSE，校验正文、finish_reason=stop 和 [DONE]。"""
    _expect_status(out, 200, failures)
    if failures:
        return
    headers = {str(key).lower(): str(value) for key, value in (out.get("headers") or {}).items()}
    content_type = headers.get("content-type", "")
    if "text/event-stream" not in content_type.lower():
        failures.append(f"流式响应 Content-Type 应含 text/event-stream，实际={content_type!r}")
    content_parts: List[str] = []
    finish_reasons: List[str] = []
    event_count = 0
    done = False
    for line in (out.get("text") or "").splitlines():
        if line.lower().startswith("event:") and "error" in line.lower():
            failures.append(f"SSE 包含错误事件：{line[:200]!r}")
        if not line.startswith("data:"):
            continue
        raw_data = line[5:].strip()
        if raw_data == "[DONE]":
            done = True
            continue
        try:
            event = json.loads(raw_data)
        except (json.JSONDecodeError, TypeError):
            failures.append(f"SSE data 不是合法 JSON：{raw_data[:200]!r}")
            continue
        event_count += 1
        if isinstance(event, dict) and event.get("error"):
            failures.append(f"SSE 事件包含 error：{event['error']!r}")
        for choice in (event.get("choices") or []) if isinstance(event, dict) else []:
            delta = choice.get("delta") or {}
            piece = delta.get("content")
            if isinstance(piece, str):
                content_parts.append(piece)
            finish = choice.get("finish_reason")
            if finish is not None:
                finish_reasons.append(finish)
    content = "".join(content_parts)
    if not content.strip():
        failures.append("SSE 聚合正文为空")
    if not finish_reasons or finish_reasons[-1] != "stop":
        failures.append(f"SSE 最终 finish_reason 应为 stop，实际={finish_reasons!r}")
    if not done:
        failures.append("SSE 缺少 [DONE] 完成标记")
    if expected_text:
        normalized = content.strip().strip(" `\"'*_").rstrip("。.!！")
        if normalized.lower() != expected_text.lower():
            failures.append(f"SSE 颜色应答应为单词 {expected_text!r}，实际={content[:200]!r}")
    (out.get("_round") or _PENDING[-1])["resp_body"]["data"] = {
        "sse_event_count": event_count, "content": content,
        "finish_reasons": finish_reasons, "done": done,
    }


def _audit_no_storage_leak(observed: List[tuple[str, str]], test_logger,
                           failures: List[str]) -> None:
    """检查本用例可见响应与测试日志，不声称覆盖服务端内部日志。"""
    sources = list(observed)
    try:
        file_handlers = [
            handler for handler in test_logger.handlers
            if getattr(handler, "baseFilename", None)
        ]
        if not file_handlers:
            raise RuntimeError("未找到测试日志 FileHandler")
        for handler in test_logger.handlers:
            handler.flush()
        for handler in file_handlers:
            log_path = Path(handler.baseFilename)
            sources.append(("测试日志", log_path.read_text(encoding="utf-8", errors="replace")))
    except (OSError, RuntimeError, AttributeError) as exc:
        failures.append(f"测试日志存储地址检查无法执行：{type(exc).__name__}: {exc}")
    for source, text in sources:
        matches = sorted({match.group(0).lower() for match in _STORAGE_LEAK_RE.finditer(text)})
        if matches:
            failures.append(f"{source} 命中实际存储地址特征 {matches}（未复制泄露内容）")


def _expect_delete(out: Dict[str, Any], failures: List[str], file_id: str) -> bool:
    _expect_status(out, 200, failures)
    if failures:
        return False
    data = out.get("data") or {}
    if data.get("deleted") is not True:
        failures.append(f"deleted={data.get('deleted')!r}（应为 true）")
    if data.get("id") not in (None, file_id):
        failures.append(f"删除响应 id={data.get('id')!r}（应 {file_id}）")
    return not failures


def _cleanup(api_client: ModelAPIClient, created: Set[str], failures: List[str]) -> None:
    for file_id in sorted(created):
        out = _delete(api_client, file_id, f"CLEANUP 删除 {file_id}")
        deleted = _check(out, failures, lambda o, f: _expect_delete(o, f, file_id))
        if deleted:
            created.discard(file_id)


def _case(cid: str, title: str, expect: str, rounds: int) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "ref": "Kimi Files API 功能验收", "expect": expect,
        "expected_rounds": rounds, "protocol": "files",
    }


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING)
    del _PENDING[:]
    if len(rounds) < case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，少于计划 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["protocol"], "path": last.get("path", "/v1/files"),
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("K31 Files 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, f"[{case['cid']}] {case['title']} 断言失败:\n" + "\n".join(failures)


def _skip(case: Dict[str, Any], reason: str) -> None:
    _RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"], "verdict": "SKIP", "skip_reason": reason,
        "failures": [], "rounds": [], "endpoint": "files", "path": "/v1/files",
        "req_body": None, "resp_body": None, "status": None, "elapsed": 0,
    })
    pytest.skip(reason)


def _quota_client_or_skip(api_client: ModelAPIClient, case: Dict[str, Any],
                          long_test: bool = False) -> ModelAPIClient:
    if not os.environ.get(_QUOTA_KEY_ENV):
        _skip(case, f"未配置独立空账号 {_QUOTA_KEY_ENV}，无法安全执行配额/并发场景")
    if long_test and os.environ.get(_LONG_TESTS_ENV) != "1":
        _skip(case, f"290 秒上传超时场景默认关闭，设置 {_LONG_TESTS_ENV}=1 后执行")
    return _client(api_client, os.environ[_QUOTA_KEY_ENV], _QUOTA_KEY_ENV)


def _large_video(size: int) -> bytes:
    raw = _fixture("blue_short.mp4")
    return raw + b"\0" * (size - len(raw))


class _GatedPayload:
    """前两个上传在 EOF 前等待第三个请求完成，构造确定的并发窗口。"""

    def __init__(self, raw: bytes, ready: threading.Barrier,
                 release: threading.Event) -> None:
        self.raw = raw
        self.ready = ready
        self.release = release
        self.offset = 0

    def __len__(self) -> int:
        return len(self.raw) - self.offset

    def tell(self) -> int:
        return self.offset

    def read(self, size: int = -1) -> bytes:
        if self.offset < len(self.raw):
            end = len(self.raw) if size is None or size < 0 else min(self.offset + size, len(self.raw))
            chunk = self.raw[self.offset:end]
            self.offset = end
            return chunk
        try:
            self.ready.wait(timeout=60)
        except threading.BrokenBarrierError:
            return b""
        self.release.wait(timeout=120)
        return b""


class _SlowUploadPayload:
    """持续分块 300 秒，块间仅 10 秒，不混入 30 秒停顿超时场景。"""

    def __init__(self, raw: bytes, chunks: int = 31, interval: float = 10.0) -> None:
        chunk_size = (len(raw) + chunks - 1) // chunks
        self.chunks = [raw[index:index + chunk_size] for index in range(0, len(raw), chunk_size)]
        self.interval = interval
        self.index = 0
        self.offset = 0

    def __len__(self) -> int:
        return len(self.raw) - self.offset

    def tell(self) -> int:
        return self.offset

    @property
    def raw(self) -> bytes:
        return b"".join(self.chunks)

    def read(self, size: int = -1) -> bytes:
        if self.index >= len(self.chunks):
            return b""
        if self.index:
            time.sleep(self.interval)
        chunk = self.chunks[self.index]
        self.index += 1
        self.offset += len(chunk)
        return chunk


def _minimal_pdf() -> bytes:
    """构造带有效 xref 的最小单页 PDF，确保负向原因是类型而非损坏。"""
    stream = b"BT /F1 12 Tf 72 720 Td (K31 Files API) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii")
        + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii"))
    return bytes(pdf)


def _minimal_docx() -> bytes:
    """构造符合 OOXML 包结构的最小 DOCX，避免以损坏文件代替文档类型。"""
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
    relationships = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body><w:p><w:r><w:t>K31 Files API</w:t></w:r></w:p><w:sectPr/></w:body>
</w:document>"""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", content_types)
        package.writestr("_rels/.rels", relationships)
        package.writestr("word/document.xml", document)
    return output.getvalue()


def _reference_payload(api_client: ModelAPIClient, file_ids: List[str],
                       kind: str, text: str, stream: bool = False) -> Dict[str, Any]:
    block_type = "image_url" if kind == "image" else "video_url"
    content = [
        {"type": block_type, block_type: {"url": f"ms://{file_id}"}}
        for file_id in file_ids
    ]
    content.append({"type": "text", "text": text})
    return {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": content}],
        "stream": stream,
    }


@pytest.mark.k31_files_upload
class TestK31FilesUpload:
    def _verify_stream_reference(self, api_client, test_logger, cid: str,
                                 filename: str, purpose: str,
                                 expected_text: str) -> None:
        case = _case(
            cid, f"[K31-Files][REFERENCE][STREAM] {purpose} 流式引用",
            f"{filename} 上传一次；stream=true 返回 SSE，正文为 {expected_text}，finish_reason=stop 且收到 [DONE]", 3)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, filename, _fixture(filename), purpose, f"{purpose} 流式场景上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, filename, purpose))
            if file_id:
                payload = _reference_payload(
                    api_client, [file_id], purpose,
                    "What color is the main background? Answer with one English word.", stream=True)
                result = _chat(api_client, payload, f"{purpose} stream=true 引用")
                _check(result, failures, lambda o, f: _expect_stream_reference(o, f, expected_text))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def _verify_image_lifecycle(self, api_client, test_logger, fmt: str, cid: str,
                                upload_filename: Optional[str] = None,
                                label: Optional[str] = None,
                                fixture_path: Optional[Path] = None,
                                scene: Optional[str] = None,
                                prompt: Optional[str] = None,
                                expected_text: Optional[str] = "red",
                                forbidden_terms: tuple[str, ...] = ()) -> None:
        fixture_filename = f"red.{fmt}"
        filename = upload_filename or fixture_filename
        raw = (fixture_path or (_FIXTURES / fixture_filename)).read_bytes()
        label = label or fmt.upper()
        scene = scene or (f"IMG/{fmt}" if upload_filename is None else f"IMG/{fmt}-renamed-jpg")
        prompt = prompt or "What color is the main background of the image? Answer with one English word."
        reference_expect = (
            f"引用识别{expected_text}" if expected_text
            else "引用正文非空且不得包含图片不可读/不支持图片输入表述")
        case = _case(
            cid, f"[K31-Files][IMG][{label}] {label} 上传查询引用删除",
            f"{label}上传成功；purpose 列表/详情一致；{reference_expect}；删除后查询 404", 6)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, filename, raw, "image", f"{scene} 上传")
            _track_created(uploaded, created)
            file_id = _check(
                uploaded, failures,
                lambda o, f: _expect_upload(o, f, filename, "image", len(raw)))
            if file_id:
                got = _get(api_client, f"/v1/files/{file_id}", f"{scene} 查询")
                _check(got, failures, lambda o, f, i=file_id: _expect_get(o, f, i, "image"))
                listed = _get(api_client, "/v1/files?purpose=image", f"{scene} 列表过滤")
                _check(listed, failures, lambda o, f, i=file_id: _expect_list(o, f, {i}, "image"))
                payload = _reference_payload(api_client, [file_id], "image", prompt)
                referenced = _chat(api_client, payload, f"{scene} 引用识别")
                _check(
                    referenced, failures,
                    lambda o, f: _expect_reference(o, f, expected_text, forbidden_terms))
                deleted = _delete(api_client, file_id, f"{scene} 删除")
                deleted_ok = _check(deleted, failures, lambda o, f, i=file_id: _expect_delete(o, f, i))
                missing = _get(api_client, f"/v1/files/{file_id}", f"{scene} 删除后查询")
                missing_ok = _check(missing, failures, lambda o, f: _expect_error(o, f, 404, "file_not_found"))
                if deleted_ok and missing_ok:
                    created.discard(file_id)
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_01a_image_png_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(api_client, test_logger, "png", "K31-IMG-PNG")

    def test_01b_image_jpeg_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(api_client, test_logger, "jpeg", "K31-IMG-JPEG")

    def test_01c_image_webp_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(api_client, test_logger, "webp", "K31-IMG-WEBP")

    def test_01d_image_gif_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(api_client, test_logger, "gif", "K31-IMG-GIF")

    def test_01e_image_bmp_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(api_client, test_logger, "bmp", "K31-IMG-BMP")

    def test_01f_image_png_renamed_jpg_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(
            api_client, test_logger, "png", "K31-IMG-PNG-AS-JPG",
            upload_filename="red.jpg", label="PNG 内容改名 JPG")

    def test_01g_real_ai_agent_png_lifecycle(self, api_client, test_logger):
        self._verify_image_lifecycle(
            api_client, test_logger, "png", "K31-IMG-REAL-AI-AGENT",
            upload_filename="AI_Agent.png", label="真实 AI_Agent.png",
            fixture_path=_REAL_AI_AGENT_IMAGE, scene="IMG/real-ai-agent",
            prompt="Briefly describe the main content of this image in English.",
            expected_text=None,
            forbidden_terms=(
                "cannot read", "does not support image input",
                "do not support image input", "不支持图片", "无法读取图片", "不能读取图片"))

    def test_01h_image_stream_reference(self, api_client, test_logger):
        self._verify_stream_reference(
            api_client, test_logger, "K31-IMG-STREAM-REFERENCE", "red.png", "image", "red")

    def _verify_video_lifecycle(self, api_client, test_logger, fmt: str, cid: str) -> None:
        filename = f"blue_short.{fmt}"
        scene = f"VIDEO/{fmt}"
        case = _case(
            cid, f"[K31-Files][VIDEO][{fmt.upper()}] {fmt.upper()} 视频上传查询引用删除",
            f"{fmt.upper()} 视频上传成功；purpose 列表/详情一致；引用识别蓝色；文件全部清理", 5)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, filename, _fixture(filename), "video", f"{scene} 上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, filename, "video"))
            if file_id:
                got = _get(api_client, f"/v1/files/{file_id}", f"{scene} 查询")
                _check(got, failures, lambda o, f, i=file_id: _expect_get(o, f, i, "video"))
                listed = _get(api_client, "/v1/files?purpose=video", f"{scene} 列表过滤")
                _check(listed, failures, lambda o, f, i=file_id: _expect_list(o, f, {i}, "video"))
                payload = _reference_payload(api_client, [file_id], "video", "What color is the main background of this video? Answer with one English word.")
                referenced = _chat(api_client, payload, f"{scene} 引用识别")
                _check(referenced, failures, lambda o, f: _expect_reference(o, f, "blue"))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_02a_video_mp4_lifecycle(self, api_client, test_logger):
        self._verify_video_lifecycle(api_client, test_logger, "mp4", "K31-VIDEO-MP4")

    def test_02b_video_mov_lifecycle(self, api_client, test_logger):
        self._verify_video_lifecycle(api_client, test_logger, "mov", "K31-VIDEO-MOV")

    def test_02c_video_stream_reference(self, api_client, test_logger):
        self._verify_stream_reference(
            api_client, test_logger, "K31-VIDEO-STREAM-REFERENCE", "blue_short.mp4", "video", "blue")

    def _verify_upload_rejection(self, api_client, test_logger, cid: str,
                                 title: str, expect: str, filename: str,
                                 raw: bytes, purpose: Optional[str],
                                 code: Optional[str] = None,
                                 param: Optional[str] = None,
                                 require_code_empty: bool = False) -> None:
        case = _case(cid, f"[K31-Files][VALIDATION] {title}", expect, 1)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, filename, raw, purpose, title)
            _track_created(uploaded, created)
            _check(
                uploaded, failures,
                lambda o, f: _expect_error(
                    o, f, 400, code, param, require_code_empty=require_code_empty))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_03a_missing_purpose(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-MISSING-PURPOSE", "缺少purpose",
            "缺少 purpose 返回 400 且 param=purpose",
            "red.png", _fixture("red.png"), None, param="purpose", require_code_empty=True)

    def test_03b_invalid_purpose(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-INVALID-PURPOSE", "非法purpose",
            "purpose=document 返回 400 且 param=purpose",
            "red.png", _fixture("red.png"), "document", param="purpose", require_code_empty=True)

    def test_03c_image_content_with_video_purpose(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-IMAGE-AS-VIDEO-PURPOSE",
            "图片内容与purpose=video不一致", "图片内容声明为 video 返回 400 invalid_purpose",
            "red.png", _fixture("red.png"), "video", code="invalid_purpose")

    def test_03d_video_content_with_image_purpose(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-VIDEO-AS-IMAGE-PURPOSE",
            "视频内容与purpose=image不一致", "视频内容声明为 image 返回 400 invalid_purpose",
            "blue_short.mp4", _fixture("blue_short.mp4"), "image", code="invalid_purpose")

    def test_03e_image_content_with_video_extension(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-IMAGE-VIDEO-EXT",
            "PNG图片内容改用MP4扩展名", "PNG 内容命名为 red.mp4，即使 purpose=image 也返回 400",
            "red.mp4", _fixture("red.png"), "image")

    def test_03f_video_content_with_image_extension(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-VIDEO-IMAGE-EXT",
            "MP4视频内容改用PNG扩展名", "MP4 内容命名为 blue_short.png，即使 purpose=video 也返回 400",
            "blue_short.png", _fixture("blue_short.mp4"), "video")

    def test_03g_unsupported_svg(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-UNSUPPORTED-SVG", "不支持SVG",
            "不支持的 SVG 返回 400 invalid_file_type",
            "unsupported.svg", b"<svg>not image</svg>", "image", code="invalid_file_type")

    def test_03h_corrupt_png(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-CORRUPT-PNG", "损坏PNG图片",
            "损坏 PNG 返回 400 invalid_file_type",
            "broken.png", b"\x89PNG\r\n\x1a\nBROKEN", "image", code="invalid_file_type")

    def test_03i_unsupported_pdf(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-UNSUPPORTED-PDF", "不支持PDF文档",
            "合法 PDF 文档返回 400 invalid_file_type",
            "unsupported.pdf", _minimal_pdf(), "image", code="invalid_file_type")

    def test_03j_unsupported_docx(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-UNSUPPORTED-DOCX", "不支持DOCX文档",
            "合法 DOCX 文档返回 400 invalid_file_type",
            "unsupported.docx", _minimal_docx(), "image", code="invalid_file_type")

    def test_03k_file_extract_purpose(self, api_client, test_logger):
        self._verify_upload_rejection(
            api_client, test_logger, "K31-VALID-FILE-EXTRACT-PURPOSE", "不支持file-extract purpose",
            "合法图片搭配 purpose=file-extract 返回 400 且 param=purpose",
            "red.png", _fixture("red.png"), "file-extract", param="purpose", require_code_empty=True)

    def test_04a_size_exact_100mib(self, api_client, test_logger):
        case = _case(
            "K31-SIZE-EXACT", "[K31-Files][SIZE] 恰好100MiB上传",
            "恰好 100 MiB 的视频可上传并成功清理", 2)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            exact = _large_video(_MIB)
            uploaded = _upload(api_client, "exact.mp4", exact, "video", "100MiB精确边界")
            del exact
            _track_created(uploaded, created)
            _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "exact.mp4", "video", _MIB))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_04b_size_over_100mib(self, api_client, test_logger):
        case = _case(
            "K31-SIZE-OVER", "[K31-Files][SIZE] 100MiB+1字节拒绝",
            "100 MiB+1 字节返回 400 且 param=file", 1)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            over = _large_video(_MIB + 1)
            rejected = _upload(api_client, "over.mp4", over, "video", "100MiB+1")
            del over
            _track_created(rejected, created)
            _check(rejected, failures, lambda o, f: _expect_error(o, f, 400, None, "file", require_code_empty=True))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def _verify_duration_scenario(self, api_client, test_logger, cid: str,
                                  title: str, expect: str, names: tuple[str, ...],
                                  expected_status: int,
                                  expected_text: Optional[str] = None) -> None:
        case = _case(cid, f"[K31-Files][DURATION] {title}", expect, len(names) * 2 + 1)
        failures: List[str] = []
        created: Set[str] = set()
        file_ids: Dict[str, str] = {}
        try:
            for name in names:
                uploaded = _upload(api_client, name, _fixture(name), "video", f"{title} 上传 {name}")
                _track_created(uploaded, created)
                file_id = _check(uploaded, failures, lambda o, f, n=name: _expect_upload(o, f, n, "video"))
                if file_id:
                    file_ids[name] = file_id
            ids = [file_ids.get(name, f"unavailable_{name}") for name in names]
            payload = _reference_payload(api_client, ids, "video", "请只回答主要背景颜色，一个英文单词。")
            result = _chat(api_client, payload, f"{title} 引用")
            if expected_status == 200:
                _check(result, failures, lambda o, f: _expect_reference(o, f, expected_text))
            else:
                _check(result, failures, lambda o, f: _expect_error(o, f, 400, "video_duration_exceeded"))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_05a_single_video_500_seconds(self, api_client, test_logger):
        self._verify_duration_scenario(
            api_client, test_logger, "K31-DURATION-SINGLE-500", "单视频500秒",
            "单个 500 秒视频可成功引用", ("duration_500.mp4",), 200, "blue")

    def test_05b_single_video_501_seconds(self, api_client, test_logger):
        self._verify_duration_scenario(
            api_client, test_logger, "K31-DURATION-SINGLE-501", "单视频501秒",
            "单个 501 秒视频引用返回 400 video_duration_exceeded",
            ("duration_501.mp4",), 400)

    def test_05c_multiple_videos_500_seconds(self, api_client, test_logger):
        self._verify_duration_scenario(
            api_client, test_logger, "K31-DURATION-MULTI-500", "多视频累计500秒",
            "两个视频累计 500 秒可成功引用",
            ("pair_250a.mp4", "pair_250b.mp4"), 200)

    def test_05d_multiple_videos_501_seconds(self, api_client, test_logger):
        self._verify_duration_scenario(
            api_client, test_logger, "K31-DURATION-MULTI-501", "多视频累计501秒",
            "两个视频累计 501 秒返回 400 video_duration_exceeded",
            ("pair_250a.mp4", "pair_251b.mp4"), 400)

    def test_06a_existing_image_download_rejected(self, api_client, test_logger):
        case = _case(
            "K31-DOWNLOAD-IMAGE-REJECT", "[K31-Files][SAFETY] 现存图片下载拒绝",
            "现存图片 /content 返回 400 且 param=file_id", 3)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "现存图片下载场景上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                download = _get(api_client, f"/v1/files/{file_id}/content", "现存图片下载")
                _check(download, failures, lambda o, f: _expect_error(o, f, 400, None, "file_id", require_code_empty=True))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_06b_delete_invalidates_file(self, api_client, test_logger):
        case = _case(
            "K31-DELETE-INVALIDATES", "[K31-Files][SAFETY] 删除后查询与引用失效",
            "删除成功；删除后查询 404，引用 400 file_not_found", 4)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "删除失效场景上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                deleted = _delete(api_client, file_id, "删除文件")
                deleted_ok = _check(deleted, failures, lambda o, f, i=file_id: _expect_delete(o, f, i))
                missing = _get(api_client, f"/v1/files/{file_id}", "删除后查询404")
                missing_ok = _check(missing, failures, lambda o, f: _expect_error(o, f, 404, "file_not_found"))
                if deleted_ok and missing_ok:
                    created.discard(file_id)
                payload = _reference_payload(api_client, [file_id], "image", "请读取图片")
                deleted_ref = _chat(api_client, payload, "删除后引用")
                _check(deleted_ref, failures, lambda o, f: _expect_error(o, f, 400, "file_not_found", _IMAGE_REFERENCE_PARAM))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_06c_nonexistent_file_reference(self, api_client, test_logger):
        case = _case(
            "K31-REFERENCE-NONEXISTENT", "[K31-Files][SAFETY] 不存在文件引用",
            "不存在的 file_id 引用返回 400 file_not_found", 1)
        failures: List[str] = []
        payload = _reference_payload(api_client, ["file_not_exists"], "image", "请读取图片")
        invalid = _chat(api_client, payload, "不存在file_id引用")
        _check(invalid, failures, lambda o, f: _expect_error(o, f, 400, "file_not_found", _IMAGE_REFERENCE_PARAM))
        _finish(case, failures, test_logger)

    def _verify_wrong_content_block(self, api_client, test_logger, cid: str,
                                    filename: str, purpose: str,
                                    wrong_block: str) -> None:
        block_name = f"{wrong_block}_url"
        case = _case(
            cid, f"[K31-Files][REFERENCE][VALIDATION] {filename} 放入 {block_name}",
            f"{purpose} 文件放入 {block_name} 必须返回 400", 3)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, filename, _fixture(filename), purpose, f"错误内容块场景上传 {filename}")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, filename, purpose))
            if file_id:
                payload = _reference_payload(api_client, [file_id], wrong_block, "请读取文件")
                result = _chat(api_client, payload, f"{filename} 错误放入 {wrong_block}")
                _check(result, failures, lambda o, f: _expect_error(o, f, 400, "invalid_file_type"))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_06d_image_file_in_video_url_rejected(self, api_client, test_logger):
        self._verify_wrong_content_block(
            api_client, test_logger, "K31-REFERENCE-IMAGE-IN-VIDEO-URL",
            "red.png", "image", "video")

    def test_06e_video_file_in_image_url_rejected(self, api_client, test_logger):
        self._verify_wrong_content_block(
            api_client, test_logger, "K31-REFERENCE-VIDEO-IN-IMAGE-URL",
            "blue_short.mp4", "video", "image")

    def test_06f_same_file_reused_nonstream(self, api_client, test_logger):
        case = _case(
            "K31-REFERENCE-REUSE-NONSTREAM", "[K31-Files][REFERENCE] 同一文件连续两次成功引用",
            "同一 file_id 连续两次非流式引用均成功，上传次数严格为 1", 4)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "重复引用场景唯一上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                payload = _reference_payload(api_client, [file_id], "image", "What color is the main background? Answer with one English word.")
                for index in (1, 2):
                    result = _chat(api_client, payload, f"同一文件第{index}次非流式引用")
                    _check(result, failures, lambda o, f: _expect_reference(o, f, "red"))
        finally:
            _cleanup(api_client, created, failures)
        upload_count = sum(
            1 for item in _PENDING
            if item.get("method") == "POST" and item.get("path") == "/v1/files")
        if upload_count != 1:
            failures.append(f"重复引用场景上传次数={upload_count}（应严格为 1）")
        _finish(case, failures, test_logger)

    def test_06g_response_log_storage_address_audit(self, api_client, test_logger):
        case = _case(
            "K31-STORAGE-ADDRESS-AUDIT", "[K31-Files][SAFETY] 响应与日志存储地址泄露检查",
            "上传/详情/列表/引用/删除的响应头与正文及当前测试日志均不得出现实际存储地址", 5)
        failures: List[str] = []
        created: Set[str] = set()
        observed: List[tuple[str, str]] = []

        def observe(label: str, out: Dict[str, Any]) -> None:
            observed.append((
                label,
                json.dumps(out.get("headers") or {}, ensure_ascii=False)
                + "\n" + (out.get("text") or "")))

        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "存储地址审计上传")
            observe("上传响应", uploaded)
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                got = _get(api_client, f"/v1/files/{file_id}", "存储地址审计详情")
                observe("详情响应", got)
                _check(got, failures, lambda o, f, i=file_id: _expect_get(o, f, i, "image"))
                listed = _get(api_client, "/v1/files?purpose=image", "存储地址审计列表")
                observe("列表响应", listed)
                _check(listed, failures, lambda o, f, i=file_id: _expect_list(o, f, {i}, "image"))
                payload = _reference_payload(api_client, [file_id], "image", "What color is the main background? Answer with one English word.")
                referenced = _chat(api_client, payload, "存储地址审计引用")
                observe("Chat 引用响应", referenced)
                _check(referenced, failures, lambda o, f: _expect_reference(o, f, "red"))
                deleted = _delete(api_client, file_id, "存储地址审计删除")
                observe("删除响应", deleted)
                if _check(deleted, failures, lambda o, f, i=file_id: _expect_delete(o, f, i)):
                    created.discard(file_id)
        finally:
            _cleanup(api_client, created, failures)
        observed.append((
            "全部响应（含兜底清理）",
            "\n".join((item.get("resp_body") or {}).get("raw_response") or "" for item in _PENDING)))
        test_logger.info("K31 存储地址泄露审计：检查本用例可见响应与当前测试日志")
        _audit_no_storage_leak(observed, test_logger, failures)
        _finish(case, failures, test_logger)

    def test_07_cross_account_isolation(self, api_client, test_logger):
        case = _case(
            "K31-CROSS-ACCOUNT", "[K31-Files][ACCOUNT] 跨账号文件隔离",
            "其他账号查询 404、引用 400 file_not_found，不泄露文件存在性", 4)
        key = os.environ.get(_SECONDARY_KEY_ENV)
        if not key:
            _skip(case, f"未配置 {_SECONDARY_KEY_ENV}，无法验证跨账号隔离")
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "主账号上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                other = _client(api_client, key, _SECONDARY_KEY_ENV)
                got = _get(other, f"/v1/files/{file_id}", "其他账号查询")
                _check(got, failures, lambda o, f: _expect_error(o, f, 404, "file_not_found"))
                payload = _reference_payload(other, [file_id], "image", "请读取图片")
                referenced = _chat(other, payload, "其他账号引用")
                _check(referenced, failures, lambda o, f: _expect_error(o, f, 400, "file_not_found", _IMAGE_REFERENCE_PARAM))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_08_inactive_account_rejected(self, api_client, test_logger):
        case = _case(
            "K31-INACTIVE", "[K31-Files][INACTIVE] 未开通账号上传拒绝",
            "未开通账号上传返回 400 unsupported_operation", 1)
        key = os.environ.get(_INACTIVE_KEY_ENV)
        if not key:
            _skip(case, f"未配置 {_INACTIVE_KEY_ENV}，无法验证未开通账号")
        failures: List[str] = []
        created: Set[str] = set()
        other = _client(api_client, key, _INACTIVE_KEY_ENV)
        try:
            uploaded = _upload(other, "red.png", _fixture("red.png"), "image", "未开通账号上传")
            _track_created(uploaded, created)
            _check(uploaded, failures, lambda o, f: _expect_error(o, f, 400, "unsupported_operation"))
        finally:
            _cleanup(other, created, failures)
        _finish(case, failures, test_logger)

    def test_09_upload_rate_limit(self, api_client, test_logger):
        case = _case(
            "K31-RATE", "[K31-Files][RATE] 每分钟30次上传限制",
            "独立账号全新窗口前 30 次上传成功，第 31 次返回 429 rate_limit_reached_error", 61)
        key = os.environ.get(_RATE_KEY_ENV)
        if os.environ.get(_LIMIT_ENV) != "1" or not key:
            _skip(case, f"需同时设置 {_LIMIT_ENV}=1 和独立账号 {_RATE_KEY_ENV}，避免既有上传占用窗口")
        failures: List[str] = []
        created: Set[str] = set()
        rate_client = _client(api_client, key, _RATE_KEY_ENV)
        try:
            for index in range(1, 32):
                uploaded = _upload(rate_client, "red.png", _fixture("red.png"), "image", f"RATE 第{index}次上传")
                _track_created(uploaded, created)
                if index <= 30:
                    _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
                else:
                    _check(uploaded, failures, lambda o, f: _expect_error(o, f, 429, error_type="rate_limit_reached_error"))
        finally:
            _cleanup(rate_client, created, failures)
        _finish(case, failures, test_logger)

    def test_10_image_quota_and_delete_release(self, api_client, test_logger):
        case = _case(
            "K31-QUOTA-IMAGE-100-DELETE-RELEASE",
            "[K31-Files][QUOTA] 100张图片上限与删除释放配额",
            "同时保存100张后第101张返回400 file_quota_exceeded；删除1张后补传成功", 204)
        quota_client = _quota_client_or_skip(api_client, case)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            for index in range(1, 101):
                if index > 1 and (index - 1) % 30 == 0:
                    time.sleep(61)
                uploaded = _upload(quota_client, "red.png", _fixture("red.png"), "image", f"图片配额 第{index}次上传")
                _track_created(uploaded, created)
                _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            listed = _get(quota_client, "/v1/files?purpose=image", "图片配额达到100张")
            _check(listed, failures, lambda o, f: _expect_list(o, f, created, "image", 100))
            over = _upload(quota_client, "red.png", _fixture("red.png"), "image", "第101张图片超出配额")
            _track_created(over, created)
            _check(over, failures, lambda o, f: _expect_error(o, f, 400, "file_quota_exceeded"))
            if created:
                deleted_id = sorted(created)[0]
                deleted = _delete(quota_client, deleted_id, "删除1张图片释放配额")
                if _check(deleted, failures, lambda o, f, i=deleted_id: _expect_delete(o, f, i)):
                    created.discard(deleted_id)
                replacement = _upload(quota_client, "red.png", _fixture("red.png"), "image", "删除后补传图片")
                _track_created(replacement, created)
                _check(replacement, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
        finally:
            _cleanup(quota_client, created, failures)
        _finish(case, failures, test_logger)

    def test_11_video_quota_16(self, api_client, test_logger):
        case = _case(
            "K31-QUOTA-VIDEO-16", "[K31-Files][QUOTA] 16个视频上限",
            "同时保存16个视频后第17个返回400 file_quota_exceeded", 34)
        quota_client = _quota_client_or_skip(api_client, case)
        failures: List[str] = []
        created: Set[str] = set()
        time.sleep(61)
        try:
            for index in range(1, 17):
                uploaded = _upload(quota_client, "blue_short.mp4", _fixture("blue_short.mp4"), "video", f"视频配额 第{index}次上传")
                _track_created(uploaded, created)
                _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "blue_short.mp4", "video"))
            listed = _get(quota_client, "/v1/files?purpose=video", "视频配额达到16个")
            _check(listed, failures, lambda o, f: _expect_list(o, f, created, "video", 16))
            over = _upload(quota_client, "blue_short.mp4", _fixture("blue_short.mp4"), "video", "第17个视频超出配额")
            _track_created(over, created)
            _check(over, failures, lambda o, f: _expect_error(o, f, 400, "file_quota_exceeded"))
        finally:
            _cleanup(quota_client, created, failures)
        _finish(case, failures, test_logger)

    def test_12_upload_concurrency_limit_2(self, api_client, test_logger):
        case = _case(
            "K31-CONCURRENT-UPLOAD-2", "[K31-Files][RATE] 上传并发上限2",
            "前两个上传保持进行中时第三个请求返回429；前两个随后成功完成", 5)
        quota_client = _quota_client_or_skip(api_client, case)
        failures: List[str] = []
        created: Set[str] = set()
        time.sleep(61)
        raw = _fixture("red.png")
        ready = threading.Barrier(3)
        release = threading.Event()
        key = os.environ[_QUOTA_KEY_ENV]
        clients = [_client(quota_client, key, _QUOTA_KEY_ENV) for _ in range(2)]
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [
                    pool.submit(
                        _upload_stream, clients[index], "red.png",
                        _GatedPayload(raw, ready, release), "image", len(raw),
                        f"第{index + 1}个并发上传（保持进行中）")
                    for index in range(2)
                ]
                try:
                    ready.wait(timeout=60)
                    third = _upload(quota_client, "red.png", raw, "image", "第三个并发上传")
                    _track_created(third, created)
                    _check(third, failures, lambda o, f: _expect_error(o, f, 429, error_type="rate_limit_reached_error"))
                except threading.BrokenBarrierError:
                    failures.append("前两个并发上传未能进入保持窗口")
                finally:
                    release.set()
            for future in futures:
                try:
                    uploaded = future.result()
                except Exception as exc:
                    failures.append(f"前两个并发上传执行异常：{type(exc).__name__}: {exc}")
                    continue
                _track_created(uploaded, created)
                _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image", len(raw)))
        finally:
            release.set()
            _cleanup(quota_client, created, failures)
        _finish(case, failures, test_logger)

    def test_13_single_upload_total_timeout_290(self, api_client, test_logger):
        case = _case(
            "K31-UPLOAD-TOTAL-TIMEOUT-290", "[K31-Files][RATE] 单次上传总时长290秒",
            "持续分块约300秒且块间不超过10秒的上传返回408", 1)
        quota_client = _quota_client_or_skip(api_client, case, long_test=True)
        failures: List[str] = []
        created: Set[str] = set()
        raw = _fixture("red.png")
        try:
            payload = _SlowUploadPayload(raw)
            uploaded = _upload_stream(
                quota_client, "red.png", payload, "image", len(raw),
                "单次上传持续约300秒（块间10秒）")
            _track_created(uploaded, created)
            _check(uploaded, failures, lambda o, f: _expect_error(o, f, 408, "request_timeout"))
        finally:
            _cleanup(quota_client, created, failures)
        _finish(case, failures, test_logger)

    def test_14a_missing_api_key_rejected(self, api_client, test_logger):
        case = _case(
            "K31-AUTH-MISSING-KEY", "[K31-Files][AUTH] 缺少API Key",
            "不携带 Authorization 时文件列表返回401", 1)
        failures: List[str] = []
        client = _client(api_client, "", "")
        result = _get(client, "/v1/files", "缺少API Key查询文件列表")
        _check(result, failures, lambda o, f: _expect_error(o, f, 401))
        _finish(case, failures, test_logger)

    def test_14b_invalid_api_key_rejected(self, api_client, test_logger):
        case = _case(
            "K31-AUTH-INVALID-KEY", "[K31-Files][AUTH] 非法API Key",
            "使用明确非法的 API Key 查询文件列表返回401", 1)
        failures: List[str] = []
        client = _client(api_client, "definitely-invalid-k31-files-key", "K31_FILES_INVALID_API_KEY")
        result = _get(client, "/v1/files", "非法API Key查询文件列表")
        _check(result, failures, lambda o, f: _expect_error(o, f, 401))
        _finish(case, failures, test_logger)

    def test_15a_malformed_reference_uri(self, api_client, test_logger):
        case = _case(
            "K31-REFERENCE-MALFORMED-URI", "[K31-Files][REFERENCE][VALIDATION] 空ms://引用",
            "空 file_id 的 ms:// 引用返回400 invalid_request_error", 1)
        failures: List[str] = []
        payload = _reference_payload(api_client, [""], "image", "请读取图片")
        result = _chat(api_client, payload, "空ms://引用")
        _check(result, failures, lambda o, f: _expect_error(o, f, 400, "invalid_request_error"))
        _finish(case, failures, test_logger)

    def test_15b_reference_url_and_file_id_conflict(self, api_client, test_logger):
        case = _case(
            "K31-REFERENCE-URL-AND-FILE-ID", "[K31-Files][REFERENCE][VALIDATION] URL和file_id同时提供",
            "同一 image_url 位置同时提供 url 和 file_id 返回400 invalid_request_error", 3)
        failures: List[str] = []
        created: Set[str] = set()
        try:
            uploaded = _upload(api_client, "red.png", _fixture("red.png"), "image", "URL和file_id冲突场景上传")
            _track_created(uploaded, created)
            file_id = _check(uploaded, failures, lambda o, f: _expect_upload(o, f, "red.png", "image"))
            if file_id:
                payload = _reference_payload(api_client, [file_id], "image", "请读取图片")
                payload["messages"][0]["content"][0]["image_url"]["file_id"] = file_id
                result = _chat(api_client, payload, "同一位置同时提供URL和file_id")
                _check(result, failures, lambda o, f: _expect_error(o, f, 400, "invalid_request_error"))
        finally:
            _cleanup(api_client, created, failures)
        _finish(case, failures, test_logger)

    def test_16_inactive_account_reference_disabled(self, api_client, test_logger):
        case = _case(
            "K31-INACTIVE-REFERENCE-DISABLED", "[K31-Files][INACTIVE] 未开通账号引用拒绝",
            "未开通账号引用返回400 invalid_request_error，message精确为 File references are not enabled", 1)
        key = os.environ.get(_INACTIVE_KEY_ENV)
        if not key:
            _skip(case, f"未配置 {_INACTIVE_KEY_ENV}，无法验证未开通账号引用")
        failures: List[str] = []
        other = _client(api_client, key, _INACTIVE_KEY_ENV)
        payload = _reference_payload(other, ["file_not_exists"], "image", "请读取图片")
        result = _chat(other, payload, "未开通账号引用")
        _check(
            result, failures,
            lambda o, f: _expect_error(
                o, f, 400, "invalid_request_error",
                message_equals="File references are not enabled"))
        _finish(case, failures, test_logger)

    def test_17_expired_file_query_and_reference(self, api_client, test_logger):
        case = _case(
            "K31-EXPIRED-FILE-REFERENCE", "[K31-Files][EXPIRY] 过期文件查询与引用失效",
            "真实过期文件查询404，引用400 file_not_found并指出image_url引用位置", 2)
        expired_id = os.environ.get(_EXPIRED_FILE_ID_ENV, "").strip()
        if not expired_id:
            _skip(case, f"未配置 {_EXPIRED_FILE_ID_ENV}，无法在不伪造时间的情况下验证自然过期文件")
        failures: List[str] = []
        result = _get(api_client, f"/v1/files/{expired_id}", "过期文件查询")
        _check(result, failures, lambda o, f: _expect_error(o, f, 404, "file_not_found"))
        payload = _reference_payload(api_client, [expired_id], "image", "请读取图片")
        referenced = _chat(api_client, payload, "过期文件引用")
        _check(
            referenced, failures,
            lambda o, f: _expect_error(o, f, 400, "file_not_found", _IMAGE_REFERENCE_PARAM))
        _finish(case, failures, test_logger)
