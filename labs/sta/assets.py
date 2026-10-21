# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""固定资产与折旧。

折旧是典型的"无票月度业务": 没有票据, 但每月必须计提。规则三条:
- 当月增加的固定资产, 当月不提, 次月起提;
- 直线法, 月折旧额 = 原值 × (1 - 残值率) ÷ 使用月数;
- 提足后不再计提(累计折旧不超过可折旧总额)。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Sequence

import yaml

from .asof import as_date
from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher
from .rules import RuleBook

ASSETS_PATH = Path(__file__).parent / 'data' / 'assets.yaml'


@dataclass(frozen=True)
class FixedAsset:
    id: str
    name: str
    cost: Decimal          # 原值(含不可抵扣的进项)
    start: date            # 启用日期
    years: int
    salvage_rate: Decimal  # 残值率
    tax_years: int = 10            # 税法最低折旧年限, 用于计税基础
    org: str = ''                  # 所属会计主体
    disposed: date | None = None   # 处置日, 处置后不再计提
    # 以下四项给固定资产明细表(民航企 16 表)用: 一张卡片就是一行台账
    category: str = '设备'         # 飞机/发动机/房屋建筑物/跑道滑行道/车辆/设备/模拟机/特种车辆/其他
    usage: str = '生产用'          # 生产用/非生产用/租出/未使用/不需用/土地
    acquired: str = '购入'         # 购入/融资租入/盘盈/其他
    disposal_kind: str = '报废清理'  # 报废清理/盘亏/其他
    wet_lease: bool = False        # 湿租(连人带机租入), 原值单列一行

    @property
    def depreciable(self) -> Decimal:
        """可折旧总额 = 原值 × (1 - 残值率)。"""
        return money(self.cost * (Decimal('1') - self.salvage_rate))

    @property
    def months(self) -> int:
        return self.years * 12

    @property
    def monthly(self) -> Decimal:
        """月折旧额(四舍五入到分); 最后一期用差额补齐, 见 monthly_at。"""
        return money(self.depreciable / self.months)

    def month_index(self, year: int, month: int) -> int:
        """启用次月为第 1 个月; 不在计提区间返回 0。"""
        start_year, start_month = (self.start.year, self.start.month + 1) \
            if self.start.month < 12 else (self.start.year + 1, 1)
        idx = (year - start_year) * 12 + (month - start_month) + 1
        return idx if 1 <= idx <= self.months else 0

    def elapsed_months(self, day: date) -> int:
        """自启用次月起的月数(启用当月不计)。"""
        return max(0, (day.year - self.start.year) * 12 + (day.month - self.start.month))

    def tax_accumulated(self, day: date) -> Decimal:
        """税法口径累计折旧: 直线法、同残值率、tax_years; 处置后与资产同步清零。"""
        if self.disposed and (day.year, day.month) >= (self.disposed.year, self.disposed.month):
            return self.depreciable
        months = self.elapsed_months(day)
        if months <= 0:
            return Decimal('0.00')
        tax_months = self.tax_years * 12
        if months >= tax_months:
            return self.depreciable
        return money(self.depreciable * months / tax_months)

    def monthly_at(self, year: int, month: int) -> Decimal:
        """当期应提折旧; 已处置或未启用则为 0, 末期用差额补齐。"""
        if self.disposed and (year, month) >= (self.disposed.year, self.disposed.month):
            return Decimal('0.00')
        idx = self.month_index(year, month)
        if idx == 0:
            return Decimal('0.00')
        if idx < self.months:
            return self.monthly
        return money(self.depreciable - self.monthly * (self.months - 1))


def assets_from_rows(rows) -> List[FixedAsset]:
    """把 YAML 里的卡片字典转成 `FixedAsset`; 台账既可以在独立文件里, 也可以挂在账套文件的 `assets:` 段。"""
    return [FixedAsset(id=str(r['id']), name=str(r['name']), cost=money(r['cost']),
                       start=as_date(r['start']), years=int(r['years']),
                       salvage_rate=Decimal(str(r['salvage_rate'])),
                       tax_years=int(r.get('tax_years', 10)),
                       org=str(r.get('org', '')),
                       disposed=as_date(r['disposed']) if r.get('disposed') else None,
                       category=str(r.get('category', '设备')),
                       usage=str(r.get('usage', '生产用')),
                       acquired=str(r.get('acquired', '购入')),
                       disposal_kind=str(r.get('disposal_kind', '报废清理')),
                       wet_lease=bool(r.get('wet_lease', False)))
            for r in rows or []]


def load_assets(path: Path = ASSETS_PATH, org: str | None = None) -> List[FixedAsset]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    return [c for c in assets_from_rows(raw) if not org or c.org == org]


def accrue_depreciation(book: Book, rules: RuleBook, ledger: Ledger,
                        assets: Sequence[FixedAsset], year: int, month: int) -> Voucher | None:
    """计提当月折旧; 全月无折旧额则不生成凭证。

    已划分为持有待售的资产从**次月**起不再计提(CAS 42): 以账上 1481 分录的 `sub`
    作为资产标记, 分类当月的折旧照提, 次月起跳过。
    """
    day = date(year, month, calendar.monthrange(year, month)[1])
    era = rules.of('depreciation').era(day)
    expense, accumulated = era.accounts['expense'], era.accounts['accumulated']

    skip = {line.sub for voucher in ledger.vouchers
            if (voucher.date.year, voucher.date.month) < (year, month)
            for line in voucher.lines
            if line.account == '1481' and line.sub}
    total = Decimal('0.00')
    for asset in assets:
        if asset.id in skip:
            continue
        total += asset.monthly_at(year, month)
    if total <= 0:
        return None
    voucher = Voucher(no='折-%04d%02d' % (year, month), doc_id='DEP-%04d%02d' % (year, month),
                      date=day, memo='计提折旧',
                      lines=(Line(expense, total, '折旧费'),
                             Line(accumulated, -total)),
                      source=era.source)
    ledger.post(voucher)
    return voucher
