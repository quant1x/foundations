# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT
#
# 导出名由 _api.EXPORTS 动态生成, 无法静态展开
# pyright: reportUnsupportedDunderAll=false

"""mpr.base 的再导出面.

按需加载: 本包下的既有模块会拉进 loguru / numpy 等可选依赖, 因此这里不做顶层 import,
只在取用时加载。这样 ``from panshi.mpr.base import environment`` 这类子模块导入保持轻量,
装发布版、只带主依赖时也能用。加载表与取用逻辑在 `_api.py`。
"""

from __future__ import annotations

from ._api import EXPORTS as _EXPORTS
from ._api import dir_names as _dir_names
from ._api import load as _load

__author__ = 'WangFeng'

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    value = _load(name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return _dir_names()
