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

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
