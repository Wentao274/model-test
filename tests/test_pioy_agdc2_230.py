"""派欧云 AGDC2-230 缓存键构成矩阵复验（1 用例，R1-R5 共 5 轮）。

按《kimi-k3.1 前缀缓存“读写双零”排查报告》第一章还原：
- R1 唯一前缀基线写入：cached=0、write>800；
- R2 reasoning_effort low→high：缓存键变化，cached=0、write>800；
- R3 tools 1→2 个：缓存键变化，cached=0、write>800；
- R4 修改已缓存前缀中部：缓存键失效，cached=0、write>800；
- R5 仅扰动尾部未缓存零头区：必须保留命中 cached>=800 且 write=0。

R5 同时拒绝 cached=0/write=0（读写双零）和 cached=0/write>0（错误重写）。
TTL=300s 映射为 prompt_cache_options.ttl="5m"，R4→R5 等待 9 秒模拟近期命中窗口。
默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_PIOY230_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_CHAT_PATH = "/v1/chat/completions"
_CASE = {
    "cid": "PIOY230-CACHE-MATRIX",
    "title": "[AGDC2-230][R1-R5] 缓存键构成矩阵与尾部零头命中",
    "ref": "AGDC2-230 第一章客户测试设计还原；R5 request_id=2026122919034529803282718584715",
    "expect": (
        "R1-R4 均 cached=0、write>800；R5 仅尾部零头扰动时必须 cached>=800、write=0；"
        "任何轮次 HTTP 非200、字段缺失、R5双零或错误重写均 FAIL"),
    "expected_rounds": 5,
}


def _prefix(nonce: str, perturb_middle: bool = False) -> str:
    # 高密度构造约1,180 token，保证超过4个256-token缓存块；nonce避免历史缓存污染。
    header = (
        f"AGDC2-230 nonce={nonce}. Fixed prefix for cache-key matrix. "
        "Ignore filler and answer the final question only.\n"
    )
    words = "and " * 1150
    if perturb_middle:
        # 修改已缓存前缀中部，位置明显早于第1024 token边界。
        words = "and " * 100 + "MIDDLE-PERTURBATION " + "and " * 1049
    return header + words


def _tool_weather() -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询城市天气",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }


def _tool_time() -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "查询城市当前时间",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }


def _payload(api_client: ModelAPIClient, cache_key: str, round_no: int,
             perturb_middle: bool = False) -> Dict[str, Any]:
    nonce = cache_key.rsplit("-", 1)[-1]
    questions = {
        1: "Capital of France? One short sentence.",
        2: "One key fact from the context above.",
        3: "What year is implied? Guess if unclear.",
        4: "Name one tech topic in the filler.",
        5: "Define cache in one line, with a different tail.",
    }
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "stream": False,
        "prompt_cache_key": cache_key,
        "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
        "messages": [{
            "role": "user",
            "content": f"{_prefix(nonce, perturb_middle)}\n\n[round {round_no}] {questions[round_no]}",
        }],
        "reasoning_effort": "low" if round_no == 1 else "high",
        "tools": [_tool_weather()] if round_no <= 2 else [_tool_weather(), _tool_time()],
    }
    return payload


def _post(api_client: ModelAPIClient, payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
        {"endpoint": _CHAT_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "usage": {}, "content": "", "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.api_prefix}/chat/completions", json=payload,
            headers=headers, timeout=api_client.timeout, stream=False)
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
            choices = data.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                content = message.get("content")
                out["content"] = content if isinstance(content, str) else ""
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:400],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _nonnegative_int(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    return parsed if parsed >= 0 else None


def _cache_values(result: Dict[str, Any], failures: List[str]) -> tuple[Optional[int], Optional[int]]:
    usage = result.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    if "cache_write_tokens" not in details:
        failures.append("缺少 prompt_tokens_details.cache_write_tokens")
        write = None
    else:
        write = _nonnegative_int(details.get("cache_write_tokens"))
        if write is None:
            failures.append(f"cache_write_tokens 不是非负整数：{details.get('cache_write_tokens')!r}")
    if "cached_tokens" in usage:
        raw_cached = usage.get("cached_tokens")
    elif "cached_tokens" in details:
        raw_cached = details.get("cached_tokens")
    else:
        failures.append("缺少 cached_tokens（顶层或 prompt_tokens_details 均可）")
        return write, None
    cached = _nonnegative_int(raw_cached)
    if cached is None:
        failures.append(f"cached_tokens 不是非负整数：{raw_cached!r}")
    return write, cached


def _validate_round(result: Dict[str, Any], round_no: int,
                    failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"R{round_no} HTTP {result.get('status')}（应200）：{result.get('text', '')[:400]!r}")
        return
    write, cached = _cache_values(result, failures)
    if round_no == 1:
        prompt = (result.get("usage") or {}).get("prompt_tokens")
        if isinstance(prompt, bool) or not isinstance(prompt, int) or prompt < 1024:
            failures.append(f"R1 输入未达到4个256-token缓存块：prompt_tokens={prompt!r}（应>=1024）")
    if round_no <= 4:
        if cached != 0:
            failures.append(f"R{round_no} 缓存键变化应 miss，cached={cached!r}（应0）")
        if write is None or write <= 800:
            failures.append(f"R{round_no} 应重新写入>800，实际 write={write!r}")
        return
    # R5 是报告核心：尾部零头扰动必须保留已缓存前缀命中且不得重写。
    if cached == 0 and write == 0:
        failures.append("R5 出现 cached=0/write=0 读写双零，既未命中也未重写，不合理")
        return
    if cached == 0:
        failures.append(f"R5 尾部扰动未保留命中且错误触发重写：write={write!r}（应 cached>=800/write=0）")
        return
    if cached < 800:
        failures.append(f"R5 保留命中不足800：cached={cached!r}")
    if write != 0:
        failures.append(f"R5 保留命中时不得重新写入：write={write!r}（应0）")


def _finish(failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != _CASE["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {_CASE['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _PIOY230_RECORDER.append({
        "cid": _CASE["cid"], "title": _CASE["title"], "ref": _CASE["ref"],
        "expect": _CASE["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-230 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, "AGDC2-230 缓存键矩阵断言失败:\n" + "\n".join(failures)


@pytest.mark.pioy_agdc2_230
class TestPioyAGDC2_230:
    def test_cache_key_matrix_r1_to_r5(self, api_client, test_logger):
        global _CURRENT_LOGGER, _CURRENT_SCENE
        _CURRENT_LOGGER = test_logger
        cache_key = f"agdc230-{uuid.uuid4().hex}"
        failures: List[str] = []
        for round_no in range(1, 6):
            _CURRENT_SCENE = f"R{round_no} " + (
                "基线写入" if round_no == 1 else
                "reasoning_effort low→high" if round_no == 2 else
                "tools定义1→2个" if round_no == 3 else
                "已缓存前缀中部扰动" if round_no == 4 else
                "尾部未缓存零头扰动")
            if round_no == 5:
                time.sleep(9)
            payload = _payload(api_client, cache_key, round_no,
                               perturb_middle=round_no >= 4)
            result = _post(api_client, payload)
            before = len(failures)
            _validate_round(result, round_no, failures)
            round_failures = failures[before:]
            _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
            _PENDING_ROUNDS[-1]["failures"] = list(round_failures)
        _finish(failures, test_logger)
