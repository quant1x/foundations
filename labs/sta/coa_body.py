# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""COA 科目本体的投影层。

本体存**科目身份**（标准名称 + 类别/方向/范围/关键字），`code` 只是载体（近年制度常给 4 位，
1993 行业制度给 3 位，且只在制度内唯一）。**身份是名称，映射按语义走**，各期编码与名称放在
`map` 里 —— 制度怎么改，改的都是这一层。

覆盖范围：**1993-07-01 起**（13 套行业会计制度、企业会计制度 2001、四套行业办法、CAS 2006+）。
范围外的期间**直接报错**，不出半张表（UnsupportedForBody）。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from mpr.yaml import loads

from .asof import ContractError, as_date

BODY_PATH = Path(__file__).parent / 'spec' / 'coa' / 'body.yaml'

# 本体路径的起始日: 1993 两则两制（行业制度）起算
SUPPORTED_FROM = date(1993, 7, 1)


class UnsupportedForBody(ContractError):
    """该期间不在本体覆盖范围内（早于 SUPPORTED_FROM）。"""


def load_body(path: Path = BODY_PATH) -> list:
    """读本体: 把两层 map 展平成科目行

    文件是「大类 → 科目名称 → 科目」两层结构, 第二层键是科目名称(身份)而不是编码 —— 编码只是载体, 1993 行业制度的 3 位码跨行业会重码, 拿它当键会撞。

    :param path: 本体文件路径
    :return: 科目行列表, 元素含 `key` / `code` / `section` 与科目自身字段
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or {}
    out = []
    for section, entries in raw.items():
        for name, item in (entries or {}).items():
            if not isinstance(item, dict) or 'map' not in item:
                continue          # 大类节点自己的元数据(name/direction/fallback…), 不是明细科目
            row = {'key': name, 'code': str(item.get('code') or ''), 'section': section}
            row.update(item)
            out.append(row)
    return out


def project(regime_id: str, since: date, body: list | None = None,
            tier: str | None = None) -> list:
    """投影科目表: 把本体投成某套制度、某个时点起的科目表

    同一科目在同一制度下有多期映射时取起始日不晚于 `since` 的最新一期; `tier` 给了就只留该档位的映射。

    :param regime_id: 制度代号
    :param since: 时点
    :param body: 已展平的本体; 不传则现读文件
    :param tier: 档位闸, 如非上市企业不提前换码
    :return: 科目表, 元素为 `{code, name, category, direction}`
    :raises UnsupportedForBody: `since` 早于本体覆盖起点
    """
    if since < SUPPORTED_FROM:
        raise UnsupportedForBody(
            '%s 不在 COA 本体的覆盖范围内（本体自 %s 起）' % (since, SUPPORTED_FROM))
    out = []
    for item in (body if body is not None else load_body()):
        entries = (item.get('map') or {}).get(regime_id) or []
        entries = [e for e in entries if as_date(e['from']) <= since]
        if tier is not None:      # 档位闸: 非上市企业 2027 不提前换码
            entries = [e for e in entries
                       if not e.get('tier') or e['tier'] == tier]
        entries = sorted(entries, key=lambda e: as_date(e['from']))[-1:]
        for entry in entries:
            code = str(entry['code']) if isinstance(entry, dict) else str(entry)
            name = entry.get('name', item['name']) if isinstance(entry, dict) else item['name']
            out.append({'code': code, 'name': name,
                        'category': item['category'], 'direction': item['direction']})
    return out
