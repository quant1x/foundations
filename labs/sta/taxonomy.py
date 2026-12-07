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

from mpr.yaml import loads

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
    """读词表: 把 `taxonomy.yaml` 按种类与取值读成带生效区间的条目

    同一取值下条目按起始日排序, 区间必须首尾相接且不得重叠 —— 同一时刻有两条就无从判断「当时这个词是什么」。

    :param path: 词表路径
    :return: 种类到「取值到条目元组」的字典
    :raises ContractError: 出现未知种类、缺少必备种类, 或某取值的区间重叠 / 未封口
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or {}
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
    """取定义: 某个取值在某日的定义

    :param kind: 词表种类, 取 `legal_form` / `vat_status` / `scale_standard` / `accounting_regime`
    :param value: 取值
    :param day: 判定日
    :return: 该日生效的条目
    :raises ContractError: 词表里没有这个取值, 或该日无定义
    """
    table = load_terms().get(kind) or {}
    rows = table.get(value)
    if not rows:
        raise ContractError('词表 %s 没有取值 %s' % (kind, value))
    return resolve_dated(rows, day, 'taxonomy:%s.%s' % (kind, value))


def valid_at(kind: str, value: str, day: date) -> bool:
    """判存在: 某个取值在某日是否存在

    :param kind: 词表种类
    :param value: 取值
    :param day: 判定日
    :return: 该日存在这个取值为 `True`
    """
    table = load_terms().get(kind) or {}
    rows = table.get(value)
    return bool(rows) and any(row.span.covers(day) for row in rows)


def terms_at(kind: str, day: date) -> List[Term]:
    """列取值: 某日存在的全部取值

    :param kind: 词表种类
    :param day: 判定日
    :return: 条目列表, 按取值名排序
    """
    table = load_terms().get(kind) or {}
    hits = []
    for rows in table.values():
        for row in rows:
            if row.span.covers(day):
                hits.append(row)
    return sorted(hits, key=lambda t: t.value)


def require(kind: str, value: str, day: date) -> Term:
    """取定义(带上下文): 同 `term_at`, 报错时补上取值与日期

    :param kind: 词表种类
    :param value: 取值
    :param day: 判定日
    :return: 该日生效的条目
    :raises ContractError: 该取值在该日不可用
    """
    try:
        return term_at(kind, value, day)
    except ContractError as e:
        raise ContractError('%s 在 %s 不可用: %s' % (value, day, e)) from None
