# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""合并口径的报表主体。

合并报表是"给谁看"决定的: 同一组会计主体, 给加纳管理层看用 GHS, 给中国集团看用 CNY。
所以**列报币种属于合并口径(报表主体), 不属于会计主体** —— 会计主体只持有记账本位币。

`secondary_currency` 用于双币列示: 主币之外再给一套折算数(通常是集团本位币)。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Sequence

import yaml

from .contracts import Book
from .ledger import Ledger
from .multi import consolidated, consolidated_summary

CONSOLIDATIONS_PATH = Path(__file__).parent / 'data' / 'consolidations.yaml'


@dataclass(frozen=True)
class Consolidation:
    id: str
    name: str
    presentation_currency: str
    secondary_currency: str | None
    members: tuple[str, ...]


def load_consolidations(path: Path = CONSOLIDATIONS_PATH) -> List[Consolidation]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    return [Consolidation(id=str(r['id']), name=str(r['name']),
                          presentation_currency=str(r['presentation_currency']),
                          secondary_currency=(str(r['secondary_currency'])
                                              if r.get('secondary_currency') else None),
                          members=tuple(str(x) for x in (r.get('members') or ())))
            for r in raw]


def members_missing(spec: Consolidation, entity_ids) -> List[str]:
    """合并范围里在本账套中不存在的主体; 空列表表示范围可用。

    虚拟合并(成员在别的系统里)不能靠"过滤后为空"糊过去 —— 调用方要么补齐账套,
    要么显式报错, 否则会出一张全是零的合并报表。
    """
    known = set(entity_ids)
    return [member for member in spec.members if member not in known]


def dual(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
         spec: Consolidation) -> dict:
    """按合并口径出两套合并试算: 列报币种 + 可选的第二币种。"""
    primary = consolidated(ledgers, book=book, day=day, fx=fx,
                           target=spec.presentation_currency)
    secondary = (consolidated(ledgers, book=book, day=day, fx=fx,
                              target=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'id': spec.id, 'name': spec.name,
            'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}


def dual_summary(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
                 spec: Consolidation) -> dict:
    primary = consolidated_summary(book, ledgers, docs, day, fx=fx,
                                   presentation=spec.presentation_currency)
    secondary = (consolidated_summary(book, ledgers, docs, day, fx=fx,
                                      presentation=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}
