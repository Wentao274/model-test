# -*- coding: utf-8 -*-
"""磐桓 AGDC2-143 官号行为一致性核验报告生成器。

复用 base/weiy_agdc2_141_html_report.py 的 stone 样式与多轮 rounds
展示，仅替换套件标题、默认 records 文件名及输出文件名。输入 tests 套件
录制的 panh_records.json，输出 panh_test_report_<ts>.html 与
panh_summary_<ts>.md。

离线重生成：
python -m base.panh_agdc2_143_html_report --alluredir <目录>
[--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>
[--chip <芯片平台>] [--engine <推理框架>]
"""

import argparse
import os
from typing import List, Optional, Tuple

from base.weiy_agdc2_141_html_report import (
    build_html as _build_weiy_html,
    build_markdown as _build_weiy_markdown,
    load_records,
)

_TITLE = "AGDC2-143 磐桓官号行为一致性核验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return _build_weiy_html(records, model_name, base_url, chip_name,
                            engine).replace(_WEIY_TITLE, _TITLE)


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    return _build_weiy_markdown(records, model_name, base_url, chip_name,
                                engine).replace(_WEIY_TITLE, _TITLE)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"panh_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"panh_summary_{timestamp}.md")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(build_html(records, model_name, base_url, chip_name, engine))
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(records, model_name, base_url, chip_name,
                               engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="磐桓 AGDC2-143 官号行为一致性报告生成器（复用 weiy "
                    "多轮报告逻辑，离线可重生成）")
    parser.add_argument("--alluredir", required=True,
                        help="allure-results 目录")
    parser.add_argument("--records", default=None,
                        help="请求录制记录 JSON（默认 alluredir 同级 "
                             "panh_records.json）")
    parser.add_argument("--out-dir", default=".", help="输出目录")
    parser.add_argument("--model", required=True, help="模型服务名")
    parser.add_argument("--base-url", required=True, help="接入点 BASE_URL")
    parser.add_argument("--chip", default="", help="芯片平台")
    parser.add_argument("--engine", default="", help="推理框架")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "panh_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
