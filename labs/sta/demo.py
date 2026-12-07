# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""演示账套: 用造的数据把民航那几张表跑起来。

真实业务数据不进仓库, 但"表能不能出数、勾稽对不对"必须能验证。这里按 YAML 造一套账,
科目、标签、勾稽关系都照真实业务的结构摆, 换掉数字就是另一套演示。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from mpr.yaml import loads

from .assets import assets_from_rows
from .contracts import Book
from .ledger import Ledger, Line, Voucher
from .period import open_books
from .volumes import Volumes

DEMO = Path(__file__).parent / 'data' / 'demo' / 'minhang_2004.yaml'


def load(path=DEMO):
    """读演示账套: 造一套账并返回建好的台账

    截止日取最后一笔凭证的日期。

    :param path: 演示账套文件路径
    :return: `(账簿, 业务量, 固定资产台账, 截止日)`
    """
    raw = loads(Path(path).read_text(encoding='utf-8')).value
    ledger = Ledger()
    ledger.org = raw['org']
    ledger.industry = raw['industry']
    first = min(item['date'] for item in raw['vouchers'])
    open_books(Book.load(), ledger, date(first.year, 1, 1), Decimal(str(raw['capital'])))
    last = first
    for index, item in enumerate(raw['vouchers'], 1):
        day = date.fromisoformat(str(item['date']))
        lines = tuple(Line(str(line['account']), Decimal(str(line['amount'])),
                           aux=tuple(line.get('aux') or ()))
                      for line in item['lines'])
        ledger.post(Voucher(no='D%02d' % index, doc_id='D%02d' % index, date=day,
                            memo=item['memo'], lines=lines))
        last = max(last, day)
    volumes = Volumes()
    for item in raw.get('volumes') or []:
        row = dict(item)
        volumes.put(row.pop('航线'), row.pop('机型'), row)
    return ledger, volumes, assets_from_rows(raw.get('assets')), last


def tables(book: Book | None = None, path=DEMO) -> dict:
    """算全部表: 把演示账套能出的表都算一遍

    :param book: 账套; 不传则读默认账套
    :param path: 演示账套文件路径
    :return: 表号到表的字典
    """
    from .reports import (minhang_01, minhang_02, minhang_03, minhang_04, minhang_05, minhang_06,
                          minhang_07, minhang_08, minhang_09, minhang_10, minhang_12,
                          minhang_11, minhang_13, minhang_14, minhang_16, minhang_20, minhang_21, minhang_22)

    book = book or Book.load()
    ledger, volumes, assets, as_of = load(path)
    prior = (loads(Path(path).read_text(encoding='utf-8')).value or {}).get('prior') or {}
    return {
        '01': minhang_01(book, ledger, as_of),
        '02': minhang_02(book, ledger, as_of),
        '03': minhang_03(book, ledger, volumes, as_of),
        '04': minhang_04(book, ledger, volumes, as_of),
        '05': minhang_05(book, ledger, as_of),
        '06': minhang_06(book, ledger, as_of),
        '07': minhang_07(book, ledger, as_of),
        '08': minhang_08(book, ledger, as_of),
        '09': minhang_09(book, ledger, as_of),
        '10': minhang_10(book, ledger, as_of),
        '11': minhang_11(book, ledger, volumes, as_of, prior),
        # 上年对照见 data/demo/minhang_2004.yaml 的 prior 段
        '12': minhang_12(book, ledger, volumes, as_of),
        '13': minhang_13(book, ledger, volumes, as_of),
        '14': minhang_14(book, ledger, as_of),
        '16': minhang_16(book, ledger, volumes, as_of, assets),
        '21': minhang_21(volumes),
        '20': minhang_20(book, ledger, as_of),
        '22': minhang_22(book, ledger, volumes, as_of=as_of),
    }


def main() -> None:
    """跑一遍演示账套: 先看 22 表的逐航线结果, 再看各表的行数与末行合计。"""
    result = tables()
    rows22 = {route: dict(zip(result['22'].columns, values)) for route, values in result['22'].rows}
    print('%-6s %12s %12s %12s %12s %10s'
          % ('航线', '收入', '收入净额', '变动成本', '利润', '吨公里收入'))
    for route, row in rows22.items():
        print('%-6s %12s %12s %12s %12s %10s' % (route, row['L21'], row['L28'], row['L29'],
                                                 row['L64'], row['L69']))
    print()
    from .tieout import check_cross, check_minhang
    for label, errs in (('表内', check_minhang(result)), ('跨表', check_cross(result))):
        print('%s勾稽: %s' % (label, '无差异' if not errs else '%d 处差异' % len(errs)))
        for item in errs:
            print('   - %s' % item)
    print()
    print('%-4s %-30s %5s %5s' % ('表', '名称', '行数', '列数'))
    for key in sorted(result):
        table = result[key]
        name = table.title.split(' 20')[0]
        print('%-4s %-30s %5d %5d' % (key, name, len(table.rows), len(table.columns)))


if __name__ == '__main__':
    main()
