# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工程工具: 与仓库基础设施打交道的一次性/半自动任务。

放在 `panshi` 包内而非顶层 `tools`: 顶层包名过于通用, 随 wheel 装到 site-packages 会与其它
发行版撞名; 挂在 `panshi` 下既有归属, 又不必为工具单独占一个顶层包。
"""
