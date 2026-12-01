# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""扩展模块的构建脚本.

包元数据仍在 `pyproject.toml`; 这里只声明 C 扩展, 因为编译选项随平台不同——MSVC 需要
`/experimental:c11atomics` 才能用 `stdatomic.h`, 而 gcc / clang 不认这个开关。
"""

from __future__ import annotations

import sys

from setuptools import Extension, setup

_WINDOWS_ARGS = ["/std:c11", "/experimental:c11atomics", "/utf-8"]
_POSIX_ARGS = ["-std=c11"]

setup(
    ext_modules=[
        Extension(
            "mpr.base.slab_python",
            sources=["mpr/base/slab_python.c", "mpr/base/slab.c"],
            depends=["mpr/base/slab.h"],
            include_dirs=["mpr/base"],
            extra_compile_args=_WINDOWS_ARGS if sys.platform == "win32" else _POSIX_ARGS,
        )
    ]
)
