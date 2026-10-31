# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""cache 的门脸: 曝光 cron 表达式对象、缓存装饰器与统计类型。

实现按职责分文件, 门脸只做曝光, 调用方只认包名:

- `panshi.cache.CronSchedule` —— 5 段 cron 的解析与下一次触发点;
- `panshi.cache.cron_cache` —— 按触发点过期的缓存装饰器;
- `panshi.cache.CacheInfo` —— `cache_info()` 的返回类型。
"""

from .cron import CronSchedule
from .store import CacheInfo, cron_cache

__all__ = [
    "CacheInfo",
    "CronSchedule",
    "cron_cache",
]
