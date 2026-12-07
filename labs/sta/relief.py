# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""税费减免与起征点: 规则表 + 适用判定。

**为什么单独一层**: 起征点(销售额门槛)、减半、抵免、留抵退税扣除都属于"纳税人与期间"层面的
条件, 不是税率本身。把它们塞进 TaxRate 会把"法定 2%"和"你这一户这月免不免"混成一个数,
既无法追溯, 也没法在报表上解释。

结构: `spec/tax/reliefs.yaml` 每条 = 税种集合 + 纳税人条件 + 起征点 + 处理方式 + 期间 + 出处。
`apply()` 按 exempt → base_deduct → halve → credit 的顺序叠加, 返回明细供凭证备注与断言核对。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from mpr.yaml import loads

from .asof import ContractError, as_date

RELIEF_PATH = Path(__file__).parent / 'spec' / 'tax' / 'reliefs.yaml'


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
    """读规则表: 从 `reliefs.yaml` 读减免条目

    :param path: 规则表路径
    :return: 减免规则列表
    :raises ContractError: 处理方式不在 `exempt` / `halve` / `credit` / `base_deduct` 之内
    """
    rows = loads(Path(path).read_text(encoding='utf-8')).value or []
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
    """判命中: 规则是否适用于该税种、该日与该纳税人

    条件为三项: 生效日与税种集合、纳税人属性、起征点 (按月或按季销售额)。

    :param relief: 减免规则
    :param tax: 税种
    :param day: 判定日
    :param who: 纳税人属性
    :return: 全部条件都满足为 `True`
    """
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
        """应纳税额: 基数乘税率, 不在这里舍入

        :return: 未舍入的税额
        """
        return self.base * Decimal(str(self.rate))


def apply(tax: str, day: date, base: Decimal, rate: float, who: Taxpayer | None,
          rules: list | None = None) -> Applied:
    """叠加减免: 把豁免、基数扣减、减半、抵免依次叠到「税种 + 期间 + 纳税人 + 基数」上

    顺序固定为 exempt → base_deduct → halve → credit; 命中的规则全记进 `hits`, 供凭证备注与断言核对。

    :param tax: 税种
    :param day: 判定日
    :param base: 计税基数
    :param rate: 法定税率
    :param who: 纳税人属性; `None` 表示不适用任何减免
    :param rules: 规则集; `None` 表示现读规则表
    :return: 叠加后的结果
    """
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
