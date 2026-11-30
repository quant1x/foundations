# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""数据文件与缓冲池: 定长页读写、LRU 缓存、脏页写回、页校验与写前规则。

写前规则: 一页只有在日志里覆盖它的记录已 `fsync`(`durable_lsn >= page_lsn`)之后,
才允许写进数据文件。刷盘时把连续脏页合并成一次写, 单次不超过 `IO_BATCH_BYTES`。

页校验: 每页的 CRC-32C 存在旁路表 `store.crc`(每页 4 字节, 第 pgno 项), 从磁盘读页时校验,
写盘时同步更新。数据文件 `fsync` 之后才 `fsync` 校验表; checkpoint 只在两者都持久后才推进 redo。
"""

from collections import OrderedDict
from pathlib import Path
from threading import RLock
import os

from .errors import WalCorruptError
from . import format as fmt
from .log import WalLog

__all__ = ["Pager"]


class _Frame:
    """缓冲池里的一页。

    :ivar data: 页内容
    :ivar page_lsn: 最后一次修改该页的提交 LSN
    :ivar dirty: 是否还没写回数据文件
    """

    __slots__ = ("data", "page_lsn", "dirty")

    def __init__(self, data: bytes, page_lsn: int, dirty: bool) -> None:
        self.data = bytearray(data)
        self.page_lsn = page_lsn
        self.dirty = dirty


class Pager:
    """数据文件的页读写与缓冲池。

    :param path: 数据文件路径
    :param page_size: 页大小
    :param pool_bytes: 缓冲池字节数, 实际页数取 `max(64, pool_bytes // page_size)`
    :param log: WAL 日志, 用于写前规则的持久点判断
    """

    def __init__(
        self,
        path: Path | str,
        *,
        page_size: int,
        pool_bytes: int,
        log: WalLog,
        crc_path: Path | str | None = None,
    ) -> None:
        if pool_bytes <= 0:
            raise ValueError(f"pool_bytes 必须为正, 收到 {pool_bytes}")
        self.path = Path(path)
        self.crc_path = Path(crc_path) if crc_path is not None else self.path.with_suffix(".crc")
        self.page_size = page_size
        self.log = log
        self.max_pages = max(64, pool_bytes // page_size)
        self.pool: OrderedDict[int, _Frame] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self._io = RLock()
        self._file = open(self.path, "r+b")
        self._crc = open(self.crc_path, "r+b") if self.crc_path.exists() else open(self.crc_path, "w+b")

    # ---- 读 -------------------------------------------------------------

    def read(self, pgno: int) -> bytes:
        """读一页; 命中缓冲池直接返回副本。

        :param pgno: 页号
        :return: 页内容
        :raises WalCorruptError: 页超出数据文件长度
        """
        with self._io:
            frame = self.pool.get(pgno)
            if frame is not None:
                self.pool.move_to_end(pgno)
                self.hits += 1
                return bytes(frame.data)
            self.misses += 1
            data = self._read_disk(pgno)
            self.pool[pgno] = _Frame(data, 0, False)
            self._evict()
            return data

    def _read_disk(self, pgno: int) -> bytes:
        self._file.seek(pgno * self.page_size)
        data = self._file.read(self.page_size)
        if len(data) != self.page_size:
            raise WalCorruptError(
                f"页 {pgno} 超出数据文件长度: 读到 {len(data)} 字节, 期望 {self.page_size}"
            )
        expected = self._read_crc(pgno)
        if expected is None:
            raise WalCorruptError(f"页 {pgno} 缺少校验值")
        if fmt.crc32c(data) != expected:
            raise WalCorruptError(f"页 {pgno} CRC 不符")
        return data

    def _read_crc(self, pgno: int) -> int | None:
        self._crc.seek(pgno * 4)
        raw = self._crc.read(4)
        if len(raw) != 4:
            return None
        return int.from_bytes(raw, "little")

    def _write_crc(self, pgno: int, data: bytes) -> None:
        self._crc.seek(pgno * 4)
        self._crc.write(fmt.crc32c(data).to_bytes(4, "little"))

    def ensure_crcs(self, page_count: int) -> None:
        """为已有页补齐缺失的校验值, 并把校验表截到 `page_count` 项。

        :param page_count: 已提交的页数(含页 0)
        """
        with self._io:
            data_pages = self.path.stat().st_size // self.page_size
            limit = min(page_count, data_pages)
            for pgno in range(limit):
                if self._read_crc(pgno) is None:
                    self._file.seek(pgno * self.page_size)
                    self._write_crc(pgno, self._file.read(self.page_size))
            if self._crc.seek(0, os.SEEK_END) > page_count * 4:
                self._crc.truncate(page_count * 4)
            self._crc.flush()

    # ---- 写 -------------------------------------------------------------

    def write(self, pgno: int, data: bytes, page_lsn: int) -> None:
        """把一页放进缓冲池并标脏。

        :param pgno: 页号
        :param data: 页内容, 长度必须等于页大小
        :param page_lsn: 覆盖该页的提交 LSN
        :raises ValueError: 页长度不符
        """
        if len(data) != self.page_size:
            raise ValueError(f"页 {pgno} 长度 {len(data)} 不等于 {self.page_size}")
        with self._io:
            frame = self.pool.get(pgno)
            if frame is None:
                self.pool[pgno] = _Frame(data, page_lsn, True)
            else:
                frame.data[:] = data
                frame.page_lsn = page_lsn
                frame.dirty = True
                self.pool.move_to_end(pgno)
            self._evict()

    def replay_write(self, pgno: int, data: bytes) -> None:
        """恢复专用: 直接整页覆盖数据文件, 不进缓冲池。

        :param pgno: 页号
        :param data: 页内容
        """
        if len(data) != self.page_size:
            raise ValueError(f"页 {pgno} 长度 {len(data)} 不等于 {self.page_size}")
        with self._io:
            self.pool.pop(pgno, None)
            self._file.seek(pgno * self.page_size)
            self._file.write(data)
            self._write_crc(pgno, data)

    def replay_patch(self, pgno: int, offset: int, chunk: bytes) -> None:
        """恢复专用: 在现有页镜像上覆盖一段字节, 不进缓冲池。

        :param pgno: 页号
        :param offset: 区间在页内的起始偏移
        :param chunk: 变化的字节
        """
        with self._io:
            self.pool.pop(pgno, None)
            self._file.seek(pgno * self.page_size)
            data = bytearray(self._file.read(self.page_size))
            if len(data) != self.page_size:
                data.extend(b"\x00" * (self.page_size - len(data)))
            data[offset : offset + len(chunk)] = chunk
            self._file.seek(pgno * self.page_size)
            self._file.write(data)
            self._write_crc(pgno, bytes(data))

    def flush(self, sync: bool = False) -> int:
        """把脏页按页号顺序写回数据文件, 连续页合并成一次写。

        :param sync: 写完后是否 `fsync` 数据文件(checkpoint 用)
        :return: 写回的页数
        """
        with self._io:
            dirty = sorted(pgno for pgno, frame in self.pool.items() if frame.dirty)
            if not dirty:
                if sync:
                    self._file.flush()
                    self._crc.flush()
                    os.fsync(self._file.fileno())
                    os.fsync(self._crc.fileno())
                return 0
            runs = self._runs(dirty)
            for run in runs:
                self._persist_run(run)
            self._file.flush()
            self._crc.flush()
            if sync:
                os.fsync(self._file.fileno())
                os.fsync(self._crc.fileno())
            return len(dirty)

    def snapshot_dirty(self) -> list[tuple[int, bytes]]:
        """取脏页快照并清脏标记; 之后对同一页的修改会重新标脏。

        :return: 按页号升序的 `(页号, 页内容)` 列表
        """
        with self._io:
            pages = [
                (pgno, bytes(frame.data)) for pgno, frame in self.pool.items() if frame.dirty
            ]
            for pgno, _ in pages:
                self.pool[pgno].dirty = False
        pages.sort()
        return pages

    def write_pages(self, pages: list[tuple[int, bytes]], *, sync: bool) -> int:
        """把给定页写回数据文件并更新校验表, 不读取缓冲池。

        :param pages: `(页号, 页内容)` 列表
        :param sync: 写完后是否 `fsync` 数据文件与校验表
        :return: 写回的页数
        """
        ordered = dict(sorted(pages))
        with self._io:
            if ordered:
                for run in self._runs(sorted(ordered)):
                    blob = b"".join(ordered[pgno] for pgno in run)
                    self._file.seek(run[0] * self.page_size)
                    self._file.write(blob)
                    for pgno in run:
                        self._write_crc(pgno, ordered[pgno])
            self._file.flush()
            self._crc.flush()
            if sync:
                os.fsync(self._file.fileno())
                os.fsync(self._crc.fileno())
        return len(ordered)

    def _runs(self, dirty: list[int]) -> list[list[int]]:
        runs: list[list[int]] = []
        current: list[int] = []
        for pgno in dirty:
            if current and (
                pgno != current[-1] + 1
                or len(current) * self.page_size + self.page_size > fmt.IO_BATCH_BYTES
            ):
                runs.append(current)
                current = []
            current.append(pgno)
        if current:
            runs.append(current)
        return runs

    def _persist_run(self, run: list[int]) -> None:
        max_lsn = max(self.pool[pgno].page_lsn for pgno in run)
        if self.log.durable_lsn < max_lsn:
            self.log.sync()
        blob = b"".join(bytes(self.pool[pgno].data) for pgno in run)
        self._file.seek(run[0] * self.page_size)
        self._file.write(blob)
        for pgno in run:
            self._write_crc(pgno, bytes(self.pool[pgno].data))
            self.pool[pgno].dirty = False

    def _evict(self) -> None:
        while len(self.pool) > self.max_pages:
            pgno = next(iter(self.pool))
            if self.pool[pgno].dirty:
                self._persist_run([pgno])
            self.pool.popitem(last=False)

    def truncate_pages(self, page_count: int) -> None:
        """把数据文件截到指定页数。

        :param page_count: 保留的页数
        """
        with self._io:
            self._file.truncate(page_count * self.page_size)
            self._crc.truncate(page_count * 4)

    def close(self) -> None:
        """把缓冲的写刷给操作系统并关闭数据文件与校验表。"""
        with self._io:
            self._file.flush()
            self._crc.flush()
            self._file.close()
            self._crc.close()

    @property
    def cached_pages(self) -> int:
        """缓冲池中的页数。"""
        return len(self.pool)

    @property
    def dirty_pages(self) -> int:
        """缓冲池中尚未写回的页数。"""
        return sum(1 for frame in self.pool.values() if frame.dirty)
