# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""外币折算与期末重估。

账套有**记账本位币**(Entity.currency), 票据有**原币**; 两者不同才折算:
- 交易日: 原币 × 当日汇率(source→本位币) = 本位币金额;
- 期末: 外币货币性项目按期末汇率重估, 差额计入财务费用—汇兑差额;
- 重估只改本位币金额, 不改原币余额 —— 原币是事实, 本位币是折算结果。

汇率表以人民币为报价基准(1 单位外币 = ? CNY), 任意两币种按 CNY 套算。
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Dict, List

from mpr.yaml import loads

from .asof import ContractError, Span, parse_span, resolve_dated
from .contracts import Book
from .documents import money
from .jurisdiction import fx_source as jurisdiction_fx_source
from .jurisdiction import load_jurisdictions
from .ledger import Ledger, Line, Voucher
from .rules import RuleBook

FX_DIR = Path(__file__).parent / 'data' / 'fx'
BASE = 'CNY'


MECHANISMS = ('official', 'market_proxy')


@dataclass(frozen=True)
class FxRate:
    """一条即期报价。

    报价不是裸汇率: 谁发布的(辖区)、走哪种兑换机制、定盘时点, 决定它能不能用于期末折算。
    资本管制币种只能取报告日**法定机制**下可得的即期; 用平行市场价折账是审计红线。
    """
    span: Span
    rate: Decimal
    source: str
    jurisdiction: str = 'CN'
    mechanism: str = 'official'      # official(法定机制) / market_proxy(退而求其次, 须披露)
    fixing_time: str = ''            # 央行定盘时点, 如 '09:15'
    publish_date: str = ''           # 牌价所属定盘日(价与日绑定; mopr 返回的 value_date)
    formation: str = ''              # DIRECT / INVERSE / CROSS_LOCAL / CROSS_USD


class FxBook:
    def __init__(self, rates: Dict[str, List[FxRate]]):
        """构造: 记下币种到报价序列的字典

        :param rates: 币种到报价序列
        """
        self.rates = rates

    @classmethod
    def load(cls, path: Path = FX_DIR / 'rates.yaml') -> FxBook:
        """读汇率表: 兼容旧的单币种结构, 并校验报价机制

        :param path: 汇率表路径
        :return: 汇率册
        :raises ContractError: 机制不认识或汇率表为空
        """
        raw = loads(Path(path).read_text(encoding='utf-8')).value or {}
        table = raw.get('currencies') or {}
        if not table and raw.get('rates'):            # 兼容旧的单币种结构
            table = {raw.get('currency', 'USD'): raw['rates']}
        rates: Dict[str, List[FxRate]] = {}
        for code, items in table.items():
            rows = []
            for i, item in enumerate(items or []):
                quote = FxRate(span=parse_span(item.get('effective'),
                                               'fx:%s[%d]' % (code, i)),
                               rate=Decimal(str(item['rate'])),
                               source=str(item.get('source', '')),
                               jurisdiction=str(item.get('jurisdiction', 'CN')),
                               mechanism=str(item.get('mechanism', 'official')),
                               fixing_time=str(item.get('fixing_time', '')),
                               publish_date=str(item.get('publish_date', '')),
                               formation=str(item.get('formation', '')))
                if quote.mechanism not in MECHANISMS:
                    raise ContractError('fx:%s[%d] 机制 %s 不在 %s 内'
                                        % (code, i, quote.mechanism, MECHANISMS))
                rows.append(quote)
            if rows:
                rates[str(code)] = rows
        if not rates:
            raise ContractError('汇率表为空')
        return cls(rates)

    def currencies(self) -> List[str]:
        """列币种: 表里的币种加上本位币

        :return: 币种列表, 已排序
        """
        return sorted(set(self.rates) | {BASE})

    def quote(self, day: date, currency: str = BASE) -> FxRate:
        """取报价: 报告日可用的即期报价 (含辖区、机制、定盘时点)

        折算取的是「报告日可用的」即期, 缓存主键应为 (辖区, 币种, 日期, 机制, 定盘时点) —— 只按币种加日期缓存, 换个辖区或机制会串价。

        :param day: 报告日
        :param currency: 币种
        :return: 该日生效的报价
        :raises ContractError: 汇率表没有该币种, 或该日无有效报价
        """
        if currency == BASE:
            return FxRate(span=Span(date.min), rate=Decimal(1), source='本位币')
        rows = self.rates.get(currency)
        if not rows:
            raise ContractError('汇率表没有币种 %s' % currency)
        return resolve_dated(rows, day, '汇率:%s' % currency)

    def rate(self, day: date, currency: str = BASE) -> Decimal:
        """取汇率: 1 单位外币折多少人民币

        :param day: 取价日
        :param currency: 币种
        :return: 汇率; 本位币恒为 1
        """
        return self.quote(day, currency).rate

    def official_rate(self, day: date, currency: str = BASE) -> Decimal:
        """取法定汇率: 只认 `official` 机制

        :param day: 取价日
        :param currency: 币种
        :return: 汇率
        :raises ContractError: 报价机制不是 `official`, 或该日无有效报价
        """
        quote = self.quote(day, currency)
        if quote.mechanism != 'official':
            raise ContractError('%s 在 %s 的报价机制为 %s, 不能用于法定折算'
                                % (currency, day, quote.mechanism))
        return quote.rate

    def convert(self, amount: Decimal, day: date, source: str, target: str = BASE) -> Decimal:
        """折算: 任意币种之间经人民币套算, 结果保留两位

        :param amount: 金额
        :param day: 取价日
        :param source: 原币
        :param target: 目标币
        :return: 折算后的金额
        """
        if source == target:
            return money(amount)
        return money(amount * self.rate(day, source) / self.rate(day, target))

    def to_cny(self, amount: Decimal, day: date, currency: str = BASE) -> Decimal:
        """折人民币: 任意币种折成人民币

        :param amount: 金额
        :param day: 取价日
        :param currency: 币种
        :return: 人民币金额
        """
        return self.convert(amount, day, currency, BASE)


def revalue(book: Book, rules: RuleBook, ledger: Ledger, fx: FxBook,
            year: int, month: int, currency: str = BASE) -> Voucher | None:
    """期末重估: 按账套本位币重估外币货币性项目

    差额计入财务费用—汇兑差额; 只改本位币金额, 不改原币余额。无头寸或差额为零则不生成凭证。

    :param book: 账套
    :param rules: 规则集
    :param ledger: 账簿
    :param fx: 汇率册
    :param year: 年份
    :param month: 月份
    :param currency: 账套本位币
    :return: 重估凭证; 无头寸或差额为零时为 `None`
    """
    positions = getattr(ledger, 'fx_positions', {})
    if not positions:
        return None
    day = date(year, month, calendar.monthrange(year, month)[1])
    era = rules.of('fx_receipt').era(day)
    bank, expense = era.accounts['bank'], era.accounts['expense']

    total_diff = Decimal('0.00')
    lines: List[Line] = []
    for (account, source), (fx_amount, booked, since) in list(positions.items()):
        if since and day < since:
            continue                      # 头寸尚未形成, 不重估
        target = money(fx_amount * fx.rate(day, source) / fx.rate(day, currency))
        diff = target - booked
        if diff == 0:
            continue
        total_diff += diff
        lines.append(Line(bank if account == bank else account, diff, '汇兑差额'))
        positions[(account, source)] = (fx_amount, target, since)
    if not lines:
        return None
    lines.append(Line(expense, -total_diff, '汇兑差额'))
    voucher = Voucher(no='汇-%04d%02d' % (year, month), doc_id='FX-%04d%02d' % (year, month),
                      date=day, memo='期末汇兑差额调整', lines=tuple(lines),
                      source='企业会计准则第19号——外币折算')
    ledger.post(voucher)
    return voucher


def _currency_tables():
    """建映射: 由注册地表反查币种的官方源与所属注册地

    注册地表是唯一事实源, 只有 EUR 这类无单一注册地的币种在此补一条兜底源。

    :return: `(币种到源, 源到币种, 币种到注册地)`
    """
    jurisdictions, sources = {}, {}
    for item in load_jurisdictions():
        jurisdictions[item.currency] = item.code
        if item.fx_source:
            sources[item.currency] = item.fx_source
    sources.setdefault('EUR', 'ecb')
    return sources, {v: k for k, v in sources.items()}, jurisdictions


CURRENCY_SOURCES, SOURCE_CURRENCY, JURISDICTIONS = _currency_tables()


def quote_from_mopr(day: date, currency: str, base: str = 'CNY',
                    jurisdiction: str | None = None) -> dict:
    """取定盘价: 从 mopr 取收盘价, 返回 `1 单位 currency = ? 单位 base`

    `base` 是本位或列报货币, `jurisdiction` 是记账主体的注册地。源由注册地唯一确定 (见 `spec/geo/jurisdictions.yaml` 的 `fx_source`), 而不是让 mopr 按币对猜: 同一对货币, 中国主体走人行、加纳主体走加纳银行, 得到的价与形成方式本就不同, 这种差异必须可解释。

    :param day: 取价日
    :param currency: 外币
    :param base: 本位或列报货币
    :param jurisdiction: 记账主体的注册地; `None` 表示由 `base` 反查
    :return: 含汇率、形成方式、出处与是否跨辖区等字段的字典
    :raises ContractError: mopr 不可用 / 无法反查注册地 / 注册地未配置官方源 / 无可用汇率源
    """
    if currency == base:
        return {'rate': Decimal(1), 'base': base, 'foreign': currency,
                'symbol': '%s%s' % (currency, base), 'inverted': False,
                'formation': 'IDENTITY', 'pivot': '', 'legs': (),
                'publish_date': day.isoformat(), 'value_date': day.isoformat(),
                'source': '本位币', 'source_code': '', 'publisher': '',
                'book_jurisdiction': jurisdiction or JURISDICTIONS.get(base, ''),
                'source_jurisdiction': '', 'cross_jurisdiction': False,
                'jurisdiction': jurisdiction or JURISDICTIONS.get(base, ''),
                'mechanism': 'official', 'fixing_time': '', 'stale': False}

    try:
        from mopr.base.timestamp import Timestamp  # pyright: ignore[reportMissingImports]
        from mopr.data.finance import exchange_rate  # pyright: ignore[reportMissingImports]
    except Exception as e:                        # mopr 未安装时不猜价
        raise ContractError('mopr 不可用: %s' % e) from None
    try:
        from mopr.data.contrib.forex.quote import (  # pyright: ignore[reportMissingImports]
            UnsupportedCurrencyError,
            UnsupportedSourceError,
        )
    except ImportError:                           # 老版本没有细分异常, 退回基类
        UnsupportedCurrencyError = UnsupportedSourceError = ValueError

    book_jurisdiction = jurisdiction or JURISDICTIONS.get(base, '')
    if not book_jurisdiction:
        raise ContractError('本位币 %s 无法反查注册地, 请显式给出 jurisdiction' % base)
    try:
        book_source = jurisdiction_fx_source(book_jurisdiction)
    except ValueError as e:
        raise ContractError(str(e)) from None
    if not book_source:
        raise ContractError('注册地 %s 未配置官方汇率源' % book_jurisdiction)

    ts = Timestamp.from_datetime(datetime(day.year, day.month, day.day), 'Asia/Shanghai')
    # 先按注册地的官方源取价(含该源套算的交叉盘), 取不到才换源, 并标记跨辖区
    candidates = [book_source, CURRENCY_SOURCES.get(currency), CURRENCY_SOURCES.get(base)]
    quote, failure = None, None
    for source in dict.fromkeys(s for s in candidates if s):
        try:
            quote = exchange_rate(base=currency, quote=base, as_of=ts, source=source)
            break
        except (UnsupportedCurrencyError, UnsupportedSourceError) as e:
            failure = e
    if quote is None:
        if failure is not None:
            raise failure
        raise ContractError('无可用汇率源: %s/%s' % (base, currency))

    formation = getattr(quote.formation, 'name', str(quote.formation))
    rate = Decimal(str(quote.rate)).quantize(Decimal('0.000001'))
    source_currency = SOURCE_CURRENCY.get(quote.source, '')
    source_jurisdiction = JURISDICTIONS.get(source_currency, '')
    return {'rate': rate, 'base': base, 'foreign': currency,
            'symbol': '%s%s' % (currency, base),
            'inverted': formation == 'INVERSE',
            'formation': formation,
            'pivot': quote.pivot_currency or '',
            'legs': tuple(quote.source_legs or ()),
            'publish_date': quote.value_date.isoformat(),
            'value_date': quote.value_date.isoformat(),
            'source': quote.display_name or quote.publisher_name,
            'source_code': quote.source,
            'publisher': quote.publisher_name,
            'book_jurisdiction': book_jurisdiction,
            'source_jurisdiction': source_jurisdiction,
            'cross_jurisdiction': quote.source != book_source,
            'jurisdiction': source_jurisdiction,
            'mechanism': 'official',
            'fixing_time': '',
            'stale': bool(quote.is_stale)}
