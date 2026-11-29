# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.pager` 的用例: 命中统计、脏页写回、连续页合并、写前规则与淘汰。

运行: python -m panshi.wal.pager_test
"""

from pathlib import Path
import shutil

from panshi.wal.errors import WalCorruptError
from panshi.wal import format as fmt
from panshi.wal.log import WalLog
from panshi.wal.pager import Pager

_failures = []
STORE_ID = bytes(range(fmt.STORE_ID_SIZE))
PAGE_SIZE = 512
SEGMENT_SIZE = 1024 * 1024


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


def workspace(name: str) -> Path:
    """在仓库 temp/ 下建一个干净的测试目录

    :param name: 子目录名
    :return: 目录路径
    """
    root = Path(__file__).resolve().parents[2] / "temp" / "wal" / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    return root


def page_of(value: int) -> bytes:
    """构造一页已知内容

    :param value: 填充字节
    :return: 整页字节
    """
    return bytes([value]) * PAGE_SIZE


root = workspace("pager-basic")
data = root / "store.data"
data.write_bytes(b"".join(page_of(index) for index in range(4)))
log = WalLog(root / "wal", page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)
pager = Pager(data, page_size=PAGE_SIZE, pool_bytes=64 * PAGE_SIZE, log=log)
pager.ensure_crcs(4)

check("读盘计未命中", pager.read(1)[0] == 1 and pager.misses == 1)
check("二次读命中", pager.read(1)[0] == 1 and pager.hits == 1)
check("命中不重复读盘", pager.misses == 1)

pager.write(1, page_of(0xAA), 0)
check("写入即脏", pager.dirty_pages == 1)
written = pager.flush()
check("刷盘页数", written == 1 and pager.dirty_pages == 0)
with open(data, "rb") as handle:
    handle.seek(PAGE_SIZE)
    check("刷盘内容", handle.read(PAGE_SIZE) == page_of(0xAA))

# 写前规则: page_lsn 超过持久点时必须先 fsync WAL
prev = 0
for index in range(3):
    prev = log.append(fmt.KIND_PAGE, prev, prev, b"\x00" * 512)
before = log.durable_lsn
pager.write(2, page_of(0xBB), log.next_lsn)
pager.flush()
check("刷盘前推进持久点", log.durable_lsn > before and log.durable_lsn >= log.next_lsn)

# 连续脏页合并成一段
pager.write(1, page_of(0x11), log.next_lsn)
pager.write(2, page_of(0x22), log.next_lsn)
pager.write(3, page_of(0x33), log.next_lsn)
calls: list[list[int]] = []
original = pager._persist_run


def spy(run: list[int]) -> None:
    """记录每次落盘覆盖的页号

    :param run: 本次落盘的连续页号
    """
    calls.append(list(run))
    original(run)


pager._persist_run = spy  # type: ignore[method-assign]
pager.flush()
check("连续页合并", calls == [[1, 2, 3]], f"runs={calls}")

# 不连续页拆成多段
pager.write(1, page_of(0x11), log.next_lsn)
pager.write(2, page_of(0x22), log.next_lsn)
pager.write(4, page_of(0x44), log.next_lsn)
pager.write(5, page_of(0x55), log.next_lsn)
calls.clear()
pager.flush()
check("不连续页拆段", calls == [[1, 2], [4, 5]], f"runs={calls}")
pager._persist_run = original  # type: ignore[method-assign]

# 缓冲池上限: 超出后淘汰最久未使用的页, 脏页先落盘
for pgno in range(4, 70):
    pager.write(pgno, page_of(pgno & 0xFF), log.next_lsn)
check("池容量上限", pager.cached_pages <= pager.max_pages, f"{pager.cached_pages}")
with open(data, "rb") as handle:
    handle.seek(4 * PAGE_SIZE)
    check("淘汰时脏页已落盘", handle.read(PAGE_SIZE) == page_of(4))

# 直接覆盖与截断
pager.replay_write(0, page_of(0x7F))
pager.flush(sync=True)
with open(data, "rb") as handle:
    check("恢复写入直达文件", handle.read(PAGE_SIZE) == page_of(0x7F))
pager.replay_patch(0, 5, b"\xAB")
check("增量覆盖磁盘页", pager.read(0)[5] == 0xAB)
pager.truncate_pages(3)
check("截断页数", data.stat().st_size == 3 * PAGE_SIZE)

try:
    pager.read(200)
except WalCorruptError:
    check("读越界报错", True)
else:
    check("读越界报错", False, "未抛 WalCorruptError")

pager.close()
log.close()

# 非法尺寸: 池大小与页长
root = workspace("pager-invalid")
data = root / "store.data"
data.write_bytes(page_of(0))
log = WalLog(root / "wal", page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)
try:
    Pager(data, page_size=PAGE_SIZE, pool_bytes=0, log=log)
except ValueError:
    check("池大小非法", True)
else:
    check("池大小非法", False, "未抛 ValueError")
pager = Pager(data, page_size=PAGE_SIZE, pool_bytes=64 * PAGE_SIZE, log=log)
try:
    pager.write(1, b"short", 0)
except ValueError:
    check("写入页长不符", True)
else:
    check("写入页长不符", False, "未抛 ValueError")
try:
    pager.replay_write(1, b"short")
except ValueError:
    check("恢复页长不符", True)
else:
    check("恢复页长不符", False, "未抛 ValueError")
pager.close()
log.close()

root = workspace("pager-crc-read")
data = root / "store.data"
data.write_bytes(page_of(0))
log = WalLog(root / "wal", page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)
pager = Pager(data, page_size=PAGE_SIZE, pool_bytes=64 * PAGE_SIZE, log=log)
try:
    pager.read(0)
except WalCorruptError:
    check("缺校验表读页报错", True)
else:
    check("缺校验表读页报错", False, "未抛 WalCorruptError")
pager.ensure_crcs(1)
pager.ensure_crcs(0)
check("校验表截断", pager.crc_path.stat().st_size == 0)
pager.replay_patch(1, 3, bytes([0xAA]))
check("恢复增量扩展页", pager.read(1)[3] == 0xAA)
pager.close()
log.close()

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
