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
- 评估子条目（报告「无逐请求记录」）：idx35/41 按流式蓝本、idx33/34/39/40
  按非流式蓝本镜像构造，全部转为可回放，不再设置 pytest.skip。

断言口径修订（2026-12-02 复测后按原报告实测逐条校准，用户确认
2026-12-02，原则：与客户原始报告断言尽量一致）：
- 工具调用响应（tool_calls/tool_use/function_call）正文可空——原报
  告实测 content=null 判请求成功；
- 原文实测/官号对齐预期 HTTP 400 的负向校验请求不判失败
  （_EXPECTED_400_REQUESTS：idx3 请求3、idx15 请求5、idx27 请求
  2/4、idx31 请求5-8、idx37 请求1-5）；
- idx19 小 max_tokens 截断：正文可空，断言 finish=length（原文实
  测口径，原判通过）；
- idx3 水果断言仅作用请求1，且以原文实测（stop=["橘子"] 生效，正
  文「苹果、香蕉、」）为预期；请求3 预期 400；请求2/4 仅基础断言；
- idx7 token 增长按原文口径跨组比较（同组相同内容请求 token 相
  等，跨组随输入增大严格增长）；
- idx18 仅 thinking.type=disabled 场景断言无思考（请求1 为
  reasoning_effort=low 基线，原文实测含思考判通过）；
- idx21/22 闭环：请求1 应含 tool_calls，请求2 最终答案应含「27」
  （原文实测形态）；
- idx15 工具选择矩阵：请求1/3/4/6 应含 tool_calls，请求2
  （tool_choice=none）应无（原文实测矩阵）；
- idx32 anthropic 端点缓存计量字段按 cache_read_input_tokens/
  cache_creation_input_tokens/cache_creation 判定（原文协议形态）；
- idx4/5/6 input_tokens 与官号基准（报告实测值）偏差 ≤±1%——客户
  反馈 2026-12-02 官方判定口径（response_consistency 基准 86 超 1%
  即不合格；短请求逐条 ±1% 容差）；evidence.usage 由提取器花括号
  配对解析填充（原正则遇嵌套对象截断恒为 None，断言曾空转）；
- idx22 请求1 加严为原文实测形态（tool_calls 且 finish=tool_calls
  且函数 get_weather）——客户反馈「存在未满足的断言」对应加严；
- idx31 请求1/2 加严为 tool_use 块计数==1（原文「恰好 1 次调用」）；
- idx35/41（Messages/Responses 缓存 TTL 流式）：客户反馈失败签名与
  idx28 逐字相同，经用户批准 2026-12-02 按 idx28 蓝本镜像构造协议
  原生请求体（提取器 _mirror_ttl_stream_requests；anthropic 用
  cache_control ephemeral ttl、responses 用 prompt_cache_options
  ttl），转可回放并套用 idx28 同款双头断言——skip 集收缩为
  {33, 34, 39, 40}；
- idx35/41 冷写去热度伪影（用户确认 2026-12-02 方案B）：镜像内容
  与 idx28 相同会撞同会话缓存成热读（cached=5376、写入头=0），请
  求体 10 字符前缀以 __COLD_PREFIX__ 占位、发送前替换为运行时唯一
  标签（_cold_tag/_apply_cold_prefix，原报告随机前缀冷写语义）；
- idx26/28 同机制推广（用户确认 2026-12-02）：原文固定前缀跨轮撞
  1h 档余温（轮⑤实测 cached=5376 热读致写入头=0 误判）——同样占
  位替换，idx26 写读对共用同标签保证回读命中；
- 流式缓存写入头口径对齐官方（用户确认 2026-12-02：原报告仅将
  「缺失」判失败、无更严要求，不比官方更严）：所求档头>0、另一档
  头存在且≥0（K54/K58 实测形态——只写所求档时另一档为 0 属正常，
  _stream_write_header_check；此前「双头均>0」为自行加严，已对齐）。

思考预期复核（用户指定 2026-12-09）：原 Markdown 有明确预期的
断言保持不变（含 idx15/18/37 及既有负向矩阵），仅将反推预期与
AGDC2-114 官方规则对齐：
- idx42 默认请求与 low 档按 M1/原生档位应思考；请求3/4 嵌套
  reasoning.effort 非官方 M6 顶层字段路径，仅观察、不推断开/关；
- idx45 请求2 原生 reasoning.effort=none 应 400（R7），其余默认/
  low 档仍按开启思考；
- idx47 请求1 原生 effort=none、请求2 summary=none 均 400（R7/
  R18）；请求3 enable_thinking=false 被忽略并开启（R19），请求4
  disabled 被忽略并开启（R5），不得误改为关闭；
- idx44 请求1/2 嵌套 reasoning.effort 非官方 M6 顶层字段路径，仅
  观察、不推断开/关；请求3/4 原生 none 无思考（M7），请求5/6 auto
  按 2026-12-09 官号与供应商实测无思考，请求7/8 显式 enabled 优先
  有思考（M3），请求9/10 disabled 无思考（M5）；专用处理器
  _kind_messages_thinking_align 取代统一“必须有思考”的反推断言。
- idx30/36 原报告仅写“存在不兼容的请求模式”，未明确预期行为，
  按 2026-12-09 双端实测的 Kimi 官方行为精确断言正文为“协议兼容
  测试通过”（_kind_protocol_compat），不再只判断非空。
- idx01/02/05/10 预算耗尽重试：仅当 HTTP 200 且正文为空、
  finish=length、completion_tokens 已达原预算，且存在思考正文或
  reasoning_tokens 时，认定思考耗尽预算；将 max_tokens/
  max_completion_tokens 提升至原值 4 倍，原样保留其他请求字段并重试
  一次，重试后重新执行原有断言（_retry_budget_exhausted）。其他
  空正文场景及 idx19 原截断场景不适用，不得借重试掩盖协议缺陷。

断言补强（2026-12-21）：idx24 非流式/流式逐轮校验订单五字段集合、
字段类型及精确值（A-102/108.5/false/null/备注原文）；idx25 六轮均要求
正文严格为 1081 且 finish=stop/end_turn，失败信息使用真实请求编号。

报告构造同 zjxm 套件口径（用户指定 2026-12-01）：全量请求录制
_SHJB_K31_RECORDER（内存态），conftest 会话末导出
shjb_k31_records.json（alluredir 同级）并由
base/shjb_k31_html_report.py 生成 HTML+MD（MD 按源结构：标题/测试结
论/协议与判定标准/流水线汇总/需要关注的问题/各流水线用例详述+请
求响应证据折叠）至 --summary-report-dir（Jenkinsfile:
${BUILD_OUTPUT_DIR}/allure-report）。

端点修正（开发反馈+用户确认 2026-11-30）：报告「协议与判定标准」
中 Responses 地址误写为 /v1/chat/completions——Responses 用例（协
议兼容/工具选择/缓存/思考开关/强度/官号对齐）已修正为 /v1/
responses（cases JSON 经提取器重生成）；K3 报告的 400「field
messages is required」定性为端点错配伪影，修端点后按原正向断言重
新定性。
"""

import json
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

# 原报告「无逐请求记录」评估条目：idx35/41 已按 idx28 流式蓝本镜像；
# idx33/34/39/40 已按 idx26/27 非流式蓝本镜像（用户确认 2026-12-21），
# 全部转为可执行，不再保留跳过集合。
_SKIP_IDX = set()
_CACHE_WAIT_SECONDS = 10  # 缓存回读等待（报告口径：写入后短时回读）

# 原文实测/官号对齐口径预期 HTTP 400 的负向校验请求（原文判通过或矩阵
# 预期 400，不判失败）：
# - idx3 请求3：tool 消息无前置工具调用，参数校验拒绝（原文实测 400
#   判通过）；
# - idx15 请求5：指定函数 tool_choice+思考开启不受支持（原文实测 400
#   判通过）；
# - idx27 请求2/4：mode=ephemeral、ttl=30M 非法参数拒绝（原文实测
#   400 判通过）；
# - idx31 请求5-8：非法 tool_choice/指定函数+思考开启（官号对齐预期
#   400）；
# - idx37 请求1-5：官号不支持 required/none/非法/指定函数（矩阵预期
#   400）。
# - idx45 请求2：Responses 原生 reasoning.effort=none 参数级拒绝
#   （AGDC2-114 R7 官方预期 400）；
# - idx47 请求1-2：Responses 原生 reasoning.effort=none、
#   reasoning.summary=none 均参数级拒绝（AGDC2-114 R7/R18 官方预期
#   400）。
_EXPECTED_400_REQUESTS = {
    3: {3}, 15: {5}, 27: {2, 4}, 34: {2, 4}, 40: {2, 4},
    31: {5, 6, 7, 8}, 37: {1, 2, 3, 4, 5},
    45: {2}, 47: {1, 2},
}
# 正文可为空的用例（原文实测小 max_tokens 截断、正文为空仍判通过——
# 断言 finish=length，见 _kind_finish_length）
_CONTENT_OPTIONAL_IDX = {19}
# 思考耗尽预算后允许按原预算 4 倍重试一次的用例（idx19 截断基线不在其列）。
_BUDGET_RETRY_IDX = {1, 2, 5, 10}

# 缓存 TTL 用例冷写去热度伪影（用户确认 2026-12-02 方案B 及推广）：
# 请求体内 __COLD_PREFIX__ 占位标签在发送前替换为运行时唯一标签—
# —原报告随机前缀冷写语义；idx35/41 避免与同会话 idx28 撞缓存，
# idx26/28 避免与上一轮 1h 档余温撞缓存（轮⑤实测 cached=5376 热读
# 致写入头=0 误判）。idx26 写读对共用同标签保证回读命中。
_COLD_PREFIX_PLACEHOLDER = "__COLD_PREFIX__"
_COLD_PREFIX_IDX = {26, 28, 33, 35, 39, 41}

# 全量请求录制（报告数据源）：每用例一条，内存态；conftest 在会话末
# 导出 JSON 并生成 HTML/MD 报告（base/shjb_k31_html_report.py）。
_SHJB_K31_RECORDER: List[Dict[str, Any]] = []
# 最近一次收发的快照（旧报告兼容）；_EXCHANGES 保存当前用例全部实际请求/响应。
_LAST_EXCHANGE: Dict[str, Any] = {}
_EXCHANGES: List[Dict[str, Any]] = []


# ---------------------------------------------------------------- 引擎

def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _snapshot_exchange(endpoint: str, payload: Dict[str, Any],
                       out: Dict[str, Any]) -> None:
    """逐次保存实际请求与完整响应；旧记录字段仍保留最后一次快照。"""
    safe_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith("msh-")
        or key.lower() in ("x-request-id", "content-type")
    }
    exchange = {
        "exchange": len(_EXCHANGES) + 1,
        "endpoint": endpoint,
        "stream": bool(payload.get("stream", False)),
        "req_body": json.loads(json.dumps(payload, ensure_ascii=False)),
        "resp_body": {
            "status": out.get("status"),
            "headers": safe_headers,
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "tool_calls": out.get("tool_calls"),
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    }
    _EXCHANGES.append(exchange)
    _LAST_EXCHANGE.clear()
    _LAST_EXCHANGE.update(exchange)


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    """按当前请求自身的 stream 聚合，混流用例不再统一按用例级标志解析。"""
    stream = bool(payload.get("stream", stream))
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
            _snapshot_exchange(endpoint, payload, out)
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
        _snapshot_exchange(endpoint, payload, out)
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
    _snapshot_exchange(endpoint, payload, out)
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
    detail_key = ("prompt_tokens_details" if endpoint == "chat"
                  else "input_tokens_details" if endpoint == "responses" else None)
    if detail_key:
        details = usage.get(detail_key)
        if isinstance(details, dict) and isinstance(details.get("cached_tokens"), int):
            return details["cached_tokens"]
        return 0
    value = usage.get("cache_read_input_tokens")
    return value if isinstance(value, int) else 0


def _cache_write_body(usage: Dict[str, Any], endpoint: str,
                      ttl: str = "5m") -> Optional[int]:
    detail_key = ("prompt_tokens_details" if endpoint == "chat"
                  else "input_tokens_details" if endpoint == "responses" else None)
    if detail_key:
        details = usage.get(detail_key)
        if isinstance(details, dict) and isinstance(details.get("cache_write_tokens"), int):
            return details["cache_write_tokens"]
        return None
    creation = usage.get("cache_creation")
    if isinstance(creation, dict):
        value = creation.get(f"ephemeral_{ttl}_input_tokens")
        if isinstance(value, int):
            return value
    value = usage.get("cache_creation_input_tokens")
    return value if isinstance(value, int) else None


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

def _is_tool_turn(r: Dict[str, Any]) -> bool:
    """工具调用响应形态（原文实测 content=null 判请求成功——正文可空）。"""
    return (bool(r.get("tool_calls"))
            or "tool_use" in r["block_types"]
            or "function_call" in r["block_types"]
            or r["finish"] in ("tool_calls", "tool_use"))


def _a_basic(fail: List[str], tag: str, r: Dict[str, Any],
             content_optional: bool = False) -> bool:
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200），"
                    f"响应: {r['text'][:300]}")
        return False
    if not content_optional and not r["content"].strip() \
            and not _is_tool_turn(r):
        retry = r.get("budget_retry")
        if retry:
            fail.append(f"[{tag}] HTTP 200 但正文为空（原预算 "
                        f"{retry['from']} 已提升至 {retry['to']}（4 倍）重试"
                        "后仍为空）")
        else:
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


def _retry_budget_exhausted(case, payload, r, api_client, test_logger, n):
    """确认思考耗尽原预算后，仅将预算字段提升至 4 倍并重试一次。

    仅在 idx01/02/05/10 且同时满足以下条件时触发：HTTP 200、正文为空、
    finish=length、completion_tokens 已达原预算、存在思考正文或思考
    Token。空正文但 finish=stop、用量不足或非目标用例均不重试，避免把
    非流式协议/解析问题误归因于预算。
    """
    if case["idx"] not in _BUDGET_RETRY_IDX:
        return payload, r
    if r["status"] != 200 or r["content"].strip() or r["finish"] != "length":
        return payload, r
    budget_key = "max_tokens" if "max_tokens" in payload else (
        "max_completion_tokens" if "max_completion_tokens" in payload else None)
    if budget_key is None:
        return payload, r
    original_budget = payload[budget_key]
    if not isinstance(original_budget, int) or original_budget <= 0:
        return payload, r
    usage = r.get("usage") or {}
    completion_tokens = usage.get("completion_tokens")
    if not isinstance(completion_tokens, int) or completion_tokens < original_budget:
        return payload, r
    details = usage.get("completion_tokens_details") or {}
    reasoning_tokens = details.get("reasoning_tokens") or 0
    if reasoning_tokens <= 0 and not r["reasoning"].strip():
        return payload, r

    new_budget = original_budget * 4
    retry_payload = json.loads(json.dumps(payload, ensure_ascii=False))
    retry_payload[budget_key] = new_budget
    test_logger.info(
        f"[{case['slug']} 请求{n}] 思考耗尽原预算 {original_budget}，"
        f"按 4 倍提升为 {new_budget} 后重试一次")
    case["requests"][n - 1] = retry_payload  # 报告记录实际重试请求体
    retried = _send(
        api_client, case["endpoint"], retry_payload,
        bool(retry_payload.get("stream", case["stream"])))
    retried["budget_retry"] = {"from": original_budget, "to": new_budget}
    return retry_payload, retried


def _run_basic(api_client, test_logger, case, extra=None):
    """通过用例默认：逐请求 200+正文非空；extra(tag, r, fail) 追加专项。

    原文口径豁免：_EXPECTED_400_REQUESTS 登记的负向校验请求 400 不判失
    败；_CONTENT_OPTIONAL_IDX 用例正文可空；工具调用响应正文可空。
    """
    failures: List[str] = []
    results = []
    expected400 = _EXPECTED_400_REQUESTS.get(case["idx"], set())
    content_optional = case["idx"] in _CONTENT_OPTIONAL_IDX
    for n, payload in enumerate(case["requests"], 1):
        tag = f"{case['slug']} 请求{n}"
        actual_stream = bool(payload.get("stream", case["stream"]))
        TestLogger.log_request(
            test_logger,
            payload.get("messages") or payload.get("input") or [payload],
            {"endpoint": _url(case["endpoint"], api_client),
             "stream": actual_stream})
        r = _send(api_client, case["endpoint"], payload, actual_stream)
        payload, r = _retry_budget_exhausted(
            case, payload, r, api_client, test_logger, n)
        results.append(r)
        test_logger.info(
            f"[{tag}] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        if r["status"] == 400 and n in expected400:
            test_logger.info(
                f"[{tag}] HTTP 400 符合原文口径预期（负向校验），不判失败")
            continue
        if not _a_basic(failures, tag, r, content_optional=content_optional):
            continue
        if extra:
            extra(tag, r, failures, n)
    return failures, results


# ------------------------------------------------------- 专项断言

def _extra_instruction_check(case):
    """idx3：水果断言仅作用请求1，以原文实测为预期——stop=["橘子"] 生
    效，正文「苹果、香蕉、」（原文同形态判通过）；请求3 为预期 400
    （_EXPECTED_400_REQUESTS）；请求2/4 仅基础断言。"""

    def check(tag, r, fail, n):
        if n != 1:
            return
        if "苹果" not in r["content"] or "香蕉" not in r["content"]:
            fail.append("指令遵循失败: 正文缺「苹果、香蕉」（实测 %r）"
                        % r["content"][:120])
        if "橘子" in r["content"]:
            fail.append("stop 参数未生效: 正文含「橘子」（原文实测 stop "
                        "生效截断；实测 %r）" % r["content"][:120])

    return check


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
    """input_tokens 与官号基准（报告实测值）偏差 ≤±1%——官方判定口径
    （客户反馈 2026-12-02：response_consistency 基准 86 超 1% 即不合
    格；短请求逐条 ±1% 容差）。基准来自源报告实测（11-25 与官号一
    致）；evidence.usage 由提取器花括号配对解析填充。"""
    for n, (r, ev) in enumerate(zip(results, case["evidence"]), 1):
        exp = (ev.get("usage") or {}).get("prompt_tokens")
        got = (r["usage"] or {}).get("prompt_tokens")
        if not isinstance(exp, int) or exp <= 0:
            continue
        if not isinstance(got, int):
            fail.append("请求%d input_tokens=%r（应为整数，基准 %r）"
                        % (n, got, exp))
            continue
        if abs(got - exp) > exp * 0.01:
            fail.append("请求%d input_tokens=%r 超出基准 %r 的 ±1%% 容差"
                        "（偏差 %+.2f%%——渠道 token 计数漂移）"
                        % (n, got, exp, (got - exp) / exp * 100))


def _kind_cache_ttl(case, api_client, test_logger):
    """缓存 TTL：写入头存在+正整数；回读命中−前置命中==写入量。"""
    failures: List[str] = []
    endpoint = case.get("endpoint") or "chat"
    payloads = case["requests"]
    pairs = [(payloads[i], payloads[i + 1]) for i in range(0, len(payloads) - 1, 2)]
    for pn, (w_payload, r_payload) in enumerate(pairs, 1):
        if case["idx"] in _COLD_PREFIX_IDX:
            # 写读对共用同标签——保证回读命中刚写入的缓存
            pair_tag = _cold_tag(pn)
            w_payload = _apply_cold_prefix(case, w_payload, 2 * pn - 1,
                                           pair_tag)
            r_payload = _apply_cold_prefix(case, r_payload, 2 * pn,
                                           pair_tag)
        ttl = _payload_ttl(w_payload)
        tag = f"{case['slug']} 参数{ttl}"
        TestLogger.log_request(
            test_logger, w_payload.get("messages") or w_payload.get("input") or [],
            {"endpoint": _url(endpoint, api_client), "stream": False, "ttl": ttl})
        w = _send(api_client, endpoint, w_payload, False)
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
        pre_hit = _cached_tokens(w["usage"], endpoint)
        body_write = _cache_write_body(w["usage"], endpoint, ttl)
        test_logger.info(f"[{tag}] 前置命中={pre_hit}, 体计量={body_write!r}")
        time.sleep(_CACHE_WAIT_SECONDS)
        rr = _send(api_client, endpoint, r_payload, False)
        test_logger.info(f"[{tag} 回读] HTTP {rr['status']}, usage={rr['usage']!r}")
        if rr["status"] != 200:
            failures.append(f"[{tag}] 回读 HTTP {rr['status']}（应 200）")
            continue
        hit = _cached_tokens(rr["usage"], endpoint)
        net = hit - pre_hit
        if net != write_amt:
            failures.append(
                f"[{tag}] 回读验证失败: 命中 {hit} − 前置命中 {pre_hit} = "
                f"{net} != 写入量 {write_amt}（口径：命中−前置命中==写入）")
        else:
            test_logger.info(f"[{tag}] 回读校验通过: {hit}−{pre_hit}=={write_amt}")
    return failures


def _cold_tag(n: int) -> str:
    """运行时唯一 10 字符大写标签（epoch 毫秒 base-26+请求序号），保
    证 idx35/41 镜像用例每轮冷写（原报告随机前缀冷写语义）。"""
    v = int(time.time() * 1000) * 10 + n
    chars = []
    for _ in range(10):
        v, r = divmod(v, 26)
        chars.append(chr(ord("A") + r))
    return "".join(reversed(chars))


def _apply_cold_prefix(case, payload: Dict[str, Any], n: int,
                       tag: Optional[str] = None) -> Dict[str, Any]:
    """将请求体内 __COLD_PREFIX__ 占位标签替换为运行时唯一标签，并
    回写 case.requests 使录制/报告取实际发送体。tag 可显式指定
    （idx26 写读对共用同标签保证回读命中）。"""
    raw = json.dumps(payload, ensure_ascii=False)
    if _COLD_PREFIX_PLACEHOLDER not in raw:
        return payload
    tag = tag or _cold_tag(n)
    payload = json.loads(
        raw.replace(_COLD_PREFIX_PLACEHOLDER, tag))
    case["requests"][n - 1] = payload
    return payload


def _payload_ttl(payload: Dict[str, Any]) -> str:
    """读取请求的缓存 TTL 档：chat/responses→prompt_cache_options.ttl；
    anthropic→content 块 cache_control.ttl；缺省 5m。"""
    ttl = (payload.get("prompt_cache_options") or {}).get("ttl")
    if isinstance(ttl, str):
        return ttl
    top_cache_control = payload.get("cache_control") or {}
    if isinstance(top_cache_control.get("ttl"), str):
        return top_cache_control["ttl"]
    for msg in payload.get("messages") or []:
        content = msg.get("content")
        if isinstance(content, list):
            for blk in content:
                if isinstance(blk, dict):
                    t = (blk.get("cache_control") or {}).get("ttl")
                    if isinstance(t, str):
                        return t
    return "5m"


def _stream_write_header_check(tag: str, ttl: str,
                               headers: Dict[str, Any],
                               failures: List[str]) -> None:
    """流式写入响应头官方口径（K54/K58 实测形态；原报告仅将「缺失」
    判失败、无更严要求——用户确认 2026-12-02 对齐官方，不比官方更
    严）：所求档头存在且为正整数；另一档头存在且为非负整数（≥0—
    —只写所求档时另一档为 0 属正常形态）。"""
    other = "1h" if ttl == "5m" else "5m"
    h_req = _header_int(headers, f"Msh-Usage-Cache-Write-Tokens-{ttl}")
    h_other = _header_int(headers, f"Msh-Usage-Cache-Write-Tokens-{other}")
    if not (isinstance(h_req, int) and h_req > 0):
        failures.append(
            f"[{tag}] 写入检查失败: 流式响应头缺失 "
            f"Msh-Usage-Cache-Write-Tokens-{ttl} 或非正整数（实测 "
            f"{h_req!r}——缺陷复现：官方口径所求档应为正整数）")
    if not (isinstance(h_other, int) and h_other >= 0):
        failures.append(
            f"[{tag}] 写入检查失败: 流式响应头缺失 "
            f"Msh-Usage-Cache-Write-Tokens-{other} 或非非负整数（实测 "
            f"{h_other!r}——缺陷复现：官方口径另一档应存在且≥0）")


def _kind_cache_ttl_stream(case, api_client, test_logger):
    """流式缓存 TTL：响应头按官方口径（所求档>0、另一档存在且≥0，
    见 _stream_write_header_check；原报告缺失=缺陷复现）。端点按用
    例（idx28=chat；idx35=anthropic、idx41=responses 镜像用例——客
    户反馈 2026-12-02 同款失败签名）。"""
    failures: List[str] = []
    endpoint = case.get("endpoint") or "chat"
    for n, payload in enumerate(case["requests"], 1):
        if case["idx"] in _COLD_PREFIX_IDX:
            payload = _apply_cold_prefix(case, payload, n)
        ttl = _payload_ttl(payload)
        tag = f"{case['slug']} 参数{ttl}"
        TestLogger.log_request(
            test_logger,
            payload.get("messages") or payload.get("input") or [],
            {"endpoint": _url(endpoint, api_client),
             "stream": True, "ttl": ttl})
        w = _send(api_client, endpoint, payload, True)
        h5 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-5m")
        h1 = _header_int(w["headers"], "Msh-Usage-Cache-Write-Tokens-1h")
        test_logger.info(f"[{tag} 流式写入] HTTP {w['status']}, 5m头={h5!r},"
                         f" 1h头={h1!r}, usage={w['usage']!r}")
        if w["status"] != 200:
            failures.append(f"[{tag}] 写入 HTTP {w['status']}（应 200）")
            continue
        _stream_write_header_check(tag, ttl, w["headers"], failures)
    return failures


def _kind_cache_metering(case, results, fail):
    """按冷/热阶段校验缓存计量：冷发写入量>0、热发命中量>0；
    另一字段可缺省，但出现的缓存字段必须为非负整数。"""
    def valid(value):
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0

    for n, r in enumerate(results, 1):
        if r["status"] != 200:
            continue
        ep = case.get("endpoint")
        if ep == "anthropic":
            usage = r["usage"]
            created = usage.get("cache_creation_input_tokens")
            read = usage.get("cache_read_input_tokens")
            for key in ("cache_creation_input_tokens", "cache_read_input_tokens"):
                if key in usage and not valid(usage[key]):
                    fail.append("请求%d %s 应为非负整数，实际=%r"
                                % (n, key, usage[key]))
            creation = usage.get("cache_creation")
            if creation is not None and not isinstance(creation, dict):
                fail.append("请求%d cache_creation 应为对象，实际=%r"
                            % (n, creation))
            elif isinstance(creation, dict):
                for key in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
                    if key in creation and not valid(creation[key]):
                        fail.append("请求%d cache_creation.%s 应为非负整数，实际=%r"
                                    % (n, key, creation[key]))
            created_positive = valid(created) and created > 0
            read_positive = valid(read) and read > 0
            if not created_positive and not read_positive:
                fail.append("请求%d 冷/热发缺少有效缓存写入或读取量，"
                            "无法评估命中率（created=%r, read=%r）"
                            % (n, created, read))
            continue
        detail_key = ("input_tokens_details"
                      if ep == "responses"
                      else "prompt_tokens_details")
        details = r["usage"].get(detail_key)
        if not isinstance(details, dict):
            fail.append("请求%d 响应缺少 %s，无法评估缓存命中率"
                        % (n, detail_key))
            continue
        write = details.get("cache_write_tokens")
        read = details.get("cached_tokens")
        for key, value in (("cache_write_tokens", write), ("cached_tokens", read)):
            if key in details and not valid(value):
                fail.append("请求%d %s.%s 应为非负整数，实际=%r"
                            % (n, detail_key, key, value))
        write_positive = valid(write) and write > 0
        read_positive = valid(read) and read > 0
        if not write_positive and not read_positive:
            fail.append("请求%d 冷/热发缺少有效缓存写入或读取量，"
                        "无法评估命中率（write=%r, cached=%r）"
                        % (n, write, read))


def _kind_thinking_switch(case, results, fail):
    for n, (payload, r) in enumerate(zip(case["requests"], results), 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            continue  # 基础断言已记录，不重复追加
        want = _thinking_param(payload)
        # Responses 原生 reasoning.effort=none（R7）必须 400，不能只
        # 依赖 _EXPECTED_400_REQUESTS 的“允许 400”豁免。
        if case["idx"] == 45 and n == 2 and r["status"] == 200:
            fail.append("请求2 原生 reasoning.effort=none 应 400，实际 200"
                        "（AGDC2-114 R7——缺陷复现）")
            continue
        # AGDC2-114：默认开启（M1/R1）及 low 档均应思考；嵌套
        # reasoning.effort 非官方字段路径不推断（idx42 请求3/4），
        # Responses 原生 none（idx45 请求2）由 expected400 收口。
        expected_on = ({1, 2, 5, 6} if case["idx"] == 42
                       else {1, 3} if case["idx"] == 45 else set())
        if n in expected_on:
            want = True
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
            continue  # 基础断言已记录，不重复追加
        if not _thinking_present(r):
            fail.append("请求%d 思考强度档响应无思考（参数能力不支持"
                        "——缺陷复现）" % n)


def _kind_messages_thinking_align(case, results, fail):
    """idx44：按 AGDC2-114 官方规则重审反推预期（2026-12-09）。

    请求1/2 的嵌套 reasoning.effort 不属于官方 M6 顶层
    reasoning_effort 字段路径，仅保留基础响应断言，不推断开/关；
    请求3/4 output_config.effort=none（M7）、请求9/10 disabled（M5）
    应 200 无思考；请求5/6 auto 按 2026-12-09 官号与供应商实测应
    200 无思考；请求7/8 enabled+原生 none（M3）应 200 有思考。
    """
    expected_off = {3, 4, 5, 6, 9, 10}
    expected_on = {7, 8}
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            continue  # 非 200 已由基础断言处理，不重复追加
        got = _thinking_present(r)
        if n in expected_off and got:
            fail.append("请求%d 按官方规则应无思考，但响应含 thinking/"
                        "reasoning（缺陷复现）" % n)
        if n in expected_on and not got:
            fail.append("请求%d 显式 enabled 应优先于原生 none 并产生思考，"
                        "但响应无思考（AGDC2-114 M3——缺陷复现）" % n)


def _kind_responses_thinking_align(case, results, fail):
    """idx47：Responses 官方 R7/R18/R19/R5 逐请求预期。"""
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if n in (1, 2):
            if r["status"] == 200:
                fail.append("请求%d 原生 reasoning effort/summary=none 应 400，"
                            "实际 200（AGDC2-114 R7/R18——缺陷复现）" % n)
            continue
        if r["status"] != 200:
            continue
        # 请求3 enable_thinking=false（R19）与请求4 disabled（R5）均被
        # 官方忽略并照常开启思考，不能误判为关闭。
        if not _thinking_present(r):
            fail.append("请求%d enable_thinking=false/disabled 被忽略后应照常"
                        "思考，但响应无思考（R19/R5——缺陷复现）" % n)


def _kind_protocol_compat(case, results, fail):
    """idx30/36：原预期未明确，按 Kimi 官方实测正文精确断言。"""
    expected = "协议兼容测试通过"
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] != 200:
            continue
        actual = r["content"].strip()
        if actual != expected:
            fail.append("请求%d 正文应严格为 %r（Kimi 官方行为），实际为 %r"
                        % (n, expected, actual[:160]))


def _kind_tool_loop(case, results, fail):
    expected400 = _EXPECTED_400_REQUESTS.get(case["idx"], set())
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] == 400 and n in expected400:
            continue  # 原文口径预期 400，_run_basic 已记录
        if r["status"] != 200:
            continue  # 基础断言已记录，不重复追加


def _kind_messages_tool_loop(case, results, fail):
    """idx31 原文口径：403 即失败；预期 400 的负向校验不判失败；强制
    工具调用（tool_choice=any，请求1/2）应返回恰好 1 次调用（tool_use
    块计数==1）。"""
    expected400 = _EXPECTED_400_REQUESTS.get(case["idx"], set())
    for n, r in enumerate(results, 1):
        if not _a_not_403(fail, f"请求{n}", r):
            continue
        if r["status"] == 400 and n in expected400:
            continue  # 原文口径预期 400，_run_basic 已记录
        if r["status"] != 200:
            continue  # 基础断言已记录，不重复追加
        if n in (1, 2):
            cnt = r["block_types"].count("tool_use")
            if cnt != 1:
                fail.append("请求%d 强制工具调用应返回恰好 1 次调用"
                            "（实测 tool_use 块 %d 个——缺陷复现）" % (n, cnt))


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
    """input_token_growth 原文口径：请求为同内容成对分组（1=2、3=4、
    5=6），同组两条 prompt_tokens 相等；跨组随输入增大严格增长（原
    文实测 1118/1118/4190/4190/8286/8286 判通过）。"""
    ts = [(r["usage"] or {}).get("prompt_tokens") for r in results]
    heads = [ts[i] for i in range(0, len(ts) - 1, 2)]
    heads = [t for t in heads if isinstance(t, int)]
    if len(heads) >= 2 and any(b <= a for a, b in zip(heads, heads[1:])):
        fail.append("input_tokens 未随输入增大而跨组增长: 组首 tokens=%s"
                    "（原文口径：跨组应严格增长）" % heads)


def _kind_json_parse(case, results, fail):
    for n, r in enumerate(results, 1):
        if r["status"] == 200:
            try:
                json.loads(r["content"].strip().strip("`").removeprefix("json").strip())
            except ValueError:
                fail.append("请求%d 正文非合法 JSON（实测 %r）"
                            % (n, r["content"][:150]))


def _kind_business_schema(tag, r, fail, n):
    """idx24：非流式/流式均须返回同一订单 Schema 与精确业务值。"""
    if r["status"] != 200:
        return
    content = r["content"].strip().strip("`").removeprefix("json").strip()
    try:
        doc = json.loads(content)
    except ValueError:
        fail.append(f"[{tag}] 正文非合法 JSON（实测 {r['content'][:150]!r}）")
        return
    if not isinstance(doc, dict):
        fail.append(f"[{tag}] 订单 JSON 顶层应为 object，实际={doc!r}")
        return
    required = {"order_id", "amount", "paid", "phone", "note"}
    missing = sorted(required - set(doc))
    extra = sorted(set(doc) - required)
    if missing or extra:
        fail.append(f"[{tag}] 字段集合错误：缺少={missing}，额外={extra}")
    if "order_id" in doc and (not isinstance(doc["order_id"], str) or doc["order_id"] != "A-102"):
        fail.append(f"[{tag}] order_id 应为字符串 A-102，实际={doc['order_id']!r}")
    if "amount" in doc:
        amount = doc["amount"]
        if (not isinstance(amount, (int, float)) or isinstance(amount, bool)
                or amount != 108.5):
            fail.append(f"[{tag}] amount 应为数值 108.5，实际={amount!r}")
    if "paid" in doc and (not isinstance(doc["paid"], bool) or doc["paid"] is not False):
        fail.append(f"[{tag}] paid 应为布尔值 false，实际={doc['paid']!r}")
    if "phone" in doc and doc["phone"] is not None:
        fail.append(f"[{tag}] phone 必须为 null，实际={doc['phone']!r}")
    expected_note = '客户说"周五送达"'
    if "note" in doc and (not isinstance(doc["note"], str) or doc["note"] != expected_note):
        fail.append(f"[{tag}] note 应为 {expected_note!r}，实际={doc['note']!r}")


def _kind_final_answer_complete(tag, r, fail, n):
    """idx25：六轮均只输出 1081，并明确以 stop/end_turn 正常结束。"""
    if r["status"] != 200:
        return
    content = (r.get("content") or "").strip()
    if content != "1081":
        fail.append(f"[{tag}] 最终答案应严格为 1081，实际={content!r}")
    if r.get("finish") not in ("stop", "end_turn"):
        fail.append(f"[{tag}] finish={r.get('finish')!r}（应为 stop/end_turn，缺失亦不通过）")


def _kind_finish_length(case, results, fail):
    """idx19 原文实测：小 max_tokens（5/32/1）截断后正文为空、
    finish=length，原判通过——以此为准。"""
    for n, r in enumerate(results, 1):
        if r["status"] == 200 and r["finish"] != "length":
            fail.append("请求%d finish=%r（原文实测应为 length——小 "
                        "max_tokens 截断）" % (n, r["finish"]))


def _tool_calls_expect(n, r, fail):
    """单请求动态工具断言：允许 Calculator 调用或正确答案 1081。"""
    if r["status"] == 200 and not r.get("tool_calls") and "1081" not in r["content"]:
        fail.append("请求%d 应有 Calculator 调用或正确答案 1081"
                    "（tool_calls 缺失且结果错误——缺陷复现）" % n)


def _extra_chat_tool_choice(case):
    """idx15 原文实测矩阵：请求1/3/4/6 应含 tool_calls；请求2
    （tool_choice=none）应为文本拒答且无 tool_calls；请求5 为预期
    400（_EXPECTED_400_REQUESTS）。"""

    def check(tag, r, fail, n):
        if r["status"] != 200:
            return
        if n == 2:
            if r.get("tool_calls"):
                fail.append("请求%d tool_choice=none 不应产生工具调用"
                            "（缺陷复现）" % n)
        elif not r.get("tool_calls"):
            fail.append("请求%d 应有工具调用但 tool_calls 缺失"
                        "（缺陷复现）" % n)

    return check


def _extra_tool_loop_answer(case):
    """idx21/22 原文实测形态：请求1 返回 tool_calls（content=null）；
    请求2 为闭环最终回答「27」（无 tool_calls）。"""

    def check(tag, r, fail, n):
        if r["status"] != 200:
            return
        if n == 1 and not r.get("tool_calls"):
            fail.append("请求%d 应有工具调用但 tool_calls 缺失"
                        "（缺陷复现）" % n)
        if n == 2 and "27" not in r["content"]:
            fail.append("请求%d 闭环最终答案应含工具结果「27」（原文实"
                        "测口径；实测 %r）" % (n, r["content"][:80]))

    return check


def _extra_stream_tool_closed_loop(case):
    """idx22 原文实测形态：请求1 流式 tool_calls（finish=tool_calls、
    函数 get_weather——客户反馈 2026-12-02「存在未满足的断言」对应加
    严）；请求2 闭环最终回答「27」。"""

    def check(tag, r, fail, n):
        if r["status"] != 200:
            return
        if n == 1:
            tcs = r.get("tool_calls") or []
            if r["finish"] != "tool_calls" or not tcs:
                fail.append("请求1 应返回 tool_calls 且 finish=tool_calls"
                            "（原文实测形态——缺陷复现）")
            elif not any((t.get("function") or {}).get("name")
                         == "get_weather" for t in tcs):
                fail.append("请求1 工具调用函数应为 get_weather（原文实"
                            "测形态——缺陷复现）")
        if n == 2 and "27" not in r["content"]:
            fail.append("请求2 闭环最终答案应含工具结果「27」（原文实"
                        "测口径；实测 %r）" % r["content"][:80])

    return check


def _extra_thinking_disabled_scenes(case):
    """idx18：仅 thinking.type=disabled 场景断言无思考（原文官号对齐
    口径）；请求1 为 reasoning_effort=low 基线（原文实测含思考判通
    过），不参与断言。"""

    def check(tag, r, fail, n):
        if r["status"] != 200:
            return
        if _thinking_param(case["requests"][n - 1]) is False \
                and _thinking_present(r):
            fail.append("请求%d 关闭思考场景响应仍含思考（缺陷复现）" % n)

    return check


# ------------------------------------------------------- 用例调度

def _extra_for(case):
    """按用例返回追加断言函数 extra(tag, r, fail, n)。"""
    idx = case["idx"]
    if idx == 3:
        return _extra_instruction_check(case)
    if idx == 15:
        return _extra_chat_tool_choice(case)
    if idx == 21:
        return _extra_tool_loop_answer(case)
    if idx == 22:
        return _extra_stream_tool_closed_loop(case)
    if idx == 18:
        return _extra_thinking_disabled_scenes(case)
    table = {
        13: lambda tag, r, fail, n: _kind_json_keys(
            ["title", "author", "summary"])(None, r, fail),
        14: lambda tag, r, fail, n: _kind_json_parse(None, [r], fail),
        24: _kind_business_schema,
        16: lambda tag, r, fail, n: _tool_calls_expect(n, r, fail),
        25: _kind_final_answer_complete,
    }
    return table.get(idx)


def _post_for(case):
    """按用例返回后置断言函数 post(case, results, fail)。"""
    table = {
        4: _kind_token_evidence,
        5: _kind_token_evidence, 6: _kind_token_evidence,
        7: _kind_token_growth,
        19: _kind_finish_length,
        20: _kind_video,
        32: _kind_cache_metering, 34: _kind_cache_metering,
        38: _kind_cache_metering, 40: _kind_cache_metering,
        37: _kind_tool_choice_matrix,
        30: _kind_protocol_compat, 36: _kind_protocol_compat,
        42: _kind_thinking_switch, 45: _kind_thinking_switch,
        43: _kind_thinking_effort, 46: _kind_thinking_effort,
        44: _kind_messages_thinking_align, 47: _kind_responses_thinking_align,
        31: _kind_messages_tool_loop,
        12: _kind_thinking_effort,
    }
    return table.get(case["idx"])


def _run_case(api_client: ModelAPIClient, test_logger, idx: int) -> None:
    _LAST_EXCHANGE.clear()
    _EXCHANGES.clear()
    case = _BY_IDX[idx]
    if idx in _SKIP_IDX:
        pytest.skip(
            f"[{case['title']}] 报告「无逐请求记录」评估条目（结论：通过）"
            f"——无请求体可重放")
    test_logger.info(
        f"=== [{idx:02d}] {case['title']}（{case['pipeline']}；报告结论: "
        f"{case['conclusion_text'] or case['conclusion']}）===")
    started = datetime.now()
    try:
        if idx in (26, 33, 39):
            failures = _kind_cache_ttl(case, api_client, test_logger)
            results = []
        elif idx in (28, 35, 41):
            failures = _kind_cache_ttl_stream(case, api_client, test_logger)
            results = []
        else:
            failures, results = _run_basic(
                api_client, test_logger, case, extra=_extra_for(case))
            post = _post_for(case)
            if post and results:
                post(case, results, failures)
    except Exception as e:  # 引擎异常兜底记失败
        failures = [f"用例执行异常: {e}"]
        results = []
    finished = datetime.now()
    _SHJB_K31_RECORDER.append({
        "idx": idx,
        "endpoint": case.get("endpoint"),
        "title": case["title"],
        "pipeline": case["pipeline"],
        "stream": case.get("stream"),
        "reason": case.get("reason", ""),
        "conclusion": case.get("conclusion", ""),
        "conclusion_text": case.get("conclusion_text", ""),
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "started": started.isoformat(timespec="seconds"),
        "finished": finished.isoformat(timespec="seconds"),
        "req_bodies": case.get("requests") or [],
        "rounds": list(_EXCHANGES),
        "resp_body": _LAST_EXCHANGE.get("resp_body"),
        "status": _LAST_EXCHANGE.get("status"),
        "elapsed": _LAST_EXCHANGE.get("elapsed"),
    })
    if failures:
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"[{idx:02d}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# ------------------------------------------------------- 套件类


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
