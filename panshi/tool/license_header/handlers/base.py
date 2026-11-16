# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.base — 语言写头策略抽象基类 (抽象处理流程).

语言差异经五个契约点表达: ``comment`` / ``extensions`` (注释符与支持的文件扩展
名)、``split_prefix`` (须置于头部之前的行)、``comment_block_end`` (旧头部注释段
边界)、``has_target_header`` (幂等判定)、``header_lines`` (目标头部行构建)。
各语言实现见本包其余模块。
"""

from __future__ import annotations

from abc import ABC
from typing import ClassVar, List, Tuple

from ..core import copyright_line, spdx_line


class LanguageHandler(ABC):
    """语言写头策略的抽象基类 (抽象处理流程)."""

    name: ClassVar[str]
    comment: ClassVar[str]
    extensions: ClassVar[Tuple[str, ...]]

    def split_prefix(self, lines: List[str]) -> Tuple[List[str], int]:
        """提取必须保持在文件最前 (头部之前) 的行. 返回 (prefix 行, 正文起点).

        默认语言无需前置行。

        :param lines: 文件全文按行切分的结果
        :return: `(前缀行, 正文起点行号)`; 无前缀时为空列表与 0
        """
        return [], 0

    def comment_block_end(self, lines: List[str], start: int) -> int:
        """返回自 start 起"紧邻连续注释段"的结束行号 (空行即段界, 供旧头部识别).

        start 处非注释行时返回 start (空段)。默认按纯行注释处理: 连续以
        ``comment`` 打头的行构成一段; 注释符成对出现且可跨行的语言 (html/vue)
        覆盖本方法, 以识别块形式的旧头部。

        :param lines: 文件全文按行切分的结果
        :param start: 注释段起始行号
        :return: 注释段结束行号(不含)
        """
        end = start
        while end < len(lines) and lines[end].strip().startswith(self.comment):
            end += 1
        return end

    def has_target_header(self, text: str, year: int) -> bool:
        """文本已含目标头部则视为已写头 (幂等判定). 默认 = 含版权行与 SPDX 行.

        :param text: 文件全文
        :param year: 目标头部里的版权年份
        :return: 已写头为真
        """
        return copyright_line(year) in text and spdx_line() in text

    def header_lines(self, lines: List[str], year: int) -> List[str]:
        """构建目标头部行 (不含 prefix 行). 默认 = 每行要素一条行注释.

        :param lines: 文件全文按行切分的结果
        :param year: 目标头部里的版权年份
        :return: 头部各行(含换行符前的原文)
        """
        return [
            f"{self.comment} {copyright_line(year)}",
            f"{self.comment} {spdx_line()}",
        ]
