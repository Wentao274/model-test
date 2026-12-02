"""世捷通网络工单 AGDC2-97 kimi-k3.1-pro 缓存未通过项回放套件（21 用例）。

来源（ones工单/世捷通网络/AGDC2-97，2026-11-26）：
- kimi-k3.1-pro全量测试用例.xlsx（脱敏交付版，4 sheet：说明/用例总
  览/步骤明细/断言明细；35 用例/62 请求步骤/220 断言）
- kimi-k3.1-pro-缓存用例未通过项-20261126.md（验证对象 kimi-k3.1-pro
  @ /v1/chat/completions；#3/#4/#5 三用例 24 步，13 步失败，3 项问题）

用例范围（用户确认 2026-12-02，**表格每一行一个用例**）：13 个失败步
骤行（xlsx 步骤明细）+ 未通过项报告 2 张定向探测表 8 行（随机短句 4
行 + 切档矩阵 4 行）= 21 用例。三项缺陷（断言口径=全量测试用例期望值
的正向断言——修复后应 PASS，当前实现预期 FAIL=缺陷复现）：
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
用）；${LONG_TEXT}=程序化连续英文叙事文本（#3/#4 各步与 #5s5/s6 为
5351 字符级、#5s8 为 5353 字符级——正文取 5342/5344 加标记位恰合；
切档矩阵行按 md 实测 prompt≈2389 token 形态以约 11k 字符近似重建；
各用例段落轮转起点互异）；${USER_PROMPT}=「请回复：本次缓存链路验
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
# 叙事文本长度（正文长度，加 ${RUN_ID} 标记位 9 字符后 system 内容
# 总长恰为 xlsx 步骤明细标注值 5351/5353；切档矩阵行约 11k=md 实测
# prompt≈2389 token 形态近似重建）
_NARR_5351 = 5342
_NARR_5353 = 5344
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
            out["finish"] = choices[0].get("finish_reason")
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
        if frame.get("usage"):
            out["usage"].update(frame["usage"])
        choices = frame.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        out["content"] += str(delta.get("content") or "")
        out["reasoning"] += str(delta.get("reasoning_content") or "")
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


def _ok_cold(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """断言 C||D 宽容组合：$.usage.prompt_tokens_details.cached_tokens
    == 0 或不存在/为 null（xlsx 组合断言列口径）。"""
    v = _ptd_int(r["usage"], "cached_tokens")
    if v is None or v == 0:
        return
    fail.append(
        f"[{tag}] 冷启动 cached_tokens 应为 0 或不存在（实测 {v!r}——"
        f"缺陷 1 复现：固定 64 token 模板头恒计入 cached_tokens）")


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
    （流式 include_usage=false 末块 usage——md 问题 3）。"""
    v = _ptd_int(r["usage"], "cache_write_tokens")
    if not (isinstance(v, int) and v >= _WRITE_THRESHOLD):
        fail.append(
            f"[{tag}] usage.prompt_tokens_details.cache_write_tokens 应"
            f" >= {_WRITE_THRESHOLD}（实测 {v!r}——缺陷 3 复现：流式 "
            f"include_usage=false 末块 usage 缺失，计量只能从响应头取）")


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
_DEFECT_2 = ("缺陷 2 复现：prompt_cache_options 不参与缓存键，切档命"
             "中旧条目不重写")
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


# ---------------------------------------------------------------- 套件类

class TestSjtwAGDC2_97:
    """世捷通网络 AGDC2-97 kimi-k3.1-pro 缓存未通过项回放（21 用例
    ——13 失败步骤行 + 2 张定向探测表 8 行，每行一个用例，全轮次录
    制）。"""

    # -------------------------------------------------- #3 主干链路（4 例）

    @pytest.mark.sjtw_agdc2_97
    def test_01_case3_step1_cold_default(self, api_client, test_logger):
        """#3 第 1 步：默认档（无 prompt_cache_options）冷启动写入
        ——A&&B&&(C||D)：200 + write>800 + (cached==0 或不存在)。实
        测 cached=64=缺陷 1 复现（写入量 1088 正常，仅模板头计入命
        中）。"""
        fail: List[str] = []
        r = _cold_send(api_client, test_logger, "#3s1 默认档冷启动", 0,
                       _NARR_5351, _USER_18, 1024, None)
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
            api_client, test_logger, "#3s2 切 5m", 1, _NARR_5351,
            pre_user=_USER_18, pre_mct=1024, pre_options=None,
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "5m"},
            fail=fail)
        if r is not None and _ok_200(fail, "#3 第 2 步", r):
            _ok_prompt_gt(fail, "#3 第 2 步", r, _PROMPT_THRESHOLD)
            _ok_write_gt(fail, "#3 第 2 步", r, _DEFECT_2)
            _ok_cold(fail, "#3 第 2 步", r)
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
            api_client, test_logger, "#3s3 切空 ttl", 2, _NARR_5351,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "5m"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": ""},
            fail=fail)
        if r is not None and _ok_200(fail, "#3 第 3 步", r):
            _ok_write_gt(fail, "#3 第 3 步", r, _DEFECT_2)
            _ok_cold(fail, "#3 第 3 步", r)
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
            api_client, test_logger, "#3s4 切 30m", 3, _NARR_5351,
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
                       _NARR_5351, _USER_18, 1024,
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
            _NARR_5351,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "1h"},
            core_user=_USER_18, core_mct=1024,
            core_options={"ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 3 步", r):
            _ok_write_gt(fail, "#4 第 3 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 3 步", r)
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
            api_client, test_logger, "#4s4 切 5m", 6, _NARR_5351,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"ttl": "1h"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "5m"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 4 步", r):
            _ok_write_gt(fail, "#4 第 4 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 4 步", r)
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
            api_client, test_logger, "#4s7 切回 1h", 7, _NARR_5351,
            pre_user=_USER_18, pre_mct=1024,
            pre_options={"mode": "implicit", "ttl": "5m"},
            core_user=_USER_18, core_mct=1024,
            core_options={"mode": "implicit", "ttl": "1h"},
            fail=fail)
        if r is not None and _ok_200(fail, "#4 第 7 步", r):
            _ok_write_gt(fail, "#4 第 7 步", r, _DEFECT_2)
            _ok_cold(fail, "#4 第 7 步", r)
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
            api_client, test_logger, "#4s9 流式 1h", 8, _NARR_5351,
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
                       _NARR_5351, _USER_12, 4096,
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
                       _NARR_5351, _USER_12, 4096,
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
                       11, _NARR_5351, _USER_12, 4096,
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
                       _NARR_5353, _USER_12, 4096,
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
            _ok_cold(fail, "问题2 矩阵 第 2 行", r)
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
            _ok_cold(fail, "问题2 矩阵 第 3 行", r)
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
            _ok_cold(fail, "问题2 矩阵 第 4 行", r)
        _finish("问题2 矩阵 第4行 切 1h explicit 应重写", fail,
                test_logger,
                ref="未通过项报告 问题 2 切档矩阵 第 4 行",
                expect="HTTP 200 + cache_write_tokens > 800 + "
                       "(cached_tokens == 0 或不存在)")
