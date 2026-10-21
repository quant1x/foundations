# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""台账: 凭证、期间与试算平衡。

三条约束落在这里:
- 凭证必须借贷平衡(借方合计 = 贷方合计), 不平不入账;
- 已结账期间不可再记账, 要改先反结账并留痕;
- 同一张票据只能入账一次(按 doc_id 索引)。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, Iterable, List, Sequence, Tuple

from .documents import money


def _add_months(day: date, months: int) -> date:
    """按日历加月(官方口径的"1 年"指 12 个月), 月末溢出时退到当月最后一天。"""
    year = day.year + (day.month - 1 + months) // 12
    month = (day.month - 1 + months) % 12 + 1
    for dd in (day.day, 30, 29, 28):
        try:
            return date(year, month, dd)
        except ValueError:
            continue
    raise ValueError(day)


def _parse_date(text: str) -> date:
    """把 `到期日=2027-06-30` 里的值转成日期; 解析不了就当作远期(不影响 1 年内那一段)。"""
    try:
        return date.fromisoformat(text)
    except ValueError:
        return date.max


class LedgerError(ValueError):
    """记账被拒绝: 不平、期间已锁、票据重复。"""


@dataclass(frozen=True)
class ExtensionAccount:
    """企业自设科目: 行业办法允许自行设置、但国家科目表不给编码的那一类。

    典型如施工的"拨付所属资金""内部往来": 2003 年办法写明可以设, 却不给码(办法第 3 条)。
    `parent` 是报表归并到的法定科目 —— 自设科目进不了报表行, 只能挂在一个法定科目下。
    """
    code: str
    name: str
    parent: str
    category: str = '资产'
    direction: str = '借'


@dataclass(frozen=True)
class Line:
    """一条分录。借方为正, 贷方为负 —— 一张凭证的金额合计必须为 0。"""
    account: str
    amount: Decimal
    sub: str = ''
    jurisdiction: str = ''    # 属地(申报机关/国库留痕)
    aux: tuple = ()           # 辅助核算, 如 ('研发费用',) 或 ('终止经营',)

    @property
    def debit(self) -> Decimal:
        return self.amount if self.amount > 0 else Decimal('0.00')

    @property
    def credit(self) -> Decimal:
        return -self.amount if self.amount < 0 else Decimal('0.00')


@dataclass(frozen=True)
class Voucher:
    no: str
    doc_id: str
    date: date
    memo: str
    lines: Tuple[Line, ...]
    source: str = ''
    maker: str = 'system'     # 制单
    checker: str = ''         # 审核人; 系统凭证为空

    @property
    def debit_total(self) -> Decimal:
        return sum((l.debit for l in self.lines), Decimal('0.00'))

    @property
    def credit_total(self) -> Decimal:
        return sum((l.credit for l in self.lines), Decimal('0.00'))

    @property
    def balanced(self) -> bool:
        return self.debit_total == self.credit_total

    @property
    def period(self) -> Tuple[int, int]:
        return (self.date.year, self.date.month)


class Ledger:
    def __init__(self):
        self.vouchers: List[Voucher] = []
        self.closed: set[Tuple[int, int]] = set()
        self._posted_docs: Dict[str, str] = {}
        self.fx_positions: Dict[tuple, tuple] = {}   # (科目, 币种) -> (原币, 本位币, 起始日)
        self.version = 0          # 持久化版本号, 仅由 Store 维护; 用于并发写入检测
        self.currency = 'CNY'     # 记账本位币; 由建账方按主体设置
        self.org = ''             # 所属会计主体; 由建账方设置
        self.management_currency = ''   # 内部报表币种; 空表示同账簿币种
        self.profile_eras = ()          # 主体画像; 决定按哪套准则记账
        self.listed = False             # 是否上市公司; 决定报表格式适用范围
        self.listing = 'non_listed'     # listed_abroad / listed_domestic / non_listed
        self.adoption = ''              # a1 / a2 / partial; 决定 2019 格式附件
        self.industry = ''              # 分行业制度的行业口径(如 工业); 空表示不限
        self.foreign_invested = False   # 外商投资企业: 行业科目 + 三金增设科目
        self.extensions: Dict[str, ExtensionAccount] = {}   # 企业自设科目

    # --- 期间 ---------------------------------------------------------------
    def accounting_regime(self, day: date) -> str:
        """该日按哪套准则记账; 未挂主体画像时保持企业会计准则。"""
        if not self.profile_eras:
            return 'cas'
        from .profile import regime_at
        return regime_at(self.profile_eras, day)

    def coa(self, book, day: date):
        """本账套在该日适用的科目表(按准则口径取)。

        分行业制度按账套登记的行业取; 外商投资企业**不另立行业科目表**(制度第 70 条:
        参照行业设置), 只在行业科目上叠加"三金"增设科目。
        账套自设科目接在末尾, 制度切换时原样结转。
        """
        accounts = book.coa(day, self.accounting_regime(day),
                            industry=getattr(self, 'industry', ''))
        if getattr(self, 'foreign_invested', False):
            accounts = list(accounts) + [a for a in book.overlays.get('foreign_invested', ())
                                         if a.span.covers(day)]
        if self.extensions:
            from .contracts import Account
            span = book.regime(day, getattr(self, 'industry', '')).span
            accounts = list(accounts) + [
                Account(code=e.code, name=e.name, category=e.category,
                        direction=e.direction, source='企业自设', span=span)
                for e in self.extensions.values()]
        return accounts

    def extend(self, code: str, name: str, parent: str,
               category: str = '资产', direction: str = '借') -> None:
        """登记一个企业自设科目: 报表归并到 parent, 换制度时不参与重分类。"""
        self.extensions[code] = ExtensionAccount(code=code, name=name, parent=parent,
                                                 category=category, direction=direction)

    def is_closed(self, year: int, month: int) -> bool:
        return (year, month) in self.closed

    def close_period(self, year: int, month: int) -> None:
        self.closed.add((year, month))

    def reopen_period(self, year: int, month: int) -> None:
        """反结账: 允许改账, 但调用方必须留下轨迹(审计要求)。"""
        self.closed.discard((year, month))

    # --- 记账 ---------------------------------------------------------------
    def post(self, voucher: Voucher) -> None:
        if voucher.doc_id in self._posted_docs:
            raise LedgerError('票据 %s 已入账, 凭证 %s' % (voucher.doc_id, self._posted_docs[voucher.doc_id]))
        if not voucher.balanced:
            raise LedgerError('凭证 %s 借贷不平: 借 %s / 贷 %s'
                              % (voucher.no, voucher.debit_total, voucher.credit_total))
        if self.is_closed(*voucher.period):
            raise LedgerError('期间 %s 已结账, 拒绝记账' % (voucher.period,))
        self.vouchers.append(voucher)
        self._posted_docs[voucher.doc_id] = voucher.no

    def submitted(self, doc_id: str) -> bool:
        return doc_id in self._posted_docs

    # --- 反结账与重放 -------------------------------------------------------
    def truncate(self, since: date) -> int:
        """删除 since 及之后的全部凭证(反结账/重放的物理动作), 返回删除条数。"""
        keep = [v for v in self.vouchers if v.date < since]
        removed = len(self.vouchers) - len(keep)
        self.vouchers = keep
        self._posted_docs = {v.doc_id: v.no for v in keep}
        self.closed = {p for p in self.closed if date(p[0], p[1], 1) < since}
        return removed

    def record_fx(self, account: str, currency: str, fx_amount: Decimal,
                  cny_amount: Decimal, day: 'date' = None) -> None:
        key = (account, currency)
        old_fx, old_cny, since = self.fx_positions.get(
            key, (Decimal('0.00'), Decimal('0.00'), day))
        self.fx_positions[key] = (old_fx + fx_amount, old_cny + cny_amount, since)

    def forget(self, doc_id: str) -> None:
        """解除票据的入账登记(红字冲销后重用同号票据时使用), 不删除原凭证。"""
        self._posted_docs.pop(doc_id, None)

    def digest(self) -> tuple:
        """内容摘要: 日期/摘要/分录(含辅助核算与属地), 不含凭证号, 用于比对重放与存盘结果。"""
        return tuple(sorted(
            (v.date, v.memo, tuple(sorted((l.account, l.sub, l.jurisdiction, l.aux,
                                           str(l.amount)) for l in v.lines)))
            for v in self.vouchers))

    # --- 查询 ---------------------------------------------------------------
    def trial_balance(self, as_of: date | None = None) -> Dict[Tuple[str, str], Decimal]:
        """科目余额: 借余额为正, 贷余额为负。"""
        bal: Dict[Tuple[str, str], Decimal] = {}
        for v in self.vouchers:
            if as_of is not None and v.date > as_of:
                continue
            for line in v.lines:
                key = (line.account, line.sub)
                bal[key] = bal.get(key, Decimal('0.00')) + line.amount
        return bal

    def balance_of(self, account: str, as_of: date | None = None) -> Decimal:
        return sum((v for (code, _), v in self.trial_balance(as_of).items() if code == account),
                   Decimal('0.00'))

    def balance_by(self, account: str, dim, as_of: date | None = None, since: date | None = None):
        """按辅助核算维度汇总某科目余额。

        `dim` 传一个维度名返回 `{值: 金额}`(如 `航线` → `{'国内': …}`);
        传多个维度名返回 `{(值1, 值2): 金额}`, 键的顺序与传入顺序一致(如 `('航线', '机型')`)。
        分录没有该维度标签的不计入——不做"未分类"兜底, 否则看不出明细覆盖得全不全。
        """
        dims = (dim,) if isinstance(dim, str) else tuple(dim)
        out = {}
        for voucher in self.vouchers:
            if as_of is not None and voucher.date > as_of:
                continue
            if since is not None and voucher.date < since:
                continue
            for line in voucher.lines:
                if line.account != account:
                    continue
                found = {}
                for tag in line.aux:
                    key, sep, value = str(tag).partition('=')
                    if sep and key in dims:
                        found[key] = value
                if len(found) < len(dims):
                    continue
                key = found[dims[0]] if len(dims) == 1 else tuple(found[d] for d in dims)
                out[key] = out.get(key, Decimal('0.00')) + line.amount
        return out

    def flow_by(self, account: str, dim: str, since: date, until: date) -> dict:
        """区间内某科目的发生额, 按 `键=值` 标签分组: {值: (借方发生额, 贷方发生额)}。

        `balance_by` 只给净额, 借款表要"本年借入多少、归还多少", 得看两侧发生额。
        """
        out = {}
        for voucher in self.vouchers:
            if voucher.date < since or voucher.date > until:
                continue
            for line in voucher.lines:
                if line.account != account:
                    continue
                for tag in line.aux:
                    key, sep, value = str(tag).partition('=')
                    if sep and key == dim:
                        debit, credit = out.get(value, (Decimal('0.00'), Decimal('0.00')))
                        if line.amount > 0:
                            debit += line.amount
                        else:
                            credit += -line.amount
                        out[value] = (debit, credit)
        return out

    def maturity_split(self, account: str, as_of: date,
                       dim: str = '到期日') -> Tuple[Decimal, Decimal]:
        """按到期日把科目余额拆成(1 年内到期, 超过 1 年)。

        没有标到期日的分录整体算 12 个月内——与制度正文"委托贷款应视同短期投资进行核算"一致,
        只有明确知道超过 12 个月的才转长期。到期日正好满 12 个月的算短期("1 年内含 1 年")。
        """
        current = long_term = Decimal('0.00')
        limit = _add_months(as_of, 12)      # 官方口径是 12 个月, 不是 365 天
        for voucher in self.vouchers:
            if voucher.date > as_of:
                continue
            for line in voucher.lines:
                if line.account != account:
                    continue
                due = ''
                for tag in line.aux:
                    key, sep, value = str(tag).partition('=')
                    if sep and key == dim:
                        due = value
                        break
                if due and _parse_date(due) > limit:
                    long_term += line.amount
                else:
                    current += line.amount
        return current, long_term

    def total(self, as_of: date | None = None) -> Tuple[Decimal, Decimal]:
        """全账借方与贷方合计, 用于 A4 平衡校验。"""
        bal = self.trial_balance(as_of)
        debit = sum((v for v in bal.values() if v > 0), Decimal('0.00'))
        credit = -sum((v for v in bal.values() if v < 0), Decimal('0.00'))
        return money(debit), money(credit)


def _sum(lines: Iterable[Line]) -> Decimal:
    return sum((l.amount for l in lines), Decimal('0.00'))


def assert_balanced(lines: Sequence[Line]) -> None:
    total = _sum(lines)
    if total != 0:
        raise LedgerError('分录金额合计应为 0, 实际 %s' % total)
