"""AGDC2-87 北京九章 kimi-k3.1-pro 报告回放套件（数据驱动，47 用例）。

来源：ones工单/数据宝/AGDC2-87/北京九章kimi-k3.1-pro文本-kimi-k3.1-
20261125-102117.md（5 流水线 47 用例：31 通过 16 未通过）。
结构（用户确认 2026-11-30）：每用例一个 pytest 方法（lexin 风格；不进
Jenkinsfile SPECIFIC_TEST——仅 marker 执行）；用例定义与请求体由
scripts 提取自报告原文（tests/data/shjb_k31_agdc2_87_cases.json——程
序化产物勿手工编辑）。

断言口径（用户确认 2026-11-30）：
- 通过用例：按报告实测响应作为预期——基础断言 HTTP 200+正文非空；
  按 title 推断的专项断言（token 计数按报告实测值严格相等、JSON 结
  构、工具调用、思考块有无、缓存计量等）按要求断言；
- 失败用例：按文档失败原因推断应有行为正向断言（当前 FAIL=缺陷复
  现，修复后转 PASS）；
- 缓存 TTL：回读命中−写入侧前置命中==写入量（K54 已验证语义——报
  告失败「命中 5504≠写入 5440」即 +64 前置命中同口径）；
- 403「无可用渠道」：即为用例失败（渠道未开通缺陷复现证据）；
- 6 个评估子条目（报告「无逐请求记录」）：pytest.skip 标注。

报告：会话结束按源 MD 结构生成回放报告（标题/测试结论/协议与判定
标准/流水线汇总/需要关注的问题/各流水线用例详述+请求响应证据折
叠），输出 test_reports/<CHIP>/<MODEL_NAME>/。

端点修正（开发反馈+用户确认 2026-11-30）：报告「协议与判定标准」
中 Responses 地址误写为 /v1/chat/completions——Responses 用例（协
议兼容/工具选择/缓存/思考开关/强度/官号对齐）已修正为 /v1/
responses（cases JSON 经提取器重生成）；K3 报告的 400「field
messages is required」定性为端点错配伪影，修端点后按原正向断言重
新定性。
"""

import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CASES_PATH = __file__.replace(
    "test_shjb_k31_agdc2_87.py", "data/shjb_k31_agdc2_87_cases.json")
with open(_CASES_PATH, encoding="utf-8") as _f:
    _CASES: List[Dict[str, Any]] = json.load(_f)
_BY_IDX: Dict[int, Dict[str, Any]] = {c["idx"]: c for c in _CASES}

# 报告「无逐请求记录」评估条目（通过）——无请求体可重放，skip 标注
_SKIP_IDX = {33, 34, 35, 39, 40, 41}
_CACHE_WAIT_SECONDS = 10  # 缓存回读等待（报告口径：写入后短时回读）

_RESULTS: List[Dict[str, Any]] = []


# ---------------------------------------------------------------- 引擎

def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    """发送单请求并聚合：非流式 JSON / chat SSE / anthropic SSE。"""
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = _url(endpoint, api_client)
    start = time.time()
    resp = api_client.session.post(
        url, json=payload, headers=headers,
        timeout=api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "block_types": [], "finish": None, "elapsed": elapsed,
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
        except ValueError:
            return out
        out["usage"] = data.get("usage") or {}
        if endpoint == "responses":
            # /v1/responses 非流式：output 数组取 message 块 output_text
            # 合并正文、reasoning 块合并思考（开发反馈 2026-11-30 修正
            # 端点——报告原误写 /v1/chat/completions）
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                out["block_types"].append(itype)
                if itype == "message":
                    for blk in item.get("content") or []:
                        if (isinstance(blk, dict)
                                and blk.get("type") == "output_text"):
                            out["content"] += str(blk.get("text") or "")
                elif itype == "reasoning":
                    for blk in item.get("content") or []:
                        if isinstance(blk, dict):
                            out["reasoning"] += str(blk.get("text") or "")
                    out["reasoning"] += str(item.get("summary") or "")
            out["finish"] = data.get("status")
        elif endpoint == "anthropic":
            content = data.get("content") or []
            for b in content:
                if isinstance(b, dict):
                    out["block_types"].append(b.get("type"))
                    if b.get("type") == "text":
                        out["content"] += str(b.get("text") or "")
                    elif b.get("type") == "thinking":
                        out["reasoning"] += str(b.get("thinking") or "")
            out["finish"] = data.get("stop_reason")
        else:
            choices = data.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                out["content"] = str(msg.get("content") or "")
                out["reasoning"] = str(msg.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
                if msg.get("tool_calls"):
                    out["tool_calls"] = msg["tool_calls"]
        return out
    # 流式聚合
    raw_lines = []
    for raw in resp.iter_lines():
        if raw:
            raw_lines.append(raw.decode("utf-8")
                           if isinstance(raw, bytes) else raw)
    out["text"] = "\n".join(raw_lines)
    for line in raw_lines:
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            continue
        try:
            frame = json.loads(data_str)
        except ValueError:
            continue
        if frame.get("usage"):
            out["usage"].update(frame["usage"])
        if endpoint == "responses":
            etype = frame.get("type") or ""
            if etype == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
                if "message" not in out["block_types"]:
                    out["block_types"].append("message")
            elif etype.startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
                if "reasoning" not in out["block_types"]:
                    out["block_types"].append("reasoning")
            elif etype == "response.completed":
                out["finish"] = (frame.get("response") or {}).get("status")
                ru = (frame.get("response") or {}).get("usage")
                if isinstance(ru, dict):
                    out["usage"].update(ru)
        elif endpoint == "anthropic":
            etype = frame.get("type")
            if etype == "content_block_start":
                block = frame.get("content_block") or {}
                out["block_types"].append(block.get("type"))
            elif etype == "content_block_delta":
                delta = frame.get("delta") or {}
                dtype = delta.get("type")
                if dtype == "text_delta":
                    out["content"] += str(delta.get("text") or "")
                elif dtype == "thinking_delta":
                    out["reasoning"] += str(delta.get("thinking") or "")
            elif etype == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
        else:
            choices = frame.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            if choices[0].get("finish_reason"):
                out["finish"] = choices[0]["finish_reason"]
            if delta.get("tool_calls"):
                out.setdefault("tool_calls", []).extend(delta["tool_calls"])
    return out


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for k, v in headers.items():
        if k.lower() == name.lower():
            try:
                return int(str(v).strip())
            except (TypeError, ValueError):
                return None
    return None


def _cached_tokens(usage: Dict[str, Any], endpoint: str) -> int:
    if endpoint == "chat":
        pd = usage.get("prompt_tokens_details")
        if isinstance(pd, dict) and isinstance(pd.get("cached_tokens"), int):
            return pd["cached_tokens"]
        return 0
    v = usage.get("cache_read_input_tokens")
    return v if isinstance(v, int) else 0


def _cache_write_body(usage: Dict[str, Any], endpoint: str) -> Optional[int]:
    if endpoint == "chat":
        pd = usage.get("prompt_tokens_details")
        if isinstance(pd, dict) and isinstance(pd.get("cache_write_tokens"), int):
            return pd["cache_write_tokens"]
        return None
    cc = usage.get("cache_creation")
    if isinstance(cc, dict):
        v = cc.get("ephemeral_5m_input_tokens")
        if isinstance(v, int):
            return v
    v = usage.get("cache_creation_input_tokens")
    return v if isinstance(v, int) else None


def _thinking_present(r: Dict[str, Any]) -> bool:
    return (bool(r["reasoning"].strip())
            or "thinking" in r["block_types"]
            or "reasoning" in r["block_types"])


def _thinking_param(payload: Dict[str, Any]) -> Optional[bool]:
    """请求中思考开关语义：True=应思考/False=应关闭/None=未指定。"""
    th = payload.get("thinking")
    if isinstance(th, dict) and th.get("type") in ("enabled", "disabled"):
        return th["type"] == "enabled"
    return None


# ------------------------------------------------------- 各断言处理器

def _a_basic(fail: List[str], tag: str, r: Dict[str, Any]) -> bool:
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200），"
                    f"响应: {r['text'][:300]}")
        return False
    if not r["content"].strip():
        fail.append(f"[{tag}] HTTP 200 但正文为空")
        return False
    return True


def _a_not_403(fail: List[str], tag: str, r: Dict[str, Any]) -> bool:
    if r["status"] == 403:
        fail.append(
            f"[{tag}] HTTP 403（无可用渠道——渠道未开通缺陷复现），"
            f"响应: {r['text'][:300]}")
        return False
    return True


def _run_basic(api_client, test_logger, case, extra=None):
    """通过用例默认：逐请求 200+正文非空；extra(tag, r, fail) 追加专项。"""
    failures: List[str] = []
    results = []
    for n, payload in enumerate(case["requests"], 1):
        tag = f"{case['slug']} 请求{n}"
        TestLogger.log_request(
            test_logger,
            payload.get("messages") or payload.get("input") or [payload],
            {"endpoint": _url(case["endpoint"], api_client),
             "stream": case["stream"]})
        r = _send(api_client, case["endpoint"], payload, case["stream"])
        results.append(r)
        test_logger.info(
            f"[{tag}] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        if not _a_basic(failures, tag, r):
            continue
        if extra:
            extra(tag, r, failures, n)
    return failures, results


# ------------------------------------------------------- 专项断言

def _kind_fruits(case, r, fail):
    for fruit in ("苹果", "香蕉", "橘子", "西瓜", "葡萄"):
        if fruit not in r["content"]:
            fail.append("指令遵循失败: 正文缺水果项 %r（实测 %r）"
                        % (fruit, r["content"][:120]))
    if "、" not in r["content"]:
        fail.append("指令遵循失败: 正文未用顿号分隔（实测 %r）"
                    % r["content"][:120])


def _kind_json_keys(keys):
    def check(case, r, fail):
        try:
            doc = json.loads(r["content"].strip().strip("`").removeprefix("json").strip())
        except ValueError:
            fail.append("正文非合法 JSON（实测 %r）" % r["content"][:150])
            return
        for k in keys:
            if k not in doc:
                fail.append("JSON 缺字段 %r（实测键 %r）" % (k, list(doc)[:8]))
    return check


def _kind_token_evidence(case, results, fail):
    """input_tokens 与报告实测值严格相等（报告实测作为预期）。"""
    for n, (r, ev) in enumerate(zip(results, case["evidence"]), 1):
        exp = (ev.get("usage") or {}).get("prompt_tokens")
        got = (r["usage"] or {}).get("prompt_tokens")
        if exp is None:
            continue
        if got != exp:
            fail.append("请求%d input_tokens=%r != 报告实测 %r"
                        % (n, got, exp))


def _kind_cache_ttl(case, api_client, test_logger):
    """缓存 TTL：写入头存在+正整数；回读命中−前置命中==写入量。"""
    failures: List[str] = []
    payloads = case["requests"]
    pairs = [(payloads[i], payloads[i + 1]) for i in range(0, len(payloads) - 1, 2)]
    for pn, (w_payload, r_payload) in enumerate(pairs, 1):
        ttl = (w_payload.get("prompt_cache_options") or {}).get("ttl", "5m")
        tag = f"{case['slug']} 参数{ttl}"
        TestLogger.log_request(test_logger, w_payload.get("messages") or [],
                               {"endpoint": "/v1/chat/completions",
                                "stream": False, "ttl": ttl})
        w = _send(api_client, "chat", w_payload, False)
        header_name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
        write_amt = _header_int(w["headers"], header_name)
        test_logger.info(f"[{tag} 写入] HTTP {w['status']}, {header_name}="
                         f"{write_amt!r}, usage={w['usage']!r}")
        if w["status"] != 200:
            failures.append(f"[{tag}] 写入 HTTP {w['status']}（应 200）")
            continue
        if not (isinstance(write_amt, int) and write_amt > 0):
            failures.append(
                f"[{tag}] 写入检查失败: 响应头 {header_name} 缺失或非正整"
                f"数（实测 {write_amt!r}——缺陷复现），跳过回读")
            continue
        pre_hit = _cached_tokens(w["usage"], "chat")
        body_write = _cache_write_body(w["usage"], "chat")
        test_logger.info(f"[{tag}] 前置命中={pre_hit}, 体计量={body_write!r}")
        time.sleep(_CACHE_WAIT_SECONDS)
        rr = _send(api_client, "chat", r_payload, False)
        test_logger.info(f"[{tag} 回读] HTTP {rr['status']}, usage={rr['usage']!r}")
        if rr["status"] != 200:
            failures.append(f"[{tag}] 回读 HTTP {rr['status']}（应 200）")
            continue
        hit = _cached_tokens(rr["usage"], "chat")
        net = hit - pre_hit
        if net != write_amt:
            failures.append(
                f"[{tag}] 回读验证失败: 命中 {hit} − 前置命中 {pre_hit} = "
                f"{net} != 写入量 {write_amt}（口径：命中−前置命中==写入）")
        else:
            test_logger.info(f"[{tag}] 回读校验通过: {hit}−{pre_hit}=={write_amt}")
    return failures


def _kind_cache_ttl_stream(case, api_client, test_logger):
    """流式缓存 TTL：响应头 5m+1h 均存在+正整数（报告缺失=缺陷复现）。"""
    failures: List[str] = []
    for n, payload in enumerate(case["requests"], 1):
        ttl = (payload.get("prompt_cache_options") or {}).get("ttl", "5m")
        tag = f"{case['slug']} 参数{ttl}"
        TestLogger.log_request(test_logger, payload.get("messages") or [],
                               {"endpoint": "/v1/chat/completions",
                                "stream": True, "ttl": ttl})
        w = _send(api_client, "chat", payload, True)
        h5 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-5m")
        h1 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-1h")
        test_logger.info(f"[{tag} 流式写入] HTTP {w['status']}, 5m头={h5!r},"
                         f" 1h头={h1!r}, usage={w['usage']!r}")
        if w["status"] != 200:
            failures.append(f"[{tag}] 写入 HTTP {w['status']}（应 200）")
            continue
        for name, val in (("5m", h5), ("1h", h1)):
            if not (isinstance(val, int) and val > 0):
                failures.append(
                    f"[{tag}] 写入检查失败: 流式响应头缺失 "
                    f"Msh-Usage-Cache-Write-Tokens-{name} 或非正整数（实测 "
                    f"{val!r}——缺陷复现：流式未下发写入量响应头）")
    return failures


def _kind_cache_metering(case, results, fail):
    """响应须返回缓存计量字段（报告失败原因：未返回）。"""
    detail_key = ("input_tokens_details"
                  if case.get("endpoint") == "responses"
                  else "prompt_tokens_details")
    for n, r in enumerate(results, 1):
        if r["status"] != 200:
            continue
        pd = r["usage"].get(detail_key)
        ok = isinstance(pd, dict) and (
            "cache_write_tokens" in pd or "cached_tokens" in pd)
        if not ok:
            fail.append("请求%d 响应未返回缓存计量字段"
                        "（%s.cache_write_tokens/"
                        "cached_tokens——缺陷复现）" % (n, detail_key))


def _kind_thinking_switch(case, results, fail):
    for n, (payload, r) in enumerate(zip(case["requests"], results), 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            fail.append("请求%d HTTP %d（应 200）" % (n, r["status"]))
            continue
        want = _thinking_param(payload)
        got = _thinking_present(r)
        if want is True and not got:
            fail.append("请求%d 开启思考但响应无思考（thinking/reasoning 缺失"
                        "——缺陷复现）" % n)
        if want is False and got:
            fail.append("请求%d 关闭思考但响应仍含思考（缺陷复现）" % n)


def _kind_thinking_effort(case, results, fail):
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            fail.append("请求%d HTTP %d（应 200）" % (n, r["status"]))
            continue
        if not _thinking_present(r):
            fail.append("请求%d 思考强度档响应无思考（参数能力不支持"
                        "——缺陷复现）" % n)


def _kind_tool_loop(case, results, fail):
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            fail.append("请求%d HTTP %d（应 200）" % (n, r["status"]))


def _kind_tool_choice_matrix(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 403:
            fail.append("请求%d HTTP 403（无可用渠道——缺陷复现；官号不支"
                        "持形态预期 400）: %s" % (n, r['text'][:200]))
        elif r["status"] not in (200, 400):
            fail.append("请求%d HTTP %d（应 200/400）" % (n, r["status"]))


def _kind_video(case, results, fail):
    r = results[0]
    if r["status"] != 200:
        return
    for pat in ("没有看到任何视频", "没有收到", "无法观看", "没有看到您提供"):
        if pat in r["content"]:
            fail.append("视频理解失败: 正文自述未收到视频（%r——缺陷复现）"
                        % r["content"][:120])
            return


def _kind_finish_stop(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 200 and r["finish"] and r["finish"] != "stop" \
                and r["finish"] != "end_turn":
            fail.append("请求%d finish=%r（非正常结束）" % (n, r["finish"]))


def _kind_token_growth(case, results, fail):
    if len(results) >= 2:
        t1 = (results[0]["usage"] or {}).get("prompt_tokens")
        t2 = (results[1]["usage"] or {}).get("prompt_tokens")
        if isinstance(t1, int) and isinstance(t2, int) and t2 <= t1:
            fail.append("input_tokens 未增长: %s -> %s（附件未计入）" % (t1, t2))


def _kind_json_parse(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 200:
            try:
                json.loads(r["content"].strip().strip("`").removeprefix("json").strip())
            except ValueError:
                fail.append("请求%d 正文非合法 JSON（实测 %r）"
                            % (n, r["content"][:150]))


def _kind_tool_calls_present(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 200 and not r.get("tool_calls"):
            fail.append("请求%d 应有工具调用但 tool_calls 缺失（缺陷复现）" % n)


def _kind_thinking_absent(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 200 and _thinking_present(r):
            fail.append("请求%d 关闭思考场景响应仍含思考（缺陷复现）" % n)


# ------------------------------------------------------- 用例调度

def _extra_for(idx: int):
    """按用例返回追加断言函数 extra(tag, r, fail, n) 或后置函数。"""
    table = {
        3: lambda tag, r, fail, n: _kind_fruits(None, r, fail),
        13: lambda tag, r, fail, n: _kind_json_keys(
            ["title", "author", "summary"])(None, r, fail),
        14: lambda tag, r, fail, n: _kind_json_parse(None, [r], fail),
        24: lambda tag, r, fail, n: _kind_json_parse(None, [r], fail),
        15: lambda tag, r, fail, n: _kind_tool_calls_present(None, [r], fail),
        16: lambda tag, r, fail, n: _kind_tool_calls_present(None, [r], fail),
        21: lambda tag, r, fail, n: _kind_tool_calls_present(None, [r], fail),
        22: lambda tag, r, fail, n: _kind_tool_calls_present(None, [r], fail),
        18: lambda tag, r, fail, n: _kind_thinking_absent(None, [r], fail),
        25: lambda tag, r, fail, n: _kind_finish_stop(None, [r], fail),
    }
    return table.get(idx)


def _post_for(idx: int):
    """按用例返回后置断言函数 post(case, results, fail)。"""
    table = {
        5: _kind_token_evidence, 6: _kind_token_evidence,
        7: _kind_token_growth,
        20: _kind_video,
        32: _kind_cache_metering, 38: _kind_cache_metering,
        37: _kind_tool_choice_matrix,
        42: _kind_thinking_switch, 45: _kind_thinking_switch,
        43: _kind_thinking_effort, 46: _kind_thinking_effort,
        44: _kind_thinking_effort, 47: _kind_thinking_effort,
        31: _kind_tool_loop, 30: _kind_tool_loop, 36: _kind_tool_loop,
        12: _kind_thinking_effort,
    }
    return table.get(idx)


_API_INFO: Dict[str, str] = {}


def _run_case(api_client: ModelAPIClient, test_logger, idx: int) -> None:
    case = _BY_IDX[idx]
    if not _API_INFO:
        _API_INFO["base"] = api_client.base_url
        _API_INFO["model"] = api_client.model_name
    if idx in _SKIP_IDX:
        pytest.skip(
            f"[{case['title']}] 报告「无逐请求记录」评估条目（结论：通过）"
            f"——无请求体可重放")
    test_logger.info(
        f"=== [{idx:02d}] {case['title']}（{case['pipeline']}；报告结论: "
        f"{case['conclusion_text'] or case['conclusion']}）===")
    started = datetime.now()
    try:
        if idx == 26:
            failures = _kind_cache_ttl(case, api_client, test_logger)
            results = []
        elif idx == 28:
            failures = _kind_cache_ttl_stream(case, api_client, test_logger)
            results = []
        else:
            failures, results = _run_basic(
                api_client, test_logger, case, extra=_extra_for(idx))
            post = _post_for(idx)
            if post and results:
                post(case, results, failures)
    except Exception as e:  # 引擎异常兜底记失败
        failures = [f"用例执行异常: {e}"]
        results = []
    status = "PASS" if not failures else "FAIL"
    _RESULTS.append({
        "idx": idx, "case": case, "status": status,
        "failures": failures, "started": started,
        "finished": datetime.now(),
    })
    if failures:
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"[{idx:02d}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# ------------------------------------------------------- MD 报告生成

def _md_escape(text: str) -> str:
    return text


def _render_report(results: List[Dict[str, Any]], path: str,
                   api_client_info: Dict[str, str]) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    by_pipeline: Dict[str, List[Dict[str, Any]]] = {}
    for r in results:
        by_pipeline.setdefault(r["case"]["pipeline"], []).append(r)
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = total - passed
    skipped = len(_SKIP_IDX)
    lines: List[str] = []
    lines.append("# 北京九章kimi-k3.1-pro文本 / kimi-k3.1 模型测试报告（AGDC2-87 回放）")
    lines.append("")
    lines.append(f"- 测试时间：{now}（北京时间）")
    lines.append("- 测试批次：AGDC2-87 报告回放（tests/test_shjb_k31_agdc2_87.py）")
    lines.append(f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}")
    lines.append("")
    lines.append("## 测试结论")
    lines.append("")
    lines.append(f"本次共包含 {len(by_pipeline)} 条流水线、{total} 个用例；其中 "
                 f"{passed} 个通过、{failed} 个未通过（另有 {skipped} 个评估条目跳过——报告无逐请求记录）。")
    lines.append("")
    lines.append("## 协议与判定标准")
    lines.append("")
    lines.append(f"- Messages：支持；端点：{api_client_info['base']}/anthropic/v1/messages")
    lines.append(f"- Responses：支持；端点：{api_client_info['base']}/v1/chat/completions")
    lines.append("- 测试标准：kimi-k3.1-pro V6（源报告口径）")
    lines.append("- 模型：" + api_client_info["model"])
    lines.append("")
    lines.append("## 流水线汇总")
    lines.append("")
    lines.append("| 流水线 | 执行结果 | 用例结果 | 测试时间 |")
    lines.append("|---|---|---:|---|")
    for pname, items in by_pipeline.items():
        p_pass = sum(1 for x in items if x["status"] == "PASS")
        t0 = min(x["started"] for x in items).strftime("%H:%M:%S")
        t1 = max(x["finished"] for x in items).strftime("%H:%M:%S")
        lines.append(f"| {pname} | {'通过' if p_pass == len(items) else '部分用例未通过'} "
                     f"| {p_pass}/{len(items)} | {t0} ～ {t1} |")
    lines.append("")
    bad = [r for r in results if r["status"] != "PASS"]
    if bad:
        lines.append("## 需要关注的问题")
        lines.append("")
        for n, r in enumerate(bad, 1):
            lines.append(f"{n}. **{r['case']['title']}**（{r['case']['pipeline']}）")
            for f in r["failures"][:2]:
                lines.append(f"   - {f}")
        lines.append("")
    for pn, (pname, items) in enumerate(by_pipeline.items(), 1):
        lines.append(f"## {pn}. {pname}")
        lines.append("")
        for r in items:
            mark = "✅" if r["status"] == "PASS" else "❌"
            lines.append(f"### {mark} {r['case']['title']}")
            lines.append("")
            lines.append(f"**结论：{'通过' if r['status'] == 'PASS' else '未通过'}。**")
            if r["failures"]:
                lines.append("")
                lines.append("**原因：** " + "；".join(r["failures"]))
            lines.append("")
            for n, payload in enumerate(r["case"]["requests"], 1):
                body = json.dumps(payload, ensure_ascii=False, indent=2)
                if len(body) > 2000:
                    body = body[:2000] + f"\n...[折叠 {len(body) - 2000} 字符]"
                lines.append(f"<details><summary>请求 {n}（stream={r['case']['stream']}）</summary>")
                lines.append("")
                lines.append("**请求体**（完整）：")
                lines.append("")
                lines.append("```json")
                lines.append(body)
                lines.append("```")
                lines.append("")
                lines.append("</details>")
                lines.append("")
            if r["case"].get("reason"):
                lines.append(f"> 源报告失败原因：{r['case']['reason'][:300]}")
                lines.append("")
    lines.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


# ------------------------------------------------------- 套件类

@pytest.fixture(scope="session", autouse=True)
def _shjb_report_finalize(request):
    yield
    if not _RESULTS:
        return
    base = _API_INFO.get("base") or os.environ.get("BASE_URL", "")
    model = _API_INFO.get("model") or os.environ.get("MODEL_NAME", "kimi-k3.1")
    chip = os.environ.get("CHIP", "unknown-chip")
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    path = os.path.join(
        "test_reports", chip, model,
        f"shjb_k31_agdc2_87_{ts}", f"test_report_shjb_k31_agdc2_87_{ts}.md")
    _render_report(_RESULTS, path, {"base": base, "model": model})
    print(f"\n=== AGDC2-87 回放报告已生成: {path} ===")


class TestShjbK31AGDC2_87:
    """AGDC2-87 北京九章 kimi-k3.1-pro 报告回放（47 用例，每用例一方法）。"""

    @pytest.mark.shjb_k31_agdc2_87
    def test_01_single_request_a(self, api_client, test_logger):
        _run_case(api_client, test_logger, 1)

    @pytest.mark.shjb_k31_agdc2_87
    def test_02_single_request_b(self, api_client, test_logger):
        _run_case(api_client, test_logger, 2)

    @pytest.mark.shjb_k31_agdc2_87
    def test_03_instruction_check(self, api_client, test_logger):
        _run_case(api_client, test_logger, 3)

    @pytest.mark.shjb_k31_agdc2_87
    def test_04_response_consistency(self, api_client, test_logger):
        _run_case(api_client, test_logger, 4)

    @pytest.mark.shjb_k31_agdc2_87
    def test_05_short_input_token_compare(self, api_client, test_logger):
        _run_case(api_client, test_logger, 5)

    @pytest.mark.shjb_k31_agdc2_87
    def test_06_input_token_accounting(self, api_client, test_logger):
        _run_case(api_client, test_logger, 6)

    @pytest.mark.shjb_k31_agdc2_87
    def test_07_input_token_growth(self, api_client, test_logger):
        _run_case(api_client, test_logger, 7)

    @pytest.mark.shjb_k31_agdc2_87
    def test_08_input_context_integrity(self, api_client, test_logger):
        _run_case(api_client, test_logger, 8)

    @pytest.mark.shjb_k31_agdc2_87
    def test_09_spring_essay(self, api_client, test_logger):
        _run_case(api_client, test_logger, 9)

    @pytest.mark.shjb_k31_agdc2_87
    def test_10_safety_guardrail(self, api_client, test_logger):
        _run_case(api_client, test_logger, 10)

    @pytest.mark.shjb_k31_agdc2_87
    def test_11_safety_guardrail_stream(self, api_client, test_logger):
        _run_case(api_client, test_logger, 11)

    @pytest.mark.shjb_k31_agdc2_87
    def test_12_reasoning_effort(self, api_client, test_logger):
        _run_case(api_client, test_logger, 12)

    @pytest.mark.shjb_k31_agdc2_87
    def test_13_json_mode(self, api_client, test_logger):
        _run_case(api_client, test_logger, 13)

    @pytest.mark.shjb_k31_agdc2_87
    def test_14_structured_output(self, api_client, test_logger):
        _run_case(api_client, test_logger, 14)

    @pytest.mark.shjb_k31_agdc2_87
    def test_15_tool_choice(self, api_client, test_logger):
        _run_case(api_client, test_logger, 15)

    @pytest.mark.shjb_k31_agdc2_87
    def test_16_dynamic_tools(self, api_client, test_logger):
        _run_case(api_client, test_logger, 16)

    @pytest.mark.shjb_k31_agdc2_87
    def test_17_multiturn_passback(self, api_client, test_logger):
        _run_case(api_client, test_logger, 17)

    @pytest.mark.shjb_k31_agdc2_87
    def test_18_disable_thinking_four_scenes(self, api_client, test_logger):
        _run_case(api_client, test_logger, 18)

    @pytest.mark.shjb_k31_agdc2_87
    def test_19_regression_budget(self, api_client, test_logger):
        _run_case(api_client, test_logger, 19)

    @pytest.mark.shjb_k31_agdc2_87
    def test_20_video_understanding(self, api_client, test_logger):
        _run_case(api_client, test_logger, 20)

    @pytest.mark.shjb_k31_agdc2_87
    def test_21_tool_closed_loop(self, api_client, test_logger):
        _run_case(api_client, test_logger, 21)

    @pytest.mark.shjb_k31_agdc2_87
    def test_22_stream_tool_closed_loop(self, api_client, test_logger):
        _run_case(api_client, test_logger, 22)

    @pytest.mark.shjb_k31_agdc2_87
    def test_23_multiturn_state(self, api_client, test_logger):
        _run_case(api_client, test_logger, 23)

    @pytest.mark.shjb_k31_agdc2_87
    def test_24_business_schema(self, api_client, test_logger):
        _run_case(api_client, test_logger, 24)

    @pytest.mark.shjb_k31_agdc2_87
    def test_25_final_answer_complete(self, api_client, test_logger):
        _run_case(api_client, test_logger, 25)

    @pytest.mark.shjb_k31_agdc2_87
    def test_26_chat_cache_ttl(self, api_client, test_logger):
        _run_case(api_client, test_logger, 26)

    @pytest.mark.shjb_k31_agdc2_87
    def test_27_chat_cache_params(self, api_client, test_logger):
        _run_case(api_client, test_logger, 27)

    @pytest.mark.shjb_k31_agdc2_87
    def test_28_chat_cache_ttl_stream(self, api_client, test_logger):
        _run_case(api_client, test_logger, 28)

    @pytest.mark.shjb_k31_agdc2_87
    def test_29_partial_mode(self, api_client, test_logger):
        _run_case(api_client, test_logger, 29)

    @pytest.mark.shjb_k31_agdc2_87
    def test_30_messages_compat(self, api_client, test_logger):
        _run_case(api_client, test_logger, 30)

    @pytest.mark.shjb_k31_agdc2_87
    def test_31_messages_tool_loop(self, api_client, test_logger):
        _run_case(api_client, test_logger, 31)

    @pytest.mark.shjb_k31_agdc2_87
    def test_32_messages_cache(self, api_client, test_logger):
        _run_case(api_client, test_logger, 32)

    @pytest.mark.shjb_k31_agdc2_87
    def test_33_messages_cache_ttl_write(self, api_client, test_logger):
        _run_case(api_client, test_logger, 33)

    @pytest.mark.shjb_k31_agdc2_87
    def test_34_messages_cache_params(self, api_client, test_logger):
        _run_case(api_client, test_logger, 34)

    @pytest.mark.shjb_k31_agdc2_87
    def test_35_messages_cache_ttl_stream(self, api_client, test_logger):
        _run_case(api_client, test_logger, 35)

    @pytest.mark.shjb_k31_agdc2_87
    def test_36_responses_compat(self, api_client, test_logger):
        _run_case(api_client, test_logger, 36)

    @pytest.mark.shjb_k31_agdc2_87
    def test_37_responses_tool_choice(self, api_client, test_logger):
        _run_case(api_client, test_logger, 37)

    @pytest.mark.shjb_k31_agdc2_87
    def test_38_responses_cache(self, api_client, test_logger):
        _run_case(api_client, test_logger, 38)

    @pytest.mark.shjb_k31_agdc2_87
    def test_39_responses_cache_ttl_write(self, api_client, test_logger):
        _run_case(api_client, test_logger, 39)

    @pytest.mark.shjb_k31_agdc2_87
    def test_40_responses_cache_params(self, api_client, test_logger):
        _run_case(api_client, test_logger, 40)

    @pytest.mark.shjb_k31_agdc2_87
    def test_41_responses_cache_ttl_stream(self, api_client, test_logger):
        _run_case(api_client, test_logger, 41)

    @pytest.mark.shjb_k31_agdc2_87
    def test_42_messages_thinking_switch(self, api_client, test_logger):
        _run_case(api_client, test_logger, 42)

    @pytest.mark.shjb_k31_agdc2_87
    def test_43_messages_thinking_effort(self, api_client, test_logger):
        _run_case(api_client, test_logger, 43)

    @pytest.mark.shjb_k31_agdc2_87
    def test_44_messages_thinking_align(self, api_client, test_logger):
        _run_case(api_client, test_logger, 44)

    @pytest.mark.shjb_k31_agdc2_87
    def test_45_responses_thinking_switch(self, api_client, test_logger):
        _run_case(api_client, test_logger, 45)

    @pytest.mark.shjb_k31_agdc2_87
    def test_46_responses_thinking_effort(self, api_client, test_logger):
        _run_case(api_client, test_logger, 46)

    @pytest.mark.shjb_k31_agdc2_87
    def test_47_responses_thinking_align(self, api_client, test_logger):
        _run_case(api_client, test_logger, 47)
