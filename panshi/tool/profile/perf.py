# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Linux `perf script` 文本解析与 `perf record` 现场采集.

`perf script` 的每个采样块由一行头 (comm / pid / cpu / 时间 / 事件) 和若干缩进的栈帧
组成; 栈帧是叶→根顺序, 这里反转成 folded 约定的根→叶. 只取符号名, 丢掉地址与
`+0x..` 偏移以及尾部 `(dso)`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Sequence

from . import process
from .errors import ProfileError, UnsupportedError
from .folded import Stack

_HEADER = re.compile(r"^\s*(?P<comm>.*?)\s+(?P<pid>\d+)(?:/\d+)?\s+\[(?P<cpu>\d+)\]\s+[\d.]+:\s+")
_ADDRESS = re.compile(r"^(?:0x[0-9a-fA-F]+|[0-9a-fA-F]{8,})$")
_OFFSET = re.compile(r"\+0x[0-9a-fA-F]+$")
_DSO = re.compile(r"\s+\([^()]*\)\s*$")
_INLINE = re.compile(r"\s+\(inlined\)\s*$")


def _clean_frame(line: str) -> str:
    """把一行栈帧清洗成符号名.

    :param line: `perf script` 的缩进栈帧行
    :return: 符号名; 无法识别时返回 `[unknown]`
    """
    text = line.strip()
    if not text:
        return ""
    text = _DSO.sub("", text)
    text = _INLINE.sub("", text)
    parts = text.split(None, 1)
    if parts and _ADDRESS.match(parts[0]):
        text = parts[1] if len(parts) > 1 else "[unknown]"
    text = _OFFSET.sub("", text).strip()
    if not text or text in {"[unknown]", "0x0"}:
        return "[unknown]"
    return text


def _comm(line: str) -> str:
    """从采样头里取进程名.

    :param line: `perf script` 的采样头行
    :return: 进程名; 解析失败时取第一个空白分隔的字段
    """
    match = _HEADER.match(line)
    if match:
        return match.group("comm").strip() or "[unknown]"
    fields = line.split()
    return fields[0] if fields else "[unknown]"


def parse_perf_script(text: str) -> list[Stack]:
    """解析 `perf script` 文本.

    :param text: `perf script -i perf.data` 的输出
    :return: 根→叶的栈, 每个采样块计 1
    """
    stacks: list[Stack] = []
    comm = "[unknown]"
    frames: list[str] = []

    def flush() -> None:
        """结束当前采样块: 反转栈帧并追加进程名."""
        nonlocal frames
        if frames:
            stacks.append(Stack(tuple([comm, *reversed(frames)]), 1))
        frames = []

    for raw in text.splitlines():
        if not raw.strip():
            flush()
            continue
        if raw[:1].isspace():
            frame = _clean_frame(raw)
            if frame:
                frames.append(frame)
            continue
        flush()
        comm = _comm(raw)
    flush()
    return stacks


def capture(
    command: Sequence[str] | None,
    output: str | Path,
    frequency: int = 999,
    *,
    pid: int | None = None,
    duration: float | None = None,
    event: str | None = None,
) -> tuple[str, Path]:
    """在 Linux 上跑 `perf record`, 返回 `perf script` 文本与 perf.data 路径.

    两种模式: 直接跑命令 (`-- cmd`), 或附加到已运行进程 (`--pid` + `--duration`).
    后者对应 `perf record -p PID -g -- sleep N`, 适合不能重启的服务.

    :param command: 被测命令; `--pid` 模式下应为 `None`
    :param output: 产物目录
    :param frequency: 采样频率 (Hz)
    :param pid: 已运行进程的 PID
    :param duration: `--pid` 模式的采样秒数
    :param event: perf 事件, 如 `sched:sched_switch`; `None` 用默认 CPU 事件
    :return: `(perf script 文本, perf.data 路径)`
    :raises UnsupportedError: 非 Linux 平台
    :raises MissingToolError: 找不到 perf
    :raises ProfileError: 参数不完整、perf 退出码非零或输出为空
    """
    if not sys.platform.startswith("linux"):
        raise UnsupportedError(f"perf 采集只在 Linux 上可用, 当前平台是 {sys.platform!r}")
    if pid is not None:
        if duration is None or duration <= 0:
            raise ProfileError("附加到进程需要 --duration (秒)")
        workload = ["sleep", str(duration)]
    else:
        if not command:
            raise ProfileError("缺少被测命令; 用 `--` 分隔 CLI 参数与命令")
        workload = list(command)
    perf = process.require_tool("perf", "Linux 需要 perf 包 (linux-tools / perf)")
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    data = directory / "perf.data"
    argv = [perf, "record", "-F", str(frequency), "-g"]
    if event:
        argv += ["-e", event]
    if pid is not None:
        argv += ["-p", str(pid)]
    argv += ["-o", str(data), "--", *workload]
    process.run(argv, check=True)
    text = process.capture_text([perf, "script", "-i", str(data)])
    if not text.strip():
        raise ProfileError("perf script 没有输出, 检查 perf_event_paranoid 与采样频率")
    return text, data
