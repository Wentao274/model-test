# -*- coding: utf-8 -*-
"""中工宇飞 AGDC2-199 Chat TTL 响应头专属 HTML+Markdown 报告。"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, List, Optional, Tuple

from base.cyts_agdc2_154_html_report import (
    _CSS,
    _esc,
    _fmt_body,
    _round_summary_line,
    load_records,
)
from base.raw_response_report import full_response_html, full_response_markdown

_TITLE = "中工宇飞 AGDC2-199 Chat/Messages/Responses TTL 缓存复验报告"
_BATCH = "中工宇飞 AGDC2-199（tests/test_zgyf_agdc2_199.py）"
_EXPECTED_CASE_COUNT = 6
_EXPECTED_ROUND_COUNT = 12
_SCOPE_NOTE = (
    "Chat 5m/1h 各执行非流式冷写/热读与流式冷写/热读；按 2026-12-25 官方"
    "当前行为，text 块 cache_control 两种 TTL 冷写均写 5m 桶且 1h=0，热读"
    "双桶写入均为 0、body cached_tokens>0，头体实际写入量一致。官方未返回的"
    "Cached/Prompt/Ttl/Template 头及生产额外扩展头不作门禁；过滤上述扩展头后，"
    "仍比较同模式双形态其余 Msh 头名称集合。Messages 另覆盖 1h/5m 非流式冷写；"
    "按 2026-12-23 官方行为均写 5m 桶且头体一致。"
    "Chat/Responses 顶层 prompt_cache_options 1h 各冷写一次，实际写入量进入"
    "1h 桶且 5m=0；Chat cached_tokens 缺失或为 0，Responses 显式为 0。"
)


def _curl_for_round(round_data: dict, base_url: str) -> str:
    endpoint = round_data.get("endpoint") or "chat"
    default_path = {
        "chat": "/v1/chat/completions",
        "messages": "/v1/messages",
        "responses": "/v1/responses",
    }.get(endpoint, "/v1/chat/completions")
    path = round_data.get("path") or default_path
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(round_data.get("req_body") or {}, ensure_ascii=False)
    parts = [
        f'curl -s -N -X POST "{url}"',
        '-H "Content-Type: application/json"',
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


def _header(response: dict, name: str) -> Any:
    return next((value for key, value in (response.get("msh_headers") or {}).items()
                 if str(key).lower() == name.lower()), None)


def _actual_summary(round_data: dict) -> str:
    summary = _round_summary_line(round_data)
    response = round_data.get("resp_body") or {}
    fields = (
        ("Ttl-Seconds", "Msh-Usage-Cache-Write-Ttl-Seconds"),
        ("Template-Cached", "Msh-Usage-Template-Cached-Tokens"),
        ("Cached", "Msh-Usage-Cached-Tokens"),
        ("Write-5m", "Msh-Usage-Cache-Write-Tokens-5m"),
        ("Write-1h", "Msh-Usage-Cache-Write-Tokens-1h"),
    )
    for label, name in fields:
        summary += f"；{label}={_header(response, name)!r}"
    summary += f"；Msh头数={len(response.get('msh_header_names') or [])}"
    if round_data.get("verdict"):
        summary += f"；本轮={round_data['verdict']}"
    return summary


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(
        1 for record in records for item in (record.get("rounds") or [])
        if item.get("verdict") == "PASS"
    )
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    toc = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    rows = []
    sections = []
    for index, record in enumerate(records):
        mark = "PASS" if record.get("verdict") == "PASS" else "FAIL"
        badge_text = "通过" if mark == "PASS" else "未通过"
        title = record.get("title", "")
        toc.append(
            f"<a href='#case-{index}' title=\"{_esc(title)}\">"
            f"<span class='t'>{_esc(title)}</span>"
            f"<span class='badge {mark}'>{badge_text}</span></a>")
        rounds = record.get("rounds") or []
        rows.append(
            f"<tr><td>{_esc(record.get('ref', '') or '')}</td>"
            f"<td>{_esc(title)}</td><td>{len(rounds)}</td>"
            f"<td><span class='badge {mark}'>{badge_text}</span></td></tr>")
        rounds_html = []
        actual_lines = []
        for number, round_data in enumerate(rounds, 1):
            scene = round_data.get("scene", "")
            round_mark = "PASS" if round_data.get("verdict") == "PASS" else "FAIL"
            round_badge = "通过" if round_mark == "PASS" else "未通过"
            response = round_data.get("resp_body") or {}
            failure_html = ""
            if round_data.get("failures"):
                failure_html = (
                    "<details open><summary>本轮失败原因</summary><pre>"
                    + _esc("\n".join(round_data["failures"])) + "</pre></details>"
                )
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · {_esc(scene)} "
                f"<span class='badge {round_mark}'>{round_badge}</span> "
                f"<span class='muted'>（HTTP {_esc(round_data.get('status') if round_data.get('status') is not None else '-')}，"
                f"{_esc(round_data.get('elapsed') if round_data.get('elapsed') is not None else '-')}s）</span></h3>"
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(round_data.get('req_body')))}</pre></details>"
                f"<details open><summary>Msh 缓存响应头</summary><pre>{_esc(_fmt_body(response.get('msh_headers') or {}))}</pre></details>"
                f"<details><summary>全部 Msh 头名称</summary><pre>{_esc(_fmt_body(response.get('msh_header_names') or []))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(response, 1200))}</pre></details>"
                f"{full_response_html(response)}"
                f"{failure_html}"
                f"<details><summary>curl 复现</summary><pre>{_esc(_curl_for_round(round_data, base_url))}</pre></details></div>")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}：{_esc(_actual_summary(round_data))}")
        actual_html = ""
        if actual_lines:
            actual_html = (
                "<div class='actual'><b>实测结果：</b><br>"
                + "<br>".join(actual_lines) + "</div>")
        expect_html = (
            f"<div class='expect'><b>期望结果：</b>{_esc(record['expect'])}</div>"
            if record.get("expect") else "")
        failure_html = ""
        if record.get("failures"):
            failure_html = (
                "<h3>失败原因</h3><pre>"
                + _esc("\n".join(record["failures"])) + "</pre>")
        sections.append(
            f"<section id='case-{index}'><h2>{_esc(title)} "
            f"<span class='badge {mark}'>{badge_text}</span></h2>"
            f"<p class='muted'>追溯：{_esc(record.get('ref', ''))}</p>"
            f"{''.join(rounds_html)}{actual_html}{expect_html}{failure_html}</section>")
    overall = "全部通过" if failed == 0 else "未全部通过"
    toc_html = (
        "<nav class='toc'><div class='toc-title'>用例导航</div>"
        + "".join(toc) + "</nav>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{_TITLE}</title>
<style>{_CSS}</style></head><body><main><div class="layout">{toc_html}<div class="content">
<h1>{_TITLE}</h1><p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2><div class="metrics">
<div class="metric"><b>{total}</b>用例记录（套件 {_EXPECTED_CASE_COUNT} 项）</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{passed_rounds}/{total_rounds}</b>通过轮次（应有 {_EXPECTED_ROUND_COUNT} 轮）</div>
<div class="metric"><b>{overall}</b></div></div>
<p class="expect"><b>验收范围：</b>{_esc(_SCOPE_NOTE)}</p></section>
<section><h2>用例结果总览</h2><table><tr><th>追溯</th><th>用例</th><th>轮数</th><th>判定</th></tr>
{''.join(rows)}</table></section>{''.join(sections)}</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = total - passed
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(
        1 for record in records for item in (record.get("rounds") or [])
        if item.get("verdict") == "PASS"
    )
    lines = [
        f"# {_TITLE}", "",
        f"- 测试时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
        f"- 测试批次：{_BATCH}",
        f"- 套件规模：{_EXPECTED_CASE_COUNT} 用例，{_EXPECTED_ROUND_COUNT} 轮",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 实测轮次：{passed_rounds}/{total_rounds} 通过",
        f"- 测试模型：{model_name}", f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}", f"- 接入点：{base_url}", "",
        f"**{_SCOPE_NOTE}**", "", "## 未通过用例", "",
    ]
    bad = [record for record in records if record.get("verdict") != "PASS"]
    if not bad:
        lines.extend(["全部通过，无未通过用例。", ""])
    for record in bad:
        lines.append(f"1. **{record.get('title', '')}**（{record.get('ref', '')}）")
        for failure in (record.get("failures") or [])[:10]:
            lines.append(f"   - {failure}")
        lines.append("")
    lines.extend(["## 用例明细", ""])
    for record in records:
        mark = "通过" if record.get("verdict") == "PASS" else "未通过"
        lines.extend([
            f"### [{mark}] {record.get('title', '')}（{record.get('ref', '')}）",
            "", f"**结论：{mark}。**", "", "**实测结果：**", "",
        ])
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            response = round_data.get("resp_body") or {}
            lines.extend([
                f"- 轮次 {number} · {round_data.get('scene', '')}：{_actual_summary(round_data)}",
                "", "  <details><summary>请求体</summary>", "", "  ```json",
                "  " + _fmt_body(round_data.get("req_body")).replace("\n", "\n  "),
                "  ```", "", "  </details>", "",
                "  <details open><summary>Msh 缓存响应头</summary>", "", "  ```json",
                "  " + _fmt_body(response.get("msh_headers") or {}).replace("\n", "\n  "),
                "  ```", "", "  </details>", "",
                "  <details><summary>全部 Msh 头名称</summary>", "", "  ```json",
                "  " + _fmt_body(response.get("msh_header_names") or []).replace("\n", "\n  "),
                "  ```", "", "  </details>", "",
            ])
            raw_md = full_response_markdown(response)
            if raw_md:
                lines.extend([raw_md, ""])
            if round_data.get("failures"):
                lines.append("  **本轮失败：** " + "；".join(round_data["failures"]))
            lines.extend([
                "", "  <details><summary>curl 复现</summary>", "", "  ```bash",
                "  " + _curl_for_round(round_data, base_url).replace("\n", "\n  "),
                "  ```", "", "  </details>", "",
            ])
        if record.get("expect"):
            lines.append(f"**期望结果：** {record['expect']}")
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
        out_dir, f"zgyf_agdc2_199_test_report_{timestamp}.html")
    md_path = os.path.join(
        out_dir, f"zgyf_agdc2_199_summary_{timestamp}.md")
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
        "zgyf_agdc2_199_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
