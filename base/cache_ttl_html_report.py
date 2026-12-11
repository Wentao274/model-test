# -*- coding: utf-8 -*-
"""独立缓存 TTL 套件 CYTS 风格 HTML/Markdown 报告生成器。

generate_reports(alluredir, records_path, out_dir, ...) 读取全轮次录制记录，
输出 cache_ttl_test_report_<ts>.html 与 cache_ttl_summary_<ts>.md。
默认记录文件为 alluredir 同级的 cache_ttl_records.json。

报告保留用例导航、总体结论、结果总览及逐轮请求体、响应摘要、curl、实测、
期望和失败详情。REVIEW/SKIP 不计入 FAIL；缓存响应头仅展示 msh-/x-msh-
前缀白名单；curl 始终使用 $API_KEY 或 $TTL_API_KEY 占位，不读取真实密钥。

离线重生成：python -m base.cache_ttl_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from base.raw_response_report import full_response_html, full_response_markdown

_TITLE = "缓存 TTL 专项测试报告"
_BATCH = "tests/test_cache_ttl.py"
_VERDICT_LABELS = {
    "PASS": "通过",
    "FAIL": "未通过",
    "REVIEW": "待复核",
    "SKIP": "跳过",
}

_CSS = """
:root{--bg:#fafaf9;--fg:#1c1917;--mut:#57534e;--card:#fff;--bd:#e7e5e4;--code:#f5f5f4;--p:#15803d;--f:#b91c1c;--r:#b45309;--s:#64748b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.7 -apple-system,'PingFang SC','Microsoft YaHei',sans-serif;overflow-wrap:anywhere}
main{max-width:1200px;margin:auto;padding:28px 18px}
h1{font-size:25px;margin:0 0 6px}h2{font-size:19px;margin:0 0 12px}h3{font-size:16px}
.meta,.muted{color:var(--mut)}.meta{overflow-wrap:anywhere}
section,.card{background:var(--card);border:1px solid var(--bd);border-radius:9px;padding:20px;margin:18px 0}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}
.metric{padding:14px 18px;background:white;border:1px solid var(--bd);border-radius:8px}
.metric b{display:block;font-size:28px}
.PASS{color:var(--p)}.FAIL{color:var(--f)}.REVIEW{color:var(--r)}.SKIP{color:var(--s)}
.badge{display:inline-block;border:1px solid;border-radius:20px;padding:1px 9px;font-size:12px;white-space:nowrap}
.badge.PASS{color:var(--p)}.badge.FAIL{color:var(--f)}.badge.REVIEW{color:var(--r)}.badge.SKIP{color:var(--s)}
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
    """读取录制记录；路径为空或文件不存在时返回空列表。"""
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


def _verdict(record: dict) -> str:
    """未知或缺失判定保守归为 REVIEW，避免误计为 FAIL。"""
    verdict = str(record.get("verdict") or "").upper()
    return verdict if verdict in _VERDICT_LABELS else "REVIEW"


def _badge(verdict: str) -> str:
    return (f"<span class='badge {verdict}'>"
            f"{_VERDICT_LABELS[verdict]}</span>")


def _stats(records: List[dict]) -> Dict[str, int]:
    verdicts = [_verdict(record) for record in records]
    return {
        "total": len(records),
        "passed": verdicts.count("PASS"),
        "failed": verdicts.count("FAIL"),
        "review": verdicts.count("REVIEW"),
        "skipped": verdicts.count("SKIP"),
    }


def _overall(stats: Dict[str, int]) -> Tuple[str, str]:
    """总体结论只由是否存在 FAIL 决定，REVIEW/SKIP 不等同失败。"""
    if stats["failed"]:
        return "存在失败用例", "FAIL"
    return "无失败用例", "PASS"


def _cache_headers(headers: Any) -> Dict[str, Any]:
    """仅保留 msh-/x-msh- 前缀白名单内的缓存相关响应头。"""
    if not isinstance(headers, dict):
        return {}
    return {
        str(key): value for key, value in headers.items()
        if str(key).lower().startswith(("msh-", "x-msh-"))
    }


def _response_for_display(rd: dict) -> Any:
    """响应摘要同样执行响应头白名单过滤，避免原始头经摘要泄漏。"""
    resp = rd.get("resp_body")
    if not isinstance(resp, dict) or "msh_headers" not in resp:
        return resp
    displayed = dict(resp)
    displayed["msh_headers"] = _cache_headers(resp.get("msh_headers"))
    return displayed


def _cache_header_summary(rd: dict) -> Optional[str]:
    resp = rd.get("resp_body")
    if not isinstance(resp, dict) or "msh_headers" not in resp:
        return None
    return json.dumps(_cache_headers(resp.get("msh_headers")),
                      ensure_ascii=False)


def _curl_for_round(rd: dict, base_url: str) -> str:
    """重建 curl；认证信息只使用受支持的环境变量占位符。"""
    endpoint = rd.get("endpoint") or "chat"
    path = {"chat": "/v1/chat/completions",
            "responses": "/v1/responses",
            "anthropic": "/anthropic/v1/messages",
            "messages": "/anthropic/v1/messages",
            "raw_messages": "/v1/messages"}.get(
                endpoint, "/v1/chat/completions")
    url = f"{(base_url or '').rstrip('/')}{path}"
    body = json.dumps(rd.get("req_body") or {}, ensure_ascii=False)
    key_ref = {"TTL_API_KEY": "$TTL_API_KEY",
               "TTL_API_KEY_3": "$TTL_API_KEY_3",
               "INVALID_API_KEY": "$INVALID_API_KEY"}.get(
                   rd.get("auth_env"), "$API_KEY")
    parts = [f'curl -s -X POST "{url}"',
             '-H "Content-Type: application/json"']
    if endpoint in ("anthropic", "messages", "raw_messages"):
        parts.append(f'-H "x-api-key: {key_ref}"')
        parts.append('-H "anthropic-version: 2023-06-01"')
        request_headers = rd.get("request_headers") or {}
        beta = next((value for key, value in request_headers.items()
                     if str(key).lower() == "anthropic-beta"), None)
        if beta:
            parts.append(f'-H "anthropic-beta: {beta}"')
    else:
        parts.append(f'-H "Authorization: Bearer {key_ref}"')
    parts.append(f"-d '{body}'")
    return " \\\n  ".join(parts)


def _usage_highlights(usage: Any) -> str:
    """提取 usage 中思考/缓存类要点（k=v 串，递归；无则空）。"""
    hits: List[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                lower_key = str(key).lower()
                if any(token in lower_key for token in
                       ("thinking", "reasoning", "cache", "ephemeral")):
                    if isinstance(value, (int, float, str)):
                        hits.append(f"{key}={value}")
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(usage or {})
    return "，".join(hits)


def _round_summary_line(rd: dict) -> str:
    """一轮实测：HTTP/耗时/实际等待/缓存头/usage/正文或错误摘要。"""
    status = rd.get("status")
    parts = [f"HTTP {status if status is not None else '-'}"]
    if rd.get("elapsed") is not None:
        parts.append(f"{rd['elapsed']}s")
    if rd.get("wait_seconds") is not None:
        parts.append(f"实际等待={rd['wait_seconds']}s")
    resp = rd.get("resp_body") or {}
    if not isinstance(resp, dict):
        resp = {"text_head": str(resp)}
    if resp.get("finish") is not None:
        parts.append(f"finish={resp['finish']}")
    if resp.get("block_types"):
        parts.append(f"块序列={resp['block_types']}")
    headers = _cache_header_summary(rd)
    if headers is not None:
        parts.append(f"缓存响应头={headers}")
    highlights = _usage_highlights(resp.get("usage"))
    if highlights:
        parts.append(highlights)
    content = str(resp.get("content") or "").strip()
    if content:
        parts.append(f"正文={content[:80]!r}")
    elif status is not None and status != 200:
        head = str(resp.get("text_head") or "").strip()
        if head:
            parts.append(f"响应截={head[:100]!r}")
    return "；".join(parts)


def _failures_text(failures: Any) -> str:
    if isinstance(failures, list):
        return "\n".join(str(item) for item in failures)
    return str(failures)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    """构造含导航、统计、总览和全轮次明细的完整 HTML。"""
    stats = _stats(records)
    overall, overall_class = _overall(stats)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    rows = []
    for record in records:
        verdict = _verdict(record)
        rows.append(
            f"<tr><td>{_esc(record.get('ref', '') or '')}</td>"
            f"<td>{_esc(record.get('title', ''))}</td>"
            f"<td>{_esc(record.get('endpoint', '') or '')}</td>"
            f"<td>{_esc(record.get('status', '') if record.get('status') is not None else '')}</td>"
            f"<td>{_badge(verdict)}</td></tr>")

    details = []
    for index, record in enumerate(records):
        verdict = _verdict(record)
        rounds_html = []
        for number, rd in enumerate(record.get("rounds") or [], 1):
            wait_html = ""
            if rd.get("wait_seconds") is not None:
                wait_html = f"，实际等待 {_esc(rd['wait_seconds'])}s"
            headers_html = ""
            if _cache_header_summary(rd) is not None:
                headers_html = (
                    "<details><summary>缓存相关响应头"
                    "（msh-/x-msh- 白名单）</summary><pre>"
                    f"{_esc(_cache_header_summary(rd))}</pre></details>")
            rounds_html.append(
                f"<div class='card'><h3>轮次 {number} · "
                f"{_esc(rd.get('scene', '') or rd.get('endpoint', ''))} "
                f"<span class='muted'>（{_esc(rd.get('endpoint', ''))} "
                f"HTTP {_esc(rd.get('status') if rd.get('status') is not None else '-')}，"
                f"{_esc(rd.get('elapsed') if rd.get('elapsed') is not None else '-')}s"
                f"{wait_html}）</span></h3>"
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(rd.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(_response_for_display(rd), 1200))}</pre></details>"
                f"{full_response_html(rd.get('resp_body'))}"
                f"{headers_html}"
                f"<details><summary>curl 复现</summary>"
                f"<pre>{_esc(_curl_for_round(rd, base_url))}</pre></details>"
                f"</div>")
        if not rounds_html:
            rounds_html.append(
                "<div class='card'><h3>请求汇总 "
                "<span class='muted'>（未录制 rounds）</span></h3>"
                f"<details><summary>请求体</summary>"
                f"<pre>{_esc(_fmt_body(record.get('req_body')))}</pre></details>"
                f"<details><summary>响应摘要</summary>"
                f"<pre>{_esc(_fmt_body(_response_for_display(record), 1200))}</pre></details>"
                f"{full_response_html(record.get('resp_body'))}"
                f"<details><summary>curl 复现</summary>"
                f"<pre>{_esc(_curl_for_round(record, base_url))}</pre></details>"
                "</div>")

        actual_lines = []
        for number, rd in enumerate(record.get("rounds") or [], 1):
            scene = rd.get("scene", "") or rd.get("endpoint", "")
            actual_lines.append(
                f"轮次 {number} · {_esc(scene)}："
                f"{_esc(_round_summary_line(rd))}")
        if not actual_lines and (record.get("status") is not None
                                 or record.get("resp_body") is not None):
            actual_lines.append(_esc(_round_summary_line(record)))
        actual_html = ""
        if actual_lines:
            actual_html = ("<div class='actual'><b>实测结果：</b><br>"
                           + "<br>".join(actual_lines) + "</div>")
        expect_html = ""
        if record.get("expect"):
            expect_html = (f"<div class='expect'><b>期望结果：</b>"
                           f"{_esc(record['expect'])}</div>")
        failures_html = ""
        if record.get("failures"):
            failures_html = ("<h3>失败详情</h3><pre>"
                             + _esc(_failures_text(record["failures"]))
                             + "</pre>")
        ref_html = (f"<p class='muted'>追溯：{_esc(record['ref'])}</p>"
                    if record.get("ref") else "")
        details.append(
            f"<section id='case-{index}'><h2>{_esc(record.get('title', ''))} "
            f"{_badge(verdict)}</h2>{ref_html}{''.join(rounds_html)}"
            f"{actual_html}{expect_html}{failures_html}</section>")

    toc_links = [
        '<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>'
    ]
    for index, record in enumerate(records):
        toc_links.append(
            f"<a href='#case-{index}' title=\"{_esc(record.get('title', ''))}\">"
            f"<span class='t'>{_esc(record.get('title', ''))}</span>"
            f"{_badge(_verdict(record))}</a>")
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>"
                + "".join(toc_links) + "</nav>")

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{_TITLE}</title>
<style>{_CSS}</style></head><body><main>
<div class="layout">{toc_html}
<div class="content">
<h1>{_TITLE}</h1>
<p class="meta">测试时间：{now} ｜ 测试批次：{_BATCH} ｜ 芯片平台：
{_esc(chip_name)} ｜ 模型：{_esc(model_name)} ｜ 推理框架：{_esc(engine)} ｜
接入点：{_esc(base_url)}</p>
<section id="top"><h2>总体结论</h2>
<div class="metrics">
<div class="metric"><b>{stats['total']}</b>用例总数</div>
<div class="metric"><b class="PASS">{stats['passed']}</b>通过</div>
<div class="metric"><b class="FAIL">{stats['failed']}</b>失败</div>
<div class="metric"><b class="REVIEW">{stats['review']}</b>待复核</div>
</div>
<p><b class="{overall_class}">{overall}</b>。本次共包含 {stats['total']} 个缓存 TTL 专项用例；
其中 {stats['passed']} 个通过、{stats['failed']} 个失败、{stats['review']} 个待复核、
{stats['skipped']} 个跳过。总体结论仅依据是否存在 FAIL，REVIEW/SKIP 不计为失败。</p>
</section>
<section><h2>用例结果总览</h2>
<table><tr><th>追溯</th><th>用例</th><th>端点</th><th>HTTP</th><th>判定</th></tr>
{''.join(rows)}
</table></section>
{''.join(details)}
</div></div></main></body></html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    """构造含统计、总览、全轮实测/请求/响应/curl 及失败详情的 MD。"""
    stats = _stats(records)
    overall, _ = _overall(stats)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"# {_TITLE}",
        "",
        f"- 测试时间：{now}（北京时间）",
        f"- 测试批次：{_BATCH}",
        f"- 测试状态：{overall}",
        f"- 测试模型：{model_name}",
        f"- 芯片平台：{chip_name}",
        f"- 推理框架：{engine}",
        f"- 接入点：{base_url}",
        "",
        "## 总体结论",
        "",
        f"**{overall}。** 本次共包含 {stats['total']} 个缓存 TTL 专项用例；其中 "
        f"{stats['passed']} 个通过、{stats['failed']} 个失败、"
        f"{stats['review']} 个待复核、{stats['skipped']} 个跳过。",
        "总体结论仅依据是否存在 FAIL，REVIEW/SKIP 不计为失败。",
        "",
        "## 用例结果总览",
        "",
        "| 追溯 | 用例 | 端点 | HTTP | 判定 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for record in records:
        verdict = _verdict(record)
        status = record.get("status") if record.get("status") is not None else "-"
        lines.append(
            f"| {record.get('ref', '') or ''} | {record.get('title', '')} | "
            f"{record.get('endpoint', '') or ''} | {status} | "
            f"[{verdict}] {_VERDICT_LABELS[verdict]} |")

    lines.extend(["", "## 失败用例", ""])
    failed_records = [record for record in records
                      if _verdict(record) == "FAIL"]
    if failed_records:
        for record in failed_records:
            ref = f"（{record['ref']}）" if record.get("ref") else ""
            lines.append(f"1. **[FAIL] {record.get('title', '')}**{ref}")
            for failure in (record.get("failures") or [])[:3]:
                lines.append(f"   - {failure}")
            lines.append("")
    else:
        lines.extend(["无 FAIL 用例。", ""])

    lines.extend(["## 用例明细", ""])
    for record in records:
        verdict = _verdict(record)
        ref = f"（{record['ref']}）" if record.get("ref") else ""
        lines.extend([
            f"### [{verdict}] {record.get('title', '')}{ref}",
            "",
            f"**结论：{_VERDICT_LABELS[verdict]}。**",
            "",
            "**实测结果：**",
            "",
        ])
        rounds = record.get("rounds") or []
        if rounds:
            for number, rd in enumerate(rounds, 1):
                scene = rd.get("scene", "") or rd.get("endpoint", "")
                lines.append(
                    f"- 轮次 {number} · {scene}（{rd.get('endpoint', '')}）："
                    f"{_round_summary_line(rd)}")
                lines.extend([
                    "",
                    "  <details><summary>请求体</summary>",
                    "",
                    "  ```json",
                    "  " + _fmt_body(rd.get("req_body")).replace(
                        "\n", "\n  "),
                    "  ```",
                    "",
                    "  </details>",
                    "",
                    "  <details><summary>响应摘要</summary>",
                    "",
                    "  ```json",
                    "  " + _fmt_body(_response_for_display(rd), 1200).replace(
                        "\n", "\n  "),
                    "  ```",
                    "",
                    "  </details>",
                    "",
                    full_response_markdown(rd.get("resp_body")),
                    "",
                    "  <details><summary>curl 复现</summary>",
                    "",
                    "  ```bash",
                    "  " + _curl_for_round(rd, base_url).replace(
                        "\n", "\n  "),
                    "  ```",
                    "",
                    "  </details>",
                    "",
                ])
        else:
            if (record.get("status") is not None
                    or record.get("resp_body") is not None):
                lines.append(f"- 请求汇总：{_round_summary_line(record)}")
            else:
                lines.append("- 未录制请求轮次。")
            lines.extend([
                "",
                "<details><summary>请求体</summary>",
                "",
                "```json",
                _fmt_body(record.get("req_body")),
                "```",
                "",
                "</details>",
                "",
                "<details><summary>响应摘要</summary>",
                "",
                "```json",
                _fmt_body(_response_for_display(record), 1200),
                "```",
                "",
                "</details>",
                "",
                full_response_markdown(record.get("resp_body"), indent=""),
                "",
                "<details><summary>curl 复现</summary>",
                "",
                "```bash",
                _curl_for_round(record, base_url),
                "```",
                "",
                "</details>",
                "",
            ])
        if record.get("expect"):
            lines.extend([f"**期望结果：** {record['expect']}", ""])
        if record.get("failures"):
            lines.extend([
                "**失败详情：**",
                "",
                "```text",
                _failures_text(record["failures"]),
                "```",
                "",
            ])
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    """生成 HTML + MD，返回 (html_path, md_path)。"""
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"cache_ttl_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"cache_ttl_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(
            records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="独立缓存 TTL 套件 CYTS 风格 HTML/Markdown 报告生成器")
    parser.add_argument("--alluredir", required=True,
                        help="allure-results 目录")
    parser.add_argument("--records", default=None,
                        help="请求录制记录 JSON（默认 alluredir 同级 "
                             "cache_ttl_records.json）")
    parser.add_argument("--out-dir", default=".",
                        help="输出目录（默认当前目录）")
    parser.add_argument("--model", default="", help="模型服务名")
    parser.add_argument("--base-url", default="", help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "cache_ttl_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
