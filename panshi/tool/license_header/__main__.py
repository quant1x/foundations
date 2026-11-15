# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""python -m panshi.tool.license_header 入口, 委托 cli.main."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
