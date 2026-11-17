# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.cpp — c++ 语言实现 (CppHandler).

头部直接位于文件最前 (本仓库 .h/.hpp/.c 亦为 C/C++ 平铺实现, 统一纳入)。
"""

from __future__ import annotations

from .base import LanguageHandler


class CppHandler(LanguageHandler):
    """c++: 头部直接位于文件最前 (含 .h/.hpp/.c 平铺实现)."""

    name = "c++"
    comment = "//"
    extensions = (".c", ".cc", ".cpp", ".h", ".hpp")
