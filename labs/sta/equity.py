# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""所有者权益变动表: 期初、净利润、OCI、投入/分配、期末。

只做单主体。合并口径还要把归母与少数股东分列, 等单主体口径稳定后再接。
所有数字来自账簿余额与利润表, 不另算一套; 期末必须与账簿权益合计逐分相等。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Tuple

from .contracts import Book
from .documents import money
from .ledger import Ledger
from .reports import income_statement

COMPONENTS = (
    ('实收资本', ('4001',)),
    ('资本公积', ('4002',)),
    ('其他综合收益', ('4003',)),
    ('盈余公积', ('4101',)),
    ('未分配利润', ('4103', '4104')),
)


@dataclass(frozen=True)
class EquityStatement:
    title: str
    columns: Tuple[str, ...]
    rows: Tuple[Tuple[str, Tuple[Decimal, ...]], ...]

    def render(self) -> str:
        head = '| 项目 | %s |' % ' | '.join(self.columns)
        sep = '| --- |' + ' --- |' * len(self.columns)
        body = ['| %s | %s |' % (label, ' | '.join(str(v) for v in cells))
                for label, cells in self.rows]
        return '\n'.join([self.title, head, sep] + body)


def _balances(ledger: Ledger, day: date) -> Dict[str, Decimal]:
    return {name: money(-sum((ledger.balance_of(code, day) for code in codes),
                             Decimal('0.00')))
            for name, codes in COMPONENTS}


def statement(book: Book, ledger: Ledger, start: date, end: date) -> EquityStatement:
    """按区间出所有者权益变动表; 要求期末权益已结账(损益已结转)。"""
    if end < start:
        raise ValueError('结束日早于开始日')
    for account in ledger.coa(book, end):
        if account.category == '损益' and ledger.balance_of(account.code, end) != 0:
            raise ValueError('损益尚未结转, 先结账再出所有者权益变动表')
    opening = _balances(ledger, start - timedelta(days=1))
    closing = _balances(ledger, end)
    income = income_statement(book, ledger, end.year, end.month)
    net = dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)']

    names = [name for name, _ in COMPONENTS]
    rows: Dict[str, Dict[str, Decimal]] = {}

    def row(label: str) -> Dict[str, Decimal]:
        return rows.setdefault(label, {name: Decimal('0.00') for name in names})

    row('期初余额').update(opening)
    row('本期净利润')['未分配利润'] = net
    row('其他综合收益')['其他综合收益'] = money(closing['其他综合收益']
                                               - opening['其他综合收益'])
    row('所有者投入和减少资本')['实收资本'] = money(closing['实收资本']
                                                   - opening['实收资本'])
    row('所有者投入和减少资本')['资本公积'] = money(closing['资本公积']
                                                   - opening['资本公积'])
    surplus = money(closing['盈余公积'] - opening['盈余公积'])
    if surplus:
        row('提取盈余公积')['盈余公积'] = surplus
        row('提取盈余公积')['未分配利润'] = -surplus
    retained_move = money(closing['未分配利润'] - opening['未分配利润'])
    distributed = money(retained_move - net + surplus)
    if distributed:
        row('对所有者的分配')['未分配利润'] = distributed

    # 兜底: 任何未解释的权益变动单列"其他", 不允许悄悄消失
    explained = {name: sum((r.get(name, Decimal('0.00')) for r in rows.values()),
                           Decimal('0.00')) for name in names}
    other = {name: money(closing[name] - opening[name] - explained[name])
             for name in names}
    if any(v != 0 for v in other.values()):
        row('其他').update(other)
    row('期末余额').update(closing)

    order = ['期初余额', '本期净利润', '其他综合收益', '所有者投入和减少资本',
             '提取盈余公积', '对所有者的分配', '其他', '期末余额']
    table = []
    for label in order:
        if label not in rows:
            continue
        cells = tuple(rows[label][name] for name in names)
        table.append((label, cells))
    total_index = len(names)
    # 合计列: 每行各成分之和
    table = [(label, cells + (money(sum(cells, Decimal('0.00'))),))
             for label, cells in table]
    return EquityStatement(title='所有者权益变动表 %s~%s' % (start, end),
                           columns=tuple(names) + ('合计',),
                           rows=tuple(table))
