# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""COA 本体生成器：把 20 套制度的科目表归并成"科目本体 + 各期映射"。

**已解冻（2026-10-22）**：本脚本现在会输出三类此前手写的内容——
2027/2029/2030 三档换码别名（从 `code_aliases.yaml` 合并进 `map`，带 `tier` 段）、
238 条的二级/三级类别（取自 `sub_categories.yaml`）、报表属性 `liquidity`（按编码段推）。
护栏保留但改了判据：重建结果里的 `tier` 段若少于原 `body.yaml`，直接报错退出，
不再静默覆盖。重建后应与原文件逐条等价（见 A188）。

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

from sta.contracts import Book

PREF = ('zhunze_2007', 'qiye_kuaiji_2001')
# 还没有二级/三级类别的制度: 纳入前先补类别, 否则 body 会留空类别(生成器不替人猜分类)。
# 2026-10-22 已清空: 证券两段 + 保险中介都补了类别。
EXCLUDE_REGIMES: set[str] = {'geti_1997'}
# geti_1997 个体工商户不是企业主体: 业主投资/本年应税所得/留存利润 这套口径与企业和 CAS
# 不是同一套语义体系, 强行并入会污染企业本体; 它的科目由 A214 单独守。

# 科目改名但本体是同一个的, 归并到规范名(否则 现金/库存现金、应收款项/应收账款 会各占一条本体,
# 还可能因为编码相同触发扩码)。只收"同一概念的文字差异", 不替人做经济实质判断。
NAME_ALIAS = {
    '现金': '库存现金', '应收款项': '应收账款', '应付款项': '应付账款',
    '应交税金及附加': '应交税费', '实收资本或股本': '实收资本',
    # 应付利润 不并到应付股利: 1993 外商投资企业制度里 241 应付利润 与 243 应付股利 同时存在,
    # 该制度把两者当不同科目; 其余制度只是改名。并了会让同一制度两码抢一个本体节点。
    '质押借款': '短期借款', '清算备付金': '结算备付金', '长期债券投资': '长期债权投资',
    '投资风险准备': '长期投资减值准备', '受托资产': '受托投资',
    '待转发行费用': '待转承销费用', '证券发行': '证券承销',
    '买入返售证券': '买入返售金融资产', '卖出回购证券款': '卖出回购金融资产款',
    '代买卖证券款': '代理买卖证券款', '代发行证券款': '代理承销证券款',
    '承销证券款': '代理承销证券款', '代兑付债券': '代理兑付证券',
    '代兑付债券款': '代理兑付证券款', '手续费收入': '手续费及佣金收入',
    '手续费支出': '手续费及佣金支出', '营业税金及附加': '税金及附加',
    '自营证券': '交易性金融资产', '交易保证金': '存出保证金',
}
SECTIONS = {'1': ('资产', '借'), '2': ('负债', '贷'), '3': ('共同', '双向'),
            '4': ('所有者权益', '贷'), '5': ('成本', '借'), '6': ('损益', '双向')}
OUT_COA = ROOT / 'labs' / 'sta' / 'data' / 'coa'
LEVELS = {k: tuple(v) for k, v in (yaml.safe_load(
    (ROOT / 'labs' / 'sta' / 'data' / 'coa' / 'sub_categories.yaml').read_text(encoding='utf-8')) or {}).items()}


def liquidity(code: str) -> str:
    """报表属性(流动/非流动): 与会计分类分开, 由编码段推。

    :param code: 科目编码
    :return: 报表属性; 非资产负债类科目给空串
    """
    if code[0] == '1':
        if code in ('1481', '1482'):
            return '流动资产'
        return '流动资产' if int(code) < 1505 else '非流动资产'
    if code[0] == '2':
        return '流动负债' if int(code) < 2505 else '非流动负债'
    return {'3': '共同类', '4': '所有者权益', '5': '成本', '6': '损益'}.get(code[0], '')


HEAD = "# COA 科目本体\n# 第一层是数字大类 1 资产 / 2 负债 / 3 共同 / 4 所有者权益 / 5 成本 / 6 损益;\n#   大类本身也是科目节点(is_group), 每个大类下有「其他」兜底(is_default)。\n# 第二层是**科目名称**（身份）→ 科目(map, 同一大类下名称唯一)。\n# code 只是载体: 近年制度给 4 位, 1993 行业制度给 3 位(只在制度内唯一);\n#   换码不换名作为同一 map 的后续段(按日期取), 不新开节点。\n# 每条: name / category / sub_category(会计分类) / tertiary / liquidity(报表属性) /\n#       direction / pl_class / scope / keywords / map{制度: [{code, name, from}]}\n"


def norm(name: str) -> str:
    """统一科目名写法: 「帐」归「账」、去空格。

    :param name: 科目名
    :return: 归一后的名字
    """
    return name.replace('帐', '账').replace(' ', '').strip()


def main() -> int:
    """重建本体档案: 由 code_aliases.yaml 汇总各制度科目, 输出 body.yaml。

    :return: 退出码, 正常为 0
    """
    book = Book.load()
    # 护栏: 原 body.yaml 里的 tier 段数必须能由 code_aliases.yaml 重建出来, 少了就拒跑
    _cur = yaml.safe_load((OUT_COA / 'body.yaml').read_text(encoding='utf-8')) or {}
    _old_tiers = sum(1 for _node in _cur.values() for _item in _node.values()
                     if isinstance(_item, dict)
                     for _entries in (_item.get('map') or {}).values()
                     for _e in _entries if isinstance(_e, dict) and _e.get('tier'))
    _aliases = yaml.safe_load((OUT_COA / 'code_aliases.yaml').read_text(encoding='utf-8')) or {}
    _new_tiers = sum(len(v) for v in _aliases.values())
    if _new_tiers < _old_tiers:
        raise SystemExit('code_aliases.yaml 只有 %d 段, 少于 body.yaml 现有的 %d 段, 拒绝覆盖'
                         % (_new_tiers, _old_tiers))
    regimes = [r for r in book.regimes if r.id not in EXCLUDE_REGIMES]
    truth = {(r.id, a.code, a.name): a for r in regimes for a in book.coa_of(r.id)}
    span_of = {(r.id, a.code, a.name): a.span for r in regimes for a in book.coa_of(r.id)}

    groups = defaultdict(list)
    for regime in regimes:
        for account in book.coa_of(regime.id):
            groups[norm(NAME_ALIAS.get(account.name, account.name))].append((regime.id, account))

    bodies, pending = [], []
    for _name, items in sorted(groups.items()):
        by_regime = defaultdict(list)
        for regime_id, account in items:
            by_regime[regime_id].append(account)
        canon = next((by_regime[p][0] for p in PREF if p in by_regime), items[-1][1])
        code = canon.code            # 载体码可以是 3 位(1993 行业制度)或 4 位, 不参与身份判定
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
        """判断两条本体在同一制度内是否时段互斥。

        :param a: 一条本体, 含 map
        :param b: 另一条本体, 含 map
        :return: 无重叠为 True
        """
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

    def merge_key(body: dict) -> str:
        """4 位码可作合并键(同码分段更名); 3 位码只在制度内唯一, 跨行业会重码, 按名称当键。

        :param body: 一条本体
        :return: 合并键
        """
        code = body['code']
        return code if len(code) == 4 else 'name:' + body['name']

    merged = {}
    for body in bodies:
        key = merge_key(body)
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

    # 换码别名: 同一科目在 2027/2029/2030 三档换码, 作为 zhunze_2007 段里的后续条目
    alias_by_name = {norm(k): v for k, v in (_aliases or {}).items()}
    for body in bodies:
        for old_code, new_code, start, tier in alias_by_name.get(norm(body['name']), ()):
            entries = body['map'].setdefault('zhunze_2007', [])
            if any(e.get('code') == str(new_code) and e.get('from') == str(start) for e in entries):
                continue
            entries.append({'code': str(new_code), 'name': body['name'],
                            'from': str(start), 'tier': str(tier)})

    bodies.sort(key=lambda b: (b['code'], b['name']))
    sectioned = {}
    for body in bodies:
        num = body['code'][0]
        name, direction = SECTIONS[num]
        node = sectioned.setdefault(num, {'name': name, 'category': name, 'direction': direction,
                                          'level': '一级', 'is_group': True, 'fallback': '其他'})
        node[body['name']] = {'code': body['code'], 'name': body['name'],
                              'category': body['category'],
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
    levels_pending = sorted(b['name'] for b in bodies if not b['sub_category'])
    (ROOT / 'docs' / 'finance' / 'coa_body_levels_pending.yaml').write_text(
        chr(10).join(['# 尚未定二级/三级类别的本体科目(生成器不替人猜语义分类)',
                      '# A188 要求: 每条要么在 sub_categories.yaml 里有类别, 要么列在这里',
                      yaml.safe_dump(levels_pending, allow_unicode=True, sort_keys=False)]),
        encoding='utf-8')

    (ROOT / 'docs' / 'finance' / 'coa_body_pending.yaml').write_text(
        chr(10).join(['# 同码撞车的留档：这些科目撞了别人的码, 已按大类最大号自主扩码(见 coa_code_extensions.yaml)',
                      yaml.safe_dump(pending, allow_unicode=True, sort_keys=False)]),
        encoding='utf-8')
    (ROOT / 'docs' / 'finance' / 'coa_code_extensions.yaml').write_text(
        chr(10).join(['# 自主新增的本体码: 原码被另一科目占用时给这条分配新号',
                      '# 科目名称: [原码, 本体新码]',
                      yaml.safe_dump(extensions, allow_unicode=True, sort_keys=False)]),
        encoding='utf-8')

    print('本体 %d 条, 待定 %d 条, 扩码 %d 个, 待分类 %d 条'
          % (len(bodies), len(pending), len(extensions), len(levels_pending)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
