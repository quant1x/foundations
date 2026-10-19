# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""持有待售的非流动资产: 分类、减值与折旧停止。

只做 CAS 42 下**单项非流动资产(固定资产)**的处置组, 不做含负债的处置组 —— 凭证的
成本/损益没有按业务线切分, 负债无法可靠归属到处置组, 硬做会把负债错配。

三条规则:
- 分类日必须是月末, 且**先计提当月折旧再重分类**(重分类用含本月的累计折旧);
- 划分为持有待售的当月仍计提折旧, **次月起停止**(与固定资产"当月减少当月照提"一致);
- 按账面价值转入 `1481 持有待售资产`, 同时冲销 `1601 固定资产` 与 `1602 累计折旧`;
- 账面价值高于"公允价值 − 出售费用"的, 差额计入 `6701 资产减值损失`, 贷记
  `1482 持有待售资产减值准备`; 不低于则不确认;
- 后续公允价值回升可转回减值, 上限是已计提的 1482 余额(持有待售期间不计提折旧,
  所以余额本身就是"假定不划分时应有的账面价值"上限);
- 出售时冲销 1481/1482, 差额进处置损益(有 `6115 资产处置收益` 用它, 2007 前退回
  营业外收支)。

分类日必须是月末: 否则折旧停在哪个月、减值与折旧的先后都说不清。是否满足 CAS 42 的
划分条件(可立即出售、决议、确定购买承诺、一年内完成)由决议与协议举证, 系统不反推。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Sequence

from .asof import ContractError
from .assets import FixedAsset
from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher
from .notes import accumulated_of

ASSET_ACCOUNT = '1481'          # 持有待售资产
IMPAIRMENT_ACCOUNT = '1482'     # 持有待售资产减值准备
FIXED_ACCOUNT = '1601'
ACCUMULATED_ACCOUNT = '1602'
LOSS_ACCOUNT = '6701'


@dataclass(frozen=True)
class HeldAsset:
    """一项待分类资产及其可收回净额; 公允价值与出售费用必须成对给出。"""
    asset: FixedAsset
    fair_value: Decimal
    costs_to_sell: Decimal = Decimal('0.00')

    @property
    def net_recoverable(self) -> Decimal:
        return self.fair_value - self.costs_to_sell


def _require_account(book: Book, ledger: Ledger, day: date, code: str) -> None:
    if not any(a.code == code for a in ledger.coa(book, day)):
        raise ContractError('%s 在 %s 尚未施行, 不能划分为持有待售' % (code, day))


def _carrying(asset: FixedAsset, day: date) -> Decimal:
    if asset.disposed and asset.disposed <= day:
        raise ContractError('%s 已于 %s 处置, 不能再划分为持有待售'
                            % (asset.id, asset.disposed))
    if asset.start > day:
        raise ContractError('%s 在 %s 尚未启用' % (asset.id, day))
    return asset.cost - accumulated_of(asset, day)


def classify(book: Book, ledger: Ledger, day: date,
             items: Sequence[HeldAsset], evidence: str = '') -> List[Voucher]:
    """把资产划分为持有待售: 重分类 + 必要减值, 返回生成的凭证。

    幂等: 同一资产在同一分类日只生成一次; 已入账的跳过。
    `evidence` 写进凭证来源, 决议/协议编号不留空。
    """
    if day.day != _month_end(day).day:
        raise ContractError('持有待售分类日应为月末, 实为 %s' % day)
    _require_account(book, ledger, day, ASSET_ACCOUNT)
    _require_account(book, ledger, day, IMPAIRMENT_ACCOUNT)
    stamp = day.strftime('%Y%m%d')
    out: List[Voucher] = []
    for item in items:
        asset = item.asset
        if asset.org and getattr(ledger, 'org', '') and asset.org != ledger.org:
            raise ContractError('%s 属于 %s, 不在账套 %s' % (asset.id, asset.org, ledger.org))
        carrying = _carrying(asset, day)
        accumulated = accumulated_of(asset, day)
        # 重分类要用"含本月"的累计折旧; 本月折旧还没入账就重分类, 1602 会被多冲一次
        if asset.monthly_at(day.year, day.month) > 0                 and not ledger.submitted('DEP-%04d%02d' % (day.year, day.month)):
            raise ContractError('先计提 %d-%02d 折旧, 再划分为持有待售'
                                % (day.year, day.month))
        reclass_id = 'HFS-%s-%s' % (asset.id, stamp)
        if not ledger.submitted(reclass_id):
            voucher = Voucher(no='待售-%s-%s' % (asset.id, stamp), doc_id=reclass_id,
                              date=day, memo='划分为持有待售: %s' % asset.name,
                              lines=(Line(ASSET_ACCOUNT, carrying, asset.id),
                                     Line(ACCUMULATED_ACCOUNT, accumulated, asset.id),
                                     Line(FIXED_ACCOUNT, -asset.cost, asset.id)),
                              source='企业会计准则第42号(2017) 第十三条/第二十三条'
                                     + ('; 举证: %s' % evidence if evidence else ''))
            ledger.post(voucher)
            out.append(voucher)
        net = item.net_recoverable
        if net < carrying:
            loss = carrying - net
            impair_id = 'HFS-IMP-%s-%s' % (asset.id, stamp)
            if not ledger.submitted(impair_id):
                voucher = Voucher(no='待售减-%s-%s' % (asset.id, stamp), doc_id=impair_id,
                                  date=day, memo='持有待售减值: %s' % asset.name,
                                  lines=(Line(LOSS_ACCOUNT, loss, '持有待售减值'),
                                         Line(IMPAIRMENT_ACCOUNT, -loss, asset.id)),
                                  source='企业会计准则第42号(2017) 第十三条'
                                         + ('; 举证: %s' % evidence if evidence else ''))
                ledger.post(voucher)
                out.append(voucher)
    return out


def holding(ledger: Ledger, asset_id: str, day: date) -> tuple[Decimal, Decimal]:
    """该资产在持有待售科目上的(原账面价值, 已计提减值), 都按正数返回。"""
    carrying, impairment = Decimal('0.00'), Decimal('0.00')
    for (code, sub), amount in ledger.trial_balance(day).items():
        if sub != asset_id:
            continue
        if code == ASSET_ACCOUNT:
            carrying += amount
        elif code == IMPAIRMENT_ACCOUNT:
            impairment -= amount
    return money(carrying), money(impairment)


def _disposal_accounts(book: Book, ledger: Ledger, day: date) -> tuple[str, str]:
    """处置损益科目: 有"资产处置收益"就用它, 2007 前退回营业外收支。"""
    names = {a.name: a.code for a in ledger.coa(book, day)}
    gain = names.get('资产处置收益') or names.get('营业外收入')
    loss = names.get('资产处置损失') or names.get('资产处置收益') \
        or names.get('营业外支出')
    if not gain or not loss:
        raise ContractError('科目表缺处置损益科目, 无法确认持有待售处置损益')
    return gain, loss


def revalue(book: Book, ledger: Ledger, day: date, asset_id: str,
            fair_value: Decimal, costs_to_sell: Decimal = Decimal('0.00'),
            evidence: str = '') -> Voucher | None:
    """持有待售期间公允价值回升: 转回减值, 不超过已计提额, 也不超过分类时账面价值。

    持有待售期间不再计提折旧, 所以"原账面价值"就是 1481 的余额; 转回上限因此是
    已计提的 1482 余额, 不需要另存一份分类日快照。
    """
    if day.day != _month_end(day).day:
        raise ContractError('持有待售重估日应为月末, 实为 %s' % day)
    carrying, impairment = holding(ledger, asset_id, day)
    if carrying == 0:
        raise ContractError('%s 不在持有待售科目上, 不能重估' % asset_id)
    net = fair_value - costs_to_sell
    rise = net - (carrying - impairment)
    if rise <= 0 or impairment == 0:
        return None
    reverse = min(rise, impairment)
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFS-REV-%s-%s' % (asset_id, stamp)
    if ledger.submitted(doc_id):
        return None
    voucher = Voucher(no='待售转回-%s-%s' % (asset_id, stamp), doc_id=doc_id,
                      date=day, memo='持有待售减值转回: %s' % asset_id,
                      lines=(Line(IMPAIRMENT_ACCOUNT, reverse, asset_id),
                             Line(LOSS_ACCOUNT, -reverse, '持有待售减值转回')),
                      source='企业会计准则第42号(2017) 第十六条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    return voucher


def sell(book: Book, ledger: Ledger, day: date, asset_id: str,
         proceeds: Decimal, evidence: str = '') -> Voucher | None:
    """出售持有待售资产: 冲销 1481/1482, 差额进处置损益; 同一天重放不重复入账。"""
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFS-SELL-%s-%s' % (asset_id, stamp)
    if ledger.submitted(doc_id):
        return None
    carrying, impairment = holding(ledger, asset_id, day)
    if carrying == 0:
        raise ContractError('%s 不在持有待售科目上, 不能出售' % asset_id)
    gain_account, loss_account = _disposal_accounts(book, ledger, day)
    net = carrying - impairment
    result = money(proceeds - net)
    lines = [Line('1002', proceeds),
             Line(IMPAIRMENT_ACCOUNT, impairment, asset_id),
             Line(ASSET_ACCOUNT, -carrying, asset_id)]
    if result > 0:
        lines.append(Line(gain_account, -result, '持有待售处置'))
    elif result < 0:
        lines.append(Line(loss_account, -result, '持有待售处置'))
    voucher = Voucher(no='待售售出-%s-%s' % (asset_id, stamp), doc_id=doc_id,
                      date=day, memo='出售持有待售资产: %s' % asset_id,
                      lines=tuple(lines),
                      source='企业会计准则第42号(2017) 第十九条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    return voucher


def _month_end(day: date) -> date:
    import calendar
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
