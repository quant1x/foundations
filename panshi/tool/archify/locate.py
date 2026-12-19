# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""archify 入口定位 —— 查找本机安装的 **archify** 命令行.

按优先级探测: 显式路径（`--archify`）→ PATH 上的 `archify` → 用户主目录下常见技能
安装目录里的 `skills/archify/bin/archify.mjs`. 只返回可启动的 argv 前缀, 不解析
架构 JSON、不改动任何文件；找不到入口或缺少 `node` 时抛 :class:`ArchifyNotFoundError`.

边界: 不安装、不升级 archify, 也不处理 `archify pr` 工单包, 只定位主入口命令。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

SKILL_ROOTS: tuple[Path, ...] = (
    Path(".codebuddy") / "skills" / "archify",
    Path(".claude") / "skills" / "archify",
    Path(".codex") / "skills" / "archify",
    Path(".agents") / "skills" / "archify",
)
"""用户主目录下按顺序探测的 archify 技能安装根."""

SCRIPT_SUFFIXES: frozenset[str] = frozenset({".mjs", ".js", ".cjs"})
"""Node 脚本入口后缀; 命中时经 `node` 启动."""


class ArchifyNotFoundError(RuntimeError):
    """archify 入口不可用 —— 找不到 `archify` 入口文件或运行它所需的 `node`."""


def _node_executable() -> str:
    """查找 Node 运行时.

    :return: `node` 可执行文件的路径
    :raises ArchifyNotFoundError: PATH 上没有 `node`
    """
    found = shutil.which("node")
    if found is None:
        raise ArchifyNotFoundError("找到 archify 入口但找不到 node（运行 .mjs 需要 Node.js >= 18）")
    return found


def _launcher_for(entry: Path) -> list[str]:
    """把入口文件换算成可启动的 argv 前缀.

    :param entry: archify 入口文件路径
    :return: argv 前缀; `.mjs` / `.js` / `.cjs` 为 `[node, entry]`, 其余为 `[entry]`
    :raises ArchifyNotFoundError: Node 脚本缺少 `node`
    """
    if entry.suffix.lower() in SCRIPT_SUFFIXES:
        return [_node_executable(), os.fspath(entry)]
    return [os.fspath(entry)]


def find_archify(explicit: str | os.PathLike[str] | None = None) -> list[str]:
    """定位 archify 命令行并返回 argv 前缀.

    :param explicit: 显式入口路径（`bin/archify.mjs` 或可执行文件）; `None` 走自动探测
    :return: argv 前缀, 可直接拼上 archify 子命令与参数
    :raises ArchifyNotFoundError: 显式路径不存在、自动探测找不到入口, 或缺少 `node`
    """
    if explicit is not None:
        entry = Path(explicit)
        if not entry.is_file():
            raise ArchifyNotFoundError(f"指定的 archify 入口不存在或不是文件: {entry}")
        return _launcher_for(entry)

    on_path = shutil.which("archify")
    if on_path is not None:
        return _launcher_for(Path(on_path))

    home = Path.home()
    searched: list[str] = []
    for root in SKILL_ROOTS:
        candidate = home / root / "bin" / "archify.mjs"
        searched.append(str(candidate))
        if candidate.is_file():
            return _launcher_for(candidate)

    hint = ", ".join(searched)
    raise ArchifyNotFoundError(
        f"找不到 archify 入口: PATH 上没有 archify, 技能目录也没有命中（已查: {hint}）; "
        "用 --archify 指定 bin/archify.mjs 或可执行文件路径"
    )
