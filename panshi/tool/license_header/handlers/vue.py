# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license_header.handlers.vue — vue 单文件组件实现 (VueHandler).

vue SFC 的三个顶层块 (``<template>`` / ``<script>`` / ``<style>``) 之外, ``#`` /
``//`` 等行注释符不是合法注释, 头部只能写成 HTML 注释 —— 与 html 同一套语法
(``<!--`` 开符、``-->`` 闭符, 一次闭合整个块), 故直接继承 ``HtmlHandler``, 仅
改注册名与扩展名::

    <!--
      Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
      SPDX-License-Identifier: MIT
    -->

块位置: 头部位于文件最前 (三个顶层块之前), 无需 ``split_prefix``。
"""

from __future__ import annotations

from .html import HtmlHandler


class VueHandler(HtmlHandler):
    """vue: 顶层注释语法同 html (四行块注释), 仅扩展名与适用位置不同."""

    name = "vue"
    extensions = (".vue",)
