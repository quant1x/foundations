# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""输入格式探测与统一读取.

`auto` 的顺序: gzip 魔数 → pprof; 出现 `SampledProfile,` → ETW dumper; 行尾带整数且
含分号 → folded; 其余按 `perf script` 试解析. 单一帧的 folded 与 perf 头无法可靠区分,
需要显式 `--format folded`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from . import etw, java, perf, pprof
from .errors import ProfileError
from .folded import Stack, parse_folded

FORMATS = ("auto", "folded", "perf", "pprof", "etw", "jfr")
_FOLDED = re.compile(r"^\S[^;]*(?:;[^;]+)+\s+\d+\s*$")
_SINGLE_FOLDED = re.compile(r"^\S.*\s+\d+\s*$")


def detect_format(data: bytes) -> str:
    """按内容猜输入格式.

    :param data: 原始字节
    :return: `folded` / `perf` / `pprof` / `etw`
    """
    if data[:2] == b"\x1f\x8b":
        return "pprof"
    if data[:4] == b"FLR\x00":
        return "jfr"
    text = data.decode("utf-8", errors="replace")
    if text.lstrip().startswith("{") and '"jdk.ExecutionSample"' in text:
        return "jfr"
    if "SampledProfile," in text or "\nStack," in text:
        return "etw"
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if _FOLDED.match(stripped):
            return "folded"
        # 单帧 folded 与 perf 头都可能以 "名字 数字" 结尾; perf 头一定带 [cpu] 与时间冒号.
        if _SINGLE_FOLDED.match(stripped) and "[" not in stripped and ":" not in stripped:
            return "folded"
    return "perf"


def parse_text(text: str, fmt: str = "auto") -> list[Stack]:
    """解析文本格式.

    :param text: 输入文本
    :param fmt: `auto` / `folded` / `perf` / `etw`
    :return: 根→叶的栈
    :raises ProfileError: 格式不支持或没有样本
    """
    if fmt == "auto":
        fmt = detect_format(text.encode("utf-8"))
    if fmt == "folded":
        stacks = parse_folded(text)
    elif fmt == "perf":
        stacks = perf.parse_perf_script(text)
    elif fmt == "etw":
        stacks = etw.parse_dumper(text)
    elif fmt == "jfr":
        stacks = java.parse_json(text)
    elif fmt == "pprof":
        raise ProfileError("pprof 是二进制格式, 不能按文本解析")
    else:
        raise ProfileError(f"未知格式: {fmt!r}")
    if not stacks:
        raise ProfileError("输入里没有采样数据")
    return stacks


def load(path: str | Path, fmt: str = "auto") -> list[Stack]:
    """读取输入文件.

    :param path: 文件路径; `-` 表示标准输入
    :param fmt: 格式; `auto` 按内容探测
    :return: 根→叶的栈
    :raises ProfileError: 文件为空、格式不支持或没有样本
    """
    if str(path) == "-":
        data = sys.stdin.buffer.read()
    else:
        try:
            data = Path(path).read_bytes()
        except OSError as error:
            raise ProfileError(f"无法读取 {path}: {error}") from error
    if not data:
        raise ProfileError(f"{path}: 输入为空")
    if fmt == "auto":
        fmt = detect_format(data)
    if fmt == "pprof":
        stacks = pprof.read_pprof_bytes(data)
    elif fmt == "jfr":
        if data[:4] == b"FLR\x00":
            if str(path) == "-":
                raise ProfileError("JFR 二进制需要文件路径, 不能从标准输入读取")
            stacks = java.read_jfr(path)
        else:
            stacks = java.parse_json(data.decode("utf-8", errors="replace"))
    else:
        stacks = parse_text(data.decode("utf-8", errors="replace"), fmt)
    if not stacks:
        raise ProfileError(f"{path}: 没有采样数据")
    return stacks
