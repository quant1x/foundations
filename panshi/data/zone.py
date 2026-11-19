# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""时区契约 —— 地区码表、tzdb 数据源与墙钟换算。

两件事:

- **码表**: ISO 3166-1 alpha-2 → IANA 时区名。只收本仓库用得到的地区; 未登记一律 `UTC`。
  纯数据, 不触网、不读盘。
- **数据**: 时区规则一律从 `_tzdb` 管的 TZif 树读, 不读系统的
  `/usr/share/zoneinfo`, 也不认已安装的 `tzdata` 包 —— 那两处会让同一台机器上的
  Python 与 Rust 拿到不同的规则。

墙钟换算是"可能歧义"的: 夏令时前跳会在本地时间上留下不存在的**缺口**(gap), 回拨会让
同一钟点出现两次(**折叠**/fold)。本模块把判断与取值分开 —— [`classify_local`][]
回答问题类型, [`to_timestamp`][] 按 PEP 495 的 `fold=0` 取值(缺口取跳前偏移)。是否跳过
缺口由调用方决定, 这里不替调用方挑。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Dict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import _tzdb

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

_GMT_ZONE = re.compile(r"^Etc/GMT([+-])(\d{1,2})$")
"""`Etc/GMT+N` 一类固定偏移: 符号与直觉相反, `+8` 是 UTC-8(zic 沿用 POSIX 的写法)。"""


def timezone_of(iso_code: str | None) -> str:
    """某地区的 IANA 时区; 未登记的返回 `UTC`。

    :param iso_code: ISO 3166-1 alpha-2 地区码; `None` / 空串视为未登记
    :return: IANA 时区名, 不可判定时为 `UTC`
    """
    if not iso_code:
        return _DEFAULT_TIMEZONE
    return _TIMEZONES.get(iso_code, _DEFAULT_TIMEZONE)


@lru_cache(maxsize=None)
def load(name: str) -> tzinfo:
    """按时区名取 `tzinfo`, 数据来自 tzdb 缓存。

    固定偏移(`UTC` / `Etc/UTC` / `Etc/GMT±n`)直接构造, 不触发下载; 其余名字读
    `<缓存>/<版本>/tzdata/zoneinfo/<name>`。进程内按名字缓存, 拿到的是只读对象。

    :param name: IANA 时区名, 大小写敏感
    :return: `ZoneInfo` 或固定偏移的 `datetime.timezone`
    :raises ZoneInfoNotFoundError: 名字不在 tzdb 里
    :raises ValueError: 名字是绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    :raises _tzdb.TzdbError: 冷启动且 tzdb 下载失败
    """
    key = _canonical(name)
    fixed = _fixed_offset(key)
    if fixed is not None:
        return fixed
    path = _tzdb.zoneinfo_dir() / key
    try:
        with open(path, "rb") as stream:
            return ZoneInfo.from_file(stream, key=key)
    except FileNotFoundError as error:
        raise ZoneInfoNotFoundError(f"tzdb 里没有这个时区: {key!r}") from error


def offset_at(name: str, timestamp: float) -> int:
    """某时刻在该时区的 UTC 偏移, 单位秒(东八区为 `28800`)。

    :param name: IANA 时区名
    :param timestamp: Unix 时间戳(秒); 超出 `datetime` 可表示范围时抛 `OverflowError`
    :return: 偏移秒数
    """
    moment = datetime.fromtimestamp(timestamp, load(name))
    offset = moment.utcoffset()
    return int(offset.total_seconds()) if offset is not None else 0


def classify_local(name: str, civil: datetime) -> str:
    """墙钟时刻在该时区的类型: `"ok"` / `"gap"` / `"fold"`。

    - `"gap"`: 夏令时前跳跳过的钟点, 现实中不存在;
    - `"fold"`: 回拨后重复出现的钟点, 有两个对应时刻;
    - `"ok"`: 唯一对应。

    :param name: IANA 时区名
    :param civil: 不带时区的墙钟时刻
    :return: 类型
    :raises ValueError: `civil` 带了时区
    """
    if civil.tzinfo is not None:
        raise ValueError("classify_local 需要不带时区的墙钟时刻")
    zone = load(name)
    first = civil.replace(tzinfo=zone, fold=0)
    second = civil.replace(tzinfo=zone, fold=1)
    if first.utcoffset() == second.utcoffset():
        return "ok"
    back = datetime.fromtimestamp(first.timestamp(), zone).replace(tzinfo=None)
    return "fold" if back == civil else "gap"


def to_timestamp(name: str, civil: datetime) -> int:
    """把墙钟时刻换算成 Unix 时间戳, 单位秒。

    歧义按 PEP 495 的 `fold=0` 解释: 缺口取跳前偏移, 折叠取较早的那一次。需要跳过缺口
    的调用方先用 [`classify_local`][] 判断。

    :param name: IANA 时区名
    :param civil: 不带时区的墙钟时刻
    :return: Unix 时间戳(秒)
    :raises ValueError: `civil` 带了时区
    """
    if civil.tzinfo is not None:
        raise ValueError("to_timestamp 需要不带时区的墙钟时刻")
    return int(civil.replace(tzinfo=load(name)).timestamp())


def _canonical(name: str) -> str:
    """规范化时区名并挡掉路径穿越。

    :param name: 调用方传入的名字
    :return: 折叠重复分隔符后的名字
    :raises TypeError: 不是字符串
    :raises ValueError: 空串、绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    """
    if not isinstance(name, str):
        raise TypeError(f"时区名需要 str, 收到 {type(name).__name__}")
    text = name.strip()
    if not text:
        raise ValueError("时区名不能为空")
    if text.startswith("/") or "\\" in text or ":" in text:
        raise ValueError(f"非法时区名: {name!r}")
    parts = PurePosixPath(text).parts
    if any(part in (".", "..") for part in parts):
        raise ValueError(f"非法时区名: {name!r}")
    return "/".join(parts)


def _fixed_offset(name: str) -> tzinfo | None:
    """固定偏移时区: `UTC` 与 `Etc/GMT±n` 不必读盘。

    :param name: 规范化后的时区名
    :return: 固定偏移的 `tzinfo`; 不是这两类时为 `None`
    """
    if name in ("UTC", "Etc/UTC"):
        return timezone.utc
    matched = _GMT_ZONE.match(name)
    if matched is None:
        return None
    hours = int(matched.group(2))
    if hours > 14:
        return None
    sign = -1 if matched.group(1) == "+" else 1
    return timezone(timedelta(hours=sign * hours))
