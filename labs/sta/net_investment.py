# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""境外经营净投资折算差额: 累计口径与处置转回(合并层)。

U8+ 里这个项目常按 **4003** 叫"母公司净投资折算差额"; 本仓的科目表里没有 4003——
《企业会计准则——应用指南》附录的所有者权益类只有 4004 其他综合收益(见 DESIGN §9),
所以这里挂在 4004 上, 用两个辅助维度区分:

    ('净投资项目=A公司', '业务类型=期末折算' / '净投资汇兑' / '处置转回')

口径要点(与 U8 操作手册一致):

- **只做转回, 不做累计**: 折算差额是外币报表折算产生的, 由折算流程写入; 本模块不伪造
  那笔分录, 只负责"处置时按比例转出到投资收益"这一半;
- **部分处置按比例**: 转回额 = 该项目累计差额 × 处置比例, 剩余仍留在 4004;
- **只在合并层做**: 单体报表不做转回(见 DESIGN §13.5), 所以调用方应是合并/汇总流程。

对应计划 #23。

与 `multi.py` 的 `net_investment_balances()` 不是一回事: 那边统计的是**内部往来**里属于净投资的
本位币余额(货币性项目, IAS 21.45 的折算差分流), 这里统计的是**母公司账上 4004** 按项目归集的
累计折算差额(权益项目, 处置时转损益)。两边都对, 维度不同, 不要互相轧差。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher

NET_INVESTMENT_ACCOUNT = '4004'
DEFAULT_INCOME_ACCOUNT = '6111'
PROJECT_TAG = '净投资项目=%s'
BIZ_RECYCLE = '业务类型=处置转回'


def balance(ledger: Ledger, project: str, day: date) -> Decimal:
    """取累计差额: 某境外经营项目截至某日的净投资折算差额

    只统计 `4004` 下带该项目辅助核算的行, 贷方为正。

    :param ledger: 账簿
    :param project: 净投资项目名
    :param day: 截止日
    :return: 累计差额, 贷方为正
    """
    tag = PROJECT_TAG % project
    total = Decimal('0.00')
    for voucher in ledger.vouchers:
        if voucher.date > day:
            continue
        for line in voucher.lines:
            if line.account == NET_INVESTMENT_ACCOUNT and tag in (getattr(line, 'aux', ()) or ()):
                total -= line.amount          # 4004 贷方为正
    return total


def recycle(ledger: Ledger, book: Book, project: str, ratio: Decimal, day: date,
            income_account: str = DEFAULT_INCOME_ACCOUNT,
            memo: str = '') -> Decimal:
    """转回差额: 处置境外经营时按比例把折算差额转出到投资收益

    部分处置只转这一份, 余下继续留在 `4004`; 全部处置传 1, 转完该项目余额为 0。分录为借 `4004`(业务类型=处置转回) / 贷投资收益。

    :param ledger: 账簿
    :param book: 账簿所属账套
    :param project: 净投资项目名
    :param ratio: 本次处置比例, 取值 `(0, 1]`
    :param day: 处置日
    :param income_account: 转回计入的损益科目
    :param memo: 凭证摘要; 空串则按项目自动生成
    :return: 转回额; 累计差额为零时返回 0
    :raises ValueError: 处置比例超出 `(0, 1]`
    """
    if not (Decimal(0) < ratio <= Decimal(1)):
        raise ValueError('处置比例应在 (0, 1] 之间, 实为 %s' % ratio)
    amount = money(balance(ledger, project, day) * ratio)
    if not amount:
        return Decimal('0.00')
    tag = PROJECT_TAG % project
    voucher = Voucher(
        no='RECYCLE-%s-%s' % (project, day.strftime('%Y%m%d')),
        doc_id='RECYCLE-%s-%s' % (project, day.strftime('%Y%m%d')),
        date=day,
        memo=memo or '处置境外经营转回净投资折算差额 %s' % project,
        lines=(Line(NET_INVESTMENT_ACCOUNT, amount, aux=(tag, BIZ_RECYCLE)),
               Line(income_account, -amount, aux=(tag,))),
    )
    ledger.post(voucher)
    return amount
