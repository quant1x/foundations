# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi:跨语言契约层与工程工具.

`__version__` 取自 setuptools_scm 生成到包内的 `_version.py` —— 构建与安装时写入,
不随版本控制; 还没构建过的源码树里该文件不存在, 此时按 `unknown` 处理, 不影响导入.
"""

from __future__ import annotations

try:
    from ._version import __version__
except ImportError:  # 未构建过的源码树: setuptools_scm 在安装/打包时生成
    __version__ = "unknown"

__all__ = ["__version__"]
