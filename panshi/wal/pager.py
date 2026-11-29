# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""数据文件与缓冲池: 定长页读写、LRU 缓存、脏页写回与写前规则。

写前规则: 一页只有在日志里覆盖它的记录已 `fsync`(`durable_lsn >= page_lsn`)之后,
才允许写进数据文件。刷盘时把连续脏页合并成一次写, 单次不超过 `IO_BATCH_BYTES`。
"""

from collections import OrderedDict
from pathlib import Path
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

    def __init__(self, path: Path | str, *, page_size: int, pool_bytes: int, log: WalLog) -> None:
        if pool_bytes <= 0:
            raise ValueError(f"pool_bytes 必须为正, 收到 {pool_bytes}")
        self.path = Path(path)
        self.page_size = page_size
        self.log = log
        self.max_pages = max(64, pool_bytes // page_size)
        self.pool: OrderedDict[int, _Frame] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self._file = open(self.path, "r+b")

    # ---- 读 -------------------------------------------------------------

    def read(self, pgno: int) -> bytes:
        """读一页; 命中缓冲池直接返回副本。

        :param pgno: 页号
        :return: 页内容
        :raises WalCorruptError: 页超出数据文件长度
        """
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
        return data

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
        self.pool.pop(pgno, None)
        self._file.seek(pgno * self.page_size)
        self._file.write(data)

    def flush(self, sync: bool = False) -> int:
        """把脏页按页号顺序写回数据文件, 连续页合并成一次写。

        :param sync: 写完后是否 `fsync` 数据文件(checkpoint 用)
        :return: 写回的页数
        """
        dirty = sorted(pgno for pgno, frame in self.pool.items() if frame.dirty)
        if not dirty:
            if sync:
                self._file.flush()
                os.fsync(self._file.fileno())
            return 0
        runs = self._runs(dirty)
        for run in runs:
            self._persist_run(run)
        self._file.flush()
        if sync:
            os.fsync(self._file.fileno())
        return len(dirty)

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
        self._file.truncate(page_count * self.page_size)

    def close(self) -> None:
        """把缓冲的写刷给操作系统并关闭文件。"""
        self._file.flush()
        self._file.close()

    @property
    def cached_pages(self) -> int:
        """缓冲池中的页数。"""
        return len(self.pool)

    @property
    def dirty_pages(self) -> int:
        """缓冲池中尚未写回的页数。"""
        return sum(1 for frame in self.pool.values() if frame.dirty)
