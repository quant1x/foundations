# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""期间与年度结转。

月末把损益类科目清零, 差额进"本年利润"; 年末把"本年利润"转入"利润分配"。
结转凭证与业务凭证同等对待 —— 一样进台账、一样受期间锁约束、一样可回溯。
"""

from __future__ import annotations

import calendar
import sys
from pathlib import Path

from mpr.yaml import loads
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import List

from .contracts import Book
from .assets import accrue_depreciation, load_assets
from .deferred import accrue as accrue_deferred
from .fx import revalue
from .levy import accrue_income_tax, accrue_stamp_duty, accrue_surcharges
from .ledger import Ledger, Line, Voucher


class ClosingError(ValueError):
    """结转前置条件不满足。"""


def _code(book: Book, ledger: Ledger, day: date, name) -> str:
    """查科目码: 按名称取科目编码, 名字随制度变, 允许给一组候选名

    :param book: 账套
    :param ledger: 账簿
    :param day: 查询日
    :param name: 科目名或候选名
    :return: 科目编码
    :raises ClosingError: 该日科目表里没有这些名字
    """
    names = (name,) if isinstance(name, str) else tuple(name)
    for acc in ledger.coa(book, day):
        if acc.name in names:
            return acc.code
    raise ClosingError('%s 的科目表中找不到"%s"' % (day, '/'.join(names)))


def pnl_codes(book: Book, ledger: Ledger, day: date) -> List[str]:
    """列损益科目: 该日科目表里类别为损益的科目编码

    :param book: 账套
    :param ledger: 账簿
    :param day: 查询日
    :return: 科目编码列表
    """
    return [a.code for a in ledger.coa(book, day) if a.category == '损益']


def open_books(book: Book, ledger: Ledger, day: date, capital: Decimal,
               bank: str | None = '', cash: Decimal = Decimal('1000.00')) -> Voucher:
    """建账: 记期初投入资本 (银行加备用金)

    没有这一步, 资产负债表上资产没有来源。

    :param book: 账套
    :param ledger: 账簿
    :param day: 建账日
    :param capital: 银行投入的资本
    :param bank: 银行科目编码; 空表示按名称自动取
    :param cash: 备用金金额
    :return: 建账凭证
    :raises ClosingError: 科目表里找不到现金或银行存款科目
    """
    # 科目名随制度变: 2001 制度与两则两制叫"现金", 2007 后叫"库存现金"
    names = {a.name: a.code for a in ledger.coa(book, day)}
    cash_code = names.get('库存现金') or names.get('现金')
    if cash_code is None:
        raise ClosingError('%s 的科目表中找不到现金科目' % day)
    bank = bank or names.get('银行存款')
    if bank is None:
        raise ClosingError('%s 的科目表中找不到银行存款科目' % day)
    # 证券 2003 号(财会〔2003〕32 号)的科目表把它叫"实收资本或股本"
    line_capital = _code(book, ledger, day, ('实收资本', '实收资本或股本', '业主投资'))
    voucher = Voucher(no='建-%s' % day.strftime('%Y%m%d'), doc_id='OPENING',
                      date=day, memo='期初投入资本',
                      lines=(Line(bank, capital), Line(cash_code, cash),
                             Line(line_capital, -(capital + cash))))
    ledger.post(voucher)
    return voucher


def migrate(book: Book, ledger: Ledger, day: date) -> Voucher | None:
    """制度切换重分类: 把旧科目余额搬到新科目, 旧科目清零

    只搬资产 / 负债 / 权益 —— 损益在年末已经结平。这条凭证是切换期「三方勾稽」的第二方, 第一方是上期报表, 第三方是本期期初余额。

    :param book: 账套
    :param ledger: 账簿
    :param day: 切换日
    :return: 重分类凭证; 无事可做时返回 `None`
    :raises ClosingError: 旧科目有余额却无处可去
    """
    prev = day - timedelta(days=1)
    industry = getattr(ledger, 'industry', '')
    if day <= min(r.span.start for r in book.regimes):
        return None            # 账套起点, 没有上一制度可搬
    old, new = book.regime(prev, industry), book.regime(day, industry)
    if old.id == new.id:
        return None
    mapping = _migration(book, old.id, new.id, industry)
    if ledger.submitted('MIGRATE-%s' % day):
        return None            # 重放时该切换凭证仍在账上, 不能重复生成
    lines: list[Line] = []
    extensions = getattr(ledger, 'extensions', {})
    if mapping:
        # 显式映射: 按(旧制度, 行业)给的表搬, 不按代码猜同码不同义
        for row in mapping:
            balance = ledger.balance_of(row.source, prev)
            if balance == 0:
                continue
            if row.source in extensions:
                continue      # 自设科目没有法定去处, 原样结转
            if not row.target:
                # out_of_scope / unmappable: 旧科目有余额却无处可去, 拒绝而不是硬塞
                raise ClosingError('%s 的 %s %s 不能迁入 %s(%s): %s'
                                   % (old.name, row.source, row.source_name, new.name,
                                      row.strategy, row.note))
            lines += [Line(row.source, -balance), Line(row.target, balance)]
        if not lines:
            return None
        voucher = Voucher(no='重-%s' % day.strftime('%Y%m%d'), doc_id='MIGRATE-%s' % day,
                          date=day, memo='制度切换重分类', lines=tuple(lines),
                          source=mapping.source)
        ledger.post(voucher)
        return voucher
    # 没有任何显式表时, 先看账上有没有更早制度的余额: 中间那次切换没做, 只查当期科目表
    # 会漏掉它们 —— 余额留在账上却不在任何一张报表里, 是最难发现的一类丢数
    for acc in ledger.coa(book, day):
        for src in acc.migrated_from:
            balance = ledger.balance_of(src, prev)
            if balance == 0:
                continue
            lines += [Line(src, -balance), Line(acc.code, balance)]
    if not lines:
        if not mapping:
            known = {acc.code for acc in ledger.coa(book, day)}
            stranded = sorted({line.account for v in ledger.vouchers for line in v.lines
                               if line.account not in known
                               and line.account not in extensions
                               and ledger.balance_of(line.account, prev) != 0})
            if stranded:
                raise ClosingError('%s 切换到 %s 之前有 %d 个科目余额没有去处'
                                   '(缺迁移表, 或中间那次切换没做): %s'
                                   % (day, new.name, len(stranded), '/'.join(stranded[:8])))
            if new.coa_base == old.id:
                # 只增设科目的切换: 余额原样结转; 但本制度新增的科目如果和账套自设科目同名,
                # 说明办法把这家企业原先只能自设的科目正式编号了, 按名字改挂过去
                return _adopt_extensions(book, ledger, old, prev, day, extensions, new)
        # 有余额却没搬: 说明既没有显式迁移表、科目上也没有 lineage。静默跳过会让旧科目
        # 留在新制度里, 报表按新科目表取数时整块读不出来 —— 宁可拒绝
        leftover = [acc for acc in ledger.coa(book, prev) if ledger.balance_of(acc.code, prev)]
        if leftover:
            raise ClosingError('%s 切换到 %s 缺迁移表(旧制度 %s 仍有 %d 个科目有余额)'
                               % (day, new.name, old.name, len(leftover)))
        return None
    voucher = Voucher(no='重-%s' % day.strftime('%Y%m%d'), doc_id='MIGRATE-%s' % day,
                      date=day, memo='制度切换重分类', lines=tuple(lines),
                      source='财会〔2006〕3 号 首次执行企业会计准则')
    ledger.post(voucher)
    return voucher


def _adopt_extensions(book: Book, ledger, old, prev: date, day: date, extensions, new):
    """改挂自设科目: 行业办法把原先自设的科目正式编号后, 把同名自设科目的余额改挂到法定科目

    只按名称完全相同匹配, 且只在本次切换新增的科目里找; 一条自设科目对上多个法定科目时拒绝, 不做猜测。

    :param book: 账套
    :param ledger: 账簿
    :param old: 旧制度
    :param prev: 切换前一日
    :param day: 切换日
    :param extensions: 账套自设科目
    :param new: 新制度
    :return: 改挂凭证; 无余额可挂时返回 `None`
    :raises ClosingError: 自设科目对上多个同名法定科目
    """
    old_codes = {acc.code for acc in book.coa_of(old.id)}
    fresh = [acc for acc in book.coa_of(new.id) if acc.code not in old_codes]
    lines = []
    for code, ext in extensions.items():
        balance = ledger.balance_of(code, prev)
        if not balance:
            continue
        hits = [acc for acc in fresh if acc.name == ext.name]
        if len(hits) > 1:
            raise ClosingError('%s 切换到 %s: 自设科目 %s %s 对上了 %d 个同名的法定科目(%s), 无法判断'
                               % (prev, new.name, code, ext.name, len(hits),
                                  '/'.join(a.code for a in hits)))
        if len(hits) == 1:
            lines += [Line(code, -balance), Line(hits[0].code, balance)]
    if not lines:
        return None
    voucher = Voucher(no='改挂-%s' % day.strftime('%Y%m%d'), doc_id='ADOPT-%s' % day,
                      date=day, memo='自设科目改挂法定科目', lines=tuple(lines),
                      source='%s 增设科目' % new.name)
    ledger.post(voucher)
    return voucher


def _migration(book: Book, old: str, new: str, industry: str):
    """取迁移表: 按 (旧制度, 新制度, 行业) 找显式迁移表

    :param book: 账套
    :param old: 旧制度代号
    :param new: 新制度代号
    :param industry: 行业
    :return: 迁移表; 没有则返回 `None`, 退回科目自带的 lineage
    """
    path = Path(book.root) / 'coa' / 'migrations'
    for item in sorted(path.glob('*.yaml')) if path.exists() else []:
        raw = loads(item.read_text(encoding='utf-8')).value or []
        for row in raw:
            if (row.get('from'), row.get('to'), row.get('industry')) == (old, new, industry):
                where = '%s %s→%s/%s' % (item.name, old, new, industry)
                table = _MigrationTable([_row(r, where) for r in row['accounts']],
                                        row.get('source', ''))
                return table
    return None


# merge 就近合并 / split 拆到多个新科目 / industry_ext 行业办法专设 /
# extension 由账套自设科目承接(无国家编码) / out_of_scope 不属本制度边界 /
# unmappable 需人工决策
_STRATEGIES = {'merge', 'split', 'industry_ext', 'extension', 'out_of_scope', 'unmappable'}
_NO_TARGET = {'extension', 'out_of_scope', 'unmappable'}


@dataclass(frozen=True)
class _MigrationRow:
    """一条迁移规则: 旧科目去哪、用什么策略、为什么。"""
    source: str
    source_name: str
    target: str
    target_name: str
    strategy: str
    note: str = ''


def _row(raw: dict, where: str) -> _MigrationRow:
    """读一条规则: 把字典转成 `_MigrationRow` 并校验策略与目标科目

    :param raw: 规则字典
    :param where: 出处, 用在报错信息里
    :return: 迁移规则
    :raises ContractError: 策略不认识, 或该策略缺 `target_code`
    """
    from .asof import ContractError
    strategy = str(raw.get('strategy') or 'merge')
    if strategy not in _STRATEGIES:
        raise ContractError('%s: 未知 strategy %s(仅 %s)'
                            % (where, strategy, '/'.join(sorted(_STRATEGIES))))
    target = str(raw.get('target_code') or '')
    if not target and strategy not in _NO_TARGET:
        raise ContractError('%s: %s 策略的科目 %s 缺 target_code'
                            % (where, strategy, raw.get('source_code')))
    return _MigrationRow(source=str(raw['source_code']), source_name=str(raw.get('source_name', '')),
                         target=target, target_name=str(raw.get('target_name', '')),
                         strategy=strategy, note=str(raw.get('note', '')))


class _MigrationTable(list):
    """迁移表: 一组旧码 → 新码的规则, 附带来源说明。"""

    def __init__(self, rows, source: str):
        """构造: 记下规则与来源说明

        :param rows: 迁移规则
        :param source: 出处
        """
        super().__init__(rows)
        self.source = source


def close_month(book: Book, ledger: Ledger, year: int, month: int) -> Voucher | None:
    """结转当月: 把损益类科目清零, 差额进本年利润

    当月无损益发生则不生成凭证, 但期间仍锁定。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :return: 结转凭证; 无损益可结时为 `None`
    """
    if ledger.is_closed(year, month):
        return None
    last = calendar.monthrange(year, month)[1]
    as_of = date(year, month, last)
    balances = {code: ledger.balance_of(code, as_of) for code in pnl_codes(book, ledger, as_of)}
    balances = {k: v for k, v in balances.items() if v != 0}
    voucher = None
    if balances:
        profit = _code(book, ledger, as_of, ('本年利润', '收支差额', '本年应税所得'))
        # 税后列支费用(个体工商户 521)不进应税所得: 制度要求年末转入"留存利润",
        # 这里按月直接转, 免得月中先混进应税所得、年末再倒出来
        after_tax = {a.code for a in ledger.coa(book, as_of) if a.name == '税后列支费用'}
        normal = {c: b for c, b in balances.items() if c not in after_tax}
        special = {c: b for c, b in balances.items() if c in after_tax}
        lines = [Line(code, -bal) for code, bal in normal.items()]
        if normal:
            lines.append(Line(profit, sum(normal.values(), Decimal('0.00'))))
        lines += [Line(code, -bal) for code, bal in special.items()]
        if special:
            retained = _code(book, ledger, as_of, ('留存利润',))
            lines.append(Line(retained, sum(special.values(), Decimal('0.00'))))
        voucher = Voucher(no='结-%04d%02d' % (year, month),
                          doc_id='CLOSE-%04d%02d' % (year, month), date=as_of,
                          memo='结转本月损益', lines=tuple(lines),
                          source='企业会计准则 第30号 财务报表列报')
        ledger.post(voucher)
    ledger.close_period(year, month)
    return voucher


def close_year(book: Book, ledger: Ledger, year: int) -> Voucher | None:
    """年结: 把本年利润转入利润分配

    年结凭证属于 12 月账: 先临时反结账, 入账后再结回去。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :return: 年结凭证; 本年利润余额为零时为 `None`
    :raises ClosingError: 12 月尚未结转
    """
    if not ledger.is_closed(year, 12):
        raise ClosingError('%d 年 12 月尚未结转, 不能年结' % year)
    as_of = date(year, 12, 31)
    profit_code = _code(book, ledger, as_of, ('本年利润', '收支差额', '本年应税所得'))
    balance = ledger.balance_of(profit_code, as_of)
    if balance == 0:
        return None
    retained = _code(book, ledger, as_of, ('利润分配', '收支差额分配', '留存利润'))
    voucher = Voucher(no='年-%04d' % year, doc_id='YEAR-%04d' % year, date=as_of,
                      memo='结转本年利润', lines=(Line(profit_code, -balance),
                                                  Line(retained, balance)),
                      source='企业会计准则 第30号 财务报表列报')
    # 年结凭证属于 12 月账: 临时反结账 -> 入账 -> 重新结账, 属于年度结转的固定动作
    ledger.reopen_period(year, 12)
    try:
        ledger.post(voucher)
    finally:
        ledger.close_period(year, 12)
    return voucher


def close_all(book: Book, ledger: Ledger, region: str | None = None,
              rules=None, assets=None, flows=None, fx=None,
              currency: str = 'CNY', until: date | None = None,
              region_of=None) -> list[Voucher]:
    """顺序结转: 逐月计提与结转, 年末再年结

    `until` 用于把期间推进到指定年份 (例如账上业务停在 2019, 但要出到 2026 的报表)。年份必须连续: 中间没有业务的年份也要走一遍, 否则制度切换的重分类会被跳过。

    :param book: 账套
    :param ledger: 账簿
    :param region: 地区代号
    :param rules: 规则集; `None` 表示现读
    :param assets: 固定资产台账; `None` 表示现读
    :param flows: `(合同列表, 付款列表)`
    :param fx: 汇率册; 给了才做期末重估
    :param currency: 账套本位币
    :param until: 推到该年份
    :param region_of: 日期到地区代号的函数, 用于迁移后按当期属地取地方口径
    :return: 本轮生成的凭证列表
    """
    if rules is None:
        from .rules import RuleBook
        rules = RuleBook.load()
    if assets is None:
        assets = load_assets()
    # 年份必须连续: 中间没有业务的年份也要走一遍, 否则制度切换的重分类会被跳过
    if not ledger.vouchers:
        return []
    last = max(v.date.year for v in ledger.vouchers)
    if until is not None:
        last = max(last, until.year)
    years = list(range(min(v.date.year for v in ledger.vouchers), last + 1))
    out: list[Voucher] = []
    for year in years:
        # 同一年内的计提/结转都在该年适用的准则下进行(小企业取 5xxx 规则)
        from .rules import reset_regime, use_regime
        token = use_regime(ledger.accounting_regime(date(year, 12, 31)))
        try:
            v = migrate(book, ledger, date(year, 1, 1))
            if v:
                out.append(v)
            # 有业务的年份必须逐月走到 12 月: 即使某月无发生, 期间也要锁上, 否则年结无依据
            for month in range(1, 13):
                if ledger.is_closed(year, month):
                    continue          # 已结账月份不再重算(重放时保持既有结果)
                if fx is not None:
                    adjustment = revalue(book, rules, ledger, fx, year, month, currency)
                    if adjustment:
                        out.append(adjustment)
                stamp = accrue_stamp_duty(book, rules, ledger, flows[0] if flows else (), year,
                                          month, fx=fx, currency=currency)
                if stamp:
                    out.append(stamp)
                month_end = date(year, month, calendar.monthrange(year, month)[1])
                active_region = region_of(month_end) if region_of else region
                surtax = accrue_surcharges(book, rules, ledger, year, month, active_region)
                if surtax:
                    out.append(surtax)
                dep = accrue_depreciation(book, rules, ledger, assets, year, month)
                if dep:
                    out.append(dep)
                tax = accrue_income_tax(book, rules, ledger, year, month)
                if tax:
                    out.append(tax)
                if month == 12 and ledger.accounting_regime(date(year, 12, 31)) != 'small_enterprise':
                    # 小企业会计准则不确认递延所得税
                    deferred = accrue_deferred(book, rules, ledger, assets, year)
                    if deferred:
                        out.append(deferred)
                v = close_month(book, ledger, year, month)
                if v:
                    out.append(v)
            y = close_year(book, ledger, year)
            if y:
                out.append(y)
        finally:
            reset_regime(token)
    return out


def main() -> int:
    """跑一遍: 导入示例批次、建账并结转, 打印本年利润与利润分配余额

    :return: 退出码; 借贷不平返回 1
    """
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE, Importer
    from .rules import RuleBook

    book, ledger = Book.load(), Ledger()
    Importer(book, RuleBook.load(), ledger, flows=load_flows(), fx=FxBook.load()).import_batch(load_documents(FIXTURE))
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    closed = close_all(book, ledger)
    last = max(v.date for v in ledger.vouchers)
    print('结转凭证 %d 张' % len(closed))
    print('本年利润余额: %s' % ledger.balance_of(_code(book, ledger, last, '本年利润')))
    print('利润分配余额: %s' % ledger.balance_of(_code(book, ledger, last, '利润分配')))
    debit, credit = ledger.total()
    print('全账 借 %s / 贷 %s %s' % (debit, credit, '平衡' if debit == credit else '不平'))
    return 0 if debit == credit else 1


if __name__ == '__main__':
    sys.exit(main())
