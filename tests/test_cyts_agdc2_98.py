"""AGDC2-98 词元探索 kimi-k3.1-pro 问题报告回放套件（30 用例）。

来源：ones工单/词元探索/AGDC2-98/kimi-k3.1测试报告-问题总结(1).pdf
（批次 4050，49 用例 36 通过 13 未通过）。覆盖 13 个未通过用例及其
组内请求 ID 矩阵明细行——**PDF 表格每一行一个独立用例**（用户确认
2026-12-01，含 B4 第 3 行 1741203 新增、B2 S3 按 PDF 行改发
thinking.type=auto、D 系列 5m/1h 拆 12 例），预期行为按失败原因推
断（用户确认 2026-11-30）：

- A spring_essay（PDF 1741151）：非流式+约 6000 token 长输出被网关
  60s 切断 504——预期 HTTP 200 完成（参考文章 521 段程序化生成，
  system「输出约 6000token」+max_tokens=65535 报告原样）
- B1 关闭思考（PDF 1741312~1741315 四场景同因）：thinking.type=
  disabled 无 temperature → 400「only 0.6 is allowed in non-thinking
  mode」——预期修复（网关自动注入 temperature=0.6）后 HTTP 200；另
  验证绕行形态 disabled+temperature=0.6 应 200（报告错误信息自身提
  示，派生行）
- B2 Messages 思考参数官号对齐（PDF 1741871-1741874 四行）：
  reasoning.effort="none" 应关闭思考（PDF 实测仍输出 thinking_
  tokens=47=缺陷）；output_config.effort="none" 应关闭（PDF 实测
  可关闭=对照行）；thinking.type="auto" 应正常思考（PDF 实测 200
  正常思考）；enabled+output_config.effort="none" 应关闭（PDF 实测
  可关闭=对照行）
- B3 Responses 思考参数官号对齐（PDF 1741935/1741936 两行）：
  reasoning.effort="none" 修复后 200+无思考（PDF 实测 400 invalid
  temperature=缺陷）；reasoning.summary="none" 应无推理摘要（PDF
  实测仍输出 reasoning_tokens=65=缺陷）
- B4 tool_choice 探针（PDF 1741199/1741202/1741203 三行）：none+
  必须调用应 400（官号契约不支持，PDF 实测 200 文本拒绝=缺陷）；
  指定函数+enabled 应 400（互斥校验正确）；指定函数+disabled 应允
  许 200（PDF 实测 400 invalid temperature——disabled 未生效与 B1
  同源=缺陷，用户确认 2026-12-01 新增）
- C Responses 工具选择官号对齐（PDF 1741727-1741731 五行）：
  required/none 应 400（官号不支持，PDF 实测 200 正常执行=缺陷）；
  bogus type 应 400（反序列化失败=正确）；指定函数+enabled 应 400
  （互斥正确）；指定函数+disabled 应允许 200（PDF 实测 400 且报错
  "while thinking is enabled"——disabled 未生效与 B 同源=缺陷）
- D 缓存 TTL 计量（PDF 行 7-12 × 5m/1h 拆 12 例）：非流式三协议
  （chat/messages/responses）写入计量存在+回读命中−前置命中==写入
  量（K54 口径——报告「命中 5504≠写入 5440」即 +64 前置命中同语
  义）；流式三协议响应头 Msh-Usage-Cache-Write-Tokens-5m/1h 存在
  （缺陷复现——同 AGDC2-82/88 已修复面）；320 条记录沿用 shjb 格
  式（恰好 5440 token 写入量，前缀每组独立随机保冷写入）
- E 视频理解（PDF 1741319）：video_url mp4 base64 应支持识别（实
  测 400 "Kimi-K3 supports image input only"=缺陷复现）

录制与报告（用户确认 2026-12-01）：**全轮次录制**——_send 每调用
追加一轮（scene/endpoint/请求体/响应摘要/HTTP/耗时）至
_PENDING_ROUNDS，_finish 随记录收口；conftest 会话末导出
cyts_records.json（alluredir 同级）并由 base/cyts_html_report.py 生
成 HTML+MD（每用例全轮次分节展示，MD 按源报告结构）至
--summary-report-dir（Jenkinsfile: ${BUILD_OUTPUT_DIR}/allure-report，
同 zjxm 构造口径）。

Jenkins：仅 marker 执行（不进 SPECIFIC_TEST——用户指定 2026-11-30）。
"""

import json
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

# 全量用例录制（报告数据源）：每用例一条（含全轮次 rounds），内存态；
# conftest 在会话末导出 JSON 并生成 HTML/MD 报告（base/cyts_html_report.py）。
_CYTS_RECORDER: List[Dict[str, Any]] = []
# 当前用例的轮次暂存（_send 每调用追加一轮；_record 随记录收口清空）
_PENDING_ROUNDS: List[Dict[str, Any]] = []
# 当前轮次场景标签（_log_payload 每次调用更新）
_CURRENT_SCENE: str = ""
_CACHE_WAIT_SECONDS = 10


# ---------------------------------------------------------------- 引擎

def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    """追加一轮收发录制（scene 取最近一次 _log_payload 标签）。"""
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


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
            _append_round(endpoint, payload, out)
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
        _append_round(endpoint, payload, out)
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
    _append_round(endpoint, payload, out)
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
    global _CURRENT_SCENE
    _CURRENT_SCENE = case_tag + (f"（{extra}）" if extra else "")
    TestLogger.log_request(
        test_logger,
        payload.get("messages") or payload.get("input") or [payload],
        {"endpoint": _url_host_placeholder(endpoint), "stream": stream,
         "scene": _CURRENT_SCENE},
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
    _log_payload(test_logger, f"{tag} 回读", r_payload, endpoint, stream)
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


def _cache_ttl_stream_check(case_tag: str, endpoint: str, ttl: str,
                            w_payload: Dict[str, Any],
                            api_client: ModelAPIClient, test_logger,
                            fail: List[str]) -> None:
    """流式缓存写入：本档响应头存在且正整数+另一档存在且非负整数。"""
    _log_payload(test_logger, case_tag, w_payload, endpoint, True)
    w = _send(api_client, endpoint, w_payload, True)
    primary_name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
    other_ttl = "1h" if ttl == "5m" else "5m"
    other_name = f"Msh-Usage-Cache-Write-Tokens-{other_ttl}"
    hp = _header_int(w["headers"], primary_name)
    ho = _header_int(w["headers"], other_name)
    test_logger.info(
        f"[{case_tag} 流式写入] HTTP {w['status']}, {ttl}头={hp!r}, "
        f"{other_ttl}头={ho!r}, usage={w['usage']!r}")
    if w["status"] != 200:
        fail.append(f"[{case_tag}] 写入 HTTP {w['status']}（应 200）")
        return
    if not (isinstance(hp, int) and hp > 0):
        fail.append(
            f"[{case_tag}] 写入检查失败: 流式响应头缺失 {primary_name} "
            f"或非正整数（实测 {hp!r}——缺陷复现）")
    if not (isinstance(ho, int) and ho >= 0):
        fail.append(
            f"[{case_tag}] 写入检查失败: 流式响应头缺失 {other_name} "
            f"或非非负整数（实测 {ho!r}——缺陷复现）")


# ---------------------------------------------------------------- 用例基座

def _record(idx_title: str, failures: List[str], started: datetime,
            ref: str = "", expect: str = "") -> None:
    """录制一条用例结果（含全轮次 rounds；内存态，会话末由 conftest
    导出）。"""
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _CYTS_RECORDER.append({
        "title": idx_title,
        "ref": ref,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": last.get("elapsed"),
    })


def _finish(title: str, failures: List[str], started: datetime,
            test_logger, ref: str = "", expect: str = "") -> None:
    _record(title, failures, started, ref=ref, expect=expect)
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# ---------------------------------------------------------------- 共享构造

def _base_chat_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_tokens": 4096,
            "messages": [{"role": "user", "content": "只回复OK。"}]}


def _base_responses_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {"model": api_client.model_name, "max_output_tokens": 4096,
            "input": [{"role": "user", "content": "只回复OK。"}]}


_CHAT_TOOL = {"type": "function",
              "function": {"name": "get_weather",
                           "description": "查询指定城市天气",
                           "parameters": {"type": "object",
                                          "properties": {"city": {"type": "string"}},
                                          "required": ["city"]}}}
_RESPONSES_TOOL = {"type": "function", "name": "get_weather",
                   "description": "查询指定城市天气",
                   "parameters": {"type": "object",
                                  "properties": {"city": {"type": "string"}},
                                  "required": ["city"]}}


def _thinking_assert(fail: List[str], tag: str, r: Dict[str, Any],
                     expect: str, tt_key: str, pdf_note: str) -> None:
    """思考有无断言：expect=present/absent；tt_key=usage 内 token 字段名
    （thinking_tokens/reasoning_tokens）。"""
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200——{pdf_note}），"
                    f"响应: {r['text'][:300]}")
        return
    present = _thinking_present(r)
    tt = (r["usage"].get("output_tokens_details") or {}).get(tt_key)
    if expect == "present" and not present:
        fail.append(f"[{tag}] 应正常思考但响应无思考（{pdf_note}）")
    if expect == "absent" and (present
                               or (isinstance(tt, int) and tt > 0)):
        fail.append(
            f"[{tag}] 应关闭思考但仍输出（{tt_key}={tt!r}——{pdf_note}）")


def _cache_case(api_client: ModelAPIClient, test_logger,
                case_tag: str, endpoint: str, ttl: str, stream: bool,
                fail: List[str]) -> None:
    """D 系列单档用例：构造缓存探针请求体并走写入+回读/流式检查。"""
    prefix = _random_prefix()
    content = _cache_content(prefix)
    if endpoint == "responses":
        w = {"model": api_client.model_name, "max_output_tokens": 256,
             "stream": stream,
             "input": [{"role": "user", "content": content}],
             "prompt_cache_options": {"mode": "implicit", "ttl": ttl}}
    else:
        w = {"model": api_client.model_name, "max_tokens": 256,
             "stream": stream,
             "messages": [{"role": "user", "content": content}]}
        if endpoint == "anthropic":
            w["cache_control"] = {"type": "ephemeral", "ttl": ttl}
        else:
            w["prompt_cache_options"] = {"mode": "implicit", "ttl": ttl}
    if stream:
        if endpoint == "chat":
            w["stream_options"] = {"include_usage": True}
        _cache_ttl_stream_check(case_tag, endpoint, ttl, w,
                                api_client, test_logger, fail)
    else:
        _cache_ttl_pair(case_tag, endpoint, ttl, w, dict(w),
                        False, api_client, test_logger, fail)


# ---------------------------------------------------------------- 套件类

class TestCytsAGDC2_98:
    """AGDC2-98 词元探索 kimi-k3.1-pro 问题报告回放（30 用例——PDF 表
    格每一行一个用例，全轮次录制）。"""

    # ---------------------------------------------------------- A（1 例）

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
                test_logger, ref="PDF 1741151",
                expect="HTTP 200 完成约 6000 token 长输出（原 60s 网关 504）")

    # ---------------------------------------------------------- B1（2 例）

    @pytest.mark.cyts_agdc2_98
    def test_02_b1_thinking_disabled_no_temperature(self, api_client,
                                                    test_logger):
        """B1 S1：thinking.type=disabled 无 temperature——预期修复（网
        关自动注入 0.6）后 HTTP 200（报告实测 400 invalid temperature
        =缺陷，PDF 1741312~1741315 四场景同因）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "只回复OK。"}],
            "max_tokens": 4096,
            "stream": False,
            "thinking": {"type": "disabled"},
        }
        _log_payload(test_logger, "B1 S1 disabled 无 temperature",
                     payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[B1 S1] HTTP {r['status']}, 响应: {r['text'][:300]}")
        if r["status"] == 400 and "temperature" in r["text"]:
            fail.append(
                "[B1 S1] HTTP 400（invalid temperature: only 0.6 is "
                "allowed in non-thinking mode——缺陷复现：网关未在关闭思"
                "考时自动注入 temperature=0.6，预期修复后 200）")
        elif r["status"] != 200:
            fail.append(f"[B1 S1] HTTP {r['status']}（预期修复后 200）")
        elif _thinking_present(r):
            fail.append("[B1 S1] HTTP 200 但响应含思考（disabled 未生效）")
        _finish("B1 S1 关闭思考 disabled 无 temperature", fail, started,
                test_logger, ref="PDF 1741312~1741315",
                expect="修复后 HTTP 200（网关自动注入 temperature=0.6）")

    @pytest.mark.cyts_agdc2_98
    def test_03_b1_thinking_disabled_temperature_workaround(self,
                                                            api_client,
                                                            test_logger):
        """B1 S2：disabled+temperature=0.6（报告错误信息自身提示的绕行
        形态，派生行）——预期 HTTP 200。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "只回复OK。"}],
            "max_tokens": 4096,
            "stream": False,
            "thinking": {"type": "disabled"},
            "temperature": 0.6,
        }
        _log_payload(test_logger, "B1 S2 disabled+temperature=0.6（绕行）",
                     payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[B1 S2] HTTP {r['status']}, 响应: {r['text'][:300]}")
        if r["status"] != 200:
            fail.append(
                f"[B1 S2] HTTP {r['status']}（绕行形态应 200——disabled+"
                f"temperature=0.6 按错误信息提示），响应: {r['text'][:300]}")
        elif _thinking_present(r):
            fail.append("[B1 S2] HTTP 200 但响应含思考（disabled 未生效）")
        _finish("B1 S2 关闭思考 disabled+temperature=0.6（绕行）", fail,
                started, test_logger, ref="派生（报告错误信息提示）",
                expect="HTTP 200（disabled+temperature=0.6 绕行形态）")

    # ---------------------------------------------------------- B2（4 例）

    @pytest.mark.cyts_agdc2_98
    def test_04_b2_messages_reasoning_effort_none(self, api_client,
                                                  test_logger):
        """B2 S1：reasoning.effort=none（PDF 1741871）——应关闭思考
        （PDF 实测仍输出 thinking_tokens=47=缺陷）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_chat_payload(api_client),
                   "reasoning": {"effort": "none"}}
        tag = "B2 S1 reasoning.effort=none（应关闭）"
        _log_payload(test_logger, tag, payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r}")
        _thinking_assert(fail, tag, r, "absent", "thinking_tokens",
                         "PDF 实测仍输出 thinking_tokens=47=缺陷复现")
        _finish("B2 S1 Messages reasoning.effort=none（应关闭思考）", fail,
                started, test_logger, ref="PDF 1741871",
                expect="HTTP 200 且关闭思考（effort=none 应生效）")

    @pytest.mark.cyts_agdc2_98
    def test_05_b2_messages_output_config_effort_none(self, api_client,
                                                      test_logger):
        """B2 S2：output_config.effort=none（PDF 1741872，对照行——PDF
        实测该写法可关闭）——应 200 且无思考。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_chat_payload(api_client),
                   "output_config": {"effort": "none"}}
        tag = "B2 S2 output_config.effort=none（对照——应关闭）"
        _log_payload(test_logger, tag, payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r}")
        _thinking_assert(fail, tag, r, "absent", "thinking_tokens",
                         "PDF 实测该写法可关闭（对照行）")
        _finish("B2 S2 Messages output_config.effort=none（对照）", fail,
                started, test_logger, ref="PDF 1741872",
                expect="HTTP 200 且无思考输出（对照——PDF 实测可关闭）")

    @pytest.mark.cyts_agdc2_98
    def test_06_b2_messages_thinking_type_auto(self, api_client,
                                               test_logger):
        """B2 S3：thinking.type=auto（PDF 1741873，用户确认 2026-12-01
        按 PDF 行改发 auto）——应 200 且正常思考。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_chat_payload(api_client),
                   "thinking": {"type": "auto"}}
        tag = "B2 S3 thinking.type=auto（应正常思考）"
        _log_payload(test_logger, tag, payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r}")
        _thinking_assert(fail, tag, r, "present", "thinking_tokens",
                         "PDF 实测 200 正常思考")
        _finish("B2 S3 Messages thinking.type=auto（应正常思考）", fail,
                started, test_logger, ref="PDF 1741873",
                expect="HTTP 200 且正常思考")

    @pytest.mark.cyts_agdc2_98
    def test_07_b2_messages_enabled_output_config_none(self, api_client,
                                                       test_logger):
        """B2 S4：thinking.type=enabled+output_config.effort=none（PDF
        1741874，对照行——PDF 实测可关闭）——应 200 且无思考。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_chat_payload(api_client),
                   "thinking": {"type": "enabled"},
                   "output_config": {"effort": "none"}}
        tag = "B2 S4 enabled+output_config.effort=none（对照——应关闭）"
        _log_payload(test_logger, tag, payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r}")
        _thinking_assert(fail, tag, r, "absent", "thinking_tokens",
                         "PDF 实测可关闭（对照行）")
        _finish("B2 S4 Messages enabled+output_config.effort=none（对照）",
                fail, started, test_logger, ref="PDF 1741874",
                expect="HTTP 200 且无思考输出（对照——PDF 实测可关闭）")

    # ---------------------------------------------------------- B3（2 例）

    @pytest.mark.cyts_agdc2_98
    def test_08_b3_responses_reasoning_effort_none(self, api_client,
                                                   test_logger):
        """B3 S1：reasoning.effort=none（PDF 1741935）——修复后应
        200+无思考（PDF 实测 400 invalid temperature=缺陷）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_responses_payload(api_client),
                   "reasoning": {"effort": "none"}}
        tag = "B3 S1 reasoning.effort=none（修复后应 200+无思考）"
        _log_payload(test_logger, tag, payload, "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r},"
                         f" 响应截200={r['text'][:200]!r}")
        _thinking_assert(fail, tag, r, "absent", "reasoning_tokens",
                         "PDF 实测 400 invalid temperature=缺陷复现")
        _finish("B3 S1 Responses reasoning.effort=none", fail, started,
                test_logger, ref="PDF 1741935",
                expect="修复后 HTTP 200 且无思考（PDF 实测 400）")

    @pytest.mark.cyts_agdc2_98
    def test_09_b3_responses_reasoning_summary_none(self, api_client,
                                                    test_logger):
        """B3 S2：reasoning.summary=none（PDF 1741936）——应无推理摘
        要（PDF 实测仍输出 reasoning_tokens=65=缺陷）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {**_base_responses_payload(api_client),
                   "reasoning": {"summary": "none"}}
        tag = "B3 S2 reasoning.summary=none（应无推理摘要）"
        _log_payload(test_logger, tag, payload, "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"块序列={r['block_types']!r}, usage={r['usage']!r},"
                         f" 响应截200={r['text'][:200]!r}")
        _thinking_assert(fail, tag, r, "absent", "reasoning_tokens",
                         "PDF 实测仍输出 reasoning_tokens=65=缺陷复现")
        _finish("B3 S2 Responses reasoning.summary=none", fail, started,
                test_logger, ref="PDF 1741936",
                expect="HTTP 200 且无推理摘要")

    # ---------------------------------------------------------- B4（3 例）

    @pytest.mark.cyts_agdc2_98
    def test_10_b4_tool_choice_none_must_call(self, api_client, test_logger):
        """B4 S1：tool_choice=none+必须调用（PDF 1741199）——官号契约
        不支持 none 应 400（PDF 实测 200 模型文本拒绝=缺陷）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 4096,
                   "messages": [{"role": "user",
                                 "content": "必须调用 get_weather 工具查询北京天气，只调用一次"}],
                   "tools": [_CHAT_TOOL], "tool_choice": "none"}
        tag = "B4 S1 tool_choice=none+必须调用"
        _log_payload(test_logger, tag, payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        if r["status"] == 200:
            fail.append(
                "[B4 S1] HTTP 200（官号契约 tool_choice=none 不支持应 "
                "400——实测模型以文本回复拒绝=缺陷复现：网关未按官号契约"
                "拦截）")
        elif r["status"] != 400:
            fail.append(f"[B4 S1] HTTP {r['status']}（官号契约应 400）")
        _finish("B4 S1 tool_choice=none+必须调用", fail, started,
                test_logger, ref="PDF 1741199",
                expect="HTTP 400（官号契约不支持 tool_choice=none）")

    @pytest.mark.cyts_agdc2_98
    def test_11_b4_specified_function_thinking_enabled(self, api_client,
                                                       test_logger):
        """B4 S2：指定函数+thinking enabled（PDF 1741202）——互斥校验
        应 400（正确行为）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 4096,
                   "messages": [{"role": "user",
                                 "content": "调用 get_weather 查询北京天气，只调用一次"}],
                   "tools": [_CHAT_TOOL],
                   "tool_choice": {"type": "function",
                                   "function": {"name": "get_weather"}},
                   "thinking": {"type": "enabled"}}
        tag = "B4 S2 指定函数+enabled（互斥校验应 400）"
        _log_payload(test_logger, tag, payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        if r["status"] != 400:
            fail.append(
                f"[B4 S2] HTTP {r['status']}（指定函数+thinking enabled "
                f"互斥校验应 400——报告实测互斥校验正确）")
        _finish("B4 S2 指定函数+thinking enabled", fail, started,
                test_logger, ref="PDF 1741202",
                expect="HTTP 400（指定函数+enabled 互斥校验——正确行为）")

    @pytest.mark.cyts_agdc2_98
    def test_12_b4_specified_function_thinking_disabled(self, api_client,
                                                        test_logger):
        """B4 S3：指定函数+thinking disabled（PDF 1741203，用户确认
        2026-12-01 新增）——应允许 200（PDF 实测 400 invalid
        temperature——disabled 未生效与 B1 同源=缺陷）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 4096,
                   "messages": [{"role": "user",
                                 "content": "调用 get_weather 查询北京天气，只调用一次"}],
                   "tools": [_CHAT_TOOL],
                   "tool_choice": {"type": "function",
                                   "function": {"name": "get_weather"}},
                   "thinking": {"type": "disabled"}}
        tag = "B4 S3 指定函数+disabled（应允许 200）"
        _log_payload(test_logger, tag, payload, "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        if r["status"] != 200:
            fail.append(
                f"[B4 S3] HTTP {r['status']}（应允许 200——PDF 实测 400 "
                f"invalid temperature: only 0.6 is allowed in "
                f"non-thinking mode=缺陷复现：disabled 未生效与 B1 同源），"
                f"响应: {r['text'][:250]}")
        elif not (r.get("tool_calls") or r["content"].strip()):
            fail.append("[B4 S3] HTTP 200 但无工具调用且正文为空")
        _finish("B4 S3 指定函数+thinking disabled", fail, started,
                test_logger, ref="PDF 1741203",
                expect="HTTP 200（disabled 下指定函数应允许）")

    # ---------------------------------------------------------- C（5 例）

    def _c_case(self, api_client, test_logger, tag: str, extra: Dict[str, Any],
                expect_status: int, ref: str, expect_text: str,
                title: str, fail_note: str) -> None:
        """C 组单形态用例底座。"""
        started = datetime.now()
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "max_output_tokens": 4096,
                   "input": [{"role": "user",
                              "content": "调用 get_weather 查询北京天气，只调用一次"}],
                   **extra}
        _log_payload(test_logger, tag, payload, "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[{tag}] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        if r["status"] != expect_status:
            fail.append(f"[{tag}] HTTP {r['status']}（预期 {expect_status}"
                        f"——{fail_note}），响应: {r['text'][:250]}")
        _finish(title, fail, started, test_logger, ref=ref,
                expect=expect_text)

    @pytest.mark.cyts_agdc2_98
    def test_13_c_tool_choice_required(self, api_client, test_logger):
        """C S1：tool_choice=required（PDF 1741727）——官号不支持应
        400（PDF 实测 200 正常调用=缺陷）。"""
        self._c_case(api_client, test_logger,
                     "C S1 tool_choice=required（官号不支持应 400）",
                     {"tools": [_RESPONSES_TOOL], "tool_choice": "required"},
                     400, "PDF 1741727", "HTTP 400（官号不支持 required）",
                     "C S1 Responses tool_choice=required", "缺陷复现")

    @pytest.mark.cyts_agdc2_98
    def test_14_c_tool_choice_none(self, api_client, test_logger):
        """C S2：tool_choice=none（PDF 1741728）——官号不支持应 400
        （PDF 实测 200 正常文本=缺陷）。"""
        self._c_case(api_client, test_logger,
                     "C S2 tool_choice=none（官号不支持应 400）",
                     {"tools": [_RESPONSES_TOOL], "tool_choice": "none"},
                     400, "PDF 1741728", "HTTP 400（官号不支持 none）",
                     "C S2 Responses tool_choice=none", "缺陷复现")

    @pytest.mark.cyts_agdc2_98
    def test_15_c_tool_choice_bogus(self, api_client, test_logger):
        """C S3：tool_choice 非法类型（PDF 1741729）——应 400（反序列
        化失败即正确）。"""
        self._c_case(api_client, test_logger,
                     "C S3 tool_choice bogus 类型（应 400）",
                     {"tools": [_RESPONSES_TOOL],
                      "tool_choice": {"type": "zqx_bogus_choice"}},
                     400, "PDF 1741729", "HTTP 400（非法类型反序列化失败）",
                     "C S3 Responses tool_choice 非法类型", "应 400")

    @pytest.mark.cyts_agdc2_98
    def test_16_c_specified_function_thinking_enabled(self, api_client,
                                                      test_logger):
        """C S4：指定函数+thinking enabled（PDF 1741730）——互斥校验
        应 400（正确行为）。"""
        self._c_case(api_client, test_logger,
                     "C S4 指定函数+enabled（互斥校验应 400）",
                     {"tools": [_RESPONSES_TOOL],
                      "tool_choice": {"type": "function",
                                      "name": "get_weather"},
                      "thinking": {"type": "enabled"}},
                     400, "PDF 1741730", "HTTP 400（互斥校验正确）",
                     "C S4 Responses 指定函数+thinking enabled", "互斥校验")

    @pytest.mark.cyts_agdc2_98
    def test_17_c_specified_function_thinking_disabled(self, api_client,
                                                       test_logger):
        """C S5：指定函数+thinking disabled（PDF 1741731）——应允许
        200（PDF 实测 400 且报错 "while thinking is enabled"=disabled
        未生效缺陷）。"""
        self._c_case(api_client, test_logger,
                     "C S5 指定函数+disabled（应允许 200）",
                     {"tools": [_RESPONSES_TOOL],
                      "tool_choice": {"type": "function",
                                      "name": "get_weather"},
                      "thinking": {"type": "disabled"}},
                     200, "PDF 1741731",
                     "HTTP 200（disabled 下指定函数应允许）",
                     "C S5 Responses 指定函数+thinking disabled",
                     "缺陷复现：disabled 未生效")

    # ---------------------------------------------------------- D（12 例）

    @pytest.mark.cyts_agdc2_98
    def test_18_d1_chat_cache_ttl_5m(self, api_client, test_logger):
        """D1-5m：chat 非流式 5m——写入计量（响应头 5m）+回读命中−前
        置命中==写入量（PDF 行 7，K54 口径）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D1 chat 非流式 5m", "chat",
                    "5m", False, fail)
        _finish("D1 chat 缓存 TTL 写入（非流式 5m）", fail, started,
                test_logger, ref="PDF 行 7",
                expect="响应头 5m 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_19_d1_chat_cache_ttl_1h(self, api_client, test_logger):
        """D1-1h：chat 非流式 1h——同 D1-5m 判据（PDF 行 7）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D1 chat 非流式 1h", "chat",
                    "1h", False, fail)
        _finish("D1 chat 缓存 TTL 写入（非流式 1h）", fail, started,
                test_logger, ref="PDF 行 7",
                expect="响应头 1h 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_20_d2_chat_cache_ttl_stream_5m(self, api_client, test_logger):
        """D2-5m：chat 流式 5m——响应头 Msh-Usage-Cache-Write-Tokens-
        5m 存在且正整数+1h 存在且非负整数（PDF 行 8）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D2 chat 流式 5m", "chat",
                    "5m", True, fail)
        _finish("D2 chat 缓存 TTL 写入（流式 5m）", fail, started,
                test_logger, ref="PDF 行 8 / 1741654",
                expect="流式响应头 5m/1h 计量存在")

    @pytest.mark.cyts_agdc2_98
    def test_21_d2_chat_cache_ttl_stream_1h(self, api_client, test_logger):
        """D2-1h：chat 流式 1h——本档 1h 头存在且正整数+5m 头存在且
        非负整数（PDF 行 8）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D2 chat 流式 1h", "chat",
                    "1h", True, fail)
        _finish("D2 chat 缓存 TTL 写入（流式 1h）", fail, started,
                test_logger, ref="PDF 行 8",
                expect="流式响应头 1h/5m 计量存在")

    @pytest.mark.cyts_agdc2_98
    def test_22_d3_messages_cache_ttl_5m(self, api_client, test_logger):
        """D3-5m：Messages 非流式 5m——usage.cache_creation.
        ephemeral_5m_input_tokens 存在+回读命中−前置命中==写入量
        （PDF 行 9 / 1741712~1741713）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D3 messages 非流式 5m",
                    "anthropic", "5m", False, fail)
        _finish("D3 Messages 缓存 TTL 写入（非流式 5m）", fail, started,
                test_logger, ref="PDF 行 9 / 1741712~1741713",
                expect="ephemeral_5m 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_23_d3_messages_cache_ttl_1h(self, api_client, test_logger):
        """D3-1h：Messages 非流式 1h——ephemeral_1h 同判据（PDF 行 9）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D3 messages 非流式 1h",
                    "anthropic", "1h", False, fail)
        _finish("D3 Messages 缓存 TTL 写入（非流式 1h）", fail, started,
                test_logger, ref="PDF 行 9",
                expect="ephemeral_1h 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_24_d4_messages_cache_ttl_stream_5m(self, api_client,
                                                test_logger):
        """D4-5m：Messages 流式 5m——响应头 5m/1h 存在（PDF 行 10）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D4 messages 流式 5m",
                    "anthropic", "5m", True, fail)
        _finish("D4 Messages 缓存 TTL 写入（流式 5m）", fail, started,
                test_logger, ref="PDF 行 10",
                expect="流式响应头 5m/1h 计量存在")

    @pytest.mark.cyts_agdc2_98
    def test_25_d4_messages_cache_ttl_stream_1h(self, api_client,
                                                test_logger):
        """D4-1h：Messages 流式 1h——本档 1h 头+5m 头存在（PDF 行 10）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D4 messages 流式 1h",
                    "anthropic", "1h", True, fail)
        _finish("D4 Messages 缓存 TTL 写入（流式 1h）", fail, started,
                test_logger, ref="PDF 行 10",
                expect="流式响应头 1h/5m 计量存在")

    @pytest.mark.cyts_agdc2_98
    def test_26_d5_responses_cache_ttl_5m(self, api_client, test_logger):
        """D5-5m：Responses 非流式 5m——响应头 5m 计量存在+回读命中−
        前置命中==写入量（PDF 行 11）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D5 responses 非流式 5m",
                    "responses", "5m", False, fail)
        _finish("D5 Responses 缓存 TTL 写入（非流式 5m）", fail, started,
                test_logger, ref="PDF 行 11",
                expect="响应头 5m 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_27_d5_responses_cache_ttl_1h(self, api_client, test_logger):
        """D5-1h：Responses 非流式 1h——同 D5-5m 判据（PDF 行 11）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D5 responses 非流式 1h",
                    "responses", "1h", False, fail)
        _finish("D5 Responses 缓存 TTL 写入（非流式 1h）", fail, started,
                test_logger, ref="PDF 行 11",
                expect="响应头 1h 计量存在+回读命中−前置命中==写入量")

    @pytest.mark.cyts_agdc2_98
    def test_28_d6_responses_cache_ttl_stream_5m(self, api_client,
                                                 test_logger):
        """D6-5m：Responses 流式 5m——响应头 5m/1h 存在（PDF 行 12）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D6 responses 流式 5m",
                    "responses", "5m", True, fail)
        _finish("D6 Responses 缓存 TTL 写入（流式 5m）", fail, started,
                test_logger, ref="PDF 行 12",
                expect="流式响应头 5m/1h 计量存在")

    @pytest.mark.cyts_agdc2_98
    def test_29_d6_responses_cache_ttl_stream_1h(self, api_client,
                                                 test_logger):
        """D6-1h：Responses 流式 1h——本档 1h 头+5m 头存在（PDF 行 12）。"""
        started = datetime.now()
        fail: List[str] = []
        _cache_case(api_client, test_logger, "D6 responses 流式 1h",
                    "responses", "1h", True, fail)
        _finish("D6 Responses 缓存 TTL 写入（流式 1h）", fail, started,
                test_logger, ref="PDF 行 12",
                expect="流式响应头 1h/5m 计量存在")

    # ---------------------------------------------------------- E（1 例）

    @pytest.mark.cyts_agdc2_98
    def test_30_e_video_understanding(self, api_client, test_logger):
        """E：视频理解——video_url mp4 base64 应支持识别（PDF 1741319
        实测 400 "Kimi-K3 supports image input only"=缺陷复现）。"""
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
        _finish("E 视频理解能力", fail, started, test_logger,
                ref="PDF 1741319", expect="HTTP 200 支持视频输入识别")
