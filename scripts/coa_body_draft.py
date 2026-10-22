# -*- coding: utf-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""COA 本体生成器：把 20 套制度的科目表归并成"科目本体 + 各期映射"。

**已冻结（2026-10-22）**：`body.yaml` 现在是权威源。它里面有两类本脚本还不会输出的内容——
2027/2029/2030 三档换码别名（`tier` 段）与 238 条的二级/三级类别（`sub_category`/`tertiary`），
重跑会静默清空。脚本保留了「检测到 tier 段即拒绝运行」的护栏。
要解冻，先把 `code_aliases.yaml`、`sub_categories.yaml` 的合并与 `liquidity` 规则写进来，
并验证重建结果与现有 `body.yaml` 逐条等价。

三条规则（都是踩过坑之后定下来的）：
1. **按名称归并**：名称是身份，编码只是载体；同名跨制度天然是同一条本体。
2. **同码只在同一制度内、时间不重叠时合并**：1501 持有至到期(→2017) 与 债权投资(2018→)
   是分段更名；而 2001 的 1221 包装物 与 CAS 的 1221 其他应收款 是两个科目。
3. **跨制度同码不同科目，自主新增本体码**：COA 是我们自己的，保留原科目与编码，
   给撞码的那条分配一个该大类下未占用的新号，登记到 coa_code_extensions.yaml。

用法(仓库根执行): python scripts/coa_body_draft.py
产出: labs/sta/data/coa/body.yaml、docs/finance/coa_body_pending.yaml、
      docs/finance/coa_code_extensions.yaml
"""
from __future__ import annotations

import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'labs'))

from sta.contracts import Book          # noqa: E402

PREF = ('zhunze_2007', 'qiye_kuaiji_2001')
SECTIONS = {'1': ('资产', '借'), '2': ('负债', '贷'), '3': ('共同', '双向'),
            '4': ('所有者权益', '贷'), '5': ('成本', '借'), '6': ('损益', '双向')}
OUT_COA = ROOT / 'labs' / 'sta' / 'data' / 'coa'
LEVELS = {k: tuple(v) for k, v in (yaml.safe_load(
    (ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'sub_categories.yaml').read_text(encoding='utf-8')) or {}).items()}


def liquidity(code: str) -> str:
    """报表属性(流动/非流动): 与会计分类分开, 由编码段推。"""
    if code[0] == '1':
        if code in ('1481', '1482'):
            return '流动资产'
        return '流动资产' if int(code) < 1505 else '非流动资产'
    if code[0] == '2':
        return '流动负债' if int(code) < 2505 else '非流动负债'
    return {'3': '共同类', '4': '所有者权益', '5': '成本', '6': '损益'}.get(code[0], '')


HEAD = ('# COA 科目本体\n'
        '# 第一层是数字大类 1 资产 / 2 负债 / 3 共同 / 4 所有者权益 / 5 成本 / 6 损益;\n'
        '#   大类本身也是科目节点(is_group), 每个大类下有「其他」兜底(is_default)。\n'
        '# 第二层是本体码 → 科目(map, 同一级不会重复)。\n'
        '# 编码以 2021 口径为本体码; 2027 只换码不换名, 作为同一 map 的后续段(按日期取)。\n'
        '# 每条: name / category / sub_category(会计分类) / tertiary / liquidity(报表属性) /\n'
        '#       direction / pl_class / scope / keywords / map{制度: [{code, name, from}]}\n')


def norm(name: str) -> str:
    return name.replace('帐', '账').replace(' ', '').strip()


def main() -> int:
    book = Book.load()
    # 护栏: body.yaml 里已有带 tier 的分档别名段时, 拒绝重跑 —— 本生成器不产出这类段,
    # 直接覆盖会把 1462/2205 的 2027/2029/2030 段静默抹掉(A181 只比制度起始日, 抓不到)。
    # 正确做法是先把别名迁到 data/coa/code_aliases.yaml, 由生成器合并进来。
    _cur = yaml.safe_load((OUT_COA / 'body.yaml').read_text(encoding='utf-8')) or {}
    _has_tier = False
    for _node in _cur.values():
        for _item in _node.values():
            if not isinstance(_item, dict):
                continue
            for _entries in (_item.get('map') or {}).values():
                for _e in _entries:
                    if isinstance(_e, dict) and _e.get('tier'):
                        _has_tier = True
    if _has_tier:
        raise SystemExit('body.yaml 里已有带 tier 的分档别名段, 重跑会抹掉; 先迁到 code_aliases.yaml')
    truth = {(r.id, a.code, a.name): a for r in book.regimes for a in book.coa_of(r.id)}
    span_of = {(r.id, a.code, a.name): a.span for r in book.regimes for a in book.coa_of(r.id)}

    groups = defaultdict(list)
    for regime in book.regimes:
        for account in book.coa_of(regime.id):
            groups[norm(account.name)].append((regime.id, account))

    bodies, pending = [], []
    for _name, items in sorted(groups.items()):
        by_regime = defaultdict(list)
        for regime_id, account in items:
            by_regime[regime_id].append(account)
        canon = next((by_regime[p][0] for p in PREF if p in by_regime), items[-1][1])
        code = canon.code if len(canon.code) == 4 else ''
        body = {
            'code': code, 'name': canon.name, 'category': canon.category,
            'direction': canon.direction, 'pl_class': canon.pl_class,
            'liquidity': liquidity(code) if code else '',
            'sub_category': LEVELS.get(canon.name, ('', ''))[0],
            'tertiary': LEVELS.get(canon.name, ('', ''))[1],
            'scope': '通用' if 'zhunze_2007' in by_regime or len(by_regime) > 2 else next(iter(by_regime)),
            'keywords': sorted({a.name for _r, a in items} - {canon.name}),
            'regimes': sorted(by_regime),
            'map': {r: [{'code': a.code, 'name': a.name, 'from': str(a.span.start)}
                        for a in by_regime[r]] for r in sorted(by_regime)},
        }
        (bodies if code else pending).append(body)

    # 同码合并：同制度 + 时间不重叠 = 分段更名
    def disjoint(a: dict, b: dict) -> bool:
        shared = set(a['map']) & set(b['map'])
        if not shared:
            return False
        for regime in shared:
            for e1 in a['map'][regime]:
                for e2 in b['map'][regime]:
                    s1 = span_of.get((regime, e1['code'], e1['name']))
                    s2 = span_of.get((regime, e2['code'], e2['name']))
                    if s1 is None or s2 is None:
                        continue
                    end1, end2 = s1.end or date.max, s2.end or date.max
                    if s1.start <= end2 and s2.start <= end1:
                        return False
        return True

    merged = {}
    for body in bodies:
        key = body['code']
        current = merged.get(key)
        if current is None:
            merged[key] = body
        elif disjoint(current, body):
            current['regimes'] = sorted(set(current['regimes']) | set(body['regimes']))
            for regime, entries in body['map'].items():
                current['map'].setdefault(regime, []).extend(entries)
            current['keywords'] = sorted(set(current['keywords']) | {body['name']} | set(body['keywords']))
            latest = max((e['from'], e['name']) for entries in current['map'].values() for e in entries)
            current['name'] = latest[1]
            current['keywords'] = [k for k in current['keywords'] if k != latest[1]]
        else:
            pending.append(body)          # 同码不同科目：下一步扩码

    # 扩码：撞码的另一条自主新增本体码(该大类最大号 +1)，原有科目与编码不动
    extensions = {}
    taken = set(merged)
    for body in pending:
        if not body.get('code'):
            continue
        code = body['code']
        if code in merged:
            section = code[0]
            used = [int(c) for c in taken if c[0] == section]
            body['code'] = str(max(used) + 1)
            extensions[body['name']] = [code, body['code']]
            taken.add(body['code'])
    bodies = [b for b in list(merged.values()) + pending if b.get('code')]

    # 剪枝：map 段落必须与该制度科目表里的"码 + 名称"对得上(剔除合并时串进来的别家段)
    for body in bodies:
        for regime, entries in list(body['map'].items()):
            keep = [e for e in entries if (regime, e['code'], e['name']) in truth]
            if keep:
                body['map'][regime] = keep
            else:
                body['map'].pop(regime)
        body['map'] = {r: v for r, v in body['map'].items() if v}
    bodies = [b for b in bodies if b['map']]

    bodies.sort(key=lambda b: (b['code'], b['name']))
    sectioned = {}
    for body in bodies:
        num = body['code'][0]
        name, direction = SECTIONS[num]
        node = sectioned.setdefault(num, {'name': name, 'category': name, 'direction': direction,
                                          'level': '一级', 'is_group': True, 'fallback': '其他'})
        node[body['code']] = {'name': body['name'], 'category': body['category'],
                              'direction': body['direction'], 'pl_class': body['pl_class'],
                              'sub_category': body['sub_category'], 'tertiary': body['tertiary'],
                              'liquidity': body['liquidity'],
                              'scope': body['scope'], 'keywords': body['keywords'],
                              'map': body['map']}
    for num, node in sectioned.items():
        node.setdefault('其他', {'name': '其他', 'category': node['name'],
                                 'direction': node['direction'], 'level': '一级',
                                 'is_default': True, 'keywords': [], 'map': {}})

    (OUT_COA / 'body.yaml').write_text(
        HEAD + yaml.safe_dump(sectioned, allow_unicode=True, sort_keys=False), encoding='utf-8')
    (ROOT / 'docs' / 'finance' / 'coa_body_pending.yaml').write_text(
        chr(10).join(['# 待定编号的本体条目', yaml.safe_dump(pending, allow_unicode=True, sort_keys=False)]),
        encoding='utf-8')
    (ROOT / 'docs' / 'finance' / 'coa_code_extensions.yaml').write_text(
        chr(10).join(['# 自主新增的本体码: 原码被另一科目占用时给这条分配新号',
                      '# 科目名称: [原码, 本体新码]',
                      yaml.safe_dump(extensions, allow_unicode=True, sort_keys=False)]),
        encoding='utf-8')

    print('本体 %d 条, 待定 %d 条, 扩码 %d 个' % (len(bodies), len(pending), len(extensions)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
