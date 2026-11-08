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

import yaml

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
        self.rates = rates

    @classmethod
    def load(cls, path: Path = FX_DIR / 'rates.yaml') -> FxBook:
        raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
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
        return sorted(set(self.rates) | {BASE})

    def quote(self, day: date, currency: str = BASE) -> FxRate:
        """报告日可用的即期报价(含辖区/机制/定盘时点)。

        折算取的是"报告日可用的"即期, 缓存主键应为 (jurisdiction, currency, date,
        mechanism, fixing_time) —— 只按币种+日期缓存, 换个辖区或机制会串价。
        """
        if currency == BASE:
            return FxRate(span=Span(date.min), rate=Decimal(1), source='本位币')
        rows = self.rates.get(currency)
        if not rows:
            raise ContractError('汇率表没有币种 %s' % currency)
        return resolve_dated(rows, day, '汇率:%s' % currency)

    def rate(self, day: date, currency: str = BASE) -> Decimal:
        """1 单位 currency 折多少人民币; 本位币恒为 1。"""
        return self.quote(day, currency).rate

    def official_rate(self, day: date, currency: str = BASE) -> Decimal:
        """法定折算只认 official 机制; market_proxy 只能作说明, 不能进账。"""
        quote = self.quote(day, currency)
        if quote.mechanism != 'official':
            raise ContractError('%s 在 %s 的报价机制为 %s, 不能用于法定折算'
                                % (currency, day, quote.mechanism))
        return quote.rate

    def convert(self, amount: Decimal, day: date, source: str, target: str = BASE) -> Decimal:
        """任意币种折算: 经人民币套算, 结果保留两位。"""
        if source == target:
            return money(amount)
        return money(amount * self.rate(day, source) / self.rate(day, target))

    def to_cny(self, amount: Decimal, day: date, currency: str = BASE) -> Decimal:
        return self.convert(amount, day, currency, BASE)


def revalue(book: Book, rules: RuleBook, ledger: Ledger, fx: FxBook,
            year: int, month: int, currency: str = BASE) -> Voucher | None:
    """期末按账套本位币重估外币货币性项目; 无头寸或差额为零则不生成凭证。"""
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
    """注册地表是唯一事实源; 只有 EUR 这类无单一注册地的币种在此补一条兜底源。"""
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
    """从 mopr 取定盘收盘价, 返回 **1 单位 currency = ? 单位 base**。

    `base` 是本位/列报货币, `jurisdiction` 是记账主体的注册地。源**由注册地唯一确定**
    (`spec/geo/jurisdictions.yaml` 的 `fx_source`), 而不是让 mopr 按币对猜: 同一对货币, 中国
    主体走人行、加纳主体走加纳银行, 得到的价与形成方式本就不同, 这种差异必须可解释。

    源确定后, 交叉汇率由该源自己套算: 本币锚 `CROSS_LOCAL`(如人行用 EUR/CNY 与 USD/CNY
    套 EUR/USD), 本币锚缺格才降美元锚 `CROSS_USD`。`formation` 原样带出, 它是审计口径 ——
    直接挂牌与套算出来的数值可能接近, 可信度不同。

    mopr 新接口口径为 `exchange_rate(base, quote)` = **1 base = ? quote**, 其 `base` 是
    表达式中等于 1 的一侧。本函数要「1 外币 = ? 本位币」, 故 `mopr.base=currency`、
    `mopr.quote=本位币`; 两套命名里的 base 不是同一个东西。

    注册地源在当前 mopr 里覆盖不到该币对时, 退到币种所属官方源, 并用
    `cross_jurisdiction=True` 留痕: 这笔价不来自记账主体所在辖区, 披露时要能看见。
    覆盖不到不等于当地没有官方价 —— 人行经 CFETS 公布 CNY/GHS 的中间价、参考汇率
    (11:00)与即期价(11:30), 只是 mopr 的 PBOC 源尚未接这一列; 补齐后会自动回到 PBOC,
    无需改调用方。
    数据断层 (`DataGapError`) 原样抛出, 不拿别的源或陈旧数据顶替。

    `value_date` 是实际取到价的那个定盘日(周末/节假日自然前溯), `publish_timestamp`
    是官方发布时间(源未给时为 0), 两者不混用。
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
        from mopr.base.timestamp import Timestamp
        from mopr.data.finance import exchange_rate
    except Exception as e:                        # mopr 未安装时不猜价
        raise ContractError('mopr 不可用: %s' % e) from None
    try:
        from mopr.data.contrib.forex.quote import (UnsupportedCurrencyError,
                                                   UnsupportedSourceError)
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
