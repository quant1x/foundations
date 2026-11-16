# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""票据更正。

更正方式取决于期间状态, 不允许"悄悄改账":

- 期间未结账: 丢掉该月起及以后的凭证, 按更正后的票据重放;
- 期间已结账: 保留原凭证, 开红字凭证冲销, 再按更正后的票据入账;

    已结账期间的损益影响不进本年利润, 而是经「以前年度损益调整」转入利润分配 ——
    这样既不重写历史报表, 也不让更正金额悄悄混进当期损益。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Sequence

from .contracts import Book
from .documents import Document
from .importer import Importer
from .ledger import Ledger, Line, Voucher


class CorrectionError(ValueError):
    """更正被拒绝: 期间已结账且未要求反结账。"""


@dataclass(frozen=True)
class CorrectionRecord:
    doc_id: str
    mode: str            # replay | reversal
    period: str
    old_amount: str
    new_amount: str
    reason: str
    discarded: int = 0   # 被丢弃并重算的凭证数(重放时)
    vouchers: tuple[str, ...] = ()   # 红冲路径产生的凭证号


def _code(book: Book, day: date, name: str) -> str:
    """查科目码: 按科目名称在指定日的科目表里取编码

    :param book: 账套
    :param day: 查询日
    :param name: 科目名称
    :return: 科目编码
    :raises CorrectionError: 该日科目表里没有这个名称
    """
    for acc in book.coa(day):
        if acc.name == name:
            return acc.code
    raise CorrectionError('%s 的科目表中没有"%s"' % (day, name))


def _reverse_closed(book: Book, rules, ledger: Ledger, new_doc: Document, old: Document,
                    reason: str, flows, region) -> CorrectionRecord:
    """已结账期间更正: 红冲原凭证 → 按新票入账 → 损益经以前年度损益调整转入利润分配

    红冲与新记都落在原凭证所在期间, 该期间会先临时反结账、改完再结回去。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param new_doc: 更正后的票据
    :param old: 更正前的票据
    :param reason: 更正原因, 写进红冲与调整凭证的摘要
    :param flows: 业务量
    :param region: 地区代号
    :return: 更正记录, 附红冲、重记、调整三张凭证号
    :raises CorrectionError: 原票据未入账, 或红冲后重新入账失败
    """
    period = (new_doc.issued.year, new_doc.issued.month)
    original = next((v for v in ledger.vouchers if v.doc_id == new_doc.id), None)
    if original is None:
        raise CorrectionError('票据 %s 未入账, 无法红冲' % new_doc.id)
    day = new_doc.issued
    # 损益清理以月末为界: 该月原有的结转凭证已经把当期损益结平, 残差只应包含本次更正的影响
    import calendar as _cal
    month_end = date(period[0], period[1], _cal.monthrange(period[0], period[1])[1])

    reversal = Voucher(no='冲-%s' % original.no, doc_id='%s-REV' % new_doc.id, date=day,
                       memo='红冲: %s' % reason,
                       lines=tuple(Line(l.account, -l.amount, l.sub) for l in original.lines),
                       source=original.source)
    ledger.reopen_period(*period)
    try:
        ledger.post(reversal)
        ledger.forget(new_doc.id)
        result = Importer(book, rules, ledger, region=region, flows=flows).import_one(new_doc)
        if isinstance(result, str):
            raise CorrectionError('红冲后重新入账失败: %s' % result)

        # 把冲销与重记留下的损益余额, 经以前年度损益调整转入利润分配
        residual = {a.code: ledger.balance_of(a.code, month_end)
                    for a in ledger.coa(book, month_end) if a.category == '损益'}
        residual = {c: v for c, v in residual.items() if v != 0}
        adjust = _code(book, day, '以前年度损益调整')
        retained = _code(book, day, '利润分配')
        vouchers = [original.no, reversal.no, result.no]
        if residual:
            adj = Voucher(no='调-%s' % new_doc.id, doc_id='%s-ADJ' % new_doc.id, date=month_end,
                          memo='以前年度损益调整: %s' % reason,
                          lines=tuple([Line(c, -v) for c, v in residual.items()]
                                      + [Line(adjust, sum(residual.values(), Decimal('0.00')))]),
                          source=original.source)
            ledger.post(adj)
            balance = ledger.balance_of(adjust, month_end)
            transfer = Voucher(no='转-%s' % new_doc.id, doc_id='%s-TRF' % new_doc.id, date=month_end,
                               memo='以前年度损益调整转入未分配利润',
                               lines=(Line(adjust, -balance), Line(retained, balance)),
                               source=original.source)
            ledger.post(transfer)
            vouchers += [adj.no, transfer.no]
    finally:
        ledger.close_period(*period)

    return CorrectionRecord(doc_id=new_doc.id, mode='reversal', period='%d-%02d' % period,
                            old_amount=str(old.amount), new_amount=str(new_doc.amount),
                            reason=reason, discarded=0, vouchers=tuple(vouchers))


def apply(book: Book, rules, ledger: Ledger, docs: Sequence[Document], doc_id: str,
          changes: dict, reason: str, reopen: bool = False, flows=None,
          region: str | None = None, assets=None) -> CorrectionRecord:
    """按字段变更更正票据: 金额变化会连带重算税额与分录

    期间未结账时从该月 1 日起重放; 已结账且要求反结账时走红冲路径。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param docs: 全量单据
    :param doc_id: 待更正票据的号
    :param changes: 字段到新值的映射
    :param reason: 更正原因
    :param reopen: 已结账期间是否反结账后更正
    :param flows: 业务量
    :param region: 地区代号
    :param assets: 固定资产台账
    :return: 更正记录
    :raises CorrectionError: 票据不在批次内 / 期间已结账但未要求反结账 / 期间未结账却要求反结账
    """
    from .replay import rebuild

    old = next((d for d in docs if d.id == doc_id), None)
    if old is None:
        raise CorrectionError('票据 %s 不在批次内' % doc_id)
    new_doc = replace(old, **changes) if changes else old
    period = (new_doc.issued.year, new_doc.issued.month)

    if ledger.is_closed(*period):
        if not reopen:
            raise CorrectionError('期间 %d-%02d 已结账, 需先反结账(reopen=True)再更正'
                                  % period)
        return _reverse_closed(book, rules, ledger, new_doc, old, reason, flows, region)
    if reopen:
        raise CorrectionError('期间 %d-%02d 未结账, 无需反结账' % period)

    known = [new_doc if d.id == doc_id else d for d in docs]
    discarded = rebuild(book, rules, ledger, known, date(period[0], period[1], 1),
                        flows=flows, region=region, assets=assets)
    return CorrectionRecord(doc_id=doc_id, mode='replay', period='%d-%02d' % period,
                            old_amount=str(old.amount), new_amount=str(new_doc.amount),
                            reason=reason, discarded=discarded)
