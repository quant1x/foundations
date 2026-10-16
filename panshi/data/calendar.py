# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

from abc import ABC, abstractmethod
from bisect import bisect_right
from enum import IntFlag
from typing import Dict, Sequence, Tuple

UtcTimestamp = float  # UTC 时间戳(秒)


class CalendarProperty(IntFlag):
    """
    日历的属性(位掩码): 一个日期承担哪些角色, 用一组 bit 一起表达

    前三位逐级收窄: CALENDAR 包含 BUSINESS 包含 TRADING, 位序越高收得越紧;
    结算日、报告日、财务日不决定这一天在不在册, 只是叠加在其上的业务角色。
    例: CalendarProperty.TRADING | CalendarProperty.FINANCIAL 表示交易日且为财务日。
    """
    NONE = 0             # 无角色
    CALENDAR = 1 << 0    # 自然日: 每一天都在册(含周末、节假日)
    BUSINESS = 1 << 1    # 工作日: 机构营业日(自然日剔除周末与法定节假日)
    TRADING = 1 << 2     # 交易日: 有行情、可成单的开市日(工作日再剔除临时休市)
    SETTLEMENT = 1 << 3  # 结算日: 交收基准(T+0/T+1/T+2)
    REPORTING = 1 << 4   # 报告日: 定期报告、披露截止日
    FINANCIAL = 1 << 5   # 财务日: 计息、估值、月结/季结


class Calendar(ABC):
    """
    日历本体(抽象基类): 约定一份日历必须回答什么, 不关心日期从哪来

    数据源可以是预计算的静态表, 可以按规则现场推导, 也可以走远端接口 ——
    只要能说出某天承担什么角色、哪些日子承担这些角色即可。
    """

    @abstractmethod
    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarProperty:
        """某一天承担的角色, 不在册时返回 CalendarProperty.NONE"""

    @abstractmethod
    def select(self, roles: CalendarProperty = CalendarProperty.NONE) -> Tuple[UtcTimestamp, ...]:
        """承担指定全部角色的日期(升序); 不传即全部在册日期"""

    def test(self, utc_ts: UtcTimestamp, roles: CalendarProperty) -> bool:
        """某一天是否承担指定的全部角色"""
        bits = int(roles)
        return (int(self.mask_of(utc_ts)) & bits) == bits

    def latest(self, utc_ts: UtcTimestamp,
               roles: CalendarProperty = CalendarProperty.NONE) -> UtcTimestamp | None:
        """不晚于基准时刻、且承担指定全部角色的最近日期"""
        days = self.select(roles)
        idx = bisect_right(days, utc_ts)
        return days[idx - 1] if idx > 0 else None


class MarketCalendar(Calendar):
    """
    预计算好的日历: 升序的 UTC 日期序列, 每一天携带一组 CalendarProperty 掩码
    """
    __slots__ = ("_days", "_masks")

    def __init__(self, days: Sequence[UtcTimestamp], masks: Sequence[CalendarProperty] = None):
        order = sorted(range(len(days)), key=days.__getitem__)
        self._days: list = [days[i] for i in order]
        if masks is None:
            self._masks: list = [int(CalendarProperty.NONE)] * len(order)
        else:
            self._masks: list = [int(masks[i]) for i in order]

    def __len__(self) -> int:
        return len(self._days)

    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarProperty:
        idx = bisect_right(self._days, utc_ts) - 1
        if idx < 0 or self._days[idx] != utc_ts:
            return CalendarProperty.NONE
        return CalendarProperty(self._masks[idx])

    def select(self, roles: CalendarProperty = CalendarProperty.NONE) -> Tuple[UtcTimestamp, ...]:
        bits = int(roles)
        return tuple(d for d, m in zip(self._days, self._masks) if (m & bits) == bits)


# 日历注册表 (Registry)
# Key: ExchangeCode -> Value: 一份 Calendar
class MarketCalendarRegistry:
    def __init__(self):
        self._calendars: Dict[str, Calendar] = {}

    def register(self, exchange_code: str, calendar: Calendar):
        """注册一份日历"""
        self._calendars[exchange_code] = calendar

    def get_calendar(self, exchange_code: str) -> Calendar:
        """获取特定交易所的日历"""
        if exchange_code not in self._calendars:
            raise ValueError(f"Calendar not found for {exchange_code}")
        return self._calendars[exchange_code]


# 全局日历注册表
registry = MarketCalendarRegistry()
