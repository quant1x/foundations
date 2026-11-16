# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把"待定编号"的本体条目整理成 TODO 清单(只读产出)。

口径: 第一轮先自动跑, 不确定的一律列 TODO, 不替人拍板。
对每条待定科目, 在已有四位码的本体里找同名类别/方向、名称最接近的若干候选, 给出相似度;
相似度只作参考, 不做自动合并 —— 产成品→库存商品 这种要靠人认。

用法(仓库根执行):
    python scripts/coa_body_todo.py
产出:
    docs/finance/coa_body_todo.yaml
"""
from __future__ import annotations

from difflib import SequenceMatcher
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

BODY = ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'body.yaml'
PENDING = ROOT / 'docs' / 'finance' / 'coa_body_pending.yaml'
OUT = ROOT / 'docs' / 'finance' / 'coa_body_todo.yaml'


def candidates(item: dict, bodies: list, limit: int = 3) -> list:
    """按类别与方向筛出候选本体, 再按名称相似度取前几名。

    :param item: 待归位的科目
    :param bodies: 候选本体清单
    :param limit: 最多给几个
    :return: [{score, code, name}, ...], 按相似度降序
    """
    scored = []
    for body in bodies:
        if (body['category'], body['direction']) != (item['category'], item['direction']):
            continue
        score = SequenceMatcher(None, item['name'], body['name']).ratio()
        if score >= 0.34:
            scored.append((round(score, 3), body['code'], body['name']))
    return [{'score': s, 'code': c, 'name': n} for s, c, n in sorted(scored, reverse=True)[:limit]]


def main() -> int:
    """把待归位的科目连同候选写成 TODO 清单。

    :return: 退出码, 正常为 0
    """
    raw = yaml.safe_load(BODY.read_text(encoding='utf-8')) or {}
    bodies = [dict(item, code=code) for section in raw.values()
              for code, item in section.items()
              if isinstance(item, dict) and item.get('map')]
    pending = yaml.safe_load(PENDING.read_text(encoding='utf-8')) or []
    todo = []
    for item in pending:
        options = candidates(item, bodies)
        todo.append({
            'name': item['name'],
            'category': item['category'],
            'direction': item['direction'],
            'first_seen': item['regimes'][0],
            'map': item['map'],
            'candidates': options,
            'status': 'todo',
        })
    # 结构冲突(同名称不同类别/方向)也进 TODO: 本体要拆成两条还是加限定, 由人定
    for body in bodies:
        if 'conflict' not in body:
            continue
        todo.append({
            'name': body['name'],
            'category': '/'.join(c.split('/')[0] for c in body['conflict']),
            'direction': '/'.join(c.split('/')[1] for c in body['conflict']),
            'first_seen': body['regimes'][0],
            'map': body['map'],
            'candidates': [],
            'conflict': body['conflict'],
            'status': 'conflict',
        })
    # 本体码重复(同码不同义/同义不同名): 一个码只能有一个本体, 重复的必须人工资并或按 scope 拆
    from collections import Counter
    counts = Counter(b['code'] for b in bodies)
    for code, times in sorted(counts.items()):
        if times < 2:
            continue
        names = [b['name'] for b in bodies if b['code'] == code]
        todo.append({
            'name': ' / '.join(names),
            'code': code,
            'category': '/'.join(sorted({b['category'] for b in bodies if b['code'] == code})),
            'direction': '/'.join(sorted({b['direction'] for b in bodies if b['code'] == code})),
            'first_seen': '',
            'map': {},
            'candidates': [],
            'candidate_note': '',
            'status': 'duplicate_body_code',
        })
    for body in bodies:
        if not body.get('sub_category'):
            todo.append({'name': body['name'], 'code': body['code'],
                         'category': body['category'], 'direction': body['direction'],
                         'first_seen': '', 'map': body.get('map') or {},
                         'candidates': [], 'candidate_note': '',
                         'status': 'missing_sub_category'})
    todo.sort(key=lambda t: (t['category'], t['name']))
    OUT.write_text(
        '# 本体归并 TODO: 第一轮自动产出候选, 全部留人工决策\n'
        '# 候选只按"类别/方向一致 + 名称相似度"排序, 相似度不做自动合并\n'
        + yaml.safe_dump(todo, allow_unicode=True, sort_keys=False), encoding='utf-8')
    conflicts = sum(1 for t in todo if t['status'] == 'conflict')
    dup = sum(1 for t in todo if t['status'] == 'duplicate_body_code')
    missing = sum(1 for t in todo if t['status'] == 'missing_sub_category')
    print('TODO %d 条(归并 %d + 冲突 %d + 重复码 %d + 缺二级类别 %d)'
          % (len(todo), len(todo) - conflicts - dup - missing, conflicts, dup, missing))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
