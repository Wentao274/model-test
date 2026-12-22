# -*- coding: utf-8 -*-
"""词元探索 AGDC2-178 协议兼容性 18 项失败场景复验报告生成器。

复用 AGDC2-154 的 CYTS 风格组件，读取 conftest 导出的
cyts_agdc2_178_records.json，输出专属 HTML + Markdown。报告展示套件 18 项
范围与本次执行统计、用例导航、逐轮请求体/响应摘要、原始响应、curl 复现、
实测、期望及失败原因。curl 密钥统一以 $API_KEY 占位脱敏。

离线重生成：python -m base.cyts_agdc2_178_html_report --alluredir <目录>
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

_TITLE = "词元探索 AGDC2-178 协议兼容性18项失败场景复验报告"
_BATCH = "词元探索 AGDC2-178 协议兼容性18项失败场景复验（tests/test_cyts_agdc2_178.py）"
_EXPECTED_CASE_COUNT = 18
_ENDPOINT_PATHS = {
    "chat": "/v1/chat/completions",
    "messages": "/v1/messages",
    "responses": "/v1/responses",
    "compact": "/v1/responses/compact",
}


def _curl_for_round(round_data: dict, base_url: str) -> str:
    """按 recorder 的 endpoint 生成脱敏 curl，兼容四种协议端点。"""
    endpoint = round_data.get("endpoint") or "chat"
    path = _ENDPOINT_PATHS.get(endpoint, _ENDPOINT_PATHS["chat"])
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(round_data.get("req_body") or {}, ensure_ascii=False)
    parts = [
        f'curl -s -X POST "{url}"',
        '-H "Content-Type: application/json"',
    ]
    if endpoint == "messages":
        parts.append('-H "x-api-key: $API_KEY"')
        parts.append('-H "anthropic-version: 2023-06-01"')
    else:
        parts.append('-H "Authorization: Bearer $API_KEY"')
    parts.append(f"-d '{body}'")
    return " \\\n  ".join(parts)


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
                f"轮次 {number} · {_esc(scene)}：{_esc(_round_summary_line(round_data))}")
        if not rounds_html:
            rounds_html.append(
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(record.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(record.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(record.get('resp_body') or {})}")
            if record.get("status") is not None or record.get("resp_body") is not None:
                actual_lines.append(_esc(_round_summary_line({
                    "status": record.get("status"),
                    "elapsed": record.get("elapsed"),
                    "resp_body": record.get("resp_body") or {},
                })))
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        observation_html = ""
        if record.get("observations"):
            observation_html = (
                "<div class='actual'><b>观测记录（不参与判定）：</b><br>"
                + _esc("\n".join(record["observations"])).replace("\n", "<br>")
                + "</div>")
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
            f"{ref_html}{''.join(rounds_html)}{actual_html}{observation_html}{expect_html}{failure_html}</section>")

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
<p>套件共 {_EXPECTED_CASE_COUNT} 项协议兼容性失败场景；本次报告包含 {total} 条执行/完整性记录，其中 {passed} 条通过、{failed} 条未通过。</p>
</section><section><h2>用例结果总览</h2>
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
        f"- 套件规模：{_EXPECTED_CASE_COUNT} 项失败场景",
        f"- 测试状态：{'全部通过' if failed == 0 else '未全部通过'}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}",
        f"- 接入点：{base_url}", "",
        "## 总体结论", "",
        f"套件共 {_EXPECTED_CASE_COUNT} 项协议兼容性失败场景；本次报告包含 {total} 条执行/完整性记录，其中 {passed} 条通过、{failed} 条未通过。", "",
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
                    f"{_round_summary_line(round_data)}")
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
        if record.get("observations"):
            lines.extend(["", "**观测记录（不参与判定）：**", ""])
            for observation in record["observations"]:
                lines.append(f"- {observation}")
        if record.get("expect"):
            lines.extend(["", f"**期望结果：** {record['expect']}"])
        if record.get("failures"):
            lines.extend(["", "**失败原因：** " + "；".join(record["failures"])])
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str, out_dir: str,
                     model_name: str = "", base_url: str = "",
                     chip_name: str = "", engine: str = "") -> Tuple[str, str]:
    """生成 AGDC2-178 专属 HTML + MD，返回 (html_path, md_path)。"""
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"cyts_agdc2_178_test_report_{timestamp}.html")
    md_path = os.path.join(
        out_dir, f"cyts_agdc2_178_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_html(
            records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(build_markdown(
            records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=_TITLE)
    parser.add_argument("--alluredir", required=True, help="allure-results 目录")
    parser.add_argument(
        "--records", default=None,
        help="请求录制记录 JSON（默认 alluredir 同级 cyts_agdc2_178_records.json）")
    parser.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    parser.add_argument("--model", default="", help="模型服务名")
    parser.add_argument("--base-url", default="", help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "cyts_agdc2_178_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
