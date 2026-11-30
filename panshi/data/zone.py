# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""时区契约 —— 全量 tzdb 的访问与墙钟换算。

两件事:

- **数据源**: 时区规则一律从 `tzdb` 管的 TZif 树读, 不读系统的 `/usr/share/zoneinfo`,
  也不认已安装的 `tzdata` 包 —— 那两处会让同一台机器上的 Python 与 Rust 拿到不同的规则;
- **全量入口**: 任何 tzdb 里的名字都能 [`load`][], 能 [`contains`][] 判断, 能 [`zones`][]
  枚举。**哪个地区用哪个时区是业务口径**, 不在本模块 —— 见 `panshi/data/region.py`。

墙钟换算是"可能歧义"的: 夏令时前跳会在本地时间上留下不存在的**缺口**(gap), 回拨会让
同一钟点出现两次(**折叠**/fold)。本模块把判断与取值分开 —— [`classify_local`][]
回答问题类型, [`to_timestamp`][] 按 PEP 495 的 `fold=0` 取值(缺口取跳前偏移)。是否跳过
缺口由调用方决定, 这里不替调用方挑。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfoNotFoundError

from . import tzdb, tzif

_GMT_ZONE = re.compile(r"^Etc/GMT([+-])(\d{1,2})$")
"""`Etc/GMT+N` 一类固定偏移: 符号与直觉相反, `+8` 是 UTC-8(zic 沿用 POSIX 的写法)。"""


def zones() -> tuple[str, ...]:
    """当前 tzdb 的全部时区名, 去重后排序。

    来源是 wheel 自带的 `tzdata/zones` 清单(安装时落到 `<版本>/zones`); 老缓存没有这份
    清单时, 退化为遍历 `tzdata/zoneinfo/`。

    :return: 排序后的时区名
    :raises tzdb.TzdbError: 冷启动且 tzdb 下载失败
    """
    version_dir = tzdb.ensure()
    listed = _read_listing(version_dir)
    if listed:
        return listed
    root = version_dir / "tzdata" / "zoneinfo"
    if not root.is_dir():
        return ()
    return tuple(sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()))


def contains(name: str) -> bool:
    """某个时区名是否可用。

    固定偏移(`UTC` / `Etc/UTC` / `Etc/GMT±n`)直接为真, 不触盘; 其余名字查全量清单。

    :param name: IANA 时区名, 大小写敏感
    :return: 可用为真
    :raises ValueError: 名字是绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    """
    key = _canonical(name)
    if _fixed_offset(key) is not None:
        return True
    return key in _read_listing(tzdb.ensure())


def _read_listing(version_dir: Path) -> tuple[str, ...]:
    """读 `<版本>/zones` 清单; 没有或为空时返回空元组。

    :param version_dir: 版本目录
    :return: 排序后的时区名
    """
    try:
        text = (version_dir / "zones").read_text(encoding="utf-8")
    except OSError:
        return ()
    names = {
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    return tuple(sorted(names))


@lru_cache(maxsize=None)
def load(name: str) -> tzinfo:
    """按时区名取 `tzinfo`, 数据来自 tzdb 缓存。

    固定偏移(`UTC` / `Etc/UTC` / `Etc/GMT±n`)直接构造, 不触发下载; 其余名字读
    `<缓存>/<版本>/tzdata/zoneinfo/<name>`。进程内按名字缓存, 拿到的是只读对象。

    :param name: IANA 时区名, 大小写敏感
    :return: 本模块解析出的 `Tzif` 或固定偏移的 `datetime.timezone`
    :raises ZoneInfoNotFoundError: 名字不在 tzdb 里
    :raises ValueError: 名字是绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    :raises tzdb.TzdbError: 冷启动且 tzdb 下载失败
    """
    key = _canonical(name)
    fixed = _fixed_offset(key)
    if fixed is not None:
        return fixed
    path = tzdb.zoneinfo_dir() / key
    try:
        data = path.read_bytes()
    except FileNotFoundError as error:
        raise ZoneInfoNotFoundError(f"tzdb 里没有这个时区: {key!r}") from error
    return tzif.parse(key, data)


def offset_at(name: str, timestamp: float) -> int:
    """某时刻在该时区的 UTC 偏移, 单位秒(东八区为 `28800`)。

    :param name: IANA 时区名
    :param timestamp: Unix 时间戳(秒)
    :return: 偏移秒数
    """
    return offset_info(name, timestamp).offset


def offset_info(name: str, timestamp: float) -> tzif.OffsetInfo:
    """某时刻在该时区的偏移、缩写与 DST 标志。

    缩写来自 TZif 的类型记录或尾部的 POSIX TZ 字符串; 固定偏移(`UTC` / `Etc/GMT±n`)不读盘。

    :param name: IANA 时区名
    :param timestamp: Unix 时间戳(秒)
    :return: 偏移秒数、缩写与是否夏令时
    """
    key = _canonical(name)
    fixed = _fixed_info(key)
    if fixed is not None:
        return fixed
    zone = load(key)
    if not isinstance(zone, tzif.Tzif):
        raise TypeError(f"时区对象类型异常: {type(zone).__name__}")
    return zone.offset_info(int(timestamp))


@lru_cache(maxsize=None)
def load_posix(spec: str) -> tzif.Tzif:
    """把 POSIX TZ 字符串解析成 `tzinfo`, 不读盘、不碰 tzdb。

    结果没有转移表, 全部时刻按规则推算; 只有标准时间时不带夏令时。进程内按字符串缓存。
    与 tzdb 里的同名时区互不影响 —— 这里只按调用方给的规则解释。

    :param spec: POSIX TZ 字符串, 如 `CST-8` 或 `EST5EDT,M3.2.0,M11.1.0`
    :return: 解析出的时区对象
    :raises ValueError: 字符串不完整、带多余内容, 或有夏令时名却没有换季规则
    """
    return tzif.parse_posix(spec)


def transitions(name: str, start: int, end: int) -> tuple[int, ...]:
    """区间 `[start, end)` 内该时区规则发生变化的时刻, 升序。

    规则变化指偏移、缩写或 DST 标志有任一项不同。转移表覆盖不到的时刻由 TZif 尾部的
    POSIX 规则推算; 固定偏移与没有转移的时区返回空元组。

    :param name: IANA 时区名
    :param start: 区间起点, 含
    :param end: 区间终点, 不含
    :return: 变化时刻
    """
    zone = load(name)
    if not isinstance(zone, tzif.Tzif):
        return ()
    return zone.transitions_between(int(start), int(end))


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
    back = _utc(int(first.timestamp())).astimezone(zone).replace(tzinfo=None)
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


def _utc(timestamp: int) -> datetime:
    """Unix 时间戳 → UTC 时刻。

    不用 `datetime.fromtimestamp`: Windows 拒收 1970 年之前的负时间戳, 而 tzdb 保留了
    各区的早期转换。

    :param timestamp: Unix 时间戳(秒)
    :return: 带 UTC 时区信息的时刻
    """
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=timestamp)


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
    info = _fixed_info(name)
    return None if info is None else timezone(timedelta(seconds=info.offset))


def _fixed_info(name: str) -> tzif.OffsetInfo | None:
    """固定偏移时区的偏移与缩写, 不读盘。

    缩写与 tzdata 一致: `UTC` 名为 `UTC`, `Etc/GMT±n` 为 `-08` / `+08` 这类两位数字。

    :param name: 规范化后的时区名
    :return: 偏移、缩写与 `isdst=False`; 不是固定偏移时为 `None`
    """
    if name in ("UTC", "Etc/UTC"):
        return tzif.OffsetInfo(0, "UTC", False)
    matched = _GMT_ZONE.match(name)
    if matched is None:
        return None
    hours = int(matched.group(2))
    if hours > 14:
        return None
    # POSIX 写法与直觉相反: `Etc/GMT+8` 是 UTC-8
    offset = -hours * 3600 if matched.group(1) == "+" else hours * 3600
    abbreviation = ("-" if offset < 0 else "+") + f"{hours:02d}"
    return tzif.OffsetInfo(offset, abbreviation, False)
