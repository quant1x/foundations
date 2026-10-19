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

import yaml

from .assets import FixedAsset, load_assets
from .contracts import Book
from .documents import money
from .ledger import Ledger

SURTAX_LABELS = {'surtax_city': '城市维护建设税', 'surtax_edu': '教育费附加',
                 'surtax_local_edu': '地方教育附加'}
MPM_PATH = Path(__file__).parent / 'data' / 'report' / 'mpm.yaml'


def load_mpm(path: Path = MPM_PATH) -> list[dict]:
    raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    return raw.get('measures') or []


def management_measures(book: Book, ledger: Ledger, year: int, month: int = 12):
    """管理层业绩指标: 准则口径基础数 + 逐项调节 = 指标值。

    返回 [(label, definition, source, base_label, base, [(调整项, 金额)], value)]。
    指标不改报表, 只是附注里的补充口径; 每一项调节都能落回科目与区间。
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
    """按卡片推算截至某月末的累计折旧。"""
    total = Decimal('0.00')
    for year in range(asset.start.year, as_of.year + 1):
        for month in range(1, 13):
            if (year, month) > (as_of.year, as_of.month):
                break
            total += asset.monthly_at(year, month)
    return money(total)


def fixed_asset_note(book: Book, ledger: Ledger, as_of: date) -> List[List[str]]:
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
    import yaml as _yaml
    path = Path(__file__).parent / 'data' / 'report' / 'policies.yaml'
    for row in _yaml.safe_load(path.read_text(encoding='utf-8')) or []:
        span = row['effective']
        start = span['from'] if isinstance(span['from'], date) else date.fromisoformat(str(span['from']))
        end_raw = span.get('to')
        end = None if not end_raw else (end_raw if isinstance(end_raw, date) else date.fromisoformat(str(end_raw)))
        if start <= day and (end is None or day <= end):
            return row
    return None


def render(book: Book, ledger: Ledger, as_of: date, region: str | None = None) -> str:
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
    return '\n'.join(out) + '\n'


def consolidated_cashflow_note(book: Book, ledgers, year: int, currency: str, fx,
                               settlements=None, rate_policy: str = 'period_average',
                               period=None) -> str:
    """合并现金流量表附注: 政策、汇率来源、汇率影响调节与内部抵消。

    只做披露与勾稽, 不另算一套数: 表内每个金额都取自 `statements.consolidated_cashflow`,
    OCI 余额取自 `multi.consolidated`, 两处口径与主表一致。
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
