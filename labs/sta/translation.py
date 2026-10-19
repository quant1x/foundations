# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""合并报表折算。

不同记账本位币的主体合并前, 先把各自报表折成集团列报币种:

- 资产、负债: 期末汇率;
- 实收资本: 历史汇率(该科目最早凭证日);
- 损益(仅合并利润表口径): 期间平均汇率;
- 折算差额: 其他综合收益—外币报表折算差额, **只在合并工作底稿里列示, 不回写账簿**。

口径说明: 教材做法是留存收益按累积历史汇率折算; 本实现把留存收益并入期末汇率,
折算差额因此主要反映"实收资本的历史汇率 vs 期末汇率"。差异口径统一、可勾稽,
但不逐条对标 CAS 19 —— 见 DESIGN 待办。
"""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

from .contracts import Book
from .documents import money
from .ledger import Ledger

OCI_FX = ('OCI-FX', '')          # 合成科目: 外币报表折算差额(借方为正, 贷方为负)
CAPITAL = '实收资本'


def close_rate(fx, day: date, source: str, target: str) -> Decimal:
    if source == target:
        return Decimal('1')
    return fx.official_rate(day, source) / fx.official_rate(day, target)


def average_rate(fx, year: int, month: int, source: str, target: str) -> Decimal:
    """期间平均汇率: 取各月末汇率的算术平均。"""
    if source == target:
        return Decimal('1')
    end = date(year, month, calendar.monthrange(year, month)[1])
    return period_average_rate(fx, date(year, 1, 1), end, source, target)


def period_average_rate(fx, start: date, end: date, source: str, target: str) -> Decimal:
    """任意期间的平均汇率: 区间内各月末即期的算术平均, 末月按期间结束日取。"""
    if source == target:
        return Decimal('1')
    total, months = Decimal('0'), 0
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        day = date(year, month, calendar.monthrange(year, month)[1])
        if (year, month) == (end.year, end.month) and day > end:
            day = end
        total += close_rate(fx, day, source, target)
        months += 1
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return total / Decimal(months)


def capital_date(ledger: Ledger, code: str) -> date | None:
    days = [v.date for v in ledger.vouchers if any(l.account == code for l in v.lines)]
    return min(days) if days else None


def translate_balances(book: Book, ledger: Ledger, day: date, fx,
                       target: str = 'CNY',
                       rate_day: date | None = None) -> tuple[dict, Decimal]:
    """把一本账的余额表折成 target 货币; 返回 (余额表, 折算差额余额, 借方为正)。

    `rate_day` 只给合并成分归属用: 把**取得日**的余额按**当期**汇率再折一次, 好让
    "取得日净资产在取得日汇率与当期汇率之间的差"显形(它归 OCI, 不是合并价差)。
    """
    source = getattr(ledger, 'currency', 'CNY')
    balances = ledger.trial_balance(day)
    if source == target:
        return dict(balances), Decimal('0.00')

    accounts = {a.code: a for a in ledger.coa(book, day)}
    closing = close_rate(fx, rate_day or day, source, target)
    out = {}
    for (code, sub), amount in balances.items():
        account = accounts.get(code)
        rate = closing
        if account and account.category == '所有者权益' and account.name == CAPITAL:
            since = capital_date(ledger, code)
            if since:
                rate = close_rate(fx, since, source, target)
        out[(code, sub)] = money(amount * rate)

    residual = money(sum(out.values(), Decimal('0.00')))
    if residual != 0:
        out[OCI_FX] = -residual
    return out, -residual


def translation_reserve(book: Book, ledger: Ledger, day: date, fx,
                        target: str = 'CNY') -> Decimal:
    """截至 day 的累计外币报表折算差额, 权益口径(贷方为正)。

    处置境外经营时这一笔要从其他综合收益转入当期损益(IAS 21.48), 转出的正是
    截至处置日的累计数, 不是当期新增数 —— 所以取累计余额, 不取期间增量。
    """
    return -translate_balances(book, ledger, day, fx, target)[1]
