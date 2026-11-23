# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers.zig — zig 语言实现 (ZigHandler).

头部为行注释; ``//!`` 容器级文档注释允许被头部行注释前置 (core 的
``strip_old_header`` 以空行分段, 文档注释不会被误删)。
"""

from __future__ import annotations

from .base import LanguageHandler


class ZigHandler(LanguageHandler):
    """zig: 头部为行注释, //! 容器级文档注释允许被其前置."""

    name = "zig"
    comment = "//"
    extensions = (".zig",)
