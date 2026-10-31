# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每周休息日(weekend): 数据表与按日期范围枚举的对象。

主流是周六日(缺省)与周五六, 另有文莱(周五 + 周日)、伊朗(仅周五)两种少数形态。
休息日是**任意组合**, 也可能为空 —— **空集表示"不设每周休息日"**: 该地区的作息没有
可靠依据(规则逐年批示、成不了规则, 或根本查不到), 这时不猜, 一周七天都不按周末剔除。

这里既是作息的定义处, 也把"某段日子里哪些天是周末"封成对象 —— `trading_calendar`
与调用方都从 `rest_days_of()` 取, **不要另抄一份**。
"""

from datetime import date, timedelta
from typing import Dict, FrozenSet, List, Tuple

# date.weekday() 下 0=周一 …… 4=周五, 5=周六, 6=周日
_FRIDAY = 4
_SATURDAY = 5
_SUNDAY = 6
_ONE_DAY = timedelta(days=1)

# 每周休息日, 按 ISO 码分地区。主流是周六日(缺省)与周五六, 另有文莱(周五 + 周日)、
# 伊朗(仅周五)两种少数形态 —— 休息日是**任意组合**, 不限于双休。
#
# **空集 `()` 表示"不设每周休息日"**: 作息没有可靠依据时(规则逐年批示、成不了规则,
# 或根本查不到), 不猜 —— 一周七天都不按周末剔除, 交给事实数据说话。
# 澳门是典型: 假期待遇逐年以行政长官批示公布, 周末与假期都推不动(见 `holiday/mac.md`)。
#
# 作息的历史变迁不追, 一律按现行规则, 自 1970-01-01 起适用。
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

_REST_DAYS: Dict[str, Tuple[int, ...]] = {
    # holidays 库给 HK 的 weekend 是 {6}, 那是它内部推补假用的, 不是本日历的休息日
    "HK": (_SATURDAY, _SUNDAY),
    # 文莱: 周五 + 周日双休, 周六照常上班 —— **不连续**的周末
    "BN": (_FRIDAY, _SUNDAY),
    # 伊朗: 只有周五
    "IR": (_FRIDAY,),
    # 澳门: 作息没有可靠依据, 不猜 —— 不设每周休息日(见上方注释)
    "MO": (),
    **{iso: (_FRIDAY, _SATURDAY) for iso in _FRIDAY_SATURDAY_REGIONS},
}


def rest_days_of(iso_code: str | None) -> Tuple[int, ...]:
    """某地区每周的休息日, 取值同 `date.weekday()`(0=周一 …… 6=周日)。

    没有专属规则的地区(以及没有 ISO 码的地区)用缺省值 —— 周六日双休。
    **返回空元组表示该地区不设每周休息日**: 作息没有可靠依据, 不猜, 一天也不剔。
    """
    if iso_code is None:
        return _DEFAULT_REST_DAYS
    return _REST_DAYS.get(iso_code, _DEFAULT_REST_DAYS)


class Weekend:
    """某地区的每周休息日。

    地区用 ISO 3166-1 alpha-2 大写码; 休息日的取值同 `date.weekday()`(0=周一 … 6=周日)。
    登记地区见 `_REST_DAYS`(如 `DJ` 是周五六), 未登记的一律周六日; 登记为**空集**的
    表示不设每周休息日(作息无可靠依据, 不猜), 枚举结果恒为空。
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

