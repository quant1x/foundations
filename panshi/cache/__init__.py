# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""cache 的门脸: 只曝光按 cron 触发点过期的缓存装饰器。

- `panshi.cache.cron_cache` —— 缓存装饰器, 调用方只需要它;
- `panshi.cache.cron.CronSchedule` —— 表达式对象, 需要单独算触发点时直接从这个模块取;
- `CacheInfo` 是 `cache_info()` 的返回类型, 字段直接可用, 不必经门脸导出。
"""

from .store import cron_cache

__all__ = [
    "cron_cache",
]
