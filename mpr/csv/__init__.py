# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""CSV 行级读写 —— 包门脸, 实现与规则见 `csv.py` / `csv.md`。"""

from .csv import CsvError, dump, dumps, load, load_into, loads, loads_into

__all__ = ["CsvError", "dump", "dumps", "load", "load_into", "loads", "loads_into"]
