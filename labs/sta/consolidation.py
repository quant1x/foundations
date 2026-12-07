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
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import List, Sequence
import warnings

from mpr.yaml import loads

from .asof import Period
from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated, consolidated_summary
from .ownership import (GroupOwnership, acquisition_edges, effective_stakes,
                        load_ownership, stake_cuts)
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
    """读合并口径: 从 `consolidations.yaml` 读各口径的名称、列报币种与成员

    :param path: 口径文件路径
    :return: 合并口径列表
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    return [Consolidation(id=str(r['id']), name=str(r['name']),
                          presentation_currency=str(r['presentation_currency']),
                          secondary_currency=(str(r['secondary_currency'])
                                              if r.get('secondary_currency') else None),
                          members=tuple(str(x) for x in (r.get('members') or ())))
            for r in raw]


def members_missing(spec: Consolidation, entity_ids) -> List[str]:
    """合并范围里在本账套中不存在的主体; 空列表表示范围可用。

    虚拟合并(成员在别的系统里)不能靠「过滤后为空」糊过去 —— 调用方要么补齐账套, 要么显式报错, 否则会出一张全是零的合并报表。

    :param spec: 合并口径
    :param entity_ids: 本账套已有的主体代号
    :return: 缺失的主体代号列表
    """
    known = set(entity_ids)
    return [member for member in spec.members if member not in known]


def dual(book: Book, ledgers: dict, docs: Sequence, day: date, fx,
         spec: Consolidation) -> dict:
    """按合并口径出两套合并试算: 列报币种加可选的第二币种

    :param book: 账套
    :param ledgers: 各主体账簿
    :param docs: 单据, 只用于接口对齐
    :param day: 报表日
    :param fx: 汇率册
    :param spec: 合并口径
    :return: 两套试算与口径信息
    """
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
    """按合并口径出两套口径数字: 列报币种加可选的第二币种

    :param book: 账套
    :param ledgers: 各主体账簿
    :param docs: 单据
    :param day: 报表日
    :param fx: 汇率册
    :param spec: 合并口径
    :return: 两套口径数字与口径信息
    """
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
             period: Period | None = None, currency: str | None = None) -> dict:
    """按股权图拆归母与少数股东: 全额并表, 再按有效持股分配损益与权益

    根节点有账簿时自身余额一并纳入, 并扣除它对子公司的长期股权投资; 根节点是虚拟节点时没有自身余额与投资可扣, 两者共用同一个公式。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param spec: 合并口径
    :param day: 报表日
    :param fx: 汇率册
    :param ownership: 股权图; `None` 表示现读
    :param period: 期间; `None` 表示年初至报表日
    :param currency: 列报币种; `None` 表示按口径取
    :return: 各主体的持股与归母 / 少数股东的损益与权益
    :raises ValueError: 没有股权图 / 成员不在本账套 / 成员无有效持股路径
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
        participants[group.root] = Decimal(1)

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
        nci_profit += member_profit * (Decimal(1) - stake)
        parent_period += member_period * stake
        nci_period += member_period * (Decimal(1) - stake)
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
        """取归母承担份额: 完整商誉下少数股东同担减值, 归母只担自己那份

        :param edge: 持股边
        :return: 归母承担比例
        """
        return edge.stake / Decimal(100) if edge.nci_basis == 'fair_value' else Decimal(1)

    impaired_ytd = [e for e in acquisition_edges(group, day)
                    if e.impairment_date is not None
                    and date(day.year, 1, 1) <= e.impairment_date <= day]
    impaired_cur = [e for e in impaired_ytd
                    if e.impairment_date is not None
                    and p_start <= e.impairment_date <= p_end]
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
    """取权益成分: 单主体权益科目 (贷方为正) 与外币报表折算差额

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param target: 列报币种
    :param rate_day: 取价日; `None` 表示用 `day`
    :return: `(编码到 (科目名, 金额), 折算差额)`
    """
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
    """取并表起点: 成员在购买法下的并表起点, 同一控制 / 账面价值法返回 `None` (按年初)

    :param spec: 合并口径
    :param child: 子公司
    :param day: 判定日
    :param ownership: 股权图; `None` 表示现读
    :return: 并表起点; 非购买法或没有股权图时为 `None`
    """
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
    """归属权益成分: 按功能货币归属归母权益成分, 再折成列报币种

    每个主体先取折算后的权益成分, 减去取得日同口径的成分, 差额才进合并权益 —— 取得日净资产在取得日折算一次就固化了, 之后的汇率变动归 OCI, 不进合并价差。外币报表折算差额单独归属, 并剔除被抵销内部投资自身的折算差; 单层同币种时自然退化成直接取数。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param group: 股权图
    :param participants: 主体到持股比例
    :param acquired_on: 主体到取得日
    :param day: 报表日
    :param fx: 汇率册
    :param target: 列报币种
    :param investment_at: 按边取投资的函数
    :return: 编码到 (科目名, 金额)
    """

    out: dict = {}

    def add(code: str, name: str, amount: Decimal) -> None:
        """归集一笔: 同一科目按编码累加

        :param code: 科目编码
        :param name: 科目名称
        :param amount: 金额, 为零时不写
        """
        if not amount:
            return
        slot = out.setdefault(code, [name, Decimal('0.00')])
        slot[1] = money(slot[1] + amount)

    for node, stake in participants.items():
        ledger = ledgers.get(node)
        if ledger is None:
            continue
        accounts = {a.code: a for a in ledger.coa(book, day)}
        acq = acquired_on.get(node)

        # 权益成分直接用"折算后的本币权益变动", 不再自己乘汇率: 未分配利润与盈余公积要按
        # 各期平均汇率逐年累计(CAS 19 第十三条), 实收资本走历史汇率, 这些都在 translate_balances
        # 里分好了; 这里再乘一次期末汇率会把留存收益又拉回期末口径
        now_tr = _translated_equity(book, ledger, day, fx, target)
        acq_tr = _translated_equity(book, ledger, acq, fx, target) if acq else {}
        for code in sorted(set(now_tr) | set(acq_tr)):
            delta = now_tr.get(code, Decimal('0.00')) - acq_tr.get(code, Decimal('0.00'))
            if not delta:
                continue
            account = accounts.get(code)
            add(code, account.name if account is not None else str(code), stake * delta)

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

        # 取得日净资产按取得日汇率固化这件事, 已由 `_translated_equity` 在取得日折算一次完成:
        # 那部分按取得日(或当年平均)汇率固定, 后续汇率变动落在 cta 里, 不再单独补一笔,
        # 否则同一笔汇率变动会在 OCI 里计两次
    return out


def _translated_equity(book: Book, ledger: Ledger, day: date, fx,
                       target: str) -> dict:
    """取折算后权益: 贷方为正, 按科目汇总, 汇率口径由 `translate_balances` 决定

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日; 为空时给空字典
    :param fx: 汇率册
    :param target: 列报币种
    :return: 编码到金额的字典
    """
    if not day:
        return {}
    balances, _reserve = translate_balances(book, ledger, day, fx, target)
    accounts = {a.code: a for a in ledger.coa(book, day)}
    out: dict = {}
    for (code, _sub), amount in balances.items():
        account = accounts.get(code)
        if account is None or account.category != '所有者权益':
            continue
        value = -amount
        if value:
            out[code] = out.get(code, Decimal('0.00')) + value
    return out


class BookValueDivergence(UserWarning):
    """账面价值法的前提被打破: 折价收购把非商誉成分塞进了合并价差。"""


def check_book_value(book: Book, ledgers: dict, children: dict, day: date, fx,
                     target: str, discount: Decimal = Decimal('0.10'),
                     premium: Decimal = Decimal('0.20')) -> list:
    """查账面价值法前提: 投资是否约等于持股乘取得日净资产

    折价会把差额直接抬进合并权益, 「合并价差」因此混进非商誉成分, 发 `BookValueDivergence` 告警并建议改用购买法; 溢价只是商誉大一点, 只在诊断列表里记一条, 不告警。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param children: 母公司到持股边
    :param day: 报表日
    :param fx: 汇率册
    :param target: 列报币种
    :param discount: 折价告警阈值, 按应享净资产的百分比
    :param premium: 溢价记录阈值, 按应享净资产的百分比
    :return: 偏差诊断列表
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
            expected = money(equity * edge.stake / Decimal(100))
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


RETURNED = ('盈余公积', '未分配利润', '本年利润', '利润分配')


def _retained_translated(book: Book, ledger: Ledger, day: date, fx, target: str) -> Decimal:
    """取折算后留存: 盈余公积、未分配利润、本年利润与利润分配的合计 (贷方为正)

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param fx: 汇率册
    :param target: 列报币种
    :return: 留存类权益合计
    """
    accounts = {a.code: a for a in ledger.coa(book, day)}
    return sum((amount for code, amount in
                _translated_equity(book, ledger, day, fx, target).items()
                if accounts.get(code) is not None
                and accounts[code].name in RETURNED), Decimal('0.00'))


def stake_cut_rows(book: Book, ledgers: dict, group: GroupOwnership, day: date,
                   fx, target: str) -> list:
    """算持股下调要动的账: `(母公司, 资本公积调整, 留存调整)`

    不丧失控制权的持股下调是权益性交易: 差额进资本公积 (CAS 33 第四十九条), 母公司账上确认的处置收益在合并层要剔除, 处置掉的比例对应的留存还要补回。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param group: 股权图
    :param day: 报表日
    :param fx: 汇率册
    :param target: 列报币种
    :return: `(母公司, 资本公积调整, 留存调整)` 列表
    :raises ValueError: 持股下调没给处置价款
    """
    out = []
    for prev, cur in stake_cuts(group, day):
        child, parent = ledgers.get(prev.child), ledgers.get(prev.parent)
        if child is None or parent is None:
            continue
        if prev.disposal_proceeds is None:
            raise ValueError('%s -> %s 的持股下调必须给出 disposal_proceeds'
                             % (prev.parent, prev.child))
        cut_day = cur.span.start
        disposed = prev.stake - cur.stake
        cost = ((prev.investment or prev.consideration or Decimal('0.00'))
                * disposed / prev.stake)
        gain_parent = prev.disposal_proceeds - cost
        net_assets = sum(_translated_equity(book, child, cut_day, fx, target).values(),
                         Decimal('0.00'))
        equity_txn = prev.disposal_proceeds - disposed / Decimal(100) * net_assets
        kept = (_retained_translated(book, child, cut_day, fx, target)
                - _retained_translated(book, child, prev.span.start, fx, target))
        out.append((prev.parent, money(equity_txn),
                    money(disposed / Decimal(100) * kept - gain_parent)))
    return out


def _equity_code(book: Book, ledger: Ledger, day: date, name: str) -> str:
    """取权益科目码: 按名称在当期科目表里找所有者权益科目

    :param book: 账套
    :param ledger: 账簿
    :param day: 判定日
    :param name: 科目名称
    :return: 科目编码
    :raises ValueError: 该日科目表里没有这个权益科目
    """
    for account in ledger.coa(book, day):
        if account.name == name and account.category == '所有者权益':
            return account.code
    raise ValueError('%s 的科目表里没有"%s", 无法列示权益性交易'
                     % (getattr(ledger, 'org', '?'), name))


def worksheet(book: Book, ledgers: dict, spec: Consolidation, day: date,
              fx=None, ownership: GroupOwnership | None = None,
              currency: str | None = None) -> dict:
    """合并权益工作底稿: 自下而上抵销投资, 算归母与少数股东

    对每个节点: 调整后权益 = 自身权益 + Σ(持股 × 子公司调整后权益 − 投资); 子公司的少数股东按 (1 − 持股) × 子公司调整后权益计算并逐层累加, 多层持股不会重复计入投资, 也不会漏掉间接少数股东。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param spec: 合并口径
    :param day: 报表日
    :param fx: 汇率册
    :param ownership: 股权图; `None` 表示现读
    :param currency: 列报币种
    :return: 归母与少数股东的权益、商誉、合并价差等
    :raises ValueError: 没有股权图 / 成员不在本账套 / 股权图有环 / 商誉减值超过账面价值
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
    participants[group.root] = Decimal(1)      # 虚拟根也要参与图遍历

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
        """取投资折算额: 持有方是外币主体时, 长期投资按期末汇率折算

        抵销必须用折算后的金额, 否则资产里那笔投资消不干净, 资产与权益对不上。

        :param edge: 持股边
        :param when: 折算日
        :return: 列报币种下的投资额
        """
        base = edge.investment or (edge.consideration if edge.method == 'acquisition'
                                   else Decimal('0.00')) or Decimal('0.00')
        ccy = holder_ccy.get(edge.parent)
        if not base or ccy is None or ccy == target or fx is None:
            return base
        return money(base * close_rate(fx, when, ccy, target)
                     / close_rate(fx, edge.span.start, ccy, target))

    def visit(node: str, path: tuple) -> tuple:
        """递归算节点: 先算子公司再算自身, 结果进缓存

        :param node: 当前节点
        :param path: 从根节点到当前节点的路径, 用于判环
        :return: `(调整后权益, 少数股东权益, 权益成分, 折算差额)`
        :raises ValueError: 路径成环, 或购买法边缺实体母公司账套
        """
        if node in path:
            raise ValueError('股权图存在环: %s' % ' -> '.join(path + (node,)))
        if node not in cache:
            items, oci = (_equity_items(book, ledgers[node], day, fx, target)
                          if node in ledgers else ({}, Decimal('0.00')))
            total = sum((v for _, v in items.values()), Decimal('0.00')) + oci
            nci = Decimal('0.00')
            for edge in children.get(node, []):
                child_total, child_nci, _, _ = visit(edge.child, path + (node,))
                share = edge.stake / Decimal(100)
                if edge.method == 'acquisition':
                    if node not in ledgers:
                        raise ValueError('购买法边 %s -> %s 需要实体母公司账套'
                                         % (edge.parent, edge.child))
                    ina = edge.identifiable_net_assets or Decimal('0.00')
                    parent_goodwill = edge.consideration - share * ina
                    full = edge.consideration + (edge.nci_fair_value or Decimal('0.00')) - ina
                    if edge.nci_basis == 'fair_value':
                        nci += (edge.nci_fair_value
                                + (Decimal(1) - share) * (child_total - ina)
                                + child_nci)
                    else:
                        nci += (Decimal(1) - share) * child_total + child_nci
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
                            nci -= (Decimal(1) - share) * impair
                    total += (share * child_total + max(parent_goodwill, Decimal('0.00'))
                              - (share * impair if edge.nci_basis == 'fair_value' else impair)
                              - investment)
                else:
                    total += share * child_total - investment_at(edge, day)
                    nci += (Decimal(1) - share) * child_total + child_nci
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
            share = edge.stake / Decimal(100)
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
    def holding_start(edge) -> date:
        """取持股起点: 这条边代表的持股从哪天开始

        持股下调会拆成多条边, 取得日不能被重置成下调日。

        :param edge: 持股边
        :return: 最早的连续持股起点
        """
        start = edge.span.start
        moved = True
        while moved:
            moved = False
            for other in group.edges:
                if (other.parent != edge.parent or other.child != edge.child
                        or other.span.end is None or other.span.start >= start):
                    continue
                if start <= other.span.end + timedelta(days=1):
                    start, moved = other.span.start, True
        return start

    acquired_on: dict = {}
    for edge in group.edges:
        if not edge.span.covers(day) or edge.child not in participants:
            continue
        if edge.parent in ledgers:
            acquired_on[edge.child] = min(acquired_on.get(edge.child, day),
                                          holding_start(edge))
        else:
            acquired_on.setdefault(edge.child, None)

    merged = attribute_components(book, ledgers, group, participants, acquired_on,
                                  day, fx, target, investment_at)
    # 持股下调(不丧失控制权)是权益性交易: 差额进资本公积, 母公司那笔处置收益从留存里剔除
    for parent_id, capital_txn, retained_adj in stake_cut_rows(book, ledgers, group,
                                                               day, fx, target):
        holder = ledgers.get(parent_id)
        if holder is None:  # 母公司不在本账套, 无从调整它的权益科目
            raise ValueError('合并口径 %s 缺少母公司账套 %s' % (spec.id, parent_id))
        if capital_txn:
            code = _equity_code(book, holder, day, '资本公积')
            slot = merged.setdefault(code, ['资本公积', Decimal('0.00')])
            slot[1] = money(slot[1] + capital_txn)
        if retained_adj:
            # 本年利润还没结转就调它, 已经结转到利润分配的调利润分配 —— 别凭空多出一行
            current = _equity_code(book, holder, day, '本年利润')
            name = '本年利润' if merged.get(current) else '利润分配'
            code = current if name == '本年利润' else _equity_code(book, holder, day, name)
            slot = merged.setdefault(code, [name, Decimal('0.00')])
            slot[1] = money(slot[1] + retained_adj)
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
