# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""HTTP 接口层: 只做参数解析与渲染, 不重算任何数字。

- 读接口直接调用 `reports` / `filing` / `cashflow`, 与 CLI 是同一套函数 —— 不存在第二套口径;
- 写接口(录票)走同一条导入管线, 被拒的票返回拒绝原因, 不静默丢弃;
- 默认只监听 127.0.0.1, 不做对外暴露; 写操作要求 `X-Actor`, 角色按权限矩阵校验。
"""

from __future__ import annotations

import argparse
import json
import threading
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Sequence
from urllib.parse import parse_qs, unquote, urlparse

from . import statements
from .asof import ContractError, parse_period
from .audit_log import PermissionError_, require
from .auth import Auth, AuthError, User
from .cashflow import RATE_POLICIES
from .contracts import Book
from .documents import Document, document_from, load_documents
from .filing import of as vat_period
from .filing import span as vat_span
from .filing import vat_lines
from .flows import load_flows
from .fx import FxBook
from .importer import FIXTURE, Importer
from .ledger import Ledger, Voucher
from .multi import Entity, build_ledgers, load_entities
from .reports import Report
from .rules import RuleBook
from .store import Store, StoreConflict

JSON = 'application/json; charset=utf-8'


class ApiError(Exception):
    """带状态码的接口错误。"""

    def __init__(self, status: int, message: str):
        """构造: 记下状态码与消息

        :param status: HTTP 状态码
        :param message: 错误消息
        """
        super().__init__(message)
        self.status = status
        self.message = message


def _param(query: dict, name: str, default: str | None = None) -> str:
    """取查询参数: 缺省时用兜底值, 兜底为 `None` 即报错

    :param query: 解析后的查询串
    :param name: 参数名
    :param default: 兜底值
    :return: 参数值
    :raises ApiError: 缺参数且没给兜底值
    """
    values = query.get(name) or []
    if values:
        return values[0]
    if default is None:
        raise ApiError(400, '缺少参数 %s' % name)
    return default


def _optional(query: dict, name: str) -> str | None:
    """取可选参数: 没有时给 `None`

    :param query: 解析后的查询串
    :param name: 参数名
    :return: 参数值或 `None`
    """
    values = query.get(name) or []
    return values[0] if values else None


def _rate_policy(query: dict) -> str:
    """流量折算政策: 默认期间平均, 也可显式指定交易发生日即期(大额离散项目)

    :param query: 解析后的查询串
    :return: 折算政策
    :raises ApiError: 取值不在允许范围内
    """
    raw = _optional(query, 'rate_policy') or 'period_average'
    if raw not in RATE_POLICIES:
        raise ApiError(400, 'rate_policy 取值 %s 不在 %s 内' % (raw, RATE_POLICIES))
    return raw


def _period_arg(query: dict):
    """报告期间: `2026` / `2026Q2` / `2026H1` / `2026-08` / `起..止`; 缺省按 year 加 month

    :param query: 解析后的查询串
    :return: 期间; 没传时为 `None`
    :raises ApiError: 期间文本无法识别
    """
    raw = _optional(query, 'period')
    if not raw:
        return None
    try:
        return parse_period(raw)
    except ContractError as e:
        raise ApiError(400, str(e)) from None


def _day(query: dict, name: str = 'as_of') -> date:
    """取日期参数: 缺省为今天

    :param query: 解析后的查询串
    :param name: 参数名
    :return: 日期
    :raises ApiError: 不是合法日期
    """
    raw = _param(query, name, date.today().isoformat())
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ApiError(400, '%s 不是合法日期: %s' % (name, raw)) from None


def _period(query: dict) -> tuple[int, int]:
    """取年月: 缺省为当月

    :param query: 解析后的查询串
    :return: `(年, 月)`
    :raises ApiError: 年月不合法
    """
    today = date.today()
    try:
        year = int(_param(query, 'year', str(today.year)))
        month = int(_param(query, 'month', str(today.month)))
        date(year, month, 1)
    except ValueError:
        raise ApiError(400, 'year/month 不是合法期间') from None
    return year, month


def _rows(rows) -> List[dict]:
    """转表格行: 报表行转成可序列化的结构

    :param rows: 报表行
    :return: 行字典列表
    """
    return [{'label': r.label, 'amount': str(r.amount)} for r in rows]


def _report(report: Report) -> dict:
    """转报表: 章节、行与合计一起转成可序列化的结构

    :param report: 报表
    :return: 报表字典
    """
    return {'title': report.title,
            'sections': [{'name': name, 'rows': _rows(rows)}
                         for name, rows in report.sections],
            'totals': _rows(report.totals)}


def _voucher(voucher: Voucher) -> dict:
    """转凭证: 只暴露凭证号、日期、摘要与分录

    :param voucher: 凭证
    :return: 凭证字典
    """
    return {'no': voucher.no, 'date': voucher.date.isoformat(), 'memo': voucher.memo,
            'lines': [{'account': l.account, 'sub': l.sub, 'amount': str(l.amount)}
                      for l in voucher.lines]}


def _document(doc: Document) -> dict:
    """转票据: 只暴露接口需要的字段

    :param doc: 票据
    :return: 票据字典
    """
    return {'id': doc.id, 'kind': doc.kind, 'issued': doc.issued.isoformat(),
            'amount': str(doc.amount), 'rate': str(doc.rate), 'purpose': doc.purpose,
            'event': doc.event, 'entity': doc.entity, 'currency': doc.currency,
            'vendor': doc.vendor, 'contract': doc.contract, 'memo': doc.memo}


class Service:
    """把账套与契约包成一组可查询的服务对象; 写操作串行化。"""

    def __init__(self, book: Book, rules: RuleBook, fx, entities: Sequence[Entity],
                 ledgers: Dict[str, Ledger], docs: Dict[str, List[Document]],
                 flows=None, store: Store | None = None, auth: Auth | None = None):
        """构造: 收下账套、规则、账簿与票据, 写操作靠一把可重入锁串行化

        :param book: 账套
        :param rules: 规则集
        :param fx: 汇率册
        :param entities: 主体
        :param ledgers: 主体到账簿
        :param docs: 主体到票据
        :param flows: `(合同列表, 付款列表)`
        :param store: 持久化; `None` 表示纯内存
        :param auth: 认证; `None` 表示本机无鉴权模式
        """
        self.book, self.rules, self.fx = book, rules, fx
        self.entities = {e.id: e for e in entities}
        self.ledgers = dict(ledgers)
        self.docs = {k: list(v) for k, v in docs.items()}
        self.flows = flows if flows else ([], [])
        self.store = store
        self.auth = auth               # None 表示未配置用户表, 退回本机无鉴权模式
        self.lock = threading.RLock()
        from .lifecycle import load_lifecycles
        self.lifecycles = load_lifecycles()

    # --- 装载 ---------------------------------------------------------------
    @classmethod
    def load(cls, db: str | None = None) -> Service:
        """装载服务: 有库就从库读, 没库就按示例批次建账并落库

        :param db: 库文件路径; `None` 表示纯内存
        :return: 服务对象
        """
        book, rules, fx = Book.load(), RuleBook.load(), FxBook.load()
        flows = load_flows()
        store = Store(db) if db else None
        entities = (store.load_entities() if store else []) or load_entities()

        if store and store.has_data():
            ledgers = {e.id: store.load_ledger(e.id) for e in entities}
            docs = {e.id: store.load_documents(e.id) for e in entities}
        else:
            fixture = load_documents(FIXTURE)
            ledgers = build_ledgers(book, rules, fixture, flows, entities, fx=fx)
            # 按票号去重: 同一张票的重复扫描件只保留一份, 与库里的主键口径一致
            docs = {e.id: list({d.id: d for d in fixture if d.entity == e.id}.values())
                    for e in entities}
            if store:
                store.save_entities(entities)
                for entity in entities:
                    store.save_import(entity.id, ledgers[entity.id], docs[entity.id])
        return cls(book, rules, fx, entities, ledgers, docs, flows, store)

    def close(self) -> None:
        """关库: 有持久化时断开连接
        """
        if self.store:
            self.store.close()

    # --- 身份与范围 ---------------------------------------------------------
    def _user(self, headers) -> User | None:
        """认身份: 未配置用户表时返回 `None`, 表示本机无鉴权

        :param headers: 请求头
        :return: 命中的用户
        :raises ApiError: token 无效
        """
        if self.auth is None:
            return None
        try:
            return self.auth.authenticate(headers)
        except AuthError as e:
            raise ApiError(e.status, e.message) from None

    def _authorize(self, entity_id: str, headers) -> User | None:
        """校验范围: 用户能否访问该主体

        :param entity_id: 主体代号
        :param headers: 请求头
        :return: 命中的用户; 无鉴权时为 `None`
        :raises ApiError: 越界访问
        """
        user = self._user(headers)
        if user is not None:
            try:
                Auth.scope(user, entity_id)
            except AuthError as e:
                raise ApiError(e.status, e.message) from None
        return user

    # --- 查询 ---------------------------------------------------------------
    def entity(self, entity_id: str) -> Entity:
        """取主体: 不存在时报 404

        :param entity_id: 主体代号
        :return: 主体
        :raises ApiError: 主体不存在
        """
        entity = self.entities.get(entity_id)
        if entity is None:
            raise ApiError(404, '主体 %s 不存在' % entity_id)
        return entity

    def health(self) -> dict:
        """健康检查: 主体清单、各主体凭证数与库路径

        :return: 健康信息
        """
        return {'ok': True,
                'entities': sorted(self.entities),
                'vouchers': {k: len(v.vouchers) for k, v in self.ledgers.items()},
                'store': str(self.store.path) if self.store else None}

    def entity_list(self, headers=None) -> dict:
        """列主体: 按身份过滤可访问范围

        :param headers: 请求头
        :return: 主体信息列表
        """
        visible = list(self.entities.values())
        user = self._user(headers)
        if user is not None and self.auth is not None:
            allowed = set(self.auth.allowed(user, [e.id for e in visible]))
            visible = [e for e in visible if e.id in allowed]
        return {'entities': [{'id': e.id, 'name': e.name, 'region': e.region,
                              'jurisdiction': e.jurisdiction,
                              'currency': e.currency,
                              'management_currency': e.management_currency,
                              'capital': str(e.capital),
                              'vouchers': len(self.ledgers[e.id].vouchers)}
                             for e in visible]}

    def _profile_era(self, era) -> dict:
        """转画像段: 区间与当期事实字段

        :param era: 画像段
        :return: 画像段字典
        """
        return {'effective': {'from': era.span.start.isoformat(),
                              'to': era.span.end.isoformat() if era.span.end else None},
                'legal_form': era.legal_form, 'industry': era.industry,
                'scale': era.scale, 'vat_status': era.vat_status,
                'employees': era.employees, 'revenue': str(era.revenue),
                'assets': str(era.assets), 'listed_public': era.listed_public,
                'in_group': era.in_group, 'note': era.note}

    def entity_profile(self, entity_id: str, query: dict) -> dict:
        """主体画像(只读): 当日事实、准则口径与申报期限

        :param entity_id: 主体代号
        :param query: 查询参数
        :return: 画像信息
        :raises ApiError: 主体没有画像, 或该日无适用区间
        """
        from .asof import ContractError
        from .profile import era_of, load_profiles, regime_at, vat_filing_period

        eras = load_profiles().get(entity_id)
        if eras is None:
            raise ApiError(404, '主体 %s 没有画像' % entity_id)
        day = _day(query)
        try:
            era = era_of(eras, day)
            regime = regime_at(eras, day)
        except ContractError as e:
            raise ApiError(400, str(e)) from None
        return {'entity': entity_id, 'as_of': day.isoformat(),
                'accounting_regime': regime,
                'filing_period': vat_filing_period(era),
                'era': self._profile_era(era),
                'eras': [self._profile_era(e) for e in eras]}

    def entity_lifecycle(self, entity_id: str, query: dict) -> dict:
        """生命周期(只读): 状态区间、当日状态、能否记账与终期

        :param entity_id: 主体代号
        :param query: 查询参数
        :return: 生命周期信息
        :raises ApiError: 主体没有生命周期记录, 或该日无适用区间
        """
        from .asof import ContractError
        from .lifecycle import (cessation_day, final_period, load_lifecycles,
                                postable, state_at)

        eras = load_lifecycles().get(entity_id)
        if eras is None:
            raise ApiError(404, '主体 %s 没有生命周期记录' % entity_id)
        day = _day(query)
        try:
            state = state_at(eras, day)
            can_post = postable(eras, day)
        except ContractError as e:
            raise ApiError(400, str(e)) from None
        stop = cessation_day(eras)
        span = final_period(eras)
        return {'entity': entity_id, 'as_of': day.isoformat(),
                'state': state.state, 'region': state.region,
                'successor': state.successor, 'postable': can_post,
                'cessation_day': stop.isoformat() if stop else None,
                'final_period': ({'from': span.start.isoformat(),
                                  'to': span.end.isoformat() if span.end else None}
                                 if span else None),
                'eras': [{'effective': {'from': e.span.start.isoformat(),
                                        'to': e.span.end.isoformat() if e.span.end else None},
                          'state': e.state, 'region': e.region,
                          'successor': e.successor, 'evidence': e.evidence}
                         for e in eras]}

    def taxonomy_terms(self, query: dict) -> dict:
        """分类词表(只读): 某日存在的取值; 不传 `kind` 则返回全部四类

        :param query: 查询参数
        :return: 词表取值
        :raises ApiError: 词表种类不认识
        """
        from .taxonomy import KINDS, terms_at

        day = _day(query)
        kind = _optional(query, 'kind')
        if kind is not None and kind not in KINDS:
            raise ApiError(400, '未知词表种类 %s, 可选 %s' % (kind, ', '.join(KINDS)))
        kinds = (kind,) if kind else KINDS
        return {'as_of': day.isoformat(),
                'kinds': {name: [{'value': t.value, 'label': t.label,
                                  'effective': {'from': t.span.start.isoformat(),
                                                'to': t.span.end.isoformat() if t.span.end else None},
                                  'note': t.note, 'source': t.source}
                                 for t in terms_at(name, day)]
                          for name in kinds}}

    def view(self, entity_id: str, resource: str, query: dict, headers=None) -> dict:
        """查询单主体资源: 报表、试算平衡、申报表与票据

        :param entity_id: 主体代号
        :param resource: 资源名
        :param query: 查询参数
        :param headers: 请求头
        :return: 资源内容
        :raises ApiError: 越界访问 / 主体不存在 / 未知资源 / 没有申报数据
        """
        self._authorize(entity_id, headers)
        self.entity(entity_id)
        ledger = self.ledgers[entity_id]
        if resource == 'profile':
            return self.entity_profile(entity_id, query)
        if resource == 'lifecycle':
            return self.entity_lifecycle(entity_id, query)
        currency = _optional(query, 'currency')
        if resource == 'balance-sheet':
            return _report(statements.balance_sheet(self.book, ledger, _day(query),
                                                    currency, self.fx))
        if resource == 'income-statement':
            year, month = _period(query)
            return _report(statements.income_statement(self.book, ledger, year, month,
                                                       currency, self.fx,
                                                       period=_period_arg(query)))
        if resource == 'trial-balance':
            day = _day(query)
            return {'as_of': day.isoformat(),
                    'rows': [{'account': code, 'sub': sub, 'amount': str(amount)}
                             for (code, sub), amount in sorted(ledger.trial_balance(day).items())]}
        if resource == 'vat-return':
            span = _period_arg(query)
            if span is None:
                year, month = _period(query)
                period, label = vat_period(ledger, year, month), '%d-%02d' % (year, month)
            else:
                first = min((v.date for v in ledger.vouchers), default=None)
                period = (None if first is not None and span.end < first
                          else vat_span(ledger, span.start, span.end))
                label = str(span)
            if period is None:
                raise ApiError(404, '%s 没有增值税申报数据' % label)
            return {'period': label,
                    'lines': {k: str(v) for k, v in vat_lines(ledger, period).items()}}
        if resource == 'cashflow':
            year, _ = _period(query)
            policy = _rate_policy(query)
            period = _period_arg(query)
            flow = statements.cashflow(self.book, ledger, year, currency, self.fx,
                                       policy, period)
            return {'year': year, 'rate_policy': policy,
                    'period': str(period) if period else str(year),
                    'operating': str(flow.operating), 'investing': str(flow.investing),
                    'financing': str(flow.financing), 'net': str(flow.net),
                    'fx_effect': str(flow.fx_effect), 'change': str(flow.change),
                    'opening_cash': str(flow.opening_cash),
                    'closing_cash': str(flow.closing_cash)}
        if resource == 'documents':
            return {'documents': [_document(d) for d in self.docs[entity_id]]}
        raise ApiError(404, '未知资源 %s' % resource)

    def consolidation_list(self) -> dict:
        """列合并口径: 名称、列报币种与成员

        :return: 合并口径列表
        """
        from .consolidation import load_consolidations
        return {'consolidations': [
            {'id': c.id, 'name': c.name,
             'presentation_currency': c.presentation_currency,
             'secondary_currency': c.secondary_currency,
             'members': list(c.members)}
            for c in load_consolidations()]}

    def consolidation_sheet(self, consolidation_id: str, query: dict, headers=None) -> dict:
        """合并资产负债表: 成员逐个校验访问范围

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 合并资产负债表
        :raises ApiError: 口径不存在或越界访问
        """
        from .consolidation import load_consolidations

        spec = next((c for c in load_consolidations() if c.id == consolidation_id), None)
        if spec is None:
            raise ApiError(404, '合并口径 %s 不存在' % consolidation_id)
        user = self._user(headers)
        members = {k: v for k, v in self.ledgers.items() if k in spec.members}
        if user is not None:
            for member in members:
                try:
                    Auth.scope(user, member)
                except AuthError as e:
                    raise ApiError(e.status, e.message) from None
        target = _optional(query, 'currency') or spec.presentation_currency
        return _report(statements.consolidated_balance_sheet(
            self.book, members, _day(query), target, self.fx, spec=spec))

    def consolidation_eps(self, consolidation_id: str, query: dict,
                          headers=None) -> dict:
        """合并口径每股收益: 分子归母净利润、分母母公司股数; 无普通股返回不适用

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 每股收益信息
        """
        from .eps import consolidated_eps
        import calendar as _cal

        spec, members, _ = self._consolidation(consolidation_id, headers)
        year, month = _period(query)
        period = _period_arg(query)
        start = period.start if period else date(year, 1, 1)
        end = period.end if period else date(year, month, _cal.monthrange(year, month)[1])
        result = consolidated_eps(self.book, members, spec, start, end, fx=self.fx)
        return {'consolidation': spec.id, 'start': start.isoformat(),
                'end': end.isoformat(), 'applicable': result is not None,
                'basic': str(result['basic']) if result else None,
                'diluted': str(result['diluted']) if result else None,
                'weighted': str(result['weighted']) if result else None}

    def consolidation_cashflow_note(self, consolidation_id: str, query: dict,
                                    headers=None) -> dict:
        """合并现金流量表附注(折算政策 / 汇率来源 / 调节 / 抵消), 与主表同源

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 附注与口径
        """
        from .notes import consolidated_cashflow_note

        spec, members, _ = self._consolidation(consolidation_id, headers)
        year, _ = _period(query)
        currency = _optional(query, 'currency') or spec.presentation_currency
        policy = _rate_policy(query)
        period = _period_arg(query)
        return {'year': year, 'currency': currency, 'rate_policy': policy,
                'period': str(period) if period else str(year),
                'markdown': consolidated_cashflow_note(
                    self.book, members, year, currency, self.fx,
                    rate_policy=policy, period=period)}

    def consolidation_segment_note(self, consolidation_id: str, query: dict,
                                   headers=None) -> dict:
        """分部报告(地区分部): 按主体归集收入与资产负债, 抵销后勾稽合并数

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 分部表与 Markdown
        """
        from .notes import render_segments, segment_note

        spec, members, docs = self._consolidation(consolidation_id, headers)
        year, _ = _period(query)
        currency = _optional(query, 'currency') or spec.presentation_currency
        note = segment_note(self.book, members, load_entities(), spec,
                            _day(query), year, currency, self.fx, docs)
        return {'consolidation': spec.id, 'year': year, 'currency': currency,
                'as_of': note['as_of'], 'rows': note['rows'],
                'total': note['total'], 'elimination': note['elimination'],
                'consolidated': note['consolidated'],
                'markdown': render_segments(note)}

    def _consolidation(self, consolidation_id: str, headers=None):
        """取合并口径: 校验口径存在、成员齐全与访问范围, 并收集成员票据

        :param consolidation_id: 合并口径
        :param headers: 请求头
        :return: `(口径, 成员账簿, 成员票据)`
        :raises ApiError: 口径不存在 / 成员不在本账套 / 越界访问
        """
        from .consolidation import load_consolidations, members_missing
        spec = next((c for c in load_consolidations() if c.id == consolidation_id), None)
        if spec is None:
            raise ApiError(404, '合并口径 %s 不存在' % consolidation_id)
        missing = members_missing(spec, self.ledgers)
        if missing:
            raise ApiError(409, '合并口径 %s 的成员 %s 不在本账套'
                           % (spec.id, ', '.join(missing)))
        members = {k: v for k, v in self.ledgers.items() if k in spec.members}
        user = self._user(headers)
        if user is not None:
            for member in members:
                try:
                    Auth.scope(user, member)
                except AuthError as e:
                    raise ApiError(e.status, e.message) from None
        docs = [d for k in members for d in self.docs.get(k, [])]
        return spec, members, docs

    def consolidation_income(self, consolidation_id: str, query: dict, headers=None) -> dict:
        """合并利润表

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 合并利润表
        """
        spec, members, docs = self._consolidation(consolidation_id, headers)
        year, month = _period(query)
        currency = _optional(query, 'currency') or spec.presentation_currency
        return _report(statements.consolidated_income_statement(
            self.book, members, docs, year, month, currency, self.fx,
            period=_period_arg(query), spec=spec))

    def consolidation_cashflow(self, consolidation_id: str, query: dict, headers=None) -> dict:
        """合并现金流量表

        :param consolidation_id: 合并口径
        :param query: 查询参数
        :param headers: 请求头
        :return: 合并现金流量表
        """
        spec, members, _ = self._consolidation(consolidation_id, headers)
        year, _ = _period(query)
        currency = _optional(query, 'currency') or spec.presentation_currency
        policy = _rate_policy(query)
        period = _period_arg(query)
        flow = statements.consolidated_cashflow(self.book, members, year, currency,
                                                self.fx, rate_policy=policy,
                                                period=period)
        return {'year': year, 'currency': currency, 'rate_policy': policy,
                'period': str(period) if period else str(year),
                'operating': str(flow.operating), 'investing': str(flow.investing),
                'financing': str(flow.financing), 'net': str(flow.net),
                'fx_effect': str(flow.fx_effect), 'change': str(flow.change),
                'opening_cash': str(flow.opening_cash),
                'closing_cash': str(flow.closing_cash),
                'internal_offsets': [{'id': o.id, 'payer': o.payer, 'payee': o.payee,
                                      'amount': str(o.amount)} for o in flow.offsets]}

    # --- 录票 ---------------------------------------------------------------
    def add_document(self, entity_id: str, payload, headers) -> dict:
        """录票: 校验身份、角色与主体后入账, 成功即落库

        已配置用户表时身份与角色取自 token; 否则由 `X-Actor` / `X-Role` 头给出。落库失败时丢弃内存里的这次改动并以库为准, 避免内存与库分叉。

        :param entity_id: 主体代号
        :param payload: 票据字段
        :param headers: 请求头
        :return: 入账结果
        :raises ApiError: 缺操作人 / 角色不足 / 票据不合法 / 主体不符 / 账套已被改动 / 票据已入账 / 过账被拒
        """
        user = self._authorize(entity_id, headers)
        entity = self.entity(entity_id)
        if user is not None:                 # 已配置用户表: 身份与角色都取自 token
            actor, role = user.name or user.id, user.role
        else:                                # 本机无鉴权模式: 兼容原有调用方式
            # HTTP 头按 latin-1 传输, 中文操作人需由客户端 percent-encode
            actor = unquote((headers.get('X-Actor') or '').strip())
            role = (headers.get('X-Role') or 'bookkeeper').strip()
            if not actor:
                raise ApiError(401, '缺少操作人(X-Actor)')
        try:
            require(role, 'import')
        except PermissionError_ as e:
            raise ApiError(403, str(e)) from None
        if not isinstance(payload, dict):
            raise ApiError(400, '请求体应为单个票据对象')

        try:
            doc = document_from(payload, 'request')
        except ValueError as e:
            raise ApiError(400, str(e)) from None
        if doc.entity != entity_id:
            raise ApiError(400, '票据主体 %s 与路径 %s 不一致' % (doc.entity, entity_id))

        with self.lock:
            ledger = self.ledgers[entity_id]
            if self.store and self.store.version_of(entity_id) != ledger.version:
                raise ApiError(409, '账套已被其他进程修改, 请重新加载后再提交')
            importer = Importer(self.book, self.rules, ledger, region=entity.region,
                                flows=self.flows, fx=self.fx, org=entity_id,
                                lifecycle=self.lifecycles.get(entity_id))
            importer.remember(self.docs[entity_id])
            result = importer.import_one(doc)
            if result == 'DUP':
                raise ApiError(409, '票据 %s 已入账' % doc.id)
            if isinstance(result, str):
                raise ApiError(422, result)
            if self.store:
                try:
                    self.store.save_import(entity_id, ledger, [doc])
                except StoreConflict as e:
                    # 落库失败: 丢弃内存里的这次改动, 以库为准, 避免内存与库分叉
                    self.ledgers[entity_id] = self.store.load_ledger(entity_id)
                    self.docs[entity_id] = self.store.load_documents(entity_id)
                    raise ApiError(409, str(e)) from None
            self.docs[entity_id].append(doc)
            return {'status': 'accepted', 'voucher': _voucher(result),
                    'documents': len(self.docs[entity_id])}

    # --- 路由 ---------------------------------------------------------------
    def route(self, method: str, path: str, query: dict, headers, body) -> tuple[int, Any, str]:
        """按路径分发; 响应体可能是 JSON 结构, 也可能是页面(HTML 字符串)

        :param method: HTTP 方法
        :param path: 请求路径
        :param query: 解析后的查询串
        :param headers: 请求头
        :param body: 请求体
        :return: `(状态码, 响应内容, Content-Type)`
        :raises ApiError: 路径未知或方法不支持
        """
        parts = [p for p in path.split('/') if p]
        if not parts:
            return 200, PAGE, 'text/html; charset=utf-8'
        if parts[0] != 'api':
            raise ApiError(404, '未找到 %s' % path)
        if parts[1:] == ['health']:
            return 200, self.health(), JSON
        if parts[1:] == ['entities']:
            return 200, self.entity_list(headers), JSON
        if parts[1:] == ['consolidations']:
            return 200, self.consolidation_list(), JSON
        if parts[1:] == ['taxonomy']:
            return 200, self.taxonomy_terms(query), JSON
        if len(parts) == 4 and parts[1] == 'consolidations':
            route = {'balance-sheet': self.consolidation_sheet,
                     'income-statement': self.consolidation_income,
                     'cashflow': self.consolidation_cashflow,
                     'cashflow-note': self.consolidation_cashflow_note,
                     'segment-note': self.consolidation_segment_note,
                     'eps': self.consolidation_eps}.get(parts[3])
            if route is None:
                raise ApiError(404, '未知合并资源 %s' % parts[3])
            if parts[3] == 'balance-sheet':
                return 200, route(parts[2], query, headers), JSON
            return 200, route(parts[2], query, headers), JSON
        if len(parts) == 4 and parts[1] == 'entities':
            entity_id, resource = parts[2], parts[3]
            if resource == 'documents' and method == 'POST':
                return 201, self.add_document(entity_id, body, headers), JSON
            if method != 'GET':
                raise ApiError(405, '不支持 %s' % method)
            return 200, self.view(entity_id, resource, query, headers), JSON
        raise ApiError(404, '未找到 %s' % path)


@contextmanager
def _server(service: Service, host: str = '127.0.0.1', port: int = 0):
    """起一个线程内的 HTTP 服务: 绑定到指定地址并跑在后台线程

    退出上下文时关停并释放端口。

    :param service: 服务对象
    :param host: 监听地址
    :param port: 端口; 0 表示由系统分配
    """
    handler = type('BoundHandler', (_Handler,), {'service': service})
    server = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


class _Handler(BaseHTTPRequestHandler):
    service: Service | None = None

    def do_GET(self) -> None:
        """处理 GET: 交给统一的分发逻辑
        """
        self._dispatch('GET')

    def do_POST(self) -> None:
        """处理 POST: 交给统一的分发逻辑
        """
        self._dispatch('POST')

    def _dispatch(self, method: str) -> None:
        """分发: 解析请求、调用路由并写回响应

        任何未预期异常都要显形, 不能只断连接。

        :param method: HTTP 方法
        """
        service = self.service
        if service is None:
            self.send_error(500, 'service 未绑定')
            return
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if length else b''
            body = json.loads(raw.decode('utf-8')) if raw else None
            status, payload, ctype = service.route(
                method, parsed.path, parse_qs(parsed.query), self.headers, body)
        except ApiError as e:
            status, payload, ctype = e.status, {'error': e.message}, JSON
        except ContractError as e:
            status, payload, ctype = 400, {'error': str(e)}, JSON
        except json.JSONDecodeError:
            status, payload, ctype = 400, {'error': '请求体不是合法 JSON'}, JSON
        except Exception as e:                      # 任何未预期异常都要显形, 不能只断连接
            status, payload, ctype = 500, {'error': '%s: %s' % (type(e).__name__, e)}, JSON

        data = payload.encode('utf-8') if isinstance(payload, str) \
            else json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        """静默访问日志: 测试里不需要请求行输出

        :param fmt: 格式串
        :param args: 格式参数
        """
        pass


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>STA · 溯源式记账引擎</title>
<style>
 body{font:14px/1.5 -apple-system,"Segoe UI",sans-serif;margin:0;background:#f6f7f9;color:#1f2328}
 header{padding:14px 20px;background:#1f2937;color:#fff}
 header span{opacity:.65;font-weight:400}
 main{padding:20px;max-width:1100px}
 .bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:16px}
 select,input,button{font:inherit;padding:6px 8px;border:1px solid #d0d7de;border-radius:6px;background:#fff}
 button{cursor:pointer}button:hover{background:#eef1f4}
 table{border-collapse:collapse;width:100%;background:#fff}
 th,td{border-bottom:1px solid #e5e7eb;padding:6px 10px;text-align:left}
 th{background:#f0f2f5}td.n{text-align:right;font-variant-numeric:tabular-nums}
 h3{margin:6px 0 10px}
</style></head><body>
<header><b>STA</b> 溯源式记账引擎 <span>读接口直连领域层, 与 CLI 同一套报表函数</span></header>
<main>
 <div class="bar">
  <input id="token" type="password" placeholder="Bearer token(未启用鉴权可留空)">
  <select id="entity"></select>
  <input id="day" type="date" value="2026-12-31">
  <button data-r="balance-sheet">资产负债表</button>
  <button data-r="trial-balance">试算平衡</button>
  <input id="ym" type="month" value="2026-12">
  <button data-r="income-statement">利润表</button>
  <button data-r="vat-return">增值税申报</button>
  <button data-r="cashflow">现金流量表</button>
 </div>
 <div id="out"></div>
</main>
<script>
const $ = s => document.querySelector(s), out = $('#out');
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const token = () => localStorage.getItem('sta-token') || '';
async function get(url){
  const headers = token() ? {'Authorization': 'Bearer ' + token()} : {};
  const r = await fetch(url, {headers}), j = await r.json();
  if (r.status === 401) throw new Error('需要 token: 请在顶部输入后回车');
  if (!r.ok) throw new Error(j.error || r.status);
  return j;
}
function table(head, rows){
  return '<table><thead><tr>' + head.map(h => '<th>' + esc(h) + '</th>').join('') +
    '</tr></thead><tbody>' + rows.map(r => '<tr>' +
      r.map(c => '<td class="n">' + esc(c) + '</td>').join('') + '</tr>').join('') +
    '</tbody></table>';
}
function report(rep){
  let h = '<h3>' + esc(rep.title) + '</h3><table><tbody>';
  for (const s of rep.sections){
    h += '<tr><th colspan="2">' + esc(s.name) + '</th></tr>';
    let sum = 0;
    for (const r of s.rows){ sum += Number(r.amount);
      h += '<tr><td>' + esc(r.label) + '</td><td class="n">' + esc(r.amount) + '</td></tr>'; }
    h += '<tr><td><b>' + esc(s.name) + '合计</b></td><td class="n"><b>' +
      sum.toFixed(2) + '</b></td></tr>';
  }
  for (const t of rep.totals)
    h += '<tr><td><b>' + esc(t.label) + '</b></td><td class="n"><b>' + esc(t.amount) + '</b></td></tr>';
  return h + '</tbody></table>';
}
async function show(r){
  const e = $('#entity').value, [y, m] = $('#ym').value.split('-');
  const base = '/api/entities/' + e + '/';
  try {
    out.innerHTML = '<p>加载中…</p>';
    if (r === 'balance-sheet') out.innerHTML = report(await get(base + r + '?as_of=' + $('#day').value));
    else if (r === 'trial-balance'){
      const d = await get(base + r + '?as_of=' + $('#day').value);
      out.innerHTML = '<h3>试算平衡 ' + d.as_of + '</h3>' +
        table(['科目', '明细', '余额'], d.rows.map(x => [x.account, x.sub || '-', x.amount]));
    } else if (r === 'income-statement'){
      out.innerHTML = report(await get(base + r + '?year=' + y + '&month=' + m));
    } else if (r === 'vat-return'){
      const d = await get(base + r + '?year=' + y + '&month=' + m);
      const keys = Object.keys(d.lines);
      out.innerHTML = '<h3>增值税申报表 ' + d.period + '</h3>' +
        table(['栏次', '金额'], keys.map(k => [k, d.lines[k]]));
    } else {
      const d = await get(base + r + '?year=' + y);
      out.innerHTML = '<h3>现金流量表 ' + d.year + '</h3>' + table(['项目', '金额'],
        [['经营活动', d.operating], ['投资活动', d.investing], ['筹资活动', d.financing],
         ['净增加额', d.net], ['期初现金', d.opening_cash], ['期末现金', d.closing_cash]]);
    }
  } catch (err) { out.innerHTML = '<p style="color:#b91c1c">' + esc(err.message) + '</p>'; }
}
$('#token').value = token();
$('#token').onchange = e => {
  localStorage.setItem('sta-token', e.target.value.trim());
  location.reload();
};
(async function(){
  try {
    const j = await get('/api/entities');
    $('#entity').innerHTML = j.entities.map(e =>
      '<option value="' + e.id + '">' + e.name + ' (' + e.id + ')</option>').join('');
    document.querySelectorAll('button[data-r]').forEach(b =>
      b.onclick = () => show(b.dataset.r));
    show('balance-sheet');
  } catch (e) {
    out.innerHTML = '<p style="color:#b91c1c">' + esc(e.message) + '</p>';
  }
})();
</script>
</body></html>
"""


def main(argv: Sequence[str] | None = None) -> int:
    """命令行: 装载服务并起 HTTP 监听

    :param argv: 命令行参数; `None` 表示取 `sys.argv[1:]`
    :return: 退出码
    """
    parser = argparse.ArgumentParser(prog='python -m labs.sta.api', description='STA HTTP 接口')
    parser.add_argument('--db', default=None, help='SQLite 路径; 缺省则纯内存')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--auth-file', default=None, help='用户表路径; 缺省 data/auth/users.yaml')
    args = parser.parse_args(argv)

    auth = Auth.load(args.auth_file)
    if auth is None:
        print('提示: 未配置用户表, 写接口按 X-Actor 无鉴权模式运行'
              '(用 python -m labs.sta.auth --user ... 建用户)')
    service = Service.load(args.db)
    service.auth = auth
    handler = type('BoundHandler', (_Handler,), {'service': service})
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print('STA listening on http://%s:%d' % (args.host, server.server_address[1]))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        service.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
