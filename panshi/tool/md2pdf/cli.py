# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""md2pdf 命令行入口 —— Markdown 文档转 PDF, 负责 **参数解析与流程编排**.

链路固定为两段: :mod:`panshi.tool.md2pdf.render` 把 Markdown 转成整页 HTML,
:mod:`panshi.tool.md2pdf.pdf` 用无头 Chromium 打印. 本模块只做参数校验、列宽配置读取
与退出码, 不掺渲染与打印细节.

用法::

    python -m panshi.tool.md2pdf docs/某设计.md            # 输出 docs/某设计.pdf
    python -m panshi.tool.md2pdf docs/某设计.md --toc       # 标题后插目录
    python -m panshi.tool.md2pdf x.md --page-size A3 --landscape --margin "10mm"
    python -m panshi.tool.md2pdf x.md --col-weights temp/col-weights.json

退出码: 0 已生成; 1 缺可选依赖（`markdown` / `playwright`）; 2 参数非法或源文件缺失.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from mpr.base import console
from panshi import __version__

from .pdf import MARGIN_PRESETS, parse_margin, render_pdf
from .render import DEFAULT_FONT, build_html

PROG = "labs-md2pdf"

PAGE_SIZES = ("A4", "A3", "Letter", "Legal")


def load_col_weights(path: str) -> dict[str, float]:
    """**读列宽配置**: 从 JSON 读 `{表头: 权重}`, 覆盖自动分配的列宽.

    :param path: JSON 文件路径
    :return: 表头到权重的映射
    :raises ValueError: 文件读不到、不是 JSON 对象, 或某个权重不是数字
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"读取列宽配置失败: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("列宽配置必须是 {表头: 权重} 的 JSON 对象")
    try:
        return {str(k): float(v) for k, v in data.items()}
    except (TypeError, ValueError) as exc:
        raise ValueError(f"列宽配置的权重必须是数字: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 解析参数、读列宽、渲染 HTML 并打印 PDF.

    :param argv: 命令行参数（不含程序名）; `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 已生成, 1 缺可选依赖
    """
    console.utf8_stdio()
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Markdown → PDF（HTML + 无头 Chromium）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("src", help="源 Markdown")
    parser.add_argument("dst", nargs="?", help="目标 PDF（缺省与源文件同名、同目录）")
    parser.add_argument("--page-size", default="A4", choices=PAGE_SIZES, help="纸张")
    parser.add_argument("--landscape", action="store_true", help="横向纸张")
    parser.add_argument("--font", default=DEFAULT_FONT, help="font-family")
    parser.add_argument("--font-size", default="13px", help="正文字号（CSS 长度）")
    parser.add_argument(
        "--preset",
        default="compact",
        choices=sorted(MARGIN_PRESETS),
        help="页边距预设; --margin 会覆盖它",
    )
    parser.add_argument("--margin", help="页边距, 1 / 2 / 4 个 CSS 值; 覆盖 --preset")
    parser.add_argument("--toc", action="store_true", help="在首个一级标题后插入目录")
    parser.add_argument("--toc-depth", type=int, default=3, help="目录包含到几级标题")
    parser.add_argument("--no-page-numbers", action="store_true", help="不打印页脚页码")
    parser.add_argument("--col-weights", help="列宽配置 JSON（{表头: 权重}）, 覆盖自动分配的列宽")
    args = parser.parse_args(argv)

    src = Path(args.src)
    if not src.is_file():
        parser.error(f"源文件不存在: {src}")
    dst = Path(args.dst) if args.dst else src.with_suffix(".pdf")

    try:
        weights = load_col_weights(args.col_weights) if args.col_weights else {}
        margin = parse_margin(args.margin or MARGIN_PRESETS[args.preset])
    except ValueError as exc:
        parser.error(str(exc))

    html = build_html(
        src.read_text(encoding="utf-8"),
        weights=weights,
        toc=args.toc,
        toc_depth=args.toc_depth,
        font=args.font,
        font_size=args.font_size,
        page_size=args.page_size,
        landscape=args.landscape,
    )
    try:
        render_pdf(
            html,
            dst,
            page_dir=src.parent,
            page_size=args.page_size,
            landscape=args.landscape,
            margin=margin,
            page_numbers=not args.no_page_numbers,
        )
    except RuntimeError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
