# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.javascript — javascript 语言实现
(JavaScriptHandler).

头部直接位于文件最前 (行注释 ``//``)。ESM (``.mjs``) / CommonJS (``.cjs``) 与
JSX (``.jsx``) 同一语言的不同语法形态, 头部写法一致, 一并纳入本处理器。
"""

from __future__ import annotations

from .base import LanguageHandler


class JavaScriptHandler(LanguageHandler):
    """javascript: 头部直接位于文件最前 (含 .mjs/.cjs/.jsx 各语法形态)."""

    name = "javascript"
    comment = "//"
    extensions = (".js", ".mjs", ".cjs", ".jsx")
