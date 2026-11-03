# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.go — go 语言实现 (GoHandler).

头部为行注释; 平台分文件的 ``//go:build`` 构建约束允许被行注释与空行前置
(core 的 ``strip_old_header`` 以空行分段, 平台符号不会被误删)。
"""

from __future__ import annotations

from .base import LanguageHandler


class GoHandler(LanguageHandler):
    """go: 头部为行注释, 平台分文件的 //go:build 构建约束允许被其前置."""

    name = "go"
    comment = "//"
    extensions = (".go",)
