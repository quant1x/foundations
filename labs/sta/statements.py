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
