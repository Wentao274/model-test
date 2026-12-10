# -*- coding: utf-8 -*-
"""世捷通网络 AGDC2-97 sjtw 套件 HTML/Markdown 报告生成器。

构造口径同 base/cyts_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 输入录制记录（tests 套件内存态经 conftest
会话末导出 sjtw_records.json）→ 输出 <out_dir>/sjtw_test_report_<ts>.
html 与 <out_dir>/sjtw_summary_<ts>.md。

MD 按源报告《kimi-k3.1-pro 缓存用例未通过项 · 2026-11-26》结构（总
体结论/未通过用例/用例明细），供 Jenkins 邮件提取；HTML 为同款内容的
网页形态。明细呈现（同 cyts 口径）：每用例全轮次分节（请求体/响应摘
要/curl 复现命令均可折叠展开），期望结果置于实测各轮次之后便于对照
判定；curl 由轮次录制重建（密钥 $API_KEY 占位脱敏）。
离线重生成：python -m base.sjtw_agdc2_97_html_report --alluredir <目录>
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

_TITLE = "kimi-k3.1-pro 缓存用例未通过项 回放报告（AGDC2-97）"

# 客户反馈三项缺陷（未通过项报告口径）及其修复情况判定标签——套件失
# 败信息携带对应标签（【缺陷1/2/3】），本报告按标签扫描汇总
_DEFECTS = [
    ("问题 1",
     "固定 64 token 模板头恒计入 cached_tokens（冷启动 cached_tokens=0"
     " 不成立——期望冷启动为 0、模板头单独字段体现）",
     "【缺陷1】"),
    ("问题 2",
     "prompt_cache_options 不参与缓存键（切档命中旧条目不重写——期望"
     "切档必须重新写入 write>800）",
     "【缺陷2】"),
    ("问题 3",
     "流式 include_usage=false 末块 usage 缺失（计量头存在但 usage."
     "prompt_tokens_details.cache_write_tokens 取不到——期望流式以响"
     "应头为准并文档明确，或末块带 usage）",
     "【缺陷3】"),
]


def _defect_status(records: List[dict]) -> List[dict]:
    """三项缺陷修复情况：按各用例失败信息中的缺陷标签统计复现处数；
    无复现=本次已修复（用户确认 2026-12-03——报告显式呈现）。"""
    result = []
    for name, desc, tag in _DEFECTS:
        cases: List[str] = []
        for r in records:
            if any(tag in f for f in (r.get("failures") or [])):
                cases.append(r.get("title", ""))
        result.append({"name": name, "desc": desc,
                       "fixed": not cases, "cases": cases})
    return result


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
    path = "/v1/chat/completions"
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(rd.get("req_body") or {}, ensure_ascii=False)
    parts = [f'curl -s -X POST "{url}"',
             '-H "Content-Type: application/json"',
             '-H "Authorization: Bearer $API_KEY"']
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
    defect_rows = []
    for d in _defect_status(records):
        st = ('<span class="badge PASS">已修复（本次未复现）</span>'
              if d["fixed"] else
              f'<span class="badge FAIL">未修复（{len(d["cases"])} '
              f'处复现）</span>')
        cases = "；".join(dict.fromkeys(d["cases"])) or "—"
        defect_rows.append(
            f"<tr><td>{_esc(d['name'])}</td><td>{_esc(d['desc'])}</td>"
            f"<td>{st}</td><td>{_esc(cases)}</td></tr>")
    defects_html = (
        "<section><h2>客户反馈三项缺陷修复情况</h2>"
        "<table><tr><th>缺陷</th><th>描述</th><th>本次复测</th>"
        "<th>复现用例</th></tr>"
        + "".join(defect_rows) + "</table></section>")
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
<p>本次共包含 {total} 个回放用例（xlsx 全量 35 用例 62 步骤行 + 未通
过项报告 2 张定向探测表 8 行，每行一个用例）；其中 {passed} 个通过、
{failed} 个未通过。三项缺陷（未通过项报告口径）：①固定 64 token 模
板头恒计入 cached_tokens（冷启动 cached=0 不成立）；②prompt_cache_
options 不参与缓存键（切档命中不重写）；③流式 include_usage=false 末
块 usage 缺失。</p>
</section>
{defects_html}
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
        "- 测试批次：AGDC2-97 全量用例回放（xlsx 62 步骤行 + 探测表 8 行，tests/test_sjtw_agdc2_97.py）",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 接入点：{base_url}",
        "",
        "## 总体结论",
        "",
        f"本次共包含 {total} 个回放用例（xlsx 全量 35 用例 62 步骤行 + "
        f"未通过项报告 2 张定向探测表 8 行，每行一个用例）；其中 "
        f"{passed} 个通过、{failed} 个未通过。",
        "",
        "## 客户反馈三项缺陷修复情况",
        "",
        "| 缺陷 | 描述 | 本次复测 | 复现用例 |",
        "|---|---|---|---|",
    ]
    for d in _defect_status(records):
        st = ("✅ 已修复（本次未复现）" if d["fixed"]
              else f"❌ 未修复（{len(d['cases'])} 处复现）")
        cases = "；".join(dict.fromkeys(d["cases"])) or "—"
        lines.append(f"| {d['name']} | {d['desc']} | {st} | {cases} |")
    lines += [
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
    html_path = os.path.join(out_dir, f"sjtw_test_report_{ts}.html")
    md_path = os.path.join(out_dir, f"sjtw_summary_{ts}.md")
    html = build_html(records, model_name, base_url, chip_name, engine)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    md = build_markdown(records, model_name, base_url, chip_name, engine)
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="世捷通网络 AGDC2-97 sjtw 套件 HTML/Markdown 报告"
                    "生成器（源报告结构，离线可重生成）")
    p.add_argument("--alluredir", required=True,
                   help="allure-results 目录")
    p.add_argument("--records", default=None,
                   help="请求录制记录 JSON（默认 alluredir 同级 "
                        "sjtw_records.json）")
    p.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    p.add_argument("--model", default="", help="模型服务名")
    p.add_argument("--base-url", default="", help="接入点 BASE_URL")
    p.add_argument("--chip", default="", help="芯片平台")
    p.add_argument("--engine", default="", help="推理框架")
    args = p.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "sjtw_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
