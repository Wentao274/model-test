# -*- coding: utf-8 -*-
"""杭州灵通云 AGDC2-177 整改核验报告生成器。

复用 base/weiy_agdc2_141_html_report.py 的 stone 样式与全轮次展示，输入
lty_agdc2_177_records.json，输出专属 HTML 与 Markdown。报告保留响应摘要、
R07 首字节/完成/分块间隔计时、R03/R09 官方同请求对照、不截断的完整
原始响应、curl 复现、实测、预期及失败原因，接入 Jenkins 现有
报告拉取和邮件附件流程。

离线重生成：
python -m base.lty_agdc2_177_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
[--chip <芯片平台>] [--engine <推理框架>]
"""

import argparse
import io
import os
from datetime import datetime
from typing import List, Optional, Tuple

from base.weiy_agdc2_141_html_report import (
    build_html as _build_weiy_html,
    build_markdown as _build_weiy_markdown,
    load_records,
)

_TITLE = "AGDC2-177 杭州灵通云整改核验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"
_WEIY_INTRO = ("本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读\n"
               "及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。")
_LTY177_INTRO = ("本报告覆盖 R2/R3/R4/R5/R6/R7/R8/R9/R10/R11 的 PM 整改与官方行为回归场景，\n"
                 "逐轮保留请求与原始响应；R1 与官方一致或暂不修改，不纳入。")
_R03_OFFICIAL_NOTE = (
    "Moonshot 官方 2026-12-22 按客户原始 R03 流式 save_text 请求实测：\n"
    "HTTP 200，共 25 个 tool_calls 帧；首帧 id=save_text_0_69a3a64c、"
    "type=function、name=save_text，arguments 为空；后续 24 段非空 arguments；\n"
    "拼接后为合法 JSON，title/content 均存在；finish_reason=tool_calls，"
    "最后收到 [DONE]。\n"
    "对照结论：官方与客户要求的“首帧 id/name + arguments 逐段增量下发”一致，"
    "不存在官方同样单帧整包的问题。"
)
_R09_OFFICIAL_NOTE = (
    "Moonshot 官方 2026-12-22 按客户原始 R09 请求（kimi-k3.1-pro）实测：\n"
    "HTTP 200；Msh-Usage-Cache-Write-Tokens-1h=\"0\"；\n"
    "Msh-Usage-Cache-Write-Tokens-5m=\"0\"；\n"
    "usage.prompt_tokens_details.cache_write_tokens=0；\n"
    "cached_tokens 未返回，响应体无 prompt_cache_options。\n"
    "官方响应 ID：chatcmpl-6b2a42061f7145881f5fdddb。\n"
    "对照结论：客户规范要求 1h 写入>0，但官方同请求也为 0。R09 未通过仅表示\n"
    "未达到客户指定目标，不应据此认定为供应商独有问题；该对照不证明 1h TTL 已生效。"
)


def _with_official_notes(records: List[dict]) -> List[dict]:
    """仅为 R03/R09 附加官方同请求证据，不修改原 recorder 或用例判定。"""
    enriched = []
    for record in records:
        item = dict(record)
        if item.get("cid") == "R03":
            item["official_note"] = _R03_OFFICIAL_NOTE
        if item.get("cid") == "R09":
            item["official_note"] = _R09_OFFICIAL_NOTE
        enriched.append(item)
    return enriched


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return (_build_weiy_html(_with_official_notes(records), model_name, base_url, chip_name, engine)
            .replace(_WEIY_TITLE, _TITLE)
            .replace(_WEIY_INTRO, _LTY177_INTRO))


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    return _build_weiy_markdown(
        _with_official_notes(records), model_name, base_url, chip_name, engine).replace(
            _WEIY_TITLE, _TITLE)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(
        out_dir, f"lty_agdc2_177_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"lty_agdc2_177_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name,
                                  engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="杭州灵通云 AGDC2-177 整改核验报告")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 lty_agdc2_177_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "lty_agdc2_177_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
