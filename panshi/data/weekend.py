# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每周休息日(weekend) —— 某地区一周里哪几天休息

作息是**任意组合**, 不限于双休, 也可能为空:

```text
周六日      缺省, 绝大多数地区
周五六      中东 / 北非 / 南亚 / 东非
周五 + 周日  文莱 —— 唯一的"间断"周末, 周六照常上班
仅周五      伊朗
空集        不设每周休息日: 作息没有可靠依据, 不猜, 一周七天都不休
```

`Weekend(iso)` 拿到某地区的作息, `dates(start, end)` 枚举区间内落在休息日的日子。
"""

from datetime import date, timedelta
from typing import Dict, FrozenSet, List, Tuple

# date.weekday() 下 0=周一 …… 4=周五, 5=周六, 6=周日
_FRIDAY = 4
_SATURDAY = 5
_SUNDAY = 6
_ONE_DAY = timedelta(days=1)

# 缺省作息 —— 未登记的地区一律按周六日。
_DEFAULT_REST_DAYS: Tuple[int, ...] = (_SATURDAY, _SUNDAY)

# 周五 + 周六双休的地区(中东 / 北非 / 南亚 / 东非), 与周六日并列的另一套主流作息。
_FRIDAY_SATURDAY_REGIONS: FrozenSet[str] = frozenset({
    "AF",   # 阿富汗
    "BD",   # 孟加拉国
    "BH",   # 巴林
    "DJ",   # 吉布提
    "DZ",   # 阿尔及利亚
    "EG",   # 埃及
    "IL",   # 以色列
    "IQ",   # 伊拉克
    "JO",   # 约旦
    "KW",   # 科威特
    "MR",   # 毛里塔尼亚
    "MV",   # 马尔代夫
    "OM",   # 阿曼
    "QA",   # 卡塔尔
    "SA",   # 沙特阿拉伯
    "SD",   # 苏丹
    "SY",   # 叙利亚
    "YE",   # 也门
})

# ISO 码 -> 每周休息日。未登记的一律周六日; **空集 `()` 表示不设每周休息日**。
_REST_DAYS: Dict[str, Tuple[int, ...]] = {
    "HK": (_SATURDAY, _SUNDAY),
    # 文莱: 周五 + 周日, 周六照常上班
    "BN": (_FRIDAY, _SUNDAY),
    # 伊朗: 只有周五
    "IR": (_FRIDAY,),
    # 澳门: 作息没有可靠依据, 不猜 —— 一周都不休
    "MO": (),
    **{iso: (_FRIDAY, _SATURDAY) for iso in _FRIDAY_SATURDAY_REGIONS},
}


def rest_days_of(iso_code: str) -> Tuple[int, ...]:
    """某地区每周的休息日, 取值同 `date.weekday()`(0=周一 …… 6=周日)。

    未登记的地区(以及没有国别码的地区)按缺省 —— 周六日。
    **返回空元组表示该地区不设每周休息日**: 作息没有可靠依据, 一天也不休。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :return: 升序的星期号元组; 空元组表示不设每周休息日
    """
    return _REST_DAYS.get(iso_code, _DEFAULT_REST_DAYS)


class Weekend:
    """某地区的每周休息日。

    地区用 ISO 3166-1 alpha-2 大写码; 休息日的取值同 `date.weekday()`(0=周一 … 6=周日)。
    未登记的一律周六日; 登记为**空集**的表示不设每周休息日, 枚举结果恒为空。
    """

    __slots__ = ("_days", "_iso_code")

    def __init__(self, iso_code: str):
        """**建对象**: 按地区码取该地区的每周休息日

        :param iso_code: ISO 3166-1 alpha-2 大写地区码
        :raises ValueError: 地区码不是两位大写字母
        """
        if len(iso_code) != 2 or not all("A" <= char <= "Z" for char in iso_code):
            raise ValueError(f"地区码须为 ISO 3166-1 alpha-2 大写码: {iso_code!r}")
        self._iso_code = iso_code
        self._days = rest_days_of(iso_code)

    @property
    def iso_code(self) -> str:
        """地区码。

        :return: 构造时给出的 ISO 3166-1 alpha-2 大写码
        """
        return self._iso_code

    @property
    def days(self) -> Tuple[int, ...]:
        """每周休息日的星期号(升序), 取值同 `date.weekday()`; 空元组表示不设休息日。

        :return: 星期号元组
        """
        return self._days

    def dates(self, start: date, end: date) -> List[date]:
        """`[start, end]` 闭区间内落在休息日的每一天(升序)。

        `end` 早于 `start`、或不设每周休息日(`days` 为空)时返回空列表。

        :param start: 区间起点(含)
        :param end: 区间终点(含)
        :return: 升序的休息日列表; 无则空列表
        """
        result: List[date] = []
        day = start
        while day <= end:
            if day.weekday() in self._days:
                result.append(day)
            day += _ONE_DAY
        return result
