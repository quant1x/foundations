# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""终止经营标记: 某主体的某条业务线, 从某一日起按终止经营列报。

只记录"哪条业务线、从哪天起"这个事实; 是否满足 CAS 42 的终止经营条件由决议与附注说明,
系统按台账标记执行, 不从金额或科目反推。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Tuple

from mpr.yaml import loads

from .asof import Span, parse_span

PATH = Path(__file__).parent / 'data' / 'discontinued.yaml'


@dataclass(frozen=True)
class Discontinued:
    entity: str
    business: str
    span: Span
    note: str = ''


@lru_cache(maxsize=4)
def load_discontinued(path: Path = PATH) -> Tuple[Discontinued, ...]:
    """读台账: 从 `discontinued.yaml` 读终止经营标记

    :param path: 台账文件路径
    :return: 标记元组, 按文件顺序
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    rows = [Discontinued(entity=str(item['entity']), business=str(item['business']),
                         span=parse_span(item.get('effective'), 'discontinued'),
                         note=str(item.get('note', '')))
            for item in raw]
    return tuple(rows)


def is_discontinued(entity: str, business: str, day: date) -> bool:
    """判终止经营: 某主体的某条业务线在该日是否按终止经营列报

    :param entity: 主体
    :param business: 业务线
    :param day: 判定日
    :return: 命中标记区间为 `True`; 业务线为空时为 `False`
    """
    if not business:
        return False
    return any(row.entity == entity and row.business == business and row.span.covers(day)
               for row in load_discontinued())
