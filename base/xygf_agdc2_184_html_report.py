# -*- coding: utf-8 -*-
"""象元工坊 AGDC2-184 function name 入口校验报告生成器。

输入 xygf_agdc2_184_records.json，输出专属 HTML 与 Markdown。沿用全轮次
报告展示，保留请求、完整原始响应、curl、实测、预期及失败原因，接入
Jenkins 现有报告拉取和 emailext 附件流程。

离线重生成：
python -m base.xygf_agdc2_184_html_report --alluredir <目录>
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

_TITLE = "AGDC2-184 象元工坊 function name 入口校验复验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"
_WEIY_INTRO = ("本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读\n"
               "及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。")
_XYG_INTRO = ("本报告覆盖 14 个 function name 场景：128 字符边界、超长、格式非法、\n"
              "auto/required 入口 400 及 legacy functions[] 条件兼容。\n"
              "超长与格式文案分别核对，所有请求和完整响应逐轮保留。")


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return (_build_weiy_html(records, model_name, base_url, chip_name, engine,
                             support_non_gate=True)
            .replace(_WEIY_TITLE, _TITLE)
            .replace(_WEIY_INTRO, _XYG_INTRO))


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
    html_path = os.path.join(out_dir, f"xygf_agdc2_184_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"xygf_agdc2_184_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name, engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="象元工坊 AGDC2-184 function name 入口校验报告生成器")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 xygf_agdc2_184_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "xygf_agdc2_184_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
