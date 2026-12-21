# -*- coding: utf-8 -*-
"""北京九章 AGDC2-87 shjb_k31 套件 HTML/Markdown 报告生成器。

构造口径同 base/zjxm_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 输入录制记录（tests 套件内存态经 conftest
会话末导出 shjb_k31_records.json——dict 形态 {"records": [...],
"skipped": n}）→ 输出 <out_dir>/shjb_k31_test_report_<ts>.html 与
<out_dir>/shjb_k31_summary_<ts>.md。

MD 按源报告结构（标题/测试结论/协议与判定标准/流水线汇总/需要关注的
问题/各流水线用例详述），用例明细对齐 cyts 报告四要素（用户确认
2026-12-01）：逐轮请求体/响应摘要/完整响应/curl 复现折叠展开、可见实测结果块、
源报告历史状态（仅作对照）后置说明；供 Jenkins 邮件提取；HTML 为
同款内容的网页形态，并提供左侧用例导航及完整标题悬浮提示。
离线重生成：python -m base.shjb_k31_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from base.raw_response_report import full_response_html, full_response_markdown

_CSS = """
:root{--bg:#fafaf9;--fg:#1c1917;--mut:#57534e;--card:#fff;--bd:#e7e5e4;--code:#f5f5f4;--p:#15803d;--f:#b91c1c;--n:#a16207}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.7 -apple-system,'PingFang SC','Microsoft YaHei',sans-serif;overflow-wrap:anywhere}
main{max-width:1200px;margin:auto;padding:28px 18px}
h1{font-size:25px;margin:0 0 6px}h2{font-size:19px;margin:0 0 12px}h3{font-size:16px}
.meta,.muted{color:var(--mut)}.meta{overflow-wrap:anywhere}
section,.card{background:var(--card);border:1px solid var(--bd);border-radius:9px;padding:20px;margin:18px 0}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}
.metric{padding:14px 18px;background:white;border:1px solid var(--bd);border-radius:8px}
.metric b{display:block;font-size:28px}
.PASS{color:var(--p)}.FAIL{color:var(--f)}
.badge{display:inline-block;border:1px solid;border-radius:20px;padding:1px 9px;font-size:12px;white-space:nowrap}
.badge.PASS{color:var(--p)}.badge.FAIL{color:var(--f)}
table{width:100%;border-collapse:collapse}
th,td{padding:10px 9px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}
th{background:var(--code);font-size:12px;color:var(--mut);font-weight:600}
pre{white-space:pre-wrap;word-break:break-all;background:var(--code);border:1px solid var(--bd);border-radius:6px;padding:10px;font-size:12px;max-height:340px;overflow:auto}
code{background:var(--code);border-radius:4px;padding:1px 4px}
details{border:1px solid var(--bd);border-radius:6px;padding:8px 12px;margin:8px 0;background:var(--code)}
summary{cursor:pointer;color:var(--mut)}
details>pre{margin-top:8px}
.expect{background:#fffbeb;border:1px solid #fcd34d;border-radius:8px;padding:12px 16px;margin:14px 0}
.actual{background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:12px 16px;margin:14px 0}
table.pipe th:nth-child(-n+4),table.pipe td:nth-child(-n+4){white-space:nowrap}
table.pipe td:last-child{max-width:460px}
ul.rm{margin:2px 0 2px 18px;padding:0}
ul.rm li{margin:2px 0}
.layout{display:flex;gap:18px;align-items:flex-start}
nav.toc{position:sticky;top:16px;flex:0 0 280px;max-height:calc(100vh - 32px);overflow:auto;background:var(--card);border:1px solid var(--bd);border-radius:9px;padding:14px 12px;font-size:13px}
nav.toc .toc-title{font-weight:600;margin-bottom:8px;color:var(--fg)}
nav.toc a{display:flex;justify-content:space-between;gap:6px;align-items:center;color:var(--mut);text-decoration:none;padding:4px 8px;border-radius:6px}
nav.toc a:hover{background:var(--code);color:var(--fg)}
nav.toc a .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.content{flex:1;min-width:0}
.round{border:1px solid var(--bd);border-radius:8px;padding:12px;margin:12px 0;background:#fff}
"""

_TITLE = "# 北京九章kimi-k3.1-pro文本 / kimi-k3.1 模型测试报告（AGDC2-87 回放）"
_BATCH = "- 测试批次：AGDC2-87 报告回放（tests/test_shjb_k31_agdc2_87.py）"
_STANDARD = "- 测试标准：kimi-k3.1-pro V6（源报告口径）"

# 流水线汇总「备注」列（用户指定 2026-12-02）：协议思考参数测试流水线
# 存在失败时，附 AGDC2-114《Kimi K3.1 思考模式规则核验报告》（48/48 通
# 过，2026-12-01）规则口径说明——关闭形态无思考/非法形态 400 符合规则，
# 非缺陷。多句内容以列表展示（用户指定 2026-12-02）。
_THINKING_PIPELINE = "协议思考参数测试"
_THINKING_PIPELINE_REMARK_LEAD = "思考类失败按 AGDC2-114 思考模式规则判定："
_THINKING_PIPELINE_REMARK_ITEMS = [
    "关闭形态（thinking.type=disabled、Messages 原生 "
    "output_config.effort=none、Responses 原生 reasoning.effort=none）"
    "响应无思考——符合规则2/规则3，非缺陷",
    "enable_thinking=false 被 400 拒绝——属不支持形态"
    "（规则4 同口径），非缺陷",
    "HTTP 500 等其他形态失败——仍为真实问题",
]


def _thinking_remark_active(pname: str, items: List[dict]) -> bool:
    return pname == _THINKING_PIPELINE and any(
        x.get("verdict") != "PASS" for x in items)


def _pipeline_remark_html(pname: str, items: List[dict]) -> str:
    """流水线汇总备注列（HTML）：思考流水线有失败时引导语+列表。"""
    if not _thinking_remark_active(pname, items):
        return "—"
    lis = "".join(f"<li>{_esc(x)}</li>"
                  for x in _THINKING_PIPELINE_REMARK_ITEMS)
    return f"{_esc(_THINKING_PIPELINE_REMARK_LEAD)}<ul class='rm'>{lis}</ul>"


def _pipeline_remark_md(pname: str, items: List[dict]) -> str:
    """流水线汇总备注列（MD）：表格单元格内以 <br> 项目符号列表展示。"""
    if not _thinking_remark_active(pname, items):
        return "—"
    return _THINKING_PIPELINE_REMARK_LEAD + "".join(
        f"<br>• {x}" for x in _THINKING_PIPELINE_REMARK_ITEMS)


def _esc(s: Any) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> Dict[str, Any]:
    """读取 records JSON（dict {"records": [...], "skipped": n}；兼容纯 list）。"""
    if not path or not os.path.exists(path):
        return {"records": [], "skipped": 0}
    with io.open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return {"records": data, "skipped": 0}
    return {"records": data.get("records") or [],
            "skipped": data.get("skipped") or 0}


def _by_pipeline(records: List[dict]) -> Dict[str, List[dict]]:
    grouped: Dict[str, List[dict]] = {}
    for r in records:
        grouped.setdefault(r.get("pipeline") or "未分组", []).append(r)
    return grouped


def _hhmmss(iso_text: str) -> str:
    try:
        return datetime.fromisoformat(iso_text).strftime("%H:%M:%S")
    except (TypeError, ValueError):
        return "--:--:--"


def _fmt_body(obj: Any, limit: int = 2000) -> str:
    if obj is None:
        return "(无)"
    text = obj if isinstance(obj, str) else json.dumps(
        obj, ensure_ascii=False, indent=2)
    if len(text) > limit:
        text = text[:limit] + f"\n...[折叠 {len(text) - limit} 字符]"
    return text


def _curl_for_request(endpoint: str, payload: Any, base_url: str) -> str:
    """由端点与请求体重建 curl 复现命令（密钥以 $API_KEY 占位脱敏）。"""
    path = {"chat": "/v1/chat/completions",
            "responses": "/v1/responses",
            "anthropic": "/anthropic/v1/messages"}.get(
                endpoint or "chat", "/v1/chat/completions")
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(payload or {}, ensure_ascii=False)
    parts = [f'curl -s -X POST "{url}"',
             '-H "Content-Type: application/json"']
    if endpoint == "anthropic":
        parts.append('-H "x-api-key: $API_KEY"')
        parts.append('-H "anthropic-version: 2023-06-01"')
    else:
        parts.append('-H "Authorization: Bearer $API_KEY"')
    parts.append(f"-d '{body}'")
    return " \\\n  ".join(parts)


def _usage_highlights(usage: Any) -> str:
    """提取 usage 中思考/缓存类要点（k=v 串，递归；无则空）。"""
    hits: List[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                lk = str(k).lower()
                if any(t in lk for t in ("thinking", "reasoning", "cache",
                                         "ephemeral")):
                    if isinstance(v, (int, float, str)):
                        hits.append(f"{k}={v}")
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(usage or {})
    return "，".join(hits)


def _round_summary_line(r: dict) -> str:
    """单轮实测一行：HTTP/耗时/finish/块序列/usage 要点/正文或错误截。"""
    status = r.get("status")
    parts = [f"HTTP {status if status is not None else '-'}"]
    if r.get("elapsed") is not None:
        parts.append(f"{r['elapsed']}s")
    resp = r.get("resp_body") or {}
    if resp.get("finish") is not None:
        parts.append(f"finish={resp['finish']}")
    if resp.get("block_types"):
        parts.append(f"块序列={resp['block_types']}")
    hl = _usage_highlights(resp.get("usage"))
    if hl:
        parts.append(hl)
    content = (resp.get("content") or "").strip()
    if content:
        parts.append(f"正文={content[:80]!r}")
    elif status is not None and status != 200:
        head = (resp.get("text_head") or "").strip()
        if head:
            parts.append(f"响应截={head[:100]!r}")
    return "；".join(parts)


def build_markdown(records: List[dict], skipped: int, model_name: str,
                   base_url: str, chip_name: str, engine: str) -> str:
    """MD 按源报告结构。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    by_pipeline = _by_pipeline(records)
    total = len(records)
    passed = sum(1 for r in records if r.get("verdict") == "PASS")
    failed = total - passed
    lines: List[str] = []
    lines.append(_TITLE)
    lines.append("")
    lines.append(f"- 测试时间：{now}（北京时间）")
    lines.append(_BATCH)
    lines.append(f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}")
    lines.append(f"- 芯片平台：{chip_name}")
    lines.append(f"- 推理框架：{engine}")
    lines.append("")
    lines.append("## 测试结论")
    lines.append("")
    lines.append(f"本次共包含 {len(by_pipeline)} 条流水线、{total} 个用例；其中 "
                 f"{passed} 个通过、{failed} 个未通过（另有 {skipped} 个评估条目跳过——报告无逐请求记录）。")
    lines.append("")
    lines.append("## 协议与判定标准")
    lines.append("")
    lines.append(f"- Messages：支持；端点：{base_url}/anthropic/v1/messages")
    lines.append(f"- Responses：支持；端点：{base_url}/v1/responses")
    lines.append(_STANDARD)
    lines.append("- 模型：" + model_name)
    lines.append("")
    lines.append("## 流水线汇总")
    lines.append("")
    lines.append("| 流水线 | 执行结果 | 用例结果 | 测试时间 | 备注 |")
    lines.append("|---|---|---:|---|---|")
    for pname, items in by_pipeline.items():
        p_pass = sum(1 for x in items if x.get("verdict") == "PASS")
        t0 = min(_hhmmss(x.get("started", "")) for x in items)
        t1 = max(_hhmmss(x.get("finished", "")) for x in items)
        lines.append(f"| {pname} | {'通过' if p_pass == len(items) else '部分用例未通过'} "
                     f"| {p_pass}/{len(items)} | {t0} ～ {t1} "
                     f"| {_pipeline_remark_md(pname, items)} |")
    lines.append("")
    bad = [r for r in records if r.get("verdict") != "PASS"]
    if bad:
        lines.append("## 需要关注的问题")
        lines.append("")
        for n, r in enumerate(bad, 1):
            lines.append(f"{n}. **{r.get('title', '')}**（{r.get('pipeline', '')}）")
            for f in (r.get("failures") or []):
                lines.append(f"   - {f}")
        lines.append("")
    for pn, (pname, items) in enumerate(by_pipeline.items(), 1):
        lines.append(f"## {pn}. {pname}")
        lines.append("")
        for r in items:
            verdict = r.get("verdict", "")
            mark = "✅" if verdict == "PASS" else "❌"
            lines.append(f"### {mark} {r.get('title', '')}")
            lines.append("")
            lines.append(f"**结论：{'通过' if verdict == 'PASS' else '未通过'}。**")
            rounds = r.get("rounds") or []
            if rounds:
                for n, exchange in enumerate(rounds, 1):
                    lines.append("")
                    lines.append(f"#### 请求/响应 {n}（stream={exchange.get('stream')}）")
                    lines.append("")
                    lines.append(f"**实测结果：** {_round_summary_line(exchange)}")
                    lines.append("")
                    lines.append(f"<details><summary>响应 {n} 摘要（含缓存响应头）</summary>")
                    lines.append("")
                    lines.append("```json")
                    lines.append(_fmt_body(exchange.get("resp_body"), 1200))
                    lines.append("```")
                    lines.append("")
                    lines.append("</details>")
                    raw_md = full_response_markdown(exchange.get("resp_body"), indent="")
                    if raw_md:
                        lines.append("")
                        lines.append(raw_md)
                    endpoint = exchange.get("endpoint") or r.get("endpoint")
                    if endpoint:
                        lines.append("")
                        lines.append(f"<details><summary>请求 {n} curl 复现</summary>")
                        lines.append("")
                        lines.append("```bash")
                        lines.append(_curl_for_request(
                            endpoint, exchange.get("req_body"), base_url))
                        lines.append("```")
                        lines.append("")
                        lines.append("</details>")
                    lines.append("")
                    lines.append(f"<details><summary>请求 {n}（stream={exchange.get('stream')}）</summary>")
                    lines.append("")
                    lines.append("```json")
                    lines.append(_fmt_body(exchange.get("req_body")))
                    lines.append("```")
                    lines.append("")
                    lines.append("</details>")
            else:
                # 历史 records 没有逐轮响应时仅降级展示末轮，不补造前序证据。
                if r.get("status") is not None or r.get("resp_body") is not None:
                    lines.append("")
                    lines.append(f"**实测结果（仅末轮，历史记录）：** {_round_summary_line(r)}")
                raw_md = full_response_markdown(r.get("resp_body"), indent="")
                if raw_md:
                    lines.append("")
                    lines.append(raw_md)
                if r.get("endpoint"):
                    for n, payload in enumerate(r.get("req_bodies") or [], 1):
                        lines.append("")
                        lines.append(f"<details><summary>请求 {n} curl 复现</summary>")
                        lines.append("")
                        lines.append("```bash")
                        lines.append(_curl_for_request(r["endpoint"], payload, base_url))
                        lines.append("```")
                        lines.append("")
                        lines.append("</details>")
                lines.append("")
                for n, payload in enumerate(r.get("req_bodies") or [], 1):
                    lines.append(f"<details><summary>请求 {n}（stream={r.get('stream')}；历史记录仅末轮响应）</summary>")
                    lines.append("")
                    lines.append("```json")
                    lines.append(_fmt_body(payload))
                    lines.append("```")
                    lines.append("")
                    lines.append("</details>")
                    lines.append("")
            if r.get("conclusion_text"):
                lines.append("")
                lines.append(
                    "**源报告历史状态（仅状态，非本次预期行为或执行结果）：** "
                    f"{r['conclusion_text']}"
                )
            if r.get("failures"):
                lines.append("")
                lines.append("**原因：** " + "；".join(r["failures"]))
            if r.get("reason"):
                lines.append(f"> 源报告失败原因：{r['reason'][:300]}")
                lines.append("")
    lines.append("")
    return "\n".join(lines)


def build_html(records: List[dict], skipped: int, model_name: str,
               base_url: str, chip_name: str, engine: str) -> str:
    """HTML 为同款内容的网页形态。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    by_pipeline = _by_pipeline(records)
    total = len(records)
    passed = sum(1 for r in records if r.get("verdict") == "PASS")
    failed = total - passed
    pipe_rows = []
    for pname, items in by_pipeline.items():
        p_pass = sum(1 for x in items if x.get("verdict") == "PASS")
        t0 = min(_hhmmss(x.get("started", "")) for x in items)
        t1 = max(_hhmmss(x.get("finished", "")) for x in items)
        result = ("<span class='PASS'>通过</span>" if p_pass == len(items)
                  else "<span class='FAIL'>部分用例未通过</span>")
        pipe_rows.append(f"<tr><td>{_esc(pname)}</td><td>{result}</td>"
                         f"<td>{p_pass}/{len(items)}</td>"
                         f"<td>{t0} ～ {t1}</td>"
                         f"<td>{_pipeline_remark_html(pname, items)}</td></tr>")
    focus_html = ""
    bad = [r for r in records if r.get("verdict") != "PASS"]
    if bad:
        items_html = []
        for n, r in enumerate(bad, 1):
            fails = "".join(f"<li>{_esc(f)}</li>"
                            for f in (r.get("failures") or []))
            items_html.append(
                f"<p>{n}. <b>{_esc(r.get('title', ''))}</b>"
                f"（{_esc(r.get('pipeline', ''))}）<ul>{fails}</ul></p>")
        focus_html = ("<section><h2>需要关注的问题</h2>"
                      + "".join(items_html) + "</section>")
    sections = []
    for pn, (pname, items) in enumerate(by_pipeline.items(), 1):
        case_html = []
        for r in items:
            verdict = r.get("verdict", "")
            mark = "PASS" if verdict == "PASS" else "FAIL"
            case_anchor = f"case-{r.get('idx', pn)}"
            fail_html = ""
            if r.get("failures"):
                fail_html = ("<h3>原因</h3><pre>"
                             + _esc("；".join(r["failures"])) + "</pre>")
            rounds = r.get("rounds") or []
            exchange_html = []
            actual_lines = []
            if rounds:
                for n, exchange in enumerate(rounds, 1):
                    endpoint = exchange.get("endpoint") or r.get("endpoint")
                    curl_html = ""
                    if endpoint:
                        curl_html = (
                            f"<details><summary>请求 {n} curl 复现</summary>"
                            f"<pre>{_esc(_curl_for_request(endpoint, exchange.get('req_body'), base_url))}</pre></details>"
                        )
                    exchange_html.append(
                        f"<div class='round'><h4>请求/响应 {n}（stream={_esc(exchange.get('stream'))}）</h4>"
                        f"<details><summary>响应 {n} 摘要（含缓存响应头）</summary>"
                        f"<pre>{_esc(_fmt_body(exchange.get('resp_body'), 1200))}</pre></details>"
                        f"{full_response_html(exchange.get('resp_body') or {})}"
                        f"{curl_html}"
                        f"<details><summary>请求 {n}（stream={_esc(exchange.get('stream'))}）</summary>"
                        f"<pre>{_esc(_fmt_body(exchange.get('req_body')))}</pre></details></div>"
                    )
                    actual_lines.append(
                        f"请求/响应 {n}：{_esc(_round_summary_line(exchange))}"
                    )
                actual_html = (
                    "<div class='actual'><b>逐轮实测结果：</b><br>"
                    + "<br>".join(actual_lines) + "</div>"
                )
            else:
                req_html = []
                for n, payload in enumerate(r.get("req_bodies") or [], 1):
                    req_html.append(
                        f"<details><summary>请求 {n}（stream={_esc(r.get('stream'))}；历史记录仅末轮响应）</summary>"
                        f"<pre>{_esc(_fmt_body(payload))}</pre></details>")
                    if r.get("endpoint"):
                        req_html.append(
                            f"<details><summary>请求 {n} curl 复现</summary>"
                            f"<pre>{_esc(_curl_for_request(r['endpoint'], payload, base_url))}</pre></details>")
                if r.get("resp_body") is not None:
                    req_html.append(
                        "<details><summary>响应摘要（仅末轮，历史记录）</summary><pre>"
                        + _esc(_fmt_body(r["resp_body"], 1200))
                        + "</pre></details>"
                        + full_response_html(r["resp_body"])
                    )
                actual_html = ""
                if r.get("status") is not None or r.get("resp_body") is not None:
                    actual_html = (
                        "<div class='actual'><b>实测结果（仅末轮，历史记录）：</b><br>"
                        + _esc(_round_summary_line(r)) + "</div>"
                    )
                exchange_html = req_html
            history_html = ""
            if r.get("conclusion_text"):
                history_html = (
                    "<div class='expect'><b>源报告历史状态"
                    "（仅状态，非本次预期行为或执行结果）：</b>"
                    f"{_esc(r['conclusion_text'])}</div>"
                )
            reason_html = ""
            if r.get("reason"):
                reason_html = (f"<p class='muted'>源报告失败原因："
                               f"{_esc(r['reason'][:300])}</p>")
            case_html.append(
                f"<div class='card' id='{case_anchor}'><h3>{_esc(r.get('title', ''))} "
                f"<span class='badge {mark}'>"
                f"{'通过' if verdict == 'PASS' else '未通过'}</span></h3>"
                f"{''.join(exchange_html)}"
                f"{actual_html}{history_html}"
                f"{fail_html}{reason_html}</div>")
        sections.append(f"<section><h2>{pn}. {_esc(pname)}</h2>"
                        + "".join(case_html) + "</section>")
    toc_links = ['<a href="#top"><span class="t">总体结论 / 流水线汇总</span></a>']
    for r in records:
        mark = "PASS" if r.get("verdict") == "PASS" else "FAIL"
        title = r.get("title", "")
        toc_links.append(
            f"<a href='#case-{r.get('idx', '')}' title=\"{_esc(title)}\">"
            f"<span class='t'>{r.get('idx', '--'):>02} · {_esc(title)}</span>"
            f"<span class='badge {mark}'>{'通过' if mark == 'PASS' else '未通过'}</span></a>"
        )
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航"
                "（悬浮显示完整标题）</div>" + "".join(toc_links) + "</nav>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{_esc(_TITLE.lstrip('# '))}</title>
<style>{_CSS}</style></head><body><main>
<div class="layout">{toc_html}<div class="content">
<h1 id="top">{_esc(_TITLE.lstrip('# '))}</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section><h2>测试结论</h2>
<div class="metrics">
<div class="metric"><b>{len(by_pipeline)}</b>流水线</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{'全部通过' if failed == 0 else '未全部通过'}</b></div>
</div>
<p>本次共包含 {len(by_pipeline)} 条流水线、{total} 个用例；其中 {passed}
个通过、{failed} 个未通过（另有 {skipped} 个评估条目跳过——报告无逐请求记录）。</p>
<p class="muted">协议与判定标准：Messages {base_url}/anthropic/v1/messages；
Responses {base_url}/v1/responses；kimi-k3.1-pro V6（源报告口径）；
模型 {model_name}</p></section>
<section><h2>流水线汇总</h2>
<table class="pipe"><tr><th>流水线</th><th>执行结果</th><th>用例结果</th><th>测试时间</th><th>备注</th></tr>
{''.join(pipe_rows)}
</table></section>
{focus_html}
{''.join(sections)}
</div></div></main></body></html>"""


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    """生成 HTML + MD，返回 (html_path, md_path)。"""
    data = load_records(records_path) if records_path else \
        {"records": [], "skipped": 0}
    records, skipped = data["records"], data["skipped"]
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"shjb_k31_test_report_{ts}.html")
    md_path = os.path.join(out_dir, f"shjb_k31_summary_{ts}.md")
    html = build_html(records, skipped, model_name, base_url,
                      chip_name, engine)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    md = build_markdown(records, skipped, model_name, base_url,
                        chip_name, engine)
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="北京九章 AGDC2-87 shjb_k31 套件 HTML/Markdown 报告"
                    "生成器（源报告结构，离线可重生成）")
    p.add_argument("--alluredir", required=True,
                   help="allure-results 目录")
    p.add_argument("--records", default=None,
                   help="请求录制记录 JSON（默认 alluredir 同级 "
                        "shjb_k31_records.json）")
    p.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    p.add_argument("--model", default="", help="模型服务名")
    p.add_argument("--base-url", default="", help="接入点 BASE_URL")
    p.add_argument("--chip", default="", help="芯片平台")
    p.add_argument("--engine", default="", help="推理框架")
    args = p.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "shjb_k31_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
