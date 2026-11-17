# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.css — css 样式表实现 (CssHandler).

头部为顶层的成对闭合块注释, 共四行: 第 1 行开符、第 2-3 行为缩进的两行版权要素、
第 4 行闭符::

    /*
      Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
      SPDX-License-Identifier: MIT
    */

``/*`` 与 ``*/`` 一次闭合整个块 (块内两行不重复出现注释符), 与 html 的 ``<!--`` /
``-->`` 四行块注释同构 —— 二者共用同一套「成对闭合块注释」处理流程, 故本处理器继承
``HtmlHandler``, 仅改注释符与扩展名 (做法同 vue.py)。

位置: 有 ``@charset "utf-8";`` 时头部置于其下 (``split_prefix``)。``@charset`` 须为
样式表第一条语句、其前不得有任何字符 (含注释), 否则声明失效 —— 头部若抢占第 1 行
即破坏该声明, 故按 ``<!DOCTYPE ...>`` 之于 html 的方式处理。

旧头部识别: 除上述块形式外, 亦兼容逐行闭合的 ``/* ... */`` 连续注释 —— 见
``HtmlHandler.comment_block_end``。
"""

from __future__ import annotations

from typing import List, Tuple

from .html import HtmlHandler


class CssHandler(HtmlHandler):
    """css: 头部为顶层块注释 ``/*`` / 缩进两行要素 / ``*/`` 共四行."""

    name = "css"
    comment = "/*"
    comment_end = "*/"
    extensions = (".css",)

    def split_prefix(self, lines: List[str]) -> Tuple[List[str], int]:
        """``@charset ...;`` 保持在文件最前 (四行头部置于其下).

        CSS 规范要求 ``@charset`` 位于样式表最前、其前不得有字符, 故头部不抢占
        第 1 行。

        :param lines: 文件全文按行切分的结果
        :return: `(前缀行, 前缀行数)`; 无 `@charset` 时为空列表与 0
        """
        if lines and lines[0].lstrip().lower().startswith("@charset"):
            return [lines[0]], 1
        return [], 0
