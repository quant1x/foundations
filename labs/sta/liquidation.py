# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""注销清算: 结清检查与剩余财产分配。

边界写清楚, 免得把"清算"做成一个凭空造损益的科目:

- **处置资产、清偿债务、支付清算费用**是真实业务, 走普通票据与凭证, 本模块不代劳,
  也不假设按账面价值变现;
- 本模块只做两件事: 判断"是否已经结清", 以及把**剩余财产**按账面权益分配给所有者;
- 分配只在终止日执行, 且要求非现金资产、负债、损益全部为零 —— 有任一项未结清就拒绝,
  不生成一张"看起来平"的清算凭证。

合并承接的余额划转是另一条路径: 同一控制下按账面价值结转, 见 `merger.transfer_balances`
(A87), 与本模块的"清算分配"互不代劳。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Sequence, Tuple

from .asof import ContractError
from .cashflow import CASH
from .contracts import Book
from .ledger import Ledger, Line, Voucher
from .lifecycle import (CEASING, LifecycleEra, cessation_day, state_at)


def _by_code(ledger: Ledger, day: date) -> dict:
    """按科目合并余额: 用试算平衡取数, 当期科目表里没有的旧码也不会漏掉

    :param ledger: 账簿
    :param day: 截止日
    :return: 科目码到金额的字典
    """
    totals = {}
    for (code, _sub), amount in ledger.trial_balance(day).items():
        totals[code] = totals.get(code, Decimal('0.00')) + amount
    return totals


def outstanding(book: Book, ledger: Ledger, day: date) -> List[str]:
    """取未结清项: 非现金资产、负债、未结转损益

    现金不在其中, 它是待分配财产。

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :return: 未结清事项描述列表; 空列表表示已结清
    """
    issues: List[str] = []
    accounts = {a.code: a for a in ledger.coa(book, day)}
    for code, balance in sorted(_by_code(ledger, day).items()):
        if balance == 0:
            continue
        account = accounts.get(code)
        if account is None:
            issues.append('%s 余额 %s 不在当期科目表(制度切换未迁移?)' % (code, balance))
        elif account.category == '所有者权益' or code in CASH:
            continue                      # 权益是分配来源, 现金是待分配财产
        elif account.category == '负债':
            issues.append('%s %s 余额 %s 未清偿' % (code, account.name, balance))
        elif account.category in ('损益', '成本'):
            issues.append('%s %s 余额 %s 未结转' % (code, account.name, balance))
        else:
            issues.append('%s %s 余额 %s 未处置' % (code, account.name, balance))
    return issues


def distribute_remainder(book: Book, ledger: Ledger, day: date,
                         eras: Sequence[LifecycleEra]) -> Voucher | None:
    """分配剩余财产: 终止日按账面余额冲平权益与现金, 不确认新的损益

    分录按各权益科目与各现金科目的账面余额逐项冲销; 借贷必须自然相等, 不等说明账未结清或本身不平, 直接拒绝、不做轧差。

    :param book: 账套
    :param ledger: 账簿
    :param day: 终止日
    :param eras: 该主体的生命周期
    :return: 分配凭证; 权益与现金都为零时返回 `None`
    :raises ContractError: 状态不是清算 / 不在终止日 / 仍有未结清项 / 借贷不平
    """
    state = state_at(tuple(eras), day)
    if state.state not in CEASING or state.state == 'merged':
        raise ContractError('%s 的状态为 %s, 不能做注销分配' % (day, state.state))
    if cessation_day(tuple(eras)) != day:
        raise ContractError('剩余财产分配只能在终止日 %s 执行'
                            % cessation_day(tuple(eras)))
    issues = outstanding(book, ledger, day)
    if issues:
        raise ContractError('清算未完成: ' + '; '.join(issues))

    accounts = {a.code: a for a in ledger.coa(book, day)}
    totals = _by_code(ledger, day)
    equity = [(code, balance) for code, balance in totals.items()
              if accounts.get(code) and accounts[code].category == '所有者权益'
              and balance != 0]
    cash = [(code, totals[code]) for code in sorted(CASH) if totals.get(code, 0) != 0]
    if not equity and not cash:
        return None

    lines = [Line(code, -balance, '清算分配') for code, balance in equity]
    lines += [Line(code, -balance, '清算分配') for code, balance in cash]
    total = sum((line.amount for line in lines), Decimal('0.00'))
    if total != 0:
        raise ContractError('剩余财产分配借贷不平: %s, 说明权益与现金不相等' % total)

    voucher = Voucher(no='清-%s' % day.strftime('%Y%m%d'),
                      doc_id='LIQUIDATE-%s' % day.strftime('%Y%m%d'),
                      date=day, memo='注销清算: 剩余财产分配', lines=tuple(lines),
                      source='公司法 清算 / 企业注销登记')
    ledger.post(voucher)
    return voucher


def remaining(book: Book, ledger: Ledger, day: date) -> Tuple[Decimal, List[str]]:
    """清点剩余财产: 给出现金合计与未结清事项

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :return: `(现金合计, 未结清事项列表)`
    """
    cash = sum((ledger.balance_of(code, day) for code in CASH), Decimal('0.00'))
    return cash, outstanding(book, ledger, day)
