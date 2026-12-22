# -*- coding: utf-8 -*-
"""华信创天 AGDC2-182 Responses developer 角色官方行为复验报告生成器。

读取 conftest 导出的 hxct_agdc2_182_records.json，生成 CYTS 风格 HTML 与
Markdown。展示总体结论、用例导航、逐轮请求/原始响应、function_call、curl、
实测、期望及失败原因；密钥统一以 $API_KEY 占位脱敏。

离线重生成：python -m base.hxct_agdc2_182_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from base.cyts_agdc2_154_html_report import (
    _CSS,
    _esc,
    _fmt_body,
    _round_summary_line,
    load_records,
)
from base.raw_response_report import full_response_html, full_response_markdown

_TITLE = "华信创天 AGDC2-182 Responses developer 角色官方行为复验报告"
_BATCH = "华信创天 AGDC2-182（tests/test_hxct_agdc2_182.py）"
_EXPECTED_CASE_COUNT = 6
_SCOPE_NOTE = (
    "范围：R01/R04-R06 按 Moonshot 官方 Responses 行为验收；R02 按用户指定的"
    "/anthropic/v1/messages 官方 400 拒绝 developer 断言；R03 Chat 保持官方"
    "400 拒绝，不做支持整改。Responses 工具场景仅使用 auto，不使用 required。"
)
_ENDPOINT_PATHS = {
    "responses": "/v1/responses",
    "chat": "/v1/chat/completions",
    "messages": "/anthropic/v1/messages",
}


def _curl_for_round(round_data: dict, base_url: str) -> str:
    endpoint = round_data.get("endpoint") or "responses"
    path = round_data.get("path") or _ENDPOINT_PATHS[endpoint]
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(round_data.get("req_body") or {}, ensure_ascii=False)
    parts = [
        f'curl -s -X POST "{url}"',
        '-H "Content-Type: application/json; charset=utf-8"',
    ]
    if endpoint == "messages":
        parts.extend([
            '-H "x-api-key: $API_KEY"',
            '-H "anthropic-version: 2023-06-01"',
        ])
    else:
        parts.append('-H "Authorization: Bearer $API_KEY"')
    parts.append(f"-d '{body}'")
    return " \\\n  ".join(parts)


def _actual_summary(round_data: dict) -> str:
    summary = _round_summary_line(round_data)
    response = round_data.get("resp_body") or {}
    calls = response.get("function_calls") or []
    if calls:
        names = ",".join(str(call.get("name") or "?") for call in calls)
        summary += f"；function_calls={len(calls)}（{names}）"
    return summary


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    toc = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    rows = []
    sections = []
    for index, record in enumerate(records):
        verdict = record.get("verdict")
        mark = "PASS" if verdict == "PASS" else "FAIL"
        badge_text = "通过" if mark == "PASS" else "未通过"
        toc.append(
            f"<a href='#case-{index}' title=\"{_esc(record.get('title', ''))}\">"
            f"<span class='t'>{_esc(record.get('title', ''))}</span>"
            f"<span class='badge {mark}'>{badge_text}</span></a>")
        rows.append(
            f"<tr><td>{_esc(record.get('ref', '') or '')}</td>"
            f"<td>{_esc(record.get('title', ''))}</td>"
            f"<td>{_esc(record.get('endpoint', '') or '')}</td>"
            f"<td>{_esc(record.get('status', '') if record.get('status') is not None else '')}</td>"
            f"<td><span class='badge {mark}'>{badge_text}</span></td></tr>")

        rounds_html = []
        actual_lines = []
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            scene = round_data.get("scene", "") or round_data.get("endpoint", "")
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · {_esc(scene)} "
                f"<span class='muted'>（{_esc(round_data.get('endpoint', ''))} "
                f"HTTP {_esc(round_data.get('status') if round_data.get('status') is not None else '-')}，"
                f"{_esc(round_data.get('elapsed') if round_data.get('elapsed') is not None else '-')}s）</span></h3>"
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(round_data.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(round_data.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(round_data.get('resp_body') or {})}"
                f"<details><summary>curl 复现</summary><pre>{_esc(_curl_for_round(round_data, base_url))}</pre></details></div>")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}：{_esc(_actual_summary(round_data))}")
        if not rounds_html:
            rounds_html.append(
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(record.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(record.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(record.get('resp_body') or {})}")
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        expect_html = ""
        if record.get("expect"):
            expect_html = (f"<div class='expect'><b>期望结果：</b>"
                           f"{_esc(record['expect'])}</div>")
        failure_html = ""
        if record.get("failures"):
            failure_html = ("<h3>失败原因</h3><pre>"
                            + _esc("\n".join(record["failures"])) + "</pre>")
        ref_html = (f"<p class='muted'>追溯：{_esc(record['ref'])}</p>"
                    if record.get("ref") else "")
        sections.append(
            f"<section id='case-{index}'><h2>{_esc(record.get('title', ''))} "
            f"<span class='badge {mark}'>{badge_text}</span></h2>"
            f"{ref_html}{''.join(rounds_html)}{actual_html}{expect_html}{failure_html}</section>")

    overall = "全部通过" if failed == 0 else "未全部通过"
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>"
                + "".join(toc) + "</nav>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{_TITLE}</title>
<style>{_CSS}</style></head><body><main><div class="layout">{toc_html}<div class="content">
<h1>{_TITLE}</h1><p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2><div class="metrics">
<div class="metric"><b>{total}</b>本次记录（套件 {_EXPECTED_CASE_COUNT} 项）</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{overall}</b></div></div>
<p>套件共 {_EXPECTED_CASE_COUNT} 项 developer 角色与工具组合复验；本次报告包含 {total} 条执行记录，其中 {passed} 条通过、{failed} 条未通过。</p>
<p class="expect"><b>验收范围：</b>{_esc(_SCOPE_NOTE)}</p></section>
<section><h2>用例结果总览</h2>
<table><tr><th>追溯</th><th>用例</th><th>端点</th><th>HTTP</th><th>判定</th></tr>
{''.join(rows)}</table></section>{''.join(sections)}</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    lines = [
        f"# {_TITLE}", "",
        f"- 测试时间：{now}（北京时间）",
        f"- 测试批次：{_BATCH}",
        f"- 套件规模：{_EXPECTED_CASE_COUNT} 项",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}",
        f"- 接入点：{base_url}", "",
        f"**{_SCOPE_NOTE}**", "",
        "## 未通过用例", "",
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
        verdict = record.get("verdict")
        mark = "通过" if verdict == "PASS" else "未通过"
        ref = f"（{record['ref']}）" if record.get("ref") else ""
        lines.extend([
            f"### [{mark}] {record.get('title', '')}{ref}", "",
            f"**结论：{mark}。**",
        ])
        rounds = record.get("rounds") or []
        if rounds:
            lines.extend(["", "**实测结果：**", ""])
            for number, round_data in enumerate(rounds, 1):
                scene = round_data.get("scene", "") or round_data.get("endpoint", "")
                lines.append(
                    f"- 轮次 {number} · {scene}（{round_data.get('endpoint', '')}）："
                    f"{_actual_summary(round_data)}")
                lines.extend([
                    "", "  <details><summary>请求体</summary>", "",
                    "  ```json", "  " + _fmt_body(round_data.get("req_body")).replace("\n", "\n  "),
                    "  ```", "", "  </details>", "",
                    "  <details><summary>响应摘要</summary>", "",
                    "  ```json", "  " + _fmt_body(round_data.get("resp_body"), 1200).replace("\n", "\n  "),
                    "  ```", "", "  </details>",
                ])
                raw_md = full_response_markdown(round_data.get("resp_body") or {})
                if raw_md:
                    lines.extend(["", raw_md])
                lines.extend([
                    "", "  <details><summary>curl 复现</summary>", "",
                    "  ```bash",
                    "  " + _curl_for_round(round_data, base_url).replace("\n", "\n  "),
                    "  ```", "", "  </details>",
                ])
        else:
            lines.extend([
                "", "  <details><summary>请求体</summary>", "",
                "  ```json", "  " + _fmt_body(record.get("req_body")).replace("\n", "\n  "),
                "  ```", "", "  </details>", "",
                "  <details><summary>响应摘要</summary>", "",
                "  ```json", "  " + _fmt_body(record.get("resp_body"), 1200).replace("\n", "\n  "),
                "  ```", "", "  </details>",
            ])
            raw_md = full_response_markdown(record.get("resp_body") or {})
            if raw_md:
                lines.extend(["", raw_md])
        if record.get("expect"):
            lines.extend(["", f"**期望结果：** {record['expect']}"])
        if record.get("failures"):
            lines.extend(["", "**失败原因：** " + "；".join(record["failures"])])
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str, out_dir: str,
                     model_name: str = "", base_url: str = "",
                     chip_name: str = "", engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"hxct_agdc2_182_test_report_{timestamp}.html")
    md_path = os.path.join(
        out_dir, f"hxct_agdc2_182_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_markdown(records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=_TITLE)
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None)
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "hxct_agdc2_182_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
