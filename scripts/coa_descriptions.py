# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""从《会计科目和主要账务处理》(2006 附录) 抽出每个科目的"核算内容"与"期末余额反映什么"。

这两句是定**会计分类**的依据: 分类不是按编码段落、也不是按报表行, 而是按"这个科目
余额代表什么"来聚。产出供人工 review 二级类别用, 不改本体。
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TEXT = ROOT / 'docs' / 'finance' / 'cas' / 'raw' / 'kjs_2006_会计科目和主要账务处理.txt'
OUT = ROOT / 'docs' / 'finance' / 'coa_2006_descriptions.yaml'

HEAD = re.compile(r'^(\d{4})\s*(\S.*)$')
BALANCE = re.compile(r'本科目期末.*?余额.*?反映(.+?)[。\n]')


def main() -> int:
    """从原文抽出科目名称与核算内容, 生成科目说明。

    :return: 退出码, 正常为 0
    """
    lines = TEXT.read_text(encoding='utf-8').splitlines()
    entries, cur = [], None
    for line in lines:
        line = line.strip()
        m = HEAD.match(line)
        if m and 1000 <= int(m.group(1)) <= 6999 and len(m.group(2)) <= 12:
            if cur:
                entries.append(cur)
            cur = {'code': m.group(1), 'name': m.group(2), 'detail': [],
                   'balance': ''}
            continue
        if cur is not None:
            cur['detail'].append(line)
            if '期末' in line and '余额' in line and not cur['balance']:
                joined = ''.join(cur['detail'][-3:])
                hit = BALANCE.search(joined)
                if hit:
                    cur['balance'] = hit.group(1).strip()
    if cur:
        entries.append(cur)

    rows = []
    for e in entries:
        detail = ''.join(x for x in e['detail'] if x)
        scope = ''
        m = re.search(r'本科目核算([^。]+)。', detail)
        if m:
            scope = m.group(1).strip()
        rows.append({'code': e['code'], 'name': e['name'],
                     'scope': scope, 'balance': e['balance']})
    OUT.write_text('# 从《会计科目和主要账务处理》(2006 附录) 抽出的核算内容与余额含义\n'
                   '# 用于推导/复核二级类别(会计分类): 看"期末余额反映什么", 不看编码段落\n'
                   + yaml.safe_dump(rows, allow_unicode=True, sort_keys=False), encoding='utf-8')
    with_scope = sum(1 for r in rows if r['scope'])
    with_balance = sum(1 for r in rows if r['balance'])
    print('科目 %d 条, 有核算内容 %d, 有余额说明 %d' % (len(rows), with_scope, with_balance))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
