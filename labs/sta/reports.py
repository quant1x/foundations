# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表: 资产负债表与利润表。

列报口径随制度变, 所以利润表的行项目映射放在 `data/report/<regime>.yaml`,
不写死在代码里。资产负债表按科目类别归集, 但对借方余额的负债科目做重分类
(应交税费借方余额是留抵税额, 列在资产侧, 不冲减负债)。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Sequence

import yaml

from .asof import Period
from .contracts import Book
from .documents import money
from .ledger import Ledger

REPORT_DIR = Path(__file__).parent / 'data' / 'report'
CLOSING_PREFIX = ('CLOSE-', 'YEAR-', 'MIGRATE-')


@dataclass(frozen=True)
class Row:
    label: str
    amount: Decimal


@dataclass(frozen=True)
class Report:
    title: str
    sections: tuple[tuple[str, tuple[Row, ...]], ...]
    totals: tuple[Row, ...]

    def render(self) -> str:
        out = [self.title]
        for name, rows in self.sections:
            out.append('  %s' % name)
            for r in rows:
                out.append('    %-24s %14s' % (r.label, r.amount))
            out.append('    %-24s %14s' % ('%s合计' % name, sum((r.amount for r in rows), Decimal('0.00'))))
        out.append('  ' + '  '.join('%s %s' % (r.label, r.amount) for r in self.totals))
        return '\n'.join(out)


def _balance_mapping(book: Book, as_of: date, listing: str = 'non_listed',
                     adoption: str = '', regime: str = 'cas',
                     industry: str = '') -> dict | None:
    import yaml as _yaml
    fmt = _format_of(book, as_of, listing, adoption, regime, industry)
    if not fmt.get('balance'):
        return None
    path = REPORT_DIR / str(fmt['balance'])
    return _yaml.safe_load(path.read_text(encoding='utf-8')) if path.exists() else None


def balance_sheet(book: Book, ledger: Ledger, as_of: date, balances=None,
                  oci: Decimal | None = None, title: str | None = None,
                  extra_assets=()) -> Report:
    """资产负债表: 负债类科目出现借方余额时重分类到资产侧(留抵税额)。

    `balances` 是"科目 -> 金额"的只读视图, 供管理币种/列报币种展示使用;
    不传时直接从账簿取数。`extra_assets` 是外部送入的资产列项(如合并时按主体划分出来、
    不与其他主体应交税费抵消的留抵税额), 只加在资产侧, 不参与科目映射。
    """
    regime = ledger.accounting_regime(as_of)
    mapping = _balance_mapping(book, as_of, getattr(ledger, 'listing', 'non_listed'),
                               getattr(ledger, 'adoption', ''), regime,
                               getattr(ledger, 'industry', '')) \
        if balances is None else None
    if mapping:
        return _mapped_balance(book, ledger, as_of, mapping, oci, title)
    buckets: dict[str, list[Row]] = {'资产': [], '负债': [], '所有者权益': []}
    for acc in ledger.coa(book, as_of):
        if acc.category not in buckets:
            continue
        balance = balances.get(acc.code, Decimal('0.00')) if balances is not None \
            else ledger.balance_of(acc.code, as_of)
        if balance == 0:
            continue
        if acc.category == '资产':
            if acc.direction == '贷':
                # 备抵科目(累计折旧、坏账准备): 贷方余额冲减资产, 不能挪到负债
                buckets['资产'].append(Row(acc.name, balance))
            elif balance > 0:
                buckets['资产'].append(Row(acc.name, balance))
            else:
                buckets['负债'].append(Row('%s(贷方余额)' % acc.name, -balance))
        elif balance > 0 and acc.category == '负债' \
                and ('应交税费' in acc.name or '应交税金' in acc.name):
            # 应交税费的借方余额是留抵税额, 列在资产侧, 不冲减负债
            buckets['资产'].append(Row('%s(留抵税额)' % acc.name, balance))
        else:
            # 负债/权益按贷方为正列示: 借方余额(累计亏损)自然成负数, 仍是本类减项
            buckets[acc.category].append(Row(acc.name, -balance))

    if oci:
        buckets['所有者权益'].append(Row('外币报表折算差额', -oci))
    for label, amount in extra_assets:
        if amount:
            buckets['资产'].append(Row(label, amount))
    assets = sum((r.amount for r in buckets['资产']), Decimal('0.00'))
    liabilities = sum((r.amount for r in buckets['负债']), Decimal('0.00'))
    equity = sum((r.amount for r in buckets['所有者权益']), Decimal('0.00'))
    return Report(title=title or ('资产负债表 %s' % as_of),
                  sections=tuple((k, tuple(v)) for k, v in buckets.items()),
                  totals=(Row('资产合计', assets), Row('负债合计', liabilities),
                          Row('所有者权益合计', equity),
                          Row('负债和所有者权益合计', liabilities + equity)))


def _format_of(book: Book, day: date, listing: str = 'non_listed',
               adoption: str = '', regime: str = 'cas',
               industry: str = '') -> dict:
    """报表格式按时点解析, 与会计制度版本解耦(格式通知与准则修订不同步)。"""
    if regime == 'small_enterprise':
        # 小企业准则自带报表格式, 不参与 CAS 的格式通知时间轴
        return {'id': 'fmt_small', 'income': 'small_income.yaml',
                'balance': 'small_balance.yaml', 'basis': 'small'}
    path = REPORT_DIR / 'formats.yaml'
    rows = yaml.safe_load(path.read_text(encoding='utf-8')) or []
    matches = []
    for row in rows:
        span = row['effective']
        start = span['from'] if isinstance(span['from'], date) else date.fromisoformat(str(span['from']))
        end_raw = span.get('to')
        end = None if not end_raw else (end_raw if isinstance(end_raw, date) else date.fromisoformat(str(end_raw)))
        if not (start <= day and (end is None or day <= end)):
            continue
        wanted_industry = row.get('industry')
        if wanted_industry and wanted_industry != industry:
            continue
        scope = row.get('scope', 'all')
        listed = listing != 'non_listed'
        if scope not in ('all', listing, 'listed'):
            continue
        if scope == 'listed' and not listed:
            continue
        wanted = row.get('adoption')
        if wanted and adoption != wanted:
            continue
        matches.append(row)
    if not matches:
        raise ValueError('%s 没有适用的报表格式' % day)
    matches.sort(key=lambda r: (0 if r.get('industry') else 1,
                                0 if r.get('scope') not in (None, 'all') else 1,
                                0 if r.get('scope') == 'listed' else 1,
                                0 if r.get('adoption') else 1,
                                0 if r.get('basis') else 1))
    return matches[0]


def _income_mapping(book: Book, day: date, listing: str = 'non_listed',
                    adoption: str = '', regime: str = 'cas',
                    industry: str = '') -> list[dict]:
    fmt = _format_of(book, day, listing, adoption, regime, industry)
    path = REPORT_DIR / str(fmt['income'])
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    return raw.get('income') or []


def _sum_range(ledger: Ledger, codes: Sequence[str], start: date, end: date,
               aux: str | None = None) -> Decimal:
    total = Decimal('0.00')
    for v in ledger.vouchers:
        if not (start <= v.date <= end) or v.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in v.lines:
            if line.account not in codes:
                continue
            if aux and aux not in (getattr(line, 'aux', ()) or ()):
                continue
            total += line.amount
    return total


def income_statement(book: Book, ledger: Ledger, year: int, month: int = 12,
                     rate: Decimal = Decimal('1'),
                     period: Period | None = None,
                     rate_ytd: Decimal | None = None,
                     since: date | None = None,
                     until: date | None = None) -> Report:
    """利润表: 本期与本年累计两栏。`rate`/`rate_ytd` 仅用于展示币种折算。

    `period` 决定"本期"是哪一段: 月度、季度、半年、年度或企业生命周期末段都只是不同的
    起止日; 不给时按 `year/month` 取整月, 保持原有调用方式不变。期间越短, 本期与累计的
    平均汇率差得越远, 所以两栏各给一个折算率, `rate_ytd` 缺省时与 `rate` 相同。
    """
    import calendar as _cal

    ytd_rate = rate if rate_ytd is None else rate_ytd
    if period is None:
        end = date(year, month, _cal.monthrange(year, month)[1])
        start = date(year, month, 1)
        label = '%d-%02d' % (year, month)
    else:
        start, end = period.start, period.end
        year, month = end.year, end.month
        label = str(period)
    if since is not None:
        start = max(start, since)
    if until is not None:
        end = min(end, until)
    fmt = _format_of(book, end, getattr(ledger, 'listing', 'non_listed'),
                     getattr(ledger, 'adoption', ''), ledger.accounting_regime(end),
                     getattr(ledger, 'industry', ''))
    if fmt.get('basis') == 'classified':
        return _classified_income(book, ledger, year, month, rate, period, since,
                                  until)
    year_start = date(end.year, 1, 1)
    if since is not None:
        year_start = max(year_start, since)

    rows_cur, rows_ytd = [], []
    income = {'cur': Decimal('0.00'), 'ytd': Decimal('0.00')}
    expense = {'cur': Decimal('0.00'), 'ytd': Decimal('0.00')}
    for item in _income_mapping(book, end, getattr(ledger, 'listing', 'non_listed'),
                                getattr(ledger, 'adoption', ''),
                                ledger.accounting_regime(end),
                                getattr(ledger, 'industry', '')):
        codes = [str(c) for c in item.get('accounts') or ()]
        credit_side = item.get('side') == 'credit'
        sign = -1 if credit_side else 1
        aux = item.get('aux')
        cur = sign * _sum_range(ledger, codes, start, end, aux)
        ytd = sign * _sum_range(ledger, codes, year_start, end, aux)
        row_label = str(item.get('label', ','.join(codes)))
        rows_cur.append(Row(row_label, money((cur if cur else Decimal('0.00')) * rate)))
        rows_ytd.append(Row(row_label, money((ytd if ytd else Decimal('0.00')) * ytd_rate)))
        if not item.get('memo'):
            bucket = income if credit_side else expense
            bucket['cur'] += cur
            bucket['ytd'] += ytd
    # 终止经营是列报口径: 作为"其中"行单独披露, 不重复计入收入/费用合计
    def discontinued(start_day: date, end_day: date) -> Decimal:
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start_day <= voucher.date <= end_day) \
                    or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if '终止经营' in (getattr(line, 'aux', ()) or ()):
                    total -= line.amount
        return money(total)

    term_cur = discontinued(start, end)
    term_ytd = discontinued(year_start, end)
    if term_cur:
        rows_cur.append(Row('其中：终止经营损益', money(term_cur * rate)))
    if term_ytd:
        rows_ytd.append(Row('其中：终止经营损益', money(term_ytd * rate)))
    title = '利润表 %s' % label
    return Report(title=title,
                  sections=(('本期', tuple(rows_cur)), ('本年累计', tuple(rows_ytd))),
                  totals=tuple(Row(name, money(amount * quote)) for name, amount, quote in (
                      ('收入合计(本期)', income['cur'], rate),
                      ('成本费用合计(本期)', expense['cur'], rate),
                      ('净利润(本期)', income['cur'] - expense['cur'], rate),
                      ('净利润(本年累计)', income['ytd'] - expense['ytd'], ytd_rate))))


def main() -> int:
    from decimal import Decimal as D

    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE, Importer
    from .period import close_all, open_books
    from .rules import RuleBook

    book, ledger = Book.load(), Ledger()
    Importer(book, RuleBook.load(), ledger, flows=load_flows()).import_batch(load_documents(FIXTURE))
    open_books(book, ledger, date(2006, 1, 1), D('100000.00'))
    close_all(book, ledger)
    last = max(v.date for v in ledger.vouchers)
    print(balance_sheet(book, ledger, last).render())
    print()
    print(income_statement(book, ledger, last.year, last.month).render())
    return 0


if __name__ == '__main__':
    sys.exit(main())


def profit_by_class(book: Book, ledger: Ledger, year: int, month: int = 12,
                    period: Period | None = None,
                    since: date | None = None,
                    until: date | None = None) -> dict:
    """按损益类别汇总: 经营/投资/筹资/所得税/终止经营(贷方为正)。

    `period` 给出时按该区间取数; 缺省为年初至 `year/month` 月末(年度累计口径)。
    """
    import calendar as _cal

    if period is None:
        end = date(year, month, _cal.monthrange(year, month)[1])
        start = date(year, 1, 1)
    else:
        start, end = period.start, period.end
    mapping = {a.code: a.pl_class for a in ledger.coa(book, end) if a.category == '损益'}
    classes = {k: Decimal('0.00') for k in ('经营', '投资', '筹资', '所得税', '终止经营')}
    for v in ledger.vouchers:
        if not (start <= v.date <= end) or v.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in v.lines:
            cls = '终止经营' if '终止经营' in line.aux else mapping.get(line.account)
            if cls:
                classes[cls] -= line.amount
    return {k: money(v) for k, v in classes.items()}


def _classified_income(book: Book, ledger: Ledger, year: int, month: int,
                       rate: Decimal, period: Period | None = None,
                       since: date | None = None,
                       until: date | None = None) -> Report:
    classes = {k: money(v * rate)
               for k, v in profit_by_class(book, ledger, year, month, period,
                                           since, until).items()}
    op = classes['经营']
    op_inv = money(op + classes['投资'])
    cont = money(op_inv + classes['筹资'])
    before = money(cont + classes['终止经营'])
    net = money(before + classes['所得税'])
    rows = tuple(Row(k, v) for k, v in classes.items() if v != 0)
    return Report(title='利润表(分类口径) %s' % (period or '%d-%02d' % (year, month)),
                  sections=(('损益类别', rows),),
                  totals=(Row('经营利润', op), Row('经营及投资利润', op_inv),
                          Row('持续经营利润', cont), Row('利润总额', before),
                          Row('净利润', net)))


def _mapped_balance(book: Book, ledger: Ledger, as_of: date, mapping: dict,
                    oci, title) -> Report:
    """按报表项目归集, 并承接旧口径的重分类: 资产贷方余额转负债、应交税费借方余额转资产。"""
    order = {'assets': [], 'liabilities': [], 'equity': []}
    item_of = {}
    present = {acc.code for acc in ledger.coa(book, as_of)}
    for key in order:
        for item in mapping.get(key) or []:
            codes = [str(c) for c in item.get('accounts') or ()]
            # 科目在本期科目表里根本不存在时整行不列示: 分行业/增设科目(如外商投资的三金)
            # 只在适用的账套上出现, 普通账套不会多出一排 0.00
            if codes and not (present & set(codes)):
                continue
            label = str(item['label'])
            order[key].append(label)
            for code in codes:
                item_of[code] = (key, label)

    sums = {k: {l: Decimal('0.00') for l in order[k]} for k in order}
    other = {k: {} for k in order}
    extensions = getattr(ledger, 'extensions', {})

    for acc in ledger.coa(book, as_of):
        balance = ledger.balance_of(acc.code, as_of)
        if not balance:
            continue
        # 企业自设科目进不了报表行, 按登记的 parent 归并到法定科目
        code = extensions[acc.code].parent if acc.code in extensions else acc.code
        if acc.category in ('资产', '成本'):
            # 成本类科目期末余额是未完工成本, 按存货列示; 之前直接跳过, 会让资产少一块
            if acc.direction == '贷' or balance > 0:
                key, value = 'assets', balance
            else:
                key, value = 'liabilities', -balance
        elif acc.category == '负债':
            if balance > 0 and ('应交税费' in acc.name or '应交税金' in acc.name):
                key, value = 'assets', balance
            else:
                key, value = 'liabilities', -balance
        elif acc.category == '所有者权益':
            key, value = 'equity', -balance
        else:
            continue

        if acc.category == '负债' and key == 'assets' and (
                '应交税费' in acc.name or '应交税金' in acc.name):
            sums['assets']['其他流动资产'] = sums['assets'].get(
                '其他流动资产', Decimal('0.00')) + value
            continue

        target = item_of.get(code)
        if target and target[0] == key:
            sums[key][target[1]] += value
        else:
            label = '其他-%s' % acc.name
            other[key][label] = other[key].get(label, Decimal('0.00')) + value

    # 长期项目里 12 个月内到期的部分, 转列"一年内到期的长期资产/负债"
    for section, sign in (('assets', 1), ('liabilities', -1)):
        for item in mapping.get(section) or []:
            short_label = item.get('maturity_short_to')
            if not short_label:
                continue
            label = str(item['label'])
            for code in item.get('accounts') or ():
                current, _ = ledger.maturity_split(str(code), as_of)
                if not current:
                    continue
                move = sign * current     # 负债是贷方余额(负数), 取反后才是要挪出的正数
                sums[section][label] = sums[section].get(label, Decimal('0.00')) - move
                sums[section][short_label] = sums[section].get(
                    short_label, Decimal('0.00')) + move

    # 到期期限重分类: 行上声明 maturity_long_to 的, 把超过 12 个月的部分挪到长期项目
    for item in mapping.get('assets') or []:
        long_label = item.get('maturity_long_to')
        if not long_label:
            continue
        label = str(item['label'])
        for code in item.get('accounts') or ():
            _, long_term = ledger.maturity_split(str(code), as_of)
            if not long_term:
                continue
            sums['assets'][label] = sums['assets'].get(label, Decimal('0.00')) - long_term
            sums['assets'][long_label] = sums['assets'].get(long_label, Decimal('0.00')) + long_term

    if oci:
        other['equity']['外币报表折算差额'] = other['equity'].get(
            '外币报表折算差额', Decimal('0.00')) - oci

    names = {'assets': '资产', 'liabilities': '负债', 'equity': '所有者权益'}
    sections = []
    for key in ('assets', 'liabilities', 'equity'):
        rows = [Row(l, money(v)) for l, v in sums[key].items() if v]
        rows += [Row(l, money(v)) for l, v in other[key].items() if v]
        sections.append((names[key], tuple(rows)))

    assets = sum((r.amount for r in sections[0][1]), Decimal('0.00'))
    liabilities = sum((r.amount for r in sections[1][1]), Decimal('0.00'))
    equity = sum((r.amount for r in sections[2][1]), Decimal('0.00'))
    return Report(title=title or ('资产负债表 %s' % as_of), sections=tuple(sections),
                  totals=(Row('资产合计', assets), Row('负债合计', liabilities),
                          Row('所有者权益合计', equity),
                          Row('负债和所有者权益合计', liabilities + equity)))


@dataclass(frozen=True)
class Matrix:
    """矩阵表: 行是项目或航线, 列是表样里的栏次。

    民航企 01/22 这类行业管理表就是这种形状——列固定、行按航线或项目展开。
    矩阵不出合计: 不同列之间不可加(吨公里收入与旅客人数没有共同分母)。
    """
    title: str
    columns: tuple
    rows: tuple            # ((行名, (值1, 值2, ...)), ...)


MINHANG_COLUMNS = ('国内', '国际', '香港', '澳门', '通用航空', '机场服务')

MINHANG_01_ROWS = (
    ('主营业务收入', '5101', -1),
    ('民航基础设施建设基金', '5403', 1),
    ('主营业务成本', '5401', 1),
    ('营业费用', '5501', 1),
    ('管理费用', '5502', 1),
    ('财务费用', '5503', 1),
    ('主营业务税金及附加', '5402', 1),
)


def minhang_01(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 01 主营业务收支明细表: 项目 × 航线/业务, 按分录的 `航线=` 标签展开。

    分录没标航线的不进任何列——不设"未分类"列, 否则看不出明细覆盖到没到。
    收入按贷方余额取正, 成本费用按借方余额取正; 营业利润 = 收入 − 基金 − 成本 − 三项费用 − 税金。
    """
    cols = MINHANG_COLUMNS
    rows = []
    profit = [Decimal('0.00')] * len(cols)
    for label, account, sign in MINHANG_01_ROWS:
        by = ledger.balance_by(account, '航线', as_of)
        values = tuple(sign * by.get(col, Decimal('0.00')) for col in cols)
        rows.append((label, values))
        for i, value in enumerate(values):
            profit[i] += value if label == '主营业务收入' else -value
    rows.append(('营业利润', tuple(profit)))
    return Matrix(title='主营业务收支明细表 %s' % as_of, columns=cols, rows=tuple(rows))


# --- 民航企 22 航线经营成果分析表: 表内公式 -------------------------------------------------
# 栏号沿用原文: L1..L94。输入栏是业务量与成本费用(来自 20/21 表与 03/07/09/12 表分摊),
# 这里只实现"表内公式"部分——跨表的分摊模型需要 03/20/21 的数据, 不在本函数里编造。
MINHANG_22_INPUTS = (
    'L1', 'L2', 'L3', 'L4', 'L9', 'L10', 'L11', 'L14', 'L15',
    'L21', 'L22', 'L23', 'L24', 'L25', 'L26', 'L27', 'L29', 'L38', 'L39', 'L42', 'L48',
)


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    """比率类栏次: 分母为 0 时给 0, 不用 None 污染整行; 四舍五入到 6 位。"""
    if not denominator:
        return Decimal('0.000000')
    return (numerator / denominator).quantize(Decimal('0.000001'))


def minhang_22_row(values: dict) -> dict:
    """算民航企 22 表的一行(一条航线)的表内公式。

    `values` 传 L1..L48 里的输入栏(业务量、收入、成本), 返回全部输入栏 + 计算栏。
    公式照原文: L28 收入净额、L46 贡献毛益、L47 贡献毛益率、L64 利润, 以及 L65–L94 的各项水平值。
    """
    v = {key: Decimal(str(values.get(key, 0))) for key in MINHANG_22_INPUTS}
    v['L28'] = v['L21'] - v['L26'] - v['L27']                 # 收入净额
    v['L46'] = v['L28'] - v['L29']                            # 贡献毛益
    v['L47'] = _ratio(v['L46'], v['L21']) * 100               # 贡献毛益率(%)
    v['L64'] = v['L46'] - v['L48']                            # 利润
    v['L65'] = _ratio(v['L21'], v['L4'])                      # 人均票价
    v['L66'] = _ratio(v['L23'], v['L9'] * 1000)
    v['L67'] = _ratio(v['L24'], v['L10'] * 1000)
    v['L68'] = _ratio(v['L25'], v['L11'] * 1000)
    v['L69'] = _ratio(v['L21'], v['L15'])
    v['L70'] = _ratio(v['L29'], v['L15'])
    v['L71'] = _ratio(v['L48'], v['L15'])
    v['L72'] = _ratio(v['L46'], v['L15'])
    v['L73'] = _ratio(v['L64'], v['L15'])
    v['L74'] = _ratio(v['L22'], v['L14'])
    v['L76'] = _ratio(v['L29'], v['L14'])
    v['L77'] = _ratio(v['L48'], v['L14'])
    v['L75'] = v['L76'] + v['L77']
    v['L78'] = _ratio(v['L46'], v['L14'])
    v['L79'] = _ratio(v['L64'], v['L14'])
    v['L80'] = _ratio(v['L21'], v['L1'])
    v['L82'] = _ratio(v['L29'], v['L1'])
    v['L83'] = _ratio(v['L48'], v['L1'])
    v['L81'] = v['L82'] + v['L83']
    v['L84'] = _ratio(v['L21'], v['L2'])
    v['L86'] = _ratio(v['L29'], v['L2'])
    v['L87'] = _ratio(v['L48'], v['L2'])
    v['L85'] = v['L86'] + v['L87']
    v['L88'] = _ratio(v['L38'], v['L21']) * 100
    v['L89'] = _ratio(v['L39'], v['L22']) * 100
    v['L90'] = _ratio(v['L42'], v['L23'] + v['L24'] + v['L25']) * 100
    v['L91'] = _ratio(v['L3'], v['L2'])
    v['L92'] = _ratio(v['L3'], v['L15'])
    v['L93'] = _ratio(v['L64'], v['L21']) * 100
    v['L94'] = _ratio(v['L64'], v['L29'] + v['L48']) * 100
    return v


# --- 民航企 20 分航线、机型收入数据采集表 ---------------------------------------------------
# 表样栏次 0–11: 航线 / 国内国际 / 机型 / 运输收入合计 / 客运 / 行李 / 货运 / 邮件 /
#                民航基金 / 税金及附加 / 收入净额 / 起降费
# 收入四栏靠 `运输类型=` 标签拆开, 基金与税金按(航线, 机型), 起降费按(航线, 机型, 费用项=起降费)。
MINHANG_20_COLUMNS = ('航线', '国内国际', '机型', '运输收入合计', '客运', '行李', '货运', '邮件',
                      '民航基金', '税金及附加', '收入净额', '起降费')
MINHANG_20_TYPES = (('客运', '客运'), ('行李', '行李'), ('货运', '货运'), ('邮件', '邮件'))


def minhang_20(book: Book, ledger: Ledger, as_of: date, since: date = None) -> Matrix:
    """民航企 20: 一行一个(航线, 机型), 收入按运输类型拆四栏。

    收入类科目是贷方余额, 取正; 基金与税金是借方科目(计提), 也取正; 起降费从成本明细里取。
    某个(航线, 机型)只在任一来源出现过就出行——不做笛卡尔积, 免得凭空造出没有业务的组合。
    """
    keys = set()
    # `since` 给了就按区间取数(季度表), 不给就是从建账起的累计
    revenue = ledger.balance_by('5101', ('航线', '机型'), as_of, since)
    split = ledger.balance_by('5101', ('航线', '机型', '运输类型'), as_of, since)
    fund = ledger.balance_by('5403', ('航线', '机型'), as_of, since)
    tax = ledger.balance_by('5402', ('航线', '机型'), as_of, since)
    landing = ledger.balance_by('5401', ('航线', '机型', '费用项'), as_of, since)
    for source in (revenue, fund, tax):
        keys |= set(source)
    rows = []
    for key in sorted(keys):
        route, plane = key
        total = -revenue.get(key, Decimal('0.00'))
        by_type = {label: -(split.get((route, plane, tag), Decimal('0.00')))
                   for label, tag in MINHANG_20_TYPES}
        fund_value = fund.get(key, Decimal('0.00'))
        tax_value = tax.get(key, Decimal('0.00'))
        landing_value = landing.get((route, plane, '起降费'), Decimal('0.00'))
        net = total - fund_value - tax_value
        region = '国内' if route == '国内' else '国际'   # 港澳按原文含在国际
        rows.append(((route, plane), (route, region, plane, total,
                                      by_type['客运'], by_type['行李'], by_type['货运'], by_type['邮件'],
                                      fund_value, tax_value, net, landing_value)))
    return Matrix(title='分航线、机型收入数据采集表 %s' % as_of,
                  columns=MINHANG_20_COLUMNS, rows=tuple(rows))


# --- 民航企 22 的成本分摊: 把各成本费用表的合计按航线分摊 -----------------------------------
# 原文按成本项给权重: 飞行小时、耗油量、旅客人数、最大吨公里、收入比例。权重为零的航线不分摊,
# 尾差落在权重最大的那条航线上——否则四舍五入会让分项之和与原合计对不上。
MINHANG_22_WEIGHTS = {
    '飞行小时费': '飞行小时', '航材消耗': '飞行小时', '飞发日常修理费': '飞行小时',
    '高价周转件': '飞行小时', '飞发折旧': '飞行小时', '飞发保险': '飞行小时',
    '经营性租赁': '飞行小时', '飞行训练费': '飞行小时',
    '航油消耗': '耗油量',
    '餐食费': '旅客人数',
    '工资': '最大吨公里', '福利费': '最大吨公里', '制服费': '最大吨公里',
    '其他直接营运费用': '最大吨公里', '间接营运费用': '最大吨公里', '管理费用': '最大吨公里',
    '租机利息': '最大吨公里', '其他财务费用': '最大吨公里', '飞发大修理费': '最大吨公里',
    '客舱服务费': '最大吨公里',
    '行李货物赔偿': '货邮行运量',
    '其他销售费用': '最大吨公里', '电脑订座费': '旅客人数',
    '客运代理手续费': '客运收入', '货运代理手续费': '货邮行收入',
}

# 变动成本与固定成本的归类, 照民航企 22 表样 L29 / L48 的栏位
MINHANG_22_VARIABLE = ('飞行小时费', '航油消耗', '航材消耗', '飞发日常修理费', '餐食费',
                       '客舱服务费', '行李货物赔偿', '客运代理手续费', '货运代理手续费')
MINHANG_22_FIXED = ('工资', '福利费', '制服费', '高价周转件', '飞发折旧', '飞发保险', '经营性租赁',
                    '飞行训练费', '其他直接营运费用', '间接营运费用', '其他销售费用', '管理费用',
                    '租机利息', '其他财务费用', '飞发大修理费')


def allocate_by(total: Decimal, weights: dict) -> dict:
    """按权重把 `total` 分到各键上, 分项之和严格等于 total(尾差落在权重最大的键)。

    权重全为零时不分摊, 返回全零——不平均分, 平均分等于编数据。
    """
    total = Decimal(str(total))
    positive = {k: Decimal(str(w)) for k, w in weights.items() if w}
    if not positive or not total:
        return {k: Decimal('0.00') for k in weights}
    base = sum(positive.values())
    out = {}
    for key in weights:
        out[key] = (total * positive.get(key, Decimal('0.00')) / base).quantize(Decimal('0.01'))
    diff = total - sum(out.values())
    if diff:
        biggest = max(positive, key=lambda k: positive[k])
        out[biggest] += diff
    return out


def minhang_22_allocate(costs: dict, weights: dict) -> dict:
    """把各成本费用表的合计按航线分摊, 返回 {航线: {成本项: 金额}}。

    `costs` 是 {成本项: 合计}, 键取自 MINHANG_22_WEIGHTS;
    `weights` 是 {权重名: {航线: 数值}} —— 业务量来自 `volumes.by_route()`,
    收入类权重来自 20 表。起降费不在此分摊: 原文规定从 20 表直接取数。
    """
    result = {}
    for item, metric in MINHANG_22_WEIGHTS.items():
        if item not in costs:
            continue
        per_route = weights.get(metric) or {}
        if not per_route:
            continue
        for route, amount in allocate_by(Decimal(str(costs[item])), per_route).items():
            result.setdefault(route, {})[item] = amount
    return result


def minhang_22(book: Book, ledger: Ledger, volumes, costs: dict = None, as_of: date = None,
               tables: tuple = None) -> Matrix:
    """民航企 22 航线经营成果分析表: 一条航线一行, 94 个栏次。

    输入三块: 20 表(收入侧, 按航线跨机型汇总)、`volumes`(业务量, 按航线汇总)、
    `costs`(各成本费用表的合计)。成本先按原文权重分摊到航线, 再逐航线跑表内公式。
    栏次沿用原文的 L1–L94, 列名就是栏号——原文本身就是按栏号写公式的。
    """
    if costs is None:
        # 不传成本就从 03/08/09 现取; `tables` 是已经算好的 (03, 08, 09), 免得重复算
        three, eight, nine = tables if tables else (minhang_03(book, ledger, volumes, as_of),
                                                    minhang_08(book, ledger, as_of),
                                                    minhang_09(book, ledger, as_of))
        costs = minhang_22_costs(three, eight, nine)
    table = minhang_20(book, ledger, as_of)
    revenue, fund, tax, landing = {}, {}, {}, {}
    by_type = {k: {} for k in ('客运', '行李', '货运', '邮件')}
    for key, values in table.rows:
        route = key[0]
        cols = dict(zip(table.columns, values))
        revenue[route] = revenue.get(route, Decimal('0.00')) + cols['运输收入合计']
        fund[route] = fund.get(route, Decimal('0.00')) + cols['民航基金']
        tax[route] = tax.get(route, Decimal('0.00')) + cols['税金及附加']
        landing[route] = landing.get(route, Decimal('0.00')) + cols['起降费']
        for label in by_type:
            by_type[label][route] = by_type[label].get(route, Decimal('0.00')) + cols[label]

    routes = sorted(set(revenue) | set(volumes.routes()))
    weights = {metric: volumes.by_route(metric)
               for metric in ('飞行小时', '耗油量', '旅客人数', '最大吨公里', '货邮行运量')}
    weights['客运收入'] = by_type['客运']
    weights['货邮行收入'] = {r: by_type['行李'].get(r, Decimal('0'))
                             + by_type['货运'].get(r, Decimal('0'))
                             + by_type['邮件'].get(r, Decimal('0')) for r in routes}
    allocated = minhang_22_allocate(costs, weights)

    rows = []
    for route in routes:
        item = allocated.get(route, {})
        values = {
            'L1': volumes.by_route('班次').get(route, 0),
            'L2': volumes.by_route('飞行小时').get(route, 0),
            'L3': volumes.by_route('耗油量').get(route, 0),
            'L4': volumes.by_route('旅客人数').get(route, 0),
            'L8': volumes.by_route('货邮行运量').get(route, 0),
            'L9': volumes.by_route('行李运量').get(route, 0),
            'L10': volumes.by_route('货物运量').get(route, 0),
            'L11': volumes.by_route('邮件运量').get(route, 0),
            'L14': volumes.by_route('客公里').get(route, 0),
            'L15': volumes.by_route('吨公里').get(route, 0),
            'L21': revenue.get(route, 0),
            'L22': by_type['客运'].get(route, 0),
            'L23': by_type['行李'].get(route, 0),
            'L24': by_type['货运'].get(route, 0),
            'L25': by_type['邮件'].get(route, 0),
            'L26': fund.get(route, 0),
            'L27': tax.get(route, 0),
            'L38': item.get('客运代理手续费', Decimal('0')) + item.get('货运代理手续费', Decimal('0')),
            'L39': item.get('客运代理手续费', Decimal('0')),
            'L42': item.get('货运代理手续费', Decimal('0')),
            'L29': landing.get(route, Decimal('0')) + sum(item.get(k, Decimal('0'))
                                                          for k in MINHANG_22_VARIABLE),
            'L48': sum(item.get(k, Decimal('0')) for k in MINHANG_22_FIXED),
        }
        computed = minhang_22_row(values)
        rows.append((route, (route,) + tuple(computed.get('L%d' % i, Decimal('0'))
                                             for i in range(1, 95))))
    columns = ('航线',) + tuple('L%d' % i for i in range(1, 95))
    return Matrix(title='航线经营成果分析表 %s' % as_of, columns=columns, rows=tuple(rows))


# --- 民航企 03 运输成本表 -------------------------------------------------------------------
# 行次照原文: 1 运输成本 = 2 直接营运费 + 25 间接营运费; 3、6–24 构成直接营运费;
# 4 空勤伙食费、5 地勤伙食费是 3 的"其中"项, 不重复计入; 26–31 是生产指标与单位成本。
MINHANG_03_DETAIL = (
    ('3', '工资、奖金、津贴和补贴'), ('4', '其中：空勤伙食费'), ('5', '地勤伙食费'),
    ('6', '飞行小时费'), ('7', '福利费'), ('8', '制服费'),
    ('9', '航空油料消耗'), ('10', '航材消耗件消耗'), ('11', '高价周转件摊销'),
    ('12', '飞机、发动机折旧费'), ('13', '飞机、发动机大修修理费'), ('14', '飞机、发动机日常修理费'),
    ('15', '飞机、发动机保险费'), ('16', '经营性租赁费'),
    ('17', '国内机场起降服务费'), ('18', '国外机场起降服务费'),
    ('19', '国内航线餐食供应品费'), ('20', '国际航线餐食供应品费'),
    ('21', '飞行训练费'), ('22', '客舱服务费'), ('23', '行李、货物、邮件赔偿费'),
    ('24', '其他直接营运费'),
)
MINHANG_03_COUNTED = ('3', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16',
                      '17', '18', '19', '20', '21', '22', '23', '24')


def _detail_by_plane(ledger, business: str, as_of: date) -> dict:
    """从 5401 取 {(机型, 费用项): 金额}; 给了 `business` 就只留该业务线的分录。

    运输成本与通用航空成本共用 5401, 不按业务线切开会把同一笔成本同时算进 03 和 04。
    """
    if not business:
        return ledger.balance_by('5401', ('机型', '费用项'), as_of)
    three = ledger.balance_by('5401', ('机型', '费用项', '业务'), as_of)
    return {(plane, item): amount for (plane, item, line), amount in three.items()
            if line == business}


def minhang_03(book: Book, ledger: Ledger, volumes, as_of: date, business: str = '') -> Matrix:
    """民航企 03 运输成本表: 行是成本项, 列是机型(末列"所有机型"为各机型之和)。

    成本项按 `费用项=` 标签从 5401 取数; 生产指标(飞行小时、周转量)来自 `volumes`,
    按机型汇总。单位成本按"所有机型"那一列的成本除以对应生产指标。
    """
    detail = _detail_by_plane(ledger, business, as_of)
    planes = list(volumes.planes())
    planes += sorted({plane for (plane, _item) in detail if plane not in planes})
    columns = ('项目', '行次', '所有机型') + tuple(planes)
    def value_of(item, plane):
        if plane:
            return detail.get((plane, item), Decimal('0.00'))
        return sum((detail.get((p, item), Decimal('0.00')) for p in planes), Decimal('0.00'))

    hours = volumes.by_plane('飞行小时')
    tons = volumes.by_plane('吨公里')
    rows = []
    direct = {plane: Decimal('0.00') for plane in [''] + planes}
    for line_no, label in MINHANG_03_DETAIL:
        values = [sum((value_of(label, plane) for plane in planes), Decimal('0.00'))]
        values += [value_of(label, plane) for plane in planes]
        rows.append(((label, line_no), (label, line_no) + tuple(values)))
        if line_no in MINHANG_03_COUNTED:
            direct[''] += values[0]
            for i, plane in enumerate(planes):
                direct[plane] += values[i + 1]
    indirect = {plane: value_of('间接营运费', plane) for plane in [''] + planes}
    total = {plane: direct[plane] + indirect[plane] for plane in direct}

    def line(label, line_no, mapping):
        return ((label, line_no), (label, line_no) + tuple(mapping[p] for p in [''] + planes))

    rows.insert(0, line('一、运输成本', '1', total))
    rows.insert(1, line('1、直接营运费', '2', direct))
    rows.append(line('2、间接营运费', '25', indirect))

    def hours_of(plane):
        return hours.get(plane, Decimal('0')) if plane else sum(hours.values(), Decimal('0'))

    def tons_of(plane):
        return tons.get(plane, Decimal('0')) if plane else sum(tons.values(), Decimal('0'))

    rows.append(line('二、运输飞行小时(小时)', '26', {p: hours_of(p) for p in [''] + planes}))
    rows.append(line('三、运输总周转量(万吨公里)', '27', {p: tons_of(p) for p in [''] + planes}))
    rows.append(line('1、每飞行小时成本(元)', '29',
                     {p: _ratio(total[p], hours_of(p)) for p in [''] + planes}))
    rows.append(line('2、每吨公里成本(元)', '30',
                     {p: _ratio(total[p], tons_of(p)) for p in [''] + planes}))
    return Matrix(title='运输成本表 %s' % as_of, columns=columns, rows=tuple(rows))


# --- 民航企 07/08/09 三张费用表: 项目 × 金额, 没有机型维度 --------------------------------
MINHANG_07_ROWS = (
    ('1', '一、国内销售机构费用'), ('2', '1.工资、奖金、津贴和补贴'), ('3', '2.福利费'),
    ('4', '3.制服费'), ('5', '4.办公费'), ('6', '5.折旧费'), ('7', '6.修理费'),
    ('8', '7.地面运输及服务费'), ('9', '8.保险费'), ('10', '9.租赁费'), ('11', '10.票证印刷费'),
    ('12', '11.宣传广告费'), ('13', '12.差旅费'), ('14', '13.代理业务手续费'),
    ('15', '  (1)国内客代理业务手续费'), ('16', '   其中:BSP代理手续费'),
    ('17', '  (2)国内货代理业务手续费'), ('18', '   其中:CASS代理手续费'),
    ('19', '  (3)国际客代理业务手续费'), ('20', '   其中:BSP代理手续费'),
    ('21', '  (4)国际货代理业务手续费'), ('22', '   其中:CASS代理手续费'),
    ('23', '14.电脑订座费'), ('24', '15.电脑设备费'), ('25', '16.其他费用'),
    ('26', '二、驻外办事处费用'), ('27', '1.工资及生活费'), ('28', '2.办公费'), ('29', '3.折旧费'),
    ('30', '4.修理费'), ('31', '5.地面运输及服务费'), ('32', '6.租赁费'), ('33', '7.保险费'),
    ('34', '8.水电费'), ('35', '9.差旅费'), ('36', '10.宣传广告费'), ('37', '11.交际费'),
    ('38', '12.代理业务手续费'), ('39', '  (1)国内客代理业务手续费'), ('40', '   其中:BSP代理手续费'),
    ('41', '  (2)国内货代理业务手续费'), ('42', '   其中:CASS代理手续费'),
    ('43', '  (3)国际客代理业务手续费'), ('44', '   其中:BSP代理手续费'),
    ('45', '  (4)国际货代理业务手续费'), ('46', '   其中:CASS代理手续费'),
    ('47', '13.电脑订座费'), ('48', '14.电脑设备费'), ('49', '15.其他费用'),
)
MINHANG_07_TOTAL = ('50', '营业费用合计')

MINHANG_08_ROWS = (
    ('1', '1.公司经费'), ('2', '  其中:(1)工资、奖金、津贴和补贴'), ('3', '  其中:空勤伙食费'),
    ('4', '       地勤伙食费'), ('5', '       飞行小时费'), ('6', '  (2)福利费'),
    ('7', '  (3)制服费'), ('8', '  (4)办公费'), ('9', '  (5)差旅费'), ('10', '  (6)折旧费'),
    ('11', '  (7)修理费'), ('12', '  (8)低值易耗品摊销'), ('13', '  (9)其他公司经费'),
    ('14', '2.工会经费'), ('15', '3.职工教育经费'), ('16', '4.业务招待费'), ('17', '5.税金'),
    ('18', '  其中:(1)房产税'), ('19', '  (2)车船使用税'), ('20', '  (3)土地使用税'),
    ('21', '  (4)印花税'), ('22', '6.劳动保险费'), ('23', '7.待业保险费'), ('24', '8.董事会费'),
    ('25', '9.咨询费'), ('26', '10.审计费'), ('27', '11.诉讼费'), ('28', '12.排污费'),
    ('29', '13.土地使用费'), ('30', '14.土地损失补偿费'), ('31', '15.技术转让费'),
    ('32', '16.无形资产摊销'), ('33', '17.广告费'), ('34', '18.坏账损失'),
    ('35', '19.存货盘亏(减盘盈)、毁损和报废'), ('36', '20.住房公积金'), ('37', '21.其他费用'),
)
MINHANG_08_TOTAL = ('38', '管理费用合计')

MINHANG_09_ROWS = (
    ('1', '一、利息支出'), ('2', '  其中:借款利息支出'), ('3', '       租机利息支出'),
    ('4', '减:利息收入'), ('5', '利息净支出(净收入以"-"号表示)'),
    ('6', '  其中:流动负债利息支出净额'), ('7', '       长期负债利息支出净额'),
    ('8', '二、汇兑损失'), ('9', '  其中:租赁负债汇兑损失'), ('10', '减:汇兑收益'),
    ('11', '汇兑净损失(净收益以"-"号表示)'), ('12', '三、金融机构手续费支出'),
)
MINHANG_09_TOTAL = ('13', '合计')


def _expense_table(ledger: Ledger, account: str, rows, total_row, title: str, as_of: date) -> Matrix:
    """费用类表: 一行一个费用项, 按 `费用项=` 标签从费用科目取数。

    合计取科目总账余额; 小计行(如 07 的"一、国内销售机构费用")与"其中"行按标签取,
    不自动累加——原文的层级是"小计 + 其中", 自动累加容易把其中项算两遍。
    """
    detail = ledger.balance_by(account, '费用项', as_of)
    out = []
    for line_no, label in rows:
        out.append(((label, line_no), (label, line_no, detail.get(label, Decimal('0.00')))))
    # 合计取科目余额, 不取明细行之和: 两者不等就说明有费用没打 `费用项=` 标签,
    # 差额会直接暴露在表上, 比把差额摊进某一行诚实
    total = ledger.balance_of(account, as_of)      # 费用类借方为正
    out.append(((total_row[1], total_row[0]), (total_row[1], total_row[0], total)))
    return Matrix(title=title, columns=('项目', '行次', '金额'), rows=tuple(out))


def minhang_07(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 07 营业费用表。"""
    return _expense_table(ledger, '5501', MINHANG_07_ROWS, MINHANG_07_TOTAL,
                          '营业费用表 %s' % as_of, as_of)


def minhang_08(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 08 管理费用表。"""
    return _expense_table(ledger, '5502', MINHANG_08_ROWS, MINHANG_08_TOTAL,
                          '管理费用表 %s' % as_of, as_of)


def minhang_09(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 09 财务费用表。"""
    return _expense_table(ledger, '5503', MINHANG_09_ROWS, MINHANG_09_TOTAL,
                          '财务费用表 %s' % as_of, as_of)


# --- 22 表的成本项 ← 03/08/09 的行次 --------------------------------------------------------
# 两套表对同一项成本的叫法不一样(03 叫"飞机、发动机折旧费", 22 叫"飞发折旧"), 直接按名字匹配会全漏,
# 所以显式列一张对照。元组里是 (03 行次, 系数): 工资按原文是"行3 工资奖金 − 行6 飞行小时费"。
MINHANG_22_FROM_03 = {
    '飞行小时费': (('6', 1),),
    '福利费': (('7', 1),),
    '制服费': (('8', 1),),
    '航油消耗': (('9', 1),),
    '航材消耗': (('10', 1),),
    '高价周转件': (('11', 1),),
    '飞发折旧': (('12', 1),),
    '飞发大修理费': (('13', 1),),
    '飞发日常修理费': (('14', 1),),
    '飞发保险': (('15', 1),),
    '经营性租赁': (('16', 1),),
    '餐食费': (('19', 1), ('20', 1)),          # 国内 + 国际餐食供应品费
    '飞行训练费': (('21', 1),),
    '客舱服务费': (('22', 1),),
    '行李货物赔偿': (('23', 1),),
    '其他直接营运费用': (('24', 1),),
    '间接营运费用': (('25', 1),),
    '工资': (('3', 1), ('6', -1)),             # 工资奖金 − 飞行小时费, 原文 [M3]3行−6行
}


def minhang_22_costs(three: Matrix, eight: Matrix = None, nine: Matrix = None) -> dict:
    """从 03(运输成本)、08(管理费用)、09(财务费用) 的矩阵里取出 22 表要的成本项合计。

    07 的代理费口径依赖"国内/国际 × 客/货 × BSP/CASS"的明细交叉, 这里不猜, 需要时由调用方
    显式传进来。起降费也不在这里: 22 表规定从 20 表直接取。
    """
    cost_of = {line_no: row[2] for (_label, line_no), row in three.rows}
    costs = {}
    for item, parts in MINHANG_22_FROM_03.items():
        costs[item] = sum((cost_of.get(line_no, Decimal('0.00')) * sign
                           for line_no, sign in parts), Decimal('0.00'))
    if eight is not None:
        costs['管理费用'] = eight.rows[-1][1][2]
    if nine is not None:
        total = nine.rows[-1][1][2]
        interest = next((row[2] for (label, _no), row in nine.rows if '租机利息支出' in label), Decimal('0.00'))
        costs['租机利息'] = interest
        costs['其他财务费用'] = total - interest
    return costs


# --- 民航企 04 通用航空成本表: 结构与 03 同, 行次换成本表的项目 ------------------------------
MINHANG_04_DETAIL = (
    ('3', '工资、奖金、津贴和补贴'), ('4', '其中：空勤伙食费'), ('5', '地勤伙食费'),
    ('6', '飞行小时费'), ('7', '福利费'), ('8', '制服费'),
    ('9', '航空油料消耗'), ('10', '航材消耗件消耗'), ('11', '高价周转件摊销'),
    ('12', '飞机、发动机折旧费'), ('13', '飞机、发动机大修修理费'), ('14', '飞机、发动机日常修理费'),
    ('15', '飞机、发动机保险费'), ('16', '经营性租赁费'), ('17', '国内机场起降服务费'),
    ('18', '国内航线餐食供应品费'), ('19', '作业准备费'), ('20', '作业赔偿费'),
    ('21', '飞行训练费'), ('22', '其他直接营运费'),
)
MINHANG_04_COUNTED = ('3', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16',
                      '17', '18', '19', '20', '21', '22')


def minhang_04(book: Book, ledger: Ledger, volumes, as_of: date, business: str = '') -> Matrix:
    """民航企 04 通用航空成本表: 行是通用航空成本项, 列是机型。

    取数口径与 03 相同(5401 + `机型=` + `费用项=`), 只是成本项少了国际口径的几行、
    多了作业准备费与作业赔偿费; 单位成本按飞行小时算, 没有吨公里口径。
    """
    detail = _detail_by_plane(ledger, business, as_of)
    planes = list(volumes.planes())
    planes += sorted({plane for (plane, _item) in detail if plane not in planes})
    columns = ('项目', '行次', '所有机型') + tuple(planes)

    def value_of(item, plane):
        if plane:
            return detail.get((plane, item), Decimal('0.00'))
        return sum((detail.get((p, item), Decimal('0.00')) for p in planes), Decimal('0.00'))

    hours = volumes.by_plane('飞行小时')
    fuel = volumes.by_plane('耗油量')
    rows = []
    direct = {plane: Decimal('0.00') for plane in [''] + planes}
    for line_no, label in MINHANG_04_DETAIL:
        values = [value_of(label, plane) for plane in [''] + planes]
        rows.append(((label, line_no), (label, line_no) + tuple(values)))
        if line_no in MINHANG_04_COUNTED:
            for i, plane in enumerate([''] + planes):
                direct[plane] += values[i]
    indirect = {plane: value_of('间接营运费', plane) for plane in [''] + planes}
    total = {plane: direct[plane] + indirect[plane] for plane in direct}

    def line(label, line_no, mapping):
        return ((label, line_no), (label, line_no) + tuple(mapping[p] for p in [''] + planes))

    rows.insert(0, line('一、通用航空成本', '1', total))
    rows.insert(1, line('1.直接营运费', '2', direct))
    rows.append(line('2.间接营运费', '23', indirect))

    def hours_of(plane):
        return hours.get(plane, Decimal('0')) if plane else sum(hours.values(), Decimal('0'))

    def fuel_of(plane):
        return fuel.get(plane, Decimal('0')) if plane else sum(fuel.values(), Decimal('0'))

    rows.append(line('二、通用航空飞行小时(小时)', '24', {p: hours_of(p) for p in [''] + planes}))
    rows.append(line('1.每飞行小时成本(元)', '26',
                     {p: _ratio(total[p], hours_of(p)) for p in [''] + planes}))
    rows.append(line('2.每飞行小时耗油量(公斤)', '27',
                     {p: _ratio(fuel_of(p), hours_of(p)) for p in [''] + planes}))
    return Matrix(title='通用航空成本表 %s' % as_of, columns=columns, rows=tuple(rows))


# --- 民航企 06 机场服务费用表: 项目 × 金额 ---------------------------------------------------
MINHANG_06_ROWS = (
    ('1', '1.工资、奖金、津贴和补贴'), ('2', '  其中：空勤伙食费'), ('3', '       地勤伙食费'),
    ('4', '       飞行小时费'), ('5', '2.福利费'), ('6', '3.制服费'),
    ('7', '4.各种燃料及动力'), ('8', '5.器材、配件和工具'), ('9', '6.低值易耗品'),
    ('10', '7.水电消耗'), ('11', '8.折旧费'), ('12', '9.修理费'), ('13', '10.租赁费'),
    ('14', '11.保险费'), ('15', '12.办公费'), ('16', '13.业务费'), ('17', '14.差旅费'),
    ('18', '15.急救费'), ('19', '16.防汛、防灾、防火、防疫费'), ('20', '17.绿化、环卫费'),
    ('21', '18.排污及污水处理费'), ('22', '19.行李、货物赔偿费'), ('23', '20.运输费'),
    ('24', '21.专用线路维护费'), ('25', '22.劳动保护费'), ('26', '23.其他费用'),
)


def minhang_06(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 06 机场服务费用表: 行是费用项, 只有金额一列。

    机场服务费用是 5401 里按业务线分出来的一段, 所以要求分录带 `业务=机场服务` 标签;
    合计取该业务线的成本小计, 明细取 `费用项=` 标签。
    """
    detail = ledger.balance_by('5401', ('业务', '费用项'), as_of)
    rows = []
    total = Decimal('0.00')
    for line_no, label in MINHANG_06_ROWS:
        amount = detail.get(('机场服务', label), Decimal('0.00'))
        if line_no != '2' and line_no != '3' and line_no != '4':   # 2–4 是 1 的"其中"
            total += amount
        rows.append(((label, line_no), (label, line_no, amount)))
    rows.append((('机场服务费用合计', '27'), ('机场服务费用合计', '27', total)))
    return Matrix(title='机场服务费用表 %s' % as_of, columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 05 间接营运费用明细表: 运输成本 / 通用航空成本 两列 ---------------------------------
# 行按费用性质细分(工资、福利、制服、折旧、维修……), 与 03/04 的"间接营运费"一行是明细与合计的关系。
# 明细要求分录带 `业务=运输` 或 `业务=通用`, 外加 05 自己的费用项名称。
MINHANG_05_ROWS = (
    ('1', '1.工资、奖金、津贴和补贴'), ('2', '  其中：空勤伙食费'), ('3', '       地勤伙食费'),
    ('4', '       飞行小时费'), ('5', '2.福利费'), ('6', '3.制服费'), ('7', '4.折旧费'),
    ('8', '5.维修费'), ('9', '6.办公费'), ('10', '7.水电费'), ('11', '8.差旅费'),
    ('12', '  其中：空勤人员误餐补助'), ('13', '9.保险费'), ('14', '10.租赁费'),
    ('15', '11.机务料消耗'), ('16', '12.劳动保护费'), ('17', '13.警卫消防费'),
    ('18', '14.地面运输费'), ('19', '15.环境绿化费'), ('20', '16.职工教育经费'),
    ('21', '17.其他费用'),
)
MINHANG_05_SUB = ('2', '3', '4', '12')      # 这四个是"其中"行, 不进合计


def minhang_05(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 05 间接营运费用明细表: 行是费用性质, 列是运输成本 / 通用航空成本 / 合计。

    合计取明细之和; 与 03 的"间接营运费"、04 的"间接营运费"是否对得上, 由调用方交叉核对——
    这里不替它兜底, 差异说明有的费用没打 `业务=` 或 `费用项=` 标签。
    """
    detail = ledger.balance_by('5401', ('业务', '费用项'), as_of)
    rows = []
    totals = {'运输': Decimal('0.00'), '通用': Decimal('0.00')}
    for line_no, label in MINHANG_05_ROWS:
        transport = detail.get(('运输', label), Decimal('0.00'))
        general = detail.get(('通用', label), Decimal('0.00'))
        if line_no not in MINHANG_05_SUB:
            totals['运输'] += transport
            totals['通用'] += general
        rows.append(((label, line_no), (label, line_no, transport, general, transport + general)))
    rows.append((('间接营运费合计', '22'),
                 ('间接营运费合计', '22', totals['运输'], totals['通用'],
                  totals['运输'] + totals['通用'])))
    return Matrix(title='间接营运费用明细表 %s' % as_of,
                  columns=('项目', '行次', '运输成本', '通用航空成本', '合计'), rows=tuple(rows))


# --- 民航企 02 主营业务收入表: 55 行, 按收入类别展开 -----------------------------------------
MINHANG_02_ROWS = (
    ('1', '一、运输收入'), ('2', '1、未扣基金的收入'),
    ('3', '  (1)国内航线运输收入'), ('4', '    客运收入'), ('5', '    货邮运收入'),
    ('6', '    专包机客运收入'), ('7', '    专包机货邮运收入'),
    ('8', '  (2)国际航线运输收入'), ('9', '    客运收入'), ('10', '    货邮运收入'),
    ('11', '    专包机客运收入'), ('12', '    专包机货邮运收入'),
    ('13', '  (3)香港航线运输收入'), ('14', '    客运收入'), ('15', '    货邮运收入'),
    ('16', '    专包机客运收入'), ('17', '    专包机货邮运收入'),
    ('18', '  (4)澳门航线运输收入'), ('19', '    客运收入'), ('20', '    货邮运收入'),
    ('21', '    专包机客运收入'), ('22', '    专包机货邮运收入'),
    ('23', '2、民航基础设施建设基金'), ('24', '    国内航线应扣基金'), ('25', '    国际航线应扣基金'),
    ('26', '    香港航线应扣基金'), ('27', '    澳门航线应扣基金'),
    ('28', '二、通用航空收入'), ('29', '  航空摄影收入'), ('30', '  石油勘探收入'),
    ('31', '  农业飞行收入'), ('32', '  林业飞行收入'), ('33', '  其他收入'),
    ('34', '三、机场服务收入'), ('35', '  国内飞机起降服务收入'), ('36', '  外航飞机起降服务收入'),
    ('37', '  国内飞机旅客服务收入'), ('38', '  外航飞机旅客服务收入'),
    ('39', '  国内飞机安检收入'), ('40', '  外航飞机安检收入'),
    ('41', '  国内飞机地面服务收入'), ('42', '  外航飞机地面服务收入'),
    ('43', '  国内飞机机场进近指挥收入'), ('44', '  外航飞机机场进近指挥收入'),
    ('45', '  国内飞机航路保障收入'), ('46', '  外航飞机航路保障收入'),
    ('47', '  候机楼场地租用收入'), ('48', '  代理手续费收入'), ('49', '  广告业务收入'),
    ('50', '  地面运输收入'), ('51', '  延伸服务收入'), ('52', '  其他收入'),
    ('53', '四、代理手续费收入'), ('54', '五、其他收入'),
)
# 行次 → 由哪些行累加; 1 是"2 − 23"(未扣基金的收入减应扣基金), 单独处理
MINHANG_02_SUM = {
    '2': ('3', '8', '13', '18'),
    '3': ('4', '5', '6', '7'), '8': ('9', '10', '11', '12'),
    '13': ('14', '15', '16', '17'), '18': ('19', '20', '21', '22'),
    '23': ('24', '25', '26', '27'),
    '28': ('29', '30', '31', '32', '33'),
    '34': ('35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46',
           '47', '48', '49', '50', '51', '52'),
}


def _minhang_02_tags() -> dict:
    """02 表的叶子行 → 取数标签。

    表样里"客运收入"在四条航线下面各出现一次, 只按名称取数会互相串, 所以标签带上分组前缀:
    `国内航线/客运收入`、`机场服务/国内飞机起降服务收入`。机场服务那一段不编行号, 用项目名更好认。
    """
    tags = {}
    for start, region in ((4, '国内航线'), (9, '国际航线'), (14, '香港航线'), (19, '澳门航线')):
        for offset, label in enumerate(('客运收入', '货邮运收入', '专包机客运收入', '专包机货邮运收入')):
            tags[str(start + offset)] = '%s/%s' % (region, label)
    for line_no, label in (('24', '国内航线'), ('25', '国际航线'), ('26', '香港航线'), ('27', '澳门航线')):
        tags[line_no] = '应扣基金/%s' % label
    for line_no, label in (('29', '航空摄影收入'), ('30', '石油勘探收入'), ('31', '农业飞行收入'),
                           ('32', '林业飞行收入'), ('33', '其他收入')):
        tags[line_no] = '通用航空/%s' % label
    for line_no in range(35, 53):
        label = dict(MINHANG_02_ROWS)[str(line_no)].strip()
        tags[str(line_no)] = '机场服务/%s' % label
    tags['53'] = '代理手续费收入'
    tags['54'] = '其他收入'
    return tags


MINHANG_02_TAGS = _minhang_02_tags()


def minhang_02(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 02 主营业务收入表: 55 行按收入类别展开, 金额取 5101 的 `收入项=` 标签。

    叶子行的标签见 `MINHANG_02_TAGS`(机场服务那一段用行号做尾缀, 因为表样的项目名太长);
    小计自下而上累加, 行 1"运输收入" = 行 2 未扣基金的收入 − 行 23 应扣基金。
    """
    leaves = ledger.balance_by('5101', '收入项', as_of)
    value = {line_no: -leaves.get(MINHANG_02_TAGS[line_no], Decimal('0.00'))
             for line_no in MINHANG_02_TAGS}
    for line_no in ('3', '8', '13', '18', '2', '23', '28', '34'):
        value[line_no] = sum((value.get(child, Decimal('0.00'))
                              for child in MINHANG_02_SUM[line_no]), Decimal('0.00'))
    value['1'] = value['2'] - value['23']
    total = value['1'] + value['28'] + value['34'] + value['53'] + value['54']
    rows = [((label, line_no), (label, line_no, value.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_02_ROWS]
    rows.append((('六、主营业务收入合计', '55'), ('六、主营业务收入合计', '55', total)))
    return Matrix(title='主营业务收入表 %s' % as_of, columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 10 其他业务利润、营业外收支明细表 ----------------------------------------------
MINHANG_10_ROWS = (
    ('1', '一、其他业务利润'), ('2', '(一)其他业务收入'), ('3', '1.价拨材料收入'),
    ('4', '2.声明价值附加费收入'), ('5', '3.出租飞机收入'), ('6', '4.航线补偿收入'),
    ('7', '5.其他收入'), ('8', '(二)其他业务支出'), ('9', '1.价拨材料支出'),
    ('10', '2.声明价值附加费赔付'), ('11', '3.出租飞机成本'), ('12', '4.工资、奖金、津贴和补贴'),
    ('13', '5.营业税及附加'), ('14', '6.其他支出'), ('15', '(三)其他业务利润'),
    ('16', '一、营业外收入'), ('17', '1.固定资产盘盈'), ('18', '2.处置固定资产净收益'),
    ('19', '3.出售无形资产收益'), ('20', '4.非货币性交易收益'), ('21', '5.航材回扣'),
    ('22', '6.航材回购收益'), ('23', '7.罚款收入'), ('24', '8.教育费附加返还款'),
    ('25', '9.其他收入'), ('26', '二、营业外支出'), ('27', '1.固定资产盘亏'),
    ('28', '2.处置固定资产净损失'), ('29', '3.非常损失'), ('30', '4.罚款支出'),
    ('31', '5.债务重组损失'), ('32', '6.捐赠支出'), ('33', '7.公安经费'),
    ('34', '  其中：工资、奖金、津贴和补贴'), ('35', '8.提取的资产减值准备'),
    ('36', '9.航材回购损失'), ('37', '10.其他支出'), ('38', '三、营业外收支净额'),
)
# 行次 → (科目, 方向): 方向 +1 是收入(贷方为正), -1 是支出(借方为正)
MINHANG_10_ACCOUNTS = {
    '3': ('5102', 1), '4': ('5102', 1), '5': ('5102', 1), '6': ('5102', 1), '7': ('5102', 1),
    '9': ('5405', -1), '10': ('5405', -1), '11': ('5405', -1), '12': ('5405', -1),
    '13': ('5405', -1), '14': ('5405', -1),
    '17': ('5301', 1), '18': ('5301', 1), '19': ('5301', 1), '20': ('5301', 1),
    '21': ('5301', 1), '22': ('5301', 1), '23': ('5301', 1), '24': ('5301', 1),
    '25': ('5301', 1),
    '27': ('5601', -1), '28': ('5601', -1), '29': ('5601', -1), '30': ('5601', -1),
    '31': ('5601', -1), '32': ('5601', -1), '33': ('5601', -1), '34': ('5601', -1),
    '35': ('5601', -1), '36': ('5601', -1), '37': ('5601', -1),
}


def _minhang_10_name(label: str) -> str:
    """把表样行名还原成取数标签: 去掉序号与"其中："前缀, 例如 "1.价拨材料收入" → "价拨材料收入"。"""
    name = label.strip()
    if name.startswith('其中：') or name.startswith('其中:'):
        name = name.split('：', 1)[-1].split(':', 1)[-1]
    head, sep, tail = name.partition('.')
    if sep and head[:1].isdigit():
        name = tail
    return name.strip()


def minhang_10(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 10 其他业务利润、营业外收支明细表。

    左半是其他业务(5102/5405), 右半是营业外(5301/5601); 三处小计按原文口径:
    (三)其他业务利润 = 收入 − 支出, 一、其他业务利润 = (三),
    三、营业外收支净额 = 营业外收入 − 营业外支出。
    """
    detail = {}
    for account in ('5102', '5405', '5301', '5601'):
        detail[account] = ledger.balance_by(account, '项目', as_of)
    value = {}
    for line_no, label in MINHANG_10_ROWS:
        if line_no not in MINHANG_10_ACCOUNTS:
            continue
        account, sign = MINHANG_10_ACCOUNTS[line_no]
        raw = detail[account].get(_minhang_10_name(label), Decimal('0.00'))
        value[line_no] = -raw if sign > 0 else raw
    value['2'] = sum((value.get(k, Decimal('0.00')) for k in ('3', '4', '5', '6', '7')), Decimal('0.00'))
    value['8'] = sum((value.get(k, Decimal('0.00')) for k in ('9', '10', '11', '12', '13', '14')),
                     Decimal('0.00'))
    value['15'] = value['2'] - value['8']
    value['1'] = value['15']
    value['16'] = sum((value.get(k, Decimal('0.00')) for k in
                       ('17', '18', '19', '20', '21', '22', '23', '24', '25')), Decimal('0.00'))
    value['26'] = sum((value.get(k, Decimal('0.00')) for k in
                       ('27', '28', '29', '30', '31', '32', '33', '35', '36', '37')),
                      Decimal('0.00'))
    value['38'] = value['16'] - value['26']
    rows = [((label, line_no), (label, line_no, value.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_10_ROWS]
    return Matrix(title='其他业务利润、营业外收支明细表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 12 机型收支明细表: 行是指标, 列是机型 -------------------------------------------
MINHANG_12_ROWS = (
    ('1', '一、运输收入(未扣基金收入)'),
    ('2', '1.国内航线运输收入'), ('3', '2.国际航线运输收入'),
    ('4', '3.香港航线运输收入'), ('5', '4.澳门航线运输收入'),
    ('6', '二、通用航空收入'),
    ('7', '三、机型总成本'), ('8', '1.运输成本'), ('9', '2.通用航空成本'),
    ('10', '3.营业费用'), ('11', '4.管理费用'), ('12', '5.财务费用'),
    ('14', '运输飞行总周转量(万吨公里)'),
    ('15', '1.国内航线'), ('16', '2.国际航线'), ('17', '3.香港航线'), ('18', '4.澳门航线'),
    ('19', '(二)专业飞行换算吨公里'),
    ('20', '(三)飞行小时合计'), ('21', '1.生产飞行小时合计'),
    ('22', '(1)国内运输飞行小时'), ('23', '(2)国际运输飞行小时'),
    ('24', '(3)香港运输飞行小时'), ('25', '(4)澳门运输飞行小时'),
    ('26', '(5)通用航空飞行小时'),
    ('27', '2.熟练飞行小时'), ('28', '3.公务飞行小时'), ('29', '4.训练飞行小时'),
    ('31', '1.每吨公里运输收入'), ('32', '2.每飞行小时通用航空收入'),
    ('33', '3.每吨公里机型总成本'), ('34', '4.每飞行小时机型总成本'),
)
MINHANG_12_ROUTES = {'2': '国内', '3': '国际', '4': '香港', '5': '澳门'}


def minhang_12(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 12 机型收支明细表: 收入、机型总成本、生产情况与四项单位指标, 列按机型。

    收入按(航线, 机型)取 5101, 运输/通用航空成本取 03/04 的行 1, 三项期间费用按各机型吨公里
    分摊(原文只说"按机型收支明细表的三项费用…分摊", 没给权重, 这里取吨公里并在文档里写明)。
    """
    planes = list(volumes.planes())
    revenue = ledger.balance_by('5101', ('航线', '机型'), as_of)
    three = minhang_03(book, ledger, volumes, as_of, business='运输')
    four = minhang_04(book, ledger, volumes, as_of, business='通用')
    cost_of = lambda table, line_no, plane: next(
        (row[2 + planes.index(plane) + 1] for (label, no), row in table.rows if no == line_no),
        Decimal('0.00'))
    tons = volumes.by_plane('吨公里')
    weights = {plane: tons.get(plane, Decimal('0')) for plane in planes}
    period = {}
    for name, table in (('10', minhang_07(book, ledger, as_of)),
                        ('11', minhang_08(book, ledger, as_of)),
                        ('12', minhang_09(book, ledger, as_of))):
        period[name] = allocate_by(table.rows[-1][1][2], weights)

    value = {}
    for plane in planes:
        row = {}
        routes = {key: -revenue.get((route, plane), Decimal('0.00'))
                  for key, route in MINHANG_12_ROUTES.items()}
        for key, amount in routes.items():
            row[key] = amount
        row['6'] = -revenue.get(('通用航空', plane), Decimal('0.00'))
        row['1'] = sum(routes.values()) + row['6']
        row['8'] = cost_of(three, '1', plane)
        row['9'] = cost_of(four, '1', plane)
        row['10'] = period['10'].get(plane, Decimal('0.00'))
        row['11'] = period['11'].get(plane, Decimal('0.00'))
        row['12'] = period['12'].get(plane, Decimal('0.00'))
        row['7'] = row['8'] + row['9'] + row['10'] + row['11'] + row['12']
        for key, metric in (('14', '吨公里'), ('15', None), ('16', None), ('17', None), ('18', None),
                            ('19', None), ('20', '飞行小时'), ('21', '飞行小时'),
                            ('22', None), ('23', None), ('24', None), ('25', None),
                            ('26', None), ('27', None), ('28', None), ('29', None)):
            row[key] = volumes.by_plane(metric).get(plane, Decimal('0')) if metric else Decimal('0')
        row['31'] = _ratio(row['1'], row['14'])
        row['32'] = _ratio(row['6'], row['26'])
        row['33'] = _ratio(row['7'], row['14'])
        row['34'] = _ratio(row['7'], row['20'])
        value[plane] = row
    columns = ('项目', '行次', '所有机型') + tuple(planes)
    totals = {line_no: sum((value[p].get(line_no, Decimal('0.00')) for p in planes), Decimal('0.00'))
              for line_no, _label in MINHANG_12_ROWS}
    # 单位指标在"所有机型"列上按合计算, 不是把各机型的比率平均
    totals['31'] = _ratio(totals['1'], totals['14'])
    totals['32'] = _ratio(totals['6'], totals['26'])
    totals['33'] = _ratio(totals['7'], totals['14'])
    totals['34'] = _ratio(totals['7'], totals['20'])
    rows = []
    for line_no, label in MINHANG_12_ROWS:
        cells = [totals[line_no]] + [value[p].get(line_no, Decimal('0.00')) for p in planes]
        rows.append(((label, line_no), (label, line_no) + tuple(cells)))
    return Matrix(title='机型收支明细表 %s' % as_of, columns=columns, rows=tuple(rows))


# --- 民航企 15 基建借款及专用借款表: 六类借款, 每类年初/增加/减少/年末 ------------------------
# (组标题行次, 组名, 年初数行次, 增加数行次, 减少数行次, 年末数行次) —— 原文每组还夹着
# 借入数/应付利息/外币折差三个子项, 行次不连续, 所以逐组写死
MINHANG_15_GROUPS = (
    ('1', '一、拨改贷基建借款', '2', '3', '6', '7'),
    ('8', '二、其他基本建设借款', '9', '10', '13', '14'),
    ('15', '三、技术改造借款', '16', '17', '20', '21'),
    ('22', '四、车船飞机借款', '23', '24', '28', '29'),
    ('30', '五、日元贷款', '31', '32', '36', '37'),
    ('38', '六、其他长期借款', '39', '40', '44', '45'),
)


def minhang_15(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 15 基建借款及专用借款表。

    按 `借款种类=` 标签把 2301 长期借款分组; 年初数取年初余额, 本年增加/减少取区间发生额,
    年末数取期末余额。原文把增加数再拆"借入数 / 应付利息 / 外币折合差额", 这三项要更细的标签,
    本表只给增加数合计, 不拆。
    """
    start = date(as_of.year, 1, 1)
    opening = ledger.balance_by('2301', '借款种类', start)
    closing = ledger.balance_by('2301', '借款种类', as_of)
    flow = ledger.flow_by('2301', '借款种类', start, as_of)
    rows = []
    for title_no, title, opening_no, add_no, reduce_no, closing_no in MINHANG_15_GROUPS:
        kind = title.split('、', 1)[-1]
        debit, credit = flow.get(kind, (Decimal('0.00'), Decimal('0.00')))
        rows.append(((title, title_no), (title, title_no, Decimal('0.00'))))
        for text, line_no, amount in (
                ('%s 年初未还数' % kind, opening_no, -opening.get(kind, Decimal('0.00'))),
                ('%s 本年增加数' % kind, add_no, credit),
                ('%s 本年减少数' % kind, reduce_no, debit),
                ('%s 年末未还数' % kind, closing_no, -closing.get(kind, Decimal('0.00')))):
            rows.append(((text, line_no), (text, line_no, amount)))
    return Matrix(title='基建借款及专用借款表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 16 固定资产、存货及运输生产指标表 ------------------------------------------------
MINHANG_16_ROWS = (
    ('1', '一、固定资产情况'), ('2', '(一)固定资产原价'), ('3', '1.年初数'), ('4', '2.本年增加数'),
    ('5', '(1)购入'), ('6', '(2)融资租入'), ('7', '(3)盘盈'), ('8', '(4)其他'),
    ('9', '3.本年减少数'), ('10', '(1)报废清理'), ('11', '(2)盘亏'), ('12', '(3)其他'),
    ('13', '4.年末数'), ('14', '(1)生产用固定资产'), ('15', '其中:飞机'), ('16', '发动机'),
    ('17', '房屋、建筑物'), ('18', '其中:跑道、滑行道'), ('19', '车辆'), ('20', '设备'),
    ('21', '其他'), ('22', '(2)非生产用固定资产'), ('23', '其中:房屋、建筑物'), ('24', '车辆'),
    ('25', '设备'), ('26', '其他'), ('27', '(3)租出固定资产'), ('28', '(4)未使用固定资产'),
    ('29', '(5)不需用固定资产'), ('30', '(6)土地'), ('31', '(二)年末累计折旧'),
    ('32', '(三)年末固定资产净值'), ('33', '(四)融资租入固定资产原价'), ('34', '1.飞机'),
    ('35', '2.发动机'), ('36', '3.设备'), ('37', '其中:模拟机'), ('38', '特种车辆'),
    ('39', '(五)湿租固定资产价值'), ('40', '二、流动资产'), ('41', '(一)高价周转件'),
    ('42', '(二)航材消耗件'), ('43', '(三)机上供应品'), ('44', '三、主要生产指标'),
    ('45', '(一)期末飞机架数'), ('46', '(二)投入座位数(个)'), ('47', '(三)最大吨公里投入(万吨公里)'),
    ('48', '(四)最大客公里投入(万人公里)'), ('49', '其中:国内'), ('50', '国际'), ('51', '香港'),
    ('52', '澳门'), ('53', '(五)完成飞行小时'), ('54', '(六)客公里产出(万人公里)'),
    ('55', '其中:国内'), ('56', '国际'), ('57', '香港'), ('58', '澳门'), ('59', '(七)旅客运输量(万人)'),
    ('60', '其中:国内'), ('61', '国际'), ('62', '香港'), ('63', '澳门'), ('64', '(八)货邮运输量(吨)'),
    ('65', '(九)正班客座率(%)'), ('66', '其中:国内'), ('67', '国际'), ('68', '香港'), ('69', '澳门'),
    ('70', '(十)正班载运率(%)'), ('71', '(十一)飞机日利用率'), ('72', ''),
)
# 行次 → (科目, 正负) —— 只有能落到科目的行才在这里; 生产指标行走 volumes
MINHANG_16_ACCOUNTS = {
    '13': ('1501', 1), '31': ('1502', -1), '41': ('1216', 1), '42': ('1215', 1),
}
# 行次 → (volumes 指标, 航线过滤)
MINHANG_16_VOLUMES = {
    '46': ('可供座位', ''), '47': ('最大吨公里', ''), '48': ('最大客公里', ''),
    '53': ('飞行小时', ''), '54': ('客公里', ''),
    '59': ('旅客人数', ''), '64': ('货邮行运量', ''),
    '49': ('吨公里', '国内'), '50': ('吨公里', '国际'), '51': ('吨公里', '香港'), '52': ('吨公里', '澳门'),
    '55': ('客公里', '国内'), '56': ('客公里', '国际'), '57': ('客公里', '香港'), '58': ('客公里', '澳门'),
    '60': ('旅客人数', '国内'), '61': ('旅客人数', '国际'), '62': ('旅客人数', '香港'),
    '63': ('旅客人数', '澳门'),
}


def minhang_16(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 16 固定资产、存货及运输生产指标表。

    能落到科目的行取科目余额(固定资产原价、累计折旧、高价周转件、航材消耗件), 生产指标取
    `volumes`; **固定资产的增加/减少明细、各类别原价拆分、客座率/载运率/利用率这些行没有取数来源**,
    保持 0 —— 它们要么需要增减变动的逐笔登记, 要么需要飞机座位数、日利用小时这类生产台账。
    """
    def account_value(code, sign):
        return sign * ledger.balance_of(code, as_of)

    values = {}
    for line_no, (code, sign) in MINHANG_16_ACCOUNTS.items():
        values[line_no] = account_value(code, sign)
    values['32'] = values['13'] - values['31']
    for line_no, (metric, route) in MINHANG_16_VOLUMES.items():
        if route:
            values[line_no] = volumes.by_route(metric).get(route, Decimal('0'))
        else:
            values[line_no] = sum(volumes.by_plane(metric).values(), Decimal('0')) \
                if metric not in ('吨公里',) else sum(volumes.by_route(metric).values(), Decimal('0'))
    rows = [((label, line_no), (label, line_no, values.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_16_ROWS]
    return Matrix(title='固定资产、存货及运输生产指标表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 21 生产业务数据采集表: 业务量的行列表 --------------------------------------------
MINHANG_21_COLUMNS = ('航线', '国内国际', '机型') + (
    '班次', '飞行小时', '耗油量', '旅客人数', '起降架次', '飞行公里', '可供座位',
    '货邮行运量', '行李运量', '货物运量', '邮件运量', '最大吨公里', '最大客公里', '客公里', '吨公里',
    # 栏 16–22: 周转量按客运/行李/货物/邮件拆开
    '客运客公里', '客运吨公里', '行李吨公里', '货物吨公里', '邮件吨公里')


def minhang_21(volumes) -> Matrix:
    """民航企 21 生产业务数据采集表: 一行一个(航线, 机型), 列是各项业务量。

    全部取 `volumes`, 不碰账簿——这张表本来就是生产口径的录入表。
    原文栏 16–22 把周转量按客运/行李/货物/邮件再拆四份, 对应 `Volumes` 里那 5 个拆分指标;
    哪个指标没录就是 0, 与"没有这一栏"是两回事。
    """
    rows = []
    for (_period, route, plane) in sorted(volumes.rows):
        region = '国内' if route == '国内' else '国际'
        values = [volumes.get(route, plane, metric) for metric in MINHANG_21_COLUMNS[3:]]
        rows.append(((route, plane), (route, region, plane) + tuple(values)))
    return Matrix(title='生产业务数据采集表', columns=MINHANG_21_COLUMNS, rows=tuple(rows))


# --- 民航企 13 任务成本表: 成本按航线分摊, 四段结构相同 --------------------------------------
MINHANG_13_ROUTES = (('1', '国内航线'), ('8', '国际航线'), ('15', '香港航线'), ('22', '澳门航线'))


def minhang_13(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 13 任务成本表: 把各成本费用总额按航线运输周转量分摊。

    原文的分摊依据是"总额除以运输飞行总周转量再乘以各航线周转量", 所以权重统一取吨公里。
    每段七行: 合计、运输成本、其中油料、其中折旧、营业费用、管理费用、财务费用。
    """
    weights = volumes.by_route('吨公里')
    three = minhang_03(book, ledger, volumes, as_of, business='运输')
    cost_of = {line_no: row[2] for (_label, line_no), row in three.rows}
    pools = (
        ('1', '运输成本', cost_of.get('1', Decimal('0.00'))),
        ('2', '  其中:航空油料消耗', cost_of.get('9', Decimal('0.00'))),
        ('3', '    飞机、发动机折旧费', cost_of.get('12', Decimal('0.00'))),
        ('4', '营业费用', minhang_07(book, ledger, as_of).rows[-1][1][2]),
        ('5', '管理费用', minhang_08(book, ledger, as_of).rows[-1][1][2]),
        ('6', '财务费用', minhang_09(book, ledger, as_of).rows[-1][1][2]),
    )
    split = {key: allocate_by(total, weights) for key, _label, total in pools}
    rows = []
    for base_no, name in (('1', '国内航线'), ('8', '国际航线'), ('15', '香港航线'), ('22', '澳门航线')):
        base = int(base_no)
        route = name[:-2]
        values = {int(key): split[key].get(route, Decimal('0.00')) for key, _label, _total in pools}
        total = values[1] + values[4] + values[5] + values[6]
        rows.append((('一、%s成本费用合计' % name, str(base)),
                     ('一、%s成本费用合计' % name, str(base), total)))
        for key, label, _total in pools:
            text = '%s %s' % (name, label)
            rows.append(((text, str(base + int(key))), (text, str(base + int(key)), values[int(key)])))
    return Matrix(title='任务成本表 %s' % as_of, columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 11 收入水平情况表: 周转量、运输收入、吨公里收入水平 ------------------------------
MINHANG_11_ROWS = (
    ('1', '运输总周转量'),
    ('2', '(1)、国内航线运输周转量'), ('3', '客运周转量'), ('4', '专包机客运周转量'),
    ('5', '货邮运周转量'), ('6', '专包机货邮运周转量'),
    ('7', '(2)、国际航线运输周转量'), ('8', '客运周转量'), ('9', '专包机客运周转量'),
    ('10', '货邮运周转量'), ('11', '专包机货邮运周转量'),
    ('12', '(3)、香港航线运输周转量'), ('13', '客运周转量'), ('14', '专包机客运周转量'),
    ('15', '货邮运周转量'), ('16', '专包机货邮运周转量'),
    ('17', '(4)、澳门航线运输周转量'), ('18', '客运周转量'), ('19', '专包机客运周转量'),
    ('20', '货邮运周转量'), ('21', '专包机货邮运周转量'),
    ('22', '运输总收入'),
    ('23', '(1)、国内航线运输收入'), ('24', '客运收入'), ('25', '专包机客运收入'),
    ('26', '货邮运收入'), ('27', '专包机货邮运收入'),
    ('28', '(2)、国际航线运输收入'), ('29', '客运收入'), ('30', '专包机客运收入'),
    ('31', '货邮运收入'), ('32', '专包机货邮运收入'),
    ('33', '(3)、香港航线运输收入'), ('34', '客运收入'), ('35', '专包机客运收入'),
    ('36', '货邮运收入'), ('37', '专包机货邮运收入'),
    ('38', '(4)、澳门航线运输收入'), ('39', '客运收入'), ('40', '专包机客运收入'),
    ('41', '货邮运收入'), ('42', '专包机货邮运收入'),
    ('43', '吨公里收入水平'),
    ('44', '(1)、国内航线收入水平'), ('45', '客运吨公里收入水平'), ('46', '专包机客运吨公里收入水平'),
    ('47', '货运吨公里收入水平'), ('48', '专包机货邮运吨公里收入水平'),
    ('49', '(2)、国际航线收入水平'), ('50', '客运吨公里收入水平'), ('51', '专包机客运吨公里收入水平'),
    ('52', '货运吨公里收入水平'), ('53', '专包机货邮运吨公里收入水平'),
    ('54', '(3)、香港航线收入水平'), ('55', '客运吨公里收入水平'), ('56', '专包机客运吨公里收入水平'),
    ('57', '货运吨公里收入水平'), ('58', '专包机货邮运吨公里收入水平'),
    ('59', '(4)、澳门航线收入水平'), ('60', '客运吨公里收入水平'), ('61', '专包机客运吨公里收入水平'),
    ('62', '货运吨公里收入水平'), ('63', '专包机货邮运吨公里收入水平'),
)
MINHANG_11_ROUTE_BLOCKS = (('2', '国内'), ('7', '国际'), ('12', '香港'), ('17', '澳门'))


def _minhang_11_values(tons: dict, pax: dict, cargo: dict, revenue: dict,
                       pax_revenue: dict, cargo_revenue: dict) -> dict:
    """11 表的一整年数值: 周转量、运输收入、收入水平。本年与上年都走这一套。"""
    value = {'1': sum(tons.values(), Decimal('0'))}
    for base_no, route in MINHANG_11_ROUTE_BLOCKS:
        base = int(base_no)
        value[str(base)] = tons.get(route, Decimal('0'))
        value[str(base + 1)] = pax.get(route, Decimal('0'))
        value[str(base + 3)] = cargo.get(route, Decimal('0'))
    value['22'] = sum(revenue.values(), Decimal('0'))
    for base_no, route in (('23', '国内'), ('28', '国际'), ('33', '香港'), ('38', '澳门')):
        base = int(base_no)
        value[str(base)] = revenue.get(route, Decimal('0'))
        value[str(base + 1)] = pax_revenue.get(route, Decimal('0'))
        value[str(base + 3)] = cargo_revenue.get(route, Decimal('0'))
    value['43'] = _ratio(value['22'], value['1'])
    for base_no, route in (('44', '国内'), ('49', '国际'), ('54', '香港'), ('59', '澳门')):
        base = int(base_no)
        value[str(base)] = _ratio(revenue.get(route, Decimal('0')), tons.get(route, Decimal('0')))
        value[str(base + 1)] = _ratio(pax_revenue.get(route, Decimal('0')), pax.get(route, Decimal('0')))
        value[str(base + 3)] = _ratio(cargo_revenue.get(route, Decimal('0')), cargo.get(route, Decimal('0')))
    return value


def minhang_11(book: Book, ledger: Ledger, volumes, as_of: date, prior: dict = None) -> Matrix:
    """民航企 11 收入水平情况表: 本年与上年两栏的周转量、运输收入与吨公里收入水平。

    周转量取 `volumes` 的吨公里(含客运/行李/货物/邮件拆分), 收入取 02 表同一套 `收入项` 标签。
    `prior` 是上年的 {航线: {'吨公里','客运吨公里','货邮吨公里','收入','客运收入','货邮收入'}}。
    **专包机相关的 4 组行没有取数来源**: 业务量里分不出专包机, 两年都保持 0。
    """
    routes = ('国内', '国际', '香港', '澳门')
    tons = {r: volumes.by_route('吨公里').get(r, Decimal('0')) for r in routes}
    pax = {r: volumes.by_route('客运吨公里').get(r, Decimal('0')) for r in routes}
    cargo = {r: (volumes.by_route('行李吨公里').get(r, Decimal('0'))
                 + volumes.by_route('货物吨公里').get(r, Decimal('0'))
                 + volumes.by_route('邮件吨公里').get(r, Decimal('0'))) for r in routes}
    leaves = ledger.balance_by('5101', '收入项', as_of)

    def leaf(route, name):
        return -(leaves.get('%s航线/%s' % (route, name), Decimal('0.00')))

    pax_revenue = {r: leaf(r, '客运收入') for r in routes}
    cargo_revenue = {r: leaf(r, '货邮运收入') for r in routes}
    revenue = {r: pax_revenue[r] + cargo_revenue[r]
               + leaf(r, '专包机客运收入') + leaf(r, '专包机货邮运收入') for r in routes}
    current = _minhang_11_values(tons, pax, cargo, revenue, pax_revenue, cargo_revenue)

    def last(route, key):
        return Decimal(str((prior or {}).get(route, {}).get(key, 0)))

    previous = _minhang_11_values(
        {r: last(r, '吨公里') for r in routes}, {r: last(r, '客运吨公里') for r in routes},
        {r: last(r, '货邮吨公里') for r in routes}, {r: last(r, '收入') for r in routes},
        {r: last(r, '客运收入') for r in routes}, {r: last(r, '货邮收入') for r in routes})
    rows = [((label, line_no),
             (label, line_no, current.get(line_no, Decimal('0.00')),
              previous.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_11_ROWS]
    return Matrix(title='收入水平情况表 %s' % as_of,
                  columns=('项目', '行次', '本年实际数', '上年实际数'), rows=tuple(rows))


# --- 民航企 12 机型收支明细表: 行是指标, 列是机型 -------------------------------------------
MINHANG_12_ROWS = (
    ('1', '一、运输收入(未扣基金收入)'),
    ('2', '1.国内航线运输收入'), ('3', '2.国际航线运输收入'),
    ('4', '3.香港航线运输收入'), ('5', '4.澳门航线运输收入'),
    ('6', '二、通用航空收入'),
    ('7', '三、机型总成本'), ('8', '1.运输成本'), ('9', '2.通用航空成本'),
    ('10', '3.营业费用'), ('11', '4.管理费用'), ('12', '5.财务费用'),
    ('14', '运输飞行总周转量(万吨公里)'),
    ('15', '1.国内航线'), ('16', '2.国际航线'), ('17', '3.香港航线'), ('18', '4.澳门航线'),
    ('19', '(二)专业飞行换算吨公里'),
    ('20', '(三)飞行小时合计'), ('21', '1.生产飞行小时合计'),
    ('22', '(1)国内运输飞行小时'), ('23', '(2)国际运输飞行小时'),
    ('24', '(3)香港运输飞行小时'), ('25', '(4)澳门运输飞行小时'),
    ('26', '(5)通用航空飞行小时'),
    ('27', '2.熟练飞行小时'), ('28', '3.公务飞行小时'), ('29', '4.训练飞行小时'),
    ('31', '1.每吨公里运输收入'), ('32', '2.每飞行小时通用航空收入'),
    ('33', '3.每吨公里机型总成本'), ('34', '4.每飞行小时机型总成本'),
)
MINHANG_12_ROUTES = {'2': '国内', '3': '国际', '4': '香港', '5': '澳门'}


def minhang_12(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 12 机型收支明细表: 收入、机型总成本、生产情况与四项单位指标, 列按机型。

    收入按(航线, 机型)取 5101, 运输/通用航空成本取 03/04 的行 1, 三项期间费用按各机型吨公里
    分摊(原文只说"按机型收支明细表的三项费用…分摊", 没给权重, 这里取吨公里并在文档里写明)。
    """
    planes = list(volumes.planes())
    revenue = ledger.balance_by('5101', ('航线', '机型'), as_of)
    three = minhang_03(book, ledger, volumes, as_of, business='运输')
    four = minhang_04(book, ledger, volumes, as_of, business='通用')
    cost_of = lambda table, line_no, plane: next(
        (row[2 + planes.index(plane) + 1] for (label, no), row in table.rows if no == line_no),
        Decimal('0.00'))
    tons = volumes.by_plane('吨公里')
    weights = {plane: tons.get(plane, Decimal('0')) for plane in planes}
    period = {}
    for name, table in (('10', minhang_07(book, ledger, as_of)),
                        ('11', minhang_08(book, ledger, as_of)),
                        ('12', minhang_09(book, ledger, as_of))):
        period[name] = allocate_by(table.rows[-1][1][2], weights)

    value = {}
    for plane in planes:
        row = {}
        routes = {key: -revenue.get((route, plane), Decimal('0.00'))
                  for key, route in MINHANG_12_ROUTES.items()}
        for key, amount in routes.items():
            row[key] = amount
        row['6'] = -revenue.get(('通用航空', plane), Decimal('0.00'))
        row['1'] = sum(routes.values()) + row['6']
        row['8'] = cost_of(three, '1', plane)
        row['9'] = cost_of(four, '1', plane)
        row['10'] = period['10'].get(plane, Decimal('0.00'))
        row['11'] = period['11'].get(plane, Decimal('0.00'))
        row['12'] = period['12'].get(plane, Decimal('0.00'))
        row['7'] = row['8'] + row['9'] + row['10'] + row['11'] + row['12']
        for key, metric in (('14', '吨公里'), ('15', None), ('16', None), ('17', None), ('18', None),
                            ('19', None), ('20', '飞行小时'), ('21', '飞行小时'),
                            ('22', None), ('23', None), ('24', None), ('25', None),
                            ('26', None), ('27', None), ('28', None), ('29', None)):
            row[key] = volumes.by_plane(metric).get(plane, Decimal('0')) if metric else Decimal('0')
        row['31'] = _ratio(row['1'], row['14'])
        row['32'] = _ratio(row['6'], row['26'])
        row['33'] = _ratio(row['7'], row['14'])
        row['34'] = _ratio(row['7'], row['20'])
        value[plane] = row
    columns = ('项目', '行次', '所有机型') + tuple(planes)
    totals = {line_no: sum((value[p].get(line_no, Decimal('0.00')) for p in planes), Decimal('0.00'))
              for line_no, _label in MINHANG_12_ROWS}
    # 单位指标在"所有机型"列上按合计算, 不是把各机型的比率平均
    totals['31'] = _ratio(totals['1'], totals['14'])
    totals['32'] = _ratio(totals['6'], totals['26'])
    totals['33'] = _ratio(totals['7'], totals['14'])
    totals['34'] = _ratio(totals['7'], totals['20'])
    rows = []
    for line_no, label in MINHANG_12_ROWS:
        cells = [totals[line_no]] + [value[p].get(line_no, Decimal('0.00')) for p in planes]
        rows.append(((label, line_no), (label, line_no) + tuple(cells)))
    return Matrix(title='机型收支明细表 %s' % as_of, columns=columns, rows=tuple(rows))


# --- 民航企 15 基建借款及专用借款表: 六类借款, 每类年初/增加/减少/年末 ------------------------
# (组标题行次, 组名, 年初数行次, 增加数行次, 减少数行次, 年末数行次) —— 原文每组还夹着
# 借入数/应付利息/外币折差三个子项, 行次不连续, 所以逐组写死
MINHANG_15_GROUPS = (
    ('1', '一、拨改贷基建借款', '2', '3', '6', '7'),
    ('8', '二、其他基本建设借款', '9', '10', '13', '14'),
    ('15', '三、技术改造借款', '16', '17', '20', '21'),
    ('22', '四、车船飞机借款', '23', '24', '28', '29'),
    ('30', '五、日元贷款', '31', '32', '36', '37'),
    ('38', '六、其他长期借款', '39', '40', '44', '45'),
)


def minhang_15(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 15 基建借款及专用借款表。

    按 `借款种类=` 标签把 2301 长期借款分组; 年初数取年初余额, 本年增加/减少取区间发生额,
    年末数取期末余额。原文把增加数再拆"借入数 / 应付利息 / 外币折合差额", 这三项要更细的标签,
    本表只给增加数合计, 不拆。
    """
    start = date(as_of.year, 1, 1)
    opening = ledger.balance_by('2301', '借款种类', start)
    closing = ledger.balance_by('2301', '借款种类', as_of)
    flow = ledger.flow_by('2301', '借款种类', start, as_of)
    rows = []
    for title_no, title, opening_no, add_no, reduce_no, closing_no in MINHANG_15_GROUPS:
        kind = title.split('、', 1)[-1]
        debit, credit = flow.get(kind, (Decimal('0.00'), Decimal('0.00')))
        rows.append(((title, title_no), (title, title_no, Decimal('0.00'))))
        for text, line_no, amount in (
                ('%s 年初未还数' % kind, opening_no, -opening.get(kind, Decimal('0.00'))),
                ('%s 本年增加数' % kind, add_no, credit),
                ('%s 本年减少数' % kind, reduce_no, debit),
                ('%s 年末未还数' % kind, closing_no, -closing.get(kind, Decimal('0.00')))):
            rows.append(((text, line_no), (text, line_no, amount)))
    return Matrix(title='基建借款及专用借款表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 16 固定资产、存货及运输生产指标表 ------------------------------------------------
MINHANG_16_ROWS = (
    ('1', '一、固定资产情况'), ('2', '(一)固定资产原价'), ('3', '1.年初数'), ('4', '2.本年增加数'),
    ('5', '(1)购入'), ('6', '(2)融资租入'), ('7', '(3)盘盈'), ('8', '(4)其他'),
    ('9', '3.本年减少数'), ('10', '(1)报废清理'), ('11', '(2)盘亏'), ('12', '(3)其他'),
    ('13', '4.年末数'), ('14', '(1)生产用固定资产'), ('15', '其中:飞机'), ('16', '发动机'),
    ('17', '房屋、建筑物'), ('18', '其中:跑道、滑行道'), ('19', '车辆'), ('20', '设备'),
    ('21', '其他'), ('22', '(2)非生产用固定资产'), ('23', '其中:房屋、建筑物'), ('24', '车辆'),
    ('25', '设备'), ('26', '其他'), ('27', '(3)租出固定资产'), ('28', '(4)未使用固定资产'),
    ('29', '(5)不需用固定资产'), ('30', '(6)土地'), ('31', '(二)年末累计折旧'),
    ('32', '(三)年末固定资产净值'), ('33', '(四)融资租入固定资产原价'), ('34', '1.飞机'),
    ('35', '2.发动机'), ('36', '3.设备'), ('37', '其中:模拟机'), ('38', '特种车辆'),
    ('39', '(五)湿租固定资产价值'), ('40', '二、流动资产'), ('41', '(一)高价周转件'),
    ('42', '(二)航材消耗件'), ('43', '(三)机上供应品'), ('44', '三、主要生产指标'),
    ('45', '(一)期末飞机架数'), ('46', '(二)投入座位数(个)'), ('47', '(三)最大吨公里投入(万吨公里)'),
    ('48', '(四)最大客公里投入(万人公里)'), ('49', '其中:国内'), ('50', '国际'), ('51', '香港'),
    ('52', '澳门'), ('53', '(五)完成飞行小时'), ('54', '(六)客公里产出(万人公里)'),
    ('55', '其中:国内'), ('56', '国际'), ('57', '香港'), ('58', '澳门'), ('59', '(七)旅客运输量(万人)'),
    ('60', '其中:国内'), ('61', '国际'), ('62', '香港'), ('63', '澳门'), ('64', '(八)货邮运输量(吨)'),
    ('65', '(九)正班客座率(%)'), ('66', '其中:国内'), ('67', '国际'), ('68', '香港'), ('69', '澳门'),
    ('70', '(十)正班载运率(%)'), ('71', '(十一)飞机日利用率'), ('72', ''),
)
# 行次 → (科目, 正负) —— 只有能落到科目的行才在这里; 生产指标行走 volumes
MINHANG_16_ACCOUNTS = {
    '13': ('1501', 1), '31': ('1502', -1), '41': ('1216', 1), '42': ('1215', 1),
}
# 行次 → (volumes 指标, 航线过滤)
MINHANG_16_VOLUMES = {
    '46': ('可供座位', ''), '47': ('最大吨公里', ''), '48': ('最大客公里', ''),
    '53': ('飞行小时', ''), '54': ('客公里', ''),
    '59': ('旅客人数', ''), '64': ('货邮行运量', ''),
    '49': ('吨公里', '国内'), '50': ('吨公里', '国际'), '51': ('吨公里', '香港'), '52': ('吨公里', '澳门'),
    '55': ('客公里', '国内'), '56': ('客公里', '国际'), '57': ('客公里', '香港'), '58': ('客公里', '澳门'),
    '60': ('旅客人数', '国内'), '61': ('旅客人数', '国际'), '62': ('旅客人数', '香港'),
    '63': ('旅客人数', '澳门'),
}


def minhang_16(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 16 固定资产、存货及运输生产指标表。

    能落到科目的行取科目余额(固定资产原价、累计折旧、高价周转件、航材消耗件), 生产指标取
    `volumes`; **固定资产的增加/减少明细、各类别原价拆分、客座率/载运率/利用率这些行没有取数来源**,
    保持 0 —— 它们要么需要增减变动的逐笔登记, 要么需要飞机座位数、日利用小时这类生产台账。
    """
    def account_value(code, sign):
        return sign * ledger.balance_of(code, as_of)

    values = {}
    for line_no, (code, sign) in MINHANG_16_ACCOUNTS.items():
        values[line_no] = account_value(code, sign)
    values['32'] = values['13'] - values['31']
    for line_no, (metric, route) in MINHANG_16_VOLUMES.items():
        if route:
            values[line_no] = volumes.by_route(metric).get(route, Decimal('0'))
        else:
            values[line_no] = sum(volumes.by_plane(metric).values(), Decimal('0')) \
                if metric not in ('吨公里',) else sum(volumes.by_route(metric).values(), Decimal('0'))
    rows = [((label, line_no), (label, line_no, values.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_16_ROWS]
    return Matrix(title='固定资产、存货及运输生产指标表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 21 生产业务数据采集表: 业务量的行列表 --------------------------------------------
MINHANG_21_COLUMNS = ('航线', '国内国际', '机型') + (
    '班次', '飞行小时', '耗油量', '旅客人数', '起降架次', '飞行公里', '可供座位',
    '货邮行运量', '行李运量', '货物运量', '邮件运量', '最大吨公里', '最大客公里', '客公里', '吨公里',
    # 栏 16–22: 周转量按客运/行李/货物/邮件拆开
    '客运客公里', '客运吨公里', '行李吨公里', '货物吨公里', '邮件吨公里')


def minhang_21(volumes) -> Matrix:
    """民航企 21 生产业务数据采集表: 一行一个(航线, 机型), 列是各项业务量。

    全部取 `volumes`, 不碰账簿——这张表本来就是生产口径的录入表。
    原文栏 16–22 把周转量按客运/行李/货物/邮件再拆四份, 对应 `Volumes` 里那 5 个拆分指标;
    哪个指标没录就是 0, 与"没有这一栏"是两回事。
    """
    rows = []
    for (_period, route, plane) in sorted(volumes.rows):
        region = '国内' if route == '国内' else '国际'
        values = [volumes.get(route, plane, metric) for metric in MINHANG_21_COLUMNS[3:]]
        rows.append(((route, plane), (route, region, plane) + tuple(values)))
    return Matrix(title='生产业务数据采集表', columns=MINHANG_21_COLUMNS, rows=tuple(rows))


# --- 民航企 13 任务成本表: 成本按航线分摊, 四段结构相同 --------------------------------------
MINHANG_13_ROUTES = (('1', '国内航线'), ('8', '国际航线'), ('15', '香港航线'), ('22', '澳门航线'))


def minhang_13(book: Book, ledger: Ledger, volumes, as_of: date) -> Matrix:
    """民航企 13 任务成本表: 把各成本费用总额按航线运输周转量分摊。

    原文的分摊依据是"总额除以运输飞行总周转量再乘以各航线周转量", 所以权重统一取吨公里。
    每段七行: 合计、运输成本、其中油料、其中折旧、营业费用、管理费用、财务费用。
    """
    weights = volumes.by_route('吨公里')
    three = minhang_03(book, ledger, volumes, as_of, business='运输')
    cost_of = {line_no: row[2] for (_label, line_no), row in three.rows}
    pools = (
        ('1', '运输成本', cost_of.get('1', Decimal('0.00'))),
        ('2', '  其中:航空油料消耗', cost_of.get('9', Decimal('0.00'))),
        ('3', '    飞机、发动机折旧费', cost_of.get('12', Decimal('0.00'))),
        ('4', '营业费用', minhang_07(book, ledger, as_of).rows[-1][1][2]),
        ('5', '管理费用', minhang_08(book, ledger, as_of).rows[-1][1][2]),
        ('6', '财务费用', minhang_09(book, ledger, as_of).rows[-1][1][2]),
    )
    split = {key: allocate_by(total, weights) for key, _label, total in pools}
    rows = []
    for base_no, name in (('1', '国内航线'), ('8', '国际航线'), ('15', '香港航线'), ('22', '澳门航线')):
        base = int(base_no)
        route = name[:-2]
        values = {int(key): split[key].get(route, Decimal('0.00')) for key, _label, _total in pools}
        total = values[1] + values[4] + values[5] + values[6]
        rows.append((('一、%s成本费用合计' % name, str(base)),
                     ('一、%s成本费用合计' % name, str(base), total)))
        for key, label, _total in pools:
            text = '%s %s' % (name, label)
            rows.append(((text, str(base + int(key))), (text, str(base + int(key)), values[int(key)])))
    return Matrix(title='任务成本表 %s' % as_of, columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 民航企 11 收入水平情况表: 周转量、运输收入、吨公里收入水平 ------------------------------


# --- 民航企 14 工资总额及工资基金表 ----------------------------------------------------------
# 注意: 三份全文(卫税/维基/汇报书)都只有编制说明、没有表样网格, **行次是本仓按说明的项目顺序自拟的**。
# 拿到原文表样后只需核对行次, 项目名称与口径是按说明写的。
MINHANG_14_ROWS = (
    ('1', '一、职工工资总额'),
    ('2', '(一)工资总额主要构成'), ('3', '1.岗位工资'), ('4', '2.绩效工资'),
    ('5', '3.年功工资'), ('6', '4.基础工资'), ('7', '5.加班加点工资'),
    ('8', '(二)各类人员工资'),
    ('9', '二、工资基金'), ('10', '年初数'), ('11', '工资总额调整数'),
    ('12', '本年提取数'), ('13', '本年支出数'), ('14', '年末结余'),
)


def minhang_14(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 14 工资总额及工资基金表（**行次自拟**，原文表样未取得）。

    工资总额的五项构成与工资基金的五个项目按 `项目=` 标签从 2151 应付工资取数;
    工资总额合计与年末结余按说明的关系算: 结余 = 年初 + 调整 + 提取 − 支出。
    """
    detail = ledger.balance_by('2151', '项目', as_of)
    def raw(name):
        return -detail.get(name, Decimal('0.00'))      # 应付工资是贷方, 取正
    value = {line_no: raw(label.split('.', 1)[-1]) if line_no in
             ('3', '4', '5', '6', '7', '8', '10', '11', '12', '14') else Decimal('0.00')
             for line_no, label in MINHANG_14_ROWS}
    # 本年支出数是借方发生(实际发放), 取正; 其余工资基金项目都是贷方余额
    value['13'] = detail.get('本年支出数', Decimal('0.00'))
    value['1'] = sum(value[k] for k in ('3', '4', '5', '6', '7'))
    value['2'] = value['1']
    if not value['14']:
        value['14'] = value['10'] + value['11'] + value['12'] - value['13']
    rows = [((label, line_no), (label, line_no, value.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_14_ROWS]
    return Matrix(title='工资总额及工资基金表 %s（行次自拟）' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))
