# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Windows ETW 采样: `xperf` dumper 文本解析与现场采集.

采集部分需要管理员 (或 Performance Log Users 组); 解析部分只是文本, 任何平台都能跑,
因此可以把别处生成的 dumper 文本拿过来分析. dumper 的两种事件格式:

    SampledProfile, TimeStamp, Process Name ( PID), ThreadID, PrgrmCtr, CPU, ..., Count, Type
    Stack, TimeStamp, ThreadID, No., Address, Image!Function

同一次采样的 `Stack` 行可能与 `SampledProfile` 行相隔若干行, 按 `(TimeStamp, ThreadID)`
关联; 栈帧是叶→根, 反转后补上进程/线程根帧.
"""

from __future__ import annotations

import csv
import ctypes
import io
import re
import sys
import time
from pathlib import Path
from typing import Sequence

from . import process
from .errors import ProfileError, UnsupportedError
from .folded import Stack

_PROCESS = re.compile(r"^(?P<name>.*?)\s*\(\s*(?P<pid>\d+)\s*\)$")
_INT = re.compile(r"^\d+$")


def _process_label(text: str) -> tuple[str, str]:
    """拆进程字段成 `(名字, pid)`.

    :param text: `xperf.exe ( 288)` 形式的字段
    :return: `(名字, pid 文本)`; 解析失败时 pid 为 `?`
    """
    match = _PROCESS.match(text.strip())
    if match:
        return match.group("name").strip(), match.group("pid")
    return text.strip(), "?"


def _clean_symbol(text: str) -> str:
    """清洗 ETW 符号, 去掉 folded 分隔符与空白.

    :param text: `Image!Function` 形式
    :return: 可放进 folded 行的符号
    """
    symbol = text.strip().replace(";", ":").replace('"', "").replace("'", "`").replace(" ", "_")
    return symbol or "[unknown]"


def parse_dumper(text: str, process_name: str | None = None, process_id: int | None = None) -> list[Stack]:
    """解析 `xperf -a dumper` 文本.

    :param text: dumper 输出
    :param process_name: 只保留该进程名的样本; `None` 保留全部
    :param process_id: 只保留该 PID 的样本; `None` 保留全部
    :return: 根→叶的栈
    """
    samples: dict[tuple[int, int], tuple[str, int]] = {}
    rows: dict[tuple[int, int], dict[int, str]] = {}
    current_key: tuple[int, int] | None = None
    current_used = False
    reader = csv.reader(io.StringIO(text), skipinitialspace=True)
    for row in reader:
        if not row:
            continue
        kind = row[0].strip()
        if kind == "SampledProfile" and len(row) >= 9:
            current_key = None
            try:
                timestamp = int(row[1])
                thread = int(row[3])
            except ValueError:
                continue
            name, pid = _process_label(row[2])
            if name.lower() == "idle":
                continue
            if process_name is not None and name != process_name:
                continue
            if process_id is not None and pid != "?" and int(pid) != process_id:
                continue
            count = int(row[8]) if _INT.match(row[8].strip()) else 1
            if count <= 0:
                count = 1
            key = (timestamp, thread)
            previous = samples.get(key)
            if previous is None:
                samples[key] = (f"{name}({pid})({thread})", count)
            else:
                samples[key] = (previous[0], previous[1] + count)
        elif kind == "Stack" and len(row) >= 6:
            try:
                timestamp = int(row[1])
                thread = int(row[2])
                number = int(row[3])
            except ValueError:
                current_key = None
                continue
            key = (timestamp, thread)
            if key != current_key:
                current_key = key
                # 同一 (timestamp, tid) 可能有多段 Stack; 只取第一段, 避免把别的
                # 事件 (上下文切换等) 的栈拼进采样栈.
                current_used = key not in rows
                if current_used:
                    rows[key] = {}
            if current_used:
                rows[key][number] = row[5].strip()
        else:
            current_key = None

    stacks: list[Stack] = []
    for key, (label, count) in samples.items():
        frame_rows = rows.get(key)
        if not frame_rows:
            continue
        leaf_to_root = [_clean_symbol(frame_rows[number]) for number in sorted(frame_rows)]
        root_to_leaf = [label, *reversed(leaf_to_root)]
        stacks.append(Stack(tuple(root_to_leaf), count))
    return stacks


def is_admin() -> bool:
    """当前进程是否有管理员权限.

    :return: Windows 上且已提权为真, 其余为假
    """
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def capture(
    command: Sequence[str] | None,
    output: str | Path,
    process_name: str | None = None,
    *,
    pid: int | None = None,
    duration: float | None = None,
) -> tuple[str, Path]:
    """在 Windows 上用 ETW 采集一段 workload 或运行中的进程, 返回 dumper 文本与 trace 路径.

    `--pid` 模式不启动新命令, 只按 `--duration` 等待; 采样仍是系统级, 由调用方按 PID 过滤.

    :param command: 被测命令; `--pid` 模式下应为 `None`
    :param output: 产物目录
    :param process_name: 可选进程名过滤
    :param pid: 已运行进程的 PID
    :param duration: `--pid` 模式的采样秒数
    :return: `(dumper 文本, trace.etl 路径)`
    :raises UnsupportedError: 非 Windows 平台或没有管理员权限
    :raises MissingToolError: 找不到 xperf
    :raises ProfileError: 参数不完整, xperf 或 workload 失败
    """
    if sys.platform != "win32":
        raise UnsupportedError(f"ETW 采集只在 Windows 上可用, 当前平台是 {sys.platform!r}")
    if not is_admin():
        raise UnsupportedError(
            "ETW 采集需要管理员权限 (或 Performance Log Users 组); "
            "请以管理员身份运行, 或用 --input 分析已有的 .etl/dumper 文本"
        )
    if pid is not None:
        if duration is None or duration <= 0:
            raise ProfileError("附加到进程需要 --duration (秒)")
    elif not command:
        raise ProfileError("缺少被测命令; 用 `--` 分隔 CLI 参数与命令")
    xperf = process.require_tool("xperf", "Windows Performance Toolkit (WPT) 提供 xperf")
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    etl = directory / "trace.etl"
    text_path = directory / "profile.txt"
    started = False
    try:
        process.run(
            [xperf, "-on", "PROC_THREAD+LOADER+PROFILE", "-stackwalk", "Profile", "-f", str(etl)],
            check=True,
        )
        started = True
        if pid is not None:
            time.sleep(duration or 0)
        else:
            completed = process.run(list(command or []), check=False)
            if completed.returncode != 0:
                raise ProfileError(f"被测命令退出码 {completed.returncode}, 未生成有效采样")
    finally:
        if started:
            process.run([xperf, "-d", str(etl)], check=True)
    process.run(
        [xperf, "-i", str(etl), "-symbols", "-o", str(text_path), "-a", "dumper", "-stacktimeshifting"],
        check=True,
    )
    if not text_path.is_file():
        raise ProfileError("xperf 没有生成 dumper 文本")
    text = text_path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        raise ProfileError("xperf dumper 输出为空")
    return text, etl
