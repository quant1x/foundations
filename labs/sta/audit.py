# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""稽查断言: 把"当期稽查看什么"变成可执行检查。

断言元数据(生效区间、条文出处)在 `spec/audit/*.yaml`, 判定逻辑在本模块的 CHECKS 里,
两边以 check id 对齐 —— 只有一边存在, 加载或执行时就会报错。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Sequence

from mpr.yaml import loads

from .asof import ContractError, Span, parse_span
from .contracts import Book
from .documents import Document
from .ledger import Voucher
from .rules import RuleBook

AUDIT_DIR = Path(__file__).parent / 'spec' / 'audit'


@dataclass(frozen=True)
class Assertion:
    id: str
    span: Span
    checks: tuple[str, ...]
    source: str
    events: tuple[str, ...] = ()     # 适用业务类型; 空表示全部


def _has_input_tax(voucher: Voucher) -> bool:
    """判进项税额: 凭证里有没有进项税额分录

    :param voucher: 凭证
    :return: 有为 `True`
    """
    return any('进项税额' in line.sub for line in voucher.lines)


def check_deductible_requires_special(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """检查: 有进项税额, 票种就必须在可抵扣清单里

    :param doc: 票据
    :param voucher: 凭证
    :param rules: 规则集
    :return: 问题说明; 无问题为空串
    """
    if _has_input_tax(voucher) and doc.kind not in rules.of(doc.event).policy.deductible_kinds:
        return '票种 %s 不可抵扣, 却记了进项税额' % doc.kind
    return ''


def check_welfare_no_deduction(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """检查: 集体福利的进项一律不得抵扣

    :param doc: 票据
    :param voucher: 凭证
    :param rules: 规则集
    :return: 问题说明; 无问题为空串
    """
    if doc.purpose == 'welfare' and _has_input_tax(voucher):
        return '集体福利不得抵扣进项'
    return ''


def check_petty_ceiling(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """检查: 无票支出不得超过小额零星上限

    :param doc: 票据
    :param voucher: 凭证
    :param rules: 规则集
    :return: 问题说明; 无问题为空串
    """
    if doc.kind in rules.of(doc.event).policy.no_tax_kinds and doc.amount > rules.of(doc.event).policy.petty_threshold:
        return '无票支出 %s 超过上限 %s' % (doc.amount, rules.of(doc.event).policy.petty_threshold)
    return ''


def check_voucher_traceable(doc: Document, voucher: Voucher, rules: RuleBook) -> str:
    """检查: 凭证必须能回溯到规则出处与原件

    :param doc: 票据
    :param voucher: 凭证
    :param rules: 规则集
    :return: 问题说明; 无问题为空串
    """
    if not voucher.source:
        return '凭证缺少规则出处'
    if not doc.source:
        return '票据缺少原件出处'
    return ''


CHECKS: Dict[str, Callable[[Document, Voucher, RuleBook], str]] = {
    'deductible_requires_special': check_deductible_requires_special,
    'welfare_no_deduction': check_welfare_no_deduction,
    'petty_ceiling': check_petty_ceiling,
    'voucher_traceable': check_voucher_traceable,
}


class AuditBook:
    def __init__(self, assertions: Sequence[Assertion]):
        """构造: 记下断言并校准检查函数, 有一边缺失就报错

        :param assertions: 断言列表
        :raises ContractError: 断言引用了未实现的检查
        """
        self.assertions = list(assertions)
        for a in self.assertions:
            unknown = [c for c in a.checks if c not in CHECKS]
            if unknown:
                raise ContractError('断言 %s 引用了未实现的检查: %s'
                                    % (a.id, ', '.join(unknown)))

    @classmethod
    def load(cls, path: Path = AUDIT_DIR / 'office_purchase.yaml') -> AuditBook:
        """读断言: 从 `spec/audit/*.yaml` 读断言清单

        :param path: 断言文件路径
        :return: 断言集
        """
        raw = loads(Path(path).read_text(encoding='utf-8')).value or []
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
        """跑断言: 逐张凭证按生效区间与业务类型套检查

        :param docs: 票据
        :param vouchers: 凭证
        :param rules: 规则集
        :return: 问题清单; 空表示当期断言全通过
        """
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
    """跑一遍: 导入示例批次后逐条跑断言

    :return: 退出码; 有问题返回 1
    """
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
