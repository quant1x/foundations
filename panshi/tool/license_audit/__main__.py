# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""python -m panshi.tool.license_audit 入口 (源码树: python -m tools.license_audit)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
