# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""凭证量级压测: 只测内存台账, 不触碰契约与报表语义。

用法:
    python scripts/sta_bench.py 5000
"""

from __future__ import annotations

import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labs.sta.ledger import Ledger, Line, Voucher


def main() -> int:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    ledger = Ledger()
    start = time.perf_counter()
    for i in range(count):
        ledger.post(Voucher(no='B-%06d' % i, doc_id='BENCH-%d' % i,
                            date=date(2020, 1, 1), memo='bench',
                            lines=(Line('1001', Decimal('10.00')),
                                   Line('1002', Decimal('-10.00')))))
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
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
