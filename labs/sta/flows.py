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

from mpr.yaml import loads

from .asof import as_date
from .documents import Document, dedupe, money

FLOWS_DIR = Path(__file__).parent / 'data' / 'flows'
CATEGORIES = ('operating', 'investing', 'financing')   # 现金流量分类


@dataclass(frozen=True)
class Contract:
    """合同主数据: 四流一致的锚点, 也是内部往来性质的唯一判断来源。

    净投资与否是法律关系(投资协议/股东决议确认), 不是金额或账龄能推出来的属性, 所以
    标记挂在合同上, 台账与凭证通过 contract 引用它。
    """
    id: str
    party: str
    signed: date
    amount: Decimal
    org: str = ''               # 所属会计主体
    currency: str = 'CNY'       # 币种(业务金额必带币种)
    fx_rate: Decimal = Decimal('0.00')   # 录入的参考汇率(原币 -> 本位币)
    type: str = ''              # equity_investment / shareholder_loan / interco_trade / procurement
    net_investment: bool = False         # 构成对境外经营的净投资(IAS 21.45)
    counterparty_entity: str = ''        # 内部合同的对方会计主体
    effective_from: date | None = None   # 合同生效日
    evidence: tuple = ()                 # 董事会决议号/协议条款等举证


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
class InternalSettlement:
    """集团内部的一笔现金收付: 付款方与收款方各记一侧, 合并时必须抵消。

    `amount` 是**原币**金额, 且只有这一个数: 同一张原始票据两边的原币金额必然相同,
    合并时按它折一次、两侧抵消同一个数, 不各按各的本位币再折一遍 —— 那样会折出两个
    金额, 凭空多出或少掉一截现金流。
    `payer_doc` / `payee_doc` 指向两本账里各自的凭证来源单据 —— 台账不可自说自话,
    必须能落到双边凭证上。`contract_id` 指向合同主数据, 用于校验收付双方与合同对方
    是否一致; **净投资性质作用在余额侧**, 由内部往来单据所挂的合同决定, 不在这里判定。
    `*_category` 是该侧凭证在单体现金流量表中的归类, 两方可以
    不同(如内部借款: 借入方筹资、借出方投资), 这正是合并抵消要改分类合计的原因。
    """
    id: str
    day: date
    payer: str
    payee: str
    amount: Decimal
    currency: str = 'CNY'
    contract_id: str = ''       # 指向合同主数据; 内部往来的净投资性质由合同判定
    payer_doc: str = ''
    payee_doc: str = ''
    payer_category: str = 'operating'
    payee_category: str = 'operating'
    memo: str = ''


@dataclass(frozen=True)
class FlowIssue:
    subject: str
    reason: str


def load_flows(contracts: Path = FLOWS_DIR / 'contracts.yaml',
               payments: Path = FLOWS_DIR / 'payments.yaml', org: str | None = None):
    """读四流台账: 读合同与付款, 可按会计主体过滤

    :param contracts: 合同文件路径
    :param payments: 付款文件路径
    :param org: 会计主体; `None` 表示不过滤
    :return: `(合同列表, 付款列表)`
    """
    def read(path):
        """读台账: 按 UTF-8 读 YAML 列表

        :param path: 台账文件路径
        :return: 条目列表
        :raises ValueError: 顶层不是列表
        """
        raw = loads(Path(path).read_text(encoding='utf-8')).value or []
        if not isinstance(raw, list):
            raise ValueError('%s: 顶层应为列表' % path)
        return raw

    cs = [Contract(id=str(r['id']), party=str(r['party']), signed=as_date(r['signed']),
                   amount=money(r['amount']), org=str(r.get('org', '')),
                   currency=str(r.get('currency', 'CNY')),
                   fx_rate=Decimal(str(r.get('fx_rate', 0))),
                   type=str(r.get('type', '')),
                   net_investment=bool(r.get('net_investment', False)),
                   counterparty_entity=str(r.get('counterparty_entity', '')),
                   effective_from=(as_date(r['effective_from'])
                                   if r.get('effective_from') else None),
                   evidence=tuple(str(x) for x in (r.get('evidence') or ())))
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


def load_settlements(path: Path = FLOWS_DIR / 'internal_settlements.yaml',
                     contracts: Sequence[Contract] | None = None
                     ) -> List[InternalSettlement]:
    """读内部收付: 台账本身不合规直接拒绝, 不带着坏数据出合并报表

    传 `contracts` 时顺带校验合同引用 —— 净投资性质只能从合同主数据取得, 台账不能自填。

    :param path: 台账文件路径
    :param contracts: 合同主数据; `None` 表示不校验引用
    :return: 内部收付列表
    :raises ValueError: 收付双方相同 / 金额非正 / 现金流量分类不认识 / 缺 `payer_doc` 或 `payee_doc` / 缺 `contract_id` / 合同不存在 / 合同对方主体与收付双方不符
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    if not isinstance(raw, list):
        raise ValueError('%s: 顶层应为列表' % path)
    known = {c.id: c for c in contracts} if contracts is not None else None
    out: List[InternalSettlement] = []
    for i, r in enumerate(raw):
        where = '%s[%d]' % (Path(path).name, i)
        settlement = InternalSettlement(
            id=str(r['id']), day=as_date(r['date']), payer=str(r['payer']),
            payee=str(r['payee']), amount=money(r['amount']),
            currency=str(r.get('currency', 'CNY')),
            contract_id=str(r.get('contract_id', '')),
            payer_doc=str(r.get('payer_doc', '')), payee_doc=str(r.get('payee_doc', '')),
            payer_category=str(r.get('payer_category', 'operating')),
            payee_category=str(r.get('payee_category', 'operating')),
            memo=str(r.get('memo', '')))
        if settlement.payer == settlement.payee:
            raise ValueError('%s: 付款方与收款方相同(%s), 不构成内部收付'
                             % (where, settlement.payer))
        if settlement.amount <= 0:
            raise ValueError('%s: 金额必须为正' % where)
        for side in ('payer_category', 'payee_category'):
            if getattr(settlement, side) not in CATEGORIES:
                raise ValueError('%s: %s 取值 %s 不在 %s 内'
                                 % (where, side, getattr(settlement, side), CATEGORIES))
        if not (settlement.payer_doc and settlement.payee_doc):
            raise ValueError('%s: 必须同时指明 payer_doc 与 payee_doc, 抵消要能溯源'
                             % where)
        if not settlement.contract_id:
            raise ValueError('%s: 缺少 contract_id, 净投资性质无处判定' % where)
        if known is not None:
            contract = known.get(settlement.contract_id)
            if contract is None:
                raise ValueError('%s: 合同 %s 不在合同主数据' % (where, settlement.contract_id))
            # 合同的对方主体必须是这笔收付的两端之一, 否则引用串行了
            if contract.counterparty_entity and contract.counterparty_entity not in (
                    settlement.payer, settlement.payee):
                raise ValueError('%s: 合同 %s 的对方主体 %s 与收付双方 %s/%s 不符'
                                 % (where, contract.id, contract.counterparty_entity,
                                    settlement.payer, settlement.payee))
        out.append(settlement)
    return out


def reconcile(docs: Iterable[Document], contracts: Sequence[Contract],
              payments: Sequence[Payment]) -> List[FlowIssue]:
    """对四流: 逐合同核对发票合计、付款合计、主体与日期先后

    :param docs: 发票
    :param contracts: 合同
    :param payments: 付款
    :return: 不一致清单; 空列表表示四流对得上
    """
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
    """算覆盖率: 有合同的票据数与票据总数

    :param docs: 发票
    :return: `(有合同的票据数, 票据总数)`
    """
    docs = list(docs)
    return sum(1 for d in docs if d.contract), len(docs)
