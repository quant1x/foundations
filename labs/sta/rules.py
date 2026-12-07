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

from mpr.yaml import loads

from .asof import ContractError, Span, parse_span, resolve_dated
from .documents import money

RULES_DIR = Path(__file__).parent / 'spec' / 'rules'
SMALL_DIR = RULES_DIR / 'small_enterprise'

# 当前正在分类的准则口径; 由 posting.build_lines 在单张票的解析期间设置
_ACTIVE_REGIME = ContextVar('rule_regime', default='cas')


def use_regime(name: str):
    """切口径: 把当前分类用的准则口径切过去, 返回可用于回滚的 token

    :param name: 准则口径
    :return: 回滚 token
    """
    return _ACTIVE_REGIME.set(name)


def reset_regime(token) -> None:
    """还原口径: 按 token 把准则口径改回去

    :param token: `use_regime` 给出的 token
    """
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
        """判要票: 该票种是否属于必须取票的

        :param kind: 票种
        :return: 需要取票为 `True`
        """
        return kind not in self.no_tax_kinds

    def deductible(self, kind: str) -> bool:
        """判可抵扣: 该票种是否在可抵扣清单里

        :param kind: 票种
        :return: 可抵扣为 `True`
        """
        return kind in self.deductible_kinds

    def contract_required(self, purpose: str, kind: str) -> bool:
        """判需合同: 该用途加票种是否必须挂在合同上

        :param purpose: 用途
        :param kind: 票种
        :return: 需要合同为 `True`
        """
        return purpose in self.contract_required_purposes and self.invoice_required(kind)


@dataclass(frozen=True)
class EventRules:
    """一类业务的规则集。"""
    event: str
    policy: Policy
    eras: Tuple[EraAccounts, ...]

    def era(self, day: date) -> EraAccounts:
        """取当期映射: 某日生效的科目映射

        :param day: 判定日
        :return: 该日生效的科目映射
        :raises ContractError: 该日无有效映射
        """
        return resolve_dated(self.eras, day, '%s 规则' % self.event)

    def account(self, day: date, role: str) -> str:
        """取科目: 某日某个科目角色的编码

        :param day: 判定日
        :param role: 科目角色
        :return: 科目编码
        :raises ContractError: 该日未定义该角色
        """
        era = self.era(day)
        if role not in era.accounts:
            raise ContractError('%s 规则在 %s 未定义科目角色 %s' % (self.event, day, role))
        return era.accounts[role]


class RuleBook:
    """全部业务规则, 按事件类型索引; 同一事件可有按准则口径的科目变体。"""

    def __init__(self, events: Mapping[str, EventRules],
                 small: Mapping[str, EventRules] | None = None):
        """构造: 记下基础规则与小企业变体

        :param events: 业务类型到规则集
        :param small: 小企业准则下的科目变体
        """
        self.events: Dict[str, EventRules] = dict(events)
        self.small: Dict[str, EventRules] = dict(small or {})

    @classmethod
    def load(cls, root: Path = RULES_DIR) -> RuleBook:
        """读规则: 从规则目录读全部业务规则与小企业变体

        :param root: 规则目录
        :return: 规则集
        :raises ContractError: 重复的规则文件 / 目录为空 / 变体没有对应基础规则
        """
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
        """读一个文件: 取出事件名与各期科目映射

        :param path: 规则文件路径
        :return: `(原始字典, 事件名, 科目映射元组)`
        :raises ContractError: `accounts` 为空或 `eras` 为空
        """
        raw = loads(path.read_text(encoding='utf-8')).value or {}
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
        """读基础规则: 连同政策口径一起读成 `EventRules`

        :param path: 规则文件路径
        :return: 该业务的规则集
        """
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
        """取业务规则: 按业务类型取规则集, 小企业口径下优先用变体

        :param event: 业务类型
        :return: 规则集
        :raises ContractError: 未定义的业务类型
        """
        if event not in self.events:
            raise ContractError('未定义的业务类型: %s' % event)
        if _ACTIVE_REGIME.get() == 'small_enterprise' and event in self.small:
            return self.small[event]
        return self.events[event]
