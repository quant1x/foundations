# -*- coding: utf-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""COA 科目本体的投影层。

本体存**科目身份**（固定四位码 + 标准名称 + 类别/方向/范围/关键字），
各期编码与名称放在 `map` 里 —— 制度怎么改，改的都是这一层。

覆盖范围：**2001-01-01 起**（企业会计制度 2001、四套行业办法、CAS 2006+）。
1993 两则两制暂不纳入：那 13 套行业表的科目与后体系差异大（金融三套尤甚），
缺的条目要拿纸质材料佐证，官方也已不再提供早期文本。范围外的期间**直接报错**，
不出半张表（UnsupportedForBody）。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from .asof import ContractError, as_date

BODY_PATH = Path(__file__).parent / 'data' / 'coa' / 'body.yaml'

# 本体路径的起始日: 企业会计制度 2001 之前（1993 两则两制）暂不覆盖
SUPPORTED_FROM = date(2001, 1, 1)


class UnsupportedForBody(ContractError):
    """该期间不在本体覆盖范围内（早于 SUPPORTED_FROM）。"""


def load_body(path: Path = BODY_PATH) -> list:
    """读本体并展平: 文件是"大类 → 编码 → 科目"的两层 map, 这里统一成 [{code, ...}]。

    用 map 而不是 list, 同一大类下编码在结构上就不可能重复。
    """
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    out = []
    for section, entries in raw.items():
        for code, item in (entries or {}).items():
            if not isinstance(item, dict) or 'map' not in item:
                continue          # 大类节点自己的元数据(name/direction/fallback…), 不是明细科目
            row = {'code': str(code), 'section': section}
            row.update(item)
            out.append(row)
    return out


def project(regime_id: str, since: date, body: list | None = None,
            tier: str | None = None) -> list:
    """把本体投影成某套制度、某个时点起的科目表: [{code, name, category, direction}]。

    `since` 早于 SUPPORTED_FROM 直接报错——1993 的缺口没补完，不能拿 2001 的口径去顶。
    """
    if since < SUPPORTED_FROM:
        raise UnsupportedForBody(
            '%s 不在 COA 本体的覆盖范围内（本体自 %s 起；1993 两则两制待纸质材料补齐后再纳入）'
            % (since, SUPPORTED_FROM))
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
