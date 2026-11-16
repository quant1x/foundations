# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""业务/运营口径报表。

会计主体只有一本账簿, 按注册地法定货币记账(财税合规); 内部管理报表可以另约一种货币。
本模块只做"读时折算", **不写回账簿** —— 法定货币的账永远是那本账。
"""

from __future__ import annotations

from datetime import date, timedelta

from decimal import Decimal

from .cashflow import CashFlow
from .cashflow import build as build_cashflow
from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated_summary
from .reports import Report
from .reports import balance_sheet as _balance_sheet
from .reports import income_statement as _income_statement
from .translation import (close_rate, period_average_rate,
                          translate_balances)


def target_of(ledger: Ledger, currency: str | None = None) -> str:
    """取管理币种: 显式给的优先, 其次账簿约定的管理币种, 最后回落记账本位币

    :param ledger: 账簿
    :param currency: 指定的管理币种
    :return: 生效的管理币种
    """
    return currency or getattr(ledger, 'management_currency', '') or ledger.currency


def view(book: Book, ledger: Ledger, day: date, fx,
         currency: str | None = None) -> tuple[dict, Decimal]:
    """折算余额: 按管理币种折算的余额表 (只读)

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param currency: 管理币种; `None` 表示按 `target_of` 取
    :return: `(余额表, 折算差额)`
    """
    return translate_balances(book, ledger, day, fx, target_of(ledger, currency))


def summary(book: Book, ledger: Ledger, day: date, fx,
            currency: str | None = None) -> dict:
    """折算汇总: 按管理币种折算的损益与存货口径 (只读)

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param currency: 管理币种
    :return: 汇总结果
    """
    target = target_of(ledger, currency)
    return consolidated_summary(book, {getattr(ledger, 'org', 'ONE'): ledger}, [], day,
                                fx=fx, presentation=target)


def balance_sheet(book: Book, ledger: Ledger, day: date, fx,
                  currency: str | None = None) -> Report:
    """折算资产负债表: 只读换算, 折算差额单列在权益

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param currency: 管理币种
    :return: 管理币种资产负债表
    """
    target = target_of(ledger, currency)
    balances, reserve = view(book, ledger, day, fx, currency)
    aggregated: dict[str, Decimal] = {}
    for (code, _sub), amount in balances.items():
        if code == 'OCI-FX':
            continue
        aggregated[code] = aggregated.get(code, Decimal('0.00')) + amount
    return _balance_sheet(book, ledger, day, balances=aggregated, oci=reserve,
                          title='资产负债表 %s (%s)' % (day, target))


def income_statement(book: Book, ledger: Ledger, year: int, month: int, fx,
                     currency: str | None = None, period=None) -> Report:
    """折算利润表: 本期与累计各用各自区间的平均汇率

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :param fx: 汇率册
    :param currency: 管理币种
    :param period: 期间; `None` 表示按年月取整月
    :return: 管理币种利润表
    """
    import calendar as _cal

    target = target_of(ledger, currency)
    if target == ledger.currency:
        return _income_statement(book, ledger, year, month, period=period)
    if period is None:
        start = date(year, month, 1)
        end = date(year, month, _cal.monthrange(year, month)[1])
    else:
        start, end = period.start, period.end
    rate = period_average_rate(fx, start, end, ledger.currency, target)
    rate_ytd = period_average_rate(fx, date(end.year, 1, 1), end, ledger.currency, target)
    report = _income_statement(book, ledger, year, month, rate=rate,
                               period=period, rate_ytd=rate_ytd)
    return Report(title='%s (%s)' % (report.title, target),
                  sections=report.sections, totals=report.totals)


def cashflow(book: Book, ledger: Ledger, year: int | None, fx,
             currency: str | None = None, period=None) -> CashFlow:
    """折算现金流量表: 流量按期间平均汇率, 期初与期末现金按各自时点汇率

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份; `period` 给了可为 `None`
    :param fx: 汇率册
    :param currency: 管理币种
    :param period: 期间
    :return: 管理币种现金流量表
    :raises ValueError: 期间与年份都没给
    """
    target = target_of(ledger, currency)
    base = build_cashflow(book, ledger, year, period=period)
    if period is None:
        if year is None:  # 期间与年份至少给一个
            raise ValueError('未给期间时必须给年份')
        start, end = date(year, 1, 1), date(year, 12, 31)
    else:
        start, end = period.start, period.end
    avg = period_average_rate(fx, start, end, ledger.currency, target)
    opening = close_rate(fx, start - timedelta(days=1), ledger.currency, target)
    closing = close_rate(fx, end, ledger.currency, target)
    operating = money(base.operating * avg)
    investing = money(base.investing * avg)
    financing = money(base.financing * avg)
    opening_cash = money(base.opening_cash * opening)
    closing_cash = money(base.closing_cash * closing)
    return CashFlow(operating=operating, investing=investing, financing=financing,
                    opening_cash=opening_cash, closing_cash=closing_cash,
                    fx_effect=money(closing_cash - opening_cash
                                    - operating - investing - financing))
