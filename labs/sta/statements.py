# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表出口: 同一份账, 任意币种展示。

报表是视图, 币种是参数 —— 不指定时用账簿本位币(法定货币), 指定即按该币种折算:
资产负债表按期末汇率(资本按历史汇率)、利润表按期间平均汇率、现金流量表流量按平均、
期初期末现金按各自时点。
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from .cashflow import CashFlow
from .cashflow import RATE_POLICIES
from .cashflow import build as build_cashflow
from .contracts import Book
from .documents import money
from .ledger import Ledger
from .multi import consolidated
from .reports import Report
from .reports import balance_sheet as _balance_sheet
from .reports import income_statement as _income_statement
from .translation import (OCI_FX, average_rate, close_rate, period_average_rate,
                          translate_balances, translation_reserve)


def target_of(ledger: Ledger, currency: str | None = None) -> str:
    """取列报币种: 显式给的优先, 其次账簿约定的管理币种, 最后回落记账本位币

    :param ledger: 账簿
    :param currency: 指定的列报币种
    :return: 生效的列报币种
    """
    return currency or getattr(ledger, 'management_currency', '') or ledger.currency


def _aggregate(balances: dict) -> tuple[dict, Decimal, list]:
    """并余额: 把 (科目, 明细) 余额并成「科目 → 金额」, 并把按主体拆出的留抵税额单列

    各主体自己的留抵不与其他主体的应交税费对冲。

    :param balances: (科目, 明细) 到金额
    :return: `(科目余额, 折算差额, 单独列示的资产项)`
    """
    from .multi import TAX_ASSET

    oci = balances.get(OCI_FX, Decimal('0.00'))
    out: dict[str, Decimal] = {}
    extras: dict[str, Decimal] = {}
    for (code, sub), amount in balances.items():
        if code == OCI_FX[0]:
            continue
        if sub == TAX_ASSET:
            # 各主体自己的留抵, 不与其他主体的应交税费对冲
            extras['留抵税额'] = extras.get('留抵税额', Decimal('0.00')) + amount
            continue
        out[code] = out.get(code, Decimal('0.00')) + amount
    return out, oci, list(extras.items())


def balance_sheet(book: Book, ledger: Ledger, day: date, currency: str | None = None,
                  fx=None) -> Report:
    """出资产负债表: 按列报币种展示, 换币种时按期末汇率折算、资本按历史汇率

    :param book: 账套
    :param ledger: 账簿
    :param day: 报表日
    :param currency: 列报币种; `None` 表示按 `target_of` 取
    :param fx: 汇率册; 换币种时必需
    :return: 资产负债表
    :raises ValueError: 需要折算却没给汇率册
    """
    target = target_of(ledger, currency)
    if target == ledger.currency:
        return _balance_sheet(book, ledger, day,
                              title='资产负债表 %s (%s)' % (day, target))
    if fx is None:
        raise ValueError('折算到 %s 需要汇率表' % target)
    balances, _ = translate_balances(book, ledger, day, fx, target)
    aggregated, oci, extras = _aggregate(balances)
    return _balance_sheet(book, ledger, day, balances=aggregated, oci=oci,
                          extra_assets=extras,
                          title='资产负债表 %s (%s)' % (day, target))


def income_statement(book: Book, ledger: Ledger, year: int, month: int = 12,
                     currency: str | None = None, fx=None,
                     period=None, since: date | None = None,
                     until: date | None = None) -> Report:
    """出利润表: 本期与累计各用各自区间的平均汇率折算

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :param currency: 列报币种
    :param fx: 汇率册
    :param period: 期间; `None` 表示按年月取整月
    :param since: 起始日, 用于合并成分的持有期间
    :param until: 截止日, 用于合并成分的持有期间
    :return: 利润表
    """
    import calendar as _cal

    target = target_of(ledger, currency)
    if target == ledger.currency:
        return _income_statement(book, ledger, year, month, period=period,
                                 since=since, until=until)
    if period is None:
        start = date(year, month, 1)
        end = date(year, month, _cal.monthrange(year, month)[1])
    else:
        start, end = period.start, period.end
    rate = period_average_rate(fx, start, end, ledger.currency, target)
    rate_ytd = period_average_rate(fx, date(end.year, 1, 1), end, ledger.currency, target)
    report = _income_statement(book, ledger, year, month, rate=rate,
                               period=period, rate_ytd=rate_ytd)
    return Report(title='%s (%s)' % (report.title, target),
                  sections=report.sections, totals=report.totals)


def cashflow(book: Book, ledger: Ledger, year: int | None = None,
             currency: str | None = None, fx=None,
             rate_policy: str = 'period_average', period=None) -> CashFlow:
    """出现金流量表: 流量按政策折算, 现金余额按期初期末官方即期, 差额单列汇率影响

    `period` 决定报告期间; 不给时按 `year` 取整年。`rate_policy` 是披露项, 不是内部实现细节: 准则以交易发生日即期为基准, 期间平均只是波动不大时允许的近似。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份; `period` 给了可为 `None`
    :param currency: 列报币种
    :param fx: 汇率册
    :param rate_policy: 流量折算政策, 取 `period_average` 或 `txn_date_spot`
    :param period: 期间
    :return: 现金流量表
    :raises ValueError: 流量折算政策不认识, 或期间与年份都没给
    """
    target = target_of(ledger, currency)
    if target == ledger.currency:
        return build_cashflow(book, ledger, year, period=period)
    if rate_policy not in RATE_POLICIES:
        raise ValueError('未知的流量折算政策 %s, 可选 %s' % (rate_policy, RATE_POLICIES))
    if period is None:
        if year is None:  # 期间与年份至少给一个
            raise ValueError('未给期间时必须给年份')
        start, end = date(year, 1, 1), date(year, 12, 31)
    else:
        start, end = period.start, period.end
    opening_rate = close_rate(fx, start - timedelta(days=1), ledger.currency, target)
    closing_rate = close_rate(fx, end, ledger.currency, target)
    if rate_policy == 'txn_date_spot':
        # 逐笔按凭证发生日即期折算, 大额离散项目不会被期间均值抹平
        base = build_cashflow(book, ledger, year, period=period,
                              rate=lambda day: close_rate(fx, day, ledger.currency, target))
        operating = money(base.operating)
        investing = money(base.investing)
        financing = money(base.financing)
        flow_lines = base.lines
    else:
        base = build_cashflow(book, ledger, year, period=period)
        avg = period_average_rate(fx, start, end, ledger.currency, target)
        operating = money(base.operating * avg)
        investing = money(base.investing * avg)
        financing = money(base.financing * avg)
        flow_lines = tuple((label, money(amount * avg)) for label, amount in base.lines)
    opening_cash = money(base.opening_cash * opening_rate)
    closing_cash = money(base.closing_cash * closing_rate)
    # 流量按政策折算、余额按期末官方即期, 两者对不上的是汇率变动对现金的影响
    return CashFlow(operating=operating, investing=investing, financing=financing,
                    opening_cash=opening_cash, closing_cash=closing_cash,
                    fx_effect=money(closing_cash - opening_cash
                                    - operating - investing - financing),
                    rate_policy=rate_policy, lines=flow_lines)


def consolidated_balance_sheet(book: Book, ledgers: dict, day: date, currency: str,
                               fx, spec=None, ownership=None) -> Report:
    """出合并资产负债表: 列报币种随参数, 内部往来已抵消

    给出 `spec` 时按股权图拆归母与少数股东: 实体母公司取自身权益科目, 虚拟根取成员权益乘有效持股; 长期股权投资从资产侧剔除, 购买法商誉加到资产侧, 权益侧按工作底稿重建。多层持股由 `worksheet` 自下而上逐层抵销, 不在这里另算。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param day: 报表日
    :param currency: 列报币种
    :param fx: 汇率册
    :param spec: 合并口径
    :param ownership: 股权图
    :return: 合并资产负债表
    :raises ValueError: 合并口径没有股权图, 或合并权益与资产减负债不平
    """
    from .reports import Row

    if spec is not None:
        from .ownership import effective_stakes, load_ownership
        group = (ownership if ownership is not None
                 else load_ownership().get(spec.id))
        if group is None:
            raise ValueError('合并口径 %s 没有股权图' % spec.id)
        stakes = effective_stakes(group, day)
        ledgers = {entity_id: ledger for entity_id, ledger in ledgers.items()
                   if entity_id == group.root or stakes.get(entity_id, 0) > 0}
        members = tuple(m for m in spec.members if m in ledgers)
        spec = type(spec)(id=spec.id, name=spec.name,
                          presentation_currency=spec.presentation_currency,
                          secondary_currency=spec.secondary_currency,
                          members=members)
    balances = consolidated(ledgers, book=book, day=day, fx=fx, target=currency)
    sample = next(iter(ledgers.values()))
    if spec is None:
        aggregated, oci, extras = _aggregate(balances)
        return _balance_sheet(book, sample, day, balances=aggregated, oci=oci,
                              extra_assets=extras,
                              title='合并资产负债表 %s (%s)' % (day, currency))

    from .consolidation import worksheet
    split = worksheet(book, ledgers, spec, day, fx, ownership=ownership,
                      currency=currency)
    if split['investment']:
        key = ('1511', '')
        balances[key] = balances.get(key, Decimal('0.00')) - split['investment']
    if split['goodwill']:
        key = ('1711', '')
        balances[key] = balances.get(key, Decimal('0.00')) + split['goodwill']
    if split.get('remeasure'):
        key = ('1511', '')
        balances[key] = balances.get(key, Decimal('0.00')) + split['remeasure']
    aggregated, _, extras = _aggregate(balances)
    report = _balance_sheet(book, sample, day, balances=aggregated, oci=None,
                            extra_assets=extras,
                            title='合并资产负债表 %s (%s)' % (day, currency))
    totals = {r.label: r.amount for r in report.totals}
    assets, liabilities = totals['资产合计'], totals['负债合计']
    diff = assets - liabilities - split['total']
    if abs(diff) > Decimal('0.05'):
        raise ValueError('合并权益 %s ≠ 资产 %s - 负债 %s'
                         % (split['total'], assets, liabilities))
    if diff:
        # 逐科目折算后的分币尾差(非本币口径): 记到未分配利润, 让合并报表严格配平,
        # 不入账、不改底稿, 只影响列报
        split = dict(split)
        split['parent'] = split['parent'] + diff
        split['total'] = split['total'] + diff
    equity_rows = [Row(name, amount + (diff if name == '未分配利润' else Decimal('0.00')))
                   for name, amount, _code in split['parent_rows']]
    equity_rows.append(Row('少数股东权益', split['nci']))
    sections = tuple((name, tuple(equity_rows) if name == '所有者权益' else rows)
                     for name, rows in report.sections)
    return Report(title=report.title, sections=sections,
                  totals=(Row('资产合计', assets), Row('负债合计', liabilities),
                           Row('归属于母公司所有者权益合计', split['parent']),
                           Row('少数股东权益', split['nci']),
                           Row('所有者权益合计', split['total']),
                           Row('负债和所有者权益合计', liabilities + split['total'])))


def _merge_reports(reports: list) -> tuple[dict, dict]:
    """并报表: 把各主体的表按章节与行名逐行相加, 同时记下行序

    :param reports: 各主体的报表
    :return: `(章节到行名到金额, 章节到行序)`
    """
    merged: dict[str, dict[str, Decimal]] = {}
    order: dict[str, list] = {}
    for report in reports:
        for section, rows in report.sections:
            bucket = merged.setdefault(section, {})
            labels = order.setdefault(section, [])
            for row in rows:
                bucket[row.label] = bucket.get(row.label, Decimal('0.00')) + row.amount
                if row.label not in labels:
                    labels.append(row.label)
    return merged, order


def _internal_fx_amount(ledgers: dict, day: date, fx, currency: str) -> Decimal:
    """取内部往来折算差: 截至某日的普通内部往来折算差额 (累计数)

    只折算内部往来科目, 不做整本账的报表折算 —— 合并利润表要按期间算三次, 这里按主体数乘内部往来余额取数, 成本与科目总量无关。净投资那一支在 OCI, 不在这里。

    :param ledgers: 各主体账簿
    :param day: 截止日
    :param fx: 汇率册
    :param currency: 列报币种
    :return: 累计折算差额
    """
    from .multi import internal_fx_split
    return internal_fx_split(ledgers, day, fx, currency)[1]


def consolidated_income_statement(book: Book, ledgers: dict, docs, year: int, month: int,
                                  currency: str, fx, period=None,
                                  spec=None, ownership=None) -> Report:
    """出合并利润表: 各主体按期间折算后逐行相加, 再在本期间内抵消

    内部交易、未实现利润与普通内部往来汇兑差额都按报告期间分别算本期与本年累计; 净投资的折算差进 OCI, 不进利润表。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param docs: 单据
    :param year: 年份
    :param month: 月份
    :param currency: 列报币种
    :param fx: 汇率册
    :param period: 期间; `None` 表示按年月取整月
    :param spec: 合并口径
    :param ownership: 股权图
    :return: 合并利润表
    :raises ValueError: 合并口径没有股权图 / 处置缺 `disposal_proceeds` / 处置损益缺 sub 标记 / 保留股权缺 `retained_fair_value`
    """
    import calendar as _cal
    from datetime import timedelta

    from .multi import eliminations
    from .reports import Row

    if period is None:
        start = date(year, month, 1)
        end = date(year, month, _cal.monthrange(year, month)[1])
        label = '%d-%02d' % (year, month)
    else:
        start, end = period.start, period.end
        label = str(period)
    year, month = end.year, end.month
    ytd_start = date(year, 1, 1)

    from .consolidation import acquisition_since
    since_by = {entity_id: acquisition_since(spec, entity_id, end, ownership=ownership)
                for entity_id in ledgers} if spec is not None else {}
    group = None
    until_by = {}
    if spec is not None:
        from .ownership import load_ownership, stake_cuts
        group = ownership if ownership is not None else load_ownership().get(spec.id)
        if group is None:
            raise ValueError('合并口径 %s 没有股权图' % spec.id)
        # 持股下调不是退出合并: 前一段边的结束日不能用来截断该成员的损益
        cut_edges = {prev for prev, _cur in stake_cuts(group, end)}
        for entity_id in ledgers:
            ends = [e.span.end for e in group.edges
                    if e.child == entity_id and e.span.end is not None
                    and e.span.end < end and e not in cut_edges]
            if ends:
                until_by[entity_id] = min(ends)
    reports = [income_statement(book, ledger, year, month, currency, fx, period,
                                since=since_by.get(entity_id),
                                until=until_by.get(entity_id))
               for entity_id, ledger in ledgers.items()]
    merged, order = _merge_reports(reports)

    def conv(amount: Decimal) -> Decimal:
        """折算: 人民币口径直接取两位, 其余币种按当期平均汇率折算

        :param amount: 金额
        :return: 折算后的金额
        """
        if currency == 'CNY':
            return money(amount)
        return money(amount * average_rate(fx, year, month, 'CNY', currency))

    def episode(lo: date, hi: date) -> tuple[Decimal, Decimal]:
        """算明细: 某区间内的内部销售净额与未实现利润

        :param lo: 区间起点
        :param hi: 区间终点
        :return: `(内部销售净额, 未实现利润)`
        """
        subset = [d for d in docs if lo <= d.issued <= hi
                  and d.issued >= (since_by.get(d.entity) or date.min)
                  and d.issued <= (until_by.get(d.entity) or date.max)]
        net = sum((d.net for d in subset if d.event == 'internal_sale'), Decimal('0.00'))
        _, unreal = eliminations(book, subset, hi, ledgers)
        return conv(net), conv(unreal)

    cur_net, cur_unreal = episode(start, end)
    ytd_net, ytd_unreal = episode(ytd_start, end)
    for section, inet, unreal in (('本期', cur_net, cur_unreal),
                                  ('本年累计', ytd_net, ytd_unreal)):
        bucket = merged.get(section)
        if bucket is None:
            continue
        for row_label in order.get(section, []):
            if row_label in ('营业收入', '主营业务收入'):
                bucket[row_label] -= inet
            elif row_label in ('营业成本', '主营业务成本'):
                bucket[row_label] += unreal - inet

    # 汇兑差额按期间增量算: 期末累计 − 期初前一日累计, 本期与累计各走各的区间
    fx_end = _internal_fx_amount(ledgers, end, fx, currency)
    fx_cur = fx_end - _internal_fx_amount(ledgers, start - timedelta(days=1), fx, currency)
    fx_ytd = fx_end - _internal_fx_amount(ledgers, ytd_start - timedelta(days=1),
                                          fx, currency)
    for section, amount in (('本期', fx_cur), ('本年累计', fx_ytd)):
        if amount:
            merged.setdefault(section, {})['内部往来汇兑差额'] = amount
            order.setdefault(section, []).append('内部往来汇兑差额')

    acc = {name: Decimal('0.00') for name in ('收入合计(本期)', '成本费用合计(本期)',
                                              '净利润(本期)', '净利润(本年累计)')}
    for report in reports:
        for row in report.totals:
            acc[row.label] += row.amount
    income_cur = acc['收入合计(本期)'] - cur_net
    expense_cur = acc['成本费用合计(本期)'] + cur_unreal - cur_net + fx_cur
    net_cur = income_cur - expense_cur
    net_ytd = acc['净利润(本年累计)'] - ytd_unreal - fx_ytd

    # 全处置: 用合并处置损益替换母公司已确认的处置损益
    disposal_cur = disposal_ytd = Decimal('0.00')
    if spec is not None and group is not None:
        partial_to = {prev: cur for prev, cur in stake_cuts(group, end)}
        for edge in group.edges:
            if edge.span.end is None or edge.span.end > end:
                continue
            if edge.child not in ledgers:
                continue
            if edge.disposal_proceeds is None:
                raise ValueError('%s 的处置必须给出 disposal_proceeds' % edge.child)
            parent = ledgers.get(edge.parent)
            tag = '处置:%s' % edge.child
            if parent is None or not any(tag == line.sub
                                        for voucher in parent.vouchers
                                        for line in voucher.lines):
                raise ValueError('%s -> %s 的处置损益缺少 sub=%s 标记'
                                 % (edge.parent, edge.child, tag))
            reserve = translation_reserve(book, ledgers[edge.child], edge.span.end,
                                          fx, currency)
            if edge in partial_to:
                disposed = edge.stake - partial_to[edge].stake
                cost = ((edge.investment or edge.consideration or Decimal('0.00'))
                        * disposed / edge.stake)
                adjustment = (money(reserve * disposed / Decimal(100))
                              - (edge.disposal_proceeds - cost))
                if start <= edge.span.end <= end:
                    disposal_cur += adjustment
                if ytd_start <= edge.span.end <= end:
                    disposal_ytd += adjustment
                continue
            child_equity = dict(
                (r.label, r.amount) for r in balance_sheet(
                    book, ledgers[edge.child], edge.span.end, currency, fx).totals
            )['所有者权益合计']
            share = edge.stake / Decimal(100)
            goodwill = max((edge.consideration or Decimal('0.00'))
                           - share * (edge.identifiable_net_assets or Decimal('0.00')),
                           Decimal('0.00'))
            # 境外经营: 累计折算差额随处置从其他综合收益转入损益(CAS 19 第十四条),
            # **只转处置掉的那部分**: 保留的股权继续留在其他综合收益里, 等它将来处置时再转
            disposed = (edge.stake - edge.retained_stake
                        if edge.retained_stake > 0 else edge.stake)
            recycled = money(reserve * disposed / Decimal(100))
            if edge.retained_stake > 0:
                if edge.retained_fair_value is None:
                    raise ValueError('%s 保留股权必须给出 retained_fair_value'
                                     % edge.child)
                group_gain = (edge.disposal_proceeds + edge.retained_fair_value
                              - share * child_equity - goodwill + recycled)
                parent_gain = (edge.disposal_proceeds
                               - (edge.investment or edge.consideration
                                  or Decimal('0.00')) * disposed / edge.stake)
            else:
                group_gain = (edge.disposal_proceeds - share * child_equity
                              - goodwill + recycled)
                parent_gain = edge.disposal_proceeds - (edge.investment
                                                       or edge.consideration
                                                       or Decimal('0.00'))
            adjustment = group_gain - parent_gain
            if start <= edge.span.end <= end:
                disposal_cur += adjustment
            if ytd_start <= edge.span.end <= end:
                disposal_ytd += adjustment
        net_cur += disposal_cur
        net_ytd += disposal_ytd

    totals_list = [['收入合计(本期)', income_cur],
                   ['成本费用合计(本期)', expense_cur],
                   ['净利润(本期)', net_cur],
                   ['净利润(本年累计)', net_ytd]]
    if disposal_cur:
        totals_list.insert(2, ['处置损益调整(本期)', disposal_cur])
    if disposal_ytd:
        totals_list.insert(2, ['处置损益调整(本年累计)', disposal_ytd])
    if spec is not None:
        from .consolidation import allocate
        split = allocate(book, ledgers, spec, end, fx, period=period,
                         ownership=ownership, currency=currency)
        gain_cur = split['profit_period'].get('bargain', Decimal('0.00'))
        gain_ytd = split['profit'].get('bargain', Decimal('0.00'))
        impairment_cur = split['profit_period'].get('impairment', Decimal('0.00'))
        impairment_ytd = split['profit'].get('impairment', Decimal('0.00'))
        net_cur += gain_cur - impairment_cur
        net_ytd += gain_ytd - impairment_ytd
        for item in totals_list:
            if item[0] == '净利润(本期)':
                item[1] = net_cur
            elif item[0] == '净利润(本年累计)':
                item[1] = net_ytd
        nci_cur = split['profit_period']['nci']
        nci_ytd = split['profit']['nci']
        if gain_cur:
            totals_list.insert(-1, ['其中：负商誉收益(本期)', gain_cur])
        if gain_ytd:
            totals_list.append(['其中：负商誉收益(本年累计)', gain_ytd])
        if impairment_cur:
            totals_list.insert(-1, ['其中：商誉减值损失(本期)', impairment_cur])
        if impairment_ytd:
            totals_list.append(['其中：商誉减值损失(本年累计)', impairment_ytd])
        totals_list += [
            ['归属于母公司所有者的净利润(本期)', net_cur - nci_cur],
            ['少数股东损益(本期)', nci_cur],
            ['归属于母公司所有者的净利润(本年累计)', net_ytd - nci_ytd],
            ['少数股东损益(本年累计)', nci_ytd]]

    return Report(title='合并利润表 %s (%s)' % (label, currency),
                  sections=tuple((name, tuple(Row(l, merged[name][l]) for l in order[name]))
                                 for name in merged),
                  totals=tuple(Row(row_label, money(amount)) for row_label, amount in totals_list))


def _settled_amount(s, start: date, end: date, currency: str, fx,
                    rate_policy: str = 'period_average') -> Decimal:
    """折算内部收付: 取台账的原币金额, 按本期间政策折算一次

    同一笔收付只有一个原币金额, 两侧抵消同一个数 —— 各自按本位币再折一遍, 两个主体汇率不同就会得出两个数, 凭空多出或少掉一截现金流。

    :param s: 内部收付
    :param start: 期间起点
    :param end: 期间终点
    :param currency: 列报币种
    :param fx: 汇率册
    :param rate_policy: 流量折算政策
    :return: 列报币种下的金额
    """
    if s.currency == currency:
        return money(s.amount)
    if rate_policy == 'txn_date_spot':
        return money(s.amount * close_rate(fx, s.day, s.currency, currency))
    return money(s.amount * period_average_rate(fx, start, end, s.currency, currency))


def consolidated_cashflow(book: Book, ledgers: dict, year: int | None, currency: str, fx,
                          settlements=None,
                          rate_policy: str = 'period_average',
                          period=None) -> CashFlow:
    """出合并现金流量表: 各主体按凭证原币汇总, 再按列报币种出表

    合并阶段不引入列报币种: 各主体的流量本来就是按凭证原币与交易日即期入账的本位币金额, 内部收付再按台账原币抵消同一个数。抵消只动流量、不动期初期末余额 —— 内部收付是同一笔钱在集团内换了个口袋, 钱没进也没出; 两方分类可能不同, 因此按各自的类别分别扣减。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param year: 年份; `period` 给了可为 `None`
    :param currency: 列报币种
    :param fx: 汇率册
    :param settlements: 内部收付台账; `None` 表示现读
    :param rate_policy: 流量折算政策
    :param period: 期间
    :return: 合并现金流量表
    :raises ValueError: 期间与年份都没给
    """
    from .cashflow import CashOffset, _line_of, load_lines
    from .flows import load_settlements

    settlements = load_settlements() if settlements is None else settlements
    if period is None:
        if year is None:  # 期间与年份至少给一个
            raise ValueError('未给期间时必须给年份')
        start, end = date(year, 1, 1), date(year, 12, 31)
    else:
        start, end = period.start, period.end
    flows = {entity_id: cashflow(book, ledger, year, currency, fx, rate_policy, period)
             for entity_id, ledger in ledgers.items()}
    buckets = {k: money(sum((getattr(f, k) for f in flows.values()), Decimal('0.00')))
               for k in ('operating', 'investing', 'financing')}
    details = {}
    for flow in flows.values():
        for label, amount in flow.lines:
            details[label] = details.get(label, Decimal('0.00')) + amount

    def line_for(entity: str, doc_id: str, direction: str, category: str) -> str:
        """定明细行: 按凭证来源单据号找回原凭证再定行名

        :param entity: 主体代号
        :param doc_id: 凭证来源单据号
        :param direction: 方向, 取 `in` 或 `out`
        :param category: 活动类别
        :return: 明细行名
        """
        for voucher in ledgers[entity].vouchers:
            if voucher.doc_id == doc_id:
                return _line_of(voucher, direction, category)
        return '收到其他与经营活动有关的现金' if direction == 'in'             else '支付其他与经营活动有关的现金'

    offsets = []
    for s in settlements:
        if not (start <= s.day <= end):
            continue                      # 不在本报告期间
        if s.payer not in ledgers or s.payee not in ledgers:
            continue                      # 双方不在本次合并范围, 不构成内部收付
        amount = _settled_amount(s, start, end, currency, fx, rate_policy)
        # 分类合计是净额: 付款方记的是 -amount, 抵消要加回来; 收款方记的是 +amount, 要减掉
        buckets[s.payer_category] += amount
        buckets[s.payee_category] -= amount
        payer_line = line_for(s.payer, s.payer_doc, 'out', s.payer_category)
        payee_line = line_for(s.payee, s.payee_doc, 'in', s.payee_category)
        details[payer_line] = details.get(payer_line, Decimal('0.00')) + amount
        details[payee_line] = details.get(payee_line, Decimal('0.00')) - amount
        offsets.append(CashOffset(id=s.id, payer=s.payer, payee=s.payee,
                                  payer_category=s.payer_category,
                                  payee_category=s.payee_category,
                                  amount=amount))

    opening_cash = money(sum((f.opening_cash for f in flows.values()), Decimal('0.00')))
    closing_cash = money(sum((f.closing_cash for f in flows.values()), Decimal('0.00')))
    return CashFlow(operating=money(buckets['operating']),
                    investing=money(buckets['investing']),
                    financing=money(buckets['financing']),
                    opening_cash=opening_cash, closing_cash=closing_cash,
                    fx_effect=money(closing_cash - opening_cash
                                    - buckets['operating'] - buckets['investing']
                                    - buckets['financing']),
                    rate_policy=rate_policy,
                    offsets=tuple(offsets),
                    lines=tuple((label, money(details[label]))
                                for category in ('operating', 'investing', 'financing')
                                for rule in load_lines().get(category, ())
                                for label in (str(rule['label']),)
                                if details.get(label)))


def income_statement_by_class(book: Book, ledger: Ledger, year: int, month: int = 12,
                              currency: str | None = None, fx=None,
                              period=None) -> Report:
    """出分类利润表: 按 CAS 30(2026) 的损益类别口径展开

    `period` 给出时按该区间取数 (季 / 半年 / 自定义), 缺省为年初至 month 末的累计口径。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份
    :param currency: 列报币种
    :param fx: 汇率册
    :param period: 期间
    :return: 分类口径利润表
    """
    import calendar as _cal

    from .reports import Row, profit_by_class

    target = target_of(ledger, currency)
    if target == ledger.currency:
        rate = Decimal(1)
    elif period is None:
        rate = period_average_rate(fx, date(year, 1, 1),
                                   date(year, month, _cal.monthrange(year, month)[1]),
                                   ledger.currency, target)
    else:
        rate = period_average_rate(fx, period.start, period.end, ledger.currency, target)
    classes = {k: money(v * rate)
               for k, v in profit_by_class(book, ledger, year, month, period).items()}

    operating = classes['经营']
    op_inv = money(operating + classes['投资'])
    continuing = money(op_inv + classes['筹资'])
    before_tax = money(continuing + classes['终止经营'])
    net = money(before_tax + classes['所得税'])
    rows = tuple(Row(k, v) for k, v in classes.items() if v != 0)
    label = str(period) if period is not None else '%d-%02d' % (year, month)
    return Report(title='利润表(分类口径) %s (%s)' % (label, target),
                  sections=(('损益类别', rows),),
                  totals=(Row('经营利润', operating), Row('经营及投资利润', op_inv),
                          Row('持续经营利润', continuing), Row('利润总额', before_tax),
                          Row('净利润', net)))
