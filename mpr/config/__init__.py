# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""配置读取 —— 包门脸, 实现与路径口径见 `config.py` / `README.md`。"""

from .config import Quant1XConfig, config, get_quant1x_config_filename, load_config

__all__ = [
    "Quant1XConfig",
    "config",
    "get_quant1x_config_filename",
    "load_config",
]
