# -*- coding: utf-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""COA 本体草案生成器（只读产出，不接入 loader）。

思路: 20 套制度的 1575 条科目行里只有 441 个不同名称 —— 名称是身份, 编码是载体。
按名称归并成"科目本体"，编号沿用 CAS 四位码; 1993 的三位码科目若找不到四位码对应,
单列到 pending，等人工裁决同义名(产成品 → 库存商品、产品销售收入 → 主营业务收入…)。

用法(仓库根执行):
    python scripts/coa_body_draft.py
产出:
    labs/sta/data/coa/body.yaml          本体(大类 → 编码 两层 map)
    docs/finance/coa_body_pending.yaml   待定编号的条目
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'labs'))

from sta.contracts import Book          # noqa: E402

PREF = ('zhunze_2007', 'qiye_kuaiji_2001')   # 编号优先取这两套(四位码)
OUT = ROOT / 'docs' / 'finance'


def norm(name: str) -> str:
    """异体字与空格归一: 帐/账 在制度文本里长期混用。"""
    return name.replace('帐', '账').replace(' ', '').strip()


SECTIONS = {'1': '资产', '2': '负债', '3': '共同', '4': '所有者权益', '5': '成本', '6': '损益'}
BODY_HEAD = """# COA 科目本体：第一层是大类(1 资产 / 2 负债 / 3 共同 / 4 所有者权益 / 5 成本 / 6 损益),
# 第二层是四位码 → 科目。同一大类下编码唯一, 用 map 而不是 list, 结构上不可能重复。
# 每条: name(标准名) / category / direction / scope / keywords(旧名) /
#       map{制度: [{code, name, from}]}(各期编码与写法, 如 1001 在 2007 前叫"现金")
# 由 scripts/coa_body_draft.py 生成; 覆盖范围 2001-01-01 起; 待定见 coa_body_todo.yaml
"""

def to_sections(bodies: list) -> dict:
    """展平列表 → "大类 → 编码" 两层 map。

    同一编码只能占一个槽(结构上不允许重复): 撞码的按"最新一段的写法"定 name,
    其余名称进 keywords, map 按制度合并 —— 各期该叫什么由 map 说话。
    """
    slots = {}
    for body in bodies:
        code = str(body['code'])
        slot = slots.get(code)
        if slot is None:
            slots[code] = {'name': body['name'], 'category': body['category'],
                           'direction': body['direction'], 'scope': body.get('scope', ''),
                           'keywords': list(body.get('keywords') or []),
                           'map': {k: list(v) for k, v in (body.get('map') or {}).items()}}
            continue
        for regime, entries in (body.get('map') or {}).items():
            slot['map'].setdefault(regime, []).extend(entries)
        slot['keywords'] = sorted(set(slot['keywords']) | {body['name']}
                                  | set(body.get('keywords') or []))
        latest, latest_from = slot['name'], ''
        for entries in slot['map'].values():
            for entry in entries:
                if isinstance(entry, dict) and entry.get('from', '') >= latest_from:
                    latest, latest_from = entry.get('name', latest), entry.get('from', '')
        slot['name'] = latest
        slot['keywords'] = [k for k in slot['keywords'] if k != latest]

    out = {}
    for code in sorted(slots):
        section = SECTIONS.get(code[0], '其他')
        out.setdefault(section, {})[code] = slots[code]
    return out


def main() -> int:
    book = Book.load()
    groups = defaultdict(list)
    for regime in book.regimes:
        for account in book.coa_of(regime.id):
            groups[norm(account.name)].append((regime.id, account))

    bodies, pending = [], []
    for _name, items in sorted(groups.items()):
        by_regime = {}
        for regime_id, account in items:
            by_regime.setdefault(regime_id, []).append(account)
        canon = next((by_regime[p][0] for p in PREF if p in by_regime), items[-1][1])
        cats = {(a.category, a.direction) for _r, a in items}
        names = sorted({a.name for _r, a in items})
        regimes = sorted(by_regime)
        code = canon.code if len(canon.code) == 4 else ''
        body = {
            'code': code,
            'name': canon.name,
            'category': canon.category,
            'direction': canon.direction,
            'scope': '通用' if 'zhunze_2007' in regimes or len(regimes) > 2 else regimes[0],
            'keywords': [n for n in names if n != canon.name],
            'regimes': regimes,
            'map': {r: [{'code': a.code, 'name': a.name, 'from': str(a.span.start)}
                         for a in by_regime[r]] for r in regimes},
        }
        if len(cats) > 1:
            body['conflict'] = sorted('%s/%s' % c for c in cats)
        (bodies if code else pending).append(body)

    # 同码且落在同一制度里的, 是**分段更名**的同一个科目(1501 持有至到期投资 → 债权投资),
    # 合并成一条: map 各段保留, 名称取最后一段, 旧名进 keywords。
    merged, rest = {}, []
    for body in bodies:
        key = body['code']
        if key in merged and set(merged[key]['regimes']) & set(body['regimes']):
            keep = merged[key]
            keep['regimes'] = sorted(set(keep['regimes']) | set(body['regimes']))
            for regime, entries in body['map'].items():
                keep['map'].setdefault(regime, []).extend(entries)
            keep['keywords'] = sorted(set(keep['keywords']) | {body['name']} | set(body['keywords']))
            if max((e.get('from', '') for e in body['map'].get(list(body['map'])[0], [])),
                   default='') >= max((e.get('from', '') for e in keep['map'].get(list(keep['map'])[0], [])),
                                      default=''):
                keep['name'] = body['name']
        else:
            merged[key] = body
            rest.append(body)
    bodies = rest

    # 排版: 本体按四位码升序(1xxx 资产 → 2xxx 负债 → 4xxx 权益 → 5xxx/6xxx 损益),
    # 待定条目没有编号, 按 类别 → 名称 排
    bodies.sort(key=lambda b: (b['code'], b['name']))
    pending.sort(key=lambda b: (b['category'], b['name']))

    (ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'body.yaml').write_text(
        BODY_HEAD + yaml.safe_dump(to_sections(bodies), allow_unicode=True, sort_keys=False),
        encoding='utf-8')
    (OUT / 'coa_body_pending.yaml').write_text(
        '# 待定编号的本体条目: 1993 三位码科目里找不到四位码对应的部分, 需人工归并同义名\n'
        + yaml.safe_dump(pending, allow_unicode=True, sort_keys=False), encoding='utf-8')
    print('本体条目 %d 条, 待定 %d 条, 其中结构冲突 %d 条'
          % (len(bodies), len(pending), sum(1 for b in bodies if 'conflict' in b)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
