# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""mpr.base 的再导出面.

按需加载: 本包下的既有模块会拉进 loguru / numpy 等可选依赖, 因此这里不做顶层 import,
只在取用时加载。这样 ``from panshi.mpr.base import environment`` 这类子模块导入保持轻量,
装发布版、只带主依赖时也能用。
"""

from __future__ import annotations

import importlib

__author__ = 'WangFeng'

# 公开名 -> (子模块, 属性); 本表既是 __all__, 也是取用时的加载路径
_EXPORTS: dict[str, tuple[str, str]] = {
    'application': ('app', 'application'),
    'cpu_num': ('device', 'cpu_num'),
    'max_procs': ('device', 'max_procs'),
    'project_path': ('devp', 'project_path'),
    'redirect': ('devp', 'redirect'),
    'mkdirs': ('file', 'mkdirs'),
    'touch': ('file', 'touch'),
    'homedir': ('file', 'homedir'),
    'logger': ('logger', 'logger'),
    'ip_is_private': ('network', 'ip_is_private'),
    'ip_is_secure': ('network', 'ip_is_secure'),
    'lan_address': ('network', 'lan_address'),
    'is_nan': ('numerics', 'is_nan'),
    'float_round': ('numerics', 'float_round'),
    'fix_float': ('numerics', 'fix_float'),
    'Singleton': ('pattern', 'Singleton'),
    'TimeRange': ('timestamp', 'TimeRange'),
    'FORMAT_DATETIME': ('timestamp', 'FORMAT_DATETIME'),
    'TradingSession': ('timestamp', 'TradingSession'),
    'seconds_to_timestamp': ('timestamp', 'seconds_to_timestamp'),
}

_SUBMODULES = frozenset(module for module, _ in _EXPORTS.values())

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    """按名取用: 先查公开名表, 再落到同目录的子模块(``from panshi.mpr.base import file``)."""
    entry = _EXPORTS.get(name)
    if entry is not None:
        value = getattr(importlib.import_module(f'.{entry[0]}', __name__), entry[1])
        globals()[name] = value
        return value
    if name in _SUBMODULES:
        return importlib.import_module(f'.{name}', __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), *_EXPORTS, *_SUBMODULES})
