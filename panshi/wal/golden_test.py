# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""金样本: 固定配置与操作序列, 校验数据文件与 WAL 段的字节摘要。

`fixtures/golden.json` 是跨语言契约: Python 与 Rust 用同一份场景产出同一组字节。
运行: python -m panshi.wal.golden_test
"""

import hashlib
import json
from pathlib import Path
import shutil

from panshi.wal import format as fmt
from panshi.wal.store import PageStore, StoreConfig

_failures = []
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "golden.json"


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def fill(page, value: int) -> None:
    """整页填同一个字节

    :param page: `Page` 对象
    :param value: 填充字节
    """
    page.data[:] = bytes([value]) * 512


expected = json.loads(FIXTURE.read_text(encoding="utf-8"))
root = Path(__file__).resolve().parents[2] / "temp" / "wal" / "golden-check"
if root.exists():
    shutil.rmtree(root)

config = StoreConfig(
    page_size=expected["page_size"],
    segment_size=expected["segment_size"],
    pool_bytes=expected["pool_bytes"],
    auto_checkpoint_bytes=None,
)
store = PageStore(root, config, store_id=bytes.fromhex(expected["store_id"]))

tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x11)
tx.commit()

tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x22)
tx.commit()

tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x33)
tx.commit()

tx = store.begin()
tx.free(2)
tx.commit()

tx = store.begin()
fill(tx.get(1), 0x44)
tx.commit()

tx = store.begin()
tx.get(1).data[0] = 0x45
tx.commit()

store.checkpoint()
store.close()

data = (root / "store.data").read_bytes()
check("数据文件大小", len(data) == expected["data_size"], f"{len(data)}")
check(
    "数据文件摘要",
    hashlib.sha256(data).hexdigest() == expected["data_sha256"],
    hashlib.sha256(data).hexdigest(),
)

actual = []
for path in sorted((root / "wal").iterdir()):
    if fmt.parse_segment_filename(path.name) is None:
        continue
    actual.append({"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
check("段清单", actual == expected["segments"], f"{actual}")

sample = (root / "wal" / expected["segments"][0]["name"]).read_bytes()[:120].hex()
check("段头与首条记录", sample == expected["wal_header_sample"], sample)

# ---- 组合序列: 增量 + checkpoint + 段轮转 + 撕裂尾部 -------------------

matrix = json.loads((FIXTURE.parent / "golden_matrix.json").read_text(encoding="utf-8"))
root = Path(__file__).resolve().parents[2] / "temp" / "wal" / "golden-matrix-check"
if root.exists():
    shutil.rmtree(root)
config = StoreConfig(
    page_size=matrix["page_size"],
    segment_size=matrix["segment_size"],
    pool_bytes=matrix["pool_bytes"],
    auto_checkpoint_bytes=None,
)
store = PageStore(root, config, store_id=bytes.fromhex(matrix["store_id"]))


def allocate_batch(count: int, value: int) -> None:
    """分配一批页并整页填充

    :param count: 页数
    :param value: 填充字节
    """
    tx = store.begin()
    pages = [tx.allocate() for _ in range(count)]
    for page in pages:
        fill(tx.get(page), value)
    tx.commit()


allocate_batch(700, 0x11)
allocate_batch(700, 0x22)
allocate_batch(700, 0x33)
tx = store.begin()
for pgno in (1, 10, 700):
    tx.get(pgno).data[0] = 0x44
tx.commit()
store.checkpoint()
tx = store.begin()
tx.get(1).data[1] = 0x55
extra = tx.allocate()
fill(tx.get(extra), 0x66)
tx.commit()
store.close()

data = (root / "store.data").read_bytes()
check("组合序列数据摘要", hashlib.sha256(data).hexdigest() == matrix["data_sha256"])
actual = []
for path in sorted((root / "wal").iterdir()):
    if fmt.parse_segment_filename(path.name) is None:
        continue
    actual.append({"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
check("组合序列段清单", actual == matrix["segments"], f"{actual}")

last = root / "wal" / actual[-1]["name"]
last.write_bytes(last.read_bytes()[: matrix["crash_keep_bytes"]])
store = PageStore(root, config)
check("组合序列恢复页数", store.page_count == matrix["recovered_page_count"])
check(
    "组合序列恢复首页",
    list(store.get(1)[:2]) == matrix["recovered_page_1_prefix"],
)
store.close()
recovered = (root / "store.data").read_bytes()
check(
    "组合序列恢复数据摘要",
    hashlib.sha256(recovered).hexdigest() == matrix["recovered_data_sha256"],
)

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
