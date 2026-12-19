# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""archify 命令行入口 —— 一份 architecture JSON 生成一张 **架构图 HTML**.

只做参数解析与流程编排: 定位本机 archify（:mod:`panshi.tool.archify.locate`）,
再交给 :mod:`panshi.tool.archify.render` 调用 `archify render architecture`.
退出码: 0 已生成; 1 找不到 archify 或 node、archify 渲染失败; 2 参数非法或输入缺失.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from mpr.base import console
from panshi import __version__

from .locate import ArchifyNotFoundError, find_archify
from .render import DEFAULT_QUALITY, QUALITY_PROFILES, ArchifyRenderError, render_diagram

PROG = "labs-archify"


def default_output(src: Path) -> Path:
    """按输入路径推默认 HTML 输出路径.

    :param src: architecture 输入 JSON 路径
    :return: 与输入同目录同名、后缀换成 `.html` 的路径
    """
    return src.with_suffix(".html") if src.suffix else Path(f"{src}.html")


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器.

    :return: 已注册全部选项的 parser
    """
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="用本机 archify 把 architecture JSON 渲染成架构图 HTML",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("src", help="architecture 输入 JSON")
    parser.add_argument("dst", nargs="?", help="输出 HTML（缺省与输入同名同目录）")
    parser.add_argument(
        "--quality",
        choices=QUALITY_PROFILES,
        default=DEFAULT_QUALITY,
        help="质量档（默认 showcase; 密集图用 standard）",
    )
    parser.add_argument("--repo-root", metavar="DIR", help="传给 archify 的源码证据验根目录")
    parser.add_argument("--archify", metavar="PATH", help="archify 入口路径; 缺省自动探测")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 解析参数、定位 archify 并渲染架构图.

    :param argv: 命令行参数（不含程序名）; `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 已生成, 1 archify 不可用或渲染失败
    """
    console.utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    src = Path(args.src)
    if not src.is_file():
        parser.error(f"输入 JSON 不存在: {src}")
    dst = Path(args.dst) if args.dst else default_output(src)
    repo_root = Path(args.repo_root) if args.repo_root else None

    try:
        launcher = find_archify(args.archify)
        render_diagram(src, dst, launcher=launcher, quality=args.quality, repo_root=repo_root)
    except (ArchifyNotFoundError, ArchifyRenderError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print(f"[OK] {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
