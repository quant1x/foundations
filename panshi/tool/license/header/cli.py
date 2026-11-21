# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.cli — 总入口: 统一处理命令行、遍历调度、结果汇总与退出码.

默认根取当前工作目录, 不依赖模块文件位置: 安装为 panshi 包后以 ``python -m
panshi.tool.license.header`` (或 console script ``labs-license-header``) 从仓库根执行为准;

子命令 ``info``: 输出 license header 必要信息 (版权模板、持有人、SPDX 与来源
文件, 纯文本无警告); 信息缺失/非法时按配置错误退出。

必要信息 (版权持有人 + SPDX, 即 copyright 模板 "<prefix> <year> <holder>" 的
必填变量) 按序取自仓库根标准项目配置 (pyproject.toml → Cargo.toml → pom.xml),
无内置默认, 缺失即报错引导补全。

忽略清单 = 仓库根 license-header.toml 的 ``[ignore].paths``: 匹配规则为锚定仓库根的
glob, ``**`` 为 globstar (零到多段), 与 Python 3.13 ``PurePath.full_match()`` 同义,
见 :func:`core.match_ignore`。该段始终读取, 与 [copyright]/[license] 的
兜底角色无关; 命中的文件不做写头、不参与 ``--check``, 且优先于命令行点名 —— vendor
进来的第三方源码 (header-only 单文件库等) 的版权信息原样保留。被忽略的文件逐条打印,
不静默消失。

退出码: 0 正常 (check 全过 / 处理无错误); 1 check 发现缺失头部或处理出错;
2 必要信息来源缺失或内容非法 (标准配置均无 SPDX/作者 / 三类全无且无兜底)。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Sequence

from mpr.base import console
from panshi import __version__

from .core import (
    DEFAULT_YEAR,
    ConfigError,
    FileResult,
    configure,
    copyright_line,
    filter_ignored,
    header_action,
    header_meta,
    iter_source_files,
    load_ignore,
    process_file,
    rel_posix,
    resolve_config,
    spdx_line,
)
from .handlers import SUPPORTED_EXTENSIONS, handler_for
from .project_meta import CONFIG_FILENAME

_TAG = {
    "add": "[add   ]",
    "update": "[update]",
    "skip": "[skip  ]",
    "error": "[error ]",
    "plan": "[plan  ]",
    "ignore": "[ignore]",
}


def run(paths: Sequence[Path], dry_run: bool, year: int, repo_root: Path) -> int:
    """写入或预览 (--dry-run) 全部待处理文件.

    :param paths: 待处理的文件或目录; 空序列表示仓库根全部源码
    :param dry_run: 只预览不写盘
    :param year: 版权行年份
    :param repo_root: 仓库根目录, 用于把路径显示成相对路径
    :return: 退出码 —— 有文件处理出错为 1, 否则 0
    """
    roots = list(paths) if paths else [repo_root]
    files = iter_source_files(roots, SUPPORTED_EXTENSIONS)
    files, ignored = filter_ignored(files, load_ignore(repo_root), repo_root)
    for f in ignored:
        print(f"{_TAG['ignore']} {rel_posix(f, repo_root)}")
    if not files:
        print("[skip] 未发现待处理源码文件")
        return 0

    results: List[FileResult] = []
    for f in files:
        handler = handler_for(f.suffix.lower())
        if dry_run:
            try:
                text = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                results.append(FileResult(f, "error", "非 UTF-8 文本"))
                continue
            if handler.has_target_header(text, year):
                results.append(FileResult(f, "skip", "已含目标头部"))
                continue
            # 预览标注"添加头部"或"替换旧头部", 与实写 (process_file) 判定同源
            label = "添加头部" if header_action(text, handler) == "add" else "替换旧头部"
            block = handler.header_lines(text.splitlines(), year)
            results.append(FileResult(f, "plan", f"{label}: " + " -> ".join(block)))
            continue
        results.append(process_file(f, handler, year))

    counts = {"add": 0, "update": 0, "skip": 0, "error": 0, "plan": 0}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
        rel = r.path.relative_to(repo_root) if r.path.is_relative_to(repo_root) else r.path
        line = f"{_TAG.get(r.status, '[' + r.status + ']')} {rel}"
        if r.detail:
            line += f"  {r.detail}"
        print(line)

    ignored_note = f", {len(ignored)} 按忽略清单跳过" if ignored else ""
    if dry_run:
        print(
            f"总计 {len(results)} 个文件: {counts['plan']} 待写入 (dry-run), "
            f"{counts['skip']} 已含头部跳过, {counts['error']} 错误" + ignored_note
        )
    else:
        print(
            f"总计 {len(results)} 个文件: {counts['add']} 添加头部, "
            f"{counts['update']} 替换旧头部, {counts['skip']} 已含头部跳过, "
            f"{counts['error']} 错误" + ignored_note
        )
    return 1 if counts["error"] else 0


def check(paths: Sequence[Path], year: int, repo_root: Path) -> int:
    """检查模式: 存在缺失/待替换头部的文件时退出码为 1.

    :param paths: 待检查的文件或目录; 空序列表示仓库根全部源码
    :param year: 版权行年份
    :param repo_root: 仓库根目录, 用于把路径显示成相对路径
    :return: 退出码 —— 有缺失时为 1, 全部合规为 0
    """
    roots = list(paths) if paths else [repo_root]
    files = iter_source_files(roots, SUPPORTED_EXTENSIONS)
    files, ignored = filter_ignored(files, load_ignore(repo_root), repo_root)
    for f in ignored:
        print(f"{_TAG['ignore']} {rel_posix(f, repo_root)}")
    missing = []
    for f in files:
        handler = handler_for(f.suffix.lower())
        text = f.read_text(encoding="utf-8", errors="replace")
        if not handler.has_target_header(text, year):
            missing.append(rel_posix(f, repo_root))
    if missing:
        for m in sorted(missing, key=str):
            print(f"[missing] {m}")
        print(f"{len(missing)} 个文件缺少目标头部")
        return 1
    ignored_note = f"；另有 {len(ignored)} 个按忽略清单跳过" if ignored else ""
    print(f"全部 {len(files)} 个源码文件已含目标头部, 检查通过" + ignored_note)
    return 0


def _disp_width(text: str) -> int:
    """按等宽终端估算显示宽度 (汉字/全角占 2, 其余占 1), 用于对齐输出.

    :param text: 待测量的文本
    :return: 估算的显示宽度
    """
    return sum(2 if ord(ch) > 0xFF else 1 for ch in text)


def cmd_info(repo_root: Path) -> int:
    """子命令 info: 输出版权头必要信息 (纯文本, 无警告); 缺失/非法时退出码 2.

    输出分两组: [采集] 项目配置解析出的必要信息 (模板/前缀/持有人/SPDX),
    [实施] 代入年份后即将写入文件的目标头部行。

    :param repo_root: 仓库根目录, 必要信息从这里解析
    :return: 退出码 —— 信息齐备为 0, 缺失或非法为 2
    """
    try:
        cfg, src = resolve_config(repo_root)
    except ConfigError as e:
        print(f"[config] {e}")
        return 2
    configure(**cfg)
    m = header_meta()

    def _print_group(title: str, rows: Sequence[tuple[str, str]]) -> None:
        """打印一组「标签 : 取值」, 标签按显示宽度右侧补齐

        :param title: 该组的标题行
        :param rows: 标签与取值的二元组序列
        """
        width = max(_disp_width(label) for label, _ in rows)
        print(title)
        for label, value in rows:
            pad = " " * (width - _disp_width(label))
            print(f"  {label}{pad} : {value}")
        print()

    _print_group(
        f"[采集] 项目配置解析出的必要信息 (来源: {src})",
        [
            ("版权持有人", m["holder"]),
            ("SPDX 标识", m["spdx_id"]),
        ],
    )
    _print_group(
        f"[实施] 写入文件头部时将生成的行 (示例年份 {DEFAULT_YEAR})",
        [
            ("版权行", copyright_line(DEFAULT_YEAR)),
            ("SPDX 行", spdx_line()),
        ],
    )
    patterns = load_ignore(repo_root)
    _print_group(
        f"[忽略] {CONFIG_FILENAME} 的 [ignore].paths (始终生效, 优先于点名)",
        [(f"条目 {i + 1}", p) for i, p in enumerate(patterns)] or [("条目", "无")],
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    # 未显式传参时与 __main__ 一致读取 sys.argv[1:], 子命令分派才可靠
    """CLI 入口: 分派 `info` 子命令, 否则走写入或检查模式

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 正常, 1 检查不通过或处理出错, 2 必要信息缺失或非法
    """
    argv_list = list(sys.argv[1:]) if argv is None else list(argv)
    console.utf8_stdio()
    # 子命令 info 单独分派 (独立于根级 paths/flags 解析, 不引入位置参数冲突)
    if argv_list and argv_list[0] == "info":
        return cmd_info(Path.cwd())

    parser = argparse.ArgumentParser(
        prog="labs-license-header",
        description="在源码文件顶部写入统一的版权/许可证头部; 版权持有人与 "
        "SPDX license 为必要信息 (copyright 模板必填变量), 按序取自仓库根标准 "
        "项目配置 (pyproject.toml → Cargo.toml → pom.xml), 三类全无时由 "
        "license-header.toml 的 [copyright]/[license] 段兜底; 无内置默认, 缺失即报错 (退出码 2); "
        "仓库根 license-header.toml 的 [ignore].paths 所列文件与目录一律不处理"
        "(始终生效, 优先于点名); 子命令: info — 输出版权头必要信息",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("paths", nargs="*", type=Path, help="文件或目录; 缺省为仓库根全部源码")
    parser.add_argument("--dry-run", "-n", action="store_true", help="只预览将发生的改动, 不写文件")
    parser.add_argument("--check", action="store_true", help="检查模式: 存在缺失头部时退出码为 1")
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR, help=f"版权行年份 (默认 {DEFAULT_YEAR})")
    args = parser.parse_args(argv_list)

    # 默认根 = 当前工作目录: 安装为 labs-license-header 后模块位于 site-packages,
    # 不能按 __file__ 推断仓库根; 从仓库根执行时 cwd 即仓库根, 与源码树一致
    repo_root = Path.cwd()

    # 标准项目配置 → 头部要素 (版权行前缀/持有人/SPDX); 信息缺失/非法在此报错退出
    try:
        cfg, _ = resolve_config(repo_root)
    except ConfigError as e:
        print(f"[config] {e}")
        return 2
    configure(**cfg)

    if args.check:
        return check(args.paths, args.year, repo_root)
    return run(args.paths, args.dry_run, args.year, repo_root)


if __name__ == "__main__":
    sys.exit(main())
