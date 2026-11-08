# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""生效区间与 as-of 解析。

本模块只做一件事: 给一个日期, 在带区间的记录集合里找出**唯一**命中的那条。
多命中(区间重叠)、零命中(区间空洞)都是契约缺陷, 一律抛错 —— 不猜、不取最近。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Iterable, Sequence, TypeVar, cast

T = TypeVar('T')


class ContractError(ValueError):
    """契约本身有问题: 缺字段、区间非法、命中数不为 1。"""


@dataclass(frozen=True)
class Span:
    """生效区间: start 与 end 都含端点; end 为 None 表示至今。"""

    start: date
    end: date | None = None

    def covers(self, day: date) -> bool:
        return self.start <= day and (self.end is None or day <= self.end)

    def overlaps(self, other: Span) -> bool:
        if self.end is not None and other.start > self.end:
            return False
        if other.end is not None and self.start > other.end:
            return False
        return True

    def __str__(self) -> str:
        return '%s~%s' % (self.start, self.end or '至今')


def _span_of(record: object) -> Span:
    """默认取区间: 记录自带 span 字段。"""
    return cast(Span, getattr(record, 'span'))


def as_date(value) -> date:
    """YAML 里未加引号的日期会被解析成 date, 手写字符串则按 ISO 解析。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as e:
            raise ContractError('日期格式应为 YYYY-MM-DD: %r' % value) from e
    raise ContractError('无法解析为日期: %r' % (value,))


def parse_span(raw, where: str) -> Span:
    """解析 {from, to} 结构; to 缺省表示至今。"""
    if not isinstance(raw, dict) or 'from' not in raw:
        raise ContractError('%s: 缺少 effective.from' % where)
    start = as_date(raw['from'])
    end = as_date(raw['to']) if raw.get('to') else None
    if end is not None and end < start:
        raise ContractError('%s: effective.to 早于 from (%s)' % (where, raw))
    return Span(start, end)


@dataclass(frozen=True)
class Period:
    """报告期间: 起止日 + 标签。

    期间不是"本年/本月"这种写死的字符串, 而是显式区间 —— 月度、季度、半年、年度、
    企业生命周期末段(注销/裁撤/迁移)、自定义区间都只是不同的 start/end。
    """
    start: date
    end: date
    label: str = ''

    def __post_init__(self):
        if self.end < self.start:
            raise ContractError('报告期间结束日 %s 早于起始日 %s' % (self.end, self.start))

    @property
    def year(self) -> int:
        return self.end.year

    @property
    def month(self) -> int:
        return self.end.month

    @property
    def fiscal_start(self) -> date:
        """同一会计年度的起点; 短于一年的期间也从年度起点累计。"""
        return date(self.end.year, 1, 1)

    def __str__(self) -> str:
        return self.label or '%s~%s' % (self.start, self.end)


def parse_period(raw: str) -> Period:
    """解析报告期间: 2026 / 2026Q2 / 2026H1 / 2026-08 / 2026-08-01 / 起..止。"""
    text = str(raw).strip()
    if not text:
        raise ContractError('报告期间为空')
    if '..' in text:
        left, _, right = text.partition('..')
        return Period(as_date(left), as_date(right), text)
    if text.isdigit() and len(text) == 4:
        year = int(text)
        return Period(date(year, 1, 1), date(year, 12, 31), text)
    upper = text.upper()
    if 'Q' in upper:
        year_text, _, quarter_text = upper.partition('Q')
        quarter = int(quarter_text)
        if not (1 <= quarter <= 4):
            raise ContractError('季度取值应为 1-4: %r' % raw)
        start = date(int(year_text), 3 * (quarter - 1) + 1, 1)
        end = date(int(year_text), 3 * quarter, calendar.monthrange(int(year_text),
                                                                   3 * quarter)[1])
        return Period(start, end, text)
    if 'H' in upper:
        year_text, _, half_text = upper.partition('H')
        half = int(half_text)
        if half not in (1, 2):
            raise ContractError('半年度取值应为 1-2: %r' % raw)
        start = date(int(year_text), 1 if half == 1 else 7, 1)
        end = date(int(year_text), 6 if half == 1 else 12,
                   calendar.monthrange(int(year_text), 6 if half == 1 else 12)[1])
        return Period(start, end, text)
    parts = text.split('-')
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        year, month = int(parts[0]), int(parts[1])
        if not (1 <= month <= 12):
            raise ContractError('月份取值应为 1-12: %r' % raw)
        return Period(date(year, month, 1),
                      date(year, month, calendar.monthrange(year, month)[1]), text)
    try:
        start = as_date(text)
    except ContractError:
        raise ContractError('无法识别的报告期间: %r' % raw) from None
    return Period(start, start, text)



def resolve_dated(records: Sequence[T], day: date, label: str,
                  key: Callable[[T], Span] = _span_of) -> T:
    """按时点取唯一命中的记录。"""
    hits = [r for r in records if key(r).covers(day)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ContractError('%s: %s 无生效记录(区间空洞)' % (label, day))
    raise ContractError('%s: %s 命中 %d 条记录(区间重叠): %s'
                        % (label, day, len(hits), ', '.join(str(key(h)) for h in hits)))


def check_no_overlap(records: Iterable[T], label: str,
                     key: Callable[[T], Span] = _span_of) -> None:
    """同组记录之间不得重叠, 否则 as-of 结果不确定。"""
    items = sorted(records, key=lambda r: key(r).start)
    for prev, cur in zip(items, items[1:]):
        if key(prev).overlaps(key(cur)):
            raise ContractError('%s: 区间重叠 %s 与 %s' % (label, key(prev), key(cur)))
