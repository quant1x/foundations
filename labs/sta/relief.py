# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""税费减免与起征点: 规则表 + 适用判定。

**为什么单独一层**: 起征点(销售额门槛)、减半、抵免、留抵退税扣除都属于"纳税人与期间"层面的
条件, 不是税率本身。把它们塞进 TaxRate 会把"法定 2%"和"你这一户这月免不免"混成一个数,
既无法追溯, 也没法在报表上解释。

结构: `data/tax/reliefs.yaml` 每条 = 税种集合 + 纳税人条件 + 起征点 + 处理方式 + 期间 + 出处。
`apply()` 按 exempt → base_deduct → halve → credit 的顺序叠加, 返回明细供凭证备注与断言核对。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml

from .asof import ContractError, as_date

RELIEF_PATH = Path(__file__).parent / 'data' / 'tax' / 'reliefs.yaml'


@dataclass(frozen=True)
class Taxpayer:
    """计税主体属性: 决定能不能享受小规模/小微/个体的减免。"""
    kind: str = 'general'          # general 一般纳税人 / small_scale 小规模
    small_profit: bool = False     # 小型微利企业
    individual: bool = False       # 个体工商户
    monthly_sales: Decimal = Decimal('0.00')
    quarterly_sales: Decimal = Decimal('0.00')
    vat_refund: Decimal = Decimal('0.00')   # 本期收到的留抵退税额


@dataclass(frozen=True)
class Relief:
    id: str
    taxes: tuple
    action: str                    # exempt / halve / credit / base_deduct
    span_from: date
    source: str
    taxpayer: tuple = ()
    sales_max: Decimal | None = None
    threshold_period: str = 'month'
    value: float = 0.0
    verified: bool = True
    note: str = ''


def load(path: Path = RELIEF_PATH) -> list:
    rows = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    out = []
    for i, row in enumerate(rows):
        where = 'reliefs[%d]' % i
        action = row.get('action')
        if action not in ('exempt', 'halve', 'credit', 'base_deduct'):
            raise ContractError('%s: 未知 action %s' % (where, action))
        threshold = row.get('threshold') or {}
        out.append(Relief(
            id=row['id'], taxes=tuple(row.get('taxes') or ()), action=action,
            span_from=as_date(row['effective']['from']),
            source=row.get('source', ''),
            taxpayer=tuple(row.get('taxpayer') or ()),
            sales_max=(Decimal(str(threshold['sales_max'])) if threshold.get('sales_max') else None),
            threshold_period=threshold.get('period', 'month'),
            value=float(row.get('value') or 0.0),
            verified=bool(row.get('verified', True)),
            note=row.get('note', '')))
    return out


def _matches(relief: Relief, tax: str, day: date, who: Taxpayer) -> bool:
    if day < relief.span_from or (relief.taxes and tax not in relief.taxes):
        return False
    if relief.taxpayer:
        allowed = set(relief.taxpayer)
        if not ({who.kind} & allowed
                or ('small_profit' in allowed and who.small_profit)
                or ('individual' in allowed and who.individual)):
            return False
    if relief.sales_max is not None:
        sales = who.quarterly_sales if relief.threshold_period == 'quarter' else who.monthly_sales
        if sales > relief.sales_max:
            return False
    return True


@dataclass
class Applied:
    """一次计提的减免结果: 基数扣减、税率、命中的规则(可追溯)。"""
    tax: str
    base: Decimal
    rate: float
    hits: list = field(default_factory=list)

    @property
    def amount(self) -> Decimal:
        # 不在这里舍入: 统一交给 documents.money()(ROUND_HALF_UP), 否则会二次舍入差 1 分
        return self.base * Decimal(str(self.rate))


def apply(tax: str, day: date, base: Decimal, rate: float, who: Taxpayer | None,
          rules: list | None = None) -> Applied:
    """把减免叠到"税种 + 期间 + 纳税人 + 基数"上, 返回可解释的结果。"""
    result = Applied(tax=tax, base=base, rate=rate)
    if who is None:
        return result
    for relief in (rules if rules is not None else load()):
        if not _matches(relief, tax, day, who):
            continue
        if relief.action == 'base_deduct':
            # 留抵退税: 从计税依据里扣除退还的增值税
            result.base = max(Decimal('0.00'), result.base - who.vat_refund)
            result.hits.append(relief)
        elif relief.action == 'exempt':
            result.rate = 0.0
            result.hits.append(relief)
        elif relief.action == 'halve':
            result.rate = result.rate / 2
            result.hits.append(relief)
        elif relief.action == 'credit':
            # 抵免按"应纳税额 × 比例"在缴纳环节抵, 不改变费率; 这里只登记命中
            result.hits.append(relief)
    return result
