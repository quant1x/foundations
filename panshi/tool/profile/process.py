# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""子进程出口: 全包只在这里调用 `subprocess`.

目的是把"工具不存在"与"命令失败"两类错误分开: 前者是环境问题 (退出码 2), 后者是
本次输入或构建本身的问题 (退出码 1). 其余模块一律通过本模块跑外部命令, 便于用例 mock.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from typing import Sequence

from .errors import MissingToolError, ProfileError


def require_tool(name: str, hint: str = "") -> str:
    """在 PATH 上查找外部工具, 找不到时抛 `MissingToolError`.

    :param name: 可执行文件名, 如 `perf` / `xperf` / `llvm-profdata`
    :param hint: 追加到错误信息末尾的安装或替代提示
    :return: 工具的绝对路径
    :raises MissingToolError: 工具不在 PATH 上
    """
    found = shutil.which(name)
    if found is None:
        message = f"找不到外部工具 {name!r}"
        if hint:
            message = f"{message}; {hint}"
        raise MissingToolError(message)
    return found


def _display(argv: Sequence[str]) -> str:
    """把 argv 拼成一行用于报错与 dry-run 显示.

    :param argv: 命令与参数
    :return: 单行命令文本
    """
    return " ".join(shlex.quote(str(arg)) for arg in argv)


def run(
    argv: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    extra_env: dict[str, str] | None = None,
    capture: bool = False,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """跑一条外部命令.

    `capture=True` 时接管 stdout/stderr 并按 UTF-8 解码; `False` 时子进程直接继承终端,
    适合 `perf record`、被测 workload 这类需要实时输出的命令.

    :param argv: 命令与参数, 不经过 shell
    :param cwd: 工作目录; `None` 取当前目录
    :param extra_env: 追加到当前环境变量上的键值
    :param capture: 是否捕获输出
    :param check: 非零退出码是否转成 `ProfileError`
    :return: 完成的进程
    :raises MissingToolError: 可执行文件无法启动
    :raises ProfileError: `check=True` 且退出码非零
    """
    command = [str(arg) for arg in argv]
    environment = {**os.environ, **(extra_env or {})}
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=environment,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=capture,
            check=False,
        )
    except OSError as error:
        raise MissingToolError(f"无法启动 {command[0]!r}: {error}") from error
    if check and completed.returncode != 0:
        detail = (completed.stderr or "").strip()
        suffix = f"; stderr: {detail[-800:]}" if detail else ""
        raise ProfileError(f"命令失败 (退出码 {completed.returncode}): {_display(command)}{suffix}")
    return completed


def capture_text(
    argv: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    extra_env: dict[str, str] | None = None,
) -> str:
    """跑命令并返回标准输出.

    :param argv: 命令与参数
    :param cwd: 工作目录
    :param extra_env: 追加的环境变量
    :return: 标准输出文本
    :raises MissingToolError: 可执行文件无法启动
    :raises ProfileError: 命令退出码非零
    """
    return run(argv, cwd=cwd, extra_env=extra_env, capture=True).stdout or ""
