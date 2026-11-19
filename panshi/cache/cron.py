# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""cron 表达式: 解析 5 段语法, 只回答"下一次触发在什么时候"。

口径与边界:

- **5 段语法**: 分 时 日 月 周。支持 `*`、`a`、`a-b`、`*/n`、`a-b/n`、`a/n` 与逗号列表;
  不提供秒级字段, 也不认 `@daily` 这类别名。
- **周字段**: `0` 与 `7` 都是周日; 日与周**同时**受限时按 Vixie cron 的 OR 语义。
- **时区**: `tz` 接受 IANA 时区名或 `tzinfo`, 缺省 UTC; 表达式按该时区的墙钟解释。
  跨 DST 缺口不做特殊处理 —— 不存在的墙钟时刻照常构造, 由调用方按业务口径取舍。
- **可触发性**: 段数、越界、区间反向、步长非法、永不成立(如 `0 0 30 2 *`)都在构造时抛
  `ValueError`, 消息指出是哪一段、为什么。
"""

from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import FrozenSet

from ..data.zone import load

__all__ = ["CronSchedule"]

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
    """把字符串或 tzinfo 统一成 tzinfo; 缺省 UTC。

    字符串走 `panshi.data.zone.load`, 与其余模块共用同一份 tzdb; `None` 直接给
    `datetime.timezone.utc`, 连固定偏移的查表都省掉。

    :param tz: IANA 时区名、`tzinfo` 实例, 或 `None`
    :return: 解析出的时区
    :raises TypeError: 传入既不是字符串也不是 `tzinfo`
    """
    if tz is None:
        return timezone.utc
    if isinstance(tz, str):
        return load(tz)
    if isinstance(tz, tzinfo):
        return tz
    raise TypeError(f"tz 需要 IANA 时区名或 tzinfo, 收到 {type(tz).__name__}")


def _to_int(text: str, low: int, high: int, label: str) -> int:
    """把单段取值文本转成整数并做范围校验

    :param text: 数字文本
    :param low: 该段允许的下界(含)
    :param high: 该段允许的上界(含)
    :param label: 段名, 用于报错
    :return: 解析出的整数
    :raises ValueError: 非数字或越界
    """
    if not text.isdigit():
        raise ValueError(f"cron 表达式{label}段出现非数字: {text!r}")
    value = int(text)
    if not low <= value <= high:
        raise ValueError(f"cron 表达式{label}段越界: {value} 不在 {low}..{high}")
    return value


def _parse_field(text: str, low: int, high: int, label: str) -> FrozenSet[int]:
    """解析单段: `*` / `a` / `a-b` / `*/n` / `a-b/n` / `a/n` / 逗号列表。

    :param text: 该段的原文
    :param low: 该段允许的下界(含)
    :param high: 该段允许的上界(含)
    :param label: 段名, 用于报错
    :return: 该段命中的全部取值
    :raises ValueError: 空项、步长非法、区间反向或越界
    """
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
        """**解析并校验**: 拆段、折算取值、确认表达式确实存在触发点

        :param expr: 5 段表达式(分 时 日 月 周)
        :param tz: 表达式解释所用时区, 缺省 UTC
        :raises ValueError: 段数不是 5、取值越界、步长非法、区间反向或永不触发
        :raises TypeError: `tz` 类型不支持
        """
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
        """原始表达式。

        :return: 构造时传入的表达式文本
        """
        return self._expr

    @property
    def timezone(self) -> tzinfo:
        """表达式解释所用的时区。

        :return: 解析后的时区对象
        """
        return self._tz

    def _as_local(self, moment: datetime) -> datetime:
        """把入参时刻折算到本表达式的时区

        :param moment: 待折算的时刻; 裸时刻按本时区解释
        :return: 本时区下的同一时刻
        """
        if moment.tzinfo is None:
            return moment.replace(tzinfo=self._tz)
        return moment.astimezone(self._tz)

    def _day_matches(self, day) -> bool:
        """某一天是否命中月 / 日 / 周三个字段

        日与周同时受限时按 Vixie cron 的"或"语义。

        :param day: 待判定的日期
        :return: 命中为真
        """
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
        """`moment` 所在的那一分钟是否命中本条表达式。

        :param moment: 待判定的时刻; 裸时刻按本时区解释, 带秒或微秒一律不命中
        :return: 命中为真
        """
        local = self._as_local(moment)
        if local.second or local.microsecond:
            return False
        if local.minute not in self._minutes or local.hour not in self._hours:
            return False
        return self._day_matches(local.date())

    def next_after(self, moment: datetime) -> datetime:
        """严格晚于 `moment` 的下一个触发时刻(按表达式所在时区, 秒与微秒为 0)。

        :param moment: 基准时刻; 裸时刻按本时区解释
        :return: 下一个触发时刻
        :raises ValueError: 搜索窗口内没有任何触发点
        """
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
        """可读形式: 表达式与时区

        :return: `CronSchedule('<expr>', tz='<tz>')`
        """
        return f"CronSchedule({self._expr!r}, tz={str(self._tz)!r})"
