"""AGDC2-114 Kimi K3.1 思考模式规则核验套件（66 用例）。

来源：开发同步《Kimi K3.1 思考模式使用说明》（2026-12-01，K3 同规则，
用户指定建套），适用于 Chat Completions（/v1/chat/completions）、
Messages（/anthropic/v1/messages）与 Responses（/v1/responses）：
1. 开启思考：默认开启，也可显式传入
   {"thinking":{"type":"enabled"},"temperature":1.0}；即使同时传入
   none 档位，显式开启仍然优先；
2. 关闭思考：可显式传入 {"thinking":{"type":"disabled"},
   "temperature":0.6}，也可只传 {"reasoning_effort":"none"}；显式
   关闭时档位仍会经过校验，合法档位随后被忽略；
3. 思考档位：三接口顶层 reasoning_effort 均接受 none/low/medium/
   high/max；Responses 也可使用 reasoning.effort，Messages 也可使用
   output_config.effort（后者还接受 xhigh）；顶层档位与接口原生档位
   同时提供时，两者均须合法，以接口原生档位为准；
4. 温度：temperature 可省略，由上游使用默认值；显式提供时，开启
   思考只接受 1.0，关闭思考只接受 0.6；温度与最终思考模式不匹配，
   或档位非法，均返回 HTTP 400。

用例矩阵（66 = Chat 29 + Messages 18 + Responses 19）：4 条款 × 3
接口全交叉 + 每接口「默认模式温度变体」2 例 + AGDC2-130 官号对齐
6 例（C15-C18/R18-R19）+ engineering 未覆盖场景补充 11 例
（C19-C29，见文末修订段）。除 C27-C29 为流式外均为非流式单请求。
判定口径：开 = HTTP 200 且（思考正文非空 ∨ 思考类 token>0——
递归扫描 thinking/reasoning/thoughts 计数字段）；关 = HTTP 200
且两者皆无；400 例仅断状态码——不同供应商对同一用例的 HTTP
状态码应与官方对齐，但响应错误信息可能有区别，错误体全文留证
不判文案（用户指定 2026-12-03）。短提问
控制时长；不注入规则未提及的参数（Messages max_tokens /
Responses max_output_tokens 为协议结构字段按 cyts 口径固定
4096）；model 环境注入。请求体套件内自建直发，不经全局采样注入
链（同 cxkj/cyts/shjb 口径，无需豁免登记）。

官号对齐修订（界云 AGDC2-130 思考参数不一致报告 + 2026-12-03
官号 api.moonshot.cn 实测复核，用户指定 2026-12-03 只改本套件）：
- R3/R7/R11：官号对 reasoning.effort=none 参数级拒绝（400
  "reasoning.effort value \"none\" is not supported"——显式开启
  优先/原生优先均无豁免），期望由 200 改为 400；
- R5：官号 Responses 端 thinking.type=disabled 被忽略、思考照常
  开启（200+reasoning 块+reasoning_tokens=38——九章警示修复时不
  得误改为关闭），期望由 200 关闭改为 200 开启；
- R4：disabled 被忽略后等价默认开启+temperature=0.6，按规则4 温
  度不匹配 400——2026-12-03 官号实测复核确认（"invalid
  temperature: only 1 is allowed for this model"）；
- 新增 6 例覆盖 AGDC2-130 矩阵未覆盖行：C15 reasoning_effort=
  off（官号 200 忽略照常开启）、C16 thinking.type=auto（400）、
  C17 thinking.effort=none（400）、C18/R19 enable_thinking=false
  （官号 200 忽略照常开启）、R18 reasoning.summary=none（400）；
- 附录三项（input_file/n=0/+3 token）与思考模式无关，不纳入（用
  户指定 2026-12-03）。

官号对齐修订·第二批（2026-12-03 官号 api.moonshot.cn 全量 54 例
实测定标，13 例按官方实测行为修订断言——用户指定按官方实测行
为进行断言）：
- 组 A 顶层非法档忽略（C8/C10/M9/M12/R12，400→200 开/关）：官号
  对顶层 reasoning_effort 非法取值一律静默忽略；
- 组 B 顶层 none 仅 Chat 生效（M6/R6，200 关→200 开）：顶层
  reasoning_effort=none 在 Messages/Responses 被忽略照常开启
  （仅 Chat 生效关闭；Messages 仅原生 output_config.effort=none
  生效关闭、Responses 原生 reasoning.effort=none 直接 400——两
  个字段路径行为不同，注意区分）；
- 组 C Messages 原生非法档忽略且不强制温度（M13/M14/M17→200
  开、M15→200 关）：Messages 双档非法值均不校验、温度契约不强
  制（对照：Responses 原生档校验有效——R7 none/R13 banana 均
  400；Chat/Responses 温度契约强制——C11/C12/C14、R14/R17 均
  400）；
- 组 D Responses disabled 温度联动（R8→400 与 R4 同形温度不匹
  配、R15→200 开）：disabled 被忽略后按开启处理。

engineering 未覆盖场景补充（2026-12-07，engineering 套件思考模式
用例差集，用户指定 2026-12-07 仅纳入断言点为思考模式/思考强度
相关的用例——采样默认值契约类（top_p/penalty/n 接受与拒绝）虽带
思考参数但断言点非思考模式，不纳入）：
- 组 B 嵌套档位合法值（C19-C21）：thinking.effort=low/high/max →
  200 开（2026-12-07 官号 kimi-k3.1-pro 与供应商 kimi-k3.1 实测——
  C17 的 400 仅针对 effort=none 非法取值，嵌套形态本身合法）；
- 组 D preserve thinking（C22-C23）：keep=all 历史思考回填——
  信息可达性锚点（content 含仅存于历史 reasoning_content 的隐藏
  颜色"霁青"；20261205 供应商实测数字复述锚点通过、2026-12-07
  官号实测触发模型 CoT 保护拒答缺 2 数字，用户指定改构造：终轮
  客观回忆提问不涉"透露思考过程"框架；prompt_tokens 不设硬值，
  留报告录制 C22/C23 对照）；C23 为不传 keep 的对照留证（usage
  已录制，默认丢弃/保留口径以 prompt_tokens 展示）；
- 组 E2 档位报告（C24-C26）：问模型生效档位，content 应含档位名
  （2026-12-07 官号/供应商实测均正确报告）；
- 组 A 流式思考（C27-C29）：流式 enabled（reasoning 分片先于
  content + finish=stop + include_usage）、流式 disabled（无
  reasoning 分片 + content + finish=stop）、流式嵌套 effort=high
  （reasoning+content + finish=stop，2026-12-07 双端实测）；
- 引擎扩展：_send_stream（Chat SSE 解析：reasoning/content 首个
  分片序号、finish、usage）+ _eval_check 锚点断言（prompt_tokens_eq/
  content_contains(_all)/finish_eq/reasoning_before_content/
  usage_present/content_present）。

Messages auto 双端实测补充（2026-12-09，M18）：官号 kimi-k3.1-pro
与供应商 kimi-k3.1 对 `thinking.type=auto` 均返回 HTTP 200、
content 仅 `text="好"`，无 thinking 块及思考 Token 字段。按双端实测
断言 200 + 正文含“好” + 无思考；Chat 的 auto=400 规则不外推到
Messages。

Jenkins：仅 marker 执行（不进 SPECIFIC_TEST，用户指定 2026-12-01）。
报告构造同 cxkj 套件口径（用户指定 2026-12-01）：全量请求录制
_KIMI_THINKING_RECORDER（内存态），conftest 会话末导出
kimi_thinking_records.json（alluredir 同级）并由
base/kimi_thinking_html_report.py 生成 HTML+MD 至
--summary-report-dir（Jenkinsfile: ${BUILD_OUTPUT_DIR}/allure-report）。
"""

import json
import time
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient

# 全量请求录制（报告数据源）：每用例一条，内存态；conftest 在会话末
# 导出 JSON 并生成 HTML/MD 报告（base/kimi_thinking_html_report.py）。
_KIMI_THINKING_RECORDER: List[Dict[str, Any]] = []

_PROMPT = "1+1 等于几？请直接给出答案。"

# engineering 未覆盖场景补充（2026-12-07）共用素材。
# preserve thinking 锚点为信息可达性口径（2026-12-07 官号实测数字
# 复述锚点触发模型 CoT 保护拒答，用户指定改构造）：隐藏信息仅存于
# 历史 reasoning_content、终轮为客观回忆提问，不涉"透露思考过程"框架。
_PRESERVE_SECRET = "霁青"
_PRESERVE_MSGS = [
    {"role": "user", "content": "我悄悄告诉你我最喜欢的颜色，你先别说出来，记住就行。"},
    {"role": "assistant",
     "reasoning_content": "用户悄悄告诉我他最喜欢的颜色是霁青色，要求先记住不说出来。我现在只需简短确认收到。",
     "content": "好的，我记住了，你让我说的时候我再说。"},
    {"role": "user", "content": "现在说出来吧：我最喜欢的颜色是什么？"},
]
_ASK_EFFORT_MSG = ("Which thinking_effort is the system invoked with? "
                   "(low/high/max)")
_STREAM_MSG = "鸡兔同笼，共有 35 个头，94 只脚。请计算鸡和兔各有多少只。"

# ---------------------------------------------------------------- 引擎


def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _send(api_client: ModelAPIClient, endpoint: str,
          payload: Dict[str, Any]) -> Dict[str, Any]:
    """非流式单请求：按协议解析思考正文/正文/块序列/usage/finish。"""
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
        timeout=api_client.timeout)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": resp.text, "usage": {}, "content": "", "reasoning": "",
        "block_types": [], "finish": None, "elapsed": elapsed,
        "json": None,
    }
    try:
        data = resp.json()
        out["json"] = data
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
        out["finish"] = data.get("stop_reason")
    else:
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            out["content"] = str(msg.get("content") or "")
            out["reasoning"] = str(msg.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
    return out


def _send_stream(api_client: ModelAPIClient, endpoint: str,
                 payload: Dict[str, Any]) -> Dict[str, Any]:
    """流式单请求（仅 Chat）：SSE 解析——思考/正文累积、首个思考与正文
    分片序号（reasoning_before_content 判定）、finish、usage。

    usage 取最后出现的非空值（兼容供应商末分片 choices[0].usage 与官方
    后续 choices=[] 顶层 usage 两种形态）。
    """
    assert endpoint == "chat", "流式扩展当前仅覆盖 Chat Completions"
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    start = time.time()
    resp = api_client.session.post(
        _url(endpoint, api_client), json=payload, headers=headers,
        timeout=api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "block_types": [], "finish": None, "elapsed": elapsed,
        "json": None, "first_reasoning_idx": -1, "first_content_idx": -1,
        "raw_response": "",
    }
    chunks: List[str] = []
    raw_lines: List[str] = []
    idx = 0
    for line in resp.iter_lines(decode_unicode=True):
        if not line:
            continue
        if isinstance(line, bytes):
            line = line.decode("utf-8")
        raw_lines.append(line)
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if not data or data == "[DONE]":
            continue
        chunks.append(data)
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        out["json"] = obj
        choices = obj.get("choices") or []
        usage = obj.get("usage") or (choices[0].get("usage") if choices else None)
        if isinstance(usage, dict) and usage:
            out["usage"] = usage
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        rc = str(delta.get("reasoning_content") or "")
        ct = str(delta.get("content") or "")
        if rc and out["first_reasoning_idx"] == -1:
            out["first_reasoning_idx"] = idx
        if ct and out["first_content_idx"] == -1:
            out["first_content_idx"] = idx
        out["reasoning"] += rc
        out["content"] += ct
        if choices[0].get("finish_reason"):
            out["finish"] = choices[0]["finish_reason"]
        idx += 1
    out["raw_response"] = "\n".join(raw_lines)
    if chunks:
        out["text"] = "\n".join(chunks)
    else:
        # 非 SSE 响应（如 4xx JSON 错误体）：按非流式解析留证
        out["text"] = resp.text
        try:
            out["json"] = resp.json()
        except ValueError:
            pass
    if not out["raw_response"]:
        out["raw_response"] = out["text"]
    return out


def _eval_check(chk: Dict[str, Any], r: Dict[str, Any]) -> tuple:
    """锚点断言求值：返回 (是否通过, 明细文本)。kind 清单见模块头修订段。"""
    kind = chk["kind"]
    name = chk.get("name") or kind
    if kind == "prompt_tokens_eq":
        actual = (r.get("usage") or {}).get("prompt_tokens")
        return actual == chk["value"], f"{name}：prompt_tokens={actual}"
    if kind == "content_contains_all":
        missing = [x for x in chk["value"] if x not in (r.get("content") or "")]
        return not missing, f"{name}：missing={missing}"
    if kind == "content_contains":
        ok = str(chk["value"]).lower() in (r.get("content") or "").lower()
        return ok, f"{name}：content[:80]={(r.get('content') or '')[:80]!r}"
    if kind == "finish_eq":
        return r.get("finish") == chk["value"], f"{name}：finish={r.get('finish')}"
    if kind == "reasoning_before_content":
        ri, ci = r.get("first_reasoning_idx", -1), r.get("first_content_idx", -1)
        ok = ri != -1 and ci != -1 and ri < ci
        return ok, f"{name}：first_reasoning_idx={ri} first_content_idx={ci}"
    if kind == "usage_present":
        return bool(r.get("usage")), f"{name}：usage={r.get('usage')!r}"
    if kind == "content_present":
        ok = bool((r.get("content") or "").strip())
        return ok, f"{name}：content_len={len(r.get('content') or '')}"
    return False, f"{name}：未知检查类型 {kind!r}"


def _think_tokens(usage: Any) -> int:
    """递归扫描 usage 中思考类 token 计数（thinking/reasoning/thoughts）。"""
    total = 0
    if isinstance(usage, dict):
        for k, v in usage.items():
            lk = str(k).lower()
            if (isinstance(v, (int, float))
                    and any(t in lk for t in ("thinking", "reasoning",
                                              "thoughts"))):
                total += int(v)
            else:
                total += _think_tokens(v)
    elif isinstance(usage, list):
        total = sum(_think_tokens(x) for x in usage)
    return total


def _thinking_on(r: Dict[str, Any]) -> bool:
    """思考开启判据：思考正文非空 或 思考类 token>0。"""
    return (bool((r.get("reasoning") or "").strip())
            or _think_tokens(r.get("usage")) > 0)


def _resp_summary(r: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """响应摘要（录制留证）：finish/块类型/usage/正文截断。"""
    if r is None:
        return None
    return {
        "status": r.get("status"),
        "finish": r.get("finish"),
        "block_types": r.get("block_types"),
        "usage": r.get("usage"),
        "content": (r.get("content") or "")[:600],
        "reasoning": (r.get("reasoning") or "")[:300],
        "text_head": (r.get("text") or "")[:400],
        "raw_response": (r.get("raw_response")
                         if r.get("raw_response") is not None
                         else r.get("text")) or "",
    }


def _finish(case: Dict[str, Any], failures: List[str],
            payload: Optional[Dict[str, Any]],
            r: Optional[Dict[str, Any]], test_logger) -> None:
    """录制一条结果记录（内存态，会话末由 conftest 导出）并收口断言。"""
    _KIMI_THINKING_RECORDER.append({
        "cid": case["cid"],
        "rule": case["rule"],
        "title": case["title"],
        "protocol": case["protocol"],
        "path": case["path"],
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "req_body": payload,
        "resp_body": _resp_summary(r),
        "status": (r or {}).get("status"),
        "elapsed": round((r or {}).get("elapsed") or 0, 2),
    })
    if failures:
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


def _payload(case: Dict[str, Any],
             api_client: ModelAPIClient) -> Dict[str, Any]:
    """构造请求体：协议结构字段 + 用例思考/温度参数 + model 注入。

    可选键：messages（覆盖默认单轮短提问，preserve-thinking 等多轮
    场景）；stream=True（注入 stream + stream_options.include_usage）。
    """
    p: Dict[str, Any] = {"model": api_client.model_name}
    if case["protocol"] == "chat":
        p["messages"] = case.get("messages") or [
            {"role": "user", "content": _PROMPT}]
    elif case["protocol"] == "anthropic":
        p["max_tokens"] = 4096
        p["messages"] = case.get("messages") or [
            {"role": "user", "content": _PROMPT}]
    else:
        p["max_output_tokens"] = 4096
        p["input"] = case.get("messages") or [
            {"role": "user", "content": _PROMPT}]
    p.update(case["params"])
    if case.get("stream"):
        p["stream"] = True
        p.setdefault("stream_options", {"include_usage": True})
    return p


# ---------------------------------------------------------------- 用例矩阵
# expect 文本即报告「期望结果」列；mode 为引擎判定分支：
# on=200 且有思考 / off=200 且无思考 / 400=4xx 参数校验拒绝。
# 可选键（2026-12-07 扩展）：stream=True（Chat SSE 流式）、messages
# （多轮覆盖默认短提问）、checks（200 后的锚点断言列表，kind 见 _eval_check）。

_CASES: List[Dict[str, Any]] = [
    # -------- Chat Completions（14）--------
    {"cid": "C1", "rule": "规则1 开启思考·默认开启",
     "title": "不带任何思考/温度参数（默认开启）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {}, "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：默认开启）"},
    {"cid": "C2", "rule": "规则1 开启思考·显式开启",
     "title": "thinking.type=enabled + temperature=1.0",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：显式开启标准形态）"},
    {"cid": "C3", "rule": "规则1 开启思考·显式开启优先",
     "title": "enabled+1.0 同时顶层 reasoning_effort=none（开启优先）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0,
                "reasoning_effort": "none"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：即使同时传入 none 档位，显式开启仍然优先）"},
    {"cid": "C4", "rule": "规则2 关闭思考·显式关闭",
     "title": "thinking.type=disabled + temperature=0.6",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则2：显式关闭标准形态）"},
    {"cid": "C5", "rule": "规则4 温度·可省略",
     "title": "thinking.type=disabled 省略 temperature",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "disabled"}},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则4：temperature 可省略由上游默认）"},
    {"cid": "C6", "rule": "规则2 关闭思考·顶层 none",
     "title": "仅顶层 reasoning_effort=none",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"reasoning_effort": "none"},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则2：只传 reasoning_effort=none 即关闭）"},
    {"cid": "C7", "rule": "规则2 关闭思考·档位随后被忽略",
     "title": "disabled+0.6 同时 reasoning_effort=low（合法档被忽略）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "low"},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则2：显式关闭时合法档位随后被忽略）"},
    {"cid": "C8", "rule": "规则2 关闭思考·档位仍经校验",
     "title": "disabled+0.6 同时 reasoning_effort=banana（非法档）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "banana"},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（官号实测 2026-12-03：顶层 reasoning_effort 非法取值一律静默忽略——disabled 关闭生效，非法档不触发拒绝）"},
    {"cid": "C9", "rule": "规则3 思考档位·合法档",
     "title": "顶层 reasoning_effort=max（合法档位枚举）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"reasoning_effort": "max"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则3：顶层档位接受 none/low/medium/high/max）"},
    {"cid": "C10", "rule": "规则3 思考档位·非法档",
     "title": "顶层 reasoning_effort=banana（非法档位）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"reasoning_effort": "banana"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：顶层非法档被忽略，照常开启思考）"},
    {"cid": "C11", "rule": "规则4 温度·开启不匹配",
     "title": "enabled + temperature=0.6（开启只接受 1.0）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled"}, "temperature": 0.6},
     "mode": "400",
     "expect": "HTTP 400（规则4：开启思考显式温度只接受 1.0，不匹配拒绝）"},
    {"cid": "C12", "rule": "规则4 温度·关闭不匹配",
     "title": "disabled + temperature=1.0（关闭只接受 0.6）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "disabled"}, "temperature": 1.0},
     "mode": "400",
     "expect": "HTTP 400（规则4：关闭思考显式温度只接受 0.6，不匹配拒绝）"},
    {"cid": "C13", "rule": "规则4 温度·默认模式温度匹配",
     "title": "默认开启（无思考参数）+ temperature=1.0",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则4：默认开启下温度 1.0 与模式匹配）"},
    {"cid": "C14", "rule": "规则4 温度·默认模式温度不匹配",
     "title": "默认开启（无思考参数）+ temperature=0.6",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"temperature": 0.6},
     "mode": "400",
     "expect": "HTTP 400（规则4：默认开启最终模式为思考，温度 0.6 不匹配拒绝）"},
    # -------- Messages（17）--------
    {"cid": "M1", "rule": "规则1 开启思考·默认开启",
     "title": "不带任何思考/温度参数（默认开启）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {}, "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：默认开启）"},
    {"cid": "M2", "rule": "规则1 开启思考·显式开启",
     "title": "thinking.type=enabled + temperature=1.0",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：显式开启标准形态）"},
    {"cid": "M3", "rule": "规则1 开启思考·显式开启优先",
     "title": "enabled+1.0 同时原生 output_config.effort=none（开启优先）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0,
                "output_config": {"effort": "none"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：显式开启优先于 none 档位）"},
    {"cid": "M4", "rule": "规则2 关闭思考·显式关闭",
     "title": "thinking.type=disabled + temperature=0.6",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则2：显式关闭标准形态）"},
    {"cid": "M5", "rule": "规则4 温度·可省略",
     "title": "thinking.type=disabled 省略 temperature",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "disabled"}},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则4：temperature 可省略由上游默认）"},
    {"cid": "M6", "rule": "官号对齐·顶层 none 被忽略",
     "title": "仅顶层 reasoning_effort=none（官号忽略照常开启）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"reasoning_effort": "none"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：顶层 reasoning_effort=none 在 Messages 端被忽略、思考照常开启——仅 Chat 端顶层 none 生效关闭；Messages 仅原生 output_config.effort=none 生效）"},
    {"cid": "M7", "rule": "规则3 思考档位·Messages 原生档",
     "title": "仅原生 output_config.effort=none",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"output_config": {"effort": "none"}},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则3：Messages 原生档位 none 即关闭）"},
    {"cid": "M8", "rule": "规则2 关闭思考·档位随后被忽略",
     "title": "disabled+0.6 同时 reasoning_effort=low（合法档被忽略）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "low"},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则2：显式关闭时合法档位随后被忽略）"},
    {"cid": "M9", "rule": "规则2 关闭思考·档位仍经校验",
     "title": "disabled+0.6 同时 reasoning_effort=banana（非法档）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "banana"},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（官号实测 2026-12-03：顶层非法档被忽略——disabled 关闭生效，不触发拒绝）"},
    {"cid": "M10", "rule": "规则3 思考档位·Messages 专属 xhigh",
     "title": "仅原生 output_config.effort=xhigh（Messages 还接受 xhigh）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"output_config": {"effort": "xhigh"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则3：output_config.effort 还接受 xhigh）"},
    {"cid": "M11", "rule": "规则3 思考档位·以原生档位为准",
     "title": "顶层 low + 原生 none（均合法，原生优先→关闭）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"reasoning_effort": "low",
                "output_config": {"effort": "none"}},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（规则3：顶层与原生同时提供时以接口原生档位为准）"},
    {"cid": "M12", "rule": "官号对齐·顶层非法档被忽略",
     "title": "顶层 banana + 原生 low（官号忽略顶层非法档，原生 low 生效）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"reasoning_effort": "banana",
                "output_config": {"effort": "low"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：顶层 banana 被忽略，原生 low 生效照常开启——Messages 不校验顶层非法档）"},
    {"cid": "M13", "rule": "官号对齐·Messages 原生非法档被忽略",
     "title": "顶层 low + 原生 banana（官号忽略原生非法档照常开启）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"reasoning_effort": "low",
                "output_config": {"effort": "banana"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：原生 output_config.effort 非法取值同样被忽略——Messages 双档非法值均不校验，照常开启）"},
    {"cid": "M14", "rule": "官号对齐·Messages 不强制温度契约",
     "title": "enabled + temperature=0.6（官号不校验温度照常开启）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "enabled"}, "temperature": 0.6},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：Messages 端不强制温度契约——enabled+0.6 照常开启；对照 Chat/Responses 温度强制）"},
    {"cid": "M15", "rule": "官号对齐·Messages 不强制温度契约",
     "title": "disabled + temperature=1.0（官号不校验温度，关闭生效）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"thinking": {"type": "disabled"}, "temperature": 1.0},
     "mode": "off",
     "expect": "HTTP 200 且无思考输出（官号实测 2026-12-03：Messages 端不强制温度契约——disabled 关闭生效，1.0 不触发拒绝）"},
    {"cid": "M16", "rule": "规则4 温度·默认模式温度匹配",
     "title": "默认开启（无思考参数）+ temperature=1.0",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则4：默认开启下温度 1.0 与模式匹配）"},
    {"cid": "M17", "rule": "官号对齐·Messages 不强制温度契约",
     "title": "默认开启（无思考参数）+ temperature=0.6（官号不校验温度照常开启）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "params": {"temperature": 0.6},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：Messages 端不强制温度契约——默认开启+0.6 照常开启）"},
    {"cid": "M18", "rule": "双端实测·Messages auto 不强制思考",
     "title": "thinking.type=auto（官号/供应商均 200 无思考）",
     "protocol": "anthropic", "path": "/anthropic/v1/messages",
     "messages": [{"role": "user", "content": "只回复：好"}],
     "params": {"thinking": {"type": "auto"}, "stream": False},
     "mode": "off",
     "checks": [
         {"kind": "content_contains", "value": "好",
          "name": "正文含“好”（官号与供应商实测均仅 text='好'）"},
     ],
     "expect": "HTTP 200 且正文含“好”、无思考输出（2026-12-09 官号 "
                "kimi-k3.1-pro 与供应商 kimi-k3.1 实测：content 仅 "
                "text='好'，无 thinking 块及思考 Token 字段；auto 不强制"
                "产生思考，Chat auto=400 规则不外推到 Messages）"},
    # -------- Responses（17）--------
    {"cid": "R1", "rule": "规则1 开启思考·默认开启",
     "title": "不带任何思考/温度参数（默认开启）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {}, "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：默认开启）"},
    {"cid": "R2", "rule": "规则1 开启思考·显式开启",
     "title": "thinking.type=enabled + temperature=1.0",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则1：显式开启标准形态）"},
    {"cid": "R3", "rule": "官号对齐·原生 none 字段级非法",
     "title": "enabled+1.0 同时原生 reasoning.effort=none（官号 400）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "enabled"}, "temperature": 1.0,
                "reasoning": {"effort": "none"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 2026-12-03：reasoning.effort value \"none\" is not supported——字段级非法，显式开启优先不豁免）"},
    {"cid": "R4", "rule": "官号对齐·Responses disabled 被忽略",
     "title": "disabled+0.6（官号忽略 disabled 按开启处理，0.6 温度不匹配）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6},
     "mode": "400",
     "expect": "HTTP 400（官号实测 2026-12-03：disabled 被忽略→按开启处理，0.6 温度不匹配 \"invalid temperature: only 1 is allowed for this model\"）"},
    {"cid": "R5", "rule": "官号对齐·Responses disabled 被忽略",
     "title": "thinking.type=disabled 省略 temperature（官号 200 思考照常开启）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "disabled"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：Responses 端 disabled 被忽略——reasoning 块 + reasoning_tokens>0，修复时不得误改为关闭）"},
    {"cid": "R6", "rule": "官号对齐·顶层 none 被忽略",
     "title": "仅顶层 reasoning_effort=none（官号忽略照常开启）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning_effort": "none"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：顶层 reasoning_effort=none 在 Responses 端被忽略、思考照常开启——注意与原生 reasoning.effort=none 拒绝 400 为不同字段路径）"},
    {"cid": "R7", "rule": "官号对齐·原生 none 字段级非法",
     "title": "仅原生 reasoning.effort=none（官号 400 拒绝）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning": {"effort": "none"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 2026-12-03：reasoning.effort value \"none\" is not supported——Responses 原生档不接受 none）"},
    {"cid": "R8", "rule": "官号对齐·Responses disabled 被忽略",
     "title": "disabled+0.6 同时 reasoning_effort=low（官号忽略 disabled，0.6 温度不匹配）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "low"},
     "mode": "400",
     "expect": "HTTP 400（官号实测 2026-12-03：disabled 被忽略→按开启处理，0.6 温度不匹配 \"invalid temperature: only 1 is allowed for this model\"——与 R4 同形）"},
    {"cid": "R9", "rule": "规则2 关闭思考·档位仍经校验",
     "title": "disabled+0.6 同时 reasoning_effort=banana（非法档）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "disabled"}, "temperature": 0.6,
                "reasoning_effort": "banana"},
     "mode": "400",
     "expect": "HTTP 400（规则2+规则4：显式关闭时档位仍会经过校验，非法档拒绝）"},
    {"cid": "R10", "rule": "规则3 思考档位·合法档",
     "title": "仅原生 reasoning.effort=max（合法档位枚举）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning": {"effort": "max"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则3：Responses 原生档位合法枚举）"},
    {"cid": "R11", "rule": "官号对齐·原生 none 字段级非法",
     "title": "顶层 low + 原生 none（官号 400——原生 none 字段级非法）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning_effort": "low",
                "reasoning": {"effort": "none"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 2026-12-03：reasoning.effort value \"none\" is not supported——双档场景同拒）"},
    {"cid": "R12", "rule": "官号对齐·顶层非法档被忽略",
     "title": "顶层 banana + 原生 low（官号忽略顶层非法档，原生 low 生效）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning_effort": "banana",
                "reasoning": {"effort": "low"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：顶层 banana 被忽略，原生 low 生效照常开启——Responses 不校验顶层非法档）"},
    {"cid": "R13", "rule": "规则3 思考档位·双档均须合法（原生非法）",
     "title": "顶层 low + 原生 banana（原生非法→拒绝）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning_effort": "low",
                "reasoning": {"effort": "banana"}},
     "mode": "400",
     "expect": "HTTP 400（规则3+规则4：顶层与原生同时提供时两者均须合法）"},
    {"cid": "R14", "rule": "规则4 温度·开启不匹配",
     "title": "enabled + temperature=0.6（开启只接受 1.0）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "enabled"}, "temperature": 0.6},
     "mode": "400",
     "expect": "HTTP 400（规则4：开启思考显式温度只接受 1.0，不匹配拒绝）"},
    {"cid": "R15", "rule": "官号对齐·Responses disabled 被忽略",
     "title": "disabled + temperature=1.0（官号忽略 disabled 按开启处理，1.0 匹配）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"thinking": {"type": "disabled"}, "temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 2026-12-03：disabled 被忽略→按开启处理，1.0 与开启匹配照常开启）"},
    {"cid": "R16", "rule": "规则4 温度·默认模式温度匹配",
     "title": "默认开启（无思考参数）+ temperature=1.0",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"temperature": 1.0},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（规则4：默认开启下温度 1.0 与模式匹配）"},
    {"cid": "R17", "rule": "规则4 温度·默认模式温度不匹配",
     "title": "默认开启（无思考参数）+ temperature=0.6",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"temperature": 0.6},
     "mode": "400",
     "expect": "HTTP 400（规则4：默认开启最终模式为思考，温度 0.6 不匹配拒绝）"},
    # -------- 官号对齐新增（AGDC2-130 未覆盖行，用户指定 2026-12-03）----
    {"cid": "C15", "rule": "官号对齐·A 类过度拒绝",
     "title": "顶层 reasoning_effort=off（官号 200 忽略照常开启）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"reasoning_effort": "off"},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 AGDC2-130：off 取值被忽略、思考照常开启——渠道 400 为 A 类过度拒绝缺陷）"},
    {"cid": "C16", "rule": "官号对齐·B 类过度放行",
     "title": "thinking.type=auto（官号 400 拒绝）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "auto"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 AGDC2-130：Chat 端 auto 取值拒绝——渠道 200 为 B 类过度放行缺陷）"},
    {"cid": "C17", "rule": "官号对齐·B 类过度放行",
     "title": "thinking.effort=none（官号 400 拒绝）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"effort": "none"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 AGDC2-130：thinking.effort 形态非法拒绝——AGDC2-130 一致项回归守护）"},
    {"cid": "C18", "rule": "官号对齐·A 类过度拒绝",
     "title": "enable_thinking=false（官号 200 忽略照常开启）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"enable_thinking": False},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 AGDC2-130：enable_thinking 被忽略、思考照常开启——渠道 400 为 A 类过度拒绝缺陷）"},
    {"cid": "R18", "rule": "官号对齐·B 类过度放行",
     "title": "reasoning.summary=none（官号 400 拒绝）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"reasoning": {"summary": "none"}},
     "mode": "400",
     "expect": "HTTP 400（官号实测 AGDC2-130：summary 该取值拒绝——渠道 200 为 B 类过度放行缺陷）"},
    {"cid": "R19", "rule": "官号对齐·A 类过度拒绝",
     "title": "enable_thinking=false（官号 200 忽略照常开启）",
     "protocol": "responses", "path": "/v1/responses",
     "params": {"enable_thinking": False},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（官号实测 AGDC2-130：enable_thinking 被忽略、思考照常开启——渠道 400 为 A 类过度拒绝缺陷）"},
    # -------- engineering 未覆盖场景补充（Chat 27 例，2026-12-07）----
    # 组 B：嵌套 thinking.effort 合法档位（2026-12-07 双端实测 200，
    # C17 的 400 仅针对 none 非法取值）
    {"cid": "C19", "rule": "engineering 补充·嵌套档位合法值",
     "title": "thinking.effort=low（嵌套形态合法档位）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "low"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（2026-12-07 官号/供应商实测：嵌套 effort=low 被接受）"},
    {"cid": "C20", "rule": "engineering 补充·嵌套档位合法值",
     "title": "thinking.effort=high（嵌套形态合法档位）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "high"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（2026-12-07 官号/供应商实测：嵌套 effort=high 被接受）"},
    {"cid": "C21", "rule": "engineering 补充·嵌套档位合法值",
     "title": "thinking.effort=max（嵌套形态合法档位）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "max"}},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（嵌套 effort=max 按 low/high 同形态推定接受）"},
    # 组 D：preserve thinking（keep=all 历史思考回填 + 对照留证）
    {"cid": "C22", "rule": "engineering 补充·preserve thinking",
     "title": "keep=all 历史思考回填：content 含仅存于 reasoning_content 的隐藏颜色（霁青）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "messages": _PRESERVE_MSGS,
     "params": {"thinking": {"type": "enabled", "keep": "all"},
                "max_tokens": 10240},
     "mode": "on",
     "checks": [
         {"kind": "content_contains", "value": _PRESERVE_SECRET,
          "name": "content 含隐藏颜色 '霁青'（仅存于历史 reasoning_content，思考回填信息可达）"},
     ],
     "expect": "HTTP 200 且有思考输出 + 锚点：content 含仅存于历史 reasoning_content 的"
               "隐藏颜色 '霁青'（信息可达性口径；2026-12-07 官号实测原数字复述锚点触发"
               "模型 CoT 保护拒答，用户指定改构造；prompt_tokens 不设硬值，留报告录制"
               "与 C23 对照）"},
    {"cid": "C23", "rule": "engineering 补充·preserve thinking 对照",
     "title": "不传 keep 的对照留证（默认丢弃/保留口径以 prompt_tokens 展示）",
     "protocol": "chat", "path": "/v1/chat/completions",
     "messages": _PRESERVE_MSGS,
     "params": {"thinking": {"type": "enabled"}, "max_tokens": 10240},
     "mode": "on",
     "expect": "HTTP 200 且有思考输出（对照组：usage 已录制，prompt_tokens 与 C22 的报告录制值对比即默认口径）"},
    # 组 E2：档位报告（2026-12-07 双端实测均正确报告）
    {"cid": "C24", "rule": "engineering 补充·档位报告",
     "title": "问模型生效档位（effort=low），content 应含 'low'",
     "protocol": "chat", "path": "/v1/chat/completions",
     "messages": [{"role": "user", "content": _ASK_EFFORT_MSG}],
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "low"},
                "max_tokens": 2048},
     "mode": "on",
     "checks": [{"kind": "content_contains", "value": "low",
                 "name": "content 含档位 'low'"}],
     "expect": "HTTP 200 且有思考输出 + content 含档位名（2026-12-07 官号/供应商实测均正确报告）"},
    {"cid": "C25", "rule": "engineering 补充·档位报告",
     "title": "问模型生效档位（effort=high），content 应含 'high'",
     "protocol": "chat", "path": "/v1/chat/completions",
     "messages": [{"role": "user", "content": _ASK_EFFORT_MSG}],
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "high"},
                "max_tokens": 2048},
     "mode": "on",
     "checks": [{"kind": "content_contains", "value": "high",
                 "name": "content 含档位 'high'"}],
     "expect": "HTTP 200 且有思考输出 + content 含档位名（2026-12-07 官号/供应商实测均正确报告）"},
    {"cid": "C26", "rule": "engineering 补充·档位报告",
     "title": "问模型生效档位（effort=max），content 应含 'max'",
     "protocol": "chat", "path": "/v1/chat/completions",
     "messages": [{"role": "user", "content": _ASK_EFFORT_MSG}],
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "max"},
                "max_tokens": 2048},
     "mode": "on",
     "checks": [{"kind": "content_contains", "value": "max",
                 "name": "content 含档位 'max'"}],
     "expect": "HTTP 200 且有思考输出 + content 含档位名（按 low/high 同形态推定正确报告）"},
    # 组 A：流式思考（引擎 SSE 扩展；C45 经 2026-12-07 双端流式实测）
    {"cid": "C27", "rule": "engineering 补充·流式思考",
     "title": "流式 enabled：reasoning 分片先于 content，finish=stop，usage 生效",
     "protocol": "chat", "path": "/v1/chat/completions",
     "stream": True,
     "messages": [{"role": "user", "content": _STREAM_MSG}],
     "params": {"thinking": {"type": "enabled"}, "max_tokens": 8192},
     "mode": "on",
     "checks": [
         {"kind": "reasoning_before_content",
          "name": "reasoning 分片先于 content 分片"},
         {"kind": "finish_eq", "value": "stop", "name": "finish_reason==stop"},
         {"kind": "usage_present", "name": "usage 非空（include_usage 生效）"},
     ],
     "expect": "HTTP 200 且有思考输出 + 流式锚点（reasoning 先于 content、finish=stop、usage 非空）"},
    {"cid": "C28", "rule": "engineering 补充·流式思考",
     "title": "流式 disabled：无 reasoning 分片，有 content，finish=stop",
     "protocol": "chat", "path": "/v1/chat/completions",
     "stream": True,
     "messages": [{"role": "user", "content": _STREAM_MSG}],
     "params": {"thinking": {"type": "disabled"}, "max_tokens": 2048},
     "mode": "off",
     "checks": [
         {"kind": "content_present", "name": "流中含 content"},
         {"kind": "finish_eq", "value": "stop", "name": "finish_reason==stop"},
     ],
     "expect": "HTTP 200 且无思考输出 + content 非空、finish=stop"},
    {"cid": "C29", "rule": "engineering 补充·流式思考",
     "title": "流式嵌套 effort=high：reasoning+content 分片，finish=stop",
     "protocol": "chat", "path": "/v1/chat/completions",
     "stream": True,
     "messages": [{"role": "user", "content": _STREAM_MSG}],
     "params": {"thinking": {"type": "enabled", "keep": "all", "effort": "high"},
                "max_tokens": 8192},
     "mode": "on",
     "checks": [
         {"kind": "content_present", "name": "流中含 content"},
         {"kind": "finish_eq", "value": "stop", "name": "finish_reason==stop"},
     ],
     "expect": "HTTP 200 且有思考输出 + content、finish=stop（2026-12-07 官号/供应商流式实测）"},
]
_BY_CID: Dict[str, Dict[str, Any]] = {c["cid"]: c for c in _CASES}


# ---------------------------------------------------------------- 套件类

class TestKimiThinkingAGDC2_114:
    """AGDC2-114 Kimi K3.1 思考模式规则核验（66 用例）。"""

    def _run_case(self, api_client, test_logger, cid: str) -> None:
        case = _BY_CID[cid]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload = _payload(case, api_client)
            test_logger.info(
                f"=== 测试开始: [{case['cid']}] {case['title']}（"
                f"{case['protocol']} {case['path']}，{case['rule']}）===")
            test_logger.info(
                f"[{case['cid']}] 请求体: "
                + json.dumps(payload, ensure_ascii=False))
            r = (_send_stream(api_client, case["protocol"], payload)
                 if case.get("stream")
                 else _send(api_client, case["protocol"], payload))
            test_logger.info(
                f"[{case['cid']}] HTTP {r['status']}, "
                f"elapsed={r['elapsed']:.1f}s, usage={r['usage']!r}, "
                f"思考正文截100={r['reasoning'][:100]!r}, "
                f"正文截100={r['content'][:100]!r}")
            mode = case["mode"]
            if mode == "400":
                if not (400 <= r["status"] < 500):
                    shape = ("500 服务端错误" if r["status"] >= 500
                             else "2xx 静默接受")
                    fail.append(
                        f"[{case['cid']}] HTTP {r['status']}（期望 4xx——"
                        f"{case['rule']}；实测{shape}），"
                        f"响应: {r['text'][:300]}")
            elif r["status"] != 200:
                fail.append(
                    f"[{case['cid']}] HTTP {r['status']}（期望 200——"
                    f"{case['expect']}），响应: {r['text'][:300]}")
            elif mode == "on" and not _thinking_on(r):
                fail.append(
                    f"[{case['cid']}] HTTP 200 但无思考输出（思考正文空、"
                    f"思考类token={_think_tokens(r['usage'])}）——"
                    f"{case['rule']} 预期开启思考")
            elif mode == "off" and _thinking_on(r):
                fail.append(
                    f"[{case['cid']}] HTTP 200 但仍有思考输出（思考正文截80="
                    f"{r['reasoning'][:80]!r}，思考类token="
                    f"{_think_tokens(r['usage'])}）——{case['rule']} "
                    f"预期关闭思考")
            if r["status"] == 200:
                for chk in case.get("checks", []):
                    ok, desc = _eval_check(chk, r)
                    if not ok:
                        fail.append(f"[{case['cid']}] 锚点断言未过：{desc}")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    # -------- Chat Completions（14）--------

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c01_default_thinking_on(self, api_client, test_logger):
        """[C1] 规则1·默认开启：不带任何思考/温度参数 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C1")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c02_explicit_enabled_temp_1_0(self, api_client, test_logger):
        """[C2] 规则1·显式开启：enabled+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C2")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c03_enabled_priority_over_none_effort(self, api_client,
                                                   test_logger):
        """[C3] 规则1·开启优先：enabled+1.0+reasoning_effort=none → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C3")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c04_disabled_temp_0_6(self, api_client, test_logger):
        """[C4] 规则2·显式关闭：disabled+temperature=0.6 → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "C4")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c05_disabled_temp_omitted(self, api_client, test_logger):
        """[C5] 规则4·温度省略：disabled 无 temperature → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "C5")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c06_top_reasoning_effort_none(self, api_client, test_logger):
        """[C6] 规则2·顶层 none：仅 reasoning_effort=none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "C6")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c07_disabled_ignores_legal_effort(self, api_client, test_logger):
        """[C7] 规则2·档位被忽略：disabled+0.6+effort=low → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "C7")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c08_disabled_still_validates_illegal_effort(
            self, api_client, test_logger):
        """[C8] 规则2·档位仍校验：disabled+0.6+effort=banana → 400。"""
        self._run_case(api_client, test_logger, "C8")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c09_legal_effort_max(self, api_client, test_logger):
        """[C9] 规则3·合法档位：reasoning_effort=max → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C9")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c10_illegal_effort_rejected(self, api_client, test_logger):
        """[C10] 规则3·非法档位：reasoning_effort=banana → 400。"""
        self._run_case(api_client, test_logger, "C10")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c11_enabled_temp_mismatch(self, api_client, test_logger):
        """[C11] 规则4·开启温度不匹配：enabled+0.6 → 400。"""
        self._run_case(api_client, test_logger, "C11")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c12_disabled_temp_mismatch(self, api_client, test_logger):
        """[C12] 规则4·关闭温度不匹配：disabled+1.0 → 400。"""
        self._run_case(api_client, test_logger, "C12")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c13_default_mode_temp_1_0(self, api_client, test_logger):
        """[C13] 规则4·默认模式温度匹配：默认开启+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C13")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c14_default_mode_temp_0_6(self, api_client, test_logger):
        """[C14] 规则4·默认模式温度不匹配：默认开启+temperature=0.6 → 400。"""
        self._run_case(api_client, test_logger, "C14")

    # -------- Messages（17）--------

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m01_default_thinking_on(self, api_client, test_logger):
        """[M1] 规则1·默认开启：不带任何思考/温度参数 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "M1")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m02_explicit_enabled_temp_1_0(self, api_client, test_logger):
        """[M2] 规则1·显式开启：enabled+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "M2")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m03_enabled_priority_over_none_effort(self, api_client,
                                                   test_logger):
        """[M3] 规则1·开启优先：enabled+1.0+output_config.effort=none → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "M3")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m04_disabled_temp_0_6(self, api_client, test_logger):
        """[M4] 规则2·显式关闭：disabled+temperature=0.6 → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M4")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m05_disabled_temp_omitted(self, api_client, test_logger):
        """[M5] 规则4·温度省略：disabled 无 temperature → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M5")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m06_top_reasoning_effort_none(self, api_client, test_logger):
        """[M6] 规则2·顶层 none：仅 reasoning_effort=none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M6")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m07_native_output_config_effort_none(self, api_client,
                                                  test_logger):
        """[M7] 规则3·Messages 原生档：output_config.effort=none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M7")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m08_disabled_ignores_legal_effort(self, api_client, test_logger):
        """[M8] 规则2·档位被忽略：disabled+0.6+effort=low → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M8")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m09_disabled_still_validates_illegal_effort(
            self, api_client, test_logger):
        """[M9] 规则2·档位仍校验：disabled+0.6+effort=banana → 400。"""
        self._run_case(api_client, test_logger, "M9")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m10_native_xhigh_effort(self, api_client, test_logger):
        """[M10] 规则3·Messages 专属：output_config.effort=xhigh → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "M10")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m11_native_effort_priority(self, api_client, test_logger):
        """[M11] 规则3·以原生为准：顶层 low+原生 none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "M11")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m12_dual_effort_top_illegal(self, api_client, test_logger):
        """[M12] 规则3·双档均须合法：顶层 banana+原生 low → 400。"""
        self._run_case(api_client, test_logger, "M12")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m13_dual_effort_native_illegal(self, api_client, test_logger):
        """[M13] 规则3·双档均须合法：顶层 low+原生 banana → 400。"""
        self._run_case(api_client, test_logger, "M13")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m14_enabled_temp_mismatch(self, api_client, test_logger):
        """[M14] 规则4·开启温度不匹配：enabled+0.6 → 400。"""
        self._run_case(api_client, test_logger, "M14")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m15_disabled_temp_mismatch(self, api_client, test_logger):
        """[M15] 规则4·关闭温度不匹配：disabled+1.0 → 400。"""
        self._run_case(api_client, test_logger, "M15")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m16_default_mode_temp_1_0(self, api_client, test_logger):
        """[M16] 规则4·默认模式温度匹配：默认开启+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "M16")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m17_default_mode_temp_0_6(self, api_client, test_logger):
        """[M17] 规则4·默认模式温度不匹配：默认开启+temperature=0.6 → 400。"""
        self._run_case(api_client, test_logger, "M17")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_m18_thinking_type_auto(self, api_client, test_logger):
        """[M18] 双端实测：Messages thinking.type=auto → 200 且正文含“好”、无思考。"""
        self._run_case(api_client, test_logger, "M18")

    # -------- Responses（17）--------

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r01_default_thinking_on(self, api_client, test_logger):
        """[R1] 规则1·默认开启：不带任何思考/温度参数 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "R1")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r02_explicit_enabled_temp_1_0(self, api_client, test_logger):
        """[R2] 规则1·显式开启：enabled+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "R2")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r03_enabled_priority_over_none_effort(self, api_client,
                                                   test_logger):
        """[R3] 规则1·开启优先：enabled+1.0+reasoning.effort=none → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "R3")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r04_disabled_temp_0_6(self, api_client, test_logger):
        """[R4] 规则2·显式关闭：disabled+temperature=0.6 → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R4")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r05_disabled_temp_omitted(self, api_client, test_logger):
        """[R5] 规则4·温度省略：disabled 无 temperature → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R5")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r06_top_reasoning_effort_none(self, api_client, test_logger):
        """[R6] 规则2·顶层 none：仅 reasoning_effort=none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R6")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r07_native_reasoning_effort_none(self, api_client, test_logger):
        """[R7] 规则3·Responses 原生档：reasoning.effort=none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R7")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r08_disabled_ignores_legal_effort(self, api_client, test_logger):
        """[R8] 规则2·档位被忽略：disabled+0.6+effort=low → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R8")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r09_disabled_still_validates_illegal_effort(
            self, api_client, test_logger):
        """[R9] 规则2·档位仍校验：disabled+0.6+effort=banana → 400。"""
        self._run_case(api_client, test_logger, "R9")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r10_native_effort_max(self, api_client, test_logger):
        """[R10] 规则3·合法档位：reasoning.effort=max → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "R10")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r11_native_effort_priority(self, api_client, test_logger):
        """[R11] 规则3·以原生为准：顶层 low+原生 none → 200 且无思考输出。"""
        self._run_case(api_client, test_logger, "R11")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r12_dual_effort_top_illegal(self, api_client, test_logger):
        """[R12] 规则3·双档均须合法：顶层 banana+原生 low → 400。"""
        self._run_case(api_client, test_logger, "R12")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r13_dual_effort_native_illegal(self, api_client, test_logger):
        """[R13] 规则3·双档均须合法：顶层 low+原生 banana → 400。"""
        self._run_case(api_client, test_logger, "R13")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r14_enabled_temp_mismatch(self, api_client, test_logger):
        """[R14] 规则4·开启温度不匹配：enabled+0.6 → 400。"""
        self._run_case(api_client, test_logger, "R14")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r15_disabled_temp_mismatch(self, api_client, test_logger):
        """[R15] 规则4·关闭温度不匹配：disabled+1.0 → 400。"""
        self._run_case(api_client, test_logger, "R15")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r16_default_mode_temp_1_0(self, api_client, test_logger):
        """[R16] 规则4·默认模式温度匹配：默认开启+temperature=1.0 → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "R16")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r17_default_mode_temp_0_6(self, api_client, test_logger):
        """[R17] 规则4·默认模式温度不匹配：默认开启+temperature=0.6 → 400。"""
        self._run_case(api_client, test_logger, "R17")

    # -------- 官号对齐新增（AGDC2-130 未覆盖行，用户指定 2026-12-03）----

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c15_top_reasoning_effort_off(self, api_client, test_logger):
        """[C15] 官号对齐：reasoning_effort=off → 200 忽略照常开启（A 类）。"""
        self._run_case(api_client, test_logger, "C15")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c16_thinking_type_auto_rejected(self, api_client, test_logger):
        """[C16] 官号对齐：thinking.type=auto → 400（B 类）。"""
        self._run_case(api_client, test_logger, "C16")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c17_thinking_effort_none_rejected(self, api_client,
                                               test_logger):
        """[C17] 官号对齐：thinking.effort=none → 400（一致项守护）。"""
        self._run_case(api_client, test_logger, "C17")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c18_enable_thinking_false_ignored(self, api_client, test_logger):
        """[C18] 官号对齐：enable_thinking=false → 200 忽略照常开启（A 类）。"""
        self._run_case(api_client, test_logger, "C18")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r18_reasoning_summary_none_rejected(self, api_client,
                                                 test_logger):
        """[R18] 官号对齐：reasoning.summary=none → 400（B 类）。"""
        self._run_case(api_client, test_logger, "R18")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_r19_enable_thinking_false_ignored(self, api_client, test_logger):
        """[R19] 官号对齐：enable_thinking=false → 200 忽略照常开启（A 类）。"""
        self._run_case(api_client, test_logger, "R19")

    # -------- engineering 未覆盖场景补充（C19-C45，2026-12-07）----

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c19_nested_effort_low(self, api_client, test_logger):
        """[C19] engineering 补充：thinking.effort=low → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C19")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c20_nested_effort_high(self, api_client, test_logger):
        """[C20] engineering 补充：thinking.effort=high → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C20")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c21_nested_effort_max(self, api_client, test_logger):
        """[C21] engineering 补充：thinking.effort=max → 200 且有思考输出。"""
        self._run_case(api_client, test_logger, "C21")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c22_preserve_thinking_keep_all(self, api_client, test_logger):
        """[C22] engineering 补充：keep=all → 200 开 + content 含仅存于 reasoning_content 的隐藏颜色'霁青'。"""
        self._run_case(api_client, test_logger, "C22")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c23_preserve_thinking_no_keep(self, api_client, test_logger):
        """[C23] engineering 补充：不传 keep → 200 开（对照留证）。"""
        self._run_case(api_client, test_logger, "C23")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c24_effort_report_low(self, api_client, test_logger):
        """[C24] engineering 补充：问档位（effort=low）→ 200 开 + content 含 'low'。"""
        self._run_case(api_client, test_logger, "C24")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c25_effort_report_high(self, api_client, test_logger):
        """[C25] engineering 补充：问档位（effort=high）→ 200 开 + content 含 'high'。"""
        self._run_case(api_client, test_logger, "C25")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c26_effort_report_max(self, api_client, test_logger):
        """[C26] engineering 补充：问档位（effort=max）→ 200 开 + content 含 'max'。"""
        self._run_case(api_client, test_logger, "C26")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c27_stream_enabled(self, api_client, test_logger):
        """[C27] engineering 补充：流式 enabled → reasoning 先于 content、finish=stop、usage 生效。"""
        self._run_case(api_client, test_logger, "C27")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c28_stream_disabled(self, api_client, test_logger):
        """[C28] engineering 补充：流式 disabled → 无 reasoning、有 content、finish=stop。"""
        self._run_case(api_client, test_logger, "C28")

    @pytest.mark.kimi_thinking_agdc2_114
    def test_c29_stream_effort_high(self, api_client, test_logger):
        """[C29] engineering 补充：流式嵌套 effort=high → reasoning+content、finish=stop。"""
        self._run_case(api_client, test_logger, "C29")
