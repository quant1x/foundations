# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""日历 —— 一份日历只需回答"某天成立哪些类型"与"哪些日子成立这些类型"

本模块只有抽象面与预计算实现, **不含**节假日规则、地区码表与取数 —— 那些分别在
`holiday_rules.py`、`calendar_zone.py` 与 `holiday/_api.py`; 本模块也不管时区换算,
入参一律是 UTC 时间戳(秒)。

数据源可以是预计算表、按规则现场推导或远端接口, 差异由子类承担。
"""

from abc import ABC, abstractmethod
from bisect import bisect_right
from enum import IntFlag
from typing import Dict, Sequence, Tuple

UtcTimestamp = float
"""UTC 时间戳(秒)。"""


class CalendarType(IntFlag):
    """日历的类型(8 位一字节): 一个日期上哪些"类型"成立。

    **三条彼此独立的线**, 谁也不由谁推导:

    1. **上班** —— `WORK`, 地区官方日历上的上班日: 公共假期与调休之外的日子都算上班。
       上班不等于交易日 —— 交易日是交易所的业务日历(见下一条)。
    2. **休市** —— 各场所各自一位, 从低到高: 证券、汇市、其它, 最多 6 位。
       这一条是交易所的业务日历, **不由公共假期推导**: 节假日不一定休市,
       休市也不一定不上班。
    3. **周末** —— `WEEKEND`, 每周休息日, 不一定是周六日(见 `holiday_rules._REST_DAYS`,
       如 `DJ` 是周五六)。

    逐日先落两个起点之一, 之后两个方向相反的动作各自等着:

    ```text
    非周末   day = WORK | 各场所位    高位 0, 已知位全 1   —— 等节假日来清零
    周末     day = WEEKEND           高位 1, 其余全 0     —— 等调休来复位
    节假日   day &= ~holiday_mask     把该休的位逐位清掉
    调休     day |= 补回的位          反向置回, 周末也能上班
    ```

    位置清零之后, **某位为 1 就等于该类型成立**, 查询不必再叠加"是不是周末"
    "是不是节假日"。

    位序从低到高: 使用率越高越靠低。`WORK` 高频且缺省为 1, 故占最低位;
    `WEEKEND` 是唯一的"高位标记", 占最高位; 中间 6 位留给场所。

    与 `HolidayMask` **同名同位**, 后者给的位就是要清掉的位。
    """
    NONE = 0x00        #: 任何类型都不成立: 不上班、所有场所都不开市
    WORK = 0x01        #: 上班: 官方机器的运转日(含调休补班)
    EQUITY = 0x02      #: 证券市场开市
    FX = 0x04          #: 外汇市场开市
    # 0x08 / 0x10 / 0x20 / 0x40 其它场所, 与上面两位凑满 6 位
    WEEKEND = 0x80     #: 周末: 每周休息日


class HolidayMask(IntFlag):
    """一个节假日要让**哪些位清零**(与 `CalendarType` 同名同位)。

    上班与休市是两条独立的线: 只关某个场所的节假日照常上班(如美股 `Good Friday`),
    故 `WORK` 位单独给, 不由场所位推导。按位或即可表达"多个位一起清"。
    `ALL` 是上班与已知场所的全集, 用作映射表里"放假且各场所都休"的默认值;
    只清其中几位的, 在 `holiday_rules._HOLIDAY_TYPES` 里逐条显式写出来。

    **位名与位值都与 `CalendarType` 对齐**, 故逐日构建时直接取反即可:

    ```text
    day &= ~holiday_mask
    ```
    """

    NONE = 0x00                 #: 不是节假日, 或该节假日照常上班、各场所照常开市
    WORK = 0x01                 #: 不上班
    EQUITY = 0x02               #: 证券市场休市
    FX = 0x04                   #: 外汇市场休市
    ALL = WORK | FX | EQUITY    #: 上班与已知场所全集, 映射表默认值


class Calendar(ABC):
    """
    日历本体(抽象基类): 约定一份日历必须回答什么, 不关心日期从哪来

    数据源可以是预计算的静态表, 可以按规则现场推导, 也可以走远端接口 ——
    只要能说出某天承担什么角色、哪些日子承担这些角色即可。
    """

    @abstractmethod
    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarType | None:
        """**查一天**: 某一天成立的类型; **不在册**时返回 `None`。

        注意 `CalendarType.NONE`(0x00) 是**在册**的一个合法值(不上班、各场所都不开市),
        与"不在册"是两件事, 故这里用 `None` 而不是 `NONE` 表示后者。

        :param utc_ts: UTC 时间戳(秒), 须正好落在某一天
        :return: 该日成立的类型组合; 不在册返回 `None`
        """
        raise NotImplementedError(f"{type(self).__name__} 未提供日历数据: 须实现 mask_of()")

    @abstractmethod
    def select(self, roles: CalendarType = CalendarType.NONE) -> Tuple[UtcTimestamp, ...]:
        """**筛日子**: 承担指定全部角色的日期(升序); 不传即全部在册日期

        :param roles: 要求同时成立的类型组合, 缺省 `NONE` 表示不筛选
        :return: 升序的 UTC 时间戳元组; 无满足条件的日期时为空元组
        """
        raise NotImplementedError(f"{type(self).__name__} 未提供日历数据: 须实现 select()")

    def test(self, utc_ts: UtcTimestamp, roles: CalendarType) -> bool:
        """某一天是否承担指定的全部角色; 不在册一律为假

        :param utc_ts: UTC 时间戳(秒)
        :param roles: 要求同时成立的类型组合; `NONE` 对在册日期恒为真
        :return: 是否承担全部指定角色
        """
        mask = self.mask_of(utc_ts)
        if mask is None:
            return False
        bits = int(roles)
        return (int(mask) & bits) == bits

    def latest(self, utc_ts: UtcTimestamp,
               roles: CalendarType = CalendarType.NONE) -> UtcTimestamp | None:
        """不晚于基准时刻、且承担指定全部角色的最近日期

        :param utc_ts: 基准时刻(UTC 时间戳, 秒)
        :param roles: 要求同时成立的类型组合, 缺省 `NONE` 表示不筛选
        :return: 最近一个满足条件的日期(UTC 时间戳); 无则 `None`
        """
        days = self.select(roles)
        idx = bisect_right(days, utc_ts)
        return days[idx - 1] if idx > 0 else None


class MarketCalendar(Calendar):
    """
    预计算好的日历: 升序的 UTC 日期序列, 每一天携带一组 CalendarType 掩码

    历史日历用它 —— 由历史的交易日数据抽取, 实际怎么走的就是什么。
    """
    __slots__ = ("_days", "_masks")
    _days: list
    _masks: list

    def __init__(self, days: Sequence[UtcTimestamp],
                 masks: Sequence[CalendarType] | None = None):
        """**建表**: 日期与掩码按下标对齐, 入参顺序不要求已排序

        :param days: 在册日期(UTC 时间戳, 秒)
        :param masks: 与 `days` 逐项对应的类型掩码; 缺省视为全部 `NONE`
        """
        order = sorted(range(len(days)), key=days.__getitem__)
        self._days = [days[i] for i in order]
        if masks is None:
            self._masks = [int(CalendarType.NONE)] * len(order)
        else:
            self._masks = [int(masks[i]) for i in order]

    def __len__(self) -> int:
        """在册日期的条数

        :return: 日期条数
        """
        return len(self._days)

    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarType | None:
        """某一天成立的类型; 不在册时返回 `None`

        :param utc_ts: UTC 时间戳(秒)
        :return: 该日成立的类型组合; 不在册返回 `None`
        """
        idx = bisect_right(self._days, utc_ts) - 1
        if idx < 0 or self._days[idx] != utc_ts:
            return None
        return CalendarType(self._masks[idx])

    def select(self, roles: CalendarType = CalendarType.NONE) -> Tuple[UtcTimestamp, ...]:
        """承担指定全部角色的日期(升序)

        :param roles: 要求同时成立的类型组合, 缺省 `NONE` 表示不筛选
        :return: 升序的 UTC 时间戳元组
        """
        bits = int(roles)
        return tuple(d for d, m in zip(self._days, self._masks) if (m & bits) == bits)


# 日历注册表 (Registry)
# Key: ExchangeCode -> Value: 一份 Calendar
class MarketCalendarRegistry:
    """按场所代码登记日历: 一个代码一份, 后登记覆盖先登记"""

    def __init__(self):
        """**建空表**: 注册表初始不含任何日历"""
        self._calendars: Dict[str, Calendar] = {}

    def register(self, exchange_code: str, calendar: Calendar):
        """注册一份日历, 同代码重复登记以后者为准

        :param exchange_code: 场所代码(如 `SSE`), 调用方自定义, 本模块不做校验
        :param calendar: 该场所的日历实例
        """
        self._calendars[exchange_code] = calendar

    def get_calendar(self, exchange_code: str) -> Calendar:
        """取某个场所的日历

        :param exchange_code: 场所代码
        :return: 已登记的日历实例
        :raises ValueError: 代码未登记
        """
        if exchange_code not in self._calendars:
            raise ValueError(f"Calendar not found for {exchange_code}")
        return self._calendars[exchange_code]


# 全局日历注册表
registry = MarketCalendarRegistry()
