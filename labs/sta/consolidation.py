# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""合并口径的报表主体。

合并报表是"给谁看"决定的: 同一组会计主体, 给加纳管理层看用 GHS, 给中国集团看用 CNY。
所以**列报币种属于合并口径(报表主体), 不属于会计主体** —— 会计主体只持有记账本位币。

`secondary_currency` 用于双币列示: 主币之外再给一套折算数(通常是集团本位币)。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Sequence
import warnings

import yaml

from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated, consolidated_summary
from .ownership import (GroupOwnership, acquisition_edges, effective_stakes,
                        investment_in_children, load_ownership)
from .translation import close_rate, translate_balances

CONSOLIDATIONS_PATH = Path(__file__).parent / 'data' / 'consolidations.yaml'


@dataclass(frozen=True)
class Consolidation:
    id: str
    name: str
    presentation_currency: str
    secondary_currency: str | None
    members: tuple[str, ...]


def load_consolidations(path: Path = CONSOLIDATIONS_PATH) -> List[Consolidation]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
    return [Consolidation(id=str(r['id']), name=str(r['name']),
                          presentation_currency=str(r['presentation_currency']),
                          secondary_currency=(str(r['secondary_currency'])
                                              if r.get('secondary_currency') else None),
                          members=tuple(str(x) for x in (r.get('members') or ())))
            for r in raw]


def members_missing(spec: Consolidation, entity_ids) -> List[str]:
    """合并范围里在本账套中不存在的主体; 空列表表示范围可用。

    虚拟合并(成员在别的系统里)不能靠"过滤后为空"糊过去 —— 调用方要么补齐账套,
    要么显式报错, 否则会出一张全是零的合并报表。
    """
    known = set(entity_ids)
    return [member for member in spec.members if member not in known]


def dual(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
         spec: Consolidation) -> dict:
    """按合并口径出两套合并试算: 列报币种 + 可选的第二币种。"""
    primary = consolidated(ledgers, book=book, day=day, fx=fx,
                           target=spec.presentation_currency)
    secondary = (consolidated(ledgers, book=book, day=day, fx=fx,
                              target=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'id': spec.id, 'name': spec.name,
            'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}


def dual_summary(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
                 spec: Consolidation) -> dict:
    primary = consolidated_summary(book, ledgers, docs, day, fx=fx,
                                   presentation=spec.presentation_currency)
    secondary = (consolidated_summary(book, ledgers, docs, day, fx=fx,
                                      presentation=spec.secondary_currency)
                 if spec.secondary_currency else None)
    return {'presentation_currency': spec.presentation_currency,
            'secondary_currency': spec.secondary_currency,
            'primary': primary, 'secondary': secondary}


def allocate(book: Book, ledgers: dict, spec: Consolidation, day: date,
             fx=None, ownership: GroupOwnership | None = None,
             period=None, currency: str | None = None) -> dict:
    """按股权图拆"归母/少数股东": 全额并表, 再按有效持股分配损益与权益。

    根节点有账簿时, 自身余额一并纳入, 并扣除它对子公司的长期股权投资;
    根节点是虚拟节点时, 没有自身余额与投资可扣 —— 两者用同一个公式:
        合并权益 = Σ成员权益 − Σ母公司投资
        少数股东权益 = Σ(成员权益 × 少数股东比例)
        归母权益 = 合并权益 − 少数股东权益
    """
    from .statements import balance_sheet, income_statement

    groups = ({ownership.group: ownership} if ownership is not None
              else load_ownership())
    group: GroupOwnership | None = groups.get(spec.id)
    if group is None:
        raise ValueError('合并口径 %s 没有股权图' % spec.id)
    missing = members_missing(spec, ledgers)
    if missing:
        raise ValueError('合并口径 %s 的成员 %s 不在本账套'
                         % (spec.id, ', '.join(missing)))
    target = currency or spec.presentation_currency
    stakes = effective_stakes(group, day)
    participants = {}
    for member in spec.members:
        if member == group.root:
            continue
        stake = stakes.get(member, Decimal('0.00'))
        if stake <= 0:
            disposed = any(e.child == member and e.span.end is not None
                           and e.span.end < day for e in group.edges)
            if disposed:
                continue
            raise ValueError('%s 在股权图中没有有效持股路径' % member)
        participants[member] = stake
    if group.root in ledgers:
        participants[group.root] = Decimal('1')

    # 处置成员仍要并入处置日前的损益与少数股东损益, 只是不再进期末权益
    profit_participants = dict(participants)
    until_by = {}
    for member in spec.members:
        if member in profit_participants:
            continue
        ends = [e.span.end for e in group.edges
                if e.child == member and e.span.end is not None and e.span.end < day]
        if not ends:
            continue
        until = max(ends)
        stake_at = effective_stakes(group, until).get(member, Decimal('0.00'))
        if stake_at > 0:
            profit_participants[member] = stake_at
            until_by[member] = until

    profit = period_profit = Decimal('0.00')
    parent_profit = nci_profit = Decimal('0.00')
    parent_period = nci_period = Decimal('0.00')
    rows = {}
    for entity_id, stake in profit_participants.items():
        ledger = ledgers[entity_id]
        since = acquisition_since(spec, entity_id, day, ownership=group)
        income = income_statement(book, ledger, day.year, day.month,
                                  target, fx, period=period, since=since,
                                  until=until_by.get(entity_id))
        income_totals = dict((r.label, r.amount) for r in income.totals)
        member_profit = income_totals['净利润(本年累计)']
        member_period = income_totals['净利润(本期)']
        sheet = balance_sheet(book, ledger, day, target, fx)
        member_equity = dict((r.label, r.amount) for r in sheet.totals)['所有者权益合计']
        profit += member_profit
        period_profit += member_period
        parent_profit += member_profit * stake
        nci_profit += member_profit * (Decimal('1') - stake)
        parent_period += member_period * stake
        nci_period += member_period * (Decimal('1') - stake)
        rows[entity_id] = {'stake': stake, 'profit': member_profit,
                           'equity': member_equity}

    book_value = worksheet(book, ledgers, spec, day, fx, ownership=group,
                           currency=target)
    investment = book_value['investment']
    total_equity = book_value['total']
    nci_equity = book_value['nci']

    # 负商誉在购买日计入损益; 只在本期/本年取得时进入利润表
    bargain = book_value['bargain']
    if period is None:
        p_start = date(day.year, day.month, 1)
        p_end = day
    else:
        p_start, p_end = period.start, period.end
    starts = [e.span.start for e in acquisition_edges(group, day)]
    gain_ytd = bargain if any(d >= date(day.year, 1, 1) for d in starts) else Decimal('0.00')
    gain_cur = bargain if any(p_start <= d <= p_end for d in starts) else Decimal('0.00')
    profit += gain_ytd
    period_profit += gain_cur
    parent_profit += gain_cur if gain_cur else gain_ytd

    # 商誉减值: 完整商誉下少数股东同样承担, 归母只承担自己那份份额
    def parent_part(edge) -> Decimal:
        return edge.stake / Decimal('100') if edge.nci_basis == 'fair_value' else Decimal('1')

    impaired_ytd = [e for e in acquisition_edges(group, day)
                    if e.impairment_date is not None
                    and date(day.year, 1, 1) <= e.impairment_date <= day]
    impaired_cur = [e for e in impaired_ytd if p_start <= e.impairment_date <= p_end]
    impair_ytd = sum((e.impairment for e in impaired_ytd), Decimal('0.00'))
    impair_cur = sum((e.impairment for e in impaired_cur), Decimal('0.00'))
    impair_ytd_parent = sum((e.impairment * parent_part(e) for e in impaired_ytd),
                            Decimal('0.00'))
    impair_cur_parent = sum((e.impairment * parent_part(e) for e in impaired_cur),
                            Decimal('0.00'))
    profit -= impair_ytd
    period_profit -= impair_cur
    parent_profit -= impair_ytd_parent
    parent_period -= impair_cur_parent
    parent_profit = money(parent_profit)
    nci_profit = money(profit - parent_profit)
    parent_period = money(parent_period)
    nci_period = money(period_profit - parent_period)
    return {
        'group': spec.id, 'root': group.root, 'as_of': day.isoformat(),
        'currency': target,
        'participants': rows,
        'profit': {'total': money(profit), 'parent': parent_profit, 'nci': nci_profit,
                   'bargain': gain_ytd, 'impairment': impair_ytd},
        'profit_period': {'total': money(period_profit), 'parent': parent_period,
                          'nci': nci_period, 'bargain': gain_cur,
                          'impairment': impair_cur},
        'equity': {'investment': money(investment), 'total': total_equity,
                   'parent': book_value['parent'], 'nci': nci_equity},
    }


def _equity_items(book: Book, ledger: Ledger, day: date, fx,
                  target: str, rate_day: date | None = None) -> tuple[dict, Decimal]:
    """单主体权益科目(贷方为正)与外币报表折算差额。"""
    balances, reserve = translate_balances(book, ledger, day, fx, target, rate_day)
    accounts = {a.code: a for a in ledger.coa(book, day)}
    items = {}
    for (code, _sub), amount in balances.items():
        account = accounts.get(code)
        if account is None or account.category != '所有者权益':
            continue
        value = -amount
        if value != 0:
            items[code] = (account.name, value)
    return items, -reserve


def acquisition_since(spec: Consolidation, child: str, day: date,
                      ownership: GroupOwnership | None = None) -> date | None:
    """成员在购买法下的并表起点; 同一控制/账面价值返回 None(按年初)。"""
    groups = ({ownership.group: ownership} if ownership is not None
              else load_ownership())
    group = groups.get(spec.id)
    if group is None:
        return None
    dates = [e.span.start for e in group.edges
             if e.child == child and e.method == 'acquisition' and e.span.covers(day)]
    return max(dates) if dates else None


def attribute_components(book: Book, ledgers: dict, group: GroupOwnership,
                         participants: dict, acquired_on: dict, day: date, fx,
                         target: str, investment_at) -> dict:
    """按功能货币归属归母权益成分, 再折成列报币种。

    每个主体先取**本币**权益成分, 减去取得日成分(只对下属于实体的节点), 再按该成分
    自己的汇率折一次: 实收资本走历史汇率, 其余走期末汇率。于是:

    - 取得日净资产按**取得日汇率固化**, 取得日之后的变动才进合并权益;
    - 跨币种时不会把"功能货币下的权益变动"直接乘持股比例 —— 先在本币里拆干净, 再折;
    - 外币报表折算差额单独归属, 并剔除被抵销内部投资自身的折算差: 同一笔汇率变动
      已经通过子公司净资产的重新折算确认过一次, 不剔除就是重复计量;
    - 单层/同币种时折算率为 1、没有内部投资可剔, 自然退化成直接取数, 不需要分支。
    """
    from .translation import CAPITAL, capital_date, close_rate

    out: dict = {}

    def add(code: str, name: str, amount: Decimal) -> None:
        if not amount:
            return
        slot = out.setdefault(code, [name, Decimal('0.00')])
        slot[1] = money(slot[1] + amount)

    for node, stake in participants.items():
        ledger = ledgers.get(node)
        if ledger is None:
            continue
        source = getattr(ledger, 'currency', 'CNY')
        accounts = {a.code: a for a in ledger.coa(book, day)}
        now_fc = _equity_fc(ledger, accounts, day)
        acq = acquired_on.get(node)
        acq_fc = _equity_fc(ledger, accounts, acq) if acq else {}

        for code, (name, value) in now_fc.items():
            delta = value - acq_fc.get(code, (name, Decimal('0.00')))[1]
            if not delta:
                continue
            account = accounts.get(code)
            rate = Decimal('1')
            if source != target:
                since = (capital_date(ledger, code)
                         if account is not None and account.name == CAPITAL else None)
                rate = close_rate(fx, since or day, source, target)
            add(code, name, stake * delta * rate)

        # 折算差额: 取期末累计, 剔除被抵销投资自身的折算差, 再减去取得日同口径。
        # 例: P(CNY)→S1(USD) 80%、S1→S2(USD) 70%, S1 的 CTA 50 里有 35 是对 S2 投资的
        # 折算差, 剔除后只剩 15(货币性项目); OCI = 0.8×15 + 0.56×50 = 12 + 28 = 40
        _, cta_now = _equity_items(book, ledger, day, fx, target)
        inv_fx = sum((investment_at(edge, day) - (edge.investment or Decimal('0.00'))
                      for edge in group.edges
                      if edge.parent == node and edge.span.covers(day)),
                     Decimal('0.00'))
        if acq:
            _, cta_acq = _equity_items(book, ledger, acq, fx, target)
            inv_acq = sum((investment_at(edge, acq) - (edge.investment or Decimal('0.00'))
                           for edge in group.edges
                           if edge.parent == node and edge.span.covers(acq)),
                          Decimal('0.00'))
        else:
            cta_acq = inv_acq = Decimal('0.00')
        add('OCI-FX', '外币报表折算差额', stake * (cta_now - inv_fx - cta_acq + inv_acq))

        # 取得日净资产按取得日汇率固化: 它在取得日汇率与当期汇率之间的差归 OCI,
        # 不能留在合并价差里。实收资本本来就走历史汇率, 这里只处理其余成分。
        if acq and source != target:
            held = sum((value for code, (_name, value) in acq_fc.items()
                        if code in accounts and accounts[code].name != CAPITAL),
                       Decimal('0.00'))
            if held:
                add('OCI-FX', '外币报表折算差额',
                    stake * held * (close_rate(fx, day, source, target)
                                    - close_rate(fx, acq, source, target)))
    return out


def _equity_fc(ledger: Ledger, accounts: dict, day: date) -> dict:
    """本币口径的权益科目余额(贷方为正), 按科目汇总。"""
    out: dict = {}
    for (code, _sub), amount in ledger.trial_balance(day).items():
        account = accounts.get(code)
        if account is None or account.category != '所有者权益':
            continue
        value = -amount
        if value:
            out[code] = (account.name, out.get(code, (account.name, Decimal('0.00')))[1] + value)
    return out


class BookValueDivergence(UserWarning):
    """账面价值法的前提被打破: 折价收购把非商誉成分塞进了合并价差。"""


def check_book_value(book: Book, ledgers: dict, children: dict, day: date, fx,
                     target: str, discount: Decimal = Decimal('0.10'),
                     premium: Decimal = Decimal('0.20')) -> list:
    """book_value 边的前提是"投资 ≈ 持股 × 取得日净资产"。

    折价与溢价是两种后果, 不能一刀切:

    - **折价**(投资 < 应享净资产)会把差额直接抬进合并权益, 「合并价差」因此混进
      非商誉成分 → 发 `BookValueDivergence` 告警, 建议改用购买法并给出 INA;
    - **溢价**只是商誉大一点, 合并价差本身是干净的 → 只在诊断列表里记一条, 不告警。

    两个阈值都按应享净资产的百分比给, 调用方可调。只对 book_value 边且给了
    investment 的边计算, 购买法/同一控制边不进入这里。
    """
    out = []
    for rows in children.values():
        for edge in rows:
            if edge.method != 'book_value' or not edge.investment:
                continue
            child = ledgers.get(edge.child)
            if child is None:
                continue
            items, oci = _equity_items(book, child, edge.span.start, fx, target)
            equity = sum((v for _, v in items.values()), Decimal('0.00')) + oci
            expected = money(equity * edge.stake / Decimal('100'))
            if not expected:
                continue
            dev = money(edge.investment - expected)
            ratio = float(dev / expected)
            head = ('book_value 边 %s->%s: 投资 %s, 应享有取得日净资产 %s(持股 %s%%), 偏差 %+.1f%%'
                    % (edge.parent, edge.child, money(edge.investment), expected,
                       edge.stake, ratio * 100))
            if dev < 0 and -dev > abs(expected) * discount:
                message = head + '; 折价收购会把差额抬进合并权益, 建议改用购买法并给出可辨认净资产公允价值'
                out.append({'edge': '%s->%s' % (edge.parent, edge.child),
                            'kind': 'discount', 'message': message})
                warnings.warn(message, BookValueDivergence, stacklevel=3)
            elif dev > 0 and dev > abs(expected) * premium:
                out.append({'edge': '%s->%s' % (edge.parent, edge.child),
                            'kind': 'premium',
                            'message': head + '; 溢价计入商誉, 合并价差本身不受影响'})
    return out


def worksheet(book: Book, ledgers: dict, spec: Consolidation, day: date,
              fx=None, ownership: GroupOwnership | None = None,
              currency: str | None = None) -> dict:
    """合并权益工作底稿: 自下而上抵销投资, 算归母与少数股东。

    对每个节点: 调整后权益 = 自身权益 + Σ(持股 × 子公司调整后权益 − 投资)。
    子公司的少数股东按 (1−持股) × 子公司调整后权益计算, 并逐层累加。
    这样多层持股不会把子公司的投资重复计入, 也不会漏掉间接少数股东。
    """
    groups = ({ownership.group: ownership} if ownership is not None
              else load_ownership())
    group = groups.get(spec.id)
    if group is None:
        raise ValueError('合并口径 %s 没有股权图' % spec.id)
    missing = members_missing(spec, ledgers)
    if missing:
        raise ValueError('合并口径 %s 的成员 %s 不在本账套'
                         % (spec.id, ', '.join(missing)))
    target = currency or spec.presentation_currency
    stakes = effective_stakes(group, day)
    participants = {}
    for member in spec.members:
        if member == group.root:
            continue
        stake = stakes.get(member, Decimal('0.00'))
        if stake <= 0:
            disposed = any(e.child == member and e.span.end is not None
                           and e.span.end < day for e in group.edges)
            if disposed:
                continue
            raise ValueError('%s 在股权图中没有有效持股路径' % member)
        participants[member] = stake
    root_has_ledger = group.root in ledgers
    participants[group.root] = Decimal('1')      # 虚拟根也要参与图遍历

    children = {}
    for edge in group.edges:
        if not edge.span.covers(day):
            continue
        if edge.parent in participants and edge.child in participants:
            children.setdefault(edge.parent, []).append(edge)

    cache = {}

    # 持有方是外币主体时, 长期投资在报表上按期末汇率折算; 抵销必须用折算后的金额,
    # 否则资产里那笔投资消不干净, 资产与权益对不上
    holder_ccy = {e: getattr(l, 'currency', 'CNY') for e, l in ledgers.items()}

    def investment_at(edge, when: date) -> Decimal:
        base = edge.investment or (edge.consideration if edge.method == 'acquisition'
                                   else Decimal('0.00')) or Decimal('0.00')
        ccy = holder_ccy.get(edge.parent)
        if not base or ccy is None or ccy == target or fx is None:
            return base
        return money(base * close_rate(fx, when, ccy, target)
                     / close_rate(fx, edge.span.start, ccy, target))

    def visit(node: str, path: tuple) -> tuple:
        if node in path:
            raise ValueError('股权图存在环: %s' % ' -> '.join(path + (node,)))
        if node not in cache:
            items, oci = (_equity_items(book, ledgers[node], day, fx, target)
                          if node in ledgers else ({}, Decimal('0.00')))
            total = sum((v for _, v in items.values()), Decimal('0.00')) + oci
            nci = Decimal('0.00')
            for edge in children.get(node, []):
                child_total, child_nci, _, _ = visit(edge.child, path + (node,))
                share = edge.stake / Decimal('100')
                if edge.method == 'acquisition':
                    if node not in ledgers:
                        raise ValueError('购买法边 %s -> %s 需要实体母公司账套'
                                         % (edge.parent, edge.child))
                    ina = edge.identifiable_net_assets or Decimal('0.00')
                    parent_goodwill = edge.consideration - share * ina
                    full = edge.consideration + (edge.nci_fair_value or Decimal('0.00')) - ina
                    if edge.nci_basis == 'fair_value':
                        nci += (edge.nci_fair_value
                                + (Decimal('1') - share) * (child_total - ina)
                                + child_nci)
                    else:
                        nci += (Decimal('1') - share) * child_total + child_nci
                    investment = investment_at(edge, day) or edge.consideration
                    impair = Decimal('0.00')
                    if edge.impairment:
                        # 完整商誉下少数股东按比例承担减值, 只按份额冲减归母权益
                        limit = max(full if edge.nci_basis == 'fair_value'
                                    else parent_goodwill, Decimal('0.00'))
                        if edge.impairment > limit:
                            raise ValueError('%s 的商誉减值超过商誉账面价值' % edge.child)
                        impair = edge.impairment
                        if edge.nci_basis == 'fair_value':
                            nci -= (Decimal('1') - share) * impair
                    total += (share * child_total + max(parent_goodwill, Decimal('0.00'))
                              - (share * impair if edge.nci_basis == 'fair_value' else impair)
                              - investment)
                else:
                    total += share * child_total - investment_at(edge, day)
                    nci += (Decimal('1') - share) * child_total + child_nci
            cache[node] = (total, nci, items, oci)
        return cache[node]

    parent, nci = visit(group.root, ())[:2]

    # 丧失控制权但保留股权: 剩余股权按公允价值重计量
    remeasure = Decimal('0.00')
    for edge in group.edges:
        if not (edge.span.end is not None and edge.span.end < day
                and edge.retained_stake > 0):
            continue
        if edge.retained_fair_value is None:
            raise ValueError('%s 保留股权必须给出 retained_fair_value' % edge.child)
        remaining = ((edge.investment or edge.consideration or Decimal('0.00'))
                     * edge.retained_stake / edge.stake)
        remeasure += edge.retained_fair_value - remaining
    parent += remeasure

    investment = sum((investment_at(edge, day)
                      or (edge.consideration if edge.method == 'acquisition'
                          else Decimal('0.00'))
                      for rows in children.values() for edge in rows),
                     Decimal('0.00'))
    goodwill = Decimal('0.00')
    bargain = Decimal('0.00')
    for rows in children.values():
        for edge in rows:
            if edge.method != 'acquisition':
                continue
            ina = edge.identifiable_net_assets or Decimal('0.00')
            share = edge.stake / Decimal('100')
            if edge.nci_basis == 'fair_value':
                full = edge.consideration + edge.nci_fair_value - ina
                goodwill += max(full - edge.impairment, Decimal('0.00'))
                bargain += max(-full, Decimal('0.00'))
            else:
                parent_goodwill = edge.consideration - share * ina
                goodwill += max(parent_goodwill - edge.impairment, Decimal('0.00'))
                bargain += max(-parent_goodwill, Decimal('0.00'))
    # 取得日: 只有"上面还有实体母公司"的节点才需要减取得日成分; 虚拟根的直属成员
    # 本身就是集团的顶层, 全额并入(否则成员实收资本会被当取得前净资产减掉)
    acquired_on: dict = {}
    for edge in group.edges:
        if not edge.span.covers(day) or edge.child not in participants:
            continue
        if edge.parent in ledgers:
            acquired_on[edge.child] = min(acquired_on.get(edge.child, edge.span.start),
                                          edge.span.start)
        else:
            acquired_on.setdefault(edge.child, None)

    merged = attribute_components(book, ledgers, group, participants, acquired_on,
                                  day, fx, target, investment_at)
    rows = [(name, money(amount), code)
            for code, (name, amount) in sorted(merged.items()) if money(amount)]
    # 投资与应享有取得日权益不等(合并价差)、剩余股权重计量都单列, 不平掉不藏
    gap = money(parent - remeasure - sum((a for _, a, _ in rows), Decimal('0.00')))
    if gap:
        rows.append(('合并价差', gap, 'ELIM'))
    if remeasure:
        rows.append(('剩余股权重计量', money(remeasure), 'REI'))

    impairment = sum((e.impairment for rows in children.values() for e in rows
                      if e.method == 'acquisition'), Decimal('0.00'))
    diagnostics = check_book_value(book, ledgers, children, day, fx, target)
    return {'parent_rows': rows, 'parent': money(parent), 'nci': money(nci),
            'diagnostics': tuple(diagnostics),
            'total': money(parent + nci), 'investment': money(investment),
            'goodwill': money(goodwill), 'bargain': money(bargain),
            'remeasure': money(remeasure), 'impairment': money(impairment)}
