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
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import List

from mpr.yaml import loads

from .asof import ContractError, Span, parse_span, resolve_dated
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
    start: date | None = None   # 申报区间起点; None 表示整月
    end: date | None = None     # 申报区间终点


def _amounts_span(ledger: Ledger, start: date, end: date):
    """汇总区间: 区间内的销项、进项、已缴与进项转出

    结转、年结、迁移与附加税费类凭证不计入。

    :param ledger: 账簿
    :param start: 区间起点
    :param end: 区间终点
    :return: `(销项, 进项, 已缴, 进项转出)`
    """
    output = input_tax = paid = transfer = Decimal('0.00')
    for v in ledger.vouchers:
        if not (start <= v.date <= end) or v.doc_id.startswith(CLOSING_PREFIX):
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


def _amounts(ledger: Ledger, year: int, month: int):
    """汇总整月: 按自然月取 `_amounts_span`

    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :return: `(销项, 进项, 已缴, 进项转出)`
    """
    return _amounts_span(ledger, date(year, month, 1),
                         date(year, month, calendar.monthrange(year, month)[1]))


def series(ledger: Ledger, until: date) -> List[VatPeriod]:
    """逐月滚: 从账套最早凭证所在月滚到 `until`, 留抵一路结转

    :param ledger: 账簿
    :param until: 截止日
    :return: 各月申报口径; 没有凭证时为空列表
    """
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


FORMAT = __import__('pathlib').Path(__file__).parent / 'spec' / 'tax' / 'format' / 'vat_return.yaml'
SMALL_POLICY = Path(__file__).parent / 'spec' / 'tax' / 'vat_small.yaml'


def _credit_before(ledger: Ledger, start: date) -> Decimal:
    """取期初留抵: 区间开始日前一日的期末留抵

    :param ledger: 账簿
    :param start: 区间起点
    :return: 期初留抵
    """
    prior = series(ledger, start - timedelta(days=1))
    return prior[-1].closing_credit if prior else Decimal('0.00')


def span(ledger: Ledger, start: date, end: date) -> VatPeriod:
    """取区间口径: 任意申报区间的销项、进项、转出与已缴

    期初留抵取区间开始日前一日。留抵本身是线性的, 季度应纳税额与三个月应纳额相加等价; 真正的差别在免征判定 —— 小规模按季度销售额整体判断, 不是逐月判断后相加。

    :param ledger: 账簿
    :param start: 区间起点
    :param end: 区间终点
    :return: 该区间的申报口径
    """
    output, input_tax, paid, transfer = _amounts_span(ledger, start, end)
    opening = _credit_before(ledger, start)
    net = opening + input_tax - transfer - output
    payable = money(-net) if net < 0 else Decimal('0.00')
    credit = money(net) if net > 0 else Decimal('0.00')
    return VatPeriod(end.year, end.month, output, input_tax, transfer, opening,
                     payable, paid, credit, money(payable - paid), start, end)


def quarter(ledger: Ledger, year: int, q: int) -> VatPeriod:
    """取季度口径: 某年第几季度的申报口径

    :param ledger: 账簿
    :param year: 年份
    :param q: 季度, 取 1-4
    :return: 该季度的申报口径
    :raises ValueError: 季度不在 1-4
    """
    if not 1 <= q <= 4:
        raise ValueError('季度取值应为 1-4: %s' % q)
    start = date(year, 3 * (q - 1) + 1, 1)
    month = 3 * q
    end = date(year, month, calendar.monthrange(year, month)[1])
    return span(ledger, start, end)


@dataclass(frozen=True)
class SmallScalePolicy:
    """小规模纳税人优惠: 免征额与征收率, 按生效区间版本化。"""
    span: Span
    monthly_exempt: Decimal
    quarterly_exempt: Decimal
    levy_rate: Decimal
    reduced_rate: Decimal
    source: str


def small_scale_policy(day: date) -> SmallScalePolicy:
    """取优惠政策: 某日生效的小规模纳税人免征额与征收率

    :param day: 判定日
    :return: 该日生效的政策
    :raises ContractError: 该日无生效政策
    """
    raw = loads(SMALL_POLICY.read_text(encoding='utf-8')).value or []
    rows = [SmallScalePolicy(
        span=parse_span(item.get('effective'), 'vat_small'),
        monthly_exempt=money(item['monthly_exempt']),
        quarterly_exempt=money(item['quarterly_exempt']),
        levy_rate=Decimal(str(item['levy_rate'])),
        reduced_rate=Decimal(str(item['reduced_rate'])),
        source=str(item.get('source', ''))) for item in raw]
    return resolve_dated(rows, day, '小规模增值税政策')


def small_scale_exempt(day: date, sales: Decimal, quarterly: bool = True) -> bool:
    """判免征: 销售额是否落在免征额内

    区间外无优惠政策, 一律不豁免 (返回 `False`, 不抛错)。

    :param day: 判定日
    :param sales: 销售额
    :param quarterly: 为真按季度免征额判, 否则按月
    :return: 落在免征额内为 `True`
    """
    try:
        policy = small_scale_policy(day)
    except ContractError:
        return False
    limit = policy.quarterly_exempt if quarterly else policy.monthly_exempt
    return money(sales) <= limit


def _sales_of(ledger: Ledger, start: date, end: date) -> Decimal:
    """取销售额: 区间内主营业务收入 (不含税), 用于申报表第 1 栏

    :param ledger: 账簿
    :param start: 区间起点
    :param end: 区间终点
    :return: 销售额
    """
    total = Decimal('0.00')
    for v in ledger.vouchers:
        if not (start <= v.date <= end) or v.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in v.lines:
            if '主营业务收入' in line.sub:
                total += -line.amount
    return money(total)


def vat_lines(ledger: Ledger, period: VatPeriod) -> dict:
    """展开栏次: 按申报表口径展开各栏, 含表内勾稽关系

    :param ledger: 账簿
    :param period: 申报区间
    :return: 栏次键到金额的字典
    """
    start = period.start or date(period.year, period.month, 1)
    end = period.end or date(period.year, period.month,
                             calendar.monthrange(period.year, period.month)[1])
    deductible_total = money(period.input - period.transfer + period.opening_credit)
    actual = money(min(deductible_total, period.output))
    payable = money(period.output - actual)
    closing_credit = money(deductible_total - actual)
    opening_unpaid = Decimal('0.00')          # 简化: 欠税不清零时由调用方补
    return {
        'sales': _sales_of(ledger, start, end),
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
    """渲染申报表: 按格式文件逐栏输出 Markdown

    :param ledger: 账簿
    :param period: 申报区间
    :return: 申报表文本
    """
    from mpr.yaml import loads
    spec = loads(FORMAT.read_text(encoding='utf-8')).value['lines']
    values = vat_lines(ledger, period)
    label = ('%s~%s' % (period.start, period.end) if period.start
             else '%d-%02d' % (period.year, period.month))
    out = ['增值税纳税申报表(一般纳税人) %s' % label,
           '| 栏次 | 项目 | 金额 |', '| --- | --- | --- |']
    for item in spec:
        out.append('| %s | %s | %s |' % (item['line'], item['label'], values[item['key']]))
    return chr(10).join(out)


def of(ledger: Ledger, year: int, month: int) -> VatPeriod | None:
    """取单月口径: 早于账套首张凭证的月份返回 `None`

    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :return: 该月的申报口径; 早于首张凭证或无凭证时为 `None`
    """
    if not ledger.vouchers:
        return None
    first = min(v.date for v in ledger.vouchers)
    if (year, month) < (first.year, first.month):
        return None
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return span(ledger, start, end)


def main() -> int:
    """跑一遍: 导入示例批次并逐月打印申报口径

    :return: 退出码
    """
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
