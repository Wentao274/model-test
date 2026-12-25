# -*- coding: utf-8 -*-
"""白泽 AGDC2-145 MiniMax-H3 视频生成专属 HTML+Markdown 报告。"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple
from urllib.parse import urlencode

from base.cyts_agdc2_154_html_report import _CSS, _esc, _fmt_body, load_records
from base.raw_response_report import full_response_html, full_response_markdown

_TITLE = "白泽 AGDC2-145 MiniMax-H3 视频生成协议复验报告"
_BATCH = "白泽 AGDC2-145（tests/test_baiz_agdc2_145.py）"
_EXPECTED_CASE_COUNT = 23
_SCOPE_NOTE = (
    "按客户问题独立归属：一个问题可对应多个用例，但每个用例只归属一个问题；"
    "标题包含 AGDC2-145 和问题编号。问题1覆盖 V2 端点，问题2独立覆盖文本/单图/"
    "双图/failed usage，问题3-6分别覆盖 generate_audio、Base64、frame_indices、"
    "状态枚举。问题7共 8 个独立场景，开发确认暂不予处理，全部登记 SKIP 且不请求。"
)


def _curl_for_round(round_data: dict) -> str:
    method = round_data.get("method") or "POST"
    url = round_data.get("url") or ""
    payload = round_data.get("req_body") or {}
    if method == "GET" and payload:
        url += ("&" if "?" in url else "?") + urlencode(payload)
    lines = [f'curl -s -X {method} "{url}"']
    if method == "POST" and url.endswith("/v2/video_generation"):
        lines.extend(['-H "Content-Type: application/json"', '-H "Authorization: Bearer $API_KEY"',
                      "-d '" + json.dumps(payload, ensure_ascii=False) + "'"])
    elif method == "POST":
        lines.append('-H "Authorization: Bearer $API_KEY"')
        for key, value in payload.items():
            if key == "input_references" and isinstance(value, list):
                for filename in value:
                    lines.append(f'-F "{key}=@{filename};type=image/png"')
            else:
                lines.append(f'--form-string "{key}={value}"')
    else:
        lines.append('-H "Authorization: Bearer $API_KEY"')
    return " \\\n  ".join(lines)


def _actual_summary(round_data: dict) -> str:
    response = round_data.get("resp_body") or {}
    parts = [f"HTTP {response.get('status')}"]
    if response.get("json") is not None:
        parts.append(f"JSON={_fmt_body(response['json'], 800)}")
    if response.get("error"):
        parts.append(f"error={response['error']}")
    return "；".join(str(part) for part in parts)


def _request_display(round_data: dict) -> str:
    return _fmt_body(round_data.get("req_body_display") or round_data.get("req_body"))


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = sum(1 for record in records if record.get("verdict") == "FAIL")
    skipped = sum(1 for record in records if record.get("verdict") == "SKIP")
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(1 for record in records for item in (record.get("rounds") or [])
                        if item.get("verdict") == "PASS")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    toc = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    rows, sections = [], []
    for index, record in enumerate(records):
        verdict = record.get("verdict") or "FAIL"
        mark = verdict if verdict in {"PASS", "FAIL", "SKIP"} else "FAIL"
        badge_text = {"PASS": "通过", "FAIL": "未通过", "SKIP": "跳过"}[mark]
        title = record.get("title", "")
        toc.append(f"<a href='#case-{index}' title=\"{_esc(title)}\"><span class='t'>{_esc(title)}</span><span class='badge {mark}'>{badge_text}</span></a>")
        rounds = record.get("rounds") or []
        rows.append(f"<tr><td>{_esc(record.get('cid', ''))}</td><td>{_esc(title)}</td><td>{len(rounds)}</td><td><span class='badge {mark}'>{badge_text}</span></td></tr>")
        rounds_html, actual_lines = [], []
        for number, round_data in enumerate(rounds, 1):
            response = round_data.get("resp_body") or {}
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · {_esc(round_data.get('method', ''))} "
                f"<span class='muted'>（HTTP {_esc(response.get('status') if response.get('status') is not None else '-')}）</span></h3>"
                f"<details><summary>请求体</summary><pre>{_esc(_request_display(round_data))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(response, 1200))}</pre></details>"
                f"{full_response_html(response)}"
                f"<details><summary>curl 复现</summary><pre>{_esc(_curl_for_round(round_data))}</pre></details></div>")
            actual_lines.append(f"轮次 {number}：{_esc(_actual_summary(round_data))}")
        expect_html = f"<div class='expect'><b>期望结果：</b>{_esc(record.get('expect', ''))}</div>"
        if record.get("skip_reason"):
            expect_html += f"<div class='expect'><b>跳过原因：</b>{_esc(record['skip_reason'])}</div>"
        if record.get("failures"):
            expect_html += "<h3>失败原因</h3><pre>" + _esc("\n".join(record["failures"])) + "</pre>"
        sections.append(f"<section id='case-{index}'><h2>{_esc(title)} <span class='badge {mark}'>{badge_text}</span></h2>{''.join(rounds_html)}<div class='actual'><b>实测结果：</b><br>{'<br>'.join(actual_lines)}</div>{expect_html}</section>")
    overall = "全部通过" if failed == 0 and skipped == 0 else f"未通过 {failed}；跳过 {skipped}" if failed or skipped else "全部通过"
    toc_html = "<nav class='toc'><div class='toc-title'>用例导航</div>" + "".join(toc) + "</nav>"
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>{_TITLE}</title><style>{_CSS}</style></head><body><main><div class="layout">{toc_html}<div class="content">
<h1>{_TITLE}</h1><p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2><div class="metrics"><div class="metric"><b>{total}</b>用例记录（套件 {_EXPECTED_CASE_COUNT} 项）</div><div class="metric"><b class="PASS">{passed}</b>通过</div><div class="metric"><b class="FAIL">{failed}</b>未通过</div><div class="metric"><b class="SKIP">{skipped}</b>跳过</div><div class="metric"><b>{passed_rounds}/{total_rounds}</b>通过轮次</div><div class="metric"><b>{overall}</b></div></div><p class="expect"><b>验收范围：</b>{_esc(_SCOPE_NOTE)}</p></section>
<section><h2>用例结果总览</h2><table><tr><th>编号</th><th>用例</th><th>轮数</th><th>判定</th></tr>{''.join(rows)}</table></section>{''.join(sections)}</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = sum(1 for record in records if record.get("verdict") == "FAIL")
    skipped = sum(1 for record in records if record.get("verdict") == "SKIP")
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(1 for record in records for item in (record.get("rounds") or [])
                        if item.get("verdict") == "PASS")
    lines = [f"# {_TITLE}", "", f"- 测试时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
             f"- 测试批次：{_BATCH}", f"- 套件规模：{_EXPECTED_CASE_COUNT} 用例",
             f"- 测试状态：通过 {passed} / 未通过 {failed} / 跳过 {skipped}",
             f"- 实测轮次：{passed_rounds}/{total_rounds} 通过",
             f"- 测试模型：{model_name}", f"- 芯片平台：{chip_name}",
             f"- 推理框架：{engine}", f"- 接入点：{base_url}", "", f"**{_SCOPE_NOTE}**", ""]
    bad = [record for record in records if record.get("verdict") == "FAIL"]
    lines.extend(["## 未通过用例", ""])
    if not bad:
        lines.extend(["无未通过用例。", ""])
    for record in bad:
        lines.append(f"1. **{record.get('title', '')}**")
        for failure in (record.get("failures") or [])[:20]:
            lines.append(f"   - {failure}")
        lines.append("")
    lines.extend(["## 用例明细", ""])
    for record in records:
        verdict = record.get("verdict") or "FAIL"
        mark = {"PASS": "通过", "FAIL": "未通过", "SKIP": "跳过"}.get(verdict, "未通过")
        lines.extend([f"### [{mark}] {record.get('title', '')}", "", f"**期望结果：** {record.get('expect', '')}", ""])
        if record.get("skip_reason"):
            lines.append(f"**跳过原因：** {record['skip_reason']}")
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            response = round_data.get("resp_body") or {}
            lines.extend([f"- 轮次 {number}：{_actual_summary(round_data)}", "",
                          "  <details><summary>请求体</summary>", "", "  ```json",
                          "  " + _request_display(round_data).replace("\n", "\n  "),
                          "  ```", "", "  </details>", "",
                          "  <details><summary>响应摘要</summary>", "", "  ```json",
                          "  " + _fmt_body(response, 1200).replace("\n", "\n  "),
                          "  ```", "", "  </details>", ""])
            raw_md = full_response_markdown(response)
            if raw_md:
                lines.extend([raw_md, ""])
            lines.extend(["", "  <details><summary>curl 复现</summary>", "", "  ```bash",
                          "  " + _curl_for_round(round_data).replace("\n", "\n  "),
                          "  ```", "", "  </details>", ""])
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
    html_path = os.path.join(out_dir, f"baiz_agdc2_145_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"baiz_agdc2_145_summary_{timestamp}.md")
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
        os.path.dirname(os.path.abspath(args.alluredir)), "baiz_agdc2_145_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
