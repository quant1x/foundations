# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""现金流量表(直接法)。

按凭证逐笔判断现金收付的性质: 对手科目是固定资产/无形资产 → 投资活动;
是实收资本/借款 → 筹资活动; 其余 → 经营活动。

不靠科目名猜, 靠 COA 里的类别 + 明确的投资/筹资科目集合 —— 猜错一次, 表就错了。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Dict

from mpr.yaml import loads

from .contracts import Book
from .documents import money
from .ledger import Ledger

CASH = {'1001', '1002', '1009'}
LINES_PATH = Path(__file__).parent / 'spec' / 'report' / 'cashflow_lines.yaml'


@lru_cache(maxsize=4)
def load_lines(path: Path = LINES_PATH) -> dict:
    """读明细行规则: 取 `cashflow_lines.yaml` 的类别到规则列表

    :param path: 规则文件路径
    :return: 类别到规则列表的字典
    """
    return loads(Path(path).read_text(encoding='utf-8')).value or {}
INVESTING = {'1501', '1601', '1604', '1606', '1701', '1801', '1901',
             '1502', '1602', '1702'}          # 含累计折旧/摊销(处置时随资产冲销)
FINANCING = {'2501', '2001', '4001', '3101', '4104', '3141'}   # 借款、实收资本、利润分配


@dataclass(frozen=True)
class CashOffset:
    """一笔被抵消的集团内部收付。

    金额是**原币**折算到列报币种的结果: 同一笔收付只有一个原币金额, 两侧抵消的也是同一个
    数, 不因两个主体本位币不同而各折各的。
    """
    id: str
    payer: str
    payee: str
    payer_category: str
    payee_category: str
    amount: Decimal


@dataclass(frozen=True)
class CashFlow:
    operating: Decimal
    investing: Decimal
    financing: Decimal
    opening_cash: Decimal
    closing_cash: Decimal
    fx_effect: Decimal = Decimal('0.00')   # 汇率变动对现金及现金等价物的影响
    rate_policy: str = ''    # 流量折算政策: period_average / txn_date_spot, 须披露
    offsets: tuple = ()      # 合并口径下的内部收付抵消明细; 单体现金流量表为空
    lines: tuple = ()        # 明细行: ((label, amount), ...), 按现金流量表顺序

    @property
    def net(self) -> Decimal:
        """算三类净额: 经营、投资、筹资之和

        :return: 三类活动净额
        """
        return money(self.operating + self.investing + self.financing)

    @property
    def change(self) -> Decimal:
        """算净增加额: 三类净额再加汇率影响

        :return: 现金及现金等价物净增加额
        """
        return money(self.net + self.fx_effect)


def _line_of(voucher, direction: str, category: str) -> str:
    """定明细行: 按对手科目匹配规则表里的行名

    :param voucher: 凭证
    :param direction: 方向, 取 `in` 或 `out`
    :param category: 活动类别
    :return: 命中的行名; 一条规则都没命中时落到该类别的「其他」行
    """
    counterpart = {line.account for line in voucher.lines if line.account not in CASH}
    for rule in load_lines().get(category, ()):
        if rule.get('direction') != direction:
            continue
        accounts = {str(a) for a in rule.get('accounts') or ()}
        if not accounts or counterpart & accounts:
            return str(rule['label'])
    return '收到其他与经营活动有关的现金' if direction == 'in'         else '支付其他与经营活动有关的现金'


def classify(voucher) -> str:
    """判类别: 按对手科目判断一张凭证属于经营、投资还是筹资

    :param voucher: 凭证
    :return: `operating` / `investing` / `financing` 之一
    """
    codes = {l.account for l in voucher.lines if l.account not in CASH}
    if codes & INVESTING:
        return 'investing'
    if codes & FINANCING:
        return 'financing'
    return 'operating'


RATE_POLICIES = ('period_average', 'txn_date_spot')
RATE_POLICY_LABELS = {'period_average': '期间平均汇率(近似)',
                      'txn_date_spot': '交易发生日即期汇率'}


def build(book: Book, ledger: Ledger, year: int | None = None, rate=None,
          period=None) -> CashFlow:
    """归集现金流量: 按凭证逐笔归集现金收付

    期间由 `period` 决定 (月 / 季 / 半年 / 年 / 自定义), 不给时按 `year` 取整年; 期初余额取期间起始日前一日, 期末余额取期间结束日。不给 `rate` 时金额就是账簿本位币原值 —— 合并与抵消都在这个口径上做, 折算只发生在出表那一步。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份; `period` 给了可为 `None`
    :param rate: 日期到汇率的函数; 给了才逐笔按发生日即期折算
    :param period: 期间
    :return: 现金流量表
    :raises ValueError: 期间与年份都没给
    """
    if period is None:
        if year is None:  # 期间与年份至少给一个
            raise ValueError('未给期间时必须给年份')
        start, end = date(year, 1, 1), date(year, 12, 31)
    else:
        start, end = period.start, period.end
    buckets: Dict[str, Decimal] = {'operating': Decimal('0.00'),
                                   'investing': Decimal('0.00'),
                                   'financing': Decimal('0.00')}
    details: Dict[str, Decimal] = {}
    for v in ledger.vouchers:
        if not (start <= v.date <= end) or v.doc_id.startswith(('CLOSE-', 'YEAR-', 'MIGRATE-')):
            continue
        cash = sum((l.amount for l in v.lines if l.account in CASH), Decimal('0.00'))
        if cash == 0:
            continue
        amount = money(cash * rate(v.date)) if rate else cash
        category = classify(v)
        buckets[category] += amount
        label = _line_of(v, 'in' if cash > 0 else 'out', category)
        details[label] = details.get(label, Decimal('0.00')) + amount

    opening = sum((ledger.balance_of(code, start - timedelta(days=1)) for code in CASH),
                  Decimal('0.00'))
    closing = sum((ledger.balance_of(code, end) for code in CASH), Decimal('0.00'))
    ordered = []
    for category in ('operating', 'investing', 'financing'):
        for rule in load_lines().get(category, ()):
            label = str(rule['label'])
            if details.get(label):
                ordered.append((label, money(details[label])))
    return CashFlow(operating=money(buckets['operating']),
                    investing=money(buckets['investing']),
                    financing=money(buckets['financing']),
                    opening_cash=money(opening), closing_cash=money(closing),
                    lines=tuple(ordered))


def render(flow: CashFlow) -> str:
    """渲染: Markdown 表格, 末尾附流量折算政策

    :param flow: 现金流量表
    :return: 表格文本
    """
    rows = [('#', '项目', '金额')]
    rows += [('', label, amount) for label, amount in flow.lines]
    rows += [('一', '经营活动产生的现金流量净额', flow.operating),
            ('二', '投资活动产生的现金流量净额', flow.investing),
            ('三', '筹资活动产生的现金流量净额', flow.financing),
            ('四', '现金及现金等价物净增加额', flow.change),
            ('五', '汇率变动对现金及现金等价物的影响', flow.fx_effect),
            ('六', '期初现金及现金等价物余额', flow.opening_cash),
            ('七', '期末现金及现金等价物余额', flow.closing_cash)]
    body = ['| %s | %s | %s |' % (a, b, c) for a, b, c in rows]
    text = '\n'.join([body[0], '| --- | --- | --- |'] + body[1:])
    if flow.rate_policy:
        text += '\n\n> 流量折算: %s' % RATE_POLICY_LABELS[flow.rate_policy]
    return text


def main() -> int:
    """跑一遍: 打印 2019 与 2026 年的现金流量表

    :return: 退出码
    """
    from .documents import load_documents
    from .flows import load_flows
    from .fx import FxBook
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities
    from .rules import RuleBook

    book, rules, fx = Book.load(), RuleBook.load(), FxBook.load()
    ledgers = build_ledgers(book, rules, load_documents(FIXTURE), load_flows(),
                            load_entities(), fx=fx)
    ledger = ledgers['SH-01']
    for year in (2019, 2026):
        print('现金流量表 %d' % year)
        print(render(build(book, ledger, year)))
        print()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
