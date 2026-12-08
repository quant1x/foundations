# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.csv` 基准的 Python 侧：同一份语料上与标准库 `csv`、pandas 对比

运行 ``python -m labs.bench.csv.csv_bench``（在仓库根）。每个场景先预热一次，再重复
``REPEATS`` 次计时取中位数；结果只在本机同一天内可比。

场景与其余四侧同名：``loads``（解析）、``dumps``（格式化）、``loads_into``（零拷贝行构造）。
对照库取生态里的常用实现：标准库 ``csv`` 与 ``pandas.read_csv`` / ``to_csv``（C 解析器）。
``loads_into`` 没有对应实现，只测本仓。文件读写不测 —— 磁盘与页缓存主导，属 ``labs/bench/wal``。
"""

from __future__ import annotations

import csv as stdcsv
import io
import statistics
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import pandas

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


def report(scene: str, lib: str, rows: int, fields: int, size: int, seconds: float) -> None:
    """打印一行结果，字段与其余四侧一致

    :param scene: 场景名
    :param lib: 实现名（``mpr`` / ``csv`` / ``pandas``）
    :param rows: 记录数
    :param fields: 每条记录的字段数
    :param size: 本次吞吐折算的字节数
    :param seconds: 中位耗时，单位秒
    """
    print(
        f"scene={scene} lib={lib} rows={rows} fields={fields} bytes={size} "
        f"med_ms={seconds * 1000.0:.3f} "
        f"mib_per_sec={size / 1048576.0 / seconds:.2f} "
        f"ns_per_row={seconds * 1e9 / rows:.1f}"
    )


def dumps_stdlib(rows: Iterable[Iterable[str]]) -> str:
    """标准库 ``csv.writer`` 格式化

    :param rows: 记录表
    :return: CSV 文本
    """
    buffer = io.StringIO()
    stdcsv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


def loads_pandas(data: bytes) -> pandas.DataFrame:
    """``pandas.read_csv`` 解析，全部按字符串读、不把空字段转成 NaN

    :param data: CSV 字节
    :return: 记录表
    """
    return pandas.read_csv(
        io.BytesIO(data), header=None, dtype=str, keep_default_na=False, na_filter=False
    )


def main() -> None:
    data = CORPUS.read_bytes()
    text = data.decode("utf-8")
    rows = loads(text)
    fields = len(rows[0])
    size = len(data)

    report("loads", "mpr", len(rows), fields, size, measure(lambda: loads(text)))
    report(
        "loads",
        "csv",
        len(rows),
        fields,
        size,
        measure(lambda: list(stdcsv.reader(io.StringIO(text)))),
    )
    frame = loads_pandas(data)
    report("loads", "pandas", len(frame), frame.shape[1], size, measure(lambda: loads_pandas(data)))

    encoded = dumps(rows).encode("utf-8")
    report("dumps", "mpr", len(rows), fields, len(encoded), measure(lambda: dumps(rows)))
    stdlib_text = dumps_stdlib(rows).encode("utf-8")
    report(
        "dumps",
        "csv",
        len(rows),
        fields,
        len(stdlib_text),
        measure(lambda: dumps_stdlib(rows)),
    )
    frame_text = frame.to_csv(index=False, header=False, lineterminator="\n").encode("utf-8")
    report(
        "dumps",
        "pandas",
        len(frame),
        frame.shape[1],
        len(frame_text),
        measure(lambda: frame.to_csv(index=False, header=False, lineterminator="\n")),
    )

    report(
        "loads_into",
        "mpr",
        len(rows),
        fields,
        size,
        measure(lambda: loads_into(data, lambda *values: values[0])),
    )


if __name__ == "__main__":
    main()
