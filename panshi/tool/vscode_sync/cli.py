# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.vscode_sync.cli —— 命令行总入口: 分层源 → 产物目录.

职责边界: 本模块只做"参数解析 + 根目录定位 + 平台判定", 合并与写盘全部委托
:mod:`panshi.tool.vscode_sync.layers`（该内核不写死 VS Code, 换前缀即可复用）。

VS Code 只从工作区根目录的 ``.vscode/`` 读取工作区配置, 而 settings.json 不具备
"按操作系统取值"的语法（官方仅支持按语言分块, 如 ``[python]``）。于是 vcpkg 路径、
调试器类型、终端 profile 这类存在平台差异的配置无法共存于同一份 settings.json
—— 常见规避手段是把整个 ``.vscode/`` 排除出版本控制, 代价是团队失去可共享的开发
配置。本工具用"分层目录 + 生成"替代:

    .vscode-default/    跨平台共享层（入库）
    .vscode-windows/    Windows 覆盖层（入库）
    .vscode-macos/      macOS 覆盖层（入库）
    .vscode-linux/      Linux 覆盖层（入库）
           ↓ 按当前平台深合并（后者覆盖前者）
    .vscode/            产物, VS Code 实际读取此目录（已被 .gitignore 忽略）

根目录定位: ``--root`` 缺省时由项目布局推演给出（layers 内部实现, 不依赖 mpr.base）——
先用项目根标记（``pyproject.toml`` → ``LICENSE`` → ``.git``，且该目录下确有共享层），
再看共享层自身所在的那一层；全不命中退回当前工作目录并由 sync 报缺失。详见
:func:`panshi.tool.vscode_sync.layers.resolve_root`。

退出码: 0 已同步或无变化; 1 缺少分层源 / JSON 非法 / ``--check`` 下存在差异。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from mpr.base import console
from panshi import __version__

from .layers import (
    DEFAULT_LAYER,
    PLATFORMS,
    PLATFORM_LAYER_PREFIX,
    detect_platform,
    layer_dirs,
    resolve_root,
    sync,
)

prog = "labs-vscode-sync"


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 解析参数并按当前(或指定)平台合并生成 ``.vscode/``.

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 已同步或无变化, 1 缺少分层源 / JSON 非法 / `--check` 有差异
    """
    console.utf8_stdio()
    parser = argparse.ArgumentParser(
        prog=prog,
        description="按操作系统分层合并 VS Code 工作区配置（分层源 → .vscode/）",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--root",
        dest="root",
        default=None,
        metavar="DIR",
        help=f"工作区根目录（缺省: 由项目布局推演——项目根标记 {DEFAULT_LAYER}/ 优先，次取共享层所在那一级）",
    )
    parser.add_argument(
        "--os",
        dest="platform",
        default=None,
        choices=sorted(set(PLATFORMS.values())),
        help="强制指定平台层（跨平台预览 / CI 校验）, 默认取当前操作系统",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验 .vscode/ 是否与分层源一致, 不写盘",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else resolve_root(Path.cwd())
    platform = args.platform or detect_platform()
    if platform is None:
        print(f"[WARN] {sys.platform!r} 未收录平台层, 仅应用 {DEFAULT_LAYER}/", file=sys.stderr)

    selected = layer_dirs(root, platform)
    # 显式 --os 指向的平台层缺失时明说, 免得"只生成了共享层"被误当作平台层已生效
    if platform and f"{PLATFORM_LAYER_PREFIX}{platform}" not in {path.name for path in selected}:
        print(f"[WARN] 平台层 {PLATFORM_LAYER_PREFIX}{platform}/ 不存在, 仅应用 {DEFAULT_LAYER}/", file=sys.stderr)
    print(f"[INFO] 根目录: {root}")
    print("[INFO] 配置层: " + (" -> ".join(path.name for path in selected) or "无"))
    return sync(root, platform, args.check, hint=prog)


if __name__ == "__main__":
    sys.exit(main())
