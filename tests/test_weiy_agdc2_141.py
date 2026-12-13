"""唯元工单 AGDC2-141 协议工具与缓存 TTL 问题核验套件（25 用例）。

来源：ones工单/唯元/AGDC2-141 下原流水线蓝图（报告 #18757）、
产品经理补充、客户补充截图与《缓存 TTL 实测报告-20261207》。请求
只覆盖 Chat Completions 与 Anthropic Messages；Responses 工具、TTL、
参数校验及流式 TTL 在原报告中通过且客户明确「除 Responses 外」，不
重复扩展。assistant 非空前缀续写与动态 Calculator 502 实测未复现，
按资料建议不纳入；协议兼容与缓存命中率原报告通过，也不纳入。

官方定标（Kimi 官方文档，2026-12-07 调研；Chat 对象 none 行为由
产品经理于 2026-12-13 确认）：
- Messages tool_choice.type 仅 auto/any/none；none 为 200 不调用工具，
  zqx_bogus_choice 与 bogus_choice 均应 400；
- Chat 字符串 "none" 为 200 不调用工具；对象 {"type":"none"} 按 Kimi
  官方行为仍可调用工具，不得按 Messages 语义或非法选择器 400 判定；
- Messages 使用顶层 cache_control（消息体内同名标记官方忽略），Chat
  使用 prompt_cache_options；TTL 仅 5m/1h，Chat mode 仅 implicit；
- 两档缓存相互独立，同档命中、无活动超过 TTL 后过期；Messages 必须有
  usage.cache_creation.ephemeral_5m_input_tokens /
  ephemeral_1h_input_tokens，本档写入>0、另一档=0，响应头同步归档。
  参数校验不绑定具体英文文案，仅要求 HTTP 400 + invalid_request_error +
  对应字段定位；W15 兼容 mode 优先或 TTL 优先两种校验顺序。

用例矩阵（25）：
- W01-W05 工具选择：Messages 非法类型×2、Messages none 不调用、Chat
  对象 none 按官方行为调用工具、Chat 字符串 none 不调用；
- W06-W16 参数校验：Messages 合法 5m/1h、readonly/persistent、
  2h/10m/30M；Chat 合法 implicit+5m、implicit+2h、ephemeral+2h、
  ephemeral+5m（非法 mode）；
- W17-W18 Messages 非流式 5m/1h 写入与同档回读：cache_creation 双字段、
  档位归档、响应体/响应头一致、回读新增命中==写入量；
- W19-W22 Messages/Chat × 5m/1h 流式写入与同档回读：两个写入响应头
  必须存在且为整数（记录响应头总数与官号 21 头截图对照，不硬断言
  环境性头部总数），本档>0、另一档=0，最终 usage 缓存字段齐全；
- W23-W24 Messages/Chat 两档缓存池隔离：5m 写入→1h 不得命中→1h
  同档应命中，再以 1h 写入→5m 不得命中→5m 同档应命中；
- W25 Messages 5m 无活动 390 秒后过期并重新写入（slow_ttl；写入前置
  失败则不等待直接 FAIL，可用 -m "weiy_agdc2_141 and not slow_ttl"
  快速执行其余 24 例）。

缓存命中采用「本次命中−写入时前置命中」扣除模板缓存等公共前缀；
跨档不命中与同档能命中同时成立，避免缓存全坏时误判隔离成功。请求
体套件内自建直发，不经全局采样注入链（同 KT/cyts 口径，无需豁免
登记）；model 环境注入；max_tokens 仅控制输出长度。

报告构造参考 KT（用户确认 2026-12-07）：全轮次录制 _WEIY_RECORDER，
conftest 会话末导出 weiy_records.json（alluredir 同级）并由
base/weiy_agdc2_141_html_report.py 生成 HTML+MD 至
--summary-report-dir。Jenkins：仅 marker 执行（weiy_agdc2_141，不进
SPECIFIC_TEST——用户指定；conftest 默认收集排除，仅显式点名执行）。
"""

import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

# 全量用例录制（报告数据源）：每用例一条（含全轮次 rounds），内存态；
# conftest 在会话末导出 JSON 并生成 HTML/MD 报告。
_WEIY_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""
_CACHE_WAIT_SECONDS = 2
_TTL_EXPIRY_WAIT_SECONDS = 390

_PATHS = {"chat": "/v1/chat/completions",
          "anthropic": "/anthropic/v1/messages"}

_MESSAGES_TOOL = {
    "name": "Calculator",
    "description": "计算四则运算表达式并返回结果",
    "input_schema": {
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
}
_CHAT_TOOL = {
    "type": "function",
    "function": {
        "name": "Calculator",
        "description": "计算四则运算表达式并返回结果",
        "parameters": _MESSAGES_TOOL["input_schema"],
    },
}
_TOOL_PROMPT = "请用 Calculator 计算 12*7+5"


# ---------------------------------------------------------------- 引擎


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    return f"{api_client.api_prefix}/chat/completions"


def _random_prefix() -> str:
    """每次缓存流程独立的 10 位大写随机前缀，避免跨运行缓存污染。"""
    return "".join(chr(65 + b % 26) for b in uuid.uuid4().bytes[:10])


def _cache_content(prefix: str) -> str:
    """约 5K token 量级的稳定长前缀（与原准入缓存探针同形态）。"""
    records = "\n".join(
        f"记录 {i:04d}：仓库资料编号、库存核对和运输检查均已完成。"
        for i in range(320))
    return (f"{prefix}Cache TTL 写入验证。以下是合成测试资料：\n"
            f"{records}\n请只回复 OK。")


def _append_round(endpoint: str, payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    """追加一轮收发录制；报告只保留缓存/追踪头，不落 Cookie 等环境头。"""
    msh_headers = {
        k: v for k, v in (out.get("headers") or {}).items()
        if k.lower().startswith(("msh-", "x-msh-"))
    }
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
            "block_types": out.get("block_types"),
            "tool_calls": out.get("tool_calls"),
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers,
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any], stream: bool = False) -> Dict[str, Any]:
    """发送 Chat/Messages 单请求并聚合非流式或 SSE 响应。

    usage 取最后出现的非空值；Messages 同时保留 message_start 与
    message_delta 的字段，Chat 兼容顶层及 choices[0] 的末帧 usage。
    """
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
        timeout=api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": False, "elapsed": elapsed, "json": None,
        "block_types": [], "tool_calls": [],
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
        out["done"] = resp.status_code == 200
        if endpoint == "anthropic":
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                out["block_types"].append(btype)
                if btype == "text":
                    out["content"] += str(block.get("text") or "")
                elif btype == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
                elif btype == "tool_use":
                    out["tool_calls"].append(block.get("name"))
            out["finish"] = data.get("stop_reason")
        else:
            choices = data.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                out["content"] = str(msg.get("content") or "")
                out["reasoning"] = str(msg.get("reasoning_content") or "")
                for call in msg.get("tool_calls") or []:
                    out["tool_calls"].append(
                        ((call.get("function") or {}).get("name")))
                if out["tool_calls"]:
                    out["block_types"].append("tool_calls")
                out["finish"] = choices[0].get("finish_reason")
        _append_round(endpoint, payload, out)
        return out

    raw_lines: List[str] = []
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
        if endpoint == "anthropic":
            if ftype == "message_start":
                usage = ((frame.get("message") or {}).get("usage")) or {}
                if isinstance(usage, dict):
                    out["usage"].update(usage)
            elif ftype == "content_block_start":
                block = frame.get("content_block") or {}
                btype = block.get("type")
                out["block_types"].append(btype)
                if btype == "tool_use":
                    out["tool_calls"].append(block.get("name"))
            elif ftype == "content_block_delta":
                delta = frame.get("delta") or {}
                dtype = delta.get("type")
                if dtype == "text_delta":
                    out["content"] += str(delta.get("text") or "")
                elif dtype == "thinking_delta":
                    out["reasoning"] += str(delta.get("thinking") or "")
            elif ftype == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
                usage = frame.get("usage")
                if isinstance(usage, dict):
                    out["usage"].update(usage)
            elif ftype == "message_stop":
                out["done"] = True
        else:
            choices = frame.get("choices") or []
            usage = frame.get("usage")
            if not isinstance(usage, dict) and choices:
                usage = choices[0].get("usage")
            if isinstance(usage, dict) and usage:
                out["usage"].update(usage)
            if choices:
                delta = choices[0].get("delta") or {}
                out["content"] += str(delta.get("content") or "")
                out["reasoning"] += str(delta.get("reasoning_content") or "")
                for call in delta.get("tool_calls") or []:
                    name = (call.get("function") or {}).get("name")
                    if name and name not in out["tool_calls"]:
                        out["tool_calls"].append(name)
                if out["tool_calls"] and "tool_calls" not in out["block_types"]:
                    out["block_types"].append("tool_calls")
                if choices[0].get("finish_reason"):
                    out["finish"] = choices[0]["finish_reason"]
    _append_round(endpoint, payload, out)
    return out


def _log_payload(test_logger, case_tag: str, payload: Dict[str, Any],
                 endpoint: str, stream: bool) -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = case_tag
    TestLogger.log_request(
        test_logger, payload.get("messages") or [payload],
        {"endpoint": _PATHS[endpoint], "stream": stream,
         "scene": case_tag})


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for key, value in headers.items():
        if key.lower() == name.lower():
            try:
                return int(str(value).strip())
            except (TypeError, ValueError):
                return None
    return None


def _expect_status(fail: List[str], tag: str, r: Dict[str, Any],
                   expected: int = 200) -> bool:
    if r["status"] != expected:
        fail.append(f"[{tag}] HTTP {r['status']}（应 {expected}），"
                    f"响应: {r['text'][:300]}")
        return False
    return True


def _expect_400(fail: List[str], tag: str, r: Dict[str, Any],
                field: Any, exact: str = "") -> None:
    """400 + invalid_request_error + 字段定位，不绑定具体英文文案。

    多字段场景（如 W15）允许 mode 或 ttl 任一优先校验，但不接受无关 400。
    """
    if not _expect_status(fail, tag, r, 400):
        return
    error = (r.get("json") or {}).get("error")
    if not isinstance(error, dict) or error.get("type") != "invalid_request_error":
        fail.append(f"[{tag}] HTTP 400 但错误类型应为 invalid_request_error，"
                    f"实际={error!r}，响应: {r['text'][:300]}")
        return
    message = error.get("message") or r["text"]
    fields = (field,) if isinstance(field, str) else tuple(field)
    if not any(item in message for item in fields):
        fail.append(f"[{tag}] HTTP 400 但错误信息未定位字段 {fields!r}，"
                    f"响应: {r['text'][:300]}")


def _assert_no_tool(fail: List[str], tag: str, r: Dict[str, Any],
                    endpoint: str) -> None:
    if not _expect_status(fail, tag, r):
        return
    if r["tool_calls"]:
        fail.append(f"[{tag}] tool_choice=none 仍调用工具 "
                    f"{r['tool_calls']!r}（缺陷复现）")
    forbidden = "tool_use" if endpoint == "anthropic" else "tool_calls"
    if r["finish"] == forbidden:
        fail.append(f"[{tag}] tool_choice=none 但 stop/finish={forbidden!r}"
                    f"（应正常文本结束）")


def _assert_chat_calculator(fail: List[str], tag: str,
                            r: Dict[str, Any]) -> None:
    """Chat 对象 none 按官方行为调用 Calculator，并校验工具参数。"""
    if not _expect_status(fail, tag, r):
        return
    if r["finish"] != "tool_calls":
        fail.append(f"[{tag}] Chat 对象 none 应 finish=tool_calls，"
                    f"实际={r['finish']!r}")
    choices = (r.get("json") or {}).get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    calls = message.get("tool_calls") or []
    calculator = next((call for call in calls
                       if (call.get("function") or {}).get("name")
                       == "Calculator"), None)
    if calculator is None:
        fail.append(f"[{tag}] Chat 对象 none 应调用 Calculator，"
                    f"实际 tool_calls={r['tool_calls']!r}")
        return
    raw_args = (calculator.get("function") or {}).get("arguments") or "{}"
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
    except (TypeError, ValueError) as exc:
        fail.append(f"[{tag}] Calculator arguments 非合法 JSON: {exc}")
        return
    if not isinstance(args, dict) or args.get("expression") != "12*7+5":
        fail.append(f"[{tag}] Calculator expression 应为 '12*7+5'，"
                    f"实际 arguments={raw_args!r}")


# ---------------------------------------------------------------- 缓存断言


def _cache_hit(endpoint: str, r: Dict[str, Any], fail: List[str],
               tag: str) -> Optional[int]:
    usage = r["usage"]
    if endpoint == "anthropic":
        value = usage.get("cache_read_input_tokens")
        field = "usage.cache_read_input_tokens"
    else:
        details = usage.get("prompt_tokens_details")
        value = (details or {}).get("cached_tokens") if isinstance(
            details, dict) else None
        field = "usage.prompt_tokens_details.cached_tokens"
    if not isinstance(value, int) or value < 0:
        fail.append(f"[{tag}] {field} 缺失或非非负整数: {value!r}")
        return None
    return value


def _assert_write_headers(fail: List[str], tag: str, r: Dict[str, Any],
                          ttl: str) -> Optional[int]:
    """两个写入头必须同时存在且为整数：本档>0、另一档=0。"""
    other = "1h" if ttl == "5m" else "5m"
    primary_name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
    other_name = f"Msh-Usage-Cache-Write-Tokens-{other}"
    primary = _header_int(r["headers"], primary_name)
    secondary = _header_int(r["headers"], other_name)
    test_line = (f"{primary_name}={primary!r}, {other_name}={secondary!r}")
    if not isinstance(primary, int) or primary <= 0:
        fail.append(f"[{tag}] 流式/非流式响应头 {primary_name} 缺失或非正"
                    f"整数（{test_line}——缺陷复现）")
    if not isinstance(secondary, int) or secondary < 0:
        fail.append(f"[{tag}] 响应头 {other_name} 缺失或非非负整数"
                    f"（{test_line}）")
    elif secondary != 0:
        fail.append(f"[{tag}] {ttl} 写入却归入 {other} 档: {secondary} "
                    f"（应 0——档位归档缺陷复现）")
    return primary if isinstance(primary, int) and primary > 0 else None


def _assert_zero_headers(fail: List[str], tag: str,
                         r: Dict[str, Any]) -> None:
    values = {}
    for ttl in ("5m", "1h"):
        name = f"Msh-Usage-Cache-Write-Tokens-{ttl}"
        value = _header_int(r["headers"], name)
        values[ttl] = value
        if not isinstance(value, int) or value < 0:
            fail.append(f"[{tag}] 回读响应头 {name} 缺失或非非负整数: "
                        f"{value!r}")
    if all(isinstance(v, int) for v in values.values()):
        if values["5m"] != 0 or values["1h"] != 0:
            fail.append(f"[{tag}] 同档回读仍产生写入: {values!r}（应全 0）")


def _message_creation(fail: List[str], tag: str,
                      usage: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    """Messages cache_creation 双字段及总量一致性。"""
    creation = usage.get("cache_creation")
    if not isinstance(creation, dict):
        fail.append(f"[{tag}] 缺 usage.cache_creation 对象（应有 "
                    f"ephemeral_5m/ephemeral_1h 双字段——缺陷复现）")
        return None
    v5 = creation.get("ephemeral_5m_input_tokens")
    v1 = creation.get("ephemeral_1h_input_tokens")
    for name, value in (("ephemeral_5m_input_tokens", v5),
                        ("ephemeral_1h_input_tokens", v1)):
        if not isinstance(value, int) or value < 0:
            fail.append(f"[{tag}] usage.cache_creation.{name} 缺失或非"
                        f"非负整数: {value!r}")
    total = usage.get("cache_creation_input_tokens")
    if not isinstance(total, int):
        fail.append(f"[{tag}] usage.cache_creation_input_tokens 缺失或非"
                    f"整数: {total!r}")
    elif isinstance(v5, int) and isinstance(v1, int) and total != v5 + v1:
        fail.append(f"[{tag}] cache_creation_input_tokens={total} != "
                    f"ephemeral_5m({v5})+ephemeral_1h({v1})")
    if not all(isinstance(v, int) and v >= 0 for v in (v5, v1)):
        return None
    return v5, v1


def _assert_message_write(r: Dict[str, Any], ttl: str, fail: List[str],
                          tag: str) -> Optional[Dict[str, Any]]:
    if not _expect_status(fail, tag, r):
        return None
    before = len(fail)
    values = _message_creation(fail, tag, r["usage"])
    selected = None
    if values is not None:
        v5, v1 = values
        selected, other = ((v5, v1) if ttl == "5m" else (v1, v5))
        if selected <= 0:
            fail.append(f"[{tag}] {ttl} 档写入量={selected}（应 >0——缺陷"
                        f"复现）")
        if other != 0:
            fail.append(f"[{tag}] {ttl} 请求另一档写入量={other}（应 0——"
                        f"归档缺陷复现）")
    header_value = _assert_write_headers(fail, tag, r, ttl)
    if (selected is not None and header_value is not None
            and selected != header_value):
        fail.append(f"[{tag}] 响应体 {ttl} 写入={selected} 与响应头="
                    f"{header_value} 不一致")
    hit = _cache_hit("anthropic", r, fail, tag)
    if len(fail) > before or hit is None or selected is None:
        return None
    return {"write": selected, "pre_hit": hit}


def _assert_chat_write(r: Dict[str, Any], ttl: str, fail: List[str],
                       tag: str) -> Optional[Dict[str, Any]]:
    if not _expect_status(fail, tag, r):
        return None
    before = len(fail)
    details = r["usage"].get("prompt_tokens_details")
    if not isinstance(details, dict):
        fail.append(f"[{tag}] 缺 usage.prompt_tokens_details 缓存明细")
        return None
    write = details.get("cache_write_tokens")
    cached = details.get("cached_tokens")
    if not isinstance(write, int) or write <= 0:
        fail.append(f"[{tag}] cache_write_tokens={write!r}（应 >0——写入"
                    f"计量缺陷复现）")
    if not isinstance(cached, int) or cached < 0:
        fail.append(f"[{tag}] cached_tokens={cached!r}（应为非负整数）")
    header_value = _assert_write_headers(fail, tag, r, ttl)
    if (isinstance(write, int) and write > 0 and header_value is not None
            and write != header_value):
        fail.append(f"[{tag}] 响应体写入={write} 与 {ttl} 响应头="
                    f"{header_value} 不一致")
    if len(fail) > before or not isinstance(cached, int):
        return None
    return {"write": write, "pre_hit": cached}


def _assert_read_zero_body(endpoint: str, r: Dict[str, Any],
                           fail: List[str], tag: str) -> None:
    if endpoint == "anthropic":
        values = _message_creation(fail, tag, r["usage"])
        if values is not None and values != (0, 0):
            fail.append(f"[{tag}] 同档回读仍写入: 5m={values[0]}, "
                        f"1h={values[1]}（应全 0）")
        return
    details = r["usage"].get("prompt_tokens_details")
    write = (details or {}).get("cache_write_tokens") if isinstance(
        details, dict) else None
    if not isinstance(write, int) or write != 0:
        fail.append(f"[{tag}] 同档回读 cache_write_tokens={write!r}（应 0）")


def _assert_same_tier_read(endpoint: str, payload: Dict[str, Any],
                           expected_write: int, pre_hit: int, stream: bool,
                           tag: str, api_client: ModelAPIClient, test_logger,
                           fail: List[str]) -> None:
    r = _cache_request(endpoint, payload["__content"], payload["__ttl"],
                       stream, tag, api_client, test_logger)[1]
    if not _expect_status(fail, tag, r):
        return
    hit = _cache_hit(endpoint, r, fail, tag)
    _assert_read_zero_body(endpoint, r, fail, tag)
    _assert_zero_headers(fail, tag, r)
    if hit is not None:
        new_hit = hit - pre_hit
        test_logger.info(f"[{tag}] 回读命中={hit}，前置命中={pre_hit}，新增"
                         f"命中={new_hit}，写入量={expected_write}")
        if new_hit != expected_write:
            fail.append(f"[{tag}] 回读新增命中 {hit}−{pre_hit}={new_hit} "
                        f"!= 写入量 {expected_write}")


# ---------------------------------------------------------------- 缓存流程


def _cache_payload(endpoint: str, api_client: ModelAPIClient, content: str,
                   ttl: str, stream: bool) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "max_tokens": 32,
        "stream": stream,
        "messages": [{"role": "system", "content": content},
                     {"role": "user", "content": "请只回复 OK"}],
        "__content": content,
        "__ttl": ttl,
    }
    if endpoint == "anthropic":
        payload["cache_control"] = {"type": "ephemeral", "ttl": ttl}
    else:
        payload["prompt_cache_options"] = {"mode": "implicit", "ttl": ttl}
        if stream:
            payload["stream_options"] = {"include_usage": True}
    return payload


def _cache_request(endpoint: str, content: str, ttl: str, stream: bool,
                   tag: str, api_client: ModelAPIClient, test_logger,
                   payload: Optional[Dict[str, Any]] = None
                   ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    request = payload or _cache_payload(endpoint, api_client, content, ttl,
                                        stream)
    # __content/__ttl 仅供套件内流程传递，不进入真实请求体。
    wire = {k: v for k, v in request.items() if not k.startswith("__")}
    _log_payload(test_logger, tag, wire, endpoint, stream)
    return wire, _send(api_client, endpoint, wire, stream)


def _cache_write(endpoint: str, content: str, ttl: str, stream: bool,
                 tag: str, api_client: ModelAPIClient, test_logger,
                 fail: List[str]) -> Optional[Dict[str, Any]]:
    payload, r = _cache_request(endpoint, content, ttl, stream, tag,
                                api_client, test_logger)
    if endpoint == "anthropic":
        result = _assert_message_write(r, ttl, fail, tag)
    else:
        result = _assert_chat_write(r, ttl, fail, tag)
    if result is not None:
        result["payload"] = payload
        result["payload"]["__content"] = content
        result["payload"]["__ttl"] = ttl
    return result


def _do_ttl_pair(endpoint: str, ttl: str, stream: bool, tag: str,
                 api_client: ModelAPIClient, test_logger,
                 fail: List[str]) -> None:
    content = _cache_content(_random_prefix())
    tracker = _cache_write(endpoint, content, ttl, stream, f"{tag} 写入",
                           api_client, test_logger, fail)
    if tracker is None:
        return
    time.sleep(_CACHE_WAIT_SECONDS)
    _assert_same_tier_read(endpoint, tracker["payload"], tracker["write"],
                           tracker["pre_hit"], stream, f"{tag} 同档回读",
                           api_client, test_logger, fail)


def _pool_direction(endpoint: str, write_ttl: str, cross_ttl: str, tag: str,
                    api_client: ModelAPIClient, test_logger,
                    fail: List[str]) -> None:
    """单方向：write_ttl 写入→cross_ttl 不命中→cross_ttl 同档命中。"""
    content = _cache_content(_random_prefix())
    first = _cache_write(endpoint, content, write_ttl, False,
                         f"{tag} {write_ttl}写入", api_client, test_logger,
                         fail)
    if first is None:
        return
    time.sleep(_CACHE_WAIT_SECONDS)
    cross_payload, cross_r = _cache_request(
        endpoint, content, cross_ttl, False, f"{tag} 跨档{cross_ttl}请求",
        api_client, test_logger)
    if endpoint == "anthropic":
        cross = _assert_message_write(cross_r, cross_ttl, fail,
                                      f"{tag} 跨档{cross_ttl}请求")
    else:
        cross = _assert_chat_write(cross_r, cross_ttl, fail,
                                   f"{tag} 跨档{cross_ttl}请求")
    cross_hit = _cache_hit(endpoint, cross_r, fail,
                           f"{tag} 跨档{cross_ttl}请求")
    if cross_hit is not None:
        delta = cross_hit - first["pre_hit"]
        test_logger.info(f"[{tag}] 跨档新增命中={delta}（应 0）")
        if delta != 0:
            fail.append(f"[{tag}] {write_ttl} 写入被 {cross_ttl} 请求命中: "
                        f"新增命中={delta}（两档未隔离——缺陷复现）")
    if cross is None or cross_hit is None:
        return
    time.sleep(_CACHE_WAIT_SECONDS)
    cross["payload"] = cross_payload
    cross["payload"]["__content"] = content
    cross["payload"]["__ttl"] = cross_ttl
    _assert_same_tier_read(endpoint, cross["payload"], cross["write"],
                           cross_hit, False, f"{tag} {cross_ttl}同档回读",
                           api_client, test_logger, fail)


# ---------------------------------------------------------------- 用例基座


def _finish(cid: str, rule: str, title: str, protocol: str, expect: str,
            failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _WEIY_RECORDER.append({
        "cid": cid,
        "rule": rule,
        "title": title,
        "protocol": protocol,
        "path": _PATHS[protocol],
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((x.get("elapsed") or 0) for x in rounds), 2),
    })
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{cid}] {title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


# ---------------------------------------------------------------- 套件类


class TestWeiyAGDC2_141:
    """唯元 AGDC2-141 协议工具与缓存 TTL 问题核验（25 用例）。"""

    def _tool_case(self, api_client, test_logger, cid: str, title: str,
                   protocol: str, choice: Any, expected: Any) -> None:
        fail: List[str] = []
        payload: Dict[str, Any] = {
            "model": api_client.model_name,
            "max_tokens": 256,
            "messages": [{"role": "user", "content": _TOOL_PROMPT}],
            "tools": ([_MESSAGES_TOOL] if protocol == "anthropic"
                      else [_CHAT_TOOL]),
            "tool_choice": choice,
        }
        _log_payload(test_logger, f"{cid} {title}", payload, protocol, False)
        r = _send(api_client, protocol, payload, False)
        test_logger.info(f"[{cid}] HTTP {r['status']}, tool_calls="
                         f"{r['tool_calls']!r}, finish={r['finish']!r}")
        if expected == 400:
            _expect_400(fail, cid, r, "tool_choice")
            expect = "HTTP 400，错误信息定位 tool_choice（非法选择器）"
        elif expected == "tool":
            _assert_chat_calculator(fail, cid, r)
            expect = ("HTTP 200，按 Kimi 官方行为调用 Calculator，"
                      "finish_reason=tool_calls，expression=12*7+5")
        else:
            _assert_no_tool(fail, cid, r, protocol)
            expect = "HTTP 200，不调用工具且正常文本结束"
        _finish(cid, "工具选择", title, protocol, expect, fail, test_logger)

    def _validation_case(self, api_client, test_logger, cid: str, title: str,
                         protocol: str, mode: str, ttl: str, expected: int,
                         field: str = "", exact: str = "") -> None:
        fail: List[str] = []
        payload: Dict[str, Any] = {
            "model": api_client.model_name,
            "max_tokens": 16,
            "messages": [{"role": "user", "content": "请只回复 OK"}],
        }
        if protocol == "anthropic":
            payload["cache_control"] = {"type": mode, "ttl": ttl}
        else:
            payload["prompt_cache_options"] = {"mode": mode, "ttl": ttl}
        _log_payload(test_logger, f"{cid} {title}", payload, protocol, False)
        r = _send(api_client, protocol, payload, False)
        test_logger.info(f"[{cid}] HTTP {r['status']}, 响应截300="
                         f"{r['text'][:300]!r}")
        if expected == 200:
            _expect_status(fail, cid, r)
            expect = "HTTP 200（合法参数正向对照）"
        else:
            _expect_400(fail, cid, r, field, exact)
            expected_label = (" / ".join(field) if not isinstance(field, str)
                              else field)
            expect = f"HTTP 400 + invalid_request_error，错误信息定位 {expected_label}"
        _finish(cid, "TTL/mode/type 参数校验", title, protocol, expect,
                fail, test_logger)

    def _ttl_case(self, api_client, test_logger, cid: str, title: str,
                  protocol: str, ttl: str, stream: bool) -> None:
        fail: List[str] = []
        _do_ttl_pair(protocol, ttl, stream, cid, api_client, test_logger,
                     fail)
        expect = (f"{ttl} 本档写入>0、另一档=0，响应体/响应头计量齐全且一致，"
                  f"同档回读新增命中==写入量")
        _finish(cid, "缓存 TTL 写入与同档回读", title, protocol, expect,
                fail, test_logger)

    def _pool_case(self, api_client, test_logger, cid: str, title: str,
                   protocol: str) -> None:
        fail: List[str] = []
        _pool_direction(protocol, "5m", "1h", f"{cid} 方向一",
                        api_client, test_logger, fail)
        _pool_direction(protocol, "1h", "5m", f"{cid} 方向二",
                        api_client, test_logger, fail)
        _finish(cid, "两档缓存池隔离", title, protocol,
                "5m/1h 跨档不得命中，同档回读应命中（双向）", fail,
                test_logger)

    # ---------------------------------------------------------- 工具选择（5）

    @pytest.mark.weiy_agdc2_141
    def test_01_messages_invalid_tool_choice_zqx(self, api_client,
                                                 test_logger):
        """W01：Messages zqx_bogus_choice 非法 tool_choice.type 应 400。"""
        self._tool_case(api_client, test_logger, "W01",
                        "Messages 非法 tool_choice.type=zqx_bogus_choice",
                        "anthropic", {"type": "zqx_bogus_choice"}, 400)

    @pytest.mark.weiy_agdc2_141
    def test_02_messages_invalid_tool_choice_bogus(self, api_client,
                                                   test_logger):
        """W02：Messages bogus_choice 非法 tool_choice.type 应 400。"""
        self._tool_case(api_client, test_logger, "W02",
                        "Messages 非法 tool_choice.type=bogus_choice",
                        "anthropic", {"type": "bogus_choice"}, 400)

    @pytest.mark.weiy_agdc2_141
    def test_03_messages_tool_choice_none(self, api_client, test_logger):
        """W03：Messages tool_choice.none 应 200 且不调用工具。"""
        self._tool_case(api_client, test_logger, "W03",
                        "Messages tool_choice.none 禁止工具调用",
                        "anthropic", {"type": "none"}, 200)

    @pytest.mark.weiy_agdc2_141
    def test_04_chat_tool_choice_object_none_official(self, api_client,
                                                      test_logger):
        """W04：Chat 对象 {"type":"none"} 按官方行为调用 Calculator。"""
        self._tool_case(api_client, test_logger, "W04",
                        "Chat 对象形式 tool_choice.type=none 官方工具调用行为",
                        "chat", {"type": "none"}, "tool")

    @pytest.mark.weiy_agdc2_141
    def test_05_chat_tool_choice_string_none(self, api_client, test_logger):
        """W05：Chat 字符串 "none" 应 200 且不调用工具。"""
        self._tool_case(api_client, test_logger, "W05",
                        "Chat 字符串 tool_choice=none 禁止工具调用",
                        "chat", "none", 200)

    # ------------------------------------------------------ 参数校验（11）

    @pytest.mark.weiy_agdc2_141
    def test_06_messages_valid_ttl_5m(self, api_client, test_logger):
        """W06：Messages ephemeral+5m 合法对照应 200。"""
        self._validation_case(api_client, test_logger, "W06",
                              "Messages 合法 cache_control ephemeral+5m",
                              "anthropic", "ephemeral", "5m", 200)

    @pytest.mark.weiy_agdc2_141
    def test_07_messages_valid_ttl_1h(self, api_client, test_logger):
        """W07：Messages ephemeral+1h 合法对照应 200。"""
        self._validation_case(api_client, test_logger, "W07",
                              "Messages 合法 cache_control ephemeral+1h",
                              "anthropic", "ephemeral", "1h", 200)

    @pytest.mark.weiy_agdc2_141
    def test_08_messages_invalid_type_readonly(self, api_client, test_logger):
        """W08：readonly 应 400+invalid_request_error，并定位 cache_control.type。"""
        self._validation_case(
            api_client, test_logger, "W08",
            "Messages 非法 cache_control.type=readonly", "anthropic",
            "readonly", "5m", 400, "cache_control.type",
            "cache_control.type: must be ephemeral")

    @pytest.mark.weiy_agdc2_141
    def test_09_messages_invalid_type_persistent(self, api_client,
                                                 test_logger):
        """W09：persistent 非法 type 应 400。"""
        self._validation_case(api_client, test_logger, "W09",
                              "Messages 非法 cache_control.type=persistent",
                              "anthropic", "persistent", "5m", 400,
                              "cache_control.type")

    @pytest.mark.weiy_agdc2_141
    def test_10_messages_invalid_ttl_2h(self, api_client, test_logger):
        """W10：Messages ttl=2h 应 400+invalid_request_error，并定位 cache_control.ttl。"""
        self._validation_case(
            api_client, test_logger, "W10", "Messages 非法 cache_control.ttl=2h",
            "anthropic", "ephemeral", "2h", 400, "cache_control.ttl",
            "cache_control.ttl: must be 5m or 1h")

    @pytest.mark.weiy_agdc2_141
    def test_11_messages_invalid_ttl_10m(self, api_client, test_logger):
        """W11：Messages ttl=10m 非法应 400。"""
        self._validation_case(api_client, test_logger, "W11",
                              "Messages 非法 cache_control.ttl=10m",
                              "anthropic", "ephemeral", "10m", 400,
                              "cache_control.ttl")

    @pytest.mark.weiy_agdc2_141
    def test_12_messages_invalid_ttl_30m_upper(self, api_client, test_logger):
        """W12：Messages ttl=30M 应 400+invalid_request_error，并定位 cache_control.ttl。"""
        self._validation_case(
            api_client, test_logger, "W12", "Messages 非法 cache_control.ttl=30M",
            "anthropic", "ephemeral", "30M", 400, "cache_control.ttl",
            "cache_control.ttl: must be 5m or 1h")

    @pytest.mark.weiy_agdc2_141
    def test_13_chat_valid_implicit_5m(self, api_client, test_logger):
        """W13：Chat implicit+5m 合法对照应 200。"""
        self._validation_case(api_client, test_logger, "W13",
                              "Chat 合法 prompt_cache_options implicit+5m",
                              "chat", "implicit", "5m", 200)

    @pytest.mark.weiy_agdc2_141
    def test_14_chat_invalid_ttl_2h(self, api_client, test_logger):
        """W14：Chat implicit+2h 非法 TTL 应 400。"""
        self._validation_case(api_client, test_logger, "W14",
                              "Chat 非法 prompt_cache_options.ttl=2h",
                              "chat", "implicit", "2h", 400,
                              "prompt_cache_options.ttl")

    @pytest.mark.weiy_agdc2_141
    def test_15_chat_ephemeral_invalid_ttl_2h(self, api_client, test_logger):
        """W15：Chat ephemeral+2h 应 400，兼容 mode/TTL 优先校验顺序。"""
        self._validation_case(api_client, test_logger, "W15",
                              "Chat ephemeral+2h 非法 TTL 优先拒绝",
                              "chat", "ephemeral", "2h", 400,
                              ("prompt_cache_options.mode",
                               "prompt_cache_options.ttl"))

    @pytest.mark.weiy_agdc2_141
    def test_16_chat_invalid_mode_ephemeral(self, api_client, test_logger):
        """W16：Chat ephemeral+5m 非法 mode 应 400。"""
        self._validation_case(api_client, test_logger, "W16",
                              "Chat 非法 prompt_cache_options.mode=ephemeral",
                              "chat", "ephemeral", "5m", 400,
                              "prompt_cache_options.mode")

    # -------------------------------------- Messages 非流式写入/回读（2）

    @pytest.mark.weiy_agdc2_141
    def test_17_messages_nonstream_ttl_5m(self, api_client, test_logger):
        """W17：Messages 非流式 5m 双字段、头归档及同档回读。"""
        self._ttl_case(api_client, test_logger, "W17",
                       "Messages 非流式 5m 缓存写入与同档回读",
                       "anthropic", "5m", False)

    @pytest.mark.weiy_agdc2_141
    def test_18_messages_nonstream_ttl_1h(self, api_client, test_logger):
        """W18：Messages 非流式 1h 双字段、头归档及同档回读。"""
        self._ttl_case(api_client, test_logger, "W18",
                       "Messages 非流式 1h 缓存写入与同档回读",
                       "anthropic", "1h", False)

    # -------------------------------------------- 双协议流式写入/回读（4）

    @pytest.mark.weiy_agdc2_141
    def test_19_messages_stream_ttl_5m(self, api_client, test_logger):
        """W19：Messages 流式 5m 缓存头、双字段及同档回读。"""
        self._ttl_case(api_client, test_logger, "W19",
                       "Messages 流式 5m 缓存头与写入回读",
                       "anthropic", "5m", True)

    @pytest.mark.weiy_agdc2_141
    def test_20_messages_stream_ttl_1h(self, api_client, test_logger):
        """W20：Messages 流式 1h 缓存头、双字段及同档回读。"""
        self._ttl_case(api_client, test_logger, "W20",
                       "Messages 流式 1h 缓存头与写入回读",
                       "anthropic", "1h", True)

    @pytest.mark.weiy_agdc2_141
    def test_21_chat_stream_ttl_5m(self, api_client, test_logger):
        """W21：Chat 流式 5m 缓存头、最终 usage 及同档回读。"""
        self._ttl_case(api_client, test_logger, "W21",
                       "Chat 流式 5m 缓存头与写入回读", "chat", "5m", True)

    @pytest.mark.weiy_agdc2_141
    def test_22_chat_stream_ttl_1h(self, api_client, test_logger):
        """W22：Chat 流式 1h 缓存头、最终 usage 及同档回读。"""
        self._ttl_case(api_client, test_logger, "W22",
                       "Chat 流式 1h 缓存头与写入回读", "chat", "1h", True)

    # ------------------------------------------------------ 档位隔离（2）

    @pytest.mark.weiy_agdc2_141
    def test_23_messages_cache_pool_isolated(self, api_client, test_logger):
        """W23：Messages 5m/1h 双向跨档不命中、同档命中。"""
        self._pool_case(api_client, test_logger, "W23",
                        "Messages 5m/1h 两档缓存池独立", "anthropic")

    @pytest.mark.weiy_agdc2_141
    def test_24_chat_cache_pool_isolated(self, api_client, test_logger):
        """W24：Chat 5m/1h 双向跨档不命中、同档命中。"""
        self._pool_case(api_client, test_logger, "W24",
                        "Chat 5m/1h 两档缓存池独立", "chat")

    # ------------------------------------------------------ TTL 过期（1）

    @pytest.mark.weiy_agdc2_141
    @pytest.mark.slow_ttl
    def test_25_messages_ttl_5m_expiry(self, api_client, test_logger):
        """W25：Messages 5m 无活动 390 秒后不得继续命中并应重新写入。"""
        fail: List[str] = []
        content = _cache_content(_random_prefix())
        tracker = _cache_write("anthropic", content, "5m", False,
                               "W25 5m冷写入", api_client, test_logger, fail)
        if tracker is not None:
            test_logger.info("W25 写入前置通过，无活动等待 %s 秒验证 TTL 过期",
                             _TTL_EXPIRY_WAIT_SECONDS)
            time.sleep(_TTL_EXPIRY_WAIT_SECONDS)
            _, r = _cache_request("anthropic", content, "5m", False,
                                  "W25 390秒后回读", api_client, test_logger)
            result = _assert_message_write(r, "5m", fail, "W25 过期后重写")
            hit = _cache_hit("anthropic", r, fail, "W25 390秒后回读")
            if hit is not None:
                new_hit = hit - tracker["pre_hit"]
                test_logger.info(f"[W25] 过期后新增命中={new_hit}（应 ≤0），"
                                 f"重写结果={result!r}")
                if new_hit > 0:
                    fail.append(f"[W25] 5m 缓存无活动 390 秒后仍命中: 新增"
                                f"命中={new_hit}（TTL 未生效——缺陷复现）")
        _finish("W25", "TTL 真实过期", "Messages 5m 无活动 390 秒后过期",
                "anthropic", "旧 5m 缓存不得继续命中，且应产生新的 5m 写入",
                fail, test_logger)
