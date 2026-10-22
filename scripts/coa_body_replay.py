# -*- coding: utf-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""用 COA 本体回放某套制度的科目表（Step 2 冒烟：只跑已确认的 243 条）。

规则:
- 本体条目里 `map` 有该制度, 就投影出一条科目(code 取该制度下的实际编码, 名称取本体名称);
- **没有映射的年份一律抛异常, 不出半张表** —— 1993 那批还没人工归并, 宁可阻断。
  用法(仓库根执行):
    python scripts/coa_body_replay.py zhunze_2007
    python scripts/coa_body_replay.py liangze_1993_industry   # 预期: 抛异常并列出缺哪些
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'labs'))

from sta.contracts import Book          # noqa: E402

BODY = ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'body.yaml'


class Unprojected(ValueError):
    """本体覆盖不到该制度: 阻断, 不返回半张表。"""


def project(regime_id: str) -> list:
    body = yaml.safe_load(BODY.read_text(encoding='utf-8')) or []
    out = []
    for item in body:
        entries = (item.get('map') or {}).get(regime_id) or []
        for entry in entries:
            # 名称按**该期写法**投影: 1993 是"应收帐款", 本体存的是标准字形"应收账款"
            code = str(entry['code']) if isinstance(entry, dict) else str(entry)
            name = entry.get('name', item['name']) if isinstance(entry, dict) else item['name']
            out.append({'code': code, 'name': name,
                        'category': item['category'], 'direction': item['direction']})
    if not out:
        raise Unprojected('%s: 本体里没有一条映射到这个制度, 拒绝投影' % regime_id)
    return out


def main(argv) -> int:
    regime_id = argv[1] if len(argv) > 1 else 'zhunze_2007'
    book = Book.load()
    actual = [(a.code, a.name) for a in book.coa_of(regime_id)]
    try:
        projected = project(regime_id)
    except Unprojected as error:
        print('[BLOCKED] %s' % error)
        return 2
    got = [(p['code'], p['name']) for p in projected]
    missing = sorted(set(actual) - set(got))
    extra = sorted(set(got) - set(actual))
    print('%s: 原表 %d 条, 投影 %d 条, 缺 %d 条, 多 %d 条'
          % (regime_id, len(actual), len(got), len(missing), len(extra)))
    for code, name in missing[:8]:
        print('  缺', code, name)
    for code, name in extra[:8]:
        print('  多', code, name)
    if missing or extra:
        # 差一条就不算通过: 未归并的年份/科目一律阻断, 不出半张表
        print('[BLOCKED] %s 投影与原表不一致, 先补齐本体归并' % regime_id)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
