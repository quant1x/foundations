# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""注册地与法定货币。

财税口径下, 一个会计主体的"本币"是注册地法定货币: 中国 CNY、香港 HKD、加纳 GHS。
它与会计上的"记账本位币"不是同一概念 —— 后者取决于主要经济环境, 可能不同。本系统
按用户确定的财税口径, 要求两者一致; 需要不一致时属于另一套模型, 当前直接拒绝。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from datetime import date
from typing import List

from mpr.yaml import loads

from .asof import Span

JURISDICTION_PATH = Path(__file__).parent / 'spec' / 'geo' / 'jurisdictions.yaml'


@dataclass(frozen=True)
class Jurisdiction:
    code: str
    name: str
    currency: str
    source: str                    # 法定货币的法律依据
    fx_source: str = ''            # 该辖区发布即期定盘价的官方源(pboc/bog/fed/hkma)
    verified: bool = True


def load_jurisdictions(path: Path = JURISDICTION_PATH) -> List[Jurisdiction]:
    """读辖区表: 把 `jurisdictions.yaml` 读成注册地列表

    :param path: 辖区文件路径
    :return: 注册地列表, 按文件顺序
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    return [Jurisdiction(code=str(r['code']), name=str(r['name']),
                         currency=str(r['currency']), source=str(r.get('source', '')),
                         fx_source=str(r.get('fx_source', '')),
                         verified=bool(r.get('verified', True))) for r in raw]


def statutory_currency(code: str, path: Path = JURISDICTION_PATH) -> str:
    """取法定货币: 注册地的法定货币

    :param code: 注册地代号
    :param path: 辖区文件路径
    :return: 法定货币代码
    :raises ValueError: 注册地未登记
    """
    return _find(code, path).currency


def fx_source(code: str, path: Path = JURISDICTION_PATH) -> str:
    """取汇率源: 该注册地的官方汇率源

    :param code: 注册地代号
    :param path: 辖区文件路径
    :return: 源代号; 未配置时为空串, 调用方据此报错, 不猜源
    :raises ValueError: 注册地未登记
    """
    return _find(code, path).fx_source


def _find(code: str, path: Path) -> Jurisdiction:
    """查注册地: 按代号取辖区

    :param code: 注册地代号
    :param path: 辖区文件路径
    :return: 命中的辖区
    :raises ValueError: 注册地未登记
    """
    for item in load_jurisdictions(path):
        if item.code == code:
            return item
    raise ValueError('未登记的注册地: %s' % code)


@dataclass(frozen=True)
class Subdivision:
    code: str
    name: str
    country: str
    span: Span
    national_code: str = ''
    predecessor: str = ''
    source: str = ''


def load_subdivisions(path: Path | None = None) -> List[Subdivision]:
    """读行政区划: 把 `subdivisions.yaml` 读成带生效区间的区划列表

    :param path: 区划文件路径; `None` 表示取默认路径
    :return: 区划列表, 按文件顺序
    """
    from .asof import parse_span

    file = Path(path or (Path(__file__).parent / 'spec' / 'geo' / 'subdivisions.yaml'))
    raw = loads(file.read_text(encoding='utf-8')).value or []
    return [Subdivision(code=str(r['code']), name=str(r['name']),
                        country=str(r['country']),
                        span=parse_span(r.get('effective'), 'subdivision:%s' % r['code']),
                        national_code=str(r.get('national_code', '')),
                        predecessor=str(r.get('predecessor', '')),
                        source=str(r.get('source', ''))) for r in raw]


def region_on(region: str, day: date, path: Path | None = None) -> Subdivision | None:
    """解析属地: 按日期与别名解析出区划

    :param region: 区划代号或别名
    :param day: 判定日
    :param path: 区划文件路径; `None` 表示取默认路径
    :return: 该日生效的区划; 无命中返回 `None`, 不做「取最近」兜底
    """
    for item in load_subdivisions(path):
        if item.code == region or (item.national_code and item.national_code == region):
            if item.span.covers(day):
                return item
    return None
