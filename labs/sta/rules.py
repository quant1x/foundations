# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""业务规则: 每类业务一张规则表, 按时点取当期科目映射。

规则只提供两件事: 某个日期用哪套科目; 这类业务有哪些政策口径。
怎么拼分录交给 posting, 便于单测与回溯。
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, Mapping, Tuple

import yaml

from .asof import ContractError, Span, parse_span, resolve_dated
from .documents import money

RULES_DIR = Path(__file__).parent / 'data' / 'rules'
SMALL_DIR = RULES_DIR / 'small_enterprise'

# 当前正在分类的准则口径; 由 posting.build_lines 在单张票的解析期间设置
_ACTIVE_REGIME = ContextVar('rule_regime', default='cas')


def use_regime(name: str):
    return _ACTIVE_REGIME.set(name)


def reset_regime(token) -> None:
    _ACTIVE_REGIME.reset(token)


@dataclass(frozen=True)
class EraAccounts:
    """某一时期的科目映射。"""
    span: Span
    accounts: Mapping[str, str]
    source: str
    flags: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Policy:
    """业务口径; 不同业务用到的字段不同, 未用到的留默认值。"""
    deductible_kinds: Tuple[str, ...] = ()
    no_tax_kinds: Tuple[str, ...] = ()
    petty_threshold: Decimal = Decimal('0.00')
    rate: Decimal = Decimal('0.00')          # 定额税率(如印花税 0.03%)
    contract_required_purposes: Tuple[str, ...] = ()
    source: str = ''

    def invoice_required(self, kind: str) -> bool:
        return kind not in self.no_tax_kinds

    def deductible(self, kind: str) -> bool:
        return kind in self.deductible_kinds

    def contract_required(self, purpose: str, kind: str) -> bool:
        return purpose in self.contract_required_purposes and self.invoice_required(kind)


@dataclass(frozen=True)
class EventRules:
    """一类业务的规则集。"""
    event: str
    policy: Policy
    eras: Tuple[EraAccounts, ...]

    def era(self, day: date) -> EraAccounts:
        return resolve_dated(self.eras, day, '%s 规则' % self.event)

    def account(self, day: date, role: str) -> str:
        era = self.era(day)
        if role not in era.accounts:
            raise ContractError('%s 规则在 %s 未定义科目角色 %s' % (self.event, day, role))
        return era.accounts[role]


class RuleBook:
    """全部业务规则, 按事件类型索引; 同一事件可有按准则口径的科目变体。"""

    def __init__(self, events: Mapping[str, EventRules],
                 small: Mapping[str, EventRules] | None = None):
        self.events: Dict[str, EventRules] = dict(events)
        self.small: Dict[str, EventRules] = dict(small or {})

    @classmethod
    def load(cls, root: Path = RULES_DIR) -> 'RuleBook':
        root = Path(root)
        events = {}
        for path in sorted(root.glob('*.yaml')):
            rules = cls._load_one(path)
            if rules.event in events:
                raise ContractError('重复的规则文件: %s' % rules.event)
            events[rules.event] = rules
        if not events:
            raise ContractError('规则目录为空: %s' % root)
        small = {}
        small_dir = root / 'small_enterprise'
        if small_dir.is_dir():
            for path in sorted(small_dir.glob('*.yaml')):
                raw, event, eras = cls._read(path)
                if event not in events:
                    raise ContractError('%s: 事件 %s 没有基础规则' % (path.name, event))
                # 政策沿用基础规则, 只替换科目映射
                small[event] = EventRules(event=event, policy=events[event].policy,
                                          eras=eras)
        return cls(events, small)

    @staticmethod
    def _read(path: Path):
        raw = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        event = str(raw.get('event') or path.stem)
        eras = []
        for i, item in enumerate(raw.get('eras') or []):
            where = '%s.eras[%d]' % (path.name, i)
            accounts = item.get('accounts') or {}
            if not accounts:
                raise ContractError('%s: accounts 为空' % where)
            flags = {k: (str(v).lower() if isinstance(v, bool) else str(v))
                     for k, v in item.items() if k not in ('effective', 'source', 'accounts')}
            eras.append(EraAccounts(span=parse_span(item.get('effective'), where),
                                    accounts={k: str(v) for k, v in accounts.items()},
                                    source=str(item.get('source', '')), flags=flags))
        if not eras:
            raise ContractError('%s: eras 为空' % path.name)
        return raw, event, tuple(eras)

    @classmethod
    def _load_one(cls, path: Path) -> EventRules:
        raw, event, eras = cls._read(path)
        pol = raw.get('policy') or {}
        policy = Policy(
            deductible_kinds=tuple(pol.get('deductible_kinds') or ()),
            no_tax_kinds=tuple(pol.get('no_tax_kinds') or ()),
            petty_threshold=money(pol.get('petty_threshold', 0)),
            rate=Decimal(str(pol.get('rate', 0))),
            contract_required_purposes=tuple(pol.get('contract_required_purposes') or ()),
            source=str(pol.get('source', '')),
        )
        return EventRules(event=event, policy=policy, eras=eras)

    def of(self, event: str) -> EventRules:
        if event not in self.events:
            raise ContractError('未定义的业务类型: %s' % event)
        if _ACTIVE_REGIME.get() == 'small_enterprise' and event in self.small:
            return self.small[event]
        return self.events[event]
