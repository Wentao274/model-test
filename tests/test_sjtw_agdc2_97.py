"""世捷通网络工单 AGDC2-97 kimi-k3.1-pro 全量用例回放套件（70 用例
——xlsx 35 用例 62 步骤行 + 未通过项报告探测表 8 行）。

来源（ones工单/世捷通网络/AGDC2-97，2026-11-26）：
- kimi-k3.1-pro全量测试用例.xlsx（脱敏交付版，4 sheet：说明/用例总
  览/步骤明细/断言明细；35 用例/62 请求步骤/220 断言）
- kimi-k3.1-pro-缓存用例未通过项-20261126.md（验证对象 kimi-k3.1-pro
  @ /v1/chat/completions；#3/#4/#5 三用例 24 步，13 步失败，3 项问题）

用例范围（**表格每一行一个用例**）：xlsx 全量 35 用例 62 个请求步骤
行（用户确认 2026-12-03 扩至全量——初版 21 例=13 失败步骤行+2 张定
向探测表 8 行，用户确认 2026-12-02）+ 未通过项报告探测表 8 行（随机
短句 4 行 + 切档矩阵 4 行）= 70 用例。断言严格按 xlsx 断言明细逐条实
现（HTTP 状态码/落区间/存在性/大于阈值/等于/不存在或为 null/SSE 分
片与 [DONE]/归一化 finish_reason/tool_calls/reasoning_content/JSON
Object/JSON Schema/预置关键词/组合断言列逻辑）。三项缺陷（未通过项报
告口径——正向断言，修复后应 PASS，当前实现预期 FAIL=缺陷复现）：
1. 固定 64 token 模板头恒计入 cached_tokens——冷启动「cached==0 或
   不存在」断言永不成立（#3s1/#4s1/#5s5/s6/s8 + 随机短句探测 4 行；
   期望：冷启动 cached=0，模板头单独字段体现）
2. prompt_cache_options 不参与缓存键——切档（5m/空ttl/30m/1h/ttl-
   only/explicit/流式）命中旧条目不重写，write>800 断言失败（#3s2/
   s3/s4、#4s3/s4/s7/s9 + 切档矩阵 4 行；期望：切档必须重新写入）
3. 流式 include_usage=false 末块 usage 缺失（响应头 5m/1h 存在但
   usage.prompt_tokens_details.cache_write_tokens 取不到，#4s11；
   期望：流式场景以响应头为准并文档明确，或末块带 usage）

源报告附表计数与具名失败步骤存在 ±1~2 出入（#4 附表失败 7 vs 根因
列具名 6 步、问题 1「6 步」vs 用例表现表 5 行、问题 2「9 步」vs 断言
面 7 步）——以具名步骤与 xlsx 断言明细为准，本套件覆盖全部具名失败
步骤。

重建口径（脱敏占位符，说明 sheet 规则）：${RUN_ID}=uuid4().hex[:8]
每用例每次运行新生成、置 system 内容开头（同用例内前置与核心步骤共
用）；${LONG_TEXT}=程序化连续英文叙事文本（原文档 5351/5353 字符
级对应原文写入 1088；程序化叙事 token 密度较低，2026-12-03 复测
实测 5351 字符仅 write 768 未达 >800 阈值——按说明 sheet「≥5000
字符」约束取 7680/7682 字符使 write 稳定 >800 且对齐原文 1088 量
级，用户确认 2026-12-03 建议修复 1；切档矩阵行约 11k 字符——复
测 write 1536 已验证达标；各用例段落轮转起点互异）；${USER_PROMPT}=「请回复：本次缓存链路验
证测试已完成。」（18 字符，#3s1-s3/#4s1-s8）与「请回复：缓存验证已
完成。」（12 字符，#3s4/#4s9-s11/#5 全部）；${CACHE_WRITE_HEADER_5M/
1H}=Msh-Usage-Cache-Write-Tokens-5m/1h（K54/K58/shjb 同名字段先例）；
max_completion_tokens 按步骤明细原样（#3s1-s3/#4s1-s8=1024，#3s4/
#4s9-s11/#5=4096；随机短句探测行为最小请求不带）；reasoning_effort
按表原样（缓存步骤 low，#5s6 high）。

自含前置设计（用例独立性）：原链路多步共享 RUN_ID+${LONG_TEXT}，本
套件每用例独立——切档/流式行在用例内自做一次「原链路上一步形态」前
置写入（不断言，仅保证切档语义前提；前置 HTTP 非 200 时核心请求不发
并直接判失败），前置与核心请求间隔 5 秒（说明 sheet 执行要求 1）。
#4s11 例外：独立新前缀直发（自含冷写入语义，使 usage>=800 断言语义
自洽——原链路位置在 s10 命中之后，与该断言本就矛盾）；md 期望为
「流式以响应头为准+文档明确」或「末块带 usage」两路，若厂商采纳前者，
第 5 项断言需同步调整为响应头口径（届时按用户指示处理）。

缓存隔离：缓存默认 5 分钟过期 + RUN_ID 每次运行唯一（说明 sheet 执
行要求 2），重跑天然隔离，无需等待过期。

全量重建补充（#1/#2/#6-#35）：${USER_PROMPT}/system 提示按 xlsx 步
骤明细标注字符数逐字对齐（导入级脚本校验）；${PROMPT_TEXT}=中文指
令前缀+英文叙事填充至 337/739 字符；${TOOL_SPEC}=通用 function 工
具（get_weather/get_time/get_current_time/tool_a/tool_b，含必填参
数）；${JSON_SCHEMA}=xlsx 原文逐字（weather）；${IMAGE_REF}=PIL 绘
制含 ${EXPECT_KEYWORD}（自拟 SJTWX97）3 处的 PNG data URI，user 要
求原样重复三遍使「共 3 处」可判；#33 ${IMAGE_REF}=公网 URL（用户
提供 2026-12-03 霜降节气主题图），关键词候选集（霜降/柿子/10/23/
orange/橙色/黄）命中 ≥3 个；
${VIDEO_REF}=最小 mp4 占位（素材脱敏不可用、本地无 ffmpeg/imageio
——#34/#35 关键词「共 3 处」降级为观察留证，硬断言仅 HTTP 200 协
议接受，提供原视频素材后可升级）；#17 落区间 [86,86]/[89,89]/
[87,87] 按原文实现为 completion_tokens ∈ {86,87,89}。

采样参数：请求经 api_client.session.post 直发、payload 全量自构造，
不经客户端级采样注入（同 cyts 口径）。

录制与报告（同 cyts 口径）：**全轮次录制**——_send 每调用追加一轮
（scene/请求体/响应摘要/HTTP/耗时）至 _PENDING_ROUNDS，_finish 随记
录收口；conftest 会话末导出 sjtw_records.json（alluredir 同级）并由
base/sjtw_agdc2_97_html_report.py 生成 HTML+MD（MD 按源报告结构：
总体结论/未通过用例/用例明细）至 --summary-report-dir。

Jenkins：仅 marker 执行（sjtw_agdc2_97，不进 SPECIFIC_TEST——用户指
定；conftest 默认收集排除，仅显式点名时执行）。
"""

import json
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

# 全量用例录制（报告数据源）：每用例一条（含全轮次 rounds），内存态；
# conftest 在会话末导出 JSON 并生成 HTML/MD 报告
# （base/sjtw_agdc2_97_html_report.py）。
_SJTW_RECORDER: List[Dict[str, Any]] = []
# 当前用例的轮次暂存（_send 每调用追加一轮；_record 随记录收口清空）
_PENDING_ROUNDS: List[Dict[str, Any]] = []
# 当前轮次场景标签（_log_payload 每次调用更新）
_CURRENT_SCENE: str = ""
# 前置写入与核心请求的步骤间隔（说明 sheet 执行要求 1：建议 5 秒）
_STEP_WAIT_SECONDS = 5
# xlsx 断言阈值：cache_write_tokens > 800 / prompt_tokens > 600
_WRITE_THRESHOLD = 800
_PROMPT_THRESHOLD = 600
# 叙事文本长度（正文长度）：原文档 5351/5353 字符级对应原文写入
# 1088 形态（真实英文文章 token 密度较高）；程序化叙事密度较低
# （2026-12-03 复测实测 5351 字符≈906 prompt tokens→write 768 未
# 达 >800 阈值），按说明 sheet「≥5000 字符」约束取 7680/7682 字
# 符使 write 稳定 >800 且对齐原文 1088 量级（用户确认 2026-12-03
# ——建议修复 1）；切档矩阵行约 11k=md 实测 prompt≈2389 token 形
# 态近似重建（复测 write 1536 已验证达标）
_NARR_MAIN = 7680
_NARR_LONGER = 7682
_NARR_11000 = 10951
_USER_18 = "请回复：本次缓存链路验证测试已完成。"
_USER_12 = "请回复：缓存验证已完成。"


# ---------------------------------------------------------------- 引擎

def _url(api_client: ModelAPIClient) -> str:
    return f"{api_client.api_prefix}/chat/completions"


def _append_round(payload: Dict[str, Any], out: Dict[str, Any]) -> None:
    """追加一轮收发录制（scene 取最近一次 _log_payload 标签）。"""
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "done": out.get("done"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, payload: Dict[str, Any],
          stream: bool, timeout: Optional[int] = None) -> Dict[str, Any]:
    """发送单请求并聚合（chat 单协议 × 非流式/流式；流式含 [DONE] 检
    测与 usage 帧合并、响应头捕获）。"""
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    start = time.time()
    resp = api_client.session.post(
        _url(api_client), json=payload, headers=headers,
        timeout=timeout or api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": False, "elapsed": elapsed,
        "tool_calls": None, "chunk_count": 0, "final_usage_choices": None,
        "reasoning_alt": "",
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
        except ValueError:
            _append_round(payload, out)
            return out
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            out["content"] = str(msg.get("content") or "")
            out["reasoning"] = str(msg.get("reasoning_content") or "")
            out["reasoning_alt"] = str(msg.get("reasoning") or "")
            out["finish"] = choices[0].get("finish_reason")
            if msg.get("tool_calls"):
                out["tool_calls"] = msg["tool_calls"]
        _append_round(payload, out)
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
            out["done"] = True
            continue
        try:
            frame = json.loads(data_str)
        except ValueError:
            continue
        out["chunk_count"] += 1
        if frame.get("usage"):
            out["usage"].update(frame["usage"])
            out["final_usage_choices"] = frame.get("choices")
        choices = frame.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        out["content"] += str(delta.get("content") or "")
        out["reasoning"] += str(delta.get("reasoning_content") or "")
        out["reasoning_alt"] += str(delta.get("reasoning") or "")
        if choices[0].get("finish_reason"):
            out["finish"] = choices[0]["finish_reason"]
    _append_round(payload, out)
    return out


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for k, v in headers.items():
        if k.lower() == name.lower():
            try:
                return int(str(v).strip())
            except (TypeError, ValueError):
                return None
    return None


def _ptd_int(usage: Dict[str, Any], key: str) -> Optional[int]:
    """usage.prompt_tokens_details.<key>：整数值返回、缺失或 null 返回
    None（xlsx 断言口径「不存在或为 null」的判定基础）。"""
    pd = usage.get("prompt_tokens_details")
    if isinstance(pd, dict):
        v = pd.get(key)
        if isinstance(v, int):
            return v
    return None


def _ctd_int(usage: Dict[str, Any], key: str) -> Optional[int]:
    """usage.completion_tokens_details.<key>（#6/#7 思考计数断言基础）。"""
    cd = usage.get("completion_tokens_details")
    if isinstance(cd, dict):
        v = cd.get(key)
        if isinstance(v, int):
            return v
    return None


def _run_id() -> str:
    """${RUN_ID}：8 位随机字母数字串（说明 sheet：每用例每次运行新生
    成，置 system 内容开头，缓存隔离）。"""
    return uuid.uuid4().hex[:8]


# ---------------------------------------------------------------- 构造

_NARRATIVE_WORDS = (
    "the regional audit team schedules a monthly review of every "
    "warehouse ledger and the verification system records each "
    "inventory movement against the signed transport manifests "
    "operators confirm the received quantities every morning and the "
    "archive keeps a permanent copy of each report for later "
    "inspection the same process repeats across all districts until "
    "every discrepancy is resolved and every batch is matched with "
    "its corresponding ledger entry"
).split()


def _long_text(variant: int, length: int) -> str:
    """${LONG_TEXT}：连续英文叙事文本，确定性生成（段落词序轮转起点
    随 variant 互异），截取至指定长度（说明 sheet：可由任意一段公开英
    文文章截取，长度 ≥ 5000 字符）。"""
    words = _NARRATIVE_WORDS
    n = len(words)
    idx = variant * 13 % n
    parts: List[str] = []
    total = 0
    while total < length:
        sent = " ".join(words[(idx + i) % n] for i in range(n))
        parts.append(sent)
        total += len(sent) + 1
        idx = (idx + n) % n
    return " ".join(parts)[:length]


def _cache_payload(api_client: ModelAPIClient, run_id: str, text: str,
                   user_prompt: str, mct: int,
                   options: Optional[Dict[str, Any]], *,
                   stream: bool = False,
                   include_usage: Optional[bool] = None,
                   effort: str = "low") -> Dict[str, Any]:
    """缓存类请求体（xlsx 步骤明细重建：system=${RUN_ID}+${LONG_TEXT}、
    max_completion_tokens/prompt_cache_options/reasoning_effort 原样）。"""
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "max_completion_tokens": mct,
        "messages": [
            {"role": "system", "content": f"{run_id} {text}"},
            {"role": "user", "content": user_prompt},
        ],
        "reasoning_effort": effort,
    }
    if options is not None:
        payload["prompt_cache_options"] = dict(options)
    if stream:
        payload["stream"] = True
        if include_usage is not None:
            payload["stream_options"] = {"include_usage": include_usage}
    return payload


def _probe_user(idx: int) -> str:
    """随机短句探测内容（md 问题 1 定向探测：内容每次不同、约 95~101
    token 形态；词序轮转互异 + RUN_ID 保证唯一）。"""
    words = _NARRATIVE_WORDS
    n = len(words)
    body = " ".join(words[(idx * 11 + i) % n] for i in range(64))
    return f"Cold start probe {idx} tag {_run_id()}. {body}"


# ---------------------------------------------------------------- 断言

def _log_payload(test_logger, case_tag: str, payload: Dict[str, Any],
                 stream: bool, extra: str = "") -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = case_tag + (f"（{extra}）" if extra else "")
    TestLogger.log_request(
        test_logger,
        payload.get("messages") or [payload],
        {"endpoint": "/v1/chat/completions", "stream": stream,
         "scene": _CURRENT_SCENE},
    )


def _ok_200(fail: List[str], tag: str, r: Dict[str, Any]) -> bool:
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200），"
                    f"响应: {r['text'][:300]}")
        return False
    return True


def _ok_prompt_gt(fail: List[str], tag: str, r: Dict[str, Any],
                  threshold: int) -> None:
    v = r["usage"].get("prompt_tokens")
    if not (isinstance(v, int) and v > threshold):
        fail.append(f"[{tag}] prompt_tokens 应 > {threshold}（实测 {v!r}）")


def _ok_write_gt(fail: List[str], tag: str, r: Dict[str, Any],
                 defect_note: str) -> None:
    """断言 D 组（write>800）：$.usage.prompt_tokens_details.
    cache_write_tokens > 800。"""
    v = _ptd_int(r["usage"], "cache_write_tokens")
    if not (isinstance(v, int) and v > _WRITE_THRESHOLD):
        fail.append(
            f"[{tag}] cache_write_tokens 应 > {_WRITE_THRESHOLD}"
            f"（实测 {v!r}——{defect_note}）")


# 缺陷标签（报告「三缺陷修复情况」扫描依据；2026-12-03 复测归因修
# 正——切档场景的命中归因为缺陷 2 而非缺陷 1，#4s11 拿到 usage 值时
# 不再标缺陷 3）
_DEFECT_1 = "【缺陷1】固定 64 token 模板头恒计入 cached_tokens"
_DEFECT_2_HIT = ("【缺陷2】切档后仍命中旧条目"
                 "（prompt_cache_options 不参与缓存键）")
_DEFECT_3 = ("【缺陷3】流式 include_usage=false 末块 usage 缺失，"
             "计量只能从响应头取")


def _ok_cold(fail: List[str], tag: str, r: Dict[str, Any],
             note: str = "") -> None:
    """断言 C||D 宽容组合：$.usage.prompt_tokens_details.cached_tokens
    == 0 或不存在/为 null（xlsx 组合断言列口径）。note=缺陷归因文
    案（默认 _DEFECT_1 模板头；切档场景传 _DEFECT_2_HIT）。"""
    v = _ptd_int(r["usage"], "cached_tokens")
    if v is None or v == 0:
        return
    fail.append(
        f"[{tag}] 冷启动 cached_tokens 应为 0 或不存在（实测 {v!r}——"
        f"{note or _DEFECT_1}）")


def _ok_done(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if not r.get("done"):
        fail.append(f"[{tag}] SSE 未收到 [DONE]（断言：SSE 正常结束）")


def _ok_cache_headers(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """断言：${CACHE_WRITE_HEADER_5M} 与 ${CACHE_WRITE_HEADER_1H} 均返
    回（Msh-Usage-Cache-Write-Tokens-5m/1h 可解析为整数；另一档为 0 属
    正常——只写所求档）。"""
    for name in ("Msh-Usage-Cache-Write-Tokens-5m",
                 "Msh-Usage-Cache-Write-Tokens-1h"):
        v = _header_int(r["headers"], name)
        if not (isinstance(v, int) and v >= 0):
            fail.append(f"[{tag}] 计量响应头缺失 {name} 或非整数"
                        f"（实测 {v!r}）")


def _ok_usage_write_ge(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """断言：$.usage.prompt_tokens_details.cache_write_tokens >= 800
    （流式 include_usage=false 末块 usage——md 问题 3）。缺失=缺陷 3
    复现；拿到值但未达阈值=缺陷 3 已修复形态（非缺陷面）。"""
    v = _ptd_int(r["usage"], "cache_write_tokens")
    if isinstance(v, int) and v >= _WRITE_THRESHOLD:
        return
    if v is None:
        fail.append(
            f"[{tag}] usage.prompt_tokens_details.cache_write_tokens 应"
            f" >= {_WRITE_THRESHOLD}（实测缺失——{_DEFECT_3}）")
    else:
        fail.append(
            f"[{tag}] usage.prompt_tokens_details.cache_write_tokens 应"
            f" >= {_WRITE_THRESHOLD}（实测 {v}——末块 usage 已返回，"
            f"缺陷 3 修复形态；写入量未达阈值非缺陷面）")


# ------------------------------------------------- 全量步骤断言（#1-#35）

def _rc_text(r: Dict[str, Any]) -> str:
    return (r["reasoning"] or "").strip()


def _ok_content(fail: List[str], tag: str, r: Dict[str, Any],
                note: str = "") -> None:
    if not r["content"].strip():
        fail.append(f"[{tag}] 正文为空{note}，响应: {r['text'][:300]}")


def _ok_finish_in(fail: List[str], tag: str, r: Dict[str, Any],
                  allowed: tuple) -> None:
    if r["finish"] not in allowed:
        fail.append(f"[{tag}] 归一化 finish_reason 应为 "
                    f"{'/'.join(allowed)}（实测 {r['finish']!r}）")


def _ok_ct_range(fail: List[str], tag: str, r: Dict[str, Any],
                 lo: int, hi: int) -> None:
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(ct, int) and lo <= ct <= hi):
        fail.append(f"[{tag}] completion_tokens 应落区间 [{lo},{hi}]"
                    f"（实测 {ct!r}）")


def _ok_ct_in(fail: List[str], tag: str, r: Dict[str, Any],
              allowed: frozenset) -> None:
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(ct, int) and ct in allowed):
        fail.append(f"[{tag}] completion_tokens 应落区间 "
                    f"{sorted(allowed)} 之一（实测 {ct!r}）")


def _ok_ct_ge(fail: List[str], tag: str, r: Dict[str, Any],
              lo: int = 1) -> None:
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(ct, int) and ct >= lo):
        fail.append(f"[{tag}] completion_tokens 应 >= {lo}"
                    f"（实测 {ct!r}）")


def _ok_usage_key_present(fail: List[str], tag: str, r: Dict[str, Any],
                          key: str) -> None:
    if r["usage"].get(key) is None:
        fail.append(f"[{tag}] usage.{key} 应存在（非 null），"
                    f"usage={r['usage']!r}")


def _ok_rc_present(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if not _rc_text(r):
        fail.append(f"[{tag}] reasoning_content 应存在（非 null）"
                    f"——实测缺失")


def _ok_rc_len_gt1(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if len(_rc_text(r)) <= 1:
        fail.append(f"[{tag}] reasoning_content 文本长度应 > 1"
                    f"（实测 {len(_rc_text(r))}）")


def _ok_rc_absent(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if _rc_text(r):
        fail.append(f"[{tag}] reasoning_content 应不存在或为 null"
                    f"（实测长度 {len(_rc_text(r))}）")


def _ok_case6_combo(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """#6 组合 A&&C&&(B||D)：C=reasoning_tokens ≤ completion_tokens；
    B/D=reasoning_content 存在 ‖ reasoning 存在（A=200 前置）。"""
    rt = _ctd_int(r["usage"], "reasoning_tokens")
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(rt, int) and isinstance(ct, int) and rt <= ct):
        fail.append(f"[{tag}] 应满足 reasoning_tokens ≤ completion_"
                    f"tokens（实测 rt={rt!r}, ct={ct!r}）")
    if not (_rc_text(r) or (r["reasoning_alt"] or "").strip()):
        fail.append(f"[{tag}] reasoning_content 或 reasoning 应存在其"
                    f"一（实测均缺失）")


def _ok_case7_combo(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """#7 组合 (A&&B&&C)||(A&&D&&E)||(A&&D&&F)||(A&&B&&F)：B=rc 存在
    C=rt>0 D=rc 不存在 E=rt==0 F=rt 不存在（A=200 前置）。"""
    rc = bool(_rc_text(r))
    rt = _ctd_int(r["usage"], "reasoning_tokens")
    ok = ((rc and isinstance(rt, int) and rt > 0)
          or (not rc and isinstance(rt, int) and rt == 0)
          or (not rc and rt is None)
          or (rc and rt is None))
    if not ok:
        fail.append(f"[{tag}] 组合断言不成立: reasoning_content 存在="
                    f"{rc}, reasoning_tokens={rt!r}（应满足 (rc 存在&&"
                    f"rt>0)‖(rc 不存在&&rt==0)‖(rc 不存在&&rt 不存在)‖"
                    f"(rc 存在&&rt 不存在)）")


def _ok_tool_calls(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if not r["tool_calls"]:
        fail.append(f"[{tag}] tool_calls 应存在（非 null）——实测缺"
                    f"失，finish={r['finish']!r}")


def _parse_content_json(r: Dict[str, Any]) -> Any:
    text = r["content"].strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    for fence in ("```json", "```"):
        if text.startswith(fence) and text.endswith("```"):
            try:
                return json.loads(text[len(fence):-3].strip())
            except ValueError:
                pass
    return None


def _ok_json_object(fail: List[str], tag: str, r: Dict[str, Any]) -> Any:
    obj = _parse_content_json(r)
    if not isinstance(obj, dict):
        fail.append(f"[{tag}] assistant 文本应为合法 JSON Object（实"
                    f"测不可解析），正文截={r['content'][:200]!r}")
        return None
    return obj


def _ok_json_schema(fail: List[str], tag: str, r: Dict[str, Any],
                    obj: Any) -> None:
    """${JSON_SCHEMA}（weather）结构核验：required 三字段 + 类型 +
    location 枚举。"""
    if not isinstance(obj, dict):
        return
    problems = []
    for key in ("location", "temperature", "conditions"):
        if key not in obj:
            problems.append(f"缺字段 {key}")
    if "location" in obj and obj["location"] not in ("London", "New York"):
        problems.append(f"location={obj['location']!r} 不在枚举 "
                        f"[London, New York]")
    if ("temperature" in obj
            and not isinstance(obj["temperature"], (int, float))):
        problems.append(f"temperature={obj['temperature']!r} 非数值")
    if "conditions" in obj and not isinstance(obj["conditions"], str):
        problems.append(f"conditions={obj['conditions']!r} 非字符串")
    if problems:
        fail.append(f"[{tag}] JSON 结构不满足 ${{JSON_SCHEMA}}: "
                    f"{'; '.join(problems)}，正文截={r['content'][:200]!r}")


def _ok_keyword_ge3(fail: List[str], tag: str, r: Dict[str, Any],
                    keyword: str) -> None:
    n = r["content"].count(keyword)
    if n < 3:
        fail.append(f"[{tag}] 正文应包含预置关键词 {keyword}（共 3 "
                    f"处——实测 {n} 处），正文截={r['content'][:200]!r}")


def _ok_keywords_ge(fail: List[str], tag: str, r: Dict[str, Any],
                    keywords: tuple, need: int = 3) -> None:
    """多关键词候选集断言（#33 真实公网图片——图中具体文案未知，
    以候选集命中数衡量识别结果，大小写不敏感）。"""
    text = r["content"].lower()
    hits = [k for k in keywords if k.lower() in text]
    if len(hits) < need:
        fail.append(f"[{tag}] 正文应至少命中 {need} 个预置关键词"
                    f"（候选 {list(keywords)}——实测命中 {hits}），"
                    f"正文截={r['content'][:200]!r}")


def _ok_400(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if r["status"] != 400:
        fail.append(f"[{tag}] HTTP {r['status']}（应 400——非法参数"
                    f"应被拒绝），响应: {r['text'][:300]}")


def _ok_not_5xx(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if r["status"] in (500, 502, 503, 504):
        fail.append(f"[{tag}] HTTP {r['status']} 不得属于 "
                    f"500/502/503/504（探测型——非 5xx 即视为通过）")


def _ok_chunks_ge2(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    if r["chunk_count"] < 2:
        fail.append(f"[{tag}] SSE 分片数量应 ≥ 2 个 chunk"
                    f"（实测 {r['chunk_count']}）")


def _ok_usage_choices_empty(fail: List[str], tag: str,
                            r: Dict[str, Any]) -> None:
    fuc = r["final_usage_choices"]
    if not (isinstance(fuc, list) and len(fuc) == 0):
        fail.append(f"[{tag}] 流式末块 usage 帧 choices 应为空数组"
                    f"（实测 {fuc!r}——未发 usage 帧时字段缺失同判）")


def _ok_write_eq0(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    v = _ptd_int(r["usage"], "cache_write_tokens")
    if not (isinstance(v, int) and v == 0):
        fail.append(f"[{tag}] cache_write_tokens 应 == 0（命中形态"
                    f"——实测 {v!r}）")


def _ok_cached_gt800(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    v = _ptd_int(r["usage"], "cached_tokens")
    if not (isinstance(v, int) and v > _WRITE_THRESHOLD):
        fail.append(f"[{tag}] cached_tokens 应 > {_WRITE_THRESHOLD}"
                    f"（命中前置写入条目——实测 {v!r}）")


# ------------------------------------------------- 全量构造（#1-#35）

def _fn_tool(name: str, description: str, param: str,
             param_desc: str) -> Dict[str, Any]:
    """${TOOL_SPEC} 重建：function 名 + 描述 + 含必填参数的 schema。"""
    return {"type": "function",
            "function": {"name": name, "description": description,
                         "parameters": {"type": "object",
                                        "properties": {param: {
                                            "type": "string",
                                            "description": param_desc}},
                                        "required": [param]}}}


_TOOL_WEATHER = _fn_tool("get_weather", "查询指定城市天气", "city", "城市名")
_TOOL_TIME = _fn_tool("get_time", "查询当前时间", "timezone", "时区")
_TOOL_CURRENT_TIME = _fn_tool("get_current_time", "查询当前时间",
                              "timezone", "时区")
_TOOL_A = _fn_tool("tool_a", "测试工具 A", "x", "输入参数 x")
_TOOL_B = _fn_tool("tool_b", "测试工具 B", "y", "输入参数 y")

# ${JSON_SCHEMA}（#25 天气 schema——xlsx 步骤明细原文逐字）
_JSON_SCHEMA_WEATHER = {
    "name": "weather",
    "schema": {
        "properties": {
            "conditions": {"description": "Weather conditions description",
                           "type": "string"},
            "location": {"description": "City or location name",
                         "enum": ["London", "New York"], "type": "string"},
            "temperature": {"description": "Temperature in Celsius",
                            "type": "number"},
        },
        "required": ["location", "temperature", "conditions"],
        "type": "object",
    },
    "strict": True,
}

# ${EXPECT_KEYWORD}（脱敏——自拟特征词；图片渲染 3 处，user 要求原样
# 重复三遍使「共 3 处」断言可判）
_EXPECT_KEYWORD = "SJTWX97"
# ${VIDEO_REF}（脱敏不可用——最小 mp4 占位；本地无 ffmpeg/imageio，
# 视频无法携带文字，关键词断言降级观察，见 #34/#35 docstring）
_MIN_MP4_B64 = "AAAAIGZ0eXBtcDQyAAAAAG1wNDJpc29tAAAACGZyZWU="


def _png_data_uri(keyword: str) -> str:
    """${IMAGE_REF} base64 data URI 重建：PIL 绘制含关键词 3 处的
    PNG（160x80 放大 3 倍提升可读性）。"""
    import base64
    import io as _io
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (160, 80), "white")
    draw = ImageDraw.Draw(img)
    for xy in ((6, 8), (6, 34), (6, 60)):
        draw.text(xy, keyword, fill="black")
    img = img.resize((480, 240))
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    return ("data:image/png;base64,"
            + base64.b64encode(buf.getvalue()).decode())


def _prompt_text(prefix: str, n: int) -> str:
    """${PROMPT_TEXT}：中文指令前缀 + 英文叙事填充至恰 n 字符。"""
    return (prefix + _long_text(23, n))[:n]


# 各步 ${USER_PROMPT}/system 重建（字符数对齐 xlsx 步骤明细标注值，
# 由导入级验证脚本逐字校验）
_P16 = "请回复：输出长度校验测试已完成。"
_P36 = "请解释推理token与输出token的计数关系，并直接回复一句话的结论。"
_SYS13 = "请你只直接回答下面的问题。"
_P6 = "1+1等于?"
_P89 = ("So, please think step by step and then answer briefly: "
        "what is seventeen plus twenty-six?")
_SYS27 = "你是思考模式行为验证的小助手，请认真思考后再给出回答。"
_P15 = "请回复：思考模式验证测试完成。"
_P19 = "请调用天气工具查询北京今天的天气情况。"
_P11 = "请调用工具查北京天气。"
_P21 = "请直接回复：本次协议连通性验证测试已完成。"
_P27 = "请你调用天气工具查询北京现在的实时天气情况并简要回复。"
_P4 = "你好世界"
_P14 = "请回复：流式验证测试已完成。"
_SYS28 = "你是流式协议完整性验证的专用小助手，请直接给出简明回答。"
_P5 = "回复你好。"
_P35 = "请你按照给定的schema输出伦敦当前天气情况的结构化JSON结果吧。"
_SYS41 = "你是缓存断点行为探测的专用验证小助手，请认真阅读用户消息之后按照要求直接给出回复。"
_MM_PROMPT = "画面中的文字是什么？请原样重复三遍。"
# #33 公网图片（用户提供 2026-12-03：霜降节气主题图）与关键词候选集
_IMAGE_URL_33 = ("https://pic.rmb.bdstatic.com/bjh/cms/251023/"
                 "cf02f56bb8d8c4c85dd197487a4d2616_1761202446.7427_389.jpeg")
_IMAGE33_KEYWORDS = ("霜降", "柿子", "10", "23", "orange", "橙色", "黄")
_IMAGE33_PROMPT = "请描述这张图片的内容（画面中的文字、主题与主体元素）。"


# ---------------------------------------------------------------- 用例基座

def _record(title: str, failures: List[str], ref: str = "",
            expect: str = "") -> None:
    """录制一条用例结果（含全轮次 rounds；内存态，会话末由 conftest
    导出）。"""
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _SJTW_RECORDER.append({
        "title": title,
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


def _finish(title: str, failures: List[str], test_logger,
            ref: str = "", expect: str = "") -> None:
    _record(title, failures, ref=ref, expect=expect)
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# 切档缺陷说明（md 问题 2：prompt_cache_options 不参与缓存键）
_DEFECT_2 = ("【缺陷2】prompt_cache_options 不参与缓存键，"
             "切档命中旧条目不重写")
# 冷启动写入缺陷说明（冷启动行 write 不达阈值的兜底说明）
_DEFECT_W = "冷启动写入量未达阈值（写入 1088/960 形态为正常，达阈即过）"


def _cold_send(api_client: ModelAPIClient, test_logger, case_tag: str,
               variant: int, narr_len: int, user_prompt: str, mct: int,
               options: Optional[Dict[str, Any]], *,
               stream: bool = False,
               include_usage: Optional[bool] = None,
               effort: str = "low") -> Dict[str, Any]:
    """冷启动单发行基座：全新 RUN_ID+叙事文本直发（#3s1/#4s1/#5s5/
    s6/s8、切档矩阵第 1 行）。"""
    payload = _cache_payload(
        api_client, _run_id(), _long_text(variant, narr_len),
        user_prompt, mct, options, stream=stream,
        include_usage=include_usage, effort=effort)
    _log_payload(test_logger, case_tag, payload, stream,
                extra=json.dumps(options, ensure_ascii=False)
                if options else "无 prompt_cache_options")
    r = _send(api_client, payload, stream)
    test_logger.info(f"[{case_tag}] HTTP {r['status']}, "
                     f"usage={r['usage']!r}")
    return r


def _preconditioned_send(api_client: ModelAPIClient, test_logger,
                          case_tag: str, variant: int, narr_len: int,
                          pre_user: str, pre_mct: int,
                          pre_options: Optional[Dict[str, Any]],
                          core_user: str, core_mct: int,
                          core_options: Optional[Dict[str, Any]], *,
                          core_stream: bool = False,
                          include_usage: Optional[bool] = None,
                          pre_effort: str = "low",
                          core_effort: str = "low",
                          fail: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """切档/流式行基座：自含前置写入（镜像原链路上一步请求形态，不断
    言）→ 步骤间隔 5 秒 → 核心请求发送。前置与核心共用本用例 RUN_ID+
    叙事文本（说明 sheet：同一用例步骤共用）。前置 HTTP 非 200 时核心
    请求不发（切档语义前提不成立，由调用方判失败），返回 None。"""
    fail = fail if fail is not None else []
    run_id = _run_id()
    text = _long_text(variant, narr_len)
    pre_payload = _cache_payload(api_client, run_id, text, pre_user,
                                 pre_mct, pre_options,
                                 effort=pre_effort)
    _log_payload(test_logger, f"{case_tag} 前置写入", pre_payload, False,
                 extra=json.dumps(pre_options, ensure_ascii=False)
                 if pre_options else "无 prompt_cache_options")
    pre = _send(api_client, pre_payload, False)
    test_logger.info(f"[{case_tag} 前置] HTTP {pre['status']}, "
                     f"usage={pre['usage']!r}")
    if pre["status"] != 200:
        fail.append(f"[{case_tag} 前置写入] HTTP {pre['status']}（应 "
                    f"200——切档语义前提不成立，核心请求未发），响应: "
                    f"{pre['text'][:300]}")
        return None
    time.sleep(_STEP_WAIT_SECONDS)
    core_payload = _cache_payload(
        api_client, run_id, text, core_user, core_mct, core_options,
        stream=core_stream, include_usage=include_usage,
        effort=core_effort)
    _log_payload(test_logger, f"{case_tag} 核心", core_payload, core_stream,
                 extra=json.dumps(core_options, ensure_ascii=False)
                 if core_options else "无 prompt_cache_options")
    r = _send(api_client, core_payload, core_stream)
    test_logger.info(f"[{case_tag} 核心] HTTP {r['status']}, "
                     f"usage={r['usage']!r}")
    return r


def _write_then(api_client: ModelAPIClient, test_logger, tag: str,
                run_id: str, text: str, user_prompt: str, mct: int,
                options: Optional[Dict[str, Any]], *,
                stream: bool = False,
                include_usage: Optional[bool] = None,
                effort: str = "low") -> Dict[str, Any]:
    """命中步前置写入（不断言）：同一 run_id+text 下按给定形态发一
    次请求，供后续核心请求回读命中（#4s2/s5/s6/s8/s10、#5s9）。"""
    payload = _cache_payload(api_client, run_id, text, user_prompt,
                             mct, options, stream=stream,
                             include_usage=include_usage, effort=effort)
    _log_payload(test_logger, tag, payload, stream,
                extra=json.dumps(options, ensure_ascii=False)
                if options else "无 prompt_cache_options")
    r = _send(api_client, payload, stream)
    test_logger.info(f"[{tag}] HTTP {r['status']}, usage={r['usage']!r}")
    return r


def _plain_send(api_client: ModelAPIClient, test_logger, tag: str,
                payload: Dict[str, Any], *,
                stream: bool = False) -> Dict[str, Any]:
    """非缓存域单发（#1/#2/#6-#35）：payload 全量自构造。"""
    _log_payload(test_logger, tag, payload, stream)
    r = _send(api_client, payload, stream)
    test_logger.info(f"[{tag}] HTTP {r['status']}, usage={r['usage']!r},"
                     f" finish={r['finish']!r}")
    return r


# ---------------------------------------------------------------- 套件类

class TestSjtwAGDC2_97:
    """世捷通网络 AGDC2-97 kimi-k3.1-pro 全量用例回放（70 用例——
    xlsx 35 用例 62 步骤行 + 2 张定向探测表 8 行，每行一个用例，全
    轮次录制）。"""

    # -------------------------------------------------- #3 主干链路（4 例）

    @pytest.mark.sjtw_agdc2_97
    def test_01_case3_step1_cold_default(self, api_client, test_logger):
        """#3 第 1 步：默认档（无 prompt_cache_options）冷启动写入
        ——A&&B&&(C||D)：200 + write>800 + (cached==0 或不存在)。实
        测 cached=64=缺陷 1 复现（写入量 1088 正常，仅模板头计入命
        中）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#3s1 默认档冷启动", 0,
                       _NARR_MAIN, _USER_18, 1024, None)
        if _ok_200(fail, "#3 第 1 步", r):
            _ok_write_gt(fail, "#3 第 1 步", r, _DEFECT_W)
            _ok_cold(fail, "#3 第 1 步", r)
        _finish("#3 第 1 步 默认档冷启动写入", fail, test_logger,
                ref="全量测试用例 #3 第 1 步；未通过项报告 问题 1",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_02_case3_step2_switch_5m(self, api_client, test_logger):
        """#3 第 2 步：切 5m（implicit）应重新写入——A&&B&&C&&(D||E)：
        200 + prompt>600 + write>800 + (cached==0 或不存在)。原链路
        s1 默认档写入→s2 切档；实测命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#3s2 切 5m", 1, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024, pre_options=None,
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "5m"},
            fail=fail)
        if r is not None and _ok_200(fail, "#3 第 2 步", r):
            _ok_prompt_gt(fail, "#3 第 2 步", r, _PROMPT_THRESHOLD)
            _ok_write_gt(fail, "#3 第 2 步", r, _DEFECT_2)
            _ok_cold(fail, "#3 第 2 步", r, note=_DEFECT_2_HIT)
        _finish("#3 第 2 步 切 5m 应重写", fail, test_logger,
                ref="全量测试用例 #3 第 2 步；未通过项报告 问题 2",
                expect="HTTP 200 + prompt_tokens > 600 + cache_write_tokens"
                       " > 800 + (cached_tokens == 0 或不存在)（组合 "
                       "A&&B&&C&&(D||E)）")

    @pytest.mark.sjtw_agdc2_97
    def test_03_case3_step3_switch_empty_ttl(self, api_client, test_logger):
        """#3 第 3 步：切空 ttl（implicit，宽容降级形态）应重新写入
        ——A&&B&&(C||D)：200 + write>800 + (cached==0 或不存在)。原链
        路上一步为 5m；实测命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#3s3 切空 ttl", 2, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "5m"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": ""},
            fail=fail)
        if r is not None and _ok_200(fail, "#3 第 3 步", r):
            _ok_write_gt(fail, "#3 第 3 步", r, _DEFECT_2)
            _ok_cold(fail, "#3 第 3 步", r, note=_DEFECT_2_HIT)
        _finish("#3 第 3 步 切空 ttl 应重写", fail, test_logger,
                ref="全量测试用例 #3 第 3 步；未通过项报告 问题 2",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_04_case3_step4_switch_30m(self, api_client, test_logger):
        """#3 第 4 步：切 30m 应重新写入——200 + write>800（本步仅两
        项断言，无冷启动组合）。原链路上一步为空 ttl；实测命中不重写
        =缺陷 2 复现（30m 为探测档，原实测 200 命中而非 400，原样保
        留）。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#3s4 切 30m", 3, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": ""},
            core_user=_USER_12, core_mct=4096,
            core_options={"mode": "implicit", "ttl": "30m"},
            fail=fail)
        if r is not None and _ok_200(fail, "#3 第 4 步", r):
            _ok_write_gt(fail, "#3 第 4 步", r, _DEFECT_2)
        _finish("#3 第 4 步 切 30m 应重写", fail, test_logger,
                ref="全量测试用例 #3 第 4 步；未通过项报告 问题 2",
                expect="HTTP 200 + cache_write_tokens > 800")

    # -------------------------------------------------- #4 档位语义（6 例）

    @pytest.mark.sjtw_agdc2_97
    def test_05_case4_step1_cold_1h(self, api_client, test_logger):
        """#4 第 1 步：1h（implicit）冷启动写入——A&&B&&C&&(D||E)：
        200 + prompt>600 + write>800 + (cached==0 或不存在)。实测
        cached=64=缺陷 1 复现（写入量 1088 正常）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#4s1 1h 冷启动", 4,
                       _NARR_MAIN, _USER_18, 1024,
                       {"mode": "implicit", "ttl": "1h"})
        if _ok_200(fail, "#4 第 1 步", r):
            _ok_prompt_gt(fail, "#4 第 1 步", r, _PROMPT_THRESHOLD)
            _ok_write_gt(fail, "#4 第 1 步", r, _DEFECT_W)
            _ok_cold(fail, "#4 第 1 步", r)
        _finish("#4 第 1 步 1h 冷启动写入", fail, test_logger,
                ref="全量测试用例 #4 第 1 步；未通过项报告 问题 1",
                expect="HTTP 200 + prompt_tokens > 600 + cache_write_tokens"
                       " > 800 + (cached_tokens == 0 或不存在)（组合 "
                       "A&&B&&C&&(D||E)）")

    @pytest.mark.sjtw_agdc2_97
    def test_06_case4_step3_ttl_only_shape(self, api_client, test_logger):
        """#4 第 3 步：ttl-only 参数形态（{"ttl":"1h"} 无 mode）应重
        新写入——A&&B&&(C||D)：200 + write>800 + (cached==0 或不存
        在)。原链路上一步为 1h implicit；实测命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#4s3 ttl-only 参数形态", 5,
            _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "1h"},
            core_user=_USER_18, core_mct=1024,
            core_options={"ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 3 步", r):
            _ok_write_gt(fail, "#4 第 3 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 3 步", r, note=_DEFECT_2_HIT)
        _finish("#4 第 3 步 ttl-only 参数形态应重写", fail, test_logger,
                ref="全量测试用例 #4 第 3 步；未通过项报告 问题 2",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_07_case4_step4_switch_5m(self, api_client, test_logger):
        """#4 第 4 步：切 5m 应重新写入——A&&B&&(C||D)：200 + write>
        800 + (cached==0 或不存在)。原链路上一步为 ttl-only 1h；实测
        命中 step1 的 1h 条目（cached=1152, write=0）=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#4s4 切 5m", 6, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"ttl": "1h"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "5m"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 4 步", r):
            _ok_write_gt(fail, "#4 第 4 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 4 步", r, note=_DEFECT_2_HIT)
        _finish("#4 第 4 步 切 5m 应重写", fail, test_logger,
                ref="全量测试用例 #4 第 4 步；未通过项报告 问题 2",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_08_case4_step7_switch_back_1h(self, api_client, test_logger):
        """#4 第 7 步：双向切档——切回 1h（implicit）应重新写入——
        A&&B&&(C||D)：200 + write>800 + (cached==0 或不存在)。原链路
        上一步为 5m；实测命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#4s7 切回 1h", 7, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "5m"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 7 步", r):
            _ok_write_gt(fail, "#4 第 7 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 7 步", r, note=_DEFECT_2_HIT)
        _finish("#4 第 7 步 切回 1h 应重写", fail, test_logger,
                ref="全量测试用例 #4 第 7 步；未通过项报告 问题 2",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_09_case4_step9_stream_switch(self, api_client, test_logger):
        """#4 第 9 步：流式形态 1h（implicit，stream+include_usage=
        true）应重新写入——200 + SSE [DONE] + write>800。原链路上一步
        为 explicit 非流式；实测命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "#4s9 流式 1h", 8, _NARR_MAIN,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "explicit"},
            core_user=_USER_12, core_mct=4096,
            core_options={"mode": "implicit", "ttl": "1h"},
            core_stream=True, include_usage=True,
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 9 步", r):
            _ok_done(fail, "#4 第 9 步", r)
            _ok_write_gt(fail, "#4 第 9 步", r, _DEFECT_2)
        _finish("#4 第 9 步 流式 1h 应重写", fail, test_logger,
                ref="全量测试用例 #4 第 9 步；未通过项报告 问题 2",
                expect="HTTP 200 + SSE [DONE] + cache_write_tokens > 800")

    @pytest.mark.sjtw_agdc2_97
    def test_10_case4_step11_stream_usage_false(self, api_client,
                                                test_logger):
        """#4 第 11 步：流式 1h + include_usage=false——200 + SSE
        [DONE] + 计量响应头 5m/1h 均返回 + 末块 usage.cache_write_
        tokens >= 800。实测头在而 usage 缺失=缺陷 3 复现。独立新前缀
        直发（自含冷写入语义，使 >=800 断言自洽——原链路位置在 s10
        命中后与该断言矛盾）；md 期望「流式以响应头为准+文档明确」或
        「末块带 usage」两路，若采纳前者本断言需同步调整。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#4s11 流式 usage 缺失", 9,
                       _NARR_MAIN, _USER_12, 4096,
                       {"mode": "implicit", "ttl": "1h"},
                       stream=True, include_usage=False)
        if _ok_200(fail, "#4 第 11 步", r):
            _ok_done(fail, "#4 第 11 步", r)
            _ok_cache_headers(fail, "#4 第 11 步", r)
            _ok_usage_write_ge(fail, "#4 第 11 步", r)
        _finish("#4 第 11 步 流式 include_usage=false 应有 usage 计量",
                fail, test_logger,
                ref="全量测试用例 #4 第 11 步；未通过项报告 问题 3",
                expect="HTTP 200 + SSE [DONE] + 计量响应头 5m/1h 均返回"
                       " + usage.prompt_tokens_details.cache_write_tokens"
                       " >= 800")

    # ------------------------------------------- #5 参数边界矩阵（3 例）

    @pytest.mark.sjtw_agdc2_97
    def test_11_case5_step5_cold_5m(self, api_client, test_logger):
        """#5 第 5 步：5m（implicit）冷启动写入——A&&B&&(C||D)：200
        + write>800 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复
        现（写入量 960 形态正常）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s5 5m 冷启动", 10,
                       _NARR_MAIN, _USER_12, 4096,
                       {"mode": "implicit", "ttl": "5m"})
        if _ok_200(fail, "#5 第 5 步", r):
            _ok_write_gt(fail, "#5 第 5 步", r, _DEFECT_W)
            _ok_cold(fail, "#5 第 5 步", r)
        _finish("#5 第 5 步 5m 冷启动写入", fail, test_logger,
                ref="全量测试用例 #5 第 5 步；未通过项报告 问题 1",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_12_case5_step6_cold_effort_high(self, api_client, test_logger):
        """#5 第 6 步：5m（implicit）+ reasoning_effort=high 冷启动写
        入（换档 effort 应视作新缓存键重新写入）——A&&B&&(C||D)：200
        + write>800 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复
        现。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s6 effort=high 冷启动",
                       11, _NARR_MAIN, _USER_12, 4096,
                       {"mode": "implicit", "ttl": "5m"}, effort="high")
        if _ok_200(fail, "#5 第 6 步", r):
            _ok_write_gt(fail, "#5 第 6 步", r, _DEFECT_W)
            _ok_cold(fail, "#5 第 6 步", r)
        _finish("#5 第 6 步 5m+effort=high 冷启动写入", fail, test_logger,
                ref="全量测试用例 #5 第 6 步；未通过项报告 问题 1",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_13_case5_step8_cold_longer_prefix(self, api_client,
                                               test_logger):
        """#5 第 8 步：5m（implicit）更长前缀（${LONG_TEXT} 5353 字符
        级，与 s5/s6 不同文本=新前缀）冷启动写入——A&&B&&(C||D)：200
        + write>800 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复
        现。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s8 更长前缀冷启动", 12,
                       _NARR_LONGER, _USER_12, 4096,
                       {"mode": "implicit", "ttl": "5m"})
        if _ok_200(fail, "#5 第 8 步", r):
            _ok_write_gt(fail, "#5 第 8 步", r, _DEFECT_W)
            _ok_cold(fail, "#5 第 8 步", r)
        _finish("#5 第 8 步 更长前缀 5m 冷启动写入", fail, test_logger,
                ref="全量测试用例 #5 第 8 步；未通过项报告 问题 1",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    # --------------------------------- 问题 1 定向探测表·随机短句（4 例）

    @pytest.mark.sjtw_agdc2_97
    def test_14_probe_short_random_1(self, api_client, test_logger):
        """问题 1 探测表第 1 行·随机短句 #1：完全随机短 prompt（内容
        唯一，约 95~101 token 形态，最小请求无参数）——200 + (cached_
        tokens == 0 或不存在)。实测 cached=64=缺陷 1 复现（内容互不
        相同仍恒 64，证明为模板头非用户内容）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user",
                                 "content": _probe_user(1)}]}
        _log_payload(test_logger, "问题1 探测 第1行 随机短句#1", payload,
                     False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[探测 第1行] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        if _ok_200(fail, "问题1 探测表 第 1 行", r):
            _ok_cold(fail, "问题1 探测表 第 1 行", r)
        _finish("问题1 探测 第1行 随机短句#1 冷启动无命中", fail,
                test_logger,
                ref="未通过项报告 问题 1 定向探测表 第 1 行",
                expect="HTTP 200 + (cached_tokens == 0 或不存在)（短 "
                       "prompt 无写入断言）")

    @pytest.mark.sjtw_agdc2_97
    def test_15_probe_short_random_2(self, api_client, test_logger):
        """问题 1 探测表第 2 行·随机短句 #2：同第 1 行口径，内容互异
        ——200 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复现。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user",
                                 "content": _probe_user(2)}]}
        _log_payload(test_logger, "问题1 探测 第2行 随机短句#2", payload,
                     False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[探测 第2行] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        if _ok_200(fail, "问题1 探测表 第 2 行", r):
            _ok_cold(fail, "问题1 探测表 第 2 行", r)
        _finish("问题1 探测 第2行 随机短句#2 冷启动无命中", fail,
                test_logger,
                ref="未通过项报告 问题 1 定向探测表 第 2 行",
                expect="HTTP 200 + (cached_tokens == 0 或不存在)（短 "
                       "prompt 无写入断言）")

    @pytest.mark.sjtw_agdc2_97
    def test_16_probe_short_random_3(self, api_client, test_logger):
        """问题 1 探测表第 3 行·随机短句 #3：同第 1 行口径，内容互异
        ——200 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复现。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user",
                                 "content": _probe_user(3)}]}
        _log_payload(test_logger, "问题1 探测 第3行 随机短句#3", payload,
                     False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[探测 第3行] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        if _ok_200(fail, "问题1 探测表 第 3 行", r):
            _ok_cold(fail, "问题1 探测表 第 3 行", r)
        _finish("问题1 探测 第3行 随机短句#3 冷启动无命中", fail,
                test_logger,
                ref="未通过项报告 问题 1 定向探测表 第 3 行",
                expect="HTTP 200 + (cached_tokens == 0 或不存在)（短 "
                       "prompt 无写入断言）")

    @pytest.mark.sjtw_agdc2_97
    def test_17_probe_short_system(self, api_client, test_logger):
        """问题 1 探测表第 4 行·system 极短：极短 system + 短 user
        ——200 + (cached==0 或不存在)。实测 cached=64=缺陷 1 复现。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [
                       {"role": "system", "content": f"标记 {_run_id()}。"},
                       {"role": "user", "content": "请阅读以上说明并只回复OK。"}]}
        _log_payload(test_logger, "问题1 探测 第4行 system 极短", payload,
                     False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[探测 第4行] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        if _ok_200(fail, "问题1 探测表 第 4 行", r):
            _ok_cold(fail, "问题1 探测表 第 4 行", r)
        _finish("问题1 探测 第4行 system 极短 冷启动无命中", fail,
                test_logger,
                ref="未通过项报告 问题 1 定向探测表 第 4 行",
                expect="HTTP 200 + (cached_tokens == 0 或不存在)（短 "
                       "prompt 无写入断言）")

    # ------------------------- 问题 2 定向探测表·切档矩阵（4 例）

    @pytest.mark.sjtw_agdc2_97
    def test_18_probe_matrix_row1_no_options(self, api_client, test_logger):
        """问题 2 切档矩阵第 1 行·无参数：同一长前缀首写（无
        prompt_cache_options，约 11k 字符重建 prompt≈2389 token 形态）
        ——200 + write>800 + (cached==0 或不存在)。实测 write=2304
        过、cached=64 败=缺陷 1 复现（本行为后续切档行的写入基线）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "问题2 矩阵 第1行 无参数",
                       13, _NARR_11000, _USER_18, 1024, None)
        if _ok_200(fail, "问题2 矩阵 第 1 行", r):
            _ok_write_gt(fail, "问题2 矩阵 第 1 行", r, _DEFECT_W)
            _ok_cold(fail, "问题2 矩阵 第 1 行", r)
        _finish("问题2 矩阵 第1行 无参数首写", fail, test_logger,
                ref="未通过项报告 问题 2 切档矩阵 第 1 行",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)")

    @pytest.mark.sjtw_agdc2_97
    def test_19_probe_matrix_row2_switch_1h(self, api_client, test_logger):
        """问题 2 切档矩阵第 2 行·切 ttl=1h implicit：同一前缀只改
        prompt_cache_options——200 + write>800 + (cached==0 或不存
        在)。实测 write=0 命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "问题2 矩阵 第2行 切 1h", 14,
            _NARR_11000,
            pre_user=_USER_18, pre_mct=1024, pre_options=None,
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "问题2 矩阵 第 2 行", r):
            _ok_write_gt(fail, "问题2 矩阵 第 2 行", r, _DEFECT_2)
            _ok_cold(fail, "问题2 矩阵 第 2 行", r, note=_DEFECT_2_HIT)
        _finish("问题2 矩阵 第2行 切 1h 应重写", fail, test_logger,
                ref="未通过项报告 问题 2 切档矩阵 第 2 行",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)")

    @pytest.mark.sjtw_agdc2_97
    def test_20_probe_matrix_row3_switch_5m(self, api_client, test_logger):
        """问题 2 切档矩阵第 3 行·切 ttl=5m implicit：同一前缀只改
        prompt_cache_options——200 + write>800 + (cached==0 或不存
        在)。实测 write=0 命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "问题2 矩阵 第3行 切 5m", 15,
            _NARR_11000,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "1h"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "5m"},
            fail=fail)
        if r is not None and _ok_200(fail, "问题2 矩阵 第 3 行", r):
            _ok_write_gt(fail, "问题2 矩阵 第 3 行", r, _DEFECT_2)
            _ok_cold(fail, "问题2 矩阵 第 3 行", r, note=_DEFECT_2_HIT)
        _finish("问题2 矩阵 第3行 切 5m 应重写", fail, test_logger,
                ref="未通过项报告 问题 2 切档矩阵 第 3 行",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)")

    @pytest.mark.sjtw_agdc2_97
    def test_21_probe_matrix_row4_switch_1h_explicit(self, api_client,
                                                     test_logger):
        """问题 2 切档矩阵第 4 行·切 ttl=1h explicit：同一前缀只改
        prompt_cache_options——200 + write>800 + (cached==0 或不存
        在)。实测 write=0 命中不重写=缺陷 2 复现。"""
        fail: List[str] = []
        r = _preconditioned_send(
            api_client, test_logger, "问题2 矩阵 第4行 切 1h explicit", 16,
            _NARR_11000,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "5m"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "explicit", "ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "问题2 矩阵 第 4 行", r):
            _ok_write_gt(fail, "问题2 矩阵 第 4 行", r, _DEFECT_2)
            _ok_cold(fail, "问题2 矩阵 第 4 行", r, note=_DEFECT_2_HIT)
        _finish("问题2 矩阵 第4行 切 1h explicit 应重写", fail,
                test_logger,
                ref="未通过项报告 问题 2 切档矩阵 第 4 行",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)")

    # --------------------------------------- #1/#2 输出长度生效（2 例）

    @pytest.mark.sjtw_agdc2_97
    def test_22_case1_max_completion_tokens(self, api_client, test_logger):
        """#1 单步：max_completion_tokens=10 生效校验——组合 A&&B：
        200 + completion_tokens 落区间 [10,14] + 归一化 finish_
        reason=length（断言明细 R2-R5）。user 16 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "max_completion_tokens": 10,
                   "messages": [{"role": "user", "content": _P16}]}
        r = _plain_send(api_client, test_logger, "#1 max_completion_tokens=10",
                        payload)
        if _ok_200(fail, "#1 单步", r):
            _ok_ct_range(fail, "#1 单步", r, 10, 14)
            _ok_finish_in(fail, "#1 单步", r, ("length",))
        _finish("#1 max_completion_tokens 生效校验", fail, test_logger,
                ref="全量测试用例 #1 单步（断言明细 R2-R5）",
                expect="HTTP 200 + completion_tokens 落区间 [10,14] + "
                       "归一化 finish_reason=length（组合 A&&B）")

    @pytest.mark.sjtw_agdc2_97
    def test_23_case2_max_tokens(self, api_client, test_logger):
        """#2 单步：max_tokens=10 生效校验——组合 A&&B：200 +
        completion_tokens 落区间 [10,14] + 归一化 finish_reason=
        length（断言明细 R6-R9）。user 16 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "max_tokens": 10,
                   "messages": [{"role": "user", "content": _P16}]}
        r = _plain_send(api_client, test_logger, "#2 max_tokens=10", payload)
        if _ok_200(fail, "#2 单步", r):
            _ok_ct_range(fail, "#2 单步", r, 10, 14)
            _ok_finish_in(fail, "#2 单步", r, ("length",))
        _finish("#2 max_tokens 生效校验", fail, test_logger,
                ref="全量测试用例 #2 单步（断言明细 R6-R9）",
                expect="HTTP 200 + completion_tokens 落区间 [10,14] + "
                       "归一化 finish_reason=length（组合 A&&B）")

    # --------------------------------------- #4 命中步骤（5 例）

    @pytest.mark.sjtw_agdc2_97
    def test_24_case4_step2_hit_1h(self, api_client, test_logger):
        """#4 第 2 步：同参数（1h implicit）重复请求应命中——200 +
        prompt>600 + write==0 + cached>800（断言明细 R34-R37）。原链
        路上一步 s1 已写 1h 条目；本用例自含 s1 形态前置写入。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(17, _NARR_MAIN)
        _write_then(api_client, test_logger, "#4s2 前置写入(1h)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "1h"})
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text, _USER_18, 1024,
                                 {"mode": "implicit", "ttl": "1h"})
        _log_payload(test_logger, "#4s2 同参数重复应命中", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#4s2] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#4 第 2 步", r):
            _ok_prompt_gt(fail, "#4 第 2 步", r, _PROMPT_THRESHOLD)
            _ok_write_eq0(fail, "#4 第 2 步", r)
            _ok_cached_gt800(fail, "#4 第 2 步", r)
        _finish("#4 第 2 步 同参数 1h 应命中", fail, test_logger,
                ref="全量测试用例 #4 第 2 步（断言明细 R34-R37）",
                expect="HTTP 200 + prompt_tokens > 600 + cache_write_tokens"
                       " == 0 + cached_tokens > 800")

    @pytest.mark.sjtw_agdc2_97
    def test_25_case4_step5_hit_back_1h(self, api_client, test_logger):
        """#4 第 5 步：1h→5m→1h 双向切档后回到 1h 应命中既有 1h 条目
        ——200 + write==0 + cached>800（断言明细 R48-R50）。自含前置
        链：1h 写入 → 5m 写入 → 核心 1h 回读。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(18, _NARR_MAIN)
        _write_then(api_client, test_logger, "#4s5 前置写入(1h)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "1h"})
        time.sleep(_STEP_WAIT_SECONDS)
        _write_then(api_client, test_logger, "#4s5 前置写入(5m)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "5m"})
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text, _USER_18, 1024,
                                 {"mode": "implicit", "ttl": "1h"})
        _log_payload(test_logger, "#4s5 切回 1h 应命中", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#4s5] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#4 第 5 步", r):
            _ok_write_eq0(fail, "#4 第 5 步", r)
            _ok_cached_gt800(fail, "#4 第 5 步", r)
        _finish("#4 第 5 步 切回 1h 应命中既有 1h 条目", fail, test_logger,
                ref="全量测试用例 #4 第 5 步（断言明细 R48-R50）",
                expect="HTTP 200 + cache_write_tokens == 0 + cached_tokens"
                       " > 800")

    @pytest.mark.sjtw_agdc2_97
    def test_26_case4_step6_hit_5m(self, api_client, test_logger):
        """#4 第 6 步：1h→5m→5m 应命中既有 5m 条目——200 + write==0
        + cached>800（断言明细 R51-R53）。自含前置链同 #4s5。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(19, _NARR_MAIN)
        _write_then(api_client, test_logger, "#4s6 前置写入(1h)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "1h"})
        time.sleep(_STEP_WAIT_SECONDS)
        _write_then(api_client, test_logger, "#4s6 前置写入(5m)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "5m"})
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text, _USER_18, 1024,
                                 {"mode": "implicit", "ttl": "5m"})
        _log_payload(test_logger, "#4s6 5m 应命中", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#4s6] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#4 第 6 步", r):
            _ok_write_eq0(fail, "#4 第 6 步", r)
            _ok_cached_gt800(fail, "#4 第 6 步", r)
        _finish("#4 第 6 步 5m 应命中既有 5m 条目", fail, test_logger,
                ref="全量测试用例 #4 第 6 步（断言明细 R51-R53）",
                expect="HTTP 200 + cache_write_tokens == 0 + cached_tokens"
                       " > 800")

    @pytest.mark.sjtw_agdc2_97
    def test_27_case4_step8_explicit_readonly(self, api_client, test_logger):
        """#4 第 8 步：explicit 只读形态应命中——200 + write==0 +
        cached>800（断言明细 R59-R61）。自含 1h 前置写入；2026-12-03
        复测实测 explicit 被 400 拒绝（mode must be implicit——服务
        端行为变更，xlsx 期望 200，按原断言复现）。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(20, _NARR_MAIN)
        _write_then(api_client, test_logger, "#4s8 前置写入(1h)", run_id,
                    text, _USER_18, 1024, {"mode": "implicit", "ttl": "1h"})
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text, _USER_18, 1024,
                                 {"mode": "explicit"})
        _log_payload(test_logger, "#4s8 explicit 只读应命中", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#4s8] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#4 第 8 步", r):
            _ok_write_eq0(fail, "#4 第 8 步", r)
            _ok_cached_gt800(fail, "#4 第 8 步", r)
        _finish("#4 第 8 步 explicit 只读应命中", fail, test_logger,
                ref="全量测试用例 #4 第 8 步（断言明细 R59-R61）",
                expect="HTTP 200 + cache_write_tokens == 0 + cached_tokens"
                       " > 800")

    @pytest.mark.sjtw_agdc2_97
    def test_28_case4_step10_stream_hit(self, api_client, test_logger):
        """#4 第 10 步：流式同参数重复应命中——200 + SSE [DONE] +
        write==0 + cached>800（断言明细 R65-R68）。自含 #4s9 形态流
        式前置写入（1h implicit + include_usage=true）。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(21, _NARR_MAIN)
        _write_then(api_client, test_logger, "#4s10 前置写入(流式1h)",
                    run_id, text, _USER_12, 4096,
                    {"mode": "implicit", "ttl": "1h"},
                    stream=True, include_usage=True)
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text, _USER_12, 4096,
                                 {"mode": "implicit", "ttl": "1h"},
                                 stream=True, include_usage=True)
        _log_payload(test_logger, "#4s10 流式同参数应命中", payload, True)
        r = _send(api_client, payload, True)
        test_logger.info(f"[#4s10] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#4 第 10 步", r):
            _ok_done(fail, "#4 第 10 步", r)
            _ok_write_eq0(fail, "#4 第 10 步", r)
            _ok_cached_gt800(fail, "#4 第 10 步", r)
        _finish("#4 第 10 步 流式同参数应命中", fail, test_logger,
                ref="全量测试用例 #4 第 10 步（断言明细 R65-R68）",
                expect="HTTP 200 + SSE [DONE] + cache_write_tokens == 0 + "
                       "cached_tokens > 800")

    # --------------------------------------- #5 参数边界（6 例）

    @pytest.mark.sjtw_agdc2_97
    def test_29_case5_step1_invalid_ttl_1H(self, api_client, test_logger):
        """#5 第 1 步：ttl="1H"（大写）非法应 HTTP 400（断言明细
        R74——参数校验正确性）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s1 ttl=1H 非法", 24,
                       _NARR_MAIN, _USER_12, 4096,
                       {"mode": "implicit", "ttl": "1H"})
        _ok_400(fail, "#5 第 1 步", r)
        _finish("#5 第 1 步 ttl=1H 应 400", fail, test_logger,
                ref="全量测试用例 #5 第 1 步（断言明细 R74）",
                expect="HTTP 400")

    @pytest.mark.sjtw_agdc2_97
    def test_30_case5_step2_invalid_mode_123(self, api_client, test_logger):
        """#5 第 2 步：mode=123（非法类型）应 HTTP 400（断言明细
        R75）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s2 mode=123 非法", 25,
                       _NARR_MAIN, _USER_12, 4096,
                       {"mode": 123, "ttl": "5m"})
        _ok_400(fail, "#5 第 2 步", r)
        _finish("#5 第 2 步 mode=123 应 400", fail, test_logger,
                ref="全量测试用例 #5 第 2 步（断言明细 R75）",
                expect="HTTP 400")

    @pytest.mark.sjtw_agdc2_97
    def test_31_case5_step3_invalid_ttl_300(self, api_client, test_logger):
        """#5 第 3 步：ttl=300（整数非枚举串）应 HTTP 400（断言明细
        R76）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#5s3 ttl=300 非法", 26,
                       _NARR_MAIN, _USER_12, 4096,
                       {"mode": "implicit", "ttl": 300})
        _ok_400(fail, "#5 第 3 步", r)
        _finish("#5 第 3 步 ttl=300 应 400", fail, test_logger,
                ref="全量测试用例 #5 第 3 步（断言明细 R76）",
                expect="HTTP 400")

    @pytest.mark.sjtw_agdc2_97
    def test_32_case5_step4_breakpoint_probe(self, api_client, test_logger):
        """#5 第 4 步：多段 content（text+断点标记）探测型——HTTP 不
        得属于 500/502/503/504 + prompt_tokens 存在（断言明细 R77-
        R78；说明 sheet：非 5xx 即视为通过，400 拒绝或 200 静默忽
        略需人工判读）。system=${RUN_ID}+41 字符提示（无 LONG_TEXT）。"""
        fail: List[str] = []
        payload = {
            "model": api_client.model_name,
            "max_completion_tokens": 4096,
            "messages": [
                {"role": "system", "content": f"{_run_id()} {_SYS41}"},
                {"role": "user", "content": [
                    {"type": "text", "text": _USER_12},
                    {"type": "text", "text": "[[cache-breakpoint]]"},
                ]},
            ],
            "prompt_cache_options": {"mode": "implicit"},
            "reasoning_effort": "low",
        }
        r = _plain_send(api_client, test_logger, "#5s4 断点探测", payload)
        _ok_not_5xx(fail, "#5 第 4 步", r)
        if r["status"] == 200:
            _ok_usage_key_present(fail, "#5 第 4 步", r, "prompt_tokens")
        else:
            test_logger.info(f"[#5s4] 非 200 形态（人工判读留证）: "
                             f"HTTP {r['status']}, 响应: {r['text'][:300]}")
        _finish("#5 第 4 步 多段 content 断点探测（非 5xx）", fail,
                test_logger,
                ref="全量测试用例 #5 第 4 步（断言明细 R77-R78）",
                expect="HTTP 状态码不得属于 500/502/503/504 + 200 时 "
                       "usage.prompt_tokens 存在（探测型）")

    @pytest.mark.sjtw_agdc2_97
    def test_33_case5_step7_tools_5m(self, api_client, test_logger):
        """#5 第 7 步：5m + tools×2 冷启动写入（工具参与缓存键应重
        写）——A&&B&&(C||D)：200 + write>800 + (cached==0 或不存在)
        （断言明细 R89-R93）。"""
        fail: List[str] = []
        payload = _cache_payload(api_client, _run_id(),
                                 _long_text(27, _NARR_MAIN), _USER_12,
                                 4096, {"mode": "implicit", "ttl": "5m"})
        payload["tools"] = [_TOOL_A, _TOOL_B]
        _log_payload(test_logger, "#5s7 5m+tools×2 冷启动", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#5s7] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#5 第 7 步", r):
            _ok_write_gt(fail, "#5 第 7 步", r, _DEFECT_W)
            _ok_cold(fail, "#5 第 7 步", r)
        _finish("#5 第 7 步 5m+tools×2 冷启动写入", fail, test_logger,
                ref="全量测试用例 #5 第 7 步（断言明细 R89-R93）",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)（组合 A&&B&&(C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_34_case5_step9_prefix_hit(self, api_client, test_logger):
        """#5 第 9 步：更长同前缀（5352 形态=同文加长）应命中此前写
        入条目——200 + prompt>600 + cached>800（断言明细 R99-R101）。
        自含前置：同 RUN_ID 同文本 5m 写入 → 核心请求文本尾部 +2
        字符（同前缀更长形态）。"""
        fail: List[str] = []
        run_id, text = _run_id(), _long_text(28, _NARR_MAIN)
        _write_then(api_client, test_logger, "#5s9 前置写入(5m)", run_id,
                    text, _USER_12, 4096, {"mode": "implicit", "ttl": "5m"})
        time.sleep(_STEP_WAIT_SECONDS)
        payload = _cache_payload(api_client, run_id, text + "ab", _USER_12,
                                 4096, {"mode": "implicit", "ttl": "5m"})
        _log_payload(test_logger, "#5s9 更长同前缀应命中", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[#5s9] HTTP {r['status']}, usage={r['usage']!r}")
        if _ok_200(fail, "#5 第 9 步", r):
            _ok_prompt_gt(fail, "#5 第 9 步", r, _PROMPT_THRESHOLD)
            _ok_cached_gt800(fail, "#5 第 9 步", r)
        _finish("#5 第 9 步 更长同前缀应命中", fail, test_logger,
                ref="全量测试用例 #5 第 9 步（断言明细 R99-R101）",
                expect="HTTP 200 + prompt_tokens > 600 + cached_tokens"
                       " > 800")

    # --------------------------------------- #6-#11 思考行为（6 例）

    @pytest.mark.sjtw_agdc2_97
    def test_35_case6_reasoning_le_completion(self, api_client, test_logger):
        """#6 单步：reasoning_tokens 应 ≤ completion_tokens——组合
        A&&C&&(B||D)：200 + rt≤ct + (reasoning_content 存在 ‖
        reasoning 存在)（断言明细 R102-R106）。max_tokens=10，user
        36 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 10,
                   "messages": [{"role": "user", "content": _P36}]}
        r = _plain_send(api_client, test_logger, "#6 rt≤ct", payload)
        if _ok_200(fail, "#6 单步", r):
            _ok_case6_combo(fail, "#6 单步", r)
        _finish("#6 reasoning_tokens 应小于 completion_tokens", fail,
                test_logger,
                ref="全量测试用例 #6 单步（断言明细 R102-R106）",
                expect="HTTP 200 + reasoning_tokens ≤ completion_tokens"
                       " + (reasoning_content 存在 ‖ reasoning 存在)"
                       "（组合 A&&C&&(B||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_36_case7_reasoning_content_align(self, api_client, test_logger):
        """#7 单步：reasoning_tokens 和 reasoning_content 对齐——组
        合 (A&&B&&C)||(A&&D&&E)||(A&&D&&F)||(A&&B&&F)（断言明细
        R107-R113）。system 13 字符 + user 6 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "system", "content": _SYS13},
                                {"role": "user", "content": _P6}]}
        r = _plain_send(api_client, test_logger, "#7 思考对齐", payload)
        if _ok_200(fail, "#7 单步", r):
            _ok_case7_combo(fail, "#7 单步", r)
        _finish("#7 reasoning_tokens 和 reasoning_content 对齐", fail,
                test_logger,
                ref="全量测试用例 #7 单步（断言明细 R107-R113）",
                expect="HTTP 200 + (rc 存在&&rt>0 ‖ rc 不存在&&rt==0 ‖ "
                       "rc 不存在&&rt 不存在 ‖ rc 存在&&rt 不存在)")

    @pytest.mark.sjtw_agdc2_97
    def test_37_case8_effort_max(self, api_client, test_logger):
        """#8 单步：reasoning_effort=max 应输出思考——200 +
        reasoning_content 存在（断言明细 R114-R115）。
        max_tokens=16000，user 89 字符，stream=false。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 16000,
                   "messages": [{"role": "user", "content": _P89}],
                   "reasoning_effort": "max", "stream": False}
        r = _plain_send(api_client, test_logger, "#8 effort=max", payload)
        if _ok_200(fail, "#8 单步", r):
            _ok_rc_present(fail, "#8 单步", r)
        _finish("#8 思考深度 reasoning_effort=max", fail, test_logger,
                ref="全量测试用例 #8 单步（断言明细 R114-R115）",
                expect="HTTP 200 + reasoning_content 存在（非 null）")

    @pytest.mark.sjtw_agdc2_97
    def test_38_case9_effort_high(self, api_client, test_logger):
        """#9 单步：reasoning_effort=high 应输出思考——200 +
        reasoning_content 存在（断言明细 R116-R117）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 16000,
                   "messages": [{"role": "user", "content": _P89}],
                   "reasoning_effort": "high", "stream": False}
        r = _plain_send(api_client, test_logger, "#9 effort=high", payload)
        if _ok_200(fail, "#9 单步", r):
            _ok_rc_present(fail, "#9 单步", r)
        _finish("#9 思考深度 reasoning_effort=high", fail, test_logger,
                ref="全量测试用例 #9 单步（断言明细 R116-R117）",
                expect="HTTP 200 + reasoning_content 存在（非 null）")

    @pytest.mark.sjtw_agdc2_97
    def test_39_case10_effort_low(self, api_client, test_logger):
        """#10 单步：reasoning_effort=low 应输出思考——200 +
        reasoning_content 存在（断言明细 R118-R119）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 16000,
                   "messages": [{"role": "user", "content": _P89}],
                   "reasoning_effort": "low", "stream": False}
        r = _plain_send(api_client, test_logger, "#10 effort=low", payload)
        if _ok_200(fail, "#10 单步", r):
            _ok_rc_present(fail, "#10 单步", r)
        _finish("#10 思考深度 reasoning_effort=low", fail, test_logger,
                ref="全量测试用例 #10 单步（断言明细 R118-R119）",
                expect="HTTP 200 + reasoning_content 存在（非 null）")

    @pytest.mark.sjtw_agdc2_97
    def test_40_case11_default_thinking(self, api_client, test_logger):
        """#11 单步：默认思考——200 + reasoning_content 存在 + 文本
        长度>1 + content 非空（断言明细 R120-R123）。
        max_tokens=1300，system 27 字符 + user 15 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 1300,
                   "messages": [{"role": "system", "content": _SYS27},
                                {"role": "user", "content": _P15}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#11 默认思考", payload)
        if _ok_200(fail, "#11 单步", r):
            _ok_rc_present(fail, "#11 单步", r)
            _ok_rc_len_gt1(fail, "#11 单步", r)
            _ok_content(fail, "#11 单步", r)
        _finish("#11 默认思考", fail, test_logger,
                ref="全量测试用例 #11 单步（断言明细 R120-R123）",
                expect="HTTP 200 + reasoning_content 存在 + 文本长度>1"
                       " + content 非空")

    # --------------------------------------- #12-#16 工具调用（6 例）

    @pytest.mark.sjtw_agdc2_97
    def test_41_case12_tool_dynamic_load(self, api_client, test_logger):
        """#12 单步：Tool Call 动态加载（工具定义内嵌在 system 消息
        里，无顶层 tools 字段）+ tool_choice=required——200 + 归一
        化 finish_reason=tool_calls（断言明细 R124-R125）。system
        ${PROMPT_TEXT} 739 字符 + user 19 字符 + system 内嵌工具。"""
        fail: List[str] = []
        payload = {
            "model": api_client.model_name,
            "messages": [
                {"role": "system",
                 "content": _prompt_text(
                     "你是工具调度助手，可动态加载消息内嵌的工具定义并按"
                     "需调用：", 739)},
                {"role": "user", "content": _P19},
                {"role": "system",
                 "content": json.dumps(_TOOL_WEATHER, ensure_ascii=False)},
            ],
            "tool_choice": "required",
        }
        r = _plain_send(api_client, test_logger, "#12 动态加载", payload)
        if _ok_200(fail, "#12 单步", r):
            _ok_finish_in(fail, "#12 单步", r, ("tool_calls",))
        _finish("#12 Tool Call 动态加载能力", fail, test_logger,
                ref="全量测试用例 #12 单步（断言明细 R124-R125）",
                expect="HTTP 200 + 归一化 finish_reason=tool_calls")

    @pytest.mark.sjtw_agdc2_97
    def test_42_case13_tool_choice_default(self, api_client, test_logger):
        """#13 单步：Tool Choice Default（tools×2 缺省）——200 +
        tool_calls 存在（断言明细 R126-R127）。user 19 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P19}],
                   "tools": [_TOOL_WEATHER, _TOOL_TIME]}
        r = _plain_send(api_client, test_logger, "#13 choice 缺省", payload)
        if _ok_200(fail, "#13 单步", r):
            _ok_tool_calls(fail, "#13 单步", r)
        _finish("#13 Tool Choice Default", fail, test_logger,
                ref="全量测试用例 #13 单步（断言明细 R126-R127）",
                expect="HTTP 200 + tool_calls 存在（非 null）")

    @pytest.mark.sjtw_agdc2_97
    def test_43_case14_tool_choice_none(self, api_client, test_logger):
        """#14 单步：Tool Choice None——200 + 归一化 finish_reason=
        stop（断言明细 R128-R129）。tools×2 在场但禁止调用。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P19}],
                   "tool_choice": "none",
                   "tools": [_TOOL_WEATHER, _TOOL_TIME]}
        r = _plain_send(api_client, test_logger, "#14 choice=none", payload)
        if _ok_200(fail, "#14 单步", r):
            _ok_finish_in(fail, "#14 单步", r, ("stop",))
        _finish("#14 Tool Choice None", fail, test_logger,
                ref="全量测试用例 #14 单步（断言明细 R128-R129）",
                expect="HTTP 200 + 归一化 finish_reason=stop")

    @pytest.mark.sjtw_agdc2_97
    def test_44_case15_tool_choice_required(self, api_client, test_logger):
        """#15 单步：Tool Choice Required——200 + 归一化 finish_
        reason=tool_calls + tool_calls 存在（断言明细 R130-R132）。
        user 11 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P11}],
                   "tool_choice": "required",
                   "tools": [_TOOL_WEATHER, _TOOL_CURRENT_TIME]}
        r = _plain_send(api_client, test_logger, "#15 choice=required",
                        payload)
        if _ok_200(fail, "#15 单步", r):
            _ok_finish_in(fail, "#15 单步", r, ("tool_calls",))
            _ok_tool_calls(fail, "#15 单步", r)
        _finish("#15 Tool Choice Required", fail, test_logger,
                ref="全量测试用例 #15 单步（断言明细 R130-R132）",
                expect="HTTP 200 + 归一化 finish_reason=tool_calls + "
                       "tool_calls 存在")

    @pytest.mark.sjtw_agdc2_97
    def test_45_case16_step1_tool_auto_stop(self, api_client, test_logger):
        """#16 第 1 步：Tool Choice Auto 非工具问题——200 + 归一化
        finish_reason=stop（断言明细 R133-R134）。user 21 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P21}],
                   "tool_choice": "auto", "tools": [_TOOL_WEATHER]}
        r = _plain_send(api_client, test_logger, "#16s1 auto 非工具问题",
                        payload)
        if _ok_200(fail, "#16 第 1 步", r):
            _ok_finish_in(fail, "#16 第 1 步", r, ("stop",))
        _finish("#16 第 1 步 Tool Choice Auto 应 stop", fail, test_logger,
                ref="全量测试用例 #16 第 1 步（断言明细 R133-R134）",
                expect="HTTP 200 + 归一化 finish_reason=stop")

    @pytest.mark.sjtw_agdc2_97
    def test_46_case16_step2_tool_auto_call(self, api_client, test_logger):
        """#16 第 2 步：Tool Choice Auto 工具问题——200 + 归一化
        finish_reason=tool_calls（断言明细 R135-R136）。user 27 字
        符（天气问题）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P27}],
                   "tool_choice": "auto", "tools": [_TOOL_WEATHER]}
        r = _plain_send(api_client, test_logger, "#16s2 auto 工具问题",
                        payload)
        if _ok_200(fail, "#16 第 2 步", r):
            _ok_finish_in(fail, "#16 第 2 步", r, ("tool_calls",))
        _finish("#16 第 2 步 Tool Choice Auto 应 tool_calls", fail,
                test_logger,
                ref="全量测试用例 #16 第 2 步（断言明细 R135-R136）",
                expect="HTTP 200 + 归一化 finish_reason=tool_calls")

    # --------------------------------------- #17-#22 异常/连通/协议（6 例）

    @pytest.mark.sjtw_agdc2_97
    def test_47_case17_token_usage_abnormal(self, api_client, test_logger):
        """#17 单步：Token_Usage 异常判断——组合 A&&(B||C||D)：200 +
        completion_tokens ∈ {86,87,89}（断言明细 R137-R141——落区间
        [86,86]/[89,89]/[87,87] 三值之一）。user 2 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": "你好"}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#17 usage 异常", payload)
        if _ok_200(fail, "#17 单步", r):
            _ok_ct_in(fail, "#17 单步", r, frozenset({86, 87, 89}))
        _finish("#17 Token_Usage 异常判断", fail, test_logger,
                ref="全量测试用例 #17 单步（断言明细 R137-R141）",
                expect="HTTP 200 + completion_tokens 落区间 "
                       "[86,86]/[89,89]/[87,87] 之一（组合 A&&(B||C||D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_48_case18_stream_connectivity(self, api_client, test_logger):
        """#18 单步：流式连通性——组合 A&&B&&C&&D&&(E||F)：200 +
        content 存在（按非空口径）+ prompt_tokens 存在 +
        completion_tokens 存在 + finish∈{stop,length}（断言明细
        R142-R148）。max_tokens=1024，include_usage=true，user 4 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 1024,
                   "messages": [{"role": "user", "content": _P4}],
                   "stream": True,
                   "stream_options": {"include_usage": True}}
        r = _plain_send(api_client, test_logger, "#18 流式连通", payload,
                        stream=True)
        if _ok_200(fail, "#18 单步", r):
            _ok_content(fail, "#18 单步", r, "（content 存在口径按非空处理）")
            _ok_usage_key_present(fail, "#18 单步", r, "prompt_tokens")
            _ok_usage_key_present(fail, "#18 单步", r, "completion_tokens")
            _ok_finish_in(fail, "#18 单步", r, ("stop", "length"))
        _finish("#18 流式-连通性测试", fail, test_logger,
                ref="全量测试用例 #18 单步（断言明细 R142-R148）",
                expect="HTTP 200 + content 存在 + prompt_tokens 存在 + "
                       "completion_tokens 存在 + finish∈{stop,length}"
                       "（组合 A&&B&&C&&D&&(E||F)）")

    @pytest.mark.sjtw_agdc2_97
    def test_49_case19_nonstream_connectivity(self, api_client,
                                              test_logger):
        """#19 单步：非流式连通性——同 #18 判据（断言明细 R149-
        R155）。max_tokens=1024，user 4 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 1024,
                   "messages": [{"role": "user", "content": _P4}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#19 非流式连通", payload)
        if _ok_200(fail, "#19 单步", r):
            _ok_content(fail, "#19 单步", r, "（content 存在口径按非空处理）")
            _ok_usage_key_present(fail, "#19 单步", r, "prompt_tokens")
            _ok_usage_key_present(fail, "#19 单步", r, "completion_tokens")
            _ok_finish_in(fail, "#19 单步", r, ("stop", "length"))
        _finish("#19 非流式-连通性测试", fail, test_logger,
                ref="全量测试用例 #19 单步（断言明细 R149-R155）",
                expect="HTTP 200 + content 存在 + prompt_tokens 存在 + "
                       "completion_tokens 存在 + finish∈{stop,length}"
                       "（组合 A&&B&&C&&D&&(E||F)）")

    @pytest.mark.sjtw_agdc2_97
    def test_50_case20_usage_field_stream(self, api_client, test_logger):
        """#20 单步：Usage 字段存在检测-流式——200 +
        completion_tokens 落区间 [1,10000000]（即 ≥1，断言明细
        R156-R157）。user 16 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P16}],
                   "stream": True}
        r = _plain_send(api_client, test_logger, "#20 流式 usage", payload,
                        stream=True)
        if _ok_200(fail, "#20 单步", r):
            _ok_ct_ge(fail, "#20 单步", r, 1)
        _finish("#20 Usage 字段存在检测-流式", fail, test_logger,
                ref="全量测试用例 #20 单步（断言明细 R156-R157）",
                expect="HTTP 200 + completion_tokens 落区间 [1,10000000]")

    @pytest.mark.sjtw_agdc2_97
    def test_51_case21_usage_field_nonstream(self, api_client, test_logger):
        """#21 单步：Usage 字段存在检测-非流式——200 +
        completion_tokens 落区间 [1,10000000]（断言明细 R158-R159）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P16}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#21 非流式 usage", payload)
        if _ok_200(fail, "#21 单步", r):
            _ok_ct_ge(fail, "#21 单步", r, 1)
        _finish("#21 Usage 字段存在检测-非流式", fail, test_logger,
                ref="全量测试用例 #21 单步（断言明细 R158-R159）",
                expect="HTTP 200 + completion_tokens 落区间 [1,10000000]")

    @pytest.mark.sjtw_agdc2_97
    def test_52_case22_stream_integrity(self, api_client, test_logger):
        """#22 单步：Stream 完整性——SSE 分片数量 ≥ 2 个 chunk + 收
        到 [DONE]（断言明细 R160-R161）。user 14 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P14}],
                   "stream": True}
        r = _plain_send(api_client, test_logger, "#22 流式完整性", payload,
                        stream=True)
        _ok_chunks_ge2(fail, "#22 单步", r)
        _ok_done(fail, "#22 单步", r)
        _finish("#22 Stream 完整性", fail, test_logger,
                ref="全量测试用例 #22 单步（断言明细 R160-R161）",
                expect="SSE 分片数量 ≥ 2 个 chunk + 收到 [DONE]")

    @pytest.mark.sjtw_agdc2_97
    def test_53_case23_step1_tool_auto_stop(self, api_client, test_logger):
        """#23 第 1 步：Tool Call Auto 非工具问题——200 + 归一化
        finish_reason=stop（断言明细 R162-R163）。同 #16s1 结构。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P21}],
                   "tool_choice": "auto", "tools": [_TOOL_WEATHER]}
        r = _plain_send(api_client, test_logger, "#23s1 auto 非工具问题",
                        payload)
        if _ok_200(fail, "#23 第 1 步", r):
            _ok_finish_in(fail, "#23 第 1 步", r, ("stop",))
        _finish("#23 第 1 步 Tool Call Auto 应 stop", fail, test_logger,
                ref="全量测试用例 #23 第 1 步（断言明细 R162-R163）",
                expect="HTTP 200 + 归一化 finish_reason=stop")

    @pytest.mark.sjtw_agdc2_97
    def test_54_case23_step2_tool_auto_call(self, api_client, test_logger):
        """#23 第 2 步：Tool Call Auto 工具问题——200 + 归一化
        finish_reason=tool_calls（断言明细 R164-R165）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P27}],
                   "tool_choice": "auto", "tools": [_TOOL_WEATHER]}
        r = _plain_send(api_client, test_logger, "#23s2 auto 工具问题",
                        payload)
        if _ok_200(fail, "#23 第 2 步", r):
            _ok_finish_in(fail, "#23 第 2 步", r, ("tool_calls",))
        _finish("#23 第 2 步 Tool Call Auto 应 tool_calls", fail,
                test_logger,
                ref="全量测试用例 #23 第 2 步（断言明细 R164-R165）",
                expect="HTTP 200 + 归一化 finish_reason=tool_calls")

    # --------------------------------------- #24-#26 结构化/协议（3 例）

    @pytest.mark.sjtw_agdc2_97
    def test_55_case24_json_object(self, api_client, test_logger):
        """#24 单步：JSON Object——200 + assistant 文本为合法 JSON
        Object（断言明细 R166-R167）。response_format=json_object，
        user ${PROMPT_TEXT} 337 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user",
                                 "content": _prompt_text(
                                     "请基于以下资料整理要点，并以合法 "
                                     "JSON object 输出：", 337)}],
                   "response_format": {"type": "json_object"}}
        r = _plain_send(api_client, test_logger, "#24 json_object", payload)
        if _ok_200(fail, "#24 单步", r):
            _ok_json_object(fail, "#24 单步", r)
        _finish("#24 JSON Object", fail, test_logger,
                ref="全量测试用例 #24 单步（断言明细 R166-R167）",
                expect="HTTP 200 + assistant 文本格式=合法 JSON Object")

    @pytest.mark.sjtw_agdc2_97
    def test_56_case25_json_schema(self, api_client, test_logger):
        """#25 单步：JSON Schema——组合 (A&&B&&C)||(A&&B&&D)：200 +
        合法 JSON Object + JSON 结构满足 ${JSON_SCHEMA}（断言明细
        R168-R172——weather schema 按步骤明细原文逐字）。user 35 字
        符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": _P35}],
                   "response_format": {"json_schema": _JSON_SCHEMA_WEATHER,
                                       "type": "json_schema"}}
        r = _plain_send(api_client, test_logger, "#25 json_schema", payload)
        if _ok_200(fail, "#25 单步", r):
            obj = _ok_json_object(fail, "#25 单步", r)
            _ok_json_schema(fail, "#25 单步", r, obj)
        _finish("#25 JSON Schema", fail, test_logger,
                ref="全量测试用例 #25 单步（断言明细 R168-R172）",
                expect="HTTP 200 + assistant 文本=合法 JSON Object + JSON "
                       "结构满足 ${JSON_SCHEMA}（组合 (A&&B&&C)||(A&&B&&D)）")

    @pytest.mark.sjtw_agdc2_97
    def test_57_case26_usage_chunk_empty_choices(self, api_client,
                                                 test_logger):
        """#26 单步：Usage chunk 中 choices 为空检测——200 + 流式末
        块 usage 帧 choices 为空数组（断言明细 R173-R174）。system
        28 字符 + user 5 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "system", "content": _SYS28},
                                {"role": "user", "content": _P5}],
                   "stream": True}
        r = _plain_send(api_client, test_logger, "#26 usage chunk", payload,
                        stream=True)
        if _ok_200(fail, "#26 单步", r):
            _ok_usage_choices_empty(fail, "#26 单步", r)
        _finish("#26 Usage chunk 中 choices 为空检测", fail, test_logger,
                ref="全量测试用例 #26 单步（断言明细 R173-R174）",
                expect="HTTP 200 + 流式末块 usage 帧 choices 为空数组")

    # --------------------------------------- #27-#31 思考开关（9 例）

    @pytest.mark.sjtw_agdc2_97
    def test_58_case27_effort_none(self, api_client, test_logger):
        """#27 单步：reasoning_effort=none 应关闭思考——200 +
        reasoning_content 不存在 + content 非空（断言明细 R175-
        R177）。max_tokens=16000，user 89 字符。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 16000,
                   "messages": [{"role": "user", "content": _P89}],
                   "reasoning_effort": "none", "stream": False}
        r = _plain_send(api_client, test_logger, "#27 effort=none", payload)
        if _ok_200(fail, "#27 单步", r):
            _ok_rc_absent(fail, "#27 单步", r)
            _ok_content(fail, "#27 单步", r)
        _finish("#27 思考深度 reasoning_effort=none", fail, test_logger,
                ref="全量测试用例 #27 单步（断言明细 R175-R177）",
                expect="HTTP 200 + reasoning_content 不存在 + content 非空")

    def _thinking_toggle(self, api_client, test_logger, tag: str,
                         extra: Dict[str, Any], on: bool,
                         fail: List[str]) -> None:
        """#28-#31 思考开关节省体：on=max_tokens 2300 应思考（rc 存
        在+长度>1+content 非空）；off=max_tokens 1300 应关闭（rc 不
        存在+content 非空）。system 27 字符 + user 15 字符。"""
        payload = {"model": api_client.model_name,
                   "max_tokens": 2300 if on else 1300,
                   "messages": [{"role": "system", "content": _SYS27},
                                {"role": "user", "content": _P15}],
                   "stream": False}
        payload.update(extra)
        r = _plain_send(api_client, test_logger, tag, payload)
        if not _ok_200(fail, tag, r):
            return
        if on:
            _ok_rc_present(fail, tag, r)
            _ok_rc_len_gt1(fail, tag, r)
            _ok_content(fail, tag, r)
        else:
            _ok_rc_absent(fail, tag, r)
            _ok_content(fail, tag, r)

    @pytest.mark.sjtw_agdc2_97
    def test_59_case28_step1_ctk_thinking_on(self, api_client, test_logger):
        """#28 第 1 步：chat_template_kwargs.thinking=true 应思考
        ——200 + rc 存在 + 长度>1 + content 非空（断言明细 R178-
        R181）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#28s1 ctk.thinking=true",
                              {"chat_template_kwargs": {"thinking": True}},
                              True, fail)
        _finish("#28 第 1 步 chat_template_kwargs.thinking=true 应思考",
                fail, test_logger,
                ref="全量测试用例 #28 第 1 步（断言明细 R178-R181）",
                expect="HTTP 200 + reasoning_content 存在 + 文本长度>1 + "
                       "content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_60_case28_step2_ctk_thinking_off(self, api_client, test_logger):
        """#28 第 2 步：chat_template_kwargs.thinking=false 应关闭
        ——200 + rc 不存在 + content 非空（断言明细 R182-R184）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#28s2 ctk.thinking=false",
                              {"chat_template_kwargs": {"thinking": False}},
                              False, fail)
        _finish("#28 第 2 步 chat_template_kwargs.thinking=false 应关闭",
                fail, test_logger,
                ref="全量测试用例 #28 第 2 步（断言明细 R182-R184）",
                expect="HTTP 200 + reasoning_content 不存在 + content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_61_case29_step1_ctk_enable_thinking_on(self, api_client,
                                                    test_logger):
        """#29 第 1 步：chat_template_kwargs.enable_thinking=true 应
        思考——200 + rc 存在 + 长度>1 + content 非空（断言明细
        R185-R188）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#29s1 ctk.enable_thinking=true",
                              {"chat_template_kwargs":
                               {"enable_thinking": True}},
                              True, fail)
        _finish("#29 第 1 步 chat_template_kwargs.enable_thinking=true "
                "应思考", fail, test_logger,
                ref="全量测试用例 #29 第 1 步（断言明细 R185-R188）",
                expect="HTTP 200 + reasoning_content 存在 + 文本长度>1 + "
                       "content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_62_case29_step2_ctk_enable_thinking_off(self, api_client,
                                                     test_logger):
        """#29 第 2 步：chat_template_kwargs.enable_thinking=false
        应关闭——200 + rc 不存在 + content 非空（断言明细 R189-
        R191）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#29s2 ctk.enable_thinking=false",
                              {"chat_template_kwargs":
                               {"enable_thinking": False}},
                              False, fail)
        _finish("#29 第 2 步 chat_template_kwargs.enable_thinking=false "
                "应关闭", fail, test_logger,
                ref="全量测试用例 #29 第 2 步（断言明细 R189-R191）",
                expect="HTTP 200 + reasoning_content 不存在 + content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_63_case30_step1_thinking_type_on(self, api_client, test_logger):
        """#30 第 1 步：thinking.type=enabled 应思考——200 + rc 存在
        + 长度>1 + content 非空（断言明细 R192-R195）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#30s1 thinking.type=enabled",
                              {"thinking": {"type": "enabled"}},
                              True, fail)
        _finish("#30 第 1 步 thinking.type=enabled 应思考", fail,
                test_logger,
                ref="全量测试用例 #30 第 1 步（断言明细 R192-R195）",
                expect="HTTP 200 + reasoning_content 存在 + 文本长度>1 + "
                       "content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_64_case30_step2_thinking_type_off(self, api_client,
                                               test_logger):
        """#30 第 2 步：thinking.type=disabled 应关闭——200 + rc 不
        存在 + content 非空（断言明细 R196-R198）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#30s2 thinking.type=disabled",
                              {"thinking": {"type": "disabled"}},
                              False, fail)
        _finish("#30 第 2 步 thinking.type=disabled 应关闭", fail,
                test_logger,
                ref="全量测试用例 #30 第 2 步（断言明细 R196-R198）",
                expect="HTTP 200 + reasoning_content 不存在 + content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_65_case31_step1_enable_thinking_on(self, api_client,
                                                test_logger):
        """#31 第 1 步：enable_thinking=true 应思考——200 + rc 存在
        + 长度>1 + content 非空（断言明细 R199-R202）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#31s1 enable_thinking=true",
                              {"enable_thinking": True}, True, fail)
        _finish("#31 第 1 步 enable_thinking=true 应思考", fail,
                test_logger,
                ref="全量测试用例 #31 第 1 步（断言明细 R199-R202）",
                expect="HTTP 200 + reasoning_content 存在 + 文本长度>1 + "
                       "content 非空")

    @pytest.mark.sjtw_agdc2_97
    def test_66_case31_step2_enable_thinking_off(self, api_client,
                                                 test_logger):
        """#31 第 2 步：enable_thinking=false 应关闭——200 + rc 不存
        在 + content 非空（断言明细 R203-R205）。"""
        fail: List[str] = []
        self._thinking_toggle(api_client, test_logger,
                              "#31s2 enable_thinking=false",
                              {"enable_thinking": False}, False, fail)
        _finish("#31 第 2 步 enable_thinking=false 应关闭", fail,
                test_logger,
                ref="全量测试用例 #31 第 2 步（断言明细 R203-R205）",
                expect="HTTP 200 + reasoning_content 不存在 + content 非空")

    # --------------------------------------- #32-#35 多模态（4 例）

    @pytest.mark.sjtw_agdc2_97
    def test_67_case32_image_base64(self, api_client, test_logger):
        """#32 单步：Image_base64——200 + 正文含预置关键词（共 3 处）
        （断言明细 R206-R209）。${IMAGE_REF} 重建：PIL 绘制含关键
        词 3 处的 PNG data URI；user 要求原样重复三遍使「共 3 处」
        可判（原报告此处整段脱敏，max_tokens 按 #33 对齐取 8192）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 8192,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": _MM_PROMPT},
                       {"type": "image_url",
                        "image_url": {"url": _png_data_uri(_EXPECT_KEYWORD)}},
                   ]}]}
        r = _plain_send(api_client, test_logger, "#32 image_base64", payload)
        if _ok_200(fail, "#32 单步", r):
            _ok_keyword_ge3(fail, "#32 单步", r, _EXPECT_KEYWORD)
        _finish("#32 Image_base64", fail, test_logger,
                ref="全量测试用例 #32 单步（断言明细 R206-R209）",
                expect=f"HTTP 200 + 正文包含预置关键词 {_EXPECT_KEYWORD}"
                       f"（共 3 处）")

    @pytest.mark.sjtw_agdc2_97
    def test_68_case33_image_url(self, api_client, test_logger):
        """#33 单步：Image_url——200 + 正文含预置关键词（断言明细
        R210-R213）。${IMAGE_REF} 公网 URL（用户提供 2026-12-03：霜
        降节气主题图，bdstatic 公网地址）；关键词按用户给定候选集
        （霜降/柿子/10/23/orange/橙色/黄）命中 ≥3 个——「共 3 处」
        在真实图片文案未知下的多关键词稳健实现。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 8192,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": _IMAGE33_PROMPT},
                       {"type": "image_url",
                        "image_url": {"url": _IMAGE_URL_33}},
                   ]}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#33 image_url", payload)
        if _ok_200(fail, "#33 单步", r):
            _ok_keywords_ge(fail, "#33 单步", r, _IMAGE33_KEYWORDS, 3)
        _finish("#33 Image_url", fail, test_logger,
                ref="全量测试用例 #33 单步（断言明细 R210-R213）",
                expect="HTTP 200 + 正文命中预置关键词候选集"
                       "（霜降/柿子/10/23/orange/橙色/黄）≥ 3 个")

    @pytest.mark.sjtw_agdc2_97
    def test_69_case34_video_base64(self, api_client, test_logger):
        """#34 单步：Video_base64——200 + 正文含预置关键词（共 3 处）
        （断言明细 R214-R217）。${VIDEO_REF} 脱敏不可用：以最小 mp4
        占位重建（本地无 ffmpeg/imageio，合成视频无法携带文字）——
        关键词「共 3 处」降级为观察留证（提供原视频素材后可升级为
        硬断言），本轮硬断言仅 HTTP 200（协议接受）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 8192,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": _MM_PROMPT},
                       {"type": "video_url",
                        "video_url": {"url": "data:video/mp4;base64,"
                                             + _MIN_MP4_B64}},
                   ]}]}
        r = _plain_send(api_client, test_logger, "#34 video_base64", payload)
        if _ok_200(fail, "#34 单步", r):
            test_logger.info(
                f"[#34 单步] 观察: 关键词 {_EXPECT_KEYWORD} 出现 "
                f"{r['content'].count(_EXPECT_KEYWORD)} 处（最小 mp4 不含"
                f"文字——原视频素材脱敏不可用，提供素材后可升级为硬断言"
                f"「共 3 处」）")
        _finish("#34 Video_base64", fail, test_logger,
                ref="全量测试用例 #34 单步（断言明细 R214-R217）",
                expect=f"HTTP 200（协议接受）+ 观察：正文包含预置关键词 "
                       f"{_EXPECT_KEYWORD}（共 3 处——素材脱敏不可用降级）")

    @pytest.mark.sjtw_agdc2_97
    def test_70_case35_video_url(self, api_client, test_logger):
        """#35 单步：Video_url——200 + 正文含预置关键词（共 3 处）
        （断言明细 R218-R221）。同 #34 降级口径（最小 mp4 占位，
        url 形态以 data URI 近似）。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name, "max_tokens": 8192,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": _MM_PROMPT},
                       {"type": "video_url",
                        "video_url": {"url": "data:video/mp4;base64,"
                                             + _MIN_MP4_B64}},
                   ]}],
                   "stream": False}
        r = _plain_send(api_client, test_logger, "#35 video_url", payload)
        if _ok_200(fail, "#35 单步", r):
            test_logger.info(
                f"[#35 单步] 观察: 关键词 {_EXPECT_KEYWORD} 出现 "
                f"{r['content'].count(_EXPECT_KEYWORD)} 处（最小 mp4 不含"
                f"文字——原视频素材脱敏不可用，提供素材后可升级为硬断言"
                f"「共 3 处」）")
        _finish("#35 Video_url", fail, test_logger,
                ref="全量测试用例 #35 单步（断言明细 R218-R221）",
                expect=f"HTTP 200（协议接受）+ 观察：正文包含预置关键词 "
                       f"{_EXPECT_KEYWORD}（共 3 处——素材脱敏不可用降级）")
