# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.java — java 语言实现 (JavaHandler).

头部直接位于文件最前。
"""

from __future__ import annotations

from .base import LanguageHandler


class JavaHandler(LanguageHandler):
    """java: 头部直接位于文件最前."""

    name = "java"
    comment = "//"
    extensions = (".java",)
