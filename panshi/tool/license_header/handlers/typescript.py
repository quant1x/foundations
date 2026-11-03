# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.typescript — typescript 语言实现
(TypeScriptHandler).

头部直接位于文件最前 (行注释 ``//``)。模块形式 (``.mts`` / ``.cts``) 与
TSX (``.tsx``) 头部写法一致, 一并纳入本处理器; ``.d.ts`` 声明文件同属 ``.ts``
后缀, 亦由本处理器覆盖。
"""

from __future__ import annotations

from .base import LanguageHandler


class TypeScriptHandler(LanguageHandler):
    """typescript: 头部直接位于文件最前 (含 .mts/.cts/.tsx/.d.ts)."""

    name = "typescript"
    comment = "//"
    extensions = (".ts", ".mts", ".cts", ".tsx")
