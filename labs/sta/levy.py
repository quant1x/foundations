# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""计缴: 增值税应纳税额与附加税费。

附加税费是地方政策第一次真正进账的地方 —— 同一笔增值税, 上海 2019 年按六税两费减半,
法定 7%+3%+2% 变成 3.5%+1.5%+1%, 分录金额随之不同。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List

from .contracts import Book
from .asof import ContractError
from .documents import money
from .filing import of as vat_period
from .ledger import Ledger, Line, Voucher
from .relief import Taxpayer, apply as apply_relief
from .rules import RuleBook

SURTAXES = ('surtax_city', 'surtax_edu', 'surtax_local_edu')
SUB_CITY = '应交城市维护建设税'
SUB_EDU = '应交教育费附加'
SUB_LOCAL = '应交地方教育附加'


@dataclass(frozen=True)
class VatReturn:
    output: Decimal      # 销项税额
    input: Decimal       # 进项税额(含留抵)
    payable: Decimal     # 应纳税额 = max(0, 销项 - 进项)


def vat_of(ledger: Ledger, year: int, month: int) -> VatReturn:
    """汇总增值税: 按当月凭证汇总销项与进项, 不看余额只看发生额

    结转、年结、迁移类凭证不计入。

    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :return: 销项、进项与应纳税额
    """
    output = input_tax = Decimal('0.00')
    for v in ledger.vouchers:
        if (v.date.year, v.date.month) != (year, month) or v.doc_id.startswith(('CLOSE-', 'YEAR-', 'MIGRATE-')):
            continue
        for line in v.lines:
            if '销项税额' in line.sub:
                output += -line.amount
            elif '进项税额' in line.sub:
                input_tax += line.amount
    return VatReturn(output=money(output), input=money(input_tax),
                     payable=money(max(Decimal('0.00'), output - input_tax)))


def accrue_surcharges(book: Book, rules: RuleBook, ledger: Ledger,
                      year: int, month: int, region: str | None = None,
                      taxpayer: Taxpayer | None = None) -> Voucher | None:
    """计提附加税费: 按当期地方口径计提, 无应纳税额则不生成凭证

    `taxpayer` 给出纳税人与销售额后, 起征点 / 减半 / 留抵退税扣除按 `relief.py` 的规则表叠加; 不给则按法定费率全额计提。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :param region: 地区代号
    :param taxpayer: 纳税人属性
    :return: 计提凭证; 应纳税额为零或减免后全免时为 `None`
    """
    period = vat_period(ledger, year, month)
    payable = period.payable if period else Decimal('0.00')
    if payable <= 0:
        return None
    day = date(year, month, calendar.monthrange(year, month)[1])
    era = rules.of('surcharge').era(day)
    expense, tax = era.accounts['expense'], era.accounts['tax']

    parts: List[tuple[str, Decimal, str]] = []
    sources = [era.source]
    for tax_id, sub in zip(SURTAXES, (SUB_CITY, SUB_EDU, SUB_LOCAL)):
        rate = book.tax(day, tax_id, region).rate
        applied = apply_relief(tax_id, day, payable, rate, taxpayer)
        amount = money(applied.amount)
        if amount > 0:
            parts.append((sub, amount, tax_id))
        sources += [r.source for r in applied.hits if r.source not in sources]
    if not parts:
        return None

    total = sum((a for _, a, _ in parts), Decimal('0.00'))
    lines = [Line(expense, total, '附加税费')]
    lines += [Line(tax, -amount, sub) for sub, amount, _ in parts]
    voucher = Voucher(no='计-%04d%02d' % (year, month),
                      doc_id='SURTAX-%04d%02d' % (year, month), date=day,
                      memo='计提附加税费', lines=tuple(lines),
                      source='; '.join(sources))
    ledger.post(voucher)
    return voucher


def accrue_income_tax(book: Book, rules: RuleBook, ledger: Ledger, year: int,
                      month: int) -> Voucher | None:
    """计提企业所得税: 按本年累计利润预提, 本月只补提差额

    单月看盈亏会漏掉年内亏损抵减: 前几个月盈利、后几个月亏损, 全年可能不该交税。口径是「累计利润 × 税率 − 本年已提」, 差额为负则冲回。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :return: 计提凭证; 差额为零时为 `None`
    """
    day = date(year, month, calendar.monthrange(year, month)[1])
    era = rules.of('income_tax').era(day)
    rate = rules.of('income_tax').policy.rate
    expense_account = era.accounts['expense']

    pnl = {a.code for a in ledger.coa(book, day) if a.category == '损益'}
    profit_ytd = Decimal('0.00')
    accrued = Decimal('0.00')
    for v in ledger.vouchers:
        if v.date.year != year or v.date > day:
            continue
        if v.doc_id.startswith(('CLOSE-', 'YEAR-', 'MIGRATE-', 'DEFTAX-')):
            continue
        if v.doc_id.startswith('TAX-'):
            accrued += sum((l.amount for l in v.lines if l.account == expense_account),
                           Decimal('0.00'))
            continue
        profit_ytd += sum((-l.amount for l in v.lines if l.account in pnl), Decimal('0.00'))

    target = money(profit_ytd * rate) if profit_ytd > 0 else Decimal('0.00')
    delta = money(target - accrued)
    if delta == 0:
        return None
    voucher = Voucher(no='所-%04d%02d' % (year, month), doc_id='TAX-%04d%02d' % (year, month),
                      date=day, memo='计提企业所得税(累计差额)',
                      lines=(Line(expense_account, delta, '企业所得税'),
                             Line(era.accounts['tax'], -delta, '应交企业所得税')),
                      source=era.source)
    ledger.post(voucher)
    return voucher


def accrue_stamp_duty(book: Book, rules: RuleBook, ledger: Ledger, contracts, year: int,
                      month: int, fx=None, currency: str = 'CNY') -> Voucher | None:
    """计提印花税: 按当月签订的合同计提, 无合同则不计提

    内部合同 (集团内主体之间、带 `counterparty_entity`) 不是对外书立的应税凭证, 不计印花税。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param contracts: 合同列表
    :param year: 年份
    :param month: 月份
    :param fx: 汇率册
    :param currency: 本位币
    :return: 计提凭证; 无合同或税额为零时为 `None`
    :raises ContractError: 外币合同既没录汇率也没给汇率册
    """
    era = rules.of('stamp_duty').era(date(year, month, 1))
    rate = rules.of('stamp_duty').policy.rate
    # 内部合同(集团内主体之间, 带 counterparty_entity)不是对外书立的应税凭证, 不计印花税
    signed = [c for c in contracts if (c.signed.year, c.signed.month) == (year, month)
              and not getattr(c, 'counterparty_entity', '')]
    if not signed:
        return None
    base = Decimal('0.00')
    for contract in signed:
        if contract.currency == currency:
            base += contract.amount
        elif contract.fx_rate > 0:              # 录入汇率优先
            base += money(contract.amount * contract.fx_rate)
        elif fx is not None:
            base += fx.convert(contract.amount, contract.signed, contract.currency, currency)
        else:
            raise ContractError('合同 %s 以 %s 计价, 缺少汇率' % (contract.id, contract.currency))
    total = money(base * rate)
    if total <= 0:
        return None
    day = date(year, month, calendar.monthrange(year, month)[1])
    voucher = Voucher(no='印-%04d%02d' % (year, month),
                      doc_id='STAMP-%04d%02d' % (year, month), date=day,
                      memo='计提印花税', lines=(Line(era.accounts['expense'], total, '印花税'),
                                            Line(era.accounts['tax'], -total, '应交印花税')),
                      source=era.source)
    ledger.post(voucher)
    return voucher


def rate_detail(book: Book, day: date, region: str | None = None) -> list[tuple[str, float]]:
    """列费率: 当期适用的附加税费费率, 用于核对地方口径是否生效

    :param book: 账套
    :param day: 判定日
    :param region: 地区代号
    :return: 税种与费率的对列表
    """
    return [(t, book.tax(day, t, region).rate) for t in SURTAXES]
