# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""TZif 读取 —— 字节 → 时区对象。

按 RFC 8536 自己解析 v1–v4: v1 只有 32 位转移表, v2 起多一份 64 位块, 尾部是 POSIX TZ
字符串。偏移、缩写与 DST 标志都从同一份字节得出, 不依赖 `zoneinfo`; 与
`tzif.h` / `tzif.zig` 同名同职。

v2 起的转移时刻一律是 UTC, 头部的 `ttisstd` / `ttisut` 只对按 v1 解读的读者有意义,
查询不读它们。闰秒记录按长度跳过, 不参与换算 —— TZif 的偏移本身不含闰秒。
"""

from __future__ import annotations

import struct
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

__all__ = ["OffsetInfo", "Tzif", "ZoneType", "parse", "parse_posix"]

_SECONDS_PER_DAY = 86400
_EPOCH_ORDINAL = 719163  # date(1970, 1, 1).toordinal()
_HEADER_SIZE = 44
_MAX_TYPES = 256


@dataclass(frozen=True, slots=True)
class OffsetInfo:
    """某时刻在某时区的偏移、缩写与 DST 标志。"""

    offset: int
    """UTC 偏移, 单位秒。"""

    abbreviation: str
    """时区缩写, 如 `CST` / `EDT`; 文件里没有名字时为空串。"""

    isdst: bool
    """该时刻是否处于夏令时。"""


@dataclass(frozen=True, slots=True)
class ZoneType:
    """TZif 的一条本地时间类型记录。"""

    offset: int
    isdst: bool
    abbreviation: str


@dataclass(frozen=True, slots=True)
class _Rule:
    """POSIX TZ 的一条换季规则。"""

    kind: int  # 0=Jn, 1=n, 2=Mm.w.d
    a: int = 0
    b: int = 0
    c: int = 0
    seconds: int = 7200


@dataclass(frozen=True, slots=True)
class _Footer:
    """TZif 尾部的 POSIX TZ 字符串。"""

    std_abbreviation: str
    std_offset: int
    has_dst: bool
    dst_abbreviation: str
    dst_offset: int
    start: _Rule
    end: _Rule


class Tzif(tzinfo):
    """一个 TZif 文件: 转移表、类型记录与 POSIX 尾部。

    实例同时是 `datetime.tzinfo`, 可直接交给 `datetime` 使用。
    """

    __slots__ = ("name", "version", "transitions", "type_indices", "types", "footer", "_footer", "_default")

    def __init__(
        self,
        name: str,
        version: str,
        transitions: tuple[int, ...],
        type_indices: tuple[int, ...],
        types: tuple[ZoneType, ...],
        footer: str,
    ) -> None:
        self.name = name
        self.version = version
        self.transitions = transitions
        self.type_indices = type_indices
        self.types = types
        self.footer = footer
        self._footer = _parse_posix(footer) if footer else None
        self._default = next(
            (index for index, item in enumerate(types) if not item.isdst),
            0,
        )

    @classmethod
    def parse(cls, name: str, data: bytes) -> Tzif:
        """解析 TZif 字节。

        :param name: IANA 时区名, 作为对象的标识
        :param data: TZif 字节
        :return: 解析出的时区对象
        :raises ValueError: 字节不是合法的 TZif
        """
        if len(data) < _HEADER_SIZE or data[:4] != b"TZif":
            raise ValueError(f"{name}: 不是合法的 TZif")
        version = data[4:5].decode("ascii") if data[4:5] in (b"2", b"3", b"4") else "1"
        counts = _read_counts(data, 0)
        offset = _HEADER_SIZE
        width = 4
        if version != "1":
            offset += _block_size(counts, width)
            counts = _read_counts(data, offset)
            offset += _HEADER_SIZE
            width = 8
        transitions, type_indices, types, offset = _read_block(data, offset, counts, width)
        footer = ""
        if version != "1" and offset < len(data) and data[offset] == 0x0A:
            end = data.find(b"\n", offset + 1)
            if end < 0:
                raise ValueError(f"{name}: TZif 尾部未闭合")
            footer = data[offset + 1 : end].decode("ascii")
        return cls(name, version, transitions, type_indices, types, footer)

    def offset_info(self, timestamp: int) -> OffsetInfo:
        """某时刻的偏移、缩写与 DST 标志。

        首条转移之前按文件里的首条标准时间记录解释; 末条转移之后有 POSIX 尾部时按尾部
        规则解释, 没有时沿用末条类型。

        :param timestamp: Unix 时间戳(秒)
        :return: 偏移、缩写与 DST 标志
        """
        return self._info_at(timestamp)

    def transitions_between(self, start: int, end: int) -> tuple[int, ...]:
        """区间 `[start, end)` 内规则发生变化的时刻, 升序。

        规则变化指偏移、缩写或 DST 标志有任一项不同; 只改类型记录不改可见结果的转移不计。
        末条转移之后的时刻由 POSIX 尾部推算, 没有尾部时不再有转移。

        :param start: 区间起点, 含
        :param end: 区间终点, 不含
        :return: 变化时刻
        """
        if end <= start:
            return ()
        candidates = [at for at in self.transitions if start <= at < end]
        footer = self._footer
        if footer is not None and footer.has_dst:
            first = _civil_year(max(start, self.transitions[-1] + 1) if self.transitions else start)
            for year in range(first, _civil_year(end) + 1):
                for rule, offset in ((footer.start, footer.std_offset), (footer.end, footer.dst_offset)):
                    at = _rule_day(rule, year) * _SECONDS_PER_DAY + rule.seconds - offset
                    if start <= at < end:
                        candidates.append(at)
        changes = []
        for at in sorted(set(candidates)):
            if self._info_at(at - 1) != self._info_at(at):
                changes.append(at)
        return tuple(changes)

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        """墙钟时刻的 UTC 偏移。

        :param dt: 带本对象作 tzinfo 的时刻; `None` 返回 `None`
        :return: 偏移
        """
        if dt is None:
            return None
        return timedelta(seconds=self._wall_info(dt).offset)

    def dst(self, dt: datetime | None) -> timedelta | None:
        """墙钟时刻的夏令时增量: 相对最近一条标准时间记录。

        :param dt: 带本对象作 tzinfo 的时刻; `None` 返回 `None`
        :return: 夏令时增量, 不在夏令时时为 0
        """
        if dt is None:
            return None
        info = self._wall_info(dt)
        if not info.isdst:
            return timedelta(0)
        instant = _wall_seconds(dt) - info.offset
        return timedelta(seconds=info.offset - self._standard_at(instant))

    def tzname(self, dt: datetime | None) -> str | None:
        """墙钟时刻的时区缩写。

        :param dt: 带本对象作 tzinfo 的时刻; `None` 返回 `None`
        :return: 缩写
        """
        if dt is None:
            return None
        return self._wall_info(dt).abbreviation

    def fromutc(self, dt: datetime) -> datetime:
        """UTC 时刻 → 本地时刻。

        :param dt: 带本对象作 tzinfo 的 UTC 时刻
        :return: 同一瞬间的本地时刻; 落在重复区间时 `fold=1`
        :raises ValueError: `dt.tzinfo` 不是本对象
        """
        if dt.tzinfo is not self:
            raise ValueError("fromutc 需要 tzinfo 是本对象")
        instant = _wall_seconds(dt)
        local = instant + self._info_at(instant).offset
        moment = _naive_from_wall(local, dt.microsecond).replace(tzinfo=self)
        candidates = self._candidates(local)
        if len(candidates) == 2 and candidates[1] == instant:
            moment = moment.replace(fold=1)
        return moment

    def __repr__(self) -> str:
        return f"Tzif({self.name!r}, {self.version}, {len(self.types)} types)"

    def _info_at(self, timestamp: int) -> OffsetInfo:
        if not self.transitions:
            if self._footer is not None:
                return self._footer_info(timestamp)
            return self._type_info(self._default)
        if timestamp < self.transitions[0]:
            return self._type_info(self._default)
        if timestamp > self.transitions[-1] and self._footer is not None:
            return self._footer_info(timestamp)
        return self._type_info(self.type_indices[bisect_right(self.transitions, timestamp) - 1])

    def _type_info(self, index: int) -> OffsetInfo:
        item = self.types[index]
        return OffsetInfo(item.offset, item.abbreviation, item.isdst)

    def _footer_info(self, timestamp: int) -> OffsetInfo:
        footer = self._footer
        if footer is None:
            return self._type_info(self._default)
        if not footer.has_dst:
            return OffsetInfo(footer.std_offset, footer.std_abbreviation, False)
        year = _civil_year(timestamp)
        start = _rule_day(footer.start, year) * _SECONDS_PER_DAY + footer.start.seconds - footer.std_offset
        end = _rule_day(footer.end, year) * _SECONDS_PER_DAY + footer.end.seconds - footer.dst_offset
        if start < end:
            dst = start <= timestamp < end
        else:
            dst = timestamp >= start or timestamp < end
        if dst:
            return OffsetInfo(footer.dst_offset, footer.dst_abbreviation, True)
        return OffsetInfo(footer.std_offset, footer.std_abbreviation, False)

    def _standard_at(self, instant: int) -> int:
        """某时刻的标准时间偏移: 尾部规则生效时取尾部的, 否则回看最近一条标准记录。"""
        if self._footer is not None and (not self.transitions or instant > self.transitions[-1]):
            return self._footer.std_offset
        for position in range(bisect_right(self.transitions, instant) - 1, -1, -1):
            kind = self.type_indices[position]
            if not self.types[kind].isdst:
                return self.types[kind].offset
        return self.types[self._default].offset

    def _wall_info(self, dt: datetime) -> OffsetInfo:
        return self._resolve_wall(_wall_seconds(dt), dt.fold)

    def _resolve_wall(self, wall: int, fold: int) -> OffsetInfo:
        before = self._info_at(wall - _SECONDS_PER_DAY)
        after = self._info_at(wall + _SECONDS_PER_DAY)
        if before.offset == after.offset:
            return self._info_at(wall - before.offset)
        candidates = self._candidates(wall)
        if candidates:
            return self._info_at(candidates[0] if fold == 0 else candidates[-1])
        return before if fold == 0 else after

    def _candidates(self, wall: int) -> list[int]:
        """墙钟对应的真实时刻, 升序; 空表示缺口, 两条表示折叠。"""
        offsets = {self._info_at(wall - _SECONDS_PER_DAY).offset, self._info_at(wall + _SECONDS_PER_DAY).offset}
        instants = []
        for offset in offsets:
            instant = wall - offset
            if self._info_at(instant).offset == offset:
                instants.append(instant)
        instants.sort()
        return instants


def parse(name: str, data: bytes) -> Tzif:
    """把 TZif 字节解析成 [`Tzif`]。

    :param name: IANA 时区名, 作为对象的标识
    :param data: TZif 字节
    :return: 解析出的时区对象
    :raises ValueError: 字节不是合法的 TZif
    """
    return Tzif.parse(name, data)


def parse_posix(spec: str) -> Tzif:
    """把 POSIX TZ 字符串解析成 [`Tzif`]。

    结果没有转移表, 全部时刻按尾部规则推算; 只有标准时间时不带夏令时。

    :param spec: POSIX TZ 字符串, 如 `CST-8` 或 `EST5EDT,M3.2.0,M11.1.0`
    :return: 解析出的时区对象
    :raises ValueError: 字符串不完整、带多余内容, 或有夏令时名却没有换季规则
    """
    if not isinstance(spec, str):
        raise TypeError(f"POSIX TZ 需要 str, 收到 {type(spec).__name__}")
    text = spec.strip()
    footer = _parse_posix(text)
    if footer is None:
        raise ValueError("POSIX TZ 不能为空")
    types = (ZoneType(footer.std_offset, False, footer.std_abbreviation),)
    return Tzif(text, "posix", (), (), types, text)


def _read_counts(data: bytes, offset: int) -> tuple[int, int, int, int, int, int]:
    if offset + _HEADER_SIZE > len(data):
        raise ValueError("TZif 头部不完整")
    return struct.unpack_from(">6I", data, offset + 20)


def _block_size(counts: tuple[int, int, int, int, int, int], width: int) -> int:
    isutcnt, isstdcnt, leapcnt, timecnt, typecnt, charcnt = counts
    return (
        timecnt * (width + 1)
        + typecnt * 6
        + charcnt
        + leapcnt * (width + 4)
        + isstdcnt
        + isutcnt
    )


def _read_block(
    data: bytes,
    offset: int,
    counts: tuple[int, int, int, int, int, int],
    width: int,
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[ZoneType, ...], int]:
    _, _, leapcnt, timecnt, typecnt, charcnt = counts
    if typecnt == 0 or typecnt > _MAX_TYPES or charcnt == 0:
        raise ValueError("TZif 类型记录数非法")
    if offset + _block_size(counts, width) > len(data):
        raise ValueError("TZif 数据块不完整")

    code = "q" if width == 8 else "i"
    transitions = tuple(struct.unpack_from(f">{code}", data, offset + index * width)[0] for index in range(timecnt))
    offset += timecnt * width
    type_indices = tuple(data[offset : offset + timecnt])
    offset += timecnt
    if any(index >= typecnt for index in type_indices):
        raise ValueError("TZif 类型下标越界")
    records = [struct.unpack_from(">iBB", data, offset + index * 6) for index in range(typecnt)]
    offset += typecnt * 6
    designations = data[offset : offset + charcnt]
    offset += charcnt
    types = []
    for utoff, isdst, abbrind in records:
        if abbrind >= charcnt:
            raise ValueError("TZif 缩写下标越界")
        end = designations.find(b"\0", abbrind)
        text = designations[abbrind:] if end < 0 else designations[abbrind:end]
        types.append(ZoneType(utoff, isdst != 0, text.decode("ascii")))
    offset += leapcnt * (width + 4) + counts[1] + counts[0]
    return transitions, type_indices, tuple(types), offset


def _parse_posix(text: str) -> _Footer | None:
    """解析 POSIX TZ 字符串。

    空串返回 `None`; 缺字段、夏令时名没有换季规则、或尾部有多余内容时抛 `ValueError`。

    :param text: POSIX TZ 字符串
    :return: 解析结果; 空串为 `None`
    """
    if not text:
        return None
    position = 0
    std_abbreviation, position = _read_name(text, position)
    if not std_abbreviation:
        raise ValueError("POSIX TZ 缺少标准时区名")
    value, position = _read_offset(text, position)
    if value is None:
        raise ValueError("POSIX TZ 缺少标准偏移")
    std_offset = -value
    footer = _Footer(std_abbreviation, std_offset, False, "", std_offset + 3600, _Rule(0), _Rule(0))
    if position == len(text):
        return footer
    dst_abbreviation, position = _read_name(text, position)
    if not dst_abbreviation:
        raise ValueError("POSIX TZ 缺少夏令时名")
    dst_offset = std_offset + 3600
    if position < len(text) and text[position] != ",":
        value, position = _read_offset(text, position)
        if value is None:
            raise ValueError("POSIX TZ 夏令时偏移非法")
        dst_offset = -value
    if position == len(text) or text[position] != ",":
        raise ValueError("POSIX TZ 有夏令时名但没有换季规则")
    position += 1
    start, position = _read_rule(text, position)
    if position < len(text) and text[position] == "/":
        start, position = _with_time(start, text, position)
    if position >= len(text) or text[position] != ",":
        raise ValueError("POSIX TZ 缺少结束规则")
    position += 1
    end, position = _read_rule(text, position)
    if position < len(text) and text[position] == "/":
        end, position = _with_time(end, text, position)
    if position != len(text):
        raise ValueError(f"POSIX TZ 尾部有多余内容: {text[position:]!r}")
    return _Footer(std_abbreviation, std_offset, True, dst_abbreviation, dst_offset, start, end)


def _read_name(text: str, position: int) -> tuple[str, int]:
    """读一段时区名: `<...>` 或连续字母。"""
    if position < len(text) and text[position] == "<":
        limit = text.find(">", position)
        if limit < 0:
            raise ValueError("TZif 尾部名字未闭合")
        return text[position + 1 : limit], limit + 1
    start = position
    while position < len(text) and text[position].isalpha() and text[position].isascii():
        position += 1
    return text[start:position], position


def _read_number(text: str, position: int) -> tuple[int, int]:
    if position >= len(text) or not text[position].isdigit():
        raise ValueError("TZif 尾部数字缺失")
    start = position
    while position < len(text) and text[position].isdigit():
        position += 1
    return int(text[start:position]), position


def _read_offset(text: str, position: int) -> tuple[int | None, int]:
    """读 `[+-]hh[:mm[:ss]]`, 返回 POSIX 记法的值(西为正)。"""
    sign = 1
    if position < len(text) and text[position] in "+-":
        sign = -1 if text[position] == "-" else 1
        position += 1
    try:
        hours, position = _read_number(text, position)
    except ValueError:
        return None, position
    minutes = 0
    seconds = 0
    if position < len(text) and text[position] == ":":
        minutes, position = _read_number(text, position + 1)
        if position < len(text) and text[position] == ":":
            seconds, position = _read_number(text, position + 1)
    return sign * (hours * 3600 + minutes * 60 + seconds), position


def _read_rule(text: str, position: int) -> tuple[_Rule, int]:
    """读 `Jn` / `n` / `Mm.w.d`。"""
    if position >= len(text):
        raise ValueError("TZif 尾部规则缺失")
    if text[position] == "J":
        a, position = _read_number(text, position + 1)
        return _Rule(0, a), position
    if text[position] == "M":
        a, position = _read_number(text, position + 1)
        b, position = _read_number(text, position + 1)
        c, position = _read_number(text, position + 1)
        return _Rule(2, a, b, c), position
    a, position = _read_number(text, position)
    return _Rule(1, a), position


def _with_time(rule: _Rule, text: str, position: int) -> tuple[_Rule, int]:
    value, position = _read_offset(text, position + 1)
    if value is None:
        return rule, position
    return _Rule(rule.kind, rule.a, rule.b, rule.c, value), position


def _civil_year(timestamp: int) -> int:
    days = timestamp // _SECONDS_PER_DAY
    z = days + 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    month = (5 * doy + 2) // 153
    return yoe + era * 400 + (1 if month >= 10 else 0)


def _days_from_civil(year: int, month: int, day: int) -> int:
    adjusted = year - (1 if month <= 2 else 0)
    era = adjusted // 400
    yoe = adjusted - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _is_leap(year: int) -> bool:
    return (year % 4 == 0 and year % 100 != 0) or year % 400 == 0


def _days_in_month(year: int, month: int) -> int:
    table = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if month == 2 and _is_leap(year):
        return 29
    return table[month - 1]


def _rule_day(rule: _Rule, year: int) -> int:
    """规则在某一年的生效日(以 1970-01-01 起的天数计)。"""
    january = _days_from_civil(year, 1, 1)
    if rule.kind == 0:
        offset = rule.a - 1 + (1 if _is_leap(year) and rule.a >= 60 else 0)
        return january + offset
    if rule.kind == 1:
        return january + rule.a
    first = _days_from_civil(year, rule.a, 1)
    weekday = (first + 4) % 7
    day = 1 + (rule.c - weekday + 7) % 7 + (rule.b - 1) * 7
    last = _days_in_month(year, rule.a)
    while day > last:
        day -= 7
    return _days_from_civil(year, rule.a, day)


def _wall_seconds(dt: datetime) -> int:
    """把时刻的日历字段按 UTC 解释成秒数。"""
    return (
        (dt.toordinal() - _EPOCH_ORDINAL) * _SECONDS_PER_DAY
        + dt.hour * 3600
        + dt.minute * 60
        + dt.second
    )


def _naive_from_wall(seconds: int, microsecond: int) -> datetime:
    """把秒数按 UTC 解释成不带时区的时刻。"""
    days, rest = divmod(seconds, _SECONDS_PER_DAY)
    moment = datetime.fromordinal(_EPOCH_ORDINAL + days)
    return moment.replace(
        hour=rest // 3600,
        minute=rest % 3600 // 60,
        second=rest % 60,
        microsecond=microsecond,
    )
