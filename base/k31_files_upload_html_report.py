# -*- coding: utf-8 -*-
"""Kimi K3.1 Files API 功能验收专属 HTML+Markdown 报告。"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from base.api_client import split_base_url
from base.cyts_agdc2_154_html_report import _CSS, _esc, _fmt_body, load_records
from base.raw_response_report import full_response_html, full_response_markdown

_TITLE = "Kimi K3.1 Files API 功能验收报告"
_BATCH = "Kimi Files（tests/test_k31_files_upload.py）"
_EXPECTED_CASE_COUNT = 48
_BASE_ROUND_COUNT = 117
_SECONDARY_KEY_ENV = "K31_FILES_SECONDARY_API_KEY"
_INACTIVE_KEY_ENV = "K31_FILES_INACTIVE_API_KEY"
_LIMIT_ENV = "K31_FILES_RUN_LIMIT_TESTS"
_RATE_KEY_ENV = "K31_FILES_RATE_API_KEY"
_QUOTA_KEY_ENV = "K31_FILES_QUOTA_API_KEY"
_LONG_TESTS_ENV = "K31_FILES_RUN_LONG_TESTS"
_EXPIRED_FILE_ID_ENV = "K31_FILES_EXPIRED_FILE_ID"
_SCOPE_NOTE = (
    "仅功能验收：五种图片格式及真实AI_Agent.png上传/查询/引用/删除、MP4/MOV上传与引用、purpose/格式/跨模态扩展名错误、"
    "100MiB边界、500/501秒及多视频累计时长、删除后失效、内容块/流式/重复引用、存储地址泄露检查、401/引用错误/过期文件、跨账号隔离、上传频率/并发/时长限制及图片/视频配额与删除释放。"
    "不包含性能、压力、过期存储回收、Responses/Anthropic未确认请求结构或多节点内部机制。"
)


def expected_round_count() -> int:
    count = _BASE_ROUND_COUNT
    if os.environ.get(_SECONDARY_KEY_ENV):
        count += 4
    if os.environ.get(_INACTIVE_KEY_ENV):
        count += 2  # 未开通上传1 + 未开通引用1
    if os.environ.get(_LIMIT_ENV) == "1" and os.environ.get(_RATE_KEY_ENV):
        count += 61
    if os.environ.get(_QUOTA_KEY_ENV):
        count += 243  # 图片配额/删除释放204 + 视频配额34 + 并发5
        if os.environ.get(_LONG_TESTS_ENV) == "1":
            count += 1
    if os.environ.get(_EXPIRED_FILE_ID_ENV):
        count += 2
    return count


def _curl_for_round(round_data: dict, base_url: str) -> str:
    path = round_data.get("path") or "/v1/files"
    root_url, _ = split_base_url(base_url)
    url = f"{root_url}{path}"
    method = round_data.get("method") or "POST"
    req_body = round_data.get("req_body") or {}
    auth_env = round_data.get("auth_env")
    if auth_env is None:
        auth_env = "API_KEY"
    lines = [f'curl -sS -X {method} "{url}"']
    if auth_env:
        lines.append(f'-H "Authorization: Bearer ${auth_env}"')
    multipart = req_body.get("multipart") if isinstance(req_body, dict) else None
    if multipart:
        purpose = multipart.get("purpose")
        if purpose != "<omitted>":
            lines.append(f'-F "purpose={purpose}"')
        filename = (multipart.get("file") or {}).get("filename") or "upload.bin"
        lines.append(f'-F "file=@/path/to/{filename}"')
    elif method == "POST":
        body = json.dumps(req_body, ensure_ascii=False)
        lines.extend(['-H "Content-Type: application/json"', f"-d '{body}'"])
    return " \\\n  ".join(lines)


def _actual_summary(round_data: dict) -> str:
    response = round_data.get("resp_body") or {}
    data = response.get("data") or {}
    parts = [f"HTTP {round_data.get('status')}", f"{round_data.get('elapsed')}s"]
    if isinstance(data, dict):
        if data.get("id"):
            parts.append(f"id={data['id']}")
        if data.get("purpose"):
            parts.append(f"purpose={data['purpose']}")
        if data.get("bytes") is not None:
            parts.append(f"bytes={data['bytes']}")
        if data.get("status"):
            parts.append(f"status={data['status']}")
        if data.get("error"):
            parts.append(f"error={str(data['error'])[:200]}")
    if response.get("request_id"):
        parts.append(f"rid={response['request_id']}")
    if round_data.get("verdict"):
        parts.append(f"本轮={round_data['verdict']}")
    return "；".join(str(part) for part in parts)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = sum(1 for record in records if record.get("verdict") == "FAIL")
    skipped = sum(1 for record in records if record.get("verdict") == "SKIP")
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(
        1 for record in records for item in (record.get("rounds") or [])
        if item.get("verdict") == "PASS")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    toc = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    rows = []
    sections = []
    for index, record in enumerate(records):
        verdict = record.get("verdict")
        mark = verdict if verdict in {"PASS", "FAIL", "SKIP"} else "FAIL"
        badge_text = {"PASS": "通过", "FAIL": "未通过", "SKIP": "跳过"}[mark]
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
                    + _esc("\n".join(round_data["failures"])) + "</pre></details>")
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · {_esc(scene)} "
                f"<span class='badge {round_mark}'>{round_badge}</span> "
                f"<span class='muted'>（HTTP {_esc(round_data.get('status') if round_data.get('status') is not None else '-')}，"
                f"{_esc(round_data.get('elapsed') if round_data.get('elapsed') is not None else '-')}s）</span></h3>"
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(round_data.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(response, 1200))}</pre></details>"
                f"{full_response_html(response)}{failure_html}"
                f"<details><summary>curl 复现</summary><pre>{_esc(_curl_for_round(round_data, base_url))}</pre></details></div>")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}：{_esc(_actual_summary(round_data))}")
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        expect_html = (f"<div class='expect'><b>期望结果：</b>{_esc(record['expect'])}</div>"
                       if record.get("expect") else "")
        skip_html = (f"<div class='expect'><b>跳过原因：</b>{_esc(record['skip_reason'])}</div>"
                     if record.get("skip_reason") else "")
        failure_html = ""
        if record.get("failures"):
            failure_html = ("<h3>失败原因</h3><pre>"
                            + _esc("\n".join(record["failures"])) + "</pre>")
        sections.append(
            f"<section id='case-{index}'><h2>{_esc(title)} "
            f"<span class='badge {mark}'>{badge_text}</span></h2>"
            f"<p class='muted'>追溯：{_esc(record.get('ref', ''))}</p>"
            f"{''.join(rounds_html)}{actual_html}{expect_html}{skip_html}{failure_html}</section>")
    complete = total == _EXPECTED_CASE_COUNT and passed + failed + skipped == total
    overall = ("无有效记录" if total == 0 else
               "未全部通过" if failed or not complete else
               "通过（含跳过）" if skipped else "全部通过")
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>"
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
<div class="metric"><b class="SKIP">{skipped}</b>跳过</div>
<div class="metric"><b>{passed_rounds}/{total_rounds}</b>通过轮次（应有 {expected_round_count()} 轮）</div>
<div class="metric"><b>{overall}</b></div></div>
<p class="expect"><b>验收范围：</b>{_esc(_SCOPE_NOTE)}</p></section>
<section><h2>用例结果总览</h2><table><tr><th>追溯</th><th>用例</th><th>轮数</th><th>判定</th></tr>
{''.join(rows)}</table></section>{''.join(sections)}</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    failed = sum(1 for record in records if record.get("verdict") == "FAIL")
    skipped = sum(1 for record in records if record.get("verdict") == "SKIP")
    total_rounds = sum(len(record.get("rounds") or []) for record in records)
    passed_rounds = sum(
        1 for record in records for item in (record.get("rounds") or [])
        if item.get("verdict") == "PASS")
    complete = total == _EXPECTED_CASE_COUNT and passed + failed + skipped == total
    overall = ("无有效记录" if total == 0 else
               "未全部通过" if failed or not complete else
               "通过（含跳过）" if skipped else "全部通过")
    lines = [
        f"# {_TITLE}", "",
        f"- 测试时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
        f"- 测试批次：{_BATCH}",
        f"- 套件规模：{_EXPECTED_CASE_COUNT} 用例，{expected_round_count()} 轮",
        f"- 测试状态：{overall}",
        f"- 实测轮次：{passed_rounds}/{total_rounds} 通过",
        f"- 跳过用例：{skipped}",
        f"- 测试模型：{model_name}", f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}", f"- 接入点：{base_url}", "",
        f"**{_SCOPE_NOTE}**", "", "## 未通过用例", "",
    ]
    bad = [record for record in records if record.get("verdict") == "FAIL"]
    if not bad:
        lines.extend(["无未通过用例；SKIP 场景在用例明细中单独列出。", ""])
    for record in bad:
        lines.append(f"1. **{record.get('title', '')}**（{record.get('ref', '')}）")
        for failure in (record.get("failures") or [])[:20]:
            lines.append(f"   - {failure}")
        lines.append("")
    lines.extend(["## 用例明细", ""])
    for record in records:
        mark = {"PASS": "通过", "FAIL": "未通过", "SKIP": "跳过"}.get(
            record.get("verdict"), "未通过")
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
                "  <details><summary>响应摘要</summary>", "", "  ```json",
                "  " + _fmt_body(response, 1200).replace("\n", "\n  "),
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
        if record.get("skip_reason"):
            lines.append(f"**跳过原因：** {record['skip_reason']}")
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
    html_path = os.path.join(out_dir, f"k31_files_upload_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"k31_files_upload_summary_{timestamp}.md")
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
        "k31_files_upload_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
