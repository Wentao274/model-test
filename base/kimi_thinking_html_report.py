# -*- coding: utf-8 -*-
"""AGDC2-114 Kimi K3.1 思考模式规则核验套件 HTML/Markdown 报告生成器。

构造口径同 base/cxkj_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 输入录制记录（tests 套件内存态经 conftest
会话末导出 kimi_thinking_records.json）→ 输出 <out_dir>/
kimi_thinking_test_report_<ts>.html 与 <out_dir>/
kimi_thinking_summary_<ts>.md。

样式：yqzl 风格 stone 色系 metrics 卡片 + badge + 用例总览表（含
规则条款列）+ 逐例明细（对齐 cyts 报告四要素，用户确认 2026-12-01：
请求体/响应摘要/curl 复现折叠展开、可见实测结果块、期望结果后置对
照、断言失败证据）；MD 汇总供 Jenkins 邮件提取。离线重生成：
python -m base.kimi_thinking_html_report
--alluredir <目录> [--records <json>] [--out-dir <目录>] --model <模型名>
--base-url <接入点>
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
.PASS{color:var(--p)}.FAIL{color:var(--f)}.REVIEW,.SKIP{color:var(--n)}
.badge{display:inline-block;border:1px solid;border-radius:20px;padding:1px 9px;font-size:12px;white-space:nowrap}
.badge.PASS{color:var(--p)}.badge.FAIL{color:var(--f)}.badge.SKIP{color:var(--n)}
table{width:100%;border-collapse:collapse}
th,td{padding:10px 9px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}
th{background:var(--code);font-size:12px;color:var(--mut);font-weight:600}
pre{white-space:pre-wrap;word-break:break-all;background:var(--code);border:1px solid var(--bd);border-radius:6px;padding:10px;font-size:12px;max-height:340px;overflow:auto}
code{background:var(--code);border-radius:4px;padding:1px 4px}
details{border:1px solid var(--bd);border-radius:6px;padding:8px 12px;margin:8px 0;background:var(--code)}
details>summary{cursor:pointer;color:var(--mut);font-weight:600}
details>pre{margin-top:8px}
.expect{background:#fffbeb;border:1px solid #fcd34d;border-radius:8px;padding:12px 16px;margin:14px 0}
.actual{background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:12px 16px;margin:14px 0}
.layout{display:flex;gap:18px;align-items:flex-start}
nav.toc{position:sticky;top:16px;flex:0 0 250px;max-height:calc(100vh - 32px);overflow:auto;background:var(--card);border:1px solid var(--bd);border-radius:9px;padding:14px 12px;font-size:13px}
nav.toc .toc-title{font-weight:600;margin-bottom:8px;color:var(--fg)}
nav.toc a{display:flex;justify-content:space-between;gap:6px;align-items:center;color:var(--mut);text-decoration:none;padding:4px 8px;border-radius:6px}
nav.toc a:hover{background:var(--code);color:var(--fg)}
nav.toc a .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.content{flex:1;min-width:0}
"""


def _esc(s: Any) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> List[dict]:
    if not path or not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _fmt_body(obj: Any, limit: int = 2200) -> str:
    if obj is None:
        return "(无)"
    text = obj if isinstance(obj, str) else json.dumps(
        obj, ensure_ascii=False, indent=1)
    return text[:limit]


def _curl_for_case(r: dict, base_url: str) -> str:
    """由用例记录重建 curl 复现命令（密钥以 $API_KEY 占位脱敏）。"""
    url = ((base_url or "").rstrip("/") + "/"
           + (r.get("path") or "/v1/chat/completions").lstrip("/"))
    body = json.dumps(r.get("req_body") or {}, ensure_ascii=False)
    parts = [f'curl -s -X POST "{url}"',
             '-H "Content-Type: application/json"']
    if r.get("protocol") == "anthropic":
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
    """实测一行：HTTP/耗时/finish/块序列/usage 要点/正文或错误截。"""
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


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for r in records if r.get("verdict") == "PASS")
    failed = total - passed
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for r in records:
        badge = ('<span class="badge PASS">通过</span>'
                 if r.get("verdict") == "PASS"
                 else '<span class="badge FAIL">不通过</span>')
        rows.append(
            f"<tr><td>{_esc(r.get('cid', ''))}</td>"
            f"<td>{_esc(r.get('title', ''))}</td>"
            f"<td>{_esc(r.get('rule', ''))}</td>"
            f"<td>{_esc(r.get('protocol', ''))}</td>"
            f"<td>{_esc(r.get('path', ''))}</td>"
            f"<td>{_esc(r.get('expect', ''))[:140]}</td>"
            f"<td>{badge}</td></tr>")
    details = []
    for i, r in enumerate(records):
        verdict = r.get("verdict", "")
        mark = "PASS" if verdict == "PASS" else "FAIL"
        fail_html = ""
        if r.get("failures"):
            fail_html = ("<h3>断言失败</h3><pre>"
                         + _esc("\n".join(r["failures"])) + "</pre>")
        # 请求体/响应摘要/curl 复现折叠展开（对齐 cyts 报告样式，用户
        # 确认 2026-12-01）
        actual_html = ""
        if r.get("status") is not None or r.get("resp_body") is not None:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + _esc(_round_summary_line(r)) + "</div>")
        expect_html = ""
        if r.get("expect"):
            expect_html = (f"<div class='expect'><b>期望结果：</b>"
                           f"{_esc(r['expect'])}</div>")
        details.append(
            f"<section id='case-{i}'><h2>{_esc(r.get('cid', ''))} · "
            f"{_esc(r.get('title', ''))} <span class='badge {mark}'>"
            f"{'通过' if verdict == 'PASS' else '不通过'}</span></h2>"
            f"<p class='muted'>规则条款：{_esc(r.get('rule', ''))} ｜ "
            f"协议：{_esc(r.get('protocol', ''))} ｜ "
            f"路径：{_esc(r.get('path', ''))}</p>"
            f"<details><summary>请求体</summary>"
            f"<pre>{_esc(_fmt_body(r.get('req_body')))}</pre></details>"
            f"<details><summary>响应摘要</summary>"
            f"<pre>{_esc(_fmt_body(r.get('resp_body'), 1400))}</pre></details>"
            f"{full_response_html(r.get('resp_body'))}"
            f"<details><summary>curl 复现</summary>"
            f"<pre>{_esc(_curl_for_case(r, base_url))}</pre></details>"
            f"{actual_html}"
            f"{expect_html}"
            f"{fail_html}</section>")
    overview_badge = ('<span class="badge PASS">全部通过</span>'
                      if failed == 0
                      else '<span class="badge FAIL">未全部通过</span>')
    toc_links = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    for i, r in enumerate(records):
        mark = "PASS" if r.get("verdict") == "PASS" else "FAIL"
        toc_links.append(
            f"<a href='#case-{i}' title=\"{_esc(r.get('title', ''))}\"><span class='t'>"
            f"{_esc(r.get('title', ''))}</span>"
            f"<span class='badge {mark}'>"
            f"{'通过' if mark == 'PASS' else '未通过'}</span></a>")
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>"
                + "".join(toc_links) + "</nav>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>AGDC2-114 Kimi K3.1 思考模式规则核验报告</title>
<style>{_CSS}</style></head><body><main>
<div class="layout">{toc_html}
<div class="content">
<h1>AGDC2-114 Kimi K3.1 思考模式规则核验报告</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>测试结果统计</h2>
<div class="metrics">
<div class="metric"><b>{total}</b>用例总数</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>不通过</div>
<div class="metric"><b>{overview_badge}</b></div>
</div></section>
<section><h2>用例结果总览</h2>
<table><tr><th>编号</th><th>检验项</th><th>规则条款</th><th>协议</th><th>路径</th><th>期望结果</th><th>判定</th></tr>
{''.join(rows)}
</table></section>
{''.join(details)}
</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for r in records if r.get("verdict") == "PASS")
    failed = total - passed
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# AGDC2-114 Kimi K3.1 思考模式规则核验报告（MD 汇总）",
        "",
        f"> 生成时间：{now}",
        f"> 芯片平台：{chip_name}",
        f"> 模型：{model_name}",
        f"> 推理框架：{engine}",
        f"> 接入点：{base_url}",
        "",
        "## 统计汇总",
        "",
        f"共 {total} 用例；通过 {passed}，不通过 {failed}。",
        "",
    ]
    bad = [r for r in records if r.get("verdict") != "PASS"]
    if bad:
        lines.append("## 不通过用例")
        lines.append("")
        for r in bad:
            lines.append(f"1. **[{r.get('cid', '')}] {r.get('title', '')}**"
                         f"（{r.get('protocol', '')} {r.get('path', '')}，"
                         f"{r.get('rule', '')}）")
            for f in (r.get("failures") or [])[:2]:
                lines.append(f"   - {f}")
            lines.append("")
    else:
        lines.append("全部通过，无不通过用例。")
        lines.append("")
    lines.append("## 用例明细")
    lines.append("")
    for r in records:
        mark = "✅" if r.get("verdict") == "PASS" else "❌"
        lines.append(f"### {mark} [{r.get('cid', '')}] "
                     f"{r.get('title', '')}")
        lines.append("")
        lines.append(f"- 规则条款：{r.get('rule', '')}")
        lines.append(f"- 协议/路径：{r.get('protocol', '')} {r.get('path', '')}")
        # 实测结果 + curl 复现折叠 + 期望后置（对齐 cyts 报告样式，
        # 用户确认 2026-12-01；请求/响应详情见 HTML）
        if r.get("status") is not None or r.get("resp_body") is not None:
            lines.append(f"**实测结果：** {_round_summary_line(r)}")
            lines.append("")
            raw_md = full_response_markdown(r.get("resp_body"), indent="")
            if raw_md:
                lines.append(raw_md)
                lines.append("")
            lines.append("<details><summary>curl 复现</summary>")
            lines.append("")
            lines.append("```bash")
            lines.append(_curl_for_case(r, base_url))
            lines.append("```")
            lines.append("")
            lines.append("</details>")
        if r.get("expect"):
            lines.append(f"**期望结果：** {r['expect']}")
        if r.get("failures"):
            lines.append("")
            lines.append("**断言失败：** " + "；".join(r["failures"]))
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    """生成 HTML + MD，返回 (html_path, md_path)。"""
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"kimi_thinking_test_report_{ts}.html")
    md_path = os.path.join(out_dir, f"kimi_thinking_summary_{ts}.md")
    html = build_html(records, model_name, base_url, chip_name, engine)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    md = build_markdown(records, model_name, base_url, chip_name, engine)
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="AGDC2-114 Kimi K3.1 思考模式规则核验套件"
                    " HTML/Markdown 报告生成器（yqzl 样式，离线可重生成）")
    p.add_argument("--alluredir", required=True,
                   help="allure-results 目录")
    p.add_argument("--records", default=None,
                   help="请求录制记录 JSON（默认 alluredir 同级 "
                        "kimi_thinking_records.json）")
    p.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    p.add_argument("--model", default="", help="模型服务名")
    p.add_argument("--base-url", default="", help="接入点 BASE_URL")
    p.add_argument("--chip", default="", help="芯片平台")
    p.add_argument("--engine", default="", help="推理框架")
    args = p.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "kimi_thinking_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
