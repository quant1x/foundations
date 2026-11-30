# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.store` 的用例: 事务、分配、checkpoint、恢复与崩溃矩阵。

运行: python -m panshi.wal.store_test
"""

import hashlib
import os
import time
from dataclasses import replace
from pathlib import Path
import shutil
from unittest.mock import patch

from panshi.wal.errors import (
    CrashInjected,
    WalCorruptError,
    WalFormatError,
    WalSizeError,
    WalStateError,
)
import panshi.wal.store as store_module
from panshi.wal import format as fmt
from panshi.wal.reader import WalReader
from panshi.wal.store import PageStore, StoreConfig, StoreReader, _fsync_dir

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


def expect(name: str, error: type[Exception], func, *args, **kwargs) -> None:
    """断言调用抛出指定异常。

    :param name: 用例名
    :param error: 期望的异常类型
    :param func: 被调用的函数
    :param args: 位置参数
    :param kwargs: 关键字参数
    """
    try:
        func(*args, **kwargs)
    except error:
        check(name, True)
    except Exception as exc:  # noqa: BLE001 - 用例需要报告实际类型
        check(name, False, f"实际抛 {type(exc).__name__}: {exc}")
    else:
        check(name, False, "未抛异常")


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


def config(**overrides) -> StoreConfig:
    """按测试口径构造配置

    :param overrides: 覆盖项
    :return: 库配置
    """
    options = {
        "page_size": PAGE_SIZE,
        "segment_size": SEGMENT_SIZE,
        "pool_bytes": 64 * PAGE_SIZE,
        "auto_checkpoint_bytes": None,
    }
    options.update(overrides)
    return StoreConfig(**options)


def open_store(root: Path, **overrides) -> PageStore:
    """按测试口径打开或建库

    :param root: 库目录
    :param overrides: 传给配置的覆盖项
    :return: 库实例
    """
    store_id = overrides.pop("store_id", None)
    crash = overrides.pop("debug_crash_at", None)
    return PageStore(root, config(**overrides), store_id=store_id, debug_crash_at=crash)


def fill(page, value: int) -> None:
    """整页填同一个字节

    :param page: `Page` 对象
    :param value: 填充字节
    """
    page.data[:] = bytes([value]) * PAGE_SIZE


def sha(path: Path) -> str:
    """文件摘要

    :param path: 文件路径
    :return: sha256 十六进制
    """
    return hashlib.sha256(path.read_bytes()).hexdigest()


def truncate_wal(root: Path, durable_lsn: int) -> None:
    """模拟掉电: 删掉持久点之后的段与字节

    :param root: 库目录
    :param durable_lsn: 已 fsync 的末尾 LSN
    """
    wal = root / "wal"
    for entry in sorted(wal.iterdir()):
        segno = fmt.parse_segment_filename(entry.name)
        if segno is None:
            continue
        base = fmt.segment_base(segno, SEGMENT_SIZE)
        if base >= durable_lsn:
            entry.unlink()
            continue
        keep = min(durable_lsn - base, entry.stat().st_size)
        with open(entry, "r+b") as handle:
            handle.truncate(keep)


# ---- 建库与提交 ---------------------------------------------------------

root = workspace("store-basic")
store = open_store(root, store_id=STORE_ID)
check("新库页数", store.page_count == 1)
check("新库标识", store.store_id == STORE_ID)
check("数据文件一页", (root / "store.data").stat().st_size == PAGE_SIZE)
check("新库一个段", store.stats().segment_count == 1)

tx = store.begin()
first = tx.allocate()
second = tx.allocate()
fill(tx.get(first), 0x11)
fill(tx.get(second), 0x22)
commit_lsn = tx.commit()
check("分配页号", (first, second) == (1, 2))
check("提交后页数", store.page_count == 3)
check("读回页内容", store.get(first) == bytes([0x11]) * PAGE_SIZE)
check("提交 LSN 有效", commit_lsn >= fmt.SEGMENT_HEADER_SIZE)

scan = WalReader(
    root / "wal", page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID
).scan()
order = [int.from_bytes(r.payload[:4], "little") for r in scan.batches[-1].records]
check("记录按页号升序", order == [0, 1, 2], f"order={order}")

# 只写变化页: 没有改动就不写日志
before = store.stats().next_lsn
tx = store.begin()
tx.get(first)
tx.commit()
check("无变化不写日志", store.stats().next_lsn == before)

# 改动顺序不影响日志顺序
tx = store.begin()
tx.get(second).data[0] = 0x33
tx.get(first).data[0] = 0x44
tx.commit()
scan = WalReader(
    root / "wal", page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID
).scan()
order = [int.from_bytes(r.payload[:4], "little") for r in scan.batches[-1].records]
check("访问顺序不影响记录顺序", order == [1, 2], f"order={order}")

# 回滚
pages = store.page_count
tx = store.begin()
spare = tx.allocate()
fill(tx.get(spare), 0x55)
tx.rollback()
check("回滚不改页数", store.page_count == pages)
expect("回滚后读不到新页", WalCorruptError, store.get, spare)
expect("回滚后不能提交", WalStateError, tx.commit)
store.close()

# ---- 增量页记录 ---------------------------------------------------------

root = workspace("store-delta")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
delta_page = tx.allocate()
fill(tx.get(delta_page), 0x11)
tx.commit()
tx = store.begin()
tx.get(delta_page).data[7] = 0x12
tx.commit()
store.close()

scan = WalReader(
    root / "wal",
    page_size=PAGE_SIZE,
    segment_size=SEGMENT_SIZE,
    store_id=STORE_ID,
).scan()
check("提交写增量", any(item.kind == fmt.KIND_PAGE_DELTA for item in scan.records))

store = open_store(root)
check("重放增量", store.get(delta_page)[0] == 0x11 and store.get(delta_page)[7] == 0x12)
store.close()

check("相等页无差异", store_module._diff_span(b"aa", b"aa") is None)

# 页内容与上次 WAL 镜像一致的边界: 不写记录也不写提交流
root = workspace("store-delta-same")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
same_page = tx.allocate()
fill(tx.get(same_page), 0x22)
tx.commit()
original = store_module._diff_span
store_module._diff_span = lambda base, page: None
try:
    tx = store.begin()
    tx.get(same_page).data[0] = 0x23
    before = store.stats().next_lsn
    check("无差异不写日志", tx.commit() == before)
finally:
    store_module._diff_span = original
store.close()

# ---- 写者锁 -------------------------------------------------------------

root = workspace("store-lock")
store = open_store(root)


def probe_lock(path: Path) -> bool:
    """尝试用独立句柄取排它锁

    :param path: 锁文件路径
    :return: 是否成功
    """
    handle = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    handle.close()
    return True


check("写者锁排它", not probe_lock(root / "store.lock"))
try:
    open_store(root)
except WalStateError:
    check("第二个写者被拒", True)
else:
    check("第二个写者被拒", False, "未抛 WalStateError")
store.close()
check("写者锁释放", probe_lock(root / "store.lock"))

# ---- 空闲页链表 ---------------------------------------------------------

root = workspace("store-free")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
one = tx.allocate()
two = tx.allocate()
three = tx.allocate()
tx.commit()
tx = store.begin()
tx.free(two)
tx.commit()
check("释放后空闲页计数", store.stats().free_pages == 1)
tx = store.begin()
reused = tx.allocate()
fill(tx.get(reused), 0x66)
tx.commit()
check("复用空闲页", reused == two and store.page_count == 4)
check("复用后空闲页计数", store.stats().free_pages == 0)
check("复用页内容", store.get(reused)[0] == 0x66)
check("未受影响的页", store.get(one)[0] == 0 and store.get(three)[0] == 0)

tx = store.begin()
expect("释放页 0", WalCorruptError, tx.free, 0)
tx.free(one)
expect("重复释放", WalStateError, tx.free, one)
tx.rollback()
expect("页号越界", WalCorruptError, store.get, 99)
tx = store.begin()
expect("第二个写事务", WalStateError, store.begin)
tx.rollback()
store.close()

# ---- 配置与身份 ---------------------------------------------------------

root = workspace("store-config")
expect("非法池大小", WalSizeError, config, pool_bytes=0)
expect("非法页大小", WalSizeError, config, page_size=1000)
store = open_store(root, store_id=STORE_ID)
store.close()
expect("页大小不符", WalFormatError, open_store, root, page_size=1024)
expect("段大小不符", WalFormatError, open_store, root, segment_size=2 * SEGMENT_SIZE)
expect(
    "库标识不符",
    WalFormatError,
    open_store,
    root,
    store_id=bytes(range(1, 17)),
)
store = open_store(root)
store.close()

root = workspace("store-orphan-wal")
(root / "wal").mkdir(parents=True)
(root / "wal" / fmt.segment_filename(0)).write_bytes(
    fmt.encode_segment_header(
        fmt.SegmentHeader(
            segno=0,
            generation=1,
            base_lsn=0,
            segment_size=SEGMENT_SIZE,
            page_size=PAGE_SIZE,
            store_id=STORE_ID,
        )
    )
)
expect("缺数据文件", WalCorruptError, open_store, root)

# ---- checkpoint 与恢复 --------------------------------------------------

root = workspace("store-checkpoint")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x77)
tx.commit()
report = store.checkpoint()
check("checkpoint 写回页数", report.pages_written >= 2, f"{report.pages_written}")
check("checkpoint 推进 redo", report.redo_lsn > 0)
check("checkpoint 记录 LSN", store.stats().checkpoint_lsn > 0)
check("checkpoint 后无脏页", store.stats().dirty_pages == 0)
store.close()

before = sha(root / "store.data")
store = open_store(root)
check("checkpoint 后重放为 0", store.recovery().replayed_batches == 0)
check("checkpoint 后内容", store.get(page)[0] == 0x77)
check("重开页数", store.page_count == 2)
store.close()
check("重开不改数据文件", sha(root / "store.data") == before)

# 页校验: 旁路表缺失时按数据文件补齐; 数据页被改坏时报 WalCorruptError
root = workspace("store-crc")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
crc_page = tx.allocate()
fill(tx.get(crc_page), 0x99)
tx.commit()
store.checkpoint()
check("页校验表长度", (root / "store.crc").stat().st_size == store.page_count * 4)
store.close()

# 删掉校验表: 重开时按已有数据页重建
(root / "store.crc").unlink()
store = open_store(root)
check("缺校验表时重建", store.get(crc_page)[0] == 0x99)
store.close()

# 改坏数据页: 重开时不重放该页, 读页报校验不符
data = bytearray((root / "store.data").read_bytes())
data[PAGE_SIZE] ^= 0xFF
(root / "store.data").write_bytes(bytes(data))
store = open_store(root)
expect("数据页 CRC 不符", WalCorruptError, store.get, crc_page)
store.close()

# 未 checkpoint 的提交: 重开时从 WAL 重放
root = workspace("store-replay")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x88)
tx.commit()
store.close()
before = sha(root / "store.data")
store = open_store(root)
check("未刷盘时重放", store.recovery().replayed_batches >= 1, f"{store.recovery()}")
check("重放后内容", store.get(page)[0] == 0x88)
store.close()
after = sha(root / "store.data")
store = open_store(root)
store.close()
check("恢复幂等", sha(root / "store.data") == after, f"{before} -> {after}")

# 自动 checkpoint
root = workspace("store-auto")
store = open_store(root, store_id=STORE_ID, auto_checkpoint_bytes=4096)
for index in range(8):
    tx = store.begin()
    pgno = tx.allocate()
    fill(tx.get(pgno), index + 1)
    tx.commit()
check("自动 checkpoint 触发", store.stats().checkpoint_lsn > 0)
check("自动 checkpoint 回收", store.stats().segment_count == 1)
store.checkpoint()
store.close()

store = open_store(root)
check("回收后重开页数", store.page_count == 9, f"{store.page_count}")
check("回收后重开内容", store.get(8)[0] == 8)
check("回收后无重放", store.recovery().replayed_batches == 0)
store.close()

# 跨段
root = workspace("store-rotate")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
allocated = [tx.allocate() for _ in range(2000)]
for index, pgno in enumerate(allocated):
    tx.get(pgno).data[0] = index & 0xFF
tx.commit()
check("跨段后段数", store.stats().segment_count >= 2, f"{store.stats().segment_count}")
store.close()
store = open_store(root)
check("跨段恢复页数", store.page_count == 2001)
check("跨段恢复首页", store.get(1)[0] == 0)
check("跨段恢复末页", store.get(2000)[0] == (1999 & 0xFF))
store.close()

try:
    open_store(workspace("store-flush-config"), flush_interval_ms=0)
except WalSizeError:
    check("后台刷脏间隔非法", True)
else:
    check("后台刷脏间隔非法", False, "未抛 WalSizeError")

# ---- 后台刷脏 -----------------------------------------------------------

root = workspace("store-flush-thread")
store = open_store(root, store_id=STORE_ID, flush_interval_ms=1)
tx = store.begin()
flush_page = tx.allocate()
fill(tx.get(flush_page), 0x5A)
tx.commit()
deadline = time.time() + 3
while store.stats().dirty_pages and time.time() < deadline:
    time.sleep(0.01)
check("后台刷脏清空脏页", store.stats().dirty_pages == 0)
store.close()
store = open_store(root)
check("后台刷脏内容", store.get(flush_page)[0] == 0x5A)
store.close()

root = workspace("store-flush-error")
store = open_store(root, store_id=STORE_ID, flush_interval_ms=1)
original_flush = store._pager.flush
store._pager.flush = lambda sync=False: (_ for _ in ()).throw(RuntimeError("boom"))
deadline = time.time() + 3
while store._flush_error is None and time.time() < deadline:
    time.sleep(0.01)
check("后台刷脏错误记录", isinstance(store._flush_error, RuntimeError))
store._pager.flush = original_flush
store.close()

# ---- 崩溃矩阵: 提交阶段 ------------------------------------------------

for stage, expected in (
    ("after_wal_append", 0x11),
    ("after_wal_sync", 0x22),
    ("after_pool_apply", 0x22),
):
    root = workspace(f"store-crash-{stage}")
    store = open_store(root, store_id=STORE_ID)
    tx = store.begin()
    page = tx.allocate()
    fill(tx.get(page), 0x11)
    tx.commit()
    store.checkpoint()

    store.close()
    store = open_store(root, store_id=STORE_ID, debug_crash_at=stage)
    tx = store.begin()
    fill(tx.get(page), 0x22)
    try:
        tx.commit()
    except CrashInjected:
        pass
    durable = store.stats().durable_lsn
    store.close()
    truncate_wal(root, durable)
    store = open_store(root)
    check(f"崩溃后内容-{stage}", store.get(page)[0] == expected, f"{store.get(page)[0]:#x}")
    check(f"崩溃后页数-{stage}", store.page_count == 2)
    store.checkpoint()
    store.close()

# ---- 崩溃矩阵: checkpoint 阶段 ------------------------------------------

for stage in ("after_data_flush", "after_checkpoint_record"):
    root = workspace(f"store-crash-{stage}")
    store = open_store(root, store_id=STORE_ID)
    tx = store.begin()
    page = tx.allocate()
    fill(tx.get(page), 0x11)
    tx.commit()
    store.checkpoint()
    tx = store.begin()
    fill(tx.get(page), 0x22)
    tx.commit()
    store.close()

    crashing = open_store(root, store_id=STORE_ID, debug_crash_at=stage)
    try:
        crashing.checkpoint()
    except CrashInjected:
        pass
    crashing.close()
    store = open_store(root)
    check(f"checkpoint 崩溃后内容-{stage}", store.get(page)[0] == 0x22)
    check("checkpoint 崩溃后可再 checkpoint", store.checkpoint().redo_lsn > 0)
    store.close()

# ---- 其余分支: 配置、页视图、空闲页损坏、打开失败与目录 fsync -------------

expect("自动 checkpoint 为零", WalSizeError, config, auto_checkpoint_bytes=0)

root = workspace("store-page-api")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
pgno = tx.allocate()
page = tx.get(pgno)
page[0] = 0x5A
check("页长度", len(page) == PAGE_SIZE)
check("页读写", page[0] == 0x5A and page.tobytes()[0] == 0x5A)
tx.rollback()

tx = store.begin()
expect("事务取页 0", WalCorruptError, tx.get, 0)
expect("事务页号越界", WalCorruptError, tx.get, 99)
page = tx.allocate()
tx.free(page)
expect("读已释放页", WalStateError, tx.get, page)
tx.rollback()

before = store.stats().next_lsn
tx = store.begin()
check("空事务不写日志", tx.commit() == before)
store.close()

root = workspace("store-flush")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
tx.allocate()
tx.allocate()
tx.commit()
check("flush 返回页数", store.flush() >= 2)
tx = store.begin()
expect("事务中 checkpoint", WalStateError, store.checkpoint)
tx.rollback()
with store:
    pass
check("上下文管理关闭", store._pager._file.closed)

root = workspace("store-free-corrupt")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
tx.allocate()
tx.commit()
store.checkpoint()
store.close()
path = root / "store.data"
raw = bytearray(path.read_bytes())
head = fmt.decode_page0(bytes(raw[:PAGE_SIZE]))
raw[: fmt.PAGE0_HEADER_SIZE] = fmt.encode_page0(replace(head, free_head=99))
path.write_bytes(raw)
store = open_store(root)
tx = store.begin()
expect("空闲页链表损坏", WalCorruptError, tx.allocate)
tx.rollback()
store.close()

root = workspace("store-short-data")
(root / "store.data").write_bytes(b"\x00" * 10)
expect("数据文件不足页 0 头", WalCorruptError, open_store, root)

root = workspace("store-truncated-page")
store = open_store(root, store_id=STORE_ID)
store.close()
path = root / "store.data"
path.write_bytes(path.read_bytes()[:100])
expect("数据文件不足一页", WalCorruptError, open_store, root)

with (
    patch("panshi.wal.store.os.name", "posix"),
    patch("panshi.wal.store.os.open", return_value=7),
    patch("panshi.wal.store.os.fsync") as synced,
    patch("panshi.wal.store.os.close"),
):
    _fsync_dir(root)
check("目录 fsync", synced.called)

# ---- 只读视图 -----------------------------------------------------------

root = workspace("store-reader")
store = open_store(root, store_id=STORE_ID)
with store:
    tx = store.begin()
    page = tx.allocate()
    fill(tx.get(page), 0x31)
    tx.commit()
    with StoreReader(root) as reader:
        check("读者可获取", reader.page_count() == store.page_count)
        check("读者看到已提交页", reader.get(page)[0] == 0x31)
    tx = store.begin()
    tx.get(page).data[:4] = bytes([0x11, 0x22, 0x33, 0x44])
    tx.commit()
    with StoreReader(root) as reader:
        data = reader.get(page)
        expected = bytes([0x11, 0x22, 0x33, 0x44])
        check("读者重放增量", data[:4] == expected and data[4] == 0x31)
    expect("读者页号越界", WalCorruptError, lambda: StoreReader(root).get(0))
    expect("读者读未分配页", WalCorruptError, lambda: StoreReader(root).get(99))
    store.checkpoint()
    with StoreReader(root) as reader:
        check("读者读数据文件页", reader.get(page)[0] == 0x11)

root = workspace("store-reader-missing")
expect("读者缺数据文件", OSError, StoreReader, root)

root = workspace("store-reader-short")
(root / "store.data").write_bytes(bytes(10))
expect("读者页 0 头不足", WalFormatError, StoreReader, root)

root = workspace("store-reader-truncated")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
first = tx.allocate()
second = tx.allocate()
fill(tx.get(first), 0x61)
fill(tx.get(second), 0x62)
tx.commit()
store.checkpoint()
store.close()
data_path = root / "store.data"
data_path.write_bytes(data_path.read_bytes()[: 2 * PAGE_SIZE])
expect("读者读缺页", WalCorruptError, lambda: StoreReader(root).get(second))

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
