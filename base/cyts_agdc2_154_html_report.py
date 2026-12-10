# -*- coding: utf-8 -*-
"""词元探索 AGDC2-154 套件 HTML/Markdown 报告生成器。

报告结构同 base/cyts_html_report.py：generate_reports(alluredir,
records_path, out_dir, ...) 读取 tests 套件经 conftest 导出的
cyts_agdc2_154_records.json，输出 <out_dir>/cyts_agdc2_154_test_report_<ts>.html
与 <out_dir>/cyts_agdc2_154_summary_<ts>.md。

MD 按总体结论/未通过用例/用例明细组织，供 Jenkins 邮件附件与离线查阅；
HTML 展示总体结论、用例导航、结果总览、逐轮请求体/响应摘要/curl 复现、
实测、期望和失败原因。curl 密钥统一以 $API_KEY 占位脱敏。

离线重生成：python -m base.cyts_agdc2_154_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, List, Optional, Tuple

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


def _esc(value: Any) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> List[dict]:
    if not path or not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as file_obj:
        return json.load(file_obj)


def _fmt_body(obj: Any, limit: int = 1800) -> str:
    if obj is None:
        return "(无)"
    text = obj if isinstance(obj, str) else json.dumps(
        obj, ensure_ascii=False, indent=1)
    return text[:limit]


def _curl_for_round(round_data: dict, base_url: str) -> str:
    endpoint = round_data.get("endpoint") or "chat"
    path = {"chat": "/v1/chat/completions",
            "anthropic": "/anthropic/v1/messages"}.get(
                endpoint, "/v1/chat/completions")
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(round_data.get("req_body") or {}, ensure_ascii=False)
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
    hits: List[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                lowered = str(key).lower()
                if any(term in lowered for term in
                       ("thinking", "reasoning", "cache", "ephemeral")):
                    if isinstance(value, (int, float, str)):
                        hits.append(f"{key}={value}")
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(usage or {})
    return "，".join(hits)


def _round_summary_line(round_data: dict) -> str:
    status = round_data.get("status")
    parts = [f"HTTP {status if status is not None else '-'}"]
    if round_data.get("elapsed") is not None:
        parts.append(f"{round_data['elapsed']}s")
    response = round_data.get("resp_body") or {}
    if response.get("finish") is not None:
        parts.append(f"finish={response['finish']}")
    if response.get("block_types"):
        parts.append(f"块序列={response['block_types']}")
    highlights = _usage_highlights(response.get("usage"))
    if highlights:
        parts.append(highlights)
    content = (response.get("content") or "").strip()
    if content:
        parts.append(f"正文={content[:80]!r}")
    elif status is not None and status != 200:
        head = (response.get("text_head") or "").strip()
        if head:
            parts.append(f"响应截={head[:100]!r}")
    return "；".join(parts)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for record in records:
        badge = ('<span class="badge PASS">通过</span>'
                 if record.get("verdict") == "PASS"
                 else '<span class="badge FAIL">未通过</span>')
        rows.append(
            f"<tr><td>{_esc(record.get('ref', '') or '')}</td>"
            f"<td>{_esc(record.get('title', ''))}</td>"
            f"<td>{_esc(record.get('endpoint', '') or '')}</td>"
            f"<td>{_esc(record.get('status', '') if record.get('status') is not None else '')}</td>"
            f"<td>{badge}</td></tr>")
    details = []
    for index, record in enumerate(records):
        verdict = record.get("verdict", "")
        mark = "PASS" if verdict == "PASS" else "FAIL"
        fail_html = ""
        if record.get("failures"):
            fail_html = ("<h3>原因</h3><pre>"
                         + _esc("\n".join(record["failures"])) + "</pre>")
        rounds_html = []
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · "
                f"{_esc(round_data.get('scene', '') or round_data.get('endpoint', ''))} "
                f"<span class='muted'>（{_esc(round_data.get('endpoint', ''))} "
                f"HTTP {_esc(round_data.get('status') if round_data.get('status') is not None else '-')}，"
                f"{_esc(round_data.get('elapsed') if round_data.get('elapsed') is not None else '-')}s）</span></h3>"
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(round_data.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(round_data.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(round_data.get('resp_body') or {})}"
                f"<details><summary>curl 复现</summary>"
                f"<pre>{_esc(_curl_for_round(round_data, base_url))}</pre></details>"
                f"</div>")
        if not rounds_html:
            rounds_html.append(
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(record.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(record.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(record.get('resp_body') or {})}")
        ref_text = (f"<p class='muted'>追溯：{_esc(record['ref'])}</p>"
                    if record.get("ref") else "")
        actual_lines = []
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            scene = round_data.get("scene", "") or round_data.get("endpoint", "")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}："
                f"{_esc(_round_summary_line(round_data))}")
        if not actual_lines and (record.get("status") is not None
                                 or record.get("resp_body") is not None):
            actual_lines.append(_esc(_round_summary_line({
                "status": record.get("status"),
                "elapsed": record.get("elapsed"),
                "resp_body": record.get("resp_body") or {},
            })))
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        expect_html = ""
        if record.get("expect"):
            expect_html = (f"<div class='expect'><b>期望结果：</b>"
                           f"{_esc(record['expect'])}</div>")
        details.append(
            f"<section id='case-{index}'><h2>{_esc(record.get('title', ''))} "
            f"<span class='badge {mark}'>"
            f"{'通过' if verdict == 'PASS' else '未通过'}</span></h2>"
            f"{ref_text}{''.join(rounds_html)}{actual_html}"
            f"{expect_html}{fail_html}</section>")
    overall = "全部通过" if failed == 0 else "未全部通过"
    toc_links = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    for index, record in enumerate(records):
        mark = "PASS" if record.get("verdict") == "PASS" else "FAIL"
        toc_links.append(
            f"<a href='#case-{index}' title=\"{_esc(record.get('title', ''))}\">"
            f"<span class='t'>{_esc(record.get('title', ''))}</span>"
            f"<span class='badge {mark}'>"
            f"{'通过' if mark == 'PASS' else '未通过'}</span></a>")
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>"
                + "".join(toc_links) + "</nav>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>kimi-k3.1 对接问题反馈回放报告（AGDC2-154）</title>
<style>{_CSS}</style></head><body><main>
<div class="layout">{toc_html}
<div class="content">
<h1>kimi-k3.1 对接问题反馈回放报告（AGDC2-154）</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2>
<div class="metrics">
<div class="metric"><b>{total}</b>回放用例</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{overall}</b></div>
</div>
<p>本次共包含 {total} 个客户反馈问题回放；其中 {passed} 个通过、
{failed} 个未通过。</p>
</section>
<section><h2>用例结果总览</h2>
<table><tr><th>追溯</th><th>用例</th><th>端点</th><th>HTTP</th><th>判定</th></tr>
{''.join(rows)}
</table></section>
{''.join(details)}
</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    lines = [
        "# kimi-k3.1 对接问题反馈回放报告（AGDC2-154）",
        "",
        f"- 测试时间：{now}（北京时间）",
        "- 测试批次：AGDC2-154 对接问题反馈回放（tests/test_cyts_agdc2_154.py）",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}",
        f"- 接入点：{base_url}",
        "",
        "## 总体结论",
        "",
        f"本次共包含 {total} 个客户反馈问题回放；其中 {passed} 个通过、"
        f"{failed} 个未通过。",
        "",
        "## 未通过用例",
        "",
    ]
    bad = [record for record in records if record.get("verdict") != "PASS"]
    if bad:
        for record in bad:
            ref = f"（{record['ref']}）" if record.get("ref") else ""
            lines.append(f"1. **{record.get('title', '')}**{ref}")
            for failure in (record.get("failures") or [])[:3]:
                lines.append(f"   - {failure}")
            lines.append("")
    else:
        lines.extend(["全部通过，无未通过用例。", ""])
    lines.extend(["## 用例明细", ""])
    for record in records:
        verdict = record.get("verdict", "")
        mark = "通过" if verdict == "PASS" else "未通过"
        ref = f"（{record['ref']}）" if record.get("ref") else ""
        lines.extend([
            f"### [{mark}] {record.get('title', '')}{ref}",
            "",
            f"**结论：{mark}。**",
        ])
        rounds = record.get("rounds") or []
        if rounds:
            lines.extend(["", "**实测结果：**", ""])
            for number, round_data in enumerate(rounds, 1):
                lines.append(
                    f"- 轮次 {number} · "
                    f"{round_data.get('scene', '') or round_data.get('endpoint', '')}"
                    f"（{round_data.get('endpoint', '')}）："
                    f"{_round_summary_line(round_data)}")
                raw_md = full_response_markdown(
                    round_data.get("resp_body") or {})
                if raw_md:
                    lines.extend(["", raw_md])
                lines.extend([
                    "",
                    "  <details><summary>curl 复现</summary>",
                    "",
                    "  ```bash",
                    "  " + _curl_for_round(round_data, base_url).replace(
                        "\n", "\n  "),
                    "  ```",
                    "",
                    "  </details>",
                ])
        else:
            raw_md = full_response_markdown(record.get("resp_body") or {})
            if raw_md:
                lines.extend(["", raw_md])
        if record.get("expect"):
            lines.extend(["", f"**期望结果：** {record['expect']}"])
        if record.get("failures"):
            lines.extend(["", "**原因：** " + "；".join(record["failures"])])
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    """生成 AGDC2-154 专属 HTML + MD，返回 (html_path, md_path)。"""
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"cyts_agdc2_154_test_report_{timestamp}.html")
    md_path = os.path.join(
        out_dir, f"cyts_agdc2_154_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_html(
            records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_markdown(
            records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="词元探索 AGDC2-154 套件 HTML/Markdown 报告生成器")
    parser.add_argument("--alluredir", required=True, help="allure-results 目录")
    parser.add_argument(
        "--records", default=None,
        help="请求录制记录 JSON（默认 alluredir 同级 cyts_agdc2_154_records.json）")
    parser.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    parser.add_argument("--model", default="", help="模型服务名")
    parser.add_argument("--base-url", default="", help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "cyts_agdc2_154_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
