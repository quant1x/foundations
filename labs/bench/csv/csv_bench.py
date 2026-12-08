# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.csv` 基准的 Python 侧：同一份语料上的解析、格式化与零拷贝行构造

运行 ``python -m labs.bench.csv.csv_bench``（在仓库根）。每个场景先预热一次，再重复
``REPEATS`` 次计时取中位数；结果只在本机同一天内可比。

场景与其余四侧同名，语料是 ``corpus.csv``：解析 ``loads``、格式化 ``dumps``、零拷贝行构造
``loads_into``。文件读写不测 —— 磁盘与页缓存主导，属 ``labs/bench/wal`` 的口径。
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from pathlib import Path

from mpr.csv import dumps, loads, loads_into

REPEATS = 9
CORPUS = Path(__file__).with_name("corpus.csv")


def measure(run: Callable[[], object]) -> float:
    """预热一次后重复 ``REPEATS`` 次计时，返回中位耗时（秒）

    :param run: 被计时的一次完整调用
    :return: 中位耗时，单位秒
    """
    run()
    samples: list[float] = []
    for _ in range(REPEATS):
        begin = time.perf_counter()
        run()
        samples.append(time.perf_counter() - begin)
    return statistics.median(samples)


def report(scene: str, rows: int, fields: int, size: int, seconds: float) -> None:
    """打印一行结果，字段与其余四侧一致

    :param scene: 场景名
    :param rows: 记录数
    :param fields: 每条记录的字段数
    :param size: 本次吞吐折算的字节数
    :param seconds: 中位耗时，单位秒
    """
    print(
        f"scene={scene} rows={rows} fields={fields} bytes={size} "
        f"med_ms={seconds * 1000.0:.3f} "
        f"mib_per_sec={size / 1048576.0 / seconds:.2f} "
        f"ns_per_row={seconds * 1e9 / rows:.1f}"
    )


def main() -> None:
    data = CORPUS.read_bytes()
    text = data.decode("utf-8")
    rows = loads(text)
    fields = len(rows[0])

    report("loads", len(rows), fields, len(data), measure(lambda: loads(text)))
    encoded = dumps(rows).encode("utf-8")
    report("dumps", len(rows), fields, len(encoded), measure(lambda: dumps(rows)))
    report(
        "loads_into",
        len(rows),
        fields,
        len(data),
        measure(lambda: loads_into(data, lambda *values: values[0])),
    )


if __name__ == "__main__":
    main()
