# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""外币折算与期末重估。

- 交易日: 外币金额 × 当日即期汇率 = 记账本位币金额;
- 期末: 外币货币性项目按期末汇率重估, 差额计入财务费用—汇兑差额;
- 重估只改本位币金额, 不改原币余额 —— 原币是事实, 本位币是折算结果。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List

import yaml

from .asof import ContractError, Span, parse_span, resolve_dated
from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher
from .rules import RuleBook

FX_DIR = Path(__file__).parent / 'data' / 'fx'


@dataclass(frozen=True)
class FxRate:
    span: Span
    rate: Decimal
    source: str


class FxBook:
    def __init__(self, rates: List[FxRate]):
        self.rates = rates

    @classmethod
    def load(cls, path: Path = FX_DIR / 'rates.yaml') -> 'FxBook':
        raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
        rates = []
        for i, item in enumerate(raw.get('rates') or []):
            rates.append(FxRate(span=parse_span(item.get('effective'), 'fx[%d]' % i),
                                rate=Decimal(str(item['rate'])),
                                source=str(item.get('source', ''))))
        if not rates:
            raise ContractError('汇率表为空')
        return cls(rates)

    def rate(self, day: date) -> Decimal:
        return resolve_dated(self.rates, day, '即期汇率').rate

    def to_cny(self, amount: Decimal, day: date) -> Decimal:
        return money(amount * self.rate(day))


def revalue(book: Book, rules: RuleBook, ledger: Ledger, fx: FxBook,
            year: int, month: int) -> Voucher | None:
    """期末重估外币货币性项目; 无头寸或差额为零则不生成凭证。"""
    positions = getattr(ledger, 'fx_positions', {})
    if not positions:
        return None
    day = date(year, month, calendar.monthrange(year, month)[1])
    rate = fx.rate(day)
    era = rules.of('fx_receipt').era(day)
    bank, expense = era.accounts['bank'], era.accounts['expense']

    total_diff = Decimal('0.00')
    lines: List[Line] = []
    for (account, currency), (fx_amount, cny_amount, since) in list(positions.items()):
        if since and day < since:
            continue                      # 头寸尚未形成, 不重估
        target = money(fx_amount * rate)
        diff = target - cny_amount
        if diff == 0:
            continue
        total_diff += diff
        lines.append(Line(bank if account == bank else account, diff, '汇兑差额'))
        positions[(account, currency)] = (fx_amount, target, since)
    if not lines:
        return None
    lines.append(Line(expense, -total_diff, '汇兑差额'))
    voucher = Voucher(no='汇-%04d%02d' % (year, month), doc_id='FX-%04d%02d' % (year, month),
                      date=day, memo='期末汇兑差额调整', lines=tuple(lines),
                      source='企业会计准则第19号——外币折算')
    ledger.post(voucher)
    return voucher
