# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""python -m panshi.tool.vscode_sync 入口 (源码树: python -m tools.vscode_sync)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
