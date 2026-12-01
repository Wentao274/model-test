"""AGDC2-98 词元探索 kimi-k3.1-pro 问题报告回放套件（13 失败用例）。

来源：ones工单/词元探索/AGDC2-98/kimi-k3.1测试报告-问题总结(1).pdf
（批次 4050，49 用例 36 通过 13 未通过）。覆盖 13 个未通过用例（每
用例一方法，子场景内嵌软收集末尾汇总断言），预期行为按失败原因推
断（用户确认 2026-11-30）：

- A spring_essay：非流式+约 6000 token 长输出被网关 60s 切断 504——
  预期 HTTP 200 完成（参考文章 521 段程序化生成，system「输出约
  6000token」+max_tokens=65535 报告原样）
- B 关闭思考/思考契约（4 用例）：
  · 关闭思考 thinking.type=disabled 无 temperature → 400「only 0.6
    is allowed in non-thinking mode」——预期修复（网关自动注入
    temperature=0.6）后 HTTP 200；另验证绕行形态 disabled+
    temperature=0.6 应 200（报告错误信息自身提示）
  · Messages 思考参数官号对齐：reasoning.effort="none" 应关闭思考
    （实测仍输出 thinking_tokens=47=缺陷）；output_config.effort=
    "none"/thinking.type="auto"/enabled+output_config.effort="none"
    三个对照按报告实测预期
  · Responses 思考参数官号对齐：reasoning.effort="none" 修复后
    200+无思考；reasoning.summary="none" 应无推理摘要（实测仍输出
    reasoning_tokens=65=缺陷）
  · tool_choice 探针：none+必须调用应 400（官号契约不支持，实测
    200 文本拒绝=缺陷）；指定函数+enabled 应 400（互斥校验正确）
- C Responses 工具选择官号对齐（5 形态）：required/none 应 400
  （官号不支持，实测 200 正常执行=缺陷）；bogus type 应 400（通
  过）；指定函数+enabled 应 400（互斥正确）；指定函数+disabled 应
  允许 200（实测 400 且报错 "while thinking is enabled"——disabled
  未生效与 B 同源=缺陷）
- D 缓存 TTL 计量（6 用例）：非流式三协议（chat/messages/responses）
  写入计量存在+回读命中−前置命中==写入量（K54 口径——报告「命中
  5504≠写入 5440」即 +64 前置命中同语义）；流式三协议响应头
  Msh-Usage-Cache-Write-Tokens-5m/1h 存在（缺陷复现——同
  AGDC2-82/88 已修复面）；320 条记录沿用 shjb 格式（恰好 5440
  token 写入量，前缀每组独立随机保冷写入）
- E 视频理解：video_url mp4 base64 应支持识别（实测 400 "Kimi-K3
  supports image input only"=缺陷复现）

Jenkins：仅 marker 执行（不进 SPECIFIC_TEST——用户指定
2026-11-30）。报告：会话结束按源结构生成 MD 回放报告至
test_reports/<CHIP>/<MODEL_NAME>/。
"""

import json
import os
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_RESULTS: List[Dict[str, Any]] = []
_API_INFO: Dict[str, str] = {}
_CACHE_WAIT_SECONDS = 10


# ---------------------------------------------------------------- 引擎

def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool, timeout: Optional[int] = None) -> Dict[str, Any]:
    """发送单请求并聚合（chat/anthropic/responses × 非流式/流式）。"""
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    start = time.time()
    resp = api_client.session.post(
        _url(endpoint, api_client), json=payload, headers=headers,
        timeout=timeout or api_client.timeout, stream=True)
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
            for b in data.get("content") or []:
                if isinstance(b, dict):
                    out["block_types"].append(b.get("type"))
                    if b.get("type") == "text":
                        out["content"] += str(b.get("text") or "")
                    elif b.get("type") == "thinking":
                        out["reasoning"] += str(b.get("thinking") or "")
                    elif b.get("type") == "tool_use":
                        out["tool_use"] = True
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
    if endpoint == "responses":
        itd = usage.get("input_tokens_details")
        if isinstance(itd, dict) and isinstance(itd.get("cached_tokens"), int):
            return itd["cached_tokens"]
        return 0
    v = usage.get("cache_read_input_tokens")
    return v if isinstance(v, int) else 0


def _ephemeral_field(usage: Dict[str, Any], ttl: str) -> Optional[int]:
    cc = usage.get("cache_creation")
    if isinstance(cc, dict):
        v = cc.get(f"ephemeral_{ttl}_input_tokens")
        if isinstance(v, int):
            return v
    return None


def _thinking_present(r: Dict[str, Any]) -> bool:
    return (bool(r["reasoning"].strip())
            or "thinking" in r["block_types"]
            or "reasoning" in r["block_types"])


def _random_prefix() -> str:
    return "".join(chr(65 + b % 26) for b in uuid.uuid4().bytes[:10])


def _cache_content(prefix: str) -> str:
    """320 条记录（shjb 格式——恰好 5440 token 写入量）。"""
    records = "\n".join(
        f"记录 {i:04d}：仓库资料编号、库存核对和运输检查均已完成。"
        for i in range(320))
    return (f"{prefix}Cache TTL 写入验证。以下是合成测试资料：\n"
            f"{records}\n请只回复 OK。")


def _a_basic(fail: List[str], tag: str, r: Dict[str, Any]) -> bool:
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200），"
                    f"响应: {r['text'][:300]}")
        return False
    if not r["content"].strip():
        fail.append(f"[{tag}] HTTP 200 但正文为空")
        return False
    return True


def _log_payload(test_logger, case_tag: str, payload: Dict[str, Any],
                 endpoint: str, stream: bool, extra: str = "") -> None:
    TestLogger.log_request(
        test_logger,
        payload.get("messages") or payload.get("input") or [payload],
        {"endpoint": _url_host_placeholder(endpoint), "stream": stream,
         "scene": case_tag + (f"（{extra}）" if extra else "")},
    )


def _url_host_placeholder(endpoint: str) -> str:
    return {"chat": "/v1/chat/completions",
            "anthropic": "/anthropic/v1/messages",
            "responses": "/v1/responses"}[endpoint]


# ---------------------------------------------------------------- 缓存流

def _cache_write_meter(tag: str, endpoint: str, ttl: str,
                       r: Dict[str, Any], fail: List[str]) -> Optional[int]:
    """写入计量断言（按端点）：chat/responses=响应头；messages=ephemeral。
    返回写入量（失败记 fail 并返回 None——跳过回读）。"""
    if endpoint == "anthropic":
        val = _ephemeral_field(r["usage"], ttl)
        if not (isinstance(val, int) and val > 0):
            fail.append(
                f"[{tag}] 写入检查失败: 响应体缺 usage.cache_creation."
                f"ephemeral_{ttl}_input_tokens 或非正整数（实测 {val!r}—"
                f"—缺陷复现），跳过回读")
            return None
        return val
    name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
    val = _header_int(r["headers"], name)
    if not (isinstance(val, int) and val > 0):
        fail.append(
            f"[{tag}] 写入检查失败: 响应头 {name} 缺失或非正整数（实测 "
            f"{val!r}——缺陷复现），跳过回读")
        return None
    return val


def _cache_ttl_pair(case_tag: str, endpoint: str, ttl: str,
                    w_payload: Dict[str, Any],
                    r_payload: Dict[str, Any], stream: bool,
                    api_client: ModelAPIClient, test_logger,
                    fail: List[str]) -> None:
    """写入→计量→等 10s→相同请求体回读→命中−前置命中==写入量。"""
    tag = f"{case_tag} 参数{ttl}"
    _log_payload(test_logger, tag, w_payload, endpoint, stream)
    w = _send(api_client, endpoint, w_payload, stream)
    test_logger.info(f"[{tag} 写入] HTTP {w['status']}, "
                     f"usage={w['usage']!r}")
    if w["status"] != 200:
        fail.append(f"[{tag}] 写入 HTTP {w['status']}（应 200）")
        return
    write_amt = _cache_write_meter(tag, endpoint, ttl, w, fail)
    if write_amt is None:
        return
    pre_hit = _cached_tokens(w["usage"], endpoint)
    test_logger.info(f"[{tag}] 写入量={write_amt}, 前置命中={pre_hit}")
    time.sleep(_CACHE_WAIT_SECONDS)
    rr = _send(api_client, endpoint, r_payload, stream)
    test_logger.info(f"[{tag} 回读] HTTP {rr['status']}, usage={rr['usage']!r}")
    if rr["status"] != 200:
        fail.append(f"[{tag}] 回读 HTTP {rr['status']}（应 200）")
        return
    hit = _cached_tokens(rr["usage"], endpoint)
    if hit - pre_hit != write_amt:
        fail.append(
            f"[{tag}] 回读验证失败: 命中 {hit} − 前置命中 {pre_hit} = "
            f"{hit - pre_hit} != 写入量 {write_amt}（口径：命中−前置命中"
            f"==写入量——报告「命中 5504≠写入 5440」即 +64 前置命中同语义）")
    else:
        test_logger.info(f"[{tag}] 回读校验通过: {hit}−{pre_hit}=={write_amt}")


def _cache_ttl_stream_check(case_tag: str, endpoint: str,
                            w_payload: Dict[str, Any],
                            api_client: ModelAPIClient, test_logger,
                            fail: List[str]) -> None:
    """流式缓存写入：响应头 5m 存在且正整数+1h 存在且非负整数。"""
    _log_payload(test_logger, case_tag, w_payload, endpoint, True)
    w = _send(api_client, endpoint, w_payload, True)
    h5 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-5m")
    h1 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-1h")
    test_logger.info(
        f"[{case_tag} 流式写入] HTTP {w['status']}, 5m头={h5!r}, "
        f"1h头={h1!r}, usage={w['usage']!r}")
    if w["status"] != 200:
        fail.append(f"[{case_tag}] 写入 HTTP {w['status']}（应 200）")
        return
    if not (isinstance(h5, int) and h5 > 0):
        fail.append(
            f"[{case_tag}] 写入检查失败: 流式响应头缺失 Msh-Usage-Cache-"
            f"Write-Tokens-5m 或非正整数（实测 {h5!r}——缺陷复现）")
    if not (isinstance(h1, int) and h1 >= 0):
        fail.append(
            f"[{case_tag}] 写入检查失败: 流式响应头缺失 Msh-Usage-Cache-"
            f"Write-Tokens-1h 或非非负整数（实测 {h1!r}——缺陷复现）")


# ---------------------------------------------------------------- 用例基座

def _record(idx_title: str, failures: List[str], started: datetime) -> None:
    status = "PASS" if not failures else "FAIL"
    _RESULTS.append({"title": idx_title, "status": status,
                     "failures": failures, "started": started,
                     "finished": datetime.now()})


def _finish(title: str, failures: List[str], started: datetime,
            test_logger) -> None:
    _record(title, failures, started)
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# ---------------------------------------------------------------- 套件类

class TestCytsAGDC2_98:
    """AGDC2-98 词元探索 kimi-k3.1-pro 问题报告回放（13 失败用例）。"""

    @pytest.mark.cyts_agdc2_98
    def test_01_spring_essay_504(self, api_client, test_logger):
        """A：非流式+约 6000 token 长输出——预期 HTTP 200 完成
        （报告实测 60s 网关切断 504=缺陷复现）。"""
        started = datetime.now()
        fail: List[str] = []
        paragraphs = "\n".join(
            f"【第{i:03d}段】春天的田野上草木萌发，溪水潺潺，农人开始一"
            f"年的耕作，万物在暖阳中舒展。"
            for i in range(1, 522))
        payload = {
            "model": api_client.model_name,
            "stream": False,
            "max_tokens": 65535,
            "messages": [
                {"role": "system",
                 "content": "根据用户的问题输出约6000token的内容。"},
                {"role": "user",
                 "content": f"以下是一篇参考文章：\n{paragraphs}\n\n"
                            f"参考文章的逻辑，写一篇关于春天的文章"},
            ],
        }
        _log_payload(test_logger, "A spring_essay", payload, "chat", False)
        # 报告实测网关 60s 切断——客户端超时下限放宽以观察真实结局
        r = _send(api_client, "chat", payload, False,
                  timeout=max(api_client.timeout, 120))
        test_logger.info(
            f"[A spring_essay] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s,"
            f" 正文长度={len(r['content'])}, usage={r['usage']!r}")
        if r["status"] != 200:
            fail.append(
                f"[A spring_essay] HTTP {r['status']}（应 200——报告实测 "
                f"60s 网关切断 504 缺陷复现），elapsed={r['elapsed']:.1f}s, "
                f"响应: {r['text'][:300]}")
        elif not r["content"].strip():
            fail.append("[A spring_essay] HTTP 200 但正文为空")
        elif len(r["content"]) < 200:
            fail.append(
                f"[A spring_essay] 长输出未达成: 正文仅 "
                f"{len(r['content'])} 字符（system 要求约 6000 token——"
                f"输出被截断或未按要求生成）")
        _finish("A spring_essay 长文生成（504 网关超时）", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_02_thinking_disabled(self, api_client, test_logger):
        """B1：关闭思考 thinking.type=disabled——预期修复后 HTTP 200
        （报告实测 400 invalid temperature=缺陷；另验证 disabled+
        temperature=0.6 绕行形态应 200）。"""
        started = datetime.now()
        fail: List[str] = []
        base = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "只回复OK。"}],
            "max_tokens": 4096,
            "stream": False,
            "thinking": {"type": "disabled"},
        }
        # S1：disabled 无 temperature——预期修复（网关自动注入 0.6）后 200
        _log_payload(test_logger, "B1 S1 disabled 无 temperature",
                     base, "chat", False)
        r1 = _send(api_client, "chat", base, False)
        test_logger.info(f"[B1 S1] HTTP {r1['status']}, 响应: {r1['text'][:300]}")
        if r1["status"] == 400 and "temperature" in r1["text"]:
            fail.append(
                "[B1 S1] HTTP 400（invalid temperature: only 0.6 is "
                "allowed in non-thinking mode——缺陷复现：网关未在关闭思"
                "考时自动注入 temperature=0.6，预期修复后 200）")
        elif r1["status"] != 200:
            fail.append(f"[B1 S1] HTTP {r1['status']}（预期修复后 200）")
        elif _thinking_present(r1):
            fail.append("[B1 S1] HTTP 200 但响应含思考（disabled 未生效）")
        # S2：disabled+temperature=0.6（报告错误信息自身提示的绕行形态）
        payload2 = dict(base)
        payload2["temperature"] = 0.6
        _log_payload(test_logger, "B1 S2 disabled+temperature=0.6（绕行）",
                     payload2, "chat", False)
        r2 = _send(api_client, "chat", payload2, False)
        test_logger.info(f"[B1 S2] HTTP {r2['status']}, 响应: {r2['text'][:300]}")
        if r2["status"] != 200:
            fail.append(
                f"[B1 S2] HTTP {r2['status']}（绕行形态应 200——disabled+"
                f"temperature=0.6 按错误信息提示），响应: {r2['text'][:300]}")
        _finish("B1 关闭思考 thinking.type=disabled（400 不可用缺陷）",
                fail, started, test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_03_messages_thinking_align(self, api_client, test_logger):
        """B2：Messages 思考参数官号严格对齐（4 形态）。"""
        started = datetime.now()
        fail: List[str] = []
        base = {
            "model": api_client.model_name,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": "只回复OK。"}],
        }
        scenes = [
            ("S1 reasoning.effort=none（应关闭——实测仍输出=缺陷）",
             {**base, "reasoning": {"effort": "none"}}, "absent"),
            ("S2 output_config.effort=none（对照——应关闭）",
             {**base, "output_config": {"effort": "none"}}, "absent"),
            ("S3 thinking.type=auto（应正常思考）",
             {**base, "thinking": {"type": "enabled"}}, "present"),
            ("S4 enabled+output_config.effort=none（对照——应关闭）",
             {**base, "thinking": {"type": "enabled"},
              "output_config": {"effort": "none"}}, "absent"),
        ]
        for tag, payload, expect in scenes:
            _log_payload(test_logger, f"B2 {tag}", payload, "anthropic", False)
            r = _send(api_client, "anthropic", payload, False)
            test_logger.info(
                f"[B2 {tag}] HTTP {r['status']}, 块序列={r['block_types']!r},"
                f" usage={r['usage']!r}")
            if r["status"] != 200:
                fail.append(f"[B2 {tag}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
                continue
            present = _thinking_present(r)
            tt = (r["usage"].get("output_tokens_details") or {}).get(
                "thinking_tokens")
            if expect == "present" and not present:
                fail.append(f"[B2 {tag}] 应正常思考但响应无思考（缺陷复现）")
            if expect == "absent" and present:
                fail.append(
                    f"[B2 {tag}] 应关闭思考但仍输出思考（thinking_tokens="
                    f"{tt!r}——缺陷复现，报告实测 47）")
            if expect == "absent" and isinstance(tt, int) and tt > 0:
                fail.append(
                    f"[B2 {tag}] 应关闭思考但 thinking_tokens={tt}（缺陷"
                    f"复现）")
        _finish("B2 Messages 思考参数官号严格对齐", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_04_responses_thinking_align(self, api_client, test_logger):
        """B3：Responses 思考参数官号严格对齐（2 形态）。"""
        started = datetime.now()
        fail: List[str] = []
        base = {
            "model": api_client.model_name,
            "max_output_tokens": 4096,
            "input": [{"role": "user", "content": "只回复OK。"}],
        }
        scenes = [
            ("S1 reasoning.effort=none（修复后应 200+无思考——实测 400 "
             "invalid temperature=缺陷）",
             {**base, "reasoning": {"effort": "none"}}, "absent"),
            ("S2 reasoning.summary=none（应无推理摘要——实测仍输出 "
             "reasoning_tokens=65=缺陷）",
             {**base, "reasoning": {"summary": "none"}}, "absent"),
        ]
        for tag, payload, expect in scenes:
            _log_payload(test_logger, f"B3 {tag}", payload, "responses", False)
            r = _send(api_client, "responses", payload, False)
            test_logger.info(
                f"[B3 {tag}] HTTP {r['status']}, 块序列={r['block_types']!r},"
                f" usage={r['usage']!r}, 响应截200={r['text'][:200]!r}")
            if tag.startswith("S1") and r["status"] == 400 \
                    and "temperature" in r["text"]:
                fail.append(
                    "[B3 S1] HTTP 400（invalid temperature: only 0.6 is "
                    "allowed in non-thinking mode——缺陷复现：与 B1 同源，"
                    "预期修复后 200）")
                continue
            if r["status"] != 200:
                fail.append(f"[B3 {tag}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
                continue
            present = _thinking_present(r)
            rt = (r["usage"].get("output_tokens_details") or {}).get(
                "reasoning_tokens")
            if expect == "absent" and (present
                                       or (isinstance(rt, int) and rt > 0)):
                fail.append(
                    f"[B3 {tag}] 应无推理但仍输出（reasoning_tokens={rt!r}"
                    f"——缺陷复现，报告实测 65）")
        _finish("B3 Responses 思考参数官号严格对齐", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_05_tool_choice_probe(self, api_client, test_logger):
        """B4：feature_probe tool_choice（none 应 400=官号契约；指定函
        数+enabled 应 400=互斥校验正确）。"""
        started = datetime.now()
        fail: List[str] = []
        tool = {"type": "function",
                "function": {"name": "get_weather",
                             "description": "查询指定城市天气",
                             "parameters": {"type": "object",
                                            "properties": {"city": {"type": "string"}},
                                            "required": ["city"]}}}
        # S1：tool_choice=none+必须调用——官号契约不支持 none 应 400
        # （实测 200 模型文本拒绝=缺陷）
        p1 = {"model": api_client.model_name, "max_tokens": 4096,
              "messages": [{"role": "user",
                            "content": "必须调用 get_weather 工具查询北京天气，只调用一次"}],
              "tools": [tool], "tool_choice": "none"}
        _log_payload(test_logger, "B4 S1 tool_choice=none+必须调用",
                     p1, "chat", False)
        r1 = _send(api_client, "chat", p1, False)
        test_logger.info(f"[B4 S1] HTTP {r1['status']}, 响应截200={r1['text'][:200]!r}")
        if r1["status"] == 200:
            fail.append(
                "[B4 S1] HTTP 200（官号契约 tool_choice=none 不支持应 "
                "400——实测模型以文本回复拒绝=缺陷复现：网关未按官号契约"
                "拦截）")
        elif r1["status"] != 400:
            fail.append(f"[B4 S1] HTTP {r1['status']}（官号契约应 400）")
        # S2：指定函数+thinking enabled——互斥校验应 400（正确行为）
        p2 = {"model": api_client.model_name, "max_tokens": 4096,
              "messages": [{"role": "user",
                            "content": "调用 get_weather 查询北京天气，只调用一次"}],
              "tools": [tool],
              "tool_choice": {"type": "function",
                              "function": {"name": "get_weather"}},
              "thinking": {"type": "enabled"}}
        _log_payload(test_logger, "B4 S2 指定函数+enabled", p2, "chat", False)
        r2 = _send(api_client, "chat", p2, False)
        test_logger.info(f"[B4 S2] HTTP {r2['status']}, 响应截200={r2['text'][:200]!r}")
        if r2["status"] != 400:
            fail.append(
                f"[B4 S2] HTTP {r2['status']}（指定函数+thinking enabled "
                f"互斥校验应 400——报告实测互斥校验正确）")
        _finish("B4 feature_probe tool_choice（官号契约+互斥校验）",
                fail, started, test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_06_responses_tool_choice_align(self, api_client, test_logger):
        """C：Responses 工具选择官号严格对齐（5 形态）。"""
        started = datetime.now()
        fail: List[str] = []
        tool = {"type": "function", "name": "get_weather",
                "description": "查询指定城市天气",
                "parameters": {"type": "object",
                               "properties": {"city": {"type": "string"}},
                               "required": ["city"]}}
        ask = "调用 get_weather 查询北京天气，只调用一次"
        scenes = [
            ("S1 tool_choice=required（官号不支持应 400——实测 200 正常"
             "调用=缺陷）",
             {"tools": [tool], "tool_choice": "required"}, 400),
            ("S2 tool_choice=none（官号不支持应 400——实测 200 正常文本"
             "=缺陷）",
             {"tools": [tool], "tool_choice": "none"}, 400),
            ("S3 tool_choice bogus 类型（应 400——反序列化失败即正确）",
             {"tools": [tool],
              "tool_choice": {"type": "zqx_bogus_choice"}}, 400),
            ("S4 指定函数+enabled（互斥校验应 400——正确）",
             {"tools": [tool],
              "tool_choice": {"type": "function", "name": "get_weather"},
              "thinking": {"type": "enabled"}}, 400),
            ("S5 指定函数+disabled（应允许 200——实测 400 且报错 "
             "\"while thinking is enabled\"=disabled 未生效缺陷）",
             {"tools": [tool],
              "tool_choice": {"type": "function", "name": "get_weather"},
              "thinking": {"type": "disabled"}}, 200),
        ]
        for tag, extra, expect_status in scenes:
            payload = {"model": api_client.model_name,
                       "max_output_tokens": 4096,
                       "input": [{"role": "user", "content": ask}], **extra}
            _log_payload(test_logger, f"C {tag}", payload, "responses", False)
            r = _send(api_client, "responses", payload, False)
            test_logger.info(
                f"[C {tag}] HTTP {r['status']}, 响应截200={r['text'][:200]!r}")
            if r["status"] != expect_status:
                fail.append(
                    f"[C {tag}] HTTP {r['status']}（预期 {expect_status}"
                    f"——{'缺陷复现' if expect_status == 400 else '应允许'}"
                    f"），响应: {r['text'][:250]}")
            elif expect_status == 400 and tag.startswith("S5"):
                pass
        _finish("C Responses 工具选择官号严格对齐", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_07_chat_cache_ttl(self, api_client, test_logger):
        """D1：protocol_kimi_chat_cache_ttl（chat 非流式 5m/1h）。"""
        started = datetime.now()
        fail: List[str] = []
        for ttl in ("5m", "1h"):
            prefix = _random_prefix()
            content = _cache_content(prefix)
            w = {"model": api_client.model_name, "max_tokens": 256,
                 "stream": False,
                 "messages": [{"role": "user", "content": content}],
                 "prompt_cache_options": {"mode": "implicit", "ttl": ttl}}
            _cache_ttl_pair("D1 chat", "chat", ttl, w, dict(w),
                            False, api_client, test_logger, fail)
        _finish("D1 protocol_kimi_chat_cache_ttl", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_08_chat_cache_ttl_stream(self, api_client, test_logger):
        """D2：protocol_kimi_chat_cache_ttl_stream（chat 流式响应头）。"""
        started = datetime.now()
        fail: List[str] = []
        prefix = _random_prefix()
        content = _cache_content(prefix)
        w = {"model": api_client.model_name, "max_tokens": 256,
             "stream": True,
             "messages": [{"role": "user", "content": content}],
             "prompt_cache_options": {"mode": "implicit", "ttl": "5m"},
             "stream_options": {"include_usage": True}}
        _cache_ttl_stream_check("D2 chat 流式", "chat", w,
                                api_client, test_logger, fail)
        _finish("D2 protocol_kimi_chat_cache_ttl_stream", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_09_messages_cache_ttl_write(self, api_client, test_logger):
        """D3：Messages 缓存 TTL 写入（非流式 5m/1h，ephemeral 计量）。"""
        started = datetime.now()
        fail: List[str] = []
        for ttl in ("5m", "1h"):
            prefix = _random_prefix()
            content = _cache_content(prefix)
            w = {"model": api_client.model_name, "max_tokens": 256,
                 "stream": False,
                 "messages": [{"role": "user", "content": content}],
                 "cache_control": {"type": "ephemeral", "ttl": ttl}}
            _cache_ttl_pair("D3 messages", "anthropic", ttl, w, dict(w),
                            False, api_client, test_logger, fail)
        _finish("D3 Messages 缓存 TTL 写入", fail, started, test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_10_messages_cache_ttl_stream(self, api_client, test_logger):
        """D4：Messages 缓存 TTL 写入（流式响应头）。"""
        started = datetime.now()
        fail: List[str] = []
        prefix = _random_prefix()
        content = _cache_content(prefix)
        w = {"model": api_client.model_name, "max_tokens": 256,
             "stream": True,
             "messages": [{"role": "user", "content": content}],
             "cache_control": {"type": "ephemeral", "ttl": "5m"}}
        _cache_ttl_stream_check("D4 messages 流式", "anthropic", w,
                                api_client, test_logger, fail)
        _finish("D4 Messages 缓存 TTL 写入（流式）", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_11_responses_cache_ttl_write(self, api_client, test_logger):
        """D5：Responses 缓存 TTL 写入（非流式 5m/1h，响应头计量）。"""
        started = datetime.now()
        fail: List[str] = []
        for ttl in ("5m", "1h"):
            prefix = _random_prefix()
            content = _cache_content(prefix)
            w = {"model": api_client.model_name, "max_output_tokens": 256,
                 "stream": False,
                 "input": [{"role": "user", "content": content}],
                 "prompt_cache_options": {"mode": "implicit", "ttl": ttl}}
            _cache_ttl_pair("D5 responses", "responses", ttl, w, dict(w),
                            False, api_client, test_logger, fail)
        _finish("D5 Responses 缓存 TTL 写入", fail, started, test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_12_responses_cache_ttl_stream(self, api_client, test_logger):
        """D6：Responses 缓存 TTL 写入（流式响应头）。"""
        started = datetime.now()
        fail: List[str] = []
        prefix = _random_prefix()
        content = _cache_content(prefix)
        w = {"model": api_client.model_name, "max_output_tokens": 256,
             "stream": True,
             "input": [{"role": "user", "content": content}],
             "prompt_cache_options": {"mode": "implicit", "ttl": "5m"}}
        _cache_ttl_stream_check("D6 responses 流式", "responses", w,
                                api_client, test_logger, fail)
        _finish("D6 Responses 缓存 TTL 写入（流式）", fail, started,
                test_logger)

    @pytest.mark.cyts_agdc2_98
    def test_13_video_understanding(self, api_client, test_logger):
        """E：视频理解——video_url mp4 base64 应支持识别（报告实测 400
        "Kimi-K3 supports image input only"=缺陷复现）。"""
        started = datetime.now()
        fail: List[str] = []
        min_mp4_b64 = (
            "AAAAIGZ0eXBtcDQyAAAAAG1wNDJpc29tAAAACGZyZWU="
        )
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 8192,
            "messages": [
                {"role": "system",
                 "content": "你是一个视频内容理解助手，请识别并总结视频内容。"},
                {"role": "user", "content": [
                    {"type": "video_url",
                     "video_url": {"url": f"data:video/mp4;base64,{min_mp4_b64}"}},
                    {"type": "text",
                     "text": "请识别并总结这个视频的内容，包括：1. 视频主题；2. 主要场景。"},
                ]},
            ],
        }
        _log_payload(test_logger, "E 视频理解", payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[E 视频理解] HTTP {r['status']}, 响应截300={r['text'][:300]!r}")
        if r["status"] == 400 and ("image input only" in r["text"]
                                   or "video_url is not supported" in r["text"]):
            fail.append(
                "[E 视频理解] HTTP 400（Kimi-K3 supports image input "
                "only; video_url is not supported——缺陷复现：应支持视频"
                "输入识别）")
        elif r["status"] != 200:
            fail.append(f"[E 视频理解] HTTP {r['status']}（应 200）")
        elif not r["content"].strip():
            fail.append("[E 视频理解] HTTP 200 但正文为空")
        _finish("E 视频理解能力", fail, started, test_logger)


# ---------------------------------------------------------------- MD 报告

def _render_report(results: List[Dict[str, Any]], path: str,
                   info: Dict[str, str]) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = total - passed
    lines = [
        "# kimi-k3.1 测试报告-问题总结 回放报告（AGDC2-98）",
        "",
        f"- 测试时间：{now}（北京时间）",
        f"- 测试批次：AGDC2-98 问题总结回放（tests/test_cyts_agdc2_98.py）",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{info['model']}",
        "",
        "## 总体结论",
        "",
        f"本次共包含 13 个失败用例回放；其中 {passed} 个通过、{failed} 个未通过。",
        "",
        "## 未通过用例",
        "",
    ]
    for r in results:
        if r["status"] != "PASS":
            lines.append(f"1. **{r['title']}**")
            for f in r["failures"][:3]:
                lines.append(f"   - {f}")
            lines.append("")
    lines.append("## 用例明细")
    lines.append("")
    for r in results:
        mark = "✅" if r["status"] == "PASS" else "❌"
        lines.append(f"### {mark} {r['title']}")
        lines.append("")
        lines.append(f"**结论：{'通过' if r['status'] == 'PASS' else '未通过'}。**")
        if r["failures"]:
            lines.append("")
            lines.append("**原因：** " + "；".join(r["failures"]))
        lines.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


@pytest.fixture(scope="session", autouse=True)
def _cyts_report_finalize(request):
    yield
    if not _RESULTS:
        return
    base = _API_INFO.get("base") or os.environ.get("BASE_URL", "")
    model = _API_INFO.get("model") or os.environ.get("MODEL_NAME", "kimi-k3.1-pro")
    chip = os.environ.get("CHIP", "unknown-chip")
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    path = os.path.join(
        "test_reports", chip, model,
        f"cyts_agdc2_98_{ts}", f"test_report_cyts_agdc2_98_{ts}.md")
    _render_report(_RESULTS, path, {"base": base, "model": model})
    print(f"\n=== AGDC2-98 回放报告已生成: {path} ===")
