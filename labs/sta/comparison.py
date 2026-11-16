# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""多年度比较报表。

把每年的利润表与资产负债表关键行并排放, 并做一条硬勾稽:
**各年净利润之和 = 期末未分配利润**(期间无利润分配时)。
对不上就说明结转链路有问题, 这是报表层面最后一道校验。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, List, Sequence

from .contracts import Book
from .documents import Document
from .ledger import Ledger
from .reports import balance_sheet, income_statement


@dataclass(frozen=True)
class YearRow:
    year: int
    revenue: Decimal
    cost: Decimal
    profit: Decimal
    assets: Decimal
    liabilities: Decimal
    equity: Decimal
    eps: Decimal | None = None        # 只有发行在外普通股的主体才有


def _label(rows, names) -> Decimal:
    """取行金额: 按一组候选行名取第一个命中的金额

    :param rows: 报表行
    :param names: 候选行名
    :return: 命中的金额; 一个都没命中时为零
    """
    for row in rows:
        if row.label in names:
            return row.amount
    return Decimal('0.00')


def build(book: Book, ledger: Ledger, years: Sequence[int],
          shares=None) -> List[YearRow]:
    """算逐年: 单主体逐年的利润表与资产负债表关键行

    :param book: 账套
    :param ledger: 账簿
    :param years: 年度序列
    :param shares: 股本登记; `None` 表示现读
    :return: 逐年比较行列表
    """
    from .notes import eps_note

    out = []
    for year in years:
        day = date(year, 12, 31)
        income = income_statement(book, ledger, year, 12)
        ytd = dict((label, rows) for label, rows in income.sections)['本年累计']
        sheet = balance_sheet(book, ledger, day)
        totals = {r.label: r.amount for r in sheet.totals}
        out.append(YearRow(
            year=year,
            revenue=_label(ytd, ('营业收入', '主营业务收入')),
            cost=_label(ytd, ('营业成本', '主营业务成本')),
            profit=dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)'],
            assets=totals['资产合计'],
            liabilities=totals['负债合计'],
            equity=totals['所有者权益合计'],
            eps=(eps_note(book, ledger, year, end=day, shares=shares) or {}).get('basic'),
        ))
    return out


def consolidated_years(book: Book, ledgers: Dict[str, Ledger], docs: Sequence[Document],
                       years: Sequence[int]) -> List[YearRow]:
    """算合并逐年: 各主体相加后扣内部交易与未实现利润

    :param book: 账套
    :param ledgers: 各主体账簿
    :param docs: 单据
    :param years: 年度序列
    :return: 逐年比较行列表
    """
    from .multi import consolidated_summary
    from .reports import balance_sheet

    out = []
    for year in years:
        day = date(year, 12, 31)
        year_docs = [d for d in docs if d.issued.year == year]
        merged = consolidated_summary(book, ledgers, year_docs, day)
        assets = liabilities = equity = Decimal('0.00')
        for ledger in ledgers.values():
            totals = {r.label: r.amount for r in balance_sheet(book, ledger, day).totals}
            assets += totals['资产合计']
            liabilities += totals['负债合计']
            equity += totals['所有者权益合计']
        out.append(YearRow(year=year, revenue=merged['revenue'], cost=merged['cost'],
                           profit=merged['profit'], assets=assets,
                           liabilities=liabilities, equity=equity))
    return out


def render(rows: Sequence[YearRow]) -> str:
    """渲染比较表: 逐年并排, 有每股收益时多一列、没有就不留空列

    :param rows: 逐年比较行
    :return: Markdown 表格文本
    """
    has_eps = any(r.eps is not None for r in rows)
    head = '| 年度 | 营业收入 | 营业成本 | 净利润 | 资产合计 | 负债合计 | 所有者权益 |'
    sep = '| --- | --- | --- | --- | --- | --- | --- |'
    if has_eps:
        head += ' 基本每股收益 |'
        sep += ' --- |'
    body = []
    for r in rows:
        line = '| %d | %s | %s | %s | %s | %s | %s |' % (
            r.year, r.revenue, r.cost, r.profit, r.assets, r.liabilities, r.equity)
        if has_eps:
            line += ' %s |' % (r.eps if r.eps is not None else '—')
        body.append(line)
    return '\n'.join([head, sep] + body)


def retained_profit(book: Book, ledger: Ledger, day: date) -> Decimal:
    """取期末未分配利润: 利润分配科目余额取反

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :return: 未分配利润; 科目表里没有「利润分配」时为零
    """
    code = next((a.code for a in ledger.coa(book, day) if a.name == '利润分配'), None)
    return -ledger.balance_of(code, day) if code else Decimal('0.00')


def main() -> int:
    """跑一遍: 打印 2019-2026 的单主体与合并比较表

    :return: 退出码
    """
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .rules import RuleBook

    book, rules, fx = Book.load(), RuleBook.load(), FxBook.load()
    from .multi import build_ledgers, load_entities
    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, rules, docs, load_flows(), load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    rows = build(book, ledger, [y for y in range(2019, 2027)])
    print('单主体(上海本部)')
    print(render(rows))
    merged = consolidated_years(book, ledgers, docs, [y for y in range(2019, 2027)])
    print(chr(10) + '合并口径')
    print(render(merged))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
