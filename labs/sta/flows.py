# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""四流一致: 合同 → 发票 → 付款 → 入账。

四者金额、日期、主体必须对得上; 刻意不做"自动找平", 缺流就报缺哪个流。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import yaml

from .asof import as_date
from .documents import Document, dedupe, money

FLOWS_DIR = Path(__file__).parent / 'data' / 'flows'


@dataclass(frozen=True)
class Contract:
    id: str
    party: str
    signed: date
    amount: Decimal
    org: str = ''               # 所属会计主体
    currency: str = 'CNY'       # 币种(业务金额必带币种)
    fx_rate: Decimal = Decimal('0.00')   # 录入的参考汇率(原币 -> 本位币)


@dataclass(frozen=True)
class Payment:
    id: str
    contract: str
    paid_on: date
    amount: Decimal
    org: str = ''               # 所属会计主体
    currency: str = 'CNY'       # 币种(业务金额必带币种)
    fx_rate: Decimal = Decimal('0.00')   # 录入的参考汇率(原币 -> 本位币)


@dataclass(frozen=True)
class FlowIssue:
    subject: str
    reason: str


def load_flows(contracts: Path = FLOWS_DIR / 'contracts.yaml',
               payments: Path = FLOWS_DIR / 'payments.yaml', org: str | None = None):
    def read(path):
        raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
        if not isinstance(raw, list):
            raise ValueError('%s: 顶层应为列表' % path)
        return raw

    cs = [Contract(id=str(r['id']), party=str(r['party']), signed=as_date(r['signed']),
                   amount=money(r['amount']), org=str(r.get('org', '')),
                   currency=str(r.get('currency', 'CNY')),
                   fx_rate=Decimal(str(r.get('fx_rate', 0))))
          for r in read(contracts)]
    ps = [Payment(id=str(r['id']), contract=str(r['contract']), paid_on=as_date(r['paid_on']),
                  amount=money(r['amount']), org=str(r.get('org', '')),
                   currency=str(r.get('currency', 'CNY')),
                   fx_rate=Decimal(str(r.get('fx_rate', 0))))
          for r in read(payments)]
    if org:
        cs = [c for c in cs if c.org == org]
        ps = [p for p in ps if p.org == org]
    return cs, ps


def reconcile(docs: Iterable[Document], contracts: Sequence[Contract],
              payments: Sequence[Payment]) -> List[FlowIssue]:
    """返回不一致清单; 空列表表示四流对得上。"""
    docs = dedupe(docs)          # 同一张票重复扫描不应被算成两笔发票
    issues: List[FlowIssue] = []
    c_map: Dict[str, Contract] = {c.id: c for c in contracts}
    for doc in docs:
        contract = c_map.get(doc.contract) if doc.contract else None
        if contract and doc.currency != contract.currency:
            issues.append(FlowIssue(doc.id, '发票币种 %s 与合同币种 %s 不一致'
                                    % (doc.currency, contract.currency)))
    p_by_contract: Dict[str, List[Payment]] = {}
    for p in payments:
        p_by_contract.setdefault(p.contract, []).append(p)

    by_contract: Dict[str, List[Document]] = {}
    for doc in docs:
        if not doc.contract:
            continue
        by_contract.setdefault(doc.contract, []).append(doc)

    for cid, group in by_contract.items():
        contract = c_map.get(cid)
        if contract is None:
            issues.append(FlowIssue(cid, '合同台账中不存在'))
            continue
        invoiced = sum((d.amount for d in group), Decimal('0.00'))
        if invoiced != contract.amount:
            issues.append(FlowIssue(cid, '发票合计 %s ≠ 合同金额 %s' % (invoiced, contract.amount)))
        for doc in group:
            if doc.vendor and contract.party and doc.vendor != contract.party:
                issues.append(FlowIssue(doc.id, '供应商「%s」与合同主体「%s」不一致'
                                        % (doc.vendor, contract.party)))
            if doc.issued < contract.signed:
                issues.append(FlowIssue(doc.id, '开票日 %s 早于合同签订日 %s'
                                        % (doc.issued, contract.signed)))
        paid = sum((p.amount for p in p_by_contract.get(cid, [])), Decimal('0.00'))
        if paid != invoiced:
            issues.append(FlowIssue(cid, '付款合计 %s ≠ 发票合计 %s' % (paid, invoiced)))
        for p in p_by_contract.get(cid, []):
            earliest = min(d.issued for d in group)
            if p.paid_on < earliest:
                issues.append(FlowIssue(p.id, '付款日 %s 早于最早开票日 %s'
                                        % (p.paid_on, earliest)))

    for p in payments:
        if p.contract not in c_map:
            issues.append(FlowIssue(p.id, '付款指向不存在的合同 %s' % p.contract))
        if p.contract not in by_contract:
            issues.append(FlowIssue(p.id, '合同 %s 下没有发票' % p.contract))
    return issues


def coverage(docs: Iterable[Document]) -> tuple[int, int]:
    """(有合同的票据数, 票据总数) —— 覆盖率不足时由调用方决定是警告还是失败。"""
    docs = list(docs)
    return sum(1 for d in docs if d.contract), len(docs)
