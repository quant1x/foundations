# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.tool` 的子包索引, 供 `python -m panshi.tool` 列出本层子包."""

from __future__ import annotations

import pkgutil


def iter_tool_names() -> list[str]:
    """本层已注册的子包名(`panshi/tool/<name>/`, 按名排序).

    :return: 升序的子包名列表; 没有子包时为空列表
    """
    from panshi.tool import __path__ as tool_path

    return sorted(m.name for m in pkgutil.iter_modules(tool_path) if m.ispkg)
