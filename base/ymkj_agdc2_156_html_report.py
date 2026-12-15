# -*- coding: utf-8 -*-
"""永沐科技 AGDC2-156 工具、缓存与 TTL 问题复验报告生成器。

输入 ymkj_agdc2_156_records.json，输出专属 HTML 与 Markdown。保留逐轮完整请求、
原始/聚合响应、全部响应头与 Msh 头、curl、实测、预期及失败原因；覆盖 10 个
非 TTL 用例与 16 个 Messages/Responses TTL 用例，共 26 例。

离线重生成：
python -m base.ymkj_agdc2_156_html_report --alluredir <目录>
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

_TITLE = "AGDC2-156 永沐科技工具、缓存与 TTL 问题复验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"
_WEIY_INTRO = ("本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读\n"
               "及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。")
_YMKJ_INTRO = ("本报告覆盖 10 个非 TTL 用例与 16 个 TTL 用例，共 26 例：Messages 工具、\n"
               "缓存命中率，以及 Messages/Responses 非流式、流式 TTL 分档、Msh 头与参数校验。\n"
               "逐轮保留完整请求、原始/聚合响应、headers 与 Msh 头，不以末轮替代完整过程。")


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return (_build_weiy_html(records, model_name, base_url, chip_name, engine)
            .replace(_WEIY_TITLE, _TITLE)
            .replace(_WEIY_INTRO, _YMKJ_INTRO))


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    markdown = _build_weiy_markdown(
        records, model_name, base_url, chip_name, engine).replace(
            _WEIY_TITLE, _TITLE)
    return markdown.replace(
        "## 统计汇总", f"{_YMKJ_INTRO}\n\n## 统计汇总", 1)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"ymkj_agdc2_156_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"ymkj_agdc2_156_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name,
                                  engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="永沐科技 AGDC2-156 10 个非 TTL + 16 个 TTL 用例报告生成器")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 ymkj_agdc2_156_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "ymkj_agdc2_156_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
