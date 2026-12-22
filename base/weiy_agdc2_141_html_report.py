# -*- coding: utf-8 -*-
"""唯元 AGDC2-141 协议工具与缓存 TTL 核验套件报告生成器。

输入 tests 套件录制的 weiy_records.json，输出 stone 色系的 HTML 报告和
供 Jenkins 邮件提取的 Markdown 汇总。每个用例可包含缓存写入、回读、跨档
等多轮请求；HTML/MD 均逐轮呈现，不以末轮汇总替代完整过程。请求体、响应
摘要和 curl 复现命令在 HTML 中折叠展示，密钥统一以 $API_KEY 占位。

离线重生成：
python -m base.weiy_agdc2_141_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
[--chip <芯片平台>] [--engine <推理框架>]
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, List, Optional, Tuple

from base.raw_response_report import full_response_html, full_response_markdown


_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"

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
.PASS{color:var(--p)}.FAIL{color:var(--f)}.REVIEW,.SKIP{color:var(--n)}
.badge{display:inline-block;border:1px solid;border-radius:20px;padding:1px 9px;font-size:12px;white-space:nowrap}
.badge.PASS{color:var(--p)}.badge.FAIL{color:var(--f)}.badge.SKIP{color:var(--n)}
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
    """转义 HTML 文本及属性值。"""
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> List[dict]:
    """读取录制记录；路径为空或文件不存在时返回空列表。"""
    if not path or not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _json_text(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def _fmt_body(obj: Any, limit: int = 2400) -> str:
    if obj is None:
        return "(无)"
    if isinstance(obj, str):
        text = obj
    else:
        try:
            text = json.dumps(obj, ensure_ascii=False, indent=1)
        except (TypeError, ValueError):
            text = str(obj)
    if len(text) > limit:
        return text[:limit] + "\n……（内容已截断）"
    return text


def _excerpt(value: Any, limit: int = 120) -> str:
    """将正文、思考或错误内容整理为适合单行摘要的文本。"""
    if value is None:
        return ""
    text = value if isinstance(value, str) else _json_text(value)
    text = " ".join(text.split())
    return text[:limit] + ("……" if len(text) > limit else "")


def _response(rd: dict) -> dict:
    resp = rd.get("resp_body")
    return resp if isinstance(resp, dict) else {}


def _curl_for_round(rd: dict, base_url: str, protocol: str = "",
                    path: str = "") -> str:
    """按轮次协议重建 curl，认证密钥仅以 $API_KEY 占位。"""
    endpoint = rd.get("endpoint") or protocol or "chat"
    default_path = {
        "anthropic": "/anthropic/v1/messages",
        "messages": "/v1/messages",
        "responses": "/v1/responses",
        "chat": "/v1/chat/completions",
    }.get(endpoint, "/v1/chat/completions")
    request_path = rd.get("path") or path or default_path
    url = ((base_url or "").rstrip("/") + "/"
           + str(request_path).lstrip("/"))
    body = _json_text(rd.get("req_body") or {})
    parts = [
        'curl -s -X POST "{}"'.format(url),
        '-H "Content-Type: application/json"',
    ]
    auth_style = rd.get("auth_style") or ""
    if auth_style == "bearer":
        parts.append('-H "Authorization: Bearer $API_KEY"')
    elif auth_style == "x-api-key" or endpoint in ("anthropic", "messages"):
        parts.append('-H "x-api-key: $API_KEY"')
        parts.append('-H "anthropic-version: 2023-06-01"')
    else:
        parts.append('-H "Authorization: Bearer $API_KEY"')
    parts.append("-d '{}'".format(body))
    return " \\\n  ".join(parts)


def _curl_for_case(case: dict, rd: dict, base_url: str) -> str:
    """为实际轮次选择路径；跨协议轮次不误用末轮 path。"""
    protocol = case.get("protocol") or ""
    endpoint = rd.get("endpoint") or protocol or "chat"
    path = rd.get("path") or ""
    if not path and (not protocol or endpoint == protocol):
        path = case.get("path") or ""
    return _curl_for_round(rd, base_url, protocol=protocol, path=path)


def _usage_highlights(usage: Any) -> str:
    """递归提取 usage 中缓存、思考类标量字段。"""
    hits: List[str] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                lower_key = str(key).lower()
                if any(token in lower_key for token in (
                        "thinking", "reasoning", "cache", "ephemeral")):
                    if isinstance(value, (int, float, str, bool)):
                        hits.append("{}={}".format(key, value))
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(usage or {})
    return "，".join(hits)


def _round_summary_line(rd: dict) -> str:
    """一轮实测摘要：传输状态、usage、正文/错误及工具块要点。"""
    resp = _response(rd)
    status = rd.get("status")
    if status is None:
        status = resp.get("status")
    elapsed = rd.get("elapsed")
    finish = resp.get("finish")
    parts = [
        "HTTP {}".format(status if status is not None else "-"),
        "耗时 {}s".format(elapsed if elapsed is not None else "-"),
        "finish={}".format(finish if finish is not None else "-"),
    ]
    if resp.get("terminal_event"):
        parts.append(str(resp["terminal_event"]))
    elif resp.get("done") is True:
        parts.append("[DONE]")
    elif resp.get("done") is False:
        parts.append("done=False")
    timing = resp.get("timing_metrics") or {}
    if timing:
        if timing.get("request_character_count") is not None:
            parts.append("请求字符数={}".format(timing["request_character_count"]))
        if timing.get("response_headers_elapsed") is not None:
            parts.append("响应头={}s".format(timing["response_headers_elapsed"]))
        parts.append("首字节={}s；完成={}s".format(
            timing.get("first_byte_elapsed")
            if timing.get("first_byte_elapsed") is not None else "-",
            timing.get("completion_elapsed")
            if timing.get("completion_elapsed") is not None else "-"))
        parts.append("网络块={}".format(timing.get("network_chunk_count", "-")))
        if timing.get("transport_mode") == "sse":
            parts.append("SSE帧={}；正文块={}".format(
                timing.get("stream_frame_count", "-"),
                timing.get("content_chunk_count", "-")))
        if timing.get("max_inter_chunk_gap_elapsed") is not None:
            parts.append("最大块间隔={}s".format(
                timing["max_inter_chunk_gap_elapsed"]))
    key_observation = resp.get("prompt_cache_key_observation") or {}
    if key_observation:
        parts.append("prompt_cache_key回显={}；匹配={}".format(
            "存在" if key_observation.get("response_field_present") else "缺失",
            key_observation.get("matches_request")))
    if resp.get("block_types"):
        parts.append("块序列={}".format(_json_text(resp["block_types"])))
    if resp.get("tool_calls"):
        parts.append("工具调用={}".format(
            _excerpt(resp["tool_calls"], 180)))
    usage = _usage_highlights(resp.get("usage"))
    parts.append("usage 缓存/思考要点={}".format(usage or "无"))

    content = _excerpt(resp.get("content"), 100)
    reasoning = _excerpt(resp.get("reasoning"), 100)
    text_head = _excerpt(resp.get("text_head"), 140)
    error = _excerpt(resp.get("error"), 140)
    if content:
        parts.append("正文={}".format(content))
    if reasoning:
        parts.append("思考={}".format(reasoning))
    if text_head and (not content or status != 200):
        parts.append("响应/错误摘要={}".format(text_head))
    if error:
        parts.append("错误={}".format(error))
    if not content and not text_head and not error:
        parts.append("正文/错误摘要=无")
    return "；".join(parts)


def _header_summary_line(rd: dict) -> str:
    """提取响应头计数、缓存计量头及可用的协议追溯信息。"""
    resp = _response(rd)
    header_count = resp.get("header_count", rd.get("header_count"))
    msh_headers = resp.get("msh_headers", rd.get("msh_headers"))
    parts = ["header_count={}；msh_headers={}".format(
        header_count if header_count is not None else "-",
        _json_text(msh_headers) if msh_headers is not None else "(无)")]
    if resp.get("content_type") is not None:
        parts.append("content_type={}".format(resp["content_type"]))
    if resp.get("request_id") is not None:
        parts.append("request_id={}".format(resp["request_id"]))
    return "；".join(parts)


def _failures_text(failures: Any) -> str:
    if isinstance(failures, list):
        return "\n".join(str(item) for item in failures)
    return str(failures)


def _verdict(record: dict, support_non_gate: bool = False) -> Tuple[str, str]:
    """默认保持既有 PASS/FAIL；仅显式套件启用 REVIEW/SKIP。"""
    verdict = str(record.get("verdict") or "FAIL").upper()
    if verdict not in ("PASS", "FAIL", "REVIEW", "SKIP"):
        verdict = "FAIL"
    if not support_non_gate and verdict in ("REVIEW", "SKIP"):
        verdict = "FAIL"
    return verdict, {"PASS": "通过", "FAIL": "不通过",
                     "REVIEW": "观察", "SKIP": "跳过"}[verdict]


def _verdict_counts(records: List[dict],
                    support_non_gate: bool = False) -> Tuple[int, int, int, int]:
    verdicts = [_verdict(record, support_non_gate)[0] for record in records]
    return (verdicts.count("PASS"), verdicts.count("FAIL"),
            verdicts.count("REVIEW"), verdicts.count("SKIP"))


def _verdict_badge(record: dict, support_non_gate: bool = False) -> str:
    verdict, text = _verdict(record, support_non_gate)
    return '<span class="badge {}">{}</span>'.format(verdict, text)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str,
               support_non_gate: bool = False) -> str:
    """构造完整 HTML；rounds 为空时回退到用例末轮汇总字段。"""
    total = len(records)
    passed, failed, review, skipped = _verdict_counts(
        records, support_non_gate)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    rows = []
    for record in records:
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _esc(record.get("cid", "")),
                _esc(record.get("title", "")),
                _esc(record.get("rule", "")),
                _esc(record.get("protocol", "")),
                _esc(record.get("path", "")),
                _esc(record.get("expect", "")),
                _verdict_badge(record, support_non_gate)))

    case_sections = []
    for index, record in enumerate(records):
        mark, verdict_text = _verdict(record, support_non_gate)
        rounds = record.get("rounds") or []
        rounds_html = []

        if rounds:
            for number, raw_round in enumerate(rounds, 1):
                rd = raw_round if isinstance(raw_round, dict) else {}
                scene = rd.get("scene") or rd.get("endpoint") or "未命名场景"
                rounds_html.append(
                    "<div class='card'><h3>轮次 {} · {} "
                    "<span class='muted'>（{}）</span></h3>"
                    "<div class='actual'><b>本轮实测：</b><br>{}<br>"
                    "<b>响应头：</b>{}</div>"
                    "<details><summary>请求体</summary><pre>{}</pre></details>"
                    "<details><summary>响应摘要</summary><pre>{}</pre></details>"
                    "{}"
                    "<details><summary>curl 复现</summary><pre>{}</pre></details>"
                    "</div>".format(
                        number, _esc(scene), _esc(rd.get("endpoint", "")),
                        _esc(_round_summary_line(rd)),
                        _esc(_header_summary_line(rd)),
                        _esc(_fmt_body(rd.get("req_body"))),
                        _esc(_fmt_body(rd.get("resp_body"), 1800)),
                        full_response_html(rd.get("resp_body")),
                        _esc(_curl_for_case(record, rd, base_url))))
        elif mark == "SKIP":
            rounds_html.append(
                "<div class='card'><p>无需执行请求；该节点仅作追溯登记。</p></div>")
        else:
            # 没有 rounds 仍保留顶层请求、响应和复现入口，且可安全处理空记录。
            actual_html = ""
            if (record.get("status") is not None
                    or record.get("resp_body") is not None):
                actual_html = (
                    "<div class='actual'><b>实测结果（rounds 为空，取末轮汇总）："
                    "</b><br>{}<br><b>响应头：</b>{}</div>".format(
                        _esc(_round_summary_line(record)),
                        _esc(_header_summary_line(record))))
            rounds_html.append(
                "<div class='card'><h3>请求汇总 "
                "<span class='muted'>（未录制 rounds）</span></h3>{}"
                "<details><summary>请求体</summary><pre>{}</pre></details>"
                "<details><summary>响应摘要</summary><pre>{}</pre></details>"
                "{}"
                "<details><summary>curl 复现</summary><pre>{}</pre></details>"
                "</div>".format(
                    actual_html,
                    _esc(_fmt_body(record.get("req_body"))),
                    _esc(_fmt_body(record.get("resp_body"), 1800)),
                    full_response_html(record.get("resp_body")),
                    _esc(_curl_for_case(record, record, base_url))))

        expect_html = ""
        if record.get("expect"):
            expect_html = ("<div class='expect'><b>期望结果：</b>{}</div>"
                           .format(_esc(record["expect"])))
        official_html = ""
        if record.get("official_note"):
            official_html = (
                "<div class='actual'><b>官方同请求实测（仅对照，不改变判定）：</b><br>{}</div>"
                .format(_esc(record["official_note"]).replace("\n", "<br>")))
        failures_html = ""
        if record.get("failures"):
            failures_html = ("<h3>失败证据</h3><pre>{}</pre>".format(
                _esc(_failures_text(record["failures"]))))
        observations_html = ""
        if support_non_gate and record.get("observations"):
            observations_html = ("<h3>观察记录</h3><pre>{}</pre>".format(
                _esc(_failures_text(record["observations"]))))
        case_sections.append(
            "<section id='case-{index}'><h2>{cid} · {title} "
            "<span class='badge {mark}'>{verdict_text}</span></h2>"
            "<p class='muted'>问题分组：{rule} ｜ 协议：{protocol} ｜ "
            "路径：{path} ｜ 轮次数：{round_count} ｜ 总耗时：{elapsed}s</p>"
            "{rounds}{expect}{official}{failures}{observations}</section>".format(
                index=index, cid=_esc(record.get("cid", "")),
                title=_esc(record.get("title", "")), mark=mark,
                verdict_text=verdict_text, rule=_esc(record.get("rule", "")),
                protocol=_esc(record.get("protocol", "")),
                path=_esc(record.get("path", "")), round_count=len(rounds),
                elapsed=_esc(record.get("elapsed")
                             if record.get("elapsed") is not None else "-"),
                rounds="".join(rounds_html), expect=expect_html,
                official=official_html, failures=failures_html,
                observations=observations_html))

    if failed:
        overall_badge = '<span class="badge FAIL">未全部通过</span>'
    elif review or skipped:
        overall_badge = '<span class="badge REVIEW">无失败（含观察/跳过）</span>'
    else:
        overall_badge = '<span class="badge PASS">全部通过</span>'
    toc_links = [
        '<a href="#top"><span class="t">总体结论 / 用例结果总览</span></a>'
    ]
    for index, record in enumerate(records):
        mark, verdict_text = _verdict(record, support_non_gate)
        title = record.get("title", "")
        toc_links.append(
            "<a href='#case-{index}' title=\"{title}\"><span class='t'>"
            "{cid} · {title}</span><span class='badge {mark}'>{text}</span>"
            "</a>".format(
                index=index, title=_esc(title),
                cid=_esc(record.get("cid", "")), mark=mark,
                text=verdict_text))
    toc_html = ("<nav class='toc'><div class='toc-title'>用例导航</div>{}</nav>"
                .format("".join(toc_links)))
    non_gate_note = (
        "<p>观察 {} 项，跳过 {} 项；观察与跳过均不计入不通过。</p>".format(
            review, skipped) if review or skipped else "")

    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{title}</title>
<style>{css}</style></head><body><main>
<div class="layout">{toc}
<div class="content">
<h1>{title}</h1>
<p class="meta">测试时间：{now} ｜ 芯片平台：{chip} ｜ 模型：{model} ｜
推理框架：{engine} ｜ 接入点：{base_url}</p>
<section id="top"><h2>测试结果统计</h2>
<div class="metrics">
<div class="metric"><b>{total}</b>用例总数</div>
<div class="metric"><b class="PASS">{passed}</b>通过</div>
<div class="metric"><b class="FAIL">{failed}</b>不通过</div>
<div class="metric"><b>{overall}</b></div>
</div>
{non_gate_note}
<p>本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读
及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。</p>
</section>
<section><h2>用例结果总览</h2>
<table><tr><th>编号</th><th>检验项</th><th>问题分组</th><th>协议</th>
<th>路径</th><th>期望</th><th>判定</th></tr>
{rows}</table></section>
{cases}
</div></div></main></body></html>""".format(
        title=_TITLE, css=_CSS, toc=toc_html, now=now,
        chip=_esc(chip_name), model=_esc(model_name), engine=_esc(engine),
        base_url=_esc(base_url), total=total, passed=passed, failed=failed,
        overall=overall_badge, rows="".join(rows),
        non_gate_note=non_gate_note, cases="".join(case_sections))


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str,
                   support_non_gate: bool = False) -> str:
    """构造含统计、不通过清单及全轮实测/curl 的 Markdown 汇总。"""
    total = len(records)
    passed, failed, review, skipped = _verdict_counts(
        records, support_non_gate)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# {}（MD 汇总）".format(_TITLE),
        "",
        "> 生成时间：{}".format(now),
        "> 芯片平台：{}".format(chip_name),
        "> 模型：{}".format(model_name),
        "> 推理框架：{}".format(engine),
        "> 接入点：{}".format(base_url),
        "",
        "## 统计汇总",
        "",
        "共 {} 用例；通过 {}，不通过 {}。".format(total, passed, failed)
        + ("观察 {}，跳过 {}；均不计入不通过。".format(review, skipped)
           if review or skipped else ""),
        "",
        "## 不通过用例",
        "",
    ]
    bad = [record for record in records
           if _verdict(record, support_non_gate)[0] == "FAIL"]
    if bad:
        for record in bad:
            lines.append("1. **[{}] {}**（{} {}，{}）".format(
                record.get("cid", ""), record.get("title", ""),
                record.get("protocol", ""), record.get("path", ""),
                record.get("rule", "")))
            for failure in (record.get("failures") or []):
                lines.append("   - {}".format(failure))
            lines.append("")
    else:
        lines.extend([
            "无不通过用例；观察与跳过见用例明细。" if review or skipped
            else "全部通过，无不通过用例。", ""])

    lines.extend(["## 用例明细", ""])
    for record in records:
        verdict, verdict_text = _verdict(record, support_non_gate)
        mark = ("✅" if verdict == "PASS" else "❌" if verdict == "FAIL"
                else verdict_text)
        lines.extend([
            "### {} [{}] {}".format(mark, record.get("cid", ""),
                                   record.get("title", "")),
            "",
            "**结论：{}。**".format(verdict_text),
            "",
            "- 问题分组：{}".format(record.get("rule", "")),
            "- 协议/路径：{} {}".format(record.get("protocol", ""),
                                      record.get("path", "")),
            "- 总耗时：{}s".format(record.get("elapsed")
                                 if record.get("elapsed") is not None else "-"),
            "",
        ])
        if record.get("official_note"):
            lines.extend([
                "**官方同请求实测（仅对照，不改变判定）：**",
                "",
                record["official_note"],
                "",
            ])
        lines.extend(["**实测结果：**", ""])
        rounds = record.get("rounds") or []
        if rounds:
            for number, raw_round in enumerate(rounds, 1):
                rd = raw_round if isinstance(raw_round, dict) else {}
                scene = rd.get("scene") or rd.get("endpoint") or "未命名场景"
                lines.append("- 轮次 {} · {}（{}）：{}".format(
                    number, scene, rd.get("endpoint", ""),
                    _round_summary_line(rd)))
                lines.append("  - 响应头：{}".format(_header_summary_line(rd)))
                raw_response = full_response_markdown(rd.get("resp_body"))
                if raw_response:
                    lines.extend(["", raw_response])
                lines.extend([
                    "",
                    "  <details><summary>轮次 {} curl 复现</summary>".format(
                        number),
                    "",
                    "  ```bash",
                    "  " + _curl_for_case(record, rd, base_url).replace(
                        "\n", "\n  "),
                    "  ```",
                    "",
                    "  </details>",
                    "",
                ])
        elif verdict == "SKIP":
            lines.append("- 无需执行请求；该节点仅作追溯登记。")
        else:
            if (record.get("status") is not None
                    or record.get("resp_body") is not None):
                lines.append("- 末轮汇总（rounds 为空）：{}".format(
                    _round_summary_line(record)))
                lines.append("  - 响应头：{}".format(
                    _header_summary_line(record)))
            else:
                lines.append("- 未录制请求轮次；以下复现参数取用例顶层字段。")
            raw_response = full_response_markdown(record.get("resp_body"))
            if raw_response:
                lines.extend(["", raw_response])
            lines.extend([
                "",
                "<details><summary>curl 复现</summary>",
                "",
                "```bash",
                _curl_for_case(record, record, base_url),
                "```",
                "",
                "</details>",
                "",
            ])

        if record.get("expect"):
            lines.extend(["**期望结果：** {}".format(record["expect"]), ""])
        if record.get("failures"):
            lines.append("**失败证据：**")
            lines.append("")
            failures = record["failures"]
            if isinstance(failures, list):
                for failure in failures:
                    lines.append("- {}".format(failure))
            else:
                lines.append("- {}".format(failures))
            lines.append("")
        if support_non_gate and record.get("observations"):
            lines.extend(["**观察记录：**", ""])
            for observation in record["observations"]:
                lines.append("- {}".format(observation))
            lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    """生成 HTML 与 Markdown，返回 (html_path, md_path)。"""
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, "weiy_test_report_{}.html".format(timestamp))
    md_path = os.path.join(out_dir, "weiy_summary_{}.md".format(timestamp))
    html = build_html(records, model_name, base_url, chip_name, engine)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    markdown = build_markdown(
        records, model_name, base_url, chip_name, engine)
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="唯元 AGDC2-141 协议工具与缓存 TTL 核验套件 "
                    "HTML/Markdown 报告生成器（支持多轮请求，离线可重生成）")
    parser.add_argument("--alluredir", required=True,
                        help="allure-results 目录")
    parser.add_argument("--records", default=None,
                        help="请求录制记录 JSON（默认 alluredir 同级 "
                             "weiy_records.json）")
    parser.add_argument("--out-dir", default=".",
                        help="输出目录（默认当前目录）")
    parser.add_argument("--model", required=True, help="模型服务名")
    parser.add_argument("--base-url", required=True, help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "weiy_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print("HTML 报告: {}".format(html_path))
    print("Markdown 汇总: {}".format(md_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
