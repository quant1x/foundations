# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""采样结果的质量检查: 符号缺失时不要输出一张全是 `[unknown]` 的图.

这里不检查构建类型 (debug / release), 也不读 DWARF / PDB; 只看 profiler 交回来的帧名:
`perf` 与 ETW 在缺少符号时会给出 `[unknown]`、`0x...` 或 `module!0x...`. 无符号叶子
占比过高说明采样停在了无法解析的地址, 此时生成的火焰图没有诊断价值, 应直接报错退出.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .errors import ProfileError
from .folded import Stack, aggregate

UNKNOWN_FRAMES = frozenset({"[unknown]", "unknown", "??", "???", "0x0"})
REFUSE_LEAF_RATIO = 0.9
WARN_LEAF_RATIO = 0.2
WARN_FRAME_RATIO = 0.5

_HEX = re.compile(r"^0x[0-9a-fA-F]+$")
_UNRESOLVED = re.compile(r"^[^!]+!0x[0-9a-fA-F]+$")


def is_unknown(frame: str) -> bool:
    """判断一个栈帧是否是无符号帧.

    :param frame: 栈帧名
    :return: `[unknown]`、纯地址、`module!0x...` 或空帧为真
    """
    text = frame.strip()
    if not text:
        return True
    if text.lower() in UNKNOWN_FRAMES:
        return True
    if _HEX.match(text):
        return True
    return bool(_UNRESOLVED.match(text))


@dataclass(frozen=True, slots=True)
class SymbolReport:
    """一次采样的符号覆盖情况.

    :param total: 总权重 (按样本数加权)
    :param leaf_unknown: 叶子无符号的权重
    :param frame_unknown: 无符号帧的加权数量
    :param total_frames: 全部帧的加权数量
    """

    total: int
    leaf_unknown: int
    frame_unknown: int
    total_frames: int

    @property
    def leaf_ratio(self) -> float:
        """叶子无符号的权重占比.

        :return: 0.0 到 1.0
        """
        return self.leaf_unknown / self.total if self.total else 0.0

    @property
    def frame_ratio(self) -> float:
        """无符号帧的数量占比.

        :return: 0.0 到 1.0
        """
        return self.frame_unknown / self.total_frames if self.total_frames else 0.0


def assess(stacks: Iterable[Stack]) -> SymbolReport:
    """统计符号覆盖情况.

    :param stacks: 任意顺序的栈
    :return: 加权后的统计
    """
    total = leaf_unknown = frame_unknown = total_frames = 0
    for stack in aggregate(stacks):
        weight = stack.count
        total += weight
        total_frames += weight * len(stack.frames)
        if is_unknown(stack.frames[-1]):
            leaf_unknown += weight
        frame_unknown += weight * sum(1 for frame in stack.frames if is_unknown(frame))
    return SymbolReport(total, leaf_unknown, frame_unknown, total_frames)


def ensure_symbols(stacks: Iterable[Stack], source: str) -> SymbolReport:
    """符号不足到无法生成有效火焰图时抛错.

    :param stacks: 采样栈
    :param source: 用于错误信息的来源 (文件或采集目录)
    :return: 符号统计; 通过检查时由调用方决定是否打印警告
    :raises ProfileError: 没有样本, 或超过 `REFUSE_LEAF_RATIO` 的叶子帧无符号
    """
    report = assess(stacks)
    if report.total <= 0:
        raise ProfileError(f"{source}: 没有可用的采样数据")
    if report.leaf_ratio >= REFUSE_LEAF_RATIO:
        raise ProfileError(
            f"{source}: {report.leaf_ratio:.0%} 的采样叶子帧没有符号 "
            "([unknown] / 0x... / module!0x...), 无法生成有效火焰图。"
            "请确认二进制带符号与栈回溯信息: C/C++ 用 -g -fno-omit-frame-pointer; "
            "Rust 用 [profile.release] debug=1 与 -Cforce-frame-pointers=yes; "
            "Windows 把 PDB 放进 _NT_SYMBOL_PATH; 或改用带函数名的 pprof profile。"
        )
    return report


def warning(report: SymbolReport, source: str) -> str | None:
    """符号覆盖不足但不至于拒绝时的提示.

    :param report: 符号统计
    :param source: 来源
    :return: 提示文本; 覆盖足够时返回 `None`
    """
    if report.leaf_ratio >= WARN_LEAF_RATIO or report.frame_ratio >= WARN_FRAME_RATIO:
        return (
            f"{source}: {report.leaf_ratio:.0%} 的叶子帧 / {report.frame_ratio:.0%} 的帧没有符号; "
            "火焰图只覆盖有符号的部分"
        )
    return None
