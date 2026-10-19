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
  `1482 持有待售资产减值准备`; 不低于则不确认。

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


def _month_end(day: date) -> date:
    import calendar
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
