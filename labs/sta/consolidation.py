# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""合并口径的报表主体。

合并报表是"给谁看"决定的: 同一组会计主体, 给加纳管理层看用 GHS, 给中国集团看用 CNY。
所以**列报币种属于合并口径(报表主体), 不属于会计主体** —— 会计主体只持有记账本位币。

`secondary_currency` 用于双币列示: 主币之外再给一套折算数(通常是集团本位币)。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Sequence

import yaml

from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated, consolidated_summary
from .ownership import (GroupOwnership, acquisition_edges, effective_stakes,
                        investment_in_children, load_ownership)

CONSOLIDATIONS_PATH = Path(__file__).parent / 'data' / 'consolidations.yaml'


@dataclass(frozen=True)
class Consolidation:
    id: str
    name: str
    presentation_currency: str
    secondary_currency: str | None
    members: tuple[str, ...]


def load_consolidations(path: Path = CONSOLIDATIONS_PATH) -> List[Consolidation]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    return [Consolidation(id=str(r['id']), name=str(r['name']),
                          presentation_currency=str(r['presentation_currency']),
                          secondary_currency=(str(r['secondary_currency'])
                                              if r.get('secondary_currency') else None),
                          members=tuple(str(x) for x in (r.get('members') or ())))
            for r in raw]


def members_missing(spec: Consolidation, entity_ids) -> List[str]:
    """合并范围里在本账套中不存在的主体; 空列表表示范围可用。

    虚拟合并(成员在别的系统里)不能靠"过滤后为空"糊过去 —— 调用方要么补齐账套,
    要么显式报错, 否则会出一张全是零的合并报表。
    """
    known = set(entity_ids)
    return [member for member in spec.members if member not in known]


def dual(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
         spec: Consolidation) -> dict:
    """按合并口径出两套合并试算: 列报币种 + 可选的第二币种。"""
    primary = consolidated(ledgers, book=book, day=day, fx=fx,
                           target=spec.presentation_currency)
    secondary = (consolidated(ledgers, book=book, day=day, fx=fx,
                              target=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'id': spec.id, 'name': spec.name,
            'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}


def dual_summary(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
                 spec: Consolidation) -> dict:
    primary = consolidated_summary(book, ledgers, docs, day, fx=fx,
                                   presentation=spec.presentation_currency)
    secondary = (consolidated_summary(book, ledgers, docs, day, fx=fx,
                                      presentation=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}


def allocate(book: Book, ledgers: dict, spec: Consolidation, day: date,
             fx=None, ownership: GroupOwnership | None = None,
             period=None, currency: str | None = None) -> dict:
    """按股权图拆"归母/少数股东": 全额并表, 再按有效持股分配损益与权益。

    根节点有账簿时, 自身余额一并纳入, 并扣除它对子公司的长期股权投资;
    根节点是虚拟节点时, 没有自身余额与投资可扣 —— 两者用同一个公式:
        合并权益 = Σ成员权益 − Σ母公司投资
        少数股东权益 = Σ(成员权益 × 少数股东比例)
        归母权益 = 合并权益 − 少数股东权益
    """
    from .statements import balance_sheet, income_statement

    groups = ({ownership.group: ownership} if ownership is not None
              else load_ownership())
    group: GroupOwnership | None = groups.get(spec.id)
    if group is None:
        raise ValueError('合并口径 %s 没有股权图' % spec.id)
    if acquisition_edges(group, day):
        raise ValueError('合并口径 %s 含购买法边, 商誉与 PPA 调整尚未接入' % spec.id)
    missing = members_missing(spec, ledgers)
    if missing:
        raise ValueError('合并口径 %s 的成员 %s 不在本账套'
                         % (spec.id, ', '.join(missing)))

    target = currency or spec.presentation_currency
    stakes = effective_stakes(group, day)
    participants = {}
    for member in spec.members:
        if member == group.root:
            continue
        stake = stakes.get(member, Decimal('0.00'))
        if stake <= 0:
            raise ValueError('%s 在股权图中没有有效持股路径' % member)
        participants[member] = stake
    if group.root in ledgers:
        participants[group.root] = Decimal('1')

    profit = period_profit = equity = Decimal('0.00')
    parent_profit = nci_profit = nci_equity = Decimal('0.00')
    parent_period = nci_period = Decimal('0.00')
    rows = {}
    for entity_id, stake in participants.items():
        ledger = ledgers[entity_id]
        income = income_statement(book, ledger, day.year, day.month,
                                  target, fx, period=period)
        income_totals = dict((r.label, r.amount) for r in income.totals)
        member_profit = income_totals['净利润(本年累计)']
        member_period = income_totals['净利润(本期)']
        sheet = balance_sheet(book, ledger, day, target, fx)
        member_equity = dict((r.label, r.amount) for r in sheet.totals)['所有者权益合计']
        profit += member_profit
        period_profit += member_period
        equity += member_equity
        parent_profit += member_profit * stake
        nci_profit += member_profit * (Decimal('1') - stake)
        parent_period += member_period * stake
        nci_period += member_period * (Decimal('1') - stake)
        nci_equity += member_equity * (Decimal('1') - stake)
        rows[entity_id] = {'stake': stake, 'profit': member_profit,
                           'equity': member_equity}

    investment = investment_in_children(group, day, set(participants))
    total_equity = money(equity - investment)
    nci_equity = money(nci_equity)
    parent_profit = money(parent_profit)
    nci_profit = money(profit - parent_profit)
    parent_period = money(parent_period)
    nci_period = money(period_profit - parent_period)
    return {
        'group': spec.id, 'root': group.root, 'as_of': day.isoformat(),
        'currency': target,
        'participants': rows,
        'profit': {'total': money(profit), 'parent': parent_profit, 'nci': nci_profit},
        'profit_period': {'total': money(period_profit), 'parent': parent_period,
                          'nci': nci_period},
        'equity': {'investment': money(investment), 'total': total_equity,
                   'parent': money(total_equity - nci_equity), 'nci': nci_equity},
    }
