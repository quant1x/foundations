# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表: 资产负债表与利润表。

列报口径随制度变, 所以利润表的行项目映射放在 `spec/report/<regime>.yaml`,
不写死在代码里。资产负债表按科目类别归集, 但对借方余额的负债科目做重分类
(应交税费借方余额是留抵税额, 列在资产侧, 不冲减负债)。
"""

from __future__ import annotations

import calendar
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Sequence

from mpr.yaml import loads

from .asof import Period
from .contracts import Book
from .documents import money
from .ledger import Ledger

REPORT_DIR = Path(__file__).parent / 'spec' / 'report'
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
        """渲染成文本: 标题、各段逐行, 末行是合计。

        :return: 多行文本, 每段末尾附该段合计
        """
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
    """取资产负债表映射: 先按时点解析报表格式, 该格式没配资产负债表时返回 None。

    :param book: 账套
    :param as_of: 报表日, 决定适用哪一版报表格式
    :param listing: 上市状态, `non_listed` 表示非上市
    :param adoption: 新准则执行状态(`a1` 未执行 / `a2` 已执行 / `partial`)
    :param regime: 会计制度, 如 `cas` / `small_enterprise`
    :param industry: 行业标识, 分行业格式据此选中
    :return: 映射内容, 键为 `assets` / `liabilities` / `equity`; 无资产负债表格式时为 None
    :raises ValueError: 该时点没有适用的报表格式(由 `_format_of` 抛出)
    """
    from mpr.yaml import loads
    fmt = _format_of(book, as_of, listing, adoption, regime, industry)
    if not fmt.get('balance'):
        return None
    path = REPORT_DIR / str(fmt['balance'])
    return loads(path.read_text(encoding='utf-8')).value if path.exists() else None


def balance_sheet(book: Book, ledger: Ledger, as_of: date, balances=None,
                  oci: Decimal | None = None, title: str | None = None,
                  extra_assets=()) -> Report:
    """资产负债表: 负债类科目出现借方余额时重分类到资产侧(留抵税额)。

    `balances` 是"科目 -> 金额"的只读视图, 供管理币种/列报币种展示使用;
    不传时直接从账簿取数。`extra_assets` 是外部送入的资产列项(如合并时按主体划分出来、
    不与其他主体应交税费抵消的留抵税额), 只加在资产侧, 不参与科目映射。

    :param book: 账套
    :param ledger: 账簿, 科目表与余额从这里取
    :param as_of: 报表日
    :param balances: "科目 -> 金额"的只读视图; 传了就不取账簿余额, 也不做映射格式归集
    :param oci: 外币报表折算差额, 正数传入, 列示时按权益减项(-oci)呈现
    :param title: 报表标题, 缺省为 `资产负债表 <报表日>`
    :param extra_assets: 外部送入的 (标签, 金额) 序列, 只加在资产侧
    :return: 资产/负债/所有者权益三段, 并附四个合计行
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
    """报表格式按时点解析, 与会计制度版本解耦(格式通知与准则修订不同步)。

    候选行按"行业 → 非通用范围 → 上市 → 接轨状态 → 准则基础"的优先级排序, 取最具体的一条。

    :param book: 账套, 保留在签名里供调用方统一传参, 解析本身不用
    :param day: 报表日, 落在格式的生效区间内才算候选
    :param listing: 上市状态, `non_listed` 表示非上市
    :param adoption: 新准则执行状态(`a1` 未执行 / `a2` 已执行 / `partial`)
    :param regime: 会计制度; `small_enterprise` 直接返回小企业格式
    :param industry: 行业标识, 与格式行登记的行业一致才作候选
    :return: 命中的格式行, 含 `income` / `balance` 文件名与 `basis`
    :raises ValueError: 该时点没有适用的报表格式
    """
    if regime == 'small_enterprise':
        # 小企业准则自带报表格式, 不参与 CAS 的格式通知时间轴
        return {'id': 'fmt_small', 'income': 'small_income.yaml',
                'balance': 'small_balance.yaml', 'basis': 'small'}
    path = REPORT_DIR / 'formats.yaml'
    rows = loads(path.read_text(encoding='utf-8')).value or []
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
    """取利润表行项目映射: 读 `_format_of` 命中的格式文件里的 `income` 段。

    映射文件缺失时返回空表, 由调用方给出空报表, 不在取数处抛错。

    :param book: 账套, 保留在签名里供调用方统一传参, 解析本身不用
    :param day: 报表日, 决定适用哪一版报表格式
    :param listing: 上市状态, `non_listed` 表示非上市
    :param adoption: 新准则执行状态(`a1` 未执行 / `a2` 已执行 / `partial`)
    :param regime: 会计制度, 如 `cas` / `small_enterprise`
    :param industry: 行业标识, 分行业格式据此选中
    :return: 行项目列表, 每项含 `label` / `accounts` / `side` 等键; 文件不存在时为空表
    :raises ValueError: 该时点没有适用的报表格式(由 `_format_of` 抛出)
    """
    fmt = _format_of(book, day, listing, adoption, regime, industry)
    path = REPORT_DIR / str(fmt['income'])
    if not path.exists():
        return []
    raw = loads(path.read_text(encoding='utf-8')).value or {}
    return raw.get('income') or []


def _resolve_codes(ledger, book: Book, day: date, keys) -> list:
    """报表映射里写的是**科目身份 key**, 这里换成当期编码。

    映射写 key 而不是编码: 科目换号(1462 → 别的号)只改别名表, 不用回来改报表格式。
    用 `ledger.coa()` 而不是 `book.coa()`: 分行业科目表(1993 会工/会商…)只在对应行业生效,
    拿通用科目表解析会把行业专用科目全丢掉。
    本期不存在的科目直接跳过 —— 分行业/增设科目只在该行业账套上出现。

    :param ledger: 账簿, 用它的 `coa()` 解析编码
    :param book: 账套
    :param day: 解析时点, 决定科目表版本
    :param keys: 科目身份 key 序列
    :return: 当期编码列表; 解析不到的 key 直接略过, 不出现在结果里
    """
    from .asof import ContractError
    from .contracts import code_for

    accounts = ledger.coa(book, day)
    out = []
    for key in keys:
        try:
            out.append(code_for(accounts, str(key), day))
        except ContractError:
            continue
    return out


def _sum_range(ledger: Ledger, codes: Sequence[str], start: date, end: date,
               aux: str | None = None) -> Decimal:
    """按借方发生额汇总指定科目在区间内的金额, 结账凭证不计入。

    :param ledger: 账簿
    :param codes: 科目编码序列
    :param start: 起始日(含)
    :param end: 截止日(含)
    :param aux: 辅助核算标签, 给了就只取分录 `aux` 里带该标签的行
    :return: 借方发生额合计
    """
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
                     rate: Decimal = Decimal(1),
                     period: Period | None = None,
                     rate_ytd: Decimal | None = None,
                     since: date | None = None,
                     until: date | None = None) -> Report:
    """利润表: 本期与本年累计两栏。`rate`/`rate_ytd` 仅用于展示币种折算。

    `period` 决定"本期"是哪一段: 月度、季度、半年、年度或企业生命周期末段都只是不同的
    起止日; 不给时按 `year/month` 取整月, 保持原有调用方式不变。期间越短, 本期与累计的
    平均汇率差得越远, 所以两栏各给一个折算率, `rate_ytd` 缺省时与 `rate` 相同。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度; 给了 `period` 时被 `period` 的截止年覆盖
    :param month: 月份; 给了 `period` 时被 `period` 的截止月覆盖
    :param rate: 本期折算率, 仅用于展示币种折算
    :param period: 期间; 不给时按 `year/month` 取整月
    :param rate_ytd: 本年累计折算率, 缺省与 `rate` 相同
    :param since: 取数起点, 给了就把起始日推到该日之后(不晚于原起始日)
    :param until: 取数终点, 给了就把截止日收在该日之前(不早于原截止日)
    :return: 报表, 两段(本期 / 本年累计)加四个合计行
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
        codes = _resolve_codes(ledger, book, end, item.get('accounts') or ())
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
        """汇总区间内带 `终止经营` 标签的损益, 贷方为正; 结账凭证不计入。

        :param start_day: 起始日(含)
        :param end_day: 截止日(含)
        :return: 损益合计(按分取整)
        """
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
    """用样例数据跑一遍导入、开账与结账, 打印资产负债表与利润表。

    :return: 进程退出码, 正常为 0
    """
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

    :param book: 账套
    :param ledger: 账簿, 类别取自 `coa()` 里的 `pl_class`
    :param year: 年度, 缺省区间的起点年
    :param month: 月份, 缺省区间的截止月
    :param period: 期间; 给了就覆盖 `year/month`
    :param since: 取数起点, 给了就把起始日推到该日之后
    :param until: 取数终点, 给了就把截止日收在该日之前
    :return: `{类别: 金额}`, 类别固定为经营/投资/筹资/所得税/终止经营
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
    """按损益类别出利润表(分类口径): 各类别逐行, 合计按经营→投资→筹资→终止经营逐级累加。

    金额为 0 的类别不列行, 合计行照列。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度, 缺省区间的起点年
    :param month: 月份, 缺省区间的截止月
    :param rate: 折算率, 仅用于展示币种折算
    :param period: 期间; 给了就覆盖 `year/month`
    :param since: 取数起点, 透传给 `profit_by_class`
    :param until: 取数终点, 透传给 `profit_by_class`
    :return: 报表, 一段(损益类别)加五个合计行
    """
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
    """按报表项目归集, 并承接旧口径的重分类: 资产贷方余额转负债、应交税费借方余额转资产。

    自设科目按登记的 parent 归并到法定科目; 本期科目表里不存在的项目整行不列示。
    长期项目里 12 个月内到期的部分按 `maturity_split` 转列一年内到期的项目。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :param mapping: 报表格式映射, 含 `assets` / `liabilities` / `equity` 三段
    :param oci: 外币报表折算差额, 正数传入, 列示时按权益减项(-oci)呈现
    :param title: 报表标题, 缺省为 `资产负债表 <报表日>`
    :return: 资产/负债/所有者权益三段, 并附四个合计行
    """
    order = {'assets': [], 'liabilities': [], 'equity': []}
    item_of = {}
    present = {acc.code for acc in ledger.coa(book, as_of)}
    for key in order:
        for item in mapping.get(key) or []:
            codes = _resolve_codes(ledger, book, as_of, item.get('accounts') or ())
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
            for code in _resolve_codes(ledger, book, as_of, item.get('accounts') or ()):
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
        for code in _resolve_codes(ledger, book, as_of, item.get('accounts') or ()):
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

# 01 表的列按原文是"航线/业务": 前四列按航线取数, 后两列按业务线取数(通用航空在 03/04/05 里叫"通用")
MINHANG_01_BUSINESS = {'通用航空': '通用', '机场服务': '机场服务'}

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
    """民航企 01 主营业务收支明细表: 项目 × 航线/业务。

    列的取数标签分两类: 国内/国际/香港/澳门 是航线(`航线=`), 通用航空/机场服务 是业务线
    (`业务=`)——机场服务的收入与成本本来就不挂在某条航线上, 按航线取会永远读成 0。
    分录没标的维度不进对应列, 不设"未分类"列, 否则看不出明细覆盖到没到。
    收入按贷方余额取正, 成本费用按借方余额取正; 营业利润 = 收入 − 基金 − 成本 − 三项费用 − 税金。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是航线/业务, 末行为营业利润
    """
    cols = MINHANG_COLUMNS
    rows = []
    profit = [Decimal('0.00')] * len(cols)
    for label, account, sign in MINHANG_01_ROWS:
        by_route = ledger.balance_by(account, '航线', as_of)
        by_business = ledger.balance_by(account, '业务', as_of)
        values = []
        for col in cols:
            business = MINHANG_01_BUSINESS.get(col)
            amount = by_business.get(business) if business else by_route.get(col)
            values.append(sign * (amount if amount is not None else Decimal('0.00')))
        values = tuple(values)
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
    'L21', 'L22', 'L23', 'L24', 'L25', 'L26', 'L27', 'L29', 'L34', 'L38', 'L39', 'L42', 'L48',
)


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    """比率类栏次: 分母为 0 时给 0, 不用 None 污染整行; 四舍五入到 6 位。

    :param numerator: 分子
    :param denominator: 分母
    :return: 比率, 分母为 0 时为 0.000000
    """
    if not denominator:
        return Decimal('0.000000')
    return (numerator / denominator).quantize(Decimal('0.000001'))


def minhang_22_row(values: dict) -> dict:
    """算民航企 22 表的一行(一条航线)的表内公式。

    `values` 传 L1..L48 里的输入栏(业务量、收入、成本), 返回全部输入栏 + 计算栏。
    公式照原文: L28 收入净额、L46 贡献毛益、L47 贡献毛益率、L64 利润, 以及 L65–L94 的各项水平值。

    :param values: 输入栏的取值, 键为 `L<栏号>`; 缺的栏按 0 参与计算
    :return: 输入栏原值 + 计算栏, 键为 `L<栏号>`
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


def minhang_20(book: Book, ledger: Ledger, as_of: date, since: date | None = None) -> Matrix:
    """民航企 20: 一行一个(航线, 机型), 收入按运输类型拆四栏。

    收入类科目是贷方余额, 取正; 基金与税金是借方科目(计提), 也取正; 起降费从成本明细里取。
    某个(航线, 机型)只在任一来源出现过就出行——不做笛卡尔积, 免得凭空造出没有业务的组合。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :param since: 取数起点; 给了按区间取数(季度表), 不给是从建账起的累计
    :return: 矩阵表, 行键为 (航线, 机型)
    """
    keys = set()
    # `since` 给了就按区间取数(季度表), 不给就是从建账起的累计
    revenue = ledger.balance_by('5101', ('航线', '机型'), as_of, since)
    split = ledger.balance_by('5101', ('航线', '机型', '运输类型'), as_of, since)
    fund = ledger.balance_by('5403', ('航线', '机型'), as_of, since)
    tax = ledger.balance_by('5402', ('航线', '机型'), as_of, since)
    # 起降费在 03 表里分成"国内机场起降服务费"和"国外机场起降服务费"两项, 20 表只列合计
    by_item = ledger.balance_by('5401', ('航线', '机型', '费用项'), as_of, since)
    landing = {}
    for (route, plane, item), amount in by_item.items():
        if '起降' in str(item):
            landing[(route, plane)] = landing.get((route, plane), Decimal('0.00')) + amount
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
        landing_value = landing.get((route, plane), Decimal('0.00'))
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

    :param total: 待分摊的合计
    :param weights: {键: 权重}, 键即分摊结果的键
    :return: {键: 分摊额}, 与 `weights` 同键, 分项之和等于 `total`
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

    :param costs: {成本项: 合计}, 键取自 `MINHANG_22_WEIGHTS`; 表里没有的项不分摊
    :param weights: {权重名: {航线: 数值}}
    :return: {航线: {成本项: 金额}}, 只含权重名有数据、且成本项确有的组合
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


def minhang_22(book: Book, ledger: Ledger, volumes, costs: dict | None = None,
               as_of: date | None = None,
               tables: tuple | None = None) -> Matrix:
    """民航企 22 航线经营成果分析表: 一条航线一行, 94 个栏次。

    输入三块: 20 表(收入侧, 按航线跨机型汇总)、`volumes`(业务量, 按航线汇总)、
    `costs`(各成本费用表的合计)。成本先按原文权重分摊到航线, 再逐航线跑表内公式。
    栏次沿用原文的 L1–L94, 列名就是栏号——原文本身就是按栏号写公式的。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 需支持 `routes()` / `by_route(指标)`
    :param costs: {成本项: 合计}; 不传就从 03/08/09 现取
    :param as_of: 报表日, 必填
    :param tables: 已算好的 (03, 08, 09) 矩阵, 传了就不再重算, 仅在 `costs` 未给时生效
    :return: 矩阵表, 一行为一条航线, 列为 `L1`–`L94`
    :raises ValueError: 没给 `as_of`
    """
    if as_of is None:                      # 表内取数一律按报表日, 没有默认日
        raise ValueError('民航企 22 需要报表日 as_of')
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
    weights['货邮行收入'] = {r: by_type['行李'].get(r, Decimal(0))
                             + by_type['货运'].get(r, Decimal(0))
                             + by_type['邮件'].get(r, Decimal(0)) for r in routes}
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
            'L38': item.get('客运代理手续费', Decimal(0)) + item.get('货运代理手续费', Decimal(0)),
            'L39': item.get('客运代理手续费', Decimal(0)),
            'L42': item.get('货运代理手续费', Decimal(0)),
            'L34': landing.get(route, Decimal(0)),
            'L29': landing.get(route, Decimal(0)) + sum(item.get(k, Decimal(0))
                                                          for k in MINHANG_22_VARIABLE),
            'L48': sum(item.get(k, Decimal(0)) for k in MINHANG_22_FIXED),
        }
        computed = minhang_22_row(values)
        rows.append((route, (route,) + tuple(computed.get('L%d' % i, Decimal(0))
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

    :param ledger: 账簿
    :param business: 业务线标签(`运输` / `通用` / `机场服务`)
    :param as_of: 报表日
    :return: {(机型, 费用项): 金额}; 账上一条业务线标签都没有时退回不分业务线的口径
    """
    three = ledger.balance_by('5401', ('机型', '费用项', '业务'), as_of)
    if not three:
        # 一条业务线标签都没有: 这张账没按业务线分工, 沿用不分业务的旧口径
        return ledger.balance_by('5401', ('机型', '费用项'), as_of)
    # 一旦账上出现了业务线标签, 就严格按业务线过滤: 漏打标签的分录不进任何一条线,
    # 差额会由跨表勾稽暴露出来, 比"猜它属于哪条线"诚实
    return {(plane, item): amount for (plane, item, line), amount in three.items()
            if line == business}


def minhang_03(book: Book, ledger: Ledger, volumes, as_of: date, business: str = '运输') -> Matrix:
    """民航企 03 运输成本表: 行是成本项, 列是机型(末列"所有机型"为各机型之和)。

    成本项按 `费用项=` 标签从 5401 取数; 生产指标(飞行小时、周转量)来自 `volumes`,
    按机型汇总。单位成本按"所有机型"那一列的成本除以对应生产指标。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供机型清单与飞行小时、吨公里
    :param as_of: 报表日
    :param business: 业务线标签, 用来把 5401 里另一条业务线的成本剔出去
    :return: 矩阵表, 列是"所有机型"+各机型
    """
    detail = _detail_by_plane(ledger, business, as_of)
    planes = list(volumes.planes())
    planes += sorted({plane for (plane, _item) in detail if plane not in planes})
    columns = ('项目', '行次', '所有机型') + tuple(planes)
    def value_of(item, plane):
        """取某机型的某费用项金额; `plane` 为空串时返回所有机型之和。

        :param item: `费用项=` 标签
        :param plane: 机型; 空串表示"所有机型"
        :return: 金额
        """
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
    indirect = {plane: sum((detail.get((p, label), Decimal('0.00'))
                            for p in (planes if not plane else [plane])
                            for label in MINHANG_05_LABELS), Decimal('0.00'))
                for plane in [''] + planes}
    total = {plane: direct[plane] + indirect[plane] for plane in direct}

    def line(label, line_no, mapping):
        """拼一行: 行名与行次做键, 值按"所有机型"+各机型的顺序取。

        :param label: 行名
        :param line_no: 行次
        :param mapping: {机型(空串为所有机型): 金额}
        :return: (行键, 行元组)
        """
        return ((label, line_no), (label, line_no) + tuple(mapping[p] for p in [''] + planes))

    rows.insert(0, line('一、运输成本', '1', total))
    rows.insert(1, line('1、直接营运费', '2', direct))
    rows.append(line('2、间接营运费', '25', indirect))

    def hours_of(plane):
        """取某机型的飞行小时; `plane` 为空串时返回所有机型之和。

        :param plane: 机型; 空串表示"所有机型"
        :return: 飞行小时
        """
        return hours.get(plane, Decimal(0)) if plane else sum(hours.values(), Decimal(0))

    def tons_of(plane):
        """取某机型的吨公里; `plane` 为空串时返回所有机型之和。

        :param plane: 机型; 空串表示"所有机型"
        :return: 吨公里
        """
        return tons.get(plane, Decimal(0)) if plane else sum(tons.values(), Decimal(0))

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


MINHANG_07_SUBTOTALS = {
    '14': ('15', '17', '19', '21'),
    '1': tuple(str(k) for k in list(range(2, 15))) + ('23', '24', '25'),
    '38': ('39', '41', '43', '45'),
    '26': tuple(str(k) for k in list(range(27, 39))) + ('47', '48', '49'),
}
MINHANG_08_SUBTOTALS = {
    '17': ('18', '19', '20', '21'),
    '1': ('2',) + tuple(str(k) for k in range(6, 14)),
}


def _expense_table(ledger: Ledger, account: str, rows, total_row, title: str, as_of: date,
                   subtotals: dict | None = None) -> Matrix:
    """费用类表: 一行一个费用项, 按 `费用项=` 标签从费用科目取数。

    合计取科目总账余额; 小计行(如 07 的"一、国内销售机构费用")与"其中"行按标签取,
    不自动累加——原文的层级是"小计 + 其中", 自动累加容易把其中项算两遍。

    :param ledger: 账簿
    :param account: 费用科目编码, 如 5501
    :param rows: (行次, 行名) 序列, 行名即 `费用项=` 标签
    :param total_row: (行次, 行名), 合计行
    :param title: 报表标题
    :param as_of: 报表日
    :param subtotals: {小计行次: 参与累加的明细行次}; 不给则只出明细行
    :return: 矩阵表, 列是项目/行次/金额
    """
    detail = ledger.balance_by(account, '费用项', as_of)
    value = {line_no: detail.get(label, Decimal('0.00')) for line_no, label in rows}
    # 小计行按明细累加(顺序即依赖顺序: 代理业务手续费先算, 再算它所在一级段)
    for line_no, children in (subtotals or {}).items():
        value[line_no] = sum((value.get(child, Decimal('0.00')) for child in children),
                             Decimal('0.00'))
    out = [((label, line_no), (label, line_no, value.get(line_no, Decimal('0.00'))))
           for line_no, label in rows]
    # 合计取科目余额, 不取明细行之和: 两者不等就说明有费用没打 `费用项=` 标签,
    # 差额会直接暴露在表上, 比把差额摊进某一行诚实
    total = ledger.balance_of(account, as_of)      # 费用类借方为正
    out.append(((total_row[1], total_row[0]), (total_row[1], total_row[0], total)))
    return Matrix(title=title, columns=('项目', '行次', '金额'), rows=tuple(out))


def minhang_07(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 07 营业费用表。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额
    """
    return _expense_table(ledger, '5501', MINHANG_07_ROWS, MINHANG_07_TOTAL,
                          '营业费用表 %s' % as_of, as_of, MINHANG_07_SUBTOTALS)


def minhang_08(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 08 管理费用表。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额
    """
    return _expense_table(ledger, '5502', MINHANG_08_ROWS, MINHANG_08_TOTAL,
                          '管理费用表 %s' % as_of, as_of, MINHANG_08_SUBTOTALS)


def minhang_09(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 09 财务费用表。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额
    """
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


def minhang_22_costs(three: Matrix, eight: Matrix | None = None,
                     nine: Matrix | None = None) -> dict:
    """从 03(运输成本)、08(管理费用)、09(财务费用) 的矩阵里取出 22 表要的成本项合计。

    07 的代理费口径依赖"国内/国际 × 客/货 × BSP/CASS"的明细交叉, 这里不猜, 需要时由调用方
    显式传进来。起降费也不在这里: 22 表规定从 20 表直接取。

    :param three: 03 运输成本表的矩阵
    :param eight: 08 管理费用表的矩阵; 给了才出"管理费用"一项
    :param nine: 09 财务费用表的矩阵; 给了才出"租机利息"与"其他财务费用"两项
    :return: {成本项: 合计}, 键取自 `MINHANG_22_WEIGHTS`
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


def minhang_04(book: Book, ledger: Ledger, volumes, as_of: date, business: str = '通用') -> Matrix:
    """民航企 04 通用航空成本表: 行是通用航空成本项, 列是机型。

    取数口径与 03 相同(5401 + `机型=` + `费用项=`), 只是成本项少了国际口径的几行、
    多了作业准备费与作业赔偿费; 单位成本按飞行小时算, 没有吨公里口径。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供机型清单与飞行小时、耗油量
    :param as_of: 报表日
    :param business: 业务线标签, 用来把 5401 里运输成本那一部分剔出去
    :return: 矩阵表, 列是"所有机型"+各机型
    """
    detail = _detail_by_plane(ledger, business, as_of)
    planes = list(volumes.planes())
    planes += sorted({plane for (plane, _item) in detail if plane not in planes})
    columns = ('项目', '行次', '所有机型') + tuple(planes)

    def value_of(item, plane):
        """取某机型的某费用项金额; `plane` 为空串时返回所有机型之和。

        :param item: `费用项=` 标签
        :param plane: 机型; 空串表示"所有机型"
        :return: 金额
        """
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
    indirect = {plane: sum((detail.get((p, label), Decimal('0.00'))
                            for p in (planes if not plane else [plane])
                            for label in MINHANG_05_LABELS), Decimal('0.00'))
                for plane in [''] + planes}
    total = {plane: direct[plane] + indirect[plane] for plane in direct}

    def line(label, line_no, mapping):
        """拼一行: 行名与行次做键, 值按"所有机型"+各机型的顺序取。

        :param label: 行名
        :param line_no: 行次
        :param mapping: {机型(空串为所有机型): 金额}
        :return: (行键, 行元组)
        """
        return ((label, line_no), (label, line_no) + tuple(mapping[p] for p in [''] + planes))

    rows.insert(0, line('一、通用航空成本', '1', total))
    rows.insert(1, line('1.直接营运费', '2', direct))
    rows.append(line('2.间接营运费', '23', indirect))

    def hours_of(plane):
        """取某机型的飞行小时; `plane` 为空串时返回所有机型之和。

        :param plane: 机型; 空串表示"所有机型"
        :return: 飞行小时
        """
        return hours.get(plane, Decimal(0)) if plane else sum(hours.values(), Decimal(0))

    def fuel_of(plane):
        """取某机型的耗油量; `plane` 为空串时返回所有机型之和。

        :param plane: 机型; 空串表示"所有机型"
        :return: 耗油量
        """
        return fuel.get(plane, Decimal(0)) if plane else sum(fuel.values(), Decimal(0))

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

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额, 末行为机场服务费用合计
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
# 03 的"间接营运费"、04 的"间接营运费"就是 05 表这一批明细的合计: 同一个池子只能有一个口径,
# 所以那两行不再取单列的 `费用项=间接营运费`, 改为按这里的标签名汇总
MINHANG_05_LABELS = frozenset(label for line_no, label in MINHANG_05_ROWS
                              if line_no not in MINHANG_05_SUB)


def minhang_05(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 05 间接营运费用明细表: 行是费用性质, 列是运输成本 / 通用航空成本 / 合计。

    合计取明细之和; 与 03 的"间接营运费"、04 的"间接营运费"是否对得上, 由调用方交叉核对——
    这里不替它兜底, 差异说明有的费用没打 `业务=` 或 `费用项=` 标签。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/运输成本/通用航空成本/合计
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
    应扣基金(24–27)不在这里——它是 5403 的计提额, 不是 5101 的收入项, 见 `MINHANG_02_FUND`。

    :return: {行次: `收入项=` 标签}
    """
    tags = {}
    for start, region in ((4, '国内航线'), (9, '国际航线'), (14, '香港航线'), (19, '澳门航线')):
        for offset, label in enumerate(('客运收入', '货邮运收入', '专包机客运收入', '专包机货邮运收入')):
            tags[str(start + offset)] = '%s/%s' % (region, label)
    for line_no, label in (('29', '航空摄影收入'), ('30', '石油勘探收入'), ('31', '农业飞行收入'),
                           ('32', '林业飞行收入'), ('33', '其他收入')):
        tags[line_no] = '通用航空/%s' % label
    for line_no in range(35, 53):
        label = dict(MINHANG_02_ROWS)[str(line_no)].strip()
        tags[str(line_no)] = '机场服务/%s' % label
    tags['53'] = '代理手续费收入'
    tags['54'] = '其他收入'
    return tags


# 行次 → 航线: 应扣基金是 5403 按 `航线=` 计提的, 与 5101 的收入项标签无关
MINHANG_02_FUND = {'24': '国内', '25': '国际', '26': '香港', '27': '澳门'}

MINHANG_02_TAGS = _minhang_02_tags()


def minhang_02(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 02 主营业务收入表: 55 行按收入类别展开, 金额取 5101 的 `收入项=` 标签。

    叶子行的标签见 `MINHANG_02_TAGS`(机场服务那一段用行号做尾缀, 因为表样的项目名太长);
    应扣基金(行 23–27)取 5403 的余额而不是 5101——基金是计提, 账上不冲收入项, 取 5101 会恒为 0。
    小计自下而上累加, 行 1"运输收入" = 行 2 未扣基金的收入 − 行 23 应扣基金。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额, 末行为主营业务收入合计
    """
    leaves = ledger.balance_by('5101', '收入项', as_of)
    fund = ledger.balance_by('5403', '航线', as_of)
    value = {line_no: -leaves.get(MINHANG_02_TAGS[line_no], Decimal('0.00'))
             for line_no in MINHANG_02_TAGS}
    for line_no, route in MINHANG_02_FUND.items():
        value[line_no] = fund.get(route, Decimal('0.00'))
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
    """把表样行名还原成取数标签: 去掉序号与"其中："前缀, 例如 "1.价拨材料收入" → "价拨材料收入"。

    :param label: 表样里的行名
    :return: 取数标签
    """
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

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额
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
    生产情况按(航线, 机型)取业务量: 15–18 是四航线的吨公里、22–25 是飞行小时, 14 = 四航线之和;
    19 专业飞行换算吨公里(需换算系数)、27–29 熟练/公务/训练小时没有取数来源, 保持 0。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供机型清单、吨公里、飞行小时与按(航线, 机型)的拆分
    :param as_of: 报表日
    :return: 矩阵表, 列是"所有机型"+各机型; 单位指标在"所有机型"列上按合计算, 不是各机型比率的平均
    """
    planes = list(volumes.planes())
    revenue = ledger.balance_by('5101', ('航线', '机型'), as_of)
    three = minhang_03(book, ledger, volumes, as_of, business='运输')
    four = minhang_04(book, ledger, volumes, as_of, business='通用')
    def cost_of(table, line_no, plane):
        """取某表某行次在某机型列上的金额; 行次不存在时给 0。

        :param table: 矩阵表
        :param line_no: 行次
        :param plane: 机型, 须在该表的列里
        :return: 金额
        """
        return next(
            (row[2 + planes.index(plane) + 1] for (label, no), row in table.rows if no == line_no),
            Decimal('0.00'))
    tons = volumes.by_plane('吨公里')
    weights = {plane: tons.get(plane, Decimal(0)) for plane in planes}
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
        for offset, (_key, route) in enumerate(sorted(MINHANG_12_ROUTES.items())):
            row[str(15 + offset)] = volumes.get(route, plane, '吨公里')
            row[str(22 + offset)] = volumes.get(route, plane, '飞行小时')
        row['26'] = volumes.get('通用航空', plane, '飞行小时')
        # 运输飞行总周转量只含四条运输航线, 专业飞行(通用航空)在 19 行单独列
        row['14'] = sum((row[str(k)] for k in range(15, 19)), Decimal(0))
        row['20'] = volumes.by_plane('飞行小时').get(plane, Decimal(0))
        row['21'] = sum((row[str(k)] for k in range(22, 27)), Decimal(0))
        for key in ('19', '27', '28', '29'):
            row[key] = Decimal(0)      # 换算吨公里与熟练/公务/训练小时没有取数来源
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

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日, 也是本年的截止日
    :return: 矩阵表, 列是项目/行次/金额, 按 `MINHANG_15_GROUPS` 逐组出行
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
# 49–52 是第 48 行"(四)最大客公里投入"的航线拆分(原文行次紧接 48、在 53 之前), 不是第 47 行的吨公里
MINHANG_16_VOLUMES = {
    '46': ('可供座位', ''), '47': ('最大吨公里', ''), '48': ('最大客公里', ''),
    '53': ('飞行小时', ''), '54': ('客公里', ''),
    '59': ('旅客人数', ''), '64': ('货邮行运量', ''),
    '49': ('最大客公里', '国内'), '50': ('最大客公里', '国际'),
    '51': ('最大客公里', '香港'), '52': ('最大客公里', '澳门'),
    '55': ('客公里', '国内'), '56': ('客公里', '国际'), '57': ('客公里', '香港'), '58': ('客公里', '澳门'),
    '60': ('旅客人数', '国内'), '61': ('旅客人数', '国际'), '62': ('旅客人数', '香港'),
    '63': ('旅客人数', '澳门'),
}

# 用途 → 行次: 这几类是独立一类, 不再按类别细化
MINHANG_16_USAGE = {'租出': '27', '未使用': '28', '不需用': '29', '土地': '30'}
# 类别 → 行次(元组里第二个是"其中"行: 房屋建筑物含跑道、滑行道, 设备含模拟机, 车辆含特种车辆)
MINHANG_16_PRODUCTION = {
    '飞机': ('15',), '发动机': ('16',), '房屋建筑物': ('17',), '跑道滑行道': ('17', '18'),
    '车辆': ('19',), '特种车辆': ('19',), '设备': ('20',), '模拟机': ('20',), '其他': ('21',),
}
MINHANG_16_NONPRODUCTION = {
    '房屋建筑物': ('23',), '车辆': ('24',), '特种车辆': ('24',),
    '设备': ('25',), '模拟机': ('25',), '其他': ('26',),
}
# 融资租入原价(33–38): 与上面的类别拆分是同一批卡片, 只是按取得方式再筛一遍
MINHANG_16_LEASED = {'飞机': ('34',), '发动机': ('35',), '设备': ('36',), '模拟机': ('36', '37'),
                     '特种车辆': ('38',)}


def minhang_16_assets(assets, as_of: date) -> dict:
    """民航企 16 表的固定资产段(行 3–30、33–39): 由固定资产台账汇总。

    一张卡片就是一条台账, 原值口径与 1501 一致(台账是 1501 的明细账); 这里只汇总, 不插补。
    行 3 年初数 = 年初已在账上的卡片, 行 4/9 本年增加/减少按启用日与处置日落在本年判断,
    行 13 年末数 = 已启用且未处置的卡片; 行 14–30 是年末数按用途与类别的拆分。

    :param assets: 固定资产台账卡片序列
    :param as_of: 报表日, 也是本年的截止日
    :return: {行次: 原价}, 行次为字符串
    """
    start = date(as_of.year, 1, 1)
    zero = Decimal('0.00')
    # 31/32 是累计折旧与净值, 取 1502/1501, 不由台账汇总
    value = {str(k): zero for k in list(range(3, 31)) + list(range(33, 40))}
    add_line = {'购入': '5', '融资租入': '6', '盘盈': '7', '其他': '8'}
    reduce_line = {'报废清理': '10', '盘亏': '11', '其他': '12'}
    for asset in assets:
        if asset.start > as_of:                      # 还没取得
            continue
        disposed = asset.disposed is not None and asset.disposed <= as_of
        if asset.start < start:
            if not (asset.disposed is not None and asset.disposed < start):
                value['3'] += asset.cost
        else:
            value[add_line.get(asset.acquired, '8')] += asset.cost
            value['4'] += asset.cost
        if disposed and asset.disposed is not None and asset.disposed >= start:
            value[reduce_line.get(asset.disposal_kind, '12')] += asset.cost
            value['9'] += asset.cost
        if disposed:
            continue
        value['13'] += asset.cost
        if asset.wet_lease:
            value['39'] += asset.cost
        if asset.acquired == '融资租入':
            for line_no in MINHANG_16_LEASED.get(asset.category, ('36',)):
                value[line_no] += asset.cost
        usage_line = MINHANG_16_USAGE.get(asset.usage)
        if usage_line:
            value[usage_line] += asset.cost
            continue
        production = asset.usage != '非生产用'
        table = MINHANG_16_PRODUCTION if production else MINHANG_16_NONPRODUCTION
        for line_no in table.get(asset.category, ('21',) if production else ('26',)):
            value[line_no] += asset.cost
    value['14'] = sum((value[k] for k in ('15', '16', '17', '19', '20', '21')), zero)
    value['22'] = sum((value[k] for k in ('23', '24', '25', '26')), zero)
    value['33'] = sum((value[k] for k in ('34', '35', '36', '38')), zero)
    return value


def minhang_16(book: Book, ledger: Ledger, volumes, as_of: date, assets=None) -> Matrix:
    """民航企 16 固定资产、存货及运输生产指标表。

    给了固定资产台账(`assets`)时, 行 3–30、33–39 的原价与增减明细由台账汇总(台账是 1501 的明细账,
    两者应当相等); 不给就只出 1501 的原价, 明细留 0——不凭余额反推增减。
    累计折旧取 1502、高价周转件/航材消耗件取 1216/1215; 生产指标取 `volumes`。
    客座率/载运率/日利用率的公式原文没给, 按民航统计的通用口径算; 飞机架数来自业务量。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供生产指标与按(期间, 航线, 机型)的明细
    :param as_of: 报表日, 也是本年的截止日
    :param assets: 固定资产台账; 不给则只出科目余额, 增减明细留 0
    :return: 矩阵表, 列是项目/行次/金额
    """
    def account_value(code, sign):
        """按方向系数取科目期末余额。

        :param code: 科目编码
        :param sign: 方向系数
        :return: 余额
        """
        return sign * ledger.balance_of(code, as_of)

    values = {}
    for line_no, (code, sign) in MINHANG_16_ACCOUNTS.items():
        values[line_no] = account_value(code, sign)
    if assets is not None:
        values.update(minhang_16_assets(assets, as_of))
    values['32'] = values['13'] - values['31']
    for line_no, (metric, route) in MINHANG_16_VOLUMES.items():
        if route:
            values[line_no] = volumes.by_route(metric).get(route, Decimal(0))
        else:
            values[line_no] = sum(volumes.by_plane(metric).values(), Decimal(0)) \
                if metric not in ('吨公里',) else sum(volumes.by_route(metric).values(), Decimal(0))
    # 架数与三个比率: 原文表样只列项目名、没给公式, 这里按民航统计的通用口径算
    #   客座率 = 客公里产出 ÷ 最大客公里投入; 载运率 = 吨公里产出 ÷ 最大吨公里投入;
    #   日利用率 = 飞行小时 ÷ (飞机架数 × 日历天数)
    # 架数是机队存量: 同一机型飞多条航线时, 各航线登记的是同一批飞机, 只能取最大值不能相加
    fleet = {}
    for (period, _route, plane), metrics in volumes.rows.items():
        if period != '本年':
            continue
        fleet[plane] = max(fleet.get(plane, Decimal(0)),
                           metrics.get('飞机架数', Decimal(0)))
    planes = sum(fleet.values(), Decimal(0))
    values['45'] = planes
    values['65'] = _ratio(values.get('54', Decimal(0)), values.get('48', Decimal(0))) * 100
    values['70'] = _ratio(sum(volumes.by_route('吨公里').values(), Decimal(0)),
                          values.get('47', Decimal(0))) * 100
    values['71'] = _ratio(values.get('53', Decimal(0)), planes * 365)
    for base, route in (('66', '国内'), ('67', '国际'), ('68', '香港'), ('69', '澳门')):
        values[base] = _ratio(volumes.by_route('客公里').get(route, Decimal(0)),
                              volumes.by_route('最大客公里').get(route, Decimal(0))) * 100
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
    哪个指标没录就是 0, 与"没有这一栏"是两回事。专包机的两项周转量原文没有栏位, 21 表不列,
    只给 11 表用。

    :param volumes: 业务量
    :return: 矩阵表, 行键为 (航线, 机型)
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

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供各航线吨公里作为分摊权重
    :param as_of: 报表日
    :return: 矩阵表, 列是项目/行次/金额, 四条航线各一段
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


def _minhang_11_values(tonnes: dict, revenues: dict) -> dict:
    """11 表的一整年数值: 周转量、运输收入、收入水平。本年与上年都走这一套。

    两个入参都是 `{航线: (合计, 客运, 专包机客运, 货邮, 专包机货邮)}`——原文把专包机从客运/货邮里
    单列, 所以五项各自独立, 合计不重复包含。周转量段的行次是 base..base+4, 收入段与收入水平段
    用同一套偏移: 1=客运、2=专包机客运、3=货邮、4=专包机货邮。

    :param tonnes: {航线: (合计, 客运, 专包机客运, 货邮, 专包机货邮)}, 单位吨公里
    :param revenues: 同结构的收入
    :return: {行次: 数值}, 含周转量、收入与按吨公里算的收入水平
    """
    def at(source, route, offset):
        """取某航线元组的第 `offset` 项; 航线不存在时给 0。

        :param source: {航线: 元组}
        :param route: 航线
        :param offset: 元组下标
        :return: 数值
        """
        row = source.get(route)
        return row[offset] if row else Decimal(0)

    value = {'1': sum((row[0] for row in tonnes.values()), Decimal(0))}
    for base_no, route in MINHANG_11_ROUTE_BLOCKS:
        base = int(base_no)
        for offset in range(5):
            value[str(base + offset)] = at(tonnes, route, offset)
    value['22'] = sum((row[0] for row in revenues.values()), Decimal(0))
    for base_no, route in (('23', '国内'), ('28', '国际'), ('33', '香港'), ('38', '澳门')):
        base = int(base_no)
        for offset in range(5):
            value[str(base + offset)] = at(revenues, route, offset)
    value['43'] = _ratio(value['22'], value['1'])
    for base_no, route in (('44', '国内'), ('49', '国际'), ('54', '香港'), ('59', '澳门')):
        base = int(base_no)
        for offset in (1, 2, 3, 4):
            value[str(base + offset)] = _ratio(at(revenues, route, offset), at(tonnes, route, offset))
    return value


def minhang_11(book: Book, ledger: Ledger, volumes, as_of: date,
               prior: dict | None = None) -> Matrix:
    """民航企 11 收入水平情况表: 本年与上年两栏的周转量、运输收入与吨公里收入水平。

    周转量取 `volumes` 的吨公里(含客运/专包机客运/行李/货物/邮件/专包机货邮拆分), 收入取 02 表
    同一套 `收入项` 标签。专包机是独立口径: 它的周转量与收入都不含在客运/货邮里, 但含在航线合计里。
    `prior` 是上年的 {航线: {'吨公里','客运吨公里','专包机客运吨公里','货邮吨公里',
    '专包机货邮吨公里','收入','客运收入','专包机客运收入','货邮收入','专包机货邮收入'}}。

    :param book: 账套
    :param ledger: 账簿
    :param volumes: 业务量, 提供各航线的吨公里及其拆分
    :param as_of: 报表日
    :param prior: 上年数, 键与 `volumes` 的指标名对齐; 不给则上年栏全为 0
    :return: 矩阵表, 列为项目/行次/本年实际数/上年实际数
    """
    routes = ('国内', '国际', '香港', '澳门')
    leaves = ledger.balance_by('5101', '收入项', as_of)
    by = {metric: volumes.by_route(metric) for metric in
          ('吨公里', '客运吨公里', '专包机客运吨公里', '行李吨公里', '货物吨公里', '邮件吨公里',
           '专包机货邮吨公里')}

    def leaf(route, name):
        """取某航线某个收入项叶子行的金额, 贷方余额取正。

        :param route: 航线
        :param name: `收入项=` 标签
        :return: 金额
        """
        return -(leaves.get('%s航线/%s' % (route, name), Decimal('0.00')))

    tonnes = {}
    money = {}
    for route in routes:
        cargo = sum((by[metric].get(route, Decimal(0))
                     for metric in ('行李吨公里', '货物吨公里', '邮件吨公里')), Decimal(0))
        tonnes[route] = (by['吨公里'].get(route, Decimal(0)),
                         by['客运吨公里'].get(route, Decimal(0)),
                         by['专包机客运吨公里'].get(route, Decimal(0)),
                         cargo,
                         by['专包机货邮吨公里'].get(route, Decimal(0)))
        pax_revenue = leaf(route, '客运收入')
        pax_charter = leaf(route, '专包机客运收入')
        cargo_revenue = leaf(route, '货邮运收入')
        cargo_charter = leaf(route, '专包机货邮运收入')
        money[route] = (pax_revenue + pax_charter + cargo_revenue + cargo_charter,
                        pax_revenue, pax_charter, cargo_revenue, cargo_charter)
    current = _minhang_11_values(tonnes, money)

    def past(route, key):
        """取上年数; 没给 `prior` 或该键缺席时为 0。

        :param route: 航线
        :param key: 指标名
        :return: 数值
        """
        return Decimal(str((prior or {}).get(route, {}).get(key, 0)))

    previous = _minhang_11_values(
        {r: (past(r, '吨公里'), past(r, '客运吨公里'), past(r, '专包机客运吨公里'),
             past(r, '货邮吨公里'), past(r, '专包机货邮吨公里')) for r in routes},
        {r: (past(r, '收入'), past(r, '客运收入'), past(r, '专包机客运收入'),
             past(r, '货邮收入'), past(r, '专包机货邮收入')) for r in routes})
    rows = [((label, line_no),
             (label, line_no, current.get(line_no, Decimal('0.00')),
              previous.get(line_no, Decimal('0.00'))))
            for line_no, label in MINHANG_11_ROWS]
    return Matrix(title='收入水平情况表 %s' % as_of,
                  columns=('项目', '行次', '本年实际数', '上年实际数'), rows=tuple(rows))


# --- 民航企 14 工资总额及工资基金表: 46 行, 照 18 号文表样 -------------------------------------
# 表样在本仓归档的两份全文里, 行次与项目名逐行一致:
#   docs/finance/cas/minhang_2003/minhang_2003_18_fulltext.md:2208-2234(卫税科技版, 双栏排成一行一栏)
#   docs/finance/cas/minhang_2003/minhang_2003_18_wikisource.md:2052-2149(维基文库版, 分栏表格)
# 汇报书版只有编制说明、没有表样。原文是双栏版式(左栏 1–23 行: 工资总额, 右栏 24–46 行:
# 人员类别续 + 工资基金), 本仓按行次拉平成一列, 项目名与行次照抄, 不改写也不合并。
# 45 行两份都只有行次、没有项目名(原文即空行), 这里留空。
MINHANG_14_ROWS = (
    ('1', '一、职工工资总额'),
    ('2', '  (一)工资总额主要构成'),
    ('3', '    1.岗位工资'), ('4', '    2.绩效工资'), ('5', '    3.年功工资'),
    ('6', '    4.基础工资'), ('7', '    5.加班加点工资'), ('8', '    6.其他'),
    ('9', '    合计'),
    ('10', '  (二)各类人员工资'),
    ('11', '    1.运输空勤人员工资'),
    ('12', '      其中:空勤人员伙食费'), ('13', '      飞行小时费'),
    ('14', '    2.通用航空人员工资'),
    ('15', '      其中:空勤人员伙食费'), ('16', '      飞行小时费'),
    ('17', '    3.机务维修人员工资'),
    ('18', '      其中:地勤人员伙食费'),
    ('19', '    4.运输服务人员工资'),
    ('20', '    5.空中交通管制人员工资'),
    ('21', '    6.通信导航人员工资'),
    ('22', '    7.气象人员工资'),
    ('23', '    8.场务车辆人员工资'),
    ('24', '    9.油料人员工资'),
    ('25', '      其中:地勤人员伙食费'),
    ('26', '    10.管理人员工资'),
    ('27', '    11.其他人员工资'),
    ('28', '      其中:临时工工资'),
    ('29', '    合计'),
    ('30', '二、工资基金'),
    ('31', '  (一)年初数'), ('32', '  (二)工资总额调整数'), ('33', '  (三)本年提取数'),
    ('34', '    1.挂钩工资'),
    ('35', '      其中:飞行小时费'),
    ('36', '    2.空勤人员伙食费'), ('37', '    3.地勤人员伙食费'), ('38', '    4.其他'),
    ('39', '  (四)本年支出数'),
    ('40', '    1.挂钩工资'),
    ('41', '      其中:飞行小时费'),
    ('42', '    2.空勤人员伙食费'), ('43', '    3.地勤人员伙食费'), ('44', '    4.其他'),
    ('45', ''),
    ('46', '  (五)年末结余'),
)
# 行次 → 2151 的 `项目=` 标签; 31–33、46 是工资基金的贷方余额, 39 是本年借方发生额
MINHANG_14_ITEMS = {
    '3': '岗位工资', '4': '绩效工资', '5': '年功工资', '6': '基础工资', '7': '加班加点工资',
    '8': '其他',
    '31': '年初数', '32': '工资总额调整数', '33': '本年提取数',
}
# 行次 → 2151 的 `人员=` 标签: 与"按构成"是同一笔工资总额的两种切法
MINHANG_14_PEOPLE = {'11': '运输空勤人员', '14': '通用航空人员', '17': '机务维修人员',
                     '19': '运输服务人员', '20': '空中交通管制人员', '21': '通信导航人员',
                     '22': '气象人员', '23': '场务车辆人员', '24': '油料人员',
                     '26': '管理人员', '27': '其他人员'}


def minhang_14(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """民航企 14 工资总额及工资基金表（46 行, 表样照 18 号文）。

    工资总额按两种切法各列一遍: `项目=` 的五项构成 + 其他(行 3–8, 合计行 9)、`人员=` 的十一类
    人员(行 11–27, 合计行 29), 两者都应等于行 1; 工资基金年末结余(46) = 年初(31) + 调整(32)
    + 提取(33) − 支出(39), 支出取本年借方发生额(实际发放)。

    22 行的"其中"明细(12/13/15/16/18/25/28)与基金提取/支出的分解(34–38、40–44)暂不拆:
    伙食费与飞行小时费分属两类人员、提取与支出又同名, 要拆得先约定更细的辅助核算标签。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日, 也是本年的截止日
    :return: 矩阵表, 列是项目/行次/金额
    """
    zero = Decimal('0.00')
    items = ledger.balance_by('2151', '项目', as_of)
    people = ledger.balance_by('2151', '人员', as_of)
    value = {line_no: zero for line_no, _label in MINHANG_14_ROWS}
    for line_no, name in MINHANG_14_ITEMS.items():
        value[line_no] = -items.get(name, zero)        # 应付工资是贷方科目, 取正
    for line_no, name in MINHANG_14_PEOPLE.items():
        value[line_no] = -people.get(name, zero)
    value['39'] = items.get('本年支出数', zero)        # 借方发生额, 本身即为正数
    value['9'] = sum((value[k] for k in ('3', '4', '5', '6', '7', '8')), zero)
    value['1'] = value['9']
    value['29'] = sum((value[k] for k in MINHANG_14_PEOPLE), zero)
    value['46'] = value['31'] + value['32'] + value['33'] - value['39']
    rows = [((label, line_no), (label, line_no, value.get(line_no, zero)))
            for line_no, label in MINHANG_14_ROWS]
    return Matrix(title='工资总额及工资基金表 %s' % as_of,
                  columns=('项目', '行次', '金额'), rows=tuple(rows))


# --- 电信 会企 02 附表 4/5: 按通信网拆分收入与成本 -------------------------------------------
# 附表 2/3(分部报表)还要按通信网分摊资产负债、填"抵消/未分配"两栏, 并要子公司维度,
# 账套模型没有这两样输入, 暂不实现。
DIANXIN_NETS = ('固定本地电话网', '长途电话网', '数据通信网', '移动通信网',
                '卫星通信网', '无线寻呼网', '专用通信网')

# (网, 小计行次, [(行次, 项目)]) —— 行次与项目名照 附表 4 表样;
# 12/22/34/53 行原文缺字(际电话/业内网间/租设备/数据业务收), 这里按语义补全, 见归档稿头注
DIANXIN_INCOME_ROWS = (
    ('固定本地电话网', '2', [('3', '本地电话业务收入'), ('4', '企业内网间结算收入'),
                            ('5', '企业间网间结算收入'), ('6', '出租电路及网元业务收入'),
                            ('7', '出租设备业务收入'), ('8', '装移机收入'), ('9', '其他收入')]),
    ('长途电话网', '10', [('11', '国内长途电话业务收入'), ('12', '国际电话业务收入'),
                         ('13', '港澳台电话业务收入'), ('14', '企业内网间结算收入'),
                         ('15', '企业间网间结算收入'), ('16', '出租电路及网元业务收入'),
                         ('17', '出租设备业务收入'), ('18', '其他收入')]),
    ('数据通信网', '19', [('20', '国内数据业务收入'), ('21', '国际及港澳台数据业务收入'),
                         ('22', '企业内网间结算收入'), ('23', '企业间网间结算收入'),
                         ('24', '出租电路及网元业务收入'), ('25', '出租设备业务收入'),
                         ('26', '其他收入')]),
    ('移动通信网', '27', [('28', '基本通话业务收入'), ('29', '月租费收入'),
                         ('30', '移动数据业务收入'), ('31', '企业内网间结算收入'),
                         ('32', '企业间网间结算收入'), ('33', '出租电路及网元业务收入'),
                         ('34', '出租设备业务收入'), ('35', '其他收入')]),
    ('卫星通信网', '36', [('37', '出租电路及网元业务收入'), ('38', '卫星固定通信业务收入'),
                         ('39', '卫星移动通信业务收入'), ('40', '企业内网间结算收入'),
                         ('41', '企业间网间结算收入'), ('42', '出租设备业务收入'),
                         ('43', '其他收入')]),
    ('无线寻呼网', '44', [('45', '无线寻呼收入'), ('46', '电话信息收入'),
                         ('47', '计算机信息收入'), ('48', '其他收入')]),
    ('专用通信网', '49', [('50', '本地电话业务收入'), ('51', '国内长途电话业务收入'),
                         ('52', '国际及港澳台电话业务收入'), ('53', '数据业务收入'),
                         ('54', '其他收入')]),
)

# 附表 5 的成本项目(行), 列是七个网 + 合计, 每列再分本期/本年累计
DIANXIN_COST_ITEMS = ('工资', '职工福利费', '折旧费', '修理费', '低值易耗品摊销',
                      '业务费', '电路及网元租赁费')


def _sum_tags(ledger: Ledger, code: str, tags: tuple, start: date, end: date) -> Decimal:
    """取某科目在期间内、且分录同时带齐全部辅助标签的金额合计(借方为正)。

    :param ledger: 账簿
    :param code: 科目编码
    :param tags: 辅助标签序列, 需全部命中
    :param start: 起始日(含)
    :param end: 截止日(含)
    :return: 借方发生额合计, 结账凭证不计入
    """
    total = Decimal('0.00')
    for voucher in ledger.vouchers:
        if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in voucher.lines:
            if line.account != code:
                continue
            aux = tuple(getattr(line, 'aux', ()) or ())
            if all(tag in aux for tag in tags):
                total += line.amount
    return total


def dianxin_02_4(book: Book, ledger: Ledger, year: int, month: int = 12,
                 since: date | None = None) -> Matrix:
    """会企 02 附表 4 主营业务收入明细表(电信): 54 行, 按通信网分段小计。

    取数: 5101 贷方, 分录同时带 `通信网=<网>` 与 `收入项=<项目>`; 小计与合计按叶子汇总,
    不打标签的收入进不了本表(会在 02 表主营业务收入里, 两张表差额即未标签部分)。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日
    :param since: 本期起点; 给了就取该日至月末, 不给则从年初起
    :return: 矩阵表, 列为项目/行次/本期数/本年累计数
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1) if since is None else max(date(year, 1, 1), since)
    a = start
    b = end

    def amount(net, item, s, e):
        """取某网某收入项在区间内的贷方发生额, 取正。

        :param net: 通信网
        :param item: `收入项=` 标签
        :param s: 起始日(含)
        :param e: 截止日(含)
        :return: 金额
        """
        return -_sum_tags(ledger, '5101', ('通信网=%s' % net, '收入项=%s' % item), s, e)

    rows, total_c, total_y = [], Decimal('0.00'), Decimal('0.00')
    net_c, net_y = {}, {}
    for net, sub_no, items in DIANXIN_INCOME_ROWS:
        rows.append((('%s业务收入' % net, sub_no), None))     # 占位, 稍后回填
        net_c[sub_no] = Decimal('0.00')
        net_y[sub_no] = Decimal('0.00')
        for no, item in items:
            cur = amount(net, item, a, b)
            ytd = amount(net, item, date(year, 1, 1), b)
            net_c[sub_no] += cur
            net_y[sub_no] += ytd
            rows.append(((item, no), (cur, ytd)))
        total_c += net_c[sub_no]
        total_y += net_y[sub_no]
    filled = []
    for key, value in rows:
        if value is None:
            filled.append((key, (net_c[key[1]], net_y[key[1]])))
        else:
            filled.append((key, value))
    filled.insert(0, (('一、主营业务收入合计', '1'), (total_c, total_y)))
    return Matrix(title='主营业务收入明细表 %d-%02d' % (year, month),
                  columns=('项目', '行次', '本期数', '本年累计数'),
                  rows=tuple((key, (key[0], key[1], v[0], v[1])) for key, v in filled))


def dianxin_02_5(book: Book, ledger: Ledger, year: int, month: int = 12,
                 since: date | None = None) -> Matrix:
    """会企 02 附表 5 主营业务成本明细表(电信): 成本项目 × 七个通信网, 每网本期/累计 + 合计。

    取数: 5401 借方, 分录带 `通信网=<网>` 与 `费用项=<成本项目>`; "主营业务成本合计"按项目汇总。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日
    :param since: 本期起点; 给了就取该日至月末, 不给则从年初起
    :return: 矩阵表, 每个通信网各两栏(本期数/本年累计数), 末两栏是合计
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1) if since is None else max(date(year, 1, 1), since)
    year_start = date(year, 1, 1)
    columns = ['项目']
    for net in DIANXIN_NETS:
        columns += ['%s本期数' % net, '%s本年累计数' % net]
    columns += ['合计本期数', '合计本年累计数']

    def amount(net, item, s, e):
        """取某网某成本项在区间内的借方发生额。

        :param net: 通信网
        :param item: `费用项=` 标签
        :param s: 起始日(含)
        :param e: 截止日(含)
        :return: 金额
        """
        return _sum_tags(ledger, '5401', ('通信网=%s' % net, '费用项=%s' % item), s, e)

    rows, col_c, col_y = [], {net: Decimal('0.00') for net in DIANXIN_NETS}, \
        {net: Decimal('0.00') for net in DIANXIN_NETS}
    for item in DIANXIN_COST_ITEMS:
        values = []
        for net in DIANXIN_NETS:
            cur = amount(net, item, start, end)
            ytd = amount(net, item, year_start, end)
            values += [cur, ytd]
            col_c[net] += cur
            col_y[net] += ytd
        row: dict = {'label': item}
        for i, net in enumerate(DIANXIN_NETS):
            row[net] = (values[2 * i], values[2 * i + 1])
        rows.append(row)
    total_row: dict = {'label': '主营业务成本合计'}
    for net in DIANXIN_NETS:
        total_row[net] = (col_c[net], col_y[net])
    rows.insert(0, total_row)

    out = []
    for row in rows:
        cells = [row['label']]
        for net in DIANXIN_NETS:
            cells += [row[net][0], row[net][1]]
        cells += [sum((col_c[n] for n in DIANXIN_NETS), Decimal('0.00')),
                  sum((col_y[n] for n in DIANXIN_NETS), Decimal('0.00'))]
        out.append(((row['label'], ''), tuple(cells)))
    return Matrix(title='主营业务成本明细表 %d-%02d' % (year, month),
                  columns=tuple(columns), rows=tuple(out))


# --- 电信 会企 02 附表 2/3: 分部报表 ---------------------------------------------------------
# 附表 2 按通信网分, 附表 3 按子公司分, 两张表行项目相同(10 行), 列都是
#   <分部>本年 / <分部>上年 ... + 抵消本年/上年 + 未分配本年/上年 + 合计本年/上年。
# 取数约定(本仓自定, 原文只描述口径没给标签):
#   `通信网=<网>` 或 `子公司=<名>` 标在任意分录行上 —— 收入/成本按 5101/5401 取,
#   资产/负债按科目类别取期末余额;  `分部=对外`/`分部=分部间` 区分对外与分部间,
#   没打这个标签的一律当对外(总额减分部间即对外);  `分部=抵消`/`分部=未分配` 进对应两栏。
# 期间费用按编制说明"按各通信网成本占总成本比例分摊": 没打分公司标签的费用按成本占比摊。
SEGMENT_ROWS = ('一、营业收入合计', '其中：对外营业收入', '分部间营业收入',
                '二、销售成本合计', '其中：对外销售成本', '分部间销售成本',
                '三、期间费用合计', '四、营业利润合计', '五、资产总额', '六、负债总额')
SEGMENT_EXPENSE_ACCOUNTS = ('5501', '5502', '5503')
SEGMENT_COST_ACCOUNT = '5401'
SEGMENT_INCOME_ACCOUNT = '5101'


def _lines_in(ledger: Ledger, start: date, end: date, accounts: set):
    """逐条产出区间内落在指定科目上的分录行, 结账凭证不计入。

    :param ledger: 账簿
    :param start: 起始日(含)
    :param end: 截止日(含)
    :param accounts: 科目编码集合
    :return: 分录行生成器
    """
    for voucher in ledger.vouchers:
        if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
            continue
        for line in voucher.lines:
            if line.account in accounts:
                yield line


def dianxin_segment(book: Book, ledger: Ledger, year: int, month: int = 12,
                    dim: str = '通信网', prior: dict | None = None,
                    since: date | None = None) -> Matrix:
    """会企 02 附表 2/3 分部报表: dim='通信网' 是附表 2, dim='子公司' 是附表 3。

    行是 10 个经营指标, 列是各分部(本年/上年) + 抵消 + 未分配 + 合计(各两栏)。
    `prior` 给 {(分部, 指标键): 上年数}, 指标键即 `rev` / `cost` 等短名; 不给时上年栏为 0。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本年截止日
    :param dim: 分部维度标签名, `通信网` 出附表 2, `子公司` 出附表 3
    :param prior: {(分部, 指标键): 上年数}
    :param since: 本年起点; 给了就从该日起算, 不给则从年初起
    :return: 矩阵表, 每个分部两栏(本年/上年), 另加抵消、未分配、合计
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    year_start = date(year, 1, 1) if since is None else max(date(year, 1, 1), since)
    span = (year_start, end)
    coa = {a.code: a for a in ledger.coa(book, end)}
    asset_codes = {c for c, a in coa.items() if a.category == '资产'}
    liab_codes = {c for c, a in coa.items() if a.category == '负债'}
    income_codes = {SEGMENT_INCOME_ACCOUNT}
    cost_codes = {SEGMENT_COST_ACCOUNT}
    expense_codes = set(SEGMENT_EXPENSE_ACCOUNTS)

    def amount(accounts, prefix, value, extra=(), sign=1):
        """按 `前缀=值` 标签汇总指定科目, `extra` 里的标签须同时命中, `sign` 控制方向。

        :param accounts: 科目编码集合
        :param prefix: 标签前缀, 如 `通信网`
        :param value: 标签值, 即分部名
        :param extra: 需要同时命中的附加标签
        :param sign: 方向系数
        :return: 金额
        """
        tag = '%s=%s' % (prefix, value)
        total = Decimal('0.00')
        for line in _lines_in(ledger, span[0], span[1], accounts):
            aux = tuple(getattr(line, 'aux', ()) or ())
            if tag not in aux or any(t not in aux for t in extra):
                continue
            total += sign * line.amount
        return total

    def column(prefix, value):
        """算一个分部的一列: 收入/成本(含对外与分部间拆分)、资产、负债。

        :param prefix: 标签前缀
        :param value: 标签值, 即分部名
        :return: {指标键: 金额}
        """
        rev = -amount(income_codes, prefix, value)
        rev_ext = -amount(income_codes, prefix, value, extra=('分部=对外',))
        rev_int = -amount(income_codes, prefix, value, extra=('分部=分部间',))
        if not rev_ext and not rev_int:
            rev_ext = rev                     # 没打对外/分部间标签时整体算对外
        cost = amount(cost_codes, prefix, value)
        cost_ext = amount(cost_codes, prefix, value, extra=('分部=对外',)) or cost
        cost_int = amount(cost_codes, prefix, value, extra=('分部=分部间',))
        assets = amount(asset_codes, prefix, value)
        liabs = -amount(liab_codes, prefix, value)
        return {'rev': rev, 'rev_ext': rev_ext, 'rev_int': rev_int,
                'cost': cost, 'cost_ext': cost_ext, 'cost_int': cost_int,
                'assets': assets, 'liabs': liabs}

    values = {g: column(dim, g) for g in _segment_groups(ledger, dim)}
    offset = column('分部', '抵消')
    unalloc = column('分部', '未分配')

    # 期间费用: 总额按各分部成本占总成本的比例分摊(编制说明口径)
    total_expense = sum((line.amount for line in _lines_in(ledger, span[0], span[1], expense_codes)),
                        Decimal('0.00'))
    total_cost = sum((v['cost'] for v in values.values()), Decimal('0.00'))
    for group, v in values.items():
        share = (v['cost'] / total_cost) if total_cost else Decimal('0.00')
        v['expense'] = money(total_expense * share)
    offset['expense'] = Decimal('0.00')
    unalloc['expense'] = Decimal('0.00')
    for v in values.values():
        v['profit'] = money(v['rev'] - v['cost'] - v['expense'])
    for v in (offset, unalloc):
        v['profit'] = money(v['rev'] - v['cost'])
    keys = ('rev', 'rev_ext', 'rev_int', 'cost', 'cost_ext', 'cost_int',
            'expense', 'profit', 'assets', 'liabs')
    total = {k: sum((v.get(k, Decimal('0.00')) for v in values.values()), Decimal('0.00'))
             + offset.get(k, Decimal('0.00')) + unalloc.get(k, Decimal('0.00')) for k in keys}
    total['expense'] = money(total_expense)

    columns = ['项目']
    order = list(values) + ['抵消', '未分配', '合计']
    for name in order:
        columns += ['%s本年' % name, '%s上年' % name]
    rows = []
    for label in SEGMENT_ROWS:
        key = _segment_key(label)
        cells = [label]
        for name in order:
            if name == '合计':
                cur = total.get(key, Decimal('0.00'))
            else:
                cur = (offset if name == '抵消' else unalloc if name == '未分配'
                       else values[name]).get(key, Decimal('0.00'))
            prev = Decimal(str((prior or {}).get((name, key), 0)))
            cells += [cur, prev]
        rows.append(((label, ''), tuple(cells)))
    title = '分部报表(按%s)%d-%02d' % ('通信网分类' if dim == '通信网' else '子公司划分', year, month)
    return Matrix(title=title, columns=tuple(columns), rows=tuple(rows))


def _segment_key(label: str) -> str:
    """把分部报表的行名换成指标短名, 供取值与上年数对位。

    :param label: 表样行名
    :return: `rev` / `rev_ext` / `cost` / `expense` / `profit` / `assets` / `liabs` 之一
    """
    if label.startswith('一、营业收入'):
        return 'rev'
    if label.startswith('其中：对外营业收入'):
        return 'rev_ext'
    if label.startswith('分部间营业收入'):
        return 'rev_int'
    if label.startswith('二、销售成本'):
        return 'cost'
    if label.startswith('其中：对外销售成本'):
        return 'cost_ext'
    if label.startswith('分部间销售成本'):
        return 'cost_int'
    if label.startswith('三、期间费用'):
        return 'expense'
    if label.startswith('四、营业利润'):
        return 'profit'
    if label.startswith('五、资产总额'):
        return 'assets'
    return 'liabs'


def _segment_groups(ledger: Ledger, dim: str) -> list[str]:
    """从分录的辅助标签里取出分部清单, 保持首次出现的顺序。

    :param ledger: 账簿
    :param dim: 分部维度标签名, 如 `通信网` / `子公司`
    :return: 分部名列表, 按首次出现的顺序
    """
    prefix = '%s=' % dim
    seen = []
    for voucher in ledger.vouchers:
        for line in voucher.lines:
            for aux in getattr(line, 'aux', ()) or ():
                if aux.startswith(prefix):
                    name = aux[len(prefix):]
                    if name not in seen:
                        seen.append(name)
    return seen


# --- 证券 会证 03 现金流量表(2004 版) ---------------------------------------------------------
# 直接法: 每张凭证里现金科目的净变动算一笔现金流, 按"对方科目"匹配到表样行。
# 对方科目同时出现在流入/流出两行时, 用现金净额的正负选方向(买自营 vs 卖自营都是 1201)。
# 一张凭证有多个对方科目时按 ROW_OF_CODE 的顺序取第一个命中的行, 不按比例拆分——这是简化,
# 拆分会把"卖证券同时确认投资收益"这类凭证切碎, 反而不可核对。
CASH_ACCOUNTS = {'1001', '1002', '1009'}

# 行次 -> 名称(照 2004 版表样); 带 None 的是计算行
CASHFLOW_2004_ROWS = (
    ('1', '自营证券收到的现金净额'), ('2', '代买卖证券收到的现金净额'),
    ('3', '承销证券收到的现金净额'), ('4', '代兑付债券收到的现金净额'),
    ('5', '手续费收入收到的现金'), ('8', '资金存款利息收入收到的现金'),
    ('9', '卖出回购证券收到的现金'), ('10', '买入返售证券到期返售收到的现金'),
    ('16', '收到的其他与经营活动有关的现金'), ('17', '现金流入小计'),
    ('18', '自营证券支付的现金净额'), ('19', '代买卖证券支付的现金净额'),
    ('20', '承销证券支付的现金净额'), ('21', '代兑付债券支付的现金净额'),
    ('22', '手续费支出支付的现金'), ('23', '客户支出资金存款利息支付的现金'),
    ('26', '买入返售证券支付的现金'), ('27', '卖出回购证券到期回购支付的现金'),
    ('29', '支付给职工以及为职工支付的现金'), ('30', '以现金支付的营业费用'),
    ('31', '支付的营业税金及附加'), ('32', '支付的所得税款'),
    ('37', '支付的其他与经营活动有关的现金'), ('38', '现金流出小计'),
    ('39', '经营活动产生的现金流量净额'),
    ('40', '收回对外投资收到的现金'), ('42', '分得股利或利润收到的现金'),
    ('43', '取得债权投资利息收入收到的现金'),
    ('46', '处置固定资产、无形资产和其他长期资产而收回的现金净额'),
    ('48', '收到的其他与投资活动有关的现金'), ('49', '现金流入小计'),
    ('50', '权益性投资支付的现金'), ('51', '债权性投资支付的现金'),
    ('52', '购建固定资产、无形资产和其他长期资产支付的现金'),
    ('53', '处置固定资产、无形资产和其他长期资产支付的现金净额'),
    ('58', '支付的其他与投资活动有关的现金'), ('59', '现金流出小计'),
    ('60', '投资活动产生的现金流量净额'),
    ('61', '借款收到的现金'), ('63', '吸收权益性投资收到的现金'),
    ('64', '发行债券收到的现金'), ('68', '收到的其他与筹资活动有关的的现金'),
    ('69', '现金流入小计'), ('70', '偿还债务支付的现金'),
    ('72', '发生筹资费用支付的现金'), ('73', '分配股利或利润支付的现金'),
    ('74', '偿还利息支付的现金'), ('75', '融资租赁支付的现金'),
    ('76', '减少注册资本支付的现金'), ('81', '支付的其他与筹资活动有关的现金'),
    ('82', '现金流出小计'), ('83', '筹资活动产生的现金流量净额'),
    ('84', '汇率变动对现金的影响'), ('85', '现金净增加额'),
)

# 对方科目 -> (流入行次, 流出行次); 顺序即匹配优先级
CASHFLOW_2004_MAP = (
    (('1201',), '1', '18'),
    (('2201',), '2', '19'),
    (('1211', '2211'), '3', '20'),
    (('1221', '2221'), '4', '21'),
    (('4101',), '5', None),
    (('4104',), '8', None),
    (('2231',), '9', '27'),
    (('1231',), '10', '26'),
    (('4501', '4502'), None, '22'),
    (('2121',), None, '29'),
    (('4602',), None, '30'),
    (('4505',), None, '31'),
    (('4801',), None, '32'),
    (('1131', '4301'), '42', None),
    (('1401', '1402', '1501', '1503', '1504'), '40', '50'),
    (('1601', '1701', '1901'), '46', '52'),
    (('2502',), '64', '70'),
    (('2101', '2301'), '61', '70'),
    (('3101', '4001'), '63', '76'),
    (('2232',), None, '73'),
)

# (名称, 流入行次, 流出行次, 流入小计, 流出小计, 净额)
CASHFLOW_SECTIONS = (
    ('经营', ('1', '2', '3', '4', '5', '8', '9', '10', '16'),
     ('18', '19', '20', '21', '22', '23', '26', '27', '29', '30', '31', '32', '37'),
     '17', '38', '39'),
    ('投资', ('40', '42', '43', '46', '48'), ('50', '51', '52', '53', '58'), '49', '59', '60'),
    ('筹资', ('61', '63', '64', '68'), ('70', '72', '73', '74', '75', '76', '81'), '69', '82', '83'),
)


def zhengquan_cashflow(book: Book, ledger: Ledger, year: int, month: int = 12,
                       prior: dict | None = None) -> Matrix:
    """会证 03 现金流量表(2004 版): 直接法, 按对方科目归行, 本年/上年两栏。

    `prior` 给 {行次: 上年数}; 计算行(小计/净额)由本年各行的口径重算上年会有偏差,
    所以上年栏只填明细行, 小计类直接用 prior 里的值(不给就是 0)。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本年截止日; 本年区间从年初起
    :param prior: {行次: 上年数}
    :return: 矩阵表, 列为项目/行次/本年数/上年数
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    rows = _cashflow_direct(ledger, date(year, 1, 1), end,
                            CASHFLOW_2004_ROWS, CASHFLOW_2004_MAP, CASHFLOW_SECTIONS)
    out = []
    for code, name in CASHFLOW_2004_ROWS:
        prev = Decimal(str((prior or {}).get(code, 0)))
        out.append(((name, code), (name, code, money(rows[code]), prev)))
    return Matrix(title='现金流量表(会证03表) %d-%02d' % (year, month),
                  columns=('项目', '行次', '本年数', '上年数'), rows=tuple(out))


CASHFLOW_2000_ROWS = (
    ('1', '自营证券收到的现金净额'), ('2', '代买卖证券收到的现金净额'),
    ('3', '代发行证券收到的现金净额'), ('4', '代兑付债券收到的现金净额'),
    ('5', '手续费收入收到的现金'), ('6', '拆入资金收到的现金'),
    ('7', '收回拆出资金收到的现金'), ('8', '金融企业往来收入收到的现金'),
    ('9', '卖出回购证券收到的现金'), ('10', '买入返售证券到期返售收到的现金'),
    ('11', '受托资产管理收到的现金净额'), ('16', '收到的其他与经营活动有关的现金'),
    ('17', '现金流入小计'),
    ('18', '自营证券支付的现金净额'), ('19', '代买卖证券支付的现金净额'),
    ('20', '代发行证券支付的现金净额'), ('21', '代兑付债券支付的现金净额'),
    ('22', '手续费支出支付的现金'), ('23', '拆出资金支付的现金'),
    ('24', '偿还拆入资金支付的现金'), ('25', '金融企业往来支出支付的现金'),
    ('26', '买入返售证券支付的现金'), ('27', '卖出回购证券到期回购支付的现金'),
    ('28', '受托资产管理支付的现金净额'), ('29', '支付给职工以及为职工支付的现金'),
    ('30', '以现金支付的营业费用'), ('31', '支付的营业税金及附加'),
    ('32', '支付的所得税款'), ('37', '支付的其他与经营活动有关的现金'),
    ('38', '现金流出小计'), ('39', '经营活动产生的现金流量净额'),
    ('40', '收回对外投资收到的现金'), ('41', '分得股利或利润收到的现金'),
    ('42', '取得长期债券投资利息收入收到的现金'),
    # 表样抽取时这一行缺行次, 按上下文取 43(2004 版同位置是 46)
    ('43', '处置固定资产、无形资产和其他长期资产而收回的现金净额'),
    ('48', '收到的其他与投资活动有关的现金'), ('49', '现金流入小计'),
    ('50', '权益性投资支付的现金'), ('51', '债权性投资支付的现金'),
    ('52', '购建固定资产、无形资产和其他长期资产支付的现金'),
    ('53', '处置固定资产、无形资产和其他长期资产支付的现金净额'),
    ('58', '支付的其他与投资活动有关的现金'), ('59', '现金流出小计'),
    ('60', '投资活动产生的现金流量净额'),
    ('61', '借款收到的现金'), ('62', '吸收权益性投资收到的现金'),
    ('63', '发行债券收到的现金'), ('68', '收到的其他与筹资活动有关的现金'),
    ('69', '现金流入小计'), ('70', '偿还债务支付的现金'),
    ('71', '发生筹资费用支付的现金'), ('72', '分配利润支付的现金'),
    ('73', '偿付利息支付的现金'), ('74', '融资租赁支付的现金'),
    ('75', '减少注册资本支付的现金'), ('81', '支付的其他与筹资活动有关的现金'),
    ('82', '现金流出小计'), ('83', '筹资活动产生的现金流量净额'),
    ('84', '汇率变动对现金的影响'), ('85', '现金净增加额'),
)

CASHFLOW_2000_MAP = (
    (('1201',), '1', '18'),
    (('2201',), '2', '19'),
    (('1211', '2211'), '3', '20'),
    (('1221', '2221'), '4', '21'),
    (('4101',), '5', None),
    (('2102',), '6', '24'),
    (('1241',), '7', '23'),
    (('4106',), '8', None),
    (('2231',), '9', '27'),
    (('1231',), '10', '26'),
    (('1251', '2241'), '11', '28'),
    (('4501',), None, '22'),
    (('4504',), None, '25'),
    (('2121',), None, '29'),
    (('4602',), None, '30'),
    (('4505',), None, '31'),
    (('4801',), None, '32'),
    (('1101', '4301'), '41', None),
    (('4104',), '42', None),
    (('1401', '1402'), '40', '50'),
    (('1601', '1701', '1901'), '43', '52'),
    (('2311',), '63', '70'),
    (('2101', '2301'), '61', '70'),
    (('3101',), '62', '75'),
    (('2141',), None, '72'),
)

CASHFLOW_2000_SECTIONS = (
    ('经营', ('1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '16'),
     ('18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '37'),
     '17', '38', '39'),
    ('投资', ('40', '41', '42', '43', '48'), ('50', '51', '52', '53', '58'), '49', '59', '60'),
    ('筹资', ('61', '62', '63', '68'), ('70', '71', '72', '73', '74', '75', '81'), '69', '82', '83'),
)


def zhengquan_cashflow_2000(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会证 03 现金流量表(1999 版): 单"金额"栏。

    与 2004 版的行项目不同——多了拆入/拆出资金、金融企业往来收支、受托资产管理几行,
    2004 版把它们并掉、换成"资金存款利息"。两版各用各的映射表, 不共用行次。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/行次/金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    rows = _cashflow_direct(ledger, date(year, 1, 1), end,
                            CASHFLOW_2000_ROWS, CASHFLOW_2000_MAP, CASHFLOW_2000_SECTIONS)
    out = [((name, code), (name, code, money(rows[code])))
           for code, name in CASHFLOW_2000_ROWS]
    return Matrix(title='现金流量表(会证03表, 1999 版) %d-%02d' % (year, month),
                  columns=('项目', '行次', '金额'), rows=tuple(out))


def _cashflow_direct(ledger: Ledger, start: date, end: date, rows_spec, map_spec,
                     sections) -> dict:
    """直接法通用内核: 现金净变动按对方科目归行, 再按分段清单算小计/净额/现金净增加额。

    一张凭证只归一行: 按 `map_spec` 的顺序取第一个命中的对方科目, 不按比例拆分;
    命中不了对方科目的, 按现金净额的正负落进经营段的流入/流出小计。

    :param ledger: 账簿
    :param start: 起始日(含)
    :param end: 截止日(含)
    :param rows_spec: ((行次, 行名), ...) 表样行
    :param map_spec: ((对方科目元组, 流入行次, 流出行次), ...), 顺序即匹配优先级
    :param sections: ((段名, 流入行次元组, 流出行次元组, 流入小计, 流出小计, 净额), ...)
    :return: {行次: 金额}, 含各段小计、净额与第 85 行现金净增加额
    """
    rows = {code: Decimal('0.00') for code, _name in rows_spec}
    for voucher in ledger.vouchers:
        if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
            continue
        cash = sum((line.amount for line in voucher.lines if line.account in CASH_ACCOUNTS),
                   Decimal('0.00'))
        if not cash:
            continue
        counters = {line.account for line in voucher.lines if line.account not in CASH_ACCOUNTS}
        target = None
        for codes, inflow, outflow in map_spec:
            if counters & set(codes):
                target = inflow if cash > 0 else outflow
                break
        if target is None:
            target = sections[0][3] if cash > 0 else sections[0][4]
        if target:
            rows[target] += cash if cash > 0 else -cash
    for _label, inflow_codes, outflow_codes, in_no, out_no, net_no in sections:
        inflow = sum((rows.get(c, Decimal('0.00')) for c in inflow_codes), Decimal('0.00'))
        outflow = sum((rows.get(c, Decimal('0.00')) for c in outflow_codes), Decimal('0.00'))
        rows[in_no] = inflow
        rows[out_no] = outflow
        rows[net_no] = inflow - outflow
    rows['85'] = rows['39'] + rows['60'] + rows['83'] + rows['84']
    return rows


# --- 证券 会证 01 附表 1: 资产减值准备明细表 ------------------------------------------------
# 备抵科目贷方余额为正列示; 本年增加取贷方发生额, 减少取借方发生额。
# 减少再分"价值回升转回"与"其他原因转出": 对方科目含资产减值损失类科目(4601/6701/4711)的算转回,
# 其余(核销、处置)算转出 —— 原文没给拆分规则, 按对方科目判是最接近的近似。
IMPAIRMENT_ROWS = (
    ('1', '一、坏账准备合计', ('1231',)),
    ('2', '二、自营证券跌价准备合计', ('1202',)),
    ('5', '三、长期投资减值准备合计', ('1403',)),
    ('8', '四、固定资产减值准备合计', ('1505',)),
    ('10', '五、无形资产减值准备合计', ('1703',)),
    ('11', '六、在建工程减值准备合计', ('1508',)),
    ('12', '七、抵债资产减值准备合计', ('1921',)),
)
IMPAIRMENT_LOSS_ACCOUNTS = {'4601', '6701', '4711'}


def zhengquan_impairment(book: Book, ledger: Ledger, year: int, month: int = 12,
                         prior: dict | None = None) -> Matrix:
    """会证 01 附表 1 资产减值准备明细表: 七类准备 × 年初/增加/转回/转出/合计/年末。

    表样里的"其中：股票投资/长期股权投资/房屋建筑物"三行是明细口径, 本仓科目表没有对应明细,
    恒为 0 但保留行次, 免得与原文行号错位。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日
    :param prior: 预留的上年数入口, 当前未参与计算
    :return: 矩阵表, 列为项目/行次/年初余额/本年增加数/转回数/转出数/合计/年末余额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1)
    open_day = date(year - 1, 12, 31)

    def balance(code, day):
        """取备抵科目的贷方余额, 取正。

        :param code: 科目编码
        :param day: 取数日
        :return: 贷方余额
        """
        return -ledger.balance_of(code, day)

    rows, total_open, total_add, total_back, total_out, total_close = [], \
        Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), Decimal('0.00')
    for code, name, accounts in IMPAIRMENT_ROWS:
        opened = sum((balance(c, open_day) for c in accounts), Decimal('0.00'))
        closed = sum((balance(c, end) for c in accounts), Decimal('0.00'))
        added = Decimal('0.00')
        back = Decimal('0.00')
        other = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            hits = [ln for ln in voucher.lines if ln.account in accounts]
            if not hits:
                continue
            counter = {ln.account for ln in voucher.lines if ln.account not in accounts}
            for line in hits:
                if line.amount < 0:
                    added += -line.amount
                elif line.amount > 0:
                    if counter & IMPAIRMENT_LOSS_ACCOUNTS:
                        back += line.amount
                    else:
                        other += line.amount
        reduced = back + other
        rows.append(((name, code), (name, code, money(opened), money(added),
                                    money(back), money(other), money(reduced), money(closed))))
        total_open += opened
        total_add += added
        total_back += back
        total_out += other
        total_close += closed
    # 明细"其中"行(3/4/6/7/9)插在合计行之后, 全 0
    detail = {'2': [('3', '其中：股票投资'), ('4', '债券投资')],
              '5': [('6', '其中：长期股权投资'), ('7', '长期债权投资')],
              '8': [('9', '其中：房屋建筑物')]}
    out = []
    for (name, code), values in rows:
        out.append(((name, code), values))
        for sub_code, sub_name in detail.get(code, []):
            out.append(((sub_name, sub_code), (sub_name, sub_code, Decimal('0.00'), Decimal('0.00'),
                                              Decimal('0.00'), Decimal('0.00'), Decimal('0.00'),
                                              Decimal('0.00'))))
    out.append((('八、总计', '13'), ('八、总计', '13', money(total_open), money(total_add),
                                    money(total_back), money(total_out), money(total_back + total_out),
                                    money(total_close))))
    return Matrix(title='资产减值准备明细表 %d-%02d' % (year, month),
                  columns=('项目', '行次', '年初余额', '本年增加数', '因资产价值回升转回数',
                           '其他原因转出数', '合　计', '年末余额'),
                  rows=tuple(out))


# --- 证券 会证 02 附表 1: 利润分配表 --------------------------------------------------------
# 明细行(提取法定盈余公积等)取 3151 利润分配的借方发生额, 靠 `利润分配=<项目名>` 标签区分;
# 净利润取利润表本年累计, 年初/年末未分配利润取 3151 的年初/年末贷方余额。
PROFIT_DIST_ROWS = (
    ('1', '一、净利润', 'net_profit'),
    ('2', '加：年初未分配利润', 'opening'),
    ('3', '一般风险准备转入', 'from_reserve'),
    ('4', '其他转入', 'other_in'),
    ('7', '二、可供分配的利润', 'distributable'),
    ('8', '减：提取一般风险准备', 'to_reserve'),
    ('9', '提取法定盈余公积', 'to_statutory'),
    ('10', '提取法定公益金', 'to_public'),
    ('11', '提取职工奖励及福利基金', 'to_staff'),
    ('12', '提取储备基金', 'to_reserve_fund'),
    ('13', '提取企业发展基金', 'to_develop'),
    ('16', '三、可供投资者分配的利润', 'for_investors'),
    ('17', '减：应付优先股股利', 'preferred'),
    ('18', '提取任意盈余公积', 'to_discretionary'),
    ('19', '应付普通股股利', 'common'),
    ('20', '转作资本（或股本）的普通股股利', 'to_capital'),
    ('25', '四、未分配利润', 'closing'),
)
PROFIT_DIST_TAGS = {
    'from_reserve': '一般风险准备转入', 'other_in': '其他转入',
    'to_reserve': '提取一般风险准备', 'to_statutory': '提取法定盈余公积',
    'to_public': '提取法定公益金', 'to_staff': '提取职工奖励及福利基金',
    'to_reserve_fund': '提取储备基金', 'to_develop': '提取企业发展基金',
    'preferred': '应付优先股股利', 'to_discretionary': '提取任意盈余公积',
    'common': '应付普通股股利', 'to_capital': '转作资本(或股本)的普通股股利',
}


def zhengquan_profit_distribution(book: Book, ledger: Ledger, year: int,
                                  month: int = 12, prior: dict | None = None) -> Matrix:
    """会证 02 附表 1 利润分配表: 净利润 → 可供分配 → 可供投资者 → 未分配利润。

    明细行取 3151 的借方发生额, 靠 `利润分配=<项目名>` 标签区分。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 取数区间从年初起
    :param prior: 预留的上年数入口, 当前未参与计算
    :return: 矩阵表, 列为项目/行次与金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1)
    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    value = {'net_profit': net.get('净利润(本年累计)', Decimal('0.00')),
             'opening': (-(ledger.balance_of('3141', date(year - 1, 12, 31))
                           + ledger.balance_of('3151', date(year - 1, 12, 31)))) or Decimal('0.00')}
    for key, tag in PROFIT_DIST_TAGS.items():
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == '3151' and ('利润分配=%s' % tag) in (getattr(line, 'aux', ()) or ()):
                    total += line.amount
        value[key] = total
    value['distributable'] = value['net_profit'] + value['opening'] + value['from_reserve'] + value['other_in']
    value['for_investors'] = value['distributable'] - sum(
        value[k] for k in ('to_reserve', 'to_statutory', 'to_public', 'to_staff',
                           'to_reserve_fund', 'to_develop'))
    value['closing'] = value['for_investors'] - sum(
        value[k] for k in ('preferred', 'to_discretionary', 'common', 'to_capital'))
    out = []
    for code, name, key in PROFIT_DIST_ROWS:
        prev = Decimal(str((prior or {}).get(code, 0)))
        out.append(((name, code), (name, code, money(value[key]), prev)))
    return Matrix(title='利润分配表 %d-%02d' % (year, month),
                  columns=('项目', '行次', '本年数', '上年数'), rows=tuple(out))


# --- 证券 会证 02 附表 2/3: 分部报表(业务分部 / 地区分部) ------------------------------------
# 10 行 × (各分部本年/上年 + 其他本年/上年 + 抵销 + 未分配项目 + 合计)。
# 分部归属靠 `业务分部=<名>` 或 `地区分部=<名>` 标签; 抵销/未分配分别用 `分部=抵销`/`分部=未分配`。
# 收入取收益类贷方, 营业支出取费用类借方(不含投资收益), 投资收益单列; 资产负债按类别取余额。
ZHENGQUAN_SEGMENT_ROWS = ('一、营业收入合计', '其中：对外营业收入', '分部间营业收入',
                          '二、营业支出合计', '其中：对外营业支出', '分部间营业支出',
                          '三、投资收益合计', '四、营业利润合计', '五、资产总额', '六、负债总额')
ZHENGQUAN_SEG_INCOME = ('4101', '4102', '4103', '4104', '4105', '4106', '4201', '4211')
ZHENGQUAN_SEG_EXPENSE = ('4501', '4502', '4503', '4504', '4505', '4506', '4602')
ZHENGQUAN_SEG_INVEST = '4301'


def zhengquan_segment(book: Book, ledger: Ledger, year: int, month: int = 12,
                      dim: str = '业务分部', prior: dict | None = None) -> Matrix:
    """会证 02 附表 2/3 分部报表: dim='业务分部' 出附表 2, '地区分部' 出附表 3。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 取数区间从年初起
    :param dim: 分部维度标签名
    :param prior: {(分部名, 指标键): 上年数}; 不给则上年栏全为 0
    :return: 矩阵表, 每个分部两栏(本年/上年), 另加其他、抵销、未分配项目、合计
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1)
    coa = {a.code: a for a in ledger.coa(book, end)}
    asset_codes = {c for c, a in coa.items() if a.category == '资产'}
    liab_codes = {c for c, a in coa.items() if a.category == '负债'}

    def lines_in(accounts):
        """逐条产出本年区间内落在指定科目上的分录行, 结账凭证不计入。

        :param accounts: 科目编码集合
        :return: 分录行生成器
        """
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account in accounts:
                    yield line

    def column(prefix, value):
        """算一个分部的一列: 收入/支出(含对外与分部间拆分)、投资收益、资产、负债。

        :param prefix: 标签前缀
        :param value: 标签值, 即分部名
        :return: {指标键: 金额}
        """
        tag = '%s=%s' % (prefix, value)
        def take(accounts, sign):
            """按分部标签汇总指定科目, `sign` 控制方向。

            :param accounts: 科目编码集合
            :param sign: 方向系数
            :return: 金额
            """
            return sum((sign * ln.amount for ln in lines_in(accounts)
                        if tag in (getattr(ln, 'aux', ()) or ())), Decimal('0.00'))
        rev = take(set(ZHENGQUAN_SEG_INCOME), -1)
        rev_ext = sum((-ln.amount for ln in lines_in(set(ZHENGQUAN_SEG_INCOME))
                       if tag in (getattr(ln, 'aux', ()) or ())
                       and '分部=对外' in (getattr(ln, 'aux', ()) or ())), Decimal('0.00'))
        rev_int = sum((-ln.amount for ln in lines_in(set(ZHENGQUAN_SEG_INCOME))
                       if tag in (getattr(ln, 'aux', ()) or ())
                       and '分部=分部间' in (getattr(ln, 'aux', ()) or ())), Decimal('0.00'))
        if not rev_ext and not rev_int:
            rev_ext = rev
        cost = take(set(ZHENGQUAN_SEG_EXPENSE), 1)
        cost_ext = sum((ln.amount for ln in lines_in(set(ZHENGQUAN_SEG_EXPENSE))
                        if tag in (getattr(ln, 'aux', ()) or ())
                        and '分部=对外' in (getattr(ln, 'aux', ()) or ())), Decimal('0.00')) or cost
        cost_int = sum((ln.amount for ln in lines_in(set(ZHENGQUAN_SEG_EXPENSE))
                        if tag in (getattr(ln, 'aux', ()) or ())
                        and '分部=分部间' in (getattr(ln, 'aux', ()) or ())), Decimal('0.00'))
        invest = take({ZHENGQUAN_SEG_INVEST}, -1)
        return {'rev': rev, 'rev_ext': rev_ext, 'rev_int': rev_int,
                'cost': cost, 'cost_ext': cost_ext, 'cost_int': cost_int,
                'invest': invest, 'profit': rev - cost + invest,
                'assets': take(asset_codes, 1), 'liabs': take(liab_codes, -1)}

    groups = []
    for voucher in ledger.vouchers:
        for line in voucher.lines:
            for aux in getattr(line, 'aux', ()) or ():
                if aux.startswith('%s=' % dim):
                    name = aux[len(dim) + 1:]
                    if name not in groups:
                        groups.append(name)
    values = {g: column(dim, g) for g in groups}
    other = column('分部', '其他')
    offset = column('分部', '抵销')
    unalloc = column('分部', '未分配')
    keys = ('rev', 'rev_ext', 'rev_int', 'cost', 'cost_ext', 'cost_int',
            'invest', 'profit', 'assets', 'liabs')
    total = {k: sum((v[k] for v in values.values()), Decimal('0.00'))
             + other[k] + offset[k] + unalloc[k] for k in keys}
    label_of = {'rev': '一、营业收入合计', 'rev_ext': '其中：对外营业收入',
                'rev_int': '分部间营业收入', 'cost': '二、营业支出合计',
                'cost_ext': '其中：对外营业支出', 'cost_int': '分部间营业支出',
                'invest': '三、投资收益合计', 'profit': '四、营业利润合计',
                'assets': '五、资产总额', 'liabs': '六、负债总额'}
    columns = ['项目']
    for name in list(values) + ['其他', '抵销', '未分配项目', '合计']:
        columns += ['%s本年' % name, '%s上年' % name]
    out = []
    for key in keys:
        cells = [label_of[key]]
        for name in list(values) + ['其他', '抵销', '未分配项目', '合计']:
            if name == '合计':
                cur = total[key]
            elif name == '其他':
                cur = other[key]
            elif name == '抵销':
                cur = offset[key]
            elif name == '未分配项目':
                cur = unalloc[key]
            else:
                cur = values[name][key]
            cells += [cur, Decimal(str((prior or {}).get((name, key), 0)))]
        out.append(((label_of[key], ''), tuple(cells)))
    return Matrix(title='分部报表(按%s)%d-%02d' % (dim, year, month),
                  columns=tuple(columns), rows=tuple(out))


# --- 证券 会证 01 附表 3: 受托投资管理业务表 -------------------------------------------------
# 受托资产/负债单独反映, 不进资产负债表。四行资产按 1251 受托投资的用途拆:
#   `受托投资=银行` 存入银行、`受托投资=备付金` 存入结算备付金账户、
#   `受托投资=成本` 受托资金成本、`受托投资=损益` 已实现未结算损益; 负债取 2241 受托资金。
# 不打标签的受托投资余额不进 1–4 行, 会体现为 5 行合计小于 1251 总账 —— 这是有意的提示。
TRUST_ASSET_ROWS = (
    ('1', '存入银行的受托资金', '受托投资=银行'),
    ('2', '存入结算备付金账户的受托资金', '受托投资=备付金'),
    ('3', '受托资金成本', '受托投资=成本'),
    ('4', '已实现未结算的损益', '受托投资=损益'),
)


def zhengquan_trust_account(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """会证 01 附表 3 受托投资管理业务表: 年初数/期末数两栏, 资产 1–5、负债 6–7。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 期末日
    :return: 矩阵表, 列为项目/行次/年初数/期末数
    """
    opening = date(as_of.year - 1, 12, 31)

    def tagged(tag, day):
        """取 1251 上带指定标签的累计金额, 截至 `day`。

        :param tag: 辅助标签
        :param day: 截止日(含)
        :return: 金额
        """
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if voucher.date > day or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == '1251' and tag in (getattr(line, 'aux', ()) or ()):
                    total += line.amount
        return total

    rows = []
    total_open = total_close = Decimal('0.00')
    for code, name, tag in TRUST_ASSET_ROWS:
        o, c = tagged(tag, opening), tagged(tag, as_of)
        total_open += o
        total_close += c
        rows.append(((name, code), (name, code, money(o), money(c))))
    rows.append((('受托资产总计', '5'), ('受托资产总计', '5', money(total_open), money(total_close))))
    rows.append((('受托负债：', ''), ('', '', Decimal('0.00'), Decimal('0.00'))))
    fund_o = -ledger.balance_of('2241', opening)
    fund_c = -ledger.balance_of('2241', as_of)
    rows.append((('受托资金', '6'), ('受托资金', '6', money(fund_o), money(fund_c))))
    rows.append((('受托负债总计', '7'), ('受托负债总计', '7', money(fund_o), money(fund_c))))
    return Matrix(title='受托投资管理业务表 %s' % as_of,
                  columns=('项目', '行次', '年初数', '期末数'), rows=tuple(rows))


# --- 证券 会证 01 附表 2: 所有者权益(或股东权益)增减变动表 -----------------------------------
# 六段: 实收资本/资本公积/一般风险准备/法定和任意盈余公积/法定公益金/未分配利润。
# 年初年末取科目余额(贷方为正), 本年增加取贷方发生额、减少取借方发生额;
# "其中"行靠 `权益变动=<项目名>` 标签拆分。2004 科目表没有"法定公益金"这个科目,
# 该段整段留 0 并保留行次(公益金在 2005 年后取消, 不必再造科目)。
EQUITY_SECTIONS = (
    ('一、实收资本（或股本）：', '3101', '1', '2', '10', '15',
     (('3', '资本公积转入'), ('4', '盈余公积转入'), ('5', '利润分配转入'),
      ('6', '新增资本（或股本）'), ('10', None))),
    ('二、资本公积：', '3111', '16', '17', '40', '45',
     (('18', '资本（或股本）溢价'), ('19', '接受非现金资产捐赠准备'), ('20', '接受现金捐赠'),
      ('21', '股权投资准备'), ('22', '外币资本折算差额'), ('23', '关联交易差价'),
      ('30', '其他资本公积'), ('41', '转增股本'))),
    ('三、一般风险准备：', '3121', '46', '47', '49', '51',
     (('48', '从净利润中提取数'), ('50', '弥补亏损'))),
    ('四、法定和任意盈余公积：', '3131', '52', '53', '63', '68',
     (('54', '从净利润中提取数'), ('55', '法定盈余公积'), ('56', '任意盈余公积'),
      ('57', '储备基金'), ('58', '企业发展基金'), ('62', '法定公益金转入数'),
      ('64', '弥补亏损'), ('65', '转增资本（或股本）'), ('66', '分派现金股利或利润'),
      ('67', '分派股票股利'), ('70', '法定盈余公积'), ('71', '任意盈余公积'),
      ('72', '储备基金'), ('73', '企业发展基金'))),
)


def zhengquan_equity_change(book: Book, ledger: Ledger, year: int, month: int = 12,
                            prior: dict | None = None) -> Matrix:
    """会证 01 附表 2 所有者权益增减变动表: 各权益项目的年初/增加/减少/年末 + 其中明细。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日; 取数区间从年初起
    :param prior: {行次: 上年数}, 只用于第六段"未分配利润"的四个行次
    :return: 矩阵表, 列为项目/行次/本年数/上年数
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start = date(year, 1, 1)
    opening_day = date(year - 1, 12, 31)

    def move(code, tag):
        """取某权益科目本年增加/减少数; `tag` 非空时同时给出带该标签的部分。

        :param code: 科目编码
        :param tag: `权益变动=` 标签值; 传 None 只算合计
        :return: (增加数, 减少数, 带标签的增加数, 带标签的减少数)
        """
        added = reduced = added_tag = reduced_tag = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account != code:
                    continue
                tagged = tag and ('权益变动=%s' % tag) in (getattr(line, 'aux', ()) or ())
                if line.amount < 0:
                    added += -line.amount
                    if tagged:
                        added_tag += -line.amount
                elif line.amount > 0:
                    reduced += line.amount
                    if tagged:
                        reduced_tag += line.amount
        return added, reduced, added_tag, reduced_tag

    out = []
    for title, code, open_no, add_no, less_no, close_no, details in EQUITY_SECTIONS:
        opened = -ledger.balance_of(code, opening_day)
        closed = -ledger.balance_of(code, end)
        added, reduced, _a, _r = move(code, None)
        out.append(((title, ''), (title, '', money(opened), Decimal('0.00'))))
        out.append((('年初余额', open_no), ('年初余额', open_no, money(opened), Decimal('0.00'))))
        out.append((('本年增加数', add_no), ('本年增加数', add_no, money(added), Decimal('0.00'))))
        for no, name in details:
            if no in (open_no, add_no, less_no, close_no) or name is None:
                continue
            _add, _red, tag_add, tag_red = move(code, name)
            value = tag_add if tag_add else tag_red
            out.append((('其中：%s' % name, no), ('其中：%s' % name, no, money(value), Decimal('0.00'))))
        out.append((('本年减少数', less_no), ('本年减少数', less_no, money(reduced), Decimal('0.00'))))
        out.append((('年末余额', close_no), ('年末余额', close_no, money(closed), Decimal('0.00'))))

    # 五、法定公益金: 科目表无此项目, 整段留 0 但保留行次
    out.append((('五、法定公益金：', ''), ('五、法定公益金：', '', Decimal('0.00'), Decimal('0.00'))))
    for no, name in (('76', '年初余额'), ('77', '本年增加数'), ('78', '其中：从净利润中提取数'),
                     ('79', '本年减少数'), ('80', '其中：集体福利支出'), ('81', '年末余额')):
        out.append(((name, no), (name, no, Decimal('0.00'), Decimal('0.00'))))

    # 六、未分配利润: 年初/年末取 3151, 净利润取利润表, 利润分配为差额
    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    # 3141 本年利润在年末才结转到 3151, 月度只看 3151 会漏掉已结转未分配的部分
    opened = -(ledger.balance_of('3141', opening_day) + ledger.balance_of('3151', opening_day))
    closed = -(ledger.balance_of('3141', end) + ledger.balance_of('3151', end))
    profit = net.get('净利润(本年累计)', Decimal('0.00'))
    distributed = profit - (closed - opened)
    out.append((('六、未分配利润：', ''), ('六、未分配利润：', '', Decimal('0.00'), Decimal('0.00'))))
    for no, name, value in (('82', '年初未分配利润', opened), ('83', '本年净利润', profit),
                            ('84', '本年利润分配', distributed), ('85', '年末未分配利润', closed)):
        prev = Decimal(str((prior or {}).get(no, 0)))
        out.append(((name, no), (name, no, money(value), prev)))
    return Matrix(title='所有者权益增减变动表 %d-%02d' % (year, month),
                  columns=('项目', '行次', '本年数', '上年数'), rows=tuple(out))


# --- 会金融 03 现金流量表(证券版, 2019 起) ---------------------------------------------------
# 两种口径混用, 和旧会证 03 不一样:
#   ① 资产负债表类项目(拆入/拆出/回购/返售/交易性金融资产/代理买卖款)按 **余额净增加额** 算,
#      流入为正、流出为负由科目方向决定, 不看单笔凭证;
#   ② 损益类项目(利息/手续费、职工薪酬、税费、投资、固定资产)按 **现金对方科目** 归行。
# 未归集的差额进"收到/支付其他与经营活动有关的现金", 保证净增加额与账面现金变动一致。
JINRONG_CASHFLOW_LABELS = (
    '销售商品、提供劳务收到的现金',
    '向其他金融机构拆入资金净增加额',
    '收取利息、手续费及佣金的现金',
    '拆入资金净增加额',
    '回购业务资金净增加额',
    '代理买卖证券收到的现金净额',
    '收到其他与经营活动有关的现金',
    '经营活动现金流入小计',
    '为交易目的而持有的金融资产净增加额',
    '拆出资金净增加额',
    '返售业务资金净增加额',
    '支付利息、手续费及佣金的现金',
    '支付给职工及为职工支付的现金',
    '支付的各项税费',
    '支付其他与经营活动有关的现金',
    '经营活动现金流出小计',
    '经营活动产生的现金流量净额',
    '收回投资收到的现金',
    '取得投资收益收到的现金',
    '处置固定资产、无形资产和其他长期资产收回的现金净额',
    '收到其他与投资活动有关的现金',
    '投资活动现金流入小计',
    '投资支付的现金',
    '购建固定资产、无形资产和其他长期资产支付的现金',
    '支付其他与投资活动有关的现金',
    '投资活动现金流出小计',
    '投资活动产生的现金流量净额',
    '吸收投资收到的现金',
    '取得借款收到的现金',
    '发行债券收到的现金',
    '收到其他与筹资活动有关的现金',
    '筹资活动现金流入小计',
    '偿还债务支付的现金',
    '分配股利、利润或偿付利息支付的现金',
    '支付其他与筹资活动有关的现金',
    '筹资活动现金流出小计',
    '筹资活动产生的现金流量净额',
    '汇率变动对现金及现金等价物的影响',
    '现金及现金等价物净增加额',
    '加：期初现金及现金等价物余额',
    '六、期末现金及现金等价物余额',
)

# 余额净增加额口径: 行名 -> (科目, 该科目余额增加时算流入还是流出)
JINRONG_CASHFLOW_BALANCE = {
    '拆入资金净增加额': ('2003', 'in'),
    '回购业务资金净增加额': ('2111', 'in'),
    '代理买卖证券收到的现金净额': ('2311', 'in'),
    '为交易目的而持有的金融资产净增加额': ('1101', 'out'),
    '拆出资金净增加额': ('1302', 'out'),
    '返售业务资金净增加额': ('1111', 'out'),
}

# 现金对方科目口径: 行名 -> (对方科目集合, 流入/流出)
JINRONG_CASHFLOW_FLOW = (
    ('收取利息、手续费及佣金的现金', ('6011', '6021'), 'in'),
    ('销售商品、提供劳务收到的现金', ('6001',), 'in'),
    ('支付利息、手续费及佣金的现金', ('6411', '6421'), 'out'),
    ('支付给职工及为职工支付的现金', ('2211',), 'out'),
    ('支付的各项税费', ('2221',), 'out'),
    ('收回投资收到的现金', ('1501', '1503', '1504', '1511'), 'in'),
    ('取得投资收益收到的现金', ('6111',), 'in'),
    ('处置固定资产、无形资产和其他长期资产收回的现金净额', ('1601', '1701'), 'in'),
    ('投资支付的现金', ('1501', '1511'), 'out'),
    ('购建固定资产、无形资产和其他长期资产支付的现金', ('1604', '1701'), 'out'),
    ('吸收投资收到的现金', ('4001',), 'in'),
    ('取得借款收到的现金', ('2001', '2501'), 'in'),
    ('发行债券收到的现金', ('2502',), 'in'),
    ('偿还债务支付的现金', ('2001', '2501', '2502'), 'out'),
    ('分配股利、利润或偿付利息支付的现金', ('2231', '2232'), 'out'),
)


def _mixed_cashflow(ledger: Ledger, start: date, end: date, opening: date,
                    labels, balance_map, flow_map, sections, *,
                    other_in, other_out, fx_line, net_line, opening_line, closing_line) -> dict:
    """混合口径现金流: 余额净增加额 + 现金对方科目, 差额进"其他", 保证净增加额等于现金变动。

    `balance_map`: 行名 -> (科目, 'in'/'out'); `flow_map`: 序列 [(行名, 对方科目集, 'in'/'out')];
    `sections`: [(流入小计行, 流出小计行, 净额行, 流入行名元组, 流出行名元组), ...]。

    :param ledger: 账簿
    :param start: 起始日(含)
    :param end: 截止日(含)
    :param opening: 期初日, 余额净增加额与期初现金余额都按它取
    :param labels: 表样行名序列, 返回值的键即取自这里
    :param balance_map: {行名: (科目, `in` / `out`)} 的余额净增加额口径
    :param flow_map: [(行名, 对方科目集, `in` / `out`)] 的现金对方科目口径
    :param sections: 各段的小计与净额定义
    :param other_in: 经营段"收到其他"行名, 未归集的正差额进这里
    :param other_out: 经营段"支付其他"行名, 未归集的负差额进这里
    :param fx_line: 汇率变动影响行名
    :param net_line: 现金净增加额行名
    :param opening_line: 期初现金余额行名
    :param closing_line: 期末现金余额行名
    :return: {行名: 金额}
    """
    values = {label: Decimal('0.00') for label in labels}
    known = Decimal('0.00')
    delta_accounts = set()
    for label, (codes, direction) in balance_map.items():
        # 一行可以跨多个科目(如银行版「存放中央银行和同业款项」), 统一按元组处理
        group = (codes,) if isinstance(codes, str) else tuple(codes)
        delta = sum((-ledger.balance_of(code, end) + ledger.balance_of(code, opening)
                     for code in group), Decimal('0.00'))
        signed = delta if direction == 'in' else -delta
        values[label] += signed
        known += signed if direction == 'in' else -signed
        delta_accounts.update(group)

    cash_change = Decimal('0.00')
    for voucher in ledger.vouchers:
        if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
            continue
        cash = sum((line.amount for line in voucher.lines if line.account in CASH_ACCOUNTS),
                   Decimal('0.00'))
        if not cash:
            continue
        cash_change += cash
        counters = {line.account for line in voucher.lines if line.account not in CASH_ACCOUNTS}
        if counters & delta_accounts:
            continue
        for label, codes, direction in flow_map:
            if counters & set(codes) and (cash > 0) == (direction == 'in'):
                values[label] += cash if direction == 'in' else -cash
                known += cash
                break

    residual = cash_change - known
    if residual > 0:
        values[other_in] += residual
    elif residual < 0:
        values[other_out] += -residual

    for inflow, outflow, net, inflow_labels, outflow_labels in sections:
        values[inflow] = sum((values[l] for l in inflow_labels), Decimal('0.00'))
        values[outflow] = sum((values[l] for l in outflow_labels), Decimal('0.00'))
        values[net] = values[inflow] - values[outflow]
    values[net_line] = (sum((values[l] for l in labels
                             if l.endswith('产生的现金流量净额')), Decimal('0.00'))
                        + values[fx_line])
    values[opening_line] = sum((ledger.balance_of(code, opening) for code in CASH_ACCOUNTS),
                               Decimal('0.00'))
    values[closing_line] = values[opening_line] + values[net_line]
    return values


# 会金融 03(银行版): 通用项目 + 角标 3 项目, 行序与会金融 03 表一致
JINRONG_CASHFLOW_LABELS_YINHANG = (
    '销售商品、提供劳务收到的现金',
    '客户存款和同业存放款项净增加额',
    '向中央银行借款净增加额',
    '向其他金融机构拆入资金净增加额',
    '收取利息、手续费及佣金的现金',
    '拆入资金净增加额',
    '回购业务资金净增加额',
    '收到其他与经营活动有关的现金',
    '经营活动现金流入小计',
    '客户贷款及垫款净增加额',
    '存放中央银行和同业款项净增加额',
    '为交易目的而持有的金融资产净增加额',
    '拆出资金净增加额',
    '返售业务资金净增加额',
    '支付利息、手续费及佣金的现金',
    '支付给职工及为职工支付的现金',
    '支付的各项税费',
    '支付其他与经营活动有关的现金',
    '经营活动现金流出小计',
    '经营活动产生的现金流量净额',
    '收回投资收到的现金',
    '取得投资收益收到的现金',
    '处置固定资产、无形资产和其他长期资产收回的现金净额',
    '收到其他与投资活动有关的现金',
    '投资活动现金流入小计',
    '投资支付的现金',
    '购建固定资产、无形资产和其他长期资产支付的现金',
    '支付其他与投资活动有关的现金',
    '投资活动现金流出小计',
    '投资活动产生的现金流量净额',
    '吸收投资收到的现金',
    '取得借款收到的现金',
    '发行债券收到的现金',
    '收到其他与筹资活动有关的现金',
    '筹资活动现金流入小计',
    '偿还债务支付的现金',
    '分配股利、利润或偿付利息支付的现金',
    '支付其他与筹资活动有关的现金',
    '筹资活动现金流出小计',
    '筹资活动产生的现金流量净额',
    '汇率变动对现金及现金等价物的影响',
    '现金及现金等价物净增加额',
    '加：期初现金及现金等价物余额',
    '六、期末现金及现金等价物余额',
)

JINRONG_CASHFLOW_BALANCE_YINHANG = {
    '客户存款和同业存放款项净增加额': (('2011', '2012'), 'in'),
    '向中央银行借款净增加额': ('2004', 'in'),
    '拆入资金净增加额': ('2003', 'in'),
    '回购业务资金净增加额': ('2111', 'in'),
    '客户贷款及垫款净增加额': ('1303', 'out'),
    '存放中央银行和同业款项净增加额': (('1003', '1011'), 'out'),
    '为交易目的而持有的金融资产净增加额': ('1101', 'out'),
    '拆出资金净增加额': ('1302', 'out'),
    '返售业务资金净增加额': ('1111', 'out'),
}

JINRONG_CASHFLOW_SECTIONS_YINHANG = (
    ('经营活动现金流入小计', '经营活动现金流出小计', '经营活动产生的现金流量净额',
     ('销售商品、提供劳务收到的现金', '客户存款和同业存放款项净增加额',
      '向中央银行借款净增加额', '向其他金融机构拆入资金净增加额',
      '收取利息、手续费及佣金的现金', '拆入资金净增加额', '回购业务资金净增加额',
      '收到其他与经营活动有关的现金'),
     ('客户贷款及垫款净增加额', '存放中央银行和同业款项净增加额',
      '为交易目的而持有的金融资产净增加额', '拆出资金净增加额', '返售业务资金净增加额',
      '支付利息、手续费及佣金的现金', '支付给职工及为职工支付的现金', '支付的各项税费',
      '支付其他与经营活动有关的现金')),
    ('投资活动现金流入小计', '投资活动现金流出小计', '投资活动产生的现金流量净额',
     ('收回投资收到的现金', '取得投资收益收到的现金',
      '处置固定资产、无形资产和其他长期资产收回的现金净额', '收到其他与投资活动有关的现金'),
     ('投资支付的现金', '购建固定资产、无形资产和其他长期资产支付的现金',
      '支付其他与投资活动有关的现金')),
    ('筹资活动现金流入小计', '筹资活动现金流出小计', '筹资活动产生的现金流量净额',
     ('吸收投资收到的现金', '取得借款收到的现金', '发行债券收到的现金',
      '收到其他与筹资活动有关的现金'),
     ('偿还债务支付的现金', '分配股利、利润或偿付利息支付的现金',
      '支付其他与筹资活动有关的现金')),
)


def jinrong_cashflow(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会金融 03 现金流量表(证券公司版): 通用项目 + 角标 1 项目, 本期/上期两栏。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/本期金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    values = _mixed_cashflow(
        ledger, date(year, 1, 1), end, date(year - 1, 12, 31),
        JINRONG_CASHFLOW_LABELS, JINRONG_CASHFLOW_BALANCE, JINRONG_CASHFLOW_FLOW,
        (('经营活动现金流入小计', '经营活动现金流出小计', '经营活动产生的现金流量净额',
          ('销售商品、提供劳务收到的现金', '向其他金融机构拆入资金净增加额',
           '收取利息、手续费及佣金的现金', '拆入资金净增加额', '回购业务资金净增加额',
           '代理买卖证券收到的现金净额', '收到其他与经营活动有关的现金'),
          ('为交易目的而持有的金融资产净增加额', '拆出资金净增加额', '返售业务资金净增加额',
           '支付利息、手续费及佣金的现金', '支付给职工及为职工支付的现金', '支付的各项税费',
           '支付其他与经营活动有关的现金')),
         ('投资活动现金流入小计', '投资活动现金流出小计', '投资活动产生的现金流量净额',
          ('收回投资收到的现金', '取得投资收益收到的现金',
           '处置固定资产、无形资产和其他长期资产收回的现金净额', '收到其他与投资活动有关的现金'),
          ('投资支付的现金', '购建固定资产、无形资产和其他长期资产支付的现金',
           '支付其他与投资活动有关的现金')),
         ('筹资活动现金流入小计', '筹资活动现金流出小计', '筹资活动产生的现金流量净额',
          ('吸收投资收到的现金', '取得借款收到的现金', '发行债券收到的现金',
           '收到其他与筹资活动有关的现金'),
          ('偿还债务支付的现金', '分配股利、利润或偿付利息支付的现金',
           '支付其他与筹资活动有关的现金'))),
        other_in='收到其他与经营活动有关的现金',
        other_out='支付其他与经营活动有关的现金',
        fx_line='汇率变动对现金及现金等价物的影响',
        net_line='现金及现金等价物净增加额',
        opening_line='加：期初现金及现金等价物余额',
        closing_line='六、期末现金及现金等价物余额')
    out = [((label, ''), (label, '', money(values[label]))) for label in JINRONG_CASHFLOW_LABELS]
    return Matrix(title='现金流量表(会金融03表, 证券公司版) %d-%02d' % (year, month),
                  columns=('项目', '本期金额'), rows=tuple(out))


# 会金融 03(保险版): 通用项目 + 角标 2 项目
JINRONG_CASHFLOW_LABELS_BAOXIAN = (
    '销售商品、提供劳务收到的现金',
    '向其他金融机构拆入资金净增加额',
    '收到原保险合同保费取得的现金',
    '收到再保业务现金净额',
    '保户储金及投资款净增加额',
    '收取利息、手续费及佣金的现金',
    '拆入资金净增加额',
    '回购业务资金净增加额',
    '收到其他与经营活动有关的现金',
    '经营活动现金流入小计',
    '支付原保险合同赔付款项的现金',
    '为交易目的而持有的金融资产净增加额',
    '拆出资金净增加额',
    '返售业务资金净增加额',
    '支付利息、手续费及佣金的现金',
    '支付保单红利的现金',
    '支付给职工及为职工支付的现金',
    '支付的各项税费',
    '支付其他与经营活动有关的现金',
    '经营活动现金流出小计',
    '经营活动产生的现金流量净额',
    '收回投资收到的现金',
    '取得投资收益收到的现金',
    '处置固定资产、无形资产和其他长期资产收回的现金净额',
    '收到其他与投资活动有关的现金',
    '投资活动现金流入小计',
    '投资支付的现金',
    '购建固定资产、无形资产和其他长期资产支付的现金',
    '支付其他与投资活动有关的现金',
    '投资活动现金流出小计',
    '投资活动产生的现金流量净额',
    '吸收投资收到的现金',
    '取得借款收到的现金',
    '发行债券收到的现金',
    '收到其他与筹资活动有关的现金',
    '筹资活动现金流入小计',
    '偿还债务支付的现金',
    '分配股利、利润或偿付利息支付的现金',
    '支付其他与筹资活动有关的现金',
    '筹资活动现金流出小计',
    '筹资活动产生的现金流量净额',
    '汇率变动对现金及现金等价物的影响',
    '现金及现金等价物净增加额',
    '加：期初现金及现金等价物余额',
    '六、期末现金及现金等价物余额',
)

# 再保现金净额的现金对方科目取 1928 应收分保账款: 分出/分入业务收付都先过这一科目。
JINRONG_CASHFLOW_BALANCE_BAOXIAN = {
    '保户储金及投资款净增加额': ('2611', 'in'),
    '拆入资金净增加额': ('2003', 'in'),
    '回购业务资金净增加额': ('2111', 'in'),
    '为交易目的而持有的金融资产净增加额': ('1101', 'out'),
    '拆出资金净增加额': ('1302', 'out'),
    '返售业务资金净增加额': ('1111', 'out'),
}

JINRONG_CASHFLOW_FLOW_BAOXIAN = (
    ('销售商品、提供劳务收到的现金', ('6001', '6051'), 'in'),
    ('收到原保险合同保费取得的现金', ('6031',), 'in'),
    ('收到再保业务现金净额', ('1928',), 'in'),
    ('收取利息、手续费及佣金的现金', ('6011', '6021'), 'in'),
    ('收回投资收到的现金', ('1501', '1503', '1504', '1511'), 'in'),
    ('取得投资收益收到的现金', ('6111',), 'in'),
    ('处置固定资产、无形资产和其他长期资产收回的现金净额', ('1601', '1701'), 'in'),
    ('投资支付的现金', ('1501', '1511'), 'out'),
    ('购建固定资产、无形资产和其他长期资产支付的现金', ('1604', '1701'), 'out'),
    ('支付原保险合同赔付款项的现金', ('6511',), 'out'),
    ('支付利息、手续费及佣金的现金', ('6411', '6421'), 'out'),
    ('支付保单红利的现金', ('2251',), 'out'),
    ('支付给职工及为职工支付的现金', ('2211',), 'out'),
    ('支付的各项税费', ('2221',), 'out'),
    ('吸收投资收到的现金', ('4001',), 'in'),
    ('取得借款收到的现金', ('2001', '2501'), 'in'),
    ('发行债券收到的现金', ('2502',), 'in'),
    ('偿还债务支付的现金', ('2001', '2501', '2502'), 'out'),
    ('分配股利、利润或偿付利息支付的现金', ('2231', '2232'), 'out'),
)

JINRONG_CASHFLOW_SECTIONS_BAOXIAN = (
    ('经营活动现金流入小计', '经营活动现金流出小计', '经营活动产生的现金流量净额',
     ('销售商品、提供劳务收到的现金', '向其他金融机构拆入资金净增加额',
      '收到原保险合同保费取得的现金', '收到再保业务现金净额', '保户储金及投资款净增加额',
      '收取利息、手续费及佣金的现金', '拆入资金净增加额', '回购业务资金净增加额',
      '收到其他与经营活动有关的现金'),
     ('支付原保险合同赔付款项的现金', '为交易目的而持有的金融资产净增加额',
      '拆出资金净增加额', '返售业务资金净增加额', '支付利息、手续费及佣金的现金',
      '支付保单红利的现金', '支付给职工及为职工支付的现金', '支付的各项税费',
      '支付其他与经营活动有关的现金')),
    ('投资活动现金流入小计', '投资活动现金流出小计', '投资活动产生的现金流量净额',
     ('收回投资收到的现金', '取得投资收益收到的现金',
      '处置固定资产、无形资产和其他长期资产收回的现金净额', '收到其他与投资活动有关的现金'),
     ('投资支付的现金', '购建固定资产、无形资产和其他长期资产支付的现金',
      '支付其他与投资活动有关的现金')),
    ('筹资活动现金流入小计', '筹资活动现金流出小计', '筹资活动产生的现金流量净额',
     ('吸收投资收到的现金', '取得借款收到的现金', '发行债券收到的现金',
      '收到其他与筹资活动有关的现金'),
     ('偿还债务支付的现金', '分配股利、利润或偿付利息支付的现金',
      '支付其他与筹资活动有关的现金')),
)


def jinrong_cashflow_yinhang(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会金融 03 现金流量表(银行版): 通用项目 + 角标 3 项目, 本期/上期两栏。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/本期金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    values = _mixed_cashflow(
        ledger, date(year, 1, 1), end, date(year - 1, 12, 31),
        JINRONG_CASHFLOW_LABELS_YINHANG, JINRONG_CASHFLOW_BALANCE_YINHANG,
        JINRONG_CASHFLOW_FLOW, JINRONG_CASHFLOW_SECTIONS_YINHANG,
        other_in='收到其他与经营活动有关的现金',
        other_out='支付其他与经营活动有关的现金',
        fx_line='汇率变动对现金及现金等价物的影响',
        net_line='现金及现金等价物净增加额',
        opening_line='加：期初现金及现金等价物余额',
        closing_line='六、期末现金及现金等价物余额')
    out = [((label, ''), (label, '', money(values[label])))
           for label in JINRONG_CASHFLOW_LABELS_YINHANG]
    return Matrix(title='现金流量表(会金融03表, 银行版) %d-%02d' % (year, month),
                  columns=('项目', '本期金额'), rows=tuple(out))


def jinrong_cashflow_baoxian(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会金融 03 现金流量表(保险版): 通用项目 + 角标 2 项目, 本期/上期两栏。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/本期金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    values = _mixed_cashflow(
        ledger, date(year, 1, 1), end, date(year - 1, 12, 31),
        JINRONG_CASHFLOW_LABELS_BAOXIAN, JINRONG_CASHFLOW_BALANCE_BAOXIAN,
        JINRONG_CASHFLOW_FLOW_BAOXIAN, JINRONG_CASHFLOW_SECTIONS_BAOXIAN,
        other_in='收到其他与经营活动有关的现金',
        other_out='支付其他与经营活动有关的现金',
        fx_line='汇率变动对现金及现金等价物的影响',
        net_line='现金及现金等价物净增加额',
        opening_line='加：期初现金及现金等价物余额',
        closing_line='六、期末现金及现金等价物余额')
    out = [((label, ''), (label, '', money(values[label])))
           for label in JINRONG_CASHFLOW_LABELS_BAOXIAN]
    return Matrix(title='现金流量表(会金融03表, 保险版) %d-%02d' % (year, month),
                  columns=('项目', '本期金额'), rows=tuple(out))


# --- 会保险 03 现金流量表(保险公司版, 2023 起) -----------------------------------------------
# 与会金融 03 同一套混合口径内核: 拆入/拆出、返售、回购、保单质押贷款按余额净增加额;
# 保费、赔款、分出再保险、手续费、职工、税费、投资、固定资产按现金对方科目。
INSURANCE_CASHFLOW_LABELS = (
    '销售商品、提供劳务收到的现金',
    '向其他金融机构拆入资金净增加额',
    '收到签发保险合同保费取得的现金',
    '收到分入再保险合同的现金净额',
    '拆入资金净增加额',
    '收到其他与经营活动有关的现金',
    '经营活动现金流入小计',
    '支付签发保险合同赔款的现金',
    '支付分出再保险合同的现金净额',
    '保单质押贷款净增加额',
    '拆出资金净增加额',
    '支付手续费及佣金的现金',
    '支付给职工及为职工支付的现金',
    '支付的各项税费',
    '支付其他与经营活动有关的现金',
    '经营活动现金流出小计',
    '经营活动产生的现金流量净额',
    '收回投资收到的现金',
    '取得投资收益和利息收入收到的现金',
    '处置固定资产、无形资产和其他长期资产收回的现金净额',
    '收到其他与投资活动有关的现金',
    '投资活动现金流入小计',
    '投资支付的现金',
    '返售业务资金净增加额',
    '购建固定资产、无形资产和其他长期资产支付的现金',
    '支付其他与投资活动有关的现金',
    '投资活动现金流出小计',
    '投资活动产生的现金流量净额',
    '吸收投资收到的现金',
    '取得借款收到的现金',
    '发行债券收到的现金',
    '回购业务资金净增加额',
    '收到其他与筹资活动有关的现金',
    '筹资活动现金流入小计',
    '偿还债务支付的现金',
    '分配股利、利润或偿付利息支付的现金',
    '支付其他与筹资活动有关的现金',
    '筹资活动现金流出小计',
    '筹资活动产生的现金流量净额',
    '汇率变动对现金及现金等价物的影响',
    '现金及现金等价物净增加额',
    '加：期初现金及现金等价物余额',
    '六、期末现金及现金等价物余额',
)

INSURANCE_CASHFLOW_BALANCE = {
    '拆入资金净增加额': ('2003', 'in'),
    '保单质押贷款净增加额': ('1303', 'out'),
    '拆出资金净增加额': ('1302', 'out'),
    '返售业务资金净增加额': ('1111', 'out'),
    '回购业务资金净增加额': ('2111', 'in'),
}

INSURANCE_CASHFLOW_FLOW = (
    ('销售商品、提供劳务收到的现金', ('6001', '6051'), 'in'),
    ('收到签发保险合同保费取得的现金', ('6031',), 'in'),
    ('支付签发保险合同赔款的现金', ('6511',), 'out'),
    ('支付分出再保险合同的现金净额', ('6541',), 'out'),
    ('支付手续费及佣金的现金', ('6421',), 'out'),
    ('支付给职工及为职工支付的现金', ('2211',), 'out'),
    ('支付的各项税费', ('2221',), 'out'),
    ('收回投资收到的现金', ('1501', '1503', '1504', '1511'), 'in'),
    ('取得投资收益和利息收入收到的现金', ('6111', '6011'), 'in'),
    ('处置固定资产、无形资产和其他长期资产收回的现金净额', ('1601', '1701'), 'in'),
    ('投资支付的现金', ('1501', '1511'), 'out'),
    ('购建固定资产、无形资产和其他长期资产支付的现金', ('1604', '1701'), 'out'),
    ('吸收投资收到的现金', ('4001',), 'in'),
    ('取得借款收到的现金', ('2001', '2501'), 'in'),
    ('发行债券收到的现金', ('2502',), 'in'),
    ('偿还债务支付的现金', ('2001', '2501', '2502'), 'out'),
    ('分配股利、利润或偿付利息支付的现金', ('2231', '2232'), 'out'),
)


def insurance_cashflow(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会保险 03 现金流量表(保险公司版): 保费/赔款/分出再保险三行是保险特有项目。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定本期截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/本期金额
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    values = _mixed_cashflow(
        ledger, date(year, 1, 1), end, date(year - 1, 12, 31),
        INSURANCE_CASHFLOW_LABELS, INSURANCE_CASHFLOW_BALANCE, INSURANCE_CASHFLOW_FLOW,
        (('经营活动现金流入小计', '经营活动现金流出小计', '经营活动产生的现金流量净额',
          ('销售商品、提供劳务收到的现金', '向其他金融机构拆入资金净增加额',
           '收到签发保险合同保费取得的现金', '收到分入再保险合同的现金净额',
           '拆入资金净增加额', '收到其他与经营活动有关的现金'),
          ('支付签发保险合同赔款的现金', '支付分出再保险合同的现金净额', '保单质押贷款净增加额',
           '拆出资金净增加额', '支付手续费及佣金的现金', '支付给职工及为职工支付的现金',
           '支付的各项税费', '支付其他与经营活动有关的现金')),
         ('投资活动现金流入小计', '投资活动现金流出小计', '投资活动产生的现金流量净额',
          ('收回投资收到的现金', '取得投资收益和利息收入收到的现金',
           '处置固定资产、无形资产和其他长期资产收回的现金净额', '收到其他与投资活动有关的现金'),
          ('投资支付的现金', '返售业务资金净增加额',
           '购建固定资产、无形资产和其他长期资产支付的现金', '支付其他与投资活动有关的现金')),
         ('筹资活动现金流入小计', '筹资活动现金流出小计', '筹资活动产生的现金流量净额',
          ('吸收投资收到的现金', '取得借款收到的现金', '发行债券收到的现金',
           '回购业务资金净增加额', '收到其他与筹资活动有关的现金'),
          ('偿还债务支付的现金', '分配股利、利润或偿付利息支付的现金',
           '支付其他与筹资活动有关的现金'))),
        other_in='收到其他与经营活动有关的现金',
        other_out='支付其他与经营活动有关的现金',
        fx_line='汇率变动对现金及现金等价物的影响',
        net_line='现金及现金等价物净增加额',
        opening_line='加：期初现金及现金等价物余额',
        closing_line='六、期末现金及现金等价物余额')
    out = [((label, ''), (label, '', money(values[label]))) for label in INSURANCE_CASHFLOW_LABELS]
    return Matrix(title='现金流量表(会保险03表, 保险公司版) %d-%02d' % (year, month),
                  columns=('项目', '本期金额'), rows=tuple(out))


# --- 证券 会证股 02 附表 2: 分部营业利润和资产表 ----------------------------------------------
# 表样的行是"地区：/……/合计"空白行, 不是写死的项目 —— 地区来自**记账主体档案**的 region,
# 分部/分支机构本身就是一个主体, 所以按主体分组即可, 不需要在分录上再挂地区标签。
REGION_LABELS = {'110000': '北京', '310000': '上海', '320000': '江苏', '330000': '浙江',
                 '440000': '广东', '510000': '四川', 'GH-AA': '加纳阿克拉地区'}

SEGMENT_ASSET_COLUMNS = (
    '项目', '营业收入合计', '手续费收入', '自营证券差价收入', '证券发行收入', '其他收入',
    '营业支出合计', '手续费支出', '利息支出', '金融企业往来支出', '自营证券跌价损失',
    '营业费用', '营业税金及附加', '其他支出', '营业利润或亏损', '资产总额',
    '经营活动现金流量', '投资活动现金流量', '筹资活动现金流量',
)


def zhengquan_segment_region(book: Book, ledgers: dict, year: int, month: int = 12,
                             entities=None) -> Matrix:
    """会证股 02 附表 2 分部营业利润和资产表: 每个记账主体一行, 按 region 合并同名地区。

    `ledgers` 是 {主体 id: Ledger}; 地区取主体档案的 `region`(没有就退回主体 id)。

    :param book: 账套
    :param ledgers: {主体 id: Ledger}
    :param year: 年度
    :param month: 月份, 决定截止日各科目余额的取数日
    :param entities: 主体档案序列; 不给就从主体档案装载
    :return: 矩阵表, 一行一个地区, 末行为合计
    """
    import calendar as _cal

    from .multi import load_entities

    end = date(year, month, _cal.monthrange(year, month)[1])
    info = {e.id: e for e in (entities or load_entities())}
    groups: dict = {}
    for entity_id, ledger in ledgers.items():
        entity = info.get(entity_id)
        region = getattr(entity, 'region', '') or entity_id
        groups.setdefault(region, []).append(ledger)

    def credit(ledger, code):
        """取某主体某科目期末贷方余额, 取正。

        :param ledger: 该主体的账簿
        :param code: 科目编码
        :return: 贷方余额
        """
        return -ledger.balance_of(code, end)

    rows = []
    totals = [Decimal('0.00')] * (len(SEGMENT_ASSET_COLUMNS) - 1)
    for region, members in sorted(groups.items()):
        values = [Decimal('0.00')] * (len(SEGMENT_ASSET_COLUMNS) - 1)
        for ledger in members:
            fee_in = credit(ledger, '4101')
            deal_in = credit(ledger, '4102')
            issue_in = credit(ledger, '4103')
            other_in = sum((credit(ledger, c) for c in ('4104', '4105', '4106', '4201')),
                           Decimal('0.00'))
            fee_out = ledger.balance_of('4501', end)
            interest_out = ledger.balance_of('4502', end)
            inter_out = ledger.balance_of('4504', end)
            impair = ledger.balance_of('4601', end)
            opex = ledger.balance_of('4602', end)
            tax = ledger.balance_of('4505', end)
            other_out = sum((ledger.balance_of(c, end) for c in ('4503', '4506')),
                            Decimal('0.00'))
            assets = sum((ledger.balance_of(a.code, end) for a in ledger.coa(book, end)
                          if a.category == '资产'), Decimal('0.00'))
            cash = zhengquan_cashflow_2000(book, ledger, year, month)
            cash_rows = {v[1]: v[2] for _k, v in cash.rows}
            part = [fee_in + deal_in + issue_in + other_in, fee_in, deal_in, issue_in, other_in,
                    fee_out + interest_out + inter_out + impair + opex + tax + other_out,
                    fee_out, interest_out, inter_out, impair, opex, tax, other_out,
                    0, assets, cash_rows.get('39', Decimal('0.00')),
                    cash_rows.get('60', Decimal('0.00')), cash_rows.get('83', Decimal('0.00'))]
            part[13] = part[0] - part[5]
            values = [a + b for a, b in zip(values, part)]
        totals = [a + b for a, b in zip(totals, values)]
        rows.append((REGION_LABELS.get(region, region), values))
    rows.append(('合计', totals))
    out = [(('', label), tuple([label] + [money(v) for v in values])) for label, values in rows]
    return Matrix(title='分部营业利润和资产表(会证股02表附表2) %d-%02d' % (year, month),
                  columns=SEGMENT_ASSET_COLUMNS, rows=tuple(out))


# --- 证券 会证股 01/02: 股份有限公司资产负债表、利润表(1999 口径) ------------------------------
# 与一般会证 01/02 的差别: 股东权益段叫"股本", 资产端多"客户资金存款/客户备付金/交易保证金/
# 自营证券净额/代发行证券/受托资产/交易席位费", 利润表把收入拆成 8 项、支出拆成 9 项。
# 行次与项目名照 `zhengquan_2000` 归档稿 975–1062 行; 明细行(客户资金存款等)本仓科目表没有, 恒 0。
STOCK_ASSET_ROWS = (
    ('1', '现金', ('1001',)),
    ('2', '银行存款', ('1002',)),
    ('3', '其中：客户资金存款', ()),
    ('4', '清算备付金', ('1003',)),
    ('5', '其中：客户备付金', ()),
    ('6', '交易保证金', ('1004',)),
    ('7', '自营证券', ('1201',)),
    ('8', '减：自营证券跌价准备', ('1202',)),
    ('10', '拆出资金', ('1241',)),
    ('11', '买入返售证券', ('1231',)),
    ('12', '应收款项', ('1111',)),
    ('13', '减：坏账准备', ('1112',)),
    ('15', '应收股利', ('1101',)),
    ('16', '应收利息', ('1102',)),
    ('17', '代发行证券', ('1211',)),
    ('18', '代兑付债券', ('1221',)),
    ('19', '受托资产', ('1251',)),
    ('20', '待转发行费用', ('1301',)),
    ('21', '待摊费用', ('1302',)),
    ('22', '待处理流动资产净损失', ('1901',)),
    ('28', '长期股权投资', ('1401',)),
    ('29', '长期债券投资', ('1402',)),
    ('31', '减：长期投资减值准备', ('1403',)),
    ('33', '固定资产原价', ('1501',)),
    ('34', '减：累计折旧', ('1502',)),
    ('36', '在建工程', ('1506',)),
    ('37', '固定资产清理', ('1601',)),
    ('41', '无形资产', ('1701',)),
    ('42', '交易席位费', ('1702',)),
    ('44', '长期待摊费用', ('1801',)),
    ('47', '递延税款借项', ()),
)
STOCK_LIAB_ROWS = (
    ('51', '质押借款', ('2101',)),
    ('52', '拆入资金', ('2102',)),
    ('53', '卖出回购证券款', ('2231',)),
    ('54', '应付款项', ('2111',)),
    ('55', '应付工资', ('2121',)),
    ('56', '应付福利费', ('2131',)),
    ('57', '应付利润', ('2141',)),
    ('58', '应交税金及附加', ('2151',)),
    ('59', '预提费用', ('2181',)),
    ('61', '代买卖证券款', ('2201',)),
    ('62', '代发行证券款', ('2211',)),
    ('63', '代兑付债券款', ('2221',)),
    ('64', '受托资金', ('2241',)),
    ('71', '长期借款', ('2301',)),
    ('72', '应付债券', ('2311',)),
    ('73', '长期应付款', ('2321',)),
    ('79', '递延税款贷项', ('2341',)),
    ('82', '股本', ('3101',)),
    ('83', '资本公积', ('3111',)),
    ('84', '一般风险准备', ('3121',)),
    ('85', '盈余公积', ('3131',)),
    ('86', '其中：法定公益金', ()),
    ('87', '未分配利润', ('3141', '3151')),
)


def _stock_value(ledger, accounts, sign, day):
    """汇总若干科目在某日的余额, 按 `sign` 调整方向。

    :param ledger: 账簿
    :param accounts: 科目编码序列; 空序列给 0
    :param sign: 方向系数, 资产用 1, 负债与权益用 -1
    :param day: 取数日
    :return: 调整方向后的合计
    """
    total = sum((ledger.balance_of(code, day) for code in accounts), Decimal('0.00'))
    return total * sign


def zhengquan_stock_balance(book: Book, ledger: Ledger, as_of: date) -> Matrix:
    """会证股 01 资产负债表(股份有限公司): 左资产 / 右负债与股东权益, 各带年初/期末。

    明细行(客户资金存款、客户备付金、法定公益金等)本仓科目表没有对应科目, 恒 0 但保留行次。

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 期末日; 年初数取上年 12-31 的余额
    :return: 矩阵表, 资产与负债左右并排, 各带年初数/期末数
    """
    opening = date(as_of.year - 1, 12, 31)
    left = {}
    for no, label, accounts in STOCK_ASSET_ROWS:
        left[label] = (no, _stock_value(ledger, accounts, 1, opening),
                       _stock_value(ledger, accounts, 1, as_of))
    left['自营证券净额'] = ('9', left['自营证券'][1] + left['减：自营证券跌价准备'][1],
                            left['自营证券'][2] + left['减：自营证券跌价准备'][2])
    left['应收款项净额'] = ('14', left['应收款项'][1] + left['减：坏账准备'][1],
                            left['应收款项'][2] + left['减：坏账准备'][2])
    # 只加叶子行(净额已经扣过备抵, 不能再把"自营证券"与"自营证券净额"同时计入)
    current = ('现金', '银行存款', '其中：客户资金存款', '清算备付金', '其中：客户备付金',
               '交易保证金', '自营证券净额', '拆出资金', '买入返售证券', '应收款项净额',
               '应收股利', '应收利息', '代发行证券', '代兑付债券', '受托资产', '待转发行费用',
               '待摊费用', '待处理流动资产净损失')
    left['流动资产合计'] = ('27', sum(left[k][1] for k in current),
                            sum(left[k][2] for k in current))
    left['长期投资合计'] = ('30', left['长期股权投资'][1] + left['长期债券投资'][1],
                            left['长期股权投资'][2] + left['长期债券投资'][2])
    left['长期投资净额'] = ('32', left['长期投资合计'][1] + left['减：长期投资减值准备'][1],
                            left['长期投资合计'][2] + left['减：长期投资减值准备'][2])
    left['固定资产净值'] = ('35', left['固定资产原价'][1] + left['减：累计折旧'][1],
                            left['固定资产原价'][2] + left['减：累计折旧'][2])
    left['固定资产合计'] = ('39', left['固定资产净值'][1] + left['在建工程'][1] + left['固定资产清理'][1],
                            left['固定资产净值'][2] + left['在建工程'][2] + left['固定资产清理'][2])
    left['无形资产及其他资产合计'] = ('46', left['无形资产'][1] + left['交易席位费'][1] + left['长期待摊费用'][1],
                                      left['无形资产'][2] + left['交易席位费'][2] + left['长期待摊费用'][2])
    left['资产总计'] = ('50', left['流动资产合计'][1] + left['长期投资净额'][1]
                        + left['固定资产合计'][1] + left['无形资产及其他资产合计'][1] + left['递延税款借项'][1],
                        left['流动资产合计'][2] + left['长期投资净额'][2]
                        + left['固定资产合计'][2] + left['无形资产及其他资产合计'][2] + left['递延税款借项'][2])

    right = {}
    for no, label, accounts in STOCK_LIAB_ROWS:
        right[label] = (no, _stock_value(ledger, accounts, -1, opening),
                        _stock_value(ledger, accounts, -1, as_of))
    right['流动负债合计'] = ('70', sum(v[1] for k, v in right.items()
                                    if k in ('质押借款', '拆入资金', '卖出回购证券款', '应付款项',
                                             '应付工资', '应付福利费', '应付利润', '应交税金及附加',
                                             '预提费用', '代买卖证券款', '代发行证券款',
                                             '代兑付债券款', '受托资金')),
                            sum(v[2] for k, v in right.items()
                                if k in ('质押借款', '拆入资金', '卖出回购证券款', '应付款项',
                                         '应付工资', '应付福利费', '应付利润', '应交税金及附加',
                                         '预提费用', '代买卖证券款', '代发行证券款',
                                         '代兑付债券款', '受托资金')))
    right['长期负债合计'] = ('78', right['长期借款'][1] + right['应付债券'][1] + right['长期应付款'][1],
                            right['长期借款'][2] + right['应付债券'][2] + right['长期应付款'][2])
    right['负债合计'] = ('81', right['流动负债合计'][1] + right['长期负债合计'][1] + right['递延税款贷项'][1],
                        right['流动负债合计'][2] + right['长期负债合计'][2] + right['递延税款贷项'][2])
    right['股东权益合计'] = ('91', sum(v[1] for k, v in right.items()
                                    if k in ('股本', '资本公积', '一般风险准备', '盈余公积',
                                             '未分配利润')),
                            sum(v[2] for k, v in right.items()
                                if k in ('股本', '资本公积', '一般风险准备', '盈余公积', '未分配利润')))
    right['负债和股东权益总计'] = ('92', right['负债合计'][1] + right['股东权益合计'][1],
                                  right['负债合计'][2] + right['股东权益合计'][2])

    order_left = ('现金', '银行存款', '其中：客户资金存款', '清算备付金', '其中：客户备付金',
                  '交易保证金', '自营证券', '减：自营证券跌价准备', '自营证券净额', '拆出资金',
                  '买入返售证券', '应收款项', '减：坏账准备', '应收款项净额', '应收股利', '应收利息',
                  '代发行证券', '代兑付债券', '受托资产', '待转发行费用', '待摊费用',
                  '待处理流动资产净损失', '流动资产合计', '长期股权投资', '长期债券投资',
                  '长期投资合计', '减：长期投资减值准备', '长期投资净额', '固定资产原价',
                  '减：累计折旧', '固定资产净值', '在建工程', '固定资产清理', '固定资产合计',
                  '无形资产', '交易席位费', '长期待摊费用', '无形资产及其他资产合计',
                  '递延税款借项', '资产总计')
    order_right = ('质押借款', '拆入资金', '卖出回购证券款', '应付款项', '应付工资', '应付福利费',
                   '应付利润', '应交税金及附加', '预提费用', '代买卖证券款', '代发行证券款',
                   '代兑付债券款', '受托资金', '流动负债合计', '长期借款', '应付债券',
                   '长期应付款', '长期负债合计', '递延税款贷项', '负债合计', '股本', '资本公积',
                   '一般风险准备', '盈余公积', '其中：法定公益金', '未分配利润',
                   '股东权益合计', '负债和股东权益总计')
    rows = []
    for i in range(max(len(order_left), len(order_right))):
        llabel = order_left[i] if i < len(order_left) else ''
        rlabel = order_right[i] if i < len(order_right) else ''
        lno, lo, lc = left.get(llabel, ('', Decimal('0.00'), Decimal('0.00')))
        rno, ro, rc = right.get(rlabel, ('', Decimal('0.00'), Decimal('0.00')))
        rows.append(((llabel, lno), (llabel, lno, money(lo), money(lc),
                                     rlabel, rno, money(ro), money(rc))))
    return Matrix(title='资产负债表(会证股01表) %s' % as_of,
                  columns=('资产', '行次', '年初数', '期末数', '负债和股东权益', '行次', '年初数', '期末数'),
                  rows=tuple(rows))


STOCK_INCOME_ROWS = (
    ('2', '其中：1．手续费收入', ('4101',), -1),
    ('3', '2．自营证券差价收入', ('4102',), -1),
    ('4', '3．证券发行收入', ('4103',), -1),
    ('5', '4．利息收入', ('4104',), -1),
    ('6', '5．金融企业往来收入', ('4106',), -1),
    ('7', '6．买入返售证券收入', ('4105',), -1),
    ('8', '7．其他业务收入', ('4201',), -1),
    ('9', '8．汇兑收益', ('4302',), -1),
    ('15', '其中：1．手续费支出', ('4501',), 1),
    ('16', '2．利息支出', ('4502',), 1),
    ('17', '3．金融企业往来支出', ('4504',), 1),
    ('18', '4．卖出回购证券支出', ('4503',), 1),
    ('19', '5．自营证券跌价损失', ('4601',), 1),
    ('20', '6．营业费用', ('4602',), 1),
    ('21', '7．其他业务支出', ('4506',), 1),
    ('22', '8．汇兑损失', (), 1),
    ('23', '9．营业税金及附加', ('4505',), 1),
    ('32', '加：投资收益', ('4301',), -1),
    ('33', '营业外收入', ('4401',), -1),
    ('34', '减：营业外支出', ('4701',), 1),
    ('36', '减：所得税', ('4801',), 1),
)


def zhengquan_stock_income(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会证股 02 利润表(股份有限公司): 收入 8 项、支出 9 项, 本月数 + 本年累计数。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 本月数与本年累计数都截止到该月末
    :return: 矩阵表, 列为项目/行次/本月数/本年累计数
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    month_start = date(year, month, 1)
    year_start = date(year, 1, 1)

    def amount(codes, sign, start, stop):
        """按方向系数汇总某批科目在区间内的发生额; 科目为空给 0。

        :param codes: 科目编码序列
        :param sign: 方向系数
        :param start: 起始日(含)
        :param stop: 截止日(含)
        :return: 金额
        """
        if not codes:
            return Decimal('0.00')
        return sign * _sum_range(ledger, codes, start, stop)

    def both(codes, sign):
        """给出同一批科目的(本月数, 本年累计数)。

        :param codes: 科目编码序列
        :param sign: 方向系数
        :return: (本月数, 本年累计数)
        """
        return amount(codes, sign, month_start, end), amount(codes, sign, year_start, end)

    values = {}
    for no, label, codes, sign in STOCK_INCOME_ROWS:
        values[no] = both(codes, sign)

    def total(no, parts, sign=1):
        """把小计行定义为若干明细行之和, `sign` 控制方向; 本月与累计两列同口径。

        :param no: 小计行的行次
        :param parts: 参与累加的明细行次
        :param sign: 方向系数
        """
        values[no] = (sum((values[p][0] for p in parts), Decimal('0.00')) * sign,
                      sum((values[p][1] for p in parts), Decimal('0.00')) * sign)

    total('1', [str(n) for n in (2, 3, 4, 5, 6, 7, 8, 9)])
    total('14', [str(n) for n in (15, 16, 17, 18, 19, 20, 21, 22, 23)])
    values['31'] = (values['1'][0] - values['14'][0], values['1'][1] - values['14'][1])
    values['35'] = (values['31'][0] + values['32'][0] + values['33'][0] - values['34'][0],
                    values['31'][1] + values['32'][1] + values['33'][1] - values['34'][1])
    values['37'] = (values['35'][0] - values['36'][0], values['35'][1] - values['36'][1])

    label_of = {no: label for no, label, _c, _s in STOCK_INCOME_ROWS}
    label_of.update({'1': '一、营业收入', '14': '二、营业支出', '31': '三、营业利润',
                     '35': '四、利润总额', '37': '五、净利润'})
    order = ('1', '2', '3', '4', '5', '6', '7', '8', '9', '14', '15', '16', '17', '18',
             '19', '20', '21', '22', '23', '31', '32', '33', '34', '35', '36', '37')
    out = [((label_of[no], no), (label_of[no], no, money(values[no][0]), money(values[no][1])))
           for no in order]
    return Matrix(title='利润表(会证股02表) %d-%02d' % (year, month),
                  columns=('项目', '行次', '本月数', '本年累计数'), rows=tuple(out))


# --- 证券 会证股 01 附表 1 / 02 附表 1: 股东权益增减变动表、利润分配表(1999 口径) --------------
STOCK_EQUITY_SECTIONS = (
    ('一、股本：', '3101', '1', '2', '6', '7',
     (('3', '资本公积转入'), ('4', '盈余公积转入'), ('5', '利润分配转入'))),
    ('二、资本公积：', '3111', '8', '9', '14', '15',
     (('10', '股本溢价'), ('11', '资产评估增值'), ('12', '接受捐赠资产'), ('13', '投资准备'))),
    ('三、一般风险准备：', '3121', '16', '17', '19', '21',
     (('18', '从净利润中提取数'), ('20', '弥补亏损'))),
    ('四、法定和任意盈余公积：', '3131', '22', '23', '25', '28',
     (('24', '从净利润中提取数'), ('26', '弥补亏损'), ('27', '转增股本'),
      ('29', '其中：法定盈余公积'))),
)


def zhengquan_stock_equity(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会证股 01 附表 1 股东权益增减变动表: 股本/资本公积/一般风险准备/盈余公积/公益金/未分配。

    上年栏留 0, 由调用方补——重算上年要再跑一遍上年账, 与 04 表同一处理。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日; 取数区间从年初起
    :return: 矩阵表, 列为项目/行次/上年数/本年数
    """
    end = date(year, month, calendar.monthrange(year, month)[1])
    start, opening_day = date(year, 1, 1), date(year - 1, 12, 31)

    def move(code, tag):
        """取某权益科目本年增加/减少数; `tag` 非空时第三项给出带该标签的净额。

        :param code: 科目编码
        :param tag: `权益变动=` 标签值; 传 None 只算合计
        :return: (增加数, 减少数, 带标签的净额)
        """
        added = reduced = tagged = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account != code:
                    continue
                hit = tag and ('权益变动=%s' % tag) in (getattr(line, 'aux', ()) or ())
                if line.amount < 0:
                    added += -line.amount
                    if hit:
                        tagged += -line.amount
                elif line.amount > 0:
                    reduced += line.amount
                    if hit:
                        tagged -= line.amount
        return added, reduced, tagged

    out = []
    for title, code, open_no, add_no, less_no, close_no, details in STOCK_EQUITY_SECTIONS:
        opened = -ledger.balance_of(code, opening_day)
        closed = -ledger.balance_of(code, end)
        added, reduced, _ = move(code, None)
        # 上年栏留 0: 重算上年要再跑一遍上年账, 与 04 表同样处理, 由调用方补
        out.append(((title, ''), (title, '', Decimal('0.00'), money(closed))))
        out.append((('年初余额', open_no), ('年初余额', open_no, Decimal('0.00'), money(opened))))
        out.append((('本年增加数', add_no), ('本年增加数', add_no, Decimal('0.00'), money(added))))
        for no, name in details:
            _a, _r, tagged = move(code, name.replace('其中：', ''))
            label = name if name.startswith('其中') else '其中：%s' % name
            out.append(((label, no), (label, no, Decimal('0.00'), money(tagged))))
        out.append((('本年减少数', less_no), ('本年减少数', less_no, Decimal('0.00'), money(reduced))))
        out.append((('年末余额', close_no), ('年末余额', close_no, Decimal('0.00'), money(closed))))

    out.append((('五、法定公益金：', ''), ('五、法定公益金：', '', Decimal('0.00'), Decimal('0.00'))))
    for no, name in (('30', '年初余额'), ('31', '本年增加数'), ('32', '其中：从净利润中提取数'),
                     ('33', '本年减少数'), ('34', '其中：集体福利支出'), ('35', '年末余额')):
        out.append(((name, no), (name, no, Decimal('0.00'), Decimal('0.00'))))

    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    # 3141 本年利润在年末才结转到 3151, 月度只看 3151 会漏掉已结转未分配的部分
    opened = -(ledger.balance_of('3141', opening_day) + ledger.balance_of('3151', opening_day))
    closed = -(ledger.balance_of('3141', end) + ledger.balance_of('3151', end))
    profit = net.get('净利润(本年累计)', Decimal('0.00'))
    distributed = profit - (closed - opened)
    out.append((('六、未分配利润：', ''), ('六、未分配利润：', '', Decimal('0.00'), Decimal('0.00'))))
    for no, name, value in (('37', '年初未分配利润', opened),
                            ('38', '本年净利润（净亏损以“-”号填列）', profit),
                            ('39', '本年利润分配', distributed),
                            ('40', '年末未分配利润（未弥补亏损以“-”号填列）', closed)):
        out.append(((name, no), (name, no, Decimal('0.00'), money(value))))
    return Matrix(title='股东权益增减变动表 %d-%02d' % (year, month),
                  columns=('项目', '行次', '上年数', '本年数'), rows=tuple(out))


STOCK_PROFIT_DIST_ROWS = (
    ('1', '一、净利润', 'net'),
    ('2', '加：年初未分配利润', 'opening'),
    ('3', '一般风险准备转入', 'from_reserve'),
    ('4', '盈余公积转入', 'from_surplus'),
    ('8', '二、可供分配的利润', 'distributable'),
    ('9', '减：提取一般风险准备', 'to_reserve'),
    ('10', '提取法定盈余公积', 'to_statutory'),
    ('11', '提取法定公益金', 'to_public'),
    ('12', '三、可供股东分配的利润', 'for_shareholders'),
    ('13', '减：应付优先股股利', 'preferred'),
    ('14', '提取任意盈余公积', 'to_discretionary'),
    ('15', '应付普通股股利', 'common'),
    ('16', '转作股本的普通股股利', 'to_capital'),
    ('21', '四、未分配利润', 'closing'),
)

STOCK_PROFIT_DIST_TAGS = {
    'from_reserve': '一般风险准备转入', 'from_surplus': '盈余公积转入',
    'to_reserve': '提取一般风险准备', 'to_statutory': '提取法定盈余公积',
    'to_public': '提取法定公益金', 'preferred': '应付优先股股利',
    'to_discretionary': '提取任意盈余公积', 'common': '应付普通股股利',
    'to_capital': '转作股本的普通股股利',
}


def zhengquan_stock_profit_dist(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会证股 02 附表 1 利润分配表: 净利润 → 可供分配 → 可供股东分配 → 未分配利润。

    上年栏留 0, 由调用方补。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/行次/本年实际/上年实际
    """
    end = date(year, month, calendar.monthrange(year, month)[1])
    start = date(year, 1, 1)
    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    value = {'net': net.get('净利润(本年累计)', Decimal('0.00')),
             'opening': (-(ledger.balance_of('3141', date(year - 1, 12, 31))
                           + ledger.balance_of('3151', date(year - 1, 12, 31)))) or Decimal('0.00')}
    for key, tag in STOCK_PROFIT_DIST_TAGS.items():
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == '3151' and ('利润分配=%s' % tag) in (getattr(line, 'aux', ()) or ()):
                    total += line.amount
        value[key] = total
    value['distributable'] = value['net'] + value['opening'] + value['from_reserve'] + value['from_surplus']
    value['for_shareholders'] = value['distributable'] - sum(
        value[k] for k in ('to_reserve', 'to_statutory', 'to_public'))
    value['closing'] = value['for_shareholders'] - sum(
        value[k] for k in ('preferred', 'to_discretionary', 'common', 'to_capital'))
    out = [((label, no), (label, no, money(value[key]), Decimal('0.00')))
           for no, label, key in STOCK_PROFIT_DIST_ROWS]
    return Matrix(title='利润分配表(会证股02表附表1) %d-%02d' % (year, month),
                  columns=('项目', '行次', '本年实际', '上年实际'), rows=tuple(out))


# --- 证券 会证合 01: 合并资产负债表(1999 口径) ------------------------------------------------
# 只做**呈现**: 合并数(含抵销、合并价差、少数股东权益)由合并流程给出, 这里按 1999 行项目排版。
# 为什么不在这里算合并: 抵销投资/往来、算合并价差与少数股东权益是 `consolidation.worksheet`
# 的职责, 两处各算一遍必然对不上(A103/A174 已经守着合并口径)。
CONSOLIDATED_EQUITY_ROWS = (
    ('82', '实收资本', ('3101',), -1),
    ('83', '资本公积', ('3111',), -1),
    ('84', '一般风险准备', ('3121',), -1),
    ('85', '盈余公积', ('3131',), -1),
    ('86', '其中：法定公益金', (), -1),
    ('87', '未确认的投资损失', (), -1),
    ('88', '未分配利润', ('3141', '3151'), -1),
    ('89', '外币报表折算差额', (), -1),
)


def zhengquan_consolidated_balance(balances: dict, day: date, opening: dict | None = None,
                                   nci: Decimal = Decimal('0.00'),
                                   goodwill: Decimal = Decimal('0.00')) -> Matrix:
    """会证合 01 合并资产负债表: 左资产 / 右负债与所有者权益, 双栏 8 列。

    `balances` 是合并后的试算余额 {(科目, 明细): 金额}, 由 `multi.consolidated()` +
    `consolidation.worksheet()` 提供; `nci` 是少数股东权益, `goodwill` 进"其中：合并价差"。

    :param balances: 合并后的试算余额 {(科目, 明细): 金额}
    :param day: 报表日, 用作标题与期末口径
    :param opening: 年初的同结构试算余额; 不给则年初栏全为 0
    :param nci: 少数股东权益, 列在负债与所有者权益之间
    :param goodwill: 合并价差, 单列在"长期投资净额"下面
    :return: 矩阵表, 资产与负债及所有者权益左右并排, 各带年初数/期末数
    """
    open_bal = opening or {}
    zero = Decimal('0.00')

    def value(codes, sign, source):
        """从试算余额里按科目汇总, 明细一律取空串; `sign` 控制方向。

        :param codes: 科目编码序列
        :param sign: 方向系数
        :param source: {(科目, 明细): 金额}
        :return: 金额
        """
        return sum((source.get((c, ''), zero) for c in codes), zero) * sign

    left = {}
    for no, label, codes in STOCK_ASSET_ROWS:
        left[label] = (no, value(codes, 1, open_bal), value(codes, 1, balances))
    left['自营证券净额'] = ('9', left['自营证券'][1] + left['减：自营证券跌价准备'][1],
                            left['自营证券'][2] + left['减：自营证券跌价准备'][2])
    left['应收款项净额'] = ('14', left['应收款项'][1] + left['减：坏账准备'][1],
                            left['应收款项'][2] + left['减：坏账准备'][2])
    current = ('现金', '银行存款', '其中：客户资金存款', '清算备付金', '其中：客户备付金',
               '交易保证金', '自营证券净额', '拆出资金', '买入返售证券', '应收款项净额',
               '应收股利', '应收利息', '代发行证券', '代兑付债券', '受托资产', '待转发行费用',
               '待摊费用', '待处理流动资产净损失')
    left['流动资产合计'] = ('27', sum(left[k][1] for k in current), sum(left[k][2] for k in current))
    left['长期投资合计'] = ('30', left['长期股权投资'][1] + left['长期债券投资'][1],
                            left['长期股权投资'][2] + left['长期债券投资'][2])
    left['长期投资净额'] = ('32', left['长期投资合计'][1] + left['减：长期投资减值准备'][1],
                            left['长期投资合计'][2] + left['减：长期投资减值准备'][2])
    left['固定资产净值'] = ('35', left['固定资产原价'][1] + left['减：累计折旧'][1],
                            left['固定资产原价'][2] + left['减：累计折旧'][2])
    left['固定资产合计'] = ('39', left['固定资产净值'][1] + left['在建工程'][1] + left['固定资产清理'][1],
                            left['固定资产净值'][2] + left['在建工程'][2] + left['固定资产清理'][2])
    left['无形资产及其他资产合计'] = ('45', left['无形资产'][1] + left['交易席位费'][1] + left['长期待摊费用'][1],
                                      left['无形资产'][2] + left['交易席位费'][2] + left['长期待摊费用'][2])
    left['资产总计'] = ('50', left['流动资产合计'][1] + left['长期投资净额'][1]
                        + left['固定资产合计'][1] + left['无形资产及其他资产合计'][1] + left['递延税款借项'][1],
                        left['流动资产合计'][2] + left['长期投资净额'][2]
                        + left['固定资产合计'][2] + left['无形资产及其他资产合计'][2] + left['递延税款借项'][2])

    right = {}
    for no, label, codes in STOCK_LIAB_ROWS:
        if label in ('股本', '资本公积', '一般风险准备', '盈余公积', '其中：法定公益金',
                     '未分配利润'):
            continue
        right[label] = (no, value(codes, -1, open_bal), value(codes, -1, balances))
    current_liab = ('质押借款', '拆入资金', '卖出回购证券款', '应付款项', '应付工资', '应付福利费',
                    '应付利润', '应交税金及附加', '预提费用', '代买卖证券款', '代发行证券款',
                    '代兑付债券款', '受托资金')
    right['流动负债合计'] = ('70', sum(right[k][1] for k in current_liab), sum(right[k][2] for k in current_liab))
    right['长期负债合计'] = ('78', right['长期借款'][1] + right['应付债券'][1] + right['长期应付款'][1],
                            right['长期借款'][2] + right['应付债券'][2] + right['长期应付款'][2])
    right['负债合计'] = ('80', right['流动负债合计'][1] + right['长期负债合计'][1] + right['递延税款贷项'][1],
                        right['流动负债合计'][2] + right['长期负债合计'][2] + right['递延税款贷项'][2])
    right['少数股东权益'] = ('81', zero, nci)
    for no, label, codes, sign in CONSOLIDATED_EQUITY_ROWS:
        right[label] = (no, value(codes, sign, open_bal), value(codes, sign, balances))
    right['所有者权益合计'] = ('91', sum(right[l][1] for _n, l, _c, _s in CONSOLIDATED_EQUITY_ROWS),
                              sum(right[l][2] for _n, l, _c, _s in CONSOLIDATED_EQUITY_ROWS))
    right['负债和所有者权益总计'] = ('92', right['负债合计'][1] + right['少数股东权益'][1] + right['所有者权益合计'][1],
                                  right['负债合计'][2] + right['少数股东权益'][2] + right['所有者权益合计'][2])

    order_left = ('现金', '银行存款', '其中：客户资金存款', '清算备付金', '其中：客户备付金',
                  '交易保证金', '自营证券', '减：自营证券跌价准备', '自营证券净额', '拆出资金',
                  '买入返售证券', '应收款项', '减：坏账准备', '应收款项净额', '应收股利', '应收利息',
                  '代发行证券', '代兑付债券', '受托资产', '待转发行费用', '待摊费用',
                  '待处理流动资产净损失', '流动资产合计', '长期股权投资', '长期债券投资',
                  '长期投资合计', '减：长期投资减值准备', '长期投资净额', '固定资产原价',
                  '减：累计折旧', '固定资产净值', '在建工程', '固定资产清理', '固定资产合计',
                  '无形资产', '交易席位费', '长期待摊费用', '无形资产及其他资产合计',
                  '递延税款借项', '资产总计')
    order_right = ('质押借款', '拆入资金', '卖出回购证券款', '应付款项', '应付工资', '应付福利费',
                   '应付利润', '应交税金及附加', '预提费用', '代买卖证券款', '代发行证券款',
                   '代兑付债券款', '受托资金', '流动负债合计', '长期借款', '应付债券',
                   '长期应付款', '长期负债合计', '递延税款贷项', '负债合计', '少数股东权益',
                   '实收资本', '资本公积', '一般风险准备', '盈余公积', '其中：法定公益金',
                   '未确认的投资损失', '未分配利润', '外币报表折算差额', '所有者权益合计',
                   '负债和所有者权益总计')
    rows = []
    for i in range(max(len(order_left), len(order_right))):
        llabel = order_left[i] if i < len(order_left) else ''
        rlabel = order_right[i] if i < len(order_right) else ''
        lno, lo, lc = left.get(llabel, ('', zero, zero))
        rno, ro, rc = right.get(rlabel, ('', zero, zero))
        rows.append(((llabel, lno), (llabel, lno, money(lo), money(lc),
                                     rlabel, rno, money(ro), money(rc))))
    # 合并价差: 表样在"长期投资净额"下面单列, 这里补一行(不占行次)
    for index, (_key, values) in enumerate(rows):
        if values[0] == '长期投资净额':
            rows.insert(index + 1, (('  其中：合并价差', ''), ('  其中：合并价差', '', zero,
                                                               money(goodwill), '', '', zero, zero)))
            break
    return Matrix(title='合并资产负债表(会证合01表) %s' % day,
                  columns=('资产', '行次', '年初数', '期末数', '负债和所有者权益', '行次', '年初数', '期末数'),
                  rows=tuple(rows))


# --- 证券 会证合 02/03: 合并利润表、合并现金流量表(1999 口径) ---------------------------------
# 与会证合 01 同一原则: **只做呈现**, 合并数(含抵销与少数股东损益)由合并流程给, 这里只管排版。
CONSOLIDATED_INCOME_ROWS = (
    ('2', '其中：1．手续费收入'), ('3', '2．自营证券差价收入'), ('4', '3．证券发行收入'),
    ('5', '4．利息收入'), ('6', '5．金融企业往来收入'), ('7', '6．买入返售证券收入'),
    ('8', '7．其他业务收入'), ('9', '8．汇兑收益'),
    ('15', '其中：1．手续费支出'), ('16', '2．利息支出'), ('17', '3．金融企业往来支出'),
    ('19', '4．卖出回购证券支出'), ('20', '5．自营证券跌价损失'), ('21', '6．营业费用'),
    ('22', '7．其他业务支出'), ('23', '8．汇兑损失'), ('24', '9．营业税金及附加'),
    ('32', '加：投资收益'), ('33', '营业外收入'), ('34', '减：营业外支出'),
    ('36', '减：所得税'),
)
CONSOLIDATED_INCOME_EXPENSE = ('15', '16', '17', '19', '20', '21', '22', '23', '24')


def zhengquan_consolidated_income(parts: dict, nci_profit: Decimal = Decimal('0.00'),
                                  unrecognized: Decimal = Decimal('0.00')) -> Matrix:
    """会证合 02 合并利润表: 收 22 个明细行次的金额, 算三段利润, 再减少数股东损益。

    `parts` 是合并后的明细数 {行次: 金额}(已抵销内部交易); `nci_profit` 是少数股东损益,
    `unrecognized` 是未确认的投资损失。行次与 1999 表样一致: 支出段从 15 起、18 号空缺。

    :param parts: {行次: 金额}, 已抵销内部交易的合并数
    :param nci_profit: 少数股东损益
    :param unrecognized: 未确认的投资损失
    :return: 矩阵表, 列为项目/行次/金额
    """
    zero = Decimal('0.00')
    value = {no: Decimal(str(parts.get(no, 0))) for no, _label in CONSOLIDATED_INCOME_ROWS}
    value['1'] = sum((value[no] for no in ('2', '3', '4', '5', '6', '7', '8', '9')), zero)
    value['14'] = sum((value[no] for no in CONSOLIDATED_INCOME_EXPENSE), zero)
    value['31'] = value['1'] - value['14']
    value['35'] = value['31'] + value['32'] + value['33'] - value['34']
    value['37'] = Decimal(str(nci_profit))
    value['38'] = Decimal(str(unrecognized))
    value['39'] = value['35'] - value['36'] - value['37'] + value['38']

    label_of = {no: label for no, label in CONSOLIDATED_INCOME_ROWS}
    label_of.update({'1': '一、营业收入', '14': '二、营业支出', '31': '三、营业利润',
                     '35': '四、利润总额', '37': '减：少数股东损益',
                     '38': '加：未确认的投资损失', '39': '五、净利润'})
    order = ('1', '2', '3', '4', '5', '6', '7', '8', '9', '14', '15', '16', '17', '19',
             '20', '21', '22', '23', '24', '31', '32', '33', '34', '35', '36', '37', '38', '39')
    out = [((label_of[no], no), (label_of[no], no, money(value[no])))
           for no in order]
    return Matrix(title='合并利润表(会证合02表)', columns=('项目', '行次', '金额'), rows=tuple(out))


def zhengquan_consolidated_cashflow(parts: dict) -> Matrix:
    """会证合 03 合并现金流量表: 行项目与 1999 会证 03 相同, 数由合并流程给。

    :param parts: {行次: 金额}, 已抵销内部交易的合并数
    :return: 矩阵表, 列为项目/行次/金额
    """
    zero = Decimal('0.00')
    value = {code: Decimal(str(parts.get(code, 0))) for code, _label in CASHFLOW_2000_ROWS}
    for _label, inflow_codes, outflow_codes, in_no, out_no, net_no in CASHFLOW_2000_SECTIONS:
        value[in_no] = sum((value[c] for c in inflow_codes), zero)
        value[out_no] = sum((value[c] for c in outflow_codes), zero)
        value[net_no] = value[in_no] - value[out_no]
    value['85'] = value['39'] + value['60'] + value['83'] + value['84']
    out = [((label, code), (label, code, money(value[code]))) for code, label in CASHFLOW_2000_ROWS]
    return Matrix(title='合并现金流量表(会证合03表)', columns=('项目', '行次', '金额'), rows=tuple(out))


# --- 会金融 04: 所有者权益变动表(证券公司版, 2019 起) ----------------------------------------
# 矩阵式: 行是变动原因, 列是权益项目(本年金额一组; 上年金额只留表头位置, 不重算)。
# 列口径: 实收资本 4001 / 资本公积 4002 / 减:库存股 4201 / 其他综合收益 4004 /
#         盈余公积 4101 / 一般风险准备 4102 / 未分配利润 4103+4104+3141+3151。
# 其他权益工具(优先股/永续债)本仓科目表没有, 单列成空列, 保留表样列位。
EQUITY_COLUMNS = (
    ('实收资本（或股本）', ('4001',), -1),
    ('其他权益工具', (), -1),
    ('资本公积', ('4002',), -1),
    ('减：库存股', ('4201',), -1),
    ('其他综合收益', ('4004',), -1),
    ('盈余公积', ('4101',), -1),
    ('一般风险准备', ('4102',), -1),
    ('未分配利润', ('4103', '4104', '3141', '3151'), -1),
)
EQUITY_CHANGE_ROWS = (
    ('一、上年年末余额', 'open'),
    ('加：会计政策变更', 'policy'),
    ('　　　前期差错更正', 'error'),
    ('　　　其他', 'other'),
    ('二、本年年初余额', 'begin'),
    ('三、本年增减变动金额（减少以“-”号填列）', 'delta'),
    ('（一）综合收益总额', 'total_income'),
    ('（二）所有者投入和减少资本', 'contributed'),
    ('　　1．所有者投入的普通股', 'share_issue'),
    ('　　2．其他权益工具持有者投入资本', 'other_tool'),
    ('　　3．股份支付计入所有者权益的金额', 'share_based'),
    ('　　4．其他', 'contributed_other'),
    ('（三）利润分配', 'distribution'),
    ('　　1．提取盈余公积', 'to_surplus'),
    ('　　2．提取一般风险准备', 'to_reserve'),
    ('　　3．对所有者（或股东）的分配', 'dividend'),
    ('　　4．其他', 'distribution_other'),
    ('（四）所有者权益内部结转', 'internal'),
    ('　　1．资本公积转增资本（或股本）', 'capital_to_share'),
    ('　　2．盈余公积转增资本（或股本）', 'surplus_to_share'),
    ('　　3．盈余公积弥补亏损', 'surplus_to_loss'),
    ('　　4．设定受益计划变动额结转留存收益', 'benefit_to_retained'),
    ('　　5．其他综合收益结转留存收益', 'oci_to_retained'),
    ('　　6．其他', 'internal_other'),
    ('四、本年年末余额', 'close'),
)


def jinrong_equity_change(book: Book, ledger: Ledger, year: int, month: int = 12,
                          rows=EQUITY_CHANGE_ROWS, title: str | None = None) -> Matrix:
    """会金融 04 所有者权益变动表(证券公司版): 每列按科目余额出年初/变动/年末, 行按变动原因拆。

    上年金额只留表头位置, 不重算。利润分配三行按 `利润分配=` 标签从利润分配科目取数。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日; 变动区间从年初起
    :param rows: 行定义, 元素为 (行名, 键); 会保险 04 用它去掉"其他"一行
    :param title: 报表标题, 缺省按会金融 04 命名
    :return: 矩阵表, 列是各权益项目加所有者权益合计
    """
    end = date(year, month, calendar.monthrange(year, month)[1])
    start, opening_day = date(year, 1, 1), date(year - 1, 12, 31)

    columns = {}
    for label, codes, sign in EQUITY_COLUMNS:
        opened = sum((ledger.balance_of(c, opening_day) for c in codes), Decimal('0.00')) * sign
        closed = sum((ledger.balance_of(c, end) for c in codes), Decimal('0.00')) * sign
        columns[label] = {'open': opened, 'close': closed}

    # 利润分配: 用 3151 的标签拆到"提取盈余公积 / 提取一般风险准备 / 分配股利"三行
    # 利润分配的科目编码随制度变(1999 是 3151, CAS 是 4104), 按名称取
    retained = next((a.code for a in ledger.coa(book, end) if a.name == '利润分配'), '4104')

    def tag_sum(tag):
        """取利润分配科目上带 `利润分配=<tag>` 标签的本年借方发生额。

        :param tag: `利润分配=` 标签值
        :return: 金额
        """
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == retained and ('利润分配=%s' % tag) in (getattr(line, 'aux', ()) or ()):
                    total += line.amount
        return total

    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    profit = net.get('净利润(本年累计)', Decimal('0.00'))
    to_surplus = tag_sum('提取法定盈余公积')
    to_reserve = tag_sum('提取一般风险准备')
    dividend = tag_sum('应付普通股股利')

    table = {row_label: {col_label: Decimal('0.00') for col_label, _c, _s in EQUITY_COLUMNS}
             for row_label, _k in rows}
    for label, _codes, _sign in EQUITY_COLUMNS:
        opened, closed = columns[label]['open'], columns[label]['close']
        delta = closed - opened
        table['一、上年年末余额'][label] = opened
        table['加：会计政策变更'][label] = Decimal('0.00')
        table['　　　前期差错更正'][label] = Decimal('0.00')
        if '　　　其他' in table:
            table['　　　其他'][label] = Decimal('0.00')
        table['二、本年年初余额'][label] = opened
        table['三、本年增减变动金额（减少以“-”号填列）'][label] = delta
        if label == '未分配利润':
            table['（一）综合收益总额'][label] = profit
            table['（三）利润分配'][label] = -(to_surplus + to_reserve + dividend)
            table['　　1．提取盈余公积'][label] = -to_surplus
            table['　　2．提取一般风险准备'][label] = -to_reserve
            table['　　3．对所有者（或股东）的分配'][label] = -dividend
        elif label == '盈余公积':
            table['（一）综合收益总额'][label] = Decimal('0.00')
            table['（三）利润分配'][label] = to_surplus
            table['　　1．提取盈余公积'][label] = to_surplus
        elif label == '一般风险准备':
            table['（一）综合收益总额'][label] = Decimal('0.00')
            table['（三）利润分配'][label] = to_reserve
            table['　　2．提取一般风险准备'][label] = to_reserve
        elif label == '其他综合收益':
            table['（一）综合收益总额'][label] = delta
            table['（三）利润分配'][label] = Decimal('0.00')
        else:
            table['（一）综合收益总额'][label] = Decimal('0.00')
            table['（三）利润分配'][label] = Decimal('0.00')
        allocated = table['（一）综合收益总额'][label] + table['（三）利润分配'][label]
        table['（二）所有者投入和减少资本'][label] = delta - allocated
        for key in ('　　1．所有者投入的普通股', '　　2．其他权益工具持有者投入资本',
                    '　　3．股份支付计入所有者权益的金额', '　　4．其他'):
            table[key][label] = Decimal('0.00')
        for key in ('（四）所有者权益内部结转', '　　1．资本公积转增资本（或股本）',
                    '　　2．盈余公积转增资本（或股本）', '　　3．盈余公积弥补亏损',
                    '　　4．设定受益计划变动额结转留存收益', '　　5．其他综合收益结转留存收益',
                    '　　6．其他'):
            table[key][label] = Decimal('0.00')
        table['四、本年年末余额'][label] = closed

    order = [label for label, _codes, _sign in EQUITY_COLUMNS]
    out = []
    for row_label, _key in rows:
        cells = [row_label]
        total = Decimal('0.00')
        for label in order:
            amount = money(table[row_label][label])
            cells.append(amount)
            total += amount
        cells.append(money(total))
        out.append(((row_label, ''), tuple(cells)))
    return Matrix(title=title or ('所有者权益变动表(会金融04表, 证券公司版) %d' % year),
                  columns=tuple(['项目'] + order + ['所有者权益合计']), rows=tuple(out))


# --- 证券 会证合 02 附表 1: 合并利润分配表(1999 口径) -----------------------------------------
CONSOLIDATED_DIST_ROWS = (
    ('1', '一、净利润', 'net'),
    ('2', '加：年初未分配利润', 'opening'),
    ('3', '风险准备转入', 'from_reserve'),
    ('4', '盈余公积转入', 'from_surplus'),
    ('8', '二、可供分配的利润', 'distributable'),
    ('9', '减：提取一般风险准备', 'to_reserve'),
    ('10', '提取法定盈余公积', 'to_statutory'),
    ('11', '提取法定公益金', 'to_public'),
    ('15', '三、可供股东分配的利润', 'for_shareholders'),
    ('16', '减：提取任意盈余公积', 'to_discretionary'),
    ('17', '应付利润', 'dividend'),
    ('18', '转增资本的利润', 'to_capital'),
    ('25', '四、未分配利润', 'closing'),
)


def zhengquan_consolidated_profit_dist(parts: dict) -> Matrix:
    """会证合 02 附表 1 合并利润分配表: 与合并利润表同为呈现层, 数由合并流程给。

    `parts` 给明细行次(1/2/3/4/9/10/11/16/17/18), 8/15/25 三个合计行由本函数算。

    :param parts: {行次或指标键: 金额}
    :return: 矩阵表, 列为项目/行次/本年实际/上年实际, 上年栏为 0
    """
    zero = Decimal('0.00')
    value = {key: Decimal(str(parts.get(no, parts.get(key, 0))))
             for no, _label, key in CONSOLIDATED_DIST_ROWS}
    value['distributable'] = value['net'] + value['opening'] + value['from_reserve'] + value['from_surplus']
    value['for_shareholders'] = value['distributable'] - (
        value['to_reserve'] + value['to_statutory'] + value['to_public'])
    value['closing'] = value['for_shareholders'] - (
        value['to_discretionary'] + value['dividend'] + value['to_capital'])
    out = [((label, no), (label, no, money(value[key]), zero))
           for no, label, key in CONSOLIDATED_DIST_ROWS]
    return Matrix(title='合并利润分配表(会证合02表附表1)',
                  columns=('项目', '行次', '本年实际', '上年实际'), rows=tuple(out))


# 会保险 04 的行与金险版同构, 只少一行"其他"(会计政策变更那一组); 保险特有的
# "保险合同金融变动"等 OCI 细分不在本仓科目表里, 所以没有单列行。
INSURANCE_EQUITY_ROWS = tuple(r for r in EQUITY_CHANGE_ROWS if r[1] != 'other')


def jinrong_equity_change_yinhang(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会金融 04 所有者权益变动表(银行版): 与证券版同一张表、同一套行次, 只换标题。

    银行版与证券版在 04 表上的差别只在行业称谓, 行项目与列项目一致, 因此直接复用计算。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日; 变动区间从年初起
    :return: 矩阵表, 列是各权益项目加所有者权益合计
    """
    return jinrong_equity_change(book, ledger, year, month,
                                 title='所有者权益变动表(会金融04表, 银行版) %d' % year)


def insurance_equity_change(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会保险 04 所有者权益变动表(保险公司版): 与金险版共用计算, 行少"其他"一行。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日
    :return: 矩阵表, 列是各权益项目加所有者权益合计
    """
    return jinrong_equity_change(book, ledger, year, month, rows=INSURANCE_EQUITY_ROWS,
                                 title='所有者权益变动表(会保险04表, 保险公司版) %d' % year)


# --- 民航 会企 02 表附表: 利润分配表(财会〔2003〕18 号) ---------------------------------------
# 行项目照四益方转载的表样(行次 1/2/4/5/6/8/9..17/18/19..22/25/26), 民航特有:
# 应拨调节费(5)、其他调整因素(6)、利润归还投资(14)、补充流动资本(15)、单项留用利润(16)、
# 应交调节费(17)、以及"应由以后年度税前利润弥补的亏损"(26)。
# 提取与分配类明细取 3151 利润分配的借方发生额, 靠 `利润分配=<项目名>` 标签区分。
MINHANG_DIST_ROWS = (
    ('1', '一、净利润', 'net'),
    ('2', '加：年初未分配利润', 'opening'),
    ('4', '其他转入', 'tag:其他转入'),
    ('5', '应拨调节费', 'tag:应拨调节费'),
    ('6', '其他调整因素', 'tag:其他调整因素'),
    ('8', '二、可供分配的利润', 'distributable'),
    ('9', '减：提取法定盈余公积', 'tag:提取法定盈余公积'),
    ('10', '提取法定公益金', 'tag:提取法定公益金'),
    ('11', '提取职工奖励及福利基金', 'tag:提取职工奖励及福利基金'),
    ('12', '提取储备基金', 'tag:提取储备基金'),
    ('13', '提取企业发展基金', 'tag:提取企业发展基金'),
    ('14', '利润归还投资', 'tag:利润归还投资'),
    ('15', '补充流动资本', 'tag:补充流动资本'),
    ('16', '单项留用利润', 'tag:单项留用利润'),
    ('17', '应交调节费', 'tag:应交调节费'),
    ('18', '三、可供投资者分配的利润', 'for_investors'),
    ('19', '减：应付优先股股利', 'tag:应付优先股股利'),
    ('20', '提取任意盈余公积', 'tag:提取任意盈余公积'),
    ('21', '应付普通股股利', 'tag:应付普通股股利'),
    ('22', '转作资本（或股本）的普通股股利', 'tag:转作资本（或股本）的普通股股利'),
    ('25', '四、未分配利润', 'closing'),
    ('26', '其中：应由以后年度税前利润弥补的亏损', 'tag:应由以后年度税前利润弥补的亏损'),
)
MINHANG_DIST_DEDUCT = ('9', '10', '11', '12', '13', '14', '15', '16', '17')
MINHANG_DIST_AFTER = ('19', '20', '21', '22')


def minhang_profit_distribution(book: Book, ledger: Ledger, year: int,
                                month: int = 12) -> Matrix:
    """民航 会企 02 表附表 利润分配表: 净利润 → 可供分配 → 可供投资者 → 未分配。

    提取与分配类明细取利润分配科目的借方发生额, 靠 `利润分配=` 标签区分; 科目编码按名称取,
    不写死——2001 制度与 1999 证券口径的编码不同。上年栏留 0, 由调用方补。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 取数区间从年初起
    :return: 矩阵表, 列为项目/行次/本年实际/上年实际
    """
    end = date(year, month, calendar.monthrange(year, month)[1])
    start, opening_day = date(year, 1, 1), date(year - 1, 12, 31)
    # 科目编码随制度变(2001 制度 3131 本年利润 / 3141 利润分配; 证券 1999 是 3141 / 3151),
    # 一律按名称取, 不写死编码
    names = {a.name: a.code for a in ledger.coa(book, end)}
    retained = names.get('利润分配', '3141')
    current = names.get('本年利润', '3131')

    def tag_sum(tag):
        """取利润分配科目上带 `利润分配=<tag>` 标签的本年借方发生额。

        :param tag: `利润分配=` 标签值
        :return: 金额
        """
        total = Decimal('0.00')
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == retained and ('利润分配=%s' % tag) in (getattr(line, 'aux', ()) or ()):
                    total += line.amount
        return total

    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    value = {'net': net.get('净利润(本年累计)', Decimal('0.00')),
             'opening': (-(ledger.balance_of(current, opening_day)
                           + ledger.balance_of(retained, opening_day))) or Decimal('0.00')}
    for no, _label, kind in MINHANG_DIST_ROWS:
        if kind.startswith('tag:'):
            value[no] = tag_sum(kind[4:])
    value['distributable'] = (value['net'] + value['opening'] + value['4']
                              + value['5'] + value['6'])
    value['for_investors'] = value['distributable'] - sum((value[n] for n in MINHANG_DIST_DEDUCT),
                                                          Decimal('0.00'))
    value['closing'] = value['for_investors'] - sum((value[n] for n in MINHANG_DIST_AFTER),
                                                    Decimal('0.00'))
    out = []
    for no, label, kind in MINHANG_DIST_ROWS:
        if kind in ('distributable', 'for_investors', 'closing'):
            amount = value[kind]
        elif kind.startswith('tag:'):
            amount = value[no]
        else:
            amount = value[kind]
        out.append(((label, no), (label, no, money(amount), Decimal('0.00'))))
    return Matrix(title='利润分配表(会企02表附表) %d' % year,
                  columns=('项目', '行次', '本年实际', '上年实际'), rows=tuple(out))


# --- 会企 01 表附表 4: 应上交及应弥补款项表(民航 2003 年办法列为附表) -----------------------
# 这是**通用财政决算表**, 不是民航独创: 1986 年工业企业"会工01-1 表"一路沿革下来, 现行决算体系里
# 叫"应上交应弥补款项表"(财企07表); 财会〔2003〕18 号把它编成"会企01表附表4", 民航单位按年报送。
# 表样来自道客巴巴那份 2 页文档的首页截图(raw/payable_table_p1.png): 105 行、三组"项目/行次/金额"。
# 款项识别靠 `税种=<名>` 标签(挂在"应交税金/其他应交款"科目上): 应交=贷方发生额、已交=借方发生额、
# 年初/年末取余额。增值税"应交增值税"专栏(行 3–14)需要专栏数据, 本仓没建, 留 0。
PAYABLE_ROWS = {1: '一、增值税', 2: '（一）一般纳税人填报部分', 3: '1、应交增值税',
                4: '（1）年初未抵扣数（用“-”号表示）', 5: '（2）销项税额', 6: '出口退税',
                7: '进项税额转出', 8: '转出多交增值税', 9: '（3）进项税额', 10: '已交税金',
                11: '减免税款', 12: '出口抵减内销产品应纳税额', 13: '转出未交增值税',
                14: '（4）年末未交数（用“-”表示）', 15: '2、未交增值税',
                16: '年初未交数（多交数以“-”填列）', 17: '本年转入数（多交数以“-”填列）',
                18: '本年已交数', 19: '年末未交数（多交数以“-”填列）',
                20: '（二）小规模纳税人填报部分', 21: '年初未交数', 22: '本年应交数',
                23: '本年已交数', 24: '年末未交数',
                25: '二、消费税', 30: '三、营业税', 35: '四、资源税', 40: '五、城建税',
                45: '六、教育费附加', 50: '七、农牧业税', 55: '八、关税', 58: '九、企业所得税',
                63: '十、其他各税', 68: '十一、财政拨款', 69: '年初结余', 70: '本年拨入',
                71: '本年支出', 72: '本年节余', 73: '十二、储备粮油差价款：',
                79: '年初未补数', 80: '本年应补数', 81: '本年已补数', 82: '年末未补数',
                78: '十三、预算弥补亏损及补贴：', 83: '十四、国有资产收益：',
                88: '十五、基本养老保险：', 93: '十六、失业保险：', 98: '十七、基本医疗保险',
                103: '补充资料：', 104: '一、本年应交税金总额', 105: '二、本年实际上交税金总额'}
PAYABLE_DETAIL = ('年初未交数', '本年应交数', '本年已交数', '年末未交数')
# (行次, 税种标签) —— 每组四行: 年初未交/本年应交/本年已交/年末未交
PAYABLE_BLOCKS = ((25, '消费税'), (30, '营业税'), (35, '资源税'), (40, '城建税'),
                  (45, '教育费附加'), (50, '农牧业税'), (58, '企业所得税'), (63, '其他各税'),
                  (73, '储备粮油差价款'), (83, '国有资产收益'), (88, '基本养老保险'),
                  (93, '失业保险'), (98, '基本医疗保险'))


def payable_table(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """民航 会企 01 附表 4 应上交及应弥补款项表: 105 行、三栏并排。

    没打 `税种=` 标签的税款进不了本表(会和 0 混在一起), 这是覆盖度提示;
    增值税的"应交增值税"专栏行(3–14)要专栏数据, 本仓没有, 恒 0。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定截止日; 发生额取年初至该日
    :return: 矩阵表, 三组"项目/行次/金额"并排, 共 35 行
    """
    end = date(year, month, calendar.monthrange(year, month)[1])
    start, opening_day = date(year, 1, 1), date(year - 1, 12, 31)
    names = {a.name: a.code for a in ledger.coa(book, end)}
    tax_accounts = {names.get('应交税金'), names.get('应交税费'), names.get('其他应交款')} - {None}

    def tax_values(tax):
        """取某税种的(年初未交, 本年应交, 本年已交, 年末未交)。

        :param tax: `税种=` 标签值
        :return: (年初未交, 本年应交, 本年已交, 年末未交)
        """
        open_amt = due = paid = close_amt = Decimal('0.00')
        tag = '税种=%s' % tax
        for voucher in ledger.vouchers:
            for line in voucher.lines:
                if line.account not in tax_accounts or tag not in (getattr(line, 'aux', ()) or ()):
                    continue
                if voucher.date <= opening_day:
                    open_amt += line.amount
                if voucher.date <= end:
                    close_amt += line.amount
                if start <= voucher.date <= end and not voucher.doc_id.startswith(CLOSING_PREFIX):
                    if line.amount < 0:
                        due += -line.amount
                    else:
                        paid += line.amount
        return -open_amt, due, paid, -close_amt

    cells = {code: Decimal('0.00') for code in range(1, 106)}
    labels = dict(PAYABLE_ROWS)
    total_due = total_paid = Decimal('0.00')
    for base, tax in PAYABLE_BLOCKS:
        opened, due, paid, closed = tax_values(tax)
        for offset, amount in enumerate((opened, due, paid, closed), start=1):
            cells[base + offset] = amount
            labels[base + offset] = PAYABLE_DETAIL[offset - 1]
        total_due += due
        total_paid += paid
    for base, tax in ((16, '增值税'), (21, '增值税小规模')):
        opened, due, paid, closed = tax_values(tax)
        for offset, amount in enumerate((opened, due, paid, closed)):
            cells[base + offset] = amount
            labels[base + offset] = PAYABLE_DETAIL[offset]
        total_due += due
        total_paid += paid
    # 关税两行只记已交(进口/出口), 没有年初年末口径
    _, _, import_paid, _ = tax_values('关税进口')
    _, _, export_paid, _ = tax_values('关税出口')
    cells[56], labels[56] = import_paid, '本年已交进口关税'
    cells[57], labels[57] = export_paid, '本年已交出口关税'
    total_paid += import_paid + export_paid
    cells[104], cells[105] = total_due, total_paid

    rows = []
    for i in range(1, 36):
        values = []
        for code in (i, i + 35, i + 70):
            values += [labels.get(code, ''), str(code), money(cells[code])]
        rows.append(((values[0], ''), tuple(values)))
    return Matrix(title='应上交及应弥补款项表(会企01附表4) %d' % year,
                  columns=('项目', '行次', '金额', '项目', '行次', '金额', '项目', '行次', '金额'),
                  rows=tuple(rows))

# --- 个体工商户 会个体 03 表: 留存利润表(1997) ------------------------------------------------
# 本年应税所得取利润口径(311 已由月结归集); 个人所得税、转入逾期亏损没有对应科目, 由调用方补。
# 年末留存利润 = 年初留存利润 + 本年应税所得 − 个人所得税 − 税后列支费用 − 转入逾期亏损。
def geti_retained_profit(book: Book, ledger: Ledger, year: int, month: int = 12) -> Matrix:
    """会个体 03 表 留存利润表: 六行, 年末余额应与 312 留存利润科目一致。

    个人所得税与转入逾期亏损没有对应科目, 恒 0, 由调用方补。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年度
    :param month: 月份, 决定年末日; 取数区间从年初起
    :return: 矩阵表, 列为项目/行次/本年数/上年数, 上年栏为 0
    """
    import calendar as _cal

    end = date(year, month, _cal.monthrange(year, month)[1])
    start, opening_day = date(year, 1, 1), date(year - 1, 12, 31)
    names = {a.name: a.code for a in ledger.coa(book, end)}
    retained = names.get('留存利润', '312')
    after_tax = names.get('税后列支费用')
    net = {t.label: t.amount for t in income_statement(book, ledger, year, month).totals}
    taxable = net.get('净利润(本年累计)', Decimal('0.00'))
    after_tax_amount = Decimal('0.00')
    if after_tax:
        for voucher in ledger.vouchers:
            if not (start <= voucher.date <= end) or voucher.doc_id.startswith(CLOSING_PREFIX):
                continue
            for line in voucher.lines:
                if line.account == after_tax:
                    after_tax_amount += line.amount
    opening = -ledger.balance_of(retained, opening_day)
    closing = opening + taxable - after_tax_amount
    rows = (
        ('本年应税所得', '1', taxable),
        ('减：个人所得税', '2', Decimal('0.00')),
        ('税后列支费用', '3', after_tax_amount),
        ('转入逾期亏损', '4', Decimal('0.00')),
        ('加：年初留存利润', '5', opening),
        ('年末留存利润', '6', closing),
    )
    out = [((label, no), (label, no, money(amount), Decimal('0.00')))
           for label, no, amount in rows]
    return Matrix(title='留存利润表(会个体03表) %d' % year,
                  columns=('项目', '行次', '本年数', '上年数'), rows=tuple(out))
