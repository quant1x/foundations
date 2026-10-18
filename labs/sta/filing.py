# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""增值税申报口径。

按月的销项、进项、留抵结转与已缴税额, 形成一条可申报的链条:
    期初留抵 + 本期进项 - 本期销项 -> 期末留抵(为负则是应纳税额)

留抵必须逐月结转 —— 忽略它会让"有进项无销项"的月份凭空产生应纳税额,
进而把附加税费也算错。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List

from .documents import money
from .ledger import Ledger

CLOSING_PREFIX = ('CLOSE-', 'YEAR-', 'MIGRATE-', 'SURTAX-')


@dataclass(frozen=True)
class VatPeriod:
    year: int
    month: int
    output: Decimal          # 销项税额
    input: Decimal           # 进项税额
    transfer: Decimal        # 进项税额转出
    opening_credit: Decimal  # 期初留抵
    payable: Decimal         # 本期应纳税额
    paid: Decimal            # 本期已缴
    closing_credit: Decimal  # 期末留抵
    unpaid: Decimal          # 期末未缴 = 应纳 - 已缴


def _amounts(ledger: Ledger, year: int, month: int):
    output = input_tax = paid = transfer = Decimal('0.00')
    for v in ledger.vouchers:
        if (v.date.year, v.date.month) != (year, month) or v.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in v.lines:
            if '销项税额' in line.sub:
                output += -line.amount
            elif '进项税额转出' in line.sub:      # 必须先判: 它包含"进项税额"字样
                transfer += -line.amount
            elif '进项税额' in line.sub:
                input_tax += line.amount
            elif '已交税金' in line.sub:
                paid += line.amount
    return money(output), money(input_tax), money(paid), money(transfer)


def series(ledger: Ledger, until: date) -> List[VatPeriod]:
    """从账套最早凭证所在月开始, 逐月滚到 until, 留抵一路结转。"""
    if not ledger.vouchers:
        return []
    first = min(v.date for v in ledger.vouchers)
    out: List[VatPeriod] = []
    credit = Decimal('0.00')
    year, month = first.year, first.month
    while (year, month) <= (until.year, until.month):
        output, input_tax, paid, transfer = _amounts(ledger, year, month)
        net = credit + input_tax - transfer - output
        payable = money(-net) if net < 0 else Decimal('0.00')
        credit = money(net) if net > 0 else Decimal('0.00')
        out.append(VatPeriod(year=year, month=month, output=output, input=input_tax,
                             transfer=transfer, opening_credit=Decimal('0.00'),
                             payable=payable, paid=paid, closing_credit=credit,
                             unpaid=money(payable - paid)))
        month += 1
        if month > 12:
            year, month = year + 1, 1
    # 回填期初留抵: 上一期的期末, 首期为 0
    fixed = []
    for i, p in enumerate(out):
        opening = out[i - 1].closing_credit if i else Decimal('0.00')
        fixed.append(VatPeriod(p.year, p.month, p.output, p.input, p.transfer, opening,
                               p.payable, p.paid, p.closing_credit, p.unpaid))
    return fixed


FORMAT = __import__('pathlib').Path(__file__).parent / 'data' / 'format' / 'vat_return.yaml'


def _sales_of(ledger: Ledger, year: int, month: int) -> Decimal:
    """当月主营业务收入(不含税), 用于申报表第 1 栏。"""
    total = Decimal('0.00')
    for v in ledger.vouchers:
        if (v.date.year, v.date.month) != (year, month) or v.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in v.lines:
            if '主营业务收入' in line.sub:
                total += -line.amount
    return money(total)


def vat_lines(ledger: Ledger, period: VatPeriod) -> dict:
    """按申报表口径展开各栏次, 含表内勾稽关系。"""
    deductible_total = money(period.input - period.transfer + period.opening_credit)
    actual = money(min(deductible_total, period.output))
    payable = money(period.output - actual)
    closing_credit = money(deductible_total - actual)
    opening_unpaid = Decimal('0.00')          # 简化: 欠税不清零时由调用方补
    return {
        'sales': _sales_of(ledger, period.year, period.month),
        'output': period.output,
        'input': period.input,
        'transfer': period.transfer,
        'deductible_total': deductible_total,
        'actual_deducted': actual,
        'payable': payable,
        'closing_credit': closing_credit,
        'payable_total': payable,
        'opening_unpaid': opening_unpaid,
        'closing_unpaid': money(opening_unpaid + payable - period.paid),
        'paid': period.paid,
    }


def render(ledger: Ledger, period: VatPeriod) -> str:
    import yaml as _yaml
    spec = _yaml.safe_load(FORMAT.read_text(encoding='utf-8'))['lines']
    values = vat_lines(ledger, period)
    out = ['增值税纳税申报表(一般纳税人) %d-%02d' % (period.year, period.month),
           '| 栏次 | 项目 | 金额 |', '| --- | --- | --- |']
    for item in spec:
        out.append('| %s | %s | %s |' % (item['line'], item['label'], values[item['key']]))
    return chr(10).join(out)


def of(ledger: Ledger, year: int, month: int) -> VatPeriod | None:
    day = date(year, month, calendar.monthrange(year, month)[1])
    for p in series(ledger, day):
        if (p.year, p.month) == (year, month):
            return p
    return None


def main() -> int:
    from .contracts import Book
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE, Importer
    from .ledger import Ledger as L
    from .rules import RuleBook

    book, ledger = Book.load(), L()
    Importer(book, RuleBook.load(), ledger, flows=load_flows()).import_batch(load_documents(FIXTURE))
    print('%-8s %10s %10s %10s %10s %10s %10s' %
          ('期间', '销项', '进项', '期初留抵', '应纳税额', '已缴', '期末留抵'))
    for p in series(ledger, max(v.date for v in ledger.vouchers)):
        if p.output or p.input or p.payable or p.paid:
            print('%-8s %10s %10s %10s %10s %10s %10s' %
                  ('%d-%02d' % (p.year, p.month), p.output, p.input, p.opening_credit,
                   p.payable, p.paid, p.closing_credit))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
