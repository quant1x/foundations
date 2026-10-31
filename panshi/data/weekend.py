# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每周休息日的查询对象: 某地区在某个日期区间里哪些天休息。

作息表(`_REST_DAYS`)与判定(`rest_days_of()`)归 `trading_calendar`, 这里只做封装 ——
要"某段日子里哪些天是周末"时不必自己写循环, 也不会把休息日与节假日的掩码混为一谈。
"""

from datetime import date, timedelta
from typing import List, Tuple

from .trading_calendar import rest_days_of

_ONE_DAY = timedelta(days=1)


class Weekend:
    """某地区的每周休息日。

    地区用 ISO 3166-1 alpha-2 大写码; 休息日的取值同 `date.weekday()`(0=周一 … 6=周日)。
    登记地区见 `trading_calendar._REST_DAYS`(如 `DJ` 是周五六), 未登记的一律周六日;
    登记为**空集**的表示不设每周休息日(作息无可靠依据, 不猜), 枚举结果恒为空。
    """

    __slots__ = ("_days", "_iso_code")

    def __init__(self, iso_code: str):
        if len(iso_code) != 2 or not all("A" <= char <= "Z" for char in iso_code):
            raise ValueError(f"地区码须为 ISO 3166-1 alpha-2 大写码: {iso_code!r}")
        self._iso_code = iso_code
        self._days = rest_days_of(iso_code)

    @property
    def iso_code(self) -> str:
        """地区码。"""
        return self._iso_code

    @property
    def days(self) -> Tuple[int, ...]:
        """每周休息日的星期号(升序), 取值同 `date.weekday()`; 空元组表示不设休息日。"""
        return self._days

    def dates(self, start: date, end: date) -> List[date]:
        """`[start, end]` 闭区间内落在休息日的每一天(升序)。

        `end` 早于 `start`、或不设每周休息日(`days` 为空)时返回空列表。
        """
        result: List[date] = []
        day = start
        while day <= end:
            if day.weekday() in self._days:
                result.append(day)
            day += _ONE_DAY
        return result
