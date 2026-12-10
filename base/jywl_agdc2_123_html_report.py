# -*- coding: utf-8 -*-
"""界云网络 AGDC2-123 jywl 套件 HTML/Markdown 报告生成器。

构造口径同 base/cyts_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 输入录制记录（tests 套件内存态经 conftest
会话末导出 jywl_records.json）→ 输出 <out_dir>/jywl_test_report_<ts>.
html 与 <out_dir>/jywl_summary_<ts>.md。

MD 按源报告《kimi-k3.1-jz 协议与能力测试·未通过节点》结构（总体结
论/未通过用例/用例明细），供 Jenkins 邮件提取；HTML 为同款内容的网
页形态。明细呈现（同 cyts 口径）：每用例全轮次分节（请求体/响应摘
要/curl 复现命令均可折叠展开），期望结果置于实测各轮次之后便于对
照判定；curl 由轮次录制重建（密钥 $API_KEY 占位脱敏）。
离线重生成：python -m base.jywl_agdc2_123_html_report --alluredir <目录>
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

_TITLE = "界云网络 AGDC2-123 未通过节点回放报告（kimi-k3.1-pro）"


def _esc(s: Any) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> List[dict]:
    if not path or not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _fmt_body(obj: Any, limit: int = 1800) -> str:
    if obj is None:
        return "(无)"
    text = obj if isinstance(obj, str) else json.dumps(
        obj, ensure_ascii=False, indent=1)
    return text[:limit]


def _curl_for_round(rd: dict, base_url: str) -> str:
    """由轮次录制重建 curl 复现命令（密钥以 $API_KEY 占位脱敏）。"""
    endpoint = rd.get("endpoint") or "chat"
    path = {"chat": "/v1/chat/completions",
            "responses": "/v1/responses",
            "anthropic": "/anthropic/v1/messages"}.get(
                endpoint, "/v1/chat/completions")
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(rd.get("req_body") or {}, ensure_ascii=False)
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


def _round_summary_line(rd: dict) -> str:
    """一轮实测一行：HTTP/耗时/finish/[DONE]/usage 要点/正文或错误截。"""
    status = rd.get("status")
    parts = [f"HTTP {status if status is not None else '-'}"]
    if rd.get("elapsed") is not None:
        parts.append(f"{rd['elapsed']}s")
    resp = rd.get("resp_body") or {}
    if resp.get("finish") is not None:
        parts.append(f"finish={resp['finish']}")
    if resp.get("done"):
        parts.append("[DONE]")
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
                 else '<span class="badge FAIL">未通过</span>')
        rows.append(
            f"<tr><td>{_esc(r.get('ref', '') or '')}</td>"
            f"<td>{_esc(r.get('title', ''))}</td>"
            f"<td>{_esc(r.get('endpoint', '') or '')}</td>"
            f"<td>{_esc(r.get('status', '') if r.get('status') is not None else '')}</td>"
            f"<td>{badge}</td></tr>")
    details = []
    for i, r in enumerate(records):
        verdict = r.get("verdict", "")
        mark = "PASS" if verdict == "PASS" else "FAIL"
        fail_html = ""
        if r.get("failures"):
            fail_html = ("<h3>原因</h3><pre>"
                         + _esc("\n".join(r["failures"])) + "</pre>")
        # 全轮次分节（同 cyts 口径：每轮请求体/响应摘要/curl 复现均可
        # 折叠展开）
        rounds_html = []
        for n, rd in enumerate(r.get("rounds") or [], 1):
            rounds_html.append(
                f"<div class='card'><h3>轮次 {n} · "
                f"{_esc(rd.get('scene', '') or rd.get('endpoint', ''))} "
                f"<span class='muted'>（{_esc(rd.get('endpoint', ''))} "
                f"HTTP {_esc(rd.get('status') if rd.get('status') is not None else '-')}，"
                f"{_esc(rd.get('elapsed') if rd.get('elapsed') is not None else '-')}s）</span></h3>"
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(rd.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(rd.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(rd.get('resp_body') or {})}"
                f"<details><summary>curl 复现</summary>"
                f"<pre>{_esc(_curl_for_round(rd, base_url))}</pre></details>"
                f"</div>")
        if not rounds_html:
            rounds_html.append(
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(r.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(r.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(r.get('resp_body') or {})}")
        ref_text = (f"<p class='muted'>追溯：{_esc(r['ref'])}</p>"
                    if r.get("ref") else "")
        # 实测结果可见块（逐轮 HTTP/耗时/finish/[DONE]/usage 要点/正文
        # 截）——置于期望结果之前，与期望对照判定（同 cyts 口径）
        case_rounds = r.get("rounds") or []
        actual_lines = []
        for n, rd in enumerate(case_rounds, 1):
            scene = rd.get("scene", "") or rd.get("endpoint", "")
            actual_lines.append(
                f"轮次 {n} · {_esc(scene)}：{_esc(_round_summary_line(rd))}")
        if not actual_lines and (r.get("status") is not None
                                 or r.get("resp_body") is not None):
            actual_lines.append(_esc(_round_summary_line({
                "status": r.get("status"), "elapsed": r.get("elapsed"),
                "resp_body": r.get("resp_body") or {}})))
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        # 期望结果置于实测（各轮次）之后，便于对照判定（同 cyts 口径）
        expect_html = ""
        if r.get("expect"):
            expect_html = (f"<div class='expect'><b>期望结果：</b>"
                           f"{_esc(r['expect'])}</div>")
        details.append(
            f"<section id='case-{i}'><h2>{_esc(r.get('title', ''))} "
            f"<span class='badge {mark}'>"
            f"{'通过' if verdict == 'PASS' else '未通过'}</span></h2>"
            f"{ref_text}"
            f"{''.join(rounds_html)}"
            f"{actual_html}"
            f"{expect_html}"
            f"{fail_html}</section>")
    overall = '全部通过' if failed == 0 else '未全部通过'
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
<title>{_TITLE}</title>
<style>{_CSS}</style></head><body><main>
<div class="layout">{toc_html}
<div class="content">
<h1>{_TITLE}</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2>
<div class="metrics">
<div class="metric"><b>{total}</b>回放用例</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{overall}</b></div>
</div>
<p>本次共包含 {total} 个未通过节点回放用例（P25 错误语义与 max_token
兼容规则（含奇数及非法类型忽略） / P31 缓存写法矩阵 / P33 message_start 一致性 / P35 尾部变
化矩阵 / P38 响应参数回显 / 客户补充 n=0 拒绝、input_file PDF 附件
拒绝、输入 Token 官基比对；P09 思考参数已由 KT 套件闭环不重复覆
盖）；其中 {passed} 个通过、{failed} 个未通过。</p>
</section>
<section><h2>用例结果总览</h2>
<table><tr><th>追溯</th><th>用例</th><th>端点</th><th>HTTP</th><th>判定</th></tr>
{''.join(rows)}
</table></section>
{''.join(details)}
</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    """MD 按源报告结构（总体结论/未通过用例/用例明细）。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(records)
    passed = sum(1 for r in records if r.get("verdict") == "PASS")
    failed = total - passed
    lines = [
        f"# {_TITLE}",
        "",
        f"- 测试时间：{now}（北京时间）",
        "- 测试批次：AGDC2-123 未通过节点回放（tests/test_jywl_agdc2_123.py）",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 接入点：{base_url}",
        "",
        "## 总体结论",
        "",
        f"本次共包含 {total} 个未通过节点回放用例（P25/P31/P33/P35/P38 "
        f"五节全覆盖 + 客户补充 n=0 拒绝、input_file PDF 附件拒绝、输入"
        f" Token 官基比对、max_token 奇数与非法类型忽略，P09 已由 KT 套件"
        f"闭环不重复覆盖）；其中 {passed} 个通过、{failed} 个未通过。",
        "",
        "## 未通过用例",
        "",
    ]
    bad = [r for r in records if r.get("verdict") != "PASS"]
    if bad:
        for r in bad:
            ref = f"（{r['ref']}）" if r.get("ref") else ""
            lines.append(f"1. **{r.get('title', '')}**{ref}")
            for f in (r.get("failures") or [])[:3]:
                lines.append(f"   - {f}")
            lines.append("")
    else:
        lines.append("全部通过，无未通过用例。")
        lines.append("")
    lines.append("## 用例明细")
    lines.append("")
    for r in records:
        verdict = r.get("verdict", "")
        mark = "✅" if verdict == "PASS" else "❌"
        ref = f"（{r['ref']}）" if r.get("ref") else ""
        lines.append(f"### {mark} {r.get('title', '')}{ref}")
        lines.append("")
        lines.append(f"**结论：{'通过' if verdict == 'PASS' else '未通过'}。**")
        # 实测结果（逐轮一行明细）+逐轮 curl 复现（同 cyts 口径；
        # 请求/响应详情见 HTML）
        rounds = r.get("rounds") or []
        if rounds:
            lines.append("")
            lines.append("**实测结果：**")
            lines.append("")
            for n, rd in enumerate(rounds, 1):
                lines.append(f"- 轮次 {n} · {rd.get('scene', '') or rd.get('endpoint', '')}"
                             f"（{rd.get('endpoint', '')}）："
                             f"{_round_summary_line(rd)}")
                raw_md = full_response_markdown(rd.get("resp_body") or {})
                if raw_md:
                    lines.append("")
                    lines.append(raw_md)
                lines.append("")
                lines.append("  <details><summary>curl 复现</summary>")
                lines.append("")
                lines.append("  ```bash")
                lines.append("  " + _curl_for_round(rd, base_url).replace(
                    "\n", "\n  "))
                lines.append("  ```")
                lines.append("")
                lines.append("  </details>")
        else:
            raw_md = full_response_markdown(r.get("resp_body") or {})
            if raw_md:
                lines.append("")
                lines.append(raw_md)
        # 期望结果置于实测（各轮次）之后（同 cyts 口径）
        if r.get("expect"):
            lines.append("")
            lines.append(f"**期望结果：** {r['expect']}")
        if r.get("failures"):
            lines.append("")
            lines.append("**原因：** " + "；".join(r["failures"]))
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
    html_path = os.path.join(out_dir, f"jywl_test_report_{ts}.html")
    md_path = os.path.join(out_dir, f"jywl_summary_{ts}.md")
    html = build_html(records, model_name, base_url, chip_name, engine)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    md = build_markdown(records, model_name, base_url, chip_name, engine)
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="界云网络 AGDC2-123 jywl 套件 HTML/Markdown 报告"
                    "生成器（源报告结构，离线可重生成）")
    p.add_argument("--alluredir", required=True,
                   help="allure-results 目录")
    p.add_argument("--records", default=None,
                   help="请求录制记录 JSON（默认 alluredir 同级 "
                        "jywl_records.json）")
    p.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    p.add_argument("--model", default="", help="模型服务名")
    p.add_argument("--base-url", default="", help="接入点 BASE_URL")
    p.add_argument("--chip", default="", help="芯片平台")
    p.add_argument("--engine", default="", help="推理框架")
    args = p.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "jywl_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
