# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""递延所得税(资产负债表债务法)。

暂时性差异 = 固定资产账面价值 − 计税基础。会计折旧年限短于税法最低年限时,
账面价值低于计税基础, 形成可抵扣暂时性差异, 按适用税率确认递延所得税资产。

科目只认当期科目表里确实存在的「递延所得税资产」—— 2006 年《企业会计制度》用
应付税款法, 根本没有这个科目, 所以本模块在 2006 年自然什么都不做, 不需要年份判断。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from .assets import FixedAsset
from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher
from .notes import accumulated_of
from .rules import RuleBook

RATE = Decimal('0.25')       # 企业所得税法定税率


@dataclass(frozen=True)
class DeferredPosition:
    applicable: bool         # 当期制度是否有递延所得税科目
    account: str
    book_value: Decimal
    tax_base: Decimal
    difference: Decimal      # 账面 − 计税基础; 负数即可抵扣暂时性差异
    target: Decimal          # 应确认的递延所得税资产
    recognized: Decimal      # 账上已确认
    delta: Decimal           # 本期应补提(正)或冲回(负)


def position(book: Book, ledger: Ledger, assets: Sequence[FixedAsset],
             day: date) -> DeferredPosition:
    """算递延所得税: 由固定资产账面价值与计税基础算当期应确认的递延所得税资产

    当期科目表里没有「递延所得税资产」时视为不适用, 各金额为 0; 差异为负(可抵扣)才确认资产。

    :param book: 账套
    :param ledger: 账簿
    :param assets: 固定资产台账
    :param day: 计算日
    :return: 当期递延所得税位置
    """
    codes = {a.name: a for a in ledger.coa(book, day)}
    dta = codes.get('递延所得税资产')
    if dta is None:
        return DeferredPosition(False, '', Decimal('0.00'), Decimal('0.00'), Decimal('0.00'),
                                Decimal('0.00'), Decimal('0.00'), Decimal('0.00'))

    book_value = tax_base = Decimal('0.00')
    for asset in assets:
        accumulated = accumulated_of(asset, day)
        value = money(asset.cost - accumulated)
        base = money(asset.cost - asset.tax_accumulated(day))
        if value == 0 and base == 0:
            continue
        book_value += value
        tax_base += base

    difference = money(book_value - tax_base)
    target = money(-difference * RATE) if difference < 0 else Decimal('0.00')
    recognized = money(ledger.balance_of(dta.code, day))
    return DeferredPosition(True, dta.code, book_value, tax_base, difference,
                            target, recognized, money(target - recognized))


def accrue(book: Book, rules: RuleBook, ledger: Ledger, assets: Sequence[FixedAsset],
           year: int) -> Voucher | None:
    """年末计提: 按暂时性差异补提或冲回递延所得税

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param assets: 固定资产台账
    :param year: 年度, 计算日取该年 12 月 31 日
    :return: 生成的凭证; 制度不适用或差异为零时返回 `None`
    """
    day = date(year, 12, 31)
    pos = position(book, ledger, assets, day)
    if not pos.applicable or pos.delta == 0:
        return None
    era = rules.of('income_tax').era(day)
    voucher = Voucher(no='递-%04d' % year, doc_id='DEFTAX-%04d' % year, date=day,
                      memo='递延所得税(暂时性差异 %s)' % pos.difference,
                      lines=(Line(pos.account, pos.delta, '递延所得税资产'),
                             Line(era.accounts['expense'], -pos.delta, '递延所得税')),
                      source='企业会计准则第18号——所得税')
    ledger.post(voucher)
    return voucher


def main() -> int:
    """跑一遍: 打印 2006 年与 2026 年的递延所得税位置

    :return: 退出码
    """
    from .assets import load_assets
    from .contracts import Book as B
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    book, rules, fx = B.load(), RuleBook.load(), FxBook.load()
    ledgers = build_ledgers(book, rules, load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger, assets = ledgers['SH-01'], load_assets()
    for day in (date(2006, 12, 31), date(2026, 12, 31)):
        pos = position(book, ledger, assets, day)
        print('%s 适用=%s 账面 %s 计税基础 %s 差异 %s 应确认 %s 已确认 %s'
              % (day, pos.applicable, pos.book_value, pos.tax_base,
                 pos.difference, pos.target, pos.recognized))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
