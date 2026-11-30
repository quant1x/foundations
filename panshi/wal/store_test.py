# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.store` 的用例: 事务、分配、checkpoint、恢复与崩溃矩阵。

运行: python -m panshi.wal.store_test
"""

import hashlib
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
import shutil
from threading import Barrier, Event, Thread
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
from panshi.wal.store import PageStore, StoreConfig, StoreReader, PageTx, _fsync_dir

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

# ---- 组提交 -------------------------------------------------------------

root = workspace("store-group")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
group_pages = [tx.allocate() for _ in range(4)]
tx.commit()
workers = 4
rounds = 3
barrier = Barrier(workers)
errors: list[BaseException] = []


def begin_free():
    """等到没有未提交事务时开始新事务

    :return: 写事务
    """
    while True:
        try:
            return store.begin()
        except WalStateError:
            time.sleep(0.001)


def group_worker(pgno: int, worker: int) -> None:
    """反复提交同一页, 记录提交者看到的持久点

    :param pgno: 页号
    :param worker: 工作线程序号
    """
    try:
        barrier.wait()
        for item in range(rounds):
            tx = begin_free()
            tx.get(pgno).data[0] = (worker + 1) * 10 + item
            lsn = tx.commit()
            if store.stats().durable_lsn < lsn:
                errors.append(AssertionError("提交返回时尚未落盘"))
    except BaseException as exc:  # noqa: BLE001 - 线程内收集后回主线程断言
        errors.append(exc)


original_fsync = os.fsync


def slow_fsync(fd: int) -> None:
    """放慢 fsync, 让并发提交有时间并入同一组

    :param fd: 文件描述符
    """
    time.sleep(0.05)
    original_fsync(fd)


os.fsync = slow_fsync
syncs_before = store._syncs
threads = [Thread(target=group_worker, args=(pgno, index)) for index, pgno in enumerate(group_pages)]
try:
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
finally:
    os.fsync = original_fsync
total = workers * rounds
check("并发提交无异常", not errors, f"{errors[:1]}")
check("并发提交合并 fsync", store._syncs - syncs_before < total, f"{store._syncs - syncs_before}/{total}")
check(
    "并发提交结果可见",
    all(store.get(pgno)[0] == (index + 1) * 10 + rounds - 1 for index, pgno in enumerate(group_pages)),
)
store.close()

# ---- 提交失败与不同步提交 -----------------------------------------------

root = workspace("store-no-sync")
store = open_store(root, store_id=STORE_ID, sync=False)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x71)
durable = store.stats().durable_lsn
lsn = tx.commit()
check("不同步提交返回 LSN", lsn > durable)
check("不同步提交不推进持久点", store.stats().durable_lsn == durable)
store.close()

root = workspace("store-sync-error")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x72)
durable = store.stats().durable_lsn


def failing_fsync(fd: int) -> None:
    """模拟 WAL 落盘失败

    :param fd: 文件描述符
    """
    raise OSError("注入的 fsync 失败")


original_fsync = os.fsync
os.fsync = failing_fsync
try:
    expect("提交上报 fsync 失败", OSError, tx.commit)
finally:
    os.fsync = original_fsync
check("失败提交不推进持久点", store.stats().durable_lsn == durable)
expect("失败后等待持久化报错", OSError, store._await_durable, store.stats().next_lsn + 1)
tx = store.begin()
tx.get(page).data[0] = 0x73
expect("失败后拒绝新提交", OSError, tx.commit)
store.close()

# ---- checkpoint 等待组提交 ----------------------------------------------

root = workspace("store-checkpoint-wait")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
tx.commit()
store._syncing = True
held: dict[str, PageTx] = {}
release = Event()


def hold_tx_during_sync() -> None:
    """在 checkpoint 等待同步时抢到写事务, 再放开同步标志。"""
    time.sleep(0.02)
    held["tx"] = store.begin()
    with store._sync_cond:
        store._syncing = False
        store._sync_cond.notify_all()
    release.wait()
    held["tx"].rollback()


waiter = Thread(target=hold_tx_during_sync)
waiter.start()
expect("同步期间 checkpoint 报写事务", WalStateError, store.checkpoint)
release.set()
waiter.join()
store.close()

# ---- 后台 checkpoint 不阻塞提交 -----------------------------------------

root = workspace("store-async-checkpoint")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
async_page = tx.allocate()
fill(tx.get(async_page), 0x31)
tx.commit()

original_write = store._pager.write_pages
flushing = Event()
resume = Event()


def slow_write(pages, *, sync):
    """刷盘开始后挂住, 让主线程在 checkpoint 进行中提交。

    :param pages: 快照页
    :param sync: 是否 fsync
    :return: 写回页数
    """
    flushing.set()
    assert resume.wait(5)
    return original_write(pages, sync=sync)


store._pager.write_pages = slow_write
async_errors: list[BaseException] = []


def run_async_checkpoint() -> None:
    """在后台跑两阶段 checkpoint。"""
    try:
        store._checkpoint_two_phase(None)
    except BaseException as exc:  # noqa: BLE001 - 线程内收集后回主线程断言
        async_errors.append(exc)


checkpoint_thread = Thread(target=run_async_checkpoint)
checkpoint_thread.start()
check("异步 checkpoint 已进入刷盘", flushing.wait(2))
tx = store.begin()
tx.get(async_page).data[6] = 0x32
async_commit = tx.commit()
check("checkpoint 期间提交返回", async_commit > 0)
resume.set()
checkpoint_thread.join(5)
check(
    "异步 checkpoint 完成",
    not checkpoint_thread.is_alive() and not async_errors,
    f"{async_errors[:1]}",
)
check("异步 checkpoint 推进 redo", store.stats().checkpoint_lsn > 0)
store._pager.write_pages = original_write
store.close()

# 后台维护失败后不再推进 redo
root = workspace("store-checkpoint-failed")
store = open_store(root, store_id=STORE_ID)
store._flush_error = RuntimeError("后台维护失败")
expect("维护失败后拒绝 checkpoint", RuntimeError, store.checkpoint)
store._flush_error = None
store.close()

# 有写事务时后台 checkpoint 直接跳过
root = workspace("store-checkpoint-busy")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
tx.allocate()
check("有事务时后台 checkpoint 跳过", store._checkpoint_two_phase(None) is None)
tx.rollback()
store.close()

# ---- 并发压力: 多线程提交 + 后台刷脏 + 跨进程读者 -----------------------

root = workspace("store-stress")
store = open_store(root, store_id=STORE_ID, flush_interval_ms=1)
tx = store.begin()
stress_pages = [tx.allocate() for _ in range(32)]
tx.commit()
stop_path = root / "reader.stop"
reader_code = """
import os
import sys
import time

from panshi.wal.store import StoreReader

reader = StoreReader(sys.argv[1])
stop = sys.argv[2]
last = 0
while not os.path.exists(stop):
    reader.refresh()
    current = reader.end_lsn()
    if current < last:
        raise SystemExit(3)
    last = current
    if reader.page_count() > 1:
        for pgno in (1, 9, 17, 25):
            value = reader.get(pgno)[0]
            if value > 4:
                raise SystemExit(4)
    time.sleep(0.002)
reader.refresh()
print(reader.end_lsn())
"""
reader_process = subprocess.Popen(
    [sys.executable, "-c", reader_code, str(root), str(stop_path)],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
)
time.sleep(0.05)
stress_errors: list[BaseException] = []


def stress_worker(thread: int) -> None:
    """反复提交自己那组页

    :param thread: 线程号, 0 起
    """
    try:
        own = stress_pages[thread * 8 : (thread + 1) * 8]
        for round_no in range(40):
            tx = begin_free()
            for page in own:
                tx.get(page).data[0] = thread + 1
                tx.get(page).data[1] = round_no
            tx.commit()
            time.sleep(0.001)
    except BaseException as exc:  # noqa: BLE001 - 线程内收集后回主线程断言
        stress_errors.append(exc)


stress_threads = [Thread(target=stress_worker, args=(index,)) for index in range(4)]
for thread in stress_threads:
    thread.start()
for thread in stress_threads:
    thread.join()
stop_path.write_text("stop", encoding="utf-8")
stdout, stderr = reader_process.communicate(timeout=5)
check("压力读者退出", reader_process.returncode == 0, stderr)
check("压力读者看到水位", stdout.strip().isdigit(), stdout)
check("压力提交无异常", not stress_errors, f"{stress_errors[:1]}")
check(
    "压力最终内容",
    all(store.get(page)[0] == (page - 1) // 8 + 1 and store.get(page)[1] == 39 for page in stress_pages),
)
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
deadline = time.time() + 2
while store.stats().checkpoint_lsn == 0 and time.time() < deadline:
    time.sleep(0.01)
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
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x5B)
expect("刷脏错误后拒绝提交", RuntimeError, tx.commit)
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

# ---- 撕裂尾部穷举: 最后一段的每个截断点 -----------------------------------

base = workspace("store-tear-base")
store = open_store(base, store_id=STORE_ID)
tx = store.begin()
tear_page = tx.allocate()
fill(tx.get(tear_page), 0x11)
tx.commit()
tx = store.begin()
tx.get(tear_page).data[5] = 0x12
tx.commit()
tx = store.begin()
tear_second = tx.allocate()
fill(tx.get(tear_second), 0x22)
tx.commit()
store.close()

tear_segment = sorted((base / "wal").glob("*.wal"))[-1].name
tear_blob = (base / "wal" / tear_segment).read_bytes()
tear_data = (base / "store.data").read_bytes()
tear_crc = (base / "store.crc").read_bytes()
work = workspace("store-tear-work")
(work / "wal").mkdir()

unexpected: list[tuple[int, str]] = []
unreadable: list[tuple[int, str]] = []
page_counts: list[tuple[int, int]] = []
visible: set[int] = set()
for cut in range(len(tear_blob) + 1):
    (work / "store.data").write_bytes(tear_data)
    (work / "store.crc").write_bytes(tear_crc)
    (work / "wal" / tear_segment).write_bytes(tear_blob[:cut])
    try:
        store = open_store(work, store_id=STORE_ID)
    except (WalCorruptError, WalFormatError):
        continue
    except Exception as exc:  # noqa: BLE001 - 记录意外类型供断言
        unexpected.append((cut, type(exc).__name__))
        continue
    try:
        count = store.page_count
        page_counts.append((cut, count))
        for pgno in range(1, count):
            if len(store.get(pgno)) != PAGE_SIZE:
                unreadable.append((cut, "短页"))
        if count > 1:
            visible.add(store.get(tear_page)[5])
    except Exception as exc:  # noqa: BLE001 - 记录读页失败
        unreadable.append((cut, type(exc).__name__))
    finally:
        store.close()

check("撕裂穷举/无意外异常", not unexpected, f"{unexpected[:3]}")
check("撕裂穷举/可读页完整", not unreadable, f"{unreadable[:3]}")
check(
    "撕裂穷举/页数不回退",
    all(later[1] >= earlier[1] for earlier, later in zip(page_counts, page_counts[1:])),
)
check("撕裂穷举/只看到已提交值", visible <= {0x11, 0x12}, f"{sorted(visible)}")
closed = dict(page_counts).get(len(tear_blob))
check("撕裂穷举/完整段可恢复", closed == 3 and visible == {0x11, 0x12}, f"{closed}")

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

root = workspace("store-reader-header-only")
header = fmt.Page0Header(
    page_size=PAGE_SIZE,
    page_count=2,
    free_head=0,
    free_pages=0,
    generation=1,
    segment_size=SEGMENT_SIZE,
    store_id=STORE_ID,
)
(root / "store.data").write_bytes(fmt.encode_page0(header))
expect("读者页 0 不足一页", WalCorruptError, StoreReader, root)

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

# ---- 只读视图跟随、水位与页校验 -----------------------------------------

root = workspace("store-reader-follow")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x41)
first = tx.commit()
reader = StoreReader(root)
late = StoreReader(root)
check("读者水位覆盖提交", reader.end_lsn() >= first)
check("读者初始内容", reader.get(page)[0] == 0x41)
tx = store.begin()
tx.get(page).data[0] = 0x42
second = tx.commit()
check("刷新前仍是旧视图", reader.get(page)[0] == 0x41)
check("等待会刷新到目标", late.wait_for_lsn(second, timeout=1))
check("刷新叠新批次", reader.refresh() >= 1)
check("刷新后水位前进", reader.end_lsn() >= second)
check("刷新后内容", reader.get(page)[0] == 0x42)
check("等待已到达", reader.wait_for_lsn(second, timeout=0.1))
check("等待超时", not reader.wait_for_lsn(second + 1_000_000, timeout=0.05))
expect("非法轮询间隔", WalSizeError, reader.wait_for_lsn, second, 0.1, 0)
reader.close()
late.close()

# checkpoint 回收读者尚未追到的段时, 从数据文件与最新 checkpoint 重建
root = workspace("store-reader-purge")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x51)
tx.commit()
reader = StoreReader(root)
old_end = reader.end_lsn()
store._log._rotate()
store.checkpoint()
check("回收后只剩一段", store.stats().segment_count == 1)
check("回收后刷新不报错", reader.refresh() == 0)
check("回收后水位前进", reader.end_lsn() > old_end)
check("回收后内容", reader.get(page)[0] == 0x51)
reader.close()
store.close()

root = workspace("store-reader-crc")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x61)
tx.commit()
store.checkpoint()
store.close()
data_path = root / "store.data"
raw = bytearray(data_path.read_bytes())
raw[PAGE_SIZE] ^= 0xFF
data_path.write_bytes(raw)
expect("读者页 CRC 不符", WalCorruptError, StoreReader(root).get, page)

root = workspace("store-reader-crc-entry")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x62)
tx.commit()
store.checkpoint()
store.close()
crc_path = root / "store.crc"
raw = bytearray(crc_path.read_bytes())
raw[page * 4] ^= 0xFF
crc_path.write_bytes(raw)
expect("读者校验表不符", WalCorruptError, StoreReader(root).get, page)

root = workspace("store-reader-crc-missing")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x63)
tx.commit()
store.checkpoint()
store.close()
(root / "store.crc").unlink()
expect("读者缺校验表", WalCorruptError, StoreReader(root).get, page)

root = workspace("store-reader-crc-short")
store = open_store(root, store_id=STORE_ID)
tx = store.begin()
page = tx.allocate()
fill(tx.get(page), 0x64)
tx.commit()
store.checkpoint()
store.close()
(root / "store.crc").write_bytes(b"")
expect("读者校验值不足", WalCorruptError, StoreReader(root).get, page)

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
