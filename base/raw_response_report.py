# -*- coding: utf-8 -*-
"""专属测试报告的完整原始响应展示辅助。

raw_response 为测试侧保存的完整 decoded 响应文本；流式场景为完整非空
SSE 行序列（不承诺字节级 wire capture）。摘要字段继续用于快速阅读，
本模块只负责独立输出不截断的原始报文折叠块，供 HTML 与 Markdown 共用。
"""

from typing import Any


def _esc(value: Any) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def raw_response_text(resp_body: Any) -> str:
    """读取完整响应；兼容旧套件直接使用字符串 resp_body 的形态。"""
    if isinstance(resp_body, str):
        return resp_body
    if not isinstance(resp_body, dict):
        return ""
    raw = resp_body.get("raw_response")
    return "" if raw is None else str(raw)


def full_response_html(resp_body: Any) -> str:
    """返回不截断的完整响应折叠块；没有原文时不输出冗余区域。"""
    raw = raw_response_text(resp_body)
    if not raw:
        return ""
    return ("<details><summary>完整响应（原始报文）</summary><pre>"
            f"{_esc(raw)}</pre></details>")


def full_response_markdown(resp_body: Any, indent: str = "  ") -> str:
    """Markdown 内嵌 HTML 版本，保留原始换行且不使用易冲突的代码围栏。"""
    block = full_response_html(resp_body)
    if not block:
        return ""
    return "\n".join(indent + line if line else "" for line in block.splitlines())
