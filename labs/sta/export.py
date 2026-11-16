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
from typing import Dict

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
    """导出单主体: 资产负债、利润、附注、现金流、权益变动与申报表

    `period` 给出时按该区间出利润表、现金流量表与申报表, 且以区间结束日为资产负债表日; 没有 `period` 时用 `as_of`。

    :param book: 账套
    :param ledger: 账簿
    :param entity_id: 主体代号
    :param as_of: 报表日
    :param out_dir: 输出目录
    :param region: 地区代号
    :param period: 期间
    :return: 文件名到文件路径的字典
    """
    if period is not None:
        as_of = period.end
    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, Path] = {}

    def save(name: str, text: str) -> None:
        """落一个文件: 文本以 UTF-8 写盘并登记路径

        :param name: 文件名
        :param text: 文件内容, 末尾自动补一个换行
        """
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
    """按主体导出: 每个主体落到 `root/<entity>/`

    :param book: 账套
    :param ledgers: 各主体账簿
    :param regions: 主体到地区代号
    :param as_of: 报表日
    :param root: 输出根目录
    :param period: 期间
    :return: 主体到「文件名到路径」的字典
    """
    out = {}
    for entity_id, ledger in ledgers.items():
        out[entity_id] = export_entity(book, ledger, entity_id, as_of,
                                       root / entity_id, regions.get(entity_id),
                                       period=period)
    return out


def export_consolidation(book: Book, ledgers: Dict[str, Ledger], spec, as_of: date,
                         out_dir: Path, docs=(), settlements=None, fx=None,
                         period=None, ownership=None) -> Dict[str, Path]:
    """导出合并口径: 四张报表加现金流附注与分部附注

    成员不在本账套时直接拒绝 —— 少一个成员出的合并报表是全零, 比不导出更糟。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param spec: 合并口径
    :param as_of: 报表日
    :param out_dir: 输出目录
    :param docs: 单据
    :param settlements: 内部收付台账
    :param fx: 汇率册
    :param period: 期间
    :param ownership: 股权图
    :return: 文件名到文件路径的字典
    :raises ValueError: 合并口径的成员不在本账套
    """
    from .consolidation import members_missing
    from .equity import consolidated_statement
    from .fx import FxBook
    from .notes import consolidated_cashflow_note, render_segments, segment_note
    from .statements import (consolidated_balance_sheet,
                             consolidated_cashflow,
                             consolidated_income_statement)

    missing = members_missing(spec, ledgers)
    if missing:
        raise ValueError('合并口径 %s 的成员 %s 不在本账套'
                         % (spec.id, ', '.join(missing)))
    fx = FxBook.load() if fx is None else fx
    currency = spec.presentation_currency
    members = {k: v for k, v in ledgers.items() if k in spec.members}
    end = period.end if period is not None else as_of
    start = period.start if period is not None else date(end.year, 1, 1)

    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, Path] = {}

    def save(name: str, text: str) -> None:
        """落一个文件: 文本以 UTF-8 写盘并登记路径

        :param name: 文件名
        :param text: 文件内容, 末尾自动补一个换行
        """
        path = out_dir / name
        path.write_text(text + '\n', encoding='utf-8')
        written[name] = path

    save('balance_sheet.md', consolidated_balance_sheet(
        book, members, end, currency, fx, spec=spec, ownership=ownership).render())
    save('income_statement.md', consolidated_income_statement(
        book, members, list(docs), end.year, end.month, currency, fx,
        period=period, spec=spec, ownership=ownership).render())
    save('cashflow.md', render_cashflow(consolidated_cashflow(
        book, members, end.year, currency, fx, settlements, period=period)))
    save('equity_statement.md', consolidated_statement(
        book, members, spec, start, end, fx, ownership=ownership).render())
    save('cashflow_note.md', consolidated_cashflow_note(
        book, members, end.year, currency, fx, settlements, period=period))
    save('segment.md', render_segments(segment_note(
        book, members, _entities(), spec, end, end.year, currency, fx, docs,
        ownership=ownership)))
    return written


def _entities():
    """读主体清单: 转发到 `multi.load_entities`

    :return: 主体列表
    """
    from .multi import load_entities
    return load_entities()


def main(argv=None) -> int:
    """跑一遍: 导出全部主体与全部合并口径, 打印落盘清单

    :param argv: 命令行参数; `None` 表示取 `sys.argv[1:]`
    :return: 退出码
    """
    import argparse

    from .asof import parse_period
    from .consolidation import load_consolidations
    from .documents import load_documents
    from .flows import load_flows, load_settlements
    from .fx import FxBook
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
    docs, flows = load_documents(FIXTURE), load_flows()
    settlements = load_settlements(contracts=flows[0])
    fx = FxBook.load()
    ledgers = build_ledgers(book, _rules(), docs, flows, entities, fx=fx)
    regions = {e.id: e.region for e in entities}
    files = export_all(book, ledgers, regions, as_of, root, period=period)
    for entity_id, written in files.items():
        print('%s: %s' % (entity_id, ', '.join(sorted(written))))

    for spec in load_consolidations():
        try:
            written = export_consolidation(book, ledgers, spec, as_of,
                                           root / spec.id, docs=docs,
                                           settlements=settlements, fx=fx,
                                           period=period)
        except ValueError as e:
            print('%s: 跳过 (%s)' % (spec.id, e))
            continue
        print('%s: %s' % (spec.id, ', '.join(sorted(written))))
    print('输出目录:', root)
    return 0


def _rules():
    """读规则集: 转发到 `RuleBook.load`

    :return: 规则集
    """
    from .rules import RuleBook
    return RuleBook.load()


if __name__ == '__main__':
    raise SystemExit(main())
