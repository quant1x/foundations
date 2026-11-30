# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.base` 的按需加载表.

本包下的模块会拉进 loguru / numpy 等可选依赖; 导入包本身或某个子模块时不应连带它们,
故取用一律延迟到真正的属性访问 (由 `__init__.py` 的 `__getattr__` 触发)。
"""

from __future__ import annotations

import importlib

# 公开名 -> (子模块, 属性); 本表既是 __all__, 也是取用时的加载路径
EXPORTS: dict[str, tuple[str, str]] = {
    'application': ('app', 'application'),
    'cpu_num': ('device', 'cpu_num'),
    'max_procs': ('device', 'max_procs'),
    'project_path': ('devp', 'project_path'),
    'redirect': ('devp', 'redirect'),
    'mkdirs': ('filesystem', 'mkdirs'),
    'touch': ('filesystem', 'touch'),
    'homedir': ('filesystem', 'homedir'),
    'logger': ('logger', 'logger'),
    'ip_is_private': ('network', 'ip_is_private'),
    'ip_is_secure': ('network', 'ip_is_secure'),
    'lan_address': ('network', 'lan_address'),
    'is_nan': ('numerics', 'is_nan'),
    'float_round': ('numerics', 'float_round'),
    'fix_float': ('numerics', 'fix_float'),
    'Singleton': ('pattern', 'Singleton'),
    'SlabPool': ('slab', 'SlabPool'),
    'SharedSlabPool': ('slab_mt', 'SharedSlabPool'),
    'TimeRange': ('timestamp', 'TimeRange'),
    'FORMAT_DATETIME': ('timestamp', 'FORMAT_DATETIME'),
    'TradingSession': ('timestamp', 'TradingSession'),
    'seconds_to_timestamp': ('timestamp', 'seconds_to_timestamp'),
}

SUBMODULES = frozenset(module for module, _ in EXPORTS.values()) | {"console", "globmatch", "types", "vercmp"}


def load(name: str):
    """按名取用: 先查公开名表, 再落到同目录的子模块(`from mpr.base import filesystem`).

    :param name: 公开名或子模块名
    :return: 对应的对象或模块
    :raises AttributeError: 名字既不在公开名表也不是子模块
    """
    entry = EXPORTS.get(name)
    if entry is not None:
        return getattr(importlib.import_module(f'.{entry[0]}', __package__), entry[1])
    if name in SUBMODULES:
        return importlib.import_module(f'.{name}', __package__)
    raise AttributeError(f"module {__package__!r} has no attribute {name!r}")


def dir_names() -> list[str]:
    """`dir(mpr.base)` 的名单: 公开名 + 子模块名.

    :return: 升序的名字列表
    """
    return sorted({*EXPORTS, *SUBMODULES})
