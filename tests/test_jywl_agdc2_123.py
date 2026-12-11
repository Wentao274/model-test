"""界云网络工单 AGDC2-123 kimi-k3.1-pro 未通过节点回放套件（36 用例）。

来源：ones工单/界云网络/AGDC2-123/kimi-k3.1-jz_20261202-1004_未通过
节点.md（kimi-k3.1-pro @ realmdrama.com，通过 165/已运行 190；A 必
改 8 项、B 对齐官号 10 项、C 建议 7 项）。覆盖 P25/P31/P33/P35/P38
五节全部子用例（P09 思考参数 3 项已由 KT 套件（AGDC2-114）闭环，
不重复覆盖——用户指定 2026-12-03）：

- P25 §11 错误语义（4 例，chat，A 必改，判据来源=手册）：缺
  messages、max_tokens=-5、max_tokens="lots"、tools 为字符串——
  均期望 HTTP 400（文档实际 500=请求体格式错误被当成服务端错误）
- P25 max_token（单数弃用字段）兼容规则（用户补充 2026-12-03；非法
  类型按图片口径调整 2026-12-08，9 例）：①数值→200；②null→200；
  ③object→200、array→200（字段无效并忽略，正常生成）；④true→
  200、false→200（字段忽略，正常生成）；⑤max_token+max_tokens
  并存以 max_tokens 为主（200 且输出不受 max_token 上限约束）；
  ⑥max_token+max_completion_tokens 并存以 max_completion_tokens
  为主（同⑤口径）；⑦奇数 7→200 且输出不按 7 截断（字段忽略——
  图片口径 2026-12-08，用户指定新增）
- P31 缓存写法矩阵（8 例，B 对齐官号）：prompt_cache_breakpoint
  （responses 非流式/流式、chat 流式/非流式）期望 HTTP 400（官方
  暂不支持显式缓存断点，文档实际 200=资源方放行）；messages 块内
  cache_control（system 非流式/流式、user 非流式/流式）期望写入
  5m 桶（官方规定消息体内 cache_control 被忽略写入默认 5m，文档
  实际写入 1h 桶）
- P33 Messages 流式 message_start 与最终 usage 一致（4 例，C 建
  议）：TTL 5m/1h × 写入/回读——message_start 用量须与最终一
  致或不给（全 0），不得给出与最终不符的非零值（文档实际
  message_start=(6824,0,0) 与最终 (107,4096,0)/(107,0,4096) 不
  符）；请求为套件编造（文档无请求记录——用户指定 2026-12-03，
  形态按 P31 同组 cache_control 请求复用：长前缀 + cache_control
  指定档 + stream=true，回读=同请求间隔 5 秒再发一次）
- P35 尾部变化矩阵（5 例，A–F × 2K/58K 前缀）：2K·B 只换 user
  问题（≥0.80）、2K·F system 末尾与 user 同时变（≥0.80）、58K·F
  （≥0.85）、2K·D system 末尾改一句（≥0.80）、58K·D（≥0.85）
  ——整体覆盖率=探测请求 cached_tokens/写入请求 cache_write_
  tokens（文档实际 0.1199/0.0/0.7997/0.0/0.7996；单探针复现口径
  ——原报告 8 探针合计同形态）
- P38 响应参数回显（1 例，C 建议）：max_output_tokens=777 应在响
  应顶层回显 777（文档实际 None）
- P25 补充 max_tokens=0（2 例，客户补充 2026-12-04）：chat 应
  HTTP 400 且错误信息含 "max_tokens must be at least 1"、messages
  应 HTTP 400 且错误信息含 max_tokens 字段名——**本例响应信息需
  校验**（用户指定，后续用例是否校验文案由用户逐例判定；实测返
   回 200=缺陷复现）。max_tokens 协议支持：chat 兼容（官方弃用仍
   接受）、messages 为必填字段、responses 不支持该字段（用
   max_output_tokens——不在本场景参数面）
- 客户补充 2026-12-07（3 例，客户追加工单口径；用例名不带 pXX
  ——用户指定）：① n=0 拒绝（chat）——n 为 Chat Completions 协
  议参数（Anthropic messages 与 Responses 均无 n 字段，不支持不
  覆盖——用户指定），实测 200=缺陷复现，应 HTTP 400；② input_
  file PDF 附件拒绝（responses）——请求携带 PDF 附件（input_file
  part，file_data base64 内存构造无临时文件；客户原文 input_file
  (PDE) 为 PDF 笔误——用户指定），实测 200 且附件被静默丢弃、
  input_tokens 仅含提示词部分，应 HTTP 400 明确拒绝；③ 输入 Token
  官基比对（chat）——每条请求固定多算 3 token（客户口径：从空字
  符串到 475 token 长文与官号基准差值恒 +3、与输入长度无关；机房
  说明「保证 prompt tokens 大于 cache tokens 的设计」），客户准
  入要求 ±1%、短请求必然超差：5 条官基样本（"Hi"=86 出自官号报
  告 response_consistency ×100 全 86；生僻字=180/会议安排=127/
  对话标点=134/繁体中文=170 出自官号报告短请求逐条对比节——北京
  九章 kimi-k3.1-pro 2026-11-25）硬断言 ±1%；空字符串与约 475
  token 长文两条留证不判（官号无基准——方案 A，用户确认 2026-12-
  07：空串零断言纯留证、475 长文正整数断言，官基到位后升级硬断
  言）

重建约定（脱敏与编造）：缓存类文本=「虚构城市「澄海」基建描述」
重复段（文档原文句式，前缀带 10 位大写随机 tag——doc 同形态）；
2K 前缀≈90 段（约 2000 token，与文档 write=1792 同量级）；58K 前
缀≈2600 段（约 5.8 万 token）；写入与探测间隔 5 秒（缓存默认 5m
过期内）；model 环境注入；错误文案仅留证不判（不同供应商文案可
能有别——仅断状态码/用量/回显）；覆盖率为比率口径自归一。

录制与报告（同 cyts/sjtw 口径）：全轮次录制——_send 每调用追加
一轮至 _PENDING_ROUNDS，_finish 随记录收口；conftest 会话末导出
jywl_records.json（alluredir 同级）并由 base/jywl_agdc2_123_
html_report.py 生成 HTML+MD 至 --summary-report-dir。

Jenkins：仅 marker 执行（jywl_agdc2_123，不进 SPECIFIC_TEST——用
户指定；conftest 默认收集排除，仅显式点名时执行）。
"""

import base64
import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

# 全量用例录制（报告数据源）：每用例一条（含全轮次 rounds），内存态；
# conftest 在会话末导出 JSON 并生成 HTML/MD 报告
# （base/jywl_agdc2_123_html_report.py）。
_JYWL_RECORDER: List[Dict[str, Any]] = []
# 当前用例的轮次暂存（_send 每调用追加一轮；_record 随记录收口清空）
_PENDING_ROUNDS: List[Dict[str, Any]] = []
# 当前轮次场景标签（_log_payload 每次调用更新）
_CURRENT_SCENE: str = ""
# 写入与探测/回读的步骤间隔（缓存默认 5m 过期内）
_STEP_WAIT_SECONDS = 5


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


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], stream: bool,
          timeout: Optional[int] = None) -> Dict[str, Any]:
    """发送单请求并聚合（chat/anthropic/responses × 非流式/流式；
    流式含 [DONE]/message_stop/response.completed 检测、usage 帧合
    并、响应头捕获、anthropic message_start 与最终 usage 捕获）。"""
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
        "finish": None, "done": False, "elapsed": elapsed, "json": None,
        "ms_usage": None, "final_usage": None,
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
        except ValueError:
            _append_round(endpoint, payload, out)
            return out
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        if endpoint == "responses":
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                if itype == "message":
                    for blk in item.get("content") or []:
                        if (isinstance(blk, dict)
                                and blk.get("type") == "output_text"):
                            out["content"] += str(blk.get("text") or "")
                elif itype == "reasoning":
                    for blk in item.get("summary") or []:
                        if isinstance(blk, dict):
                            out["reasoning"] += str(blk.get("text") or "")
            out["finish"] = data.get("status")
        elif endpoint == "anthropic":
            for b in data.get("content") or []:
                if isinstance(b, dict):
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
        _append_round(endpoint, payload, out)
        return out
    raw_lines = []
    for raw in resp.iter_lines():
        if raw:
            raw_lines.append(raw.decode("utf-8")
                             if isinstance(raw, bytes) else raw)
    out["text"] = "\n".join(raw_lines)
    cur_event = ""
    for line in raw_lines:
        if line.startswith("event:"):
            cur_event = line[6:].strip()
            continue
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
        ftype = frame.get("type") or cur_event
        if endpoint == "responses":
            if ftype == "response.completed":
                r = frame.get("response") or {}
                out["done"] = True
                out["finish"] = r.get("status")
                out["json"] = r
                ru = r.get("usage")
                if isinstance(ru, dict):
                    out["usage"].update(ru)
                for item in r.get("output") or []:
                    if not isinstance(item, dict):
                        continue
                    itype = item.get("type")
                    if itype == "message":
                        for blk in item.get("content") or []:
                            if (isinstance(blk, dict)
                                    and blk.get("type") == "output_text"):
                                out["content"] += str(blk.get("text") or "")
                    elif itype == "reasoning":
                        for blk in item.get("summary") or []:
                            if isinstance(blk, dict):
                                out["reasoning"] += str(blk.get("text") or "")
            elif ftype == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
            elif str(ftype).startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
            if isinstance(frame.get("usage"), dict):
                out["usage"].update(frame["usage"])
        elif endpoint == "anthropic":
            if ftype == "message_start":
                u = ((frame.get("message") or {}).get("usage")) or {}
                out["ms_usage"] = {
                    "input": u.get("input_tokens"),
                    "write": u.get("cache_creation_input_tokens"),
                    "read": u.get("cache_read_input_tokens"),
                }
                if isinstance(u, dict):
                    out["usage"].update(u)
            elif ftype == "content_block_delta":
                d = frame.get("delta") or {}
                dtype = d.get("type")
                if dtype == "text_delta":
                    out["content"] += str(d.get("text") or "")
                elif dtype == "thinking_delta":
                    out["reasoning"] += str(d.get("thinking") or "")
            elif ftype == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
                fu = frame.get("usage")
                if isinstance(fu, dict):
                    out["final_usage"] = fu
                    out["usage"].update(fu)
            elif ftype == "message_stop":
                out["done"] = True
        else:
            choices = frame.get("choices") or []
            if frame.get("usage"):
                out["usage"].update(frame["usage"])
            if choices:
                delta = choices[0].get("delta") or {}
                out["content"] += str(delta.get("content") or "")
                out["reasoning"] += str(delta.get("reasoning_content") or "")
                if choices[0].get("finish_reason"):
                    out["finish"] = choices[0]["finish_reason"]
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


def _ptd_int(usage: Dict[str, Any], key: str) -> Optional[int]:
    """usage.prompt_tokens_details.<key>：整数值返回、缺失或 null 返
    回 None。"""
    pd = usage.get("prompt_tokens_details")
    if isinstance(pd, dict):
        v = pd.get(key)
        if isinstance(v, int):
            return v
    return None


def _tag() -> str:
    """缓存前缀 tag：10 位大写随机字母（文档 [RRIVTFYSQL] 同形态）。"""
    return "".join(chr(65 + b % 26) for b in uuid.uuid4().bytes[:10])


# ---------------------------------------------------------------- 构造

_CITY_SENT = ("虚构城市「澄海」的地铁共有 9 条线路，日均客流 410 万"
              "人次；电网由 3 座变电站环网供电；供水来自两座水库，日"
              "供水能力 160 万吨；通信网络覆盖全部行政区。")


def _city_text(repeats: int) -> str:
    """缓存类长文：tag + 澄海句×repeats（90≈2K token 量级、2600≈
    58K token 量级——与文档 write=1792/58K 前缀同形态）。"""
    return _tag() + _CITY_SENT * repeats


def _build_minimal_pdf() -> bytes:
    """构造最小合法单页 PDF（input_file 附件 mock 用，内存态无临时
    文件与清理负担；客户原文 input_file(PDE) 为 PDF 笔误——用户指定
    2026-12-07）。"""
    stream = b"BT /F1 24 Tf 72 720 Td (AGDC2-123 test) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
         b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n"
            b"%%EOF\n" % (len(objects) + 1, xref_at))
    return bytes(out)


def _payload_chat(api_client: ModelAPIClient,
                  messages: List[Dict[str, Any]],
                  **extra: Any) -> Dict[str, Any]:
    p: Dict[str, Any] = {"model": api_client.model_name,
                         "messages": messages}
    p.update(extra)
    return p


def _payload_responses(api_client: ModelAPIClient,
                       input_value: Any, **extra: Any) -> Dict[str, Any]:
    p: Dict[str, Any] = {"model": api_client.model_name,
                         "input": input_value}
    p.update(extra)
    return p


def _payload_messages(api_client: ModelAPIClient,
                      messages: List[Dict[str, Any]],
                      system: Any = None, **extra: Any) -> Dict[str, Any]:
    p: Dict[str, Any] = {"model": api_client.model_name,
                         "messages": messages}
    if system is not None:
        p["system"] = system
    p.update(extra)
    return p


# ---------------------------------------------------------------- 断言

def _log_payload(test_logger, case_tag: str, payload: Dict[str, Any],
                 endpoint: str, stream: bool, extra: str = "") -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = case_tag + (f"（{extra}）" if extra else "")
    messages = payload.get("messages")
    if messages is None:
        inp = payload.get("input")
        if isinstance(inp, list):
            messages = inp
        elif inp is not None:
            messages = [{"role": "user", "content": inp}]
        else:
            messages = [payload]
    TestLogger.log_request(
        test_logger,
        messages,
        {"endpoint": endpoint, "stream": stream, "scene": _CURRENT_SCENE},
    )


def _ok_200(fail: List[str], tag: str, r: Dict[str, Any]) -> bool:
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200），"
                    f"响应: {r['text'][:300]}")
        return False
    return True


def _ok_400(fail: List[str], tag: str, r: Dict[str, Any],
            note: str = "") -> None:
    """期望 400（请求体格式错误/非法参数应被拒绝——错误文案仅留证
    不判，不同供应商文案可能有别）。"""
    if r["status"] != 400:
        fail.append(f"[{tag}] HTTP {r['status']}（应 400{note}），"
                    f"响应: {r['text'][:300]}")


def _ok_ct_gt(fail: List[str], tag: str, r: Dict[str, Any],
              floor: int, note: str) -> None:
    """completion_tokens > floor（并存字段优先规则：max_token 的上限
    不应生效，输出应超过其值）。"""
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(ct, int) and ct > floor):
        fail.append(f"[{tag}] completion_tokens={ct!r}（应 > {floor}"
                    f"——{note}）")


def _ok_ct_range(fail: List[str], tag: str, r: Dict[str, Any],
                 lo: int, hi: int, note: str) -> None:
    """completion_tokens ∈ (lo, hi]（并存字段优先规则的三态区分：
    max_token=lo 生效 → ct ≤ lo；以 max_tokens/max_completion_
    tokens=hi 为主 → lo < ct ≤ hi；两者皆忽略 → ct > hi）。"""
    ct = r["usage"].get("completion_tokens")
    if not (isinstance(ct, int) and lo < ct <= hi):
        fail.append(f"[{tag}] completion_tokens={ct!r}（应 ∈ "
                    f"({lo},{hi}]——{note}）")


def _ok_write_bucket_5m(fail: List[str], tag: str,
                        r: Dict[str, Any]) -> None:
    """P31 cache_control 期望写入 5m 桶：响应头 5m>0 且 1h==0/缺
    （官方规定消息体内 cache_control 被忽略写入默认 5m）。"""
    h5 = _header_int(r["headers"], "Msh-Usage-Cache-Write-Tokens-5m")
    h1 = _header_int(r["headers"], "Msh-Usage-Cache-Write-Tokens-1h")
    if not (isinstance(h5, int) and h5 > 0):
        fail.append(f"[{tag}] 期望写入 5m 桶：响应头 5m={h5!r}（应 "
                    f"> 0——缺陷复现：cache_control 未被忽略）")
    if isinstance(h1, int) and h1 > 0:
        fail.append(f"[{tag}] 期望 1h 桶无写入：响应头 1h={h1!r}（应 "
                    f"0——缺陷复现：cache_control 被当真写进 1h）")


def _ok_ms_consistency(fail: List[str], tag: str,
                       r: Dict[str, Any]) -> None:
    """P33：message_start 用量须与最终一致，或不给（全 0）；不得给
    出与最终不符的非零值。"""
    ms = r.get("ms_usage")
    if not ms:
        fail.append(f"[{tag}] 流式缺少 message_start 事件（无法核验"
                    f"一致性——按文档口径应存在）")
        return
    vals = [ms.get("input"), ms.get("write"), ms.get("read")]
    if all(v in (None, 0) for v in vals):
        return
    fu = r.get("final_usage")
    if not isinstance(fu, dict):
        fail.append(f"[{tag}] message_start 给出非零用量 {ms}，但最"
                    f"终帧未提供可核对 usage——不一致（缺陷复现：按 "
                    f"message_start 取输入量的客户端会拿到错误值）")
        return
    fin = {"input": fu.get("input_tokens"),
           "write": fu.get("cache_creation_input_tokens"),
           "read": fu.get("cache_read_input_tokens")}
    if (ms.get("input") == fin["input"] and ms.get("write") == fin["write"]
            and ms.get("read") == fin["read"]):
        return
    fail.append(f"[{tag}] message_start 用量 {ms} 与最终 {fin} 不符"
                f"（缺陷复现：按 message_start 取输入量的客户端会拿"
                f"到错误值）")


def _write_amt(r: Dict[str, Any]) -> Optional[int]:
    return _ptd_int(r["usage"], "cache_write_tokens")


def _cached_amt(r: Dict[str, Any]) -> int:
    v = _ptd_int(r["usage"], "cached_tokens")
    return v if isinstance(v, int) else 0


# ---------------------------------------------------------------- 用例基座

def _record(title: str, failures: List[str], ref: str = "",
            expect: str = "") -> None:
    """录制一条用例结果（含全轮次 rounds；内存态，会话末由 conftest
    导出）。"""
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _JYWL_RECORDER.append({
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


# ---------------------------------------------------------------- 套件类

class TestJywlAGDC2_123:
    """界云网络 AGDC2-123 未通过节点回放（36 用例——P25/P31/P33/
    P35/P38 五节全覆盖 + P25 补充 max_tokens=0 双协议 + 客户补充
    n=0 拒绝/input_file PDF 附件拒绝/输入 Token 官基比对/max_token
    奇数与非法类型忽略场景，P09 已由 KT 套件闭环不重复覆盖）。"""

    # ------------------------------------------- P25 错误语义（4 例）

    @pytest.mark.jywl_agdc2_123
    def test_01_p25_missing_messages(self, api_client, test_logger):
        """P25-1 [A 必改] 缺 messages：{"model","max_tokens":8} 应
        HTTP 400（文档实际 500——请求体格式错误被当成服务端错误）。"""
        fail: List[str] = []
        payload = _payload_chat(api_client, [], max_tokens=8)
        payload.pop("messages", None)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P25 缺 messages] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P25 缺 messages", r,
                "——文档实际 500，请求体格式错误应 400")
        _finish("P25 缺 messages 应 400", fail, test_logger,
                ref="AGDC2-123 P25 §11 错误语义（A 必改，判据=手册）",
                expect="HTTP 400（缺 messages 为请求体格式错误，不应 "
                       "记为服务端 500）")

    @pytest.mark.jywl_agdc2_123
    def test_02_p25_max_tokens_negative(self, api_client, test_logger):
        """P25-2 [A 必改] max_tokens=-5 应 HTTP 400（文档实际 500—
        —Go unmarshal uint 错被当成服务端错误）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens=-5)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P25 max_tokens=-5] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P25 max_tokens=-5", r,
                "——文档实际 500，负数应 400")
        _finish("P25 max_tokens=-5 应 400", fail, test_logger,
                ref="AGDC2-123 P25 §11 错误语义（A 必改，判据=手册）",
                expect="HTTP 400（max_tokens 负数为请求体格式错误）")

    @pytest.mark.jywl_agdc2_123
    def test_03_p25_max_tokens_string(self, api_client, test_logger):
        """P25-3 [A 必改] max_tokens="lots" 应 HTTP 400（文档实际
        500——字符串无法反序列化为数值被当成服务端错误）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens="lots")
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P25 max_tokens=lots] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P25 max_tokens=\"lots\"", r,
                "——文档实际 500，非数值应 400")
        _finish("P25 max_tokens=\"lots\" 应 400", fail, test_logger,
                ref="AGDC2-123 P25 §11 错误语义（A 必改，判据=手册）",
                expect="HTTP 400（max_tokens 非数值为请求体格式错误）")

    @pytest.mark.jywl_agdc2_123
    def test_04_p25_tools_string(self, api_client, test_logger):
        """P25-4 [A 必改] tools 为字符串应 HTTP 400（文档实际 500—
        —工具列表无法反序列化为数组被当成服务端错误）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            tools="get_weather", max_tokens=8)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P25 tools 为字符串] HTTP {r['status']}, "
                         f"响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P25 tools 为字符串", r,
                "——文档实际 500，tools 非数组应 400")
        _finish("P25 tools 为字符串应 400", fail, test_logger,
                ref="AGDC2-123 P25 §11 错误语义（A 必改，判据=手册）",
                expect="HTTP 400（tools 非数组为请求体格式错误）")

    # --------------------------- P25 max_token 兼容规则（9 例，用户补充）

    @pytest.mark.jywl_agdc2_123
    def test_05_p25_max_token_number(self, api_client, test_logger):
        """P25-5 规则①：max_token 为数值（已弃用单数字段，64）——
        官方兼容策略应 HTTP 200。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": 64})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=64] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        _ok_200(fail, "max_token 为数值", r)
        _finish("max_token 为数值应 200（规则①）", fail, test_logger,
                ref="P25 max_token 兼容规则（用户补充 2026-12-03）",
                expect="HTTP 200（已弃用单数字段数值形态兼容接受）")

    @pytest.mark.jywl_agdc2_123
    def test_06_p25_max_token_null(self, api_client, test_logger):
        """P25-6 规则②：max_token 为 null——应 HTTP 200 且正常生成
        （字段忽略）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": None})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=null] HTTP {r['status']}, "
                         f"usage={r['usage']!r}")
        if _ok_200(fail, "max_token 为 null", r):
            _ok_ct_gt(fail, "max_token 为 null", r, 0,
                      "null 字段被忽略，应正常生成")
        _finish("max_token 为 null 应 200（规则②）", fail, test_logger,
                ref="P25 max_token 兼容规则（用户补充 2026-12-03）",
                expect="HTTP 200 且 completion_tokens > 0（null 视为未提供并忽略，正常生成）")

    @pytest.mark.jywl_agdc2_123
    def test_07_p25_max_token_object(self, api_client, test_logger):
        """P25-7 规则③：max_token 为 object（如 {"n": 8}）——应
        HTTP 200，字段无效并忽略，正常生成（图片口径 2026-12-08）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": {"n": 8}})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=object] HTTP {r['status']}, "
                         f"ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token 为 object", r):
            _ok_ct_gt(fail, "max_token 为 object", r, 0,
                      "object 无效字段被忽略，应正常生成")
        _finish("max_token 为 object 应 200 且忽略（规则③）", fail,
                test_logger,
                ref="P25 max_token 兼容规则（图片口径 2026-12-08，用户指定）",
                expect="HTTP 200 且 completion_tokens > 0（object 字段无"
                       "效并忽略，正常生成；400 拒绝=与图片口径不符）")

    @pytest.mark.jywl_agdc2_123
    def test_08_p25_max_token_array(self, api_client, test_logger):
        """P25-8 规则③：max_token 为 array（如 [8]）——应 HTTP 200，
        字段忽略并正常生成（图片口径 2026-12-08）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": [8]})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=array] HTTP {r['status']}, "
                         f"ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token 为 array", r):
            _ok_ct_gt(fail, "max_token 为 array", r, 0,
                      "array 字段被忽略，应正常生成")
        _finish("max_token 为 array 应 200 且忽略（规则③）", fail,
                test_logger,
                ref="P25 max_token 兼容规则（图片口径 2026-12-08，用户指定）",
                expect="HTTP 200 且 completion_tokens > 0（array 字段忽"
                       "略，正常生成；400 拒绝=与图片口径不符）")

    @pytest.mark.jywl_agdc2_123
    def test_09_p25_max_token_true(self, api_client, test_logger):
        """P25-9 规则④：max_token 为 true——应 HTTP 200，字段忽略
        并正常生成（图片口径 2026-12-08）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": True})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=true] HTTP {r['status']}, "
                         f"ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token 为 true", r):
            _ok_ct_gt(fail, "max_token 为 true", r, 0,
                      "true 字段被忽略，应正常生成")
        _finish("max_token 为 true 应 200 且忽略（规则④）", fail,
                test_logger,
                ref="P25 max_token 兼容规则（图片口径 2026-12-08，用户指定）",
                expect="HTTP 200 且 completion_tokens > 0（true 字段忽"
                       "略，正常生成；400 拒绝=与图片口径不符）")

    @pytest.mark.jywl_agdc2_123
    def test_10_p25_max_token_false(self, api_client, test_logger):
        """P25-10 规则④：max_token 为 false——应 HTTP 200，字段忽略
        并正常生成（图片口径 2026-12-08）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "只回复OK。"}],
            **{"max_token": False})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=false] HTTP {r['status']}, "
                         f"ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token 为 false", r):
            _ok_ct_gt(fail, "max_token 为 false", r, 0,
                      "false 字段被忽略，应正常生成")
        _finish("max_token 为 false 应 200 且忽略（规则④）", fail,
                test_logger,
                ref="P25 max_token 兼容规则（图片口径 2026-12-08，用户指定）",
                expect="HTTP 200 且 completion_tokens > 0（false 字段忽"
                       "略，正常生成；400 拒绝=与图片口径不符）")

    @pytest.mark.jywl_agdc2_123
    def test_11_p25_max_token_with_max_tokens(self, api_client,
                                              test_logger):
        """P25-11 规则⑤：max_token 与 max_tokens 并存——以
        max_tokens 为主（三态可区分：max_token=8 生效 → ct ≤ 8；
        以 max_tokens=16 为主 → 8 < ct ≤ 16；两者皆忽略 → ct > 16；
        用户确认 2026-12-04 区间判定）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "请用两到三句话解释什么是质数，"
                                         "并各举一例。"}],
            **{"max_token": 8, "max_tokens": 16})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=8+max_tokens=16] HTTP {r['status']},"
                         f" ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token+max_tokens", r):
            _ok_ct_range(fail, "max_token+max_tokens", r, 8, 16,
                         "以 max_tokens=16 为主——max_token=8 上限不应"
                         "生效，输出应落在 (8,16]")
        _finish("max_token 与 max_tokens 并存以 max_tokens 为主（规则⑤）",
                fail, test_logger,
                ref="P25 max_token 兼容规则（用户补充 2026-12-03；"
                    "区间判定 2026-12-04）",
                expect="HTTP 200 且 8 < completion_tokens ≤ 16（max_token "
                       "上限被忽略，以 max_tokens=16 为主；ct ≤ 8 为 "
                       "max_token 生效、ct > 16 为两者皆忽略——均判失败）")

    @pytest.mark.jywl_agdc2_123
    def test_12_p25_max_token_with_max_completion_tokens(self, api_client,
                                                         test_logger):
        """P25-12 规则⑥：max_token 与 max_completion_tokens 并存——
        以 max_completion_tokens 为主（同规则⑤口径：8 < ct ≤ 16）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "请用两到三句话解释什么是质数，"
                                         "并各举一例。"}],
            **{"max_token": 8, "max_completion_tokens": 16})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=8+max_completion_tokens=16] HTTP "
                         f"{r['status']}, ct="
                         f"{r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token+max_completion_tokens", r):
            _ok_ct_range(fail, "max_token+max_completion_tokens", r, 8, 16,
                         "以 max_completion_tokens=16 为主——max_token=8 "
                         "上限不应生效，输出应落在 (8,16]")
        _finish("max_token 与 max_completion_tokens 并存以 "
                "max_completion_tokens 为主（规则⑥）", fail, test_logger,
                ref="P25 max_token 兼容规则（用户补充 2026-12-03；"
                    "区间判定 2026-12-04）",
                expect="HTTP 200 且 8 < completion_tokens ≤ 16（max_token "
                       "上限被忽略，以 max_completion_tokens=16 为主；"
                       "ct ≤ 8 为 max_token 生效、ct > 16 为两者皆忽略"
                       "——均判失败）")

    @pytest.mark.jywl_agdc2_123
    def test_36_p25_max_token_odd_number(self, api_client, test_logger):
        """P25-13 规则⑦：max_token 为奇数（7）——应 HTTP 200 且
        不按 7 截断（字段忽略；图片口径 2026-12-08，用户指定新增）。
        以 completion_tokens > 7 直接证明未按奇数上限截断。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "请用两到三句话解释什么是质数，"
                                         "并各举一例。"}],
            **{"max_token": 7})
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[max_token=7 奇数] HTTP {r['status']}, "
                         f"ct={r['usage'].get('completion_tokens')!r}, "
                         f"finish={r['finish']!r}")
        if _ok_200(fail, "max_token 为奇数", r):
            _ok_ct_gt(fail, "max_token 为奇数", r, 7,
                      "max_token=7 被忽略，不应按 7 截断")
        _finish("P25 max_token 奇数应 200 且不按 7 截断（规则⑦）", fail,
                test_logger,
                ref="P25 max_token 兼容规则（图片口径 2026-12-08，用户指定）",
                expect="HTTP 200 且 completion_tokens > 7（奇数上限被忽"
                       "略，不按 7 截断；ct ≤ 7 为 max_token 生效——判失败）")

    # --------------------- P25 补充：max_tokens=0（2 例，客户补充 2026-12-04）

    @pytest.mark.jywl_agdc2_123
    def test_31_p25_max_tokens_zero_chat(self, api_client, test_logger):
        """P25 补充 [A 必改族] max_tokens=0（chat）——应 HTTP 400 且
        错误信息含 "max_tokens must be at least 1"（客户补充 2026-
        12-04：实测返回 200=缺陷复现；**本例响应信息需校验**——用
        户指定，后续用例是否校验文案由用户逐例判定）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens=0)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P25 max_tokens=0 chat] HTTP {r['status']}, "
                         f"响应截300={r['text'][:300]!r}")
        _ok_400(fail, "P25 max_tokens=0 chat", r,
                "——实测 200=缺陷复现，0 越下界应 400")
        if r["status"] == 400:
            if "max_tokens must be at least 1" not in r["text"]:
                fail.append(
                    "[P25 max_tokens=0 chat] HTTP 400 但错误信息未含 "
                    "\"max_tokens must be at least 1\"（本例响应信息需"
                    "校验——用户指定 2026-12-04），响应: "
                    f"{r['text'][:300]}")
        _finish("P25 max_tokens=0（chat）应 400 且文案含 at least 1",
                fail, test_logger,
                ref="AGDC2-123 P25 补充（客户补充 2026-12-04）",
                expect="HTTP 400 且错误信息含 \"max_tokens must be at "
                       "least 1\"（本例校验响应信息——用户指定；实测 200"
                       "=缺陷复现）")

    @pytest.mark.jywl_agdc2_123
    def test_32_p25_max_tokens_zero_messages(self, api_client, test_logger):
        """P25 补充 [A 必改族] max_tokens=0（messages）——应 HTTP
        400 且错误信息含 max_tokens 字段名（Anthropic 协议 max_tokens
        为必填字段、下限 1；字段名级文案校验——具体措辞随协议/网关
        可能不同，仅字段名硬断言、全文留证）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens=0)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[P25 max_tokens=0 messages] HTTP {r['status']},"
                         f" 响应截300={r['text'][:300]!r}")
        _ok_400(fail, "P25 max_tokens=0 messages", r,
                "——必填字段 0 越下界应 400")
        if r["status"] == 400:
            if "max_tokens" not in r["text"]:
                fail.append(
                    "[P25 max_tokens=0 messages] HTTP 400 但错误信息未含 "
                    "max_tokens 字段名（字段名级文案校验——用户指定本例校"
                    "验），响应: "
                    f"{r['text'][:300]}")
        _finish("P25 max_tokens=0（messages）应 400 且文案含字段名",
                fail, test_logger,
                ref="AGDC2-123 P25 补充（客户补充 2026-12-04）",
                expect="HTTP 400 且错误信息含 max_tokens 字段名（Anthropic "
                       "必填字段 0 越下界；字段名级文案校验，全文留证）")

    # --------------------------------------- P31 缓存写法矩阵（8 例）

    @pytest.mark.jywl_agdc2_123
    def test_13_p31_responses_breakpoint_nonstream(self, api_client,
                                                   test_logger):
        """P31-1 [B] responses prompt_cache_breakpoint 非流式——期望
        HTTP 400（官方暂不支持显式缓存断点；文档实际 200=资源方放
        行）。"""
        fail: List[str] = []
        payload = _payload_responses(
            api_client,
            [{"role": "user", "content": [
                {"type": "input_text", "text": _city_text(90),
                 "prompt_cache_breakpoint": {"type": "ephemeral"}},
                {"type": "input_text", "text": "hi"}]}],
            max_output_tokens=1024, reasoning={"effort": "low"})
        _log_payload(test_logger, "P31 responses 断点 非流式", payload,
                     "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[P31 responses 断点 非流式] HTTP {r['status']},"
                         f" 响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P31 responses 断点 非流式", r,
                "——官方 400，文档实际 200（资源方放行）")
        _finish("P31 responses prompt_cache_breakpoint 非流式应 400", fail,
                test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="HTTP 400（官方暂不支持显式缓存断点）")

    @pytest.mark.jywl_agdc2_123
    def test_14_p31_responses_breakpoint_stream(self, api_client,
                                                test_logger):
        """P31-2 [B] responses prompt_cache_breakpoint 流式——期望
        HTTP 400（文档实际 200）。"""
        fail: List[str] = []
        payload = _payload_responses(
            api_client,
            [{"role": "user", "content": [
                {"type": "input_text", "text": _city_text(90),
                 "prompt_cache_breakpoint": {"type": "ephemeral"}},
                {"type": "input_text", "text": "hi"}]}],
            max_output_tokens=1024, reasoning={"effort": "low"},
            stream=True)
        _log_payload(test_logger, "P31 responses 断点 流式", payload,
                     "responses", True)
        r = _send(api_client, "responses", payload, True)
        test_logger.info(f"[P31 responses 断点 流式] HTTP {r['status']},"
                         f" 响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P31 responses 断点 流式", r,
                "——官方 400，文档实际 200（资源方放行）")
        _finish("P31 responses prompt_cache_breakpoint 流式应 400", fail,
                test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="HTTP 400（官方暂不支持显式缓存断点）")

    @pytest.mark.jywl_agdc2_123
    def test_15_p31_chat_breakpoint_stream(self, api_client, test_logger):
        """P31-3 [B] chat prompt_cache_breakpoint 流式——期望 HTTP
        400（文档实际 200）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "system", "content": [
                {"type": "text", "text": _city_text(90),
                 "prompt_cache_breakpoint": {"type": "ephemeral"}}]},
             {"role": "user", "content": "hi"}],
            max_tokens=64, stream=True,
            stream_options={"include_usage": True})
        _log_payload(test_logger, "P31 chat 断点 流式", payload, "chat",
                     True)
        r = _send(api_client, "chat", payload, True)
        test_logger.info(f"[P31 chat 断点 流式] HTTP {r['status']},"
                         f" 响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P31 chat 断点 流式", r,
                "——官方 400，文档实际 200（资源方放行）")
        _finish("P31 chat prompt_cache_breakpoint 流式应 400", fail,
                test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="HTTP 400（官方暂不支持显式缓存断点）")

    @pytest.mark.jywl_agdc2_123
    def test_16_p31_chat_breakpoint_nonstream(self, api_client, test_logger):
        """P31-4 [B] chat prompt_cache_breakpoint 非流式——期望 HTTP
        400（文档实际 200）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "system", "content": [
                {"type": "text", "text": _city_text(90),
                 "prompt_cache_breakpoint": {"type": "ephemeral"}}]},
             {"role": "user", "content": "hi"}],
            max_tokens=64)
        _log_payload(test_logger, "P31 chat 断点 非流式", payload, "chat",
                     False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[P31 chat 断点 非流式] HTTP {r['status']},"
                         f" 响应截200={r['text'][:200]!r}")
        _ok_400(fail, "P31 chat 断点 非流式", r,
                "——官方 400，文档实际 200（资源方放行）")
        _finish("P31 chat prompt_cache_breakpoint 非流式应 400", fail,
                test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="HTTP 400（官方暂不支持显式缓存断点）")

    @pytest.mark.jywl_agdc2_123
    def test_17_p31_messages_system_cc_nonstream(self, api_client,
                                                 test_logger):
        """P31-5 [B] messages system 块内 cache_control 非流式——期
        望写入 5m 桶（官方规定消息体内 cache_control 被忽略写入默
        认 5m；文档实际写入 1h 桶）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            max_tokens=64)
        _log_payload(test_logger, "P31 messages system cache_control 非流式",
                     payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[P31 system cc 非流式] HTTP {r['status']}, "
                         f"5m头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-5m')!r},"
                         f" 1h头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-1h')!r}")
        if _ok_200(fail, "P31 system cc 非流式", r):
            _ok_write_bucket_5m(fail, "P31 system cc 非流式", r)
        _finish("P31 messages system 块内 cache_control 非流式应写 5m 桶",
                fail, test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="写入 5m 桶（响应头 5m>0 且 1h==0——cache_control "
                       "被忽略写入默认 5m）")

    @pytest.mark.jywl_agdc2_123
    def test_18_p31_messages_user_cc_stream(self, api_client, test_logger):
        """P31-6 [B] messages user 块内 cache_control 流式——期望写
        入 5m 桶（文档实际 1h）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": [
                {"type": "text", "text": _city_text(90),
                 "cache_control": {"type": "ephemeral", "ttl": "1h"}},
                {"type": "text", "text": "hi"}]}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P31 messages user cache_control 流式",
                     payload, "anthropic", True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P31 user cc 流式] HTTP {r['status']}, "
                         f"5m头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-5m')!r},"
                         f" 1h头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-1h')!r}")
        if _ok_200(fail, "P31 user cc 流式", r):
            _ok_write_bucket_5m(fail, "P31 user cc 流式", r)
        _finish("P31 messages user 块内 cache_control 流式应写 5m 桶",
                fail, test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="写入 5m 桶（响应头 5m>0 且 1h==0）")

    @pytest.mark.jywl_agdc2_123
    def test_19_p31_messages_user_cc_nonstream(self, api_client,
                                               test_logger):
        """P31-7 [B] messages user 块内 cache_control 非流式——期望
        写入 5m 桶（文档实际 1h）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": [
                {"type": "text", "text": _city_text(90),
                 "cache_control": {"type": "ephemeral", "ttl": "1h"}},
                {"type": "text", "text": "hi"}]}],
            max_tokens=64)
        _log_payload(test_logger, "P31 messages user cache_control 非流式",
                     payload, "anthropic", False)
        r = _send(api_client, "anthropic", payload, False)
        test_logger.info(f"[P31 user cc 非流式] HTTP {r['status']}, "
                         f"5m头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-5m')!r},"
                         f" 1h头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-1h')!r}")
        if _ok_200(fail, "P31 user cc 非流式", r):
            _ok_write_bucket_5m(fail, "P31 user cc 非流式", r)
        _finish("P31 messages user 块内 cache_control 非流式应写 5m 桶",
                fail, test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="写入 5m 桶（响应头 5m>0 且 1h==0）")

    @pytest.mark.jywl_agdc2_123
    def test_20_p31_messages_system_cc_stream(self, api_client,
                                              test_logger):
        """P31-8 [B] messages system 块内 cache_control 流式——期望
        写入 5m 桶（文档实际 1h）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P31 messages system cache_control 流式",
                     payload, "anthropic", True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P31 system cc 流式] HTTP {r['status']}, "
                         f"5m头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-5m')!r},"
                         f" 1h头={_header_int(r['headers'], 'Msh-Usage-Cache-Write-Tokens-1h')!r}")
        if _ok_200(fail, "P31 system cc 流式", r):
            _ok_write_bucket_5m(fail, "P31 system cc 流式", r)
        _finish("P31 messages system 块内 cache_control 流式应写 5m 桶",
                fail, test_logger,
                ref="AGDC2-123 P31 缓存写法矩阵（B 对齐官号，判据=客户）",
                expect="写入 5m 桶（响应头 5m>0 且 1h==0）")

    # --------------------------------------- P33 message_start 一致（4 例）

    @pytest.mark.jywl_agdc2_123
    def test_21_p33_ttl5m_write_consistency(self, api_client, test_logger):
        """P33-1 [C] TTL 5m 写入：message_start 用量与最终一致或全
        0（编造请求——文档无记录：长前缀 cache_control 5m + 流式首
        发）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "5m"}}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P33 TTL 5m 写入", payload, "anthropic",
                     True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 5m 写入] HTTP {r['status']}, ms="
                         f"{r['ms_usage']!r}, final={r['final_usage']!r}")
        if _ok_200(fail, "P33 TTL 5m 写入", r):
            _ok_ms_consistency(fail, "P33 TTL 5m 写入", r)
        _finish("P33 TTL 5m 写入 message_start 一致性", fail, test_logger,
                ref="AGDC2-123 P33（C 建议，判据=拟定；请求套件编造）",
                expect="message_start 用量与最终一致或全 0，不得给出不"
                       "符的非零值")

    @pytest.mark.jywl_agdc2_123
    def test_22_p33_ttl5m_read_consistency(self, api_client, test_logger):
        """P33-2 [C] TTL 5m 回读：同前缀 5 秒后重发，回读请求的
        message_start 用量与最终一致或全 0。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "5m"}}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P33 TTL 5m 回读 前置写入", payload,
                     "anthropic", True)
        pre = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 5m 回读 前置] HTTP {pre['status']}")
        time.sleep(_STEP_WAIT_SECONDS)
        _log_payload(test_logger, "P33 TTL 5m 回读", payload, "anthropic",
                     True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 5m 回读] HTTP {r['status']}, ms="
                         f"{r['ms_usage']!r}, final={r['final_usage']!r}")
        if _ok_200(fail, "P33 TTL 5m 回读", r):
            _ok_ms_consistency(fail, "P33 TTL 5m 回读", r)
        _finish("P33 TTL 5m 回读 message_start 一致性", fail, test_logger,
                ref="AGDC2-123 P33（C 建议，判据=拟定；请求套件编造）",
                expect="message_start 用量与最终一致或全 0，不得给出不"
                       "符的非零值")

    @pytest.mark.jywl_agdc2_123
    def test_23_p33_ttl1h_write_consistency(self, api_client, test_logger):
        """P33-3 [C] TTL 1h 写入：message_start 用量与最终一致或全
        0（编造请求：长前缀 cache_control 1h + 流式首发）。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P33 TTL 1h 写入", payload, "anthropic",
                     True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 1h 写入] HTTP {r['status']}, ms="
                         f"{r['ms_usage']!r}, final={r['final_usage']!r}")
        if _ok_200(fail, "P33 TTL 1h 写入", r):
            _ok_ms_consistency(fail, "P33 TTL 1h 写入", r)
        _finish("P33 TTL 1h 写入 message_start 一致性", fail, test_logger,
                ref="AGDC2-123 P33（C 建议，判据=拟定；请求套件编造）",
                expect="message_start 用量与最终一致或全 0，不得给出不"
                       "符的非零值")

    @pytest.mark.jywl_agdc2_123
    def test_24_p33_ttl1h_read_consistency(self, api_client, test_logger):
        """P33-4 [C] TTL 1h 回读：同前缀 5 秒后重发，回读请求的
        message_start 用量与最终一致或全 0。"""
        fail: List[str] = []
        payload = _payload_messages(
            api_client,
            [{"role": "user", "content": "hi"}],
            system=[{"type": "text", "text": _city_text(90),
                     "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            max_tokens=64, stream=True)
        _log_payload(test_logger, "P33 TTL 1h 回读 前置写入", payload,
                     "anthropic", True)
        pre = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 1h 回读 前置] HTTP {pre['status']}")
        time.sleep(_STEP_WAIT_SECONDS)
        _log_payload(test_logger, "P33 TTL 1h 回读", payload, "anthropic",
                     True)
        r = _send(api_client, "anthropic", payload, True)
        test_logger.info(f"[P33 1h 回读] HTTP {r['status']}, ms="
                         f"{r['ms_usage']!r}, final={r['final_usage']!r}")
        if _ok_200(fail, "P33 TTL 1h 回读", r):
            _ok_ms_consistency(fail, "P33 TTL 1h 回读", r)
        _finish("P33 TTL 1h 回读 message_start 一致性", fail, test_logger,
                ref="AGDC2-123 P33（C 建议，判据=拟定；请求套件编造）",
                expect="message_start 用量与最终一致或全 0，不得给出不"
                       "符的非零值")

    # --------------------------------------- P35 尾部变化矩阵（5 例）

    _TAIL_A = "以上为背景资料。"
    _TAIL_B = "以上是补充说明。"
    _U1 = "澄海日均客流多少？"
    _U2 = "澄海日供水能力多少？"

    def _coverage_case(self, api_client, test_logger, case_tag: str,
                       repeats: int, tail_write: str, tail_probe: str,
                       user_write: str, user_probe: str, threshold: float,
                       fail: List[str]) -> None:
        """P35 单场景执行体：写入（长前缀+尾+user）→ 5 秒 → 探测
        （变体）→ 整体覆盖率=探测 cached_tokens/写入 cache_write_
        tokens 应 ≥ threshold（单探针复现口径——原报告 8 探针合计
        同形态）。"""
        prefix = _city_text(repeats)
        w_payload = _payload_chat(
            api_client,
            [{"role": "system", "content": prefix + tail_write},
             {"role": "user", "content": user_write}],
            max_tokens=64,
            prompt_cache_options={"mode": "implicit", "ttl": "5m"})
        _log_payload(test_logger, f"{case_tag} 写入", w_payload, "chat",
                     False)
        w = _send(api_client, "chat", w_payload, False)
        test_logger.info(f"[{case_tag} 写入] HTTP {w['status']}, "
                         f"usage={w['usage']!r}")
        if w["status"] != 200:
            fail.append(f"[{case_tag}] 写入 HTTP {w['status']}（应 200—"
                        f"—覆盖率前提不成立）")
            return
        w_amt = _write_amt(w)
        if not (isinstance(w_amt, int) and w_amt > 0):
            fail.append(f"[{case_tag}] 写入量={w_amt!r}（应 > 0——缓存"
                        f"未写入，覆盖率不可判）")
            return
        time.sleep(_STEP_WAIT_SECONDS)
        p_payload = _payload_chat(
            api_client,
            [{"role": "system", "content": prefix + tail_probe},
             {"role": "user", "content": user_probe}],
            max_tokens=64,
            prompt_cache_options={"mode": "implicit", "ttl": "5m"})
        _log_payload(test_logger, f"{case_tag} 探测", p_payload, "chat",
                     False)
        pr = _send(api_client, "chat", p_payload, False)
        test_logger.info(f"[{case_tag} 探测] HTTP {pr['status']}, "
                         f"usage={pr['usage']!r}")
        if pr["status"] != 200:
            fail.append(f"[{case_tag}] 探测 HTTP {pr['status']}（应 200）")
            return
        cached = _cached_amt(pr)
        cov = cached / w_amt if w_amt else 0.0
        test_logger.info(f"[{case_tag}] 覆盖率 {cov:.4f}（cached="
                         f"{cached}/write={w_amt}）")
        if cov < threshold:
            fail.append(f"[{case_tag}] 整体覆盖率 {cov:.4f} < "
                        f"{threshold}（cached={cached}/write={w_amt}——"
                        f"缺陷复现）")

    @pytest.mark.jywl_agdc2_123
    def test_25_p35_cov_2k_b_user_change(self, api_client, test_logger):
        """P35-1 [A 必改] 2K 前缀·B 只换 user 问题——整体覆盖率应
        ≥ 80%（文档实际 0.1199）。"""
        fail: List[str] = []
        self._coverage_case(api_client, test_logger, "P35 2K·B", 90,
                            self._TAIL_A, self._TAIL_A, self._U1,
                            self._U2, 0.80, fail)
        _finish("P35 2K 前缀·B 只换 user 问题 覆盖率≥80%", fail,
                test_logger,
                ref="AGDC2-123 P35 尾部变化矩阵（A 必改，判据=客户）",
                expect="整体覆盖率 ≥ 0.80（cached/write）")

    @pytest.mark.jywl_agdc2_123
    def test_26_p35_cov_2k_f_tail_and_user_change(self, api_client,
                                                  test_logger):
        """P35-2 [A 必改] 2K 前缀·F system 末尾与 user 同时变——整
        体覆盖率应 ≥ 80%（文档实际 0.0，只命中公共前缀约 64 token）。"""
        fail: List[str] = []
        self._coverage_case(api_client, test_logger, "P35 2K·F", 90,
                            self._TAIL_A, self._TAIL_B, self._U1,
                            self._U2, 0.80, fail)
        _finish("P35 2K 前缀·F 末尾与 user 同时变 覆盖率≥80%", fail,
                test_logger,
                ref="AGDC2-123 P35 尾部变化矩阵（A 必改，判据=客户）",
                expect="整体覆盖率 ≥ 0.80（cached/write）")

    @pytest.mark.jywl_agdc2_123
    def test_27_p35_cov_58k_f_tail_and_user_change(self, api_client,
                                                   test_logger):
        """P35-3 [A 必改] 58K 前缀·F system 末尾与 user 同时变——
        整体覆盖率应 ≥ 85%（文档实际 0.7997）。"""
        fail: List[str] = []
        self._coverage_case(api_client, test_logger, "P35 58K·F", 2600,
                            self._TAIL_A, self._TAIL_B, self._U1,
                            self._U2, 0.85, fail)
        _finish("P35 58K 前缀·F 末尾与 user 同时变 覆盖率≥85%", fail,
                test_logger,
                ref="AGDC2-123 P35 尾部变化矩阵（A 必改，判据=客户）",
                expect="整体覆盖率 ≥ 0.85（cached/write）")

    @pytest.mark.jywl_agdc2_123
    def test_28_p35_cov_2k_d_tail_change(self, api_client, test_logger):
        """P35-4 [C 建议] 2K 前缀·D system 末尾改一句——整体覆盖
        率应 ≥ 80%（文档实际 0.0）。"""
        fail: List[str] = []
        self._coverage_case(api_client, test_logger, "P35 2K·D", 90,
                            self._TAIL_A, self._TAIL_B, self._U1,
                            self._U1, 0.80, fail)
        _finish("P35 2K 前缀·D system 末尾改一句 覆盖率≥80%", fail,
                test_logger,
                ref="AGDC2-123 P35 尾部变化矩阵（C 建议，判据=拟定）",
                expect="整体覆盖率 ≥ 0.80（cached/write）")

    @pytest.mark.jywl_agdc2_123
    def test_29_p35_cov_58k_d_tail_change(self, api_client, test_logger):
        """P35-5 [C 建议] 58K 前缀·D system 末尾改一句——整体覆盖
        率应 ≥ 85%（文档实际 0.7996）。"""
        fail: List[str] = []
        self._coverage_case(api_client, test_logger, "P35 58K·D", 2600,
                            self._TAIL_A, self._TAIL_B, self._U1,
                            self._U1, 0.85, fail)
        _finish("P35 58K 前缀·D system 末尾改一句 覆盖率≥85%", fail,
                test_logger,
                ref="AGDC2-123 P35 尾部变化矩阵（C 建议，判据=拟定）",
                expect="整体覆盖率 ≥ 0.85（cached/write）")

    # --------------------------------------- P38 响应参数回显（1 例）

    @pytest.mark.jywl_agdc2_123
    def test_30_p38_max_output_tokens_echo(self, api_client, test_logger):
        """P38 [C 建议] max_output_tokens 回显——响应顶层
        max_output_tokens 应 == 777（文档实际 None）。"""
        fail: List[str] = []
        payload = _payload_responses(
            api_client, "只回复：OK", max_output_tokens=777,
            prompt_cache_options={"mode": "implicit", "ttl": "1h"})
        _log_payload(test_logger, "P38 max_output_tokens 回显", payload,
                     "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[P38 回显] HTTP {r['status']}, "
                         f"max_output_tokens="
                         f"{(r['json'] or {}).get('max_output_tokens')!r}")
        if _ok_200(fail, "P38 max_output_tokens 回显", r):
            echo = (r["json"] or {}).get("max_output_tokens")
            if echo != 777:
                fail.append(f"[P38 回显] 响应顶层 max_output_tokens="
                            f"{echo!r}（应 == 777——缺陷复现：回显缺失）")
        _finish("P38 max_output_tokens 应回显 777", fail, test_logger,
                ref="AGDC2-123 P38 响应参数回显（C 建议，判据=拟定）",
                expect="HTTP 200 且响应顶层 max_output_tokens == 777")

    # ----------------- 客户补充 2026-12-07：n=0 拒绝 / input_file PDF
    # 附件拒绝 / 输入 Token 官基比对（3 例；用例名不带 pXX——用户指定）

    @pytest.mark.jywl_agdc2_123
    def test_33_n_zero_rejected_chat(self, api_client, test_logger):
        """客户补充 2026-12-07 [A 必改族] n=0（chat）——应 HTTP 400
        （n 为 Chat Completions 协议参数，≥1；Anthropic messages 与
        Responses 均无 n 字段，不支持不覆盖——用户指定 2026-12-07）。
        实测返回 200=缺陷复现；错误文案仅留证不判（是否校验文案由用
        户逐例判定，本例未指定）。"""
        fail: List[str] = []
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            n=0)
        _log_payload(test_logger, "客户补充 n=0 chat", payload, "chat",
                     False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[n=0 chat] HTTP {r['status']}, 响应截300="
                         f"{r['text'][:300]!r}")
        _ok_400(fail, "客户补充 n=0 chat", r,
                "——n ≥1，0 越下界应拒绝；实测 200=缺陷复现")
        _finish("客户补充 n=0（chat）应 400 拒绝", fail, test_logger,
                ref="AGDC2-123 客户补充（客户补充 2026-12-07）",
                expect="HTTP 400（n 为 Chat Completions 协议参数，≥1；"
                       "错误文案留证不判；实测 200=缺陷复现）")

    @pytest.mark.jywl_agdc2_123
    def test_34_input_file_pdf_rejected(self, api_client, test_logger):
        """客户补充 2026-12-07 [A 必改族] input_file PDF 附件拒绝
        （responses）——请求携带 PDF 附件（user content：input_file
        part（file_data base64 内存构造，无临时文件）+ input_text
        part）应 HTTP 400 明确拒绝；实测 200 且附件被静默丢弃、
        input_tokens 仅含提示词部分=缺陷复现（拒绝文案仅留证不判）。"""
        fail: List[str] = []
        payload = _payload_responses(
            api_client,
            [{"role": "user", "content": [
                {"type": "input_file",
                 "filename": "agdc2_123_test.pdf",
                 "file_data": "data:application/pdf;base64,"
                              + base64.b64encode(
                                  _build_minimal_pdf()).decode("ascii")},
                {"type": "input_text",
                 "text": "请阅读附件并总结其内容。"}]}],
            max_output_tokens=64)
        _log_payload(test_logger, "客户补充 input_file PDF 拒绝", payload,
                     "responses", False)
        r = _send(api_client, "responses", payload, False)
        test_logger.info(f"[input_file PDF] HTTP {r['status']}, usage="
                         f"{r['usage']!r}, 响应截300={r['text'][:300]!r}")
        _ok_400(fail, "客户补充 input_file PDF 拒绝", r,
                "——附件应明确拒绝，不应静默丢弃")
        if r["status"] == 200:
            test_logger.info(
                f"[input_file PDF] 200 且 input_tokens="
                f"{r['usage'].get('input_tokens')!r}（附件 token 未计入"
                f"——留证：静默丢弃形态）")
        _finish("客户补充 input_file PDF 附件应 400 明确拒绝", fail,
                test_logger,
                ref="AGDC2-123 客户补充（客户补充 2026-12-07）",
                expect="HTTP 400 明确拒绝（实测 200 且附件被静默丢弃、"
                       "input_tokens 仅含提示词部分=缺陷复现；文案留证"
                       "不判）")

    # 输入 Token 官基比对样本（官号报告：北京九章 kimi-k3.1-pro 文本
    # 2026-11-25——"Hi"=86 出自 response_consistency 节 ×100 全 86，
    # 其余出自短请求输入 Token 逐条对比节；请求口径=chat 非流式
    # max_tokens=2048）
    _TOKEN_BASE_SAMPLES: List[Tuple[str, str, int]] = [
        ("官基样本1 Hi", "Hi", 86),
        ("官基样本2 生僻字",
         "龘、靐、齉、爨、麤、鱻、羴、猋、骉、犇、垚、淼、焱、"
         "森、鑫、赑、掱、毳、矗、磊。饕餮、耄耋、踟蹰、蹀躞、"
         "魑魅魍魉、沆瀣一气、鳞次栉比、醍醐灌顶。", 180),
        ("官基样本3 会议安排",
         "今天下午三点，项目组将在会议室讨论接口升级方案。请提"
         "前整理昨天的调用记录，包括请求时间、响应状态、输入长"
         "度和输出长度。会议结束后，各负责人分别确认自己负责的"
         "事项。", 127),
        ("官基样本4 对话标点",
         "他说：“这个问题，需要再确认一下。”她回答：‘可以，"
         "但不要修改原始记录。’随后，大家依次检查了请求、响应、"
         "日志……最终发现——两次结果并不完全一致；原因尚待核实"
         "（暂不下结论）。", 134),
        ("官基样本5 繁体中文",
         "這份測試資料包含繁體中文、標點符號與技術詞彙。請保留"
         "原始內容，不要轉換成簡體字。伺服器、資料庫、快取、佇"
         "列、執行緒、網路連線與錯誤處理，都是系統設計的一部分"
         "。", 170),
    ]

    @pytest.mark.jywl_agdc2_123
    def test_35_input_token_official_baseline(self, api_client, test_logger):
        """客户补充 2026-12-07 [A 必改族] 输入 Token 官基比对（chat）
        ——每条请求固定多算 3 token（客户口径：从空字符串到 475
        token 长文与官号基准差值恒 +3、与输入长度无关；机房说明
        「保证 prompt tokens 大于 cache tokens 的设计」），客户准入
        要求 ±1%、短请求必然超差。5 条官基样本硬断言 ±1%（+3 漂移
        下偏差 +3.49%/+1.67%/+2.36%/+2.24%/+1.76% 全部超差=缺陷必
        复现）；空字符串零断言纯留证、约 475 token 长文正整数断言实
        测留证（官号无基准——方案 A，用户确认 2026-12-07，官基到位
        后升级硬断言；475 长文 +3/475≈+0.63% 本就在容差内，留证绝
        对差值用）。"""
        fail: List[str] = []
        # —— 官基样本：±1% 硬断言 ——
        for tag, content, base in self._TOKEN_BASE_SAMPLES:
            payload = _payload_chat(
                api_client, [{"role": "user", "content": content}],
                max_tokens=2048)
            _log_payload(test_logger, f"输入Token官基 {tag}", payload,
                         "chat", False)
            r = _send(api_client, "chat", payload, False)
            pt = r["usage"].get("prompt_tokens")
            if not _ok_200(fail, f"输入Token官基 {tag}", r):
                continue
            if not isinstance(pt, int) or pt <= 0:
                fail.append(f"[输入Token官基 {tag}] prompt_tokens="
                            f"{pt!r}（应正整数——用量缺失不可判）")
                continue
            dev = pt - base
            dev_pct = dev / base * 100.0
            test_logger.info(f"[输入Token官基 {tag}] prompt_tokens={pt}，"
                             f"官基={base}，偏差 {dev:+d}"
                             f"（{dev_pct:+.2f}%），容差 ±1%")
            if abs(dev_pct) > 1.0:
                fail.append(
                    f"[输入Token官基 {tag}] prompt_tokens={pt}，官基="
                    f"{base}，偏差 {dev:+d}（{dev_pct:+.2f}%）超 ±1% "
                    f"容差——缺陷复现（客户口径：每条请求固定多算 3 "
                    f"token）")
        # —— 空字符串：零断言纯留证（官号无基准，官方行为未知可能
        #    400 拒绝——官基到位后升级硬断言）——
        payload = _payload_chat(
            api_client, [{"role": "user", "content": ""}], max_tokens=2048)
        _log_payload(test_logger, "输入Token留证 空字符串", payload,
                     "chat", False)
        r = _send(api_client, "chat", payload, False)
        test_logger.info(f"[输入Token留证 空字符串] HTTP {r['status']}, "
                         f"usage={r['usage']!r}, 响应截200="
                         f"{r['text'][:200]!r}（零断言纯留证——官号无"
                         f"基准）")
        # —— 约 475 token 长文：正整数断言 + 实测留证（客户口径上界，
        #    官基到位后升级 ±1% 硬断言）——
        payload = _payload_chat(
            api_client,
            [{"role": "user", "content": _CITY_SENT * 21}],
            max_tokens=2048)
        _log_payload(test_logger, "输入Token留证 475长文", payload,
                     "chat", False)
        r = _send(api_client, "chat", payload, False)
        pt = r["usage"].get("prompt_tokens")
        test_logger.info(f"[输入Token留证 475长文] HTTP {r['status']}, "
                         f"prompt_tokens={pt!r}（约 475 token 量级——"
                         f"正整数断言+实测留证）")
        if _ok_200(fail, "输入Token留证 475长文", r) and not (
                isinstance(pt, int) and pt > 0):
            fail.append(f"[输入Token留证 475长文] prompt_tokens={pt!r}"
                        f"（应正整数——用量缺失不可判）")
        _finish("客户补充 输入 Token 官基比对（5 官基样本 ±1%+两端留证）",
                fail, test_logger,
                ref="AGDC2-123 客户补充（客户补充 2026-12-07）",
                expect="5 条官基样本 prompt_tokens ∈ 官基 ±1%（86/180/"
                       "127/134/170——+3 漂移下短样本必然超差=缺陷复"
                       "现）；空字符串零断言留证、约 475 长文正整数断"
                       "言留证（官号无基准——方案 A，用户确认 "
                       "2026-12-07）")
