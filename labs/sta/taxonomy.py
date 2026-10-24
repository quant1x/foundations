# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""分类词表: 主体类型、增值税身份、划型标准、会计制度各自的生效区间。

"小规模纳税人"不是自古就有的身份 —— 1994 年增值税施行前不存在；"个体工商户"在
1987 年才有法定登记形态，2011 年才取消雇工限制。所以分类本身也要时点化：先问
"这个词在当时存在吗", 再问"这个主体属于哪一类"。

词表只回答"某日存在哪些取值", 不判断主体属于哪一类 —— 那是 profile 的事。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from .asof import ContractError, Span, parse_span, resolve_dated

TERMS_PATH = Path(__file__).parent / 'spec' / 'taxonomy.yaml'

KINDS = ('legal_form', 'vat_status', 'scale_standard', 'accounting_regime')


@dataclass(frozen=True)
class Term:
    kind: str
    value: str
    span: Span
    label: str = ''
    note: str = ''
    source: str = ''


@lru_cache(maxsize=4)
def load_terms(path: Path = TERMS_PATH) -> Dict[str, Dict[str, Tuple[Term, ...]]]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    out: Dict[str, Dict[str, Tuple[Term, ...]]] = {}
    for kind, values in raw.items():
        if kind not in KINDS:
            raise ContractError('%s: 未知词表种类 %s' % (Path(path).name, kind))
        table: Dict[str, Tuple[Term, ...]] = {}
        for value, items in (values or {}).items():
            rows: List[Term] = []
            for i, item in enumerate(items or ()):
                rows.append(Term(kind=kind, value=str(value),
                                 span=parse_span(item.get('effective'),
                                                 'taxonomy:%s.%s[%d]' % (kind, value, i)),
                                 label=str(item.get('label', '')),
                                 note=str(item.get('note', '')),
                                 source=str(item.get('source', ''))))
            rows.sort(key=lambda t: t.span.start)
            for left, right in zip(rows, rows[1:]):
                if left.span.end is None or right.span.start <= left.span.end:
                    raise ContractError('taxonomy:%s.%s 区间重叠或未封口' % (kind, value))
            table[str(value)] = tuple(rows)
        out[kind] = table
    missing = [kind for kind in KINDS if kind not in out]
    if missing:
        raise ContractError('分类词表缺少: %s' % ', '.join(missing))
    return out


def term_at(kind: str, value: str, day: date) -> Term:
    """某个取值在某日的定义; 该日不存在这个取值即契约缺陷。"""
    table = load_terms().get(kind) or {}
    rows = table.get(value)
    if not rows:
        raise ContractError('词表 %s 没有取值 %s' % (kind, value))
    return resolve_dated(rows, day, 'taxonomy:%s.%s' % (kind, value))


def valid_at(kind: str, value: str, day: date) -> bool:
    table = load_terms().get(kind) or {}
    rows = table.get(value)
    return bool(rows) and any(row.span.covers(day) for row in rows)


def terms_at(kind: str, day: date) -> List[Term]:
    """某日存在的全部取值, 按取值名排序。"""
    table = load_terms().get(kind) or {}
    hits = []
    for rows in table.values():
        for row in rows:
            if row.span.covers(day):
                hits.append(row)
    return sorted(hits, key=lambda t: t.value)


def require(kind: str, value: str, day: date) -> Term:
    try:
        return term_at(kind, value, day)
    except ContractError as e:
        raise ContractError('%s 在 %s 不可用: %s' % (value, day, e)) from None
