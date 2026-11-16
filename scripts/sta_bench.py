# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""凭证量级压测: 只测内存台账与持久化, 不触碰契约与报表语义。

用法:
    python scripts/sta_bench.py 5000              # 仅内存过账
    python scripts/sta_bench.py 5000 --store      # 另测落库与回读
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labs.sta.ledger import Ledger, Line, Voucher
from labs.sta.store import Store


def voucher(i: int) -> Voucher:
    """造一张压测用凭证。

    :param i: 序号, 用于生成凭证号与票据号
    :return: Voucher
    """
    return Voucher(no='B-%06d' % i, doc_id='BENCH-%d' % i,
                   date=date(2020, 1, 1), memo='bench',
                   lines=(Line('1001', Decimal('10.00')),
                          Line('1002', Decimal('-10.00'))))


def main() -> int:
    """按张数压测过账、试算与可选落库。

    :return: 退出码, 正常为 0
    """
    parser = argparse.ArgumentParser(description='STA 凭证量级压测')
    parser.add_argument('count', nargs='?', type=int, default=5000, help='凭证张数')
    parser.add_argument('--store', action='store_true', help='同时压测落库与回读')
    parser.add_argument('--path', default='', help='落库文件路径(默认临时文件)')
    args = parser.parse_args()
    count = args.count

    ledger = Ledger()
    ledger.org = 'BENCH'
    start = time.perf_counter()
    for i in range(count):
        ledger.post(voucher(i))
    posted = time.perf_counter() - start

    start = time.perf_counter()
    balance = ledger.trial_balance(date(2020, 1, 1))
    trialed = time.perf_counter() - start

    start = time.perf_counter()
    ledger.digest()
    digested = time.perf_counter() - start

    print('凭证 %d 张' % count)
    print('过账 %.3fs (%.1f 张/秒)' % (posted, count / posted if posted else 0))
    print('试算 %.3fs, 科目 %d' % (trialed, len(balance)))
    print('摘要 %.3fs' % digested)

    if args.store:
        with TemporaryDirectory() as tmp:
            path = Path(args.path) if args.path else Path(tmp) / 'bench.db'
            store = Store(path)
            start = time.perf_counter()
            store.save_ledger(ledger.org, ledger)
            saved = time.perf_counter() - start
            start = time.perf_counter()
            loaded = store.load_ledger(ledger.org)
            readback = time.perf_counter() - start
            ledger.post(voucher(count))
            start = time.perf_counter()
            store.save_ledger(ledger.org, ledger)
            appended = time.perf_counter() - start
            store.close()
            if len(loaded.vouchers) != count:
                raise SystemExit('回读凭证数 %d ≠ %d' % (len(loaded.vouchers), count))
            print('落库 %.3fs (%.1f 张/秒)' % (saved, count / saved if saved else 0))
            print('回读 %.3fs (%.1f 张/秒)' % (readback, count / readback if readback else 0))
            print('增量落库 %.3fs (1 张新增)' % appended)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
