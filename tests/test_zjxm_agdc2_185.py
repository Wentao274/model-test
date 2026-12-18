"""AGDC2-185 缓存写入头体一致性与 256-token 边界复验（4 用例）。

条目1校验 Msh-Usage-Cache-Write-Tokens-5m/1h 与体侧写入量同源一致；
条目2校验全新前缀按 floor(prompt_tokens/256)×256 计量，不使用 ×4/3 修账。
Chat 与 Messages 的 5m、1h 场景使用彼此独立的完整随机前缀，禁止共享缓存
条目后仍以“全新写入”为名强制正数写入。冷写、二次请求及跨块追加分别判定。

2026-12-18 官方同结构探针确认：Chat 的独立 1h 冷写进入 1h 桶；Messages 的
独立 1h 冷写在官方和供应侧均进入 5m 桶，因此 Messages 按官方实际分桶断言，
不强求 ephemeral_1h_input_tokens>0。跨块追加允许命中后写增量或未命中全量
重写：预期写入=max(0, 目标整块数×256-cache_read)。

Chat 边界按实际 prompt_tokens 动态计算；Messages 使用官方已校准的第3/4块
场景，input_tokens/cache_creation/cache_read 全量留证，不用体侧写入量反推预期。
缓存或 token 前置不满足时记 REVIEW，不冒充产品 FAIL。12 笔原始 payload 未随
工单提供，本套件为合成回归，不冒充 12 笔历史单号逐笔回放。

全轮次 recorder 保存请求、完整响应、Msh 响应头、HTTP、耗时、预期与失败原因，
由 base/zjxm_agdc2_185_html_report.py 生成专属 HTML+Markdown。默认收集排除，
仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST，不添加 P0/P1，整模块采样豁免。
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

_ZJ185_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {"chat": "/v1/chat/completions", "messages": "/v1/messages"}
_BASE_SYSTEM_PREFIX = (
    "You are a cache accounting verification assistant. This is a deliberately long "
    "system prefix designed to exceed the cache write threshold (minimum 1024 tokens) "
    "so that cache write billing fields are populated. The following block repeats filler "
    "content to pad the prefix length reliably. FILLER: The quick brown fox jumps over "
    "the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试，用于确认响应头与响应体字段的一致性。"
    "The quick brown fox jumps over the lazy dog. 缓存计费口径验证测试。"
)


def _case(cid: str, title: str, expect: str,
          endpoint: str = "chat") -> Dict[str, Any]:
    return {
        "cid": cid, "endpoint": endpoint, "path": _PATHS[endpoint],
        "rule": "AGDC2-185 缓存写入计量官方行为对齐", "title": title,
        "expect": expect, "observations": [],
    }


def _system_text(marker: str, repeat: int) -> str:
    """随机内容置于前缀开头；repeat 控制同前缀后续追加长度。"""
    return f"CACHE-NONCE-{marker} " + _BASE_SYSTEM_PREFIX + f" CACHE-NONCE-{marker}" * repeat


def _payload(api_client: ModelAPIClient, marker: str, repeat: int = 1,
             ttl: Optional[str] = None) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": _system_text(marker, repeat)},
            {"role": "user", "content": "Hi, just reply with the single word: ok"},
        ],
        "max_tokens": 16,
        "temperature": 1,
        "stream": False,
    }
    if ttl:
        payload["prompt_cache_options"] = {"mode": "implicit", "ttl": ttl}
    return payload


def _messages_payload(api_client: ModelAPIClient, marker: str, repeat: int = 1,
                      ttl: Optional[str] = None) -> Dict[str, Any]:
    system: Any = _system_text(marker, repeat)
    if ttl:
        system = [{
            "type": "text", "text": system,
            "cache_control": {"type": "ephemeral", "ttl": ttl},
        }]
    return {
        "model": api_client.model_name,
        "system": system,
        "messages": [{"role": "user", "content": "Hi, just reply with the single word: ok"}],
        "max_tokens": 16,
        "temperature": 1,
        "stream": False,
    }


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    msh_headers = {
        key: value for key, value in headers.items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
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
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"], "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") == 200,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers), "msh_headers": msh_headers,
            "content_type": content_type, "request_id": request_id,
            "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if case["endpoint"] == "messages":
        headers.update({"anthropic-version": "2023-06-01", "Authorization": None})
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/{case['path'].removeprefix('/v1/')}"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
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
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        if case["endpoint"] == "chat":
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                message = choices[0].get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
        else:
            out["finish"] = data.get("stop_reason")
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
    _append_round(case, payload, out)
    return out


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
         payload: Dict[str, Any], scene: Optional[str] = None) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = scene or f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    return _post(api_client, case, payload)


def _finish(case: Dict[str, Any], failures: List[str], test_logger,
            reviews: Optional[List[str]] = None) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    reviews = list(reviews or [])
    observations = list(case.get("observations") or []) + reviews
    verdict = "FAIL" if failures else ("REVIEW" if reviews else "PASS")
    _ZJ185_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": verdict,
        "failures": failures, "observations": observations,
        "rounds": rounds, "endpoint": case["endpoint"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    for review in reviews:
        test_logger.info("[REVIEW] %s", review)
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _header_int(headers: Dict[str, Any], name: str) -> Tuple[bool, Optional[int]]:
    raw = next((value for key, value in headers.items()
                if key.lower() == name.lower()), None)
    if raw is None:
        return False, None
    try:
        return True, int(str(raw).strip())
    except (TypeError, ValueError):
        return False, None


def _check_header_body(result: Dict[str, Any], case: Dict[str, Any], scene: str,
                       failures: List[str]) -> None:
    if result["status"] != 200:
        failures.append(f"[{scene}] HTTP {result['status']}（应 200）")
        return
    usage = result.get("usage") or {}
    if case["endpoint"] == "messages":
        write = usage.get("cache_creation_input_tokens")
        field = "usage.cache_creation_input_tokens"
    else:
        write = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens")
        field = "usage.prompt_tokens_details.cache_write_tokens"
    if not isinstance(write, int) or isinstance(write, bool):
        failures.append(f"[{scene}] {field} 缺失或不是整数: {write!r}")
        return
    headers = result.get("headers") or {}
    has_5m, value_5m = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-5m")
    has_1h, value_1h = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-1h")
    if not has_5m or not has_1h:
        failures.append(f"[{scene}] 缓存写入响应头不完整：5m={value_5m!r}, 1h={value_1h!r}")
        return
    if value_5m + value_1h != write:
        failures.append(f"[{scene}] 头体写入量不一致：响应体={write}, "
                        f"响应头合计={value_5m + value_1h}（5m={value_5m}, 1h={value_1h}）")


def _int_value(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _chat_values(result: Dict[str, Any]) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    usage = result.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    prompt = _int_value(usage.get("prompt_tokens"))
    write = _int_value(details.get("cache_write_tokens"))
    cached = _int_value(details.get("cached_tokens"))
    if cached is None:
        cached = _int_value(usage.get("cached_tokens"))
    if cached is None:
        has_cached, cached = _header_int(
            result.get("headers") or {}, "Msh-Usage-Cached-Tokens")
        if not has_cached:
            cached = None
    return prompt, cached, write


def _messages_values(result: Dict[str, Any]) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    usage = result.get("usage") or {}
    return (
        _int_value(usage.get("input_tokens")),
        _int_value(usage.get("cache_read_input_tokens")),
        _int_value(usage.get("cache_creation_input_tokens")),
    )


def _check_chat_round(case: Dict[str, Any], result: Dict[str, Any], scene: str,
                      ttl: str, mode: str, failures: List[str], reviews: List[str],
                      expected_range: Optional[Tuple[int, int]] = None) -> None:
    _check_header_body(result, case, scene, failures)
    if result.get("status") != 200:
        return
    prompt, cached, write = _chat_values(result)
    if prompt is None or cached is None or write is None:
        failures.append(
            f"[{scene}] Chat token 字段缺失或不是整数: prompt={prompt!r}, "
            f"cached={cached!r}, write={write!r}")
        return
    if expected_range and not expected_range[0] <= prompt < expected_range[1]:
        reviews.append(
            f"[{scene}] prompt_tokens={prompt} 不在 {expected_range}，样本未覆盖，不判产品")
        return
    if mode == "cold" and cached != 0:
        reviews.append(f"[{scene}] 冷写前置未满足：cached={cached}，不做公式判定")
        return
    if mode == "hit" and cached == 0:
        reviews.append(f"[{scene}] 二次请求未命中，仅核查头体，不做命中公式判定")
        return
    expected = max(0, (prompt // 256) * 256 - cached)
    if write != expected:
        failures.append(
            f"[{scene}] 写入量={write}，应为 max(0,floor({prompt}/256)×256-{cached})={expected}")
    headers = result.get("headers") or {}
    active = "1h" if ttl == "1h" else "5m"
    inactive = "5m" if active == "1h" else "1h"
    _, active_value = _header_int(headers, f"Msh-Usage-Cache-Write-Tokens-{active}")
    _, inactive_value = _header_int(headers, f"Msh-Usage-Cache-Write-Tokens-{inactive}")
    if active_value != write or inactive_value != 0:
        failures.append(
            f"[{scene}] TTL 分桶错误：{active}={active_value!r}（应 {write}），"
            f"{inactive}={inactive_value!r}（应 0）")
    expected_seconds = 3600 if ttl == "1h" else 300
    has_seconds, seconds = _header_int(headers, "Msh-Usage-Cache-Write-Ttl-Seconds")
    if not has_seconds or seconds != expected_seconds:
        failures.append(
            f"[{scene}] Ttl-Seconds={seconds!r}（{ttl} 应 {expected_seconds}）")


def _check_messages_round(case: Dict[str, Any], result: Dict[str, Any], scene: str,
                          expected_blocks: int, mode: str, failures: List[str],
                          reviews: List[str],
                          expected_range: Optional[Tuple[int, int]] = None) -> None:
    _check_header_body(result, case, scene, failures)
    if result.get("status") != 200:
        return
    input_tokens, cached, write = _messages_values(result)
    if input_tokens is None or cached is None or write is None:
        failures.append(
            f"[{scene}] Messages token 字段缺失或不是整数: input={input_tokens!r}, "
            f"cache_read={cached!r}, cache_creation={write!r}")
        return
    total_input = input_tokens + cached + write
    if expected_range and not expected_range[0] <= total_input < expected_range[1]:
        reviews.append(
            f"[{scene}] 全量输入={total_input} 不在 {expected_range}，样本未覆盖，不判产品")
        return
    if mode == "cold" and cached != 0:
        reviews.append(f"[{scene}] 冷写前置未满足：cache_read={cached}，不做公式判定")
        return
    if mode == "hit" and cached == 0:
        reviews.append(f"[{scene}] 二次请求未命中，仅核查头体，不做命中公式判定")
        return
    expected = max(0, expected_blocks * 256 - cached)
    if write != expected:
        failures.append(
            f"[{scene}] cache_creation={write}，应为 max(0,{expected_blocks}×256-{cached})={expected}；"
            f"全量输入留证={total_input}")
    # 2026-12-18 官方 Messages 实测：显式 ttl=1h 冷写同样进入 5m 桶。
    creation = (result.get("usage") or {}).get("cache_creation") or {}
    value_5m = _int_value(creation.get("ephemeral_5m_input_tokens"))
    value_1h = _int_value(creation.get("ephemeral_1h_input_tokens"))
    if value_5m != write or value_1h != 0:
        failures.append(
            f"[{scene}] Messages 官方分桶应为 5m={write}、1h=0，"
            f"实际 5m={value_5m!r}、1h={value_1h!r}")
    headers = result.get("headers") or {}
    _, header_5m = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-5m")
    _, header_1h = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-1h")
    if header_5m != write or header_1h != 0:
        failures.append(
            f"[{scene}] Messages 响应头分桶应为 5m={write}、1h=0，"
            f"实际 5m={header_5m!r}、1h={header_1h!r}")


@pytest.mark.zjxm_agdc2_185
class TestZjxmAGDC2_185:
    """AGDC2-185：双协议独立 TTL、头体一致及第 3/4 块边界复验。"""

    def test_01_cache_write_header_body_consistency(self, api_client, test_logger):
        case = _case(
            "Z01", "Chat 5m/1h 独立写入、跨块追加与头体一致",
            "独立前缀冷写按 floor(prompt/256)×256；命中写 0；跨块追加写增量或全量重写；"
            "5m/1h 分桶独立且头体一致")
        markers = {key: uuid.uuid4().hex[:14] for key in ("5m", "1h", "append")}
        scenarios = [
            ("5m 独立冷写", "5m", 1, "5m", "cold"),
            ("5m 二次请求", "5m", 1, "5m", "hit"),
            ("1h 独立冷写", "1h", 1, "1h", "cold"),
            ("1h 二次请求", "1h", 1, "1h", "hit"),
            ("跨块追加前冷写", "append", 1, "5m", "cold"),
            ("跨块追加", "append", 17, "5m", "any"),
        ]
        failures: List[str] = []
        reviews: List[str] = []
        for scene, marker_key, repeat, ttl, mode in scenarios:
            result = _run(api_client, test_logger, case,
                          _payload(api_client, markers[marker_key], repeat=repeat, ttl=ttl),
                          scene=f"Z01 {scene}")
            _check_chat_round(case, result, f"Z01 {scene}", ttl, mode, failures, reviews)
            test_logger.info("[Z01 %s] usage=%r", scene, result.get("usage") or {})
        _finish(case, failures, test_logger, reviews)

    def test_02_new_prefix_boundary_block_accounting(self, api_client, test_logger):
        case = _case(
            "Z02", "Chat 全新前缀第 3/4 块动态 floor 校验",
            "冷写 cached=0；写入量=floor(prompt_tokens/256)×256；878/1023→768，"
            "1024/1068/1075→1024；不再固定整个区间均为 1024")
        scenarios = [
            ("第 3 块边界", 1, (769, 1024)),
            ("第 4 块边界", 17, (1024, 1280)),
        ]
        failures: List[str] = []
        reviews: List[str] = []
        for scene, repeat, expected_range in scenarios:
            marker = uuid.uuid4().hex[:14]
            result = _run(api_client, test_logger, case,
                          _payload(api_client, marker, repeat=repeat, ttl="5m"),
                          scene=f"Z02 {scene}")
            _check_chat_round(case, result, f"Z02 {scene}", "5m", "cold",
                              failures, reviews, expected_range=expected_range)
            test_logger.info("[Z02 %s] usage=%r", scene, result.get("usage") or {})
        _finish(case, failures, test_logger, reviews)

    def test_03_messages_write_header_body_consistency(self, api_client, test_logger):
        case = _case(
            "Z03", "Messages 5m/1h 独立写入、跨块追加与头体一致",
            "独立前缀冷写第 3 块=768；跨块追加按 cache_read 写增量或全量重写；"
            "Messages 官方 1h 冷写也归 5m，按实际官方分桶校验且头体一致",
            endpoint="messages")
        markers = {key: uuid.uuid4().hex[:14] for key in ("5m", "1h", "append")}
        scenarios = [
            ("5m 独立冷写", "5m", 1, "5m", 3, "cold"),
            ("5m 二次请求", "5m", 1, "5m", 3, "hit"),
            ("1h 独立冷写（官方归 5m）", "1h", 1, "1h", 3, "cold"),
            ("1h 二次请求", "1h", 1, "1h", 3, "hit"),
            ("跨块追加前冷写", "append", 1, "5m", 3, "cold"),
            ("跨块追加", "append", 17, "5m", 4, "any"),
        ]
        failures: List[str] = []
        reviews: List[str] = []
        for scene, marker_key, repeat, ttl, blocks, mode in scenarios:
            result = _run(api_client, test_logger, case,
                          _messages_payload(api_client, markers[marker_key], repeat=repeat, ttl=ttl),
                          scene=f"Z03 {scene}")
            _check_messages_round(case, result, f"Z03 {scene}", blocks,
                                  mode, failures, reviews)
            test_logger.info("[Z03 %s] usage=%r", scene, result.get("usage") or {})
        _finish(case, failures, test_logger, reviews)

    def test_04_messages_boundary_block_accounting(self, api_client, test_logger):
        case = _case(
            "Z04", "Messages 全新前缀第 3/4 块独立校验",
            "冷写 cache_read=0；官方校准场景第 3 块=768、第 4 块=1024；"
            "input+cache_creation+cache_read 全量留证，不用 input_tokens 单独误判",
            endpoint="messages")
        scenarios = [
            ("第 3 块边界", 1, 3, (769, 1024)),
            ("第 4 块边界", 17, 4, (1024, 1280)),
        ]
        failures: List[str] = []
        reviews: List[str] = []
        for scene, repeat, blocks, expected_range in scenarios:
            marker = uuid.uuid4().hex[:14]
            result = _run(api_client, test_logger, case,
                          _messages_payload(api_client, marker, repeat=repeat, ttl="5m"),
                          scene=f"Z04 {scene}")
            _check_messages_round(case, result, f"Z04 {scene}", blocks,
                                  "cold", failures, reviews, expected_range=expected_range)
            test_logger.info("[Z04 %s] usage=%r", scene, result.get("usage") or {})
        _finish(case, failures, test_logger, reviews)
