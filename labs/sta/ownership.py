# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""集团股权图: 谁持谁、多少、从哪天起。

合并比例是**配置事实**, 不按"全资"或"同一控制"预设。每个节点可以是:
- 实体主体(有账簿), 也可以是虚拟节点(只作为持股枢纽, 没有账簿);
- 根节点可以是有账簿的母公司, 也可以是虚拟汇总节点 —— 财务上走同一套合并计算,
  差别只在"根节点是否贡献自身余额"和"是否有长期股权投资需要抵销"。

每条边按生效区间版本化, 有效持股 = 路径上 stake 相乘, 多路径相加。环状持股直接拒绝。
购买法(acquisition)边必须同时给出对价、购买日可辨认净资产公允价值与 NCI 计量基础;
缺一项即契约缺陷, 不静默按账面价值处理。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from .asof import ContractError, Span, as_date, parse_span
from .documents import money

OWNERSHIP_PATH = Path(__file__).parent / 'data' / 'ownership.yaml'

METHODS = ('book_value', 'common_control', 'acquisition')
NCI_BASIS = ('proportionate', 'fair_value')


@dataclass(frozen=True)
class Edge:
    parent: str
    child: str
    span: Span
    stake: Decimal              # 直接持股比例(0-100)
    voting: Decimal             # 表决权比例; 有表决权委托时与 stake 不等
    method: str = 'book_value'
    investment: Decimal = Decimal('0.00')   # 母公司账上对该子公司的长期股权投资
    consideration: Decimal | None = None
    identifiable_net_assets: Decimal | None = None
    nci_basis: str = ''
    nci_fair_value: Decimal | None = None
    disposal_proceeds: Decimal | None = None
    retained_stake: Decimal = Decimal('0.00')
    retained_fair_value: Decimal | None = None
    impairment: Decimal = Decimal('0.00')
    impairment_date: date | None = None
    impairment_evidence: str = ''
    source: str = ''


@dataclass(frozen=True)
class GroupOwnership:
    group: str
    root: str
    edges: Tuple[Edge, ...]


def load_ownership(path: Path = OWNERSHIP_PATH) -> Dict[str, GroupOwnership]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    out: Dict[str, GroupOwnership] = {}
    for i, item in enumerate(raw):
        group = str(item['group'])
        where = '%s[%d]' % (Path(path).name, i)
        root = str(item.get('root', '')).strip()
        if not root:
            raise ContractError('%s: 缺少 root' % where)
        edges: List[Edge] = []
        for j, row in enumerate(item.get('edges') or ()):
            site = '%s.edges[%d]' % (where, j)
            stake = money(row.get('stake', 0))
            voting = money(row.get('voting', stake))
            method = str(row.get('method', 'book_value'))
            if method not in METHODS:
                raise ContractError('%s: method %s 不在 %s 内' % (site, method, METHODS))
            if not (0 < stake <= 100) or not (0 <= voting <= 100):
                raise ContractError('%s: stake/voting 越界' % site)
            edge = Edge(
                parent=str(row['parent']), child=str(row['child']),
                span=parse_span(row.get('effective'), site),
                stake=stake, voting=voting, method=method,
                investment=money(row.get('investment', 0)),
                consideration=(money(row['consideration'])
                               if row.get('consideration') is not None else None),
                identifiable_net_assets=(money(row['identifiable_net_assets'])
                                         if row.get('identifiable_net_assets') is not None
                                         else None),
                nci_basis=str(row.get('nci_basis', '')),
                nci_fair_value=(money(row['nci_fair_value'])
                                if row.get('nci_fair_value') is not None else None),
                disposal_proceeds=(money(row['disposal_proceeds'])
                                   if row.get('disposal_proceeds') is not None else None),
                retained_stake=money(row.get('retained_stake', 0)),
                retained_fair_value=(money(row['retained_fair_value'])
                                     if row.get('retained_fair_value') is not None
                                     else None),
                impairment=money(row.get('impairment', 0)),
                impairment_date=(as_date(row['impairment_date'])
                                 if row.get('impairment_date') else None),
                impairment_evidence=str(row.get('impairment_evidence', '')),
                source=str(row.get('source', '')))
            if edge.method == 'acquisition':
                if edge.consideration is None or edge.identifiable_net_assets is None:
                    raise ContractError('%s: 购买法必须给出 consideration 与 '
                                        'identifiable_net_assets' % site)
                if edge.nci_basis not in NCI_BASIS:
                    raise ContractError('%s: 购买法必须给出 nci_basis(%s)'
                                        % (site, NCI_BASIS))
                if edge.nci_basis == 'fair_value' and edge.nci_fair_value is None:
                    raise ContractError('%s: 完整商誉必须给出 nci_fair_value' % site)
            edges.append(edge)
        if not edges:
            raise ContractError('%s: edges 为空' % where)
        # 同一对 parent/child 的版本段不得重叠
        for left in edges:
            for right in edges:
                if left is right or (left.parent, left.child) != (right.parent, right.child):
                    continue
                if left.span.start <= (right.span.end or date.max) \
                        and right.span.start <= (left.span.end or date.max):
                    raise ContractError('%s: %s -> %s 的持股区间重叠'
                                        % (where, left.parent, left.child))
        out[group] = GroupOwnership(group=group, root=root, edges=tuple(edges))
    return out


def edge_at(edge: Edge, day: date) -> bool:
    return edge.span.covers(day)


def effective_stakes(group: GroupOwnership, day: date) -> Dict[str, Decimal]:
    """从根节点出发的有效持股(0-1); 根节点为 1, 多路径相加。"""
    adjacency: Dict[str, List[Edge]] = {}
    for edge in group.edges:
        if edge.span.covers(day):
            adjacency.setdefault(edge.parent, []).append(edge)
    stakes: Dict[str, Decimal] = {group.root: Decimal('1')}

    def walk(node: str, base: Decimal, path: Tuple[str, ...]) -> None:
        for edge in adjacency.get(node, ()):
            if edge.child in path:
                raise ContractError('股权图在 %s 存在环: %s'
                                    % (day, ' -> '.join(path + (edge.child,))))
            part = base * edge.stake / Decimal('100')
            stakes[edge.child] = stakes.get(edge.child, Decimal('0')) + part
            walk(edge.child, part, path + (edge.child,))

    walk(group.root, Decimal('1'), (group.root,))
    return stakes


def investment_in_children(group: GroupOwnership, day: date,
                           ledger_ids) -> Decimal:
    """有账簿的母公司对合并范围内子公司的长期股权投资合计。"""
    total = Decimal('0.00')
    for edge in group.edges:
        if edge.span.covers(day) and edge.parent in ledger_ids                 and edge.child in ledger_ids:
            total += edge.investment
    return money(total)


def stake_cuts(group: GroupOwnership, day: date) -> List[Tuple[Edge, Edge]]:
    """持股比例下调、但股权图里这条路径没断: 不丧失控制权的部分处置。

    用两条相邻的边表示: 前一段 [..., D−1] 持 80%, 后一段 [D, ...] 持 70%, 且后一段在
    `day` 仍有效。返回 [(前一段, 后一段)]。这不是"处置退出", 处置损益的处理口径完全不同
    (CAS 33 第四十九条: 差额调整资本公积), 所以调用方不能把它当全处置来算。
    """
    out: List[Tuple[Edge, Edge]] = []
    for edge in group.edges:
        if edge.span.end is None:
            continue
        for other in group.edges:
            if (other.parent == edge.parent and other.child == edge.child
                    and other.span.start > edge.span.start
                    and other.span.covers(day)
                    and other.stake < edge.stake):
                out.append((edge, other))
    return out


def acquisition_edges(group: GroupOwnership, day: date) -> List[Edge]:
    return [e for e in group.edges if e.span.covers(day) and e.method == 'acquisition']
