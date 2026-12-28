"""白泽 AGDC2-145 MiniMax-H3 视频生成协议复验（23 场景）。

按用户指定归属规则：一个客户问题可对应多个用例，但一个用例只能归属一个
客户问题；标题必须包含工单号和问题编号。协议默认使用 V2，只有原始资料或
开发明确指定 V1 的场景才使用 /v1。

- 问题1（V2 端点）：BZ145-01/12，覆盖 V2 生命周期、content.url、列表及
  video_regenration，不断言问题2的 usage。
- 问题2（usage）：BZ145-10/15/16/17，分别覆盖 failed 空 usage、文本/单图/
  双图成功 usage；其他问题用例不得复用这些计量判据。
- 问题3（generate_audio）：BZ145-02/07，仅验证 V1 generate_audio 兼容。
- 问题4（Base64）：BZ145-03/08，分别验证 V2 JSON 支持与 V1 字符串拒绝。
- 问题5（frame_indices）：BZ145-04/05/06，覆盖 V2 合法组合与 V1 非法组合。
- 问题6（状态枚举）：BZ145-13/14，分别验证 V1 供应商状态与 V2 官方状态。
- 问题7（OpenAI Video 协议差异）：BZ145-09/11/18-23 共 8 个独立场景；
  开发确认暂不予处理，全部只登记并 pytest.skip，不发送请求，不计为 PASS。

V2 成功终态为 succeeded，V1 成功终态为 completed。V1 multipart 文本字段
必须显式编码为 multipart，不得使用 application/x-www-form-urlencoded。
真实生成轮询最长 1800s，失败任务列表为空时相关两项明确 SKIP，不伪造失败任务。
"""

import copy
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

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
_V1_STATUS_ORDER = {"queued": 0, "running": 1, "finalizing": 2, "completed": 3}
_V1_FAILURE_STATES = {"failed"}
_V2_STATUS_ORDER = {"queued": 0, "running": 1, "succeeded": 2}
_V2_FAILURE_STATES = {"failed", "cancelled"}
_P7_SKIP_REASON = "开发确认 AGDC2-145 问题7暂不予处理，仅登记场景，不执行请求"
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


def _absolute_task_url(api_client, value: Any) -> str:
    """将任务返回的绝对或相对内容地址转换为可请求 URL。"""
    if not isinstance(value, str) or not value.strip():
        return ""
    value = value.strip()
    if value.lower().startswith(("http://", "https://")):
        return value
    return urljoin(f"{api_client.base_url.rstrip('/')}/", value)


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
        if state in {"failed", "cancelled"}:
            _check(False, f"任务应以 succeeded 成功，实际终态={state}, body={body!r}")
            return latest
        if state not in {"queued", "running"}:
            _check(False, f"V2 任务进行态仅允许 queued/running，实际={state!r}；"
                          "官方完整枚举为 queued/running/succeeded/failed/cancelled")
            return latest
        time.sleep(_POLL_INTERVAL)
    _check(False, f"任务 {_POLL_TIMEOUT}s 内未达到 succeeded，实际={latest!r}")
    return latest


def _require_task_id(create_status: Optional[int], body: Any) -> Optional[str]:
    """通用建单只校验 HTTP 200 和任务 id；状态枚举由问题6独立校验。"""
    _check(create_status == 200, f"V2 建单应 HTTP 200，实际={create_status}, body={body!r}")
    if create_status != 200:
        return None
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


def _base_v2_payload(api_client, audio: Optional[bool] = None) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "content": [{"type": "text", "text": "清晨雪林里，一只红狐狸从左侧跑入画面，电影感。"}],
        "duration": 5,
        "resolution": "768P",
        "ratio": "16:9",
    }
    if audio is not None:
        payload["generate_audio"] = audio
    return payload


def _base_v1_data(api_client, audio: Optional[bool] = None) -> Dict[str, Any]:
    data = {
        "model": api_client.model_name,
        "prompt": "清晨雪林里，一只红狐狸从左侧跑入画面，电影感。",
        "seconds": "4",
        "ratio": "16:9",
        "resolution": "768P",
    }
    if audio is not None:
        data["generate_audio"] = str(audio).lower()
    return data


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


def _png_bytes() -> bytes:
    import base64
    return base64.b64decode(_png_data_url().split(",", 1)[1])


def _v1_frame_request(api_client, frame_indices: List[int]) -> Tuple[Dict[str, Any], list]:
    data = _base_v1_data(api_client)
    data.update({
        "prompt": "从首帧平滑过渡到尾帧。",
        "ratio": "adaptive",
        "frame_indices": json.dumps(frame_indices, separators=(",", ":")),
    })
    files = [
        ("input_references", ("first.png", _png_bytes(), "image/png")),
        ("input_references", ("last.png", _png_bytes(), "image/png")),
    ]
    return data, files


def _image_payload(api_client, frame_indices: Optional[List[int]] = None) -> Dict[str, Any]:
    payload = _base_v2_payload(api_client)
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


def _successful_generation(api_client, payload: Dict[str, Any]) -> Optional[str]:
    """仅验证 V2 建单 id 与成功终态；建单状态枚举归问题6，usage 归问题2。"""
    status, body = _create_v2(api_client, payload)
    task_id = _require_task_id(status, body)
    if not task_id:
        return None
    latest = _wait_succeeded(api_client, task_id)
    _check(latest.get("http") == 200, f"任务最终查询失败：{latest!r}")
    _check(_status(latest.get("body")) == "succeeded",
           f"成功终态必须为 succeeded，实际={_status(latest.get('body'))!r}")
    return task_id


def _successful_usage_generation(api_client, payload: Dict[str, Any],
                                 image_count: int) -> None:
    """问题2专用：独立建单并校验成功任务 usage，不与其他问题共用。"""
    task_id = _successful_generation(api_client, payload)
    if not task_id:
        return
    status, body = _query_v2(api_client, task_id)
    _check(status == 200, f"问题2 usage 查询应 HTTP 200，实际={status}, body={body!r}")
    _usage_text(_task(body), image_count)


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


def _submit_v1_multipart(api_client, data: Dict[str, Any],
                         files: Optional[List[Tuple[str, Any]]] = None
                         ) -> Tuple[Optional[int], Any]:
    url = _v1_videos_url(api_client)
    multipart = [(key, (None, str(value))) for key, value in data.items()]
    multipart.extend(files or [])
    record_data = copy.deepcopy(data)
    if files:
        record_data["input_references"] = [meta[0] for _, meta in files]
    try:
        response = requests.post(
            url, files=multipart, headers=_headers(api_client),
            timeout=_SUBMIT_TIMEOUT)
        try:
            body = response.json()
        except ValueError:
            body = None
        _record("POST", url, record_data, response)
        return response.status_code, body
    except requests.RequestException as exc:
        _record("POST", url, record_data, None, str(exc))
        return None, None


def _successful_v1_generation(api_client, data: Dict[str, Any],
                              files: Optional[List[Tuple[str, Any]]] = None
                              ) -> Optional[str]:
    status, body = _submit_v1_multipart(api_client, data, files)
    task_id = _task_id(body)
    _check(status == 200, f"V1 multipart 建单应 HTTP 200，实际={status}, body={body!r}")
    _check(bool(task_id), f"V1 建单缺任务 id：{body!r}")
    if not task_id:
        return None
    latest = _wait_v1_completed(api_client, task_id)
    _check(latest.get("http") == 200, f"V1 任务最终查询失败：{latest!r}")
    return task_id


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


def _list_v1(api_client, page: int = 1, size: int = 100) -> Tuple[Optional[int], Any]:
    url = f"{_v1_videos_url(api_client)}?page={page}&size={size}"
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


def _failed_task_v1(api_client) -> Optional[Dict[str, Any]]:
    status, body = _list_v1(api_client)
    _check(status == 200, f"V1 失败任务列表应 HTTP 200，实际={status}, body={body!r}")
    for item in _list_items(body):
        if _status(item) == "failed":
            return item
    return None


def _wait_v1_completed(api_client, task_id: str) -> Dict[str, Any]:
    deadline = time.time() + _POLL_TIMEOUT
    latest: Dict[str, Any] = {}
    while time.time() < deadline:
        status, body = _query_v1(api_client, task_id)
        latest = {"http": status, "body": body}
        state = _status(body)
        if state == "completed":
            return latest
        if state in {"failed", "cancelled", "succeeded"}:
            _check(False, f"V1 成功终态应为 completed，实际={state}, body={body!r}")
            return latest
        time.sleep(_POLL_INTERVAL)
    _check(False, f"V1 任务 {_POLL_TIMEOUT}s 内未达到 completed：{latest!r}")
    return latest


def _wait_status_enum(api_client, task_id: str, protocol: str,
                      initial_state: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """按协议独立校验状态枚举及前进顺序，允许跳过中间状态。"""
    if protocol == "v1":
        query = _query_v1
        order = _V1_STATUS_ORDER
        failure_states = _V1_FAILURE_STATES
        expected = "completed"
    elif protocol == "v2":
        query = _query_v2
        order = _V2_STATUS_ORDER
        failure_states = _V2_FAILURE_STATES
        expected = "succeeded"
    else:
        raise ValueError(f"未知视频协议：{protocol}")

    history = [initial_state] if initial_state else []
    if (initial_state and initial_state not in order
            and initial_state not in failure_states):
        _check(False, f"{protocol.upper()} 建单返回非法状态 {initial_state!r}")
        return {}, history

    deadline = time.time() + _POLL_TIMEOUT
    latest: Dict[str, Any] = {}
    while time.time() < deadline:
        status, body = query(api_client, task_id)
        latest = {"http": status, "body": body}
        if status != 200:
            _check(False, f"{protocol.upper()} 状态查询应 HTTP 200，"
                          f"实际={status}, body={body!r}")
            return latest, history
        state = _status(body)
        if state not in order and state not in failure_states:
            history.append(state)
            _check(False, f"{protocol.upper()} 返回非法状态 {state!r}；"
                          f"允许进行中/成功态={list(order)}，失败态={sorted(failure_states)}")
            return latest, history
        if protocol == "v1":
            phase = str(_task(body).get("phase") or "").lower()
            if phase and phase != state:
                history.append(state)
                _check(False, f"V1 phase={phase!r} 与 status={state!r} 不一致")
                return latest, history
        if state in order and history:
            previous = next((item for item in reversed(history) if item in order), None)
            if previous is not None and order[state] < order[previous]:
                history.append(state)
                _check(False, f"{protocol.upper()} 状态顺序倒退：{history}")
                return latest, history
        history.append(state)
        if state == expected:
            return latest, history
        if state in failure_states:
            _check(False, f"{protocol.upper()} 任务应以 {expected} 成功，"
                          f"实际终态={state}, body={body!r}")
            return latest, history
        time.sleep(_POLL_INTERVAL)
    _check(False, f"{protocol.upper()} 任务 {_POLL_TIMEOUT}s 内未达到 {expected}；"
                  f"状态序列={history}, 最后响应={latest!r}")
    return latest, history


class TestBaizAGDC2_145:
    def test_01_p1_v2_text_video_lifecycle(self, api_client):
        _begin("P1-01", "[AGDC2-145][问题1][P1-01] V2 文生视频全链路与 content.url",
               "建单 HTTP 200 且返回任务 id；查询到 succeeded；task.content.url 的绝对或"
               "相对地址可取视频；无 object/progress/seconds/size；video_regenration 替代 remix；"
               "本用例不断言问题2的 usage或问题6的建单状态枚举")
        task_id = _successful_generation(api_client, _base_v2_payload(api_client))
        if not task_id:
            _finish()
            return
        _BAIZ145_STATE["baseline_task_id"] = task_id
        status, body = _query_v2(api_client, task_id)
        task = _task(body)
        url = ((task.get("content") or {}).get("url") if isinstance(task, dict) else None)
        _check(isinstance(url, str) and bool(url.strip()),
               f"成功视频地址必须为 task.content.url 的非空绝对或相对路径：{task!r}")
        for field in ("object", "progress", "seconds", "size", "remix"):
            _check(field not in task, f"官方无 {field}，任务不应新增该字段：{task!r}")
        _check("video_regenration" in task, f"应有 video_regenration 字段：{task!r}")
        if isinstance(url, str) and url.strip():
            response = None
            download_url = url.strip()
            try:
                download_url = _absolute_task_url(api_client, download_url)
                headers = _headers(api_client)
                headers["Range"] = "bytes=0-0"
                response = requests.get(download_url, headers=headers, timeout=60)
                _record("GET", download_url, {}, response)
                _check(response.status_code in {200, 206},
                       f"task.content.url 应可下载，实际 HTTP {response.status_code}")
            except (requests.RequestException, ValueError) as exc:
                _record("GET", download_url, {}, None, str(exc))
                _check(False, f"task.content.url 下载异常：{exc}")
            finally:
                if response is not None:
                    response.close()
        _finish()

    def test_02_p3_v1_generate_audio_false_supported(self, api_client):
        _begin("P3-01", "[AGDC2-145][问题3][P3-01] V1 generate_audio=false 兼容",
               "generate_audio=false 不得 unsupported_parameter；任务 completed；"
               "不断言其他问题的 usage/协议字段")
        _successful_v1_generation(api_client, _base_v1_data(api_client, False))
        _finish()

    def test_03_p4_v2_json_base64_image_url_supported(self, api_client):
        _begin("P4-01", "[AGDC2-145][问题4][P4-01] V2 JSON Base64 首帧支持",
               "data:image/png;base64 的 image_url 建单成功；succeeded；"
               "不断言问题2的 usage")
        _successful_generation(api_client, _image_payload(api_client))
        _finish()

    def test_04_p5_v2_frame_indices_tail_to_head(self, api_client):
        _begin("P5-01", "[AGDC2-145][问题5][P5-01] V2 [-1,0] 图1尾帧到图2首帧",
               "双图 [-1,0]+ratio=adaptive 建单成功；succeeded；不断言问题2的 usage")
        _successful_generation(api_client, _image_payload(api_client, [-1, 0]))
        _finish()

    def test_05_p5_v2_frame_indices_head_to_tail(self, api_client):
        _begin("P5-02", "[AGDC2-145][问题5][P5-02] V2 [0,-1] 图1首帧到图2尾帧",
               "双图 [0,-1]+ratio=adaptive 建单成功；succeeded；不断言问题2的 usage")
        _successful_generation(api_client, _image_payload(api_client, [0, -1]))
        _finish()

    def test_06_p5_v1_frame_indices_invalid_count_rejected(self, api_client):
        _begin("P5-03", "[AGDC2-145][问题5][P5-03] V1 [0,1] 数量不匹配拒绝",
               "双图文件传 [0,1] 应 HTTP 400，不得成功建单；不断言其他问题")
        data, files = _v1_frame_request(api_client, [0, 1])
        status, body = _submit_v1_multipart(api_client, data, files)
        _check(status == 400, f"[0,1] 应 HTTP 400，实际={status}, body={body!r}")
        _finish()

    def test_07_p3_v1_multipart_generate_audio_and_gpt_fields(self, api_client):
        _begin("P3-02", "[AGDC2-145][问题3][P3-02] V1 generate_audio 与既有字段兼容",
               "model/prompt/seconds/ratio/resolution/generate_audio 同时受理；completed；"
               "仅归属问题3，不核验问题7的字段差异")
        _successful_v1_generation(api_client, _base_v1_data(api_client, False))
        _finish()

    def test_08_p4_v1_multipart_base64_rejected(self, api_client):
        _begin("P4-02", "[AGDC2-145][问题4][P4-02] V1 Base64 字符串拒绝",
               "表单字符串 input_references=data:image/png;base64 应 HTTP 400；"
               "仅归属问题4，不核验问题7的其他协议差异")
        data = {
            "model": api_client.model_name, "prompt": "test", "seconds": "4",
            "ratio": "16:9", "resolution": "768P",
            "input_references": _png_data_url(),
        }
        status, body = _submit_v1_multipart(api_client, data)
        _check(status == 400, f"V1 Base64 input_references 应 HTTP 400，实际={status}, body={body!r}")
        _finish()

    def test_09_p7_v1_file_id_unsupported(self, api_client):
        _begin("P7-04", "[AGDC2-145][问题7][P7-04] V1 file_id 字符串不支持",
               "开发确认问题7暂不予处理；登记 input_references=file_id 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_10_p2_failed_task_error_code_and_empty_usage(self, api_client):
        _begin("P2-04", "[AGDC2-145][问题2][P2-04] V2 failed 错误码与空 usage",
               "failed 任务 error.code 为数字字符串（如 2056）且 message 非空；usage={}；"
               "仅归属问题2的 failed 计量")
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

    def test_11_p7_delete_real_failed_task(self, api_client):
        _begin("P7-07", "[AGDC2-145][问题7][P7-07] V1 DELETE 协议差异",
               "开发确认问题7暂不予处理；登记 DELETE /v1/videos/{id} 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_12_p1_v2_pagination_and_video_regenration(self, api_client):
        _begin("P1-02", "[AGDC2-145][问题1][P1-02] V2 分页与 video_regenration",
               "列表含 items+total；baseline 任务存在；无 remix，含 video_regenration；"
               "仅归属问题1的 V2 查询接口")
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

    def test_13_p6_v1_status_enum_supplier_current(self, api_client):
        _begin("P6-01", "[AGDC2-145][问题6][P6-01] V1 供应商状态枚举与顺序",
               "queued→running→finalizing→completed；允许跳过中间态但不得倒退；"
               "failed 为合法失败枚举；不得出现 in_progress/succeeded/cancelled；"
               "phase 与 status 一致")
        status, body = _submit_v1_multipart(api_client, _base_v1_data(api_client))
        task_id = _task_id(body)
        state = _status(body)
        _check(status == 200, f"V1 状态枚举建单应 HTTP 200，实际={status}, body={body!r}")
        _check(bool(task_id), f"V1 状态枚举建单缺任务 id：{body!r}")
        _check(state in {"queued", "running"},
               f"V1 建单状态应为 queued/running，实际={state!r}")
        phase = str(_task(body).get("phase") or "").lower()
        _check(not phase or phase == state,
               f"V1 建单 phase={phase!r} 与 status={state!r} 不一致")
        if task_id:
            _wait_status_enum(api_client, task_id, "v1", state)
        _finish()

    def test_14_p6_v2_status_enum_official(self, api_client):
        _begin("P6-02", "[AGDC2-145][问题6][P6-02] V2 官方状态枚举与顺序",
               "queued→running→succeeded；允许跳过中间态但不得倒退；"
               "failed/cancelled 为合法失败枚举；不得出现 finalizing/completed/in_progress")
        status, body = _create_v2(api_client, _base_v2_payload(api_client))
        task_id = _task_id(body)
        state = _status(body)
        _check(status == 200, f"V2 状态枚举建单应 HTTP 200，实际={status}, body={body!r}")
        _check(bool(task_id), f"V2 状态枚举建单缺任务 id：{body!r}")
        _check(state in {"queued", "running"},
               f"V2 建单状态应为 queued/running，实际={state!r}")
        if task_id:
            _wait_status_enum(api_client, task_id, "v2", state)
        _finish()

    def test_15_p2_v2_text_success_usage(self, api_client):
        _begin("P2-01", "[AGDC2-145][问题2][P2-01] V2 文生成功 usage",
               "独立 V2 文生任务 succeeded；usage 七字段完整且 input_image_count=0；"
               "仅归属问题2")
        _successful_usage_generation(api_client, _base_v2_payload(api_client), 0)
        _finish()

    def test_16_p2_v2_single_image_success_usage(self, api_client):
        _begin("P2-02", "[AGDC2-145][问题2][P2-02] V2 单图成功 usage",
               "独立 V2 单图任务 succeeded；usage 七字段完整且 input_image_count=1；"
               "仅归属问题2，不断言 Base64 协议能力")
        _successful_usage_generation(api_client, _image_payload(api_client), 1)
        _finish()

    def test_17_p2_v2_dual_image_success_usage(self, api_client):
        _begin("P2-03", "[AGDC2-145][问题2][P2-03] V2 双图成功 usage",
               "独立 V2 双图任务 succeeded；usage 七字段完整且 input_image_count=2；"
               "仅归属问题2，不断言 frame_indices 语义")
        _successful_usage_generation(api_client, _image_payload(api_client, [-1, 0]), 2)
        _finish()

    def test_18_p7_v1_json_body_rejected(self, api_client):
        _begin("P7-01", "[AGDC2-145][问题7][P7-01] V1 JSON 建单协议差异",
               "开发确认问题7暂不予处理；登记 JSON POST /v1/videos 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_19_p7_v1_size_resolution_ratio(self, api_client):
        _begin("P7-02", "[AGDC2-145][问题7][P7-02] V1 size 与 resolution/ratio 差异",
               "开发确认问题7暂不予处理；登记 size/resolution/ratio 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_20_p7_v1_input_reference_field_shape(self, api_client):
        _begin("P7-03", "[AGDC2-145][问题7][P7-03] V1 input_reference 字段形态差异",
               "开发确认问题7暂不予处理；登记单复数及 multipart 文件字段场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_21_p7_v1_response_object_schema(self, api_client):
        _begin("P7-05", "[AGDC2-145][问题7][P7-05] V1 返回对象字段差异",
               "开发确认问题7暂不予处理；登记 object/progress/seconds/size 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_22_p7_v1_list_pagination(self, api_client):
        _begin("P7-06", "[AGDC2-145][问题7][P7-06] V1 列表分页协议差异",
               "开发确认问题7暂不予处理；登记 page/size 与 after/limit/order 场景，不执行请求")
        _skip(_P7_SKIP_REASON)

    def test_23_p7_v1_remix_unsupported(self, api_client):
        _begin("P7-08", "[AGDC2-145][问题7][P7-08] V1 remix 协议差异",
               "开发确认问题7暂不予处理；登记 remix 场景，不执行请求")
        _skip(_P7_SKIP_REASON)
