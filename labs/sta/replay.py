# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""反结账与重放。

某张票据更正后, 只需要把受影响期间之后的凭证全部丢掉重算 —— 结果必须与
"从零全量重算"逐位一致, 否则说明某处计算依赖了执行顺序或残留状态。
"""

from __future__ import annotations

from datetime import date
from typing import Iterable, Sequence

from .contracts import Book
from .documents import Document
from .importer import Importer
from .ledger import Ledger
from .period import close_all


def build(book: Book, rules, docs: Sequence[Document], flows=None,
          region: str | None = None, assets=None, fx=None) -> Ledger:
    """从零建账: 导入 + 结转。"""
    ledger = Ledger()
    Importer(book, rules, ledger, region=region, flows=flows, fx=fx).import_batch(docs)
    close_all(book, ledger, region=region, rules=rules, assets=assets, flows=flows, fx=fx)
    return ledger


def rebuild(book: Book, rules, ledger: Ledger, docs: Sequence[Document],
            since: date, flows=None, region: str | None = None, assets=None, fx=None) -> int:
    """反结账到 since 并重算该日之后的全部内容, 返回被丢弃的凭证数。"""
    removed = ledger.truncate(since)
    affected = [d for d in docs if d.issued >= since]
    Importer(book, rules, ledger, region=region, flows=flows, fx=fx).import_batch(affected)
    close_all(book, ledger, region=region, rules=rules, assets=assets, flows=flows, fx=fx)
    return removed


def replay_matches(book: Book, rules, docs: Sequence[Document], since: date,
                   flows=None, region: str | None = None, assets=None, fx=None) -> tuple[bool, str]:
    """局部重放 vs 全量重算: 一致返回 (True, '')。"""
    full = build(book, rules, docs, flows, region, assets, fx)
    partial = build(book, rules, docs, flows, region, assets, fx)
    rebuild(book, rules, partial, docs, since, flows, region, assets, fx)
    if full.digest() != partial.digest():
        only_full = [x for x in full.digest() if x not in partial.digest()][:1]
        only_part = [x for x in partial.digest() if x not in full.digest()][:1]
        return False, ('重放不一致: 全量 %d 张 / 局部 %d 张; 仅全量有 %s; 仅局部有 %s'
                       % (len(full.vouchers), len(partial.vouchers), only_full, only_part))
    return True, ''
