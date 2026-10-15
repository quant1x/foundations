# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

from bisect import bisect_right
from enum import IntFlag
from typing import Dict, Sequence, Tuple

UtcTimestamp = float  # UTC 时间戳(秒)


class Calendar(IntFlag):
    """
    日历的类型与属性(位掩码): 一个日期承担哪些角色, 用一组 bit 一起表达

    前三位逐级收窄 —— CALENDAR ⊇ BUSINESS ⊇ TRADING, 位序越高收得越紧;
    结算日、报告日、财务日不决定这一天在不在册, 只是叠加在其上的业务角色。
    例: Calendar.TRADING | Calendar.FINANCIAL 表示"交易日且为财务日"。
    """
    NONE = 0             # 无角色
    CALENDAR = 1 << 0    # 自然日: 每一天都在册(含周末、节假日)
    BUSINESS = 1 << 1    # 工作日: 机构营业日(自然日剔除周末与法定节假日)
    TRADING = 1 << 2     # 交易日: 有行情、可成单的开市日(工作日再剔除临时休市)
    SETTLEMENT = 1 << 3  # 结算日: 交收基准(T+0/T+1/T+2)
    REPORTING = 1 << 4   # 报告日: 定期报告、披露截止日
    FINANCIAL = 1 << 5   # 财务日: 计息、估值、月结/季结


class MarketCalendar:
    """
    单份日历: 升序的 UTC 日期序列, 每一天携带一组 Calendar 位掩码
    """
    __slots__ = ("_days", "_masks")

    def __init__(self, days: Sequence[UtcTimestamp], masks: Sequence[Calendar] = None):
        order = sorted(range(len(days)), key=days.__getitem__)
        self._days: list = [days[i] for i in order]
        if masks is None:
            self._masks: list = [int(Calendar.NONE)] * len(order)
        else:
            self._masks: list = [int(masks[i]) for i in order]

    def __len__(self) -> int:
        return len(self._days)

    @property
    def days(self) -> Tuple[UtcTimestamp, ...]:
        """全部在册日期(升序快照)"""
        return tuple(self._days)

    def mask_of(self, utc_ts: UtcTimestamp) -> Calendar:
        """取某一天的角色, 不在册时返回 Calendar.NONE"""
        idx = bisect_right(self._days, utc_ts) - 1
        if idx < 0 or self._days[idx] != utc_ts:
            return Calendar.NONE
        return Calendar(self._masks[idx])

    def test(self, utc_ts: UtcTimestamp, roles: Calendar) -> bool:
        """某一天是否承担指定的全部角色"""
        return (int(self.mask_of(utc_ts)) & int(roles)) == int(roles)

    def select(self, roles: Calendar = Calendar.NONE) -> Tuple[UtcTimestamp, ...]:
        """筛选出同时承担指定角色的日期; 不传即返回全部在册日期"""
        bits = int(roles)
        return tuple(d for d, m in zip(self._days, self._masks) if (m & bits) == bits)


# 日历注册表 (Registry)
# Key: ExchangeCode -> Value: 预计算好的日历
class MarketCalendarRegistry:
    def __init__(self):
        self._calendars: Dict[str, MarketCalendar] = {}

    def register(self, exchange_code: str, days: Sequence[UtcTimestamp],
                 masks: Sequence[Calendar] = None):
        """注册预计算好的日历, masks 与 days 逐项对应"""
        self._calendars[exchange_code] = MarketCalendar(days, masks)

    def get_calendar(self, exchange_code: str) -> MarketCalendar:
        """获取特定交易所的日历"""
        if exchange_code not in self._calendars:
            raise ValueError(f"Calendar not found for {exchange_code}")
        return self._calendars[exchange_code]


# 全局日历注册表
registry = MarketCalendarRegistry()


def get_latest_date(exchange: str, utc_ts: UtcTimestamp,
                    roles: Calendar = Calendar.NONE) -> UtcTimestamp | None:
    """
    统一的运行时查询入口: 取不晚于 utc_ts 的最近一个承担指定角色的日期

    参数:
        exchange: 交易所代码
        utc_ts: 基准时刻(UTC 时间戳)
        roles: 角色过滤条件(Calendar 的位组合), 默认不加过滤
    """
    days = registry.get_calendar(exchange).select(roles)
    idx = bisect_right(days, utc_ts)
    return days[idx - 1] if idx > 0 else None
