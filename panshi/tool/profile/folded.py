# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""折叠栈模型与 folded 文本读写.

folded 是火焰图工具链的通用中间格式: 每行一条根→叶的调用栈, 最后一个空白后的整数
是样本数. 本模块只做解析、合并与格式化, 不关心样本来自 perf、ETW 还是 pprof.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .errors import ProfileError


@dataclass(frozen=True, slots=True)
class Stack:
    """一条聚合后的调用栈.

    :param frames: 根→叶的栈帧名, 长度至少为 1
    :param count: 该栈的样本数, 必须为正
    """

    frames: tuple[str, ...]
    count: int


def parse_folded(text: str) -> list[Stack]:
    """解析 folded 文本.

    :param text: `frame;frame;frame count` 形式的文本, 空行与 `#` 注释跳过
    :return: 按输入顺序排列的栈
    :raises ProfileError: 行内没有计数、计数非正整数或栈为空
    """
    stacks: list[Stack] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(None, 1)
        if len(parts) != 2:
            raise ProfileError(f"folded 第 {number} 行缺少计数: {line!r}")
        stack_text, count_text = parts
        try:
            count = int(count_text)
        except ValueError as error:
            raise ProfileError(f"folded 第 {number} 行计数不是整数: {count_text!r}") from error
        if count <= 0:
            raise ProfileError(f"folded 第 {number} 行计数必须为正: {count}")
        frames = tuple(part.strip() for part in stack_text.split(";") if part.strip())
        if not frames:
            raise ProfileError(f"folded 第 {number} 行栈为空")
        stacks.append(Stack(frames, count))
    return stacks


def aggregate(stacks: Iterable[Stack]) -> list[Stack]:
    """合并相同栈, 并按样本数降序、栈帧字典序升序排列.

    排序结果与输入顺序无关, 是渲染确定性的前提.

    :param stacks: 任意顺序的栈
    :return: 合并并排序后的栈; 输入为空时返回空列表
    """
    totals: dict[tuple[str, ...], int] = {}
    for stack in stacks:
        if stack.count <= 0:
            continue
        totals[stack.frames] = totals.get(stack.frames, 0) + stack.count
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return [Stack(frames, count) for frames, count in ordered]


def format_folded(stacks: Iterable[Stack]) -> str:
    """把栈格式化成 folded 文本.

    :param stacks: 任意顺序的栈
    :return: 每行 `frame;frame count`, 末尾有换行; 输入为空时返回空串
    """
    ordered = aggregate(stacks)
    return "".join(f"{';'.join(stack.frames)} {stack.count}\n" for stack in ordered)
