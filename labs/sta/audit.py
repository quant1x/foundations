# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""稽查断言: 把"当期稽查看什么"变成可执行检查。

断言元数据(生效区间、条文出处)在 `data/audit/*.yaml`, 判定逻辑在本模块的 CHECKS 里,
两边以 check id 对齐 —— 只有一边存在, 加载或执行时就会报错。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Sequence

import yaml

from .asof import ContractError, Span, parse_span
from .contracts import Book
from .documents import Document
from .ledger import Voucher
from .rules import RuleBook

AUDIT_DIR = Path(__file__).parent / 'data' / 'audit'


@dataclass(frozen=True)
class Assertion:
    id: str
    span: Span
    checks: tuple[str, ...]
    source: str
    events: tuple[str, ...] = ()     # 适用业务类型; 空表示全部


def _has_input_tax(voucher: Voucher) -> bool:
    return any('进项税额' in line.sub for line in voucher.lines)


def check_deductible_requires_special(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """有进项税额, 票种就必须在可抵扣清单里。"""
    if _has_input_tax(voucher) and doc.kind not in rules.of(doc.event).policy.deductible_kinds:
        return '票种 %s 不可抵扣, 却记了进项税额' % doc.kind
    return ''


def check_welfare_no_deduction(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """集体福利的进项一律不得抵扣。"""
    if doc.purpose == 'welfare' and _has_input_tax(voucher):
        return '集体福利不得抵扣进项'
    return ''


def check_petty_ceiling(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """无票支出不得超过小额零星上限。"""
    if doc.kind in rules.of(doc.event).policy.no_tax_kinds and doc.amount > rules.of(doc.event).policy.petty_threshold:
        return '无票支出 %s 超过上限 %s' % (doc.amount, rules.of(doc.event).policy.petty_threshold)
    return ''


def check_voucher_traceable(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """凭证必须能回溯到规则出处与原件。"""
    if not voucher.source:
        return '凭证缺少规则出处'
    if not doc.source:
        return '票据缺少原件出处'
    return ''


CHECKS: Dict[str, Callable[[Document, Voucher, OfficeRules], str]] = {
    'deductible_requires_special': check_deductible_requires_special,
    'welfare_no_deduction': check_welfare_no_deduction,
    'petty_ceiling': check_petty_ceiling,
    'voucher_traceable': check_voucher_traceable,
}


class AuditBook:
    def __init__(self, assertions: Sequence[Assertion]):
        self.assertions = list(assertions)
        for a in self.assertions:
            unknown = [c for c in a.checks if c not in CHECKS]
            if unknown:
                raise ContractError('断言 %s 引用了未实现的检查: %s'
                                    % (a.id, ', '.join(unknown)))

    @classmethod
    def load(cls, path: Path = AUDIT_DIR / 'office_purchase.yaml') -> 'AuditBook':
        raw = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []
        out = []
        for i, item in enumerate(raw):
            where = 'audit[%d]' % i
            out.append(Assertion(id=str(item['id']), span=parse_span(item.get('effective'), where),
                                 checks=tuple(item.get('checks') or ()),
                                 source=str(item.get('source', '')),
                                 events=tuple(item.get('events') or ())))
        return cls(out)

    def run(self, docs: Iterable[Document], vouchers: Iterable[Voucher],
            rules: RuleBook) -> List[str]:
        """返回问题清单; 空表示当期断言全通过。"""
        by_doc = {d.id: d for d in docs}
        problems = []
        for voucher in vouchers:
            doc = by_doc.get(voucher.doc_id)
            if doc is None:
                continue
            for a in self.assertions:
                if not a.span.covers(voucher.date):
                    continue
                if a.events and doc.event not in a.events:
                    continue
                for name in a.checks:
                    reason = CHECKS[name](doc, voucher, rules)
                    if reason:
                        problems.append('%s/%s: %s (%s)'
                                        % (a.id, voucher.no, reason, a.source))
        return problems


def main() -> int:
    book = Book.load()
    rules = RuleBook.load()
    from .documents import load_documents
    from .importer import FIXTURE, Importer
    from .ledger import Ledger

    docs = load_documents(FIXTURE)
    ledger = Ledger()
    Importer(book, rules, ledger).import_batch(docs)
    problems = AuditBook.load().run(docs, ledger.vouchers, rules)
    print('稽查断言问题 %d 条' % len(problems))
    for p in problems:
        print('   - %s' % p)
    return 1 if problems else 0


if __name__ == '__main__':
    raise SystemExit(main())
