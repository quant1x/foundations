# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""页存储门脸: 事务、页分配、提交、checkpoint 与打开即恢复。

一个库目录由 `store.data`(定长页) 与 `wal/`(段文件) 组成。写事务在私有页副本上修改,
提交时按页号升序把变化页的整页镜像写进 WAL, 追加完成后放进缓冲池并释放事务位; `commit`
等本批 LSN 落盘后返回。并发提交共享同一次 `fsync`, 后一批可以在前一批等待落盘时继续追加。
打开时从最后一个 checkpoint 起重放整页镜像, 并截掉撕裂尾部。
"""

from dataclasses import dataclass, replace
import os
from pathlib import Path
import time
from threading import Condition, Event, Lock, RLock, Thread

from .errors import (
    CrashInjected,
    WalCorruptError,
    WalFormatError,
    WalPurgedError,
    WalSizeError,
    WalStateError,
)
from . import format as fmt
from .lock import FileLock, acquire as acquire_file_lock
from .log import WalLog
from .pager import Pager
from .reader import WalReader

__all__ = [
    "StoreConfig",
    "Page",
    "PageTx",
    "PageStore",
    "StoreReader",
    "StoreStats",
    "CheckpointStats",
    "RecoveryReport",
]


@dataclass(frozen=True)
class StoreConfig:
    """业务侧传入的库配置, 一经建库即成为格式身份的一部分。

    :param page_size: 页大小, 512..65536 的 2 的幂; 不随 OS 页大小漂移
    :param segment_size: WAL 段大小, 1 MiB..1 GiB 的 2 的幂
    :param pool_bytes: 缓冲池字节数
    :param auto_checkpoint_bytes: WAL 增长到该字节数时由后台线程 checkpoint; `None` 关闭
    :param flush_interval_ms: 后台维护线程的间隔(毫秒); `None` 时自动 checkpoint 仍以 100ms 运行
    :param sync: 提交是否 `fsync` WAL; `False` 只用于测试与非持久场景
    """

    page_size: int = fmt.DEFAULT_PAGE_SIZE
    segment_size: int = fmt.DEFAULT_SEGMENT_SIZE
    pool_bytes: int = fmt.DEFAULT_POOL_BYTES
    auto_checkpoint_bytes: int | None = fmt.DEFAULT_AUTO_CHECKPOINT_BYTES
    flush_interval_ms: int | None = None
    sync: bool = True

    def __post_init__(self) -> None:
        fmt.validate_page_size(self.page_size)
        fmt.validate_segment_size(self.segment_size, self.page_size)
        if self.pool_bytes <= 0:
            raise WalSizeError(f"pool_bytes 必须为正, 收到 {self.pool_bytes}")
        if self.auto_checkpoint_bytes is not None and self.auto_checkpoint_bytes <= 0:
            raise WalSizeError(
                f"auto_checkpoint_bytes 必须为正或 None, 收到 {self.auto_checkpoint_bytes}"
            )
        if self.flush_interval_ms is not None and self.flush_interval_ms <= 0:
            raise WalSizeError(f"flush_interval_ms 必须为正或 None, 收到 {self.flush_interval_ms}")


@dataclass(frozen=True)
class StoreStats:
    """库的运行时统计。"""

    page_count: int
    free_pages: int
    cached_pages: int
    dirty_pages: int
    pool_hits: int
    pool_misses: int
    oldest_lsn: int
    next_lsn: int
    durable_lsn: int
    segment_count: int
    wal_bytes: int
    checkpoint_lsn: int
    commits: int


@dataclass(frozen=True)
class CheckpointStats:
    """一次 checkpoint 的结果。"""

    pages_written: int
    redo_lsn: int
    segments_removed: int


@dataclass(frozen=True)
class RecoveryReport:
    """打开时恢复过程的结论。"""

    torn_at: int | None
    reason: str
    replayed_batches: int
    replayed_pages: int
    end_lsn: int
    checkpoint_lsn: int


class Page:
    """事务内的可写页视图。

    `data` 指向事务的私有副本, 原地修改即可; 提交时按字节差异决定是否落 WAL。
    """

    __slots__ = ("_tx", "pgno")

    def __init__(self, tx: "PageTx", pgno: int) -> None:
        self._tx = tx
        self.pgno = pgno

    @property
    def data(self) -> bytearray:
        """页内容, 长度等于页大小。"""
        return self._tx._copies[self.pgno]

    def tobytes(self) -> bytes:
        """页内容的不可变副本。"""
        return bytes(self._tx._copies[self.pgno])

    def __len__(self) -> int:
        return len(self._tx._copies[self.pgno])

    def __getitem__(self, index: int) -> int:
        return self._tx._copies[self.pgno][index]

    def __setitem__(self, index: int, value: int) -> None:
        self._tx._copies[self.pgno][index] = value


class PageTx:
    """单写者事务: 页副本、分配、释放与提交。

    事务由 `PageStore.begin()` 创建; `commit()` 或 `rollback()` 之后不可再用。
    """

    def __init__(self, store: "PageStore") -> None:
        self._store = store
        self._copies: dict[int, bytearray] = {}
        self._new: set[int] = set()
        self._freed: set[int] = set()
        self._done = False

    # ---- 事务内操作 -----------------------------------------------------

    @property
    def page_count(self) -> int:
        """事务视图下的页数(含本次分配)。"""
        if 0 in self._copies:
            return self._page0().page_count
        return self._store._page_count

    def get(self, pgno: int) -> Page:
        """取一页的私有副本, 可原地修改。

        :param pgno: 页号; 1 起, 第 0 页是元数据页
        :return: 可写页视图
        :raises WalStateError: 事务已结束, 或该页在本次事务里已释放
        :raises WalCorruptError: 页号越界
        """
        self._ensure_alive()
        limit = self.page_count
        if pgno < 1 or pgno >= limit:
            raise WalCorruptError(f"页号 {pgno} 越界: 当前页数 {limit}, 可用 1..{limit - 1}")
        if pgno in self._freed:
            raise WalStateError(f"页 {pgno} 已在本次事务中释放")
        if pgno not in self._copies:
            with self._store._lock:
                self._copies[pgno] = bytearray(self._store._pager.read(pgno))
        return Page(self, pgno)

    def allocate(self) -> int:
        """分配一页: 优先复用空闲页, 否则追加到文件末尾。

        :return: 新页号
        :raises WalStateError: 事务已结束
        :raises WalCorruptError: 空闲页链表指向非法页号
        """
        self._ensure_alive()
        self._ensure_page0()
        header = self._page0()
        if header.free_head:
            pgno = header.free_head
            if pgno < 1 or pgno >= header.page_count:
                raise WalCorruptError(f"空闲页链表指向非法页号 {pgno}")
            free = self._copies.get(pgno)
            if free is None:
                with self._store._lock:
                    free = bytearray(self._store._pager.read(pgno))
            header = replace(
                header,
                free_head=int.from_bytes(free[:4], "little"),
                free_pages=header.free_pages - 1,
            )
            self._copies[pgno] = bytearray(self._store.config.page_size)
            self._new.add(pgno)
            self._freed.discard(pgno)
        else:
            pgno = header.page_count
            header = replace(header, page_count=pgno + 1)
            self._copies[pgno] = bytearray(self._store.config.page_size)
            self._new.add(pgno)
        self._store_page0(header)
        return pgno

    def free(self, pgno: int) -> None:
        """释放一页, 压入空闲页链表。

        :param pgno: 页号
        :raises WalStateError: 事务已结束, 或该页已释放
        :raises WalCorruptError: 页号越界
        """
        self._ensure_alive()
        limit = self.page_count
        if pgno < 1 or pgno >= limit:
            raise WalCorruptError(f"页号 {pgno} 越界: 当前页数 {limit}")
        if pgno in self._freed:
            raise WalStateError(f"页 {pgno} 已释放")
        self._ensure_page0()
        header = self._page0()
        page = self._copies.get(pgno)
        if page is None:
            with self._store._lock:
                page = bytearray(self._store._pager.read(pgno))
            self._copies[pgno] = page
        page[:] = b"\x00" * self._store.config.page_size
        page[0:4] = header.free_head.to_bytes(4, "little")
        self._store_page0(replace(header, free_head=pgno, free_pages=header.free_pages + 1))
        self._freed.add(pgno)

    def commit(self) -> int:
        """提交事务: 变化页按页号升序写 WAL, 发布到缓冲池, 等本批落盘后返回。

        页面在 WAL 追加完成时就进入缓冲池, 事务位同时释放; 后来者可以在本次 `fsync`
        期间继续准备并提交, 多批提交共享同一次落盘。

        :return: 提交记录的 LSN; 无变化时返回当前 WAL 末尾, 不写任何记录
        :raises WalStateError: 事务已结束
        :raises OSError: WAL `fsync` 失败
        """
        self._ensure_alive()
        return self._store._commit(self)

    def rollback(self) -> None:
        """回滚事务: 丢弃全部私有副本。

        :raises WalStateError: 事务已结束
        """
        self._ensure_alive()
        self._done = True
        self._store._tx_open = False
        self._store._active_tx = None

    # ---- 内部 -----------------------------------------------------------

    def _ensure_alive(self) -> None:
        if self._done:
            raise WalStateError("事务已结束")

    def _ensure_page0(self) -> None:
        if 0 not in self._copies:
            with self._store._lock:
                self._copies[0] = bytearray(self._store._pager.read(0))

    def _page0(self) -> fmt.Page0Header:
        return fmt.decode_page0(bytes(self._copies[0]))

    def _store_page0(self, header: fmt.Page0Header) -> None:
        self._copies[0][: fmt.PAGE0_HEADER_SIZE] = fmt.encode_page0(header)

    def _finish(self) -> None:
        self._done = True
        self._store._tx_open = False
        self._store._active_tx = None


class PageStore:
    """以 WAL 为核心的页存储。

    :param path: 库目录; 不存在时自动建库
    :param config: 页大小、段大小、缓冲池与 checkpoint 配置; `None` 用默认值
    :param store_id: 仅建库时生效的 16 字节库标识; `None` 随机生成
    :param debug_crash_at: 测试用崩溃注入点, 取值见 `_maybe_crash`
    :raises WalFormatError: 页 0 或段头的格式身份与配置不符
    :raises WalCorruptError: 数据文件与 WAL 段状态互相矛盾
    """

    def __init__(
        self,
        path: Path | str,
        config: StoreConfig | None = None,
        *,
        store_id: bytes | None = None,
        debug_crash_at: str | None = None,
    ) -> None:
        self.config = config or StoreConfig()
        self.root = Path(path)
        self.root.mkdir(parents=True, exist_ok=True)
        self.data_path = self.root / "store.data"
        self.wal_dir = self.root / "wal"
        try:
            self._writer_lock: FileLock | None = acquire_file_lock(self.root / "store.lock")
        except BlockingIOError as exc:
            raise WalStateError("库已被其他写者占用") from exc

        try:
            if store_id is not None:
                fmt.validate_store_id(store_id)

            self._lock = RLock()
            self._checkpoint_lock = Lock()
            self._sync_cond = Condition(self._lock)
            self._syncing = False
            self._sync_error: BaseException | None = None
            self._syncs = 0
            self._tx_open = False
            self._active_tx: PageTx | None = None
            self._commits = 0
            self._debug_crash_at = debug_crash_at
            self._last_record_lsn = 0
            self._last_checkpoint_lsn = 0
            self._images: dict[int, bytes] = {}
            self._flush_error: Exception | None = None
            self._flush_stop = Event()
            self._flush_thread: Thread | None = None

            header = self._open_data(store_id)
            self._store_id = header.store_id
            self._generation = header.generation

            scan = WalReader(
                self.wal_dir,
                page_size=self.config.page_size,
                segment_size=self.config.segment_size,
                store_id=self._store_id,
            ).scan()

            self._log = WalLog(
                self.wal_dir,
                page_size=self.config.page_size,
                segment_size=self.config.segment_size,
                store_id=self._store_id,
                generation=self._generation,
            )
            self._pager = Pager(
                self.data_path,
                page_size=self.config.page_size,
                pool_bytes=self.config.pool_bytes,
                log=self._log,
                crc_path=self.root / "store.crc",
            )
            self._pager.ensure_crcs(header.page_count)

            replayed_batches, replayed_pages = self._replay(scan)
            self._pager.flush(sync=True)
            header = fmt.decode_page0(self._pager.read(0))
            self._page_count = header.page_count
            self._free_head = header.free_head
            self._free_pages = header.free_pages
            self._pager.truncate_pages(self._page_count)
            self._log.resume(scan.end_lsn)

            checkpoint_lsn = scan.last_checkpoint.lsn if scan.last_checkpoint else 0
            self._last_checkpoint_lsn = checkpoint_lsn
            self._last_record_lsn = scan.last_record_lsn
            self._recovery = RecoveryReport(
                torn_at=scan.torn_at,
                reason=scan.reason,
                replayed_batches=replayed_batches,
                replayed_pages=replayed_pages,
                end_lsn=scan.end_lsn,
                checkpoint_lsn=checkpoint_lsn,
            )
            _fsync_dir(self.root)
            if (
                self.config.flush_interval_ms is not None
                or self.config.auto_checkpoint_bytes is not None
            ):
                self._flush_thread = Thread(target=self._flush_loop, name="panshi-wal-flush", daemon=True)
                self._flush_thread.start()
        except BaseException:
            if self._writer_lock is not None:
                self._writer_lock.release()
                self._writer_lock = None
            raise

    # ---- 只读 -----------------------------------------------------------

    @property
    def store_id(self) -> bytes:
        """建库时确定、随数据文件与段文件复制的 16 字节库标识。"""
        return self._store_id

    @property
    def page_count(self) -> int:
        """已提交的页数(含页 0)。"""
        return self._page_count

    def get(self, pgno: int) -> bytes:
        """读取一页的已提交内容。

        :param pgno: 页号
        :return: 页内容
        :raises WalCorruptError: 页号越界
        """
        with self._lock:
            if pgno < 1 or pgno >= self._page_count:
                raise WalCorruptError(
                    f"页号 {pgno} 越界: 当前页数 {self._page_count}, 可用 1..{self._page_count - 1}"
                )
            return self._pager.read(pgno)

    def stats(self) -> StoreStats:
        """取运行时统计。"""
        with self._lock:
            return StoreStats(
                page_count=self._page_count,
                free_pages=self._free_pages,
                cached_pages=self._pager.cached_pages,
                dirty_pages=self._pager.dirty_pages,
                pool_hits=self._pager.hits,
                pool_misses=self._pager.misses,
                oldest_lsn=self._log.oldest_lsn,
                next_lsn=self._log.next_lsn,
                durable_lsn=self._log.durable_lsn,
                segment_count=self._log.segment_count,
                wal_bytes=self._log.size_bytes,
                checkpoint_lsn=self._last_checkpoint_lsn,
                commits=self._commits,
            )

    def recovery(self) -> RecoveryReport:
        """取打开时的恢复结论。"""
        return self._recovery

    # ---- 写 -------------------------------------------------------------

    def begin(self) -> PageTx:
        """开始一个写事务; 同一时刻只允许一个未提交事务。

        提交者在等待 WAL 落盘期间已经释放事务位, 所以另一个线程可以在此时开始下一个
        事务; 两者的提交仍按 WAL 追加顺序串行。

        :return: 事务对象
        :raises WalStateError: 已有未结束的事务
        """
        with self._lock:
            if self._tx_open:
                raise WalStateError("已有未结束的写事务")
            self._tx_open = True
            self._active_tx = PageTx(self)
            return self._active_tx

    def flush(self) -> int:
        """把缓冲池中的脏页写回数据文件(不 fsync)。

        :return: 写回的页数
        """
        with self._lock:
            return self._pager.flush(sync=False)

    def checkpoint(self) -> CheckpointStats:
        """刷盘并推进 redo 点, 回收 redo 之前的整段。

        :return: 写回页数、redo LSN 与回收段数
        :raises WalStateError: 有未结束的写事务
        :raises Exception: 后台维护已失败时拒绝再推进 redo
        """
        with self._checkpoint_lock:
            with self._lock:
                return self._checkpoint_locked(None)

    def _checkpoint_locked(self, recycle_limit: int | None) -> CheckpointStats:
        if self._flush_error is not None:
            raise self._flush_error
        if self._tx_open:
            raise WalStateError("有未结束的写事务, 不能 checkpoint")
        self._wait_for_sync_locked()
        if self._tx_open:
            raise WalStateError("有未结束的写事务, 不能 checkpoint")
        self._log.sync()
        pages = self._pager.flush(sync=True)
        self._maybe_crash("after_data_flush")
        checkpoint_lsn = self._log.next_lsn
        redo_lsn = checkpoint_lsn + fmt.align(
            fmt.RECORD_HEADER_SIZE + fmt.CHECKPOINT_PAYLOAD_SIZE
        )
        checkpoint_lsn = self._log.append(
            fmt.KIND_CHECKPOINT,
            self._last_record_lsn,
            0,
            fmt.encode_checkpoint_payload(redo_lsn, self._page_count),
        )
        self._log.sync()
        self._images.clear()
        self._last_record_lsn = checkpoint_lsn
        self._last_checkpoint_lsn = checkpoint_lsn
        self._maybe_crash("after_checkpoint_record")
        removed = self._log.recycle(
            fmt.segment_of(redo_lsn, self.config.segment_size), recycle_limit
        )
        return CheckpointStats(
            pages_written=pages,
            redo_lsn=redo_lsn,
            segments_removed=removed,
        )

    def _checkpoint_two_phase(self, recycle_limit: int | None) -> CheckpointStats | None:
        """后台 checkpoint: 锁内取快照, 锁外刷盘, 再锁内写记录与回收。

        与手动 checkpoint 的差别只在重放起点: 这里取快照时的 WAL 末尾, 期间并发提交
        追加的记录位于 checkpoint 记录之前, 但仍在 redo 之后, 恢复时会照常重放。

        :param recycle_limit: 单次最多回收的段数
        :return: checkpoint 结果; 有写事务或正在同步时返回 `None`
        """
        with self._lock:
            if self._tx_open or self._syncing:
                return None
            target_lsn = self._log.next_lsn
            page_count = self._page_count
            snapshot = self._pager.snapshot_dirty()

        self._await_durable(target_lsn, force=True)
        written = self._pager.write_pages(snapshot, sync=True)

        with self._lock:
            checkpoint_lsn = self._log.append(
                fmt.KIND_CHECKPOINT,
                self._last_record_lsn,
                0,
                fmt.encode_checkpoint_payload(target_lsn, page_count),
            )
            self._last_record_lsn = checkpoint_lsn
            self._last_checkpoint_lsn = checkpoint_lsn

        self._await_durable(checkpoint_lsn, force=True)

        with self._lock:
            self._images.clear()
            removed = self._log.recycle(
                fmt.segment_of(target_lsn, self.config.segment_size), recycle_limit
            )
        return CheckpointStats(
            pages_written=written,
            redo_lsn=target_lsn,
            segments_removed=removed,
        )

    def close(self) -> None:
        """结束未完成事务与后台刷脏线程, 再关闭文件。"""
        self._flush_stop.set()
        if self._flush_thread is not None:
            self._flush_thread.join(timeout=2.0)
            self._flush_thread = None
        with self._lock:
            if self._active_tx is not None:
                self._active_tx._done = True
                self._active_tx = None
            self._tx_open = False
            self._wait_for_sync_locked()
            self._pager.close()
            self._log.close()
            if self._writer_lock is not None:
                self._writer_lock.release()
                self._writer_lock = None

    def __enter__(self) -> "PageStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ---- 内部 -----------------------------------------------------------

    def _flush_loop(self) -> None:
        """后台按间隔刷脏, 并在 WAL 超过阈值时分批 checkpoint/回收。"""
        interval = self.config.flush_interval_ms or 100
        while not self._flush_stop.wait(interval / 1000):
            try:
                with self._lock:
                    if self.config.flush_interval_ms is not None:
                        self._pager.flush(sync=False)
                    due = not self._tx_open and self._checkpoint_due()
                if due:
                    with self._checkpoint_lock:
                        self._checkpoint_two_phase(4)
            except Exception as exc:  # noqa: BLE001 - 线程内保留原始异常供诊断
                self._flush_error = exc
                return

    def _open_data(self, store_id: bytes | None) -> fmt.Page0Header:
        size = self.data_path.stat().st_size if self.data_path.exists() else 0
        if size:
            if size < fmt.PAGE0_HEADER_SIZE:
                raise WalCorruptError(f"数据文件只有 {size} 字节, 不足页 0 头")
            with open(self.data_path, "rb") as handle:
                raw = handle.read(fmt.PAGE0_HEADER_SIZE)
            header = fmt.decode_page0(raw)
            if header.page_size != self.config.page_size:
                raise WalFormatError(
                    f"page_size 不一致: 库是 {header.page_size}, 配置是 {self.config.page_size}"
                )
            if size < header.page_size:
                raise WalCorruptError(f"数据文件只有 {size} 字节, 不足一页")
            if header.segment_size != self.config.segment_size:
                raise WalFormatError(
                    f"segment_size 不一致: 库是 {header.segment_size}, "
                    f"配置是 {self.config.segment_size}"
                )
            if store_id is not None and header.store_id != store_id:
                raise WalFormatError("store_id 与已有库不一致")
            return header

        if self.wal_dir.exists():
            for entry in self.wal_dir.iterdir():
                if fmt.parse_segment_filename(entry.name) is not None:
                    raise WalCorruptError("数据文件缺失但 WAL 段存在, 拒绝建库")
        identifier = store_id or os.urandom(fmt.STORE_ID_SIZE)
        header = fmt.Page0Header(
            page_size=self.config.page_size,
            page_count=1,
            free_head=0,
            free_pages=0,
            generation=1,
            segment_size=self.config.segment_size,
            store_id=identifier,
        )
        raw = fmt.encode_page0(header) + bytes(self.config.page_size - fmt.PAGE0_HEADER_SIZE)
        with open(self.data_path, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        _fsync_dir(self.root)
        return header

    def _replay(self, scan) -> tuple[int, int]:
        checkpoint = scan.last_checkpoint
        if checkpoint is not None:
            redo_lsn, _ = fmt.decode_checkpoint_payload(checkpoint.payload)
        else:
            redo_lsn = 0
        batches = 0
        pages = 0
        for batch in scan.batches:
            if batch.start_lsn < redo_lsn:
                continue
            batches += 1
            for record in batch.records:
                if record.kind == fmt.KIND_PAGE_DELTA:
                    pgno, offset, chunk = fmt.decode_delta(record.payload, self.config.page_size)
                    self._pager.replay_patch(pgno, offset, chunk)
                else:
                    pgno = int.from_bytes(record.payload[:4], "little")
                    self._pager.replay_write(pgno, record.payload[8:])
                pages += 1
        return batches, pages

    def _commit(self, tx: PageTx) -> int:
        with self._lock:
            if self._sync_error is not None:
                raise self._sync_error
            if self._flush_error is not None:
                raise self._flush_error
            changed = []
            for pgno, data in tx._copies.items():
                if pgno in tx._new:
                    changed.append(pgno)
                elif bytes(data) != self._pager.read(pgno):
                    changed.append(pgno)
            changed.sort()
            page_count = tx.page_count
            if not changed:
                tx._finish()
                return self._log.next_lsn

            batch_start = self._log.next_lsn
            prev = self._last_record_lsn
            written = 0
            for pgno in changed:
                page = bytes(tx._copies[pgno])
                base = self._images.get(pgno)
                if base is not None:
                    span = _diff_span(base, page)
                    if span is None:
                        continue
                    offset, chunk = span
                    if 12 + len(chunk) < 8 + self.config.page_size:
                        payload = fmt.encode_delta_payload(pgno, offset, chunk)
                        prev = self._log.append(fmt.KIND_PAGE_DELTA, prev, batch_start, payload)
                    else:
                        payload = pgno.to_bytes(4, "little") + b"\x00" * 4 + page
                        prev = self._log.append(fmt.KIND_PAGE, prev, batch_start, payload)
                else:
                    payload = pgno.to_bytes(4, "little") + b"\x00" * 4 + page
                    prev = self._log.append(fmt.KIND_PAGE, prev, batch_start, payload)
                self._images[pgno] = page
                written += 1
            if written == 0:
                tx._finish()
                return self._log.next_lsn
            commit_lsn = self._log.append(
                fmt.KIND_COMMIT, prev, batch_start, page_count.to_bytes(4, "little")
            )
            self._maybe_crash("after_wal_append")

            # 提交点定在 WAL 追加完成: 页面先发布到缓冲池, 事务位随之释放, 后来者可在
            # 本次 fsync 落盘期间继续准备并追加。`commit()` 仍要等自己的 LSN 持久后才返回。
            for pgno in changed:
                self._pager.write(pgno, bytes(tx._copies[pgno]), commit_lsn)
            if 0 in tx._copies:
                header = tx._page0()
                self._page_count = header.page_count
                self._free_head = header.free_head
                self._free_pages = header.free_pages
            self._last_record_lsn = commit_lsn
            self._commits += 1
            tx._finish()

        self._await_durable(commit_lsn)
        self._maybe_crash("after_wal_sync")
        self._maybe_crash("after_pool_apply")
        return commit_lsn

    def _await_durable(self, commit_lsn: int, *, force: bool = False) -> None:
        """等待 `commit_lsn` 落盘; 并发提交共享同一次 `fsync`。

        第一个发现持久点不足的提交者成为组首领: 在锁外 `fsync` 一个独立的文件描述符,
        其余提交者继续追加并等待。首领完成后推进 `durable_lsn`, 唤醒下一组。

        :param commit_lsn: 本次提交记录的 LSN
        :param force: 即使 `sync=False` 也执行 `fsync`(checkpoint 用)
        :raises OSError: `fsync` 失败; 之后本库拒绝新的提交
        """
        if not self.config.sync and not force:
            return
        while True:
            with self._sync_cond:
                if self._log.durable_lsn >= commit_lsn:
                    return
                if self._sync_error is not None:
                    raise self._sync_error
                if self._syncing:
                    self._sync_cond.wait()
                    continue
                self._syncing = True

            fd: int | None = None
            target = 0
            try:
                with self._sync_cond:
                    self._log.flush()
                    target = self._log.next_lsn
                    fd = os.dup(self._log.fileno())
                os.fsync(fd)
            except BaseException as exc:
                with self._sync_cond:
                    self._sync_error = exc
                    self._syncing = False
                    self._sync_cond.notify_all()
                raise
            else:
                with self._sync_cond:
                    self._log.mark_durable(target)
                    self._syncs += 1
                    self._syncing = False
                    self._sync_cond.notify_all()
            finally:
                if fd is not None:
                    os.close(fd)

    def _wait_for_sync_locked(self) -> None:
        """在持有存储锁时等待进行中的组提交结束; 条件变量会临时释放锁。"""
        while self._syncing:
            self._sync_cond.wait()

    def _checkpoint_due(self) -> bool:
        limit = self.config.auto_checkpoint_bytes
        if limit is None:
            return False
        keep_segno = fmt.segment_of(self._last_checkpoint_lsn, self.config.segment_size)
        backlog = self._log.oldest_lsn < fmt.segment_base(keep_segno, self.config.segment_size)
        return self._log.next_lsn - self._last_checkpoint_lsn >= limit or backlog

    def _maybe_crash(self, stage: str) -> None:
        if self._debug_crash_at == stage:
            raise CrashInjected(f"注入崩溃点: {stage}")


class StoreReader:
    """只读视图: 读页 0 与 WAL, 重放最后一个 checkpoint 之后的已提交批次。

    打开时建立一次快照; `refresh()` 从自己的 `end_lsn()` 继续扫描, 把新提交的批次叠到
    内存页上。`wait_for_lsn()` 轮询到指定提交 LSN, 用于多进程持续跟随。
    写者独占 `store.lock` 不影响本类 —— 数据文件只被刷脏写到脏页, 而有 WAL 记录的页在
    重放里会被整页镜像或增量覆盖, 没有 WAL 记录的页又不会被刷脏改写。

    :param path: 库目录
    :raises OSError: 数据文件缺失或打不开
    :raises WalFormatError: 页 0 或段头格式不符
    :raises WalCorruptError: 数据文件缺页或页校验不符
    """

    def __init__(self, path: Path | str) -> None:
        self.root = Path(path)
        self.data_path = self.root / "store.data"
        self.crc_path = self.root / "store.crc"
        self._pages: dict[int, bytes] = {}
        self._end_lsn = 0
        self._load()

    def end_lsn(self) -> int:
        """已重放到的提交末尾 LSN; 没有已提交批次时等于重放起点。

        重放起点是最后一个 checkpoint 的末尾, 没有 checkpoint 时为 0。
        """
        return self._end_lsn

    def refresh(self) -> int:
        """追到当前 WAL 可见的末尾, 返回本次重放的页记录数。

        WAL 段已被 checkpoint 回收时从数据文件与最新 checkpoint 重新建立快照。

        :return: 本次叠到内存页上的记录数
        :raises WalFormatError: 段身份与库不符
        :raises WalCorruptError: WAL 撕裂之外的结构损坏
        """
        try:
            scan = self._scan(self._end_lsn)
        except WalPurgedError:
            return self._load()
        return self._apply(scan, self._end_lsn)

    def wait_for_lsn(
        self, lsn: int, timeout: float | None = None, poll_interval: float = 0.01
    ) -> bool:
        """轮询到 `end_lsn() >= lsn`。

        :param lsn: 目标提交 LSN
        :param timeout: 最长等待秒数; `None` 表示一直等
        :param poll_interval: 两次扫描之间的间隔秒数
        :return: 是否在超时前到达目标; 已到达时立即返回 `True`
        :raises WalSizeError: `poll_interval` 非正
        """
        if poll_interval <= 0:
            raise WalSizeError(f"poll_interval 必须为正, 收到 {poll_interval}")
        if self._end_lsn >= lsn:
            return True
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            self.refresh()
            if self._end_lsn >= lsn:
                return True
            if deadline is not None and time.monotonic() >= deadline:
                return False
            time.sleep(poll_interval)

    def page_count(self) -> int:
        """已提交的页数(含页 0), 跟随重放后的页 0。"""
        page0 = self._pages.get(0)
        if page0 is not None:
            return fmt.decode_page0(page0).page_count
        return self._header.page_count

    def get(self, pgno: int) -> bytes:
        """读取一页的已提交内容。

        :param pgno: 页号
        :return: 页内容
        :raises WalCorruptError: 页号越界、数据文件缺页或页校验不符
        """
        if pgno < 1 or pgno >= self.page_count():
            raise WalCorruptError(
                f"页号 {pgno} 越界: 当前页数 {self.page_count()}, 可用 1..{self.page_count() - 1}"
            )
        if pgno in self._pages:
            return self._pages[pgno]
        return self._read_file_page(pgno)

    def close(self) -> None:
        """释放内存中的重放页; 只读视图没有文件句柄要关。"""
        self._pages.clear()

    def __enter__(self) -> "StoreReader":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _load(self) -> int:
        """从数据文件与最新 checkpoint 重建快照。

        :return: 本次重放的页记录数
        """
        with open(self.data_path, "rb") as handle:
            head = handle.read(fmt.PAGE0_HEADER_SIZE)
        self._header = fmt.decode_page0(head)
        self._page_size = self._header.page_size
        if self.data_path.stat().st_size < self._page_size:
            raise WalCorruptError(
                f"数据文件只有 {self.data_path.stat().st_size} 字节, 不足一页"
            )
        self._pages.clear()
        scan = self._scan(0)
        checkpoint = scan.last_checkpoint
        redo_lsn = 0
        if checkpoint is not None:
            redo_lsn, _ = fmt.decode_checkpoint_payload(checkpoint.payload)
        self._end_lsn = redo_lsn
        return self._apply(scan, redo_lsn)

    def _scan(self, from_lsn: int):
        """从 `from_lsn` 扫描当前 WAL。

        :param from_lsn: 只保留提交末尾晚于该值的批次
        :return: 扫描结果
        """
        return WalReader(
            self.root / "wal",
            page_size=self._header.page_size,
            segment_size=self._header.segment_size,
            store_id=self._header.store_id,
        ).scan(from_lsn)

    def _read_file_page(self, pgno: int) -> bytes:
        """从数据文件读一页, 页长不足或校验不符即报损坏。

        :param pgno: 页号
        :return: 页内容
        :raises WalCorruptError: 数据文件缺页或页校验不符
        """
        with open(self.data_path, "rb") as handle:
            handle.seek(pgno * self._page_size)
            data = handle.read(self._page_size)
        if len(data) != self._page_size:
            raise WalCorruptError(f"数据文件缺页 {pgno}: 只读到 {len(data)} 字节")
        try:
            with open(self.crc_path, "rb") as handle:
                handle.seek(pgno * 4)
                raw = handle.read(4)
        except OSError as exc:
            raise WalCorruptError(f"页 {pgno} 缺少校验表: {exc}") from exc
        if len(raw) != 4:
            raise WalCorruptError(f"页 {pgno} 缺少校验值")
        if fmt.crc32c(data) != int.from_bytes(raw, "little"):
            raise WalCorruptError(f"页 {pgno} CRC 不符")
        return data

    def _apply(self, scan, from_lsn: int) -> int:
        """把 `from_lsn` 之后的已提交批次叠到内存页上, 不写盘。

        :param scan: WAL 扫描结果
        :param from_lsn: 已经重放到的提交末尾 LSN
        :return: 本次重放的记录数
        """
        applied = 0
        for batch in scan.batches:
            if batch.end_lsn <= from_lsn:
                continue
            for record in batch.records:
                if record.kind == fmt.KIND_PAGE_DELTA:
                    pgno, offset, chunk = fmt.decode_delta(record.payload, self._page_size)
                    base = self._pages.get(pgno) or self._read_file_page(pgno)
                    patched = bytearray(base)
                    patched[offset : offset + len(chunk)] = chunk
                    self._pages[pgno] = bytes(patched)
                else:
                    pgno = int.from_bytes(record.payload[:4], "little")
                    self._pages[pgno] = bytes(record.payload[8:])
                applied += 1
            self._end_lsn = batch.end_lsn
        return applied


def _diff_span(base: bytes, page: bytes) -> tuple[int, bytes] | None:
    """取两页之间首个与末个差异字节包住的一段。

    :param base: 上次写进 WAL 的页镜像
    :param page: 本次的页内容
    :return: (起始偏移, 字节区间); 完全相同时为 None
    """
    start = 0
    while start < len(page) and base[start] == page[start]:
        start += 1
    if start == len(page):
        return None
    end = len(page) - 1
    while base[end] == page[end]:
        end -= 1
    return start, page[start : end + 1]


def _fsync_dir(path: Path) -> None:
    """POSIX 上把目录项刷盘; Windows 没有等价操作, 依赖文件系统元数据日志。

    :param path: 目录路径
    """
    if os.name != "posix":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
