"""派欧云 AGDC2-230 缓存键构成矩阵复验（1 用例，30 个独立矩阵组，共 150 轮）。

按《kimi-k3.1 前缀缓存“读写双零”排查报告》第一章还原：
- R1 唯一前缀基线写入：cached=0、write>800；
- R2 reasoning_effort low→high：缓存键变化，cached=0、write>800；
- R3 tools 1→2 个：缓存键变化，cached=0、write>800；
- R4 修改已缓存前缀中部：缓存键失效，cached=0、write>800；
- R5 仅扰动尾部未缓存零头区：必须保留命中 cached>=800 且 write=0。

R5 同时拒绝 cached=0/write=0（读写双零）和 cached=0/write>0（错误重写）。
同一用例执行 30 个独立矩阵组 M01-M30，每组使用新的 cache_key、nonce 和完整哈希前缀，
首字符、首个词和整个前缀均不重复，组间不得复用缓存；任一组失败仍继续后续组，
最终统计通过组数、失败组数和失败率。每组 R5 结束至下一组 R1 前 sleep(60)，
R1→R2 额外间隔 0.8 秒还原写入传播窗口；TTL=300s 映射为 prompt_cache_options.ttl="5m"，
R4→R5 等待 9 秒模拟近期命中窗口。
默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import hashlib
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
    "title": "[AGDC2-230][M01-M30] 30个独立缓存键矩阵与尾部零头命中",
    "ref": "AGDC2-230 第一章客户测试设计还原；R5 request_id=2026122919034529803282718584715",
    "expect": (
        "30个独立矩阵组，每组R1-R4均 cached=0、write>800；R5仅尾部零头扰动时"
        "必须 cached>=800、write=0；任一组R5双零或错误重写均FAIL，统计失败率"),
    "expected_rounds": 150,
    "expected_matrices": 30,
}


def _prefix(nonce: str, perturb_middle: bool = False,
            word_count: int = 230) -> str:
    # 每组用独立nonce生成完整哈希词序列：首字符、首个词和整个前缀均不重复。
    # 约1,180 token（word_count=230），可扩展至约1,768 token（word_count=322）。
    seed = nonce.encode("utf-8")
    words = []
    for _ in range(word_count):
        seed = hashlib.sha256(seed).digest()
        words.append(seed.hex()[:8])
    if perturb_middle:
        # 在已缓存前缀中部注入本组唯一扰动，位置早于第1024 token边界。
        marker = hashlib.sha256((nonce + "-middle").encode("utf-8")).hexdigest()[:8]
        words[100] = marker
    return " ".join(words)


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
             perturb_middle: bool = False, word_count: int = 230) -> Dict[str, Any]:
    nonce = cache_key.rsplit("-", 1)[-1]
    questions = {
        1: "Capital of France? One short sentence.",
        2: "One key fact from the context above.",
        3: "What year is implied? Guess if unclear.",
        4: "Name one tech topic in the filler.",
        5: "Define cache in one line, with a different tail.",
        6: "Verify the miss-to-rewrite fallback path.",
    }
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "stream": False,
        "prompt_cache_key": cache_key,
        "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
        "messages": [{
            "role": "user",
            "content": f"{_prefix(nonce, perturb_middle, word_count)}\n\n[round {round_no}] {questions[round_no]}",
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


def _finish(case: Dict[str, Any], failures: List[str], test_logger,
            matrix_results: Optional[List[Dict[str, Any]]] = None) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    if matrix_results and len(matrix_results) != case.get("expected_matrices", 30):
        failures.append(
            f"实际执行 {len(matrix_results)} 个矩阵组，应执行 {case.get('expected_matrices', 30)} 组")
    last = rounds[-1] if rounds else {}
    matrix_results = matrix_results or []
    passed_groups = sum(1 for item in matrix_results if item["verdict"] == "PASS")
    failed_groups = len(matrix_results) - passed_groups
    matrix_stats = None
    if matrix_results:
        matrix_stats = {
            "total": len(matrix_results), "passed": passed_groups,
            "failed": failed_groups,
            "failure_rate": round(100.0 * failed_groups / len(matrix_results), 2),
        }
    _PIOY230_RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
        "matrix_results": matrix_results, "matrix_stats": matrix_stats,
    })
    if failures:
        test_logger.info("AGDC2-230 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, "AGDC2-230 缓存键矩阵断言失败:\n" + "\n".join(failures)


def _run_matrix(api_client: ModelAPIClient, matrix_id: str,
                cache_key: str) -> List[str]:
    global _CURRENT_SCENE
    failures: List[str] = []
    for round_no in range(1, 6):
        _CURRENT_SCENE = f"{matrix_id}/R{round_no} " + (
            "基线写入" if round_no == 1 else
            "reasoning_effort low→high" if round_no == 2 else
            "tools定义1→2个" if round_no == 3 else
            "已缓存前缀中部扰动" if round_no == 4 else
            "尾部未缓存零头扰动")
        if round_no == 2:
            # 还原客户 R1→R2 的0.8秒间隔及写入传播窗口。
            time.sleep(0.8)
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
    return failures


def _independent_case(cid: str, title: str, ref: str,
                      expect: str, rounds: int) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "ref": ref, "expect": expect,
        "expected_rounds": rounds, "protocol": "chat", "path": _CHAT_PATH,
    }


def _execute_steps(case: Dict[str, Any], api_client: ModelAPIClient,
                   test_logger, steps: List[Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for scene, round_no, payload, validator in steps:
        _CURRENT_SCENE = scene
        result = _post(api_client, payload)
        before = len(failures)
        if validator is None:
            _validate_round(result, round_no, failures)
        else:
            validator(result, failures)
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(round_failures)
    _finish(case, failures, test_logger)


def _validate_short_prompt(result: Dict[str, Any], failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(f"短输入正常不缓存场景 HTTP {result.get('status')}（应200）")
        return
    usage = result.get("usage") or {}
    prompt = usage.get("prompt_tokens")
    if isinstance(prompt, bool) or not isinstance(prompt, int) or prompt >= 256:
        failures.append(f"短输入对照应 prompt_tokens<256，实际={prompt!r}")
    write, cached = _cache_values(result, failures)
    if cached != 0 or write != 0:
        failures.append(
            f"小于256 token时应正常不缓存（cached=0/write=0），实际 cached={cached}、write={write}")


@pytest.mark.pioy_agdc2_230
class TestPioyAGDC2_230:
    def test_cache_key_matrix_r1_to_r5(self, api_client, test_logger):
        global _CURRENT_LOGGER
        _CURRENT_LOGGER = test_logger
        failures: List[str] = []
        matrix_results: List[Dict[str, Any]] = []
        for index in range(1, _CASE["expected_matrices"] + 1):
            matrix_id = f"M{index:02d}"
            cache_key = f"agdc230-{matrix_id.lower()}-{uuid.uuid4().hex}"
            matrix_failures = _run_matrix(api_client, matrix_id, cache_key)
            verdict = "FAIL" if matrix_failures else "PASS"
            matrix_results.append({
                "matrix_id": matrix_id, "cache_key": cache_key, "verdict": verdict,
                "failures": list(matrix_failures),
            })
            failures.extend(f"[{matrix_id}] {failure}" for failure in matrix_failures)
            if index < _CASE["expected_matrices"]:
                # 每个矩阵组完成后等待60秒，再写入下一组独立基线。
                time.sleep(60)
        _finish(_CASE, failures, test_logger, matrix_results)

    def test_log_evidence_sequence(self, api_client, test_logger):
        """第二章日志序列：冷写→重写→命中→R5双零→后续重写。"""
        cache_key = f"agdc230-log-{uuid.uuid4().hex}"
        case = _independent_case(
            "PIOY230-LOG-SEQUENCE",
            "[AGDC2-230][LOG-R1-R6] 日志证据序列与R5读写双零",
            "AGDC2-230 第二章消费日志证据链；R5 request_id=2026122919034529803282718584715",
            "R1冷写、R2重写、R3与R5均正常命中cached>=800/write=0，R6 miss→rewrite", 5)
        steps = []
        for round_no in (1, 2, 3, 5, 6):
            if round_no == 2:
                time.sleep(0.8)   # R1→R2：原报告约0.79秒
            elif round_no == 3:
                time.sleep(2.33)  # R2→R3：原报告约2.33秒
            elif round_no == 5:
                time.sleep(9.39)  # R3→R5：原报告约9.39秒
            elif round_no == 6:
                time.sleep(8.71)  # R5→R6：原报告约8.71秒
            # R3完整重发R2以验证命中；R5只改尾部；R6以tools变化验证重写。
            payload_round = 2 if round_no in (3, 5) else round_no
            payload = _payload(api_client, cache_key, payload_round)
            if round_no == 5:
                payload["tools"] = payload["tools"][:1]
                payload["messages"][0]["content"] += "\n\n[round 5] 尾部零头扰动，仍应命中。"
            # R3/R5都必须正常命中（双零是故障样本，不是预期行为）。
            if round_no in (3, 5):
                validator = lambda result, failures: _validate_round(result, 5, failures)
            elif round_no == 6:
                validator = lambda result, failures: _validate_round(result, 4, failures)
            else:
                validator = None
            steps.append((f"LOG/R{round_no}", round_no, payload, validator))
        _execute_steps(case, api_client, test_logger, steps)

    def test_large_prefix_1768_cross_sample(self, api_client, test_logger):
        """第二例pt≈1768大前缀交叉样本，尾部变化仍须保留命中。"""
        time.sleep(5)  # 原报告R6(19:03:54)至第二例(19:03:59)间隔约5秒。
        cache_key = f"agdc230-large-{uuid.uuid4().hex}"
        case = _independent_case(
            "PIOY230-LARGE-1768",
            "[AGDC2-230][LARGE-1768] 大前缀交叉样本",
            "AGDC2-230 第二章同形态交叉样本 pt≈1768",
            "约1,768 token大前缀：冷写>800，尾部扰动后cached>=800、write=0", 2)
        payloads = []
        for round_no in (1, 5):
            payload = _payload(api_client, cache_key, round_no, word_count=322)
            payload["reasoning_effort"] = "low"  # 仅改变尾部，避免effort参与缓存键造成额外miss。
            payload["tools"] = payload["tools"][:1]  # 同时固定tools，确保只验证尾部零头路径。
            payloads.append(payload)
        steps = [("LARGE/R1 冷写", 1, payloads[0], None),
                 ("LARGE/R2 尾部零头扰动", 5, payloads[1], None)]
        _execute_steps(case, api_client, test_logger, steps)

    def test_short_prompt_normal_double_zero(self, api_client, test_logger):
        """小于256 token的正常不缓存对照，不得误判为R5缺陷。"""
        case = _independent_case(
            "PIOY230-SHORT-256",
            "[AGDC2-230][SHORT-256] 小于256 token正常双零对照",
            "AGDC2-230 第二章 pt≈110-127 正常不可缓存样本",
            "小于256 token：cached=0、write=0属于正常不缓存，不是R5缺陷", 1)
        payload = {
            "model": api_client.model_name,
            "stream": False,
            "prompt_cache_key": f"agdc230-short-{uuid.uuid4().hex}",
            "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
            "messages": [{"role": "user", "content": "short cache probe"}],
        }
        _execute_steps(case, api_client, test_logger,
                       [("SHORT/R1 正常不缓存", 1, payload, _validate_short_prompt)])
