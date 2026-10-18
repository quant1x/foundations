# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""生效区间与 as-of 解析。

本模块只做一件事: 给一个日期, 在带区间的记录集合里找出**唯一**命中的那条。
多命中(区间重叠)、零命中(区间空洞)都是契约缺陷, 一律抛错 —— 不猜、不取最近。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Iterable, Sequence, TypeVar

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

    def overlaps(self, other: 'Span') -> bool:
        if self.end is not None and other.start > self.end:
            return False
        if other.end is not None and self.start > other.end:
            return False
        return True

    def __str__(self) -> str:
        return '%s~%s' % (self.start, self.end or '至今')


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


def resolve_dated(records: Sequence[T], day: date, label: str,
                  key: Callable[[T], Span] = lambda r: r.span) -> T:
    """按日期取唯一命中的记录。"""
    hits = [r for r in records if key(r).covers(day)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ContractError('%s: %s 无生效记录(区间空洞)' % (label, day))
    raise ContractError('%s: %s 命中 %d 条记录(区间重叠): %s'
                        % (label, day, len(hits), ', '.join(str(key(h)) for h in hits)))


def check_no_overlap(records: Iterable[T], label: str,
                     key: Callable[[T], Span] = lambda r: r.span) -> None:
    """同组记录之间不得重叠, 否则 as-of 结果不确定。"""
    items = sorted(records, key=lambda r: key(r).start)
    for prev, cur in zip(items, items[1:]):
        if key(prev).overlaps(key(cur)):
            raise ContractError('%s: 区间重叠 %s 与 %s' % (label, key(prev), key(cur)))
