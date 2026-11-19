# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""地区码 → IANA 时区: **业务默认映射**。

这是业务口径, 不是 tzdb 的能力边界: 基础设施(`zone.py`)提供全量时区, 哪个地区用哪个时区
由业务决定。表里只收本仓库用得到的地区; 表外地区返回 `UTC` —— 明确的默认值, 不在这里猜
属地规则。需要精确控制时, 调用方直接传 IANA 名给 `zone.load()`。
"""

from typing import Dict

__all__ = ["timezone_of"]

_DEFAULT_TIMEZONE = "UTC"

_TIMEZONES: Dict[str, str] = {
    "CN": "Asia/Shanghai",
    "HK": "Asia/Hong_Kong",
    "MO": "Asia/Macau",
    "TW": "Asia/Taipei",
    "SG": "Asia/Singapore",
    "JP": "Asia/Tokyo",
    "US": "America/New_York",
    "GB": "Europe/London",
    "EU": "Europe/Berlin",
    "GH": "Africa/Accra",
    "DJ": "Africa/Djibouti",
    "SL": "Africa/Freetown",
    # UEMOA 八国
    "BJ": "Africa/Porto-Novo",
    "BF": "Africa/Ouagadougou",
    "CI": "Africa/Abidjan",
    "GW": "Africa/Bissau",
    "ML": "Africa/Bamako",
    "NE": "Africa/Niamey",
    "SN": "Africa/Dakar",
    "TG": "Africa/Lome",
}


def timezone_of(iso_code: str | None) -> str:
    """某地区的默认时区; 未登记的返回 `UTC`。

    :param iso_code: ISO 3166-1 alpha-2 地区码; `None` / 空串视为未登记
    :return: IANA 时区名, 不可判定时为 `UTC`
    """
    if not iso_code:
        return _DEFAULT_TIMEZONE
    return _TIMEZONES.get(iso_code, _DEFAULT_TIMEZONE)
