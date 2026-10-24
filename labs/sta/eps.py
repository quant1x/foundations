# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每股收益(CAS 34): 归母净利润 ÷ 发行在外普通股加权平均数。

只有**发行在外普通股**的企业才列报 —— 有限责任公司没有"每股", 一律不适用, 不用
实收资本除以面值去凑。股数变化按"变更后的累计股数"登记, 加权平均按天数(月内变更
不会把整月都算成新老两个数之一); 稀释性潜在普通股在契约里给加权股数, 没给就与基本
每股收益相同。

分母只认股数; 分子用**归属于母公司普通股股东**的净利润, 少数股东损益不参与。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, Tuple

import yaml

from .asof import ContractError, as_date
from .documents import money

SHARES_PATH = Path(__file__).parent / 'spec' / 'report' / 'shares.yaml'


@dataclass(frozen=True)
class ShareChange:
    day: date
    shares: Decimal          # 变更**之后**的累计股数, 不是增量


@dataclass(frozen=True)
class ShareRegister:
    entity: str
    par_value: Decimal
    changes: Tuple[ShareChange, ...]
    dilutive: Decimal = Decimal('0.00')     # 稀释性潜在普通股的加权股数


def load_shares(path: Path = SHARES_PATH) -> Dict[str, ShareRegister]:
    """读股本登记簿; 同一主体只能有一条, 变更日必须递增。"""
    source = Path(path)
    if not source.exists():
        return {}
    raw = yaml.safe_load(source.read_text(encoding='utf-8')) or []
    out: Dict[str, ShareRegister] = {}
    for i, item in enumerate(raw):
        where = '%s[%d]' % (source.name, i)
        entity = str(item.get('entity', ''))
        if not entity:
            raise ContractError('%s: 缺少 entity' % where)
        if entity in out:
            raise ContractError('%s: %s 的股本登记重复' % (where, entity))
        changes = []
        for j, row in enumerate(item.get('changes') or ()):
            day = as_date(row['date'])
            shares = money(row['shares'])
            if shares < 0:
                raise ContractError('%s.changes[%d]: 股数不得为负' % (where, j))
            if changes and day <= changes[-1].day:
                raise ContractError('%s.changes[%d]: 变更日必须递增' % (where, j))
            changes.append(ShareChange(day, shares))
        if not changes:
            raise ContractError('%s: changes 为空' % where)
        out[entity] = ShareRegister(
            entity=entity, par_value=money(item.get('par_value', 1)),
            changes=tuple(changes),
            dilutive=money(item.get('dilutive_shares', 0)))
    return out


def shares_at(register: ShareRegister, day: date) -> Decimal:
    """某日发行在外的股数; 那天还没有登记就报错, 不默认 0 或期初数。"""
    current = None
    for change in register.changes:
        if change.day <= day:
            current = change.shares
    if current is None:
        raise ContractError('%s 在 %s 尚无股本登记' % (register.entity, day))
    return current


def weighted_average(register: ShareRegister, start: date, end: date) -> Decimal:
    """加权平均股数: 每段股数 × 该段天数 ÷ 期间总天数, 按天加权。"""
    if end < start:
        raise ContractError('期间结束日早于起始日')
    days = (end - start).days + 1
    current = shares_at(register, start)
    cursor, total = start, Decimal('0.00')
    for change in register.changes:
        if not start < change.day <= end:
            continue
        total += current * (change.day - cursor).days
        cursor, current = change.day, change.shares
    total += current * ((end - cursor).days + 1)
    return total / Decimal(days)


def consolidated_eps(book, ledgers: dict, spec, start: date, end: date, fx=None,
                     ownership=None, shares=None) -> dict | None:
    """合并口径每股收益: 分子用**归母净利润**, 分母用**母公司**的加权平均股数。

    子公司股东不是集团的普通股股东, 少数股东损益也不进分子 —— 拿各主体净利润相加去除
    股数是最常见的错法。股本登记挂在合并根节点上; 根是虚拟汇总节点时它本身没有股本,
    返回 None(附注写"不适用"), 不替它挑一个成员当上市公司。
    """
    from .asof import Period
    from .consolidation import load_ownership
    from .statements import consolidated_income_statement

    group = ownership if ownership is not None else load_ownership().get(spec.id)
    if group is None:
        raise ContractError('合并口径 %s 没有股权图, 无法确定母公司' % spec.id)
    registers = load_shares() if shares is None else shares
    register = registers.get(group.root)
    if register is None:
        return None
    report = consolidated_income_statement(
        book, ledgers, [], end.year, end.month, spec.presentation_currency, fx,
        period=Period(start, end), spec=spec, ownership=group)
    profit = dict((r.label, r.amount) for r in report.totals)[
        '归属于母公司所有者的净利润(本年累计)']
    result = earnings_per_share(profit, register, start, end)
    result['spec'] = spec.id
    result['root'] = group.root
    return result


def earnings_per_share(net_profit: Decimal, register: ShareRegister,
                       start: date, end: date) -> dict:
    """基本/稀释每股收益; 分子是归母普通股股东的净利润。"""
    weighted = weighted_average(register, start, end)
    if weighted == 0:
        raise ContractError('%s 的加权平均股数为零, 每股收益无定义' % register.entity)
    basic = money(Decimal(net_profit) / weighted)
    diluted = (money(Decimal(net_profit) / (weighted + register.dilutive))
               if register.dilutive else basic)
    return {'entity': register.entity, 'profit': money(net_profit),
            'weighted': money(weighted), 'basic': basic, 'diluted': diluted,
            'dilutive_shares': register.dilutive}
