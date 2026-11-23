# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.handlers — 各语言各自实现.

子模块划分: base.py 为语言写头策略抽象基类 (抽象处理流程), python.py /
cpp.py / rust.py / go.py / zig.py / java.py / javascript.py / typescript.py /
html.py / css.py / vue.py 为各语言单独实现; 本 __init__.py 仅承担注册与统一调度
(扩展名 -> 处理器), 各处理器为无状态单例, 供总入口按文件后缀分派。

cpp / rust / go / zig / java / javascript / typescript 头部结构一致 (仅注释符与
扩展名不同), 语义要点:
- cpp / java / javascript / typescript: 无特殊约束, 头部直接位于文件最前;
- rust:  ``//!`` 模块文档与 ``#![...]`` 内部属性允许被头部行注释前置;
- go:   平台分文件的 ``//go:build`` 构建约束允许被行注释与空行前置 (core 的
        ``strip_old_header`` 以空行分段, 平台符号不会被误删);
- zig:  ``//!`` 容器级文档注释允许被头部行注释前置;
- html: 头部为成对闭合的四行块注释 (``<!--`` / 缩进两行要素 / ``-->``), 块内
        不重复出现注释符; 注释段边界由 ``comment_block_end`` 另作识别 (见 html.py);
- css:  同为成对闭合的四行块注释 (``/*`` / 缩进两行要素 / ``*/``), 直接继承
        ``HtmlHandler`` 复用该流程, 另加 ``@charset`` 前置 (见 css.py);
- vue:  顶层不支持 ``#`` / ``//`` 等行注释符, 头部语法与 html 相同, 直接继承
        ``HtmlHandler`` (见 vue.py)。

后续如需平铺为各语言独立实现 (license_header.go / license_header.rs / ...),
以各处理器类为对照语义, 并保持同参数语义与输出格式一致。
"""

from __future__ import annotations

from typing import Dict, Tuple

from .base import LanguageHandler
from .cpp import CppHandler
from .css import CssHandler
from .go import GoHandler
from .html import HtmlHandler
from .java import JavaHandler
from .javascript import JavaScriptHandler
from .python import PythonHandler
from .rust import RustHandler
from .typescript import TypeScriptHandler
from .vue import VueHandler
from .zig import ZigHandler

_EXT_HANDLERS: Dict[str, LanguageHandler] = {}
for _handler in (
    PythonHandler(),
    CppHandler(),
    RustHandler(),
    GoHandler(),
    ZigHandler(),
    JavaHandler(),
    JavaScriptHandler(),
    TypeScriptHandler(),
    HtmlHandler(),
    CssHandler(),
    VueHandler(),
):
    for _ext in _handler.extensions:
        _EXT_HANDLERS[_ext] = _handler

SUPPORTED_EXTENSIONS: Tuple[str, ...] = tuple(sorted(_EXT_HANDLERS))


def handler_for(suffix: str) -> LanguageHandler:
    """按小写扩展名 (含点) 返回对应语言处理器.

    :param suffix: 文件后缀, 含前导点(如 `.py`)
    :return: 该后缀对应的处理器单例
    :raises KeyError: 后缀不受支持
    """
    return _EXT_HANDLERS[suffix]


__all__ = [
    "LanguageHandler",
    "PythonHandler",
    "CppHandler",
    "RustHandler",
    "GoHandler",
    "ZigHandler",
    "JavaHandler",
    "JavaScriptHandler",
    "TypeScriptHandler",
    "HtmlHandler",
    "CssHandler",
    "VueHandler",
    "SUPPORTED_EXTENSIONS",
    "handler_for",
]
