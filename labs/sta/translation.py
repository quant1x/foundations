# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""合并报表折算。

不同记账本位币的主体合并前, 先把各自报表折成集团列报币种:

- 资产、负债: 期末汇率;
- 实收资本、资本公积: 历史汇率(该科目最早凭证日);
- 盈余公积、未分配利润: 按**各期平均汇率逐年累计**(利润、提取与分配都发生在当年,
  用当年平均汇率近似发生日汇率)——CAS 19 第十三条要求未分配利润由折算后的利润表累加而来,
  不是拿期末余额乘期末汇率;
- 损益(仅合并利润表口径): 期间平均汇率;
- 折算差额: 其他综合收益—外币报表折算差额, **只在合并工作底稿里列示, 不回写账簿**。

盈余公积与未分配利润的逐年累计要求账上留有各年凭证; 期初余额导入那一笔(`doc_id` 以
`OPENING` 开头)是以前年度累计的结转, 没有逐年发生日汇率, 按**结转日的即期汇率**折,
不用建账当年的平均汇率。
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
    """取期末汇率: 原币对本位币在某日的比率

    :param fx: 汇率册
    :param day: 取价日
    :param source: 原币
    :param target: 目标币
    :return: 汇率; 原币与目标币相同时为 1
    """
    if source == target:
        return Decimal(1)
    return fx.official_rate(day, source) / fx.official_rate(day, target)


def average_rate(fx, year: int, month: int, source: str, target: str) -> Decimal:
    """取期间平均汇率: 某月各月末汇率的算术平均

    :param fx: 汇率册
    :param year: 年份
    :param month: 月份
    :param source: 原币
    :param target: 目标币
    :return: 平均汇率; 原币与目标币相同时为 1
    """
    if source == target:
        return Decimal(1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return period_average_rate(fx, date(year, 1, 1), end, source, target)


def period_average_rate(fx, start: date, end: date, source: str, target: str) -> Decimal:
    """取期间平均汇率: 区间内各月末即期的算术平均, 末月按期间结束日取

    :param fx: 汇率册
    :param start: 期间起始日
    :param end: 期间结束日
    :param source: 原币
    :param target: 目标币
    :return: 平均汇率; 原币与目标币相同时为 1
    """
    if source == target:
        return Decimal(1)
    total, months = Decimal(0), 0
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
    """取资本投入日: 该科目最早一笔凭证的日期, 即历史汇率的取价日

    :param ledger: 账簿
    :param code: 科目编码
    :return: 最早凭证日; 该科目没有凭证时为 `None`
    """
    days = [v.date for v in ledger.vouchers if any(l.account == code for l in v.lines)]
    return min(days) if days else None


# 走历史汇率的权益项目(投入资本那一类); 其余由利润派生出来的权益按各期平均汇率累计
HISTORICAL = (CAPITAL, '资本公积')
# 由利润派生、按各期平均汇率逐年累计的权益项目
ACCUMULATED = ('盈余公积', '未分配利润', '本年利润', '利润分配')


def _accumulated_translation(ledger: Ledger, account: str, day: date, fx,
                             source: str, target: str) -> Decimal:
    """折算利润派生权益: 各年发生额 × 该年平均汇率, 逐年累加

    期初余额导入那笔 (凭证的 `doc_id` 以 `OPENING` 开头) 是以前年度累计的结转, 没有逐年发生日汇率, 按结转日的即期汇率折。

    :param ledger: 账簿
    :param account: 科目编码
    :param day: 截止日
    :param fx: 汇率册
    :param source: 原币
    :param target: 目标币
    :return: 折算后的余额, 贷方为正
    """
    years = sorted({voucher.date.year for voucher in ledger.vouchers
                    if any(line.account == account for line in voucher.lines)})
    total = Decimal('0.00')
    for year in years:
        start, end = date(year, 1, 1), min(date(year, 12, 31), day)
        if start > day:
            continue
        average = period_average_rate(fx, start, end, source, target)
        for voucher in ledger.vouchers:
            if not start <= voucher.date <= end:
                continue
            moved = -sum((line.amount for line in voucher.lines
                          if line.account == account), Decimal('0.00'))
            if not moved:
                continue
            rate = (close_rate(fx, voucher.date, source, target)
                    if voucher.doc_id.startswith('OPENING') else average)
            total += moved * rate
    return total


def translate_balances(book: Book, ledger: Ledger, day: date, fx,
                       target: str = 'CNY',
                       rate_day: date | None = None) -> tuple[dict, Decimal]:
    """折算余额表: 把一本账的余额折成目标币

    权益分三类折: 实收资本与资本公积走历史汇率, 盈余公积与未分配利润按各期平均汇率逐年累计, 其余科目一律期末汇率; 差额全部进折算差额, 不平由 OCI 承接。`rate_day` 只给合并成分归属用: 把取得日的余额按当期汇率再折一次, 让「取得日净资产在取得日汇率与当期汇率之间的差」显形。

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param target: 目标币
    :param rate_day: 取价日; `None` 表示用 `day`
    :return: `(余额表, 折算差额余额)`, 借方为正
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
        if account and account.category == '所有者权益':
            if account.name in HISTORICAL:
                since = capital_date(ledger, code)
                if since:
                    rate = close_rate(fx, since, source, target)
            elif account.name in ACCUMULATED and rate_day is None:
                # 余额表是借方为正, 累计函数按贷方为正算, 存回去要换号
                out[(code, sub)] = money(-_accumulated_translation(
                    ledger, code, day, fx, source, target))
                continue
        out[(code, sub)] = money(amount * rate)

    residual = money(sum(out.values(), Decimal('0.00')))
    if residual != 0:
        out[OCI_FX] = -residual
    return out, -residual


def translation_reserve(book: Book, ledger: Ledger, day: date, fx,
                        target: str = 'CNY') -> Decimal:
    """取累计折算差额: 截至某日的累计外币报表折算差额, 权益口径 (贷方为正)

    处置境外经营时要整笔转入当期损益 (IAS 21.48), 转出的正是截至处置日的累计数, 不是当期新增数。

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param target: 目标币
    :return: 累计折算差额
    """
    return -translate_balances(book, ledger, day, fx, target)[1]
