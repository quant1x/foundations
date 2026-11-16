# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""按 cron 表达式过期的缓存, 装饰器形态与 `functools.lru_cache` 对齐。

`lru_cache` 只认"容量": 满了淘汰, 平时不过期, 要换一批数据只能手工 `cache_clear()`。
金融数据换批的节奏是**自然时间** —— 整点、每日开盘前、每周一 —— 用 TTL 秒数表达既别扭又
不准(跨天、跨周、跨月各算各的)。本模块把"什么时候该重算"交给 cron 表达式:

    缓存在"写入时刻之后的下一个触发点"失效, 之后第一次读取即重新调用被装饰函数。

```python
@cron_cache("0 9 * * 1-5", tz="Asia/Shanghai")
def open_quotes() -> Dict[str, float]:
    ...
```

与 `functools.lru_cache` 的差异只有两条:

1. 失效条件是 cron 触发点, 不是容量; 2. 键不区分 `typed`(参数值相同即同一条目)。
其余 API 保持一致: `cache_clear()` / `cache_info()` / `cache_parameters()` 与 `__wrapped__`。

边界:

- **并发**: 命中判断与写入在同一把锁内; 同一键的并发首算可能各算一次, 后写者覆盖。
- **异常**: 被装饰函数抛异常时不写入缓存, 异常原样向上抛。
- **时钟**: 以**调用开始时刻**为基准计算下一次触发点; `debug_clock` 仅供调试与用例注入。
"""

from collections import OrderedDict, namedtuple
from datetime import datetime, tzinfo
from functools import update_wrapper
from threading import RLock
from typing import Callable, Dict, NamedTuple, Tuple

from .cron import CronSchedule

__all__ = ["CacheInfo", "cron_cache"]

CacheInfo = namedtuple("CacheInfo", ["hits", "misses", "maxsize", "currsize"])


class _Entry(NamedTuple):
    """一条缓存记录: 取值与它失效的触发时刻

    :param value: 被装饰函数的返回值
    :param expires_at: 失效时刻(写入之后的下一个 cron 触发点)
    """
    value: object
    expires_at: datetime


def _make_key(args: Tuple[object, ...], kwargs: Dict[str, object]) -> object:
    """参数键, 与 `lru_cache` 同口径: 位置参数原样, 关键字参数按名排序后整体成键。

    :param args: 位置参数
    :param kwargs: 关键字参数
    :return: 可直接做字典键的元组
    """
    if kwargs:
        return (args, tuple(sorted(kwargs.items())))
    return args


class _CronCache:
    """`cron_cache` 返回的可调用对象, 持有缓存、计数与时钟。
    """

    def __init__(
        self,
        func: Callable,
        schedule: CronSchedule,
        expr: str,
        maxsize: int | None,
        clock: Callable[[], datetime],
    ):
        """**建缓存对象**: 绑定被装饰函数、过期计划与时钟

        :param func: 被装饰的函数
        :param schedule: 已解析的 cron 计划, 用于算失效时刻
        :param expr: 原始表达式, 供 `cache_parameters()` 回报
        :param maxsize: 条目上限; `None` 不限, `0` 表示只透传不缓存
        :param clock: 取当前时刻的函数, 返回带时区的时刻
        """
        update_wrapper(self, func)
        self._func = func
        self._schedule = schedule
        self._expr = expr
        self._maxsize = maxsize
        self._clock = clock
        self._lock = RLock()
        self._data: OrderedDict[object, _Entry] = OrderedDict()
        self._hits = 0
        self._misses = 0

    def __call__(self, *args, **kwargs):
        """取缓存或调用被装饰函数

        命中且未到失效时刻直接返回; 否则调用一次并按业务主键覆盖写入。

        :param args: 位置参数, 参与组键
        :param kwargs: 关键字参数, 参与组键
        :return: 缓存值或本次调用结果
        """
        key = _make_key(args, kwargs)
        now = self._clock()
        with self._lock:
            entry = self._data.get(key)
            if entry is not None and now < entry.expires_at:
                self._hits += 1
                self._data.move_to_end(key)
                return entry.value
            self._misses += 1

        value = self._func(*args, **kwargs)

        if self._maxsize == 0:
            return value
        expires_at = self._schedule.next_after(now)
        with self._lock:
            self._data[key] = _Entry(value, expires_at)
            self._data.move_to_end(key)
            if self._maxsize is not None:
                while len(self._data) > self._maxsize:
                    self._data.popitem(last=False)
        return value

    def cache_clear(self) -> None:
        """清空所有条目与计数。
        """
        with self._lock:
            self._data.clear()
            self._hits = 0
            self._misses = 0

    def purge_expired(self) -> int:
        """清掉所有已过触发点的条目, 返回删除条数。

        语义上不必调 —— 过期条目在下一次读取时必然重算; 这个方法只为"返回值大、键会
        膨胀"的调用方退还内存, 不在读写路径上自动执行(避免每次写都扫一遍)。

        :return: 删除的条目数
        """
        now = self._clock()
        with self._lock:
            expired = [key for key, entry in self._data.items() if entry.expires_at <= now]
            for key in expired:
                del self._data[key]
            return len(expired)

    def cache_info(self) -> CacheInfo:
        """命中 / 未命中 / 容量 / 当前条目数, 字段与 `lru_cache.cache_info()` 一致。

        :return: 计数快照
        """
        with self._lock:
            return CacheInfo(self._hits, self._misses, self._maxsize, len(self._data))

    def cache_parameters(self) -> Dict[str, object]:
        """构造该装饰器时使用的参数快照。

        :return: `expr` / `maxsize` / `tz` 三项
        """
        return {
            "expr": self._expr,
            "maxsize": self._maxsize,
            "tz": str(self._schedule.timezone),
        }


def cron_cache(
    expr: str,
    *,
    maxsize: int | None = 128,
    tz: str | tzinfo | None = None,
    debug_clock: Callable[[], datetime] | None = None,
) -> Callable:
    """按 cron 触发点过期的缓存装饰器。

    :param expr: 5 段 cron 表达式(分 时 日 月 周), 构造时即校验。
    :param maxsize: 条目上限, `None` 不限制, `0` 表示只透传不缓存; 超出按 LRU 淘汰。
    :param tz: 表达式解释所用时区, 缺省 UTC。
    :param debug_clock: 调试 / 自检用的时钟, 返回带时区的当前时刻; 生产路径不传、不设。
    :return: 装饰器
    :raises ValueError: `maxsize` 不是 `None` 或非负整数, 或表达式非法
    """
    if maxsize is not None and (not isinstance(maxsize, int) or maxsize < 0):
        raise ValueError(f"maxsize 需要 None 或非负整数, 收到 {maxsize!r}")

    schedule = CronSchedule(expr, tz=tz)
    clock = debug_clock or (lambda: datetime.now(schedule.timezone))

    def decorator(func: Callable) -> Callable:
        """把被装饰函数包成带缓存的调用对象

        :param func: 被装饰的函数
        :return: `_CronCache` 实例
        """
        return _CronCache(func, schedule, expr, maxsize, clock)

    return decorator
