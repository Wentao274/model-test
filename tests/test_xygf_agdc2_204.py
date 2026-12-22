"""象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验套件（68 节点）。

客户问题：R1 写入 3,072 tokens 后，R2-R5 仅修改约 10-token 尾部却连续
cached_tokens=0 且每轮重写 3,072 tokens；R6-R8 完整重发后才连续命中。
本套件使用运行时唯一前缀构造同形态场景，不冒充客户原始请求体。

- A01：同前缀冷写/热读基线，验证 hit-pre==write 且 identical 写入为 0。
- A02-A04：正式 R1 精确 cache_write_tokens=3072，尾部变化 10 tokens；
  分别验证单次变尾、R2-R5 连续变尾、R5 identical(R4)，以及 R6 等待
  2 秒后的 R6-R8 完整重发。PM 2026-12-22 补充的 R2/R3 MISS、R4 才
  命中表明存在约 2 轮自愈延迟；本套件仍按 R2 即时命中验收，不把延迟
  命中放宽为通过。
- A05：4 种 prompt_tokens mod 64 落点（含 r=0）× 4-16 全部整数余量，
  真实改变尾部首个 token，共 52 个节点；每轮校准均使用独立前缀，避免
  热读导致 write=0 的假失败。
- A06：4 种落点 × 64/128/256-token 深分叉，共 12 个节点，验证前缀内部
  周期性 checkpoint 的外部行为，而不只验证末尾分叉。

冷写响应未返回 cached_tokens 时按 0 处理，只有变尾/热读缺失才按 MISS。

变尾允许 0<=cache_write_tokens<冷写量，以兼容 DFKV/Mamba 分叉补写；但净
命中必须等于冷写量，且禁止再次全量写入。identical 热读必须写入为 0。
所有请求均为 Chat Completions 非流式隐式缓存，不注入采样参数，不设置
P0/P1。每轮记录请求体、响应摘要、request id、usage、HTTP 和耗时；
base/xygf_agdc2_204_html_report.py 生成 CYTS 风格 HTML+Markdown。
默认收集排除，仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。

范围限制：跨节点路由、本地 RadixCache 驱逐及 DFKV L3 内部分叉补写不能由
普通 API 黑盒请求直接证明，本套件不伪造该验收项；全部通过不等于分布式
DFKV 验收完成。
"""

import copy
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_XYGF204_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""

_NEAR_MATRIX_CASES = [
    {"remainder": remainder, "margin": margin}
    for remainder in (0, 1, 2, 3)
    for margin in range(4, 17)
]
_DEEP_MATRIX_CASES = [
    {"remainder": remainder, "margin": margin}
    for remainder in (0, 1, 2, 3)
    for margin in (64, 128, 256)
]
_CUSTOMER_WRITE = 3072
_CUSTOMER_TAIL_TOKENS = 10
_REF = "AGDC2-204 客户 R1-R8 变尾连续 MISS、无自愈及完整重发恢复反馈"


def _append_round(payload: Dict[str, Any], out: Dict[str, Any],
                  round_kind: str) -> None:
    usage = out.get("usage") or {}
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "round_kind": round_kind,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "finish": out.get("finish"),
            "usage": usage,
            "cache_observation": {
                "prompt_tokens": _usage_int(usage, "prompt_tokens"),
                "cached_tokens": _cache_metric(usage, "cached_tokens"),
                "cache_write_tokens": _cache_metric(usage, "cache_write_tokens"),
            },
            "content": (out.get("content") or "")[:400],
            "reasoning": (out.get("reasoning") or "")[:200],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _send(api_client: ModelAPIClient, payload: Dict[str, Any],
          round_kind: str = "verification") -> Dict[str, Any]:
    """发送一次请求；不重试，不用后续命中掩盖当前轮次。"""
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    started = time.time()
    out: Dict[str, Any] = {
        "status": None,
        "request_id": None,
        "text": "",
        "usage": {},
        "content": "",
        "reasoning": "",
        "finish": None,
        "elapsed": 0,
    }
    try:
        response = api_client.session.post(
            f"{api_client.api_prefix}/chat/completions",
            json=payload,
            headers=headers,
            timeout=api_client.timeout,
        )
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["elapsed"] = time.time() - started
        _append_round(payload, out, round_kind)
        return out

    out["status"] = response.status_code
    out["request_id"] = (
        response.headers.get("x-request-id")
        or response.headers.get("X-Request-Id")
    )
    out["text"] = response.text
    out["elapsed"] = time.time() - started
    try:
        data = response.json()
    except ValueError:
        _append_round(payload, out, round_kind)
        return out
    if isinstance(data, dict):
        out["data"] = data
        out["request_id"] = out["request_id"] or data.get("id")
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
    _append_round(payload, out, round_kind)
    return out


def _usage_int(usage: Dict[str, Any], key: str) -> Optional[int]:
    value = (usage or {}).get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _cache_metric(usage: Dict[str, Any], key: str) -> Optional[int]:
    details = (usage or {}).get("prompt_tokens_details") or {}
    for source in (details, usage or {}):
        value = source.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _cold_cached_tokens(usage: Dict[str, Any]) -> int:
    """冷写未返回 cached_tokens 时按 0 处理；变尾缺失才按 MISS 判定。"""
    value = _cache_metric(usage, "cached_tokens")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _check_metric_consistency(result: Dict[str, Any], label: str,
                              failures: List[str]) -> None:
    usage = result.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    for key in ("cached_tokens", "cache_write_tokens"):
        nested = details.get(key)
        top = usage.get(key)
        if (isinstance(nested, int) and not isinstance(nested, bool)
                and isinstance(top, int) and not isinstance(top, bool)
                and nested != top):
            failures.append(
                f"[{label}] {key} 顶层={top} 与 prompt_tokens_details={nested} 不一致"
            )


def _payload(api_client: ModelAPIClient, tag: str, tail: str,
             pad_units: int = 0, record_count: int = 160) -> Dict[str, Any]:
    corpus = "\n".join(
        f"record {index:04d}: stable prefix for tail-cache verification; "
        "region=north; status=active; value=314159."
        for index in range(record_count)
    )
    # 空格分隔的 a/x/y 单元用于运行时对齐；pad 位于固定语料与变尾之间。
    padding = " a" * pad_units
    system = f"{tag}\n{corpus}{padding}{tail}"
    return {
        "model": api_client.model_name,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": "Reply with exactly: OK"},
        ],
        "stream": False,
        "max_tokens": 16,
    }


def _request(api_client: ModelAPIClient, test_logger, scene: str,
             payload: Dict[str, Any], round_kind: str = "verification") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    TestLogger.log_request(
        test_logger,
        payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene},
    )
    return _send(api_client, payload, round_kind)


def _check_cold(result: Dict[str, Any], label: str,
                failures: List[str]) -> Tuple[Optional[int], Optional[int]]:
    _check_metric_consistency(result, label, failures)
    if result.get("status") != 200:
        failures.append(
            f"[{label}] 冷写 HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:300]!r}"
        )
        return None, None
    usage = result.get("usage") or {}
    write = _cache_metric(usage, "cache_write_tokens")
    cached = _cold_cached_tokens(usage)
    if write is None or write <= 0:
        failures.append(f"[{label}] 冷写 cache_write_tokens 应为正整数，实际={write!r}")
    if cached < 0:
        failures.append(f"[{label}] 冷写 cached_tokens 应为非负整数，实际={cached!r}")
    return write, cached


def _check_hit(result: Dict[str, Any], label: str, failures: List[str],
               full_hit_baseline: Tuple[Optional[int], Optional[int]],
               allow_branch_write: bool,
               expected_prompt_tokens: Optional[int] = None) -> None:
    """净命中==冷写；变尾允许分叉补写，但禁止全量重写。"""
    _check_metric_consistency(result, label, failures)
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:300]!r}"
        )
        return
    usage = result.get("usage") or {}
    cached = _cache_metric(usage, "cached_tokens")
    write = _cache_metric(usage, "cache_write_tokens")
    prompt_tokens = _usage_int(usage, "prompt_tokens")
    cold_write, pre_cached = full_hit_baseline
    if cached is None or cached <= 0:
        failures.append(f"[{label}] cached_tokens 应为正整数，实际={cached!r}（变尾 MISS）")
    if allow_branch_write:
        if write is None or write < 0:
            failures.append(f"[{label}] cache_write_tokens 应为非负整数，实际={write!r}")
        elif isinstance(cold_write, int) and not isinstance(cold_write, bool) and write >= cold_write:
            failures.append(
                f"[{label}] 变尾允许分叉补写但禁止全量重写："
                f"cache_write_tokens={write}，冷写={cold_write}"
            )
    elif write != 0:
        failures.append(f"[{label}] identical 命中后 cache_write_tokens 应为 0，实际={write!r}")
    if expected_prompt_tokens is not None and prompt_tokens != expected_prompt_tokens:
        failures.append(
            f"[{label}] 等长变尾前后 prompt_tokens 应一致，"
            f"冷写={expected_prompt_tokens}，实际={prompt_tokens}"
        )
    if all(isinstance(value, int) and not isinstance(value, bool)
           for value in (cold_write, pre_cached, cached)):
        net_hit = cached - pre_cached
        if net_hit != cold_write:
            failures.append(
                f"[{label}] 完整公共前缀命中应满足 hit-pre==write，"
                f"实际 {cached}-{pre_cached}={net_hit}，冷写={cold_write}"
            )


def _finish(title: str, ref: str, expect: str, failures: List[str],
            test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _XYGF204_RECORDER.append({
        "title": title,
        "ref": ref,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": "chat",
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": last.get("elapsed"),
    })
    if failures:
        test_logger.info("AGDC2-204 验证失败（软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _run_same_prefix_baseline(api_client: ModelAPIClient, test_logger) -> None:
    title = "A01 同前缀冷写与完整热读基线"
    expect = "冷写 cache_write_tokens>0；identical 热读净命中==冷写，且写入=0"
    failures: List[str] = []
    payload = _payload(api_client, uuid.uuid4().hex, " tail_a")
    cold = _request(api_client, test_logger, f"{title} R1 冷写", payload, "cold")
    cold_write, pre_cached = _check_cold(cold, f"{title} R1", failures)
    warm = _request(
        api_client, test_logger, f"{title} R2 identical 热读",
        copy.deepcopy(payload), "warm",
    )
    _check_hit(
        warm, f"{title} R2", failures,
        full_hit_baseline=(cold_write, pre_cached),
        allow_branch_write=False,
    )
    _finish(title, _REF, expect, failures, test_logger)


def _calibrate_customer_cold(api_client: ModelAPIClient, test_logger,
                             title: str, failures: List[str]) -> Optional[Dict[str, Any]]:
    """每轮更换首标签，只有精确 3072 写入的独立冷请求作为正式 R1。"""
    pad_units = 0
    record_count = 64
    observed_writes: List[Optional[int]] = []
    tail_a = " a" * _CUSTOMER_TAIL_TOKENS
    for attempt in range(1, 9):
        tag = uuid.uuid4().hex
        payload = _payload(
            api_client, tag, tail_a, pad_units, record_count=record_count,
        )
        result = _request(
            api_client, test_logger,
            f"{title} 独立冷写候选 第{attempt}轮（不计入 R1-R8）",
            payload, "customer_cold_candidate",
        )
        usage = result.get("usage") or {}
        write = _cache_metric(usage, "cache_write_tokens")
        cached = _cold_cached_tokens(usage)
        observed_writes.append(write)
        _check_metric_consistency(result, f"{title} 候选{attempt}", failures)
        if result.get("status") == 200 and write == _CUSTOMER_WRITE and cached == 0:
            _PENDING_ROUNDS[-1]["round_kind"] = "cold"
            _PENDING_ROUNDS[-1]["scene"] = f"{title} R1 正式冷写（精确 3072）"
            return {
                "tag": tag,
                "pad_units": pad_units,
                "record_count": record_count,
                "payload": payload,
                "result": result,
            }
        if result.get("status") != 200:
            failures.append(
                f"[{title}] 冷写候选 HTTP {result.get('status')}（应 200），"
                f"响应={result.get('text', '')[:300]!r}"
            )
            break
        if write is None:
            failures.append(f"[{title}] 冷写候选缺少 cache_write_tokens，无法校准 3072")
            break
        delta = _CUSTOMER_WRITE - write
        if pad_units + delta < 0:
            record_count = max(8, record_count - 8)
            pad_units = 0
        else:
            pad_units += delta
    failures.append(
        f"[{title}] 8 轮内未得到 cached=0 且 cache_write_tokens=3072 的独立 R1；"
        f"候选写入={observed_writes!r}"
    )
    return None


def _run_customer_sequence(api_client: ModelAPIClient, test_logger,
                           variant_count: int, include_recovery: bool) -> None:
    if include_recovery:
        title = "A04 精确3072的R1-R8变尾、R5 identical与2秒后重发"
    elif variant_count == 4:
        title = "A03 精确3072的R2-R5连续10-token变尾"
    else:
        title = "A02 精确3072单次10-token变尾"
    expect = (
        "正式 R1 cached=0、cache_write_tokens=3072；变尾净命中=3072且0<=写入<3072"
        + ("；R5 identical(R4) cached=3072且写入=0；R6 前等待2秒，R6-R8 每次 cached=3072且写入=0" if include_recovery else "")
    )
    ref = _REF + "；正式 R1 精确3072，尾部变化10 tokens"
    if include_recovery:
        ref += "；R6 前等待2秒"
    failures: List[str] = []
    cold = _calibrate_customer_cold(api_client, test_logger, title, failures)
    if cold is None:
        _finish(title, ref, expect, failures, test_logger)
        return
    cold_result = cold["result"]
    prompt_tokens = _usage_int(cold_result.get("usage") or {}, "prompt_tokens")
    if prompt_tokens is None or prompt_tokens <= 0:
        failures.append(f"[{title}] 正式 R1 缺少正整数 prompt_tokens，实际={prompt_tokens!r}")
    tails = ("a", "b", "c", "d", "e")
    payloads = {
        tail: _payload(
            api_client, cold["tag"], f" {tail}" * _CUSTOMER_TAIL_TOKENS,
            cold["pad_units"], record_count=cold["record_count"],
        )
        for tail in tails
    }
    for index, tail in enumerate(tails[1:variant_count + 1], 2):
        result = _request(
            api_client, test_logger, f"{title} R{index} 10-token变尾 {tail}",
            payloads[tail], "tail_variant",
        )
        _check_hit(
            result, f"{title} R{index}", failures,
            full_hit_baseline=(_CUSTOMER_WRITE, 0),
            allow_branch_write=True,
            expected_prompt_tokens=prompt_tokens,
        )
    if include_recovery:
        r5 = _request(
            api_client, test_logger, f"{title} R5 identical(R4)",
            copy.deepcopy(payloads["d"]), "full_resend",
        )
        _check_hit(
            r5, f"{title} R5", failures,
            full_hit_baseline=(_CUSTOMER_WRITE, 0),
            allow_branch_write=False,
            expected_prompt_tokens=prompt_tokens,
        )
        test_logger.info("%s：R5 后等待 2 秒，再完整重发 R2（R6-R8）", title)
        time.sleep(2)
        for index in (6, 7, 8):
            result = _request(
                api_client, test_logger, f"{title} R{index} 完整重发 R2",
                copy.deepcopy(payloads["b"]), "full_resend",
            )
            _check_hit(
                result, f"{title} R{index}", failures,
                full_hit_baseline=(_CUSTOMER_WRITE, 0),
                allow_branch_write=False,
                expected_prompt_tokens=prompt_tokens,
            )
    _finish(title, ref, expect, failures, test_logger)


def _aligned_cold(api_client: ModelAPIClient, test_logger, cid: str,
                  tag: str, tail: str, remainder: int,
                  failures: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any], int, str]:
    """每轮用独立前缀校准，避免第二次请求热读造成 write=0 假失败。"""
    pad_units = 0
    used_pad_units = 0
    aligned_tag = tag
    result: Dict[str, Any] = {}
    payload = _payload(api_client, aligned_tag, tail, pad_units)
    for attempt in range(1, 9):
        aligned_tag = tag if attempt == 1 else uuid.uuid4().hex
        used_pad_units = pad_units
        payload = _payload(api_client, aligned_tag, tail, used_pad_units)
        result = _request(
            api_client, test_logger, f"{cid} 独立冷写/落点校准 第{attempt}轮",
            payload, "cold" if attempt == 1 else "alignment",
        )
        prompt_tokens = _usage_int(result.get("usage") or {}, "prompt_tokens")
        if result.get("status") == 200 and prompt_tokens is not None:
            if prompt_tokens % 64 == remainder:
                return payload, result, used_pad_units, aligned_tag
            pad_units += (remainder - prompt_tokens % 64) % 64
        else:
            break
    failures.append(
        f"[{cid}] 无法在 8 轮内将 prompt_tokens 校准到 mod64={remainder}；"
        f"最后 HTTP={result.get('status')}，usage={result.get('usage')!r}"
    )
    return payload, result, used_pad_units, aligned_tag


def _run_matrix_case(api_client: ModelAPIClient, test_logger,
                     case: Dict[str, int], group: str) -> None:
    remainder = case["remainder"]
    margin = case["margin"]
    cid = f"{group}-m64-{remainder}-margin-{margin}"
    title = f"{group} mod64={remainder}，真实分叉余量={margin} tokens"
    expect = (
        f"正式冷写 prompt_tokens%64={remainder}；尾部首个 token x→y，"
        f"后续 {margin - 1} tokens 不变；变尾净命中==冷写，0<=写入<冷写，prompt_tokens不变"
    )
    failures: List[str] = []
    tag = uuid.uuid4().hex
    tail_a = " x" * margin
    tail_b = " y" + " x" * (margin - 1)
    cold_payload, cold, pad_units, aligned_tag = _aligned_cold(
        api_client, test_logger, cid, tag, tail_a, remainder, failures,
    )
    cold_write, pre_cached = _check_cold(cold, f"{cid} 冷写", failures)
    prompt_tokens = _usage_int(cold.get("usage") or {}, "prompt_tokens")
    if prompt_tokens is not None and prompt_tokens % 64 != remainder:
        failures.append(
            f"[{cid}] 正式冷写落点错误：prompt_tokens={prompt_tokens}，"
            f"mod64={prompt_tokens % 64}（应 {remainder}）"
        )
    variant_payload = _payload(api_client, aligned_tag, tail_b, pad_units)
    cold_system = cold_payload["messages"][0]["content"]
    variant_system = variant_payload["messages"][0]["content"]
    tail_length = 2 * margin
    suffix_length = 2 * (margin - 1)
    if cold_system[:-tail_length] != variant_system[:-tail_length]:
        failures.append(f"[{cid}] 请求构造错误：尾部之前的固定前缀发生变化")
    if cold_system[-tail_length:-tail_length + 2] != " x" or variant_system[-tail_length:-tail_length + 2] != " y":
        failures.append(f"[{cid}] 请求构造错误：分叉点不是尾部首个 x→y")
    if cold_system[len(cold_system) - suffix_length:] != variant_system[len(variant_system) - suffix_length:]:
        failures.append(f"[{cid}] 请求构造错误：分叉点后的 {margin - 1} tokens 未保持不变")
    variant = _request(
        api_client, test_logger, f"{cid} 唯一一次真实余量变尾",
        variant_payload, "tail_variant",
    )
    _check_hit(
        variant, f"{cid} 变尾", failures,
        full_hit_baseline=(cold_write, pre_cached),
        allow_branch_write=True,
        expected_prompt_tokens=prompt_tokens,
    )
    _finish(
        title,
        f"{_REF}；{group} checkpoint 行为矩阵；pad_units={pad_units}，冷写写入={cold_write!r}",
        expect,
        failures,
        test_logger,
    )


@pytest.mark.xygf_agdc2_204
class TestXygfAGDC2_204:
    """AGDC2-204：4 个核心节点 + 52 个近尾矩阵 + 12 个深分叉节点。"""

    def test_01_same_prefix_cold_write_and_full_hit(self, api_client, test_logger):
        _run_same_prefix_baseline(api_client, test_logger)

    def test_02_single_3072_tail10_variant(self, api_client, test_logger):
        _run_customer_sequence(api_client, test_logger, variant_count=1, include_recovery=False)

    def test_03_consecutive_3072_tail10_variants(self, api_client, test_logger):
        _run_customer_sequence(api_client, test_logger, variant_count=4, include_recovery=False)

    def test_04_3072_full_resend_after_two_seconds(self, api_client, test_logger):
        _run_customer_sequence(api_client, test_logger, variant_count=4, include_recovery=True)

    @pytest.mark.parametrize(
        "case",
        _NEAR_MATRIX_CASES,
        ids=[f"mod64-{case['remainder']}-margin-{case['margin']}" for case in _NEAR_MATRIX_CASES],
    )
    def test_05_checkpoint_mod64_and_exact_tail_margin(self, api_client, test_logger, case):
        _run_matrix_case(api_client, test_logger, case, "A05")

    @pytest.mark.parametrize(
        "case",
        _DEEP_MATRIX_CASES,
        ids=[f"mod64-{case['remainder']}-deep-{case['margin']}" for case in _DEEP_MATRIX_CASES],
    )
    def test_06_periodic_checkpoint_deep_divergence(self, api_client, test_logger, case):
        _run_matrix_case(api_client, test_logger, case, "A06")
