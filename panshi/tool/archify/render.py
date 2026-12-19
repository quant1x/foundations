# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""archify 渲染调用 —— 把 **architecture JSON** 交给 archify 生成架构图 HTML.

本模块只做两件事: 组装 `archify render architecture ...` 的 argv, 并在全包唯一的
`subprocess.run` 出口执行它. 输入 JSON 的语义校验与布局由 archify 负责, 本模块不
重复实现, 也不解析 shell 字符串.

失败约定: archify 非零退出, 或退出码为 0 但目标 HTML 没有落盘, 一律抛
:class:`ArchifyRenderError`, 不把空产物当成成功.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Sequence

ARCHITECTURE_TYPE = "architecture"
"""本工具封装的 archify 图示类型."""

QUALITY_PROFILES: tuple[str, ...] = ("standard", "showcase")
"""archify `--quality` 可取值."""

DEFAULT_QUALITY = "showcase"
"""默认质量档; 密集图可显式改 `standard`."""

_STDERR_LIMIT = 800
"""错误信息里保留的 archify 输出尾部字符数."""


class ArchifyRenderError(RuntimeError):
    """archify 进程无法启动、渲染失败或未产出目标文件."""


def build_command(
    launcher: Sequence[str],
    src: Path,
    dst: Path,
    *,
    quality: str = DEFAULT_QUALITY,
    repo_root: Path | None = None,
) -> list[str]:
    """组装 archify render 命令.

    :param launcher: archify argv 前缀（见 :func:`panshi.tool.archify.locate.find_archify`）
    :param src: architecture 输入 JSON 路径
    :param dst: 输出 HTML 路径
    :param quality: 质量档, 取 `QUALITY_PROFILES` 之一
    :param repo_root: 源码证据校验根目录; `None` 时不传 `--repo-root`
    :return: 可直接交给 `subprocess.run` 的参数列表
    :raises ValueError: `quality` 不在 `QUALITY_PROFILES` 中
    """
    if quality not in QUALITY_PROFILES:
        raise ValueError(f"未知质量档 {quality!r}; 可选: {', '.join(QUALITY_PROFILES)}")
    command = [
        *launcher,
        "render",
        ARCHITECTURE_TYPE,
        os.fspath(src),
        os.fspath(dst),
        "--quality",
        quality,
    ]
    if repo_root is not None:
        command.extend(["--repo-root", os.fspath(repo_root)])
    return command


def render_diagram(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    launcher: Sequence[str],
    quality: str = DEFAULT_QUALITY,
    repo_root: str | os.PathLike[str] | None = None,
) -> Path:
    """调用 archify 把 architecture JSON 渲染成 HTML 架构图.

    :param src: architecture 输入 JSON 路径
    :param dst: 输出 HTML 路径
    :param launcher: archify argv 前缀
    :param quality: 质量档, 取 `QUALITY_PROFILES` 之一
    :param repo_root: 源码证据校验根目录; `None` 时不传
    :return: 产物 HTML 路径
    :raises ArchifyRenderError: 进程无法启动、archify 退出码非零, 或目标文件未生成
    :raises ValueError: `quality` 不在 `QUALITY_PROFILES` 中
    """
    src_path = Path(src)
    dst_path = Path(dst)
    command = build_command(
        launcher,
        src_path,
        dst_path,
        quality=quality,
        repo_root=Path(repo_root) if repo_root is not None else None,
    )
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        raise ArchifyRenderError(f"无法启动 archify 命令 {command[0]!r}: {error}") from error
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        suffix = f": {detail[-_STDERR_LIMIT:]}" if detail else ""
        raise ArchifyRenderError(f"archify 渲染失败（退出码 {completed.returncode}）{suffix}")
    if not dst_path.is_file():
        raise ArchifyRenderError(f"archify 返回成功但未生成 HTML 产物: {dst_path}")
    return dst_path
