# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.python — python 语言实现 (PythonHandler).

shebang 位于文件第 1 行; PEP 263 编码声明必须位于前两行 (无 shebang 时为第
1 行, 有 shebang 时为第 2 行)。头部 = 编码声明行 + 版权行 + SPDX 行; 缺失
编码声明时自动补于头部最前。
"""

from __future__ import annotations

import re
from typing import List, Tuple

from ..core import CODING_LINE, copyright_line, spdx_line
from .base import LanguageHandler

# PEP 263 编码声明: 仅允许在文件第 1 行 (无 shebang) 或第 2 行 (有 shebang)。
# 本工具**强制 UTF-8**: `_COOKIE_ANY_RE` 只用来定位声明行(任何大小写/别名),
# `_COOKIE_UTF8_RE` 才是合规形态 —— 大写 `UTF-8`。不合规的声明不报错, 直接改写成
# 规范那一行(见 `split_prefix`), 别让同一个文件里躺两行 coding。
_COOKIE_ANY_RE = re.compile(r"^#.*?coding[:=]\s*[-\w.]+")
_COOKIE_UTF8_RE = re.compile(r"^#.*?coding[:=]\s*UTF-8(?![^\s])")


class PythonHandler(LanguageHandler):
    """python: shebang 第 1 行; PEP 263 编码声明必须位于前两行."""

    name = "python"
    comment = "#"
    extensions = (".py",)

    def split_prefix(self, lines: List[str]) -> Tuple[List[str], int]:
        """shebang 与 PEP 263 编码声明保持在文件最前 (头部置于其下).

        编码声明不合规(大小写或别名)时改写成统一的那一行, 不保留原写法。

        :param lines: 文件全文按行切分的结果
        :return: `(前缀行, 正文起点行号)`; 无 shebang 与声明时为空列表与 0
        """
        prefix: List[str] = []
        i = 0
        if lines and lines[0].startswith("#!"):
            prefix.append(lines[0])
            i = 1
        # 编码声明允许位于第 1 行 (无 shebang) 或第 2 行 (有 shebang)
        for j in range(min(2, len(lines))):
            if _COOKIE_ANY_RE.match(lines[j]) and lines[j] not in prefix:
                # 合规的原样留; 大小写/别名一律改写成规范那一行(强制 UTF-8)
                prefix.append(lines[j] if _COOKIE_UTF8_RE.match(lines[j]) else CODING_LINE)
                if j >= i:
                    i = j + 1
                break
        return prefix, i

    def has_target_header(self, text: str, year: int) -> bool:
        """已写头的判据: 版权行、SPDX 行、以及前两行内合规的 UTF-8 编码声明

        :param text: 文件全文
        :param year: 目标头部里的版权年份
        :return: 三项齐备为真
        """
        if copyright_line(year) not in text:
            return False
        if spdx_line() not in text:
            return False
        return any(_COOKIE_UTF8_RE.match(ln) for ln in text.splitlines()[:2])

    def header_lines(self, lines: List[str], year: int) -> List[str]:
        """构建头部: 版权行 + SPDX 行; 文件前两行没有编码声明时在最前补一行

        :param lines: 文件全文按行切分的结果
        :param year: 目标头部里的版权年份
        :return: 头部各行
        """
        header = [
            f"{self.comment} {copyright_line(year)}",
            f"{self.comment} {spdx_line()}",
        ]
        if not any(_COOKIE_ANY_RE.match(ln) for ln in lines[:2]):
            header.insert(0, CODING_LINE)
        return header
