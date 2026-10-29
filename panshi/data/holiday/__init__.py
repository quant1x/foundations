# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""节假日模块的门脸: 对外只暴露取数函数与数据类型, 实现在 `_api.py`。"""

from ._api import Holiday, dates_of, get_holidays

__all__ = [
    'Holiday',
    'dates_of',
    'get_holidays',
]
