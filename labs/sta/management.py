# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""业务/运营口径报表。

会计主体只有一本账簿, 按注册地法定货币记账(财税合规); 内部管理报表可以另约一种货币。
本模块只做"读时折算", **不写回账簿** —— 法定货币的账永远是那本账。
"""

from __future__ import annotations

from datetime import date

from .contracts import Book
from .ledger import Ledger
from .multi import consolidated_summary
from .translation import translate_balances


def target_of(ledger: Ledger, currency: str | None = None) -> str:
    return currency or getattr(ledger, 'management_currency', '') or ledger.currency


def view(book: Book, ledger: Ledger, day: date, fx,
         currency: str | None = None) -> tuple[dict, 'Decimal']:
    """按管理货币折算的余额表(只读); 返回 (余额表, 折算差额)。"""
    return translate_balances(book, ledger, day, fx, target_of(ledger, currency))


def summary(book: Book, ledger: Ledger, day: date, fx,
            currency: str | None = None) -> dict:
    """按管理货币折算的损益/存货口径(只读)。"""
    target = target_of(ledger, currency)
    return consolidated_summary(book, {getattr(ledger, 'org', 'ONE'): ledger}, [], day,
                                fx=fx, presentation=target)
