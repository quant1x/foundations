# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""主体画像: 法律形式 / 行业 / 规模 / 增值税身份, 全部按生效区间解析。

规模划型按《中小企业划型标准规定》(工信部联企业〔2011〕300 号): 中型、小型、微型;
中型上限之上即大型。个体工商户不在企业划型内, 参照执行, 但会计与税务口径单独一套。

准则适用是**路径依赖**的, 不能只看当期规模:
- 执行小企业会计准则的企业, 因规模或性质变化成为大中型/金融企业, 从**次年 1 月 1 日**
  起转执行企业会计准则 (财会〔2011〕17 号 第三条);
- 已执行企业会计准则的, 即使规模回落也不得转回小企业会计准则 (同条第四款);
- 股票/债券公开交易、金融机构、企业集团内母子公司, 直接适用企业会计准则。

收购来的主体不是从零开始: 它的第一段画像就是被收购时的形态 (例如大型银行), 后续仍按
同一套规则演化。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple

from mpr.yaml import loads

from .asof import ContractError, Span, parse_span
from .documents import money
from .taxonomy import require as require_term
from .taxonomy import valid_at

PROFILES_PATH = Path(__file__).parent / 'data' / 'entity_profiles.yaml'

LEGAL_FORMS = ('individual_business', 'sole_proprietorship', 'partnership',
               'llc', 'jsc')
SCALES = ('micro', 'small', 'medium', 'large')
VAT_STATUS = ('small_scale', 'general')
FINANCIAL_INDUSTRIES = ('bank', 'securities', 'insurance')
INDUSTRIES = ('agriculture', 'industry', 'construction', 'wholesale', 'retail',
              'transport', 'warehouse', 'postal', 'accommodation', 'catering',
              'telecom', 'software', 'realestate', 'property', 'leasing', 'other',
              'bank', 'securities', 'insurance')


@dataclass(frozen=True)
class ProfileEra:
    """一段时期内主体的事实画像; 会计/税务口径由规则推导, 不在数据里写死。"""
    span: Span
    legal_form: str
    industry: str
    scale: str
    vat_status: str
    employees: int = 0
    revenue: Decimal = Decimal('0.00')
    assets: Decimal = Decimal('0.00')
    listed_public: bool = False     # 股票或债券在市场上公开交易
    in_group: bool = False          # 企业集团内的母公司或子公司
    note: str = ''                  # 口径说明(如演示账套的临时标记)


def _require(value: str, allowed, where: str) -> str:
    """校验取值: 必须落在允许集合里

    :param value: 取值
    :param allowed: 允许集合
    :param where: 出处, 用在报错信息里
    :return: 原取值
    :raises ContractError: 不在允许集合里
    """
    if value not in allowed:
        raise ContractError('%s: 取值 %s 不在 %s 内' % (where, value, allowed))
    return value


def load_profiles(path: Path = PROFILES_PATH) -> Dict[str, Tuple[ProfileEra, ...]]:
    """读画像: 把 `entity_profiles.yaml` 读成主体到画像序列的字典

    区间必须首尾相接且不重叠; 分类本身有时点, 法律形式与增值税身份要在区间起止日都成立。

    :param path: 画像文件路径
    :return: 主体到画像序列的字典
    :raises ContractError: 取值不合法 / 个体工商户规模非微型 / 分类在该日尚不存在 / 区间重叠或未封口 / 序列为空
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    out: Dict[str, Tuple[ProfileEra, ...]] = {}
    for i, item in enumerate(raw):
        entity = str(item['entity'])
        where = '%s[%d]' % (Path(path).name, i)
        eras: List[ProfileEra] = []
        for j, row in enumerate(item.get('eras') or ()):
            site = '%s.eras[%d]' % (where, j)
            era = ProfileEra(
                span=parse_span(row.get('effective'), site),
                legal_form=_require(str(row['legal_form']), LEGAL_FORMS, site),
                industry=_require(str(row['industry']), INDUSTRIES, site),
                scale=_require(str(row.get('scale', 'micro')), SCALES, site),
                vat_status=_require(str(row.get('vat_status', 'small_scale')),
                                    VAT_STATUS, site),
                employees=int(row.get('employees', 0)),
                revenue=money(row.get('revenue', 0)),
                assets=money(row.get('assets', 0)),
                listed_public=bool(row.get('listed_public', False)),
                in_group=bool(row.get('in_group', False)),
                note=str(row.get('note', '')))
            if era.legal_form == 'individual_business' and era.scale != 'micro':
                raise ContractError('%s: 个体工商户不参与企业划型, 规模只能是 micro' % site)
            # 分类本身有时点: 1994 年前没有小规模纳税人, 1987 年前没有个体工商户
            for kind, value in (('legal_form', era.legal_form), ('vat_status', era.vat_status)):
                require_term(kind, value, era.span.start)
                if era.span.end is not None:
                    require_term(kind, value, era.span.end)
            eras.append(era)
        if not eras:
            raise ContractError('%s: eras 为空' % where)
        eras.sort(key=lambda e: e.span.start)
        for left, right in zip(eras, eras[1:]):
            if left.span.end is None or right.span.start <= left.span.end:
                raise ContractError('%s: 画像区间重叠或未封口' % where)
        out[entity] = tuple(eras)
    return out


def era_of(eras: Tuple[ProfileEra, ...], day: date) -> ProfileEra:
    """取画像: 某日生效的画像段

    :param eras: 该主体的画像序列
    :param day: 判定日
    :return: 该日生效的画像段
    :raises ContractError: 命中数不是 1
    """
    hits = [era for era in eras if era.span.covers(day)]
    if len(hits) != 1:
        raise ContractError('主体画像在 %s 命中 %d 段(应为 1)' % (day, len(hits)))
    return hits[0]


def _family(era: ProfileEra) -> str:
    """定准则族: 当期事实指向哪一族准则, 不含年代版本

    :param era: 画像段
    :return: 准则族代号
    """
    if era.legal_form == 'individual_business':
        return 'individual_business'
    if era.industry in FINANCIAL_INDUSTRIES or era.listed_public or era.in_group:
        return 'cas'
    if era.scale in ('medium', 'large'):
        return 'cas'
    return 'small_enterprise'


def _regime_code(family: str, day: date) -> str:
    """落制度: 把准则族落到当日实际施行的制度上

    2013 年前没有小企业会计准则, 2007 年前没有 CAS。

    :param family: 准则族
    :param day: 判定日
    :return: 制度代号
    :raises ContractError: 个体工商户会计制度在该日尚未施行
    """
    if family == 'individual_business':
        if not valid_at('accounting_regime', 'individual_business', day):
            raise ContractError('个体工商户会计制度在 %s 尚未施行' % day)
        return 'individual_business'
    if family == 'cas':
        return 'cas' if valid_at('accounting_regime', 'cas', day) else 'enterprise_system'
    if valid_at('accounting_regime', 'small_enterprise', day):
        return 'small_enterprise'
    if valid_at('accounting_regime', 'small_enterprise_system', day):
        return 'small_enterprise_system'
    return 'enterprise_system'


def base_regime(era: ProfileEra, day: date) -> str:
    """取当期口径: 由当期事实直接决定的准则口径, 已按施行版本化, 不含路径规则

    :param era: 画像段
    :param day: 判定日
    :return: 制度代号
    """
    return _regime_code(_family(era), day)


def regime_at(eras: Tuple[ProfileEra, ...], day: date) -> str:
    """解析口径: 按路径规则解析某日适用的会计制度

    首段就满足 CAS 条件 (新设即大型 / 金融 / 上市, 或收购来的高起点主体) 则当期即 CAS; 中途因规模或性质变化达标则次年 1 月 1 日起转 CAS; 一旦 CAS, 后续规模回落也不退回小企业准则。

    :param eras: 该主体的画像序列
    :param day: 判定日
    :return: 制度代号
    :raises ContractError: 画像为空或该日无适用区间
    """
    if not eras:
        raise ContractError('主体画像为空')
    first = eras[0]
    current = None
    for era in eras:
        if era.span.start > day:
            break
        if _family(era) != 'cas':
            current = _regime_code(_family(era), day)
            continue
        if era is first or day >= date(era.span.start.year + 1, 1, 1):
            return _regime_code('cas', day)
        # 中途达标的当年仍按原口径, 次年 1 月 1 日才转
        return current or _regime_code('small_enterprise', day)
    if current is None:
        raise ContractError('主体画像在 %s 无适用区间' % day)
    return current


def vat_filing_period(era: ProfileEra) -> str:
    """取申报期限: 小规模原则上按季, 一般纳税人按月

    :param era: 画像段
    :return: `quarterly` 或 `monthly`
    """
    return 'quarterly' if era.vat_status == 'small_scale' else 'monthly'
