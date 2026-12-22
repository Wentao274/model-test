# -*- coding: utf-8 -*-
"""AGDC2-183 XTML 流式工具参数整改复验报告生成器。

输入 zjxm_agdc2_183_records.json，输出专属 HTML 与 Markdown，保留逐轮
请求、完整 SSE、工具参数、usage、请求 ID、curl、实测、预期及失败原因。

离线重生成：
python -m base.zjxm_agdc2_183_html_report --alluredir <目录>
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

_TITLE = "AGDC2-183 XTML 流式工具参数整改复验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"
_WEIY_INTRO = ("本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读\n"
               "及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。")
_ZJ183_INTRO = (
    "本报告覆盖 Z01 流式工具/正文两种合法形态及 Z02-Z05 真实非流式长历史重放：\n"
    "流式工具参数须完整可解析；非流式 auto 工具调用须符合当次请求的 tools Schema，auto 正文须 stop 且非空。\n"
    "保留并行调用、乱序 tool_call_id、完整 SSE/JSON 和 usage，不以最后一轮替代其他轮次。"
)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return (_build_weiy_html(records, model_name, base_url, chip_name, engine,
                             support_non_gate=True)
            .replace(_WEIY_TITLE, _TITLE)
            .replace(_WEIY_INTRO, _ZJ183_INTRO))


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    return _build_weiy_markdown(
        records, model_name, base_url, chip_name, engine,
        support_non_gate=True).replace(_WEIY_TITLE, _TITLE)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"zjxm_agdc2_183_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"zjxm_agdc2_183_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name,
                                  engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="AGDC2-183 XTML 流式工具参数整改复验报告生成器")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 zjxm_agdc2_183_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "zjxm_agdc2_183_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
