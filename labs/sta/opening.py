# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""期初余额导入。

企业接存量账时, 第一件事是把历史科目余额表导进来。三条校验:
- 科目必须在**该日期**的科目表里存在(2006 年不能导入 2007 年的科目);
- 损益类科目不得出现在期初(应已在以前年度结平);
- 借贷必须相等 —— 不平的期初不允许入账, 也不允许"自动找平"。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Sequence

from mpr.yaml import loads

from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher

OPENING_DIR = Path(__file__).parent / 'data' / 'opening'


class OpeningError(ValueError):
    """期初余额不合规。"""


@dataclass(frozen=True)
class OpeningLine:
    account: str
    amount: Decimal      # 借正贷负
    sub: str = ''


def load_opening(entity_id: str, path: Path | None = None) -> tuple[date | None, List[OpeningLine]]:
    """读期初: 取某主体的期初余额表

    :param entity_id: 主体代号
    :param path: 期初文件路径; `None` 表示取 `data/opening` 下的同名文件
    :return: `(期初日期, 明细)`; 没有期初文件时返回 `(None, [])`
    """
    file = path or (OPENING_DIR / ('%s.yaml' % entity_id))
    if not Path(file).exists():
        return None, []
    raw = loads(Path(file).read_text(encoding='utf-8')).value or {}
    day = raw.get('as_of')
    day = day if isinstance(day, date) else date.fromisoformat(str(day))
    rows = raw.get('lines') or []
    return day, [OpeningLine(account=str(r['account']), amount=money(r['amount']),
                             sub=str(r.get('sub', ''))) for r in rows]


def validate(book: Book, ledger: Ledger, day: date,
             lines: Sequence[OpeningLine]) -> None:
    """校验期初: 科目在该日科目表里存在、不含损益类、借贷相等

    :param book: 账套
    :param ledger: 账簿
    :param day: 期初日期
    :param lines: 期初明细
    :raises OpeningError: 科目不存在 / 含损益类 / 借贷不平
    """
    codes = {a.code for a in ledger.coa(book, day)}
    total = Decimal('0.00')
    for line in lines:
        if line.account not in codes:
            raise OpeningError('科目 %s 在 %s 的科目表中不存在' % (line.account, day))
        if any(a.code == line.account and a.category == '损益' for a in ledger.coa(book, day)):
            raise OpeningError('期初不得包含损益类科目 %s' % line.account)
        total += line.amount
    if total != 0:
        raise OpeningError('期初借贷不平: 合计 %s' % total)


def import_opening(book: Book, ledger: Ledger, day: date, lines: Sequence[OpeningLine],
                   source: str = '期初余额导入') -> Voucher:
    """导入期初: 校验通过后落一张期初凭证

    :param book: 账套
    :param ledger: 账簿
    :param day: 期初日期
    :param lines: 期初明细
    :param source: 凭证来源
    :return: 已入账的期初凭证
    :raises OpeningError: 明细为空或未通过校验
    """
    if not lines:
        raise OpeningError('期初为空')
    validate(book, ledger, day, lines)
    voucher = Voucher(no='初-%s' % day.strftime('%Y%m%d'), doc_id='OPENING-BALANCE', date=day,
                      memo='期初余额导入', lines=tuple(Line(l.account, l.amount, l.sub)
                                                  for l in lines),
                      source=source)
    ledger.post(voucher)
    return voucher


def main() -> int:
    """跑一遍: 读 SH-01 的期初余额表并导入, 打印借贷合计与平衡结果

    :return: 退出码; 没有期初文件时返回 1
    """
    from .contracts import Book as B
    from .ledger import Ledger

    book, day = B.load(), date(2006, 1, 1)
    day, lines = load_opening('SH-01')
    if day is None:                      # 没有期初文件
        print('SH-01 没有期初余额表')
        return 1
    ledger = Ledger()
    import_opening(book, ledger, day, lines, '存量账 2006-01-01 科目余额表')
    print('期初 %d 行, 借 %s / 贷 %s, 平衡 %s'
          % (len(lines), ledger.total()[0], ledger.total()[1],
             ledger.total()[0] == ledger.total()[1]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
