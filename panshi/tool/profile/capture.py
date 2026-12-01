# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""采集后端选择与产物落盘.

`perf` 与 `etw` 各自负责启动/停止采样, 本模块只做平台分派、目录准备与 dumper 文本
落盘, 让 CLI 拿到统一的 `CaptureResult`.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from mpr.base.filesystem import write_text_atomic

from . import etw, java, perf
from .errors import ProfileError, UnsupportedError


@dataclass(frozen=True, slots=True)
class CaptureResult:
    """一次采集的产物.

    :param backend: 实际使用的后端 `perf` / `etw`
    :param text: 后端输出的文本 (perf script 或 xperf dumper)
    :param trace: 原始 trace 文件
    :param text_path: 文本落盘路径
    """

    backend: str
    text: str
    trace: Path
    text_path: Path


def resolve_backend(backend: str) -> str:
    """把 `auto` 解析成当前平台的后端.

    :param backend: `auto` / `perf` / `etw`
    :return: `perf` 或 `etw`
    :raises UnsupportedError: 当前平台没有可用后端
    """
    if backend != "auto":
        return backend
    if sys.platform.startswith("linux"):
        return "perf"
    if sys.platform == "win32":
        return "etw"
    raise UnsupportedError(f"当前平台 {sys.platform!r} 没有原生采样后端; 可用 --input 分析已有 perf/ETW/pprof 数据")


def run_capture(
    backend: str,
    command: Sequence[str],
    output: str | Path,
    *,
    frequency: int = 999,
    process_name: str | None = None,
    pid: int | None = None,
    duration: float | None = None,
    event: str | None = None,
) -> CaptureResult:
    """按后端采集一段 workload 或运行中的进程.

    :param backend: `auto` / `perf` / `etw`
    :param command: 被测命令; `--pid` 模式下为空
    :param output: 产物目录
    :param frequency: perf 采样频率 (Hz)
    :param process_name: ETW 进程名过滤
    :param pid: 已运行进程的 PID
    :param duration: `--pid` 模式的采样秒数
    :param event: perf 事件, 如 `sched:sched_switch`
    :return: 采集结果
    :raises ProfileError: 参数不完整或没有样本
    :raises UnsupportedError: 平台/权限不满足, 或 ETW 使用 `--event`
    """
    if pid is not None:
        if command:
            raise ProfileError("--pid 与直接运行命令不能同时使用")
        if duration is None or duration <= 0:
            raise ProfileError("附加到进程需要 --duration (秒)")
    elif not command:
        raise ProfileError("缺少被测命令; 用 `--` 分隔 CLI 参数与命令")
    if frequency <= 0:
        raise ProfileError(f"采样频率必须为正: {frequency}")
    selected = resolve_backend(backend)
    if event and selected in {"etw", "jfr"}:
        raise UnsupportedError(f"{selected} 后端不支持 --event")
    if selected == "jfr" and pid is None:
        raise ProfileError("JFR 后端只支持 --pid 附加到已运行的 JVM")
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    if selected == "perf":
        text, trace = perf.capture(
            command or None,
            directory,
            frequency,
            pid=pid,
            duration=duration,
            event=event,
        )
    elif selected == "etw":
        text, trace = etw.capture(
            command or None,
            directory,
            process_name,
            pid=pid,
            duration=duration,
        )
    elif selected == "jfr":
        assert pid is not None
        text, trace = java.capture(pid, directory, duration or 0)
    else:
        raise UnsupportedError(f"未知采集后端: {backend!r}")
    text_path = directory / "profile.txt"
    write_text_atomic(str(text_path), text)
    return CaptureResult(selected, text, trace, text_path)
