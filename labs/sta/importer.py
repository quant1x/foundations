# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""导入管线: 校验 → 查重 → 分类 → 过账 → 归档。

每张票走的顺序固定, 任何一步不过就整张拒绝并记原因, 不猜测、不强行入账。
"""

from __future__ import annotations

import sys
from dataclasses import replace
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, List, Sequence

from .asof import ContractError
from .contracts import Book
from .documents import Document, load_documents, money
from .flows import load_flows
from .ledger import Ledger, LedgerError, Voucher
from .posting import build_lines
from .rules import RuleBook

FIXTURE = Path(__file__).parent / 'data' / 'documents' / 'office_purchase.yaml'
FX_ACCOUNTS = {'1002', '1131', '1122', '2121', '2202'}


@dataclass
class Rejection:
    doc_id: str
    issued: date
    reason: str


@dataclass
class ImportReport:
    accepted: List[Voucher] = field(default_factory=list)
    duplicated: List[str] = field(default_factory=list)
    rejected: List[Rejection] = field(default_factory=list)

    @property
    def ok(self) -> int:
        """计入张数: 本批入账的凭证数

        :return: 入账张数
        """
        return len(self.accepted)

    def summary(self) -> str:
        """摘要: 入账 / 重复 / 拒绝三项张数

        :return: 摘要文本
        """
        return '入账 %d 张 / 重复 %d 张 / 拒绝 %d 张' % (
            len(self.accepted), len(self.duplicated), len(self.rejected))


class Importer:
    def __init__(self, book: Book, rules: RuleBook, ledger: Ledger,
                 region: str | None = None, flows=None, fx=None, currency: str = 'CNY',
                 org: str | None = None, lifecycle=None):
        """构造: 绑上账套、规则与账簿

        :param book: 账套
        :param rules: 规则集
        :param ledger: 账簿
        :param region: 企业所在地, 决定叠加哪一层地方政策
        :param flows: `(合同列表, 付款列表)`
        :param fx: 汇率册
        :param currency: 账套记账本位币
        :param org: 账套所属会计主体
        :param lifecycle: 主体生命周期; 注销 / 吊销 / 被合并后拒绝新票
        """
        self.book = book
        self.rules = rules
        self.ledger = ledger
        self.region = region          # 企业所在地, 决定叠加哪一层地方政策
        self.fx = fx
        self.currency = currency      # 账套记账本位币
        self.org = org                # 账套所属会计主体
        self.lifecycle = lifecycle    # 主体生命周期; 注销/吊销/被合并后拒绝新票
        self.contracts, self.payments = flows if flows else ([], [])
        self._contracts = {c.id: c for c in self.contracts}
        self._seen: set[str] = set()
        self._docs: dict[str, Document] = {}

    # --- 单张票据 -----------------------------------------------------------
    def remember(self, docs: Iterable[Document]) -> None:
        """登记历史票据: 供跨批次引用 (如进项转出追溯原票)

        :param docs: 已入账的票据
        """
        self._docs.update({d.id: d for d in docs})

    def import_one(self, doc: Document) -> Voucher | str:
        """导入一张: 校验 → 查重 → 分类 → 过账, 任何一步不过就整张拒绝

        :param doc: 票据
        :return: 入账的凭证; 拒绝或重复时给原因串, 重复固定为 `DUP`
        """
        if not doc.entity:
            return '票据缺少会计主体'
        if self.org and doc.entity != self.org:
            return '票据主体 %s 不属于账套 %s' % (doc.entity, self.org)
        if self.lifecycle is not None:
            from .lifecycle import postable, state_at
            if not postable(self.lifecycle, doc.issued):
                state = state_at(self.lifecycle, doc.issued).state
                return 'A76 主体在 %s 已不可记账(状态 %s)' % (doc.issued, state)
        # 原币金额: fx_amount 缺省时取 amount; 与原币不同币种才折算
        original_fx_ = doc.fx_amount if doc.fx_amount > 0 else doc.amount
        original_currency_ = doc.currency
        foreign = doc.currency != self.currency
        if foreign:
            if self.fx is None:
                return '外币业务缺少汇率表'
            if doc.fx_rate > 0:          # 录入的参考汇率优先, 汇率表只做缺省
                booked = money(original_fx_ * doc.fx_rate)
            else:
                booked = self.fx.convert(original_fx_, doc.issued, doc.currency, self.currency)
            doc = replace(doc, amount=booked)
        policy = self.rules.of(doc.event).policy

        # 1. 票种时效: 这张票在开票日是否存在(none 表示无票据业务, 如发薪、缴税)
        if doc.kind != 'none' and policy.invoice_required(doc.kind):
            try:
                self.book.doc_kind(doc.issued, doc.kind)
            except ContractError as e:
                return 'A10 票种时效: %s' % e

        # 2. 金额与税率
        if doc.amount <= 0:
            return '金额必须为正'
        if doc.rate > 0:
            expected = self.book.tax(doc.issued, 'vat', self.region).rate
            if doc.supplier == 'general' and Decimal(str(expected)) != doc.rate:
                return '票面税率 %s 与 %s 法定税率 %s 不符' % (doc.rate, doc.issued, expected)

        # 2.5 无票支出的上限(仅对设了上限的业务, 如小额零星采买)
        if doc.kind == 'none' and policy.petty_threshold > 0 and doc.amount > policy.petty_threshold:
            return '无票支出 %s 超过小额零星上限 %s' % (doc.amount, policy.petty_threshold)

        # 3. 合同闸门: 有票的采买必须挂在合同上(四流一致的第一流)
        if policy.contract_required(doc.purpose, doc.kind):
            if not doc.contract:
                return 'A6 采买缺少合同'
            contract = self._contracts.get(doc.contract)
            if contract is None:
                return 'A6 合同 %s 不在合同台账' % doc.contract
            if doc.vendor and contract.party and doc.vendor != contract.party:
                return 'A6 供应商「%s」与合同主体「%s」不一致' % (doc.vendor, contract.party)
            if doc.issued < contract.signed:
                return 'A6 开票日 %s 早于合同签订日 %s' % (doc.issued, contract.signed)

        # 4. 查重(跨批次)
        if doc.fingerprint in self._seen or self.ledger.submitted(doc.id):
            return 'DUP'
        self._seen.add(doc.fingerprint)

        # 4.5 进项转出: 必须挂到已入账的原票上, 金额 = 原票进项 × 比例
        if doc.event == 'input_transfer':
            source = self._docs.get(doc.source_doc)
            if source is None:
                return 'A16 原票 %s 未入账, 无法转出' % (doc.source_doc or '(空)')
            expected = money(source.tax * doc.ratio)
            if doc.amount != expected:
                return 'A16 转出金额 %s ≠ 原票进项 %s × 比例 %s = %s' % (
                    doc.amount, source.tax, doc.ratio, expected)

        # 5. 分类
        contract = self._contracts.get(doc.contract) if doc.contract else None
        from .discontinued import is_discontinued
        try:
            lines, memo = self._classify(
                doc, bool(contract and contract.net_investment),
                self.ledger.accounting_regime(doc.issued),
                is_discontinued(doc.entity, doc.business, doc.issued))
        except ContractError as e:
            return str(e)

        # 6. 过账
        voucher = Voucher(no='记-%04d' % (len(self.ledger.vouchers) + 1), doc_id=doc.id,
                          date=doc.issued, memo=memo, lines=tuple(lines),
                          source=self.rules.of(doc.event).era(doc.issued).source)
        try:
            self.ledger.post(voucher)
        except LedgerError as e:
            return str(e)
        if foreign:
            # 外币货币性项目: 银行、应收、应付都按分录实际科目登记头寸
            for line in voucher.lines:
                if line.account in FX_ACCOUNTS and line.amount != 0:
                    sign = 1 if line.amount > 0 else -1   # 应付为负债, 原币记负数
                    self.ledger.record_fx(line.account, original_currency_,
                                          original_fx_ * sign, line.amount, doc.issued)
        return voucher

    def _classify(self, doc: Document, net_investment: bool = False,
                  accounting_regime: str = 'cas', discontinued: bool = False):
        """分类: 交给 `posting.build_lines` 生成分录与摘要

        :param doc: 票据
        :param net_investment: 是否构成对境外经营的净投资
        :param accounting_regime: 当期施行的会计制度
        :param discontinued: 是否按终止经营列报
        :return: `(分录, 摘要)`
        :raises ContractError: 该业务在当前制度下无法分类
        """
        return build_lines(self.book, self.rules, doc, net_investment,
                           accounting_regime, discontinued)

    # --- 批次 ---------------------------------------------------------------
    def import_batch(self, docs: Sequence[Document]) -> ImportReport:
        """导入一批: 逐张处理并汇总

        :param docs: 票据
        :return: 导入报告
        """
        report = ImportReport()
        for doc in docs:
            result = self.import_one(doc)
            if isinstance(result, Voucher):
                report.accepted.append(result)
                self._docs[doc.id] = doc      # 供后续转出/追溯引用
            elif result == 'DUP':
                report.duplicated.append(doc.id)
            else:
                report.rejected.append(Rejection(doc.id, doc.issued, result))
        return report


def main() -> int:
    """跑一遍: 读示例批次导入两遍并打印试算平衡

    :return: 退出码; 借贷不平返回 1
    """
    from .fx import FxBook

    book = Book.load()
    rules = RuleBook.load()
    ledger = Ledger()
    importer = Importer(book, rules, ledger, flows=load_flows(), fx=FxBook.load())

    docs = load_documents(FIXTURE)
    first = importer.import_batch(docs)
    print('第一批:', first.summary())
    for r in first.rejected:
        print('   拒绝 %s @%s: %s' % (r.doc_id, r.issued, r.reason))

    again = importer.import_batch(docs)
    print('第二批(同批重放):', again.summary())

    debit, credit = ledger.total()
    print('全账 借 %s / 贷 %s  %s' % (debit, credit, '平衡' if debit == credit else '不平'))
    for (code, sub), amount in sorted(ledger.trial_balance().items()):
        print('   %s %-22s %12s' % (code, sub, amount))
    return 0 if debit == credit else 1


if __name__ == '__main__':
    sys.exit(main())
