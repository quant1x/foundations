# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

from bisect import bisect_right
from enum import IntEnum, IntFlag
from typing import Dict, Sequence, Tuple

UtcTimestamp = float  # UTC 时间戳(秒)


class CalendarKind(IntEnum):
    """
    日历的基准类型(互斥): 回答"这一天在不在册"

    三级逐级收窄 —— CALENDAR ⊇ BUSINESS ⊇ TRADING, 取值有序, 可直接比较收窄程度。
    """
    CALENDAR = 0  # 自然日历: 每一天都在册(含周末、节假日)
    BUSINESS = 1  # 工作日历: 机构营业日(自然日历剔除周末与法定节假日)
    TRADING = 2   # 交易日历: 有行情、可成单的开市日(工作日历再剔除临时休市)


class CalendarProperty(IntFlag):
    """
    日历的叠加属性(可按位组合): 回答"这一天还承担什么业务角色"

    与 CalendarKind 正交 —— 属性只标记用途, 不改变这一天是否在册,
    因此结算日、报告日、财务日是叠加在基准日之上的概念, 而不是独立的日历。
    """
    NONE = 0             # 无附加属性
    SETTLEMENT = 1 << 0  # 结算日: 交收基准(T+0/T+1/T+2)
    REPORTING = 1 << 1   # 报告日: 定期报告、披露截止日
    FINANCIAL = 1 << 2   # 财务日: 计息、估值、月结/季结


class MarketCalendar:
    """
    单份日历: 升序的 UTC 日期序列, 每一天携带一组叠加属性位掩码
    """
    __slots__ = ("_days", "_masks")

    def __init__(self, days: Sequence[UtcTimestamp], masks: Sequence[int] = None):
        order = sorted(range(len(days)), key=days.__getitem__)
        self._days: list = [days[i] for i in order]
        if masks is None:
            self._masks: list = [int(CalendarProperty.NONE)] * len(order)
        else:
            self._masks: list = [int(masks[i]) for i in order]

    def __len__(self) -> int:
        return len(self._days)

    @property
    def days(self) -> Tuple[UtcTimestamp, ...]:
        """全部在册日期(升序快照)"""
        return tuple(self._days)

    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarProperty:
        """取某一天的叠加属性, 不在册时返回 CalendarProperty.NONE"""
        idx = bisect_right(self._days, utc_ts) - 1
        if idx < 0 or self._days[idx] != utc_ts:
            return CalendarProperty.NONE
        return CalendarProperty(self._masks[idx])

    def test(self, utc_ts: UtcTimestamp, properties: CalendarProperty) -> bool:
        """某一天是否具备指定的全部叠加属性"""
        return (int(self.mask_of(utc_ts)) & int(properties)) == int(properties)

    def select(self, properties: CalendarProperty = CalendarProperty.NONE) -> Tuple[UtcTimestamp, ...]:
        """筛选出同时具备指定属性的日期; 不传属性即返回全部在册日期"""
        return tuple(d for d, m in zip(self._days, self._masks) if (m & int(properties)) == int(properties))


# 日历注册表 (Registry)
# Key: (ExchangeCode, CalendarKind) -> Value: 预计算好的日历
class MarketCalendarRegistry:
    def __init__(self):
        self._calendars: Dict[Tuple[str, CalendarKind], MarketCalendar] = {}

    def register(self, exchange_code: str, kind: CalendarKind, days: Sequence[UtcTimestamp],
                 masks: Sequence[int] = None):
        """注册预计算好的日历, masks 与 days 逐项对应"""
        self._calendars[(exchange_code, kind)] = MarketCalendar(days, masks)

    def get_calendar(self, exchange_code: str, kind: CalendarKind) -> MarketCalendar:
        """获取特定交易所、特定基准类型的日历"""
        key = (exchange_code, kind)
        if key not in self._calendars:
            raise ValueError(f"Calendar not found for {key}")
        return self._calendars[key]


# 全局日历注册表
registry = MarketCalendarRegistry()


def get_latest_date(exchange: str, kind: CalendarKind, utc_ts: UtcTimestamp,
                    properties: CalendarProperty = CalendarProperty.NONE) -> UtcTimestamp | None:
    """
    统一的运行时查询入口: 取不晚于 utc_ts 的最近一个具备指定属性的在册日期

    参数:
        exchange: 交易所代码
        kind: 日历基准类型
        utc_ts: 基准时刻(UTC 时间戳)
        properties: 叠加属性过滤条件, 默认不加过滤
    """
    days = registry.get_calendar(exchange, kind).select(properties)
    idx = bisect_right(days, utc_ts)
    return days[idx - 1] if idx > 0 else None
