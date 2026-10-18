# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表出口: 同一份账, 任意币种展示。

报表是视图, 币种是参数 —— 不指定时用账簿本位币(法定货币), 指定即按该币种折算:
资产负债表按期末汇率(资本按历史汇率)、利润表按期间平均汇率、现金流量表流量按平均、
期初期末现金按各自时点。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .cashflow import CashFlow
from .cashflow import build as build_cashflow
from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated
from .reports import Report
from .reports import balance_sheet as _balance_sheet
from .reports import income_statement as _income_statement
from .translation import OCI_FX, average_rate, close_rate, translate_balances


def target_of(ledger: Ledger, currency: str | None = None) -> str:
    return currency or getattr(ledger, 'management_currency', '') or ledger.currency


def _aggregate(balances: dict) -> tuple[dict, Decimal]:
    oci = balances.get(OCI_FX, Decimal('0.00'))
    out: dict[str, Decimal] = {}
    for (code, _sub), amount in balances.items():
        if code == OCI_FX[0]:
            continue
        out[code] = out.get(code, Decimal('0.00')) + amount
    return out, oci


def balance_sheet(book: Book, ledger: Ledger, day: date, currency: str | None = None,
                  fx=None) -> Report:
    target = target_of(ledger, currency)
    if target == ledger.currency:
        return _balance_sheet(book, ledger, day,
                              title='资产负债表 %s (%s)' % (day, target))
    if fx is None:
        raise ValueError('折算到 %s 需要汇率表' % target)
    balances, _ = translate_balances(book, ledger, day, fx, target)
    aggregated, oci = _aggregate(balances)
    return _balance_sheet(book, ledger, day, balances=aggregated, oci=oci,
                          title='资产负债表 %s (%s)' % (day, target))


def income_statement(book: Book, ledger: Ledger, year: int, month: int = 12,
                     currency: str | None = None, fx=None) -> Report:
    target = target_of(ledger, currency)
    rate = Decimal('1') if target == ledger.currency else average_rate(
        fx, year, month, ledger.currency, target)
    report = _income_statement(book, ledger, year, month, rate=rate)
    return Report(title='%s (%s)' % (report.title, target),
                  sections=report.sections, totals=report.totals)


def cashflow(book: Book, ledger: Ledger, year: int, currency: str | None = None,
             fx=None) -> CashFlow:
    target = target_of(ledger, currency)
    base = build_cashflow(book, ledger, year)
    if target == ledger.currency:
        return base
    avg = average_rate(fx, year, 12, ledger.currency, target)
    opening = close_rate(fx, date(year, 1, 1), ledger.currency, target)
    closing = close_rate(fx, date(year, 12, 31), ledger.currency, target)
    return CashFlow(operating=money(base.operating * avg),
                    investing=money(base.investing * avg),
                    financing=money(base.financing * avg),
                    opening_cash=money(base.opening_cash * opening),
                    closing_cash=money(base.closing_cash * closing))


def consolidated_balance_sheet(book: Book, ledgers: dict, day: date, currency: str,
                               fx) -> Report:
    """合并资产负债表: 列报币种随参数, 内部往来已抵消。"""
    balances = consolidated(ledgers, book=book, day=day, fx=fx, target=currency)
    aggregated, oci = _aggregate(balances)
    sample = next(iter(ledgers.values()))
    return _balance_sheet(book, sample, day, balances=aggregated, oci=oci,
                          title='合并资产负债表 %s (%s)' % (day, currency))


def _merge_reports(reports: list) -> dict:
    merged: dict[str, dict[str, Decimal]] = {}
    order: dict[str, list] = {}
    for report in reports:
        for section, rows in report.sections:
            bucket = merged.setdefault(section, {})
            labels = order.setdefault(section, [])
            for row in rows:
                bucket[row.label] = bucket.get(row.label, Decimal('0.00')) + row.amount
                if row.label not in labels:
                    labels.append(row.label)
    return merged, order


def consolidated_income_statement(book: Book, ledgers: dict, docs, year: int, month: int,
                                  currency: str, fx) -> Report:
    """合并利润表: 各主体按平均汇率折算后逐行相加, 再扣内部交易与未实现利润。"""
    from .multi import eliminations
    from .reports import Row

    reports = [income_statement(book, ledger, year, month, currency, fx)
               for ledger in ledgers.values()]
    merged, order = _merge_reports(reports)

    day = date(year, month, 28)
    internal_net = sum((d.net for d in docs if d.event == 'internal_sale'), Decimal('0.00'))
    _, unrealized = eliminations(book, list(docs), day)

    def conv(amount: Decimal) -> Decimal:
        if currency == 'CNY':
            return money(amount)
        return money(amount * average_rate(fx, year, month, 'CNY', currency))

    inet, unreal = conv(internal_net), conv(unrealized)
    totals = {}
    for section, bucket in merged.items():
        if section != '本年累计':
            continue                      # 内部交易抵消只作用于本年累计
        for label in order[section]:
            if label in ('营业收入', '主营业务收入'):
                bucket[label] -= inet
            elif label in ('营业成本', '主营业务成本'):
                bucket[label] += unreal - inet

    totals_list = []
    for label, amount in (('收入合计(本期)', Decimal('0.00')),
                          ('成本费用合计(本期)', Decimal('0.00')),
                          ('净利润(本期)', Decimal('0.00')),
                          ('净利润(本年累计)', Decimal('0.00'))):
        totals_list.append([label, amount])
    for report in reports:
        for i, row in enumerate(report.totals):
            totals_list[i][1] += row.amount
    for item in totals_list:
        if item[0] == '净利润(本年累计)':
            item[1] -= unreal

    return Report(title='合并利润表 %d-%02d (%s)' % (year, month, currency),
                  sections=tuple((name, tuple(Row(l, merged[name][l]) for l in order[name]))
                                 for name in merged),
                  totals=tuple(Row(label, money(amount)) for label, amount in totals_list))


def consolidated_cashflow(book: Book, ledgers: dict, year: int, currency: str, fx) -> CashFlow:
    """合并现金流量表: 各主体按列报币种折算后相加。"""
    flows = [cashflow(book, ledger, year, currency, fx) for ledger in ledgers.values()]
    return CashFlow(operating=money(sum((f.operating for f in flows), Decimal('0.00'))),
                    investing=money(sum((f.investing for f in flows), Decimal('0.00'))),
                    financing=money(sum((f.financing for f in flows), Decimal('0.00'))),
                    opening_cash=money(sum((f.opening_cash for f in flows), Decimal('0.00'))),
                    closing_cash=money(sum((f.closing_cash for f in flows), Decimal('0.00'))))


def income_statement_by_class(book: Book, ledger: Ledger, year: int, month: int = 12,
                              currency: str | None = None, fx=None) -> Report:
    """按 CAS 30(2026) 的损益类别口径出利润表; 与旧格式并存。"""
    from .reports import Row, profit_by_class
    from .translation import average_rate

    target = target_of(ledger, currency)
    rate = Decimal('1') if target == ledger.currency else average_rate(
        fx, year, month, ledger.currency, target)
    classes = {k: money(v * rate) for k, v in profit_by_class(book, ledger, year, month).items()}

    operating = classes['经营']
    op_inv = money(operating + classes['投资'])
    continuing = money(op_inv + classes['筹资'])
    before_tax = money(continuing + classes['终止经营'])
    net = money(before_tax + classes['所得税'])
    rows = tuple(Row(k, v) for k, v in classes.items() if v != 0)
    return Report(title='利润表(分类口径) %d-%02d (%s)' % (year, month, target),
                  sections=(('损益类别', rows),),
                  totals=(Row('经营利润', operating), Row('经营及投资利润', op_inv),
                          Row('持续经营利润', continuing), Row('利润总额', before_tax),
                          Row('净利润', net)))
