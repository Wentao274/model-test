"""AGDC2-185 缓存写入计量头体一致性与 256-token 边界块复验套件（4 用例）。

来源：客户条目1（响应头与响应体写入量恒差 256）及条目2（全新前缀官方
多计一个 256 块）。OpenAI Chat Completions 与 Anthropic Messages 各覆盖一组，
不添加 P0/P1 优先级 marker。

断言严格按官方行为：
- 条目1：Msh-Usage-Cache-Write-Tokens-5m + Msh-Usage-Cache-Write-Tokens-1h
  必须与 usage.prompt_tokens_details.cache_write_tokens 完全相等；不使用 ×4/3
  修账逻辑。显式 ttl=1h 时仅验证 1h 档生效及头体一致。
- 条目2：全新前缀写入量按 floor(prompt_tokens/256)×256 计算，响应头合计与
  响应体写入量必须等于该结果。769–1279 prompt tokens 的边界场景应计 4 块
  （1024 tokens），避免把不足一块的内容错误排除。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON、Msh 响应头、HTTP、
耗时、预期与失败原因，由 base/zjxm_agdc2_185_html_report.py 生成专属
HTML+Markdown。默认收集排除，仅显式 marker/文件/节点执行；不进
SPECIFIC_TEST。整模块保持原始请求参数，不参与全局采样覆盖。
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


def _payload(api_client: ModelAPIClient, marker: str, repeat: int = 1,
             ttl: Optional[str] = None) -> Dict[str, Any]:
    payload = {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": _BASE_SYSTEM_PREFIX + f" CACHE-NONCE-{marker}" * repeat},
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
    system: Any = _BASE_SYSTEM_PREFIX + f" CACHE-NONCE-{marker}" * repeat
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
         payload: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    return _post(api_client, case, payload)


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _ZJ185_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "observations": case.get("observations") or [],
        "rounds": rounds, "endpoint": case["endpoint"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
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


@pytest.mark.zjxm_agdc2_185
class TestZjxmAGDC2_185:
    """AGDC2-185：OpenAI Chat 与 Anthropic Messages 双协议缓存计量复验。"""

    def test_01_cache_write_header_body_consistency(self, api_client, test_logger):
        case = _case("Z01", "缓存写入响应头与响应体用量一致",
                     "5m+1h 响应头合计严格等于响应体 cache_write_tokens；显式 1h 生效")
        scenarios = [
            ("全新写入", 1, None),
            ("二次相同请求", 1, None),
            ("大额写入", 3, None),
            ("部分命中后追加", 2, None),
            ("显式 ttl=1h", 1, "1h"),
        ]
        failures: List[str] = []
        shared_marker = uuid.uuid4().hex[:14]
        for scene, repeat, ttl in scenarios:
            payload = _payload(api_client, shared_marker, repeat=repeat, ttl=ttl)
            result = _run(api_client, test_logger, case, payload)
            _check_header_body(result, case, f"Z01 {scene}", failures)
            usage = result.get("usage") or {}
            write = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens")
            test_logger.info("[Z01 %s] cache_write_tokens=%r, headers=%r", scene, write,
                             result.get("headers") or {})
            if ttl == "1h":
                headers = result.get("headers") or {}
                _, value_1h = _header_int(headers, "Msh-Usage-Cache-Write-Tokens-1h")
                if not isinstance(value_1h, int) or value_1h <= 0:
                    failures.append(f"[Z01 显式 ttl=1h] 1h 写入头应为正整数，实际={value_1h!r}")
                elif value_1h != write:
                    failures.append(f"[Z01 显式 ttl=1h] 1h 头={value_1h} 与响应体={write} 不一致")
                _, ttl_seconds = _header_int(headers, "Msh-Usage-Cache-Write-Ttl-Seconds")
                if ttl_seconds is not None and ttl_seconds != 3600:
                    failures.append(f"[Z01 显式 ttl=1h] Ttl-Seconds={ttl_seconds!r}（应 3600）")
        _finish(case, failures, test_logger)

    def test_02_new_prefix_boundary_block_accounting(self, api_client, test_logger):
        case = _case("Z02", "全新前缀按 256-token 整块向下取整",
                     "写入量=floor(prompt_tokens/256)×256；769–1279 tokens 应为 1024，头体一致")
        marker = uuid.uuid4().hex[:14]
        result = _run(api_client, test_logger, case, _payload(api_client, marker))
        failures: List[str] = []
        if result["status"] != 200:
            failures.append(f"[Z02] HTTP {result['status']}（应 200）")
            _finish(case, failures, test_logger)
            return
        usage = result.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens")
        if not isinstance(prompt_tokens, int) or isinstance(prompt_tokens, bool):
            failures.append(f"[Z02] 缺少整数 prompt_tokens: {prompt_tokens!r}")
            _finish(case, failures, test_logger)
            return
        if not 769 <= prompt_tokens < 1280:
            failures.append(f"[Z02] prompt_tokens={prompt_tokens} 不在 769–1279 边界区间，"
                            "无法验证官方第 4 块计入规则")
            _finish(case, failures, test_logger)
            return
        expected = (prompt_tokens // 256) * 256
        write = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens")
        test_logger.info("[Z02] prompt_tokens=%r, 官方预期写入=%r, 实际写入=%r",
                         prompt_tokens, expected, write)
        if expected != 1024:
            failures.append(f"[Z02] 边界计算异常：{prompt_tokens}//256×256={expected}（应 1024）")
        if write != expected:
            failures.append(f"[Z02] 全新前缀写入量={write!r}（官方应 {expected}，"
                            f"floor({prompt_tokens}/256)×256）")
        _check_header_body(result, case, "Z02 全新前缀边界块", failures)
        _finish(case, failures, test_logger)

    def test_03_messages_write_header_body_consistency(self, api_client, test_logger):
        case = _case("Z03", "Anthropic Messages 写入响应头与响应体用量一致",
                     "5m+1h 响应头合计严格等于 usage.cache_creation_input_tokens；显式 1h 生效",
                     endpoint="messages")
        scenarios = [
            ("全新写入", 1, None),
            ("二次相同请求", 1, None),
            ("大额写入", 3, None),
            ("部分命中后追加", 2, None),
            ("显式 ttl=1h", 1, "1h"),
        ]
        failures: List[str] = []
        shared_marker = uuid.uuid4().hex[:14]
        for scene, repeat, ttl in scenarios:
            payload = _messages_payload(api_client, shared_marker, repeat=repeat, ttl=ttl)
            result = _run(api_client, test_logger, case, payload)
            _check_header_body(result, case, f"Z03 {scene}", failures)
            usage = result.get("usage") or {}
            write = usage.get("cache_creation_input_tokens")
            test_logger.info("[Z03 %s] cache_creation_input_tokens=%r, headers=%r",
                             scene, write, result.get("headers") or {})
            if ttl == "1h":
                creation = usage.get("cache_creation") or {}
                value_1h = creation.get("ephemeral_1h_input_tokens")
                if not isinstance(value_1h, int) or isinstance(value_1h, bool) or value_1h <= 0:
                    failures.append(f"[Z03 显式 ttl=1h] ephemeral_1h_input_tokens 应为正整数，"
                                    f"实际={value_1h!r}")
        _finish(case, failures, test_logger)

    def test_04_messages_boundary_block_accounting(self, api_client, test_logger):
        case = _case("Z04", "Anthropic Messages 全新前缀按 256-token 整块向下取整",
                     "cache_creation_input_tokens=floor(input_tokens/256)×256；769–1279 应为 1024，头体一致",
                     endpoint="messages")
        marker = uuid.uuid4().hex[:14]
        result = _run(api_client, test_logger, case, _messages_payload(api_client, marker))
        failures: List[str] = []
        if result["status"] != 200:
            failures.append(f"[Z04] HTTP {result['status']}（应 200）")
            _finish(case, failures, test_logger)
            return
        usage = result.get("usage") or {}
        input_tokens = usage.get("input_tokens")
        if not isinstance(input_tokens, int) or isinstance(input_tokens, bool):
            failures.append(f"[Z04] 缺少整数 input_tokens: {input_tokens!r}")
            _finish(case, failures, test_logger)
            return
        if not 769 <= input_tokens < 1280:
            failures.append(f"[Z04] input_tokens={input_tokens} 不在 769–1279 边界区间，"
                            "无法验证官方第 4 块计入规则")
            _finish(case, failures, test_logger)
            return
        expected = (input_tokens // 256) * 256
        write = usage.get("cache_creation_input_tokens")
        test_logger.info("[Z04] input_tokens=%r, 官方预期写入=%r, 实际写入=%r",
                         input_tokens, expected, write)
        if expected != 1024:
            failures.append(f"[Z04] 边界计算异常：{input_tokens}//256×256={expected}（应 1024）")
        if write != expected:
            failures.append(f"[Z04] 全新前缀写入量={write!r}（官方应 {expected}，"
                            f"floor({input_tokens}/256)×256）")
        _check_header_body(result, case, "Z04 全新前缀边界块", failures)
        _finish(case, failures, test_logger)
