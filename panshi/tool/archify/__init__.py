# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""archify —— 用本机 **archify** 把一份 architecture JSON 渲染成架构图 HTML.

面向仓库架构 JSON: 不自带渲染器与 schema, 只定位本机已安装的 archify 并调用
`archify render architecture <input.json> <output.html>`, 与其保持同一份校验与
布局口径. 缺省自动探测 PATH 上的 `archify` 与常见技能安装目录, 也可用
`--archify` 显式指定入口.

边界: 只封装 `architecture` 图示类型; 其它类型、`archify pr` 工单包与 explainer
不在此处. 不安装或升级 archify, 产物只有目标 HTML.
"""

from .cli import main
from .locate import ArchifyNotFoundError, find_archify
from .render import (
    DEFAULT_QUALITY,
    QUALITY_PROFILES,
    ArchifyRenderError,
    build_command,
    render_diagram,
)

__all__ = [
    "main",
    "find_archify",
    "build_command",
    "render_diagram",
    "ArchifyNotFoundError",
    "ArchifyRenderError",
    "QUALITY_PROFILES",
    "DEFAULT_QUALITY",
]
