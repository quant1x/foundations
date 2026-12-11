# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""md2pdf —— 把 Markdown 文档转成 **可打印的 PDF**.

面向仓库里的长文档（设计稿、工单汇总、规范整理）: 表格按内容分配列宽不被压成一字宽,
标题后可选插目录, 纸张与页边距可调（含 GB/T 9704-2012 公文版式）.

分两层, 可以分开用:

- :mod:`panshi.tool.md2pdf.render` —— Markdown → 整页 HTML（依赖 `markdown`）;
- :mod:`panshi.tool.md2pdf.pdf` —— HTML → PDF（依赖 `playwright` 与本机 Chromium）.

边界: 本工具**不**做 Markdown 方言扩展（脚注、数学公式、图表渲染都不管）, 也**不**改
源文件; 产物只有目标 PDF 一个, 中间 HTML 在打印结束后删除.

两个第三方包都是可选依赖, 装不上不影响 panshi 的核心能力::

    pip install "panshi[pdf]"        # markdown + playwright
    playwright install chromium      # 首次使用需装浏览器
"""

from __future__ import annotations

from .cli import main

__all__ = ["main"]
