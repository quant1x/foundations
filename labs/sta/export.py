# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""导出: 把账簿与报表落成文件。

导出只是"渲染", 不做任何计算 —— 每个数字都来自 reports / notes / filing,
这样导出的文件与屏幕上的报表不会有第二套口径。
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Dict, Sequence

from .contracts import Book
from .filing import of as vat_period
from .filing import render as render_vat
from .filing import span as vat_span
from .ledger import Ledger
from .cashflow import render as render_cashflow
from .comparison import build as build_comparison
from .equity import statement as equity_statement
from .comparison import render as render_comparison
from .notes import fixed_asset_note, render as render_notes, tax_note
from .reports import balance_sheet, income_statement
from .statements import cashflow as statement_cashflow


def export_entity(book: Book, ledger: Ledger, entity_id: str, as_of: date,
                  out_dir: Path, region: str | None = None,
                  period=None) -> Dict[str, Path]:
    """导出单主体报表; `period` 给出时按该区间出利润表、现金流量表与申报表。

    `as_of` 只在没有 `period` 时使用; 给了区间就以区间结束日为资产负债表日。
    """
    if period is not None:
        as_of = period.end
    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, Path] = {}

    def save(name: str, text: str) -> None:
        path = out_dir / name
        path.write_text(text + '\n', encoding='utf-8')
        written[name] = path

    save('balance_sheet.md', balance_sheet(book, ledger, as_of).render())
    save('income_statement.md',
         income_statement(book, ledger, as_of.year, as_of.month, period=period).render())
    save('notes.md', render_notes(book, ledger, as_of, region))
    save('cashflow.md',
         render_cashflow(statement_cashflow(book, ledger, as_of.year, period=period)))
    start = period.start if period is not None else date(as_of.year, 1, 1)
    save('equity_statement.md', equity_statement(book, ledger, start, as_of).render())
    vat = (vat_span(ledger, period.start, period.end) if period is not None
           else vat_period(ledger, as_of.year, as_of.month))
    if vat:
        save('vat_return.md', render_vat(ledger, vat))

    years = sorted({v.date.year for v in ledger.vouchers if v.date <= as_of})
    if years:
        save('comparison.md', render_comparison(build_comparison(book, ledger, years)))

    # 附注表格单独落 CSV, 便于下游直接取数
    assets = ['卡片,名称,原值,累计折旧,净值'] + [','.join(r) for r in fixed_asset_note(book, ledger, as_of)]
    save('note_fixed_assets.csv', chr(10).join(assets))
    taxes = ['税种,期末税率,依据,地方口径'] + [','.join(r) for r in tax_note(book, as_of, region)]
    save('note_tax_rates.csv', chr(10).join(taxes))

    rows = ['科目,明细,余额']
    for (code, sub), amount in sorted(ledger.trial_balance(as_of).items()):
        rows.append('%s,%s,%s' % (code, sub, amount))
    save('trial_balance.csv', '\n'.join(rows))
    return written


def export_all(book: Book, ledgers: Dict[str, Ledger], regions: Dict[str, str],
               as_of: date, root: Path, period=None) -> Dict[str, Dict[str, Path]]:
    """按主体分别导出到 root/<entity>/。"""
    out = {}
    for entity_id, ledger in ledgers.items():
        out[entity_id] = export_entity(book, ledger, entity_id, as_of,
                                       root / entity_id, regions.get(entity_id),
                                       period=period)
    return out


def main(argv=None) -> int:
    import argparse

    from .asof import parse_period
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities

    ap = argparse.ArgumentParser(description='导出 STA 报表')
    ap.add_argument('--as-of', default='2026-12-31')
    ap.add_argument('--period', default='')
    ap.add_argument('--out', default='')
    args = ap.parse_args(argv)
    root = Path(args.out) if args.out else (
        Path(__file__).parent.parent.parent / 'temp' / 'sta-export')
    period = parse_period(args.period) if args.period else None
    as_of = date.fromisoformat(args.as_of)
    book, entities = Book.load(), load_entities()
    ledgers = build_ledgers(book, _rules(), load_documents(FIXTURE), load_flows(), entities)
    regions = {e.id: e.region for e in entities}
    files = export_all(book, ledgers, regions, as_of, root, period=period)
    for entity_id, written in files.items():
        print('%s: %s' % (entity_id, ', '.join(sorted(written))))
    print('输出目录:', root)
    return 0


def _rules():
    from .rules import RuleBook
    return RuleBook.load()


if __name__ == '__main__':
    raise SystemExit(main())
