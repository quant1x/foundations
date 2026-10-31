# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""按 cron 表达式过期的缓存, 装饰器形态与 `functools.lru_cache` 对齐.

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

口径与边界:

- **5 段语法**: 分 时 日 月 周。支持 `*`、`a`、`a-b`、`*/n`、`a-b/n`、`a/n` 与逗号列表;
  不提供秒级字段, 也不认 `@daily` 这类别名。
- **周字段**: `0` 与 `7` 都是周日; 日与周**同时**受限时按 Vixie cron 的 OR 语义。
- **时区**: `tz` 接受 `ZoneInfo` 名或 `tzinfo`, 缺省 UTC; 表达式按该时区的墙钟解释。
  跨 DST 缺口不做特殊处理 —— 不存在的墙钟时刻照常构造, 由调用方按业务口径取舍。
- **并发**: 命中判断与写入在同一把锁内; 同一键的并发首算可能各算一次, 后写者覆盖。
- **异常**: 被装饰函数抛异常时不写入缓存, 异常原样向上抛。
- **时钟**: 以**调用开始时刻**为基准计算下一次触发点; `debug_clock` 仅供调试与用例注入。
"""

from collections import OrderedDict, namedtuple
from datetime import datetime, time, timedelta, tzinfo
from functools import update_wrapper
from threading import RLock
from typing import Callable, Dict, FrozenSet, NamedTuple, Tuple
from zoneinfo import ZoneInfo

__all__ = ["CacheInfo", "CronSchedule", "cron_cache"]

CacheInfo = namedtuple("CacheInfo", ["hits", "misses", "maxsize", "currsize"])

# 可触发性校验与 next_after 的搜索窗口: 10 年足够覆盖任何一个 5 段表达式的最小间隔
_SEARCH_DAYS = 3660

_FIELD_SPECS = (
    ("分钟", 0, 59),
    ("小时", 0, 23),
    ("日", 1, 31),
    ("月", 1, 12),
    ("周", 0, 7),
)


def _resolve_tz(tz: str | tzinfo | None) -> tzinfo:
    """把字符串或 tzinfo 统一成 tzinfo; 缺省 UTC。"""
    if tz is None:
        return ZoneInfo("UTC")
    if isinstance(tz, str):
        return ZoneInfo(tz)
    if isinstance(tz, tzinfo):
        return tz
    raise TypeError(f"tz 需要 ZoneInfo 名或 tzinfo, 收到 {type(tz).__name__}")


def _to_int(text: str, low: int, high: int, label: str) -> int:
    if not text.isdigit():
        raise ValueError(f"cron 表达式{label}段出现非数字: {text!r}")
    value = int(text)
    if not low <= value <= high:
        raise ValueError(f"cron 表达式{label}段越界: {value} 不在 {low}..{high}")
    return value


def _parse_field(text: str, low: int, high: int, label: str) -> FrozenSet[int]:
    """解析单段: `*` / `a` / `a-b` / `*/n` / `a-b/n` / `a/n` / 逗号列表。"""
    values = set()
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            raise ValueError(f"cron 表达式{label}段含空项: {text!r}")
        body, _, step_text = chunk.partition("/")
        step = 1
        if step_text:
            if not step_text.isdigit() or int(step_text) <= 0:
                raise ValueError(f"cron 表达式{label}段步长非法: {chunk!r}")
            step = int(step_text)
        if body == "*":
            start, end = low, high
        elif "-" in body:
            left, _, right = body.partition("-")
            start = _to_int(left, low, high, label)
            end = _to_int(right, low, high, label)
            if start > end:
                raise ValueError(f"cron 表达式{label}段区间反了: {chunk!r}")
        else:
            start = _to_int(body, low, high, label)
            end = high if step_text else start
        values.update(range(start, end + 1, step))
    return frozenset(values)


class CronSchedule:
    """一条 5 段 cron 表达式, 只回答"下一次触发在什么时候"。

    构造时即完成校验: 段数、取值、步长、区间, 以及"是否永远不会触发"(如 `0 0 30 2 *`)。
    非法表达式一律抛 `ValueError`, 消息指出是哪一段、为什么。
    """

    __slots__ = (
        "_expr",
        "_tz",
        "_minutes",
        "_hours",
        "_days",
        "_months",
        "_weekdays",
        "_dom_restricted",
        "_dow_restricted",
        "_times",
    )

    def __init__(self, expr: str, *, tz: str | tzinfo | None = None):
        parts = expr.split()
        if len(parts) != 5:
            raise ValueError(
                f"cron 表达式需要 5 段(分 时 日 月 周), 实际 {len(parts)} 段: {expr!r}"
            )
        self._expr = expr
        self._tz = _resolve_tz(tz)

        parsed = [
            _parse_field(part, low, high, label)
            for part, (label, low, high) in zip(parts, _FIELD_SPECS)
        ]
        self._minutes, self._hours, self._days, self._months = parsed[:4]
        # 周字段 0 与 7 都是周日, 统一折到 0(周日在 cron 里是 0, 而 datetime 的 weekday() 周一为 0)
        self._weekdays = frozenset(0 if value == 7 else value for value in parsed[4])

        self._dom_restricted = len(self._days) != 31
        self._dow_restricted = len(self._weekdays) != 7
        self._times = tuple(
            sorted((hour, minute) for hour in self._hours for minute in self._minutes)
        )
        if not self._times:
            raise ValueError(f"cron 表达式没有可用的时分组合: {expr!r}")

        # 可触发性校验: 找不到下一次触发就说明这条表达式永远不成立
        self.next_after(datetime(2000, 1, 1, tzinfo=self._tz))

    @property
    def expression(self) -> str:
        """原始表达式。"""
        return self._expr

    @property
    def timezone(self) -> tzinfo:
        """表达式解释所用的时区。"""
        return self._tz

    def _as_local(self, moment: datetime) -> datetime:
        if moment.tzinfo is None:
            return moment.replace(tzinfo=self._tz)
        return moment.astimezone(self._tz)

    def _day_matches(self, day) -> bool:
        if day.month not in self._months:
            return False
        day_ok = day.day in self._days
        # cron 的周: 周日 0 ... 周六 6; datetime.weekday(): 周一 0 ... 周日 6
        weekday_ok = ((day.weekday() + 1) % 7) in self._weekdays
        if self._dom_restricted and self._dow_restricted:
            # Vixie cron: 日与周同时受限时取"或", 任一成立即可
            return day_ok or weekday_ok
        if self._dom_restricted:
            return day_ok
        if self._dow_restricted:
            return weekday_ok
        return True

    def matches(self, moment: datetime) -> bool:
        """`moment` 所在的那一分钟是否命中本条表达式。"""
        local = self._as_local(moment)
        if local.second or local.microsecond:
            return False
        if local.minute not in self._minutes or local.hour not in self._hours:
            return False
        return self._day_matches(local.date())

    def next_after(self, moment: datetime) -> datetime:
        """严格晚于 `moment` 的下一个触发时刻(按表达式所在时区, 秒与微秒为 0)。"""
        start = self._as_local(moment).replace(second=0, microsecond=0) + timedelta(minutes=1)
        day = start.date()
        limit = day + timedelta(days=_SEARCH_DAYS)
        while day <= limit:
            if self._day_matches(day):
                for hour, minute in self._times:
                    candidate = datetime.combine(day, time(hour, minute), tzinfo=self._tz)
                    if candidate >= start:
                        return candidate
            day += timedelta(days=1)
        raise ValueError(
            f"cron 表达式在 {_SEARCH_DAYS} 天内没有触发点, 检查取值是否成立: {self._expr!r}"
        )

    def __repr__(self) -> str:
        return f"CronSchedule({self._expr!r}, tz={str(self._tz)!r})"


class _Entry(NamedTuple):
    value: object
    expires_at: datetime


def _make_key(args: Tuple[object, ...], kwargs: Dict[str, object]) -> object:
    """参数键, 与 `lru_cache` 同口径: 位置参数原样, 关键字参数按名排序后整体成键。"""
    if kwargs:
        return (args, tuple(sorted(kwargs.items())))
    return args


class _CronCache:
    """`cron_cache` 返回的可调用对象, 持有缓存、计数与时钟。"""

    def __init__(
        self,
        func: Callable,
        schedule: CronSchedule,
        expr: str,
        maxsize: int | None,
        clock: Callable[[], datetime],
    ):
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
        """清空所有条目与计数。"""
        with self._lock:
            self._data.clear()
            self._hits = 0
            self._misses = 0

    def cache_info(self) -> CacheInfo:
        """命中 / 未命中 / 容量 / 当前条目数, 字段与 `lru_cache.cache_info()` 一致。"""
        with self._lock:
            return CacheInfo(self._hits, self._misses, self._maxsize, len(self._data))

    def cache_parameters(self) -> Dict[str, object]:
        """构造该装饰器时使用的参数快照。"""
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
    """
    if maxsize is not None and (not isinstance(maxsize, int) or maxsize < 0):
        raise ValueError(f"maxsize 需要 None 或非负整数, 收到 {maxsize!r}")

    schedule = CronSchedule(expr, tz=tz)
    clock = debug_clock or (lambda: datetime.now(schedule.timezone))

    def decorator(func: Callable) -> Callable:
        return _CronCache(func, schedule, expr, maxsize, clock)

    return decorator
