# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""地区时区码表 —— ISO 3166-1 alpha-2 -> IANA 时区

只收本仓库用得到的地区; 未登记的一律 `UTC`。**只是码表**, 不含任何判定逻辑 ——
需要"某地区的墙钟时区"时从这里取, 不要各自维护一份。
"""

from typing import Dict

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
    """某地区的 IANA 时区; 未登记的返回 `UTC`。

    :param iso_code: ISO 3166-1 alpha-2 地区码; `None` / 空串视为未登记
    :return: IANA 时区名, 不可判定时为 `UTC`
    """
    if not iso_code:
        return _DEFAULT_TIMEZONE
    return _TIMEZONES.get(iso_code, _DEFAULT_TIMEZONE)
