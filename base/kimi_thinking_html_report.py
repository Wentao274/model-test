# -*- coding: utf-8 -*-
"""AGDC2-114 Kimi K3.1 思考模式规则核验套件 HTML/Markdown 报告生成器。

构造口径同 base/cxkj_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 输入录制记录（tests 套件内存态经 conftest
会话末导出 kimi_thinking_records.json）→ 输出 <out_dir>/
kimi_thinking_test_report_<ts>.html 与 <out_dir>/
kimi_thinking_summary_<ts>.md。

样式：yqzl 风格 stone 色系 metrics 卡片 + badge + 用例总览表（含
规则条款列）+ 逐例明细（请求体/响应摘要/断言失败证据）；MD 汇总供
Jenkins 邮件提取。离线重生成：python -m base.kimi_thinking_html_report
--alluredir <目录> [--records <json>] [--out-dir <目录>] --model <模型名>
--base-url <接入点>
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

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
    for r in records:
        verdict = r.get("verdict", "")
        mark = "PASS" if verdict == "PASS" else "FAIL"
        fail_html = ""
        if r.get("failures"):
            fail_html = ("<h3>断言失败</h3><pre>"
                         + _esc("\n".join(r["failures"])) + "</pre>")
        details.append(
            f"<section><h2>{_esc(r.get('cid', ''))} · "
            f"{_esc(r.get('title', ''))} <span class='badge {mark}'>"
            f"{'通过' if verdict == 'PASS' else '不通过'}</span></h2>"
            f"<p class='muted'>规则条款：{_esc(r.get('rule', ''))} ｜ "
            f"期望结果：{_esc(r.get('expect', ''))} ｜ "
            f"实测：HTTP {_esc(r.get('status', ''))}，耗时 "
            f"{_esc(r.get('elapsed', ''))}s</p>"
            f"<h3>请求体</h3><pre>{_esc(_fmt_body(r.get('req_body')))}</pre>"
            f"<h3>响应摘要</h3><pre>{_esc(_fmt_body(r.get('resp_body'), 1400))}</pre>"
            f"{fail_html}</section>")
    overview_badge = ('<span class="badge PASS">全部通过</span>'
                      if failed == 0
                      else '<span class="badge FAIL">未全部通过</span>')
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>AGDC2-114 Kimi K3.1 思考模式规则核验报告</title>
<style>{_CSS}</style></head><body><main>
<h1>AGDC2-114 Kimi K3.1 思考模式规则核验报告</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section><h2>测试结果统计</h2>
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
</main></body></html>"""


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
        lines.append(f"- 期望结果：{r.get('expect', '')}")
        lines.append(f"- 实测：HTTP {r.get('status', '')}，"
                     f"耗时 {r.get('elapsed', '')}s")
        if r.get("failures"):
            lines.append(f"- 断言失败：{'; '.join(r['failures'])}")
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
