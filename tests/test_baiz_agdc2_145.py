"""白泽 AGDC2-145 MiniMax-H3 视频生成协议复验（12 场景）。

依据问题清单、产品经理口径及 image1-image4 官方截图：
- V2 JSON 建单与查询：POST /v2/video_generation；查询
  GET /v2/query/video_generation?task_id=<id>，进行态 running，成功 succeeded。
- usage：total_seconds/output_seconds/input_seconds/input_image_count/total_tokens/
  prompt_tokens/completion_tokens；文本输入 input_seconds=0。
- generate_audio 与既有 seconds/ratio/resolution 字段同时兼容。
- JSON content/image_url Base64 支持；V1 multipart input_references Base64 按原记录 400。
- frame_indices [-1,0]（图1尾/图2首）与 [0,-1]（图1首/图2尾）；
  [0,1] 非法。file_id 不支持。
- 成功视频地址取 task.content.url；失败 error.code 为数字字符串且有 message。
- 列表 page_num/page_size、video_regenration 替代 remix；删除真实 failed 任务。

仅 V2 成功任务要求 succeeded，禁止 completed。V1 multipart 同时验证 GPT 适配字段。
真实生成轮询最长 1800s，失败任务列表为空时相关两项明确 SKIP，不伪造失败任务。
"""

import copy
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

_BAIZ145_RECORDER: List[Dict[str, Any]] = []
_BAIZ145_PENDING: List[Dict[str, Any]] = []
_BAIZ145_FAILURES: List[str] = []
_BAIZ145_CURRENT: Dict[str, Any] = {}
_BAIZ145_STATE: Dict[str, Any] = {}
_POLL_INTERVAL = float(os.environ.get("BAIZ_AGDC2_145_POLL_INTERVAL", "10"))
_POLL_TIMEOUT = int(os.environ.get("BAIZ_AGDC2_145_POLL_TIMEOUT", "1800"))
_SUBMIT_TIMEOUT = int(os.environ.get("BAIZ_AGDC2_145_SUBMIT_TIMEOUT", "120"))
pytestmark = pytest.mark.baiz_agdc2_145


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe(item) for item in value]
    if isinstance(value, str) and len(value) > 800:
        return value[:80] + f"...<len={len(value)}>"
    return value


def _begin(cid: str, title: str, expect: str) -> None:
    global _BAIZ145_CURRENT
    _BAIZ145_CURRENT = {"cid": cid, "title": title, "expect": expect}
    del _BAIZ145_PENDING[:]
    del _BAIZ145_FAILURES[:]


def _check(condition: bool, message: str) -> None:
    if not condition:
        _BAIZ145_FAILURES.append(message)


def _finish() -> None:
    case = _BAIZ145_CURRENT
    rounds = list(_BAIZ145_PENDING)
    failures = list(_BAIZ145_FAILURES)
    _BAIZ145_RECORDER.append({
        **case, "verdict": "FAIL" if failures else "PASS",
        "failures": failures, "rounds": rounds,
        "req_body": rounds[-1].get("req_body") if rounds else None,
        "resp_body": rounds[-1].get("resp_body") if rounds else None,
    })
    assert not failures, f"[{case['cid']}] {case['title']} 断言失败：\n" + "\n".join(failures)


def _skip(reason: str) -> None:
    case = _BAIZ145_CURRENT
    rounds = list(_BAIZ145_PENDING)
    _BAIZ145_RECORDER.append({
        **case, "verdict": "SKIP", "failures": [], "skip_reason": reason,
        "rounds": rounds,
        "req_body": rounds[-1].get("req_body") if rounds else None,
        "resp_body": rounds[-1].get("resp_body") if rounds else None,
    })
    pytest.skip(reason)


def _record(method: str, url: str, payload: Any, response: Optional[requests.Response],
            error: Optional[str] = None) -> None:
    body = None
    text = error or ""
    if response is not None:
        text = response.text or ""
        try:
            body = response.json()
        except ValueError:
            body = None
    _BAIZ145_PENDING.append({
        "method": method, "url": url,
        "req_body": copy.deepcopy(payload),
        "req_body_display": _safe(payload),
        "resp_body": {
            "status": response.status_code if response is not None else None,
            "json": _safe(body), "raw_response": text[:12000], "error": error,
        },
    })


def _headers(api_client, json_body: bool = False) -> Dict[str, str]:
    headers = {}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    if json_body:
        headers["Content-Type"] = "application/json"
    return headers


def _v2_url(api_client, path: str) -> str:
    return f"{api_client.base_url.rstrip('/')}{path}"


def _v1_videos_url(api_client) -> str:
    return f"{api_client.api_prefix}/videos"


def _post_json(api_client, path: str, payload: Dict[str, Any]) -> Tuple[Optional[int], Any, str]:
    url = _v2_url(api_client, path)
    try:
        response = requests.post(url, json=payload, headers=_headers(api_client, True),
                                 timeout=_SUBMIT_TIMEOUT)
        try:
            body = response.json()
        except ValueError:
            body = None
        _record("POST", url, payload, response)
        return response.status_code, body, response.text or ""
    except requests.RequestException as exc:
        _record("POST", url, payload, None, str(exc))
        return None, None, str(exc)


def _get_json(api_client, path: str, params: Optional[Dict[str, Any]] = None,
              allow_404: bool = False) -> Tuple[Optional[int], Any, str]:
    url = _v2_url(api_client, path)
    try:
        response = requests.get(url, params=params, headers=_headers(api_client),
                                timeout=60)
        try:
            body = response.json()
        except ValueError:
            body = None
        _record("GET", url, params or {}, response)
        return response.status_code, body, response.text or ""
    except requests.RequestException as exc:
        _record("GET", url, params or {}, None, str(exc))
        return None, None, str(exc)


def _task(body: Any) -> Dict[str, Any]:
    if isinstance(body, dict):
        nested = body.get("task")
        if isinstance(nested, dict):
            return nested
        return body
    return {}


def _task_id(body: Any) -> Optional[str]:
    task = _task(body)
    for key in ("id", "task_id"):
        value = task.get(key)
        if value:
            return str(value)
    if isinstance(body, dict) and body.get("task_id"):
        return str(body["task_id"])
    return None


def _status(body: Any) -> str:
    return str(_task(body).get("status") or "").lower()


def _create_v2(api_client, payload: Dict[str, Any]) -> Tuple[Optional[int], Any]:
    status, body, _ = _post_json(api_client, "/v2/video_generation", payload)
    return status, body


def _query_v2(api_client, task_id: str) -> Tuple[Optional[int], Any]:
    status, body, _ = _get_json(
        api_client, "/v2/query/video_generation", {"task_id": task_id})
    return status, body


def _wait_succeeded(api_client, task_id: str) -> Dict[str, Any]:
    deadline = time.time() + _POLL_TIMEOUT
    latest: Dict[str, Any] = {}
    while time.time() < deadline:
        status, body = _query_v2(api_client, task_id)
        latest = {"http": status, "body": body}
        if status != 200:
            _check(False, f"任务查询应 HTTP 200，实际={status}, body={body!r}")
            return latest
        state = _status(body)
        if state == "succeeded":
            return latest
        if state in {"failed", "cancelled", "completed"}:
            _check(False, f"任务应以 succeeded 成功，实际终态={state}, body={body!r}")
            return latest
        _check(state in {"", "queued", "running"},
               f"任务进行态应为 running/queued，实际={state!r}")
        time.sleep(_POLL_INTERVAL)
    _check(False, f"任务 {_POLL_TIMEOUT}s 内未达到 succeeded，实际={latest!r}")
    return latest


def _require_task_running(create_status: Optional[int], body: Any) -> Optional[str]:
    _check(create_status == 200, f"V2 建单应 HTTP 200，实际={create_status}, body={body!r}")
    if create_status != 200:
        return None
    _check(_status(body) in {"running", "queued"},
           f"V2 建单进行态应为 running/queued，实际={_status(body)!r}")
    task_id = _task_id(body)
    _check(bool(task_id), f"V2 建单缺少任务 id：{body!r}")
    return task_id


def _usage_text(task: Dict[str, Any], image_count: int) -> None:
    usage = task.get("usage")
    _check(isinstance(usage, dict), f"成功任务缺 usage 对象：{task!r}")
    if not isinstance(usage, dict):
        return
    for key in ("total_seconds", "output_seconds", "input_seconds", "input_image_count",
                "total_tokens", "prompt_tokens", "completion_tokens"):
        _check(key in usage, f"usage 缺字段 {key}：{usage!r}")
    total_seconds = usage.get("total_seconds")
    output_seconds = usage.get("output_seconds")
    _check(isinstance(total_seconds, (int, float)) and not isinstance(total_seconds, bool)
           and total_seconds >= 0,
           f"total_seconds 应为非负数值，不限定 4/5 等具体值：{usage!r}")
    _check(isinstance(output_seconds, (int, float)) and not isinstance(output_seconds, bool)
           and output_seconds >= 0,
           f"output_seconds 应为非负数值，不限定 4/5 等具体值：{usage!r}")
    if isinstance(total_seconds, (int, float)) and isinstance(output_seconds, (int, float)):
        _check(total_seconds >= output_seconds,
               f"total_seconds 应不小于 output_seconds：{usage!r}")
    _check(usage.get("input_seconds") == 0, f"input_seconds 应为 0：{usage!r}")
    _check(usage.get("input_image_count") == image_count,
           f"input_image_count 应为 {image_count}：{usage!r}")
    _check(isinstance(usage.get("total_tokens"), int) and usage["total_tokens"] > 0,
           f"total_tokens 应>0：{usage!r}")
    _check(usage.get("prompt_tokens") == 0, f"prompt_tokens 应为 0：{usage!r}")
    _check(isinstance(usage.get("completion_tokens"), int) and usage["completion_tokens"] > 0,
           f"completion_tokens 应>0：{usage!r}")


def _base_v2_payload(api_client, audio: bool) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "content": [{"type": "text", "text": "清晨雪林里，一只红狐狸从左侧跑入画面，电影感。"}],
        "duration": 5,
        "resolution": "768P",
        "ratio": "16:9",
        "generate_audio": audio,
    }


def _png_data_url() -> str:
    # 1x1 红色 PNG；由固定字节构成，不读取外部图片。
    import base64
    import struct
    import zlib
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return "data:image/png;base64," + base64.b64encode(
        raw + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00\xff")) + chunk(b"IEND", b"")).decode("ascii")


def _image_payload(api_client, frame_indices: Optional[List[int]] = None) -> Dict[str, Any]:
    payload = _base_v2_payload(api_client, False)
    payload["content"].append({
        "type": "image_url", "role": "first_frame",
        "image_url": {"url": _png_data_url()},
    })
    if frame_indices is not None:
        payload["content"].append({
            "type": "image_url", "role": "last_frame",
            "image_url": {"url": _png_data_url()},
        })
        payload["frame_indices"] = frame_indices
        payload["ratio"] = "adaptive"
    return payload


def _successful_generation(api_client, payload: Dict[str, Any], image_count: int) -> Optional[str]:
    status, body = _create_v2(api_client, payload)
    task_id = _require_task_running(status, body)
    if not task_id:
        return None
    latest = _wait_succeeded(api_client, task_id)
    _check(latest.get("http") == 200, f"任务最终查询失败：{latest!r}")
    task = _task(latest.get("body"))
    _check(_status(latest.get("body")) == "succeeded",
           f"成功终态必须为 succeeded，实际={_status(latest.get('body'))!r}")
    _usage_text(task, image_count)
    return task_id


def _list_v2(api_client, page_num: int = 1, page_size: int = 20) -> Tuple[Optional[int], Any]:
    status, body, _ = _get_json(
        api_client, "/v2/query/video_generation",
        {"page_num": page_num, "page_size": page_size})
    return status, body


def _list_items(body: Any) -> List[Dict[str, Any]]:
    if isinstance(body, dict):
        for key in ("items", "tasks", "videos", "data"):
            value = body.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    if isinstance(body, list):
        return [item for item in body if isinstance(item, dict)]
    return []


def _failed_task(api_client) -> Optional[Dict[str, Any]]:
    status, body = _list_v2(api_client)
    _check(status == 200, f"失败任务列表应 HTTP 200，实际={status}, body={body!r}")
    for item in _list_items(body):
        if _status(item) == "failed":
            return item
    return None


def _submit_v1_multipart(api_client, data: Dict[str, Any]) -> Tuple[Optional[int], Any]:
    url = _v1_videos_url(api_client)
    try:
        response = requests.post(url, data=data, headers=_headers(api_client), timeout=_SUBMIT_TIMEOUT)
        try:
            body = response.json()
        except ValueError:
            body = None
        _record("POST", url, data, response)
        return response.status_code, body
    except requests.RequestException as exc:
        _record("POST", url, data, None, str(exc))
        return None, None


def _query_v1(api_client, task_id: str) -> Tuple[Optional[int], Any]:
    url = f"{_v1_videos_url(api_client)}/{task_id}"
    try:
        response = requests.get(url, headers=_headers(api_client), timeout=60)
        try:
            body = response.json()
        except ValueError:
            body = None
        _record("GET", url, {}, response)
        return response.status_code, body
    except requests.RequestException as exc:
        _record("GET", url, {}, None, str(exc))
        return None, None


def _wait_v1_succeeded(api_client, task_id: str) -> Dict[str, Any]:
    deadline = time.time() + _POLL_TIMEOUT
    latest: Dict[str, Any] = {}
    while time.time() < deadline:
        status, body = _query_v1(api_client, task_id)
        latest = {"http": status, "body": body}
        state = _status(body)
        if state == "succeeded":
            return latest
        if state in {"failed", "cancelled", "completed"}:
            _check(False, f"V1 成功终态应为 succeeded，实际={state}, body={body!r}")
            return latest
        time.sleep(_POLL_INTERVAL)
    _check(False, f"V1 任务 {_POLL_TIMEOUT}s 内未达到 succeeded：{latest!r}")
    return latest


class TestBaizAGDC2_145:
    def test_01_v2_text_video_lifecycle_and_usage(self, api_client):
        _begin("BZ145-01", "V2 文生视频全链路、usage 与 content.url",
               "建单 running/queued→succeeded；usage 完整且文本 input_image_count=0；"
               "task.content.url 可取视频；无 object/progress/seconds/size；video_regenration 替代 remix")
        task_id = _successful_generation(api_client, _base_v2_payload(api_client, True), 0)
        if not task_id:
            _finish()
            return
        _BAIZ145_STATE["baseline_task_id"] = task_id
        status, body = _query_v2(api_client, task_id)
        task = _task(body)
        url = ((task.get("content") or {}).get("url") if isinstance(task, dict) else None)
        _check(isinstance(url, str) and url.startswith("http"),
               f"成功视频地址必须位于 task.content.url：{task!r}")
        for field in ("object", "progress", "seconds", "size", "remix"):
            _check(field not in task, f"官方无 {field}，任务不应新增该字段：{task!r}")
        _check("video_regenration" in task, f"应有 video_regenration 字段：{task!r}")
        if url:
            response = requests.get(url, headers={"Range": "bytes=0-0"}, timeout=60)
            _record("GET", url, {}, response)
            _check(response.status_code in {200, 206},
                   f"task.content.url 应可下载，实际 HTTP {response.status_code}")
            response.close()
        _finish()

    def test_02_v2_generate_audio_false_supported(self, api_client):
        _begin("BZ145-02", "V2 generate_audio=false 与既有字段兼容",
               "generate_audio=false 不得 unsupported_parameter；任务 succeeded 且 usage 完整")
        _successful_generation(api_client, _base_v2_payload(api_client, False), 0)
        _finish()

    def test_03_v2_json_base64_image_url_supported(self, api_client):
        _begin("BZ145-03", "V2 JSON content/image_url Base64 首帧支持",
               "data:image/png;base64 的 image_url 建单成功；succeeded；input_image_count=1")
        _successful_generation(api_client, _image_payload(api_client), 1)
        _finish()

    def test_04_v2_frame_indices_tail_to_head(self, api_client):
        _begin("BZ145-04", "frame_indices=[-1,0]：图1尾帧到图2首帧",
               "双图 [-1,0]+ratio=adaptive 建单成功；succeeded；input_image_count=2")
        _successful_generation(api_client, _image_payload(api_client, [-1, 0]), 2)
        _finish()

    def test_05_v2_frame_indices_head_to_tail(self, api_client):
        _begin("BZ145-05", "frame_indices=[0,-1]：图1首帧到图2尾帧",
               "双图 [0,-1]+ratio=adaptive 建单成功；succeeded；input_image_count=2")
        _successful_generation(api_client, _image_payload(api_client, [0, -1]), 2)
        _finish()

    def test_06_v2_frame_indices_invalid_count_rejected(self, api_client):
        _begin("BZ145-06", "frame_indices=[0,1] 数量不匹配应拒绝",
               "双图传 [0,1] 应 HTTP 400，不得成功建单")
        status, body = _create_v2(api_client, _image_payload(api_client, [0, 1]))
        _check(status == 400, f"[0,1] 应 HTTP 400，实际={status}, body={body!r}")
        _finish()

    def test_07_v1_multipart_generate_audio_and_gpt_fields(self, api_client):
        _begin("BZ145-07", "V1 multipart generate_audio=false 与 GPT 字段兼容",
               "model/prompt/seconds/ratio/resolution/generate_audio 同时受理；succeeded")
        data = {
            "model": api_client.model_name,
            "prompt": "清晨雪林里，一只红狐狸从左侧跑入画面，电影感。",
            "seconds": "4", "ratio": "16:9", "resolution": "768P",
            "generate_audio": "false",
        }
        status, body = _submit_v1_multipart(api_client, data)
        task_id = _task_id(body)
        _check(status == 200, f"V1 multipart 建单应 HTTP 200，实际={status}, body={body!r}")
        _check(bool(task_id), f"V1 建单缺任务 id：{body!r}")
        if task_id:
            latest = _wait_v1_succeeded(api_client, task_id)
            _check(_status(latest.get("body")) == "succeeded",
                   f"V1 成功终态应为 succeeded：{latest!r}")
        _finish()

    def test_08_v1_multipart_base64_rejected(self, api_client):
        _begin("BZ145-08", "V1 multipart input_references Base64 按原记录拒绝",
               "表单字符串 input_references=data:image/png;base64 应 HTTP 400")
        data = {
            "model": api_client.model_name, "prompt": "test", "seconds": "4",
            "ratio": "16:9", "resolution": "768P",
            "input_references": _png_data_url(),
        }
        status, body = _submit_v1_multipart(api_client, data)
        _check(status == 400, f"V1 Base64 input_references 应 HTTP 400，实际={status}, body={body!r}")
        _finish()

    def test_09_v2_file_id_unsupported(self, api_client):
        _begin("BZ145-09", "V2 file_id 不支持，image_url 才可使用",
               "input_references file_id 应 HTTP 400，不得按 image_url 错误兼容")
        payload = _base_v2_payload(api_client, False)
        payload["input_references"] = [{"type": "file_id", "file_id": "file-not-exists"}]
        status, body = _create_v2(api_client, payload)
        _check(status == 400, f"file_id 应 HTTP 400，实际={status}, body={body!r}")
        _finish()

    def test_10_failed_task_error_code_and_empty_usage(self, api_client):
        _begin("BZ145-10", "真实 failed 任务数字错误码与空 usage",
               "failed 任务 error.code 为数字字符串（如 2056）且 message 非空；usage={}")
        task = _failed_task(api_client)
        if task is None:
            _skip("当前环境任务列表无 failed 任务，无法验证真实失败任务错误码")
            return
        error = task.get("error") or {}
        code = str(error.get("code") or "")
        _check(code.isdigit(), f"失败错误码应为数字字符串（如 2056）：{error!r}")
        _check(bool(str(error.get("message") or "").strip()), f"失败 message 不得为空：{error!r}")
        _check(task.get("usage") == {}, f"失败任务 usage 应为空对象：{task.get('usage')!r}")
        _finish()

    def test_11_delete_real_failed_task(self, api_client):
        _begin("BZ145-11", "DELETE 删除真实 failed 任务",
               "DELETE /v2/video_generation/{id} 返回 200/204；随后查询任务 404")
        task = _failed_task(api_client)
        if task is None:
            _skip("当前环境任务列表无 failed 任务，无法验证删除真实失败任务")
            return
        task_id = _task_id(task)
        _check(bool(task_id), f"failed 任务缺 id：{task!r}")
        if not task_id:
            _finish()
            return
        url = _v2_url(api_client, f"/v2/video_generation/{task_id}")
        try:
            response = requests.delete(url, headers=_headers(api_client), timeout=60)
            _record("DELETE", url, {}, response)
            _check(response.status_code in {200, 204},
                   f"DELETE 应 200/204，实际={response.status_code}, body={response.text!r}")
            response.close()
        except requests.RequestException as exc:
            _record("DELETE", url, {}, None, str(exc))
            _check(False, f"DELETE 请求异常：{exc}")
        status, body = _query_v2(api_client, task_id)
        _check(status == 404, f"删除后查询应 404，实际={status}, body={body!r}")
        _finish()

    def test_12_v2_pagination_and_video_regenration(self, api_client):
        _begin("BZ145-12", "V2 列表 page_num/page_size 与 video_regenration",
               "列表含 items+total；baseline 任务存在；无 remix，含 video_regenration")
        task_id = _BAIZ145_STATE.get("baseline_task_id")
        if not task_id:
            _skip("BZ145-01 基线任务未成功，无法核验列表中的 video_regenration")
            return
        status, body = _list_v2(api_client, 1, 20)
        _check(status == 200, f"列表应 HTTP 200，实际={status}, body={body!r}")
        if isinstance(body, dict):
            _check("items" in body, f"列表缺 items：{body!r}")
            _check("total" in body, f"列表缺 total：{body!r}")
        items = _list_items(body)
        _check(any(_task_id(item) == task_id for item in items),
               f"列表未找到 baseline 任务 {task_id}：{body!r}")
        for item in items:
            if _task_id(item) == task_id:
                _check("remix" not in item, f"不得使用 remix 字段：{item!r}")
                _check("video_regenration" in item, f"应有 video_regenration：{item!r}")
        _finish()
