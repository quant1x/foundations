# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把折叠栈渲染成静态 SVG 火焰图.

排版沿用火焰图的通用口径: 根在底部, 叶在顶部; 横轴宽度与样本数成正比, 同层按总样本
数降序排列. 颜色只由帧名哈希决定, 同一帧在不同图里同色. 输出不含时间戳与随机数,
同样的输入多次渲染字节一致.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape

from mpr.base.filesystem import write_text_atomic

from .folded import Stack, aggregate
from .errors import ProfileError

MARGIN = 12
HEADER_HEIGHT = 52
FOOTER_HEIGHT = 20
FRAME_HEIGHT = 16
MIN_WIDTH = 400
FONT_FAMILY = "Verdana, DejaVu Sans, sans-serif"

# 12 色固定调色板: 相邻色相拉开, 文本统一用深色
_PALETTE = (
    "#f6cf9b",
    "#f3b98d",
    "#ef9f7e",
    "#e98577",
    "#dd6f77",
    "#c95d82",
    "#ae5588",
    "#8f5487",
    "#72547f",
    "#5a4e72",
    "#4a4660",
    "#40404f",
)


class Node:
    """火焰图树节点.

    :param name: 帧名
    """

    __slots__ = ("name", "self_count", "total", "children")

    def __init__(self, name: str) -> None:
        self.name = name
        self.self_count = 0
        self.total = 0
        self.children: dict[str, Node] = {}


def build_tree(stacks: Iterable[Stack]) -> Node:
    """把栈列表折成一棵树.

    :param stacks: 根→叶的栈
    :return: 名为 `all` 的根节点
    """
    root = Node("all")
    for stack in aggregate(stacks):
        root.total += stack.count
        node = root
        for frame in stack.frames:
            child = node.children.get(frame)
            if child is None:
                child = Node(frame)
                node.children[frame] = child
            child.total += stack.count
            node = child
        node.self_count += stack.count
    return root


def _color(name: str) -> str:
    """按帧名取固定颜色.

    :param name: 帧名
    :return: `#rrggbb` 颜色
    """
    value = 0x811C9DC5
    for byte in name.encode("utf-8"):
        value ^= byte
        value = (value * 0x01000193) & 0xFFFFFFFF
    return _PALETTE[value % len(_PALETTE)]


def _label(name: str, width: float) -> str:
    """按可用宽度截断帧名.

    :param name: 帧名
    :param width: 该帧的像素宽
    :return: 可直接放进 SVG 的文本; 过窄时返回空串
    """
    budget = int((width - 6) / 6.5)
    if budget < 3:
        return ""
    if len(name) <= budget:
        return name
    return name[: max(1, budget - 1)] + "…"


def _rects(node: Node, depth: int, left: float, total: int, plot_width: float, height: int, lines: list[str]) -> None:
    """递归渲染节点及其子节点.

    :param node: 当前节点
    :param depth: 深度, 根为 0
    :param left: 当前节点左边界相对绘图区的偏移
    :param total: 全图样本总数
    :param plot_width: 绘图区像素宽
    :param height: SVG 总高
    :param lines: 追加 SVG 片段
    """
    if node.total <= 0:
        return
    width = plot_width * node.total / total
    x = MARGIN + plot_width * left / total
    y = height - FOOTER_HEIGHT - (depth + 1) * FRAME_HEIGHT
    percent = 100.0 * node.total / total
    tooltip = f"{node.name} | self {node.self_count} | total {node.total} ({percent:.1f}%)"
    lines.append(
        f"<g><title>{escape(tooltip)}</title>"
        f'<rect x="{x:.2f}" y="{y}" width="{max(width - 0.5, 0.5):.2f}" height="{FRAME_HEIGHT - 1}" '
        f'rx="2" fill="{_color(node.name)}" stroke="#ffffff" stroke-width="0.5"/></g>'
    )
    text = _label(node.name, width)
    if text:
        lines.append(
            f'<text x="{x + 3:.2f}" y="{y + FRAME_HEIGHT - 4}" font-size="11" '
            f'font-family="{FONT_FAMILY}" fill="#1f1f1f">{escape(text)}</text>'
        )
    offset = left
    for child in sorted(node.children.values(), key=lambda item: (-item.total, item.name)):
        _rects(child, depth + 1, offset, total, plot_width, height, lines)
        offset += child.total


def render_svg(stacks: Iterable[Stack], title: str = "CPU flame graph", width: int = 1200) -> str:
    """渲染火焰图 SVG.

    :param stacks: 根→叶的栈
    :param title: 图标题
    :param width: SVG 像素宽, 不得小于 400
    :return: 完整 SVG 文本, 以 XML 声明开头
    :raises ProfileError: 宽度过小或没有正样本
    """
    if width < MIN_WIDTH:
        raise ProfileError(f"火焰图宽度不得小于 {MIN_WIDTH}px: {width}")
    ordered = aggregate(stacks)
    root = build_tree(ordered)
    if root.total <= 0:
        raise ProfileError("没有可渲染的样本")
    depth = 0
    stack: list[tuple[Node, int]] = [(root, 0)]
    while stack:
        node, level = stack.pop()
        depth = max(depth, level)
        stack.extend((child, level + 1) for child in node.children.values())
    height = HEADER_HEIGHT + (depth + 1) * FRAME_HEIGHT + FOOTER_HEIGHT
    plot_width = width - 2 * MARGIN
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{MARGIN}" y="24" font-size="16" font-weight="bold" '
        f'font-family="{FONT_FAMILY}" fill="#1f1f1f">{escape(title)}</text>',
        f'<text x="{MARGIN}" y="42" font-size="11" font-family="{FONT_FAMILY}" '
        f'fill="#555555">total: {root.total} | stacks: {len(ordered)}</text>',
    ]
    _rects(root, 0, 0, root.total, plot_width, height, lines)
    lines.append(
        f'<text x="{MARGIN}" y="{height - 6}" font-size="10" font-family="{FONT_FAMILY}" '
        f'fill="#888888">generated by labs-profile</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def write_if_changed(path: str | Path, text: str) -> bool:
    """内容不同才写盘, 保持重复运行的产物 mtime 与字节都不变.

    :param path: 目标文件
    :param text: 文本内容
    :return: 实际写入返回 `True`, 内容未变返回 `False`
    """
    target = Path(path)
    data = text.encode("utf-8")
    if target.is_file() and target.read_bytes() == data:
        return False
    write_text_atomic(str(target), text)
    return True
