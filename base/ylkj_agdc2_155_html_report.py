# -*- coding: utf-8 -*-
"""云岭科技 AGDC2-155 官方行为与产品口径复验报告生成器。

输入 ylkj_agdc2_155_records.json，输出专属 HTML 与 Markdown。保留逐轮请求、
完整响应、curl、实测、预期及失败原因，接入 Jenkins 现有报告拉取和邮件附件流程。

离线重生成：
python -m base.ylkj_agdc2_155_html_report --alluredir <目录>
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

_TITLE = "AGDC2-155 云岭科技官方行为与产品口径复验报告"
_WEIY_TITLE = "AGDC2-141 唯元协议工具与缓存 TTL 问题核验报告"
_WEIY_INTRO = ("本报告按用例完整保留各请求轮次，用于核对协议工具调用、缓存写入/回读\n"
               "及跨 TTL 档位行为；多轮实测不以最后一轮结果替代。")
_YLKJ_INTRO = (
    "本报告仅依据 AGDC2-155 HTML 与 image.png，共 19 个独立用例：非法 thinking.type 与官方一致\n"
    "不再复测；Chat video_url 严格 400；Messages 暖发 cache_read start=delta=256；\n"
    "Responses 关闭思考按官方行为：disabled/false 仍可有 reasoning，none/minimal 为 400；\n"
    "Chat enable_thinking=false 为 200 且静默无效，thinking.disabled+temperature=0.6 才真正关闭；\n"
    "Chat reasoning_effort=none 为 400 且文本含 0.6；三协议 temperature=0.0 均严格 400。\n"
    "两个 1000000 token 字段、Responses 有效 WAV 和 Chat 远程 video_url 均严格 400。\n"
    "Chat include_usage 校验 [DONE] 前唯一末尾 choices=[] 非空 usage 帧及账量守恒；三协议\n"
    "默认 5m TTL 共用一次 360 秒等待并校验过期重写，Messages warm 路由要求连续两次真实命中。\n"
    "长前缀均为 89 条 Clause 风格加 UUID 的同语义重建文本，不冒充工单原文。"
)


def build_html(records: List[dict], model_name: str, base_url: str,
               chip_name: str, engine: str) -> str:
    return (_build_weiy_html(records, model_name, base_url, chip_name, engine)
            .replace(_WEIY_TITLE, _TITLE)
            .replace(_WEIY_INTRO, _YLKJ_INTRO))


def build_markdown(records: List[dict], model_name: str, base_url: str,
                   chip_name: str, engine: str) -> str:
    return _build_weiy_markdown(
        records, model_name, base_url, chip_name, engine).replace(
            _WEIY_TITLE, _TITLE)


def generate_reports(alluredir: str, records_path: str,
                     out_dir: str, model_name: str = "",
                     base_url: str = "", chip_name: str = "",
                     engine: str = "") -> Tuple[str, str]:
    records = load_records(records_path) if records_path else []
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(out_dir, f"ylkj_agdc2_155_test_report_{timestamp}.html")
    md_path = os.path.join(out_dir, f"ylkj_agdc2_155_summary_{timestamp}.md")
    with io.open(html_path, "w", encoding="utf-8") as file:
        file.write(build_html(records, model_name, base_url, chip_name, engine))
    with io.open(md_path, "w", encoding="utf-8") as file:
        file.write(build_markdown(records, model_name, base_url, chip_name,
                                  engine))
    return html_path, md_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="云岭科技 AGDC2-155 官方行为与产品口径复验报告生成器")
    parser.add_argument("--alluredir", required=True)
    parser.add_argument("--records", default=None,
                        help="默认 alluredir 同级 ylkj_agdc2_155_records.json")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chip", default="")
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    records_path = args.records or os.path.join(
        os.path.dirname(os.path.abspath(args.alluredir)),
        "ylkj_agdc2_155_records.json")
    html_path, md_path = generate_reports(
        args.alluredir, records_path, args.out_dir,
        model_name=args.model, base_url=args.base_url,
        chip_name=args.chip, engine=args.engine)
    print(f"HTML 报告: {html_path}")
    print(f"Markdown 汇总: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
