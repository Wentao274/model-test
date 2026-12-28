"""掌映科技 AGDC2-225 Chat 缓存写入响应头复验（2 用例，20 轮请求）。

仅覆盖客户问题1：Chat Completions 命中缓存且正文未显示正数写入时，
msh-usage-cache-write-tokens-5m/1h 偶发同时缺失，不混入原报告 Messages
thinking_tokens 场景。

按最新用户口径：POST /v1/chat/completions，max_tokens=128；流式携带
stream_options.include_usage=true。两种模式各 5 组，每组使用新的脱敏长文本
前缀，首次请求后原样重复一次，共 2×5×2=20 轮请求。

- 首次写入：正文 cache_write_tokens>0；双 Write 头必须存在，默认 5m 桶
  等于正文实际写入量、1h=0；不写死 1280/1536。
- 重复命中：正文 cached_tokens>0，cache_write_tokens 缺失或为 0；双 Write
  头必须显式为 0，字段缺失不得按 0 处理。
- 原始异常 request：流式 202612261857346532053404351076、
  2026122618594632354357926780392；非流式
  202612261901049802627072371970、202612261902079660065687381741。

模型名由运行配置注入，不注入 temperature/top_p/seed，不新增缓存选项。
默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次生成专属 HTML+MD。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_ZYKJ225_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/chat/completions"
_WRITE_HEADERS = {
    "5m": "Msh-Usage-Cache-Write-Tokens-5m",
    "1h": "Msh-Usage-Cache-Write-Tokens-1h",
}
_GROUPS = 5
_REQUESTS_PER_CASE = _GROUPS * 2


def _case(stream: bool) -> Dict[str, Any]:
    mode = "STREAM" if stream else "NONSTREAM"
    return {
        "cid": f"P1-{mode}",
        "title": f"[AGDC2-225][问题1][P1-{mode}] Chat 缓存写入响应头复验",
        "expect": (
            "5 组独立前缀，每组首次写入+原样重复命中，共 10 轮请求；首次正文"
            "cache_write_tokens>0且5m头=正文实际写入量、1h=0；重复正文"
            "cached_tokens>0、写入缺失或0且双Write头均显式为0；缺头不得按0处理"
        ),
        "expected_rounds": _REQUESTS_PER_CASE,
        "stream": stream,
    }


def _prompt(stream: bool, round_index: int, run_id: str) -> str:
    family = 3 if stream else 4
    header = f"示例批次 2-{family}-{round_index + 2}（AGDC2-225 {run_id}）。"
    shelves = "".join(
        f"货架{index}存放蓝色文具{(index * 37) % 101}盒。"
        for index in range(200)
    )
    return f"{header}{shelves}请只回答最后一行的盒数。"


def _payload(api_client: ModelAPIClient, stream: bool, round_index: int,
             run_id: str) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "max_tokens": 128,
        "messages": [{
            "role": "user",
            "content": _prompt(stream, round_index, run_id),
        }],
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _display_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: value for key, value in (headers or {}).items()
        if str(key).lower().startswith("msh-")
        or str(key).lower() in {"x-request-id", "x-oneapi-request-id"}
    }


def _post(api_client: ModelAPIClient, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _PATH, "stream": stream, "scene": _CURRENT_SCENE})
    url = f"{api_client.api_prefix}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": False, "error": None, "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id")
        )
        if stream:
            raw_lines = []
            for raw in response.iter_lines():
                if raw:
                    raw_lines.append(
                        raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            out["text"] = "\n".join(raw_lines)
            if response.status_code == 200:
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
                    if isinstance(frame.get("usage"), dict) and frame["usage"]:
                        out["usage"].update(frame["usage"])
                    choices = frame.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0] or {}
                    choice_usage = choice.get("usage")
                    if isinstance(choice_usage, dict) and choice_usage:
                        out["usage"].update(choice_usage)
                    delta = choice.get("delta") or {}
                    out["content"] += str(delta.get("content") or "")
                    out["reasoning"] += str(delta.get("reasoning_content") or "")
                    if choice.get("finish_reason"):
                        out["finish"] = choice["finish_reason"]
        else:
            out["text"] = response.text or ""
            try:
                data = response.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                out["data"] = data
                out["request_id"] = out["request_id"] or data.get("id")
                out["usage"] = data.get("usage") or {}
                out["error"] = data.get("error")
                choices = data.get("choices") or []
                if choices:
                    choice = choices[0] or {}
                    message = choice.get("message") or {}
                    out["content"] = str(message.get("content") or "")
                    out["reasoning"] = str(message.get("reasoning_content") or "")
                    out["finish"] = choice.get("finish_reason")
            out["done"] = response.status_code == 200
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": _PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "msh_headers": _display_headers(out.get("headers") or {}),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:800],
            "reasoning": (out.get("reasoning") or "")[:800],
            "finish": out.get("finish"),
            "done": out.get("done"),
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _header_int(headers: Dict[str, Any], name: str) -> Tuple[bool, Optional[int]]:
    for key, value in (headers or {}).items():
        if str(key).lower() == name.lower():
            try:
                parsed = int(str(value).strip())
            except (TypeError, ValueError):
                return True, None
            return True, parsed
    return False, None


def _body_values(result: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Any, Any]:
    usage = result.get("usage")
    details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
    if not isinstance(details, dict):
        return None, None, None
    cached = details.get("cached_tokens", usage.get("cached_tokens"))
    return details, details.get("cache_write_tokens"), cached


def _validate(result: Dict[str, Any], label: str, mode: str, stream: bool,
              failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    if stream and not result.get("done"):
        failures.append(f"[{label}] 流式响应未正常收到 [DONE]")
    if not (result.get("content") or result.get("reasoning")):
        failures.append(f"[{label}] 未收到正文或思考内容")
    details, write, cached = _body_values(result)
    if details is None:
        failures.append(f"[{label}] 缺少 usage.prompt_tokens_details 对象")
        return
    headers = result.get("headers") or {}
    values = {}
    for bucket, name in _WRITE_HEADERS.items():
        present, value = _header_int(headers, name)
        if not present:
            failures.append(f"[{label}] 缺少响应头 {name}（缺失不得按0处理）")
        elif value is None or value < 0:
            failures.append(f"[{label}] {name} 应为非负整数，实际={value!r}")
        else:
            values[bucket] = value

    if mode == "cold":
        if isinstance(write, bool) or not isinstance(write, int) or write <= 0:
            failures.append(
                f"[{label}] 首次 cache_write_tokens 应为正整数，实际={write!r}")
            return
        if cached is not None and (
                isinstance(cached, bool) or not isinstance(cached, int) or cached != 0):
            failures.append(f"[{label}] 独立前缀首次 cached_tokens 应缺失或为0，实际={cached!r}")
        expected = {"5m": write, "1h": 0}
    else:
        if isinstance(cached, bool) or not isinstance(cached, int) or cached <= 0:
            failures.append(f"[{label}] 重复请求 cached_tokens 应为正整数，实际={cached!r}")
        if write is not None and (
                isinstance(write, bool) or not isinstance(write, int) or write != 0):
            failures.append(f"[{label}] 重复请求 cache_write_tokens 应缺失或为0，实际={write!r}")
        expected = {"5m": 0, "1h": 0}

    for bucket, expected_value in expected.items():
        if bucket in values and values[bucket] != expected_value:
            name = _WRITE_HEADERS[bucket]
            failures.append(
                f"[{label}] {name} 应为 {expected_value}，实际={values[bucket]!r}")


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(
            f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _ZYKJ225_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": "AGDC2-225 问题1；SA-复核报告-2-ece2386f7d3b.html case-3/4",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-225 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _execute(api_client: ModelAPIClient, test_logger, stream: bool) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = _case(stream)
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for round_index in range(_GROUPS):
        run_id = uuid.uuid4().hex
        payload = _payload(api_client, stream, round_index, run_id)
        for mode, scene_name in (("cold", "首次写入"), ("hit", "重复命中")):
            _CURRENT_SCENE = f"第{round_index + 1}轮-{scene_name}"
            result = _post(api_client, copy.deepcopy(payload), stream)
            before = len(failures)
            _validate(result, _CURRENT_SCENE, mode, stream, failures)
            round_failures = failures[before:]
            current_round = _PENDING_ROUNDS[-1]
            current_round["verdict"] = "FAIL" if round_failures else "PASS"
            current_round["failures"] = round_failures
    _finish(case, failures, test_logger)


@pytest.mark.zykj_agdc2_225
class TestZykjAGDC2_225:
    """AGDC2-225 问题1：两种模式的零值/正数缓存写入响应头。"""

    def test_01_p1_stream_cache_write_headers(self, api_client, test_logger):
        _execute(api_client, test_logger, True)

    def test_02_p1_nonstream_cache_write_headers(self, api_client, test_logger):
        _execute(api_client, test_logger, False)
