# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表附注: 把"账怎么来的"写成可读段落。

附注不做新计算, 只做**勾稽**: 固定资产净值必须等于报表上的固定资产减累计折旧,
税率必须与契约解析结果一致。数字对不上, 附注就是错的。
"""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List

from mpr.yaml import loads

from .asof import ContractError, as_date
from .assets import FixedAsset, load_assets
from .contracts import Book
from .documents import money
from .ledger import Ledger

SURTAX_LABELS = {'surtax_city': '城市维护建设税', 'surtax_edu': '教育费附加',
                 'surtax_local_edu': '地方教育附加'}
MPM_PATH = Path(__file__).parent / 'spec' / 'report' / 'mpm.yaml'
CONTINGENCY_PATH = Path(__file__).parent / 'spec' / 'report' / 'contingencies.yaml'
SUBSEQUENT_PATH = Path(__file__).parent / 'spec' / 'report' / 'subsequent_events.yaml'

PROBABILITIES = ('probable', 'possible', 'remote')       # 很可能 / 可能 / 极小可能
NATURES = ('adjusting', 'non_adjusting')                  # 调整事项 / 非调整事项
PROBABILITY_LABELS = {'probable': '很可能', 'possible': '可能', 'remote': '极小可能'}
NATURE_LABELS = {'adjusting': '调整事项', 'non_adjusting': '非调整事项'}
TRANSACTION_TYPES = {'interco_trade': '购销商品', 'interco_loan': '资金拆借'}


def load_mpm(path: Path = MPM_PATH) -> list[dict]:
    """读管理层指标: 取 `measures` 段

    :param path: 指标文件路径
    :return: 指标条目列表; 文件里没写该段时为空列表
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or {}
    return raw.get('measures') or []


def management_measures(book: Book, ledger: Ledger, year: int, month: int = 12):
    """管理层业绩指标: 准则口径基础数加逐项调节得到指标值

    返回 [(label, definition, source, base_label, base, [(调整项, 金额)], value)]。指标不改报表, 只是附注里的补充口径; 每一项调节都能落回科目与区间。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param month: 月份, 缺省 12
    :return: 指标列表
    """
    from .reports import _sum_range, profit_by_class

    start = date(year, 1, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    classes = profit_by_class(book, ledger, year, month)
    base = money(sum((v for k, v in classes.items() if k != '所得税'), Decimal('0.00')))
    out = []
    for item in load_mpm():
        value, details = base, []
        for adj in item.get('adjustments') or ():
            codes = [str(c) for c in adj.get('accounts') or ()]
            contribution = -_sum_range(ledger, codes, start, end)
            delta = money(Decimal(str(adj.get('sign', 1))) * contribution)
            value += delta
            details.append((str(adj.get('label', ','.join(codes))), delta))
        out.append((str(item['label']), str(item.get('definition', '')),
                    str(item.get('source', '')), str(item.get('base', '利润总额')),
                    base, details, money(value)))
    return out


def accumulated_of(asset: FixedAsset, as_of: date) -> Decimal:
    """按卡片推算截至某月末的累计折旧

    :param asset: 固定资产卡片
    :param as_of: 截止日
    :return: 累计折旧
    """
    total = Decimal('0.00')
    for year in range(asset.start.year, as_of.year + 1):
        for month in range(1, 13):
            if (year, month) > (as_of.year, as_of.month):
                break
            total += asset.monthly_at(year, month)
    return money(total)


def fixed_asset_note(book: Book, ledger: Ledger, as_of: date) -> List[List[str]]:
    """固定资产附注: 逐卡片给原值、累计折旧与净值, 已处置的整行为 0

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :return: 表格行列表
    """
    rows = []
    for asset in load_assets(org=getattr(ledger, 'org', '') or None):
        if asset.disposed and (asset.disposed.year, asset.disposed.month) <= (as_of.year, as_of.month):
            rows.append([asset.id, asset.name, '0.00', '0.00', '0.00'])   # 已处置, 原值与折旧均已转出
            continue
        accumulated = accumulated_of(asset, as_of)
        rows.append([asset.id, asset.name, str(asset.cost), str(accumulated),
                     str(money(asset.cost - accumulated))])
    return rows


def tax_note(book: Book, as_of: date, region: str | None = None) -> List[List[str]]:
    """税率附注: 同一税种只列期末适用档, 并给出地方口径的来源

    :param book: 账套
    :param as_of: 报表日
    :param region: 行政区划代码; `None` 表示只列全国口径
    :return: 表格行列表
    """
    rows, seen = [], set()
    for item in book.taxes:
        if item.tax in seen:
            continue          # 同一税种只列期末适用档
        seen.add(item.tax)
        try:
            effective = book.tax(as_of, item.tax, region)
        except Exception:
            continue
        applied = '; '.join('%s(%s)' % (p.id, p.source) for p in effective.applied) or '全国法定'
        rows.append([item.tax, '%.4f' % effective.rate, effective.base.source, applied])
    return rows


def _policies(day: date) -> dict | None:
    """取会计政策: 该日生效的那一段

    :param day: 报表日
    :return: 政策条目; 没有生效段时为 `None`
    """
    from mpr.yaml import loads
    path = Path(__file__).parent / 'spec' / 'report' / 'policies.yaml'
    for row in loads(path.read_text(encoding='utf-8')).value or []:
        span = row['effective']
        start = span['from'] if isinstance(span['from'], date) else date.fromisoformat(str(span['from']))
        end_raw = span.get('to')
        end = None if not end_raw else (end_raw if isinstance(end_raw, date) else date.fromisoformat(str(end_raw)))
        if start <= day and (end is None or day <= end):
            return row
    return None


def _account_code(book: Book, ledger: Ledger, day: date, name: str) -> str | None:
    """查科目码: 按名称在当前科目表里找

    :param book: 账套
    :param ledger: 账簿
    :param day: 判定日
    :param name: 科目名称
    :return: 科目编码; 没有该科目时为 `None`
    """
    for account in ledger.coa(book, day):
        if account.name == name:
            return account.code
    return None


def related_parties(entity_ids, day: date, ownership=None) -> list[tuple[str, str, str, str]]:
    """关联方关系: 从股权图推, 不另建一份名录

    只列有账簿的实体: 虚拟汇总节点不是会计主体, 不能当成母公司披露。

    :param entity_ids: 本账套已有的主体代号
    :param day: 报表日
    :param ownership: 股权图; `None` 表示现读
    :return: `(主体, 关联方, 关系, 依据)` 列表, 同一对关系只出现一次
    """
    from .ownership import load_ownership

    groups = ownership if ownership is not None else load_ownership()
    groups = groups.values() if isinstance(groups, dict) else groups
    known, out = set(entity_ids), []
    for group in groups:
        edges = [e for e in group.edges if e.span.covers(day)]
        parents: dict[str, list] = {}
        for edge in edges:
            parents.setdefault(edge.parent, []).append(edge)
            if edge.parent in known and edge.child in known:
                out.append((edge.parent, edge.child, '子公司', '持股 %s%%' % edge.stake))
                out.append((edge.child, edge.parent, '母公司', '被持股 %s%%' % edge.stake))
        for rows in parents.values():
            members = [e.child for e in rows if e.child in known]
            for left in members:
                for right in members:
                    if left != right:
                        out.append((left, right, '同受一方控制', '股权图 %s' % group.group))
    seen, unique = set(), []
    for row in out:
        if row in seen:
            continue
        seen.add(row)
        unique.append(row)
    return unique


def related_party_note(book: Book, ledger: Ledger, day: date,
                       entity_ids=None) -> dict:
    """关联方附注: 关系取股权图、交易取合同主数据、余额取账簿内部往来

    交易金额不解析凭证摘要去猜对方是谁 —— 关联方只认合同主数据里的 `counterparty_entity`, 缺这一项的合同不是关联交易。

    :param book: 账套
    :param ledger: 账簿
    :param day: 报表日
    :param entity_ids: 本账套已有的主体代号
    :return: 含关系、交易与余额的字典
    """
    from .flows import load_flows

    entity = getattr(ledger, 'org', '')
    ids = list(entity_ids or (entity,))
    relations = [(p, q, how, why) for p, q, how, why in related_parties(ids, day)
                 if p == entity]
    related = {q for _, q, _, _ in relations}
    deals = []
    for contract in load_flows()[0]:
        if entity not in (contract.org, contract.counterparty_entity):
            continue
        counterparty = (contract.org if contract.org != entity
                        else contract.counterparty_entity)
        if counterparty not in related:
            continue
        deals.append((contract.signed, counterparty,
                      TRANSACTION_TYPES.get(contract.type, contract.type),
                      money(contract.amount), contract.id))
    balances = {}
    for (code, sub), amount in ledger.trial_balance(day).items():
        if sub != '内部往来':
            continue
        kind = '应收' if amount > 0 else '应付'
        balances[kind] = money(balances.get(kind, Decimal('0.00')) + abs(amount))
    return {'relations': relations, 'deals': sorted(deals), 'balances': balances}


def load_contingencies(path: Path = CONTINGENCY_PATH) -> list[dict]:
    """或有事项契约: 概率档决定确认还是披露, 不允许自由文本糊过去

    :param path: 或有事项文件路径
    :return: 条目列表
    :raises ContractError: 概率档不认识 / 金额为负 / 已确认超过事项金额 / 很可能事项未全额确认 / 非很可能事项确认了预计负债
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    rows = []
    for i, item in enumerate(raw):
        where = '%s[%d]' % (Path(path).name, i)
        probability = str(item.get('probability', ''))
        if probability not in PROBABILITIES:
            raise ContractError('%s: probability %s 不在 %s 内'
                                % (where, probability, PROBABILITIES))
        amount, recognized = money(item.get('amount', 0)), money(item.get('recognized', 0))
        if amount < 0 or recognized < 0:
            raise ContractError('%s: 金额不得为负' % where)
        if recognized > amount:
            raise ContractError('%s: 已确认 %s 超过事项金额 %s' % (where, recognized, amount))
        if probability == 'probable' and recognized != amount:
            raise ContractError('%s: 很可能发生的事项必须按 %s 确认预计负债'
                                % (where, amount))
        if probability != 'probable' and recognized != 0:
            raise ContractError('%s: %s 事项不得确认预计负债' % (where, probability))
        rows.append({'entity': str(item['entity']), 'id': str(item['id']),
                     'as_of': as_date(item['as_of']),
                     'nature': str(item.get('nature', '')),
                     'description': str(item.get('description', '')),
                     'probability': probability, 'amount': amount,
                     'recognized': recognized,
                     'resolved': as_date(item['resolved']) if item.get('resolved') else None,
                     'source': str(item.get('source', ''))})
    return rows


def contingency_note(book: Book, ledger: Ledger, day: date,
                     path: Path = CONTINGENCY_PATH) -> tuple[list[dict], Decimal]:
    """取或有事项附注: 截至报表日未了结的事项, 以及账簿上已确认的预计负债余额(贷方为正)

    :param book: 账套
    :param ledger: 账簿
    :param day: 报表日
    :param path: 或有事项文件路径
    :return: `(事项列表, 已确认预计负债余额)`
    """
    entity = getattr(ledger, 'org', '')
    rows = [r for r in load_contingencies(path)
            if r['entity'] == entity and r['as_of'] <= day
            and (r['resolved'] is None or r['resolved'] > day)]
    code = _account_code(book, ledger, day, '预计负债')
    booked = money(-ledger.balance_of(code, day)) if code else Decimal('0.00')
    return rows, booked


def load_subsequent(path: Path = SUBSEQUENT_PATH) -> tuple[dict, list[dict]]:
    """日后事项契约: 事项日必须落在 (资产负债表日, 批准报出日] 内

    :param path: 日后事项文件路径
    :return: `(主体到 (资产负债表日, 批准报出日) 的字典, 事项列表)`
    :raises ContractError: 缺必备字段 / 批准报出日早于资产负债表日 / 事项日越界 / 事项性质不认识 / 调整事项没指明凭证
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value or {}
    approvals = {}
    for i, row in enumerate(raw.get('approvals') or ()):
        where = '%s.approvals[%d]' % (Path(path).name, i)
        if not row.get('entity') or not row.get('balance_sheet_date') or not row.get('approved'):
            raise ContractError('%s: 需要 entity / balance_sheet_date / approved' % where)
        sheet, approved = as_date(row['balance_sheet_date']), as_date(row['approved'])
        if approved < sheet:
            raise ContractError('%s: 批准报出日 %s 早于资产负债表日 %s'
                                % (where, approved, sheet))
        approvals[str(row['entity'])] = (sheet, approved)

    events = []
    for i, row in enumerate(raw.get('events') or ()):
        where = '%s.events[%d]' % (Path(path).name, i)
        entity = str(row.get('entity', ''))
        if entity not in approvals:
            raise ContractError('%s: %s 未登记报告批准报出日' % (where, entity))
        sheet, approved = approvals[entity]
        day = as_date(row['date'])
        if not sheet < day <= approved:
            raise ContractError('%s: 事项日 %s 不在 (%s, %s] 内'
                                % (where, day, sheet, approved))
        nature = str(row.get('nature', ''))
        if nature not in NATURES:
            raise ContractError('%s: nature %s 不在 %s 内' % (where, nature, NATURES))
        if nature == 'adjusting' and not row.get('voucher'):
            raise ContractError('%s: 调整事项必须指明已在账上体现的凭证' % where)
        events.append({'entity': entity, 'id': str(row['id']), 'date': day,
                       'nature': nature, 'event': str(row.get('event', '')),
                       'amount': money(row.get('amount', 0)),
                       'voucher': str(row.get('voucher', '')),
                       'source': str(row.get('source', ''))})
    return approvals, events


def subsequent_note(ledger: Ledger, day: date,
                    path: Path = SUBSEQUENT_PATH) -> tuple[list[dict], date | None]:
    """取日后事项附注: 调整事项必须已在账上(凭证晚于资产负债表日), 否则拒绝出附注

    :param ledger: 账簿
    :param day: 报表日
    :param path: 日后事项文件路径
    :return: `(事项列表, 批准报出日)`; 该主体没有登记时给 `([], None)`
    :raises ContractError: 调整事项找不到对应凭证
    """
    approvals, events = load_subsequent(path)
    entity = getattr(ledger, 'org', '')
    if entity not in approvals:
        return [], None
    sheet, approved = approvals[entity]
    if sheet != day:
        return [], approved
    rows = [e for e in events if e['entity'] == entity]
    for event in rows:
        if event['nature'] != 'adjusting':
            continue
        booked = any(event['voucher'] in (v.no, v.doc_id) and v.date > sheet
                     for v in ledger.vouchers)
        if not booked:
            raise ContractError('调整事项 %s 未在账上体现: 找不到凭证 %s'
                                % (event['id'], event['voucher']))
    return rows, approved


def segment_note(book: Book, ledgers: dict, entities, spec, day: date, year: int,
                 currency: str, fx=None, docs=(), ownership=None) -> dict:
    """地区分部(CAS 35): 以会计主体为分部, 收入与资产负债按主体归集

    分部不是凭业务线硬拆出来的 —— 账上没有经营分部的内部报告结构, 硬拆就是编数。以法人主体、以其注册地为地区分部, 是这套账唯一有据可依的口径; 分部间交易取内部票据, 抵销列 = 分部合计 − 合并数。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param entities: 主体列表或字典
    :param spec: 合并口径
    :param day: 报表日
    :param year: 年份
    :param currency: 列报币种
    :param fx: 汇率册
    :param docs: 单据
    :param ownership: 股权图
    :return: 分部行、合计、抵销与合并数
    """
    from .reports import balance_sheet, income_statement
    from .statements import (consolidated_balance_sheet,
                             consolidated_income_statement)
    from .translation import average_rate

    info = {e.id: e for e in (entities if not isinstance(entities, dict)
                              else entities.values())}
    revenue_rows = ('营业收入', '主营业务收入')
    internal = {}
    for doc in docs:
        if doc.event != 'internal_sale' or doc.entity not in ledgers:
            continue
        rate = (Decimal(1) if doc.currency == currency
                else average_rate(fx, year, 12, doc.currency, currency))
        internal[doc.entity] = money(internal.get(doc.entity, Decimal('0.00'))
                                     + doc.net * rate)

    rows = []
    for entity_id, ledger in ledgers.items():
        income = income_statement(book, ledger, year, 12)
        ytd = dict(income.sections).get('本年累计', ())
        revenue = money(sum((r.amount for r in ytd if r.label in revenue_rows),
                            Decimal('0.00')))
        sheet = dict((r.label, r.amount) for r in
                     balance_sheet(book, ledger, day).totals)
        entity = info.get(entity_id)
        rows.append({'entity': entity_id, 'name': entity.name if entity else entity_id,
                     'region': entity.region if entity else '',
                     'internal': internal.get(entity_id, Decimal('0.00')),
                     'revenue': revenue,
                     'external': money(revenue - internal.get(entity_id, Decimal('0.00'))),
                     'assets': sheet['资产合计'], 'liabilities': sheet['负债合计']})

    totals = {key: money(sum((r[key] for r in rows), Decimal('0.00')))
              for key in ('revenue', 'external', 'internal', 'assets', 'liabilities')}
    income = consolidated_income_statement(book, ledgers, list(docs), year, 12,
                                           currency, fx, spec=spec,
                                           ownership=ownership)
    merged = dict(income.sections).get('本年累计', ())
    revenue = money(sum((r.amount for r in merged if r.label in revenue_rows),
                        Decimal('0.00')))
    sheet = dict((r.label, r.amount) for r in consolidated_balance_sheet(
        book, ledgers, day, currency, fx, spec=spec, ownership=ownership).totals)
    consolidated_totals = {'revenue': revenue, 'assets': sheet['资产合计'],
                           'liabilities': sheet['负债合计']}
    elimination = {key: money(totals[key] - consolidated_totals[key])
                   for key in consolidated_totals}
    elimination['internal'] = totals['internal']    # 分部间收入全部抵销, 合并数为零
    return {'currency': currency, 'as_of': day.isoformat(), 'year': year,
            'rows': rows, 'total': totals, 'elimination': elimination,
            'consolidated': consolidated_totals}


def render_segments(note: dict) -> str:
    """把分部数据渲染成附注表格; 数字全部来自 `segment_note`, 不另算

    :param note: `segment_note` 的结果
    :return: Markdown 文本
    """
    head = ('| 分部 | 属地 | 对外交易收入 | 分部间交易收入 | 分部收入合计 | 资产总额 | 负债总额 |')
    lines = ['# 分部报告（地区分部）· %s (%s)' % (note['year'], note['currency']), '',
             head, '| --- | --- | --- | --- | --- | --- | --- |']
    lines += ['| %s | %s | %s | %s | %s | %s | %s |'
              % (r['name'], r['region'], r['external'], r['internal'], r['revenue'],
                 r['assets'], r['liabilities']) for r in note['rows']]
    total, off, merged = note['total'], note['elimination'], note['consolidated']
    lines += ['| 分部合计 | — | %s | %s | %s | %s | %s |'
              % (total['external'], total['internal'], total['revenue'],
                 total['assets'], total['liabilities']),
              '| 分部间抵销 | — | — | %s | %s | %s | %s |'
              % (-off['internal'], -off['revenue'], -off['assets'], -off['liabilities']),
              '| 合并合计 | — | %s | 0.00 | %s | %s | %s |'
              % (merged['revenue'], merged['revenue'], merged['assets'],
                 merged['liabilities']), '',
              '分部口径: 以会计主体为经营分部、以其注册地为地区分部; 分部间收入取内部票据, '
              '抵销后与合并报表逐分相等。', '']
    return chr(10).join(lines)


def eps_note(book: Book, ledger: Ledger, year: int, end: date | None = None,
             shares=None) -> dict | None:
    """取每股收益附注: 有普通股登记才列报, 没有就返回 `None` (附注里写「不适用」)

    分子取归母普通股股东的净利润; 单主体没有少数股东, 就是净利润本身。

    :param book: 账套
    :param ledger: 账簿
    :param year: 年份
    :param end: 期末; `None` 表示 12 月 31 日
    :param shares: 股本登记; `None` 表示现读
    :return: 每股收益结果; 该主体没有股本登记时为 `None`
    """
    from .eps import earnings_per_share, load_shares
    from .reports import income_statement

    entity = getattr(ledger, 'org', '')
    registers = load_shares() if shares is None else shares
    register = registers.get(entity)
    if register is None:
        return None
    end = end or date(year, 12, 31)
    income = income_statement(book, ledger, year, end.month)
    profit = dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)']
    result = earnings_per_share(profit, register, date(year, 1, 1), end)
    result['start'] = date(year, 1, 1)
    return result


def render(book: Book, ledger: Ledger, as_of: date, region: str | None = None) -> str:
    """渲染附注: 编制基础、税种、固定资产、会计政策、递延所得税、管理层指标、关联方、或有事项、日后事项、分部与每股收益

    :param book: 账套
    :param ledger: 账簿
    :param as_of: 报表日
    :param region: 行政区划代码
    :return: 附注全文
    """
    regime = book.regime(as_of)
    out = ['# 财务报表附注', '', '## 一、编制基础', '',
           '本账套自 2006-01-01 起按原始票据记账, 报告期末（%s）适用的会计制度为 **%s**（%s）。'
           % (as_of, regime.name, regime.source), '',
           '制度沿革:', '']
    for r in book.regimes:
        out.append('- %s：%s ~ %s，%s' % (r.name, r.span.start, r.span.end or '至今', r.source))

    out += ['', '## 二、主要税种与税率', '',
            '| 税种 | 期末税率 | 依据 | 地方口径 |', '| --- | --- | --- | --- |']
    for row in tax_note(book, as_of, region):
        out.append('| %s | %s | %s | %s |' % tuple(row))

    out += ['', '## 三、固定资产', '',
            '| 卡片 | 名称 | 原值 | 累计折旧 | 净值 |', '| --- | --- | --- | --- | --- |']
    for row in fixed_asset_note(book, ledger, as_of):
        out.append('| %s | %s | %s | %s | %s |' % tuple(row))

    policies = _policies(as_of)
    out += ['', '## 四、主要会计政策', '']
    if policies:
        out += ['- %s（%s）' % (item, policies['source']) for item in policies['items']]
    else:
        out.append('- 未配置当期会计政策。')

    migrations = [v for v in ledger.vouchers if v.memo == '制度切换重分类']
    out += ['', '## 五、会计政策变更', '']
    if migrations:
        for v in migrations:
            out.append('- %s：制度切换重分类 %d 笔分录，依据 %s' % (v.date, len(v.lines), v.source))
    else:
        out.append('- 本期无会计政策变更。')

    from .assets import load_assets
    from .deferred import position

    pos = position(book, ledger, load_assets(), as_of)
    out += ['', '## 六、递延所得税', '']
    if not pos.applicable:
        out.append('- 当期制度采用应付税款法, 不确认递延所得税。')
    else:
        out += ['| 项目 | 金额 |', '| --- | --- |',
                '| 固定资产账面价值 | %s |' % pos.book_value,
                '| 固定资产计税基础 | %s |' % pos.tax_base,
                '| 暂时性差异 | %s |' % pos.difference,
                '| 应确认递延所得税资产 | %s |' % pos.target,
                '| 已确认 | %s |' % pos.recognized, '']
        out.append('按可抵扣暂时性差异 %s × 25%% 确认递延所得税资产; 会计折旧年限短于税法最低年限, '
                   '差异随折旧逐年转回。' % pos.difference)

    measures = management_measures(book, ledger, as_of.year)
    out += ['', '## 七、管理层业绩指标', '']
    if not measures:
        out.append('- 未披露管理层业绩指标。')
    for label, definition, source, base_label, base_value, details, value in measures:
        out += ['### %s' % label, '', '- 定义：%s' % definition,
                '- 来源：%s' % source, '',
                '| 项目 | 金额 |', '| --- | --- |',
                '| %s（准则口径） | %s |' % (base_label, base_value)]
        for name, delta in details:
            out.append('| 调节：%s | %s |' % (name, delta))
        out.append('| %s（管理层口径） | %s |' % (label, value))
        out.append('')

    from .multi import load_entities

    note = related_party_note(book, ledger, as_of,
                              [e.id for e in load_entities()])
    out += ['', '## 八、关联方及关联交易', '']
    if note['relations']:
        out += ['| 关联方 | 关系 | 依据 |', '| --- | --- | --- |']
        out += ['| %s | %s | %s |' % (party, how, why)
                for _, party, how, why in note['relations']]
    else:
        out.append('- 本期无应披露的关联方。')
    if note['deals']:
        out += ['', '| 日期 | 关联方 | 交易类型 | 金额 | 合同 |',
                '| --- | --- | --- | --- | --- |']
        out += ['| %s | %s | %s | %s | %s |' % row for row in note['deals']]
    if note['balances']:
        out += ['', '期末未结算内部往来: 应收 %s、应付 %s。'
                % (note['balances'].get('应收', Decimal('0.00')),
                   note['balances'].get('应付', Decimal('0.00')))]

    rows, booked = contingency_note(book, ledger, as_of)
    out += ['', '## 九、或有事项', '']
    disclosed = [r for r in rows if r['probability'] != 'remote']
    if disclosed:
        out += ['| 事项 | 性质 | 概率档 | 金额 | 已确认 | 说明 |',
                '| --- | --- | --- | --- | --- | --- |']
        out += ['| %s | %s | %s | %s | %s | %s |'
                % (r['id'], r['nature'], PROBABILITY_LABELS[r['probability']],
                   r['amount'], r['recognized'], r['description']) for r in disclosed]
        out += ['', '已确认预计负债合计 %s；账簿"预计负债"余额 %s。'
                % (money(sum((r['recognized'] for r in disclosed), Decimal('0.00'))),
                   booked)]
    else:
        out.append('- 本期无应披露的或有事项。')

    events, approved = subsequent_note(ledger, as_of)
    out += ['', '## 十、资产负债表日后事项', '']
    if approved is None:
        out.append('- 未登记财务报告批准报出日, 不披露日后事项。')
    elif not events:
        out.append('- 截至批准报出日 %s 无应披露的日后事项。' % approved)
    else:
        out += ['财务报告批准报出日: %s。' % approved, '',
                '| 事项 | 日期 | 类别 | 金额 | 说明 | 依据 |',
                '| --- | --- | --- | --- | --- | --- |']
        out += ['| %s | %s | %s | %s | %s | %s |'
                % (e['id'], e['date'], NATURE_LABELS[e['nature']], e['amount'],
                   e['event'], e['source']) for e in events]

    eps = eps_note(book, ledger, as_of.year, end=as_of)
    out += ['', '## 十一、每股收益', '']
    if eps is None:
        out.append('- 不适用: 本主体未发行普通股。')
    else:
        out += ['| 项目 | %s-01-01~%s |' % (as_of.year, as_of), '| --- | --- |',
                '| 归属于普通股股东的净利润 | %s |' % eps['profit'],
                '| 发行在外普通股加权平均数 | %s |' % eps['weighted'],
                '| 基本每股收益 | %s |' % eps['basic'],
                '| 稀释每股收益 | %s |' % eps['diluted'], '',
                '分母按天数加权: 期内股数变更从变更当日起计入新数; 稀释性潜在普通股 '
                '%s 股。' % eps['dilutive_shares']]
    return '\n'.join(out) + '\n'


def consolidated_cashflow_note(book: Book, ledgers, year: int, currency: str, fx,
                               settlements=None, rate_policy: str = 'period_average',
                               period=None) -> str:
    """合并现金流量表附注: 政策、汇率来源、汇率影响调节与内部抵消

    只做披露与勾稽, 不另算一套数: 表内每个金额都取自 `statements.consolidated_cashflow`, OCI 余额取自 `multi.consolidated`。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param year: 年份
    :param currency: 列报币种
    :param fx: 汇率册
    :param settlements: 内部收付台账
    :param rate_policy: 流量折算政策
    :param period: 期间
    :return: 附注全文
    """
    from . import statements
    from .cashflow import RATE_POLICY_LABELS
    from .multi import consolidated
    from .translation import OCI_FX

    flow = statements.consolidated_cashflow(book, ledgers, year, currency, fx,
                                            settlements, rate_policy, period)
    end = period.end if period is not None else date(year, 12, 31)
    label = str(period) if period is not None else str(year)

    lines = ['# 合并现金流量表附注 · %s (%s)' % (label, currency), '',
             '## 一、折算政策', '',
             '- 流量: %s' % RATE_POLICY_LABELS.get(rate_policy, rate_policy),
             '- 期初/期末现金: 分别按期初日、报表日的官方即期汇率折算',
             '- 列报币种: %s; 折算只发生在出表阶段, 成员账簿与内部抵消均按原币' % currency,
             '', '## 二、汇率来源', '',
             '| 功能币 | 报价来源 | 辖区 | 机制 | 定盘时点 | 定盘日 | 形成方式 |',
             '| --- | --- | --- | --- | --- | --- | --- |']
    rows = []
    for code in sorted({getattr(ledger, 'currency', 'CNY') for ledger in ledgers.values()}):
        if code == currency:
            continue
        quote = fx.quote(end, code)
        rows.append('| %s | %s | %s | %s | %s | %s | %s |' % (
            code, quote.source or '—', quote.jurisdiction or '—', quote.mechanism,
            quote.fixing_time or '—', quote.publish_date or '—', quote.formation or '—'))
    lines += rows or ['| — | — | — | — | — | — | — |', '',
                      '成员功能币均为列报币种, 本期不涉及报表折算。']

    lines += ['', '## 三、汇率影响行调节', '',
              '| 项目 | 金额 |', '| --- | --- |',
              '| 期初现金及现金等价物余额 | %s |' % flow.opening_cash,
              '| 经营活动产生的现金流量净额 | %s |' % flow.operating,
              '| 投资活动产生的现金流量净额 | %s |' % flow.investing,
              '| 筹资活动产生的现金流量净额 | %s |' % flow.financing,
              '| 汇率变动对现金及现金等价物的影响 | %s |' % flow.fx_effect,
              '| 期末现金及现金等价物余额 | %s |' % flow.closing_cash, '',
              '恒等式: %s + (%s) + (%s) = %s' % (
                  flow.opening_cash, flow.net, flow.fx_effect, flow.closing_cash), '']

    lines += ['## 四、内部收付抵消', '']
    if flow.offsets:
        lines += ['| 台账 | 付款方 | 收款方 | 付款分类 | 收款分类 | 金额 |',
                  '| --- | --- | --- | --- | --- | --- |']
        lines += ['| %s | %s | %s | %s | %s | %s |'
                  % (o.id, o.payer, o.payee, o.payer_category, o.payee_category, o.amount)
                  for o in flow.offsets]
        lines += ['', '抵消按台账原币折算一次, 两侧扣同一个数, 因此不产生折算差; '
                      '期初/期末余额不受影响。', '']
    else:
        lines += ['本期无内部收付抵消。', '']

    reserve = consolidated(ledgers, book=book, day=end, fx=fx,
                           target=currency).get(OCI_FX, Decimal('0.00'))
    lines += ['## 五、与 OCI 的边界', '',
              '汇率影响行只吸收现金及现金等价物自身的时点折算差, 不是汇兑损益, '
              '也不与 OCI 外币报表折算差额互相冲抵。', '',
              '期末 OCI-FX 余额: %s' % reserve, '']
    return chr(10).join(lines)


def main() -> int:
    """跑一遍: 导入示例批次、结转后打印 2026 年附注

    :return: 退出码
    """
    from .contracts import Book as B
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE, Importer
    from .period import close_all
    from .rules import RuleBook

    book, ledger = B.load(), Ledger()
    Importer(book, RuleBook.load(), ledger, flows=load_flows()).import_batch(load_documents(FIXTURE))
    close_all(book, ledger, rules=RuleBook.load(), region='310000')
    as_of = date(2026, 12, 31)
    print(render(book, ledger, as_of, region='310000'))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
