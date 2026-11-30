# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""契约自检: A1 越界、A2 禁用科目、A3 出处覆盖、A10 票种时效。

用法(仓库根):

    python -m labs.sta.validate

退出码 0 表示全部通过; 非 0 表示有失败项。这里不记账、不生成凭证 ——
先把"规则是否自洽"钉死, 再谈过账。
"""

from __future__ import annotations

import sys
from datetime import date, timedelta

from .asof import ContractError
from .contracts import Book
from .flows import load_flows
from .fx import FxBook

START, END = date(2006, 1, 1), date(2026, 12, 31)


def check_regime_coverage(book: Book) -> list[str]:
    """每个月初都必须解析到唯一制度, 不允许空洞或重叠。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs, day = [], START
    while day <= END:
        try:
            book.regime(day)
        except ContractError as e:
            errs.append('A0 制度覆盖: %s' % e)
        day = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
    return errs

def check_tax_coverage(book: Book) -> list[str]:
    """每个月初都必须解析到增值税税率, 不允许空洞或重叠。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs, day = [], START
    while day <= END:
        try:
            book.tax(day, 'vat')
        except ContractError as e:
            errs.append('A0 税率覆盖: %s' % e)
        day = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
    return errs

def check_a1(book: Book) -> list[str]:
    """越界: 用错时点的科目。编码可跨制度重名, 因此按 编码+名称 判定。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    for day, code, name, why in [
        (date(2006, 6, 30), '2221', '应交税费', '2006 年的账用了 2007 的应交税费'),
        (date(2006, 6, 30), '2211', '应付职工薪酬', '2006 年的账用了 2007 的应付职工薪酬'),
        (date(2026, 6, 30), '2171', '应交税金', '2026 年的账用了 2001 制度的应交税金'),
        (date(2026, 6, 30), '2151', '应付工资', '2026 年的账用了 2001 制度的应付工资'),
    ]:
        try:
            account = book.account(day, code)
        except ContractError:
            continue
        if account.name == name:
            errs.append('A1 越界: %s %s 应被拒绝(%s)' % (code, name, why))
    return errs


def check_a2(book: Book) -> list[str]:
    """当期科目表与后续新增科目必须互斥; 命中即为时空穿越。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    for day in (date(2006, 6, 30), date(2012, 6, 30), date(2026, 6, 30)):
        now = {a.code for a in book.coa(day)}
        later = book.later_accounts(day)
        leaked = now & set(later)
        if leaked:
            errs.append('A2 禁用科目: %s 当期出现后续科目 %s'
                        % (day, ', '.join('%s %s' % (c, later[c].name) for c in sorted(leaked))))
    return errs

def check_a3(book: Book) -> list[str]:
    """每条契约都要有可核对的出处; 未核实的单独计数提醒, 不阻断。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    records = [('制度', r.id, r.source) for r in book.regimes]
    records += [('科目', '%s/%s' % (a.code, a.name), a.source) for a in book.all_accounts()]
    records += [('税率', t.id, t.source) for t in book.taxes]
    records += [('票种', d.id, d.source) for d in book.doc_kinds]
    for kind, key, source in records:
        if not source or not str(source).strip():
            errs.append('A3 出处缺失: %s %s' % (kind, key))
    return errs

def check_a10(book: Book) -> list[str]:
    """票种时效: 票据日期早于该票种问世, 必须拒绝。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    cases = [(date(2010, 6, 30), 'fully_digital', '全电发票在 2010 年还不存在'),
             (date(2015, 6, 30), 'vat_e_general', '电子普通发票在 2015 年年中还未推行'),
             (date(2026, 6, 30), 'vat_special', '专票在 2026 年仍有效')]
    for day, kind, why in cases:
        try:
            book.doc_kind(day, kind)
            ok = kind == 'vat_special'
        except ContractError:
            ok = kind != 'vat_special'
        if not ok:
            errs.append('A10 票种时效: %s @ %s 判定错误(%s)' % (kind, day, why))
    return errs

def check_a11(book: Book) -> list[str]:
    """A11 地方政策不得越权: 只能落在 delegated 税目上, 且必须能对上全国基准。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .asof import Span
    from .contracts import LocalPolicy, assert_delegated

    errs = []
    for p in book.local:
        try:
            base = book.tax(p.span.start, p.tax).base
        except ContractError as e:
            errs.append('A11 地方政策 %s 无全国基准: %s' % (p.id, e))
            continue
        if not base.delegated:
            errs.append('A11 越权: %s 调整了非可裁量税目 %s' % (p.id, p.tax))
        if p.action == 'rate' and not (0 <= p.value <= base.rate):
            errs.append('A11 越界: %s 指定税率 %s 不在 (0, %s] 区间'
                        % (p.id, p.value, base.rate))

    # 越权探针: 人为造一条改增值税的地方政策, 必须被闸门拒绝
    probe = LocalPolicy(id='probe', region='310000', tax='vat',
                        span=Span(date(2019, 1, 1), date(2019, 12, 31)),
                        action='halve', value=0, source='probe')
    try:
        assert_delegated(book.tax(date(2019, 6, 1), 'vat').base, probe)
        errs.append('A11 闸门失效: 改增值税的地方政策未被拒绝')
    except ContractError:
        pass
    return errs

def check_a5(book: Book) -> list[str]:
    """A5 跨期连续: 损益必须结平, 资产 = 负债 + 所有者权益, 年结后本年利润归零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all, open_books
    from .rules import RuleBook

    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    close_all(book, ledger, flows=load_flows(), fx=FxBook.load())

    last = max(v.date for v in ledger.vouchers)
    coa = book.coa(last)
    errs = []
    for acc in coa:
        if acc.category == '损益' and ledger.balance_of(acc.code) != 0:
            errs.append('A5 损益未结平: %s %s 余额 %s'
                        % (acc.code, acc.name, ledger.balance_of(acc.code)))

    def total(category: str) -> Decimal:
        """汇总某类科目的余额合计。

        :param category: 科目类别, 如「资产」
        :return: 该类科目余额之和
        """
        return sum((ledger.balance_of(a.code) for a in coa if a.category == category),
                   Decimal('0.00'))

    assets, liabilities, equity = total('资产'), -total('负债'), -total('所有者权益')
    if assets != liabilities + equity:
        errs.append('A5 资产负债表不平: 资产 %s ≠ 负债 %s + 权益 %s'
                    % (assets, liabilities, equity))
    profit = [a.code for a in coa if a.name == '本年利润'][0]
    if ledger.balance_of(profit) != 0:
        errs.append('A5 年末本年利润未归零: %s' % ledger.balance_of(profit))
    if not any(v.memo == '制度切换重分类' for v in ledger.vouchers):
        errs.append('A5 缺少 2007 制度切换的重分类凭证')
    return errs

def check_a12(book: Book) -> list[str]:
    """A12 报表勾稽: 三个时点的资产负债表都必须平, 且留抵税额列在资产侧。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all, open_books
    from .reports import balance_sheet
    from .rules import RuleBook

    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    close_all(book, ledger, flows=load_flows(), fx=FxBook.load())

    errs = []
    for day in (date(2006, 12, 31), date(2007, 12, 31), date(2026, 12, 31)):
        rep = balance_sheet(book, ledger, day)
        totals = {r.label: r.amount for r in rep.totals}
        if totals['资产合计'] != totals['负债和所有者权益合计']:
            errs.append('A12 %s 资产负债表不平: %s ≠ %s'
                        % (day, totals['资产合计'], totals['负债和所有者权益合计']))
    return errs

def check_a13(book: Book) -> list[str]:
    """A13 附加税费: 计提额 = 应纳增值税 × 当期（含地方）费率之和, 且地方口径确实更低。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .filing import of as vat_period
    from .levy import accrue_surcharges, rate_detail
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    rules = RuleBook.load()
    day = date(2019, 9, 30)
    totals = {}
    for region in (None, '310000'):
        ledger = Ledger()
        _importer(book, rules, ledger).import_batch(load_documents(FIXTURE))
        period = vat_period(ledger, 2019, 9)
        if period is None:
            return ['A13 2019-09 没有增值税申报记录']
        payable = period.payable
        voucher = accrue_surcharges(book, rules, ledger, 2019, 9, region)
        accrued = sum((l.amount for l in voucher.lines if l.amount > 0), Decimal('0.00'))             if voucher else Decimal('0.00')
        # 逐税种分别四舍五入后再相加, 与计提实现保持一致
        expected = sum((money(payable * Decimal(str(r))) for _, r in rate_detail(book, day, region)),
                       Decimal('0.00'))
        totals[region] = accrued
        if accrued != expected:
            # 费率是多档(sum 里逐档取用), 消息里只给应纳与期望, 不列单档费率
            errs = ['A13 %s 附加税费 %s ≠ 应纳 %s, 期望 %s'
                    % (region or '法定', accrued, payable, expected)]
            return errs
    if not totals['310000'] < totals[None]:
        return ['A13 上海口径(%s)未低于法定(%s), 地方政策未生效' % (totals['310000'], totals[None])]
    return []

def check_a14(book: Book) -> list[str]:
    """A14 申报口径: 留抵逐月结转、应纳额计算正确、累计已缴不超过累计应纳。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .filing import series
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    rows = series(ledger, max(v.date for v in ledger.vouchers))
    errs, paid_total, payable_total = [], Decimal('0.00'), Decimal('0.00')
    for i, p in enumerate(rows):
        prev = rows[i - 1].closing_credit if i else Decimal('0.00')
        if p.opening_credit != prev:
            errs.append('A14 %d-%02d 期初留抵 %s ≠ 上期期末 %s'
                        % (p.year, p.month, p.opening_credit, prev))
        net = p.opening_credit + p.input - p.transfer - p.output
        if p.payable != (abs(net) if net < 0 else Decimal('0.00')):
            errs.append('A14 %d-%02d 应纳额 %s 与 (期初+进项-转出-销项) %s 不符'
                        % (p.year, p.month, p.payable, net))
        paid_total += p.paid
        payable_total += p.payable
    if paid_total > payable_total:
        errs.append('A14 累计已缴 %s 超过累计应纳 %s' % (paid_total, payable_total))
    return errs

def check_a15(book: Book) -> list[str]:
    """A15 折旧: 当月增加不提、次月起提、累计不超可折旧总额、提足即止。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .assets import load_assets

    errs = []
    for asset in load_assets():
        if asset.month_index(asset.start.year, asset.start.month) != 0:
            errs.append('A15 %s 启用当月即计提' % asset.id)
        nxt = (asset.start.year + (asset.start.month == 12), asset.start.month % 12 + 1)
        if asset.month_index(*nxt) != 1:
            errs.append('A15 %s 启用次月未起提' % asset.id)
        total = sum(asset.monthly_at(y, m) for y in range(2006, 2027) for m in range(1, 13))
        if total > asset.depreciable:
            errs.append('A15 %s 累计计提 %s 超过可折旧总额 %s'
                        % (asset.id, total, asset.depreciable))
        finished = (asset.start.year * 12 + asset.start.month - 1) + asset.months <= 2026 * 12 + 12
        if finished and total != asset.depreciable:
            errs.append('A15 %s 已提完但累计 %s ≠ 可折旧 %s'
                        % (asset.id, total, asset.depreciable))
    return errs

def check_a21(book: Book) -> list[str]:
    """A21 申报表勾稽: 主表各栏次必须满足表内算式(17=12-13+期初留抵, 19=11-18, 32=25+24-33)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .documents import load_documents
    from .filing import series, vat_lines
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    errs = []
    for period in series(ledger, max(v.date for v in ledger.vouchers)):
        v = vat_lines(ledger, period)
        if v['deductible_total'] != v['input'] - v['transfer'] + period.opening_credit:
            errs.append('A21 %d-%02d 第17栏不等于12-13+期初留抵' % (period.year, period.month))
        if v['actual_deducted'] != min(v['deductible_total'], v['output']):
            errs.append('A21 %d-%02d 第18栏不等于 min(17,11)' % (period.year, period.month))
        if v['payable'] != v['output'] - v['actual_deducted']:
            errs.append('A21 %d-%02d 第19栏不等于 11-18' % (period.year, period.month))
        if v['closing_credit'] != v['deductible_total'] - v['actual_deducted']:
            errs.append('A21 %d-%02d 第20栏不等于 17-18' % (period.year, period.month))
        if v['closing_unpaid'] != v['opening_unpaid'] + v['payable_total'] - v['paid']:
            errs.append('A21 %d-%02d 第32栏不等于 25+24-33' % (period.year, period.month))
    return errs

def check_a26(book: Book) -> list[str]:
    """A26 导出: 文件齐全、非空, 且内容与内存报表逐字一致(不允许第二套口径)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path

    from .documents import load_documents
    from .export import export_entity
    from .flows import load_flows
    from .importer import FIXTURE
    from .replay import build
    from .reports import balance_sheet
    from .rules import RuleBook

    ledger = build(book, RuleBook.load(), load_documents(FIXTURE), load_flows(), region='310000')
    as_of = date(2026, 12, 31)
    out = Path('temp/sta-export-check')
    files = export_entity(book, ledger, 'SH-01', as_of, out, '310000')
    errs = []
    for name in ('balance_sheet.md', 'income_statement.md', 'notes.md', 'vat_return.md',
                 'comparison.md', 'cashflow.md', 'trial_balance.csv'):
        path = files.get(name)
        if path is None or not path.exists() or path.stat().st_size == 0:
            errs.append('A26 缺少或空文件: %s' % name)
    if 'balance_sheet.md' in files:
        on_disk = files['balance_sheet.md'].read_text(encoding='utf-8').rstrip(chr(10))
        if on_disk != balance_sheet(book, ledger, as_of).render():
            errs.append('A26 导出的资产负债表与内存报表不一致')
    if 'trial_balance.csv' in files:
        rows = files['trial_balance.csv'].read_text(encoding='utf-8').strip().splitlines()
        if len(rows) - 1 != len(ledger.trial_balance(as_of)):
            errs.append('A26 试算平衡导出条数 %d 与账面 %d 不符'
                        % (len(rows) - 1, len(ledger.trial_balance(as_of))))
    return errs


def check_a32(book: Book) -> list[str]:
    """A32 外币应付: 入账与期末重估方向正确(负债增加为损失), 差额与预期一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    ledger = Ledger()
    _importer(book, rules, ledger, fx).import_batch(load_documents(FIXTURE))
    errs = []
    entry = next((v for v in ledger.vouchers if v.doc_id == 'D2019-1120'), None)
    if entry is None:
        return ['A32 外币赊购未入账']
    booked = sum((l.amount for l in entry.lines if l.account == '2202'), Decimal('0.00'))
    expected = -fx.to_cny(Decimal('3000.00'), date(2019, 11, 20), 'USD')
    if booked != expected:
        errs.append('A32 入账 %s ≠ -(3000 × 当日汇率) %s' % (booked, expected))

    close_all(book, ledger, rules=rules, flows=load_flows(), region='310000', fx=fx)
    key = ('2202', 'USD')
    if key not in ledger.fx_positions:
        return errs + ['A32 外币应付未登记头寸']
    fx_amount, cny, _ = ledger.fx_positions[key]
    target = money(fx_amount * fx.rate(date(2026, 12, 31), 'USD'))
    if cny != target:
        errs.append('A32 期末应付本位币 %s ≠ 原币 × 期末汇率 %s' % (cny, target))
    moved = money(fx_amount * (fx.rate(date(2026, 12, 31), 'USD')
                               - fx.rate(date(2019, 11, 20), 'USD')))
    if cny - booked != moved:
        errs.append('A32 应付汇兑差额 %s ≠ 原币 ×(期末 − 交易日)汇率 %s'
                    % (cny - booked, moved))
    return errs


def check_a63(book: Book) -> list[str]:
    """A63 合并现金流量表: 期末现金 = 各主体合计 = 合并资产负债表货币资金。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook
    from . import statements

    fx, day = FxBook.load(), date(2026, 12, 31)
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    flow = statements.consolidated_cashflow(book, ledgers, 2026, 'CNY', fx)
    total = sum((statements.cashflow(book, l, 2026, 'CNY', fx).closing_cash
                 for l in ledgers.values()), Decimal('0.00'))
    errs = []
    if flow.closing_cash != total:
        errs.append('A63 合并期末现金 %s ≠ 各主体合计 %s' % (flow.closing_cash, total))
    if flow.net + flow.fx_effect != flow.closing_cash - flow.opening_cash:
        errs.append('A63 三类净额 + 汇率影响 %s ≠ 期末 − 期初 %s'
                    % (flow.net + flow.fx_effect, flow.closing_cash - flow.opening_cash))
    if flow.fx_effect != 0:
        errs.append('A63 同一列报币种的合并出现了汇率影响 %s' % flow.fx_effect)
    sheet = statements.consolidated_balance_sheet(book, ledgers, day, 'CNY', fx)
    cash = Decimal('0.00')
    for name, rows in sheet.sections:
        if name == '资产':
            cash = sum((r.amount for r in rows if r.label in ('库存现金', '银行存款')),
                       Decimal('0.00'))
    if cash != flow.closing_cash:
        errs.append('A63 合并货币资金 %s ≠ 现金流量表期末 %s' % (cash, flow.closing_cash))
    return errs


def check_a64(book: Book) -> list[str]:
    """A64 合并现金流量表内部收付抵消: 每笔抵消可溯源到双边凭证, 且只动流量不动余额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .cashflow import CASH, classify
    from .documents import load_documents, money
    from .flows import load_settlements
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import INTERNAL_SUB, build_ledgers, load_entities
    from .rules import RuleBook
    from . import statements

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    settlements = load_settlements()
    if not settlements:
        return ['A64 内部收付台账为空, 抵消无从验证']
    errs = []
    for year in sorted({s.day.year for s in settlements}):
        year_settlements = [s for s in settlements if s.day.year == year]
        naive = statements.consolidated_cashflow(book, ledgers, year, 'CNY', fx, ())
        flow = statements.consolidated_cashflow(book, ledgers, year, 'CNY', fx, settlements)
        if len(flow.offsets) != len(year_settlements):
            errs.append('A64 %d 年抵消 %d 笔 ≠ 台账 %d 笔'
                        % (year, len(flow.offsets), len(year_settlements)))

        # 1. 溯源: 每一侧都要落到该主体账上唯一的凭证; 金额按原币比, 分类按实际归类比。
        #    凭证记的是该主体本位币, 折回台账原币再比 —— 同一个原始票据, 原币只有一个数。
        for s in year_settlements:
            for entity, doc_id, sign, category in (
                    (s.payer, s.payer_doc, -1, s.payer_category),
                    (s.payee, s.payee_doc, 1, s.payee_category)):
                vouchers = [v for v in ledgers[entity].vouchers if v.doc_id == doc_id]
                if len(vouchers) != 1:
                    errs.append('A64 %s: 单据 %s 在 %s 账上不是唯一凭证'
                                % (s.id, doc_id or '(空)', entity))
                    continue
                voucher = vouchers[0]
                cash = sum((l.amount for l in voucher.lines if l.account in CASH),
                           Decimal('0.00'))
                if cash * sign <= 0:
                    errs.append('A64 %s: 单据 %s 的现金方向与%s不符'
                                % (s.id, doc_id, '付款' if sign < 0 else '收款'))
                original = abs(cash)
                ledger = ledgers[entity]
                if ledger.currency != s.currency:
                    original = money(fx.convert(original, voucher.date,
                                                ledger.currency, s.currency))
                if original != s.amount:
                    errs.append('A64 %s: 单据 %s 原币 %s %s ≠ 台账 %s %s'
                                % (s.id, doc_id, original, s.currency, s.amount, s.currency))
                actual = classify(voucher)
                if actual != category:
                    errs.append('A64 %s: 单据 %s 实际归入%s, 台账写的是%s'
                                % (s.id, doc_id, actual, category))

        # 2. 分类合计: 付款方补回流出、收款方扣掉流入, 两侧可属不同类别; 金额只有一个
        expected_bucket = {'operating': naive.operating, 'investing': naive.investing,
                           'financing': naive.financing}
        for o in flow.offsets:
            expected_bucket[o.payer_category] += o.amount
            expected_bucket[o.payee_category] -= o.amount
        for key, amount in expected_bucket.items():
            actual = getattr(flow, key)
            if actual != amount:
                errs.append('A64 %d 年合并%s净额 %s ≠ 成员合计抵消后 %s'
                            % (year, key, actual, amount))

        # 3. 抵消只动流量: 期初期末现金必须与各主体合计一致
        if flow.opening_cash != naive.opening_cash:
            errs.append('A64 %d 年抵消改动了期初现金 %s ≠ %s'
                        % (year, flow.opening_cash, naive.opening_cash))
        if flow.closing_cash != naive.closing_cash:
            errs.append('A64 %d 年抵消改动了期末现金 %s ≠ %s'
                        % (year, flow.closing_cash, naive.closing_cash))
        if flow.net + flow.fx_effect != flow.closing_cash - flow.opening_cash:
            errs.append('A64 %d 年三类净额 + 汇率影响 %s ≠ 期末 − 期初 %s'
                        % (year, flow.net + flow.fx_effect,
                           flow.closing_cash - flow.opening_cash))

    # 5. 反向完整性: 账上带内部往来的现金凭证必须都登记在台账里, 漏一笔就少抵消一笔
    declared = {d for s in settlements for d in (s.payer_doc, s.payee_doc)}
    for entity_id, ledger in ledgers.items():
        for voucher in ledger.vouchers:
            if not any(l.account in CASH for l in voucher.lines):
                continue
            if not any(l.sub == INTERNAL_SUB for l in voucher.lines):
                continue
            if voucher.doc_id not in declared:
                errs.append('A64 %s/%s 是内部现金收付但台账未登记'
                            % (entity_id, voucher.doc_id))
    return errs


def check_a65(book: Book) -> list[str]:
    """A65 汇率变动影响: 流量按期间汇率、现金余额按期末官方即期, 差额单列且报表勾稽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .cashflow import build as build_cashflow
    from .documents import load_documents, money
    from .fx import FxBook, FxRate
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook
    from . import statements

    # 自建一条年中变动的即期曲线: 年度平均必然不等于期末收盘价, 差额无处可藏
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A65'),
               rate=Decimal('6.50'), source='A65 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A65'),
               rate=Decimal('7.10'), source='A65 造数')]})
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    year = 2026
    base = build_cashflow(book, ledger, year)
    flow = statements.cashflow(book, ledger, year, 'USD', fx)

    errs = []
    expected_closing = money(base.closing_cash / fx.rate(date(year, 12, 31), 'USD'))
    expected_opening = money(base.opening_cash / fx.rate(date(year, 1, 1), 'USD'))
    if flow.closing_cash != expected_closing:
        errs.append('A65 期末现金 %s ≠ 期末余额按报表日即期 %s'
                    % (flow.closing_cash, expected_closing))
    if flow.opening_cash != expected_opening:
        errs.append('A65 期初现金 %s ≠ 期初余额按期初即期 %s'
                    % (flow.opening_cash, expected_opening))
    if flow.fx_effect == 0:
        errs.append('A65 年内汇率变动却没有列出汇率影响')
    if flow.change != flow.closing_cash - flow.opening_cash:
        errs.append('A65 净增加额 %s ≠ 期末 − 期初 %s'
                    % (flow.change, flow.closing_cash - flow.opening_cash))
    if flow.net + flow.fx_effect != flow.change:
        errs.append('A65 三类净额 + 汇率影响 %s ≠ 净增加额 %s'
                    % (flow.net + flow.fx_effect, flow.change))
    return errs


def check_a66(book: Book) -> list[str]:
    """A66 汇率影响行契约: 政策可选且披露, 期初期末取官方即期, 轧差 = 期末−期初−流量。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .cashflow import RATE_POLICIES, build as build_cashflow
    from .documents import Document, load_documents, money
    from .fx import FxBook, FxRate
    from .importer import FIXTURE, Importer
    from .ledger import Ledger
    from .multi import build_ledgers, consolidated, load_entities
    from .period import open_books
    from .rules import RuleBook
    from .statements import cashflow as statement_cashflow
    from .statements import consolidated_cashflow
    from .translation import OCI_FX, average_rate, close_rate

    # 年内变动的即期曲线: 期间平均与发生日即期必然不同, 期末收盘价必须取自报告日
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A66'),
               rate=Decimal('6.50'), source='A66 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A66'),
               rate=Decimal('7.10'), source='A66 造数')]})
    rules, year = RuleBook.load(), 2026
    day = date(year, 12, 31)

    errs = []
    quote = fx.quote(day, 'USD')
    if quote.mechanism != 'official' or not quote.jurisdiction or not quote.source:
        errs.append('A66 期末即期缺少辖区/机制/出处: %s' % (quote,))
    if fx.rate(day, 'USD') != quote.rate:
        errs.append('A66 rate() 与 quote() 取到了不同报价')

    ledgers = build_ledgers(book, rules, load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    local = build_cashflow(book, ledger, year)
    opening_expected = money(local.opening_cash * close_rate(fx, date(year, 1, 1), 'CNY', 'USD'))
    closing_expected = money(local.closing_cash * close_rate(fx, day, 'CNY', 'USD'))

    flows = {}
    for policy in RATE_POLICIES:
        flow = statement_cashflow(book, ledger, year, 'USD', fx, rate_policy=policy)
        flows[policy] = flow
        if flow.rate_policy != policy:
            errs.append('A66 折算政策未随参数披露: %s' % flow.rate_policy)
        if flow.opening_cash != opening_expected:
            errs.append('A66 期初现金未按期初即期: %s' % flow.opening_cash)
        if flow.closing_cash != closing_expected:
            errs.append('A66 期末现金未按报告日即期: %s' % flow.closing_cash)
        # 轧差定义: 汇率影响 = 期末 − 期初 − 流量, 不是估算值
        if flow.fx_effect != closing_expected - opening_expected - flow.net:
            errs.append('A66 %s 汇率影响 %s ≠ 余额桥接 %s'
                        % (policy, flow.fx_effect,
                           closing_expected - opening_expected - flow.net))
        if flow.change != closing_expected - opening_expected:
            errs.append('A66 %s 净增加额 %s ≠ 期末 − 期初' % (policy, flow.change))
    if flows['period_average'].net == flows['txn_date_spot'].net:
        errs.append('A66 两种流量政策结果相同, 政策未生效')
    if flows['period_average'].closing_cash != flows['txn_date_spot'].closing_cash:
        errs.append('A66 期末现金随流量政策变动, 余额不应受政策影响')

    try:
        statement_cashflow(book, ledger, year, 'USD', fx, rate_policy='whatever')
    except ValueError:
        pass
    else:
        errs.append('A66 未知折算政策未被拒绝')

    # 跨币种合并: 汇率影响只来自现金自身的时点折算, 与权益侧的折算差额(OCI)各走各的
    parent = Ledger()
    open_books(book, parent, date(2019, 1, 1), Decimal('100000.00'))
    sub = Ledger()
    sub.currency = 'USD'
    open_books(book, sub, date(2019, 1, 1), Decimal('50000.00'))
    sale = Document(id='US-A66', kind='none', issued=date(year, 6, 1), amount=money(10000),
                    rate=Decimal(0), purpose='fx', event='fx_receipt', entity='US-01',
                    currency='USD')
    Importer(book, rules, sub, flows=([], []), fx=fx, currency='USD',
             org='US-01').import_one(sale)

    members = {'P': parent, 'S': sub}
    merged = consolidated_cashflow(book, members, year, 'CNY', fx, ())
    cb = ob = cf = Decimal('0.00')
    for member in members.values():
        base = build_cashflow(book, member, year)
        source = member.currency
        avg = Decimal(1) if source == 'CNY' else average_rate(fx, year, 12, source, 'CNY')
        cb += money(base.closing_cash * close_rate(fx, day, source, 'CNY'))
        ob += money(base.opening_cash * close_rate(fx, date(year, 1, 1), source, 'CNY'))
        cf += money(base.net * avg)
    if merged.closing_cash != money(cb) or merged.opening_cash != money(ob):
        errs.append('A66 合并现金余额桥接不符')
    if merged.fx_effect != money(cb - ob - cf):
        errs.append('A66 合并汇率影响 %s ≠ 期末 − 期初 − 流量 %s'
                    % (merged.fx_effect, money(cb - ob - cf)))
    # 权益侧的折算差额是另一条通道: 现金影响行只由现金余额桥接决定, 不得吸收 OCI
    reserve = consolidated(members, book=book, day=day, fx=fx).get(OCI_FX, Decimal('0.00'))
    if reserve == 0:
        errs.append('A66 跨币种合并没有折算差额, 无法验证现金影响与 OCI 分离')
    if merged.fx_effect == 0:
        errs.append('A66 跨币种合并没有汇率影响')
    return errs


def _interco_case(book: Book, fx, net_investment: bool = False):
    """A67–A69 共用造数: CNY 母公司 + USD 子公司, 7000 内部购销于 2026-06-01 入账。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :param fx: 汇率簿, 供子公司折算
    :param net_investment: 合同是否标注为净投资; 决定折算差进 OCI 还是进损益
    :return: ({主体: 账簿}, [卖方票, 买方票], [两次导入结果])
    """
    from decimal import Decimal

    from .documents import Document, money
    from .flows import Contract
    from .importer import Importer
    from .ledger import Ledger
    from .period import open_books
    from .rules import RuleBook

    rules = RuleBook.load()
    parent, sub = Ledger(), Ledger()
    open_books(book, parent, date(2019, 1, 1), Decimal('100000.00'))
    sub.currency = 'USD'
    open_books(book, sub, date(2019, 1, 1), Decimal('50000.00'))
    contract = Contract(id='IC-T', party='子', signed=date(2026, 6, 1), amount=money(7000),
                        org='P', type='interco_loan', net_investment=net_investment,
                        counterparty_entity='S', effective_from=date(2026, 6, 1),
                        evidence=('测试协议',))
    flows = ([contract], [])
    sale = Document(id='P-IC-S', kind='none', issued=date(2026, 6, 1), amount=money(7000),
                    rate=Decimal(0), purpose='internal', event='internal_sale',
                    entity='P', counterparty='S', contract='IC-T', cost=money(6000))
    buy = Document(id='S-IC-P', kind='none', issued=date(2026, 6, 1), amount=money(7000),
                   rate=Decimal(0), purpose='internal', event='internal_purchase',
                   entity='S', counterparty='P', contract='IC-T', currency='CNY')
    results = [Importer(book, rules, ledger, flows=flows, fx=fx, currency=code,
                        org=org).import_one(doc)
               for doc, ledger, org, code in ((sale, parent, 'P', 'CNY'),
                                              (buy, sub, 'S', 'USD'))]
    return {'P': parent, 'S': sub}, [sale, buy], results


def check_a67(book: Book) -> list[str]:
    """A67 净投资分流: 净投资折算差进 OCI, 普通往来进损益, 两者都不动现金影响行。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .cashflow import build as build_cashflow
    from .documents import money
    from .flows import load_flows, load_settlements
    from .fx import FxBook, FxRate
    from .multi import NET_INVESTMENT, consolidated
    from .statements import consolidated_cashflow
    from .translation import OCI_FX, close_rate, translate_balances

    day, year = date(2026, 12, 31), 2026
    # 年中期即期与会期收盘不同, 内部往来两边折出来必然不等
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A67'),
               rate=Decimal('6.50'), source='A67 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A67'),
               rate=Decimal('7.10'), source='A67 造数')]})
    errs = []

    contracts, _ = load_flows()
    master = {c.id: c for c in contracts}
    ic = master.get('IC-2026-01')
    if ic is None or ic.counterparty_entity != 'SH-01' or not ic.evidence:
        errs.append('A67 内部合同主数据缺对方主体或举证')
    if load_settlements(contracts=contracts)[0].contract_id != 'IC-2026-01':
        errs.append('A67 内部收付台账未引用合同')
    try:
        load_settlements(contracts=[])
    except ValueError:
        pass
    else:
        errs.append('A67 台账引用合同主数据之外的合同却未被拒绝')
    if ic is not None:
        from .flows import Contract
        mismatched = Contract(id=ic.id, party=ic.party, signed=ic.signed,
                              amount=ic.amount, counterparty_entity='ZZ')
        try:
            load_settlements(contracts=[mismatched])
        except ValueError:
            pass
        else:
            errs.append('A67 合同对方主体与收付双方不符却未被拒绝')

    def build(net_investment: bool):
        """造 A67 的母子账套: 内部购销按 `net_investment` 决定走净投资还是普通往来。

        :param net_investment: 合同是否标注为净投资
        :return: {主体: 账簿}; 未入账的票会记进 errs
        """
        ledgers, _, results = _interco_case(book, fx, net_investment)
        for doc, result in zip(('P-IC-S', 'S-IC-P'), results):
            if not hasattr(result, 'lines'):
                errs.append('A67 %s 未入账: %s' % (doc, result))
        return ledgers

    results = {}
    for flag in (False, True):
        ledgers = build(flag)
        tagged = sum(1 for ledger in ledgers.values() for voucher in ledger.vouchers
                     for line in voucher.lines
                     if line.sub == '内部往来' and NET_INVESTMENT in line.aux)
        if tagged != (2 if flag else 0):
            errs.append('A67 net_investment=%s 时内部往来标记数为 %d' % (flag, tagged))

        baseline = sum((translate_balances(book, ledger, day, fx)[0].get(OCI_FX, Decimal('0.00'))
                        for ledger in ledgers.values()), Decimal('0.00'))
        merged = consolidated(ledgers, book=book, day=day, fx=fx)
        if sum(merged.values(), Decimal('0.00')) != 0:
            errs.append('A67 net_investment=%s 合并试算不平' % flag)
        re_key = (next(acc.code for acc in book.coa(day) if acc.name == '利润分配'),
                  '内部往来折算差额')
        oci_delta = merged.get(OCI_FX, Decimal('0.00')) - baseline
        if flag:
            if oci_delta == 0 or merged.get(re_key, Decimal('0.00')) != 0:
                errs.append('A67 净投资的折算差未进 OCI: oci=%s re=%s'
                            % (oci_delta, merged.get(re_key)))
        else:
            if merged.get(re_key, Decimal('0.00')) == 0 or oci_delta != 0:
                errs.append('A67 普通往来的折算差未进损益(利润分配): oci=%s re=%s'
                            % (oci_delta, merged.get(re_key)))
        results[flag] = ledgers

    # 现金影响行只由现金余额桥接决定: 往来性质怎么标都不影响它
    cash = {flag: consolidated_cashflow(book, results[flag], year, 'CNY', fx, ())
            for flag in results}
    if cash[True].fx_effect != cash[False].fx_effect:
        errs.append('A67 净投资标记改动了现金流量表的汇率影响行')
    for flag, ledgers in results.items():
        cb = ob = Decimal('0.00')
        for ledger in ledgers.values():
            base = build_cashflow(book, ledger, year)
            source = ledger.currency
            cb += money(base.closing_cash * close_rate(fx, day, source, 'CNY'))
            ob += money(base.opening_cash * close_rate(fx, date(year, 1, 1), source, 'CNY'))
        flow = cash[flag]
        if flow.fx_effect != money(cb - ob - flow.net):
            errs.append('A67 net_investment=%s 汇率影响行不是纯现金桥接' % flag)
    return errs


def check_a68(book: Book) -> list[str]:
    """A68 合并利润表汇兑差额: 普通往来单列一行并进净利润, 净投资那一支不出现。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .documents import money
    from .fx import FxBook, FxRate
    from .multi import consolidated
    from .statements import consolidated_income_statement
    from .statements import income_statement
    day, year = date(2026, 12, 31), 2026
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A68'),
               rate=Decimal('6.50'), source='A68 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A68'),
               rate=Decimal('7.10'), source='A68 造数')]})
    retained = next(acc.code for acc in book.coa(day) if acc.name == '利润分配')
    errs = []

    def build(net_investment: bool):
        """造 A68 的母子账套。

        :param net_investment: 合同是否标注为净投资
        :return: {主体: 账簿}
        """
        return _interco_case(book, fx, net_investment)[0]

    for flag in (False, True):
        ledgers = build(flag)
        merged = consolidated(ledgers, book=book, day=day, fx=fx)
        expected = merged.get((retained, '内部往来折算差额'), Decimal('0.00'))
        report = consolidated_income_statement(book, ledgers, [], year, 12, 'CNY', fx)
        rows = {row.label: row.amount for section, items in report.sections
                if section == '本年累计' for row in items}
        total = dict((row.label, row.amount) for row in report.totals)
        if flag:
            if expected != 0 or '内部往来汇兑差额' in rows:
                errs.append('A68 净投资的折算差进了利润表')
        else:
            if expected == 0:
                errs.append('A68 普通往来没有产生汇兑差额, 用例失效')
            elif rows.get('内部往来汇兑差额') != expected:
                errs.append('A68 利润表汇兑差额 %s ≠ 资产负债表口径 %s'
                            % (rows.get('内部往来汇兑差额'), expected))
            member_net = sum((dict((r.label, r.amount) for r in
                                   income_statement(book, ledger, year, 12, 'CNY', fx).totals)
                              ['净利润(本年累计)'] for ledger in ledgers.values()),
                             Decimal('0.00'))
            if total['净利润(本年累计)'] != money(member_net - expected):
                errs.append('A68 净利润未吸收汇兑差额: %s ≠ %s'
                            % (total['净利润(本年累计)'], money(member_net - expected)))
    return errs


def check_a69(book: Book) -> list[str]:
    """A69 期间口径: 汇兑差额按报告期间的增量计算, 本期与累计各用各自的区间。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError, parse_period, parse_span
    from .fx import FxBook, FxRate
    from .multi import consolidated
    from .statements import consolidated_income_statement

    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A69'),
               rate=Decimal('6.50'), source='A69 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A69'),
               rate=Decimal('7.10'), source='A69 造数')]})
    ledgers, _, _ = _interco_case(book, fx)
    retained = next(acc.code for acc in book.coa(date(2026, 12, 31)) if acc.name == '利润分配')
    errs = []

    def diff(day: date) -> Decimal:
        """取合并后留存收益侧的内部往来折算差额。

        :param day: 折算日
        :return: 折算差额
        """
        merged = consolidated(ledgers, book=book, day=day, fx=fx)
        return merged.get((retained, '内部往来折算差额'), Decimal('0.00'))

    def report_of(period_text: str):
        """按期间出合并利润表, 分节与合计两处都能取数。

        :param period_text: 期间文本, 如「2026-06」
        :return: (期间, {节名: {行名: 金额}}, {行名: 金额})
        """
        period = parse_period(period_text)
        report = consolidated_income_statement(book, ledgers, [], 2026, 12, 'CNY', fx,
                                               period)
        sections = {name: {row.label: row.amount for row in rows}
                    for name, rows in report.sections}
        totals = {row.label: row.amount for row in report.totals}
        return period, sections, totals

    period, sections, totals = report_of('2026Q3')
    if (period.start, period.end) != (date(2026, 7, 1), date(2026, 9, 30)):
        errs.append('A69 季度期间解析错误: %s' % period)
    expected = diff(period.end) - diff(date(2026, 6, 30))
    if expected == 0:
        errs.append('A69 用例失效: 三季度没有产生汇兑差额')
    if sections['本期'].get('内部往来汇兑差额') != expected:
        errs.append('A69 Q3 本期 %s ≠ 期间增量 %s'
                    % (sections['本期'].get('内部往来汇兑差额'), expected))
    if sections['本年累计'].get('内部往来汇兑差额') != diff(period.end):
        errs.append('A69 Q3 累计 %s ≠ 期末累计 %s'
                    % (sections['本年累计'].get('内部往来汇兑差额'), diff(period.end)))
    if totals['净利润(本期)'] != totals['收入合计(本期)'] - totals['成本费用合计(本期)']:
        errs.append('A69 本期净利润与收入费用不勾稽')

    # 9 月汇率未变: 本期不应有差额, 累计仍有 —— 证明差额不是写死在累计栏
    _, sections, _ = report_of('2026-09')
    if sections['本期'].get('内部往来汇兑差额'):
        errs.append('A69 9 月本期不应有汇兑差额')
    if sections['本年累计'].get('内部往来汇兑差额') != diff(date(2026, 9, 30)):
        errs.append('A69 9 月累计汇兑差额不符')

    # 自定义区间(企业生命周期末段/半年)按同一套增量规则
    period, sections, _ = report_of('2026-07-01..2026-12-31')
    expected = diff(period.end) - diff(date(2026, 6, 30))
    if sections['本期'].get('内部往来汇兑差额') != expected:
        errs.append('A69 自定义区间本期 %s ≠ %s'
                    % (sections['本期'].get('内部往来汇兑差额'), expected))

    for bad in ('2026Q9', '2026H3', 'foo'):
        try:
            parse_period(bad)
        except ContractError:
            pass
        else:
            errs.append('A69 非法期间 %s 未被拒绝' % bad)
    return errs


def check_a70(book: Book) -> list[str]:
    """A70 现金流期间: 期初期末按期间边界取余额, 内部收付只抵消落在本期间的部分。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_period, parse_span
    from .cashflow import CASH, build as build_cashflow
    from .documents import load_documents, money
    from .flows import load_settlements
    from .fx import FxBook, FxRate
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook
    from .statements import cashflow as statement_cashflow
    from .statements import consolidated_cashflow
    from .translation import close_rate

    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A70'),
               rate=Decimal('6.50'), source='A70 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A70'),
               rate=Decimal('7.10'), source='A70 造数')]})
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledgers = _group_members(ledgers)
    ledger = ledgers['SH-01']
    q2, q3 = parse_period('2026Q2'), parse_period('2026Q3')
    errs = []

    def cash_at(when: date) -> Decimal:
        """取当日现金类科目的余额合计。

        :param when: 取数日
        :return: 现金余额
        """
        return sum((ledger.balance_of(code, when) for code in CASH), Decimal('0.00'))

    local = build_cashflow(book, ledger, 2026, period=q2)
    if local.opening_cash != cash_at(date(2026, 3, 31)):
        errs.append('A70 Q2 期初 %s ≠ 3 月末余额 %s'
                    % (local.opening_cash, cash_at(date(2026, 3, 31))))
    if local.closing_cash != cash_at(date(2026, 6, 30)):
        errs.append('A70 Q2 期末 %s ≠ 6 月末余额 %s'
                    % (local.closing_cash, cash_at(date(2026, 6, 30))))
    if local.net != local.closing_cash - local.opening_cash:
        errs.append('A70 Q2 三类净额与余额不勾稽')

    translated = statement_cashflow(book, ledger, 2026, 'USD', fx, period=q2)
    expected_opening = money(cash_at(date(2026, 3, 31))
                             * close_rate(fx, date(2026, 3, 31), 'CNY', 'USD'))
    expected_closing = money(cash_at(date(2026, 6, 30))
                             * close_rate(fx, date(2026, 6, 30), 'CNY', 'USD'))
    if translated.opening_cash != expected_opening:
        errs.append('A70 Q2 期初未按 3/31 即期折算')
    if translated.closing_cash != expected_closing:
        errs.append('A70 Q2 期末未按 6/30 即期折算')
    if translated.net + translated.fx_effect != translated.closing_cash - translated.opening_cash:
        errs.append('A70 Q2 折算后三类净额 + 汇率影响 ≠ 期末 − 期初')

    settlements = load_settlements()
    second = consolidated_cashflow(book, ledgers, 2026, 'CNY', FxBook.load(), settlements,
                                   period=q2)
    third = consolidated_cashflow(book, ledgers, 2026, 'CNY', FxBook.load(), settlements,
                                  period=q3)
    if len(second.offsets) != 1:
        errs.append('A70 Q2 抵消 %d 笔, 应含 5 月的内部收付' % len(second.offsets))
    if third.offsets:
        errs.append('A70 Q3 不应再抵消 Q2 的内部收付')
    if second.closing_cash != third.opening_cash:
        errs.append('A70 相邻期间不连续: Q2 期末 %s ≠ Q3 期初 %s'
                    % (second.closing_cash, third.opening_cash))
    if second.closing_cash != sum((sum((l.balance_of(code, date(2026, 6, 30)) for code in CASH),
                                        Decimal('0.00')) for l in ledgers.values()),
                                  Decimal('0.00')):
        errs.append('A70 Q2 合并期末 ≠ 各主体 6 月末现金合计')

    # 自定义半年区间与季度口径首尾相接
    h1 = consolidated_cashflow(book, ledgers, 2026, 'CNY', FxBook.load(), settlements,
                               period=parse_period('2026H1'))
    year_opening = sum((sum((l.balance_of(code, date(2025, 12, 31)) for code in CASH),
                            Decimal('0.00')) for l in ledgers.values()), Decimal('0.00'))
    if h1.closing_cash != second.closing_cash or h1.opening_cash != year_opening:
        errs.append('A70 H1 期初期末与年度起点/季度口径不一致')
    return errs


def check_a71(book: Book) -> list[str]:
    """A71 期间覆盖: 分类口径与管理币种口径都按 period 取数, 两栏各用各自汇率。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_period, parse_span
    from .documents import load_documents, money
    from .fx import FxBook, FxRate
    from .importer import FIXTURE
    from .management import income_statement as mgmt_income
    from .multi import build_ledgers, load_entities
    from .reports import income_statement as raw_income
    from .reports import profit_by_class
    from .rules import RuleBook
    from .translation import period_average_rate

    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A71'),
               rate=Decimal('6.50'), source='A71 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A71'),
               rate=Decimal('7.10'), source='A71 造数')]})
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    q2, q3 = parse_period('2026Q2'), parse_period('2026Q3')
    errs = []

    # 分类口径: 三季度 = 截至 9 月累计 − 截至 6 月累计
    jun = profit_by_class(book, ledger, 2026, 6)
    sep = profit_by_class(book, ledger, 2026, 9)
    quarter = profit_by_class(book, ledger, 2026, 9, period=q3)
    if jun['经营'] == 0:
        errs.append('A71 用例失效: 上半年没有损益, 分类口径无法验证')
    for cls in ('经营', '投资', '筹资', '所得税', '终止经营'):
        if quarter[cls] != sep[cls] - jun[cls]:
            errs.append('A71 分类 %s 三季度 %s ≠ 累计差 %s'
                        % (cls, quarter[cls], sep[cls] - jun[cls]))

    # 两栏各用各自折算率: 本期走 rate, 累计走 rate_ytd
    base = {r.label: r.amount for r in raw_income(book, ledger, 2026, 12, period=q2).totals}
    scaled = {r.label: r.amount for r in raw_income(book, ledger, 2026, 12, rate=Decimal(2),
                                                    rate_ytd=Decimal(3),
                                                    period=q2).totals}
    if scaled['净利润(本期)'] != money(base['净利润(本期)'] * 2):
        errs.append('A71 本期未按本期汇率折算')
    if scaled['净利润(本年累计)'] != money(base['净利润(本年累计)'] * 3):
        errs.append('A71 累计未按累计汇率折算')

    # 管理币种: 9 月单月的累计栏按年初至 9 月的平均汇率, 不是 9 月单月汇率
    base_ytd = {r.label: r.amount for r in raw_income(book, ledger, 2026, 9).totals}[
        '净利润(本年累计)']
    managed = {r.label: r.amount for r in mgmt_income(
        book, ledger, 2026, 9, fx, 'USD', period=parse_period('2026-09')).totals}
    ytd_rate = period_average_rate(fx, date(2026, 1, 1), date(2026, 9, 30), 'CNY', 'USD')
    if ytd_rate == period_average_rate(fx, date(2026, 9, 1), date(2026, 9, 30), 'CNY', 'USD'):
        errs.append('A71 用例失效: 累计与单月平均汇率相同')
    if managed['净利润(本年累计)'] != money(base_ytd * ytd_rate):
        errs.append('A71 管理币种累计未按累计区间平均汇率折算: %s ≠ %s'
                    % (managed['净利润(本年累计)'], money(base_ytd * ytd_rate)))
    return errs


def check_a72(book: Book) -> list[str]:
    """A72 合并成员校验: 范围里缺席的主体必须显式列出, 不能静默合并成空表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .consolidation import Consolidation, load_consolidations, members_missing
    from .multi import load_entities

    specs = {spec.id: spec for spec in load_consolidations()}
    entity_ids = [entity.id for entity in load_entities()]
    errs = []
    if 'CN-GROUP' not in specs:
        return ['A72 未配置 CN-GROUP 合并口径']
    if members_missing(specs['CN-GROUP'], entity_ids):
        errs.append('A72 CN-GROUP 成员缺失: %s' % members_missing(specs['CN-GROUP'], entity_ids))
    bogus = Consolidation(id='X', name='X', presentation_currency='CNY',
                          secondary_currency=None, members=('SH-01', 'GH-99'))
    if members_missing(bogus, entity_ids) != ['GH-99']:
        errs.append('A72 缺席成员未被识别')
    # 加纳主体已有账簿: 两个合并口径都应当完整; 缺成员要靠构造出来的口径验证
    for group_id in ('CN-GROUP', 'GH-GROUP'):
        if members_missing(specs[group_id], entity_ids):
            errs.append('A72 %s 成员缺失: %s'
                        % (group_id, members_missing(specs[group_id], entity_ids)))
    gap = Consolidation(id='Y', name='Y', presentation_currency='CNY',
                        secondary_currency=None, members=('GH-01', 'ZZ-99'))
    if members_missing(gap, entity_ids) != ['ZZ-99']:
        errs.append('A72 残缺口径的缺席成员未被识别')
    return errs


def check_a73(book: Book) -> list[str]:
    """A73 主体画像: 划型与准则适用按路径规则解析, 次年生效、CAS 不退回、高起点直接定档。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .asof import ContractError, parse_span
    from .profile import (ProfileEra, base_regime, era_of, load_profiles, regime_at,
                          vat_filing_period)

    def era(start, legal='llc', industry='retail', scale='micro', vat='small_scale',
            end=None, listed_public=False, in_group=False):
        """造一条 A73 的主体画像区间记录。

        :param start: 起始日
        :param legal: 法律形态
        :param industry: 行业
        :param scale: 规模划型
        :param vat: 增值税身份
        :param end: 截止日; 不给表示至今
        :param listed_public: 是否上市公众公司
        :param in_group: 是否集团内成员
        :return: ProfileEra
        """
        span = parse_span({'from': start, 'to': end} if end else {'from': start}, 'A73')
        return ProfileEra(span=span, legal_form=legal, industry=industry,
                          scale=scale, vat_status=vat,
                          listed_public=listed_public, in_group=in_group)

    errs = []
    profiles = load_profiles()
    sh = profiles.get('SH-01')
    if not sh:
        errs.append('A73 缺少 SH-01 的主体画像')
    else:
        current = era_of(sh, date(2026, 12, 31))
        regime = base_regime(current, date(2026, 12, 31))
        if regime != 'cas':
            errs.append('A73 演示账套应按企业会计准则运行, 实为 %s' % regime)
        if current.scale != 'medium' or '演示' not in current.note:
            errs.append('A73 演示账套画像应标 medium 并注明原因(待小企业科目表到位后改回)')
        if vat_filing_period(current) != 'monthly':
            errs.append('A73 一般纳税人应按月申报')

    individual = (era('2020-01-01', legal='individual_business', industry='catering'),)
    if regime_at(individual, date(2021, 6, 30)) != 'individual_business':
        errs.append('A73 个体工商户未适用个体工商户会计制度')
    if vat_filing_period(era_of(individual, date(2021, 6, 30))) != 'quarterly':
        errs.append('A73 小规模纳税人应按季申报')

    micro = (era('2020-01-01'),)
    if regime_at(micro, date(2020, 6, 1)) != 'small_enterprise':
        errs.append('A73 微型公司未适用小企业会计准则')

    grow = (era('2020-01-01', scale='small', vat='general'),
            era('2023-01-01', scale='medium', vat='general'))
    if regime_at(grow, date(2022, 12, 31)) != 'small_enterprise':
        errs.append('A73 升级前未按小企业准则')
    if regime_at(grow, date(2023, 12, 31)) != 'small_enterprise':
        errs.append('A73 升级当年不应立即转企业会计准则')
    if regime_at(grow, date(2024, 1, 1)) != 'cas':
        errs.append('A73 升级次年 1 月 1 日未转企业会计准则')

    shrink = (era('2020-01-01', scale='medium', vat='general'),
              era('2026-01-01', scale='small', vat='general'))
    if regime_at(shrink, date(2026, 12, 31)) != 'cas':
        errs.append('A73 已执行企业会计准则的主体被退回小企业准则')

    bank = (era('2024-01-01', industry='bank', scale='large', vat='general'),)
    if regime_at(bank, date(2024, 1, 2)) != 'cas':
        errs.append('A73 收购来的大型银行未直接适用企业会计准则')

    listed = (era('2021-01-01', listed_public=True),)
    if regime_at(listed, date(2021, 6, 1)) != 'cas':
        errs.append('A73 股票/债券公开交易未直接适用企业会计准则')

    from pathlib import Path

    bad = Path('temp/a73-profiles.yaml')
    bad.write_text('- entity: X\n  eras:\n    - effective: {from: 2020-01-01}\n'
                   '      legal_form: no_such_form\n      industry: retail\n',
                   encoding='utf-8')
    try:
        load_profiles(bad)
    except ContractError:
        pass
    else:
        errs.append('A73 非法法律形式未被拒绝')
    bad.unlink()
    return errs


def check_a74(book: Book) -> list[str]:
    """A74 申报期间: 季度按区间聚合、留抵取期初前一日; 小规模优惠按期整体判定。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .documents import load_documents, money
    from .filing import of, quarter, small_scale_exempt, small_scale_policy, vat_lines
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    errs = []
    q2 = quarter(ledger, 2026, 2)
    months = []
    for month in (4, 5, 6):
        period = of(ledger, 2026, month)
        if period is None:
            return ['A74 2026 年 %d 月没有申报记录' % month]
        months.append(period)
    for label, attr in (('销项', 'output'), ('进项', 'input'),
                        ('转出', 'transfer'), ('已缴', 'paid')):
        total = sum((getattr(month, attr) for month in months), Decimal('0.00'))
        if getattr(q2, attr) != total:
            errs.append('A74 二季度%s %s ≠ 三个月合计 %s'
                        % (label, getattr(q2, attr), total))

    march = of(ledger, 2026, 3)
    if march is None:
        errs.append('A74 缺少 2026-03 的申报记录')
    elif q2.opening_credit != march.closing_credit:
        errs.append('A74 二季度期初留抵 %s ≠ 三月末留抵 %s'
                    % (q2.opening_credit, march.closing_credit))
    net = q2.opening_credit + q2.input - q2.transfer - q2.output
    payable = money(-net) if net < 0 else Decimal('0.00')
    if q2.payable != payable:
        errs.append('A74 季度应纳额 %s ≠ 期初留抵 + 进项 − 转出 − 销项 %s'
                    % (q2.payable, payable))

    quarter_sales = vat_lines(ledger, q2)['sales']
    month_sales = sum((vat_lines(ledger, month)['sales'] for month in months),
                      Decimal('0.00'))
    if quarter_sales != month_sales:
        errs.append('A74 季度销售额 %s ≠ 三个月合计 %s' % (quarter_sales, month_sales))

    policy = small_scale_policy(date(2023, 1, 1))
    if policy.quarterly_exempt != money(300000) or policy.reduced_rate != Decimal('0.01'):
        errs.append('A74 小规模优惠档位不符: %s / %s'
                    % (policy.quarterly_exempt, policy.reduced_rate))
    if not small_scale_exempt(date(2023, 6, 30), money(300000)):
        errs.append('A74 季度销售额刚好 30 万应免征')
    if small_scale_exempt(date(2023, 6, 30), money('300000.01')):
        errs.append('A74 超过 30 万应全额计税, 不是只对超出部分')
    if small_scale_exempt(date(2028, 6, 30), money(1)):
        errs.append('A74 优惠期外不应享受免征')

    try:
        small_scale_policy(date(2022, 12, 31))
    except ContractError:
        pass
    else:
        errs.append('A74 优惠期前不应有政策档位')
    try:
        quarter(ledger, 2026, 5)
    except ValueError:
        pass
    else:
        errs.append('A74 非法季度未被拒绝')
    return errs


def check_a75(book: Book) -> list[str]:
    """A75 申报接口季度化: vat-return 接受 period, 季度口径与 filing.quarter 同源。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .api import ApiError, Service
    from .documents import load_documents
    from .filing import quarter, vat_lines
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_ledgers(book, rules, docs, load_flows(), entities, fx=fx)
    owned = {entity.id: [d for d in docs if d.entity == entity.id] for entity in entities}
    service = Service(book, rules, fx, entities, ledgers, owned, load_flows())
    errs = []

    payload = service.view('SH-01', 'vat-return', {'period': ['2026Q2']})
    expected = vat_lines(ledgers['SH-01'], quarter(ledgers['SH-01'], 2026, 2))
    if payload['period'] != '2026Q2':
        errs.append('A75 季度申报回显期间 %s ≠ 2026Q2' % payload['period'])
    if payload['lines'] != {key: str(value) for key, value in expected.items()}:
        errs.append('A75 季度申报接口与 filing.quarter 不同源')

    monthly = service.view('SH-01', 'vat-return', {'year': ['2026'], 'month': ['3']})
    if monthly['period'] != '2026-03':
        errs.append('A75 未传 period 时应仍按月: %s' % monthly['period'])

    try:
        service.view('SH-01', 'vat-return', {'period': ['2005Q1']})
    except ApiError as e:
        if e.status != 404:
            errs.append('A75 早于账套的期间应返回 404, 实为 %s' % e.status)
    else:
        errs.append('A75 早于账套的期间未被拒绝')
    return errs


def check_a76(book: Book) -> list[str]:
    """A76 生命周期: 迁移不中断, 注销终期从当年 1 月 1 日起, 终止后不得再记账。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path

    from .asof import ContractError, parse_span
    from .lifecycle import (LifecycleEra, cessation_day, final_period, load_lifecycles,
                            postable, state_at)

    def era(start, state, end=None, region='', successor=''):
        """造一条 A76 的生命周期区间记录。

        :param start: 起始日
        :param state: 存续状态
        :param end: 截止日; 不给表示至今
        :param region: 所在地区
        :param successor: 承接主体
        :return: LifecycleEra
        """
        raw = {'from': start, 'to': end} if end else {'from': start}
        return LifecycleEra(span=parse_span(raw, 'A76'), state=state,
                            region=region, successor=successor)

    errs = []
    data = load_lifecycles()
    if 'SH-01' not in data:
        errs.append('A76 缺少 SH-01 生命周期')
    else:
        if not postable(data['SH-01'], date(2026, 12, 31)):
            errs.append('A76 在营主体被判定为不可记账')
        if final_period(data['SH-01']) is not None:
            errs.append('A76 在营主体不应有终期')

    closed = (era('2006-01-01', 'active', '2026-06-30'),
              era('2026-07-01', 'deregistered', '2026-12-31'))
    if not postable(closed, date(2026, 6, 30)):
        errs.append('A76 注销前一日应可记账')
    if postable(closed, date(2026, 7, 1)):
        errs.append('A76 注销后仍可记账')
    span = final_period(closed)
    if span is None or (span.start, span.end) != (date(2026, 1, 1), date(2026, 7, 1)):
        errs.append('A76 终期应为 %s~%s, 实为 %s' % (date(2026, 1, 1), date(2026, 7, 1), span))

    migrated = (era('2006-01-01', 'active', '2019-06-17'),
                era('2019-06-18', 'migrated', '2019-12-31', region='500000'),
                era('2020-01-01', 'active'))
    if not postable(migrated, date(2019, 6, 18)):
        errs.append('A76 迁移后账簿应延续, 不应停止记账')
    if state_at(migrated, date(2019, 6, 18)).region != '500000':
        errs.append('A76 迁移后的属地未按生效日切换')
    if final_period(migrated) is not None:
        errs.append('A76 迁移不应产生终期')

    merged = (era('2006-01-01', 'active', '2025-12-31'),
              era('2026-01-01', 'merged', successor='SH-01'))
    if postable(merged, date(2026, 1, 1)):
        errs.append('A76 被合并主体仍可记账')
    if cessation_day(merged) != date(2026, 1, 1):
        errs.append('A76 合并终止日解析错误')

    bad = Path('temp/a76-life.yaml')
    bad.write_text('- entity: X\n  eras:\n'
                   '    - effective: {from: 2020-01-01, to: 2020-12-31}\n      state: active\n'
                   '    - effective: {from: 2020-12-31}\n      state: active\n', encoding='utf-8')
    try:
        load_lifecycles(bad)
    except ContractError:
        pass
    else:
        errs.append('A76 状态区间重叠未被拒绝')
    bad.write_text('- entity: X\n  eras:\n'
                   '    - effective: {from: 2020-01-01}\n      state: migrated\n',
                   encoding='utf-8')
    try:
        load_lifecycles(bad)
    except ContractError:
        pass
    else:
        errs.append('A76 迁移未写明属地未被拒绝')
    bad.unlink()
    return errs


def check_a77(book: Book) -> list[str]:
    """A77 分类词表: 类别本身有时点, 1994 前没有增值税身份, 1987 前没有个体工商户。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path

    from .asof import ContractError, parse_span
    from .profile import ProfileEra, load_profiles, regime_at
    from .taxonomy import term_at, terms_at, valid_at

    def era(start, legal='llc', industry='retail', scale='small', vat='general', end=None):
        """造一条 A77 的主体画像区间记录。

        :param start: 起始日
        :param legal: 法律形态
        :param industry: 行业
        :param scale: 规模划型
        :param vat: 增值税身份
        :param end: 截止日; 不给表示至今
        :return: ProfileEra
        """
        raw = {'from': start, 'to': end} if end else {'from': start}
        return ProfileEra(span=parse_span(raw, 'A77'), legal_form=legal,
                          industry=industry, scale=scale, vat_status=vat)

    errs = []
    if terms_at('vat_status', date(1993, 12, 31)):
        errs.append('A77 1994 年前不应存在增值税纳税人身份')
    if not valid_at('vat_status', 'small_scale', date(1994, 1, 1)):
        errs.append('A77 1994-01-01 起应存在小规模纳税人')
    if valid_at('legal_form', 'individual_business', date(1987, 8, 31)):
        errs.append('A77 1987-09-01 前个体工商户不应有法定形态')
    term = term_at('legal_form', 'individual_business', date(2012, 1, 1))
    if '2011' not in term.note:
        errs.append('A77 个体工商户词条应注明 2011 年条例更替')
    if not valid_at('legal_form', 'llc', date(1994, 7, 1)):
        errs.append('A77 公司法施行日应存在有限责任公司')
    if valid_at('legal_form', 'llc', date(1994, 6, 30)):
        errs.append('A77 公司法施行前不应存在有限责任公司')
    if valid_at('scale_standard', 'sme_2003', date(2003, 2, 18)):
        errs.append('A77 2003 划型标准不应提前生效')
    if not valid_at('scale_standard', 'sme_2011', date(2011, 6, 18)):
        errs.append('A77 2011 划型标准生效日错误')

    older = (era('2006-01-01'),)
    if regime_at(older, date(2006, 6, 30)) != 'small_enterprise_system':
        errs.append('A77 2006 年小型企业应用小企业会计制度')
    if regime_at(older, date(2013, 1, 1)) != 'small_enterprise':
        errs.append('A77 2013 年起小型企业应用小企业会计准则')

    medium = (era('2006-01-01', scale='medium'),)
    if regime_at(medium, date(2006, 12, 31)) != 'enterprise_system':
        errs.append('A77 2006 年中型企业应用企业会计制度')
    if regime_at(medium, date(2007, 1, 1)) != 'cas':
        errs.append('A77 2007 年起中型企业应用企业会计准则')

    individual = (era('1990-01-01', legal='individual_business', industry='catering',
                      scale='micro'),)
    try:
        regime_at(individual, date(1990, 6, 30))
    except ContractError:
        pass
    else:
        errs.append('A77 个体工商户会计制度施行前不应解析出准则口径')

    bad = Path('temp/a77-profile.yaml')
    bad.write_text('- entity: X\n  eras:\n'
                   '    - effective: {from: 1990-01-01}\n'
                   '      legal_form: llc\n      industry: retail\n'
                   '      scale: small\n      vat_status: small_scale\n', encoding='utf-8')
    try:
        load_profiles(bad)
    except ContractError:
        pass
    else:
        errs.append('A77 1990 年的画像使用了尚不存在的纳税人身份却未被拒绝')
    bad.unlink()
    return errs


def check_a78(book: Book) -> list[str]:
    """A78 准则与科目表: 未收录的准则科目表直接报错; 终止后的新票被记账闸门拦住。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError, parse_span
    from .documents import Document, money
    from .importer import Importer
    from .ledger import Ledger
    from .lifecycle import LifecycleEra
    from .rules import RuleBook

    def era(state, start, end=None):
        """造一条 A78 的生命周期区间记录, 只带存续状态。

        :param state: 存续状态
        :param start: 起始日
        :param end: 截止日; 不给表示至今
        :return: LifecycleEra
        """
        raw = {'from': start, 'to': end} if end else {'from': start}
        return LifecycleEra(span=parse_span(raw, 'A78'), state=state)

    errs = []
    if not book.coa(date(2006, 12, 31), 'enterprise_system'):
        errs.append('A78 2006 年企业会计制度科目表取不到')
    try:
        book.coa(date(2007, 1, 1), 'enterprise_system')
    except ContractError:
        pass
    else:
        errs.append('A78 2007 年起仍可取企业会计制度科目表')
    for regime in ('individual_business',):
        try:
            book.coa(date(2026, 12, 31), regime)
        except ContractError as e:
            if '尚未收录' not in str(e):
                errs.append('A78 %s 未收录时的报错不清晰: %s' % (regime, e))
        else:
            errs.append('A78 %s 科目表未收录却返回了 CAS 科目' % regime)
    small = book.coa(date(2013, 1, 1), 'small_enterprise')
    if len(small) != 66:
        errs.append('A78 小企业会计准则科目数 %d ≠ 附录 66 个' % len(small))
    names = {acc.code: acc.name for acc in small}
    for code, name in (('1001', '库存现金'), ('1122', '应收账款'), ('1602', '累计折旧'),
                       ('3001', '实收资本'), ('5403', '营业税金及附加'),
                       ('5602', '管理费用'), ('5801', '所得税费用')):
        if names.get(code) != name:
            errs.append('A78 小企业科目 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))
    renamed = {a.code: a.name for a in book.coa(date(2016, 4, 30), 'small_enterprise')}
    renamed_after = {a.code: a.name for a in book.coa(date(2016, 5, 1), 'small_enterprise')}
    if renamed.get('5403') != '营业税金及附加':
        errs.append('A78 2016-04-30 的 5403 应为营业税金及附加')
    if renamed_after.get('5403') != '税金及附加':
        errs.append('A78 2016-05-01 的 5403 应更名为税金及附加')
    try:
        book.coa(date(2012, 12, 31), 'small_enterprise')
    except ContractError:
        pass
    else:
        errs.append('A78 小企业会计准则 2013 年前不应可取出科目表')
    if not book.coa(date(2026, 12, 31), 'cas'):
        errs.append('A78 企业会计准则科目表取不到')

    rules = RuleBook.load()

    def doc(day):
        """造一张 100 元的税票, 票据日即入参。

        :param day: 票据日期
        :return: Document
        """
        return Document(id='T-%s' % day, kind='none', issued=day, amount=money(100),
                        rate=Decimal(0), purpose='tax', event='tax', entity='SH-01')

    closed = (era('active', '2006-01-01', '2026-06-30'),
              era('deregistered', '2026-07-01'))
    ledger = Ledger()
    ledger.currency = 'CNY'
    importer = Importer(book, rules, ledger, flows=([], []), currency='CNY',
                        org='SH-01', lifecycle=closed)
    before = importer.import_one(doc(date(2026, 6, 30)))
    if not hasattr(before, 'lines'):
        errs.append('A78 注销前一日应可入账: %s' % before)
    after = importer.import_one(doc(date(2026, 7, 1)))
    if hasattr(after, 'lines') or 'A76' not in str(after):
        errs.append('A78 注销后的票据未被记账闸门拦住')

    migrated = (era('active', '2006-01-01', '2019-06-17'),
                era('migrated', '2019-06-18', '2019-12-31'),
                era('active', '2020-01-01'))
    moving = Ledger()
    moving.currency = 'CNY'
    moving_importer = Importer(book, rules, moving, flows=([], []), currency='CNY',
                               org='SH-01', lifecycle=migrated)
    if not hasattr(moving_importer.import_one(doc(date(2019, 6, 18))), 'lines'):
        errs.append('A78 迁移当日应可继续记账')
    return errs


def check_a79(book: Book) -> list[str]:
    """A79 小企业科目映射: 同一张票在小企业账套产出 5xxx 科目, 且全部在科目表内。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .documents import Document, money
    from .importer import Importer
    from .ledger import Ledger, Voucher
    from .profile import ProfileEra
    from .rules import RuleBook

    rules = RuleBook.load()
    era = ProfileEra(span=parse_span({'from': '2013-01-01'}, 'A79'),
                     legal_form='llc', industry='retail', scale='small',
                     vat_status='general')

    def document():
        """造 A79 的样票: 1000 元销售票, 2026-06-01 开出。

        :return: Document
        """
        return Document(id='A79-S1', kind='none', issued=date(2026, 6, 1),
                        amount=money(1000), rate=Decimal(0), purpose='sale',
                        event='sales', entity='SH-01')

    def post(ledger):
        """把 A79 的样票过进给定账簿。

        :param ledger: 目标账簿
        :return: 导入结果
        """
        return Importer(book, rules, ledger, flows=([], []), currency='CNY',
                        org='SH-01').import_one(document())

    small, cas = Ledger(), Ledger()
    for ledger in (small, cas):
        ledger.currency, ledger.org = 'CNY', 'SH-01'
    small.profile_eras = (era,)
    small_voucher, cas_voucher = post(small), post(cas)
    errs = []
    if not isinstance(small_voucher, Voucher):
        return ['A79 小企业账套入账失败: %s' % small_voucher]
    codes = {line.account for line in small_voucher.lines}
    if '5001' not in codes or '6001' in codes:
        errs.append('A79 小企业账套未按 5001 确认收入: %s' % sorted(codes))
    allowed = {acc.code for acc in book.coa(date(2026, 6, 1), 'small_enterprise')}
    unknown = codes - allowed
    if unknown:
        errs.append('A79 小企业分录含科目表外科目: %s' % sorted(unknown))
    if isinstance(cas_voucher, Voucher):
        if '6001' not in {line.account for line in cas_voucher.lines}:
            errs.append('A79 同一张票在 CAS 账套未回到 6001, 准则上下文未隔离')
    else:
        errs.append('A79 CAS 账套入账失败: %s' % cas_voucher)

    base = set(rules.events)
    small_rules = set(rules.small)
    if small_rules != base:
        errs.append('A79 小企业规则未覆盖全部业务: 缺 %s' % sorted(base - small_rules))
    return errs


def check_a80(book: Book) -> list[str]:
    """A80 小企业全链路: 建账→入账→结转→出表全部走 5xxx 科目, 报表平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .documents import Document, money
    from .importer import Importer
    from .ledger import Ledger
    from .period import close_all, open_books
    from .profile import ProfileEra
    from .reports import balance_sheet, income_statement
    from .rules import RuleBook

    rules = RuleBook.load()
    era = ProfileEra(span=parse_span({'from': '2013-01-01'}, 'A80'),
                     legal_form='llc', industry='retail', scale='small',
                     vat_status='general')
    ledger = Ledger()
    ledger.currency, ledger.org = 'CNY', 'SM-01'
    ledger.profile_eras = (era,)
    open_books(book, ledger, date(2026, 1, 1), Decimal('100000.00'))
    sale = Document(id='A80-S1', kind='none', issued=date(2026, 6, 1),
                    amount=money(10000), rate=Decimal(0), purpose='sale',
                    event='sales', entity='SM-01')
    result = Importer(book, rules, ledger, flows=([], []), currency='CNY',
                      org='SM-01').import_one(sale)
    if not hasattr(result, 'lines'):
        return ['A80 销售票入账失败: %s' % result]
    close_all(book, ledger, rules=rules, assets=[], flows=([], []), until=date(2026, 12, 31))

    errs = []
    if ledger.total()[0] != ledger.total()[1]:
        errs.append('A80 小企业账套借贷不平')
    sheet = balance_sheet(book, ledger, date(2026, 12, 31))
    totals = {row.label: row.amount for row in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A80 小企业资产负债表不平: %s ≠ %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    labels = {row.label for section in sheet.sections for row in section[1]}
    if '实收资本' not in labels or '未分配利润' not in labels:
        errs.append('A80 小企业报表未按小企业项目列示: %s' % sorted(labels)[:5])
    income = income_statement(book, ledger, 2026, 12)
    net = dict((row.label, row.amount) for row in income.totals)['净利润(本年累计)']
    if net != money(7500):
        errs.append('A80 小企业净利润 %s ≠ 7500(收入 10000 − 所得税 2500)' % net)
    if any(line.account == '6801' for voucher in ledger.vouchers for line in voucher.lines):
        errs.append('A80 小企业账套出现了 CAS 的 6801 所得税科目')
    if any(line.account == '1811' for voucher in ledger.vouchers for line in voucher.lines):
        errs.append('A80 小企业账套确认了递延所得税(不应确认)')
    return errs


def check_a81(book: Book) -> list[str]:
    """A81 终止经营: 业务线标记按生效日打 aux, 损益分列且不重复计入经营。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .discontinued import is_discontinued
    from .documents import Document, money
    from .importer import Importer
    from .ledger import Ledger
    from .reports import income_statement, profit_by_class
    from .rules import RuleBook

    rules = RuleBook.load()
    ledger = Ledger()
    ledger.currency, ledger.org = 'CNY', 'SH-01'
    errs = []
    if not is_discontinued('SH-01', '零售', date(2026, 7, 1)):
        return ['A81 示例台账未标记 SH-01 零售业务线']

    def sale(doc_id, day, business, amount):
        """造一张销售票并过进外层账簿。

        :param doc_id: 票据号
        :param day: 票据日期
        :param business: 业务线标签
        :param amount: 金额
        :return: 导入结果
        """
        doc = Document(id=doc_id, kind='none', issued=day, amount=money(amount),
                       rate=Decimal(0), purpose='sale', event='sales',
                       entity='SH-01', business=business)
        return Importer(book, rules, ledger, flows=([], []), currency='CNY',
                        org='SH-01').import_one(doc)

    june = sale('A81-1', date(2026, 6, 15), '零售', 500)
    retail = sale('A81-2', date(2026, 8, 10), '零售', 1000)
    wholesale = sale('A81-3', date(2026, 8, 10), '批发', 2000)
    for voucher in (june, retail, wholesale):
        if not hasattr(voucher, 'lines'):
            return ['A81 入账失败: %s' % voucher]

    def tagged(voucher):
        """判断凭证是否带 `终止经营` 标签。

        :param voucher: 凭证
        :return: 命中为 True
        """
        return any('终止经营' in line.aux for line in voucher.lines)

    if tagged(june):
        errs.append('A81 生效日前的零售业务被标成终止经营')
    if not tagged(retail):
        errs.append('A81 生效日后的零售业务未标终止经营')
    if tagged(wholesale):
        errs.append('A81 批发业务被误标终止经营')

    classes = profit_by_class(book, ledger, 2026, 8)
    if classes['终止经营'] != money(1000):
        errs.append('A81 终止经营损益 %s ≠ 1000' % classes['终止经营'])
    if classes['经营'] != money(2500):
        errs.append('A81 持续经营损益 %s ≠ 2500(6 月 500 + 8 月批发 2000)' % classes['经营'])
    report = income_statement(book, ledger, 2026, 8)
    memo = dict((row.label, row.amount) for row in report.sections[1][1]).get(
        '其中：终止经营损益')
    if memo != money(1000):
        errs.append('A81 利润表未单列终止经营损益: %s' % memo)
    return errs


def check_a82(book: Book) -> list[str]:
    """A82 2027 附注: 管理层业绩指标有定义与来源, 调节表能从准则口径回算到指标值。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .notes import management_measures, render
    from .reports import _sum_range, profit_by_class
    from .rules import RuleBook

    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    year = 2026
    classes = profit_by_class(book, ledger, year, 12)
    base = money(sum((value for key, value in classes.items() if key != '所得税'),
                     Decimal('0.00')))
    expense = _sum_range(ledger, ['6603', '5603'], date(year, 1, 1), date(year, 12, 31))
    measures = management_measures(book, ledger, year)
    if not measures:
        return ['A82 未配置管理层业绩指标']
    errs = []
    label, definition, source, base_label, base_value, details, value = measures[0]
    if base_value != base:
        errs.append('A82 指标基础 %s ≠ 利润总额 %s' % (base_value, base))
    if money(base_value + sum((delta for _, delta in details), Decimal('0.00'))) != value:
        errs.append('A82 调节表无法回算到指标值: %s' % value)
    if value != money(base + expense):
        errs.append('A82 息税前利润 %s ≠ 利润总额 %s + 财务费用 %s'
                    % (value, base, expense))
    if not definition.strip() or not source.strip():
        errs.append('A82 指标缺少定义或来源')
    text = render(book, ledger, date(year, 12, 31))
    if '管理层业绩指标' not in text or label not in text:
        errs.append('A82 附注未披露管理层业绩指标')
    return errs


def check_a83(book: Book) -> list[str]:
    """A83 汇率元数据: 每条报价带辖区/机制/定盘时点; 法定折算拒绝 market_proxy。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError, parse_span
    from .fx import FxBook, FxRate
    from .translation import close_rate

    fx = FxBook.load()
    errs = []
    for code, jurisdiction in (('USD', 'CN'), ('HKD', 'CN'), ('GHS', 'GH')):
        quote = fx.quote(date(2026, 12, 31), code)
        if quote.jurisdiction != jurisdiction:
            errs.append('A83 %s 的报价辖区 %s ≠ %s' % (code, quote.jurisdiction, jurisdiction))
        if quote.mechanism != 'official':
            errs.append('A83 %s 的报价机制应为 official, 实为 %s'
                        % (code, quote.mechanism))
        if not quote.source:
            errs.append('A83 %s 缺少报价出处' % code)
        if fx.official_rate(date(2026, 12, 31), code) != quote.rate:
            errs.append('A83 %s 的 official_rate 与 quote 不一致' % code)

    proxy = FxBook({'USD': [FxRate(
        span=parse_span({'from': '2006-01-01'}, 'A83'), rate=Decimal('7.00'),
        source='平行市场(示例)', jurisdiction='US', mechanism='market_proxy')]})
    if proxy.rate(date(2026, 12, 31), 'USD') != Decimal('7.00'):
        errs.append('A83 market_proxy 的 rate() 读取异常')
    try:
        proxy.official_rate(date(2026, 12, 31), 'USD')
    except ContractError:
        pass
    else:
        errs.append('A83 market_proxy 被当作法定折算汇率')
    try:
        close_rate(proxy, date(2026, 12, 31), 'USD', 'CNY')
    except ContractError:
        pass
    else:
        errs.append('A83 期末折算未拒绝 market_proxy')
    return errs


def check_a84(book: Book) -> list[str]:
    """A84 汇率来源: 源由注册地唯一确定, 交叉盘经该源本币锚, 换源必须留痕。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .fx import quote_from_mopr

    errs = []
    day = date(2026, 9, 30)

    def check(quote, currency, base, formation, source_code, source_j, book_j='CN',
              cross=False, pivot=None):
        """A84 逐项断言: 汇率正数、币对方向、报价符号、形成方式、是否取倒数。

        :param quote: 取价结果
        :param currency: 外币
        :param base: 本位币
        :param formation: 预期的形成方式
        :param source_code: 预期的源代号
        :param source_j: 预期的出处说明
        :param book_j: 账簿币种
        :param cross: 是否为交叉盘
        :param pivot: 交叉用的锚币
        """
        tag = '%s/%s@%s' % (currency, base, book_j)
        if quote['rate'] <= 0:
            errs.append('A84 %s 汇率为非正数: %s' % (tag, quote['rate']))
        if quote['base'] != base or quote['foreign'] != currency:
            errs.append('A84 %s 的币对方向记错: %s' % (tag, quote))
        if quote['symbol'] != currency + base:
            errs.append('A84 %s 的报价符号 %s 错误' % (tag, quote['symbol']))
        if quote['formation'] != formation:
            errs.append('A84 %s 的形成方式 %s ≠ %s'
                        % (tag, quote['formation'], formation))
        if quote['inverted'] != (formation == 'INVERSE'):
            errs.append('A84 %s 的换算方向与形成方式不一致: %s' % (tag, quote))
        if quote['source_code'] != source_code:
            errs.append('A84 %s 的报价源 %s ≠ %s'
                        % (tag, quote['source_code'], source_code))
        if quote['book_jurisdiction'] != book_j:
            errs.append('A84 %s 的记账注册地 %s ≠ %s'
                        % (tag, quote['book_jurisdiction'], book_j))
        if quote['source_jurisdiction'] != source_j:
            errs.append('A84 %s 的报价辖区 %s ≠ %s'
                        % (tag, quote['source_jurisdiction'], source_j))
        if quote['cross_jurisdiction'] != cross:
            errs.append('A84 %s 的跨辖区标记 %s ≠ %s'
                        % (tag, quote['cross_jurisdiction'], cross))
        if pivot is not None and quote['pivot'] != pivot:
            errs.append('A84 %s 的套算锚 %s ≠ %s' % (tag, quote['pivot'], pivot))
        if quote['mechanism'] != 'official':
            errs.append('A84 %s 的报价机制不是 official' % tag)
        if not quote['value_date'] or quote['value_date'] > day.isoformat():
            errs.append('A84 %s 的定盘日 %s 缺失或越过查询日'
                        % (tag, quote['value_date']))

    # 中国主体: 人行直接挂牌 USD/HKD/EUR
    check(quote_from_mopr(day, 'USD'), 'USD', 'CNY', 'DIRECT', 'pboc', 'CN')
    check(quote_from_mopr(day, 'HKD'), 'HKD', 'CNY', 'DIRECT', 'pboc', 'CN')
    check(quote_from_mopr(day, 'EUR'), 'EUR', 'CNY', 'DIRECT', 'pboc', 'CN')
    # 同一对 EUR/USD, 注册地不同则源不同: 中国主体用人行本币锚套算, 美国主体用美联储直盘
    check(quote_from_mopr(day, 'EUR', base='USD', jurisdiction='CN'),
          'EUR', 'USD', 'CROSS_LOCAL', 'pboc', 'CN', pivot='CNY')
    check(quote_from_mopr(day, 'EUR', base='USD', jurisdiction='US'),
          'EUR', 'USD', 'DIRECT', 'fed', 'US', book_j='US', pivot='')
    # 当前 mopr 的 PBOC 源无 GHS 列, 中国主体只能退到 BOG;
    # BOG 挂的是 CNY/GHS, 取 1 GHS = ? CNY 即反向挂牌取倒数
    check(quote_from_mopr(day, 'GHS'), 'GHS', 'CNY', 'INVERSE', 'bog', 'GH', cross=True)
    # 本位币换成 GHS(加纳主体): 同一对价的方向翻转, 由 BOG 直接挂牌
    check(quote_from_mopr(day, 'USD', base='GHS'),
          'USD', 'GHS', 'DIRECT', 'bog', 'GH', book_j='GH')
    # 本位币换成 USD(美国主体): 1 CNY = ? USD 由美联储挂牌
    check(quote_from_mopr(day, 'CNY', base='USD'),
          'CNY', 'USD', 'DIRECT', 'fed', 'US', book_j='US')

    if not (Decimal('0.05') < quote_from_mopr(day, 'GHS')['rate'] < Decimal(5)):
        errs.append('A84 1 GHS 折人民币的汇率不合理')
    if not (Decimal(5) < quote_from_mopr(day, 'USD', base='GHS')['rate'] < Decimal(30)):
        errs.append('A84 1 USD 折塞地的汇率不合理')
    if not (Decimal(1) < quote_from_mopr(day, 'EUR', base='USD', jurisdiction='CN')['rate'] < Decimal(2)):
        errs.append('A84 人行套算的 EUR/USD 汇率不合理')

    # 周末/节假日: mopr 自行前溯到最近定盘日, 但不许越过查询日
    weekend = quote_from_mopr(date(2026, 10, 4), 'USD')
    if weekend['value_date'] > '2026-10-04':
        errs.append('A84 周末取价越过了查询日: %s' % weekend['value_date'])

    # 未登记的注册地必须直接拒绝, 不默认落到某个源
    try:
        quote_from_mopr(day, 'USD', jurisdiction='ZZ')
    except ContractError:
        pass
    else:
        errs.append('A84 未登记的注册地未被拒绝')

    # 同币种不触网, 直接恒等
    same = quote_from_mopr(day, 'USD', base='USD', jurisdiction='US')
    if same['rate'] != Decimal(1) or same['formation'] != 'IDENTITY':
        errs.append('A84 同币种未返回恒等报价: %s' % same)
    return errs


def check_a85(book: Book) -> list[str]:
    """A85 合并现金流量表附注: 政策/来源/调节/抵消/OCI 边界, 数字全部取自主表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_period, parse_span
    from .documents import load_documents
    from .flows import load_settlements
    from .fx import FxBook, FxRate
    from .importer import FIXTURE
    from .ledger import Ledger
    from .multi import consolidated, build_ledgers, load_entities
    from .notes import consolidated_cashflow_note
    from .period import open_books
    from .rules import RuleBook
    from .translation import OCI_FX
    from . import statements

    errs = []
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2026-06-30'}, 'A85'),
               rate=Decimal('6.50'), source='A85 造数'),
        FxRate(span=parse_span({'from': '2026-07-01'}, 'A85'),
               rate=Decimal('7.10'), source='A85 造数')]})
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE),
                            load_flows(), load_entities(), fx=fx)
    ledgers = _group_members(ledgers)
    usd = Ledger()
    usd.currency, usd.org = 'USD', 'US-01'
    open_books(book, usd, date(2019, 1, 1), Decimal('1000.00'))
    mixed = dict(ledgers)
    mixed['US-01'] = usd

    settlements = load_settlements()
    flow = statements.consolidated_cashflow(book, mixed, 2026, 'CNY', fx, settlements)
    note = consolidated_cashflow_note(book, mixed, 2026, 'CNY', fx, settlements)
    if not flow.offsets:
        errs.append('A85 样例没有内部收付抵消, 附注第四段无从验证')
    if flow.fx_effect == 0:
        errs.append('A85 样例没有汇率影响, 附注第三段无从验证')

    checks = [
        ('折算政策', '期间平均汇率(近似)'),
        ('列报币种', '列报币种: CNY'),
        ('汇率来源', '| USD | A85 造数 |'),
        ('期初现金', str(flow.opening_cash)),
        ('经营活动', str(flow.operating)),
        ('投资活动', str(flow.investing)),
        ('筹资活动', str(flow.financing)),
        ('汇率影响', str(flow.fx_effect)),
        ('期末现金', str(flow.closing_cash)),
        ('恒等式', '%s + (%s) + (%s) = %s' % (flow.opening_cash, flow.net,
                                              flow.fx_effect, flow.closing_cash)),
        ('OCI 边界', '期末 OCI-FX 余额'),
    ]
    for label, needle in checks:
        if needle not in note:
            errs.append('A85 附注缺少%s: %s' % (label, needle))
    for offset in flow.offsets:
        if offset.id not in note:
            errs.append('A85 附注未列出抵消台账 %s' % offset.id)
    if '不产生折算差' not in note:
        errs.append('A85 附注未说明抵消不产生折算差')

    reserve = consolidated(mixed, book=book, day=date(2026, 12, 31),
                           fx=fx, target='CNY').get(OCI_FX, Decimal('0.00'))
    if str(reserve) not in note:
        errs.append('A85 附注的 OCI 余额与合并试算不一致: %s' % reserve)

    # 流量政策是披露项, 换政策附注必须跟着换
    spot = consolidated_cashflow_note(book, mixed, 2026, 'CNY', fx, settlements,
                                      rate_policy='txn_date_spot')
    if '交易发生日即期汇率' not in spot:
        errs.append('A85 txn_date_spot 政策未在附注披露')
    spot_flow = statements.consolidated_cashflow(book, mixed, 2026, 'CNY', fx,
                                                 settlements, rate_policy='txn_date_spot')
    if str(spot_flow.fx_effect) not in spot:
        errs.append('A85 换政策后附注的汇率影响与主表不一致')

    # 期间标签与抵消范围随 period 走
    h1 = consolidated_cashflow_note(book, mixed, 2026, 'CNY', fx, settlements,
                                    period=parse_period('2026H1'))
    if '2026H1' not in h1:
        errs.append('A85 附注未按期间标注标题')
    h1_flow = statements.consolidated_cashflow(book, mixed, 2026, 'CNY', fx,
                                               settlements, period=parse_period('2026H1'))
    if str(h1_flow.closing_cash) not in h1:
        errs.append('A85 期间附注的期末现金与主表不一致')
    return errs


def check_a86(book: Book) -> list[str]:
    """A86 注销清算: 未结清不得分配; 结清后按账面权益分尽, 现金与权益同时归零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError, Span
    from .cashflow import build as build_cashflow
    from .ledger import Ledger, Line, Voucher
    from .lifecycle import LifecycleEra
    from .liquidation import distribute_remainder, remaining
    from .period import open_books

    errs = []
    start, stop = date(2007, 1, 1), date(2026, 7, 1)
    eras = (LifecycleEra(Span(start, date(2026, 6, 30)), 'active'),
            LifecycleEra(Span(stop, None), 'deregistered'))

    def fresh() -> Ledger:
        """造一本 1000 元开账的空账。

        :return: 账簿
        """
        ledger = Ledger()
        open_books(book, ledger, start, Decimal('1000.00'))
        return ledger

    def refuse(ledger: Ledger, day: date, keyword: str, label: str):
        """断言 A86 的调用被拒绝, 且理由里提到指定关键字。

        :param ledger: 账簿
        :param day: 调用日
        :param keyword: 拒绝理由里应出现的关键字
        :param label: 用例名, 用于报错
        """
        try:
            distribute_remainder(book, ledger, day, eras)
        except ContractError as e:
            if keyword not in str(e):
                errs.append('A86 %s 的拒绝理由未提到「%s」: %s' % (label, keyword, e))
        else:
            errs.append('A86 %s 未被拒绝' % label)

    ledger = fresh()
    cash, issues = remaining(book, ledger, stop)
    if issues:
        errs.append('A86 干净账套被误判为未结清: %s' % issues)
    if cash != Decimal('2000.00'):
        errs.append('A86 剩余现金 %s ≠ 2000.00' % cash)
    voucher = distribute_remainder(book, ledger, stop, eras)
    if voucher is None:
        errs.append('A86 有剩余财产却未生成分配凭证')
    else:
        if sum((l.amount for l in voucher.lines), Decimal('0.00')) != 0:
            errs.append('A86 分配凭证借贷不平')
        if voucher.doc_id != 'LIQUIDATE-20260701':
            errs.append('A86 分配凭证号不规范: %s' % voucher.doc_id)
    cash, issues = remaining(book, ledger, stop)
    if cash != 0 or issues:
        errs.append('A86 分配后仍有余额: 现金 %s, %s' % (cash, issues))
    for code in ('1001', '1002', '4001'):
        if ledger.balance_of(code, stop) != 0:
            errs.append('A86 分配后 %s 余额未清零' % code)
    if distribute_remainder(book, ledger, stop, eras) is not None:
        errs.append('A86 重复分配又生成了一张凭证')

    flow = build_cashflow(book, ledger, 2026)
    if flow.financing != Decimal('-2000.00') or flow.closing_cash != 0:
        errs.append('A86 分配未按筹资活动列报: %s / %s'
                    % (flow.financing, flow.closing_cash))

    # 非现金资产未处置
    asset = fresh()
    asset.post(Voucher(no='T-A', doc_id='T-A', date=date(2026, 1, 10), memo='购置',
                       lines=(Line('1601', Decimal('500.00')),
                              Line('1002', Decimal('-500.00')))))
    refuse(asset, stop, '未处置', '有固定资产未处置')

    # 成本未结转
    cost = fresh()
    cost.post(Voucher(no='T-C', doc_id='T-C', date=date(2026, 1, 10), memo='生产',
                      lines=(Line('5001', Decimal('100.00')),
                             Line('1002', Decimal('-100.00')))))
    refuse(cost, stop, '未结转', '有成本未结转')

    # 终止日之前不得分配
    refuse(fresh(), date(2026, 6, 30), '不能做注销分配', '终止日前分配')

    # 被合并主体走承接, 不走注销分配
    merged = (LifecycleEra(Span(start, date(2026, 6, 30)), 'active'),
              LifecycleEra(Span(stop, None), 'merged', successor='SH-01'))
    try:
        distribute_remainder(book, fresh(), stop, merged)
    except ContractError:
        pass
    else:
        errs.append('A86 被合并主体被当成注销分配处理')
    return errs


def check_a87(book: Book) -> list[str]:
    """A87 吸收合并: 账面价值原样结转, 转出方归零, 承接方等额承接, 不确认损益。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError, Span
    from .ledger import Ledger, Line, Voucher
    from .lifecycle import LifecycleEra
    from .merger import transfer_balances
    from .period import open_books

    errs = []
    start, day = date(2007, 1, 1), date(2026, 7, 1)
    eras = (LifecycleEra(Span(start, date(2026, 6, 30)), 'active'),
            LifecycleEra(Span(day, None), 'merged', successor='T-01'))

    def source() -> Ledger:
        """造 A87 的迁出账套: 已入账 500 元生产设备。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'S-01'
        open_books(book, ledger, start, Decimal('1000.00'))
        ledger.post(Voucher(no='T-A', doc_id='T-A', date=date(2026, 1, 10), memo='设备',
                            lines=(Line('1601', Decimal('500.00'), aux=('生产设备',)),
                                   Line('1002', Decimal('-500.00')))))
        return ledger

    def target() -> Ledger:
        """造 A87 的迁入账套: 期初 300 元、现金为 0。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'T-01'
        open_books(book, ledger, start, Decimal('300.00'), cash=Decimal('0.00'))
        return ledger

    def refuse(src: Ledger, dst: Ledger, keyword: str, label: str):
        """断言 A87 的余额迁移被拒绝, 且理由里提到指定关键字。

        :param src: 迁出账簿
        :param dst: 迁入账簿
        :param keyword: 拒绝理由里应出现的关键字
        :param label: 用例名, 用于报错
        """
        try:
            transfer_balances(book, src, dst, day, eras)
        except ContractError as e:
            if keyword not in str(e):
                errs.append('A87 %s 的拒绝理由未提到「%s」: %s' % (label, keyword, e))
        else:
            errs.append('A87 %s 未被拒绝' % label)

    src, dst = source(), target()
    result = transfer_balances(book, src, dst, day, eras)
    if result is None:
        errs.append('A87 有余额却未生成划转凭证')
    else:
        out, into = result
        if out.doc_id != 'TRANSFER-OUT-20260701' or into.doc_id != 'TRANSFER-IN-20260701':
            errs.append('A87 划转凭证号不规范: %s / %s' % (out.doc_id, into.doc_id))
        for voucher in (out, into):
            if sum((l.amount for l in voucher.lines), Decimal('0.00')) != 0:
                errs.append('A87 %s 借贷不平' % voucher.doc_id)
        accounts = {a.code: a for a in src.coa(book, day)}
        if any(accounts.get(l.account) and accounts[l.account].category == '损益'
               for l in out.lines + into.lines):
            errs.append('A87 划转凭证混入了损益科目, 等于确认了合并损益')
        if not any(l.aux == ('生产设备',) for l in into.lines):
            errs.append('A87 辅助核算在划转中丢失')
        if 'T-01' not in out.memo or 'S-01' not in into.memo:
            errs.append('A87 划转凭证未写明对手方')

    for code in ('1001', '1002', '1601', '4001'):
        if src.balance_of(code, day) != 0:
            errs.append('A87 转出方 %s 未清零' % code)
    after = dict(dst.trial_balance(day))
    # 承接方 = 原有余额 + 转出方账面余额
    for code, amount in (('1001', Decimal('1000.00')), ('1002', Decimal('800.00')),
                         ('1601', Decimal('500.00')), ('4001', Decimal('-2300.00'))):
        if dst.balance_of(code, day) != amount:
            errs.append('A87 承接方 %s 余额 %s ≠ %s'
                        % (code, dst.balance_of(code, day), amount))
    if sum(after.values(), Decimal('0.00')) != 0:
        errs.append('A87 承接方合并后借贷不平')

    if transfer_balances(book, src, dst, day, eras) is not None:
        errs.append('A87 重复划转又生成了一组凭证')

    # 承接方对不上
    try:
        transfer_balances(book, source(), target(), day, eras, successor_id='X')
    except ContractError as e:
        if '不一致' not in str(e):
            errs.append('A87 承接方不一致的报错不清晰: %s' % e)
    else:
        errs.append('A87 承接方不一致未被拒绝')

    # 内部往来必须先结清
    internal = source()
    internal.post(Voucher(no='T-I', doc_id='T-I', date=date(2026, 2, 1), memo='内部',
                          lines=(Line('1122', Decimal('100.00'), '内部往来'),
                                 Line('1002', Decimal('-100.00')))))
    refuse(internal, target(), '内部往来', '带内部往来划转')

    # 损益未结转
    profit = source()
    profit.post(Voucher(no='T-R', doc_id='T-R', date=date(2026, 2, 1), memo='收入',
                        lines=(Line('1002', Decimal('50.00')),
                               Line('6001', Decimal('-50.00')))))
    refuse(profit, target(), '未结转', '损益未结转')
    return errs


def check_a88(book: Book) -> list[str]:
    """A88 只读资源: 画像/生命周期/分类词表走接口, 与契约解析同源。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .api import ApiError, Service
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    errs = []
    fx = FxBook.load()
    entities = load_entities()
    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), entities, fx=fx)
    service = Service(book, RuleBook.load(), fx, entities, ledgers,
                      {e.id: [d for d in docs if d.entity == e.id] for e in entities},
                      load_flows())

    def call(path: str, query: dict):
        """走服务路由发一次 GET, 只取状态码与响应体。

        :param path: 接口路径
        :param query: 查询参数
        :return: (状态码, 响应体)
        """
        status, body, _ = service.route('GET', path, query, None, None)
        return status, body

    status, profile = call('/api/entities/SH-01/profile', {'as_of': ['2026-12-31']})
    if status != 200:
        errs.append('A88 画像接口状态 %s' % status)
    if profile.get('accounting_regime') != 'cas':
        errs.append('A88 SH-01 的准则口径 %s ≠ cas' % profile.get('accounting_regime'))
    if profile.get('filing_period') != 'monthly':
        errs.append('A88 一般纳税人应按月申报, 实为 %s' % profile.get('filing_period'))
    if profile.get('era', {}).get('scale') != 'medium':
        errs.append('A88 SH-01 的规模 %s ≠ medium' % profile.get('era', {}).get('scale'))
    if profile.get('era', {}).get('vat_status') != 'general':
        errs.append('A88 SH-01 的增值税身份不符')
    if len(profile.get('eras') or ()) != 1:
        errs.append('A88 画像的版本段数不符')

    status, life = call('/api/entities/SH-01/lifecycle', {'as_of': ['2026-12-31']})
    if status != 200 or life.get('state') != 'active' or not life.get('postable'):
        errs.append('A88 SH-01 的生命周期状态不符: %s' % life)
    if life.get('cessation_day') is not None or life.get('final_period') is not None:
        errs.append('A88 活跃主体不应有终止日与终期')
    if len(life.get('eras') or ()) != 1:
        errs.append('A88 生命周期版本段数不符')

    # 词表按日过滤: 1990 年没有小规模/一般纳税人之分
    status, old = call('/api/taxonomy', {'kind': ['vat_status'], 'as_of': ['1990-01-01']})
    if status != 200 or old.get('kinds', {}).get('vat_status'):
        errs.append('A88 1990 年的增值税身份词表应为空: %s' % old)
    status, now = call('/api/taxonomy', {'as_of': ['2026-12-31']})
    values = {t['value'] for t in now.get('kinds', {}).get('vat_status') or ()}
    if values != {'small_scale', 'general'}:
        errs.append('A88 2026 年的增值税身份词表不全: %s' % values)
    if set(now.get('kinds') or ()) != {'legal_form', 'vat_status',
                                       'scale_standard', 'accounting_regime'}:
        errs.append('A88 词表未覆盖全部四类')

    for label, action in (
            ('未知词表种类', lambda: call('/api/taxonomy', {'kind': ['nope']})),
            ('画像日期越界', lambda: call('/api/entities/SH-01/profile',
                                          {'as_of': ['2000-01-01']})),
            ('生命周期日期越界', lambda: call('/api/entities/SH-01/lifecycle',
                                              {'as_of': ['2000-01-01']}))):
        try:
            action()
        except ApiError as e:
            if e.status != 400:
                errs.append('A88 %s 应返回 400, 实为 %s' % (label, e.status))
        else:
            errs.append('A88 %s 未被拒绝' % label)

    try:
        service.route('POST', '/api/entities/SH-01/profile', {}, None, None)
    except ApiError as e:
        if e.status != 405:
            errs.append('A88 画像接口的写方法应返回 405, 实为 %s' % e.status)
    else:
        errs.append('A88 画像接口允许了写方法')
    return errs


def check_a89(book: Book) -> list[str]:
    """A89 持有待售: 固定资产按账面价值重分类、减值孰低、次月停折旧、报表单列。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .assets import FixedAsset, accrue_depreciation
    from .held_for_sale import HeldAsset, classify
    from .ledger import Ledger, Line, Voucher
    from .notes import accumulated_of
    from .period import open_books
    from .reports import balance_sheet
    from .rules import RuleBook

    errs = []
    rules = RuleBook.load()
    day = date(2026, 6, 30)
    asset = FixedAsset(id='HFS-1', name='待售设备', cost=Decimal('60000.00'),
                       start=date(2024, 6, 10), years=5, salvage_rate=Decimal('0.05'),
                       tax_years=10, org='SH-01')

    def setup() -> Ledger:
        """造一本带固定资产与一个月折旧的账。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'SH-01'
        open_books(book, ledger, date(2007, 1, 1), Decimal('100000.00'))
        ledger.post(Voucher(no='B', doc_id='B', date=date(2024, 6, 10), memo='购置',
                            lines=(Line('1601', Decimal('60000.00')),
                                   Line('1002', Decimal('-60000.00')))))
        accumulated = accumulated_of(asset, day)
        ledger.post(Voucher(no='折-202606', doc_id='DEP-202606', date=day, memo='折旧',
                            lines=(Line('6602', accumulated),
                                   Line('1602', -accumulated))))
        return ledger

    ledger = setup()
    carrying = asset.cost - accumulated_of(asset, day)
    vouchers = classify(book, ledger, day,
                        [HeldAsset(asset, Decimal('35000.00'), Decimal('1000.00'))])
    if len(vouchers) != 2:
        errs.append('A89 应生成重分类与减值两张凭证, 实为 %d' % len(vouchers))
    if ledger.balance_of('1601', day) != 0 or ledger.balance_of('1602', day) != 0:
        errs.append('A89 重分类后固定资产与累计折旧未清零')
    if ledger.balance_of('1481', day) != carrying:
        errs.append('A89 持有待售资产 %s ≠ 账面价值 %s'
                    % (ledger.balance_of('1481', day), carrying))
    loss = carrying - (Decimal('35000.00') - Decimal('1000.00'))
    if ledger.balance_of('1482', day) != -loss or ledger.balance_of('6701', day) != loss:
        errs.append('A89 减值金额不符: %s / %s'
                    % (ledger.balance_of('1482', day), ledger.balance_of('6701', day)))
    if classify(book, ledger, day,
                [HeldAsset(asset, Decimal('35000.00'), Decimal('1000.00'))]):
        errs.append('A89 重复分类又生成了凭证')

    # 折旧: 分类当月照提, 次月起停止(以账上 1481 分录的 sub 为标记)
    probe = Ledger()
    probe.org = 'SH-01'
    open_books(book, probe, date(2007, 1, 1), Decimal('1000.00'))
    probe.post(Voucher(no='R', doc_id='R', date=day, memo='重分类',
                       lines=(Line('1481', Decimal('1.00'), 'HFS-1'),
                              Line('1601', Decimal('-1.00')))))
    if accrue_depreciation(book, rules, probe, [asset], 2026, 7) is not None:
        errs.append('A89 持有待售资产在次月仍计提折旧')
    if accrue_depreciation(book, rules, probe, [asset], 2026, 6) is None:
        errs.append('A89 分类当月的折旧被误停')

    # 可收回净额不低于账面价值: 不确认减值
    higher = setup()
    made = classify(book, higher, day,
                    [HeldAsset(asset, Decimal('40000.00'), Decimal('1000.00'))])
    if len(made) != 1 or higher.balance_of('1482', day) != 0:
        errs.append('A89 可收回净额高于账面价值时仍确认了减值')

    # 本月折旧未入账就重分类: 1602 会被多冲一次
    no_dep = Ledger()
    no_dep.org = 'SH-01'
    open_books(book, no_dep, date(2007, 1, 1), Decimal('100000.00'))
    no_dep.post(Voucher(no='B', doc_id='B', date=date(2024, 6, 10), memo='购置',
                        lines=(Line('1601', Decimal('60000.00')),
                               Line('1002', Decimal('-60000.00')))))
    try:
        classify(book, no_dep, day,
                 [HeldAsset(asset, Decimal('35000.00'), Decimal('1000.00'))])
    except ContractError as e:
        if '先计提' not in str(e):
            errs.append('A89 未先计提折旧的拒绝理由不清晰: %s' % e)
    else:
        errs.append('A89 未计提本月折旧就允许了重分类')

    # 分类日必须是月末; 1481 在 CAS 42 施行前不可用
    try:
        classify(book, setup(), date(2026, 6, 15),
                 [HeldAsset(asset, Decimal('35000.00'), Decimal('1000.00'))])
    except ContractError:
        pass
    else:
        errs.append('A89 非月末分类未被拒绝')
    if any(a.code == '1481' for a in book.coa(date(2017, 5, 27))):
        errs.append('A89 1481 在 CAS 42 施行前就存在')
    if not any(a.code == '1481' for a in book.coa(date(2017, 5, 28))):
        errs.append('A89 1481 在 CAS 42 施行日未生效')

    # 报表单列: a2 格式的「持有待售资产」= 1481 + 1482
    ledger.adoption = 'a2'
    rows = {r.label: r.amount for _, section in balance_sheet(book, ledger, day).sections
            for r in section}
    if rows.get('持有待售资产') != carrying - loss:
        errs.append('A89 报表持有待售资产 %s ≠ 净额 %s'
                    % (rows.get('持有待售资产'), carrying - loss))

    return errs


def check_a90(book: Book) -> list[str]:
    """A90 导出期间: 利润表/现金流/申报按 period 出, 与内存报表逐字一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .asof import parse_period
    from .cashflow import render as render_cashflow
    from .documents import load_documents
    from .export import export_entity
    from .filing import render as render_vat
    from .filing import span as vat_span
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet, income_statement
    from .rules import RuleBook
    from . import statements

    errs = []
    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE),
                            load_flows(), load_entities(), fx=fx)
    ledger = ledgers['SH-01']

    def text(path: Path) -> str:
        """读文件正文, 去掉末尾换行。

        :param path: 文件路径
        :return: 正文
        """
        return path.read_text(encoding='utf-8').rstrip(chr(10))

    with TemporaryDirectory() as root:
        period = parse_period('2026Q2')
        files = export_entity(book, ledger, 'SH-01', date(2026, 12, 31),
                              Path(root), period=period)
        expected_income = income_statement(book, ledger, 2026, 6, period=period).render()
        if text(files['income_statement.md']) != expected_income:
            errs.append('A90 季度利润表与内存报表不一致')
        expected_cash = render_cashflow(statements.cashflow(book, ledger, 2026,
                                                            period=period))
        if text(files['cashflow.md']) != expected_cash:
            errs.append('A90 季度现金流量表与内存报表不一致')
        expected_vat = render_vat(ledger, vat_span(ledger, period.start, period.end))
        if text(files['vat_return.md']) != expected_vat:
            errs.append('A90 季度申报表与内存申报不一致')
        expected_sheet = balance_sheet(book, ledger, date(2026, 6, 30)).render()
        if text(files['balance_sheet.md']) != expected_sheet:
            errs.append('A90 季度资产负债表日不是区间结束日')
        if '2026Q2' not in files['income_statement.md'].read_text(encoding='utf-8'):
            errs.append('A90 导出的利润表未标注期间')

    with TemporaryDirectory() as root:
        files = export_entity(book, ledger, 'SH-01', date(2026, 12, 31), Path(root))
        if '2026-12' not in files['income_statement.md'].read_text(encoding='utf-8'):
            errs.append('A90 未给 period 时未按月导出')
        if 'vat_return.md' not in files:
            errs.append('A90 月度导出缺少申报表')

    with TemporaryDirectory() as root:
        period = parse_period('2026-07-01..2026-12-31')
        files = export_entity(book, ledger, 'SH-01', date(2026, 12, 31),
                              Path(root), period=period)
        if str(period) not in files['income_statement.md'].read_text(encoding='utf-8'):
            errs.append('A90 自定义区间未写入标题')
        if '2026-12-31' not in files['balance_sheet.md'].read_text(encoding='utf-8'):
            errs.append('A90 自定义区间的资产负债表日不对')
    return errs


def check_a91(book: Book) -> list[str]:
    """A91 归母/少数股东: 比例按配置算, 虚拟根与实体母公司结果一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .asof import ContractError, Span
    from .consolidation import Consolidation, allocate
    from .ledger import Ledger, Line, Voucher
    from .ownership import (Edge, GroupOwnership, effective_stakes,
                            load_ownership)
    from .period import close_month, open_books

    errs = []
    day, start = date(2026, 12, 31), date(2007, 1, 1)

    sub = Ledger()
    sub.org = 'S-01'
    open_books(book, sub, start, Decimal('1000.00'))
    sub.post(Voucher(no='R', doc_id='R', date=date(2026, 1, 20), memo='收入',
                     lines=(Line('1002', Decimal('400.00')),
                            Line('6001', Decimal('-400.00')))))
    close_month(book, sub, 2026, 1)

    parent = Ledger()
    parent.org = 'P-01'
    open_books(book, parent, start, Decimal('1920.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('1920.00')),
                               Line('1002', Decimal('-1920.00')))))

    def spec(group_id: str) -> Consolidation:
        """造一个只含 S-01 一个成员的合并口径。

        :param group_id: 口径 id
        :return: Consolidation
        """
        return Consolidation(id=group_id, name=group_id, presentation_currency='CNY',
                             secondary_currency=None, members=('S-01',))

    virtual_edge = Edge(parent='V-HOLD', child='S-01', span=Span(start, None),
                        stake=Decimal(80), voting=Decimal(80))
    virtual = GroupOwnership('V-GROUP', 'V-HOLD', (virtual_edge,))
    if effective_stakes(virtual, day)['S-01'] != Decimal('0.8'):
        errs.append('A91 有效持股应为 0.8')
    got = allocate(book, {'S-01': sub}, spec('V-GROUP'), day, ownership=virtual)
    if any(got['profit'][k] != v for k, v in
           (('total', Decimal('400.00')), ('parent', Decimal('320.00')),
            ('nci', Decimal('80.00')))):
        errs.append('A91 虚拟根损益拆分不符: %s' % got['profit'])
    if got['equity'] != {'investment': Decimal('0.00'), 'total': Decimal('2400.00'),
                         'parent': Decimal('1920.00'), 'nci': Decimal('480.00')}:
        errs.append('A91 虚拟根权益拆分不符: %s' % got['equity'])

    real_edge = Edge(parent='P-01', child='S-01', span=Span(start, None),
                     stake=Decimal(80), voting=Decimal(80),
                     investment=Decimal('1920.00'))
    real = GroupOwnership('R-GROUP', 'P-01', (real_edge,))
    got_real = allocate(book, {'P-01': parent, 'S-01': sub}, spec('R-GROUP'), day,
                        ownership=real)
    if any(got_real['profit'][k] != got['profit'][k]
           for k in ('total', 'parent', 'nci')):
        errs.append('A91 实体母公司与虚拟根的损益结果不一致')
    for key in ('total', 'parent', 'nci'):
        if got_real['equity'][key] != got['equity'][key]:
            errs.append('A91 实体母公司与虚拟根的权益 %s 不一致: %s vs %s'
                        % (key, got_real['equity'][key], got['equity'][key]))
    if got_real['equity']['investment'] != Decimal('1920.00'):
        errs.append('A91 实体母公司未扣除长期股权投资')

    # 购买法缺 PPA: 加载期直接拒绝
    with TemporaryDirectory() as root:
        path = Path(root) / 'ownership.yaml'
        path.write_text("""- group: X
  root: R
  edges:
    - parent: R
      child: C
      effective: {from: 2026-01-01}
      stake: 80
      method: acquisition
""", encoding='utf-8')
        try:
            load_ownership(path)
        except ContractError as e:
            if '购买法' not in str(e):
                errs.append('A91 购买法缺 PPA 的报错不清晰: %s' % e)
        else:
            errs.append('A91 购买法缺 PPA 未被拒绝')

    # 购买法必须有实体母公司账套: 虚拟汇总节点没有可承载对价的账簿, 直接拒绝
    acq = GroupOwnership('A-GROUP', 'A-HOLD',
                         (Edge('A-HOLD', 'S-01', Span(start, None), Decimal(80),
                               Decimal(80), method='acquisition',
                               consideration=Decimal('1000.00'),
                               identifiable_net_assets=Decimal('900.00'),
                               nci_basis='proportionate'),))
    try:
        allocate(book, {'S-01': sub}, spec('A-GROUP'), day, ownership=acq)
    except ValueError as e:
        if '购买法' not in str(e):
            errs.append('A91 购买法拒绝理由不清晰: %s' % e)
    else:
        errs.append('A91 购买法在计算层被静默接受')

    # 环状持股
    cycle = GroupOwnership('C-GROUP', 'A', (
        Edge('A', 'B', Span(start, None), Decimal(80), Decimal(80)),
        Edge('B', 'A', Span(start, None), Decimal(80), Decimal(80))))
    try:
        effective_stakes(cycle, day)
    except ContractError:
        pass
    else:
        errs.append('A91 环状持股未被拒绝')

    # 成员没有账套
    try:
        allocate(book, {'S-01': sub},
                 Consolidation(id='M-GROUP', name='M-GROUP',
                               presentation_currency='CNY', secondary_currency=None,
                               members=('S-99',)), day,
                 ownership=GroupOwnership('M-GROUP', 'M-HOLD', (
                     Edge('M-HOLD', 'S-99', Span(start, None), Decimal(80),
                          Decimal(80)),)))
    except ValueError as e:
        if 'S-99' not in str(e):
            errs.append('A91 缺席成员的报错未点名: %s' % e)
    else:
        errs.append('A91 缺席成员未被拒绝')
    return errs


def check_a92(book: Book) -> list[str]:
    """A92 合并报表归母/少数股东行: 与 allocate 同源, 虚拟根可出表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    day, start = date(2026, 12, 31), date(2007, 1, 1)
    sub = Ledger()
    sub.org = 'S-01'
    open_books(book, sub, start, Decimal('1000.00'))
    sub.post(Voucher(no='R', doc_id='R', date=date(2026, 1, 20), memo='收入',
                     lines=(Line('1002', Decimal('400.00')),
                            Line('6001', Decimal('-400.00')))))
    close_month(book, sub, 2026, 1)

    edge = Edge(parent='V-HOLD', child='S-01', span=Span(start, None),
                stake=Decimal(80), voting=Decimal(80))
    ownership = GroupOwnership('V-GROUP', 'V-HOLD', (edge,))
    spec = Consolidation(id='V-GROUP', name='V', presentation_currency='CNY',
                         secondary_currency=None, members=('S-01',))

    sheet = consolidated_balance_sheet(book, {'S-01': sub}, day, 'CNY', None,
                                       spec=spec, ownership=ownership)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals.get('归属于母公司所有者权益合计') != Decimal('1920.00'):
        errs.append('A92 合并资产负债表归母权益不符: %s'
                    % totals.get('归属于母公司所有者权益合计'))
    if totals.get('少数股东权益') != Decimal('480.00'):
        errs.append('A92 合并资产负债表少数股东权益不符: %s'
                    % totals.get('少数股东权益'))
    if totals.get('归属于母公司所有者权益合计', 0) + totals.get('少数股东权益', 0)             != totals.get('所有者权益合计'):
        errs.append('A92 归母 + 少数股东 ≠ 权益合计')
    if totals.get('资产合计') != totals.get('负债和所有者权益合计'):
        errs.append('A92 合并资产负债表不平')

    income = consolidated_income_statement(book, {'S-01': sub}, [], 2026, 12,
                                           'CNY', None, spec=spec,
                                           ownership=ownership)
    it = {r.label: r.amount for r in income.totals}
    if it.get('归属于母公司所有者的净利润(本年累计)') != Decimal('320.00'):
        errs.append('A92 归母净利润不符: %s'
                    % it.get('归属于母公司所有者的净利润(本年累计)'))
    if it.get('少数股东损益(本年累计)') != Decimal('80.00'):
        errs.append('A92 少数股东损益不符: %s' % it.get('少数股东损益(本年累计)'))
    if it.get('归属于母公司所有者的净利润(本年累计)', 0)             + it.get('少数股东损益(本年累计)', 0) != it.get('净利润(本年累计)'):
        errs.append('A92 归母净利润 + 少数股东损益 ≠ 净利润')

    # 不给 spec 时保持原样, 不凭空多出两行
    plain = consolidated_balance_sheet(book, {'S-01': sub}, day, 'CNY', None)
    if any(r.label in ('少数股东权益', '归属于母公司所有者权益合计') for r in plain.totals):
        errs.append('A92 未给合并口径时出现了少数股东行')

    # 实体母公司: 自身权益保留、子公司权益抵销、只留少数股东份额
    parent = Ledger()
    parent.org = 'P-01'
    open_books(book, parent, start, Decimal('1920.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('1920.00')),
                               Line('1002', Decimal('-1920.00')))))
    real = GroupOwnership('R-GROUP', 'P-01', (
        Edge('P-01', 'S-01', Span(start, None), Decimal(80), Decimal(80),
             investment=Decimal('1920.00')),))
    real_spec = Consolidation(id='R-GROUP', name='R', presentation_currency='CNY',
                              secondary_currency=None, members=('S-01',))
    real_sheet = consolidated_balance_sheet(book, {'P-01': parent, 'S-01': sub}, day,
                                            'CNY', None, spec=real_spec,
                                            ownership=real)
    real_totals = {r.label: r.amount for r in real_sheet.totals}
    for key in ('资产合计', '所有者权益合计', '归属于母公司所有者权益合计',
                '少数股东权益'):
        if real_totals.get(key) != totals.get(key):
            errs.append('A92 实体母公司 %s 与虚拟根不一致: %s vs %s'
                        % (key, real_totals.get(key), totals.get(key)))
    if real_totals.get('资产合计') != 2400:
        errs.append('A92 实体母公司未剔除长期股权投资: %s'
                    % real_totals.get('资产合计'))
    equity_rows = {r.label: r.amount for name, rows in real_sheet.sections
                   if name == '所有者权益' for r in rows}
    if equity_rows.get('实收资本') != Decimal('1920.00'):
        errs.append('A92 实体母公司权益未按自身科目列示: %s' % equity_rows)

    # 多层持股: A 80% B, B 70% C; 归母 100, 少数股东 20 + 30 = 50
    def chain_ledger(org: str, invest: Decimal = Decimal('0.00')) -> Ledger:
        """造股权链上的一个主体账: 期初 100 元、现金为 0, 可按需追加一笔投资。

        :param org: 主体 id
        :param invest: 追加的长期股权投资额; 为 0 不记
        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = org
        open_books(book, ledger, start, Decimal('100.00'), cash=Decimal('0.00'))
        if invest:
            ledger.post(Voucher(no='I' + org, doc_id='I' + org, date=start, memo='投资',
                                lines=(Line('1511', invest),
                                       Line('1002', -invest))))
        return ledger

    a, b, c = chain_ledger('A', Decimal('80.00')), chain_ledger('B', Decimal('70.00')),         chain_ledger('C')
    chain = GroupOwnership('CHAIN', 'A', (
        Edge('A', 'B', Span(start, None), Decimal(80), Decimal(80),
             investment=Decimal('80.00')),
        Edge('B', 'C', Span(start, None), Decimal(70), Decimal(70),
             investment=Decimal('70.00'))))
    chain_spec = Consolidation(id='CHAIN', name='CHAIN', presentation_currency='CNY',
                               secondary_currency=None, members=('B', 'C'))
    chain_sheet = consolidated_balance_sheet(book, {'A': a, 'B': b, 'C': c}, day,
                                             'CNY', None, spec=chain_spec,
                                             ownership=chain)
    chain_totals = {r.label: r.amount for r in chain_sheet.totals}
    for label, amount in (('资产合计', Decimal('150.00')),
                          ('归属于母公司所有者权益合计', Decimal('100.00')),
                          ('少数股东权益', Decimal('50.00')),
                          ('所有者权益合计', Decimal('150.00'))):
        if chain_totals.get(label) != amount:
            errs.append('A92 多层持股 %s = %s ≠ %s'
                        % (label, chain_totals.get(label), amount))
    return errs


def check_a93(book: Book) -> list[str]:
    """A93 购买法: 商誉按对价与可辨认净资产计量, 两种 NCI 基础都平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .asof import ContractError, Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership, load_ownership
    from .period import open_books
    from .statements import consolidated_balance_sheet

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)

    def parent() -> Ledger:
        """造母公司账: 期初 100 元全额作为对子公司的投资。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'P'
        open_books(book, ledger, start, Decimal('100.00'), cash=Decimal('0.00'))
        ledger.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                            lines=(Line('1511', Decimal('100.00')),
                                   Line('1002', Decimal('-100.00')))))
        return ledger

    def sub() -> Ledger:
        """造子公司账: 期初 100 元、现金为 0。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'S'
        open_books(book, ledger, start, Decimal('100.00'), cash=Decimal('0.00'))
        return ledger

    def sheet(nci_basis: str, nci_fair_value=None):
        """按给定少数股东权益口径出合并资产负债表。

        :param nci_basis: 少数股东权益的计量口径
        :param nci_fair_value: 少数股东权益公允价值; 按账面口径时不传
        :return: 合并资产负债表
        """
        edge = Edge('P', 'S', Span(start, None), Decimal(80), Decimal(80),
                    method='acquisition', investment=Decimal('100.00'),
                    consideration=Decimal('100.00'),
                    identifiable_net_assets=Decimal('100.00'),
                    nci_basis=nci_basis, nci_fair_value=nci_fair_value)
        group = GroupOwnership('ACQ', 'P', (edge,))
        spec = Consolidation(id='ACQ', name='ACQ', presentation_currency='CNY',
                             secondary_currency=None, members=('S',))
        return consolidated_balance_sheet(book, {'P': parent(), 'S': sub()}, day,
                                          'CNY', None, spec=spec, ownership=group)

    for basis, nci_fv, goodwill, nci in (
            ('proportionate', None, Decimal('20.00'), Decimal('20.00')),
            ('fair_value', Decimal('30.00'), Decimal('30.00'), Decimal('30.00'))):
        report = sheet(basis, nci_fv)
        totals = {r.label: r.amount for r in report.totals}
        if totals.get('资产合计') != Decimal('100.00') + goodwill:
            errs.append('A93 %s 资产 ≠ 子公司净资产 + 商誉: %s'
                        % (basis, totals.get('资产合计')))
        if totals.get('归属于母公司所有者权益合计') != Decimal('100.00'):
            errs.append('A93 %s 归母权益不符: %s'
                        % (basis, totals.get('归属于母公司所有者权益合计')))
        if totals.get('少数股东权益') != nci:
            errs.append('A93 %s 少数股东权益不符: %s' % (basis, totals.get('少数股东权益')))
        rows = {r.label: r.amount for name, section in report.sections
                if name == '资产' for r in section}
        if rows.get('商誉') != goodwill:
            errs.append('A93 %s 商誉 %s ≠ %s' % (basis, rows.get('商誉'), goodwill))

    # 负商誉: 对价 70、应享有 80, 差额 10 计入取得当期损益
    cheap = Edge('P', 'S', Span(date(2026, 1, 1), None), Decimal(80), Decimal(80),
                 method='acquisition', investment=Decimal('70.00'),
                 consideration=Decimal('70.00'),
                 identifiable_net_assets=Decimal('100.00'),
                 nci_basis='proportionate')
    group = GroupOwnership('NEG', 'P', (cheap,))
    spec = Consolidation(id='NEG', name='NEG', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    from .statements import consolidated_income_statement
    neg_sheet = consolidated_balance_sheet(book, {'P': parent(), 'S': sub()}, day,
                                           'CNY', None, spec=spec, ownership=group)
    neg_totals = {r.label: r.amount for r in neg_sheet.totals}
    for label, amount in (('资产合计', Decimal('130.00')),
                          ('归属于母公司所有者权益合计', Decimal('110.00')),
                          ('少数股东权益', Decimal('20.00'))):
        if neg_totals.get(label) != amount:
            errs.append('A93 负商誉 %s = %s ≠ %s'
                        % (label, neg_totals.get(label), amount))
    neg_income = consolidated_income_statement(book, {'P': parent(), 'S': sub()}, [],
                                               2026, 12, 'CNY', None, spec=spec,
                                               ownership=group)
    neg_net = {r.label: r.amount for r in neg_income.totals}
    if neg_net.get('净利润(本年累计)') != Decimal('10.00'):
        errs.append('A93 负商誉未计入损益: %s' % neg_net.get('净利润(本年累计)'))
    if neg_net.get('少数股东损益(本年累计)') != 0:
        errs.append('A93 负商誉不应分配给少数股东')

    # 完整商誉缺少 NCI 公允价值: 加载期拒绝
    with TemporaryDirectory() as root:
        path = Path(root) / 'ownership.yaml'
        path.write_text("""- group: X
  root: R
  edges:
    - parent: R
      child: C
      effective: {from: 2026-01-01}
      stake: 80
      method: acquisition
      consideration: 100
      identifiable_net_assets: 100
      nci_basis: fair_value
""", encoding='utf-8')
        try:
            load_ownership(path)
        except ContractError as e:
            if 'nci_fair_value' not in str(e):
                errs.append('A93 完整商誉缺 NCI 公允价值的报错不清晰: %s' % e)
        else:
            errs.append('A93 完整商誉缺 NCI 公允价值未被拒绝')
    return errs


def check_a94(book: Book) -> list[str]:
    """A94 期中取得: 只并入取得日后的损益, 权益按取得日商誉与期末净资产计算。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
    for month, amount in ((1, 250), (8, 300)):
        sub.post(Voucher(no='R%d' % month, doc_id='R%d' % month,
                         date=date(2026, month, 20), memo='收入',
                         lines=(Line('1002', Decimal(str(amount))),
                                Line('6001', Decimal(str(-amount))))))
        close_month(book, sub, 2026, month)

    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('1000.00')),
                               Line('1002', Decimal('-1000.00')))))

    edge = Edge('P', 'S', Span(date(2026, 7, 1), None), Decimal(80), Decimal(80),
                method='acquisition', investment=Decimal('1000.00'),
                consideration=Decimal('1000.00'),
                identifiable_net_assets=Decimal('1250.00'),
                nci_basis='proportionate')
    group = GroupOwnership('MID', 'P', (edge,))
    spec = Consolidation(id='MID', name='MID', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))

    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [], 2026, 12,
                                           'CNY', None, spec=spec, ownership=group)
    totals = {r.label: r.amount for r in income.totals}
    if totals.get('净利润(本年累计)') != Decimal('300.00'):
        errs.append('A94 只应并入取得日后的 300, 实为 %s'
                    % totals.get('净利润(本年累计)'))
    if totals.get('归属于母公司所有者的净利润(本年累计)') != Decimal('240.00'):
        errs.append('A94 归母净利润应为 240, 实为 %s'
                    % totals.get('归属于母公司所有者的净利润(本年累计)'))
    if totals.get('少数股东损益(本年累计)') != Decimal('60.00'):
        errs.append('A94 少数股东损益应为 60, 实为 %s'
                    % totals.get('少数股东损益(本年累计)'))

    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       None, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('1550.00')),
                          ('归属于母公司所有者权益合计', Decimal('1240.00')),
                          ('少数股东权益', Decimal('310.00')),
                          ('所有者权益合计', Decimal('1550.00'))):
        if st.get(label) != amount:
            errs.append('A94 %s = %s ≠ %s' % (label, st.get(label), amount))
    if st.get('资产合计') != st.get('负债和所有者权益合计'):
        errs.append('A94 合并资产负债表不平')
    return errs


def check_a95(book: Book) -> list[str]:
    """A95 全处置: 处置前损益并入, 母公司处置损益替换为合并口径, 处置后出表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day, disposal = date(2007, 1, 1), date(2026, 12, 31), date(2026, 6, 30)

    def build(proceeds: Decimal = Decimal('1200.00'), tag: bool = True):
        """造处置子公司的母子账: 子公司留一笔留存收益, 母公司按 `proceeds` 收款。

        :param proceeds: 处置收款额
        :param tag: 是否给子公司留存收益打标签
        :return: (母公司账, 子公司账, 权益关系)
        """
        sub = Ledger()
        sub.org = 'S'
        open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
        sub.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                         lines=(Line('1002', Decimal('200.00')),
                                Line('6001', Decimal('-200.00')))))
        close_month(book, sub, 2026, 6)
        parent = Ledger()
        parent.org = 'P'
        open_books(book, parent, start, Decimal('1000.00'), cash=Decimal('0.00'))
        parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                            lines=(Line('1511', Decimal('1000.00')),
                                   Line('1002', Decimal('-1000.00')))))
        parent.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 S',
                            lines=(Line('1002', proceeds),
                                   Line('1511', Decimal('-1000.00')),
                                   Line('6301', -proceeds + Decimal('1000.00'),
                                        '处置:S' if tag else ''))))
        close_month(book, parent, 2026, 6)
        edge = Edge('P', 'S', Span(start, disposal), Decimal(100), Decimal(100),
                    method='book_value', investment=Decimal('1000.00'),
                    disposal_proceeds=proceeds)
        return parent, sub, GroupOwnership('DISP', 'P', (edge,))

    parent, sub, group = build()
    spec = Consolidation(id='DISP', name='DISP', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', None, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    if it.get('净利润(本年累计)') != Decimal('200.00'):
        errs.append('A95 处置年度净利润应为 200, 实为 %s'
                    % it.get('净利润(本年累计)'))
    if it.get('归属于母公司所有者的净利润(本年累计)') != Decimal('200.00'):
        errs.append('A95 归母净利润应为 200, 实为 %s'
                    % it.get('归属于母公司所有者的净利润(本年累计)'))
    if it.get('少数股东损益(本年累计)') != 0:
        errs.append('A95 全处置不应有少数股东损益')

    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       None, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('1200.00')),
                          ('归属于母公司所有者权益合计', Decimal('1200.00')),
                          ('少数股东权益', Decimal('0.00')),
                          ('所有者权益合计', Decimal('1200.00'))):
        if st.get(label) != amount:
            errs.append('A95 %s = %s ≠ %s' % (label, st.get(label), amount))

    # 处置价款高于应享有净资产: 合并处置收益 100, 母公司 300, 调整 -200
    parent2, sub2, group2 = build(Decimal('1300.00'))
    income2 = consolidated_income_statement(book, {'P': parent2, 'S': sub2}, [],
                                            2026, 12, 'CNY', None, spec=spec,
                                            ownership=group2)
    it2 = {r.label: r.amount for r in income2.totals}
    if it2.get('净利润(本年累计)') != Decimal('300.00'):
        errs.append('A95 处置收益场景净利润应为 300, 实为 %s'
                    % it2.get('净利润(本年累计)'))

    # 80% 全处置: 少数股东损益 40, 处置后 NCI 归零
    sub80 = Ledger()
    sub80.org = 'S'
    open_books(book, sub80, start, Decimal('1000.00'), cash=Decimal('0.00'))
    sub80.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                       lines=(Line('1002', Decimal('200.00')),
                              Line('6001', Decimal('-200.00')))))
    close_month(book, sub80, 2026, 6)
    parent80 = Ledger()
    parent80.org = 'P'
    open_books(book, parent80, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent80.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                          lines=(Line('1511', Decimal('800.00')),
                                 Line('1002', Decimal('-800.00')))))
    parent80.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 S',
                          lines=(Line('1002', Decimal('960.00')),
                                 Line('1511', Decimal('-800.00')),
                                 Line('6301', Decimal('-160.00'), '处置:S'))))
    close_month(book, parent80, 2026, 6)
    edge80 = Edge('P', 'S', Span(start, disposal), Decimal(80), Decimal(80),
                  method='book_value', investment=Decimal('800.00'),
                  disposal_proceeds=Decimal('960.00'))
    group80 = GroupOwnership('DISP80', 'P', (edge80,))
    spec80 = Consolidation(id='DISP80', name='DISP80', presentation_currency='CNY',
                           secondary_currency=None, members=('S',))
    income80 = consolidated_income_statement(book, {'P': parent80, 'S': sub80}, [],
                                             2026, 12, 'CNY', None, spec=spec80,
                                             ownership=group80)
    it80 = {r.label: r.amount for r in income80.totals}
    for label, amount in (('净利润(本年累计)', Decimal('200.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('160.00')),
                          ('少数股东损益(本年累计)', Decimal('40.00'))):
        if it80.get(label) != amount:
            errs.append('A95 80%% 处置 %s = %s ≠ %s'
                        % (label, it80.get(label), amount))
    sheet80 = consolidated_balance_sheet(book, {'P': parent80, 'S': sub80}, day,
                                         'CNY', None, spec=spec80,
                                         ownership=group80)
    st80 = {r.label: r.amount for r in sheet80.totals}
    if st80.get('资产合计') != Decimal('1160.00'):
        errs.append('A95 80%% 处置资产 = %s ≠ 1160' % st80.get('资产合计'))
    if st80.get('少数股东权益') != 0:
        errs.append('A95 80%% 处置后少数股东权益未归零')

    # 缺少处置标记: 拒绝
    parent3, sub3, group3 = build(tag=False)
    try:
        consolidated_income_statement(book, {'P': parent3, 'S': sub3}, [],
                                      2026, 12, 'CNY', None, spec=spec,
                                      ownership=group3)
    except ValueError as e:
        if '标记' not in str(e):
            errs.append('A95 缺少处置标记的报错不清晰: %s' % e)
    else:
        errs.append('A95 缺少处置标记未被拒绝')
    return errs


def check_a96(book: Book) -> list[str]:
    """A96 丧失控制权但保留股权: 剩余股权按公允价值重计量, 合并损益按整体处置口径。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day, disposal = date(2007, 1, 1), date(2026, 12, 31), date(2026, 6, 30)
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
    sub.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                     lines=(Line('1002', Decimal('200.00')),
                            Line('6001', Decimal('-200.00')))))
    close_month(book, sub, 2026, 6)
    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('1000.00')),
                               Line('1002', Decimal('-1000.00')))))
    parent.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 60%',
                        lines=(Line('1002', Decimal('700.00')),
                               Line('1511', Decimal('-600.00')),
                               Line('6301', Decimal('-100.00'), '处置:S'))))
    close_month(book, parent, 2026, 6)

    edge = Edge('P', 'S', Span(start, disposal), Decimal(100), Decimal(100),
                method='book_value', investment=Decimal('1000.00'),
                disposal_proceeds=Decimal('700.00'),
                retained_stake=Decimal(40), retained_fair_value=Decimal('500.00'))
    group = GroupOwnership('REI', 'P', (edge,))
    spec = Consolidation(id='REI', name='REI', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))

    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', None, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    if it.get('净利润(本年累计)') != Decimal('200.00'):
        errs.append('A96 合并净利润应为 200, 实为 %s'
                    % it.get('净利润(本年累计)'))
    if it.get('归属于母公司所有者的净利润(本年累计)') != Decimal('200.00'):
        errs.append('A96 归母净利润应为 200, 实为 %s'
                    % it.get('归属于母公司所有者的净利润(本年累计)'))

    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       None, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('1200.00')),
                          ('归属于母公司所有者权益合计', Decimal('1200.00')),
                          ('少数股东权益', Decimal('0.00'))):
        if st.get(label) != amount:
            errs.append('A96 %s = %s ≠ %s' % (label, st.get(label), amount))
    rows = {r.label: r.amount for name, section in sheet.sections
            if name == '所有者权益' for r in section}
    if rows.get('剩余股权重计量') != Decimal('100.00'):
        errs.append('A96 剩余股权重计量 %s ≠ 100' % rows.get('剩余股权重计量'))

    # 保留股权缺公允价值: 拒绝
    missing = Edge('P', 'S', Span(start, disposal), Decimal(100), Decimal(100),
                   method='book_value', investment=Decimal('1000.00'),
                   disposal_proceeds=Decimal('700.00'),
                   retained_stake=Decimal(40))
    try:
        consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY', None,
                                   spec=spec,
                                   ownership=GroupOwnership('REI', 'P', (missing,)))
    except ValueError as e:
        if 'retained_fair_value' not in str(e):
            errs.append('A96 缺剩余股权公允价值的报错不清晰: %s' % e)
    else:
        errs.append('A96 缺剩余股权公允价值未被拒绝')

    # 80% 持股处置 60%、保留 20%: 少数股东损益 40, 剩余股权重计量 40
    sub80 = Ledger()
    sub80.org = 'S'
    open_books(book, sub80, start, Decimal('1000.00'), cash=Decimal('0.00'))
    sub80.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                       lines=(Line('1002', Decimal('200.00')),
                              Line('6001', Decimal('-200.00')))))
    close_month(book, sub80, 2026, 6)
    parent80 = Ledger()
    parent80.org = 'P'
    open_books(book, parent80, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent80.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                          lines=(Line('1511', Decimal('800.00')),
                                 Line('1002', Decimal('-800.00')))))
    parent80.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 60%',
                          lines=(Line('1002', Decimal('720.00')),
                                 Line('1511', Decimal('-600.00')),
                                 Line('6301', Decimal('-120.00'), '处置:S'))))
    close_month(book, parent80, 2026, 6)
    edge80 = Edge('P', 'S', Span(start, disposal), Decimal(80), Decimal(80),
                  method='book_value', investment=Decimal('800.00'),
                  disposal_proceeds=Decimal('720.00'),
                  retained_stake=Decimal(20),
                  retained_fair_value=Decimal('240.00'))
    group80 = GroupOwnership('REI80', 'P', (edge80,))
    spec80 = Consolidation(id='REI80', name='REI80', presentation_currency='CNY',
                           secondary_currency=None, members=('S',))
    income80 = consolidated_income_statement(book, {'P': parent80, 'S': sub80}, [],
                                             2026, 12, 'CNY', None, spec=spec80,
                                             ownership=group80)
    it80 = {r.label: r.amount for r in income80.totals}
    for label, amount in (('净利润(本年累计)', Decimal('200.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('160.00')),
                          ('少数股东损益(本年累计)', Decimal('40.00'))):
        if it80.get(label) != amount:
            errs.append('A96 80%% 保留股权 %s = %s ≠ %s'
                        % (label, it80.get(label), amount))
    sheet80 = consolidated_balance_sheet(book, {'P': parent80, 'S': sub80}, day,
                                         'CNY', None, spec=spec80,
                                         ownership=group80)
    st80 = {r.label: r.amount for r in sheet80.totals}
    if st80.get('资产合计') != Decimal('1160.00'):
        errs.append('A96 80%% 保留股权资产 = %s ≠ 1160' % st80.get('资产合计'))
    rows80 = {r.label: r.amount for name, section in sheet80.sections
              if name == '所有者权益' for r in section}
    if rows80.get('剩余股权重计量') != Decimal('40.00'):
        errs.append('A96 80%% 保留股权重计量 = %s ≠ 40'
                    % rows80.get('剩余股权重计量'))
    return errs


def check_a97(book: Book) -> list[str]:
    """A97 投资收益进入利润表: 2007+ 用 6111, 2006 用 5201, 不再漏行。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import income_statement

    errs = []
    for year, code in ((2026, '6111'), (2006, '5201')):
        ledger = Ledger()
        ledger.org = 'SH-01'
        open_books(book, ledger, date(year, 1, 1), Decimal('1000.00'))
        ledger.post(Voucher(no='INV', doc_id='INV', date=date(year, 6, 30),
                            memo='投资收益',
                            lines=(Line('1002', Decimal('100.00')),
                                   Line(code, Decimal('-100.00')))))
        report = income_statement(book, ledger, year, 12)
        ytd = dict(report.sections)['本年累计']
        rows = {r.label: r.amount for r in ytd}
        if rows.get('投资收益') != Decimal('100.00'):
            errs.append('A97 %d 年投资收益未进利润表: %s' % (year, rows.get('投资收益')))
        totals = {r.label: r.amount for r in report.totals}
        if totals.get('净利润(本年累计)') != Decimal('100.00'):
            errs.append('A97 %d 年净利润未包含投资收益: %s'
                        % (year, totals.get('净利润(本年累计)')))
    return errs


def check_a98(book: Book) -> list[str]:
    """A98 商誉减值: 减值后资产与权益同减, 损失进入合并利润表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)

    def build(impairment: Decimal):
        """造带商誉减值的母子账: 母公司投资高于子公司净资产, 差额即商誉。

        :param impairment: 商誉减值额
        :return: (母公司账, 子公司账, 权益关系)
        """
        sub = Ledger()
        sub.org = 'S'
        open_books(book, sub, start, Decimal('100.00'), cash=Decimal('0.00'))
        parent = Ledger()
        parent.org = 'P'
        open_books(book, parent, start, Decimal('120.00'), cash=Decimal('0.00'))
        parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                            lines=(Line('1511', Decimal('120.00')),
                                   Line('1002', Decimal('-120.00')))))
        edge = Edge('P', 'S', Span(start, None), Decimal(100), Decimal(100),
                    method='acquisition', investment=Decimal('120.00'),
                    consideration=Decimal('120.00'),
                    identifiable_net_assets=Decimal('100.00'),
                    nci_basis='proportionate', impairment=impairment,
                    impairment_date=day, impairment_evidence='测试')
        return parent, sub, GroupOwnership('IMP', 'P', (edge,))

    parent, sub, group = build(Decimal('5.00'))
    spec = Consolidation(id='IMP', name='IMP', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       None, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('115.00')),
                          ('归属于母公司所有者权益合计', Decimal('115.00')),
                          ('所有者权益合计', Decimal('115.00'))):
        if st.get(label) != amount:
            errs.append('A98 %s = %s ≠ %s' % (label, st.get(label), amount))
    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', None, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    if it.get('净利润(本年累计)') != Decimal('-5.00'):
        errs.append('A98 商誉减值后净利润应为 -5, 实为 %s'
                    % it.get('净利润(本年累计)'))
    if it.get('其中：商誉减值损失(本年累计)') != Decimal('5.00'):
        errs.append('A98 商誉减值损失未单列')

    # 减值超过商誉
    parent2, sub2, group2 = build(Decimal('30.00'))
    try:
        consolidated_balance_sheet(book, {'P': parent2, 'S': sub2}, day, 'CNY', None,
                                   spec=spec, ownership=group2)
    except ValueError as e:
        if '超过商誉' not in str(e):
            errs.append('A98 超额减值的拒绝理由不清晰: %s' % e)
    else:
        errs.append('A98 减值超过商誉未被拒绝')
    return errs


def check_a99(book: Book) -> list[str]:
    """A99 所有者权益变动表: 期初 + 净利润 + 分配 = 期末, 与账簿逐分相等。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .equity import statement
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books

    errs = []
    start, end = date(2026, 1, 1), date(2026, 12, 31)

    def build(close: bool = True) -> Ledger:
        """造一本带收入与利润分配的账。

        :param close: 是否结账到 2026-12
        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'SH-01'
        open_books(book, ledger, date(2007, 1, 1), Decimal('1000.00'),
                   cash=Decimal('0.00'))
        ledger.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                            lines=(Line('1002', Decimal('200.00')),
                                   Line('6001', Decimal('-200.00')))))
        ledger.post(Voucher(no='D', doc_id='D', date=date(2026, 12, 20), memo='分配',
                            lines=(Line('4104', Decimal('50.00')),
                                   Line('1002', Decimal('-50.00')))))
        if close:
            close_month(book, ledger, 2026, 12)
        return ledger

    report = statement(book, build(), start, end)
    rows = {label: cells for label, cells in report.rows}
    cols = list(report.columns)
    if cols[0] != '实收资本' or cols[-2] != '未分配利润' or cols[-1] != '合计':
        errs.append('A99 列结构不符: %s' % cols)
    def cell(label: str, column: str) -> Decimal:
        """取某行某列的金额。

        :param label: 行名
        :param column: 列名
        :return: 金额
        """
        return rows[label][cols.index(column)]
    if cell('期初余额', '合计') != Decimal('1000.00'):
        errs.append('A99 期初合计 %s ≠ 1000' % cell('期初余额', '合计'))
    if cell('本期净利润', '未分配利润') != Decimal('200.00'):
        errs.append('A99 净利润 %s ≠ 200' % cell('本期净利润', '未分配利润'))
    if cell('对所有者的分配', '未分配利润') != Decimal('-50.00'):
        errs.append('A99 分配 %s ≠ -50' % cell('对所有者的分配', '未分配利润'))
    if cell('期末余额', '合计') != Decimal('1150.00'):
        errs.append('A99 期末合计 %s ≠ 1150' % cell('期末余额', '合计'))
    if (cell('期初余额', '合计') + cell('本期净利润', '合计')
            + cell('对所有者的分配', '合计')) != cell('期末余额', '合计'):
        errs.append('A99 期初 + 净利润 + 分配 ≠ 期末')

    try:
        statement(book, build(close=False), start, end)
    except ValueError as e:
        if '结账' not in str(e):
            errs.append('A99 未结账的拒绝理由不清晰: %s' % e)
    else:
        errs.append('A99 损益未结转仍出了权益变动表')
    return errs


def check_a100(book: Book) -> list[str]:
    """A100 合并权益变动表: 归母与少数股东分列, 期初 + 净利润 = 期末。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .equity import consolidated_statement
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
    sub.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                     lines=(Line('1002', Decimal('200.00')),
                            Line('6001', Decimal('-200.00')))))
    close_month(book, sub, 2026, 12)
    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('800.00')),
                               Line('1002', Decimal('-800.00')))))
    edge = Edge('P', 'S', Span(start, None), Decimal(80), Decimal(80),
                method='book_value', investment=Decimal('800.00'))
    group = GroupOwnership('EQ', 'P', (edge,))
    spec = Consolidation(id='EQ', name='EQ', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    report = consolidated_statement(book, {'P': parent, 'S': sub}, spec,
                                    date(2026, 1, 1), day, ownership=group)
    rows = {label: cells for label, cells in report.rows}
    cols = list(report.columns)
    def cell(label, column):
        """取某行某列的金额。

        :param label: 行名
        :param column: 列名
        :return: 金额
        """
        return rows[label][cols.index(column)]
    for label, parent_v, nci, total in (
            ('期初余额', Decimal('1000.00'), Decimal('200.00'), Decimal('1200.00')),
            ('本期净利润', Decimal('160.00'), Decimal('40.00'), Decimal('200.00')),
            ('期末余额', Decimal('1160.00'), Decimal('240.00'), Decimal('1400.00'))):
        if cell(label, '归属于母公司所有者权益合计') != parent_v                 or cell(label, '少数股东权益') != nci                 or cell(label, '所有者权益合计') != total:
            errs.append('A100 %s 归母/少数股东/合计不符' % label)
    if cell('期末余额', '未分配利润') != Decimal('160.00'):
        errs.append('A100 期末未分配利润应为 160')
    return errs


def check_a101(book: Book) -> list[str]:
    """A101 现金流量表明细行: 按对手科目归类, 三类净额与明细合计一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .cashflow import build
    from .ledger import Ledger, Line, Voucher
    from .period import open_books

    ledger = Ledger()
    ledger.org = 'SH-01'
    open_books(book, ledger, date(2007, 1, 1), Decimal('1000.00'), cash=Decimal('0.00'))
    vouchers = [
        ('S1', date(2026, 3, 1), (Line('1002', Decimal('1130.00')),
                                  Line('6001', Decimal('-1000.00')),
                                  Line('2221', Decimal('-130.00')))),
        ('P1', date(2026, 3, 2), (Line('1401', Decimal('500.00')),
                                  Line('2221', Decimal('65.00')),
                                  Line('1002', Decimal('-565.00')))),
        ('W1', date(2026, 3, 3), (Line('6602', Decimal('100.00')),
                                  Line('2211', Decimal('-100.00')))),
        ('W2', date(2026, 3, 4), (Line('2211', Decimal('100.00')),
                                  Line('1002', Decimal('-100.00')))),
        ('T1', date(2026, 3, 5), (Line('2221', Decimal('65.00')),
                                  Line('1002', Decimal('-65.00')))),
        ('E1', date(2026, 3, 6), (Line('1601', Decimal('200.00')),
                                  Line('1002', Decimal('-200.00')))),
        ('L1', date(2026, 3, 7), (Line('1002', Decimal('300.00')),
                                  Line('2001', Decimal('-300.00')))),
        ('D1', date(2026, 3, 8), (Line('4104', Decimal('50.00')),
                                  Line('1002', Decimal('-50.00')))),
    ]
    for doc_id, day, lines in vouchers:
        ledger.post(Voucher(no=doc_id, doc_id=doc_id, date=day, memo=doc_id,
                            lines=lines))
    flow = build(book, ledger, 2026)
    lines = dict(flow.lines)
    expected = {
        '销售商品、提供劳务收到的现金': Decimal('1130.00'),
        '购买商品、接受劳务支付的现金': Decimal('-565.00'),
        '支付给职工以及为职工支付的现金': Decimal('-100.00'),
        '支付的各项税费': Decimal('-65.00'),
        '购建固定资产、无形资产和其他长期资产支付的现金': Decimal('-200.00'),
        '取得借款收到的现金': Decimal('300.00'),
        '分配股利、利润或偿付利息支付的现金': Decimal('-50.00'),
    }
    errs = []
    for label, amount in expected.items():
        if lines.get(label) != amount:
            errs.append('A101 %s = %s ≠ %s' % (label, lines.get(label), amount))
    if sum((amount for label, amount in flow.lines
            if label.startswith(('销售', '购买', '支付给', '支付的各项', '收到其他', '支付其他'))),
           Decimal('0.00')) != flow.operating:
        errs.append('A101 经营活动明细合计 ≠ 经营净额')
    if sum((amount for label, amount in flow.lines
            if label.startswith(('购建', '处置', '投资', '收回', '取得投资', '收到其他与投资'))),
           Decimal('0.00')) != flow.investing:
        errs.append('A101 投资活动明细合计 ≠ 投资净额')
    if sum((amount for label, amount in flow.lines
            if label.startswith(('吸收', '取得借款', '偿还', '分配', '收到其他与筹资', '支付其他与筹资'))),
           Decimal('0.00')) != flow.financing:
        errs.append('A101 筹资活动明细合计 ≠ 筹资净额')
    return errs


def check_a102(book: Book) -> list[str]:
    """A102 合并现金明细: 内部收付在明细行上抵消, 且明细合计仍等于三类净额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .consolidation import load_consolidations
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook
    from .statements import consolidated_cashflow

    errs = []
    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE),
                            load_flows(), load_entities(), fx=fx)
    spec = next(c for c in load_consolidations() if c.id == 'CN-GROUP')
    members = {k: v for k, v in ledgers.items() if k in spec.members}
    flow = consolidated_cashflow(book, members, 2026, 'CNY', fx)
    lines = dict(flow.lines)
    if lines.get('收到其他与经营活动有关的现金'):
        errs.append('A102 内部收款未在明细行抵消: %s'
                    % lines.get('收到其他与经营活动有关的现金'))
    if lines.get('支付其他与经营活动有关的现金'):
        errs.append('A102 内部付款未在明细行抵消: %s'
                    % lines.get('支付其他与经营活动有关的现金'))
    if sum(lines.values(), Decimal('0.00')) != flow.net:
        errs.append('A102 明细合计 %s ≠ 三类净额 %s'
                    % (sum(lines.values(), Decimal('0.00')), flow.net))
    # 明细逐行相加应落回各类净额
    groups = {
        'operating': ('销售', '购买', '支付给', '支付的各项', '收到其他与经营', '支付其他与经营'),
        'investing': ('购建', '处置', '投资', '收回', '取得投资', '收到其他与投资', '支付其他与投资'),
        'financing': ('吸收', '取得借款', '偿还', '分配', '收到其他与筹资', '支付其他与筹资'),
    }
    for category, prefixes in groups.items():
        total = sum((amount for label, amount in flow.lines
                     if label.startswith(prefixes)), Decimal('0.00'))
        if total != getattr(flow, category):
            errs.append('A102 %s 明细合计 %s ≠ 净额 %s'
                        % (category, total, getattr(flow, category)))
    return errs


def check_a103(book: Book) -> list[str]:
    """A103 境外经营处置: 累计折算差额随处置转入损益, 只转归母份额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span, parse_span
    from .consolidation import Consolidation
    from .fx import FxBook, FxRate
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)
    from .translation import translation_reserve

    errs = []
    start, day, disposal = date(2019, 1, 1), date(2026, 12, 31), date(2026, 6, 30)
    # 资本按建账日 6.50 折算, 期末 7.00: 1000 美元资本累计折算差额 500
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2025-12-31'}, 'A103'),
               rate=Decimal('6.50'), source='A103 造数'),
        FxRate(span=parse_span({'from': '2026-01-01'}, 'A103'),
               rate=Decimal('7.00'), source='A103 造数')]})

    def build(stake: Decimal, investment: Decimal, proceeds: Decimal):
        """造处置境外子公司的母子账: 子公司以 USD 记账。

        :param stake: 持股比例
        :param investment: 母公司投资额
        :param proceeds: 处置收款额
        :return: (母公司账, 子公司账, 权益关系)
        """
        sub = Ledger()
        sub.org = 'S'
        sub.currency = 'USD'
        open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
        parent = Ledger()
        parent.org = 'P'
        open_books(book, parent, start, investment, cash=Decimal('0.00'))
        parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资 S',
                            lines=(Line('1511', investment),
                                   Line('1002', -investment))))
        parent.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 S',
                            lines=(Line('1002', proceeds),
                                   Line('1511', -investment),
                                   Line('6301', -proceeds + investment, '处置:S'))))
        close_month(book, parent, 2026, 6)
        edge = Edge('P', 'S', Span(start, disposal), stake, stake,
                    method='book_value', investment=investment,
                    disposal_proceeds=proceeds)
        return parent, sub, GroupOwnership('FXD', 'P', (edge,))

    spec = Consolidation(id='FXD', name='FXD', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))

    # 全资: 卖价 7000 = 折算后账面 7000, 母公司账上处置收益 500 全是折算差额
    parent, sub, group = build(Decimal(100), Decimal('6500.00'), Decimal('7000.00'))
    if translation_reserve(book, sub, disposal, fx, 'CNY') != Decimal('500.00'):
        errs.append('A103 造数有误: 累计折算差额应为 500, 实为 %s'
                    % translation_reserve(book, sub, disposal, fx, 'CNY'))
    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', fx, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    for label, amount in (('净利润(本年累计)', Decimal('500.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('500.00'))):
        if it.get(label) != amount:
            errs.append('A103 全资处置 %s = %s ≠ %s' % (label, it.get(label), amount))
    if it.get('少数股东损益(本年累计)') != 0:
        errs.append('A103 全资处置不应有少数股东损益')

    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       fx, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('7000.00')),
                          ('归属于母公司所有者权益合计', Decimal('7000.00')),
                          ('所有者权益合计', Decimal('7000.00'))):
        if st.get(label) != amount:
            errs.append('A103 全资处置后 %s = %s ≠ %s' % (label, st.get(label), amount))

    # 处置前: 折算差额在合并权益里单列, 且权益分项之和等于归母合计
    before = consolidated_balance_sheet(book, {'P': parent, 'S': sub},
                                        disposal - timedelta(days=1), 'CNY', fx,
                                        spec=spec, ownership=group)
    rows = {r.label: r.amount for name, section in before.sections
            if name == '所有者权益' for r in section}
    if rows.get('外币报表折算差额') != Decimal('500.00'):
        errs.append('A103 处置前折算差额 %s ≠ 500' % rows.get('外币报表折算差额'))
    if sum(rows.values(), Decimal('0.00')) != Decimal('7000.00'):
        errs.append('A103 处置前权益分项之和 %s ≠ 7000'
                    % sum(rows.values(), Decimal('0.00')))

    # 80% 持股: 只转归母份额 400, 少数股东那一份随权益出表, 不进损益
    parent80, sub80, group80 = build(Decimal(80), Decimal('5200.00'), Decimal('5600.00'))
    income80 = consolidated_income_statement(book, {'P': parent80, 'S': sub80}, [],
                                             2026, 12, 'CNY', fx, spec=spec,
                                             ownership=group80)
    it80 = {r.label: r.amount for r in income80.totals}
    for label, amount in (('净利润(本年累计)', Decimal('400.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('400.00'))):
        if it80.get(label) != amount:
            errs.append('A103 80%% 处置 %s = %s ≠ %s'
                        % (label, it80.get(label), amount))
    if it80.get('少数股东损益(本年累计)') != 0:
        errs.append('A103 80% 处置不应有少数股东损益')
    sheet80 = consolidated_balance_sheet(book, {'P': parent80, 'S': sub80}, day,
                                         'CNY', fx, spec=spec, ownership=group80)
    st80 = {r.label: r.amount for r in sheet80.totals}
    if st80.get('资产合计') != Decimal('5600.00'):
        errs.append('A103 80%% 处置后资产 = %s ≠ 5600' % st80.get('资产合计'))
    return errs


def check_a104(book: Book) -> list[str]:
    """A104 关联方附注: 关系取自股权图, 交易取自合同主数据, 余额两侧轧平。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .notes import related_party_note
    from .rules import RuleBook

    errs = []
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ids = [e.id for e in load_entities()]
    day = date(2026, 12, 31)
    notes = {e: related_party_note(book, ledgers[e], day, ids)
             for e in ('SH-01', 'BJ-01')}

    for entity, other in (('SH-01', 'BJ-01'), ('BJ-01', 'SH-01')):
        relations = notes[entity]['relations']
        if (entity, other, '同受一方控制', '股权图 CN-GROUP') not in relations:
            errs.append('A104 %s 未识别出与 %s 的关联关系: %s' % (entity, other, relations))
        deals = notes[entity]['deals']
        if len(deals) != 1 or deals[0][4] != 'IC-2026-01':
            errs.append('A104 %s 关联交易清单不符: %s' % (entity, deals))
        elif deals[0][3] != Decimal('11300.00') or deals[0][1] != other:
            errs.append('A104 %s 关联交易金额或对方不符: %s' % (entity, deals[0]))
        if any(row[4] == 'HT-2026-01' for row in deals):
            errs.append('A104 %s 把非关联方合同列入关联交易' % entity)

    sh, bj = notes['SH-01']['balances'], notes['BJ-01']['balances']
    if sh.get('应收') != Decimal('5300.00'):
        errs.append('A104 SH-01 内部应收 %s ≠ 5300' % sh.get('应收'))
    if bj.get('应付') != Decimal('5300.00'):
        errs.append('A104 BJ-01 内部应付 %s ≠ 5300' % bj.get('应付'))
    if sh.get('应收') != bj.get('应付'):
        errs.append('A104 两主体内部往来余额不轧平: %s / %s' % (sh, bj))

    # 三节附注必须真的接进 notes.render, 而不是只有函数没人调用
    from .notes import render

    text = render(book, ledgers['SH-01'], day, region='310000')
    for needle in ('## 八、关联方及关联交易', 'BJ-01', '## 九、或有事项', 'CT-2026-01',
                   '## 十、资产负债表日后事项', 'SE-2026-01'):
        if needle not in text:
            errs.append('A104 附注缺少 %s' % needle)
    return errs


def check_a105(book: Book) -> list[str]:
    """A105 或有事项: 概率档决定确认还是披露, 附注合计勾稽预计负债余额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import yaml as _yaml

    from .asof import ContractError
    from .ledger import Ledger
    from .notes import contingency_note, load_contingencies

    errs = []
    ledger = Ledger()
    ledger.org = 'SH-01'
    day = date(2026, 12, 31)
    rows, booked = contingency_note(book, ledger, day)
    if [r['id'] for r in rows] != ['CT-2026-01']:
        errs.append('A105 报表日应披露的或有事项不符: %s' % [r['id'] for r in rows])
    if booked != Decimal('0.00'):
        errs.append('A105 空账套的预计负债余额应为 0, 实为 %s' % booked)
    if sum((r['recognized'] for r in rows), Decimal('0.00')) != booked:
        errs.append('A105 附注已确认金额与预计负债余额不勾稽')

    base = {'entity': 'SH-01', 'id': 'CT-X', 'as_of': '2026-12-31',
            'nature': '未决诉讼', 'probability': 'possible',
            'amount': '100.00', 'recognized': '0.00'}
    cases = {
        '概率档越界': dict(base, probability='maybe'),
        '很可能未确认': dict(base, probability='probable'),
        '非很可能已确认': dict(base, recognized='10.00'),
        '已确认超过事项金额': dict(base, probability='probable', amount='10.00',
                                   recognized='20.00'),
        '金额为负': dict(base, amount='-1.00'),
    }
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'contingencies.yaml'
        for name, row in cases.items():
            path.write_text(_yaml.safe_dump([row], allow_unicode=True), encoding='utf-8')
            try:
                load_contingencies(path)
            except ContractError:
                continue
            errs.append('A105 %s 未被拒绝' % name)

        # 已了结的事项不再披露
        closed = dict(base, resolved='2026-06-30')
        path.write_text(_yaml.safe_dump([closed], allow_unicode=True), encoding='utf-8')
        if contingency_note(book, ledger, day, path)[0]:
            errs.append('A105 已了结的或有事项仍被披露')
    return errs


def check_a106(book: Book) -> list[str]:
    """A106 日后事项: 窗口、类别与调整事项的账上体现都必须成立。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import yaml as _yaml

    from .asof import ContractError
    from .ledger import Ledger, Line, Voucher
    from .notes import load_subsequent, subsequent_note

    errs = []
    day = date(2026, 12, 31)
    approvals, events = load_subsequent()
    if approvals.get('SH-01') != (day, date(2027, 4, 20)):
        errs.append('A106 批准报出日登记不符: %s' % (approvals.get('SH-01'),))
    if [e['id'] for e in events] != ['SE-2026-01']:
        errs.append('A106 日后事项清单不符: %s' % [e['id'] for e in events])

    ledger = Ledger()
    ledger.org = 'SH-01'
    rows, approved = subsequent_note(ledger, day)
    if approved != date(2027, 4, 20) or [r['id'] for r in rows] != ['SE-2026-01']:
        errs.append('A106 附注取数不符: %s / %s' % (approved, [r['id'] for r in rows]))
    if subsequent_note(ledger, date(2026, 9, 30))[0]:
        errs.append('A106 非报告日仍出日后事项')

    approval = {'entity': 'SH-01', 'balance_sheet_date': '2026-12-31',
                'approved': '2027-04-20'}
    event = {'entity': 'SH-01', 'id': 'SE-X', 'date': '2027-02-10',
             'nature': 'non_adjusting', 'event': '测试', 'amount': '1.00'}
    cases = {
        '事项日早于资产负债表日': dict(event, date='2026-12-01'),
        '事项日晚于批准报出日': dict(event, date='2027-05-01'),
        '类别越界': dict(event, nature='unknown'),
        '调整事项未指明凭证': dict(event, nature='adjusting'),
        '未登记批准报出日': dict(event, entity='ZZ'),
    }
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'subsequent.yaml'
        for name, row in cases.items():
            path.write_text(_yaml.safe_dump({'approvals': [approval], 'events': [row]},
                                            allow_unicode=True), encoding='utf-8')
            try:
                load_subsequent(path)
            except ContractError:
                continue
            errs.append('A106 %s 未被拒绝' % name)

        # 调整事项: 凭证必须在账上, 且晚于资产负债表日
        adjusting = dict(event, id='SE-A', nature='adjusting', voucher='V-2027-01')
        path.write_text(_yaml.safe_dump({'approvals': [approval], 'events': [adjusting]},
                                        allow_unicode=True), encoding='utf-8')
        try:
            subsequent_note(ledger, day, path)
        except ContractError:
            pass
        else:
            errs.append('A106 调整事项未在账上却未被拒绝')
        ledger.post(Voucher(no='V-2027-01', doc_id='V-2027-01', date=date(2027, 1, 10),
                            memo='日后调整', lines=(Line('1002', Decimal('10.00')),
                                                   Line('4103', Decimal('-10.00')))))
        if [r['id'] for r in subsequent_note(ledger, day, path)[0]] != ['SE-A']:
            errs.append('A106 已入账的调整事项未出现在附注里')
    return errs


def check_a107(book: Book) -> list[str]:
    """A107 分部报告: 地区分部按主体归集, 分部间抵销后与合并报表逐分相等。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .consolidation import load_consolidations
    from .documents import load_documents, money
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .notes import render_segments, segment_note
    from .rules import RuleBook

    errs = []
    fx = FxBook.load()
    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), entities, fx=fx)
    spec = next(c for c in load_consolidations() if c.id == 'CN-GROUP')
    members = {k: v for k, v in ledgers.items() if k in spec.members}
    note = segment_note(book, members, entities, spec, date(2026, 12, 31), 2026,
                        'CNY', fx, docs)

    rows = {r['entity']: r for r in note['rows']}
    if set(rows) != {'SH-01', 'BJ-01'}:
        errs.append('A107 分部清单不符: %s' % sorted(rows))
    for entity, row in rows.items():
        if money(row['external'] + row['internal']) != row['revenue']:
            errs.append('A107 %s 对外收入 + 分部间收入 ≠ 分部收入合计' % entity)

    # 内部销售 11300 含税、税率 13% -> 抵销 10000; 资产与负债两侧都只抵内部往来 5300
    if note['elimination']['revenue'] != Decimal('10000.00'):
        errs.append('A107 收入抵销 %s ≠ 10000' % note['elimination']['revenue'])
    for key in ('assets', 'liabilities'):
        if note['elimination'][key] != Decimal('5300.00'):
            errs.append('A107 %s 抵销 %s ≠ 内部往来 5300'
                        % (key, note['elimination'][key]))
    for key in ('revenue', 'assets', 'liabilities'):
        if money(note['total'][key] - note['elimination'][key]) != note['consolidated'][key]:
            errs.append('A107 %s 分部合计 − 抵销 ≠ 合并数' % key)

    text = render_segments(note)
    for row in note['rows']:
        if row['name'] not in text:
            errs.append('A107 分部 %s 未出现在附注里' % row['name'])

    from .api import Service

    service = Service(book, RuleBook.load(), fx, entities, ledgers,
                      {e.id: [d for d in docs if d.entity == e.id] for e in entities},
                      load_flows())
    status, body, _ = service.route('GET', '/api/consolidations/CN-GROUP/segment-note',
                                    {'as_of': ['2026-12-31']}, None, None)
    if status != 200 or body.get('elimination', {}).get('revenue') != Decimal('10000.00'):
        errs.append('A107 分部附注接口返回不符: %s' % status)
    if '分部报告' not in body.get('markdown', ''):
        errs.append('A107 分部附注接口未返回正文')
    return errs


def check_a108(book: Book) -> list[str]:
    """A108 完整商誉: 减值在归母与少数股东之间分摊, 负商誉全部归归母损益。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)

    def build(consideration: Decimal, nci_fv: Decimal, impairment: Decimal = Decimal('0.00'),
              acquired: date = start):
        """造分步取得子公司的母子账, 并直接出两张合并报表。

        :param consideration: 本次支付对价
        :param nci_fv: 少数股东权益公允价值
        :param impairment: 已计提的商誉减值
        :param acquired: 取得日
        :return: (合并资产负债表, 合并利润表)
        """
        parent = Ledger()
        parent.org = 'P'
        open_books(book, parent, acquired, consideration, cash=Decimal('0.00'))
        parent.post(Voucher(no='I', doc_id='I', date=acquired, memo='投资',
                            lines=(Line('1511', consideration),
                                   Line('1002', -consideration))))
        sub = Ledger()
        sub.org = 'S'
        open_books(book, sub, acquired, Decimal('100.00'), cash=Decimal('0.00'))
        edge = Edge('P', 'S', Span(acquired, None), Decimal(80), Decimal(80),
                    method='acquisition', investment=consideration,
                    consideration=consideration,
                    identifiable_net_assets=Decimal('100.00'),
                    nci_basis='fair_value', nci_fair_value=nci_fv,
                    impairment=impairment,
                    impairment_date=date(2026, 6, 30) if impairment else None)
        group = GroupOwnership('FULL', 'P', (edge,))
        spec = Consolidation(id='FULL', name='FULL', presentation_currency='CNY',
                             secondary_currency=None, members=('S',))
        sheets = {'P': parent, 'S': sub}
        return (consolidated_balance_sheet(book, sheets, day, 'CNY', None,
                                           spec=spec, ownership=group),
                consolidated_income_statement(book, sheets, [], 2026, 12, 'CNY', None,
                                              spec=spec, ownership=group))

    # 完整商誉 30: 减值 10 按持股在归母与少数股东之间分摊(8 / 2)
    sheet, income = build(Decimal('100.00'), Decimal('30.00'), Decimal('10.00'))
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('120.00')),
                          ('归属于母公司所有者权益合计', Decimal('92.00')),
                          ('少数股东权益', Decimal('28.00')),
                          ('所有者权益合计', Decimal('120.00'))):
        if st.get(label) != amount:
            errs.append('A108 完整商誉减值 %s = %s ≠ %s' % (label, st.get(label), amount))
    it = {r.label: r.amount for r in income.totals}
    for label, amount in (('净利润(本年累计)', Decimal('-10.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('-8.00')),
                          ('少数股东损益(本年累计)', Decimal('-2.00'))):
        if it.get(label) != amount:
            errs.append('A108 完整商誉减值 %s = %s ≠ %s' % (label, it.get(label), amount))

    # 减值超过完整商誉: 拒绝
    edge = Edge('P', 'S', Span(start, None), Decimal(80), Decimal(80),
                method='acquisition', investment=Decimal('100.00'),
                consideration=Decimal('100.00'),
                identifiable_net_assets=Decimal('100.00'),
                nci_basis='fair_value', nci_fair_value=Decimal('30.00'),
                impairment=Decimal('31.00'), impairment_date=date(2026, 6, 30))
    spec = Consolidation(id='FULL', name='FULL', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('100.00'), cash=Decimal('0.00'))
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('100.00'), cash=Decimal('0.00'))
    try:
        consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY', None,
                                   spec=spec,
                                   ownership=GroupOwnership('FULL', 'P', (edge,)))
    except ValueError as e:
        if '商誉减值' not in str(e):
            errs.append('A108 超额减值的报错不清晰: %s' % e)
    else:
        errs.append('A108 减值超过完整商誉未被拒绝')

    # 负商誉: 对价 70 + NCI 公允 20 < 可辨认净资产 100, 差额 10 全部归归母
    sheet, income = build(Decimal('70.00'), Decimal('20.00'), acquired=date(2026, 1, 1))
    st = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('资产合计', Decimal('100.00')),
                          ('归属于母公司所有者权益合计', Decimal('80.00')),
                          ('少数股东权益', Decimal('20.00'))):
        if st.get(label) != amount:
            errs.append('A108 完整商誉负商誉 %s = %s ≠ %s'
                        % (label, st.get(label), amount))
    rows = {r.label: r.amount for name, section in sheet.sections
            if name == '资产' for r in section}
    if rows.get('商誉'):
        errs.append('A108 负商誉不应确认商誉: %s' % rows.get('商誉'))
    it = {r.label: r.amount for r in income.totals}
    if it.get('净利润(本年累计)') != Decimal('10.00'):
        errs.append('A108 完整商誉负商誉未计入损益: %s'
                    % it.get('净利润(本年累计)'))
    if it.get('少数股东损益(本年累计)') != 0:
        errs.append('A108 负商誉不应分配给少数股东')
    return errs


def check_a109(book: Book) -> list[str]:
    """A109 合并导出: 四表两附注落盘且与主表同源, 成员缺席显式拒绝。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .asof import parse_period
    from .consolidation import Consolidation, load_consolidations
    from .documents import load_documents
    from .export import export_consolidation
    from .flows import load_flows, load_settlements
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    errs = []
    fx = FxBook.load()
    docs = load_documents(FIXTURE)
    flows = load_flows()
    ledgers = build_ledgers(book, RuleBook.load(), docs, flows, load_entities(), fx=fx)
    spec = next(c for c in load_consolidations() if c.id == 'CN-GROUP')
    expected = {'balance_sheet.md', 'income_statement.md', 'cashflow.md',
                'equity_statement.md', 'cashflow_note.md', 'segment.md'}
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / spec.id
        written = export_consolidation(
            book, ledgers, spec, date(2026, 12, 31), root, docs=docs,
            settlements=load_settlements(contracts=flows[0]), fx=fx)
        if set(written) != expected:
            errs.append('A109 导出清单不符: %s' % sorted(written))
        for name in sorted(expected):
            if not (root / name).exists():
                errs.append('A109 %s 未落盘' % name)
        sheet = (root / 'balance_sheet.md').read_text(encoding='utf-8')
        if '合并资产负债表' not in sheet or '归属于母公司所有者权益合计' not in sheet:
            errs.append('A109 合并资产负债表内容不符')
        segment = (root / 'segment.md').read_text(encoding='utf-8')
        if '分部间抵销' not in segment or '合并合计' not in segment:
            errs.append('A109 分部附注内容不符')

        export_consolidation(book, ledgers, spec, date(2026, 12, 31), root, docs=docs,
                             settlements=load_settlements(contracts=flows[0]), fx=fx,
                             period=parse_period('2026Q3'))
        income = (root / 'income_statement.md').read_text(encoding='utf-8')
        if '2026Q3' not in income:
            errs.append('A109 按期间导出未切到 2026Q3')

    # 加纳成员已有账簿: 这个口径也应当能整包导出
    ghana = next(c for c in load_consolidations() if c.id == 'GH-GROUP')
    with TemporaryDirectory() as tmp:
        written = export_consolidation(book, ledgers, ghana, date(2026, 12, 31), Path(tmp))
        if set(written) != expected:
            errs.append('A109 加纳口径导出清单不符: %s' % sorted(written))

    # 成员不在本账套: 拒绝, 不出全零报表
    absent = Consolidation(id='ZZ-GROUP', name='ZZ-GROUP', presentation_currency='CNY',
                           secondary_currency=None, members=('GH-01', 'ZZ-99'))
    with TemporaryDirectory() as tmp:
        try:
            export_consolidation(book, ledgers, absent, date(2026, 12, 31), Path(tmp))
        except ValueError as e:
            if 'ZZ-99' not in str(e):
                errs.append('A109 成员缺席的报错不清晰: %s' % e)
        else:
            errs.append('A109 成员缺席未被拒绝')
    return errs


def check_a110(book: Book) -> list[str]:
    """A110 三层持股权益变动表: 成分按"母公司 + 子公司取得日后增量×持股"归属。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .equity import consolidated_statement
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import consolidated_balance_sheet

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)

    def build(invest: Decimal = Decimal('800.00')):
        """造三层股权链 P→S1→S2。

        :param invest: P 对 S1 的投资额
        :return: ({主体: 账簿}, 权益关系, 合并口径)
        """
        top = Ledger()
        top.org = 'P'
        open_books(book, top, start, Decimal('1000.00'), cash=Decimal('0.00'))
        top.post(Voucher(no='I1', doc_id='I1', date=start, memo='投资 S1',
                         lines=(Line('1511', invest), Line('1002', -invest))))
        mid = Ledger()
        mid.org = 'S1'
        open_books(book, mid, start, Decimal('1000.00'), cash=Decimal('0.00'))
        mid.post(Voucher(no='I2', doc_id='I2', date=start, memo='投资 S2',
                         lines=(Line('1511', Decimal('700.00')),
                                Line('1002', Decimal('-700.00')))))
        low = Ledger()
        low.org = 'S2'
        open_books(book, low, start, Decimal('1000.00'), cash=Decimal('0.00'))
        low.post(Voucher(no='R', doc_id='R', date=date(2026, 6, 20), memo='收入',
                         lines=(Line('1002', Decimal('100.00')),
                                Line('6001', Decimal('-100.00')))))
        close_month(book, low, 2026, 6)
        edges = (Edge('P', 'S1', Span(start, None), Decimal(80), Decimal(80),
                      method='book_value', investment=invest),
                 Edge('S1', 'S2', Span(start, None), Decimal(70), Decimal(70),
                      method='book_value', investment=Decimal('700.00')))
        group = GroupOwnership('3L', 'P', edges)
        spec = Consolidation(id='3L', name='3L', presentation_currency='CNY',
                             secondary_currency=None, members=('S1', 'S2'))
        return {'P': top, 'S1': mid, 'S2': low}, group, spec

    ledgers, group, spec = build()
    statement = consolidated_statement(book, ledgers, spec, date(2026, 1, 1), day,
                                       ownership=group)
    columns = list(statement.columns)
    rows = {label: cells for label, cells in statement.rows}

    def cell(label: str, column: str) -> Decimal:
        """取某行某列的金额。

        :param label: 行名
        :param column: 列名
        :return: 金额
        """
        return rows[label][columns.index(column)]

    # S2 净利 100 → S1 应享 70 → 归母 0.8×70 = 56; 少数 0.2×70 + 0.3×100 = 44
    for label, column, amount in (
            ('期末余额', '实收资本', Decimal('1000.00')),
            ('期末余额', '未分配利润', Decimal('56.00')),
            ('期末余额', '归属于母公司所有者权益合计', Decimal('1056.00')),
            ('期末余额', '少数股东权益', Decimal('544.00')),
            ('期末余额', '所有者权益合计', Decimal('1600.00')),
            ('本期净利润', '归属于母公司所有者权益合计', Decimal('56.00')),
            ('本期净利润', '少数股东权益', Decimal('44.00')),
            ('期初余额', '归属于母公司所有者权益合计', Decimal('1000.00')),
            ('期初余额', '少数股东权益', Decimal('500.00'))):
        if cell(label, column) != amount:
            errs.append('A110 %s/%s = %s ≠ %s'
                        % (label, column, cell(label, column), amount))

    # 每行的成分之和必须等于归母合计, 期末还要等于合并报表权益合计
    for label, cells in statement.rows:
        parts = sum(cells[:len(columns) - 3], Decimal('0.00'))
        if parts != cells[columns.index('归属于母公司所有者权益合计')]:
            errs.append('A110 %s 的成分之和 %s ≠ 归母合计' % (label, parts))
        if cells[columns.index('少数股东权益')] < 0:
            errs.append('A110 %s 少数股东权益为负' % label)

    sheet = consolidated_balance_sheet(book, ledgers, day, 'CNY', None, spec=spec,
                                       ownership=group)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['所有者权益合计'] != cell('期末余额', '所有者权益合计'):
        errs.append('A110 权益变动表期末 %s ≠ 合并报表 %s'
                    % (cell('期末余额', '所有者权益合计'), totals['所有者权益合计']))

    # 投资高于应享有取得日净资产: 差额单列"合并价差", 不悄悄并进未分配利润
    ledgers2, group2, spec2 = build(Decimal('900.00'))
    statement2 = consolidated_statement(book, ledgers2, spec2, date(2026, 1, 1), day,
                                        ownership=group2)
    columns2 = list(statement2.columns)
    rows2 = {label: cells for label, cells in statement2.rows}
    closing = rows2['期末余额']
    if closing[columns2.index('归属于母公司所有者权益合计')] != Decimal('956.00'):
        errs.append('A110 合并价差场景归母权益 %s ≠ 956'
                    % closing[columns2.index('归属于母公司所有者权益合计')])
    if closing[columns2.index('未分配利润')] != Decimal('-44.00'):
        errs.append('A110 合并价差未落到未分配利润: %s'
                    % closing[columns2.index('未分配利润')])
    return errs


def check_a111(book: Book) -> list[str]:
    """A111 持有待售的减值转回与出售: 转回不超已计提额, 出售冲平 1481/1482。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .assets import FixedAsset
    from .documents import money
    from .held_for_sale import HeldAsset, classify, holding, revalue, sell
    from .ledger import Ledger, Line, Voucher
    from .notes import accumulated_of
    from .period import open_books

    errs = []
    day, later = date(2026, 6, 30), date(2026, 9, 30)
    asset = FixedAsset(id='HFS-2', name='待售设备', cost=Decimal('60000.00'),
                       start=date(2024, 6, 10), years=5, salvage_rate=Decimal('0.05'),
                       tax_years=10, org='SH-01')
    ledger = Ledger()
    ledger.org = 'SH-01'
    open_books(book, ledger, date(2007, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='B', doc_id='B', date=date(2024, 6, 10), memo='购置',
                        lines=(Line('1601', Decimal('60000.00')),
                               Line('1002', Decimal('-60000.00')))))
    accumulated = accumulated_of(asset, day)
    ledger.post(Voucher(no='折-202606', doc_id='DEP-202606', date=day, memo='折旧',
                        lines=(Line('6602', accumulated), Line('1602', -accumulated))))

    carrying = asset.cost - accumulated
    classify(book, ledger, day, [HeldAsset(asset, Decimal('32000.00'))])
    loss = carrying - Decimal('32000.00')
    if holding(ledger, asset.id, day) != (carrying, loss):
        errs.append('A111 分类后(原值, 减值) = %s ≠ (%s, %s)'
                    % (holding(ledger, asset.id, day), carrying, loss))

    # 回升 3000, 小于已计提减值: 只转回 3000
    if revalue(book, ledger, later, asset.id, Decimal('35000.00')) is None:
        errs.append('A111 公允价值回升未生成转回凭证')
    _, impairment = holding(ledger, asset.id, later)
    if impairment != loss - Decimal('3000.00'):
        errs.append('A111 转回后减值 %s ≠ %s' % (impairment, loss - Decimal('3000.00')))
    if revalue(book, ledger, later, asset.id, Decimal('35000.00')):
        errs.append('A111 同一重估日重复转回')

    # 回升到高于原账面价值: 最多把减值转回为零, 不确认额外收益
    revalue(book, ledger, date(2026, 10, 31), asset.id, Decimal('90000.00'))
    _, impairment = holding(ledger, asset.id, date(2026, 10, 31))
    if impairment != 0:
        errs.append('A111 减值未转回为零: %s' % impairment)
    if ledger.balance_of('6701', date(2026, 10, 31)) != 0:
        errs.append('A111 转回超限: 6701 余额 %s ≠ 0'
                    % ledger.balance_of('6701', date(2026, 10, 31)))

    # 平价出售: 1481/1482 清零, 无处置损益
    sale_day = date(2026, 11, 30)
    sell(book, ledger, sale_day, asset.id, carrying)
    if holding(ledger, asset.id, sale_day) != (Decimal('0.00'), Decimal('0.00')):
        errs.append('A111 出售后持有待售科目未清零')
    if ledger.balance_of('6115', sale_day) != 0:
        errs.append('A111 平价出售却确认了处置损益')
    if sell(book, ledger, sale_day, asset.id, carrying):
        errs.append('A111 重复出售又生成了凭证')
    try:
        sell(book, ledger, date(2026, 12, 31), asset.id, carrying)
    except ContractError:
        pass
    else:
        errs.append('A111 已售出资产再次出售未被拒绝')

    # 亏损出售: 1481 - 1482 与价款的差额进处置损益
    other = FixedAsset(id='HFS-3', name='待售车辆', cost=Decimal('20000.00'),
                       start=date(2024, 6, 10), years=5, salvage_rate=Decimal('0.05'),
                       tax_years=10, org='SH-01')
    ledger.post(Voucher(no='B2', doc_id='B2', date=date(2024, 6, 10), memo='购置',
                        lines=(Line('1601', Decimal('20000.00')),
                               Line('1002', Decimal('-20000.00')))))
    accumulated2 = accumulated_of(other, day)
    ledger.post(Voucher(no='折2-202606', doc_id='DEP2-202606', date=day, memo='折旧',
                        lines=(Line('6602', accumulated2), Line('1602', -accumulated2))))
    cost2 = Decimal('20000.00') - accumulated2
    classify(book, ledger, day, [HeldAsset(other, cost2, Decimal('0.00'))])
    sell(book, ledger, sale_day, other.id, Decimal('1000.00'))
    loss_row = ledger.balance_of('6115', sale_day)
    if loss_row != money(cost2 - Decimal('1000.00')):
        errs.append('A111 亏损出售的处置损益 %s ≠ %s'
                    % (loss_row, cost2 - Decimal('1000.00')))
    return errs


def check_a112(book: Book) -> list[str]:
    """A112 含负债的处置组: 按辅助核算归集, 资产转 1481、负债转 2245, 报表分列。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .held_for_sale import classify_group, group_holding, group_tag, sell_group
    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import balance_sheet

    errs = []
    day, later = date(2026, 6, 30), date(2026, 9, 30)
    tag = group_tag('GRP-RETAIL')

    def setup() -> Ledger:
        """造分部报表用的账: 一条零售业务线打了分部标签, 另一条没打。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'SH-01'
        open_books(book, ledger, date(2007, 1, 1), Decimal('100000.00'))
        ledger.post(Voucher(no='G', doc_id='G', date=date(2026, 1, 10), memo='零售业务线',
                            lines=(Line('1405', Decimal('30000.00'), '', aux=(tag,)),
                                   Line('1601', Decimal('20000.00'), '', aux=(tag,)),
                                   Line('2202', Decimal('-8000.00'), '', aux=(tag,)),
                                   Line('1002', Decimal('-42000.00')))))
        ledger.post(Voucher(no='O', doc_id='O', date=date(2026, 2, 10), memo='其他业务',
                            lines=(Line('1405', Decimal('10000.00')),
                                   Line('1002', Decimal('-10000.00')))))
        return ledger

    ledger = setup()
    classify_group(book, ledger, day, 'GRP-RETAIL', Decimal('45000.00'),
                   Decimal('1000.00'), evidence='董事会决议 BG-2026-07')
    assets, liabilities, impairment = group_holding(ledger, 'GRP-RETAIL', day)
    for label, actual, expected in (('组内资产', assets, Decimal('50000.00')),
                                    ('组内负债', liabilities, Decimal('8000.00')),
                                    ('组内减值', impairment, Decimal('0.00'))):
        if actual != expected:
            errs.append('A112 %s = %s ≠ %s' % (label, actual, expected))
    if ledger.balance_of('1405', day) != Decimal('10000.00'):
        errs.append('A112 组外存货被误转: %s' % ledger.balance_of('1405', day))
    if ledger.balance_of('2202', day) != 0 or ledger.balance_of('1601', day) != 0:
        errs.append('A112 组内负债或固定资产未清零')
    if ledger.balance_of('1481', day) != Decimal('50000.00') or \
            ledger.balance_of('2245', day) != Decimal('-8000.00'):
        errs.append('A112 待售资产/负债科目余额不符: %s / %s'
                    % (ledger.balance_of('1481', day), ledger.balance_of('2245', day)))
    if classify_group(book, ledger, day, 'GRP-RETAIL', Decimal('45000.00'), Decimal('1000.00')):
        errs.append('A112 同一分类日重复分类又生成了凭证')

    # 报表分列: 持有待售资产(净额) 与 持有待售负债
    ledger.adoption = 'a2'
    rows = {r.label: r.amount for _, section in balance_sheet(book, ledger, day).sections
            for r in section}
    for label, amount in (('持有待售资产', Decimal('50000.00')),
                          ('持有待售负债', Decimal('8000.00'))):
        if rows.get(label) != amount:
            errs.append('A112 报表 %s = %s ≠ %s' % (label, rows.get(label), amount))

    # 减值: 净资产 42000 高于 37000, 计提 5000 并列在待售资产净额里
    ledger2 = setup()
    classify_group(book, ledger2, day, 'GRP-RETAIL', Decimal('38000.00'),
                   Decimal('1000.00'))
    if group_holding(ledger2, 'GRP-RETAIL', day)[2] != Decimal('5000.00'):
        errs.append('A112 处置组减值 %s ≠ 5000'
                    % (group_holding(ledger2, 'GRP-RETAIL', day)[2]))
    ledger2.adoption = 'a2'
    rows2 = {r.label: r.amount for _, section in balance_sheet(book, ledger2, day).sections
             for r in section}
    if rows2.get('持有待售资产') != Decimal('45000.00'):
        errs.append('A112 减值后待售资产净额 %s ≠ 45000' % rows2.get('持有待售资产'))

    # 出售: 价款 40000 + 承接负债 8000 + 已提减值 5000 − 资产 50000 = 收益 3000
    voucher = sell_group(book, ledger2, later, 'GRP-RETAIL', Decimal('40000.00'))
    if voucher is None:
        errs.append('A112 出售处置组未生成凭证')
    if group_holding(ledger2, 'GRP-RETAIL', later) != (Decimal(0), Decimal(0),
                                                       Decimal(0)):
        errs.append('A112 出售后待售科目未清零')
    if ledger2.balance_of('6115', later) != Decimal('-3000.00'):
        errs.append('A112 处置组出售损益 %s ≠ -3000' % ledger2.balance_of('6115', later))
    if sell_group(book, ledger2, later, 'GRP-RETAIL', Decimal('40000.00')):
        errs.append('A112 重复出售又生成了凭证')

    # 组内不得含现金、损益与权益; 空标记直接拒绝
    bad = Ledger()
    bad.org = 'SH-01'
    open_books(book, bad, date(2007, 1, 1), Decimal('1000.00'))
    bad.post(Voucher(no='C', doc_id='C', date=date(2026, 1, 10), memo='组内现金',
                     lines=(Line('1002', Decimal('100.00'), '', aux=(tag,)),
                            Line('6001', Decimal('-100.00'), '', aux=(tag,)))))
    for label, group_id in (('组内现金与损益', 'GRP-RETAIL'), ('空处置组', 'NOPE')):
        try:
            classify_group(book, bad, day, group_id, Decimal('100.00'))
        except ContractError:
            continue
        errs.append('A112 %s 未被拒绝' % label)
    return errs


def check_a113(book: Book) -> list[str]:
    """A113 合并税额不抵消: 一方留抵、一方应交, 资产与负债各列各的, 不互相轧差。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook
    from .statements import consolidated_balance_sheet

    errs = []
    fx, day = FxBook.load(), date(2026, 12, 31)
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE),
                            load_flows(), load_entities(), fx=fx)
    ledgers = _group_members(ledgers)
    # 单主体口径不变: 上海是留抵资产, 北京是应交负债
    sh = {r.label: r.amount for _, section in balance_sheet(book, ledgers['SH-01'], day).sections
          for r in section}
    bj = {r.label: r.amount for _, section in balance_sheet(book, ledgers['BJ-01'], day).sections
          for r in section}
    # 2026-10-23: 上海 2011 年前不计地方教育附加(见 tax/local/310000_local_edu_2011.yaml),
    # 2006–2010 少计提 2% 后留抵由 1491.95 变为 1556.55
    if sh.get('应交税费(留抵税额)') != Decimal('1556.55'):
        errs.append('A113 上海留抵 %s ≠ 1556.55' % sh.get('应交税费(留抵税额)'))
    if bj.get('应交税费') != Decimal('5892.56'):
        errs.append('A113 北京应交税费 %s ≠ 5892.56' % bj.get('应交税费'))

    # 合并口径: 留抵单列资产, 应交按毛额列负债, 两者不轧差
    sheet = consolidated_balance_sheet(book, ledgers, day, 'CNY', fx)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('留抵税额') != Decimal('1556.55'):
        errs.append('A113 合并留抵资产 %s ≠ 1556.55' % rows.get('留抵税额'))
    if rows.get('应交税费') != Decimal('5892.56'):
        errs.append('A113 合并应交税费 %s ≠ 5892.56' % rows.get('应交税费'))
    if totals['资产合计'] != Decimal('330520.55'):
        errs.append('A113 合并资产 %s ≠ 330520.55' % totals['资产合计'])
    if totals['负债合计'] != Decimal('26052.56'):
        errs.append('A113 合并负债 %s ≠ 26052.56' % totals['负债合计'])
    if totals['资产合计'] - totals['负债合计'] != totals['所有者权益合计']:
        errs.append('A113 合并资产负债表不平')
    return errs


def check_a114(book: Book) -> list[str]:
    """A114 成分归属: 三层人民币逐位等价旧口径; 两层外币按功能货币归属、只差商誉。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span, parse_span
    import warnings

    from .consolidation import BookValueDivergence, Consolidation, worksheet
    from .fx import FxBook, FxRate
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)

    def three_level():
        """造三层股权链 P→S1→S2。

        :return: ({主体: 账簿}, 权益关系, 合并口径)
        """
        top = Ledger()
        top.org = 'P'
        open_books(book, top, start, Decimal('1000.00'), cash=Decimal('0.00'))
        top.post(Voucher(no='I1', doc_id='I1', date=start, memo='投资 S1',
                         lines=(Line('1511', Decimal('800.00')),
                                Line('1002', Decimal('-800.00')))))
        mid = Ledger()
        mid.org = 'S1'
        open_books(book, mid, start, Decimal('1000.00'), cash=Decimal('0.00'))
        mid.post(Voucher(no='I2', doc_id='I2', date=start, memo='投资 S2',
                         lines=(Line('1511', Decimal('700.00')),
                                Line('1002', Decimal('-700.00')))))
        low = Ledger()
        low.org = 'S2'
        open_books(book, low, start, Decimal('1000.00'), cash=Decimal('0.00'))
        low.post(Voucher(no='R', doc_id='R', date=date(2026, 6, 20), memo='收入',
                         lines=(Line('1002', Decimal('100.00')),
                                Line('6001', Decimal('-100.00')))))
        close_month(book, low, 2026, 6)
        edges = (Edge('P', 'S1', Span(start, None), Decimal(80), Decimal(80),
                      method='book_value', investment=Decimal('800.00')),
                 Edge('S1', 'S2', Span(start, None), Decimal(70), Decimal(70),
                      method='book_value', investment=Decimal('700.00')))
        spec = Consolidation(id='3L', name='3L', presentation_currency='CNY',
                             secondary_currency=None, members=('S1', 'S2'))
        return {'P': top, 'S1': mid, 'S2': low}, GroupOwnership('3L', 'P', edges), spec

    # 基线: 全人民币时新算法必须与旧口径逐分相同(没有折算、没有可剔的内部投资折算差)
    ledgers, group, spec = three_level()
    ws = worksheet(book, ledgers, spec, day, ownership=group)
    rows = {code: amount for _name, amount, code in ws['parent_rows']}
    for code, amount in (('4001', Decimal('1000.00')), ('4103', Decimal('56.00'))):
        if rows.get(code) != amount:
            errs.append('A114 人民币基线 %s = %s ≠ %s' % (code, rows.get(code), amount))
    if any(code == 'ELIM' for _n, _a, code in ws['parent_rows']):
        errs.append('A114 人民币基线不该出现合并价差')
    if ws['parent'] != Decimal('1056.00') or ws['nci'] != Decimal('544.00'):
        errs.append('A114 人民币基线 归母/少数 = %s / %s' % (ws['parent'], ws['nci']))

    # 两层外币: S1 持 S2 70%, P 持 S1 80%, 期末 7.0(取得日 6.5)
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2025-12-31'}, 'A114'),
               rate=Decimal('6.50'), source='A114 造数'),
        FxRate(span=parse_span({'from': '2026-01-01'}, 'A114'),
               rate=Decimal('7.00'), source='A114 造数')]})

    def two_level(acq_at: date, pre_re: Decimal):
        """造两层股权链, 子公司以外币记账并带取得前留存收益。

        :param acq_at: 取得日
        :param pre_re: 取得前留存收益
        :return: ({主体: 账簿}, 权益关系, 合并口径)
        """
        top = Ledger()
        top.org = 'P'
        open_books(book, top, start, Decimal('1000.00'), cash=Decimal('0.00'))
        top.post(Voucher(no='I1', doc_id='I1', date=start, memo='投资 S1',
                         lines=(Line('1511', Decimal('800.00')),
                                Line('1002', Decimal('-800.00')))))
        mid = Ledger()
        mid.org = 'S1'
        mid.currency = 'USD'
        open_books(book, mid, start, Decimal('100.00'), cash=Decimal('0.00'))
        mid.post(Voucher(no='I2', doc_id='I2', date=start, memo='投资 S2',
                         lines=(Line('1511', Decimal('70.00')),
                                Line('1002', Decimal('-70.00')))))
        low = Ledger()
        low.org = 'S2'
        low.currency = 'USD'
        open_books(book, low, start, Decimal('100.00'), cash=Decimal('0.00'))
        if pre_re:
            low.post(Voucher(no='PRE', doc_id='PRE', date=date(2010, 6, 30),
                             memo='取得前留存',
                             lines=(Line('1002', pre_re), Line('6001', -pre_re))))
            close_month(book, low, 2010, 6)
        low.post(Voucher(no='R', doc_id='R', date=date(2026, 6, 20), memo='收入',
                         lines=(Line('1002', Decimal('100.00')),
                                Line('6001', Decimal('-100.00')))))
        close_month(book, low, 2026, 6)
        edges = (Edge('P', 'S1', Span(start, None), Decimal(80), Decimal(80),
                      method='book_value', investment=Decimal('800.00')),
                 Edge('S1', 'S2', Span(acq_at, None), Decimal(70), Decimal(70),
                      method='book_value', investment=Decimal('455.00')))
        spec = Consolidation(id='FX2', name='FX2', presentation_currency='CNY',
                             secondary_currency=None, members=('S1', 'S2'))
        return ({'P': top, 'S1': mid, 'S2': low},
                GroupOwnership('FX2', 'P', edges), spec)

    # 取得日无留存: 归母 = 资本 1000 + 取得后留存 392 + CTA 40, 差额只剩商誉 280
    ledgers2, group2, spec2 = two_level(start, Decimal('0.00'))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        result = worksheet(book, ledgers2, spec2, day, fx, ownership=group2,
                           currency='CNY')
    # 溢价只记诊断、不告警(合并价差本身是干净的商誉)
    if [str(w.message) for w in caught if isinstance(w.message, BookValueDivergence)]:
        errs.append('A114 溢价收购不该发告警')
    kinds = {(d['edge'], d['kind']) for d in result['diagnostics']}
    if kinds != {('P->S1', 'premium')}:
        errs.append('A114 溢价诊断不符: %s' % kinds)
    got = {code: amount for _name, amount, code in result['parent_rows']}
    if result['parent'] != Decimal('1152.00'):
        errs.append('A114 外币两层归母 %s ≠ 1152' % result['parent'])
    for code, amount in (('4001', Decimal('1000.00')), ('4103', Decimal('392.00')),
                         ('OCI-FX', Decimal('40.00')), ('ELIM', Decimal('-280.00'))):
        if got.get(code) != amount:
            errs.append('A114 外币两层 %s = %s ≠ %s' % (code, got.get(code), amount))
    if sum(got.values(), Decimal('0.00')) != result['parent']:
        errs.append('A114 外币两层成分之和 ≠ 归母合计')

    # 取得日已有留存 50 USD: 那 50 美元按取得日汇率固化, 只有汇率变动进 OCI;
    # 取得日之后的 100 美元才进未分配利润
    ledgers3, group3, spec3 = two_level(date(2015, 1, 1), Decimal('50.00'))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        result3 = worksheet(book, ledgers3, spec3, day, fx, ownership=group3,
                            currency='CNY')
    notes3 = [str(w.message) for w in caught
              if isinstance(w.message, BookValueDivergence)]
    if not any('S1->S2' in n and '-33.3%' in n for n in notes3):
        errs.append('A114 折价收购未告警: %s' % notes3)
    kinds3 = {(d['edge'], d['kind']) for d in result3['diagnostics']}
    if kinds3 != {('P->S1', 'premium'), ('S1->S2', 'discount')}:
        errs.append('A114 折溢价诊断分级不符: %s' % kinds3)
    got3 = {code: amount for _name, amount, code in result3['parent_rows']}
    for code, amount in (('4103', Decimal('392.00')), ('OCI-FX', Decimal('54.00'))):
        if got3.get(code) != amount:
            errs.append('A114 取得日留存 %s = %s ≠ %s' % (code, got3.get(code), amount))
    if sum(got3.values(), Decimal('0.00')) != result3['parent']:
        errs.append('A114 取得日留存的成分之和 ≠ 归母合计')
    return errs


def check_a115(book: Book) -> list[str]:
    """A115 不再满足持有待售: 转回固定资产, 补提持有期折旧并转回减值。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .assets import FixedAsset
    from .held_for_sale import HeldAsset, classify, holding, unclassify
    from .ledger import Ledger, Line, Voucher
    from .notes import accumulated_of
    from .period import open_books
    from .rules import RuleBook

    errs = []
    rules = RuleBook.load()
    day, back = date(2026, 6, 30), date(2026, 12, 31)
    asset = FixedAsset(id='HFS-4', name='待售设备', cost=Decimal('60000.00'),
                       start=date(2024, 6, 10), years=5, salvage_rate=Decimal('0.05'),
                       tax_years=10, org='SH-01')
    ledger = Ledger()
    ledger.org = 'SH-01'
    open_books(book, ledger, date(2007, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='B', doc_id='B', date=date(2024, 6, 10), memo='购置',
                        lines=(Line('1601', Decimal('60000.00')),
                               Line('1002', Decimal('-60000.00')))))
    accumulated = accumulated_of(asset, day)
    ledger.post(Voucher(no='折-202606', doc_id='DEP-202606', date=day, memo='折旧',
                        lines=(Line('6602', accumulated), Line('1602', -accumulated))))
    carrying = asset.cost - accumulated
    classify(book, ledger, day, [HeldAsset(asset, Decimal('32000.00'))])
    impairment = carrying - Decimal('32000.00')
    if holding(ledger, asset.id, day) != (carrying, impairment):
        errs.append('A115 造数: 分类后(原值, 减值)不符')

    # 期末不再满足条件: 假定从未划分, 6 个月应补 5700 折旧, 减值 5200 全额转回
    vouchers = unclassify(book, ledger, back, asset, rules=rules, evidence='决议 BG-2026-12')
    if len(vouchers) != 3:
        errs.append('A115 应生成重分类/补提折旧/转回减值三张凭证, 实为 %d' % len(vouchers))
    if holding(ledger, asset.id, back) != (Decimal('0.00'), Decimal('0.00')):
        errs.append('A115 转回后待售科目未清零')
    if ledger.balance_of('1481', back) or ledger.balance_of('1482', back):
        errs.append('A115 1481/1482 仍有余额')
    expected_acc = accumulated_of(asset, back)
    if ledger.balance_of('1601', back) != asset.cost:
        errs.append('A115 固定资产原值 %s ≠ %s'
                    % (ledger.balance_of('1601', back), asset.cost))
    if ledger.balance_of('1602', back) != -expected_acc:
        errs.append('A115 累计折旧 %s ≠ %s'
                    % (ledger.balance_of('1602', back), -expected_acc))
    # 净值 = 假定从未划分时应有的金额
    if ledger.balance_of('1601', back) + ledger.balance_of('1602', back) != \
            asset.cost - expected_acc:
        errs.append('A115 净值不等于"假定未划分"的金额')
    if ledger.balance_of('6701', back) != 0:
        errs.append('A115 减值未转回: 6701 = %s' % ledger.balance_of('6701', back))
    if ledger.balance_of('6602', back) != expected_acc:
        errs.append('A115 补提折旧后费用总额 %s ≠ %s'
                    % (ledger.balance_of('6602', back), expected_acc))
    try:
        unclassify(book, ledger, back, asset, rules=rules)
    except ContractError:
        pass
    else:
        errs.append('A115 已转回的资产再次转回未被拒绝')
    return errs


def check_a116(book: Book) -> list[str]:
    """A116 未实现利润按期末结存比例拆: 卖掉的已实现, 没卖的才冲回。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import Document, money
    from .ledger import Ledger, Line, Voucher
    from .multi import eliminations
    from .period import open_books

    errs = []
    day = date(2026, 12, 31)
    sale = Document(id='IC-1', kind='none', issued=date(2026, 6, 1), amount=money(11300),
                    rate=Decimal('0.13'), purpose='internal', event='internal_sale',
                    entity='S', counterparty='B', cost=money(5000))
    if sale.net != Decimal('10000.00'):
        errs.append('A116 造数: 内部销售不含税 %s ≠ 10000' % sale.net)

    def buyer(stock: Decimal) -> Ledger:
        """造内部采购方账: 按需记一笔 1405 存货。

        :param stock: 存货金额; 为 0 不记
        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'B'
        open_books(book, ledger, date(2007, 1, 1), Decimal('100000.00'))
        if stock:
            ledger.post(Voucher(no='P', doc_id='P', date=date(2026, 6, 1), memo='内部采购',
                                lines=(Line('1405', stock), Line('1002', -stock))))
        return ledger

    seller = Ledger()
    seller.org = 'S'
    open_books(book, seller, date(2007, 1, 1), Decimal('100000.00'))

    # 期末只剩一半: 未实现 5000 × 50% = 2500
    lines, unrealized = eliminations(book, [sale], day, {'S': seller, 'B': buyer(
        Decimal('5000.00'))})
    if unrealized != Decimal('2500.00'):
        errs.append('A116 期末结存一半时未实现利润 %s ≠ 2500' % unrealized)
    if sum((line.amount for line in lines), Decimal('0.00')) != 0:
        errs.append('A116 抵消分录自身不平')

    # 全部结存: 全额冲回; 全部售出: 不冲回
    _, kept = eliminations(book, [sale], day, {'S': seller,
                                               'B': buyer(Decimal('10000.00'))})
    if kept != Decimal('5000.00'):
        errs.append('A116 全部结存时未实现利润 %s ≠ 5000' % kept)
    _, gone = eliminations(book, [sale], day, {'S': seller, 'B': buyer(Decimal('0.00'))})
    if gone != 0:
        errs.append('A116 全部售出后仍冲回未实现利润 %s' % gone)

    # 拿不到账套时退回旧口径: 全额冲回, 不静默变成 0
    _, naive = eliminations(book, [sale], day)
    if naive != Decimal('5000.00'):
        errs.append('A116 无账套时的保守口径 %s ≠ 5000' % naive)
    return errs


def check_a117(book: Book) -> list[str]:
    """A117 每股收益: 分母按天加权, 分子取归母; 没有普通股的主体一律不适用。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import yaml as _yaml

    from .asof import ContractError
    from .eps import earnings_per_share, load_shares, shares_at, weighted_average
    from .ledger import Ledger, Line, Voucher
    from .notes import eps_note, render
    from .period import close_month, open_books
    from .reports import income_statement

    errs = []
    year, day = 2026, date(2026, 12, 31)
    ledger = Ledger()
    ledger.org = 'JSC-01'
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='R', doc_id='R', date=date(2026, 3, 20), memo='收入',
                        lines=(Line('1002', Decimal('10000.00')),
                               Line('6001', Decimal('-10000.00')))))
    close_month(book, ledger, 2026, 3)
    net = dict((r.label, r.amount) for r in
               income_statement(book, ledger, year, 12).totals)['净利润(本年累计)']
    if net != Decimal('10000.00'):
        errs.append('A117 造数: 净利润 %s ≠ 10000' % net)

    register = None
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'shares.yaml'
        path.write_text(_yaml.safe_dump([{
            'entity': 'JSC-01', 'par_value': '1.00', 'dilutive_shares': '0.00',
            'changes': [{'date': '2006-01-01', 'shares': '1000.00'},
                        {'date': '2026-07-01', 'shares': '1200.00'}]}],
            allow_unicode=True), encoding='utf-8')
        registers = load_shares(path)
        register = registers['JSC-01']

        # 1-6 月 1000 股(181 天), 7-12 月 1200 股(184 天)
        expected = (Decimal(1000) * 181 + Decimal(1200) * 184) / Decimal(365)
        if weighted_average(register, date(year, 1, 1), day) != expected:
            errs.append('A117 加权平均股数 %s ≠ %s'
                        % (weighted_average(register, date(year, 1, 1), day), expected))
        result = earnings_per_share(net, register, date(year, 1, 1), day)
        if result['basic'] != Decimal('9.08'):
            errs.append('A117 基本每股收益 %s ≠ 9.08' % result['basic'])
        if result['diluted'] != result['basic']:
            errs.append('A117 无稀释性潜在普通股时稀释 EPS 应等于基本 EPS')

        diluted = dict(_yaml.safe_load(path.read_text(encoding='utf-8'))[0])
        diluted['dilutive_shares'] = '100.00'
        path.write_text(_yaml.safe_dump([diluted], allow_unicode=True), encoding='utf-8')
        reg2 = load_shares(path)['JSC-01']
        if earnings_per_share(net, reg2, date(year, 1, 1), day)['diluted'] != Decimal('8.33'):
            errs.append('A117 稀释每股收益 %s ≠ 8.33'
                        % earnings_per_share(net, reg2, date(year, 1, 1), day)['diluted'])

        # 变更日必须递增; 期初之前没有登记直接拒绝
        bad = [{'entity': 'JSC-01', 'changes': [
            {'date': '2026-07-01', 'shares': '1000'}, {'date': '2026-01-01', 'shares': '900'}]}]
        path.write_text(_yaml.safe_dump(bad, allow_unicode=True), encoding='utf-8')
        try:
            load_shares(path)
        except ContractError:
            pass
        else:
            errs.append('A117 变更日倒序未被拒绝')
        try:
            shares_at(register, date(2005, 12, 31))
        except ContractError:
            pass
        else:
            errs.append('A117 登记日之前取股数未被拒绝')

    # 附注: 有登记就出表, 没有就写"不适用"(演示主体都是有限责任公司)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'shares.yaml'
        path.write_text(_yaml.safe_dump([{
            'entity': 'JSC-01', 'changes': [{'date': '2006-01-01', 'shares': '1000'}]}],
            allow_unicode=True), encoding='utf-8')
        note = eps_note(book, ledger, year, end=day, shares=load_shares(path))
        if note is None or note['basic'] != Decimal('10.00'):
            errs.append('A117 附注每股收益不符: %s' % note)
        text = render(book, ledger, day, region='310000')
        if '不适用: 本主体未发行普通股' not in text:
            errs.append('A117 无普通股的主体未在附注里写"不适用"')
    return errs


def check_a118(book: Book) -> list[str]:
    """A118 比较期间每股收益: 逐年加权股数各算各的, 没有普通股就不出这一列。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import yaml as _yaml

    from .comparison import build, render
    from .eps import load_shares
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books

    errs = []
    ledger = Ledger()
    ledger.org = 'JSC-02'
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    for year in (2025, 2026):
        ledger.post(Voucher(no='R%d' % year, doc_id='R%d' % year,
                            date=date(year, 6, 20), memo='收入',
                            lines=(Line('1002', Decimal('10000.00')),
                                   Line('6001', Decimal('-10000.00')))))
        close_month(book, ledger, year, 6)

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'shares.yaml'
        path.write_text(_yaml.safe_dump([{
            'entity': 'JSC-02',
            'changes': [{'date': '2006-01-01', 'shares': '1000.00'},
                        {'date': '2026-07-01', 'shares': '1200.00'}]}],
            allow_unicode=True), encoding='utf-8')
        shares = load_shares(path)
        rows = build(book, ledger, [2025, 2026], shares=shares)
        if [r.eps for r in rows] != [Decimal('10.00'), Decimal('9.08')]:
            errs.append('A118 逐年每股收益 %s ≠ [10.00, 9.08]' % [r.eps for r in rows])
        table = render(rows)
        if '基本每股收益' not in table or '10.00' not in table or '9.08' not in table:
            errs.append('A118 比较表未列出每股收益: %s' % table)

    # 没有股本登记: 不出这一列, 也不写空值
    plain = build(book, ledger, [2025, 2026])
    if any(r.eps is not None for r in plain):
        errs.append('A118 无普通股的主体仍给出了每股收益')
    if '每股收益' in render(plain):
        errs.append('A118 无普通股时比较表仍留了空列')
    return errs


def check_a119(book: Book) -> list[str]:
    """A119 合并每股收益: 分子取归母净利润, 分母取母公司股数, 不拿净利润合计去除。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import yaml as _yaml

    from .asof import Span
    from .consolidation import Consolidation
    from .eps import consolidated_eps, load_shares
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books

    errs = []
    start, day = date(2007, 1, 1), date(2026, 12, 31)
    parent = Ledger()
    parent.org = 'P-JSC'
    open_books(book, parent, start, Decimal('100000.00'))
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('100000.00'))
    for ledger, profit in ((parent, Decimal('10000.00')), (sub, Decimal('20000.00'))):
        ledger.post(Voucher(no='R', doc_id='R', date=date(2026, 6, 20), memo='收入',
                            lines=(Line('1002', profit), Line('6001', -profit))))
        close_month(book, ledger, 2026, 6)
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资',
                        lines=(Line('1511', Decimal('80000.00')),
                               Line('1002', Decimal('-80000.00')))))
    edge = Edge('P-JSC', 'S', Span(start, None), Decimal(80), Decimal(80),
                method='book_value', investment=Decimal('80000.00'))
    group = GroupOwnership('EPS-G', 'P-JSC', (edge,))
    spec = Consolidation(id='EPS-G', name='EPS-G', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'shares.yaml'
        path.write_text(_yaml.safe_dump([{
            'entity': 'P-JSC',
            'changes': [{'date': '2006-01-01', 'shares': '1000.00'}]}],
            allow_unicode=True), encoding='utf-8')
        shares = load_shares(path)
        result = consolidated_eps(book, {'P-JSC': parent, 'S': sub}, spec,
                                  date(2026, 1, 1), day, ownership=group, shares=shares)
        # 归母 = 10000 + 0.8×20000 = 26000; 若错用净利润合计 30000, EPS 会是 30.00
        if result is None or result['profit'] != Decimal('26000.00'):
            errs.append('A119 合并口径的分子不是归母净利润: %s' % result)
        elif result['basic'] != Decimal('26.00'):
            errs.append('A119 合并每股收益 %s ≠ 26.00' % result['basic'])
        if result and (result['root'] != 'P-JSC' or result['spec'] != 'EPS-G'):
            errs.append('A119 股本登记主体或合并口径不符: %s' % result)

    # 根是虚拟汇总节点: 没有股本, 返回 None, 不替它挑一个成员当上市公司
    virtual = GroupOwnership('EPS-V', 'HOLD', (edge,))
    spec2 = Consolidation(id='EPS-V', name='EPS-V', presentation_currency='CNY',
                          secondary_currency=None, members=('S',))
    if consolidated_eps(book, {'P-JSC': parent, 'S': sub}, spec2,
                        date(2026, 1, 1), day, ownership=virtual) is not None:
        errs.append('A119 虚拟根不应给出合并每股收益')

    # 接口同口径: 演示的 CN-GROUP 是虚拟根, 应返回"不适用"而不是 0
    from .api import Service

    status, body, _ = Service.load().route('GET', '/api/consolidations/CN-GROUP/eps',
                                           {'year': ['2026'], 'month': ['12']},
                                           None, None)
    if status != 200 or body.get('applicable') is not False:
        errs.append('A119 合并 EPS 接口对虚拟根应返回不适用: %s' % body)
    return errs


def check_a120(book: Book) -> list[str]:
    """A120 1993 工业企业会计制度: 科目按行业取表、凭证能记、报表按会工 01/02 出。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'IND-01'
    ledger.industry = '工业'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 3, 10), memo='采购',
                        lines=(Line('123', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='销售',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('123', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 60:
        errs.append('A120 1993 工业科目表应有 60 个科目, 实为 %d' % len(accounts))
    codes = {a.code for a in accounts}
    for code in ('101', '191', '301', '405', '542'):
        if code not in codes:
            errs.append('A120 科目表缺少 %s' % code)
    debit, credit = ledger.total(day)
    if debit != credit:
        errs.append('A120 试算不平: %s / %s' % (debit, credit))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A120 会工01 存货 %s ≠ 10000' % rows.get('存货'))
    if rows.get('未交税金') != Decimal('5200.00'):
        errs.append('A120 会工01 未交税金 %s ≠ 5200' % rows.get('未交税金'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A120 会工01 资产负债表不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))

    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('产品销售收入', Decimal('40000.00')),
                          ('产品销售成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A120 会工02 %s = %s ≠ %s' % (label, income.get(label), amount))

    # 行业口径: 没标行业的主体不能套工业科目; 1993-07-01 之前没有制度
    plain = Ledger()
    plain.org = 'IND-02'
    try:
        plain.coa(book, day)
    except ContractError:
        pass
    else:
        errs.append('A120 未标行业的主体拿到了工业科目表')
    try:
        book.coa(date(1993, 6, 30), industry='工业')
    except ContractError:
        pass
    else:
        errs.append('A120 1993-07-01 之前不该有可用制度')
    return errs


def check_a121(book: Book) -> list[str]:
    """A121 1993 商品流通企业会计制度: 与工业同区间并存, 按行业各取各的科目与报表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'COM-01'
    ledger.industry = '商品流通'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 3, 10), memo='采购',
                        lines=(Line('135', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='销售',
                        lines=(Line('122', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('511', Decimal('20000.00')),
                               Line('135', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 65:
        errs.append('A121 商品流通科目表应有 65 个科目, 实为 %d' % len(accounts))
    codes = {a.code for a in accounts}
    for code in ('135', '143', '245', '517', '557'):
        if code not in codes:
            errs.append('A121 科目表缺少 %s' % code)
    if '123' in codes or '405' in codes:
        errs.append('A121 商品流通科目表里混进了工业科目')

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A121 会商01 存货 %s ≠ 10000' % rows.get('存货'))
    if rows.get('未交税金') != Decimal('5200.00'):
        errs.append('A121 会商01 未交税金 %s ≠ 5200' % rows.get('未交税金'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A121 会商01 资产负债表不平')

    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('商品销售收入', Decimal('40000.00')),
                          ('商品销售成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A121 会商02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '商品流通').get('id') != 'fmt_1993_commerce':
        errs.append('A121 商品流通主体未取到会商表格式')
    if _format_of(book, day, 'non_listed', '', 'cas', '工业').get('id') != 'fmt_1993_industry':
        errs.append('A121 工业主体未取到会工表格式')

    # 行业互斥: 工业账套不能拿商品流通科目
    industrial = Ledger()
    industrial.org = 'IND-03'
    industrial.industry = '工业'
    try:
        industrial.coa(book, day)
    except ContractError:
        errs.append('A121 工业账套取表失败')
    # 同码不同义: 135 在工业是"自制半成品", 在商品流通是"库存商品" —— 行业必须进键
    names = {a.code: a.name for a in industrial.coa(book, day)}
    if names.get('135') != '自制半成品':
        errs.append('A121 工业账套的 135 应为自制半成品, 实为 %s' % names.get('135'))
    if not any(a.code == '135' and a.name == '库存商品' for a in ledger.coa(book, day)):
        errs.append('A121 商品流通账套的 135 不是库存商品')
    return errs


def check_a122(book: Book) -> list[str]:
    """A122 1993 旅游饮食服务制度: 47 个科目、无成本类、会服 01/02 报表按行业取。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'SVC-01'
    ledger.industry = '旅游饮食服务'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 3, 10), memo='采购原材料',
                        lines=(Line('121', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='营业',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('121', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 47:
        errs.append('A122 旅游饮食服务科目表应有 47 个科目, 实为 %d' % len(accounts))
    if any(a.category == '成本' for a in accounts):
        errs.append('A122 该制度没有成本类科目')
    names = {a.code: a.name for a in accounts}
    if names.get('501') != '营业收入' or names.get('532') != '营业外支出':
        errs.append('A122 收入/营业外支出科目名不符: %s / %s'
                    % (names.get('501'), names.get('532')))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A122 会服01 存货 %s ≠ 10000' % rows.get('存货'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A122 会服01 资产负债表不平')

    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('营业收入', Decimal('40000.00')),
                          ('营业成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A122 会服02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '旅游饮食服务').get('id')             != 'fmt_1993_service':
        errs.append('A122 未取到会服表格式')
    return errs


def check_a123(book: Book) -> list[str]:
    """A123 1993 施工企业制度: 65 个科目、四个成本类、会施 01/02 按行业取。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'CST-01'
    ledger.industry = '施工'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='M', doc_id='M', date=date(1995, 3, 10), memo='采购材料',
                        lines=(Line('123', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='G', doc_id='G', date=date(1995, 6, 20), memo='工程施工',
                        lines=(Line('401', Decimal('20000.00')),
                               Line('123', Decimal('-20000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='工程结算',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('401', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 65:
        errs.append('A123 施工科目表应有 65 个科目, 实为 %d' % len(accounts))
    cost = sorted(a.code for a in accounts if a.category == '成本')
    if cost != ['401', '411', '421', '431']:
        errs.append('A123 成本类科目不符: %s' % cost)
    names = {a.code: a.name for a in accounts}
    for code, name in (('117', '内部往来'), ('157', '临时设施'), ('305', '上级拨入资金'),
                       ('504', '工程结算税金及附加')):
        if names.get(code) != name:
            errs.append('A123 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A123 会施01 存货 %s ≠ 10000' % rows.get('存货'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A123 会施01 资产负债表不平')

    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('工程结算收入', Decimal('40000.00')),
                          ('工程结算成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A123 会施02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '施工').get('id')             != 'fmt_1993_construction':
        errs.append('A123 未取到会施表格式')
    return errs


def check_a124(book: Book) -> list[str]:
    """A124 1993 房地产开发制度: 61 个科目、开发成本/开发间接费用、会开 01/02。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'RE-01'
    ledger.industry = '房地产'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='M', doc_id='M', date=date(1995, 3, 10), memo='采购材料',
                        lines=(Line('124', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='D', doc_id='D', date=date(1995, 6, 20), memo='开发成本',
                        lines=(Line('401', Decimal('20000.00')),
                               Line('124', Decimal('-20000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='销售',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转经营成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('401', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 61:
        errs.append('A124 房地产科目表应有 61 个科目, 实为 %d' % len(accounts))
    names = {a.code: a.name for a in accounts}
    for code, name in (('125', '库存设备'), ('135', '开发产品'), ('138', '周转房'),
                       ('159', '固定资产购建支出'), ('401', '开发成本'),
                       ('407', '开发间接费用'), ('501', '经营收入')):
        if names.get(code) != name:
            errs.append('A124 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A124 会开01 存货 %s ≠ 10000' % rows.get('存货'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A124 会开01 资产负债表不平')

    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('经营收入', Decimal('40000.00')),
                          ('经营成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A124 会开02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '房地产').get('id')             != 'fmt_1993_realestate':
        errs.append('A124 未取到会开表格式')
    return errs


def check_a125(book: Book) -> list[str]:
    """A125 1993 运输(交通)制度: 67 个科目、五个成本类; 会交 01/02 按原文编制说明还原。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'TR-01'
    ledger.industry = '交通运输'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='M', doc_id='M', date=date(1995, 3, 10), memo='采购材料',
                        lines=(Line('124', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='运输收入',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='运输支出',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('124', Decimal('-20000.00')))))
    # 辅助营运费用进存货、船舶固定费用进待摊费用(会交 01 编制说明第 8、9 项)
    ledger.post(Voucher(no='A', doc_id='A', date=date(1995, 6, 21), memo='辅助营运费用',
                        lines=(Line('401', Decimal('5000.00')),
                               Line('102', Decimal('-5000.00')))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(1995, 6, 21), memo='船舶固定费用',
                        lines=(Line('421', Decimal('3000.00')),
                               Line('102', Decimal('-3000.00')))))
    ledger.post(Voucher(no='E', doc_id='E', date=date(1995, 6, 22), memo='管理费用',
                        lines=(Line('571', Decimal('2000.00')),
                               Line('102', Decimal('-2000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 67:
        errs.append('A125 交通运输科目表应有 67 个科目, 实为 %d' % len(accounts))
    cost = sorted(a.code for a in accounts if a.category == '成本')
    if cost != ['401', '411', '421', '424', '427']:
        errs.append('A125 成本类科目不符: %s' % cost)
    names = {a.code: a.name for a in accounts}
    for code, name in (('125', '燃料'), ('126', '轮胎'), ('421', '船舶固定费用'),
                       ('501', '运输收入'), ('561', '营运税金及附加')):
        if names.get(code) != name:
            errs.append('A125 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))
    debit, credit = ledger.total(day)
    if debit != credit:
        errs.append('A125 试算不平: %s / %s' % (debit, credit))

    fmt = _format_of(book, day, 'non_listed', '', 'cas', '交通运输')
    if fmt.get('id') != 'fmt_1993_transport':
        errs.append('A125 1993 交通运输应命中 fmt_1993_transport, 实为 %s' % fmt.get('id'))
    sheet = balance_sheet(book, ledger, day)
    rows = {row.label: row.amount for _name, section in sheet.sections for row in section}
    totals = {row.label: row.amount for row in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A125 会交 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    # 存货 = 材料 10000 + 辅助营运费用 5000; 待摊费用 = 船舶固定费用 3000
    if rows.get('存货') != Decimal('15000.00'):
        errs.append('A125 会交 01 存货 = %s ≠ 15000(应含辅助营运费用)' % rows.get('存货'))
    if rows.get('待摊费用') != Decimal('3000.00'):
        errs.append('A125 会交 01 待摊费用 = %s ≠ 3000(应含船舶固定费用)' % rows.get('待摊费用'))
    income = income_statement(book, ledger, 1995, 6)
    lines = {row.label: row.amount for row in income.sections[1][1]}
    for label, want in (('主营业务收入', '40000.00'), ('营业成本', '20000.00'),
                        ('管理费用', '2000.00')):
        if lines.get(label) != Decimal(want):
            errs.append('A125 会交 02 %s = %s ≠ %s' % (label, lines.get(label), want))
    profit = {row.label: row.amount for row in income.totals}['净利润(本年累计)']
    if profit != Decimal('18000.00'):
        errs.append('A125 会交 02 净利润 = %s ≠ 18000' % profit)
    return errs


def check_a126(book: Book) -> list[str]:
    """A126 1993 铁路运输制度: 66 个科目、无成本类、会铁 01/02 报表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'RW-01'
    ledger.industry = '铁路'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='运输收入',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('401', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='E', doc_id='E', date=date(1995, 6, 20), memo='运输支出',
                        lines=(Line('404', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 66:
        errs.append('A126 铁路科目表应有 66 个科目, 实为 %d' % len(accounts))
    if any(a.category == '成本' for a in accounts):
        errs.append('A126 铁路制度没有成本类科目')
    names = {a.code: a.name for a in accounts}
    for code, name in (('120', '制服垫款'), ('236', '上下级往来'), ('303', '铁路建设基金'),
                       ('401', '运输收入'), ('404', '运输支出')):
        if names.get(code) != name:
            errs.append('A126 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A126 会铁01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('运输收入', Decimal('40000.00')),
                          ('运输支出', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A126 会铁02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '铁路').get('id') != 'fmt_1993_railway':
        errs.append('A126 未取到会铁表格式')
    return errs


def check_a127(book: Book) -> list[str]:
    """A127 1993 农业企业制度: 68 个科目、六个成本类、农会 01/02 报表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'AG-01'
    ledger.industry = '农业'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='M', doc_id='M', date=date(1995, 3, 10), memo='采购农用材料',
                        lines=(Line('128', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='销售',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('128', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 68:
        errs.append('A127 农业科目表应有 68 个科目, 实为 %d' % len(accounts))
    cost = sorted(a.code for a in accounts if a.category == '成本')
    if cost != ['401', '411', '421', '431', '441', '450']:
        errs.append('A127 成本类科目不符: %s' % cost)
    names = {a.code: a.name for a in accounts}
    for code, name in (('116', '应收家庭农场款'), ('136', '幼畜及育肥畜'),
                       ('222', '应交包干利润'), ('450', '制造费用')):
        if names.get(code) != name:
            errs.append('A127 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A127 农会01 存货 %s ≠ 10000' % rows.get('存货'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A127 农会01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('营业收入', Decimal('40000.00')),
                          ('营业成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A127 农会02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '农业').get('id')             != 'fmt_1993_agriculture':
        errs.append('A127 未取到农会表格式')
    return errs


def check_a128(book: Book) -> list[str]:
    """A128 1993 对外经济合作制度: 68 个科目、五类、递延收入/成本两侧、外经会 01/02。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'FC-01'
    ledger.industry = '对外经济合作'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='承包工程结算',
                        lines=(Line('123', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('231', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='结转成本',
                        lines=(Line('531', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 68:
        errs.append('A128 外经科目表应有 68 个科目, 实为 %d' % len(accounts))
    cats = {a.category for a in accounts}
    if cats != {'资产', '负债', '所有者权益', '成本', '损益'}:
        errs.append('A128 科目类别不全: %s' % sorted(cats))
    names = {a.code: a.name for a in accounts}
    for code, name in (('122', '应收票据贴现'), ('174', '融资租入固定资产'),
                       ('405', '出国人员费'), ('521', '递延营业收入'),
                       ('551', '递延营业成本'), ('595', '清算损失')):
        if names.get(code) != name:
            errs.append('A128 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A128 外经会01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('营业收入', Decimal('40000.00')),
                          ('营业成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A128 外经会02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '对外经济合作').get('id')             != 'fmt_1993_foreign':
        errs.append('A128 未取到外经会表格式')
    return errs


def check_a129(book: Book) -> list[str]:
    """A129 1993 民航制度: 62 个科目、无成本类、票证结算两侧、会航 01/02。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'AV-01'
    ledger.industry = '民航'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='运输收入',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('401', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='运输成本',
                        lines=(Line('405', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 62:
        errs.append('A129 民航科目表应有 62 个科目, 实为 %d' % len(accounts))
    if any(a.category == '成本' for a in accounts):
        errs.append('A129 民航制度没有成本类科目')
    names = {a.code: a.name for a in accounts}
    for code, name in (('122', '航材消耗件'), ('123', '高价周转件'), ('134', '机上供应品'),
                       ('204', '国际票证结算'), ('224', '应交民航基础设施建设基金')):
        if names.get(code) != name:
            errs.append('A129 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A129 会航01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('主营业务收入', Decimal('40000.00')),
                          ('主营业务成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A129 会航02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '民航').get('id') != 'fmt_1993_aviation':
        errs.append('A129 未取到会航表格式')
    return errs


def check_a130(book: Book) -> list[str]:
    """A130 1993 邮电制度: 63 个科目、收支差额口径、会邮 01/02, 结账按名称回退。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'POST-01'
    ledger.industry = '邮电'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='S', doc_id='S', date=date(1995, 6, 20), memo='通信业务收入',
                        lines=(Line('113', Decimal('45200.00')),
                               Line('501', Decimal('-40000.00')),
                               Line('221', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 6, 20), memo='通信业务成本',
                        lines=(Line('503', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 63:
        errs.append('A130 邮电科目表应有 63 个科目, 实为 %d' % len(accounts))
    names = {a.code: a.name for a in accounts}
    for code, name in (('116', '营业款结算'), ('134', '附属生产'), ('136', '集邮商品'),
                       ('224', '应交上级收支差额'), ('321', '收支差额'),
                       ('322', '收支差额分配')):
        if names.get(code) != name:
            errs.append('A130 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    # 结账走的是"收支差额", 不是"本年利润": 损益必须已结转
    if ledger.balance_of('321', day) != Decimal('-20000.00'):
        errs.append('A130 收支差额结转后余额 %s ≠ -20000' % ledger.balance_of('321', day))
    if any(ledger.balance_of(a.code, day) for a in accounts if a.category == '损益'):
        errs.append('A130 损益科目结转后仍有余额')

    sheet = balance_sheet(book, ledger, day)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A130 会邮01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    for label, amount in (('通信业务收入', Decimal('40000.00')),
                          ('通信业务成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A130 会邮02 %s = %s ≠ %s' % (label, income.get(label), amount))

    if _format_of(book, day, 'non_listed', '', 'cas', '邮电').get('id') != 'fmt_1993_post':
        errs.append('A130 未取到会邮表格式')
    return errs


def check_a131(book: Book) -> list[str]:
    """A131 1993 金融(银行)制度: 72 个科目、存贷款科目、会金 01/02。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'BK-01'
    ledger.industry = '银行'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='D', doc_id='D', date=date(1995, 3, 10), memo='吸收活期存款',
                        lines=(Line('102', Decimal('30000.00')),
                               Line('201', Decimal('-30000.00')))))
    ledger.post(Voucher(no='L', doc_id='L', date=date(1995, 6, 20), memo='发放短期贷款',
                        lines=(Line('123', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    ledger.post(Voucher(no='I', doc_id='I', date=date(1995, 6, 20), memo='利息收入',
                        lines=(Line('102', Decimal('5200.00')),
                               Line('501', Decimal('-5200.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 72:
        errs.append('A131 银行科目表应有 72 个科目, 实为 %d' % len(accounts))
    names = {a.code: a.name for a in accounts}
    for code, name in (('103', '贵金属'), ('111', '存放中央银行款项'), ('127', '逾期贷款'),
                       ('201', '活期存款'), ('281', '外汇买卖'), ('501', '利息收入')):
        if names.get(code) != name:
            errs.append('A131 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('短期贷款') != Decimal('20000.00'):
        errs.append('A131 会金01 短期贷款 %s ≠ 20000' % rows.get('短期贷款'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A131 会金01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    if income.get('利息收入') != Decimal('5200.00'):
        errs.append('A131 会金02 利息收入 %s ≠ 5200' % income.get('利息收入'))

    if _format_of(book, day, 'non_listed', '', 'cas', '银行').get('id') != 'fmt_1993_bank':
        errs.append('A131 未取到会金表格式')
    return errs


def check_a132(book: Book) -> list[str]:
    """A132 1993 金融(金融性公司)制度: 与银行业是两套科目, 同码不同义。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'NB-01'
    ledger.industry = '金融性公司'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='L', doc_id='L', date=date(1995, 6, 20), memo='信托贷款',
                        lines=(Line('112', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    ledger.post(Voucher(no='I', doc_id='I', date=date(1995, 6, 20), memo='利息收入',
                        lines=(Line('102', Decimal('5200.00')),
                               Line('501', Decimal('-5200.00')))))
    close_month(book, ledger, 1995, 6)

    accounts = ledger.coa(book, day)
    if len(accounts) != 82:
        errs.append('A132 金融性公司科目表应有 82 个科目, 实为 %d' % len(accounts))
    names = {a.code: a.name for a in accounts}
    for code, name in (('103', '应收帐款'), ('111', '拆出资金'), ('116', '委托贷款'),
                       ('121', '自营库存证券'), ('144', '租赁资产'), ('503', '证券销售')):
        if names.get(code) != name:
            errs.append('A132 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    # 同码不同义: 银行账套的 103 是贵金属, 金融性公司的是应收帐款
    bank = Ledger()
    bank.org = 'BK-02'
    bank.industry = '银行'
    bank_names = {a.code: a.name for a in bank.coa(book, day)}
    if bank_names.get('103') != '贵金属':
        errs.append('A132 银行账套的 103 应为贵金属, 实为 %s' % bank_names.get('103'))
    if bank_names.get('111') != '存放中央银行款项':
        errs.append('A132 银行账套的 111 应为存放中央银行款项')

    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('信托贷款') != Decimal('20000.00'):
        errs.append('A132 会金01 信托贷款 %s ≠ 20000' % rows.get('信托贷款'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A132 会金01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 1995, 6).sections[1][1]}
    if income.get('利息收入') != Decimal('5200.00'):
        errs.append('A132 会金02 利息收入 %s ≠ 5200' % income.get('利息收入'))

    if _format_of(book, day, 'non_listed', '', 'cas', '金融性公司').get('id')             != 'fmt_1993_nonbank':
        errs.append('A132 未取到金融性公司表格式')
    if _format_of(book, day, 'non_listed', '', 'cas', '银行').get('id') != 'fmt_1993_bank':
        errs.append('A132 银行口径被金融性公司覆盖了')
    return errs


def check_a133(book: Book) -> list[str]:
    """A133 外商投资: 不另立行业科目表, 参照行业科目 + 三金增设科目(制度第 70 条)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import balance_sheet

    errs = []
    day = date(1995, 6, 30)
    ledger = Ledger()
    ledger.org = 'FI-01'
    ledger.industry = '工业'
    ledger.foreign_invested = True
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 3, 10), memo='销售',
                        lines=(Line('102', Decimal('40000.00')),
                               Line('501', Decimal('-40000.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1995, 3, 10), memo='结转成本',
                        lines=(Line('502', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    close_month(book, ledger, 1995, 3)

    # 提取三金: 储备基金 3000、企业发展基金 2000、职工奖励及福利基金 1000
    ledger.post(Voucher(no='A', doc_id='A', date=day, memo='提取三项基金',
                        lines=(Line('322', Decimal('6000.00')),
                               Line('314', Decimal('-3000.00')),
                               Line('315', Decimal('-2000.00')),
                               Line('215', Decimal('-1000.00')))))

    names = {a.code: a.name for a in ledger.coa(book, day)}
    if names.get('314') != '储备基金' or names.get('315') != '企业发展基金':
        errs.append('A133 融资权益科目未叠加: %s' % [names.get('314'), names.get('315')])
    if names.get('215') != '职工奖励及福利基金':
        errs.append('A133 职工奖励及福利基金未按负债叠加')

    # 普通工业账套不该有这三科, 报表也不该多出这些行
    plain = Ledger()
    plain.org = 'IND-X'
    plain.industry = '工业'
    plain_names = {a.code: a.name for a in plain.coa(book, day)}
    if '314' in plain_names or '215' in plain_names:
        errs.append('A133 普通工业账套被叠加了外商投资科目')
    if '储备基金' in {r.label for _, section in
                      balance_sheet(book, plain, day).sections for r in section}:
        errs.append('A133 普通工业账套的报表出现了储备基金行')

    # 外商投资账套的报表: 三金分别列项
    rows = {r.label: r.amount for _, section in balance_sheet(book, ledger, day).sections
            for r in section}
    for label, amount in (('储备基金', Decimal('3000.00')),
                          ('企业发展基金', Decimal('2000.00')),
                          ('职工奖励及福利基金', Decimal('1000.00'))):
        if rows.get(label) != amount:
            errs.append('A133 报表 %s = %s ≠ %s' % (label, rows.get(label), amount))
    totals = {r.label: r.amount for r in balance_sheet(book, ledger, day).totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A133 外商投资资产负债表不平')

    # 制度解析: "外商投资"不是一个行业, 拿它当行业取表必须报错
    try:
        book.coa(day, industry='外商投资')
    except ContractError:
        pass
    else:
        errs.append('A133 "外商投资"被当成了行业, 制度第70条明确参照行业科目')
    return errs


# 行业制度已建、但行业版报表格式还没落——补到 formats 后从名单里删掉即可。
# 2026-10-22 已清空: tielu_2004 与 dianxin_2003 都补了 formats(balance_2004_tielu / balance_2003_dianxin)。
_REPORT_PENDING: set[str] = set()


def check_a134(book: Book) -> list[str]:
    """A134 行业报表映射完整性: 映射引用的科目必须在科目表里, 资产负债权益科目必须都有落点。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .reports import REPORT_DIR, _format_of

    import yaml as _yaml

    errs = []
    for regime in book.regimes:
        if not regime.industry:
            continue
        day = max(regime.span.start, date(1996, 6, 30))
        try:
            fmt = _format_of(book, day, 'non_listed', '', 'cas', regime.industry)
        except ValueError:
            continue          # 缺报表格式的行业(如交通运输)由 A125 单独钉住
        if not fmt.get('industry') and regime.id in _REPORT_PENDING:
            # 行业报表原文尚未取得(O 项), 拿通用会企 01 去要求它只会逼出臆造的映射;
            # 待补充名单是显式的: 新加行业制度若忘了配格式, 这里会直接报错而不是静默跳过
            continue
        accounts = {a.code: a for a in book.coa(day, industry=regime.industry)}
        # 映射写的是**语义键**; 早期文件里有写编码的, 两种都认
        by_key = {a.key: a for a in accounts.values()}
        # 叠加科目(外商投资三金)只在特定账套出现, 映射里引用它是合法的
        overlay = {a.code for rows in book.overlays.values() for a in rows}
        mapped = set()
        for key in ('balance', 'income'):
            name = fmt.get(key)
            if not name:
                continue
            path = REPORT_DIR / str(name)
            if not path.exists():
                errs.append('A134 %s 的 %s 映射文件不存在: %s' % (regime.industry, key, name))
                continue
            raw = _yaml.safe_load(path.read_text(encoding='utf-8')) or {}
            rows = raw.get('balance') if key == 'balance' else raw.get('income')
            rows = rows or []
            if key == 'balance':
                rows = [row for section in ('assets', 'liabilities', 'equity')
                        for row in raw.get(section) or []]
            for row in rows:
                for entry in row.get('accounts') or ():
                    entry = str(entry)
                    if entry in overlay:
                        mapped.add(entry)
                        continue
                    account = accounts.get(entry) or by_key.get(entry)
                    if account is None:
                        errs.append('A134 %s 的映射引用了不存在的科目 %s(%s)'
                                    % (regime.industry, entry, row.get('label')))
                        continue
                    mapped.add(account.code)
        missing = sorted(code for code, acc in accounts.items()
                         if acc.category in ('资产', '负债', '所有者权益') and code not in mapped)
        if missing:
            errs.append('A134 %s 有未映射的资产负债权益科目: %s'
                        % (regime.industry, missing))
    return errs


def check_a135(book: Book) -> list[str]:
    """A135 2001 制度报表格式: 会企 01/02 覆盖 2001-2006, 不再退化成平铺报表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(2003, 6, 30)
    ledger = Ledger()
    ledger.org = 'Y2001'
    open_books(book, ledger, date(2001, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='S', doc_id='S', date=date(2003, 6, 20), memo='销售',
                        lines=(Line('1131', Decimal('45200.00')),
                               Line('5101', Decimal('-40000.00')),
                               Line('2171', Decimal('-5200.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(2003, 6, 20), memo='成本',
                        lines=(Line('5401', Decimal('20000.00')),
                               Line('1243', Decimal('-20000.00')))))
    ledger.post(Voucher(no='V', doc_id='V', date=date(2003, 1, 10), memo='进存货',
                        lines=(Line('1243', Decimal('30000.00')),
                               Line('1002', Decimal('-30000.00')))))
    close_month(book, ledger, 2003, 6)

    if _format_of(book, day, 'non_listed', '', 'cas').get('id') != 'fmt_2001':
        errs.append('A135 2003 年未命中 2001 格式')
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('存货') != Decimal('10000.00'):
        errs.append('A135 会企01 存货 %s ≠ 10000' % rows.get('存货'))
    if rows.get('应交税金') != Decimal('5200.00'):
        errs.append('A135 会企01 应交税金 %s ≠ 5200' % rows.get('应交税金'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A135 会企01 资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 2003, 6).sections[1][1]}
    for label, amount in (('主营业务收入', Decimal('40000.00')),
                          ('主营业务成本', Decimal('20000.00'))):
        if income.get(label) != amount:
            errs.append('A135 会企02 %s = %s ≠ %s' % (label, income.get(label), amount))
    return errs


def check_a136(book: Book) -> list[str]:
    """A136 1993→2001 迁移: 按显式映射表搬科目, 缺表时拒绝而不是静默留旧科目。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import ContractError
    from .ledger import Ledger, Line, Voucher
    from .period import ClosingError, migrate, open_books

    errs = []
    ledger = Ledger()
    ledger.org = 'MIG-01'
    ledger.industry = '工业'
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 6, 1), memo='采购',
                        lines=(Line('123', Decimal('30000.00')),
                               Line('102', Decimal('-30000.00')))))
    voucher = migrate(book, ledger, date(2001, 1, 1))
    if voucher is None:
        errs.append('A136 1993→2001 没有生成迁移凭证')
    else:
        if sum((line.amount for line in voucher.lines), Decimal('0.00')) != 0:
            errs.append('A136 迁移凭证自身不平')
        if '财会〔2000〕25 号' not in (voucher.source or ''):
            errs.append('A136 迁移凭证未标注来源: %s' % voucher.source)
    for code in ('123', '102', '301'):
        if ledger.balance_of(code, date(2001, 1, 1)) != 0:
            errs.append('A136 旧科目 %s 未清零: %s' % (code, ledger.balance_of(code, date(2001, 1, 1))))
    for code, amount in (('1211', Decimal('30000.00')), ('1002', Decimal('70000.00')),
                         ('3101', Decimal('-101000.00'))):
        if ledger.balance_of(code, date(2001, 1, 1)) != amount:
            errs.append('A136 新科目 %s = %s ≠ %s'
                        % (code, ledger.balance_of(code, date(2001, 1, 1)), amount))
    if migrate(book, ledger, date(2001, 1, 1)) is not None:
        errs.append('A136 同一切换日重复生成迁移凭证')

    # 没有迁移表的行业(银行: 走 49 号, 不做科目级迁移): 有余额就必须拒绝,
    # 不能把旧科目留在新制度里
    other = Ledger()
    other.org = 'MIG-02'
    other.industry = '银行'
    open_books(book, other, date(1993, 7, 1), Decimal('100000.00'))
    try:
        migrate(book, other, date(2001, 1, 1))
    except (ClosingError, ContractError):
        pass
    else:
        errs.append('A136 缺迁移表的行业被静默跳过')
    return errs


def check_a137(book: Book) -> list[str]:
    """A137 迁移表与行业特有科目: 旧表全覆盖、名称对得上、目标在切换日真的存在。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import yaml

    errs = []
    strategies = {'merge', 'split', 'industry_ext', 'extension',
                  'out_of_scope', 'unmappable'}
    book_regimes = {r.id: r for r in book.regimes}
    root = book.root / 'coa'

    for path in sorted((root / 'migrations').glob('*.yaml')):
        for table in yaml.safe_load(path.read_text(encoding='utf-8')) or []:
            where = '%s %s→%s/%s' % (path.name, table.get('from'), table.get('to'),
                                     table.get('industry'))
            old, new = book_regimes.get(table.get('from')), book_regimes.get(table.get('to'))
            if old is None or new is None:
                errs.append('A137 %s: 制度 id 不存在' % where)
                continue
            if old.industry != table.get('industry'):
                errs.append('A137 %s: 行业标注与制度不符(制度为 %s)'
                            % (where, old.industry or '通用'))
            src = {a.code: a for a in book.coa_of(old.id)}
            dst = {a.code: a for a in book.coa_of(new.id)}
            switch = new.span.start
            covered = set()
            for row in table['accounts']:
                code = str(row['source_code'])
                covered.add(code)
                if code not in src:
                    errs.append('A137 %s: 旧制度没有科目 %s' % (where, code))
                elif src[code].name != row.get('source_name'):
                    errs.append('A137 %s: %s 在旧制度叫 %s, 表里写 %s'
                                % (where, code, src[code].name, row.get('source_name')))
                strategy = row.get('strategy')
                if strategy not in strategies:
                    errs.append('A137 %s: %s 的 strategy 未定义 %s' % (where, code, strategy))
                target = str(row.get('target_code') or '')
                if not target:
                    if strategy not in ('extension', 'out_of_scope', 'unmappable'):
                        errs.append('A137 %s: %s 用 %s 却没有目标科目' % (where, code, strategy))
                    continue
                acc = dst.get(target)
                if acc is None:
                    errs.append('A137 %s: 新制度没有科目 %s' % (where, target))
                    continue
                if acc.name != row.get('target_name'):
                    errs.append('A137 %s: %s 在新制度叫 %s, 表里写 %s'
                                % (where, target, acc.name, row.get('target_name')))
                if not acc.span.covers(switch):
                    errs.append('A137 %s: 目标 %s 在切换日 %s 不生效'
                                % (where, target, switch))
            for acc in src.values():
                if acc.code not in covered:
                    errs.append('A137 %s: 旧科目 %s %s 没有迁移规则'
                                % (where, acc.code, acc.name))

    return errs


def check_a138(book: Book) -> list[str]:
    """A138 1993 金融 → 49 号: 目标只能是条文项目, 引用必须能在原文里逐字找到。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import re

    import yaml

    from pathlib import Path

    errs = []
    doc_dir = Path(__file__).resolve().parents[2] / 'docs' / 'finance' / 'cas' / 'jinrong_2001'
    text_path = doc_dir / 'finrong_kuaiji_2001_fulltext.md'
    map_path = doc_dir / 'mapping_1993_to_49_items.yaml'
    if not text_path.exists() or not map_path.exists():
        return ['A138 缺少 49 号原文或对照表: %s' % doc_dir]
    text = text_path.read_text(encoding='utf-8')
    text = text[text.index('第一章'):]
    # 条号含"零": 第一百零三条, 漏了零会把整段并进上一条
    parts = re.split(r'(?m)^\s*(第[一二三四五六七八九十百零]+条)', text)
    clauses = {parts[i]: re.sub(r'\s+', ' ', parts[i] + parts[i + 1]).strip()
               for i in range(1, len(parts), 2)}

    strategies = {'itemize', 'category_only', 'no_item'}
    seen = set()
    for block in yaml.safe_load(map_path.read_text(encoding='utf-8')) or []:
        regime = block.get('regime')
        if regime not in {r.id for r in book.regimes}:
            errs.append('A138 制度 %s 不存在' % regime)
            continue
        coa = {a.code: a for a in book.coa_of(regime)}
        for row in block.get('accounts') or []:
            code, name = str(row.get('code')), row.get('name')
            where = 'A138 %s/%s %s' % (regime, code, name)
            if len(code) != 3:
                errs.append('%s: 1993 科目码应为 3 位, 不是科目级映射' % where)
            if code not in coa:
                errs.append('%s: 该制度没有这个科目' % where)
            elif coa[code].name != name:
                errs.append('%s: 科目表里叫 %s' % (where, coa[code].name))
            if (regime, code) in seen:
                errs.append('%s: 重复登记' % where)
            seen.add((regime, code))
            strategy = row.get('strategy')
            if strategy not in strategies:
                errs.append('%s: 未知 strategy %s' % (where, strategy))
            role = row.get('role')
            if role and role not in ('trustee', 'principal', 'principal_or_custody'):
                errs.append('%s: role 只能是 trustee / principal / principal_or_custody, 写的是 %s'
                            % (where, role))
            if role == 'principal_or_custody' and row.get('target_code'):
                errs.append('%s: principal_or_custody 的科目 49 号没有落点, 不应有目标' % where)
            if role == 'trustee' and strategy == 'no_item' and '代理' not in str(row.get('note') or ''):
                errs.append('%s: 受托人科目的 no_item 必须写明代理性质' % where)
            if role == 'trustee' and row.get('clause') in ('第十一条', '第六十三条'):
                # 这两条是报表项目列举, 不是业务定性: 引用它们必须同时说明代理/受托性质,
                # 否则会把代理业务当成金融企业的自营资产/负债
                if '代理' not in str(row.get('note') or ''):
                    errs.append('%s: 受托人科目引报表列举条, note 必须写明代理业务性质' % where)
            clause, item = row.get('clause'), row.get('item')
            if strategy == 'no_item':
                if clause or item:
                    errs.append('%s: no_item 不应带 clause/item' % where)
                if not row.get('note'):
                    errs.append('%s: no_item 必须写明为什么没有对应' % where)
                continue
            if not clause or not item:
                errs.append('%s: %s 必须给 clause 与 item' % (where, strategy))
                continue
            body = clauses.get(clause)
            if body is None:
                errs.append('%s: 原文没有 %s' % (where, clause))
            elif item not in body:
                errs.append('%s: %s 原文里找不到"%s"' % (where, clause, item))
        for account in coa.values():
            if (regime, account.code) not in seen:
                errs.append('A138 %s: 科目 %s %s 没有登记' % (regime, account.code, account.name))
    return errs


def check_a139(book: Book) -> list[str]:
    """A139 行业核算办法的科目继承: 基表不丢不改名, 增设科目与办法原文一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    regimes = {r.id: r for r in book.regimes}
    # 名称取自办法原文: 财会〔2003〕18 号(民航) / 财会〔2003〕27 号(施工)
    expected = {
        'minhang_2003': ('民航', date(2003, 1, 1), date(2006, 12, 31),
                         {'1215': '航材消耗件', '1216': '高价周转件',
                          '2126': '国内票证结算', '2128': '国际票证结算',
                          '2173': '应交民航基础设施建设基金', '5403': '民航基础设施建设基金'}),
        'shigong_2004': ('施工', date(2004, 1, 1), date(2006, 12, 31),
                         {'1233': '周转材料', '1506': '临时设施', '1507': '临时设施摊销',
                          '1702': '临时设施清理', '2123': '工程结算',
                          '4104': '工程施工', '4110': '机械作业'}),
        'tielu_2004': ('铁路', date(2004, 1, 1), date(2006, 12, 31),
                       {'1453': '拨付所属投资', '1902': '特准储备物资',
                        '2178': '应交铁路建设基金', '2185': '运输进款结算',
                        '2236': '内部往来', '2332': '特准储备资金',
                        '3102': '上级拨入投资', '5103': '完成工作清算'}),
        'dianxin_2003': ('邮电', date(2003, 1, 1), date(2006, 12, 31),
                         {'1132': '营业款结算', '1212': '库存材料', '1245': '出租商品',
                          '1902': '特准储备物资', '5403': '共同费用'}),
        'nongye_2005': ('农业', date(2005, 1, 1), date(2006, 12, 31),
                        {'1135': '应收家庭农场款', '1246': '农产品', '1247': '幼畜及育肥畜',
                         '1504': '生产性生物资产', '1506': '生物资产累计折旧',
                         '1508': '成熟生产性生物资产减值准备', '1607': '生物性在建工程',
                         '1608': '生物性在建工程减值准备', '1821': '消耗性林木资产',
                         '1822': '消耗性林木资产跌价准备', '1905': '公益林',
                         '2183': '应付家庭农场款', '2221': '待转家庭农场上交款',
                         '3151': '公益林基金', '4102': '农业生产成本',
                         '5311': '社会性收入', '5611': '社会性支出'}),
        'baoxian_zhongjie_2004': ('保险中介', date(2004, 9, 20), date(2006, 12, 31),
                                  {'1905': '存出营业保证金'}),
    }
    base = {a.code: a for a in book.coa_of('qiye_kuaiji_2001')}
    for rid, (industry, start, end, added) in expected.items():
        regime = regimes.get(rid)
        if regime is None:
            errs.append('A139 缺少制度 %s' % rid)
            continue
        if regime.industry != industry:
            errs.append('A139 %s 行业标注为 %s, 应为 %s' % (rid, regime.industry, industry))
        if regime.coa_base != 'qiye_kuaiji_2001':
            errs.append('A139 %s 基表为 %s, 应为 qiye_kuaiji_2001' % (rid, regime.coa_base))
        if (regime.span.start, regime.span.end) != (start, end):
            errs.append('A139 %s 区间 %s~%s, 应为 %s~%s'
                        % (rid, regime.span.start, regime.span.end, start, end))
        coa = {a.code: a for a in book.coa_of(rid)}
        if len(coa) != len(base) + len(added):
            errs.append('A139 %s 科目数 %d, 应为基表 %d + 增设 %d'
                        % (rid, len(coa), len(base), len(added)))
        for code, name in added.items():
            if code not in coa:
                errs.append('A139 %s 缺少增设科目 %s %s' % (rid, code, name))
            elif coa[code].name != name:
                errs.append('A139 %s 的 %s 名称为 %s, 应为 %s' % (rid, code, coa[code].name, name))
            if code in base:
                errs.append('A139 %s 的 %s 已在基表中, 不应重复增设' % (rid, code))
        for code, acc in base.items():
            if code not in coa:
                errs.append('A139 %s 继承丢失基表科目 %s %s' % (rid, code, acc.name))
            elif coa[code].name != acc.name:
                errs.append('A139 %s 继承科目 %s 改名: %s → %s'
                            % (rid, code, acc.name, coa[code].name))
            elif not coa[code].span.covers(start):
                errs.append('A139 %s 继承科目 %s 在 %s 不生效' % (rid, code, start))

    # 报表: 民航版会企 01/02 必须单列办法新增的三行负债与一条基金减项
    from .reports import REPORT_DIR, _format_of

    import yaml as _yaml

    fmt = _format_of(book, date(2003, 1, 1), 'non_listed', '', 'cas', '民航')
    if fmt.get('id') != 'fmt_2003_aviation':
        errs.append('A139 民航 2003 取到的报表格式是 %s' % fmt.get('id'))
    else:
        raw = _yaml.safe_load((REPORT_DIR / fmt['balance']).read_text(encoding='utf-8'))
        labels = {row['label']: [str(c) for c in row.get('accounts') or []]
                  for section in ('assets', 'liabilities', 'equity')
                  for row in raw.get(section) or []}
        for label, code in (('国际票证结算', '2128'), ('国内票证结算', '2126'),
                            ('应交民航基础设施建设基金', '2173')):
            if code not in labels.get(label, []):
                errs.append('A139 资产负债表没有单列 %s %s' % (label, code))
        for code in ('1215', '1216'):
            if code not in labels.get('存货', []):
                errs.append('A139 存货未包含 %s' % code)
        income = _yaml.safe_load((REPORT_DIR / fmt['income']).read_text(encoding='utf-8'))
        rows = [str(c) for row in income.get('income') or () for c in row.get('accounts') or ()]
        if '5403' not in rows:
            errs.append('A139 利润表没有转作民航基础设施建设基金(5403)')
    return errs


def check_a140(book: Book) -> list[str]:
    """A140 跨制度切换: 中间那次迁移没做时, 旧科目余额必须被拦下, 不能留在账上。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import ClosingError, migrate, open_books

    errs = []
    # 施工 1993 的账直接切到 2004: 2001 那次没做, 旧科目码在新表里不存在
    for industry, day in (('施工', date(2004, 1, 1)), ('民航', date(2003, 1, 1))):
        ledger = Ledger()
        ledger.org = 'A140'
        ledger.industry = industry
        open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
        try:
            migrate(book, ledger, day)
        except ClosingError:
            pass
        else:
            errs.append('A140 %s %s: 搁浅的旧科目余额被静默放过' % (industry, day))

    # 基表继承的切换(企业会计制度 → 民航 2003)只是增设科目, 不应生成重分类凭证
    ledger = Ledger()
    ledger.org = 'A140B'
    ledger.industry = '民航'
    open_books(book, ledger, date(2002, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(2002, 6, 1), memo='购料',
                        lines=(Line('1211', Decimal('5000.00')),
                               Line('1002', Decimal('-5000.00')))))
    if migrate(book, ledger, date(2003, 1, 1)) is not None:
        errs.append('A140 基表继承的切换不应生成迁移凭证')
    return errs


def check_a141(book: Book) -> list[str]:
    """A141 企业自设科目: 能进科目表、报表按 parent 归并、换制度时原样结转。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import migrate, open_books
    from .reports import balance_sheet

    errs = []
    ledger = Ledger()
    ledger.org = 'A141'
    ledger.industry = '民航'
    ledger.extend('117', '内部往来', '1133')
    open_books(book, ledger, date(2002, 1, 1), Decimal('100000.00'))
    if '117' not in {a.code for a in ledger.coa(book, date(2002, 6, 30))}:
        errs.append('A141 自设科目没有进入科目表')
    ledger.post(Voucher(no='P', doc_id='P', date=date(2002, 5, 1), memo='内部往来',
                        lines=(Line('117', Decimal('1000.00')),
                               Line('1002', Decimal('-1000.00')))))
    report = balance_sheet(book, ledger, date(2002, 6, 30))
    rows = {row.label: row.amount for section in report.sections for row in section[1]}
    if rows.get('其他应收款') != Decimal('1000.00'):
        errs.append('A141 自设科目未按 parent 归并到其他应收款: %s' % rows.get('其他应收款'))
    if any(label.startswith('其他-内部往来') for label in rows):
        errs.append('A141 自设科目被单列成一行, 说明没有归并')
    if migrate(book, ledger, date(2003, 1, 1)) is not None:
        errs.append('A141 自设科目不应触发重分类凭证')
    if ledger.balance_of('117', date(2003, 6, 30)) != Decimal('1000.00'):
        errs.append('A141 自设科目余额没有结转过去')
    return errs


def check_a142(book: Book) -> list[str]:
    """A142 施工 1993→2001: 自设科目原样结转, 未登记时必须拒绝而不是硬塞。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import ClosingError, migrate, open_books

    errs = []
    extra = (('117', '内部往来', '1133'), ('124', '周转材料', '1231'),
             ('145', '拨付所属资金', '1133'), ('157', '临时设施', '1501'),
             ('158', '临时设施摊销', '1502'), ('305', '上级拨入资金', '3101'),
             ('401', '工程施工', '4101'), ('421', '机械作业', '4101'))

    def build():
        """造 A142 用的施工企业空账。

        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = 'A142'
        ledger.industry = '施工'
        return ledger

    ledger = build()
    for code, name, parent in extra:
        ledger.extend(code, name, parent)
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 6, 1), memo='搭建临时设施',
                        lines=(Line('157', Decimal('5000.00')),
                               Line('102', Decimal('-5000.00')))))
    ledger.post(Voucher(no='V', doc_id='V', date=date(1995, 7, 1), memo='工程成本',
                        lines=(Line('401', Decimal('3000.00')),
                               Line('211', Decimal('-3000.00')))))
    voucher = migrate(book, ledger, date(2001, 1, 1))
    if voucher is None:
        errs.append('A142 施工 1993→2001 没有生成迁移凭证')
    adopt = migrate(book, ledger, date(2004, 1, 1))
    if adopt is None or not adopt.no.startswith('改挂'):
        errs.append('A142 施工 2001→2004 应把临时设施/工程施工改挂到 1506/4104')
    for code, amount in (('1506', Decimal('5000.00')), ('4104', Decimal('3000.00')),
                         ('157', Decimal('0.00')), ('401', Decimal('0.00')),
                         ('1002', Decimal('95000.00')), ('2151', Decimal('-3000.00')),
                         ('3101', Decimal('-101000.00'))):
        if ledger.balance_of(code, date(2004, 6, 30)) != amount:
            errs.append('A142 %s = %s ≠ %s'
                        % (code, ledger.balance_of(code, date(2004, 6, 30)), amount))

    # 同样的账, 不登记自设科目: 临时设施余额没有去处, 必须拒绝
    other = build()
    open_books(book, other, date(1993, 7, 1), Decimal('100000.00'))
    other.post(Voucher(no='P', doc_id='P', date=date(1995, 6, 1), memo='搭建临时设施',
                       lines=(Line('157', Decimal('5000.00')),
                              Line('102', Decimal('-5000.00')))))
    try:
        migrate(book, other, date(2001, 1, 1))
    except ClosingError:
        pass
    else:
        errs.append('A142 未登记自设科目时临时设施被硬塞进了别的科目')
    return errs


def check_a143(book: Book) -> list[str]:
    """A143 民航 1993→2001→2003: 两次切换, 自设科目一路保留, 报表按 parent 归并。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import migrate, open_books
    from .reports import balance_sheet

    errs = []
    ledger = Ledger()
    ledger.org = 'A143'
    ledger.industry = '民航'
    for code, name, parent, kwargs in (
            ('122', '航材消耗件', '1211', {}),
            ('204', '国际票证结算', '2121', {'category': '负债', 'direction': '贷'}),
            ('224', '应交民航基础设施建设基金', '2176', {'category': '负债', 'direction': '贷'})):
        ledger.extend(code, name, parent, **kwargs)
    open_books(book, ledger, date(1993, 7, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(1995, 6, 1), memo='购航材',
                        lines=(Line('122', Decimal('20000.00')),
                               Line('102', Decimal('-20000.00')))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(1995, 7, 1), memo='国际票证',
                        lines=(Line('204', Decimal('-3000.00')),
                               Line('102', Decimal('3000.00')))))
    if migrate(book, ledger, date(2001, 1, 1)) is None:
        errs.append('A143 民航 1993→2001 没有生成迁移凭证')
    adopt = migrate(book, ledger, date(2003, 1, 1))
    if adopt is None or not adopt.no.startswith('改挂'):
        errs.append('A143 企业会计制度→民航 2003 应把同名自设科目改挂到 1215/2128')
    for code, amount in (('1215', Decimal('20000.00')), ('2128', Decimal('-3000.00')),
                         ('122', Decimal('0.00')), ('204', Decimal('0.00')),
                         ('1002', Decimal('83000.00'))):
        if ledger.balance_of(code, date(2003, 6, 30)) != amount:
            errs.append('A143 %s = %s ≠ %s'
                        % (code, ledger.balance_of(code, date(2003, 6, 30)), amount))
    rows = {row.label: row.amount
            for section in balance_sheet(book, ledger, date(2003, 6, 30)).sections
            for row in section[1]}
    if rows.get('存货') != Decimal('20000.00'):
        errs.append('A143 航材消耗件没有进存货: %s' % rows.get('存货'))
    if rows.get('国际票证结算') != Decimal('3000.00'):
        errs.append('A143 国际票证结算没有单列: %s' % rows.get('国际票证结算'))
    return errs


def check_a144(book: Book) -> list[str]:
    """A144 到期期限重分类: 委托贷款按到期日拆到短期/长期, 没标到期日的按短期。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import balance_sheet

    errs = []
    ledger = Ledger()
    ledger.org = 'A144'
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    for no, amount, aux in (('A', '5000.00', ('到期日=2006-12-31',)),
                            ('B', '10000.00', ('到期日=2009-06-30',)),
                            ('C', '2000.00', ()),
                            ('D', '1000.00', ('到期日=2007-06-30',))):   # 正好满 12 个月算短期
        ledger.post(Voucher(no=no, doc_id=no, date=date(2006, 3, 1), memo='委托贷款',
                            lines=(Line('1431', Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    for no, amount, aux in (('E', '3000.00', ('到期日=2006-09-30',)),
                            ('F', '6000.00', ('到期日=2010-06-30',))):
        ledger.post(Voucher(no=no, doc_id=no, date=date(2006, 3, 2), memo='长期债权投资',
                            lines=(Line('1402', Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    rows = {row.label: row.amount
            for section in balance_sheet(book, ledger, date(2006, 6, 30)).sections
            for row in section[1]}
    if rows.get('短期投资') != Decimal('8000.00'):
        errs.append('A144 短期投资 = %s ≠ 8000.00(含满 12 个月的 1000)' % rows.get('短期投资'))
    if rows.get('一年内到期的长期债权投资') != Decimal('3000.00'):
        errs.append('A144 一年内到期的长期债权投资 = %s ≠ 3000.00'
                    % rows.get('一年内到期的长期债权投资'))
    if rows.get('长期债权投资') != Decimal('16000.00'):
        errs.append('A144 长期债权投资 = %s ≠ 16000.00(1431 长期 10000 + 1402 长期 6000)'
                    % rows.get('长期债权投资'))
    return errs


def check_a145(book: Book) -> list[str]:
    """A145 负债侧期限重分类: 12 个月内到期的长期借款转列"一年内到期的长期负债"。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import balance_sheet

    errs = []
    ledger = Ledger()
    ledger.org = 'A145'
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    for no, amount, aux in (('A', '-30000.00', ('到期日=2006-12-31',)),
                            ('B', '-70000.00', ('到期日=2009-06-30',)),
                            ('C', '-10000.00', ())):
        ledger.post(Voucher(no=no, doc_id=no, date=date(2006, 3, 1), memo='长期借款',
                            lines=(Line('1002', -Decimal(amount)),
                                   Line('2301', Decimal(amount), aux=aux))))
    rows = {row.label: row.amount
            for section in balance_sheet(book, ledger, date(2006, 6, 30)).sections
            for row in section[1]}
    if rows.get('一年内到期的长期负债') != Decimal('40000.00'):
        errs.append('A145 一年内到期的长期负债 = %s ≠ 40000.00(含未标到期日的 10000)'
                    % rows.get('一年内到期的长期负债'))
    if rows.get('长期借款') != Decimal('70000.00'):
        errs.append('A145 长期借款 = %s ≠ 70000.00' % rows.get('长期借款'))
    return errs


def check_a146(book: Book) -> list[str]:
    """A146 成本类科目余额必须进资产负债表(未完工成本属存货), 且两侧仍然平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import balance_sheet

    errs = []
    ledger = Ledger()
    ledger.org = 'A146'
    ledger.industry = '工业'
    open_books(book, ledger, date(2006, 1, 1), Decimal('100000.00'))
    ledger.post(Voucher(no='P', doc_id='P', date=date(2006, 3, 1), memo='在产品',
                        lines=(Line('4101', Decimal('7000.00')),
                               Line('1002', Decimal('-7000.00')))))
    report = balance_sheet(book, ledger, date(2006, 6, 30))
    rows = {row.label: row.amount for section in report.sections for row in section[1]}
    if rows.get('存货') != Decimal('7000.00'):
        errs.append('A146 存货 = %s ≠ 7000.00(生产成本没进资产负债表)' % rows.get('存货'))
    assets, _, _, total = report.totals
    if assets.amount != total.amount:
        errs.append('A146 资产合计 %s ≠ 负债和所有者权益合计 %s'
                    % (assets.amount, total.amount))
    return errs


def check_a147(book: Book) -> list[str]:
    """A147 维度汇总: 一维按键出数, 二维按(航线, 机型)出键; 缺标签的分录不计入。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books

    errs = []
    ledger = Ledger()
    ledger.org = 'A147'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('100000.00'))
    rows = (('A', '1000.00', ('航线=国内', '机型=B737')),
            ('B', '2000.00', ('航线=国际', '机型=B737')),
            ('C', '3000.00', ('航线=国内', '机型=A320')),
            ('D', '5000.00', ()))
    for no, amount, aux in rows:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='收入',
                            lines=(Line('5101', -Decimal(amount), aux=aux),
                                   Line('1002', Decimal(amount)))))
    one = ledger.balance_by('5101', '航线', date(2004, 6, 30))
    if one != {'国内': Decimal('-4000.00'), '国际': Decimal('-2000.00')}:
        errs.append('A147 一维汇总不对: %s' % one)
    two = ledger.balance_by('5101', ('航线', '机型'), date(2004, 6, 30))
    expect = {('国内', 'B737'): Decimal('-1000.00'), ('国际', 'B737'): Decimal('-2000.00'),
              ('国内', 'A320'): Decimal('-3000.00')}
    if two != expect:
        errs.append('A147 二维汇总不对: %s' % two)
    return errs


def check_a148(book: Book) -> list[str]:
    """A148 民航企 01 矩阵: 项目 × 航线, 收入按贷方取正、成本按借方取正, 营业利润逐列算。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_01

    errs = []
    ledger = Ledger()
    ledger.org = 'A148'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('1000000.00'))
    for no, account, amount, route in (('A', '5101', '-800000', '国内'),
                                       ('B', '5101', '-200000', '国际'),
                                       ('C', '5401', '600000', '国内'),
                                       ('D', '5401', '150000', '国际')):
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='航线',
                            lines=(Line(account, Decimal(amount), aux=('航线=%s' % route,)),
                                   Line('1002', -Decimal(amount)))))
    cells = {label: values for label, values in minhang_01(book, ledger, date(2004, 6, 30)).rows}
    if cells['主营业务收入'][0] != Decimal('800000.00') or cells['主营业务收入'][1] != Decimal('200000.00'):
        errs.append('A148 主营业务收入按航线不对: %s' % (cells['主营业务收入'],))
    if cells['营业利润'][0] != Decimal('200000.00') or cells['营业利润'][1] != Decimal('50000.00'):
        errs.append('A148 营业利润按航线不对: %s' % (cells['营业利润'],))
    if cells['主营业务成本'][2] != Decimal('0.00'):
        errs.append('A148 没有明细的航线应留空, 不应兜底')
    return errs


def check_a149(book: Book) -> list[str]:
    """A149 民航企 22 表内公式: 收入净额/贡献毛益/利润/各项水平值按原文栏号算对。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import minhang_22_row

    errs = []
    row = minhang_22_row({'L1': 100, 'L2': 2000, 'L3': 300000, 'L4': 15000,
                          'L9': 5, 'L10': 20, 'L11': 1, 'L14': 2000000, 'L15': 1800000,
                          'L21': 1800000, 'L22': 1600000, 'L23': 80000, 'L24': 100000, 'L25': 20000,
                          'L26': 50000, 'L27': 60000, 'L29': 900000, 'L38': 60000, 'L39': 40000,
                          'L42': 20000, 'L48': 500000})
    checks = (('L28', '1690000'), ('L46', '790000'), ('L64', '290000'),
              ('L69', '1.000000'), ('L47', '43.888900'), ('L93', '16.111100'),
              ('L91', '150.000000'), ('L75', '0.700000'))
    for key, want in checks:
        if row[key] != Decimal(want):
            errs.append('A149 %s = %s ≠ %s' % (key, row[key], want))
    zero = minhang_22_row({'L21': 0, 'L15': 0})
    if zero['L69'] != Decimal('0.000000'):
        errs.append('A149 分母为 0 时应给 0, 实为 %s' % zero['L69'])
    return errs


def check_a150(book: Book) -> list[str]:
    """A150 民航企 20: 一行一个(航线, 机型), 收入按运输类型拆栏, 净额减基金与税金。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_20

    errs = []
    ledger = Ledger()
    ledger.org = 'A150'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('1000000.00'))
    posts = (('A', '5101', '-500000', ('航线=国内', '机型=B737', '运输类型=客运')),
             ('B', '5101', '-100000', ('航线=国内', '机型=B737', '运输类型=行李')),
             ('C', '5101', '-200000', ('航线=国内', '机型=B737', '运输类型=货运')),
             ('D', '5403', '20000', ('航线=国内', '机型=B737')),
             ('E', '5402', '15000', ('航线=国内', '机型=B737')),
             ('F', '5401', '30000', ('航线=国内', '机型=B737', '费用项=起降费')))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='航线',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    rows = dict(minhang_20(book, ledger, date(2004, 6, 30)).rows)
    row = rows.get(('国内', 'B737'))
    if row is None:
        return ['A150 没有出(国内, B737)这一行']
    want = ('国内', '国内', 'B737', Decimal('800000.00'), Decimal('500000.00'),
            Decimal('100000.00'), Decimal('200000.00'), Decimal('0.00'),
            Decimal('20000.00'), Decimal('15000.00'), Decimal('765000.00'), Decimal('30000.00'))
    for i, (got, exp) in enumerate(zip(row, want)):
        if got != exp:
            errs.append('A150 第 %d 栏 = %s ≠ %s' % (i, got, exp))
    return errs


def check_a151(book: Book) -> list[str]:
    """A151 民航企 22 的分摊: 分项之和等于原合计, 零权重不分摊, 权重比例正确。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import allocate_by, minhang_22_allocate

    errs = []
    parts = allocate_by(Decimal(100), {'a': 1, 'b': 1, 'c': 1})
    if sum(parts.values()) != Decimal('100.00'):
        errs.append('A151 三等分后合计 %s ≠ 100(尾差没落对)' % sum(parts.values()))
    if any(allocate_by(Decimal(100), {'a': 0, 'b': 0}).values()):
        errs.append('A151 权重全为零时不应平均分摊')
    split = minhang_22_allocate({'工资': '300', '航油消耗': '90'},
                                {'最大吨公里': {'国内': Decimal(60), '国际': Decimal(40)},
                                 '耗油量': {'国内': Decimal(30), '国际': Decimal(60)}})
    if split['国内']['工资'] != Decimal('180.00') or split['国际']['工资'] != Decimal('120.00'):
        errs.append('A151 工资按最大吨公里分摊不对: %s' % split)
    if split['国内']['航油消耗'] != Decimal('30.00') or split['国际']['航油消耗'] != Decimal('60.00'):
        errs.append('A151 航油按耗油量分摊不对: %s' % split)
    return errs


def check_a152(book: Book) -> list[str]:
    """A152 业务量: 非金额数据不进分录, 按航线汇总后作为 22 表的分摊权重。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import minhang_22_allocate
    from .volumes import Volumes

    errs = []
    volumes = Volumes()
    volumes.put('国内', 'B737', {'班次': 100, '飞行小时': 2000, '最大吨公里': 800, '耗油量': 300})
    volumes.put('国内', 'A320', {'班次': 50, '飞行小时': 1000, '最大吨公里': 200, '耗油量': 100})
    volumes.put('国际', 'B787', {'班次': 80, '飞行小时': 3000, '最大吨公里': 1000, '耗油量': 600})
    if volumes.by_route('最大吨公里') != {'国内': Decimal(1000), '国际': Decimal(1000)}:
        errs.append('A152 按航线汇总不对: %s' % (volumes.by_route('最大吨公里'),))
    if volumes.routes() != ('国内', '国际'):
        errs.append('A152 航线清单不对: %s' % (volumes.routes(),))
    try:
        volumes.put('国内', 'B737', {'不存在的指标': 1})
        errs.append('A152 未知指标应报错')
    except ValueError:
        pass
    split = minhang_22_allocate({'工资': '200'}, {'最大吨公里': volumes.by_route('最大吨公里')})
    if split.get('国内', {}).get('工资') != Decimal('100.00'):
        errs.append('A152 用业务量分摊工资不对: %s' % split)
    return errs


def check_a153(book: Book) -> list[str]:
    """A153 民航企 22 端到端: 20 表收入 + 业务量 + 成本分摊 → 94 栏。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_22
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A153'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = []
    for route, pax, bag, fund, tax, landing in (('国内', '-800000', '-100000', '20000', '15000', '30000'),
                                                ('国际', '-200000', '-20000', '5000', '4000', '10000')):
        posts += [(route + 'P', '5101', pax, ('航线=' + route, '机型=B737', '运输类型=客运')),
                  (route + 'B', '5101', bag, ('航线=' + route, '机型=B737', '运输类型=行李')),
                  (route + 'F', '5403', fund, ('航线=' + route, '机型=B737')),
                  (route + 'T', '5402', tax, ('航线=' + route, '机型=B737')),
                  (route + 'L', '5401', landing, ('航线=' + route, '机型=B737', '费用项=起降费'))]
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='航线',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'班次': 100, '飞行小时': 2000, '耗油量': 300000, '旅客人数': 15000,
                                 '货邮行运量': 500, '客公里': 2000000, '吨公里': 1800000,
                                 '最大吨公里': 2000000})
    volumes.put('国际', 'B737', {'班次': 40, '飞行小时': 1200, '耗油量': 200000, '旅客人数': 6000,
                                 '货邮行运量': 200, '客公里': 900000, '吨公里': 800000,
                                 '最大吨公里': 1000000})
    costs = {'工资': '300000', '航油消耗': '500000', '餐食费': '60000', '客运代理手续费': '40000'}
    matrix = minhang_22(book, ledger, volumes, costs, date(2004, 6, 30))
    at = {column: i for i, column in enumerate(matrix.columns)}
    rows = {route: row for route, row in matrix.rows}
    dom, intl = rows['国内'], rows['国际']
    checks = ((dom, 'L21', '900000.00'), (dom, 'L28', '865000.00'), (dom, 'L29', '404857.14'),
              (dom, 'L48', '200000.00'), (dom, 'L64', '260142.86'), (dom, 'L69', '0.500000'),
              (intl, 'L21', '220000.00'), (intl, 'L29', '235142.86'), (intl, 'L48', '100000.00'),
              (intl, 'L64', '-124142.86'), (intl, 'L69', '0.275000'))
    for row, column, want in checks:
        if row[at[column]] != Decimal(want):
            errs.append('A153 %s = %s ≠ %s' % (column, row[at[column]], want))
    return errs


def check_a154(book: Book) -> list[str]:
    """A154 民航企 03: 按机型列成本, 所有机型列等于各机型之和, 单位成本 = 成本 / 生产指标。

    行 25 间接营运费取 05 表的明细标签(与其合计同口径), 不再取单列的 `费用项=间接营运费`。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_03
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A154'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '300000', 'B737', '航空油料消耗'), ('B', '100000', 'B737', '飞机、发动机折旧费'),
             ('C', '50000', 'B737', '1.工资、奖金、津贴和补贴'), ('D', '120000', 'A320', '航空油料消耗'),
             ('E', '80000', 'A320', '1.工资、奖金、津贴和补贴'))
    for no, amount, plane, item in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='机型',
                            lines=(Line('5401', Decimal(amount),
                                        aux=('机型=%s' % plane, '费用项=%s' % item)),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'飞行小时': 2000, '吨公里': 1800000})
    volumes.put('国内', 'A320', {'飞行小时': 1000, '吨公里': 600000})
    matrix = minhang_03(book, ledger, volumes, date(2004, 6, 30))
    at = {column: i for i, column in enumerate(matrix.columns)}
    rows = {line_no: row for (_label, line_no), row in matrix.rows}
    checks = (('1', '所有机型', '650000.00'), ('1', 'B737', '450000.00'),
              ('2', '所有机型', '520000.00'), ('25', '所有机型', '130000.00'),
              ('26', '所有机型', '3000'), ('29', '所有机型', '216.666667'),
              ('29', 'A320', '200.000000'), ('30', '所有机型', '0.270833'))
    for line_no, column, want in checks:
        if rows[line_no][at[column]] != Decimal(want):
            errs.append('A154 行%s %s = %s ≠ %s' % (line_no, column, rows[line_no][at[column]], want))
    return errs


def check_a155(book: Book) -> list[str]:
    """A155 民航企 07/08/09: 合计取科目余额(含未打标签的部分), 明细按 `费用项=` 取。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_07, minhang_08, minhang_09

    errs = []
    ledger = Ledger()
    ledger.org = 'A155'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('1000000.00'))
    posts = (('A', '5501', '30000', ('费用项=1.工资、奖金、津贴和补贴',)),
             ('B', '5501', '5000', ('费用项=13.代理业务手续费',)),
             ('C', '5501', '2000', ()),
             ('D', '5502', '40000', ('费用项=21.其他费用',)),
             ('E', '5503', '60000', ('费用项=       租机利息支出',)),
             ('F', '5503', '10000', ('费用项=三、金融机构手续费支出',)))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='费用',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    at = date(2004, 6, 30)
    seven = {label: row for (label, _no), row in minhang_07(book, ledger, at).rows}
    if seven['营业费用合计'][2] != Decimal('37000.00'):
        errs.append('A155 07 合计 = %s ≠ 37000(应含未打标签的 2000)' % seven['营业费用合计'][2])
    if seven['1.工资、奖金、津贴和补贴'][2] != Decimal('30000.00'):
        errs.append('A155 07 工资行 = %s' % seven['1.工资、奖金、津贴和补贴'][2])
    eight = {label: row for (label, _no), row in minhang_08(book, ledger, at).rows}
    if eight['管理费用合计'][2] != Decimal('40000.00'):
        errs.append('A155 08 合计 = %s' % eight['管理费用合计'][2])
    nine = {label: row for (label, _no), row in minhang_09(book, ledger, at).rows}
    if nine['合计'][2] != Decimal('70000.00'):
        errs.append('A155 09 合计 = %s' % nine['合计'][2])
    if nine['       租机利息支出'][2] != Decimal('60000.00'):
        errs.append('A155 09 租机利息 = %s' % nine['       租机利息支出'][2])
    return errs


def check_a156(book: Book) -> list[str]:
    """A156 22 表的成本项从 03/08/09 取数: 叫法不同靠显式对照, 工资是"行3 − 行6"。

    间接营运费用走 05 的明细标签(03 行25 与 05 合计同口径), 不用单列的 `费用项=间接营运费`。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_03, minhang_08, minhang_09, minhang_22_costs
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A156'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '5401', '50000', ('机型=B737', '业务=运输', '费用项=工资、奖金、津贴和补贴')),
             ('B', '5401', '20000', ('机型=B737', '业务=运输', '费用项=飞行小时费')),
             ('C', '5401', '300000', ('机型=B737', '业务=运输', '费用项=航空油料消耗')),
             ('D', '5401', '100000', ('机型=B737', '业务=运输', '费用项=飞机、发动机折旧费')),
             ('E', '5401', '50000', ('机型=B737', '业务=运输', '费用项=1.工资、奖金、津贴和补贴')),
             ('F', '5502', '40000', ('费用项=21.其他费用',)),
             ('G', '5503', '60000', ('费用项=       租机利息支出',)),
             ('H', '5503', '10000', ('费用项=三、金融机构手续费支出',)))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='成本',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'飞行小时': 2000, '吨公里': 1800000, '最大吨公里': 2000000,
                                 '耗油量': 300000, '旅客人数': 15000})
    at = date(2004, 6, 30)
    costs = minhang_22_costs(minhang_03(book, ledger, volumes, at),
                             minhang_08(book, ledger, at), minhang_09(book, ledger, at))
    checks = (('工资', '30000.00'), ('飞行小时费', '20000.00'), ('航油消耗', '300000.00'),
              ('飞发折旧', '100000.00'), ('间接营运费用', '50000.00'),
              ('管理费用', '40000.00'), ('租机利息', '60000.00'), ('其他财务费用', '10000.00'))
    for item, want in checks:
        if costs.get(item) != Decimal(want):
            errs.append('A156 %s = %s ≠ %s' % (item, costs.get(item), want))
    return errs


def check_a157(book: Book) -> list[str]:
    """A157 民航企 04 通用航空成本表与 06 机场服务费用表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_04, minhang_06
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A157'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '100000', ('机型=B737', '业务=通用', '费用项=航空油料消耗')),
             ('B', '40000', ('机型=B737', '业务=通用', '费用项=作业准备费')),
             ('C', '20000', ('机型=B737', '业务=通用', '费用项=1.工资、奖金、津贴和补贴')),
             ('D', '30000', ('业务=机场服务', '费用项=1.工资、奖金、津贴和补贴')),
             ('E', '10000', ('业务=机场服务', '费用项=11.保险费')))
    for no, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='成本',
                            lines=(Line('5401', Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'飞行小时': 1000, '耗油量': 200000})
    at = date(2004, 6, 30)
    table = minhang_04(book, ledger, volumes, at)
    at_col = {column: i for i, column in enumerate(table.columns)}
    rows = {line_no: row for (_label, line_no), row in table.rows}
    checks = (('1', '160000.00'), ('2', '140000.00'), ('23', '20000.00'),
              ('26', '160.000000'), ('27', '200.000000'))
    for line_no, want in checks:
        if rows[line_no][at_col['所有机型']] != Decimal(want):
            errs.append('A157 04 行%s = %s ≠ %s' % (line_no, rows[line_no][at_col['所有机型']], want))
    service = {label: row for (label, _no), row in minhang_06(book, ledger, at).rows}
    if service['机场服务费用合计'][2] != Decimal('40000.00'):
        errs.append('A157 06 合计 = %s' % service['机场服务费用合计'][2])
    if service['1.工资、奖金、津贴和补贴'][2] != Decimal('30000.00'):
        errs.append('A157 06 工资行 = %s' % service['1.工资、奖金、津贴和补贴'][2])
    return errs


def check_a158(book: Book) -> list[str]:
    """A158 民航企 05 间接营运费用明细: 按业务线分列, "其中"行不进合计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_05

    errs = []
    ledger = Ledger()
    ledger.org = 'A158'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '20000', ('业务=运输', '费用项=1.工资、奖金、津贴和补贴')),
             ('B', '5000', ('业务=运输', '费用项=2.福利费')),
             ('C', '8000', ('业务=通用', '费用项=1.工资、奖金、津贴和补贴')),
             ('D', '2000', ('业务=通用', '费用项=2.其中：空勤伙食费')))
    for no, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='间接费用',
                            lines=(Line('5401', Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    rows = {line_no: row for (_label, line_no), row in minhang_05(book, ledger, date(2004, 6, 30)).rows}
    total = rows['22']
    if (total[2], total[3], total[4]) != (Decimal('25000.00'), Decimal('8000.00'), Decimal('33000.00')):
        errs.append('A158 合计 (运输/通用/合计) = %s/%s/%s，应为 25000/8000/33000'
                    % (total[2], total[3], total[4]))
    if rows['5'][2] != Decimal('5000.00'):
        errs.append('A158 运输侧福利费(行5) = %s' % rows['5'][2])
    return errs


def check_a159(book: Book) -> list[str]:
    """A159 民航企 02: 四条航线下的同名项目靠标签前缀区分, 小计自下而上, 行1 = 行2 − 行23。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_02

    errs = []
    ledger = Ledger()
    ledger.org = 'A159'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '5101', '-500000', ('收入项=国内航线/客运收入',)),
             ('B', '5101', '-100000', ('收入项=国内航线/货邮运收入',)),
             ('C', '5101', '-80000', ('收入项=国际航线/客运收入',)),
             ('E', '5101', '-200000', ('收入项=通用航空/航空摄影收入',)),
             ('F', '5101', '-300000', ('收入项=机场服务/国内飞机起降服务收入',)),
             ('G', '5101', '-70000', ('收入项=代理手续费收入',)),
             ('D', '5403', '50000', ('航线=国内',)))       # 应扣基金走 5403 计提, 不是 5101 的收入项
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='收入',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    rows = {line_no: row[2] for (_label, line_no), row in minhang_02(book, ledger, date(2004, 6, 30)).rows}
    checks = (('3', '600000.00'), ('2', '680000.00'), ('23', '50000.00'), ('1', '630000.00'),
              ('28', '200000.00'), ('34', '300000.00'), ('53', '70000.00'), ('55', '1200000.00'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A159 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    return errs


def check_a160(book: Book) -> list[str]:
    """A160 演示账套: 造数能把十张民航表跑通, 且三处勾稽成立。

    勾稽: 22 表逐航线 利润 = 收入净额 − 变动成本 − 固定成本; 02 表运输收入 = 20 表收入合计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from . import demo

    errs = []
    result = demo.tables(book)
    for route, values in result['22'].rows:
        row = dict(zip(result['22'].columns, values))
        want = row['L28'] - row['L29'] - row['L48']
        if row['L64'] != want:
            errs.append('A160 %s 利润 %s ≠ 净额−变动−固定 %s' % (route, row['L64'], want))
    total20 = sum((row[3] for _key, row in result['20'].rows), Decimal('0.00'))
    rows02 = {line_no: row[2] for (_label, line_no), row in result['02'].rows}
    if rows02['2'] != total20:
        errs.append('A160 02 未扣基金收入 %s ≠ 20 表收入合计 %s' % (rows02['2'], total20))
    if rows02['1'] != rows02['2'] - rows02['23']:
        errs.append('A160 02 运输收入 %s ≠ 未扣基金 %s − 应扣基金 %s'
                    % (rows02['1'], rows02['2'], rows02['23']))
    if total20 != Decimal('1270000.00'):
        errs.append('A160 演示账套运输收入合计 %s ≠ 1270000(造数被改动?)' % total20)
    return errs


def check_a161(book: Book) -> list[str]:
    """A161 民航企 10: 其他业务利润 = 收入 − 支出, 营业外净额 = 收入 − 支出, "其中"行不进合计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_10

    errs = []
    ledger = Ledger()
    ledger.org = 'A161'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '5102', '-50000', '价拨材料收入'), ('B', '5102', '-10000', '出租飞机收入'),
             ('C', '5405', '20000', '价拨材料支出'), ('D', '5301', '-8000', '罚款收入'),
             ('E', '5601', '3000', '罚款支出'), ('F', '5601', '1000', '其中：工资、奖金、津贴和补贴'))
    for no, account, amount, item in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='其他与营业外',
                            lines=(Line(account, Decimal(amount), aux=('项目=%s' % item,)),
                                   Line('1002', -Decimal(amount)))))
    rows = {line_no: row[2] for (_label, line_no), row in minhang_10(book, ledger, date(2004, 6, 30)).rows}
    checks = (('2', '60000.00'), ('8', '20000.00'), ('15', '40000.00'), ('1', '40000.00'),
              ('16', '8000.00'), ('26', '3000.00'), ('38', '5000.00'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A161 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    return errs


def check_a162(book: Book) -> list[str]:
    """A162 民航企 12: 机型总成本 = 运输 + 通用 + 三项期间费用; 04 只算通用线, 不重复计运输成本。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_12
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A162'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '5101', '-800000', ('航线=国内', '机型=B737')),
             ('B', '5101', '-200000', ('航线=国际', '机型=B737')),
             ('C', '5401', '400000', ('航线=国内', '机型=B737', '费用项=航空油料消耗', '业务=运输')),
             ('D', '5401', '150000', ('机型=B737', '费用项=1.工资、奖金、津贴和补贴', '业务=运输')),
             ('E', '5502', '80000', ('费用项=21.其他费用',)))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='机型',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'吨公里': 1800000, '飞行小时': 2000})
    volumes.put('国际', 'B737', {'吨公里': 800000, '飞行小时': 1200})
    table = minhang_12(book, ledger, volumes, date(2004, 6, 30))
    at = {column: i for i, column in enumerate(table.columns)}
    rows = {line_no: row for (_label, line_no), row in table.rows}
    checks = (('1', '1000000.00'), ('8', '550000.00'), ('9', '0.00'), ('10', '0.00'),
              ('11', '80000.00'), ('7', '630000.00'),
              ('14', '2600000'), ('15', '1800000'), ('16', '800000'),
              ('20', '3200'), ('21', '3200'), ('22', '2000'), ('23', '1200'),
              ('31', '0.384615'), ('33', '0.242308'), ('34', '196.875000'))
    for line_no, want in checks:
        if rows[line_no][at['所有机型']] != Decimal(want):
            errs.append('A162 行%s = %s ≠ %s' % (line_no, rows[line_no][at['所有机型']], want))
    return errs


def check_a163(book: Book) -> list[str]:
    """A163 民航企 15: 借款按种类分组, 年初 + 本年增加 − 本年减少 = 年末。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_15

    errs = []
    ledger = Ledger()
    ledger.org = 'A163'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    ledger.post(Voucher(no='A', doc_id='A', date=date(2004, 1, 15), memo='技改借款',
                        lines=(Line('1002', Decimal(500000)),
                               Line('2301', Decimal(-500000), aux=('借款种类=技术改造借款',)))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(2004, 9, 30), memo='归还',
                        lines=(Line('2301', Decimal(200000), aux=('借款种类=技术改造借款',)),
                               Line('1002', Decimal(-200000)))))
    rows = {line_no: row[2] for (_label, line_no), row in minhang_15(book, ledger, date(2004, 12, 31)).rows}
    if (rows['16'], rows['17'], rows['20'], rows['21']) != (
            Decimal('0.00'), Decimal('500000.00'), Decimal('200000.00'), Decimal('300000.00')):
        errs.append('A163 技改借款 年初/增加/减少/年末 = %s/%s/%s/%s'
                    % (rows['16'], rows['17'], rows['20'], rows['21']))
    if rows['16'] + rows['17'] - rows['20'] != rows['21']:
        errs.append('A163 年初 + 增加 − 减少 ≠ 年末')
    return errs


def check_a164(book: Book) -> list[str]:
    """A164 民航企 16: 固定资产/存货取科目余额, 生产指标取业务量, 净值 = 原价 − 累计折旧。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_16
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A164'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', (Line('1501', Decimal(1000000)), Line('1002', Decimal(-1000000)))),
             ('B', (Line('5502', Decimal(100000)), Line('1502', Decimal(-100000)))),
             ('C', (Line('1215', Decimal(200000)), Line('1002', Decimal(-200000)))),
             ('D', (Line('1216', Decimal(300000)), Line('1002', Decimal(-300000)))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='资产', lines=lines))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'可供座位': 200000, '最大吨公里': 2600000, '最大客公里': 2800000,
                                 '飞行小时': 2400, '客公里': 2400000, '旅客人数': 18000,
                                 '货邮行运量': 600, '吨公里': 2100000})
    volumes.put('国际', 'B737', {'可供座位': 90000, '最大吨公里': 1000000, '最大客公里': 1100000,
                                 '飞行小时': 1200, '客公里': 900000, '旅客人数': 6000,
                                 '货邮行运量': 200, '吨公里': 800000})
    rows = {line_no: row[2] for (_label, line_no), row in minhang_16(book, ledger, volumes, date(2004, 12, 31)).rows}
    checks = (('13', '1000000.00'), ('31', '100000.00'), ('32', '900000.00'),
              ('41', '300000.00'), ('42', '200000.00'), ('46', '290000'),
              ('47', '3600000'), ('48', '3900000'), ('49', '2800000'), ('50', '1100000'),
              ('53', '3600'), ('59', '24000'), ('64', '800'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A164 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    if rows['32'] != rows['13'] - rows['31']:
        errs.append('A164 净值 ≠ 原价 − 累计折旧')

    # 台账口径: 给了固定资产卡片, 增减明细与类别拆分由卡片汇总, 合计应与 1501 一致
    from .assets import FixedAsset

    def card(no, cost, start, **kwargs):
        """造一张固定资产卡片: 10 年折旧、残值率 5%。

        :param no: 卡片号
        :param cost: 原值
        :param start: 启用日
        :param kwargs: 其余字段原样透传
        :return: FixedAsset
        """
        return FixedAsset(id=no, name=no, cost=Decimal(cost), start=start, years=10,
                          salvage_rate=Decimal('0.05'), **kwargs)

    cards = (card('R1', '24000000', date(2003, 6, 30), category='飞机'),
             card('R2', '3000000', date(2004, 2, 1), category='房屋建筑物'),
             card('R3', '500000', date(2004, 1, 10), category='模拟机', acquired='融资租入'),
             card('R4', '1200000', date(2003, 6, 30), category='发动机',
                  disposed=date(2004, 3, 20)),
             card('R5', '2000000', date(2003, 6, 30), category='房屋建筑物', usage='非生产用'),
             card('R6', '1500000', date(2003, 6, 30), category='跑道滑行道'),
             card('R7', '6000000', date(2004, 1, 1), category='飞机', wet_lease=True))
    register = Ledger()
    register.org = 'A164R'
    register.industry = '民航'
    open_books(book, register, date(2004, 1, 1), Decimal('5000000.00'))
    register.post(Voucher(no='R', doc_id='R', date=date(2004, 1, 1), memo='固定资产',
                          lines=(Line('1501', Decimal(37000000)),
                                 Line('1002', Decimal(-37000000)))))
    got = {line_no: row[2] for (_label, line_no), row
           in minhang_16(book, register, volumes, date(2004, 12, 31), cards).rows}
    register_checks = (('3', '28700000'), ('4', '9500000'), ('5', '9000000'), ('6', '500000'),
                       ('9', '1200000'), ('10', '1200000'), ('13', '37000000'),
                       ('14', '35000000'), ('15', '30000000'), ('17', '4500000'), ('18', '1500000'),
                       ('20', '500000'), ('22', '2000000'), ('23', '2000000'),
                       ('33', '500000'), ('36', '500000'), ('37', '500000'), ('39', '6000000'))
    for line_no, want in register_checks:
        if got[line_no] != Decimal(want):
            errs.append('A164 台账 行%s = %s ≠ %s' % (line_no, got[line_no], want))
    if got['13'] != register.balance_of('1501', date(2004, 12, 31)):
        errs.append('A164 台账年末原价 %s ≠ 1501 余额 %s'
                    % (got['13'], register.balance_of('1501', date(2004, 12, 31))))
    return errs


def check_a165(book: Book) -> list[str]:
    """A165 民航企 21: 业务量按(航线, 机型)成行, 列即各项业务量, 不碰账簿。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import minhang_21
    from .volumes import Volumes

    errs = []
    volumes = Volumes()
    volumes.put('国内', 'B737', {'班次': 120, '飞行小时': 2400, '耗油量': 480000,
                                 '旅客人数': 18000, '货邮行运量': 600, '吨公里': 2100000})
    volumes.put('国际', 'B737', {'班次': 40, '飞行小时': 1200, '耗油量': 260000 })
    matrix = minhang_21(volumes)
    at = {column: i for i, column in enumerate(matrix.columns)}
    rows = dict(matrix.rows)
    dom = rows[('国内', 'B737')]
    if (dom[at['国内国际']], dom[at['班次']], dom[at['飞行小时']], dom[at['吨公里']]) != (
            '国内', Decimal(120), Decimal(2400), Decimal(2100000)):
        errs.append('A165 国内行不对: %s' % (dom,))
    intl = rows[('国际', 'B737')]
    if intl[at['国内国际']] != '国际' or intl[at['旅客人数']] != Decimal(0):
        errs.append('A165 国际行国内国际列或缺失指标不对: %s' % (intl,))
    return errs


def check_a166(book: Book) -> list[str]:
    """A166 民航企 13: 成本按航线周转量分摊, 各航线合计之和等于成本费用总额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_13
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A166'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '5401', '400000', ('机型=B737', '费用项=航空油料消耗', '业务=运输')),
             ('B', '5401', '100000', ('机型=B737', '费用项=飞机、发动机折旧费', '业务=运输')),
             ('C', '5502', '70000', ('费用项=21.其他费用',)))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='任务',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'吨公里': 2100000})
    volumes.put('国际', 'B737', {'吨公里': 800000})
    rows = {line_no: row[2] for (_label, line_no), row in minhang_13(book, ledger, volumes, date(2004, 12, 31)).rows}
    checks = (('2', '362068.97'), ('3', '289655.17'), ('4', '72413.79'), ('6', '50689.66'),
              ('1', '412758.63'), ('9', '137931.03'), ('8', '157241.37'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A166 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    if rows['1'] + rows['8'] != Decimal('570000.00'):
        errs.append('A166 两条航线成本合计 %s ≠ 成本费用总额 570000' % (rows['1'] + rows['8']))
    return errs


def check_a167(book: Book) -> list[str]:
    """A167 民航企 11: 收入水平 = 收入 ÷ 周转量; 客运/货邮运用拆分后的吨公里。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_11
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A167'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    for no, amount, item in (('A', '-800000', '国内航线/客运收入'),
                             ('B', '-120000', '国内航线/货邮运收入'),
                             ('C', '-40000', '国内航线/专包机客运收入'),
                             ('D', '-10000', '国内航线/专包机货邮运收入')):
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='收入',
                            lines=(Line('5101', Decimal(amount), aux=('收入项=%s' % item,)),
                                   Line('1002', -Decimal(amount)))))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'吨公里': 2180000, '客运吨公里': 1800000, '专包机客运吨公里': 60000,
                                 '专包机货邮吨公里': 20000,
                                 '行李吨公里': 100000, '货物吨公里': 150000, '邮件吨公里': 50000})
    rows = {line_no: row[2] for (_label, line_no), row in minhang_11(book, ledger, volumes, date(2004, 12, 31)).rows}
    checks = (('1', '2180000'), ('3', '1800000'), ('4', '60000'), ('5', '300000'), ('6', '20000'),
              ('22', '970000.00'), ('25', '40000.00'), ('27', '10000.00'),
              ('43', '0.444954'), ('45', '0.444444'), ('46', '0.666667'),
              ('47', '0.400000'), ('48', '0.500000'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A167 行%s = %s ≠ %s' % (line_no, rows[line_no], want))

    # 上年栏: 传 prior 后才出数, 不传就是 0
    prior = {'国内': {'吨公里': 2000000, '客运吨公里': 1700000, '货邮吨公里': 300000,
                      '收入': 880000, '客运收入': 760000, '货邮收入': 120000}}
    past = {line_no: row for (_label, line_no), row in
            minhang_11(book, ledger, volumes, date(2004, 12, 31), prior).rows}
    if past['43'][3] != Decimal('0.440000') or past['45'][3] != Decimal('0.447059'):
        errs.append('A167 上年栏不对: 43=%s 45=%s' % (past['43'][3], past['45'][3]))
    return errs


def check_a168(book: Book) -> list[str]:
    """A168 期间取数: 给 since 就只算区间内发生额, 不给就是从建账起的累计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_20

    errs = []
    ledger = Ledger()
    ledger.org = 'A168'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('1000000.00'))
    for no, day, amount in (('A', date(2004, 2, 28), '-100000'), ('B', date(2004, 5, 31), '-200000')):
        ledger.post(Voucher(no=no, doc_id=no, date=day, memo='收入',
                            lines=(Line('5101', Decimal(amount),
                                        aux=('航线=国内', '机型=B737', '运输类型=客运')),
                                   Line('1002', -Decimal(amount)))))
    full = dict(minhang_20(book, ledger, date(2004, 6, 30)).rows)[('国内', 'B737')]
    if full[3] != Decimal('300000.00'):
        errs.append('A168 累计口径收入 = %s ≠ 300000' % full[3])
    quarter = dict(minhang_20(book, ledger, date(2004, 6, 30), since=date(2004, 4, 1)).rows)[('国内', 'B737')]
    if quarter[3] != Decimal('200000.00'):
        errs.append('A168 二季度收入 = %s ≠ 200000' % quarter[3])
    return errs


def check_a169(book: Book) -> list[str]:
    """A169 民航企 14: 46 行表样; 两种切法的合计都等于行 1, 基金结余 = 年初 + 调整 + 提取 − 支出。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_14

    errs = []
    ledger = Ledger()
    ledger.org = 'A169'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    posts = (('A', '-300000', ('项目=岗位工资',)), ('B', '-200000', ('项目=绩效工资',)),
             ('C', '-100000', ('项目=年初数',)), ('D', '-50000', ('项目=本年提取数',)),
             ('E', '80000', ('项目=本年支出数',)),
             ('F', '-250000', ('人员=运输空勤人员',)), ('G', '-250000', ('人员=机务维修人员',)))
    for no, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='工资',
                            lines=(Line('2151', Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    table = minhang_14(book, ledger, date(2004, 12, 31))
    rows = {line_no: row[2] for (_label, line_no), row in table.rows}
    checks = (('1', '500000.00'), ('3', '300000.00'), ('4', '200000.00'), ('9', '500000.00'),
              ('11', '250000.00'), ('17', '250000.00'), ('29', '500000.00'),
              ('31', '100000.00'), ('33', '50000.00'), ('39', '80000.00'), ('46', '70000.00'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A169 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    if len(table.rows) != 46:
        errs.append('A169 14 表应为 46 行, 实为 %d 行' % len(table.rows))
    if rows['1'] != rows['9'] or rows['1'] != rows['29']:
        errs.append('A169 两种切法的合计应都等于行 1')
    if rows['46'] != rows['31'] + rows['32'] + rows['33'] - rows['39']:
        errs.append('A169 年末结余 ≠ 年初 + 调整 + 提取 − 支出')
    return errs


def check_a170(book: Book) -> list[str]:
    """A170 报表勾稽: 演示账套跑出来的各表, 表内小计与明细要自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from . import demo
    from .tieout import check_minhang

    return check_minhang(demo.tables(book))


def check_a171(book: Book) -> list[str]:
    """A171 民航企 16 的架数与三项比率: 客座率 = 客公里/最大客公里, 载运率 = 吨公里/最大吨公里。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger
    from .period import open_books
    from .reports import minhang_16
    from .volumes import Volumes

    errs = []
    ledger = Ledger()
    ledger.org = 'A171'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('5000000.00'))
    volumes = Volumes()
    volumes.put('国内', 'B737', {'飞机架数': 10, '客公里': 2400000, '最大客公里': 3000000,
                                 '吨公里': 2100000, '最大吨公里': 2600000, '飞行小时': 2400})
    # 同一机型飞国际航线: 架数登记的还是那 10 架, 合计不能变成 20
    volumes.put('国际', 'B737', {'飞机架数': 10, '客公里': 900000, '最大客公里': 1000000,
                                 '吨公里': 800000, '最大吨公里': 1000000, '飞行小时': 1200})
    rows = {line_no: row[2] for (_label, line_no), row
            in minhang_16(book, ledger, volumes, date(2004, 12, 31)).rows}
    checks = (('45', '10'), ('65', '82.500000'), ('66', '80.000000'),
              ('70', '80.555600'), ('71', '0.986301'))
    for line_no, want in checks:
        if rows[line_no] != Decimal(want):
            errs.append('A171 行%s = %s ≠ %s' % (line_no, rows[line_no], want))
    return errs


def check_a172(book: Book) -> list[str]:
    """A172 跨表勾稽: 同一金额在 02/20、03/04/12、07/08/09/13 之间要对得上。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from . import demo
    from .tieout import check_cross

    return check_cross(demo.tables(book))


def check_a173(book: Book) -> list[str]:
    """A173 民航企 01 的"通用航空/机场服务"两列: 按 `业务=` 取数, 不按航线。

    机场服务的收支本就不挂在某条航线上, 早先按 `航线=` 取永远是 0; 通用航空在 03/04/05 里叫"通用"。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import minhang_01

    errs = []
    ledger = Ledger()
    ledger.org = 'A173'
    ledger.industry = '民航'
    open_books(book, ledger, date(2004, 1, 1), Decimal('1000000.00'))
    posts = (('A', '5101', '-150000', ('业务=机场服务',)),
             ('B', '5401', '30000', ('业务=机场服务',)),
             ('C', '5401', '20000', ('业务=通用',)),
             ('D', '5101', '-90000', ('航线=香港',)))
    for no, account, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 3, 1), memo='业务线',
                            lines=(Line(account, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    cells = {label: values for label, values in minhang_01(book, ledger, date(2004, 6, 30)).rows}
    columns = ('国内', '国际', '香港', '澳门', '通用航空', '机场服务')
    checks = (('主营业务收入', '机场服务', '150000.00'), ('主营业务成本', '机场服务', '30000.00'),
              ('营业利润', '机场服务', '120000.00'), ('主营业务成本', '通用航空', '20000.00'),
              ('主营业务收入', '香港', '90000.00'))
    for label, column, want in checks:
        got = cells[label][columns.index(column)]
        if got != Decimal(want):
            errs.append('A173 %s(%s) = %s ≠ %s' % (label, column, got, want))
    return errs


# 非企业主体不进 COA 企业本体, 投影无从谈起: 个体工商户自成一套(业主投资/本年应税所得/留存利润)
_BODY_EXEMPT = {'geti_1997'}


def check_a181(book: Book) -> list[str]:
    """A181 COA 本体投影: 每套制度按起始日投影, 与原科目表逐条比对。

    覆盖自 1993-07-01 起(SUPPORTED_FROM), 24 套制度全部纳入; 投影按**名称 + 该制度段载体码**
    还原, 码位数(1993 的 3 位 / 2001 起的 4 位)不参与身份判定。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .coa_body import SUPPORTED_FROM, UnsupportedForBody, project

    errs = []
    covered = 0
    for regime in book.regimes:
        if regime.span.start < SUPPORTED_FROM or regime.id in _BODY_EXEMPT:
            continue
        rows = project(regime.id, regime.span.start)
        projected = {(p['code'], p['name']) for p in rows}
        actual = {(a.code, a.name) for a in book.coa_of(regime.id)
                  if a.span.covers(regime.span.start)}
        if projected != actual:
            missing = sorted(actual - projected)[:3]
            extra = sorted(projected - actual)[:3]
            errs.append('A181 %s 投影不一致: 缺 %s / 多 %s'
                        % (regime.id, missing, extra))
        covered += 1
    expected = len(book.regimes) - len(_BODY_EXEMPT)
    if covered != expected:
        errs.append('A181 只覆盖了 %d 套制度, 预期 %d 套' % (covered, expected))
    try:
        project('liangze_1993_industry', date(1993, 6, 30))
    except UnsupportedForBody:
        pass
    else:
        errs.append('A181 1993-07-01 之前的期间没被拒绝')
    return errs


def check_a215(book: Book) -> list[str]:
    """A215 附加税费的起征点与减免: 小规模 10 万免征、六税两费减半、留抵退税扣基数。

    规则在 `tax/reliefs.yaml`, 判定在 `relief.apply()`; 这里验四档:
    小规模 8 万(只交城建税)、小规模 12 万(减半)、一般纳税人(全额)、留抵退税(扣减基数)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .levy import accrue_surcharges
    from .period import open_books
    from .relief import Taxpayer
    from .rules import RuleBook

    rules = RuleBook.load()

    def run(region, who):
        """按地区与征收机关计提附加税费, 返回各子目金额。

        :param region: 所在地区
        :param who: 征收机关
        :return: {子目: 金额}; 未计提时为空字典
        """
        ledger = Ledger()
        ledger.org = 'A215'
        ledger.industry = ''
        open_books(book, ledger, date(2020, 1, 1), Decimal('10000.00'))
        ledger.post(Voucher(no='S', doc_id='S', date=date(2020, 6, 10), memo='销售',
                            lines=(Line('1002', Decimal('113000.00')),
                                   Line('6001', Decimal('-100000.00')),
                                   Line('2221', Decimal('-13000.00'), '销项税额'))))
        voucher = accrue_surcharges(book, rules, ledger, 2020, 6, region, who)
        if voucher is None:
            return {}
        return {line.sub: -line.amount for line in voucher.lines if line.amount < 0}

    errs = []
    small = Taxpayer(kind='small_scale', monthly_sales=Decimal('80000.00'))
    got = run('310000', small)
    if got.get('应交教育费附加') or got.get('应交地方教育附加'):
        errs.append('A215 小规模月销售额 8 万应免征两项附加, 实为 %s' % got)
    if got.get('应交城市维护建设税') != Decimal('227.50'):
        errs.append('A215 8 万档城建税 = %s ≠ 227.50(上海减半, 起征点不含城建税)'
                    % got.get('应交城市维护建设税'))

    small_big = Taxpayer(kind='small_scale', monthly_sales=Decimal('120000.00'))
    got = run('310000', small_big)
    for label, want in (('应交城市维护建设税', '227.50'), ('应交教育费附加', '97.50'),
                        ('应交地方教育附加', '65.00')):
        if got.get(label) != Decimal(want):
            errs.append('A215 12 万档 %s = %s ≠ %s' % (label, got.get(label), want))

    got = run(None, None)
    for label, want in (('应交城市维护建设税', '910.00'), ('应交教育费附加', '390.00'),
                        ('应交地方教育附加', '260.00')):
        if got.get(label) != Decimal(want):
            errs.append('A215 一般纳税人 %s = %s ≠ %s' % (label, got.get(label), want))

    refund = Taxpayer(kind='general', vat_refund=Decimal('3000.00'))
    got = run(None, refund)
    for label, want in (('应交城市维护建设税', '700.00'), ('应交教育费附加', '300.00'),
                        ('应交地方教育附加', '200.00')):
        if got.get(label) != Decimal(want):
            errs.append('A215 留抵退税后 %s = %s ≠ %s' % (label, got.get(label), want))
    return errs


def check_a214(book: Book) -> list[str]:
    """A214 个体工商户会计制度(财会字〔1997〕19 号): 25 个科目、业主权益三科、结转闭环。

    这套制度不进 COA 企业本体(非企业主体), 报表格式也没取得(法规库页面被服务端截断),
    所以这里只守科目表与记账/结转; 出表必须报"缺报表格式", 不许拿企业格式套。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, close_year, open_books
    from .reports import _format_of, balance_sheet, geti_retained_profit, income_statement

    errs = []
    for regime in book.regimes:
        if regime.id == 'geti_1997':
            break
    else:
        return ['A214 缺少 geti_1997 制度']

    day = date(1997, 6, 30)
    ledger = Ledger()
    ledger.org = 'GT-01'
    ledger.industry = '个体工商户'
    accounts = ledger.coa(book, day)
    if len(accounts) != 25:
        errs.append('A214 科目表应为 25 个, 实为 %d' % len(accounts))
    counts = {}
    for account in accounts:
        counts[account.category] = counts.get(account.category, 0) + 1
    if counts != {'资产': 11, '负债': 4, '所有者权益': 3, '成本': 1, '损益': 6}:
        errs.append('A214 科目分类数不符: %s' % counts)
    names = {a.code: a.name for a in accounts}
    for code, name in (('301', '业主投资'), ('311', '本年应税所得'), ('312', '留存利润'),
                       ('521', '税后列支费用')):
        if names.get(code) != name:
            errs.append('A214 %s 应为 %s, 实为 %s' % (code, name, names.get(code)))

    open_books(book, ledger, date(1997, 1, 1), Decimal('50000.00'))
    ledger.post(Voucher(no='A', doc_id='A', date=date(1997, 3, 1), memo='营业收入',
                        lines=(Line('101', Decimal('2000.00')), Line('501', Decimal('-2000.00')))))
    ledger.post(Voucher(no='B', doc_id='B', date=date(1997, 3, 2), memo='营业成本',
                        lines=(Line('502', Decimal('800.00')), Line('101', Decimal('-800.00')))))
    ledger.post(Voucher(no='C', doc_id='C', date=date(1997, 3, 3), memo='税后列支费用',
                        lines=(Line('521', Decimal('300.00')), Line('101', Decimal('-300.00')))))
    for month in range(1, 13):
        close_month(book, ledger, 1997, month)
    close_year(book, ledger, 1997)
    if ledger.balance_of('311', date(1997, 12, 31)) != Decimal('0.00'):
        errs.append('A214 年结后本年应税所得未清零: %s' % ledger.balance_of('311', date(1997, 12, 31)))
    # 应税所得 1200, 税后列支 300 直接进留存利润, 年末留存 900
    if -ledger.balance_of('312', date(1997, 12, 31)) != Decimal('900.00'):
        errs.append('A214 留存利润应为 900, 实为 %s' % -ledger.balance_of('312', date(1997, 12, 31)))
    debit, credit = ledger.total(date(1997, 12, 31))
    if debit != credit:
        errs.append('A214 试算不平: %s / %s' % (debit, credit))

    fmt = _format_of(book, date(1997, 12, 31), 'non_listed', '', 'cas', '个体工商户')
    if fmt.get('id') != 'fmt_geti_1997':
        errs.append('A214 应命中 fmt_geti_1997, 实为 %s' % fmt.get('id'))
    sheet = balance_sheet(book, ledger, date(1997, 12, 31))
    totals = {row.label: row.amount for row in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A214 会个体 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    cells = {row.label: row.amount for _n, section in sheet.sections for row in section}
    if cells.get('留存利润') != Decimal('900.00'):
        errs.append('A214 会个体 01 留存利润 = %s ≠ 900' % cells.get('留存利润'))

    income = income_statement(book, ledger, 1997, 12)
    lines = {row.label: row.amount for row in income.sections[1][1]}
    for label, want in (('营业收入', '2000.00'), ('营业成本', '800.00'),
                        ('营业外收支', '0.00')):
        if lines.get(label) != Decimal(want):
            errs.append('A214 会个体 02 %s = %s ≠ %s' % (label, lines.get(label), want))
    profit = {row.label: row.amount for row in income.totals}['净利润(本年累计)']
    if profit != Decimal('1200.00'):
        errs.append('A214 会个体 02 本年应税所得 = %s ≠ 1200' % profit)

    retained = {row[0]: row[2] for _k, row in geti_retained_profit(book, ledger, 1997).rows}
    for label, want in (('本年应税所得', '1200.00'), ('税后列支费用', '300.00'),
                        ('年末留存利润', '900.00')):
        if retained.get(label) != Decimal(want):
            errs.append('A214 会个体 03 %s = %s ≠ %s' % (label, retained.get(label), want))
    return errs


def check_a213(book: Book) -> list[str]:
    """A213 报表映射键必须是语义键: `accounts` 里每个条目都要能在科目表里解析到身份。

    编码只是载体, 写进映射就会随制度换码失效(4004 其他综合收益、2205 合同负债都是这么漏的)。
    small_* 与 mpm.yaml 不指向 book.regimes 的科目表; balance_1993 的 314/315 是外商投资企业
    增设科目, 本仓该制度科目表未收 —— 这三处显式豁免, 其余一律要求可解析。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import yaml as _yaml

    from .reports import REPORT_DIR

    known = {a.key for regime in book.regimes for a in book.coa_of(regime.id)}
    skip_files = {'small_balance.yaml', 'small_income.yaml', 'mpm.yaml'}
    skip_entries = {('balance_1993.yaml', '314'), ('balance_1993.yaml', '315')}
    errs = []
    for path in sorted(REPORT_DIR.glob('*.yaml')):
        if path.name in skip_files or path.name == 'formats.yaml':
            continue
        data = _yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        keys = set()

        def walk(node):
            """递归收集 JSON 里 `accounts` 字段的科目键。

            :param node: 待遍历的 JSON 节点
            """
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == 'accounts' and isinstance(value, list):
                        keys.update(str(item) for item in value)
                    else:
                        walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(data)
        bad = sorted(k for k in keys
                     if k not in known and (path.name, k) not in skip_entries)
        if bad:
            errs.append('A213 %s 有 %d 个键解析不到: %s' % (path.name, len(bad), bad[:4]))
    return errs


def check_a212(book: Book) -> list[str]:
    """A212 民航应上交及应弥补款项表: 105 行三栏并排, 应交/已交按贷方/借方发生额归集。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import payable_table

    errs = []
    ledger = Ledger()
    ledger.org = 'A212'
    ledger.industry = '民航'
    open_books(book, ledger, date(2003, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='A', doc_id='A', date=date(2003, 3, 31), memo='计提城建税',
                        lines=(Line('5402', Decimal(100)), Line('2171', Decimal(-100),
                                                                  aux=('税种=城建税',)))))
    ledger.post(Voucher(no='B', doc_id='B', date=date(2003, 4, 10), memo='缴税',
                        lines=(Line('2171', Decimal(100), aux=('税种=城建税',)),
                               Line('1002', Decimal(-100)))))
    table = payable_table(book, ledger, 2003)
    if len(table.rows) != 35 or len(table.columns) != 9:
        errs.append('A212 表形应为 35 行 × 9 列, 实为 %d × %d' % (len(table.rows), len(table.columns)))
    cells = {}
    for _k, v in table.rows:
        for chunk in (v[0:3], v[3:6], v[6:9]):
            cells[chunk[1]] = (chunk[0], chunk[2])
    for code, want in (('42', '100.00'), ('43', '100.00'), ('44', '0.00'),
                       ('104', '100.00'), ('105', '100.00')):
        if cells.get(code, ('', None))[1] != Decimal(want):
            errs.append('A212 行%s = %s ≠ %s' % (code, cells.get(code), want))
    if cells.get('40', ('', ''))[0] != '五、城建税':
        errs.append('A212 行 40 应为"五、城建税"')
    return errs


def check_a211(book: Book) -> list[str]:
    """A211 民航利润分配表: 计提后在 9/18/25 三行体现, 净利润与未分配利润自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import minhang_profit_distribution

    errs = []
    ledger = Ledger()
    ledger.org = 'A211'
    ledger.industry = '民航'
    open_books(book, ledger, date(2003, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2003, 6, 20), memo='收入',
                        lines=(Line('1002', Decimal(1000)), Line('5101', Decimal(-1000)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2003, 12, 31), memo='提取盈余公积',
                        lines=(Line('3141', Decimal(80), aux=('利润分配=提取法定盈余公积',)),
                               Line('3121', Decimal(-80)))))
    close_month(book, ledger, 2003, 6)
    rows = {v[1]: v[2] for _k, v in minhang_profit_distribution(book, ledger, 2003).rows}
    for code, want in (('1', '1000.00'), ('8', '1000.00'), ('9', '80.00'),
                       ('18', '920.00'), ('25', '920.00')):
        if rows.get(code) != Decimal(want):
            errs.append('A211 行%s = %s ≠ %s' % (code, rows.get(code), want))
    if rows['25'] != rows['18'] - sum((rows.get(c, Decimal(0)) for c in
                                      ('19', '20', '21', '22')), Decimal('0.00')):
        errs.append('A211 未分配利润与可供投资者分配不勾稽')
    return errs


def check_a210(book: Book) -> list[str]:
    """A210 会金融 01/02 保险版: 2019–2022 命中 fmt_2018_baoxian, 2023 起切会保险格式。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    ledger = Ledger()
    ledger.org = 'A210'
    ledger.industry = '保险'
    open_books(book, ledger, date(2020, 1, 1), Decimal('5000.00'))
    posts = (('A', (('1002', '1000'), ('6031', '-1000'))),
             ('B', (('6511', '400'), ('1002', '-400'))),
             ('C', (('6501', '100'), ('2601', '-100'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 7, 20), memo='保险业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    close_month(book, ledger, 2020, 7)
    day = date(2020, 7, 31)
    if _format_of(book, day, 'non_listed', '', 'cas', '保险').get('id') != 'fmt_2018_baoxian':
        errs.append('A210 2020 年保险未命中 fmt_2018_baoxian')
    if _format_of(book, date(2023, 1, 1), 'non_listed', '', 'cas', '保险').get('id') != 'fmt_2023_insurance':
        errs.append('A210 2023 起应切到 fmt_2023_insurance')
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _n, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, want in (('未到期责任准备金', '100.00'), ('实收资本（或股本）', '6000.00'),
                        ('未分配利润', '500.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A210 %s = %s ≠ %s' % (label, rows.get(label), want))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A210 保险版资产负债表不平')
    income = {r.label: r.amount for r in income_statement(book, ledger, 2020, 7).sections[1][1]}
    for label, want in (('保险业务收入', '1000.00'), ('赔付支出', '400.00'),
                        ('减：提取未到期责任准备金', '100.00')):
        if income.get(label) != Decimal(want):
            errs.append('A210 %s = %s ≠ %s' % (label, income.get(label), want))
    return errs


def check_a209(book: Book) -> list[str]:
    """A209 会金融 01/02 银行版: 命中 fmt_2018_yinhang, 吸收存款/发放贷款和垫款落位, 报表平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    ledger = Ledger()
    ledger.org = 'A209'
    ledger.industry = '银行'
    open_books(book, ledger, date(2020, 1, 1), Decimal('5000.00'))
    posts = (('A', (('1002', '3000'), ('2011', '-3000'))),
             ('B', (('1303', '2000'), ('1002', '-2000'))),
             ('C', (('1002', '400'), ('6011', '-400'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 6, 20), memo='银行业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    close_month(book, ledger, 2020, 6)
    day = date(2020, 6, 30)
    if _format_of(book, day, 'non_listed', '', 'cas', '银行').get('id') != 'fmt_2018_yinhang':
        errs.append('A209 2020 年银行未命中 fmt_2018_yinhang')
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, want in (('吸收存款', '3000.00'), ('发放贷款和垫款', '2000.00'),
                        ('实收资本（或股本）', '6000.00'), ('未分配利润', '400.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A209 %s = %s ≠ %s' % (label, rows.get(label), want))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A209 银行版资产负债表不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    income = {r.label: r.amount for r in income_statement(book, ledger, 2020, 6).sections[1][1]}
    if income.get('利息收入') != Decimal('400.00'):
        errs.append('A209 利息收入 = %s ≠ 400' % income.get('利息收入'))
    return errs


def check_a208(book: Book) -> list[str]:
    """A208 会证合 02 附表 1 与会保险 04: 合并利润分配三段, 保险权益变动表少"其他"行。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import insurance_equity_change, zhengquan_consolidated_profit_dist

    errs = []
    dist = {v[1]: v[2] for _k, v in zhengquan_consolidated_profit_dist(
        {'1': 1000, '2': 200, '9': 50, '10': 80, '16': 30, '17': 100}).rows}
    for code, want in (('8', '1200.00'), ('15', '1070.00'), ('25', '940.00')):
        if dist.get(code) != Decimal(want):
            errs.append('A208 合并利润分配表行%s = %s ≠ %s' % (code, dist.get(code), want))

    ledger = Ledger()
    ledger.org = 'A208'
    ledger.industry = '保险'
    open_books(book, ledger, date(2024, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2024, 6, 20), memo='保费',
                        lines=(Line('1002', Decimal(800)), Line('6031', Decimal(-800)))))
    close_month(book, ledger, 2024, 6)
    table = insurance_equity_change(book, ledger, 2024)
    if len(table.rows) != 24:
        errs.append('A208 会保险 04 应为 24 行(比金险版少"其他"), 实为 %d' % len(table.rows))
    rows = {v[0]: dict(zip(table.columns, v)) for _k, v in table.rows}
    if rows['四、本年年末余额']['所有者权益合计'] != Decimal('6800.00'):
        errs.append('A208 保险权益合计 = %s ≠ 6800'
                    % rows['四、本年年末余额']['所有者权益合计'])
    if rows['二、本年年初余额']['所有者权益合计'] + rows['三、本年增减变动金额（减少以“-”号填列）']['所有者权益合计'] != rows['四、本年年末余额']['所有者权益合计']:
        errs.append('A208 保险权益变动表不勾稽')
    return errs


def check_a207(book: Book) -> list[str]:
    """A207 会金融 04(证券版): 每列年初+变动=年末, 利润分配在盈余公积与未分配之间对冲为零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import jinrong_equity_change

    errs = []
    ledger = Ledger()
    ledger.org = 'A207'
    ledger.industry = '证券'
    open_books(book, ledger, date(2020, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2020, 6, 20), memo='手续费',
                        lines=(Line('1002', Decimal(1000)), Line('6021', Decimal(-1000)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2020, 12, 31), memo='提取盈余公积',
                        lines=(Line('4104', Decimal(80), aux=('利润分配=提取法定盈余公积',)),
                               Line('4101', Decimal(-80)))))
    close_month(book, ledger, 2020, 6)
    table = jinrong_equity_change(book, ledger, 2020)
    cols = list(table.columns)
    rows = {v[0]: dict(zip(cols, v)) for _k, v in table.rows}
    for row, col, want in (('四、本年年末余额', '实收资本（或股本）', '6000.00'),
                           ('四、本年年末余额', '盈余公积', '80.00'),
                           ('四、本年年末余额', '未分配利润', '920.00'),
                           ('四、本年年末余额', '所有者权益合计', '7000.00'),
                           ('（一）综合收益总额', '未分配利润', '1000.00'),
                           ('（三）利润分配', '盈余公积', '80.00'),
                           ('（三）利润分配', '未分配利润', '-80.00'),
                           ('（三）利润分配', '所有者权益合计', '0.00')):
        if rows[row].get(col) != Decimal(want):
            errs.append('A207 %s/%s = %s ≠ %s' % (row[:8], col, rows[row].get(col), want))
    for col in cols[1:]:
        if rows['二、本年年初余额'][col] + rows['三、本年增减变动金额（减少以“-”号填列）'][col] != rows['四、本年年末余额'][col]:
            errs.append('A207 %s 列不勾稽' % col)
    return errs


def check_a206(book: Book) -> list[str]:
    """A206 会证合 02/03: 合并利润表的三段利润与少数股东损益、合并现金流量表的分段小计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import zhengquan_consolidated_cashflow, zhengquan_consolidated_income

    errs = []
    income = zhengquan_consolidated_income({'2': 1000, '15': 200, '20': 100, '36': 150},
                                          nci_profit=Decimal('50.00'))
    rows = {v[1]: v[2] for _k, v in income.rows}
    for code, want in (('1', '1000.00'), ('14', '300.00'), ('31', '700.00'),
                       ('35', '700.00'), ('37', '50.00'), ('39', '500.00')):
        if rows.get(code) != Decimal(want):
            errs.append('A206 利润表行%s = %s ≠ %s' % (code, rows.get(code), want))
    cash = zhengquan_consolidated_cashflow({'1': 5000, '18': 3000, '5': 1000, '29': 800})
    crow = {v[1]: v[2] for _k, v in cash.rows}
    for code, want in (('17', '6000.00'), ('38', '3800.00'), ('39', '2200.00'), ('85', '2200.00')):
        if crow.get(code) != Decimal(want):
            errs.append('A206 现金流量表行%s = %s ≠ %s' % (code, crow.get(code), want))
    return errs


def check_a205(book: Book) -> list[str]:
    """A205 会证合 01 合并资产负债表: 只做呈现(合并数由外部给), 双栏平衡、合并价差单列。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .reports import zhengquan_consolidated_balance

    balances = {('1001', ''): Decimal('300.00'), ('1002', ''): Decimal('700.00'),
                ('1201', ''): Decimal('1000.00'), ('1202', ''): Decimal('-100.00'),
                ('2151', ''): Decimal('-50.00'), ('2101', ''): Decimal('-200.00'),
                ('3101', ''): Decimal('-1000.00'), ('3151', ''): Decimal('-650.00')}
    table = zhengquan_consolidated_balance(balances, date(2002, 12, 31), goodwill=Decimal('40.00'))
    left, right = {}, {}
    for _key, v in table.rows:
        if v[0]:
            left[v[0]] = (v[2], v[3])
        if v[4]:
            right[v[4]] = (v[6], v[7])
    errs = []
    if left['自营证券净额'][1] != Decimal('900.00'):
        errs.append('A205 自营证券净额 = %s ≠ 900' % left['自营证券净额'][1])
    if left['资产总计'][1] != Decimal('1900.00'):
        errs.append('A205 资产总计 = %s ≠ 1900' % left['资产总计'][1])
    if right['负债合计'][1] != Decimal('250.00'):
        errs.append('A205 负债合计 = %s ≠ 250' % right['负债合计'][1])
    if right['所有者权益合计'][1] != Decimal('1650.00'):
        errs.append('A205 所有者权益合计 = %s ≠ 1650' % right['所有者权益合计'][1])
    if left['资产总计'][1] != right['负债和所有者权益总计'][1]:
        errs.append('A205 合并表不平: %s / %s'
                    % (left['资产总计'][1], right['负债和所有者权益总计'][1]))
    if left.get('  其中：合并价差', (None, None))[1] != Decimal('40.00'):
        errs.append('A205 合并价差未单列或金额不符')
    if len(table.columns) != 8:
        errs.append('A205 会证合 01 应为 8 列, 实为 %d' % len(table.columns))
    return errs


def check_a204(book: Book) -> list[str]:
    """A204 会证股 01 附表 1 / 02 附表 1: 股东权益增减变动与利润分配, 结转后两者自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import zhengquan_stock_equity, zhengquan_stock_profit_dist

    errs = []
    ledger = Ledger()
    ledger.org = 'A204'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2002, 6, 20), memo='手续费',
                        lines=(Line('1002', Decimal(1000)), Line('4101', Decimal(-1000)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2002, 12, 31), memo='提取盈余公积',
                        lines=(Line('3151', Decimal(80),
                                    aux=('权益变动=提取法定盈余公积', '利润分配=提取法定盈余公积')),
                               Line('3131', Decimal(-80), aux=('权益变动=从净利润中提取数',)))))
    close_month(book, ledger, 2002, 6)
    equity = {v[1]: v for _k, v in zhengquan_stock_equity(book, ledger, 2002).rows if v[1]}
    for no, want in (('7', '6000.00'), ('24', '80.00'), ('28', '80.00'),
                     ('38', '1000.00'), ('39', '80.00'), ('40', '920.00')):
        if equity[no][3] != Decimal(want):
            errs.append('A204 权益表行%s = %s ≠ %s' % (no, equity[no][3], want))
    dist = {v[1]: v for _k, v in zhengquan_stock_profit_dist(book, ledger, 2002).rows if v[1]}
    for no, want in (('1', '1000.00'), ('8', '1000.00'), ('10', '80.00'),
                     ('12', '920.00'), ('21', '920.00')):
        if dist[no][2] != Decimal(want):
            errs.append('A204 利润分配表行%s = %s ≠ %s' % (no, dist[no][2], want))
    if equity['40'][3] != dist['21'][2]:
        errs.append('A204 两张表的未分配利润不一致: %s / %s' % (equity['40'][3], dist['21'][2]))
    return errs


def check_a203(book: Book) -> list[str]:
    """A203 会证股 01/02: 股份公司资产负债表与利润表, 资产端净额口径、权益段"股本"。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import zhengquan_stock_balance, zhengquan_stock_income

    errs = []
    ledger = Ledger()
    ledger.org = 'A203'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('5000.00'))
    posts = (('A', (('1201', '1000'), ('1002', '-1000'))),
             ('B', (('4601', '100'), ('1202', '-100'))),
             ('C', (('1002', '1000'), ('4101', '-1000'))),
             ('D', (('4602', '200'), ('1002', '-200'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    income = {v[1]: v for _k, v in zhengquan_stock_income(book, ledger, 2002, 6).rows}
    for no, label, want in (('1', '营业收入', '1000.00'), ('14', '营业支出', '300.00'),
                            ('31', '营业利润', '700.00'), ('37', '净利润', '700.00')):
        if income[no][3] != Decimal(want):
            errs.append('A203 利润表行%s %s = %s ≠ %s' % (no, label, income[no][3], want))
    close_month(book, ledger, 2002, 6)
    sheet = zhengquan_stock_balance(book, ledger, date(2002, 6, 30))
    cells = {}
    for _key, v in sheet.rows:
        if v[0]:
            cells[v[0]] = (v[2], v[3])
        if v[4]:
            cells[v[4]] = (v[6], v[7])
    if cells['自营证券净额'][1] != Decimal('900.00'):
        errs.append('A203 自营证券净额 = %s ≠ 900' % cells['自营证券净额'][1])
    if cells['资产总计'][1] != cells['负债和股东权益总计'][1]:
        errs.append('A203 资产负债表不平: %s / %s'
                    % (cells['资产总计'][1], cells['负债和股东权益总计'][1]))
    if cells['股本'][1] != Decimal('6000.00'):
        errs.append('A203 股本 = %s ≠ 6000(建账资本 + 现金)' % cells['股本'][1])
    if len(sheet.columns) != 8:
        errs.append('A203 会证股 01 应为 8 列(双栏), 实为 %d' % len(sheet.columns))
    return errs


def check_a202(book: Book) -> list[str]:
    """A202 会证股 02 附表 2 分部营业利润和资产表: 地区取自主体档案 region, 按主体汇总。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .multi import load_entities
    from .period import open_books
    from .reports import zhengquan_segment_region

    def build(org, fee, opex):
        """造证券公司账: 一笔手续费收入加一笔营业费用。

        :param org: 主体 id
        :param fee: 手续费收入
        :param opex: 营业费用
        :return: 账簿
        """
        ledger = Ledger()
        ledger.org = org
        ledger.industry = '证券'
        open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
        ledger.post(Voucher(no='A' + org, doc_id='A' + org, date=date(2002, 6, 20), memo='手续费',
                            lines=(Line('1002', Decimal(fee)), Line('4101', Decimal(-fee)))))
        ledger.post(Voucher(no='B' + org, doc_id='B' + org, date=date(2002, 6, 20), memo='营业费用',
                            lines=(Line('4602', Decimal(opex)), Line('1002', Decimal(-opex)))))
        return ledger

    ledger_map = {'SH-01': build('SH', 1000, 200), 'BJ-01': build('BJ', 500, 100)}
    table = zhengquan_segment_region(book, ledger_map, 2002, 6, load_entities())
    cells = {vals[0]: dict(zip(table.columns, vals)) for _key, vals in table.rows}
    errs = []
    for label, fee, cost, profit in (('上海', '1000.00', '200.00', '800.00'),
                                     ('北京', '500.00', '100.00', '400.00'),
                                     ('合计', '1500.00', '300.00', '1200.00')):
        if cells[label]['营业收入合计'] != Decimal(fee):
            errs.append('A202 %s 收入 = %s ≠ %s' % (label, cells[label]['营业收入合计'], fee))
        if cells[label]['营业支出合计'] != Decimal(cost):
            errs.append('A202 %s 支出 = %s ≠ %s' % (label, cells[label]['营业支出合计'], cost))
        if cells[label]['营业利润或亏损'] != Decimal(profit):
            errs.append('A202 %s 利润 = %s ≠ %s' % (label, cells[label]['营业利润或亏损'], profit))
    if len(table.columns) != 19:
        errs.append('A202 表宽应为 19 列, 实为 %d' % len(table.columns))
    return errs


def check_a201(book: Book) -> list[str]:
    """A201 会保险 03(保险公司版): 保费/赔款/保单质押贷款三行按新准则口径归集, 净增加额自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import insurance_cashflow

    errs = []
    ledger = Ledger()
    ledger.org = 'A201'
    ledger.industry = '保险'
    open_books(book, ledger, date(2024, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '1000'), ('6031', '-1000'))),
             ('B', (('6511', '400'), ('1002', '-400'))),
             ('C', (('1303', '200'), ('1002', '-200'))),
             ('D', (('2211', '100'), ('1002', '-100'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2024, 6, 20), memo='保险业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[0]: vals[2] for _key, vals in insurance_cashflow(book, ledger, 2024, 6).rows}
    for label, want in (('收到签发保险合同保费取得的现金', '1000.00'),
                        ('支付签发保险合同赔款的现金', '400.00'),
                        ('保单质押贷款净增加额', '200.00'),
                        ('支付给职工及为职工支付的现金', '100.00'),
                        ('经营活动产生的现金流量净额', '300.00'),
                        ('现金及现金等价物净增加额', '1300.00'),
                        ('六、期末现金及现金等价物余额', '1300.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A201 %s = %s ≠ %s' % (label, rows.get(label), want))
    net = rows['现金及现金等价物净增加额']
    if net != rows['六、期末现金及现金等价物余额'] - rows['加：期初现金及现金等价物余额']:
        errs.append('A201 净增加额 ≠ 期末 − 期初')
    return errs


def check_a200(book: Book) -> list[str]:
    """A200 净投资折算差额处置转回: 部分处置按比例、剩余留在 4004、全部处置清零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .net_investment import balance, recycle

    errs = []
    ledger = Ledger()
    ledger.org = 'A200'
    ledger.industry = ''
    ledger.post(Voucher(no='T', doc_id='T', date=date(2020, 12, 31), memo='外币报表折算',
                        lines=(Line('4004', Decimal(-600),
                                    aux=('净投资项目=A公司', '业务类型=期末折算')),
                               Line('4002', Decimal(600)))))
    if balance(ledger, 'A公司', date(2021, 1, 1)) != Decimal('600.00'):
        errs.append('A200 初始累计差额 = %s ≠ 600' % balance(ledger, 'A公司', date(2021, 1, 1)))
    first = recycle(ledger, book, 'A公司', Decimal('0.6'), date(2021, 6, 30))
    if first != Decimal('360.00'):
        errs.append('A200 60%% 处置应转回 360, 实为 %s' % first)
    if balance(ledger, 'A公司', date(2021, 6, 30)) != Decimal('240.00'):
        errs.append('A200 部分处置后余额 = %s ≠ 240' % balance(ledger, 'A公司', date(2021, 6, 30)))
    second = recycle(ledger, book, 'A公司', Decimal(1), date(2021, 7, 1))
    if second != Decimal('240.00'):
        errs.append('A200 剩余全部处置应转回 240, 实为 %s' % second)
    if balance(ledger, 'A公司', date(2021, 7, 1)) != Decimal('0.00'):
        errs.append('A200 全部处置后 4004 未清零')
    if -ledger.balance_of('6111', date(2021, 7, 1)) != Decimal('600.00'):
        errs.append('A200 投资收益累计 = %s ≠ 600' % -ledger.balance_of('6111', date(2021, 7, 1)))
    try:
        recycle(ledger, book, 'A公司', Decimal(0), date(2021, 8, 1))
    except ValueError:
        pass
    else:
        errs.append('A200 处置比例为 0 应报错')
    return errs


def check_a199(book: Book) -> list[str]:
    """A199 证券 2019 起会金融 03(现金流量表): 余额净增加额与凭证归集两种口径不重复计。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import jinrong_cashflow

    errs = []
    ledger = Ledger()
    ledger.org = 'A199'
    ledger.industry = '证券'
    open_books(book, ledger, date(2020, 1, 1), Decimal('1000.00'))
    posts = (('A', (('1002', '10000'), ('2311', '-10000'))),
             ('B', (('1002', '2000'), ('2003', '-2000'))),
             ('C', (('2211', '800'), ('1002', '-800'))),
             ('D', (('1002', '500'), ('6021', '-500'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 6, 20), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[0]: vals[2] for _key, vals in jinrong_cashflow(book, ledger, 2020, 6).rows}
    for label, want in (('拆入资金净增加额', '2000.00'),
                        ('代理买卖证券收到的现金净额', '10000.00'),
                        ('收取利息、手续费及佣金的现金', '500.00'),
                        ('支付给职工及为职工支付的现金', '800.00'),
                        ('经营活动产生的现金流量净额', '11700.00'),
                        ('筹资活动产生的现金流量净额', '2000.00'),
                        ('现金及现金等价物净增加额', '13700.00'),
                        ('六、期末现金及现金等价物余额', '13700.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A199 %s = %s ≠ %s' % (label, rows.get(label), want))
    if rows['支付给职工及为职工支付的现金'] < 0:
        errs.append('A199 流出行应按正数列示')
    return errs


def check_a218(book: Book) -> list[str]:
    """A218 会金融 04(银行版): 与证券版同一张表, 年末余额勾稽, 利润分配在三列间对冲。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import jinrong_equity_change_yinhang

    errs = []
    ledger = Ledger()
    ledger.org = 'A218'
    ledger.industry = '银行'
    open_books(book, ledger, date(2020, 1, 1), Decimal('5000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2020, 6, 20), memo='利息收入',
                        lines=(Line('1002', Decimal(1000)), Line('6011', Decimal(-1000)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2020, 12, 31), memo='提取盈余公积',
                        lines=(Line('4104', Decimal(80), aux=('利润分配=提取法定盈余公积',)),
                               Line('4101', Decimal(-80)))))
    close_month(book, ledger, 2020, 6)
    table = jinrong_equity_change_yinhang(book, ledger, 2020)
    cols = list(table.columns)
    rows = {v[0]: dict(zip(cols, v)) for _k, v in table.rows}
    for row, col, want in (('四、本年年末余额', '实收资本（或股本）', '6000.00'),
                           ('四、本年年末余额', '盈余公积', '80.00'),
                           ('四、本年年末余额', '未分配利润', '920.00'),
                           ('四、本年年末余额', '所有者权益合计', '7000.00')):
        if rows[row].get(col) != Decimal(want):
            errs.append('A218 %s/%s = %s ≠ %s' % (row[:8], col, rows[row].get(col), want))
    for col in cols[1:]:
        if (rows['二、本年年初余额'][col]
                + rows['三、本年增减变动金额（减少以“-”号填列）'][col]
                != rows['四、本年年末余额'][col]):
            errs.append('A218 %s 列不勾稽' % col)
    return errs


def check_a217(book: Book) -> list[str]:
    """A217 会金融 03(保险版): 保费/再保/保户储金/赔付/保单红利各自归行, 净增加额自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import jinrong_cashflow_baoxian

    errs = []
    ledger = Ledger()
    ledger.org = 'A217'
    ledger.industry = '保险'
    open_books(book, ledger, date(2020, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '1000'), ('6031', '-1000'))),
             ('B', (('6511', '400'), ('1002', '-400'))),
             ('C', (('2251', '100'), ('1002', '-100'))),
             ('D', (('1002', '200'), ('1928', '-200'))),
             ('E', (('1002', '300'), ('2611', '-300'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 6, 20), memo='保险业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[0]: vals[2] for _key, vals in jinrong_cashflow_baoxian(book, ledger, 2020, 6).rows}
    for label, want in (('收到原保险合同保费取得的现金', '1000.00'),
                        ('收到再保业务现金净额', '200.00'),
                        ('保户储金及投资款净增加额', '300.00'),
                        ('支付原保险合同赔付款项的现金', '400.00'),
                        ('支付保单红利的现金', '100.00'),
                        ('经营活动产生的现金流量净额', '1000.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A217 %s = %s ≠ %s' % (label, rows.get(label), want))
    return errs


def check_a216(book: Book) -> list[str]:
    """A216 会金融 03(银行版): 存款/贷款余额行与现金对方科目不重复计, 净增加额自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import jinrong_cashflow_yinhang

    errs = []
    ledger = Ledger()
    ledger.org = 'A216'
    ledger.industry = '银行'
    open_books(book, ledger, date(2020, 1, 1), Decimal('1000.00'))
    posts = (('A', (('1002', '10000'), ('2011', '-10000'))),
             ('B', (('1303', '5000'), ('1002', '-5000'))),
             ('C', (('2211', '800'), ('1002', '-800'))),
             ('D', (('1002', '500'), ('6021', '-500'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 6, 20), memo='银行业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[0]: vals[2] for _key, vals in jinrong_cashflow_yinhang(book, ledger, 2020, 6).rows}
    for label, want in (('客户存款和同业存放款项净增加额', '10000.00'),
                        ('客户贷款及垫款净增加额', '5000.00'),
                        ('收取利息、手续费及佣金的现金', '500.00'),
                        ('支付给职工及为职工支付的现金', '800.00'),
                        ('经营活动产生的现金流量净额', '4700.00'),
                        ('现金及现金等价物净增加额', '6700.00'),
                        ('六、期末现金及现金等价物余额', '6700.00')):
        if rows.get(label) != Decimal(want):
            errs.append('A216 %s = %s ≠ %s' % (label, rows.get(label), want))
    if rows['支付给职工及为职工支付的现金'] < 0:
        errs.append('A216 流出行应按正数列示')
    return errs


def check_a198(book: Book) -> list[str]:
    """A198 证券会证 03(1999 版): 拆入/拆出、金融企业往来独有行, 与 2004 版行次不共用。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_cashflow_2000

    errs = []
    ledger = Ledger()
    ledger.org = 'A198'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '2000'), ('2102', '-2000'))),        # 拆入资金
             ('B', (('2102', '500'), ('1002', '-500'))),          # 偿还拆入
             ('C', (('1002', '300'), ('4106', '-300'))),          # 金融企业往来收入
             ('D', (('1241', '400'), ('1002', '-400'))),          # 拆出资金
             ('E', (('1002', '150'), ('1241', '-150'))))          # 收回拆出
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='拆借',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[1]: vals[2] for _key, vals in zhengquan_cashflow_2000(book, ledger, 2002, 6).rows}
    for code, want in (('6', '2000.00'), ('24', '500.00'), ('8', '300.00'),
                       ('23', '400.00'), ('7', '150.00'),
                       ('17', '2450.00'), ('38', '900.00'), ('39', '1550.00')):
        if rows.get(code) != Decimal(want):
            errs.append('A198 行%s = %s ≠ %s' % (code, rows.get(code), want))
    if '6' not in rows:
        errs.append('A198 1999 版应有"拆入资金收到的现金"行')
    return errs


def check_a197(book: Book) -> list[str]:
    """A197 地方教育附加 2011 年前: 基准 0% + 省级政策(1%/2%/未开征), 2010-11-07 起全国 2%。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    cases = (
        ('330000', date(2006, 6, 30), 0.0),      # 浙江 2006-07-01 才开征
        ('330000', date(2006, 7, 1), 0.02),      # 全国唯二的 2%
        ('320000', date(2006, 2, 1), 0.01),      # 江苏 1%
        ('110000', date(2008, 1, 1), 0.0),       # 北京 2011 年才开征
        ('650000', date(2010, 7, 1), 0.0),       # 新疆 2010-08-01 才开征
        ('650000', date(2010, 9, 30), 0.01),
        ('310000', date(2008, 1, 1), 0.0),       # 上海 2011 年前无此费目
        ('310000', date(2011, 6, 30), 0.02),     # 全国统一
        ('440000', date(2009, 1, 1), 0.0),
        ('420000', date(2008, 6, 1), 0.0),        # 湖北 2008-06-02 才开征
        ('420000', date(2008, 6, 2), 0.015),      # 湖北 1.5%, 不是 1% 也不是 2%
        ('360000', date(2010, 6, 30), 0.0),       # 江西 2010 年才开征
        ('360000', date(2010, 7, 1), 0.02),
        ('XJBT', date(2008, 1, 1), 0.01),         # 兵团 1%
        ('XJBT', date(2011, 1, 1), 0.02),         # 全国统一后随 2%
    )
    for region, day, want in cases:
        got = book.tax(day, 'surtax_local_edu', region).rate
        if abs(got - want) > 1e-9:
            errs.append('A197 %s %s 地方教育附加率 %s ≠ %s' % (region, day, got, want))
    if book.tax(date(2000, 1, 1), 'surtax_local_edu', '110000').rate != 0.0:
        errs.append('A197 2006 年前北京应按 0(2011 年才开征)')
    if not any(t.id == 'surtax_local_edu_pre2006' for t in book.taxes):
        errs.append('A197 缺少 surtax_local_edu_pre2006 基准行')
    # 表里没列到的省份: 按 2% 上限兜底, 且必须标成未核实 + 说明是合规占位
    fallback = book.tax(date(2007, 6, 30), 'surtax_local_edu', '120000')
    if abs(fallback.rate - 0.02) > 1e-9:
        errs.append('A197 未列省份天津 2007 应按 2%% 上限兜底, 实为 %s' % fallback.rate)
    if fallback.base.verified:
        errs.append('A197 上限兜底行不能标 verified=true')
    if '上限' not in fallback.base.note and '兜底' not in fallback.base.note:
        errs.append('A197 上限兜底行的 note 没写明合规口径: %s' % fallback.base.note[:30])
    national = book.tax(date(2020, 6, 30), 'surtax_local_edu', '120000')
    if abs(national.rate - 0.02) > 1e-9 or not national.base.verified:
        errs.append('A197 2011 起未列省份应走全国统一的 2%%(已核实)')
    return errs


def check_a196(book: Book) -> list[str]:
    """A196 证券会证 01 附表 2 所有者权益增减变动表: 各段年初+增加-减少=年末, 未分配三段自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_equity_change

    errs = []
    ledger = Ledger()
    ledger.org = 'A196'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('1000.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2002, 6, 20), memo='收入',
                        lines=(Line('1002', Decimal(800)), Line('4101', Decimal(-800)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2002, 12, 31), memo='提取',
                        lines=(Line('3151', Decimal(80), aux=('权益变动=提取法定盈余公积',)),
                               Line('3131', Decimal(-80), aux=('权益变动=从净利润中提取数',)))))
    table = zhengquan_equity_change(book, ledger, 2002)
    rows = {vals[1]: vals[2] for _key, vals in table.rows if vals[1]}
    for code, want in (('2', '2000.00'), ('15', '2000.00'), ('53', '80.00'),
                       ('54', '80.00'), ('68', '80.00'), ('83', '800.00')):
        if rows.get(code) != Decimal(want):
            errs.append('A196 行%s = %s ≠ %s' % (code, rows.get(code), want))
    if rows.get('85') != rows.get('82', Decimal(0)) + rows.get('83', Decimal(0)) - rows.get('84', Decimal(0)):
        errs.append('A196 年末未分配 ≠ 年初 + 净利润 - 利润分配')
    for open_no, add_no, less_no, close_no in (('1', '2', '10', '15'), ('16', '17', '40', '45'),
                                               ('46', '47', '49', '51'), ('52', '53', '63', '68')):
        if rows.get(open_no, 0) + rows.get(add_no, 0) - rows.get(less_no, 0) != rows.get(close_no):
            errs.append('A196 段 %s 不勾稽: %s + %s - %s ≠ %s'
                        % (open_no, rows.get(open_no), rows.get(add_no),
                           rows.get(less_no), rows.get(close_no)))
    return errs


def check_a195(book: Book) -> list[str]:
    """A195 证券会证 01 附表 3 受托投资管理业务表: 受托资产按用途拆, 不进资产负债表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_trust_account

    errs = []
    ledger = Ledger()
    ledger.org = 'A195'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    ledger.post(Voucher(no='A', doc_id='A', date=date(2002, 5, 1), memo='受托',
                        lines=(Line('1251', Decimal(8000), aux=('受托投资=银行',)),
                               Line('1251', Decimal(2000), aux=('受托投资=备付金',)),
                               Line('2241', Decimal(-10000)))))
    rows = {vals[1]: vals for _key, vals in
            zhengquan_trust_account(book, ledger, date(2002, 6, 30)).rows}
    for code, want in (('1', '8000.00'), ('2', '2000.00'), ('5', '10000.00'),
                       ('6', '10000.00'), ('7', '10000.00')):
        if rows[code][3] != Decimal(want):
            errs.append('A195 行%s 期末数 = %s ≠ %s' % (code, rows[code][3], want))
    total = sum((rows[c][3] for c in ('1', '2', '3', '4')), Decimal('0.00'))
    if rows['5'][3] != total:
        errs.append('A195 受托资产总计 ≠ 四行之和')
    # 受托投资不并入资产负债表: 1251/2241 在会证 01 里挂"其他", 但受托业务本身应单独看
    if rows['6'][3] != rows['5'][3]:
        errs.append('A195 受托资金与受托资产总计不配比: %s / %s' % (rows['6'][3], rows['5'][3]))
    return errs


def check_a194(book: Book) -> list[str]:
    """A194 证券分部报表(会证 02 附表 2/3): 按业务分部/地区分部出 10 行, 五组列各有本年/上年。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_segment

    errs = []
    ledger = Ledger()
    ledger.org = 'A194'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '1000'), ('4101', '-1000')), ('业务分部=经纪', '地区分部=华东')),
             ('B', (('4602', '200'), ('1002', '-200')), ('业务分部=经纪', '地区分部=华东')),
             ('C', (('1002', '500'), ('4102', '-500')), ('业务分部=自营', '地区分部=华南')),
             ('D', (('1002', '300'), ('4301', '-300')), ('业务分部=自营', '地区分部=华南')),
             ('E', (('1002', '4000'), ('3101', '-4000')), ('业务分部=经纪', '地区分部=华东')))
    for no, lines, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='分部',
                            lines=tuple(Line(code, Decimal(amount), aux=aux) for code, amount in lines)))
    table = zhengquan_segment(book, ledger, 2002, 6)
    if len(table.rows) != 10 or len(table.columns) != 13:
        errs.append('A194 附表 2 应为 10 行 × 13 列, 实为 %d × %d' % (len(table.rows), len(table.columns)))
    cells = {vals[0]: dict(zip(table.columns, vals)) for _key, vals in table.rows}
    for row, col, want in (('一、营业收入合计', '经纪本年', '1000.00'),
                           ('一、营业收入合计', '合计本年', '1500.00'),
                           ('二、营业支出合计', '经纪本年', '200.00'),
                           ('三、投资收益合计', '自营本年', '300.00'),
                           ('四、营业利润合计', '经纪本年', '800.00'),
                           ('四、营业利润合计', '合计本年', '1600.00'),
                           ('五、资产总额', '经纪本年', '4800.00')):
        if cells[row][col] != Decimal(want):
            errs.append('A194 %s/%s = %s ≠ %s' % (row, col, cells[row][col], want))
    by_region = zhengquan_segment(book, ledger, 2002, 6, dim='地区分部')
    region = {vals[0]: dict(zip(by_region.columns, vals)) for _key, vals in by_region.rows}
    if region['一、营业收入合计']['华东本年'] != Decimal('1000.00'):
        errs.append('A194 附表 3 华东收入 = %s' % region['一、营业收入合计']['华东本年'])
    return errs


def check_a193(book: Book) -> list[str]:
    """A193 证券会证 02 附表 1 利润分配表: 净利润→可供分配→可供投资者→未分配, 明细靠标签。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_profit_distribution

    errs = []
    ledger = Ledger()
    ledger.org = 'A193'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    ledger.post(Voucher(no='I', doc_id='I', date=date(2002, 6, 20), memo='收入',
                        lines=(Line('1002', Decimal(1000)), Line('4101', Decimal(-1000)))))
    ledger.post(Voucher(no='E', doc_id='E', date=date(2002, 6, 21), memo='费用',
                        lines=(Line('4602', Decimal(200)), Line('1002', Decimal(-200)))))
    ledger.post(Voucher(no='T', doc_id='T', date=date(2002, 12, 31), memo='提取',
                        lines=(Line('3151', Decimal(80), aux=('利润分配=提取法定盈余公积',)),
                               Line('3131', Decimal(-80)))))
    rows = {vals[1]: vals[2] for _key, vals in
            zhengquan_profit_distribution(book, ledger, 2002).rows}
    for code, want in (('1', '800.00'), ('7', '800.00'), ('9', '80.00'),
                       ('16', '720.00'), ('25', '720.00')):
        if rows[code] != Decimal(want):
            errs.append('A193 行%s = %s ≠ %s' % (code, rows[code], want))
    if rows['7'] != rows['1'] + rows['2'] + rows['3'] + rows['4']:
        errs.append('A193 可供分配利润 ≠ 净利润 + 年初 + 转入')
    return errs


def check_a192(book: Book) -> list[str]:
    """A192 证券会证 01 附表 1 资产减值准备明细表: 增加/转回按对方科目拆, 年末=年初+增加-减少。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_impairment

    errs = []
    ledger = Ledger()
    ledger.org = 'A192'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    posts = (('P', (('4601', '300'), ('1202', '-300'))),      # 自营证券计提
             ('Q', (('4601', '400'), ('1231', '-400'))),      # 坏账计提
             ('R', (('1231', '200'), ('4601', '-200'))))      # 坏账转回
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='减值',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[1]: vals for _key, vals in zhengquan_impairment(book, ledger, 2002, 6).rows}
    for code, want in (('1', ('0.00', '400.00', '200.00', '0.00', '200.00', '200.00')),
                       ('2', ('0.00', '300.00', '0.00', '0.00', '0.00', '300.00')),
                       ('13', ('0.00', '700.00', '200.00', '0.00', '200.00', '500.00'))):
        got = tuple(str(x) for x in rows[code][2:])
        if got != want:
            errs.append('A192 行%s = %s ≠ %s' % (code, got, want))
    return errs


def check_a191(book: Book) -> list[str]:
    """A191 证券会证 03 现金流量表(2004 版): 直接法按对方科目归行, 三段小计与现金净增加额自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import zhengquan_cashflow

    errs = []
    ledger = Ledger()
    ledger.org = 'A191'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '5000'), ('1201', '-4500'), ('4301', '-500'))),
             ('B', (('1201', '3000'), ('1002', '-3000'))),
             ('C', (('1002', '1000'), ('4101', '-1000'))),
             ('D', (('2121', '800'), ('1002', '-800'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    rows = {vals[1]: vals[2] for _key, vals in zhengquan_cashflow(book, ledger, 2002, 6).rows}
    for code, want in (('1', '5000.00'), ('5', '1000.00'), ('18', '3000.00'), ('29', '800.00'),
                       ('17', '6000.00'), ('38', '3800.00'), ('39', '2200.00'),
                       ('63', '1000.00'), ('69', '1000.00'), ('83', '1000.00'),
                       ('85', '3200.00')):
        if rows[code] != Decimal(want):
            errs.append('A191 行%s = %s ≠ %s' % (code, rows[code], want))
    if rows['85'] != rows['39'] + rows['60'] + rows['83'] + rows['84']:
        errs.append('A191 现金净增加额 ≠ 三段净额之和')
    return errs


def check_a190(book: Book) -> list[str]:
    """A190 电信分部报表(会企 02 附表 2/3): 按通信网/子公司出 10 行, 期间费用按成本占比分摊。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import dianxin_segment

    errs = []
    ledger = Ledger()
    ledger.org = 'A190'
    ledger.industry = '邮电'
    open_books(book, ledger, date(2004, 1, 1), Decimal('0.00'))
    posts = (('A', '5101', '-1000', ('通信网=固定本地电话网', '分部=对外', '子公司=甲')),
             ('B', '5101', '-200', ('通信网=固定本地电话网', '分部=分部间', '子公司=甲')),
             ('C', '5101', '-800', ('通信网=移动通信网', '分部=对外', '子公司=乙')),
             ('D', '5401', '400', ('通信网=固定本地电话网', '子公司=甲')),
             ('E', '5401', '300', ('通信网=移动通信网', '子公司=乙')),
             ('F', '5502', '70', ()),
             ('G', '1002', '5000', ('通信网=固定本地电话网', '子公司=甲')),
             ('H', '2101', '-2000', ('通信网=固定本地电话网', '子公司=甲')))
    for no, code, amount, aux in posts:
        counter = Line('1002', -Decimal(amount)) if code != '1002' else Line('3101', -Decimal(amount))
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 6, 20), memo='电信分部',
                            lines=(Line(code, Decimal(amount), aux=aux), counter)))
    table = dianxin_segment(book, ledger, 2004, 6)
    if len(table.rows) != 10 or len(table.columns) != 11:
        errs.append('A190 附表 2 应为 10 行 × 11 列, 实为 %d × %d' % (len(table.rows), len(table.columns)))
    cells = {vals[0]: dict(zip(table.columns, vals)) for _key, vals in table.rows}
    checks = (('一、营业收入合计', '固定本地电话网本年', '1200.00'),
              ('一、营业收入合计', '移动通信网本年', '800.00'),
              ('其中：对外营业收入', '固定本地电话网本年', '1000.00'),
              ('分部间营业收入', '固定本地电话网本年', '200.00'),
              ('二、销售成本合计', '固定本地电话网本年', '400.00'),
              ('三、期间费用合计', '固定本地电话网本年', '40.00'),
              ('三、期间费用合计', '移动通信网本年', '30.00'),
              ('四、营业利润合计', '合计本年', '1230.00'),
              ('五、资产总额', '固定本地电话网本年', '5000.00'),
              ('六、负债总额', '固定本地电话网本年', '2000.00'),
              ('一、营业收入合计', '合计本年', '2000.00'))
    for row, col, want in checks:
        got = cells[row][col]
        if got != Decimal(want):
            errs.append('A190 %s/%s = %s ≠ %s' % (row, col, got, want))
    by_sub = dianxin_segment(book, ledger, 2004, 6, dim='子公司')
    if len(by_sub.columns) != 11:
        errs.append('A190 附表 3(两个子公司) 应为 11 列(2×2 + 抵消/未分配/合计 各2), 实为 %d'
                    % len(by_sub.columns))
    sub_cells = {vals[0]: dict(zip(by_sub.columns, vals)) for _key, vals in by_sub.rows}
    if sub_cells['一、营业收入合计']['甲本年'] != Decimal('1200.00'):
        errs.append('A190 附表 3 甲本年收入 = %s' % sub_cells['一、营业收入合计']['甲本年'])
    return errs


def check_a189(book: Book) -> list[str]:
    """A189 保险公司 2023 格式: 会保险 01/02 命中, 新旧准则科目的取数对, 报表平衡, 表样行齐全。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(2024, 6, 30)
    if _format_of(book, day, 'non_listed', '', 'cas', '保险').get('id') != 'fmt_2023_insurance':
        errs.append('A189 2024 年未命中 fmt_2023_insurance')
    ledger = Ledger()
    ledger.org = 'A189'
    ledger.industry = '保险'
    open_books(book, ledger, date(2024, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '100000'), ('6031', '-100000'))),
             ('B', (('6511', '40000'), ('1002', '-40000'))),
             ('C', (('1002', '30000'), ('2601', '-30000'))),
             ('D', (('1541', '5000'), ('1002', '-5000'))),
             ('E', (('1614', '8000'), ('1002', '-8000'))),
             ('F', (('1002', '2000'), ('2612', '-2000'))),
             ('G', (('1618', '2000'), ('1002', '-2000'))),
             ('H', (('1002', '3000'), ('2614', '-3000'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2024, 6, 20), memo='保险业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    income = income_statement(book, ledger, 2024, 6)
    profit = {r.label: r.amount for r in income.sections[1][1]}
    net = {t.label: t.amount for t in income.totals}
    close_month(book, ledger, 2024, 6)
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, amount in (('保险服务收入', '100000.00'), ('保险服务费用', '40000.00'),
                          ('存出资本保证金', '5000.00'), ('保险合同资产', '10000.00'),
                          ('保险合同负债', '35000.00')):
        got = profit.get(label) if label in profit else rows.get(label)
        if got != Decimal(amount):
            errs.append('A189 %s = %s ≠ %s' % (label, got, amount))
    if net.get('净利润(本期)') != Decimal('60000.00'):
        errs.append('A189 净利润 = %s ≠ 60000' % net.get('净利润(本期)'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A189 会保险 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    # 报表只列有金额的行, 空行不会出现; 表样完整性改为核对映射文件本身
    import yaml as _yaml

    from .reports import REPORT_DIR

    mapping = _yaml.safe_load((REPORT_DIR / 'balance_2023_insurance.yaml').read_text(encoding='utf-8'))
    labels = {row['label'] for section in ('assets', 'liabilities', 'equity')
              for row in mapping.get(section) or []}
    for label in ('保险合同资产', '分出再保险合同资产', '分出再保险合同负债', '保险合同负债'):
        if label not in labels:
            errs.append('A189 映射里缺表样行: %s' % label)
    return errs


def check_a188(book: Book) -> list[str]:
    """A188 生成器解冻: body.yaml 必须能由 sub_categories.yaml 回填二级/三级类别, 两边不漂移。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import yaml as _yaml

    errs = []
    body_path = book.root / 'coa' / 'body.yaml'
    levels_path = book.root / 'coa' / 'sub_categories.yaml'
    body = _yaml.safe_load(body_path.read_text(encoding='utf-8')) or {}
    levels = _yaml.safe_load(levels_path.read_text(encoding='utf-8')) or {}

    # 第二层键是科目名称(身份), 不再要求是编码; 大类兜底节点(其他)不算科目
    items = [(key, item) for node in body.values() for key, item in node.items()
             if isinstance(item, dict) and 'map' in item and not item.get('is_default')]
    if len(items) != 444:
        errs.append('A188 本体应为 444 条(259 基础 + 179 个 1993 独有 + 应付利润 + 5 个保险组合层面), 实为 %d' % len(items))
    empty = []
    for key, item in items:
        got = [item.get('sub_category') or '', item.get('tertiary') or '']
        if not any(got):
            empty.append(item['name'])          # 生成器会同时写进 coa_body_levels_pending.yaml
            continue
        want = levels.get(item['name'])
        if want is None:
            errs.append('A188 sub_categories.yaml 缺科目 %s %s' % (key, item['name']))
            continue
        if got != [str(x) for x in want]:
            errs.append('A188 %s %s 的二级/三级与 sub_categories.yaml 不一致: %s vs %s'
                        % (key, item['name'], got, want))
    if empty:
        errs.append('A188 %d 条科目没有二级/三级类别(见 coa_body_levels_pending.yaml): %s'
                    % (len(empty), sorted(empty)[:5]))
    return errs


def check_a187(book: Book) -> list[str]:
    """A187 电信会企 02 附表 4/5: 按通信网+收入项/费用项取数, 未打标签的不进附表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import open_books
    from .reports import dianxin_02_4, dianxin_02_5

    errs = []
    ledger = Ledger()
    ledger.org = 'A187'
    ledger.industry = '邮电'
    open_books(book, ledger, date(2004, 1, 1), Decimal('0.00'))
    posts = (('A', '5101', '-12000', ('通信网=固定本地电话网', '收入项=本地电话业务收入')),
             ('B', '5101', '-3000', ('通信网=固定本地电话网', '收入项=装移机收入')),
             ('C', '5101', '-8000', ('通信网=移动通信网', '收入项=月租费收入')),
             ('D', '5101', '-5000', ('收入项=未标签收入',)),
             ('E', '5401', '4000', ('通信网=固定本地电话网', '费用项=工资')),
             ('F', '5401', '1000', ('通信网=固定本地电话网', '费用项=折旧费')),
             ('G', '5401', '2500', ('通信网=移动通信网', '费用项=工资')))
    for no, code, amount, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2004, 6, 20), memo='电信业务',
                            lines=(Line(code, Decimal(amount), aux=aux),
                                   Line('1002', -Decimal(amount)))))
    table = dianxin_02_4(book, ledger, 2004, 6)
    if len(table.rows) != 54:
        errs.append('A187 附表 4 应有 54 行(行次 1–54, 合计 + 七段 + 明细), 实为 %d' % len(table.rows))
    rows = {v[1]: v for _key, v in table.rows}
    for line_no, amount in (('1', '23000.00'), ('2', '15000.00'), ('3', '12000.00'),
                            ('10', '0.00'), ('27', '8000.00')):
        if rows[line_no][2] != Decimal(amount):
            errs.append('A187 附表4 行%s = %s ≠ %s' % (line_no, rows[line_no][2], amount))
    cost = dianxin_02_5(book, ledger, 2004, 6)
    first = cost.rows[0][1]
    if first[15] != Decimal('7500.00'):
        errs.append('A187 附表5 合计本期 = %s ≠ 7500' % first[15])
    if first[1] != Decimal('5000.00'):
        errs.append('A187 附表5 固定本地电话网本期 = %s ≠ 5000' % first[1])
    return errs


def check_a186(book: Book) -> list[str]:
    """A186 铁路 2004 报表披露: 会企 01 增列 8 个项目, 取自 1453/3102/1902/2185/2178/2332/2236。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet

    errs = []
    day = date(2005, 6, 30)
    if _format_of(book, day, 'non_listed', '', 'cas', '铁路').get('id') != 'fmt_2004_tielu':
        errs.append('A186 2005 年未命中 fmt_2004_tielu')
    ledger = Ledger()
    ledger.org = 'A186'
    ledger.industry = '铁路'
    open_books(book, ledger, date(2005, 1, 1), Decimal('0.00'))
    posts = (('A', (('1453', '10000'), ('1002', '-10000'))),
             ('B', (('1002', '5000'), ('3102', '-5000'))),
             ('C', (('1902', '3000'), ('1002', '-3000'))),
             ('D', (('1002', '2000'), ('2185', '-2000'))),
             ('E', (('1002', '700'), ('2178', '-700'))),
             ('F', (('1002', '400'), ('2332', '-400'))),
             ('G', (('1002', '900'), ('2236', '-900'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2005, 6, 20), memo='铁路业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    close_month(book, ledger, 2005, 6)
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    checks = (('拨付所属投资', '10000.00'), ('上级拨入投资', '5000.00'),
              ('其中：特准储备物资', '3000.00'), ('其中：运输进款结算', '2000.00'),
              ('其中：应交铁路建设基金', '700.00'), ('其中：特准储备资金', '400.00'),
              ('其中：内部往来', '900.00'))
    for label, amount in checks:
        if rows.get(label) != Decimal(amount):
            errs.append('A186 %s = %s ≠ %s' % (label, rows.get(label), amount))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A186 会企 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    return errs


def check_a185(book: Book) -> list[str]:
    """A185 教育费附加费率沿革: 1%(1986-07-01) → 2%(1990-08-01) → 3%(2005-10-01), 边界日各取对侧。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    errs = []
    cases = ((date(1988, 1, 1), 0.01), (date(1990, 7, 31), 0.01), (date(1990, 8, 1), 0.02),
             (date(2005, 9, 30), 0.02), (date(2005, 10, 1), 0.03), (date(2020, 1, 1), 0.03))
    for day, want in cases:
        got = book.tax(day, 'surtax_edu').rate
        if abs(got - want) > 1e-9:
            errs.append('A185 %s 教育费附加率 %s ≠ %s' % (day, got, want))
    if '60' not in book.tax(date(1995, 1, 1), 'surtax_edu').base.source:
        errs.append('A185 1990 年那档应注明国务院令第 60 号')
    if '448' not in book.tax(date(2010, 1, 1), 'surtax_edu').base.source:
        errs.append('A185 2005 年那档应注明国务院令第 448 号')
    return errs


def check_a184(book: Book) -> list[str]:
    """A184 保险中介 2004 办法: 只增设 1905, 会企 01/02 增列存出营业保证金与四类佣金收入。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(2005, 6, 30)
    regime = next((r for r in book.regimes if r.id == 'baoxian_zhongjie_2004'), None)
    if regime is None:
        return ['A184 缺少制度 baoxian_zhongjie_2004']
    if regime.industry != '保险中介':
        errs.append('A184 行业标注为 %s' % regime.industry)
    if len(book.coa_of('baoxian_zhongjie_2004')) != 86:
        errs.append('A184 科目数应为 85 + 1')
    if _format_of(book, day, 'non_listed', '', 'cas', '保险中介').get('id') != 'fmt_2004_baoxian_zhongjie':
        errs.append('A184 2005 年未命中 fmt_2004_baoxian_zhongjie')

    ledger = Ledger()
    ledger.org = 'A184'
    ledger.industry = '保险中介'
    open_books(book, ledger, date(2005, 1, 1), Decimal('0.00'))
    posts = (('A', (('1905', '5000'), ('1002', '-5000')), ()),
             ('B', (('1131', '10000'), ('5101', '-10000')), ('收入项=代理佣金收入',)),
             ('C', (('5501', '1000'), ('1002', '-1000')), ()))
    for no, lines, aux in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2005, 6, 20), memo='保险中介业务',
                            lines=tuple(Line(code, Decimal(amount), aux=aux) for code, amount in lines)))
    profit = {r.label: r.amount for r in income_statement(book, ledger, 2005, 6).sections[1][1]}
    close_month(book, ledger, 2005, 6)
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, amount, got in (('主营业务收入', '10000.00', profit.get('主营业务收入')),
                               ('其中：代理佣金收入', '10000.00', profit.get('其中：代理佣金收入')),
                               ('存出营业保证金', '5000.00', rows.get('存出营业保证金'))):
        if got != Decimal(amount):
            errs.append('A184 %s = %s ≠ %s' % (label, got, amount))
    net = {t.label: t.amount for t in income_statement(book, ledger, 2005, 6).totals}
    if net.get('净利润(本期)') != Decimal('9000.00'):
        errs.append('A184 净利润 = %s ≠ 9000' % net.get('净利润(本期)'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A184 会企 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    return errs


def check_a183(book: Book) -> list[str]:
    """A183 证券 2019 起用会金融 01/02(财会〔2018〕36 号): 格式命中、只保留通用与证券公司项目、报表平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    day = date(2020, 6, 30)
    fmt = _format_of(book, day, 'non_listed', '', 'cas', '证券')
    if fmt.get('id') != 'fmt_2018_zhengquan':
        errs.append('A183 证券 2020 年取到的格式是 %s' % fmt.get('id'))
    ledger = Ledger()
    ledger.org = 'A183'
    ledger.industry = '证券'
    open_books(book, ledger, date(2020, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '100000'), ('2311', '-100000'))),
             ('B', (('1021', '40000'), ('1002', '-40000'))),
             ('C', (('1101', '50000'), ('1002', '-50000'))),
             ('D', (('1002', '3000'), ('6021', '-3000'))),
             ('E', (('6602', '800'), ('1002', '-800'))),
             ('F', (('6702', '200'), ('1231', '-200'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2020, 6, 20), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    profit = {r.label: r.amount for r in income_statement(book, ledger, 2020, 6).sections[1][1]}
    close_month(book, ledger, 2020, 6)
    sheet = balance_sheet(book, ledger, day)
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, amount, got in (('手续费及佣金收入', '3000.00', profit.get('手续费及佣金收入')),
                               ('业务及管理费', '800.00', profit.get('业务及管理费')),
                               ('信用减值损失', '200.00', profit.get('信用减值损失')),
                               ('结算备付金', '40000.00', rows.get('结算备付金')),
                               ('代理买卖证券款', '100000.00', rows.get('代理买卖证券款'))):
        if got != Decimal(amount):
            errs.append('A183 %s = %s ≠ %s' % (label, got, amount))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A183 会金融 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    # 角标规则: 保险(2)/银行(3)专用行不能混进证券公司版
    for label in ('退保金', '吸收存款', '向中央银行借款', '现金及存放中央银行款项'):
        if label in rows or label in profit:
            errs.append('A183 证券公司版混进了非证券专用行: %s' % label)
    return errs


def check_a182(book: Book) -> list[str]:
    """A182 证券两套制度: 科目数与区间、会证 01/02 格式命中、报表能出数且资产负债平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger, Line, Voucher
    from .period import close_month, open_books
    from .reports import _format_of, balance_sheet, income_statement

    errs = []
    want = {'zhengquan_2000': (72, date(2000, 1, 1), date(2003, 12, 31), 'fmt_2000_zhengquan'),
            'zhengquan_2004': (83, date(2004, 1, 1), date(2015, 2, 15), 'fmt_2004_zhengquan')}
    for rid, (count, start, end, fmt_id) in want.items():
        regime = next((r for r in book.regimes if r.id == rid), None)
        if regime is None:
            errs.append('A182 缺少制度 %s' % rid)
            continue
        if regime.industry != '证券':
            errs.append('A182 %s 行业标注为 %s, 应为 证券' % (rid, regime.industry))
        if (regime.span.start, regime.span.end) != (start, end):
            errs.append('A182 %s 区间 %s~%s, 应为 %s~%s'
                        % (rid, regime.span.start, regime.span.end, start, end))
        if len(book.coa_of(rid)) != count:
            errs.append('A182 %s 科目数 %d, 应为 %d' % (rid, len(book.coa_of(rid)), count))
        got = _format_of(book, start, 'non_listed', '', 'cas', '证券').get('id')
        if got != fmt_id:
            errs.append('A182 %s 取到的报表格式是 %s, 应为 %s' % (rid, got, fmt_id))

    # 2000 版: 备抵并净额(1202→自营证券净额, 1112→应收款项净额), 代买卖证券款在负债侧
    ledger = Ledger()
    ledger.org = 'A182'
    ledger.industry = '证券'
    open_books(book, ledger, date(2002, 1, 1), Decimal('0.00'))
    posts = (('A', (('1002', '100000'), ('2201', '-100000'))),
             ('B', (('1201', '50000'), ('1002', '-50000'))),
             ('C', (('4601', '5000'), ('1202', '-5000'))),
             ('D', (('1111', '10000'), ('1002', '-10000'))),
             ('E', (('4601', '800'), ('1112', '-800'))),
             ('F', (('1002', '2000'), ('4101', '-2000'))),
             ('G', (('4602', '500'), ('1002', '-500'))))
    for no, lines in posts:
        ledger.post(Voucher(no=no, doc_id=no, date=date(2002, 6, 20), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    profit = {r.label: r.amount for r in income_statement(book, ledger, 2002, 6).sections[1][1]}
    close_month(book, ledger, 2002, 6)
    sheet = balance_sheet(book, ledger, date(2002, 6, 30))
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    for label, amount, got in (('手续费收入', '2000.00', profit.get('手续费收入')),
                               ('自营证券跌价损失', '5800.00', profit.get('自营证券跌价损失')),
                               ('自营证券净额', '45000.00', rows.get('自营证券净额')),
                               ('应收款项净额', '9200.00', rows.get('应收款项净额')),
                               ('代买卖证券款', '100000.00', rows.get('代买卖证券款'))):
        if got != Decimal(amount):
            errs.append('A182 2000 版%s = %s ≠ %s' % (label, got, amount))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A182 2000 版会证 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))

    # 2004 版: 抵债资产带减值准备, 实收资本科目名为"实收资本或股本"也要能建账
    ledger = Ledger()
    ledger.org = 'A182B'
    ledger.industry = '证券'
    open_books(book, ledger, date(2010, 1, 1), Decimal('0.00'))
    for no, lines in (('A', (('1002', '70000'), ('2201', '-70000'))),
                      ('B', (('1911', '30000'), ('1002', '-30000'))),
                      ('C', (('4711', '2000'), ('1921', '-2000')))):
        ledger.post(Voucher(no=no, doc_id=no, date=date(2010, 3, 1), memo='证券业务',
                            lines=tuple(Line(code, Decimal(amount)) for code, amount in lines)))
    close_month(book, ledger, 2010, 3)
    sheet = balance_sheet(book, ledger, date(2010, 12, 31))
    rows = {r.label: r.amount for _name, section in sheet.sections for r in section}
    totals = {r.label: r.amount for r in sheet.totals}
    if rows.get('抵债资产') != Decimal('28000.00'):
        errs.append('A182 2004 版抵债资产 = %s ≠ 28000' % rows.get('抵债资产'))
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A182 2004 版会证 01 不平: %s / %s'
                    % (totals['资产合计'], totals['负债和所有者权益合计']))
    return errs


def check_a180(book: Book) -> list[str]:
    """A180 按名称/关键字找科目: 编码可以撞, 名称不会。

    两个例子: ①库存现金能按旧名"现金"、英文"cash"检索到; ②5403 在民航是
    "民航基础设施建设基金", 在电信是"共同费用"——同一编码两个意思, 只能按制度+名称区分。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from datetime import date as _date

    from .contracts import find_by_name

    errs = []
    day = _date(2026, 1, 1)
    for text, code in (('库存现金', '1001'), ('现金', '1001'), ('cash', '1001'),
                       ('合同资产', '1462'), ('OCI', '4004')):
        hits = book.find(day, text)
        if [a.code for a in hits] != [code]:
            errs.append('A180 按"%s"检索得到 %s, 应为 %s'
                        % (text, [a.code for a in hits], code))

    minhang = book.coa_of('minhang_2003')
    dianxin = book.coa_of('dianxin_2003')
    hit_m = find_by_name(minhang, '5403', _date(2004, 6, 1))
    hit_d = find_by_name(dianxin, '5403', _date(2004, 6, 1))
    if [a.name for a in hit_m] != ['民航基础设施建设基金']:
        errs.append('A180 民航 5403 检索得到 %s' % [a.name for a in hit_m])
    if [a.name for a in hit_d] != ['共同费用']:
        errs.append('A180 电信 5403 检索得到 %s' % [a.name for a in hit_d])
    if hit_m and hit_d and hit_m[0].code == hit_d[0].code and hit_m[0].name == hit_d[0].name:
        errs.append('A180 两套制度的 5403 不该是同一个科目')
    return errs


def check_a179(book: Book) -> list[str]:
    """A179 规则里的科目引用必须在同期的科目表里存在。

    规则文件按 era 写着 role → 编码; 科目一旦换号或改名(1124 那类), 规则会静默指空。
    这里按每个 era 的起始日核对编码, 缺一个就报出来 —— 让换号必须同步改规则。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import yaml

    from .asof import as_date
    from .rules import RULES_DIR

    errs = []
    for path in sorted(RULES_DIR.glob('*.yaml')):
        raw = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        for i, era in enumerate(raw.get('eras') or ()):
            accounts = era.get('accounts') or {}
            day = as_date((era.get('effective') or {}).get('from'))
            if day is None or not accounts:
                continue
            present = {a.code for a in book.coa(day)}
            for role, code in sorted(accounts.items()):
                if str(code) not in present:
                    errs.append('A179 %s 第%d段 %s=%s 在 %s 的科目表里不存在'
                                % (path.name, i + 1, role, code, day))
    return errs


def check_a178(book: Book) -> list[str]:
    """A178 科目身份层: 编码是别名, `key` 才是身份。

    造一个"1001 库存现金 → 2027 起改叫 cash"的例子: 换号前后都解析到同一个 key,
    出表时按当期取对应编码; 两个科目同时占用一个编码则直接报错, 不允许猜。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .asof import ContractError, Span
    from .contracts import Account, AccountAlias, _check_alias_collisions, code_for, resolve_key

    def card(code, name, key, category='资产', direction='借', aliases=()):
        """造一个科目契约: 1993-07-01 起生效, 出处标为 A178 造数。

        :param code: 科目编码
        :param name: 科目名称
        :param key: 跨语言语义键
        :param category: 类别
        :param direction: 余额方向
        :param aliases: 别名
        :return: Account
        """
        return Account(code=code, name=name, category=category, direction=direction,
                       source='A178 造数', span=Span(date(1993, 7, 1), None), key=key,
                       aliases=tuple(aliases))

    early, late = date(2010, 1, 1), date(2028, 1, 1)
    cash = card('1001', '库存现金', 'cash',
                aliases=(AccountAlias('cash', Span(date(2027, 1, 1), None), 'A178 造数'),))
    errs = []
    checks = (('旧编码解析到身份', resolve_key([cash], '1001', early), 'cash'),
              ('新编码解析到同一身份', resolve_key([cash], 'cash', late), 'cash'),
              ('旧期间出表用旧编码', code_for([cash], 'cash', early), '1001'),
              ('新期间出表用新编码', code_for([cash], 'cash', late), 'cash'))
    for label, got, want in checks:
        if got != want:
            errs.append('A178 %s: %s ≠ %s' % (label, got, want))
    try:
        resolve_key([cash], '1001', late)
    except ContractError:
        pass
    else:
        errs.append('A178 旧编码在新期间应当查不到')

    thief = card('1002', '银行存款', 'bank',
                 aliases=(AccountAlias('cash', Span(date(2027, 1, 1), None), 'A178 造数'),))
    try:
        _check_alias_collisions([cash, thief], 'A178')
    except ContractError:
        pass
    else:
        errs.append('A178 两个科目同时占用 cash 应当报错')
    return errs


def check_a177(book: Book) -> list[str]:
    """A177 不丧失控制权的部分处置: 权益性交易不确认损益, 差额调资本公积。

    造数: P 持 S 80%(投资 800), 2026-06-30 卖 10 个点得 200、对应成本 100, 仍控制 70%;
    S 当年赚 100, 处置日净资产 1100。合并口径应为:
    - 净利润 100(S 的利润), 归母 70 / 少数 30 —— 母公司那 100 处置收益不进损益;
    - 权益性交易差额 200 − 10%×1100 = 90 调资本公积;
    - 处置掉那 10 个点对应的留存 10(=10%×100) 补回, 留存 80;
    - 实收资本 800 + 资本公积 90 + 留存 80 = 970, 少数股东 330, 资产 1300。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span
    from .consolidation import Consolidation
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership, stake_cuts
    from .period import close_month, open_books
    from .statements import consolidated_balance_sheet, consolidated_income_statement

    errs = []
    start, cut, day = date(2020, 1, 1), date(2026, 6, 30), date(2026, 12, 31)
    sub = Ledger()
    sub.org = 'S'
    open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
    sub.post(Voucher(no='R', doc_id='R', date=date(2026, 6, 30), memo='收入',
                     lines=(Line('1002', Decimal('100.00')),
                            Line('6001', Decimal('-100.00')))))
    close_month(book, sub, 2026, 6)
    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('800.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资 S',
                        lines=(Line('1511', Decimal('800.00')),
                               Line('1002', Decimal('-800.00')))))
    parent.post(Voucher(no='D', doc_id='D', date=cut, memo='卖 10 个点',
                        lines=(Line('1002', Decimal('200.00')),
                               Line('1511', Decimal('-100.00')),
                               Line('6301', Decimal('-100.00'), '处置:S'))))
    close_month(book, parent, 2026, 6)
    edges = (Edge('P', 'S', Span(start, date(2026, 6, 29)), Decimal(80), Decimal(80),
                  method='book_value', investment=Decimal('800.00'),
                  disposal_proceeds=Decimal('200.00')),
             Edge('P', 'S', Span(cut, None), Decimal(70), Decimal(70),
                  method='book_value', investment=Decimal('700.00')))
    group = GroupOwnership('CUT', 'P', edges)
    spec = Consolidation(id='CUT', name='CUT', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    if len(stake_cuts(group, day)) != 1:
        errs.append('A177 持股下调没被识别出来')
    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', None, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    for label, amount in (('净利润(本年累计)', Decimal('100.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('70.00')),
                          ('少数股东损益(本年累计)', Decimal('30.00')),
                          ('处置损益调整(本年累计)', Decimal('-100.00'))):
        if it.get(label) != amount:
            errs.append('A177 合并利润表 %s = %s ≠ %s' % (label, it.get(label), amount))
    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       None, spec=spec, ownership=group)
    rows = {r.label: r.amount for name, section in sheet.sections
            if name == '所有者权益' for r in section}
    for label, amount in (('实收资本', Decimal('800.00')),
                          ('资本公积', Decimal('90.00')),
                          ('本年利润', Decimal('80.00')),
                          ('少数股东权益', Decimal('330.00'))):
        if rows.get(label) != amount:
            errs.append('A177 合并权益 %s = %s ≠ %s' % (label, rows.get(label), amount))
    totals = {r.label: r.amount for r in sheet.totals}
    if totals.get('资产合计') != Decimal('1300.00'):
        errs.append('A177 资产合计 = %s ≠ 1300' % totals.get('资产合计'))
    if totals.get('归属于母公司所有者权益合计') != Decimal('970.00'):
        errs.append('A177 归母权益 = %s ≠ 970' % totals.get('归属于母公司所有者权益合计'))
    return errs


def check_a176(book: Book) -> list[str]:
    """A176 期初余额的折算: 用**结转日**即期汇率, 不用建账当年的平均汇率。

    造数: 2020-01-01 期初带入利润分配 100 美元(当天 6.60), 2020 年又赚 100 美元
    (全年平均 (6.6 + 11×6.8)/12 = 6.783333), 2026 年末 7.0。
    利润分配应为 100×6.6 + 100×6.783333 = 1338.33, 而不是 200×6.783333 = 1356.67。
    顺带守住期初导入与建账并存: 两者原先都用 doc_id=OPENING, 第二笔会被当成重复票据拒收。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .fx import FxBook, FxRate
    from .ledger import Ledger, Line, Voucher
    from .opening import OpeningLine, import_opening
    from .period import close_month, close_year, open_books
    from .translation import translate_balances

    errs = []
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2019-12-31'}, 'A176'),
               rate=Decimal('6.50'), source='A176 造数'),
        FxRate(span=parse_span({'from': '2020-01-01', 'to': '2020-01-31'}, 'A176'),
               rate=Decimal('6.60'), source='A176 造数'),
        FxRate(span=parse_span({'from': '2020-02-01', 'to': '2020-12-31'}, 'A176'),
               rate=Decimal('6.80'), source='A176 造数'),
        FxRate(span=parse_span({'from': '2021-01-01'}, 'A176'),
               rate=Decimal('7.00'), source='A176 造数')]})
    ledger = Ledger()
    ledger.org = 'S'
    ledger.currency = 'USD'
    open_books(book, ledger, date(2020, 1, 1), Decimal('1000.00'), cash=Decimal('0.00'))
    import_opening(book, ledger, date(2020, 1, 1),
                   (OpeningLine('1002', Decimal('100.00')),
                    OpeningLine('4104', Decimal('-100.00'))))
    ledger.post(Voucher(no='R', doc_id='R', date=date(2020, 6, 30), memo='收入',
                        lines=(Line('1002', Decimal('100.00')),
                               Line('6001', Decimal('-100.00')))))
    close_month(book, ledger, 2020, 12)
    close_year(book, ledger, 2020)
    balances, residual = translate_balances(book, ledger, date(2026, 12, 31), fx, 'CNY')
    retained = -balances.get(('4104', ''), Decimal('0.00'))
    if retained != Decimal('1338.33'):
        errs.append('A176 利润分配折算 = %s ≠ 1338.33(期初按 6.6, 当年利润按 6.783333)'
                    % retained)
    reserve = -residual
    if reserve != Decimal('461.67'):
        errs.append('A176 折算差额 = %s ≠ 461.67(8400 − 6600 − 1338.33)' % reserve)
    return errs


def check_a175(book: Book) -> list[str]:
    """A175 CAS 19 第十三条: 未分配利润按各期平均汇率逐年累计, 不拿期末余额乘期末汇率。

    造数: 美元账套 2020 年初建账, 资本 1000(汇率 6.6)、2020 年赚 100(全年平均 6.6),
    2026 年末汇率 7.0。利润分配折算后应为 100×6.6 = 660, 而不是 100×7.0 = 700;
    差额由折算差额承接(贷方 440 = 7700 − 6600 − 660)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import parse_span
    from .fx import FxBook, FxRate
    from .ledger import Ledger, Line, Voucher
    from .period import close_month, close_year, open_books
    from .translation import translate_balances

    errs = []
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2019-12-31'}, 'A175'),
               rate=Decimal('6.50'), source='A175 造数'),
        FxRate(span=parse_span({'from': '2020-01-01', 'to': '2020-12-31'}, 'A175'),
               rate=Decimal('6.60'), source='A175 造数'),
        FxRate(span=parse_span({'from': '2021-01-01'}, 'A175'),
               rate=Decimal('7.00'), source='A175 造数')]})
    ledger = Ledger()
    ledger.org = 'S'
    ledger.currency = 'USD'
    open_books(book, ledger, date(2020, 1, 1), Decimal('1000.00'), cash=Decimal('0.00'))
    ledger.post(Voucher(no='R', doc_id='R', date=date(2020, 6, 30), memo='收入',
                        lines=(Line('1002', Decimal('100.00')),
                               Line('6001', Decimal('-100.00')))))
    close_month(book, ledger, 2020, 12)
    close_year(book, ledger, 2020)
    balances, residual = translate_balances(book, ledger, date(2026, 12, 31), fx, 'CNY')
    retained = -balances.get(('4104', ''), Decimal('0.00'))      # 余额表借方为正, 取贷方口径
    if retained != Decimal('660.00'):
        errs.append('A175 利润分配折算 = %s ≠ 660(100 × 2020 年平均汇率 6.6)'
                    % retained)
    reserve = -residual
    if reserve != Decimal('440.00'):
        errs.append('A175 折算差额 = %s ≠ 440(7700 − 6600 − 660)' % reserve)
    return errs


def check_a174(book: Book) -> list[str]:
    """A174 部分处置后保留股权: 折算差额只按**处置比例**结转, 保留的那部分不进损益。

    CAS 19 第十四条: 部分处置的, 按处置的比例计算处置部分的折算差额转入当期损益。
    造数: S 资本 1000 美元(7.00 折算后 7000), 累计折算差额 500; P 持 80%, 卖 50 个点
    (proceeds 3500)、留 30%(FV 2100)。处置部分的差额 = 500 × 50% = 250。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .asof import Span, parse_span
    from .consolidation import Consolidation
    from .fx import FxBook, FxRate
    from .ledger import Ledger, Line, Voucher
    from .ownership import Edge, GroupOwnership
    from .period import close_month, open_books
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)

    errs = []
    start, day, disposal = date(2019, 1, 1), date(2026, 12, 31), date(2026, 6, 30)
    fx = FxBook({'USD': [
        FxRate(span=parse_span({'from': '2006-01-01', 'to': '2025-12-31'}, 'A174'),
               rate=Decimal('6.50'), source='A174 造数'),
        FxRate(span=parse_span({'from': '2026-01-01'}, 'A174'),
               rate=Decimal('7.00'), source='A174 造数')]})

    sub = Ledger()
    sub.org = 'S'
    sub.currency = 'USD'
    open_books(book, sub, start, Decimal('1000.00'), cash=Decimal('0.00'))
    parent = Ledger()
    parent.org = 'P'
    open_books(book, parent, start, Decimal('5200.00'), cash=Decimal('0.00'))
    parent.post(Voucher(no='I', doc_id='I', date=start, memo='投资 S',
                        lines=(Line('1511', Decimal('5200.00')),
                               Line('1002', Decimal('-5200.00')))))
    parent.post(Voucher(no='D', doc_id='D', date=disposal, memo='处置 S 的 50 个点',
                        lines=(Line('1002', Decimal('3500.00')),
                               Line('1511', Decimal('-3250.00')),
                               Line('6301', Decimal('-250.00'), '处置:S'))))
    close_month(book, parent, 2026, 6)
    edge = Edge('P', 'S', Span(start, disposal), Decimal(80), Decimal(80),
                method='book_value', investment=Decimal('5200.00'),
                disposal_proceeds=Decimal('3500.00'),
                retained_stake=Decimal(30), retained_fair_value=Decimal('2100.00'))
    spec = Consolidation(id='FXD2', name='FXD2', presentation_currency='CNY',
                         secondary_currency=None, members=('S',))
    group = GroupOwnership('FXD2', 'P', (edge,))
    income = consolidated_income_statement(book, {'P': parent, 'S': sub}, [],
                                           2026, 12, 'CNY', fx, spec=spec,
                                           ownership=group)
    it = {r.label: r.amount for r in income.totals}
    for label, amount in (('净利润(本年累计)', Decimal('250.00')),
                          ('归属于母公司所有者的净利润(本年累计)', Decimal('250.00'))):
        if it.get(label) != amount:
            errs.append('A174 %s = %s ≠ %s(只转处置的 50 个点, 不是全部 80 个点)'
                        % (label, it.get(label), amount))
    if it.get('少数股东损益(本年累计)') != 0:
        errs.append('A174 少数股东损益应为 0, 实为 %s' % it.get('少数股东损益(本年累计)'))

    sheet = consolidated_balance_sheet(book, {'P': parent, 'S': sub}, day, 'CNY',
                                       fx, spec=spec, ownership=group)
    st = {r.label: r.amount for r in sheet.totals}
    if st.get('资产合计') != st.get('负债和所有者权益合计'):
        errs.append('A174 处置后资产负债表不平: 资产 %s ≠ 负债和权益 %s'
                    % (st.get('资产合计'), st.get('负债和所有者权益合计')))
    return errs


def check_a62(book: Book) -> list[str]:
    """A62 2019 资产负债表映射: a2 口径合计与平铺口径一致, 无未映射行。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """

    from .documents import load_documents
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    day = date(2019, 12, 31)
    flat = balance_sheet(book, ledger, day, title='flat')
    ledger.adoption = 'a2'
    mapped = balance_sheet(book, ledger, day, title='mapped')
    a = {r.label: r.amount for r in flat.totals}
    b = {r.label: r.amount for r in mapped.totals}
    errs = []
    if a['资产合计'] != b['资产合计']:
        errs.append('A62 资产合计 %s ≠ 平铺口径 %s' % (b['资产合计'], a['资产合计']))
    if b['资产合计'] != b['负债和所有者权益合计']:
        errs.append('A62 映射后资产负债表不平')
    labels = [r.label for name, rows in mapped.sections for r in rows]
    if any(l.startswith('其他-') for l in labels):
        errs.append('A62 存在未映射科目: %s' % [l for l in labels if l.startswith('其他-')][:3])
    return errs


def check_a61(book: Book) -> list[str]:
    """A61 2027 资产负债表映射: 项目化后合计与未映射口径一致, 且无未映射余额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """

    from .documents import load_documents
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    day = date(2027, 6, 30)
    errs = []

    listed = balance_sheet(book, ledger, day, title='mapped')  # 默认 non_listed -> 不映射
    ledger.listing = 'listed_abroad'
    mapped = balance_sheet(book, ledger, day, title='mapped')
    a = {r.label: r.amount for r in listed.totals}
    b = {r.label: r.amount for r in mapped.totals}
    if b['资产合计'] != b['负债和所有者权益合计']:
        errs.append('A61 映射后资产负债表不平')
    if a['资产合计'] != b['资产合计']:
        errs.append('A61 映射后资产合计 %s ≠ 原口径 %s' % (b['资产合计'], a['资产合计']))
    labels = [r.label for name, rows in mapped.sections for r in rows]
    if not any('货币资金' == l for l in labels):
        errs.append('A61 未按 2027 项目列示货币资金')
    if any(l.startswith('其他-') for l in labels):
        errs.append('A61 存在未映射科目: %s' % [l for l in labels if l.startswith('其他-')][:3])
    return errs


def check_a60(book: Book) -> list[str]:
    """A60 2027 分层: 境外上市 2027 起用分类口径, 境内上市 2027 仍用 2019 格式。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .ledger import Ledger
    from .reports import income_statement

    errs = []
    abroad = Ledger()
    abroad.listing = 'listed_abroad'
    if '分类口径' not in income_statement(book, abroad, 2027, 6).title:
        errs.append('A60 境外上市 2027 未切到分类口径')
    domestic = Ledger()
    domestic.listing = 'listed_domestic'
    if '分类口径' in income_statement(book, domestic, 2027, 6).title:
        errs.append('A60 境内上市 2027 不应提前分类')
    if '分类口径' not in income_statement(book, domestic, 2029, 6).title:
        errs.append('A60 境内上市 2029 未切到分类口径')
    non = Ledger()
    non.listing = 'non_listed'
    if '分类口径' in income_statement(book, non, 2029, 6).title:
        errs.append('A60 非上市 2029 不应提前分类')
    if '分类口径' not in income_statement(book, non, 2030, 6).title:
        errs.append('A60 非上市 2030 未切到分类口径')
    return errs


def check_a59(book: Book) -> list[str]:
    """A59 2027 口径: 分类利润表的净利润与旧格式一致, 合计层级自洽。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import income_statement
    from .rules import RuleBook
    from . import statements

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    errs = []
    for year in (2019, 2026):
        report = statements.income_statement_by_class(book, ledger, year, 12)
        totals = {r.label: r.amount for r in report.totals}
        net = dict((r.label, r.amount) for r in income_statement(book, ledger, year, 12).totals)[
            '净利润(本年累计)']
        if abs(totals['净利润'] - net) > Decimal('0.05'):
            errs.append('A59 %d 分类净利润 %s ≠ 旧口径 %s' % (year, totals['净利润'], net))
    return errs


def check_a58(book: Book) -> list[str]:
    """A58 损益分类勾稽: 五类合计 = 旧口径净利润; 利润总额与净利润关系成立。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import income_statement, profit_by_class
    from .rules import RuleBook

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    errs = []
    for year in (2019, 2026):
        classes = profit_by_class(book, ledger, year)
        total = sum(classes.values(), Decimal('0.00'))
        report = income_statement(book, ledger, year, 12)
        net = dict((r.label, r.amount) for r in report.totals)['净利润(本年累计)']
        if abs(total - net) > Decimal('0.05'):
            errs.append('A58 %d 年五类合计 %s ≠ 净利润 %s' % (year, total, net))
    return errs


def check_a57(book: Book) -> list[str]:
    """A57 损益分类: 每个损益类科目必须有 pl_class, 取值在五类之内。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    allowed = {'经营', '投资', '筹资', '所得税', '终止经营'}
    errs = []
    for account in book.all_accounts():
        if account.category != '损益':
            continue
        if not account.pl_class:
            errs.append('A57 科目 %s %s 缺 pl_class' % (account.code, account.name))
        elif account.pl_class not in allowed:
            errs.append('A57 科目 %s pl_class 非法: %s' % (account.code, account.pl_class))
    return errs


def check_a56(book: Book) -> list[str]:
    """A56 辅助核算: 利息/研发分录带 aux, 且 a2 报表对应行金额一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import income_statement
    from .rules import RuleBook

    fx = FxBook.load()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    errs = []
    tags = {'D2019-INT-01': ('6603', '利息支出'), 'D2019-RD-01': ('6602', '研发费用')}
    for doc_id, (account, tag) in tags.items():
        voucher = next((v for v in ledger.vouchers if v.doc_id == doc_id), None)
        if voucher is None:
            errs.append('A56 %s 未入账' % doc_id)
            continue
        line = next((l for l in voucher.lines if l.account == account), None)
        if line is None or tag not in (getattr(line, 'aux', ()) or ()):
            errs.append('A56 %s 的 %s 行缺少辅助核算 %s' % (doc_id, account, tag))

    ledger.adoption = 'a2'
    report = income_statement(book, ledger, 2019, 12)
    rows = {r.label: r.amount for name, items in report.sections
            if name == '本年累计' for r in items}
    if rows.get('研发费用') != money(Decimal(20000)):
        errs.append('A56 研发费用报表数 %s ≠ 20000' % rows.get('研发费用'))
    if rows.get('利息费用') != money(Decimal(5000)):
        errs.append('A56 利息费用报表数 %s ≠ 5000' % rows.get('利息费用'))
    return errs


def check_a55(book: Book) -> list[str]:
    """A55 属地时点: 重庆 1997-06-18 前后归属不同, 别名 500000 不得提前生效。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .jurisdiction import region_on

    errs = []
    if region_on('CN-CQ', date(1997, 6, 17)) is not None:
        errs.append('A55 重庆在 1997-06-18 前不应作为独立属地')
    after = region_on('CN-CQ', date(1997, 6, 18))
    if after is None or after.predecessor != 'CN-SC':
        errs.append('A55 重庆设立后应生效并记录前身四川')
    if region_on('500000', date(1997, 6, 17)) is not None:
        errs.append('A55 行政区划代码 500000 不得在设立前生效')
    if region_on('310000', date(2026, 1, 1)) is None:
        errs.append('A55 上海别名解析失败')
    return errs


def check_a54(book: Book) -> list[str]:
    """A54 格式适用范围: 同一日期, 上市公司用 2017 版, 非上市继续用 2014 版。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .reports import _format_of

    errs = []
    if _format_of(book, date(2018, 6, 30), 'listed_domestic').get('id') != 'fmt_2017':
        errs.append('A54 上市公司 2018 年未命中 2017 格式')
    if _format_of(book, date(2018, 6, 30), 'non_listed').get('id') != 'fmt_2014':
        errs.append('A54 非上市公司 2018 年误用 2017 格式')
    if _format_of(book, date(2019, 6, 30), 'non_listed').get('id') != 'fmt_2019':
        errs.append('A54 2019 年未统一到 2019 格式')
    return errs


def check_a53(book: Book) -> list[str]:
    """A53 科目时点: 同一制度内同一编码区间不得重叠, 科目区间不得越出制度, 未来版本合法。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .asof import ContractError, check_no_overlap

    errs = []
    for regime in book.regimes:
        rows = book._coa[regime.id]
        codes = {a.code for a in rows}
        for code in sorted(codes):
            records = [a for a in rows if a.code == code]
            try:
                check_no_overlap(records, '科目 %s/%s' % (regime.id, code))
            except ContractError as e:
                errs.append('A53 %s' % e)
        for account in rows:
            if account.span.start < regime.span.start:
                errs.append('A53 科目 %s/%s 生效日早于制度起始日'
                            % (regime.id, account.code))
            if regime.span.end and account.span.end and account.span.end > regime.span.end:
                errs.append('A53 科目 %s/%s 失效日晚于制度结束日'
                            % (regime.id, account.code))
    return errs


def check_a52(book: Book) -> list[str]:
    """A52 合并利润表/现金流量表: 与合并汇总勾稽, 可换列报币种, 接口可用。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import json
    import urllib.request
    from decimal import Decimal

    from . import statements
    from .api import Service, _server
    from .documents import load_documents, money
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, consolidated_summary, load_entities
    from .rules import RuleBook

    fx, day = FxBook.load(), date(2026, 12, 31)
    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), load_entities(), fx=fx)
    summary = consolidated_summary(book, ledgers, docs, day, fx=fx)
    report = statements.consolidated_income_statement(book, ledgers, docs, 2026, 12, 'CNY', fx)
    totals = dict((r.label, r.amount) for r in report.totals)
    errs = []
    if totals['净利润(本年累计)'] != summary['profit']:
        errs.append('A52 合并净利润 %s ≠ 汇总净利 %s'
                    % (totals['净利润(本年累计)'], summary['profit']))
    ghs = statements.consolidated_income_statement(book, ledgers, docs, 2026, 12, 'GHS', fx)
    ghs_net = dict((r.label, r.amount) for r in ghs.totals)['净利润(本年累计)']
    expected = money(summary['profit'] * fx.rate(day, 'CNY') / fx.rate(day, 'GHS'))
    if abs(ghs_net - expected) > Decimal('0.05'):
        errs.append('A52 GHS 合并净利润 %s ≠ 折算 %s' % (ghs_net, expected))

    cash = statements.consolidated_cashflow(book, ledgers, 2026, 'CNY', fx)
    expected_cash = sum((statements.cashflow(book, l, 2026, 'CNY', fx).closing_cash
                         for l in ledgers.values()), Decimal('0.00'))
    if cash.closing_cash != expected_cash:
        errs.append('A52 合并期末现金 %s ≠ 各主体合计 %s' % (cash.closing_cash, expected_cash))

    service = Service.load()
    try:
        with _server(service) as server:
            base = 'http://127.0.0.1:%d/api/consolidations/CN-GROUP' % server.server_address[1]
            for path in ('/income-statement?year=2026&month=12',
                         '/cashflow?year=2026&currency=USD'):
                try:
                    with urllib.request.urlopen(base + path) as r:
                        payload = json.loads(r.read().decode('utf-8'))
                    if not payload:
                        errs.append('A52 接口返回空: %s' % path)
                except Exception as e:
                    errs.append('A52 接口异常 %s: %s' % (path, e))
    finally:
        service.close()
    return errs


def check_a51(book: Book) -> list[str]:
    """A51 接口币种: 三张表可带 currency; 合并接口按列报币种出表且平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import json
    import urllib.error
    import urllib.request
    from decimal import Decimal

    from .api import Service, _server
    from . import statements

    service = Service.load()
    errs = []
    ledger = service.ledgers['SH-01']
    before = ledger.digest()
    with _server(service) as server:
        base = 'http://127.0.0.1:%d' % server.server_address[1]

        def call(path):
            """发一次 GET 并解析 JSON; HTTP 错误同样解析响应体。

            :param path: 接口路径
            :return: (状态码, 响应体)
            """
            try:
                with urllib.request.urlopen(base + path) as r:
                    return r.status, json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode('utf-8'))

        status, payload = call('/api/entities/SH-01/balance-sheet'
                               '?as_of=2026-12-31&currency=USD')
        expected = {r.label: str(r.amount) for r in statements.balance_sheet(
            book, ledger, date(2026, 12, 31), 'USD', service.fx).totals}
        if status != 200 or {r['label']: r['amount'] for r in payload['totals']} != expected:
            errs.append('A51 接口资产负债表未按 USD 折算')

        status, payload = call('/api/entities/SH-01/income-statement'
                               '?year=2026&month=12&currency=GHS')
        if status != 200 or not payload['totals']:
            errs.append('A51 接口利润表未接受 GHS')

        status, payload = call('/api/consolidations')
        if status != 200 or not any(c['id'] == 'CN-GROUP' for c in payload['consolidations']):
            errs.append('A51 合并口径列表缺失')

        for currency in ('CNY', 'GHS'):
            status, payload = call('/api/consolidations/CN-GROUP/balance-sheet'
                                   '?as_of=2026-12-31&currency=%s' % currency)
            totals = {r['label']: Decimal(r['amount']) for r in payload.get('totals', [])}
            tolerance = Decimal('0.00') if currency == 'CNY' else Decimal('0.05')
            if status != 200 or abs(totals.get('资产合计', Decimal(0))
                                    - totals.get('负债和所有者权益合计', Decimal(0))) > tolerance:
                errs.append('A51 合并资产负债表 %s 口径不平' % currency)

        if call('/api/consolidations/NOPE/balance-sheet')[0] != 404:
            errs.append('A51 未知合并口径未返回 404')

    if ledger.digest() != before:
        errs.append('A51 接口出表改写了账簿')
    service.close()
    return errs


def check_a50(book: Book) -> list[str]:
    """A50 报表切币种: 同一本账可出任意币种的三张表, 报表平衡且账簿不变。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook
    from . import statements

    fx, day = FxBook.load(), date(2026, 12, 31)
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledgers = _group_members(ledgers)
    ledger = ledgers['SH-01']
    before = ledger.digest()
    errs = []

    base = {r.label: r.amount for r in balance_sheet(book, ledger, day).totals}
    for currency in ('CNY', 'USD', 'GHS'):
        report = statements.balance_sheet(book, ledger, day, currency, fx)
        totals = {r.label: r.amount for r in report.totals}
        # 逐科目折算四舍五入后再相加, 合计会差几分钱; 超过 5 分才算真不平
        if abs(totals['资产合计'] - totals['负债和所有者权益合计']) > Decimal('0.05'):
            errs.append('A50 %s 口径资产负债表不平 (%s / %s)'
                        % (currency, totals['资产合计'], totals['负债和所有者权益合计']))
        expected = money(fx.convert(base['资产合计'], day, 'CNY', currency))
        if abs(totals['资产合计'] - expected) > Decimal('0.05'):
            errs.append('A50 %s 口径资产 %s ≠ 折算 %s'
                        % (currency, totals['资产合计'], expected))

    usd_income = statements.income_statement(book, ledger, 2026, 12, 'USD', fx)
    statutory_income = statements.income_statement(book, ledger, 2026, 12)
    usd_net = dict((r.label, r.amount) for r in usd_income.totals)['净利润(本年累计)']
    cny_net = dict((r.label, r.amount) for r in statutory_income.totals)['净利润(本年累计)']
    if usd_net != money(cny_net / fx.rate(day, 'USD')):
        errs.append('A50 USD 利润表折算不符')

    usd_cash = statements.cashflow(book, ledger, 2026, 'USD', fx)
    cash_cny = ledger.balance_of('1001', day) + ledger.balance_of('1002', day)
    if usd_cash.closing_cash != money(cash_cny / fx.rate(day, 'USD')):
        errs.append('A50 USD 现金流量表期末现金折算不符')

    merged_cny = statements.consolidated_balance_sheet(book, ledgers, day, 'CNY', fx)
    merged_ghs = statements.consolidated_balance_sheet(book, ledgers, day, 'GHS', fx)
    for label, report in (('CNY', merged_cny), ('GHS', merged_ghs)):
        totals = {r.label: r.amount for r in report.totals}
        # 逐科目折算后再加总, 非本币口径会有分币级尾差; 与上面单账套口径同一容忍度
        tolerance = Decimal('0.00') if label == 'CNY' else Decimal('0.05')
        if abs(totals['资产合计'] - totals['负债和所有者权益合计']) > tolerance:
            errs.append('A50 合并 %s 资产负债表不平 (%s / %s)'
                        % (label, totals['资产合计'], totals['负债和所有者权益合计']))

    if ledger.digest() != before:
        errs.append('A50 报表切换币种改写了账簿')
    return errs


def check_a49(book: Book) -> list[str]:
    """A49 管理币种报表: 展示层折算, 报表平衡且账簿不被改写。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .fx import FxBook
    from .importer import FIXTURE
    from .management import balance_sheet as mgmt_sheet
    from .management import cashflow as mgmt_cash
    from .management import income_statement as mgmt_income
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet, income_statement
    from .rules import RuleBook

    fx, day = FxBook.load(), date(2026, 12, 31)
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    before = (len(ledger.vouchers), ledger.digest())

    statutory = {r.label: r.amount for r in balance_sheet(book, ledger, day).totals}
    managed = {r.label: r.amount for r in mgmt_sheet(book, ledger, day, fx, 'USD').totals}
    errs = []
    expected = money(statutory['资产合计'] / fx.rate(day, 'USD'))
    # 折算逐科目四舍五入后再相加, 与"合计÷汇率"允许 1 分钱的进位差
    if abs(managed['资产合计'] - expected) > Decimal('0.05'):
        errs.append('A49 管理口径资产 %s ≠ 法定口径 %s / 汇率 %s'
                    % (managed['资产合计'], statutory['资产合计'], expected))
    if abs(managed['资产合计'] - managed['负债和所有者权益合计']) > Decimal('0.05'):
        errs.append('A49 管理口径资产负债表不平 (%s / %s)'
                    % (managed['资产合计'], managed['负债和所有者权益合计']))

    rate = fx.rate(day, 'USD')
    base_income = dict((r.label, r.amount) for r in income_statement(book, ledger, 2026, 12).totals)
    mgmt_i = dict((r.label, r.amount) for r in mgmt_income(book, ledger, 2026, 12, fx, 'USD').totals)
    # 利润表逐行折算后相加, 与"合计÷汇率"同样允许 1 分钱的进位差
    if abs(mgmt_i['净利润(本年累计)'] - money(base_income['净利润(本年累计)'] / rate)) \
            > Decimal('0.01'):
        errs.append('A49 管理口径净利润折算不符')

    cash = mgmt_cash(book, ledger, 2026, fx, 'USD')
    cash_cny = ledger.balance_of('1001', day) + ledger.balance_of('1002', day)
    if cash.closing_cash != money(cash_cny / rate):
        errs.append('A49 管理口径期末现金 %s 与现金科目折算不符' % cash.closing_cash)

    after = (len(ledger.vouchers), ledger.digest())
    if before != after:
        errs.append('A49 展示层折算改写了账簿')
    return errs


def check_a48(book: Book) -> list[str]:
    """A48 内部报表口径: 同一主体账簿记法定货币, 另出一套管理货币报表, 账簿不被改写。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import money
    from .fx import FxBook
    from .ledger import Ledger
    from .management import summary, view
    from .multi import Entity
    from .period import open_books

    entity = Entity('SH-M', '上海(管理口径)', '310000', Decimal(100000),
                    jurisdiction='CN', management_currency='USD')
    ledger = Ledger()
    ledger.currency, ledger.org = entity.currency, entity.id
    ledger.management_currency = entity.reporting_currency
    open_books(book, ledger, date(2019, 1, 1), Decimal(100000))
    fx, day = FxBook.load(), date(2026, 12, 31)

    errs = []
    if entity.currency != 'CNY' or entity.reporting_currency != 'USD':
        errs.append('A48 法定/管理货币口径错误: %s / %s'
                    % (entity.currency, entity.reporting_currency))
    if ledger.balance_of('1002', day) != Decimal('100000.00'):
        errs.append('A48 管理口径报表改写了账簿余额')

    balances, reserve = view(book, ledger, day, fx)
    expected = money(Decimal(100000) / fx.rate(day, 'USD'))
    if balances.get(('1002', '')) != expected:
        errs.append('A48 管理口径现金 %s ≠ %s' % (balances.get(('1002', '')), expected))
    if sum(balances.values(), Decimal('0.00')) != 0:
        errs.append('A48 管理口径余额表不平')
    if reserve == 0:
        errs.append('A48 管理口径未列折算差额')

    result = summary(book, ledger, day, fx)
    if result['revenue'] != 0:
        errs.append('A48 无业务时管理口径收入应为 0')
    if view(book, ledger, day, fx, 'CNY')[0] != ledger.trial_balance(day):
        errs.append('A48 指定回法定货币时未还原账簿口径')
    return errs


def check_a46(book: Book) -> list[str]:
    """A46 注册地与本币: 法定货币随注册地; 记账本位币必须一致; 录入汇率优先于汇率表。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path

    from .documents import Document, money
    from .flows import Contract, reconcile
    from .fx import FxBook
    from .importer import Importer
    from .jurisdiction import statutory_currency
    from .ledger import Ledger
    from .multi import Entity, load_entities
    from .rules import RuleBook

    errs = []
    if statutory_currency('GH') != 'GHS':
        errs.append('A46 加纳法定货币应为 GHS')
    if statutory_currency('HK') != 'HKD':
        errs.append('A46 香港法定货币应为 HKD')

    path = Path('temp/entities-currency.yaml')
    path.write_text('- id: GH-01\n  name: 加纳公司\n  jurisdiction: GH\n'
                    '  region: "GH"\n  capital: 1000\n  management_currency: CNY\n',
                    encoding='utf-8')
    gh = load_entities(path)[0]
    if gh.currency != 'GHS' or gh.reporting_currency != 'CNY':
        errs.append('A46 加纳主体的法定/管理货币口径不正确: %s / %s'
                    % (gh.currency, gh.reporting_currency))
    path.write_text('- id: GH-01\n  name: 加纳公司\n  jurisdiction: GH\n'
                    '  region: "GH"\n  capital: 1000\n  management_currency: XYZ\n',
                    encoding='utf-8')
    try:
        load_entities(path)
        errs.append('A46 未登记的管理货币未被拒')
    except ValueError:
        pass
    path.unlink()

    rules, fx = RuleBook.load(), FxBook.load()
    entity = Entity('US-02', '美国测试', 'US', Decimal(1000), jurisdiction='US')
    ledger = Ledger()
    ledger.currency = entity.currency
    doc = Document(id='A46-FX', kind='none', issued=date(2026, 6, 1), amount=money(10000),
                   rate=Decimal(0), purpose='fx', event='fx_receipt', entity=entity.id,
                   currency='CNY', fx_rate=Decimal('0.15'))
    Importer(book, rules, ledger, flows=([], []), fx=fx, currency=entity.currency,
             org=entity.id).import_one(doc)
    booked = ledger.balance_of('1002', date(2026, 6, 1))
    if booked != money(Decimal(10000) * Decimal('0.15')):
        errs.append('A46 录入汇率未生效: 入账 %s' % booked)

    contract = Contract(id='HT-USD', party='X', signed=date(2026, 1, 1),
                        amount=money(1000), currency='USD')
    other = Document(id='A46-CUR', kind='none', issued=date(2026, 2, 1), amount=money(1000),
                     rate=Decimal(0), purpose='office', entity='SH-01',
                     contract='HT-USD', currency='CNY')
    issues = reconcile([other], [contract], [])
    if not any('币种' in i.reason for i in issues):
        errs.append('A46 发票币种与合同不一致未被检出')
    return errs


def check_a47(book: Book) -> list[str]:
    """A47 合并列报币种: 加纳虚拟汇总以 GHS 列报, 同时给中国集团折算 CNY; 币种不挂在主体上。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .consolidation import dual, dual_summary, load_consolidations
    from .fx import FxBook
    from .ledger import Ledger
    from .multi import Entity
    from .period import open_books
    from .translation import OCI_FX

    spec = next((s for s in load_consolidations() if s.id == 'GH-GROUP'), None)
    if spec is None:
        return ['A47 未配置 GH-GROUP 合并口径']
    if hasattr(Entity, 'presentation_currency'):
        return ['A47 列报币种不应挂在会计主体上']

    fx, day = FxBook.load(), date(2026, 12, 31)
    ledgers = {}
    for org_id, capital in (('GH-01', Decimal(150000)), ('GH-02', Decimal(80000))):
        ledger = Ledger()
        ledger.currency, ledger.org = 'GHS', org_id
        open_books(book, ledger, date(2019, 1, 1), capital)
        ledgers[org_id] = ledger

    out = dual(book, ledgers, [], day, fx, spec)
    primary, secondary = out['primary'], out['secondary']
    errs = []
    if out['presentation_currency'] != 'GHS' or out['secondary_currency'] != 'CNY':
        errs.append('A47 合并口径币种配置错误')
    if sum(primary.values(), Decimal('0.00')) != 0:
        errs.append('A47 GHS 合并试算不平')
    if sum(secondary.values(), Decimal('0.00')) != 0:
        errs.append('A47 CNY 合并试算不平')
    assets_ghs = sum((v for k, v in primary.items() if k[0] in ('1001', '1002')), Decimal('0.00'))
    if assets_ghs != Decimal('232000.00'):
        errs.append('A47 GHS 口径资产 %s ≠ 232000' % assets_ghs)
    assets_cny = sum((v for k, v in secondary.items() if k[0] in ('1001', '1002')), Decimal('0.00'))
    if assets_cny != fx.convert(Decimal(232000), day, 'GHS', 'CNY'):
        errs.append('A47 CNY 口径资产 %s 不等于 GHS × 汇率' % assets_cny)
    if secondary.get(OCI_FX, Decimal('0.00')) == 0:
        errs.append('A47 折算未产生外币报表折算差额')

    summary = dual_summary(book, ledgers, [], day, fx, spec)
    if summary['primary']['revenue'] != 0 or summary['secondary']['revenue'] != 0:
        errs.append('A47 无业务时合并收入应为 0')
    return errs


def check_a45(book: Book) -> list[str]:
    """A45 合并折算: USD 子公司折成 CNY, 资本用历史汇率, 差额进折算储备, 合并试算归零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import Document, money
    from .fx import FxBook
    from .importer import Importer
    from .ledger import Ledger
    from .multi import consolidated, consolidated_summary
    from .period import open_books
    from .rules import RuleBook
    from .translation import OCI_FX, translate_balances

    rules, fx = RuleBook.load(), FxBook.load()
    day = date(2026, 12, 31)

    parent = Ledger()
    open_books(book, parent, date(2019, 1, 1), Decimal('100000.00'))

    sub = Ledger()
    sub.currency = 'USD'
    open_books(book, sub, date(2019, 1, 1), Decimal('50000.00'))
    sale = Document(id='US-SALE', kind='none', issued=date(2026, 6, 1), amount=money(10000),
                    rate=Decimal(0), purpose='fx', event='fx_receipt', entity='US-01',
                    currency='USD')
    Importer(book, rules, sub, flows=([], []), fx=fx, currency='USD',
             org='US-01').import_one(sale)

    errs = []
    balances, reserve = translate_balances(book, sub, day, fx)
    capital = balances.get(('4001', ''), Decimal('0.00'))
    expected_capital = money(Decimal(-51000) * fx.rate(date(2019, 1, 1), 'USD'))
    if capital != expected_capital:
        errs.append('A45 实收资本折算 %s ≠ 历史汇率 %s' % (capital, expected_capital))
    if reserve != -money(Decimal(51000) * (fx.rate(day, 'USD') - fx.rate(date(2019, 1, 1), 'USD'))):
        errs.append('A45 折算差额 %s 与资本汇率差不符' % reserve)
    if sum(balances.values(), Decimal('0.00')) != 0:
        errs.append('A45 折算后余额表不平')
    if balances.get(OCI_FX) != reserve:
        errs.append('A45 折算差额未配对列示: %s' % balances.get(OCI_FX))

    merged = consolidated({'P': parent, 'S': sub}, book=book, day=day, fx=fx)
    if sum(merged.values(), Decimal('0.00')) != 0:
        errs.append('A45 合并试算不平: %s' % sum(merged.values(), Decimal('0.00')))
    if merged.get(OCI_FX) != reserve:
        errs.append('A45 合并表的折算差额 %s ≠ %s' % (merged.get(OCI_FX), reserve))
    assets = sum((v for k, v in merged.items() if k[0] in ('1001', '1002')), Decimal('0.00'))
    claims = -sum((v for k, v in merged.items() if k[0] in ('4001', '6001', '4104', OCI_FX[0])),
                  Decimal('0.00'))
    if assets != claims:
        errs.append('A45 合并资产 %s ≠ 权益与损益 %s' % (assets, claims))

    summary = consolidated_summary(book, {'P': parent, 'S': sub}, [], day, fx=fx)
    if summary['revenue'] != money(Decimal(10000) * fx.rate(day, 'USD')):
        errs.append('A45 合并收入 %s 未按平均汇率折算' % summary['revenue'])
    if summary['translation_reserve'] != reserve:
        errs.append('A45 合并汇总的折算差额 %s ≠ %s' % (summary['translation_reserve'], reserve))
    return errs


def check_a44(book: Book) -> list[str]:
    """A44 多币种账套: 本位币 USD 的实体收 CNY/HKD, 按交易日折算, 期末按 USD 口径重估。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import Document, money
    from .fx import FxBook
    from .importer import Importer
    from .ledger import Ledger
    from .multi import Entity
    from .period import close_all, open_books
    from .reports import balance_sheet
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    entity = Entity('US-01', '美国子公司', '000000', Decimal('200000.00'),
                    jurisdiction='US')
    day, year_end = date(2019, 9, 18), date(2026, 12, 31)

    def receipt(doc_id, currency, amount):
        """造一张外币收款票。

        :param doc_id: 票据号
        :param currency: 外币
        :param amount: 金额
        :return: Document
        """
        return Document(id=doc_id, kind='none', issued=day, amount=money(amount), rate=Decimal(0),
                        purpose='fx', event='fx_receipt', entity=entity.id, currency=currency)

    docs = [receipt('MC-CNY', 'CNY', 10000), receipt('MC-HKD', 'HKD', 50000),
            receipt('MC-USD', 'USD', 3000)]
    ledger = Ledger()
    ledger.currency = entity.currency
    importer = Importer(book, rules, ledger, region=entity.region, flows=([], []), fx=fx,
                        currency=entity.currency, org=entity.id)
    report = importer.import_batch(docs)
    errs = []
    if report.ok != 3:
        return ['A44 多币种票据入账失败: %s' % [(r.doc_id, r.reason) for r in report.rejected]]

    expected = {
        'MC-CNY': fx.convert(Decimal(10000), day, 'CNY', 'USD'),
        'MC-HKD': fx.convert(Decimal(50000), day, 'HKD', 'USD'),
        'MC-USD': Decimal('3000.00'),
    }
    booked = {v.doc_id: next(l.amount for l in v.lines if l.account == '1002')
              for v in report.accepted}
    for doc_id, amount in expected.items():
        if booked.get(doc_id) != amount:
            errs.append('A44 %s 入账 %s ≠ 折算 %s' % (doc_id, booked.get(doc_id), amount))

    if ('1002', 'CNY') not in ledger.fx_positions or ('1002', 'HKD') not in ledger.fx_positions:
        errs.append('A44 外币头寸未按原币登记: %s' % sorted(ledger.fx_positions))
    if ('1002', 'USD') in ledger.fx_positions:
        errs.append('A44 本位币业务不应形成外币头寸')

    open_books(book, ledger, date(2019, 1, 1), Decimal('200000.00'))
    close_all(book, ledger, rules=rules, flows=([], []), fx=fx, assets=[],
              currency=entity.currency, region=entity.region, until=year_end)

    for currency, original in (('CNY', Decimal(10000)), ('HKD', Decimal(50000))):
        fx_amount, amount, _ = ledger.fx_positions[('1002', currency)]
        target = money(original * fx.rate(year_end, currency) / fx.rate(year_end, 'USD'))
        if fx_amount != original:
            errs.append('A44 %s 原币余额 %s ≠ %s' % (currency, fx_amount, original))
        if amount != target:
            errs.append('A44 %s 期末本位币 %s ≠ 原币 × 期末汇率 %s' % (currency, amount, target))

    bank = ledger.balance_of('1002', year_end)
    total = money(Decimal(200000) + Decimal(3000)
                  + ledger.fx_positions[('1002', 'CNY')][1]
                  + ledger.fx_positions[('1002', 'HKD')][1])
    if bank != total:
        errs.append('A44 银行存款 %s ≠ 资本 + 收款合计 %s' % (bank, total))

    sheet = balance_sheet(book, ledger, year_end)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A44 本位币 USD 的资产负债表不平')
    if any(sum((l.amount for l in v.lines), Decimal('0.00')) != 0 for v in ledger.vouchers):
        errs.append('A44 存在借贷不平的凭证')
    return errs


def check_a43(book: Book) -> list[str]:
    """A43 并发写入: 两个连接各持旧版本时, 后写者必须被版本校验拒绝, 不得静默覆盖。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal
    from pathlib import Path

    from .ledger import Ledger, Line, Voucher
    from .store import Store, StoreConflict

    path = Path('temp/sta-concurrency.db')
    for suffix in ('', '-wal', '-shm'):
        file = Path(str(path) + suffix)
        if file.exists():
            file.unlink()

    def voucher(no, doc_id):
        """造一张 10 元内转凭证。

        :param no: 凭证号
        :param doc_id: 票据号
        :return: Voucher
        """
        return Voucher(no=no, doc_id=doc_id, date=date(2026, 1, 31), memo='并发测试',
                       lines=(Line('1001', Decimal('10.00')), Line('1002', Decimal('-10.00'))))

    errs = []
    seed = Store(path)
    if seed.conn.execute('PRAGMA journal_mode').fetchone()[0] != 'wal':
        errs.append('A43 未启用 WAL')
    ledger = Ledger()
    ledger.post(voucher('并-0001', 'CONC-1'))
    seed.save_ledger('E1', ledger)
    seed.close()

    first, second = Store(path), Store(path)
    try:
        a, b = first.load_ledger('E1'), second.load_ledger('E1')
        if a.version != b.version or a.version != 1:
            errs.append('A43 初始版本号异常: %s / %s' % (a.version, b.version))

        a.post(voucher('并-0002', 'CONC-2'))
        first.save_ledger('E1', a)              # 版本 1 -> 2
        b.post(voucher('并-0003', 'CONC-3'))
        try:
            second.save_ledger('E1', b)
            errs.append('A43 过期版本写入未被拒绝')
        except StoreConflict:
            pass

        latest = first.load_ledger('E1')
        if len(latest.vouchers) != 2:
            errs.append('A43 落库凭证数 %d, 应为 2' % len(latest.vouchers))
        if any(v.doc_id == 'CONC-3' for v in latest.vouchers):
            errs.append('A43 被拒绝的写入仍然落库')
        if latest.version != 2:
            errs.append('A43 版本号未递增: %s' % latest.version)
    finally:
        first.close()
        second.close()
    return errs


def check_a42(book: Book) -> list[str]:
    """A42 身份与账套权限: token 不可伪造, 角色与主体范围由服务端校验, 列表按范围过滤。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import json
    import urllib.error
    import urllib.request

    from .api import Service, _server
    from .auth import Auth, User, add_user, digest
    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_ledgers(book, rules, docs, load_flows(), entities, fx=fx)
    owned = {e.id: [d for d in docs if d.entity == e.id] for e in entities}
    service = Service(book, rules, fx, entities, ledgers, owned, load_flows(),
                      auth=Auth([User('amy', 'Amy', 'bookkeeper', ('BJ-01',), digest('t-amy')),
                                 User('zoe', 'Zoe', 'checker', ('BJ-01',), digest('t-zoe')),
                                 User('root', 'Root', 'admin', (), digest('t-root'))]))

    errs = []
    with _server(service) as server:
        base = 'http://127.0.0.1:%d' % server.server_address[1]

        def call(path, method='GET', body=None, token=None):
            """发一次带 Bearer 令牌的请求并解析 JSON。

            :param path: 接口路径
            :param method: HTTP 方法
            :param body: 请求体; 不给则不发送
            :param token: 访问令牌
            :return: (状态码, 响应体)
            """
            headers = {'Content-Type': 'application/json'}
            if token:
                headers['Authorization'] = 'Bearer ' + token
            data = json.dumps(body).encode('utf-8') if body is not None else None
            req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode('utf-8'))

        if call('/api/entities/SH-01/balance-sheet')[0] != 401:
            errs.append('A42 未带 token 的读请求未被拒')
        if call('/api/entities/SH-01/balance-sheet', token='forged')[0] != 401:
            errs.append('A42 伪造 token 未被拒')
        if call('/api/entities/BJ-01/balance-sheet', token='t-amy')[0] != 200:
            errs.append('A42 本主体读请求被误拒')
        if call('/api/entities/SH-01/balance-sheet', token='t-amy')[0] != 403:
            errs.append('A42 跨主体读请求未被拒')

        status, listing = call('/api/entities', token='t-amy')
        if status != 200 or [e['id'] for e in listing['entities']] != ['BJ-01']:
            errs.append('A42 主体列表未按范围过滤: %s' % listing)
        status, listing = call('/api/entities', token='t-root')
        if len(listing['entities']) != len(entities):
            errs.append('A42 管理员未见全部主体')

        doc = {'id': 'AUTH-A42', 'kind': 'none', 'issued': '2027-01-10', 'amount': 80.0,
               'rate': 0, 'purpose': 'office', 'supplier': 'general', 'entity': 'BJ-01'}
        if call('/api/entities/BJ-01/documents', 'POST', doc, token='t-zoe')[0] != 403:
            errs.append('A42 审核角色越权录票未被拒')
        if call('/api/entities/SH-01/documents', 'POST', doc, token='t-amy')[0] != 403:
            errs.append('A42 跨主体录票未被拒')
        if call('/api/entities/BJ-01/documents', 'POST', doc, token='t-amy')[0] != 201:
            errs.append('A42 授权范围内的录票失败')

    # 用户表只落哈希: 明文 token 不得出现在文件里
    from pathlib import Path
    path = Path('temp/auth-check.yaml')
    if path.exists():
        path.unlink()
    _, plain = add_user('q', 'Q', 'bookkeeper', ['SH-01'], path=path)
    text = path.read_text(encoding='utf-8')
    if plain in text:
        errs.append('A42 用户表出现明文 token')
    if digest(plain) not in text:
        errs.append('A42 用户表未写入 token 哈希')
    return errs


def check_a41(book: Book) -> list[str]:
    """A41 递延所得税: 2006 无此科目且不确认; 2026 按暂时性差异 × 25% 确认, 与科目余额一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .assets import load_assets
    from .deferred import position
    from .notes import accumulated_of
    from .documents import load_documents, money
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook

    assets = load_assets()
    old, new = date(2006, 12, 31), date(2026, 12, 31)
    errs = []

    if any(a.code == '1811' for a in book.coa(old)):
        errs.append('A41 2006 年科目表出现递延所得税资产')
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    if position(book, ledger, assets, old).applicable:
        errs.append('A41 2006 年不应确认递延所得税')
    if any(v.doc_id.startswith('DEFTAX-') and v.date.year <= 2006 for v in ledger.vouchers):
        errs.append('A41 2006 年出现递延所得税凭证')

    pos = position(book, ledger, assets, new)
    if not pos.applicable:
        return errs + ['A41 2026 年应适用递延所得税']
    value = sum((money(a.cost - accumulated_of(a, new)) for a in assets), Decimal('0.00'))
    base = sum((money(a.cost - a.tax_accumulated(new)) for a in assets), Decimal('0.00'))
    if (pos.book_value, pos.tax_base) != (value, base):
        errs.append('A41 账面 %s / 计税基础 %s 与卡片推算 %s / %s 不符'
                    % (pos.book_value, pos.tax_base, value, base))
    if pos.difference != money(value - base):
        errs.append('A41 暂时性差异 %s ≠ 账面 %s - 计税基础 %s'
                    % (pos.difference, value, base))
    if pos.target != money(-pos.difference * Decimal('0.25')):
        errs.append('A41 应确认额 %s ≠ 差异 %s × 25%%' % (pos.target, pos.difference))
    if ledger.balance_of('1811', new) != pos.target:
        errs.append('A41 递延所得税资产余额 %s ≠ 应确认 %s'
                    % (ledger.balance_of('1811', new), pos.target))

    sheet = balance_sheet(book, ledger, new)
    totals = {r.label: r.amount for r in sheet.totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A41 2026 年资产负债表不平')
    rows = {r.label: r.amount for name, rows in sheet.sections if name == '资产' for r in rows}
    if rows.get('递延所得税资产') != pos.target:
        errs.append('A41 报表未列示递延所得税资产 %s' % pos.target)
    return errs


def check_a40(book: Book) -> list[str]:
    """A40 接口层: 读接口与内存报表同源; 写接口不能绕过期间锁、查重与权限。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    import json
    import urllib.error
    import urllib.request
    from decimal import Decimal

    from .api import Service, _server
    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import balance_sheet
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_ledgers(book, rules, docs, load_flows(), entities, fx=fx)
    owned = {e.id: [d for d in docs if d.entity == e.id] for e in entities}
    service = Service(book, rules, fx, entities, ledgers, owned, load_flows())

    errs = []
    with _server(service) as server:
        base = 'http://127.0.0.1:%d' % server.server_address[1]

        def call(path, method='GET', body=None, headers=None):
            """发一次可自定义请求头的请求并解析 JSON。

            :param path: 接口路径
            :param method: HTTP 方法
            :param body: 请求体; 不给则不发送
            :param headers: 追加的请求头
            :return: (状态码, 响应体)
            """
            data = json.dumps(body).encode('utf-8') if body is not None else None
            req = urllib.request.Request(base + path, data=data, method=method,
                                         headers={'Content-Type': 'application/json',
                                                  **(headers or {})})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode('utf-8'))

        status, health = call('/api/health')
        if status != 200 or not health.get('ok'):
            errs.append('A40 /api/health 异常: %s' % status)

        day = date(2026, 12, 31)
        status, payload = call('/api/entities/SH-01/balance-sheet?as_of=%s' % day)
        if status != 200:
            errs.append('A40 资产负债表接口返回 %s' % status)
        else:
            expected = {r.label: str(r.amount)
                        for r in balance_sheet(book, ledgers['SH-01'], day).totals}
            actual = {r['label']: r['amount'] for r in payload['totals']}
            if actual != expected:
                errs.append('A40 接口报表与内存报表不一致: %s ≠ %s' % (actual, expected))

        if call('/api/entities/NOPE/balance-sheet')[0] != 404:
            errs.append('A40 未知主体未返回 404')

        doc = {'id': 'API-A40', 'kind': 'none', 'issued': '2027-01-15', 'amount': 100.0,
               'rate': 0, 'purpose': 'office', 'supplier': 'general', 'entity': 'SH-01'}
        if call('/api/entities/SH-01/documents', 'POST', doc)[0] != 401:
            errs.append('A40 无操作人录票未被拒')

        before = len(ledgers['SH-01'].vouchers)
        status, payload = call('/api/entities/SH-01/documents', 'POST', doc,
                               {'X-Actor': 'tester', 'X-Role': 'bookkeeper'})
        if status != 201:
            errs.append('A40 合法票据录票失败: %s %s' % (status, payload))
        else:
            if len(ledgers['SH-01'].vouchers) != before + 1:
                errs.append('A40 录票后凭证数未增加')
            lines = payload['voucher']['lines']
            if sum(Decimal(l['amount']) for l in lines) != 0:
                errs.append('A40 接口生成的凭证不平: %s' % lines)

        if call('/api/entities/SH-01/documents', 'POST', doc,
                {'X-Actor': 'tester'})[0] != 409:
            errs.append('A40 重复录票未返回 409')

        closed = dict(doc, id='API-A40-CLOSED', issued='2026-11-20')
        if call('/api/entities/SH-01/documents', 'POST', closed,
                {'X-Actor': 'tester'})[0] != 422:
            errs.append('A40 已结账期间的票据未被拒')
    return errs


def check_a39(book: Book) -> list[str]:
    """A39 附注文字披露: 主要会计政策非空, 且随制度切换(2006 与 2026 文本不同)。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .notes import render
    from .rules import RuleBook

    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    old = render(book, ledger, date(2006, 12, 31), '310000')
    new = render(book, ledger, date(2026, 12, 31), '310000')
    errs = []
    if '主要会计政策' not in new:
        errs.append('A39 附注缺少主要会计政策')
    if '企业会计制度' not in old or '企业会计准则' not in new:
        errs.append('A39 会计政策未随制度切换')
    if old == new:
        errs.append('A39 不同时点的附注完全相同, 未体现版本化')
    return errs


def check_a38(book: Book) -> list[str]:
    """A38 所得税: 所得税费用 = 利润总额 × 25%(亏损为 0), 净利润 = 利润总额 - 所得税。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .reports import income_statement
    from .rules import RuleBook

    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    errs = []
    for year in (2019, 2020, 2026):
        income = income_statement(book, ledger, year, 12)
        rows = dict((r.label, r.amount) for label, rows in income.sections
                    if label == '本年累计' for r in rows)
        net = dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)']
        tax = rows.get('所得税费用', Decimal('0.00'))
        before = net + tax                        # 利润总额 = 净利润 + 所得税费用(当期 + 递延)
        current = sum((l.amount for v in ledger.vouchers
                       if v.date.year == year and v.doc_id.startswith('TAX-')
                       for l in v.lines if l.account == '6801'), Decimal('0.00'))
        expected = money(before * Decimal('0.25')) if before > 0 else Decimal('0.00')
        if current != expected:
            errs.append('A38 %d 年当期所得税 %s ≠ 利润总额 %s × 25%% = %s'
                        % (year, current, before, expected))
        if net != before - tax:
            errs.append('A38 %d 年净利润 %s ≠ 利润总额 %s - 所得税 %s' % (year, net, before, tax))
    return errs


def check_a37(book: Book) -> list[str]:
    """A37 现金流量表: 三类净额之和 = 期末 − 期初, 且期末等于现金科目余额。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .cashflow import CASH, build
    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=FxBook.load())
    ledger = ledgers['SH-01']
    errs = []
    for year in (2006, 2019, 2026):
        flow = build(book, ledger, year)
        if flow.net + flow.fx_effect != flow.closing_cash - flow.opening_cash:
            errs.append('A37 %d 年三类净额 + 汇率影响 %s ≠ 期末 %s - 期初 %s'
                        % (year, flow.net + flow.fx_effect,
                           flow.closing_cash, flow.opening_cash))
        if flow.fx_effect != 0:
            errs.append('A37 %d 年本位币报表出现了汇率影响 %s' % (year, flow.fx_effect))
        cash = sum((ledger.balance_of(code, date(year, 12, 31)) for code in CASH), Decimal('0.00'))
        if flow.closing_cash != cash:
            errs.append('A37 %d 年期末现金 %s ≠ 现金科目余额 %s'
                        % (year, flow.closing_cash, cash))
    return errs


def check_a36(book: Book) -> list[str]:
    """A36 期初余额: 借贷不平、含损益科目、科目不存在都必须拒绝; 合规导入后账平、报表平。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .ledger import Ledger
    from .opening import OpeningError, OpeningLine, import_opening
    from .reports import balance_sheet

    day = date(2006, 1, 1)
    errs = []
    for desc, lines in [
        ('借贷不平', [OpeningLine('1002', Decimal('100.00'))]),
        ('含损益科目', [OpeningLine('5502', Decimal('100.00')), OpeningLine('1002', Decimal('-100.00'))]),
        ('科目不存在', [OpeningLine('9999', Decimal('100.00')), OpeningLine('1002', Decimal('-100.00'))]),
    ]:
        try:
            import_opening(book, Ledger(), day, lines)
            errs.append('A36 %s 的期初未被拒绝' % desc)
        except OpeningError:
            pass

    ledger = Ledger()
    good = [OpeningLine('1002', Decimal('50000.00')), OpeningLine('3101', Decimal('-50000.00'))]
    import_opening(book, ledger, day, good, '测试期初')
    debit, credit = ledger.total()
    if debit != credit:
        errs.append('A36 合规期初导入后账不平: 借 %s / 贷 %s' % (debit, credit))
    totals = {r.label: r.amount for r in balance_sheet(book, ledger, day).totals}
    if totals['资产合计'] != totals['负债和所有者权益合计']:
        errs.append('A36 期初日资产负债表不平')
    if ledger.balance_of('1002') != Decimal('50000.00'):
        errs.append('A36 期初余额未落到科目上')
    return errs


def check_a35(book: Book) -> list[str]:
    """A35 持久化: 存盘再读回, 凭证/期间锁/外币头寸/票据必须完全一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path

    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers as build_all, load_entities
    from .rules import RuleBook
    from .store import Store

    docs = load_documents(FIXTURE)
    entities = load_entities()
    ledgers = build_all(book, RuleBook.load(), docs, load_flows(), entities, fx=FxBook.load())
    path = Path('temp/sta-check.db')
    if path.exists():
        path.unlink()
    store = Store(path)
    store.save_entities(entities)
    errs = []
    for entity in entities:
        owned = [d for d in docs if d.entity == entity.id]
        store.save_documents(entity.id, owned)
        store.save_ledger(entity.id, ledgers[entity.id])
        loaded = store.load_ledger(entity.id)
        original = ledgers[entity.id]
        if loaded.digest() != original.digest():
            errs.append('A35 %s 凭证内容与存盘前不一致' % entity.id)
        if loaded.total() != original.total():
            errs.append('A35 %s 借贷合计与存盘前不一致' % entity.id)
        if loaded.closed != original.closed:
            errs.append('A35 %s 期间锁与存盘前不一致' % entity.id)
        if loaded.fx_positions != original.fx_positions:
            errs.append('A35 %s 外币头寸与存盘前不一致' % entity.id)
        back = {d.id: d for d in store.load_documents(entity.id)}
        for doc in owned:
            if doc.id not in back or back[doc.id].fingerprint != doc.fingerprint:
                errs.append('A35 %s 票据 %s 往返不一致' % (entity.id, doc.id))

    # 可继续记账: 从库里取出的账套能追加凭证, 再存再读仍一致
    from decimal import Decimal

    from .ledger import Line, Voucher

    eid = entities[0].id
    ledger = store.load_ledger(eid)
    before = len(ledger.vouchers)
    ledger.post(Voucher(no='续-0001', doc_id='A35-EXTRA', date=date(2027, 1, 31), memo='追加测试',
                        lines=(Line('1001', Decimal('1.00')), Line('4104', Decimal('-1.00')))))
    store.save_ledger(eid, ledger)
    again = store.load_ledger(eid)
    if len(again.vouchers) != before + 1:
        errs.append('A35 追加记账后重载凭证数 %d ≠ %d' % (len(again.vouchers), before + 1))
    if again.digest() != ledger.digest():
        errs.append('A35 追加记账后重载内容不一致')
    store.close()
    return errs


def check_a34(book: Book) -> list[str]:
    """A34 合并多年度: 每年合并净利润 = 各主体净利润合计 - 当年未实现利润。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .comparison import consolidated_years
    from .documents import load_documents
    from .importer import FIXTURE
    from .multi import build_ledgers, eliminations, load_entities
    from .reports import income_statement
    from .rules import RuleBook

    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), load_entities(), fx=FxBook.load())
    ledgers = _group_members(ledgers)
    years = list(range(2006, 2027))
    rows = consolidated_years(book, ledgers, docs, years)
    errs = []
    for row in rows:
        raw = sum((dict((r.label, r.amount) for r in
                        income_statement(book, ledger, row.year, 12).totals)['净利润(本年累计)']
                   for ledger in ledgers.values()), Decimal('0.00'))
        _, unrealized = eliminations(book, [d for d in docs if d.issued.year == row.year],
                                     date(row.year, 12, 31), ledgers)
        if row.profit != raw - unrealized:
            errs.append('A34 %d 年合并净利润 %s ≠ 主体合计 %s - 未实现利润 %s'
                        % (row.year, row.profit, raw, unrealized))
    if not rows:
        errs.append('A34 未生成年度比较数据')
    return errs


def check_a33(book: Book) -> list[str]:
    """A33 附注表格化: 导出的附注 CSV 与附注函数逐行一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from pathlib import Path

    from .documents import load_documents
    from .export import export_entity
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .notes import fixed_asset_note, tax_note
    from .replay import build
    from .rules import RuleBook

    ledger = build(book, RuleBook.load(), load_documents(FIXTURE), load_flows(), region='310000',
                   fx=FxBook.load())
    as_of = date(2026, 12, 31)
    files = export_entity(book, ledger, 'SH-01', as_of, Path('temp/sta-export-check'), '310000')
    errs = []
    assets = files.get('note_fixed_assets.csv')
    if assets is None or assets.stat().st_size == 0:
        errs.append('A33 缺少固定资产附注 CSV')
    else:
        rows = assets.read_text(encoding='utf-8').strip().splitlines()[1:]
        expected = fixed_asset_note(book, ledger, as_of)
        if [r.split(',') for r in rows] != expected:
            errs.append('A33 固定资产附注 CSV 与附注函数不一致')
    taxes = files.get('note_tax_rates.csv')
    if taxes is None or taxes.stat().st_size == 0:
        errs.append('A33 缺少税率附注 CSV')
    else:
        rows = taxes.read_text(encoding='utf-8').strip().splitlines()[1:]
        expected = tax_note(book, as_of, '310000')
        if [r.split(',')[:2] for r in rows] != [r[:2] for r in expected]:
            errs.append('A33 税率附注 CSV 与附注函数不一致')
    return errs


def check_a31(book: Book) -> list[str]:
    """A31 多年度勾稽: 各年净利润之和 = 期末未分配利润; 每年资产负债表都平。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .comparison import build, retained_profit
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    ledger = Ledger()
    _importer(book, rules, ledger, fx).import_batch(load_documents(FIXTURE))
    close_all(book, ledger, rules=rules, flows=load_flows(), region='310000', fx=fx)
    rows = build(book, ledger, range(2006, 2027))
    errs = []
    for row in rows:
        if row.assets != row.liabilities + row.equity:
            errs.append('A31 %d 年资产负债表不平: %s ≠ %s + %s'
                        % (row.year, row.assets, row.liabilities, row.equity))
    total = sum((r.profit for r in rows), Decimal('0.00'))
    retained = retained_profit(book, ledger, date(2026, 12, 31))
    if total != retained:
        errs.append('A31 各年净利润合计 %s ≠ 期末未分配利润 %s' % (total, retained))
    return errs


def check_a30(book: Book) -> list[str]:
    """A30 外币应收: 入账按交易日汇率, 期末按期末汇率重估, 差额进财务费用。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents, money
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    ledger = Ledger()
    _importer(book, rules, ledger, fx).import_batch(load_documents(FIXTURE))
    errs = []
    entry = next((v for v in ledger.vouchers if v.doc_id == 'D2019-1105'), None)
    if entry is None:
        return ['A30 外币赊销未入账']
    booked = sum((l.amount for l in entry.lines if l.account == '1122'), Decimal('0.00'))
    expected = fx.to_cny(Decimal('2000.00'), date(2019, 11, 5), 'USD')
    if booked != expected:
        errs.append('A30 入账 %s ≠ 2000 × 当日汇率 %s' % (booked, expected))

    close_all(book, ledger, rules=rules, flows=load_flows(), region='310000', fx=fx)
    if ('1122', 'USD') not in ledger.fx_positions:
        return errs + ['A30 外币应收未登记头寸']
    fx_amount, cny, _ = ledger.fx_positions[('1122', 'USD')]
    target = fx.to_cny(fx_amount, date(2026, 12, 31), 'USD')
    if cny != target:
        errs.append('A30 期末应收本位币 %s ≠ 2000 × 期末汇率 %s' % (cny, target))
    # 汇兑差额 = 原币 × (期末汇率 − 交易日汇率); 不写死数字, 换汇率快照不受影响
    moved = money(fx_amount * (fx.rate(date(2026, 12, 31), 'USD')
                               - fx.rate(date(2019, 11, 5), 'USD')))
    if cny - booked != moved:
        errs.append('A30 应收汇兑差额 %s ≠ 原币 ×(期末 − 交易日)汇率 %s'
                    % (cny - booked, moved))
    return errs


def check_a29(book: Book) -> list[str]:
    """A29 未实现利润抵消: 合并数 = 各主体合计 - 内部交易 - 未实现利润, 且抵消分录自身平衡。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, consolidated_summary, eliminations, load_entities
    from .reports import balance_sheet, income_statement
    from .rules import RuleBook

    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), load_entities(),
                            fx=FxBook.load())
    ledgers = _group_members(ledgers)
    day = date(2026, 12, 31)
    merged = consolidated_summary(book, ledgers, docs, day)

    raw_revenue = raw_cost = raw_inventory = raw_profit = Decimal('0.00')
    for ledger in ledgers.values():
        income = income_statement(book, ledger, day.year, 12)
        for section, rows in income.sections:
            if section == '本年累计':
                for row in rows:
                    raw_revenue += row.amount if row.label in ('营业收入', '主营业务收入') else Decimal(0)
                    raw_cost += row.amount if row.label in ('营业成本', '主营业务成本') else Decimal(0)
        raw_profit += dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)']
        sheet = balance_sheet(book, ledger, day)
        for section, rows in sheet.sections:
            if section == '资产':
                raw_inventory += sum((r.amount for r in rows if '库存商品' in r.label), Decimal(0))

    errs = []
    if merged['revenue'] != raw_revenue - merged['internal_net']:
        errs.append('A29 合并收入 %s ≠ 主体合计 %s - 内部销售 %s'
                    % (merged['revenue'], raw_revenue, merged['internal_net']))
    if merged['inventory'] != raw_inventory - merged['unrealized']:
        errs.append('A29 合并存货 %s ≠ 主体合计 %s - 未实现利润 %s'
                    % (merged['inventory'], raw_inventory, merged['unrealized']))
    if merged['profit'] != raw_profit - merged['unrealized']:
        errs.append('A29 合并利润 %s ≠ 主体合计 %s - 未实现利润 %s'
                    % (merged['profit'], raw_profit, merged['unrealized']))
    lines, _ = eliminations(book, docs, day, ledgers)
    if sum((line.amount for line in lines), Decimal('0.00')) != 0:
        errs.append('A29 抵消分录自身不平')
    return errs


def _group_members(ledgers: dict, group_id: str = 'CN-GROUP') -> dict:
    """取某个合并口径的成员账套 —— 合并只能吃成员, 不能把别的集团、别的币种一起并进来。

    :param ledgers: {主体 id: 账簿}
    :param group_id: 合并口径 id; 未收录时原样返回全部账套
    :return: 只含成员的 {主体 id: 账簿}
    """
    from .consolidation import load_consolidations

    spec = next((s for s in load_consolidations() if s.id == group_id), None)
    if spec is None:
        return dict(ledgers)
    return {k: v for k, v in ledgers.items() if k in spec.members}


def check_a28(book: Book) -> list[str]:
    """A28 内部往来抵消: 各主体内部往来金额相等方向相反, 合并后归零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, consolidated, internal_balances, load_entities
    from .rules import RuleBook

    books = load_entities()
    ledgers = build_ledgers(book, RuleBook.load(), load_documents(FIXTURE), load_flows(), books,
                            fx=FxBook.load())
    ledgers = _group_members(ledgers)
    errs = []
    internal = internal_balances(ledgers)
    total = sum(internal.values(), Decimal('0.00'))
    if total != 0:
        errs.append('A28 内部往来未轧平: %s' % internal)
    if not internal.get('SH-01'):
        errs.append('A28 上海主体没有内部往来余额')
    merged = consolidated(ledgers)
    leftover = {k: v for k, v in merged.items() if k[1] == '内部往来' and v != 0}
    if leftover:
        errs.append('A28 合并后仍有内部往来余额: %s' % leftover)
    return errs


def check_a27(book: Book) -> list[str]:
    """A27 外币折算: 交易日按当日汇率入账; 期末按期末汇率重估, 差额合计 = 期末 - 入账。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all
    from .rules import RuleBook

    rules, fx = RuleBook.load(), FxBook.load()
    ledger = Ledger()
    _importer(book, rules, ledger, fx).import_batch(load_documents(FIXTURE))
    errs = []
    entry = next((v for v in ledger.vouchers if v.doc_id == 'D2019-0918'), None)
    if entry is None:
        return ['A27 外币票据未入账']
    booked = sum((l.amount for l in entry.lines if l.account == '1002'), Decimal('0.00'))
    expected = fx.to_cny(Decimal('1000.00'), date(2019, 9, 18), 'USD')
    if booked != expected:
        errs.append('A27 交易日折算 %s ≠ 原币 × 当日汇率 %s' % (booked, expected))

    close_all(book, ledger, rules=rules, flows=load_flows(), region='310000', fx=fx)
    fx_amount, cny, _ = ledger.fx_positions[('1002', 'USD')]
    target = fx.to_cny(fx_amount, date(2026, 12, 31), 'USD')
    if cny != target:
        errs.append('A27 期末重估后本位币 %s ≠ 原币 × 期末汇率 %s' % (cny, target))
    diffs = sum((l.amount for v in ledger.vouchers if v.memo == '期末汇兑差额调整'
                 for l in v.lines if l.account == '1002'), Decimal('0.00'))
    if diffs != cny - booked:
        errs.append('A27 汇兑差额合计 %s ≠ 期末 %s - 入账 %s' % (diffs, cny, booked))
    return errs


def check_a25(book: Book) -> list[str]:
    """A25 权限与日志: 越权被拒; 操作日志哈希链可校验, 篡改即被识破。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from dataclasses import replace as dc_replace
    from decimal import Decimal

    from .audit_log import AuditLog, PermissionError_
    from .controls import Workflow
    from .ledger import Ledger, Line, Voucher

    log = AuditLog()
    flow = Workflow(Ledger(), log)
    voucher = Voucher(no='人-0100', doc_id='MANUAL-100', date=date(2026, 7, 31), memo='权限测试',
                      lines=(Line('6602', Decimal('10.00')), Line('1002', Decimal('-10.00'))))
    errs = []
    flow.submit(voucher, '张三', role='maker')
    try:
        flow.approve('人-0100', '张三', role='maker')     # 制单员无权审核
        errs.append('A25 制单员越权审核未被拒绝')
    except PermissionError_:
        pass
    flow.approve('人-0100', '李四', role='checker')
    flow.post('人-0100', '王五', role='bookkeeper')

    problems = log.verify()
    if problems:
        errs.append('A25 日志校验失败: %s' % problems)
    if len(log.entries) != 3:
        errs.append('A25 日志条数应为 3, 实际 %d' % len(log.entries))

    tampered = list(log.entries)
    tampered[1] = dc_replace(tampered[1], actor='冒名')
    if not log.verify(tampered):
        errs.append('A25 篡改日志未被识破')
    return errs


def check_a24(book: Book) -> list[str]:
    """A24 多主体: 各自平衡、互不串账；同一期间上海与北京的附加税费口径必须不同。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .filing import of as vat_period
    from .flows import load_flows
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    docs = load_documents(FIXTURE)
    ledgers = build_ledgers(book, RuleBook.load(), docs, load_flows(), load_entities())
    errs = []
    owned = {e.id: {d.id for d in docs if d.entity == e.id} for e in load_entities()}
    for entity_id, ledger in ledgers.items():
        debit, credit = ledger.total()
        if debit != credit:
            errs.append('A24 %s 账不平: 借 %s / 贷 %s' % (entity_id, debit, credit))
        foreign = {v.doc_id for v in ledger.vouchers} - owned[entity_id]
        foreign = {d for d in foreign if not d.startswith(('CLOSE-', 'YEAR-', 'MIGRATE-',
                                                          'SURTAX-', 'DEP-', 'STAMP-', 'TAX-', 'FX-', 'DEFTAX-',
                                                          'OPENING'))}
        if foreign:
            errs.append('A24 %s 账上出现其他主体凭证: %s' % (entity_id, sorted(foreign)[:3]))

    ratios = {}
    for entity_id, ledger in ledgers.items():
        period = vat_period(ledger, 2019, 9)
        surcharges = sum((l.amount for v in ledger.vouchers if v.doc_id == 'SURTAX-201909'
                          for l in v.lines if l.amount > 0), Decimal('0.00'))
        if period and period.payable:
            ratios[entity_id] = (surcharges / period.payable).quantize(Decimal('0.0001'))
    sh, bj = ratios.get('SH-01'), ratios.get('BJ-01')
    if sh is None or bj is None:
        errs.append('A24 缺少主体附加税费样本: %s' % ratios)
    elif not sh < bj:
        errs.append('A24 上海附加税费率 %s 未低于北京 %s(地方口径未生效)' % (sh, bj))
    return errs


def check_a23(book: Book) -> list[str]:
    """A23 岗位分离: 制单与审核不得同一人, 未审核不得入账。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .controls import ControlError, Workflow
    from .ledger import Ledger, Line, Voucher

    ledger = Ledger()
    flow = Workflow(ledger)
    voucher = Voucher(no='人-0001', doc_id='MANUAL-1', date=date(2026, 6, 30), memo='手工调整',
                      lines=(Line('6602', Decimal('100.00'), '调整'), Line('1002', Decimal('-100.00'))))
    errs = []
    flow.submit(voucher, maker='张三')
    try:
        flow.approve('人-0001', '张三')
        errs.append('A23 同一人审核未被拒绝')
    except ControlError:
        flow.approve('人-0001', '李四')
    try:
        flow.submit(voucher, maker='王五')      # 已提交过
        errs.append('A23 重复提交未被拒绝')
    except ControlError:
        pass
    flow.post('人-0001')
    if not any(v.no == '人-0001' and v.maker == '张三' and v.checker == '李四'
               for v in ledger.vouchers):
        errs.append('A23 入账凭证未记录制单/审核人')

    flow2 = Workflow(Ledger())
    flow2.submit(Voucher(no='人-0002', doc_id='MANUAL-2', date=date(2026, 6, 30), memo='未审',
                         lines=(Line('6602', Decimal('1.00')), Line('1002', Decimal('-1.00')))), '甲')
    try:
        flow2.post('人-0002')
        errs.append('A23 未审核凭证被入账')
    except ControlError:
        pass
    return errs


def check_a22(book: Book) -> list[str]:
    """A22 报表格式版本: 同一科目在不同年度格式下的行项目名称随格式通知变化, 取数不变。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .reports import _income_mapping

    errs = []
    old = {r['label']: r['accounts'] for r in _income_mapping(book, date(2006, 12, 31))}
    mid = {r['label']: r['accounts'] for r in _income_mapping(book, date(2018, 12, 31))}
    new = {r['label']: r['accounts'] for r in _income_mapping(book, date(2019, 12, 31))}
    if '主营业务收入' not in old:
        errs.append('A22 2006 年未使用旧格式行项目(主营业务收入)')
    if mid.get('营业税金及附加') != ['6403']:
        errs.append('A22 2018 年"营业税金及附加"未映射 6403')
    if new.get('税金及附加') != ['6403']:
        errs.append('A22 2019 年"税金及附加"未映射 6403')
    if '税金及附加' in mid:
        errs.append('A22 2018 年提前出现 2019 格式行项目')
    if '其他综合收益的税后净额' not in mid:
        errs.append('A22 2014 修订后缺少其他综合收益行')
    if '其他综合收益的税后净额' in old:
        errs.append('A22 2006 格式不应出现其他综合收益行')
    for label in ('其他收益', '信用减值损失', '资产处置收益'):
        if new.get(label) is None:
            errs.append('A22 2019 格式缺少行项目 %s' % label)
    return errs


def check_a20(book: Book) -> list[str]:
    """A20 印花税: 计提额 = 当月签订合同金额 × 0.03%, 且 2016-05 起改列税金及附加。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .assets import load_assets
    from .documents import load_documents, money
    from .flows import load_flows
    from .importer import FIXTURE
    from .ledger import Ledger
    from .period import close_all
    from .rules import RuleBook

    rules, flows = RuleBook.load(), load_flows(org='SH-01')
    contracts = flows[0]
    ledger = Ledger()
    ledger.org = 'SH-01'
    _importer(book, rules, ledger, flows=flows).import_batch(load_documents(FIXTURE))
    close_all(book, ledger, rules=rules, flows=flows, region='310000',
              assets=load_assets(org='SH-01'))
    errs, accounts = [], set()
    for v in ledger.vouchers:
        if v.memo != '计提印花税':
            continue
        signed = [c for c in contracts if (c.signed.year, c.signed.month) == (v.date.year, v.date.month)]
        expected = money(sum((c.amount for c in signed), Decimal('0.00')) * Decimal('0.0003'))
        actual = sum((l.amount for l in v.lines if l.amount > 0), Decimal('0.00'))
        if actual != expected:
            errs.append('A20 %s 印花税 %s ≠ 合同 %s × 0.03%% = %s'
                        % (v.date, actual, len(signed), expected))
        for line in v.lines:
            if line.amount > 0:
                accounts.add(line.account)
    if not accounts & {'5502', '6602', '6403'}:
        errs.append('A20 印花税科目异常: %s' % accounts)
    if not (accounts & {'5502', '6602'}):
        errs.append('A20 缺 2016-05 前计入管理费用的样本')
    if '6403' not in accounts:
        errs.append('A20 缺 2016-05 后计入税金及附加的样本')
    return errs

def check_a19(book: Book) -> list[str]:
    """A19 附注勾稽: 固定资产附注净值 = 报表固定资产 - 累计折旧; 已处置资产在附注中清零。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .ledger import Ledger
    from .notes import fixed_asset_note
    from .period import close_all
    from .rules import RuleBook

    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    close_all(book, ledger, rules=RuleBook.load(), flows=load_flows(), region='310000', fx=FxBook.load())
    as_of = date(2026, 12, 31)
    note_total = sum((Decimal(row[4]) for row in fixed_asset_note(book, ledger, as_of)), Decimal('0.00'))
    report_total = ledger.balance_of('1601', as_of) + ledger.balance_of('1602', as_of)
    errs = []
    if note_total != report_total:
        errs.append('A19 附注固定资产净值 %s ≠ 报表 %s' % (note_total, report_total))
    for row in fixed_asset_note(book, ledger, as_of):
        if row[0] == 'FA-002' and (row[2], row[3], row[4]) != ('0.00', '0.00', '0.00'):
            errs.append('A19 已处置资产 FA-002 未在附注中清零: %s' % row)
    return errs

def check_a18(book: Book) -> list[str]:
    """A18 资产处置: 原值/已提折旧全额转出、清理科目结平、处置后不再计提。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .assets import load_assets
    from .documents import load_documents
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    docs = {d.id: d for d in load_documents(FIXTURE)}
    ledger = Ledger()
    _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    errs = []
    for voucher in ledger.vouchers:
        doc = docs.get(voucher.doc_id)
        if not doc or doc.event != 'disposal':
            continue
        debit_acc = sum((l.amount for l in voucher.lines if l.sub == '' and l.account == '1602'), 0)
        credit_fa = -sum((l.amount for l in voucher.lines if l.account == '1601'), 0)
        if debit_acc != doc.accumulated:
            errs.append('A18 %s 转出折旧 %s ≠ 已提 %s' % (doc.id, debit_acc, doc.accumulated))
        if credit_fa != doc.origin:
            errs.append('A18 %s 转出原值 %s ≠ %s' % (doc.id, credit_fa, doc.origin))
    if ledger.balance_of('1606') != 0:
        errs.append('A18 固定资产清理未结平: %s' % ledger.balance_of('1606'))
    for asset in load_assets():
        if asset.disposed and asset.monthly_at(asset.disposed.year, asset.disposed.month) != 0:
            errs.append('A18 %s 处置当月仍在计提折旧' % asset.id)
    return errs

def check_a17(book: Book) -> list[str]:
    """A17 票据更正: 已结账须显式反结账; 红冲保留原凭证, 损益经以前年度损益调整转出且账平。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from decimal import Decimal

    from .correction import CorrectionError, apply
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE
    from .replay import build
    from .rules import RuleBook

    rules, flows = RuleBook.load(), load_flows()
    docs = load_documents(FIXTURE)
    ledger = build(book, rules, docs, flows, region='310000')
    originals = {v.no for v in ledger.vouchers if v.doc_id == 'D2019-0618'}
    errs = []
    try:
        apply(book, rules, ledger, docs, 'D2019-0618', {'amount': Decimal('2260.00')},
              '录错', flows=flows, region='310000')
        errs.append('A17 已结账期间未拦截直接更正')
    except CorrectionError:
        pass

    rec = apply(book, rules, ledger, docs, 'D2019-0618', {'amount': Decimal('2260.00')},
                '发票金额录错', reopen=True, flows=flows, region='310000')
    if rec.mode != 'reversal':
        errs.append('A17 已结账期间未走红冲路径: %s' % rec.mode)
    if not originals <= {v.no for v in ledger.vouchers}:
        errs.append('A17 原凭证被删除(应保留)')
    last = max(v.date for v in ledger.vouchers)
    pnl = sum((ledger.balance_of(a.code) for a in book.coa(last) if a.category == '损益'),
              Decimal('0.00'))
    if pnl != 0:
        errs.append('A17 更正后损益未结平: %s' % pnl)
    if ledger.balance_of('6901') != 0:
        errs.append('A17 以前年度损益调整未转出: %s' % ledger.balance_of('6901'))
    debit, credit = ledger.total()
    if debit != credit:
        errs.append('A17 更正后账不平: 借 %s / 贷 %s' % (debit, credit))
    return errs

def check_a9(book: Book) -> list[str]:
    """A9 重放一致: 反结账到 2019 年后重算, 结果必须与全量重算逐位一致。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE
    from .replay import replay_matches
    from .rules import RuleBook

    ok, msg = replay_matches(book, RuleBook.load(), load_documents(FIXTURE),
                             date(2019, 1, 1), load_flows(), region='310000')
    return [] if ok else ['A9 %s' % msg]

def check_a16(book: Book) -> list[str]:
    """A16 进项转出: 转出额 = 原票进项 × 比例, 且凭证贷方为"进项税额转出"。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .documents import load_documents
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    docs = {d.id: d for d in load_documents(FIXTURE)}
    ledger = Ledger()
    report = _importer(book, RuleBook.load(), ledger).import_batch(load_documents(FIXTURE))
    errs = []
    for voucher in report.accepted:
        doc = docs[voucher.doc_id]
        if doc.event != 'input_transfer':
            continue
        source = docs.get(doc.source_doc)
        if source is None:
            errs.append('A16 转出 %s 引用了不存在的原票' % doc.id)
            continue
        if doc.amount != source.tax * doc.ratio:
            errs.append('A16 转出 %s 金额 %s ≠ 原票进项 %s × %s'
                        % (doc.id, doc.amount, source.tax, doc.ratio))
        if not any('进项税额转出' in l.sub and l.amount < 0 for l in voucher.lines):
            errs.append('A16 转出 %s 缺少贷方"进项税额转出"' % doc.id)
    return errs

def _importer(book: Book, rules, ledger, fx=None, flows=None):
    """按默认口径装配导入器: 未给汇率簿与流量时各自从档案装载。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :param rules: 规则书
    :param ledger: 目标账簿
    :param fx: 汇率簿; 不给则 FxBook.load()
    :param flows: 合同与收付流量; 不给则 load_flows()
    :return: 装配好的 Importer
    """
    from .flows import load_flows
    from .fx import FxBook
    from .importer import Importer
    return Importer(book, rules, ledger, flows=flows or load_flows(),
                    fx=fx or FxBook.load())

def check_a6(book: Book) -> list[str]:
    """A6 四流一致: 合同/发票/付款 的金额、日期、主体可对齐。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .documents import load_documents
    from .flows import load_flows, reconcile
    from .importer import FIXTURE

    from .ledger import Ledger
    from .rules import RuleBook

    contracts, payments = load_flows()
    docs = [d for d in load_documents(FIXTURE) if d.contract]
    errs = ['A6 %s: %s' % (i.subject, i.reason) for i in reconcile(docs, contracts, payments)]

    # 反向守卫: 入了账的采买票, 不得是"该有合同却没有"的那一类
    rules = RuleBook.load()
    ledger = Ledger()
    report = _importer(book, rules, ledger).import_batch(load_documents(FIXTURE))
    by_id = {d.id: d for d in load_documents(FIXTURE)}
    for v in report.accepted:
        d = by_id[v.doc_id]
        if not d.contract and rules.of(d.event).policy.contract_required(d.purpose, d.kind):
            errs.append('A6 票据 %s 无合同却已入账' % d.id)
    return errs

def check_a7(book: Book) -> list[str]:
    """A7 稽查断言: 当期断言集必须全通过。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    from .audit import AuditBook
    from .documents import load_documents
    from .importer import FIXTURE, Importer
    from .ledger import Ledger
    from .rules import RuleBook

    rules = RuleBook.load()
    docs = load_documents(FIXTURE)
    ledger = Ledger()
    Importer(book, rules, ledger).import_batch(docs)
    return ['A7 %s' % p for p in AuditBook.load().run(docs, ledger.vouchers, rules)]

def _run_fixture(book: Book):
    """用示例票据把导入管线跑一遍, 供 A4/A8 检查。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: (账簿, 导入器, 首次导入报告, 示例票据)
    """
    from .documents import load_documents
    from .importer import FIXTURE
    from .ledger import Ledger
    from .rules import RuleBook

    ledger = Ledger()
    importer = _importer(book, RuleBook.load(), ledger)
    docs = load_documents(FIXTURE)
    first = importer.import_batch(docs)
    return ledger, importer, first, docs

def check_a4(book: Book) -> list[str]:
    """借贷平衡: 逐凭证平衡, 全账借贷合计相等。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    ledger, _, first, _ = _run_fixture(book)
    errs = ['A4 凭证不平: %s' % v.no for v in ledger.vouchers if not v.balanced]
    debit, credit = ledger.total()
    if debit != credit:
        errs.append('A4 全账不平: 借 %s / 贷 %s' % (debit, credit))
    if not first.accepted:
        errs.append('A4 示例票据一张都没入账')
    return errs

def check_a8(book: Book) -> list[str]:
    """幂等: 同一批票据重放, 不得新增任何凭证。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 错误信息列表, 空列表表示该项通过
    """
    ledger, importer, _, docs = _run_fixture(book)
    before = len(ledger.vouchers)
    again = importer.import_batch(docs)
    errs = []
    if again.accepted:
        errs.append('A8 重放新增凭证 %d 张' % len(again.accepted))
    if len(ledger.vouchers) != before:
        errs.append('A8 重放后凭证数变化 %d -> %d' % (before, len(ledger.vouchers)))
    return errs

def unverified(book: Book) -> list[str]:
    """未核实契约: 按制度分组给数量与前几个例子。

    逐条列几百行没人看, 也看不出是哪一批没核; 分组后一眼能看出是某张科目表整体缺原件,
    还是零散几条漏标。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 未核实项说明列表, 空列表表示全部已核
    """
    out = []
    for regime in book.regimes:
        bad = [a for a in book.coa_of(regime.id) if not a.verified]
        if not bad:
            continue
        sample = '、'.join('%s %s' % (a.code, a.name) for a in bad[:3])
        out.append('科目 %d 条（%s）: %s%s' % (len(bad), regime.id, sample,
                                             ' …' if len(bad) > 3 else ''))
    out += ['税率 %s' % t.id for t in book.taxes if not t.verified]
    out += ['票种 %s' % d.id for d in book.doc_kinds if not d.verified]
    return out

def assumed_codes(book: Book) -> list:
    """名称有原文、4 位编号是本系统自定的科目: 不算未核实, 但也不能当成原文给的编号引用。

    :param book: 契约书(制度 / 科目 / 税率 / 票种)
    :return: 排序去重后的科目清单, 每条形如「1101 库存现金」
    """
    out = []
    for regime in book.regimes:
        for account in book.coa_of(regime.id):
            if account.verified and account.code_source:
                out.append('%s %s' % (account.code, account.name))
    return sorted(set(out))


def main() -> int:
    """跑全部检查并打印结果, 顺带列出编号自定与未核实的契约。

    :return: 退出码, 0 表示全部通过, 1 表示有失败项
    """
    book = Book.load()
    failed = 0
    for name, fn in CHECKS:
        try:
            errs = fn(book)
        except Exception as e:      # 检查本身崩了也必须显形, 不能从输出里消失
            errs = ['检查执行失败: %s: %s' % (type(e).__name__, e)]
        print('[%s] %s' % ('FAIL' if errs else ' OK ', name))
        for e in errs:
            print('   - %s' % e)
        failed += bool(errs)
    assumed = assumed_codes(book)
    if assumed:
        print('[INFO] 科目编号自定 %d 条（原文只给名称与核算内容）: %s%s'
              % (len(assumed), '、'.join(assumed[:3]), ' …' if len(assumed) > 3 else ''))
    todo = unverified(book)
    if todo:
        print('[WARN] 未核实契约 %d 条:' % len(todo))
        for item in todo:
            print('   - %s' % item)
    print('制度 %d 个 / 科目 %d 项 / 税率 %d 档 / 票种 %d 个'
          % (len(book.regimes),
             sum(len(book.coa(r.span.start, industry=r.industry)) for r in book.regimes),
             len(book.taxes), len(book.doc_kinds)))
    return 1 if failed else 0


CHECKS = [('A0 制度/税率连续', lambda b: check_regime_coverage(b) + check_tax_coverage(b)),
          ('A1 as-of 越界', check_a1),
          ('A2 禁用科目', check_a2),
          ('A3 出处覆盖', check_a3),
          ('A4 借贷平衡', check_a4),
          ('A5 跨期连续', check_a5),
          ('A6 四流一致', check_a6),
          ('A7 稽查断言', check_a7),
          ('A8 幂等重放', check_a8),
          ('A9 重放一致', check_a9),
          ('A10 票种时效', check_a10),
          ('A11 地方政策越权', check_a11),
          ('A12 报表勾稽', check_a12),
          ('A13 附加税费', check_a13),
          ('A14 申报口径', check_a14),
          ('A15 折旧', check_a15),
          ('A16 进项转出', check_a16),
          ('A17 票据更正', check_a17),
          ('A18 资产处置', check_a18),
          ('A19 附注勾稽', check_a19),
          ('A20 印花税', check_a20),
          ('A21 申报表勾稽', check_a21),
          ('A22 报表格式版本', check_a22),
          ('A23 岗位分离', check_a23),
          ('A24 多主体', check_a24),
          ('A25 权限与日志', check_a25),
          ('A26 导出', check_a26),
          ('A27 外币折算', check_a27),
          ('A28 内部往来抵消', check_a28),
          ('A29 未实现利润抵消', check_a29),
          ('A30 外币应收', check_a30),
          ('A31 多年度勾稽', check_a31),
          ('A32 外币应付', check_a32),
          ('A33 附注表格化', check_a33),
          ('A34 合并多年度', check_a34),
          ('A35 持久化', check_a35),
          ('A36 期初余额', check_a36),
          ('A37 现金流量表', check_a37),
          ('A38 所得税', check_a38),
          ('A39 附注文字披露', check_a39),
          ('A40 接口层', check_a40),
          ('A41 递延所得税', check_a41),
          ('A42 身份与账套权限', check_a42),
          ('A43 并发写入', check_a43),
          ('A44 多币种账套', check_a44),
          ('A45 合并折算', check_a45),
          ('A46 注册地与本币', check_a46),
          ('A47 列报币种', check_a47),
          ('A48 内部报表口径', check_a48),
          ('A49 管理币种报表', check_a49),
          ('A50 报表切币种', check_a50),
          ('A51 接口币种', check_a51),
          ('A52 合并两表', check_a52),
          ('A53 科目时点', check_a53),
          ('A54 格式适用范围', check_a54),
          ('A55 属地时点', check_a55),
          ('A56 辅助核算', check_a56),
          ('A57 损益分类', check_a57),
          ('A58 分类勾稽', check_a58),
          ('A59 2027口径', check_a59),
          ('A60 2027分层', check_a60),
          ('A61 2027资产负债表', check_a61),
          ('A62 2019资产负债表', check_a62),
          ('A63 合并现金流', check_a63),
          ('A64 内部收付抵消', check_a64),
          ('A65 汇率变动影响', check_a65),
          ('A66 汇率影响行契约', check_a66),
          ('A67 净投资分流', check_a67),
          ('A68 利润表汇兑差额', check_a68),
          ('A69 期间口径', check_a69),
          ('A70 现金流期间', check_a70),
          ('A71 期间覆盖', check_a71),
          ('A72 合并成员校验', check_a72),
          ('A73 主体画像', check_a73),
          ('A74 申报期间', check_a74),
          ('A75 申报接口季度', check_a75),
          ('A76 生命周期', check_a76),
          ('A77 分类词表', check_a77),
          ('A78 准则与科目表', check_a78),
          ('A79 小企业科目映射', check_a79),
          ('A80 小企业全链路', check_a80),
          ('A81 终止经营', check_a81),
          ('A82 2027附注', check_a82),
          ('A83 汇率元数据', check_a83),
          ('A84 汇率来源', check_a84),
          ('A85 合并现金流附注', check_a85),
          ('A86 注销清算', check_a86),
          ('A87 吸收合并划转', check_a87),
          ('A88 只读资源接口', check_a88),
          ('A89 持有待售', check_a89),
          ('A90 导出期间', check_a90),
          ('A91 归母少数股东', check_a91),
          ('A92 合并报表NCI行', check_a92),
          ('A93 购买法商誉', check_a93),
          ('A94 期中取得', check_a94),
          ('A95 全处置', check_a95),
          ('A96 保留股权', check_a96),
          ('A97 投资收益列报', check_a97),
          ('A98 商誉减值', check_a98),
          ('A99 权益变动表', check_a99),
          ('A100 合并权益变动表', check_a100),
          ('A101 现金流明细', check_a101),
          ('A102 合并现金流明细', check_a102),
          ('A103 境外经营处置', check_a103),
          ('A104 关联方附注', check_a104),
          ('A105 或有事项附注', check_a105),
          ('A106 日后事项附注', check_a106),
          ('A107 分部报告', check_a107),
          ('A108 完整商誉', check_a108),
          ('A109 合并导出', check_a109),
          ('A110 多层权益变动表', check_a110),
          ('A111 待售转回与出售', check_a111),
          ('A112 含负债的处置组', check_a112),
          ('A113 合并税额不抵消', check_a113),
          ('A114 成分归属', check_a114),
          ('A115 退出持有待售', check_a115),
          ('A116 未实现利润结存比例', check_a116),
          ('A117 每股收益', check_a117),
          ('A118 比较期间每股收益', check_a118),
          ('A119 合并每股收益', check_a119),
          ('A120 1993 工业企业制度', check_a120),
          ('A121 1993 商品流通制度', check_a121),
          ('A122 1993 旅游饮食服务制度', check_a122),
          ('A123 1993 施工企业制度', check_a123),
          ('A124 1993 房地产开发制度', check_a124),
          ('A125 1993 交通运输制度', check_a125),
          ('A126 1993 铁路运输制度', check_a126),
          ('A127 1993 农业企业制度', check_a127),
          ('A128 1993 对外经济合作制度', check_a128),
          ('A129 1993 民航制度', check_a129),
          ('A130 1993 邮电制度', check_a130),
          ('A131 1993 金融(银行)制度', check_a131),
          ('A132 1993 金融(金融性公司)制度', check_a132),
          ('A133 外商投资参照行业', check_a133),
          ('A134 行业映射完整性', check_a134),
          ('A135 2001 制度报表格式', check_a135),
          ('A136 1993→2001 迁移', check_a136),
          ('A137 迁移表与行业特有科目', check_a137),
          ('A138 金融 1993→49 号条文项目', check_a138),
          ('A139 行业办法科目继承', check_a139),
          ('A140 跨制度切换拦截搁浅余额', check_a140),
          ('A141 企业自设科目', check_a141),
          ('A142 施工 1993→2001 迁移', check_a142),
          ('A143 民航 1993→2001→2003', check_a143),
          ('A144 到期期限重分类(资产)', check_a144),
          ('A145 到期期限重分类(负债)', check_a145),
          ('A146 成本类科目进资产负债表', check_a146),
          ('A147 维度汇总(一维/二维)', check_a147),
          ('A148 民航企01 矩阵', check_a148),
          ('A149 民航企22 表内公式', check_a149),
          ('A150 民航企20 收入采集', check_a150),
          ('A151 民航企22 成本分摊', check_a151),
          ('A152 业务量数据', check_a152),
          ('A153 民航企22 端到端', check_a153),
          ('A154 民航企03 运输成本表', check_a154),
          ('A155 民航企07/08/09 费用表', check_a155),
          ('A156 22 表成本项对照', check_a156),
          ('A157 民航企04/06', check_a157),
          ('A158 民航企05 间接营运费用', check_a158),
          ('A159 民航企02 主营业务收入', check_a159),
          ('A160 演示账套端到端', check_a160),
          ('A161 民航企10 其他业务与营业外', check_a161),
          ('A162 民航企12 机型收支', check_a162),
          ('A163 民航企15 借款表', check_a163),
          ('A164 民航企16 固定资产与生产指标', check_a164),
          ('A165 民航企21 业务量采集', check_a165),
          ('A166 民航企13 任务成本', check_a166),
          ('A167 民航企11 收入水平', check_a167),
          ('A168 期间取数(季度)', check_a168),
          ('A169 民航企14 工资总额及工资基金(46 行)', check_a169),
          ('A170 报表勾稽(表内等式)', check_a170),
          ('A171 民航企16 架数与比率', check_a171),
          ('A172 跨表勾稽', check_a172),
          ('A173 民航企01 机场服务按业务取数', check_a173),
          ('A174 部分处置只结转已处置份额的折算差额', check_a174),
          ('A175 未分配利润按各期平均汇率累计', check_a175),
          ('A176 期初余额按结转日汇率折算', check_a176),
          ('A177 不丧失控制权的部分处置', check_a177),
          ('A178 科目身份层 key/别名', check_a178),
          ('A179 规则里的科目引用同期存在', check_a179),
          ('A180 按名称与关键字检索科目', check_a180),
          ('A181 COA 本体投影等价回放', check_a181),
          ('A182 证券两套制度与会证 01/02', check_a182),
          ('A183 证券 2019 起会金融 01/02', check_a183),
          ('A184 保险中介 2004 办法', check_a184),
          ('A185 教育费附加费率沿革', check_a185),
          ('A186 铁路 2004 报表披露', check_a186),
          ('A187 电信会企02附表4/5', check_a187),
          ('A188 本体与层级表同步', check_a188),
          ('A189 保险公司 2023 格式', check_a189),
          ('A190 电信分部报表', check_a190),
          ('A191 证券会证03 现金流量表', check_a191),
          ('A192 证券资产减值准备明细表', check_a192),
          ('A193 证券利润分配表', check_a193),
          ('A194 证券分部报表', check_a194),
          ('A195 证券受托投资管理业务表', check_a195),
          ('A196 证券所有者权益增减变动表', check_a196),
          ('A197 地方教育附加省级口径', check_a197),
          ('A198 证券会证03(1999 版)', check_a198),
          ('A199 证券会金融03', check_a199),
          ('A200 净投资折算差额转回', check_a200),
          ('A201 会保险03(保险公司版)', check_a201),
          ('A202 会证股分部营业利润和资产表', check_a202),
          ('A203 会证股 01/02', check_a203),
          ('A204 会证股附表1', check_a204),
          ('A205 会证合01', check_a205),
          ('A206 会证合02/03', check_a206),
          ('A207 会金融04(证券版)', check_a207),
          ('A208 会证合附表1/会保险04', check_a208),
          ('A209 会金融银行版', check_a209),
          ('A210 会金融保险版', check_a210),
          ('A211 民航利润分配表', check_a211),
          ('A212 民航应上交及应弥补款项表', check_a212),
          ('A213 报表映射键语义化', check_a213),
          ('A214 个体工商户会计制度', check_a214),
          ('A215 附加税费起征点与减免', check_a215),
          ('A216 会金融03(银行版)', check_a216),
          ('A217 会金融03(保险版)', check_a217),
          ('A218 会金融04(银行版)', check_a218)]


if __name__ == '__main__':
    sys.exit(main())
