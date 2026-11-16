# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""用 COA 本体回放某套制度的科目表（Step 2 冒烟：只跑已确认的 243 条）。

规则:
- 本体条目里 `map` 有该制度, 就投影出一条科目(code 取该制度下的实际编码, 名称取本体名称);
- **没有映射的年份一律抛异常, 不出半张表** —— 1993 那批还没人工归并, 宁可阻断。
  用法(仓库根执行):
    python scripts/coa_body_replay.py zhunze_2007
    python scripts/coa_body_replay.py liangze_1993_industry   # 预期: 逐条对上(1993 已纳入本体)
"""
from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'labs'))

from sta.contracts import Book
from sta.coa_body import UnsupportedForBody, project as project_body

BODY = ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'body.yaml'


class Unprojected(ValueError):
    """本体覆盖不到该制度: 阻断, 不返回半张表。"""


def project(regime_id: str) -> list:
    """把本体投影成某套制度的科目表。

    :param regime_id: 制度代号
    :return: [{code, name, ...}, ...]; 投影不出内容时抛 Unprojected
    """
    book = Book.load()
    regime = next((r for r in book.regimes if r.id == regime_id), None)
    if regime is None:
        raise Unprojected('没有这套制度: %s' % regime_id)
    out = project_body(regime_id, regime.span.start)
    if not out:
        raise Unprojected('%s: 本体里没有一条映射到这个制度, 拒绝投影' % regime_id)
    return out


def main(argv) -> int:
    """对某套制度做投影, 与原表逐条比对并打印差额。

    :param argv: 命令行参数, argv[1] 是制度代号
    :return: 退出码, 0 一致 / 2 本体缺映射或投影有差 / 3 该制度不支持投影
    """
    regime_id = argv[1] if len(argv) > 1 else 'zhunze_2007'
    book = Book.load()
    _regime = next(r for r in book.regimes if r.id == regime_id)
    actual = [(a.code, a.name) for a in book.coa_of(regime_id)
              if a.span.covers(_regime.span.start)]
    try:
        projected = project(regime_id)
    except UnsupportedForBody as error:
        print('[UNSUPPORTED] %s' % error)
        return 3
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
