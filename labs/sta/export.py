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
from .ledger import Ledger
from .cashflow import build as build_cashflow
from .cashflow import render as render_cashflow
from .comparison import build as build_comparison
from .comparison import render as render_comparison
from .notes import fixed_asset_note, render as render_notes, tax_note
from .reports import balance_sheet, income_statement


def export_entity(book: Book, ledger: Ledger, entity_id: str, as_of: date,
                  out_dir: Path, region: str | None = None) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, Path] = {}

    def save(name: str, text: str) -> None:
        path = out_dir / name
        path.write_text(text + '\n', encoding='utf-8')
        written[name] = path

    save('balance_sheet.md', balance_sheet(book, ledger, as_of).render())
    save('income_statement.md', income_statement(book, ledger, as_of.year, as_of.month).render())
    save('notes.md', render_notes(book, ledger, as_of, region))
    save('cashflow.md', render_cashflow(build_cashflow(book, ledger, as_of.year)))
    period = vat_period(ledger, as_of.year, as_of.month)
    if period:
        save('vat_return.md', render_vat(ledger, period))

    years = sorted({v.date.year for v in ledger.vouchers})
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
               as_of: date, root: Path) -> Dict[str, Dict[str, Path]]:
    """按主体分别导出到 root/<entity>/。"""
    out = {}
    for entity_id, ledger in ledgers.items():
        out[entity_id] = export_entity(book, ledger, entity_id, as_of,
                                       root / entity_id, regions.get(entity_id))
    return out


def main() -> int:
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE
    from .multi import build_ledgers, load_entities

    root = Path(__file__).parent.parent.parent / 'temp' / 'sta-export'
    book, entities = Book.load(), load_entities()
    ledgers = build_ledgers(book, _rules(), load_documents(FIXTURE), load_flows(), entities)
    regions = {e.id: e.region for e in entities}
    files = export_all(book, ledgers, regions, date(2026, 12, 31), root)
    for entity_id, written in files.items():
        print('%s: %s' % (entity_id, ', '.join(sorted(written))))
    print('输出目录:', root)
    return 0


def _rules():
    from .rules import RuleBook
    return RuleBook.load()


if __name__ == '__main__':
    raise SystemExit(main())
