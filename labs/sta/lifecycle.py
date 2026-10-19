# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""主体生命周期: 设立、迁移、合并、注销、吊销, 按生效区间解析。

生命周期不是一张状态标签, 而是带日期的事实序列:
- 迁移只换属地, 账簿延续, 不结账也不重开;
- 注销/吊销有终止日, 终期从**终止当年的 1 月 1 日**起算到终止日, 之后不得再记账;
- 被合并的主体把余额交给承接方, 自己不再有后续凭证。

状态按 as-of 取, 与科目、税率、画像同一套规则 —— 不猜"最近的", 命中数必须为 1。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from .asof import ContractError, Span, parse_span

LIFECYCLES_PATH = Path(__file__).parent / 'data' / 'lifecycles.yaml'

STATES = ('active', 'migrated', 'deregistered', 'revoked', 'merged')
CEASING = ('deregistered', 'revoked', 'merged')


@dataclass(frozen=True)
class LifecycleEra:
    span: Span
    state: str
    region: str = ''        # 迁移后的属地(仅 migrated 必填)
    successor: str = ''     # 合并/分立承接主体(仅 merged 必填)
    evidence: str = ''      # 决议、注销证明等举证


def load_lifecycles(path: Path = LIFECYCLES_PATH) -> Dict[str, Tuple[LifecycleEra, ...]]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    out: Dict[str, Tuple[LifecycleEra, ...]] = {}
    for i, item in enumerate(raw):
        entity = str(item['entity'])
        where = '%s[%d]' % (Path(path).name, i)
        eras: List[LifecycleEra] = []
        for j, row in enumerate(item.get('eras') or ()):
            site = '%s.eras[%d]' % (where, j)
            state = str(row['state'])
            if state not in STATES:
                raise ContractError('%s: 状态 %s 不在 %s 内' % (site, state, STATES))
            era = LifecycleEra(span=parse_span(row.get('effective'), site), state=state,
                               region=str(row.get('region', '')),
                               successor=str(row.get('successor', '')),
                               evidence=str(row.get('evidence', '')))
            if state == 'migrated' and not era.region:
                raise ContractError('%s: 迁移必须写明新属地 region' % site)
            if state == 'merged' and not era.successor:
                raise ContractError('%s: 合并必须写明承接主体 successor' % site)
            eras.append(era)
        if not eras:
            raise ContractError('%s: eras 为空' % where)
        eras.sort(key=lambda e: e.span.start)
        for left, right in zip(eras, eras[1:]):
            if left.span.end is None or right.span.start <= left.span.end:
                raise ContractError('%s: 状态区间重叠或未封口' % where)
        out[entity] = tuple(eras)
    return out


def state_at(eras: Tuple[LifecycleEra, ...], day: date) -> LifecycleEra:
    hits = [era for era in eras if era.span.covers(day)]
    if len(hits) != 1:
        raise ContractError('主体状态在 %s 命中 %d 段(应为 1)' % (day, len(hits)))
    return hits[0]


def postable(eras: Tuple[LifecycleEra, ...], day: date) -> bool:
    """该日能否继续记账: 迁移后仍可, 注销/吊销/被合并后不可。"""
    return state_at(eras, day).state in ('active', 'migrated')


def cessation_day(eras: Tuple[LifecycleEra, ...]) -> date | None:
    for era in eras:
        if era.state in CEASING:
            return era.span.start
    return None


def final_period(eras: Tuple[LifecycleEra, ...]) -> Span | None:
    """终期: 终止当年的 1 月 1 日至终止日; 未终止返回 None。"""
    day = cessation_day(eras)
    if day is None:
        return None
    return Span(date(day.year, 1, 1), day)
