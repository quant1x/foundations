# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.html — html 语言实现 (HtmlHandler).

头部为顶层的成对闭合块注释, 共四行: 第 1 行开符、第 2-3 行为缩进的两行版权要素、
第 4 行闭符::

    <!--
      Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
      SPDX-License-Identifier: MIT
    -->

块内两行不重复出现注释符, 由首尾 ``<!--`` / ``-->`` 一次闭合 (行注释符 ``#`` /
``//`` 在 html 中不是注释)。vue 单文件组件的顶层注释语法与 html 相同, 直接沿用
本处理器 (见 vue.py); css 样式表的 ``/*`` / ``*/`` 块注释与 html 同构 (同为四行,
成对闭合), 亦继承本处理器复用之, 另加 ``@charset`` 前置 (见 css.py)。

位置: 有 ``<!DOCTYPE ...>`` 时头部置于其下 (``split_prefix``), 声明行不被抢占。

旧头部识别: 除上述块形式外, 亦兼容逐行闭合的 ``<!-- ... -->`` 连续注释 —— 见
``comment_block_end``。
"""

from __future__ import annotations

from typing import List, Tuple

from ..core import copyright_line, spdx_line
from .base import LanguageHandler


class HtmlHandler(LanguageHandler):
    """html: 头部为顶层块注释 ``<!--`` / 缩进两行要素 / ``-->`` 共四行."""

    name = "html"
    comment = "<!--"
    comment_end = "-->"
    # 块内版权要素的缩进 (与开/闭符区分层次)
    indent = "  "
    extensions = (".html", ".htm")

    def split_prefix(self, lines: List[str]) -> Tuple[List[str], int]:
        """``<!DOCTYPE ...>`` 保持在文件最前 (四行头部置于其下).

        文档类型声明须先于任何内容才是惯例写法, 故头部不抢占第 1 行。

        :param lines: 文件全文按行切分的结果
        :return: `(前缀行, 正文起点行号)`; 无文档类型声明时为空列表与 0
        """
        if lines and lines[0].lstrip().lower().startswith("<!doctype"):
            return [lines[0]], 1
        return [], 0

    def header_lines(self, lines: List[str], year: int) -> List[str]:
        """构建四行块注释头部: 开符 / 缩进的版权行与 SPDX 行 / 闭符.

        :param lines: 文件全文按行切分的结果
        :param year: 目标头部里的版权年份
        :return: 头部各行
        """
        return [
            self.comment,
            f"{self.indent}{copyright_line(year)}",
            f"{self.indent}{spdx_line()}",
            self.comment_end,
        ]

    def comment_block_end(self, lines: List[str], start: int) -> int:
        """识别顶层块注释段: ``<!--`` 与 ``-->`` 分处不同行 (头部即此形态).

        块内各行不带 ``<!--`` 前缀, 只能按状态判入 —— 否则旧头部块会漏删, 在文件
        里残留孤立的 ``-->``; 故自 ``<!--`` 起吞至含 ``-->`` 的行为止。逐行完整的
        ``<!-- ... -->`` (开闭同行) 仍按普通行注释逐行累计。

        :param lines: 文件全文按行切分的结果
        :param start: 注释段起始行号
        :return: 注释段结束行号(不含)
        """
        end = start
        while end < len(lines):
            stripped = lines[end].strip()
            if not stripped.startswith(self.comment):
                break
            if self.comment_end in stripped[len(self.comment):]:
                end += 1
                continue
            end += 1  # 块起始行: 继续吞到闭合行 (含) 为止
            while end < len(lines) and self.comment_end not in lines[end]:
                end += 1
            if end < len(lines):
                end += 1
        return end
