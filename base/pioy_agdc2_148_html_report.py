# -*- coding: utf-8 -*-
"""AGDC2-148 vendor 风格 HTML/Markdown 报告生成器。

CSS 与 template-group/case-group/details.case 结构直接复刻
vendor-report-kimi-k3.1-2026-12-07.html。records 来自
tests.test_pioy_agdc2_148 的全轮次录制，含原请求、响应、SSE chunks 与
逐条断言求值结果。
"""

import argparse
import io
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from base.raw_response_report import full_response_html, full_response_markdown

_CSS = """
  :root { color-scheme: light; --page: #f5f7fa; --surface: #fff; --line: #e5eaf0; --line-soft: #edf1f5; --text: #1f2933; --muted: #667085; --blue: #1677ff; }
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; max-width: 1440px; min-height: 100vh; margin: 0 auto; padding: 28px clamp(16px, 3vw, 40px) 44px; color: var(--text); background: var(--page); font-size: 14px; line-height: 1.55; }
  h1 { font-size: 22px; line-height: 1.3; font-weight: 600; margin: 0 0 4px; display: inline-block; letter-spacing: 0; }
  .run-title { font-size: 18px; margin: 28px 0 12px; overflow-wrap: anywhere; }
  .header-status { display: inline-block; margin-left: 8px; vertical-align: 3px; }
  .review-alert { background: #fffbe6; border: 1px solid #ffe58f; border-radius: 6px; padding: 11px 14px; margin: 16px 0; color: #614700; }
  .sub { color: var(--muted); font-size: 13px; margin: 0 0 18px; }
  .toolbar { display: flex; gap: 8px; margin: 0 0 16px; }
  .toolbar button { font: inherit; font-size: 13px; min-height: 30px; padding: 4px 12px; border: 1px solid #cbd5e1; background: var(--surface); border-radius: 5px; cursor: pointer; color: #334155; transition: background .15s, border-color .15s; }
  .toolbar button:hover { background: #f0f6ff; border-color: #91caff; color: #0958d9; }
  .overview-section, .summary-section { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 18px 20px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(16, 24, 40, .03); }
  .comparison-section { margin-bottom: 18px; }
  .comparison-section h2 { font-size: 15px; margin: 0 0 12px; }
  .comparison-group { background: var(--surface); border: 1px solid var(--line); border-radius: 6px; margin-bottom: 10px; overflow: hidden; }
  .comparison-group > summary { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 11px 14px; cursor: pointer; background: #f8fafc; }
  .comparison-group > .meta { padding: 0 14px; overflow-wrap: anywhere; }
  .comparison-table-wrap { overflow-x: auto; }
  .comparison-table { width: 100%; border-collapse: collapse; min-width: 660px; font-size: 12px; }
  .comparison-table th, .comparison-table td { text-align: left; padding: 9px 12px; border-top: 1px solid var(--line-soft); vertical-align: top; overflow-wrap: anywhere; }
  .comparison-table th { color: var(--muted); background: #fafbfc; }
  .overview-section h2, .summary-section h2, body > h2 { font-size: 15px; font-weight: 600; margin: 0 0 12px; padding-left: 0; line-height: 20px; }
  .overview-section h2::before, .summary-section h2::before, body > h2::before { content: ""; display: inline-block; width: 3px; height: 14px; margin-right: 7px; vertical-align: -2px; background: var(--blue); border-radius: 2px; }
  .overview-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); border-top: 1px solid var(--line-soft); border-left: 1px solid var(--line-soft); }
  .overview-item { display: grid; grid-template-columns: 118px minmax(0, 1fr); min-height: 40px; border-right: 1px solid var(--line-soft); border-bottom: 1px solid var(--line-soft); font-size: 13px; }
  .overview-label { display: flex; align-items: center; padding: 8px 10px; color: var(--muted); background: #fafbfc; }
  .overview-value { display: flex; align-items: center; min-width: 0; padding: 8px 10px; overflow-wrap: anywhere; color: #344054; white-space: pre-line; }
  .progress-label { display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 7px; }
  .progress { height: 8px; background: #edf1f5; border-radius: 5px; overflow: hidden; margin-bottom: 16px; }
  .progress span { display: block; height: 100%; background: #52c41a; border-radius: inherit; }
  .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); gap: 0; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
  .metrics div { display: flex; flex-direction: column; gap: 4px; align-items: center; justify-content: center; min-height: 72px; padding: 11px 8px; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); }
  .metrics div:nth-child(8n) { border-right: 0; }
  .metrics div:last-child { border-right: 0; }
  .metrics div:nth-last-child(-n + 8) { border-bottom: 0; }
  .metrics span { color: var(--muted); font-size: 12px; }
  .metrics strong { font-size: 18px; font-weight: 600; }
  .ok-text { color: #389e0d; }
  .bad-text { color: #cf1322; }
  .warn-text { color: #d48806; }
  .template-group, .case-group { background: var(--surface); border: 1px solid var(--line); border-radius: 6px; margin: 0 0 12px; overflow: hidden; }
  .template-group-heading, .case-group-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; padding: 11px 14px; font-size: 13px; border-bottom: 1px solid var(--line-soft); }
  details.template-group > summary { cursor: pointer; list-style: none; }
  details.template-group > summary::-webkit-details-marker { display: none; }
  details.template-group > summary::before { content: "⌄"; color: #98a2b3; font-size: 14px; transition: transform .15s; }
  details.template-group:not([open]) > summary::before { transform: rotate(-90deg); }
  .template-group-heading { background: #f8fafc; font-size: 14px; }
  .template-group-heading span:not(.status), .case-group-heading span:not(.status) { color: var(--muted); }
  .case-group { margin: 10px 12px 12px; border-radius: 5px; }
  .case-table-header { display: grid; grid-template-columns: 20px 28px minmax(150px, 1fr) minmax(160px, 1.3fr) 90px 110px 110px 150px; gap: 8px; min-width: 840px; padding: 8px 10px 8px 16px; background: #f7f8fa; color: var(--muted); font-size: 12px; }
  .case-list { padding: 0 10px 8px; overflow-x: auto; }
  details.case { background: var(--surface); border-bottom: 1px solid var(--line-soft); padding: 0 6px; }
  details.case:last-child { border-bottom: 0; }
  details.case > summary { cursor: pointer; padding: 9px 4px; font-size: 13px; list-style: none; display: grid; grid-template-columns: 20px 28px minmax(150px, 1fr) minmax(160px, 1.3fr) 90px 110px 110px 150px; align-items: center; gap: 8px; min-width: 840px; transition: background .15s; }
  details.case > summary::-webkit-details-marker { display: none; }
  details.case > summary::before { content: "▸"; color: #98a2b3; transition: transform .15s; }
  details.case[open] > summary::before { transform: rotate(90deg); }
  details.case > summary:hover { background: #f8fbff; }
  summary .idx { color: #98a2b3; }
  summary .name { font-weight: 600; flex: 1; min-width: 0; overflow-wrap: anywhere; }
  summary .description { color: var(--muted); min-width: 0; overflow-wrap: anywhere; }
  summary .duration, summary .tokens { color: #475569; white-space: nowrap; }
  summary .status { justify-self: start; }
  summary .action { color: var(--blue); text-align: right; white-space: nowrap; }
  details.case > :not(summary) { padding: 0 6px 10px 34px; }
  h4 { font-size: 13px; margin: 12px 0 4px; color: #334155; }
  h5 { font-size: 12px; margin: 10px 0 4px; color: #475569; }
  .status { display: inline-block; font-size: 12px; padding: 1px 8px; border-radius: 10px; background: #eef2f6; color: #475569; font-weight: 500; white-space: nowrap; }
  .status.ok { background: #dcfce7; color: #166534; }
  .status.bad { background: #fee2e2; color: #991b1b; }
  .meta { font-size: 12px; color: #64748b; margin: 2px 0; }
  .meta.bad { color: #991b1b; }
  ul.asserts { margin: 4px 0; padding-left: 20px; font-size: 12px; }
  ul.asserts li.ok { color: #166534; }
  ul.asserts li.bad { color: #991b1b; }
  pre { background: #111827; color: #e5e7eb; padding: 11px 13px; border: 1px solid #1f2937; border-radius: 5px; overflow-x: auto; font-size: 12px; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }
  @media (max-width: 960px) { .metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); } .metrics div:nth-child(4n) { border-right: 0; } .metrics div:nth-last-child(-n + 8) { border-bottom: 1px solid var(--line); } .metrics div:nth-last-child(-n + 4) { border-bottom: 0; } }
  @media (max-width: 720px) { body { padding: 16px 12px 30px; } .overview-section, .summary-section { padding: 15px; } .overview-grid { grid-template-columns: 1fr; } .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } .metrics div:nth-child(2n) { border-right: 0; } .metrics div:nth-last-child(-n + 4) { border-bottom: 1px solid var(--line); } .metrics div:nth-last-child(-n + 2) { border-bottom: 0; } }
"""


def _esc(value: Any) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_records(path: str) -> List[dict]:
    if not path or not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _fmt_body(value: Any, limit: int = 6000) -> str:
    if value is None:
        return "(无)"
    if isinstance(value, str):
        text = value
    else:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    if len(text) > limit:
        return text[:limit] + "\n……（内容截断）"
    return text


def _tokens(record: Dict[str, Any]) -> Tuple[int, int]:
    input_tokens = 0
    output_tokens = 0
    for round_ in record.get("rounds") or []:
        usage = (round_.get("resp_body") or {}).get("usage") or {}
        if isinstance(usage.get("prompt_tokens"), int):
            input_tokens += usage["prompt_tokens"]
        elif isinstance(usage.get("input_tokens"), int):
            input_tokens += usage["input_tokens"]
        if isinstance(usage.get("completion_tokens"), int):
            output_tokens += usage["completion_tokens"]
        elif isinstance(usage.get("output_tokens"), int):
            output_tokens += usage["output_tokens"]
    return input_tokens, output_tokens


def _duration_ms(record: Dict[str, Any]) -> int:
    return round((record.get("elapsed") or 0) * 1000)


def _assertion_html(assertion: Dict[str, Any]) -> str:
    text = assertion.get("text") or assertion.get("kind") or ""
    text = __import__("re").sub(r"^\[[^\]]+\]\s*", "", text)
    if assertion.get("skipped"):
        return f"<li class=''>[跳过] {_esc(text)}</li>"
    if assertion.get("ok"):
        return f"<li class='ok'>[通过] {_esc(text)}</li>"
    actual = assertion.get("actual")
    return (f"<li class='bad'>[失败] {_esc(text)}"
            f"（实测 {_esc(actual)}）</li>")


def _round_html(round_: Dict[str, Any], multi: bool) -> str:
    resp = round_.get("resp_body") or {}
    step_name = round_.get("scene") or ""
    parts = []
    if multi:
        parts.append(f"<h4>{_esc(step_name)}</h4>")
    parts.append(f"<h5>请求 URL</h5><pre>{_esc(round_.get('path') or '/v1/chat/completions')}</pre>")
    parts.append(f"<h5>请求体</h5><pre>{_esc(_fmt_body(round_.get('req_body')))}</pre>")
    parts.append('<h5>请求头</h5><pre>{{\n  "Content-Type": "application/json"\n}}</pre>')
    parts.append(f"<h5>响应体</h5><pre>{_esc(_fmt_body(resp))}</pre>")
    parts.append(full_response_html(resp))
    parts.append(f"<h5>响应头</h5><pre>{_esc(_fmt_body(resp.get('msh_headers') or {}))}</pre>")
    assertions = resp.get("assertions") or []
    if assertions:
        parts.append("<h5>断言</h5><ul class='asserts'>"
                     + "".join(_assertion_html(a) for a in assertions)
                     + "</ul>")
    chunks = resp.get("chunks") or []
    if chunks:
        lines = [f"分片时间线（{len(chunks)}）"]
        for idx, chunk in enumerate(chunks, 1):
            lines.append(f"#{idx} · +{round(round_.get('elapsed', 0) * 1000)}ms {chunk}")
        parts.append(f"<h5>{lines[0]}</h5><pre>{_esc(chr(10).join(lines[1:]))}</pre>")
    return "".join(parts)


def _grouped(records: List[dict]) -> List[Tuple[str, List[Dict[str, Any]]]]:
    groups: List[Tuple[str, List[Dict[str, Any]]]] = []
    for record in records:
        key = record.get("template") or "标准模版"
        if groups and groups[-1][0] == key:
            groups[-1][1].append(record)
        else:
            groups.append((key, [record]))
    return groups


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(r.get("verdict") == "PASS" for r in records)
    failed = total - passed
    overall_ok = failed == 0
    now = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
    input_tokens = sum(_tokens(r)[0] for r in records)
    output_tokens = sum(_tokens(r)[1] for r in records)
    api_url = (base_url or "").rstrip("/") + "/v1/chat/completions"
    chunks = []
    for template, group_records in _grouped(records):
        group_passed = sum(r.get("verdict") == "PASS" for r in group_records)
        group_total = len(group_records)
        group_failed = group_total - group_passed
        blocking = template == "标准模版"
        badge_class = "bad" if (blocking and group_failed) else "ok"
        rule = ("阻塞性 · 必须全部通过" if blocking
                else "非阻塞性 · 至少通过 1 个")
        constraint = "约束已满足" if badge_class == "ok" else "未满足约束"
        case_html = []
        subgroup_order: List[str] = []
        for case in group_records:
            subgroup_name = case.get("rule") or ""
            if subgroup_name not in subgroup_order:
                subgroup_order.append(subgroup_name)
        for subgroup_name in subgroup_order:
            subgroup_cases = [c for c in group_records
                              if c.get("rule") == subgroup_name]
            sub_passed = sum(c.get("verdict") == "PASS" for c in subgroup_cases)
            sub_failed = len(subgroup_cases) - sub_passed
            case_html.append(
                f"<div class='case-group-heading'><strong>{_esc(subgroup_name)}</strong>"
                f"<span>{len(subgroup_cases)} 个用例</span>"
                f"<span class='status ok'>通过 {sub_passed}</span>"
                + (f"<span class='status bad'>未通过 {sub_failed}</span>"
                   if sub_failed else "") + "</div>")
            case_html.append(
                "<div class='case-table-header'><span aria-hidden='true'></span>"
                "<span>序号</span><span>用例名称</span><span>用例描述</span>"
                "<span>耗时</span><span>Token（输入 / 输出）</span><span>状态</span>"
                "<span>操作</span></div>")
            case_html.append("<div class='case-list'>")
            for case in subgroup_cases:
                ok = case.get("verdict") == "PASS"
                duration = _duration_ms(case)
                input_t, output_t = _tokens(case)
                rounds = case.get("rounds") or []
                source_note = case.get("source_note") or ""
                source_html = (f"　·　来源：{_esc(source_note)}"
                               if source_note else "")
                case_html.append(
                    "<details class='case'><summary>"
                    f"<span class='idx'>{case.get('index')}.</span>"
                    f"<span class='name'>{_esc(case.get('title'))}</span>"
                    f"<span class='description'>{_esc(case.get('expect'))}</span>"
                    f"<span class='duration'>{duration}ms</span>"
                    f"<span class='tokens'>{input_t} / {output_t}</span>"
                    f"<span class='status {'ok' if ok else 'bad'}'>"
                    f"{'通过 · 通过率 100%' if ok else '未通过 · 通过率 0%'}</span>"
                    "<span class='action'>执行日志</span></summary>"
                    f"<p class='meta'>分组：{_esc(case.get('rule'))}　·　说明："
                     f"{_esc(case.get('expect'))}　·　耗时：{duration}ms　·　"
                     f"Token：输入 {input_t} · 输出 {output_t}{source_html}</p>"
                    + ("".join(_round_html(r, len(rounds) > 1) for r in rounds)
                       if rounds else _round_html(case, False))
                    + "</details>")
            case_html.append("</div>")
        chunks.append(
            "<details class='template-group'>"
            f"<summary class='template-group-heading'><strong>{_esc(template)}</strong>"
            f"<span class='status {badge_class}'>{rule}</span>"
            f"<span>通过 {group_passed} / {group_total}</span>"
            f"<span>{constraint}</span></summary>"
            f"<section class='case-group'>{''.join(case_html)}</section></details>")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>供应商测试报告 - {_esc(model_name)}</title>
<style>{_CSS}</style>
</head>
<body>
  <h1>测试报告 {_esc(model_name)}</h1><span class="status ok header-status">只读分享</span>
  <p class="sub">生成时间：{now}</p>
  <section class="overview-section">
    <h2>基础信息</h2>
    <div class="overview-grid">
      <div class="overview-item"><span class="overview-label">模型 ID</span><span class="overview-value">{_esc(model_name)}</span></div>
      <div class="overview-item"><span class="overview-label">模型协议</span><span class="overview-value">openai_chat</span></div>
      <div class="overview-item"><span class="overview-label">平台 / 供应商</span><span class="overview-value">九章云</span></div>
      <div class="overview-item"><span class="overview-label">API 地址</span><span class="overview-value">{_esc(api_url)}</span></div>
      <div class="overview-item"><span class="overview-label">TPM</span><span class="overview-value">-</span></div>
      <div class="overview-item"><span class="overview-label">RPM</span><span class="overview-value">-</span></div>
      <div class="overview-item"><span class="overview-label">状态</span><span class="overview-value">{'通过' if overall_ok else '未通过'}</span></div>
      <div class="overview-item"><span class="overview-label">开始时间</span><span class="overview-value">{now}</span></div>
      <div class="overview-item"><span class="overview-label">结束时间</span><span class="overview-value">{now}</span></div>
      <div class="overview-item"><span class="overview-label">Token 用量</span><span class="overview-value">输入 {input_tokens:,} · 输出 {output_tokens:,} · 总计 {input_tokens + output_tokens:,}</span></div>
    </div>
  </section>
  <section class="summary-section">
    <h2>结果概览</h2>
    <div class="progress-label"><strong>已完成 {total} / 总 {total} 个用例</strong><span>100%</span></div>
    <div class="progress"><span style="width:100%"></span></div>
    <div class="metrics">
      <div><span>测试用例数</span><strong>{total}</strong></div>
      <div><span>通过用例数</span><strong class="ok-text">{passed}</strong></div>
      <div><span>不通过用例数</span><strong class="bad-text">{failed}</strong></div>
      <div><span>告警用例数</span><strong class="warn-text">0</strong></div>
      <div><span>待执行用例数</span><strong>0</strong></div>
      <div><span>用例通过率</span><strong>{round(passed / total * 100) if total else 0}%</strong></div>
      <div><span>用例不通过率</span><strong class="bad-text">{round(failed / total * 100) if total else 0}%</strong></div>
      <div><span>测试耗时</span><strong>{round(sum((r.get('elapsed') or 0) for r in records))}s</strong></div>
    </div>
  </section>
  <div class="toolbar">
    <button type="button" onclick="document.querySelectorAll('details.template-group, details.case').forEach(function(d){{d.open=true;}})">展开全部</button>
    <button type="button" onclick="document.querySelectorAll('details.template-group, details.case').forEach(function(d){{d.open=false;}})">收起全部</button>
  </div>
  <h2 style="font-size:16px;">结果详情（{total}）</h2>
  {''.join(chunks)}
</body>
</html>"""


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    total = len(records)
    passed = sum(r.get("verdict") == "PASS" for r in records)
    failed = total - passed
    now = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
    lines = [
        f"# 测试报告 {model_name}（MD 汇总）", "",
        f"> 生成时间：{now}",
        f"> 芯片平台：{chip_name}",
        f"> 模型：{model_name}",
        f"> 推理框架：{engine}",
        f"> 接入点：{base_url}", "",
        "## 结果概览", "",
        f"共 {total} 用例；通过 {passed}，不通过 {failed}。",
        f"通过率 {round(passed / total * 100) if total else 0}%，不通过率 {round(failed / total * 100) if total else 0}%。",
        "",
    ]
    if failed:
        lines.extend(["## 不通过用例", ""])
        for case in records:
            if case.get("verdict") != "PASS":
                lines.append(f"1. **[{case.get('cid')}] {case.get('title')}**"
                             f"（{case.get('rule')}）")
                for failure in case.get("failures") or []:
                    lines.append(f"   - {failure}")
                lines.append("")
    else:
        lines.extend(["全部通过，无不通过用例。", ""])
    lines.extend(["## 用例明细", ""])
    for case in records:
        ok = case.get("verdict") == "PASS"
        lines.extend([
            f"### {'✅' if ok else '❌'} [{case.get('cid')}] {case.get('title')}",
            "",
            f"- 分组：{case.get('template')} / {case.get('rule')}",
            f"- 判定：{'通过 · 通过率 100%' if ok else '未通过 · 通过率 0%'}",
            f"- 耗时：{_duration_ms(case)}ms",
            f"- 说明：{case.get('expect')}",
        ])
        if case.get("source_note"):
            lines.append(f"- 来源：{case['source_note']}")
        lines.append("")
        rounds = case.get("rounds") or []
        fallback = not rounds and (case.get("status") is not None
                                   or case.get("resp_body") is not None)
        if fallback:
            rounds = [case]
        for round_ in rounds:
            resp = round_.get("resp_body") or {}
            scene = "末轮汇总（rounds 为空）" if fallback else round_.get("scene")
            lines.append(f"- {scene}：HTTP {resp.get('status')}，"
                         f"finish={resp.get('finish')}")
            raw_response = full_response_markdown(resp)
            if raw_response:
                lines.extend(["", raw_response])
            for assertion in resp.get("assertions") or []:
                text = assertion.get("text") or assertion.get("kind") or ""
                text = __import__("re").sub(r"^\[[^\]]+\]\s*", "", text)
                if assertion.get("skipped"):
                    lines.append(f"  - [跳过] {text}")
                elif assertion.get("ok"):
                    lines.append(f"  - [通过] {text}")
                else:
                    lines.append(f"  - [失败] {text}（实测 {assertion.get('actual')!r}）")
        lines.append("")
    return "\n".join(lines)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"pioy_test_report_{ts}.html")
    md_path = os.path.join(out_dir, f"pioy_summary_{ts}.md")
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(records, model_name, base_url, chip_name,
                               engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="AGDC2-148 vendor 风格 HTML/Markdown 报告生成器")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 pioy_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "pioy_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
