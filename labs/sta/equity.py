# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""所有者权益变动表: 期初、净利润、OCI、投入/分配、期末。

单主体与合并口径各一个入口: `statement` 出单主体六列, `consolidated_statement` 出
归母按成分、少数股东单列的合并版本(A100)。所有数字来自账簿余额与利润表, 不另算一套;
期末必须与账簿权益合计逐分相等。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, Tuple

from .asof import Period
from .contracts import Book
from .documents import money
from .ledger import Ledger
from .reports import income_statement

COMPONENTS = (
    ('实收资本', ('4001',)),
    ('资本公积', ('4002',)),
    ('其他综合收益', ('other_comprehensive_income',)),
    ('盈余公积', ('4101',)),
    ('未分配利润', ('4103', '4104')),
)


@dataclass(frozen=True)
class EquityStatement:
    title: str
    columns: Tuple[str, ...]
    rows: Tuple[Tuple[str, Tuple[Decimal, ...]], ...]

    def render(self) -> str:
        """渲染: Markdown 表格, 首列项目、其余各成分加合计

        :return: 表格文本
        """
        head = '| 项目 | %s |' % ' | '.join(self.columns)
        sep = '| --- |' + ' --- |' * len(self.columns)
        body = ['| %s | %s |' % (label, ' | '.join(str(v) for v in cells))
                for label, cells in self.rows]
        return '\n'.join([self.title, head, sep] + body)


def _balances(book: Book, ledger: Ledger, day: date) -> Dict[str, Decimal]:
    """取各成分余额: 按科目身份 key 取数, 换号时这张表不用跟着改

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :return: 成分名到金额的字典, 贷方为正
    """
    from .asof import ContractError
    from .contracts import code_for

    accounts = ledger.coa(book, day)
    out: Dict[str, Decimal] = {}
    for name, keys in COMPONENTS:
        total = Decimal('0.00')
        for key in keys:
            try:
                total += ledger.balance_of(code_for(accounts, key, day), day)
            except ContractError:
                continue
        out[name] = money(-total)
    return out


def statement(book: Book, ledger: Ledger, start: date, end: date) -> EquityStatement:
    """出权益变动表: 按区间给出期初、净利润、OCI、投入与分配、期末

    :param book: 账套
    :param ledger: 账簿
    :param start: 期间起始日
    :param end: 期间结束日
    :return: 单主体所有者权益变动表
    :raises ValueError: 结束日早于起始日, 或损益尚未结转
    """
    if end < start:
        raise ValueError('结束日早于开始日')
    for account in ledger.coa(book, end):
        if account.category == '损益' and ledger.balance_of(account.code, end) != 0:
            raise ValueError('损益尚未结转, 先结账再出所有者权益变动表')
    opening = _balances(book, ledger, start - timedelta(days=1))
    closing = _balances(book, ledger, end)
    income = income_statement(book, ledger, end.year, end.month)
    net = dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)']

    names = [name for name, _ in COMPONENTS]
    rows: Dict[str, Dict[str, Decimal]] = {}

    def row(label: str) -> Dict[str, Decimal]:
        """取行: 按行名取该行的成分金额, 没有就新起一行

        :param label: 行名
        :return: 成分名到金额的字典
        """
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
    # 合计列: 每行各成分之和
    table = [(label, cells + (money(sum(cells, Decimal('0.00'))),))
             for label, cells in table]
    return EquityStatement(title='所有者权益变动表 %s~%s' % (start, end),
                           columns=tuple(names) + ('合计',),
                           rows=tuple(table))


@dataclass(frozen=True)
class ConsolidatedEquityStatement:
    title: str
    columns: Tuple[str, ...]
    rows: Tuple[Tuple[str, Tuple[Decimal, ...]], ...]

    def render(self) -> str:
        """渲染: Markdown 表格

        :return: 表格文本
        """
        head = '| 项目 | %s |' % ' | '.join(self.columns)
        sep = '| --- |' + ' --- |' * len(self.columns)
        body = ['| %s | %s |' % (label, ' | '.join(str(v) for v in cells))
                for label, cells in self.rows]
        return chr(10).join([self.title, head, sep] + body)


def consolidated_statement(book: Book, ledgers: dict, spec, start: date, end: date,
                           fx=None, ownership=None) -> ConsolidatedEquityStatement:
    """出合并权益变动表: 归母与少数股东分列, 期末勾稽到 `allocate`

    :param book: 账套
    :param ledgers: 各主体账簿
    :param spec: 合并口径
    :param start: 期间起始日
    :param end: 期间结束日
    :param fx: 汇率册
    :param ownership: 股权图
    :return: 合并所有者权益变动表
    """
    from .consolidation import allocate, worksheet

    opening = worksheet(book, ledgers, spec, start - timedelta(days=1), fx,
                        ownership=ownership)
    closing = worksheet(book, ledgers, spec, end, fx, ownership=ownership)

    def by_component(result: dict) -> Dict[str, Decimal]:
        """归成分: 把权益行按成分归集, 折算差额记进其他综合收益

        :param result: 合并工作底稿的结果
        :return: 成分名到金额的字典
        """
        values = {name: Decimal('0.00') for name, _ in COMPONENTS}
        for name, amount, code in result['parent_rows']:
            if code == 'OCI-FX':
                values['其他综合收益'] += amount
                continue
            mapped = next((label for label, codes in COMPONENTS if code in codes), None)
            values[mapped or '未分配利润'] += amount
        return values

    opening_c = by_component(opening)
    split = allocate(book, ledgers, spec, end, fx, ownership=ownership,
                     period=Period(start, end))
    parent_profit = split['profit_period']['parent']
    nci_profit = split['profit_period']['nci']
    opening_parent, opening_nci = opening['parent'], opening['nci']
    closing_parent, closing_nci = closing['parent'], closing['nci']

    names = [name for name, _ in COMPONENTS]
    other_parent = money(closing_parent - opening_parent - parent_profit)
    other_nci = money(closing_nci - opening_nci - nci_profit)

    def cells(components, parent, nci):
        """拼一行: 各成分加归母、少数股东与合计

        :param components: 成分到金额
        :param parent: 归母合计
        :param nci: 少数股东合计
        :return: 该行各列的金额
        """
        total = money(parent + nci)
        return tuple(components[name] for name in names) + (money(parent), money(nci), total)

    closing_c = dict(opening_c)
    closing_c['未分配利润'] = money(closing_c['未分配利润'] + parent_profit + other_parent)
    rows = [
        ('期初余额', cells(opening_c, opening_parent, opening_nci)),
        ('本期净利润', cells({name: parent_profit if name == '未分配利润'
                              else Decimal('0.00') for name in names},
                             parent_profit, nci_profit)),
        ('其他', cells({name: other_parent if name == '未分配利润'
                        else Decimal('0.00') for name in names},
                       other_parent, other_nci)),
        ('期末余额', cells(closing_c, closing_parent, closing_nci)),
    ]
    cols = tuple(names) + ('归属于母公司所有者权益合计', '少数股东权益', '所有者权益合计')
    return ConsolidatedEquityStatement(
        title='合并所有者权益变动表 %s~%s (%s)' % (start, end,
                                                   spec.presentation_currency),
        columns=cols, rows=tuple(rows))
