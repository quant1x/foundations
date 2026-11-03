# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.rust — rust 语言实现 (RustHandler).

``//!`` 模块文档与 ``#![...]`` 内部属性允许被头部行注释前置 (core 的
``strip_old_header`` 以空行分段, 模块文档不会被误删)。
"""

from __future__ import annotations

from .base import LanguageHandler


class RustHandler(LanguageHandler):
    """rust: //! 模块文档与 #![...] 内部属性允许被头部行注释前置."""

    name = "rust"
    comment = "//"
    extensions = (".rs",)
