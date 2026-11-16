# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""吸收合并: 同一控制下按账面价值结转余额。

与注销清算是两条路径, 不能共用一张凭证:

- 注销: 权益与现金对冲后归零, 主体消失, 不产生承接方;
- 合并: 资产、负债、权益**原样搬到承接方**, 转出方归零, 承接方按同一金额入账,
  不确认损益, 也不产生新的计量基础。

边界:
- 只处理同一控制下的账面价值结转; 非同一控制下的购买法(公允价值、商誉)不在本模块;
- 合并前必须先结清**内部往来** —— 凭证的 `sub` 只标到"内部往来", 不区分对手方,
  带着它划转会让承接方同时挂上对同一主体的应收和应付, 无法可靠抵销;
- 双方记账本位币与会计制度必须一致, 否则科目编码没有一一对应关系;
- 损益与成本必须已经结转; 有余额就拒绝, 不做"随资产一起搬走"的含糊处理;
- 权益按原科目承接(实收资本、利润分配等逐项搬), 不在这里重划注册资本; 合并协议约定
  注册资本变更的, 另出调整凭证, 不混进划转凭证。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Dict, Sequence, Tuple

from .asof import ContractError
from .contracts import Book
from .ledger import Ledger, Line, Voucher
from .lifecycle import LifecycleEra, cessation_day, postable, state_at


def _positions(ledger: Ledger, day: date) -> Dict[tuple, Decimal]:
    """汇总余额: 按 (科目, 明细, 辅助核算) 归类, 余额为零的不留

    :param ledger: 账簿
    :param day: 截止日
    :return: 位置键到金额的字典
    """
    totals: Dict[tuple, Decimal] = {}
    for voucher in ledger.vouchers:
        if voucher.date > day:
            continue
        for line in voucher.lines:
            key = (line.account, line.sub, tuple(line.aux))
            totals[key] = totals.get(key, Decimal('0.00')) + line.amount
    return {key: amount for key, amount in totals.items() if amount != 0}


def transfer_balances(book: Book, source: Ledger, target: Ledger, day: date,
                      eras: Sequence[LifecycleEra], successor_id: str = '',
                      target_eras: Sequence[LifecycleEra] | None = None
                      ) -> Tuple[Voucher, Voucher] | None:
    """划转余额: 把被合并主体的全部余额按账面价值转到承接方

    同一控制下的吸收合并: 转出方归零、承接方按同一金额入账, 不确认损益也不产生新的计量基础。

    :param book: 账簿所属账套
    :param source: 转出方的账簿
    :param target: 承接方的账簿
    :param day: 合并日
    :param eras: 转出方的生命周期
    :param successor_id: 承接方代号; 空串表示不校验
    :param target_eras: 承接方的生命周期; 给了才校验合并日可记账
    :return: `(转出凭证, 转入凭证)`; 两侧都已入账时返回 `None`
    :raises ContractError: 状态不是吸收合并 / 不在合并日 / 承接方不符 / 本位币或会计制度不一致 / 科目表缺项 / 损益成本未结转 / 内部往来未结清 / 账簿不平 / 只有一侧已入账 / 期间已结账
    """
    from .multi import INTERNAL_SUB

    state = state_at(tuple(eras), day)
    if state.state != 'merged':
        raise ContractError('%s 的状态为 %s, 不是吸收合并' % (day, state.state))
    if cessation_day(tuple(eras)) != day:
        raise ContractError('余额划转只能在合并日 %s 执行' % cessation_day(tuple(eras)))
    if successor_id and successor_id != state.successor:
        raise ContractError('承接方 %s 与生命周期记录的 %s 不一致'
                            % (successor_id, state.successor))
    if target_eras is not None and not postable(tuple(target_eras), day):
        raise ContractError('承接方 %s 在 %s 不可记账' % (state.successor, day))
    if source.currency != target.currency:
        raise ContractError('转出方与承接方本位币不一致(%s/%s), 需先做报表折算'
                            % (source.currency, target.currency))
    if source.accounting_regime(day) != target.accounting_regime(day):
        raise ContractError('转出方与承接方会计制度不一致(%s/%s), 科目无一一对应'
                            % (source.accounting_regime(day), target.accounting_regime(day)))

    positions = _positions(source, day)
    if not positions:
        return None
    source_coa = {a.code: a for a in source.coa(book, day)}
    target_codes = {a.code for a in target.coa(book, day)}
    for (code, sub, _aux), amount in sorted(positions.items()):
        account = source_coa.get(code)
        if account is None:
            raise ContractError('%s 余额 %s 不在当期科目表(制度切换未迁移?)'
                                % (code, amount))
        if account.category in ('损益', '成本'):
            raise ContractError('%s %s 余额 %s 未结转, 不能随资产划转'
                                % (code, account.name, amount))
        if sub == INTERNAL_SUB:
            raise ContractError('%s %s 是内部往来, 合并前必须先结清' % (code, account.name))
        if code not in target_codes:
            raise ContractError('承接方科目表没有 %s %s' % (code, account.name))
    total = sum(positions.values(), Decimal('0.00'))
    if total != 0:
        raise ContractError('余额合计 %s ≠ 0, 账簿本身不平' % total)

    stamp = day.strftime('%Y%m%d')
    out_id, in_id = 'TRANSFER-OUT-%s' % stamp, 'TRANSFER-IN-%s' % stamp
    out_done, in_done = source.submitted(out_id), target.submitted(in_id)
    if out_done and in_done:
        return None
    if out_done or in_done:
        raise ContractError('只有一侧已入账(%s/%s), 数据不一致'
                            % (out_id if out_done else '-', in_id if in_done else '-'))
    if source.is_closed(day.year, day.month) or target.is_closed(day.year, day.month):
        raise ContractError('合并日 %s 所在期间已结账, 先反结账再划转' % day)

    source_id = getattr(source, 'org', '') or '(未标注)'
    source_lines = tuple(Line(code, -amount, sub, aux=aux)
                         for (code, sub, aux), amount in sorted(positions.items()))
    target_lines = tuple(Line(code, amount, sub, aux=aux)
                         for (code, sub, aux), amount in sorted(positions.items()))
    out = Voucher(no='转出-%s' % stamp, doc_id=out_id, date=day,
                  memo='吸收合并: 按账面价值转出至 %s' % state.successor,
                  lines=source_lines,
                  source='企业会计准则第20号——企业合并(同一控制下)')
    into = Voucher(no='转入-%s' % stamp, doc_id=in_id, date=day,
                   memo='吸收合并: 自 %s 按账面价值转入' % source_id,
                   lines=target_lines,
                   source='企业会计准则第20号——企业合并(同一控制下)')
    source.post(out)
    target.post(into)
    return out, into
