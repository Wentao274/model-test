# -*- coding: utf-8 -*-
"""象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验报告生成器。

复用 CYTS 风格组件，输出专属 HTML + Markdown。报告包含总体结论、用例导航、
逐轮请求体、响应摘要、原始响应、缓存 usage、request id、flush 响应头与
判定、实测与期望、失败原因及 curl 复现。
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from base.raw_response_report import full_response_html, full_response_markdown
from base.xgyj_html_report import (
    _CSS, _curl_for_round as _default_curl_for_round, _esc, _fmt_body,
    _round_summary_line, load_records,
)

_TITLE = "象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验报告"
_BATCH = "象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验（tests/test_xygf_agdc2_204.py）"
_SCOPE_NOTE = (
    "范围声明：本报告覆盖普通 API 可验证的 3072 变尾、完整重发和 checkpoint "
    "余量行为；A07 仅覆盖单节点 L1 清除后的 DFKV L3 读取与变尾自愈。"
    "跨节点路由、本地条目主动驱逐和 Mamba state 跨节点共享未覆盖，"
    "全部通过不等于分布式 DFKV 验收完成。flush 接口明确成功不等于缓存"
    "已物理清除或跨节点全部清除；证据不足时仅记 REVIEW。"
)


def _curl_for_round(round_data: dict, base_url: str) -> str:
    """flush 使用录制的实际 URL/请求体，普通请求沿用既有 curl 生成逻辑。"""
    request_url = round_data.get("request_url")
    if not request_url:
        return _default_curl_for_round(round_data, base_url)
    method = round_data.get("request_method") or "POST"
    body = json.dumps(round_data.get("req_body") or {}, ensure_ascii=False)
    return " \\\n  ".join([
        f'curl -s -X {method} "{request_url}"',
        '-H "Content-Type: application/json"',
        '-H "Authorization: Bearer $API_KEY"',
        f"-d '{body}'",
    ])


def _round_flush_summary(round_data: dict) -> str:
    if round_data.get("round_kind") != "flush_l1":
        return ""
    response = round_data.get("resp_body") or {}
    verdict = response.get("flush_verdict") or "UNKNOWN"
    label = {
        "CONFIRMED": "接口明确成功",
        "REVIEW": "待核验",
        "FAIL": "失败",
    }.get(verdict, "未记录")
    content_type = response.get("content_type") or "N/A"
    evidence = response.get("flush_evidence") or "无判定说明"
    return f"；flush判定={label}；Content-Type={content_type}；{evidence}"


def _round_mod64_summary(round_data: dict) -> str:
    """逐轮展示缓存相关余量，仅观测，不参与用例判定。"""
    observation = (round_data.get("resp_body") or {}).get("cache_observation") or {}
    remainders = observation.get("mod64") or {}
    parts = []
    for label, key in (("prompt", "prompt_tokens"), ("cached", "cached_tokens"),
                       ("write", "cache_write_tokens")):
        value = remainders.get(key)
        if value is None:
            raw_value = observation.get(key)
            value = raw_value % 64 if isinstance(raw_value, int) and not isinstance(raw_value, bool) else None
        parts.append(f"{label}={value if value is not None else 'N/A'}")
    return "mod64：" + "，".join(parts)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    review = sum(1 for record in records if record.get("verdict") == "REVIEW")
    failed = total - passed - review
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    toc = ['<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>']
    rows = []
    sections = []
    for index, record in enumerate(records):
        verdict = record.get("verdict")
        mark = verdict if verdict in ("PASS", "FAIL", "REVIEW") else "FAIL"
        badge_text = {"PASS": "通过", "FAIL": "未通过", "REVIEW": "待核验"}[mark]
        toc.append(
            f"<a href='#case-{index}' title=\"{_esc(record.get('title', ''))}\">"
            f"<span class='t'>{_esc(record.get('title', ''))}</span>"
            f"<span class='badge {mark}'>{badge_text}</span></a>")
        rows.append(
            f"<tr><td>{_esc(record.get('ref', ''))}</td>"
            f"<td>{_esc(record.get('title', ''))}</td>"
            f"<td>{_esc(record.get('endpoint', ''))}</td>"
            f"<td>{_esc(record.get('status', ''))}</td>"
            f"<td><span class='badge {mark}'>{badge_text}</span></td></tr>")
        rounds_html = []
        actual_lines = []
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            scene = round_data.get("scene", "") or round_data.get("endpoint", "")
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · {_esc(scene)} "
                f"<span class='muted'>（{_esc(round_data.get('endpoint', ''))} "
                f"HTTP {_esc(round_data.get('status', '-'))}，"
                f"{_esc(round_data.get('elapsed', '-'))}s）</span></h3>"
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(round_data.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(round_data.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(round_data.get('resp_body') or {})}"
                f"<details><summary>curl 复现</summary><pre>{_esc(_curl_for_round(round_data, base_url))}</pre></details></div>")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}：{_esc(_round_summary_line(round_data))}"
                f"；{_esc(_round_mod64_summary(round_data))}"
                f"{_esc(_round_flush_summary(round_data))}")
        if not rounds_html:
            rounds_html.append(
                f"<details><summary>请求体</summary><pre>{_esc(_fmt_body(record.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary><pre>{_esc(_fmt_body(record.get('resp_body'), 1200))}</pre></details>"
                f"{full_response_html(record.get('resp_body') or {})}")
            actual_lines.append(_esc(_round_summary_line({
                "status": record.get("status"), "elapsed": record.get("elapsed"),
                "resp_body": record.get("resp_body") or {}})))
        actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                       + "<br>".join(actual_lines) + "</div>")
        expect_html = (f"<div class='expect'><b>期望结果：</b>{_esc(record.get('expect', ''))}</div>"
                       if record.get("expect") else "")
        failure_html = ("<h3>原因</h3><pre>"
                        + _esc("\n".join(record.get("failures") or [])) + "</pre>"
                        if record.get("failures") else "")
        sections.append(
            f"<section id='case-{index}'><h2>{_esc(record.get('title', ''))} "
            f"<span class='badge {mark}'>{badge_text}</span></h2>"
            f"<p class='muted'>追溯：{_esc(record.get('ref', ''))}</p>"
            f"{''.join(rounds_html)}{actual_html}{expect_html}{failure_html}</section>")
    overall = "未全部通过" if failed else ("存在待核验项" if review else "黑盒全部通过")
    toc_html = "<nav class='toc'><div class='toc-title'>用例导航</div>" + "".join(toc) + "</nav>"
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{_TITLE}</title>
<style>{_CSS + ".REVIEW{color:var(--n)}"}</style></head><body><main><div class="layout">{toc_html}<div class="content">
<h1>{_TITLE}</h1><p class="meta">测试时间：{now} ｜ 芯片平台：{_esc(chip_name)} ｜ 模型：
{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜ 接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2><div class="metrics">
<div class="metric"><b>{total}</b>复验用例</div><div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="REVIEW">{review}</b>待核验</div><div class="metric"><b class="FAIL">{failed}</b>未通过</div>
<div class="metric"><b>{overall}</b></div></div>
<p>本次共包含 {total} 个缓存变尾、恢复及 checkpoint 余量复验；其中 {passed} 个通过、{review} 个待核验、{failed} 个未通过。</p>
<p class="expect"><b>验收范围：</b>{_esc(_SCOPE_NOTE)}</p></section>
<section><h2>用例结果总览</h2><table><tr><th>追溯</th><th>用例</th><th>端点</th><th>HTTP</th><th>判定</th></tr>
{''.join(rows)}</table></section>{''.join(sections)}</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(records)
    passed = sum(1 for record in records if record.get("verdict") == "PASS")
    review = sum(1 for record in records if record.get("verdict") == "REVIEW")
    failed = total - passed - review
    status = "未全部通过" if failed else ("存在待核验项" if review else "黑盒全部通过")
    lines = [
        f"# {_TITLE}", "",
        f"- 测试时间：{now}（北京时间）",
        f"- 测试批次：{_BATCH}",
        f"- 测试状态：{status}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 接入点：{base_url}", "",
        "## 总体结论", "",
        f"本次共包含 {total} 个缓存变尾、恢复及 checkpoint 余量复验；其中 {passed} 个通过、{review} 个待核验、{failed} 个未通过。", "",
        f"**{_SCOPE_NOTE}**", "",
        "## 未通过用例", "",
    ]
    bad = [record for record in records if record.get("verdict") == "FAIL"]
    if bad:
        for record in bad:
            lines.append(f"1. **{record.get('title', '')}**（{record.get('ref', '')}）")
            for failure in (record.get("failures") or [])[:3]:
                lines.append(f"   - {failure}")
            lines.append("")
    else:
        lines.extend(["无未通过用例。", ""])
    review_records = [record for record in records if record.get("verdict") == "REVIEW"]
    if review_records:
        lines.extend(["## 待核验用例", ""])
        for record in review_records:
            lines.append(f"1. **{record.get('title', '')}**（{record.get('ref', '')}）")
            for note in (record.get("failures") or [])[:3]:
                lines.append(f"   - {note}")
            lines.append("")
    lines.extend(["## 用例明细", ""])
    for record in records:
        verdict = record.get("verdict")
        mark = "[PASS]" if verdict == "PASS" else ("[REVIEW]" if verdict == "REVIEW" else "[FAIL]")
        conclusion = {"PASS": "通过", "FAIL": "未通过", "REVIEW": "待核验"}.get(verdict, "未通过")
        lines.extend([
            f"### {mark} {record.get('title', '')}（{record.get('ref', '')}）", "",
            f"**结论：{conclusion}。**", "",
            f"**期望结果：** {record.get('expect', '')}", "",
            "**实测结果：**", "",
        ])
        for number, round_data in enumerate(record.get("rounds") or [], 1):
            scene = round_data.get("scene", "") or round_data.get("endpoint", "")
            lines.append(f"- 轮次 {number} · {scene}（{round_data.get('endpoint', '')}）："
                         f"{_round_summary_line(round_data)}；{_round_mod64_summary(round_data)}"
                         f"{_round_flush_summary(round_data)}")
            if round_data.get("round_kind") == "flush_l1":
                response = round_data.get("resp_body") or {}
                flush_detail = {
                    "status": response.get("status"),
                    "request_id": response.get("request_id"),
                    "content_type": response.get("content_type"),
                    "response_headers": response.get("response_headers") or {},
                    "json_response": response.get("json_response"),
                    "flush_verdict": response.get("flush_verdict"),
                    "flush_evidence": response.get("flush_evidence"),
                }
                lines.extend([
                    "", "  **flush_cache 响应与判定：**", "", "  ```json",
                    "  " + _fmt_body(flush_detail, 8000).replace("\n", "\n  "),
                    "  ```", "",
                ])
            raw_md = full_response_markdown(round_data.get("resp_body") or {})
            if raw_md:
                lines.extend(["", raw_md])
            lines.extend(["", "  <details><summary>curl 复现</summary>", "",
                          "  ```bash",
                          "  " + _curl_for_round(round_data, base_url).replace("\n", "\n  "),
                          "  ```", "", "  </details>", ""])
        if record.get("failures"):
            lines.extend(["", "**原因：** " + "；".join(record["failures"])])
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str, out_dir: str,
                     model_name: str = "", base_url: str = "",
                     chip_name: str = "", engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"xygf_agdc2_204_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"xygf_agdc2_204_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=_TITLE)
    parser.add_argument("--alluredir", required=True, help="allure-results 目录")
    parser.add_argument("--records", default=None, help="请求录制 JSON（默认 alluredir 同级 xygf_agdc2_204_records.json）")
    parser.add_argument("--out-dir", default=".", help="输出目录")
    parser.add_argument("--model", default="", help="模型服务名")
    parser.add_argument("--base-url", default="", help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "xygf_agdc2_204_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
