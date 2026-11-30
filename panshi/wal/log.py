# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""WAL 段文件管理: 追加记录、轮转段、fsync、整段回收、崩溃后复位写指针。

本模块只管"字节往哪写", 不理解页与事务; 提交批次的语义在 `store`, 扫描语义在 `reader`。
单写者: 同一目录只允许一个 `WalLog` 实例写入, 不做跨进程锁。
"""

from pathlib import Path
import os
from typing import BinaryIO

from .errors import WalCorruptError, WalSizeError, WalStateError
from . import format as fmt

__all__ = ["WalLog"]

_PAGE_FILLER = bytes(1024 * 1024)


class WalLog:
    """单个目录下的 WAL 段集合, 顺序追加、按段轮转。

    :param root: WAL 段目录
    :param page_size: 页大小, 与库配置一致
    :param segment_size: 段大小, 必须是页大小的整数倍
    :param store_id: 库标识, 写进每个段头
    :param generation: 库代数, 写进每个段头
    :raises WalSizeError: 页大小/段大小/store_id 非法
    :raises WalCorruptError: 现存段头长度不足
    """

    def __init__(
        self,
        root: Path | str,
        *,
        page_size: int,
        segment_size: int,
        store_id: bytes,
        generation: int = 1,
    ) -> None:
        fmt.validate_page_size(page_size)
        fmt.validate_segment_size(segment_size, page_size)
        fmt.validate_store_id(store_id)
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.page_size = page_size
        self.segment_size = segment_size
        self.store_id = bytes(store_id)
        self.generation = generation

        self._file: BinaryIO | None = None
        self._segno = 0
        self._offset = fmt.SEGMENT_HEADER_SIZE
        self._next_lsn = fmt.SEGMENT_HEADER_SIZE
        self._durable_lsn = fmt.SEGMENT_HEADER_SIZE
        self._oldest_segno = 0

        segments = self._segment_numbers()
        if not segments:
            self._create_segment(0)
            self._open_segment(0)
        else:
            self._oldest_segno = segments[0]
            self._open_segment(segments[-1])
            size = os.path.getsize(self._segment_path(self._segno))
            if size < fmt.SEGMENT_HEADER_SIZE:
                raise WalCorruptError(f"段文件 {self._segment_path(self._segno)} 缺少段头")
            self._offset = size
            self._next_lsn = self._segno * self.segment_size + size
            self._durable_lsn = self._next_lsn

    # ---- 只读属性 -------------------------------------------------------

    @property
    def next_lsn(self) -> int:
        """下一条记录的起始 LSN。"""
        return self._next_lsn

    @property
    def durable_lsn(self) -> int:
        """已 `fsync` 落盘的末尾 LSN。"""
        return self._durable_lsn

    @property
    def oldest_lsn(self) -> int:
        """现存最旧段的起始 LSN。"""
        return self._oldest_segno * self.segment_size

    @property
    def segment_count(self) -> int:
        """现存段文件数量。"""
        return len(self._segment_numbers())

    @property
    def size_bytes(self) -> int:
        """现存段文件总字节数。"""
        return sum(os.path.getsize(self._segment_path(n)) for n in self._segment_numbers())

    # ---- 追加与持久化 ---------------------------------------------------

    def append(self, kind: int, prev_lsn: int, batch_start_lsn: int, payload: bytes) -> int:
        """追加一条记录(只写进文件缓冲, 未 fsync)。

        :param kind: 记录类型
        :param prev_lsn: 上一条记录的起始 LSN
        :param batch_start_lsn: 所属批次的起始 LSN
        :param payload: 载荷
        :return: 本条记录的起始 LSN
        :raises WalSizeError: 单条记录放不进一个段
        """
        record = fmt.encode_record(kind, prev_lsn, batch_start_lsn, payload)
        if len(record) > self.segment_size - fmt.SEGMENT_HEADER_SIZE:
            raise WalSizeError(
                f"记录 {len(record)} 字节放不进段 {self.segment_size}, "
                f"上限 {self.segment_size - fmt.SEGMENT_HEADER_SIZE}"
            )
        if self._offset + len(record) > self.segment_size:
            self._pad_to_segment_end()
            self._rotate()
        lsn = self._segno * self.segment_size + self._offset
        handle = self._handle()
        handle.seek(self._offset)
        handle.write(record)
        self._offset += len(record)
        self._next_lsn = self._segno * self.segment_size + self._offset
        return lsn

    def flush(self) -> None:
        """把用户态缓冲交给操作系统(不做 fsync)。"""
        self._handle().flush()

    def fileno(self) -> int:
        """当前段的文件描述符, 供并发提交在锁外 `fsync`。

        :return: 文件描述符
        :raises WalStateError: 段文件尚未打开
        """
        return self._handle().fileno()

    def sync(self) -> None:
        """`fsync` 当前段, 并把 `durable_lsn` 推进到调用时的 `next_lsn`。

        `fsync` 期间可能有并发追加, 因此先记下目标 LSN, 成功后再推进; 不能直接按
        调用返回时的 `next_lsn` 记账, 否则会把尚未落盘的尾部算成已持久。
        """
        handle = self._handle()
        handle.flush()
        target = self._next_lsn
        os.fsync(handle.fileno())
        self.mark_durable(target)

    def mark_durable(self, lsn: int) -> None:
        """把持久点推进到 `lsn`, 不倒退。

        :param lsn: 已 `fsync` 覆盖到的末尾 LSN
        """
        if lsn > self._durable_lsn:
            self._durable_lsn = lsn

    def recycle(self, keep_segno: int, limit: int | None = None) -> int:
        """删除段号小于 `keep_segno` 的整段。

        :param keep_segno: 保留的起始段号
        :param limit: 单次最多删除的段数; `None` 表示不限制
        :return: 删除的段数
        :raises WalStateError: 试图删除当前写入段
        """
        if keep_segno > self._segno:
            raise WalStateError(f"keep_segno {keep_segno} 超过当前段 {self._segno}")
        removed = 0
        for segno in self._segment_numbers():
            if segno >= keep_segno:
                break
            if limit is not None and removed >= limit:
                break
            os.unlink(self._segment_path(segno))
            removed += 1
        segments = self._segment_numbers()
        self._oldest_segno = segments[0] if segments else self._segno
        return removed

    def resume(self, end_lsn: int) -> None:
        """把写指针复位到 `end_lsn`, 截掉撕裂尾部并删除其后的多余段。

        :param end_lsn: 最后一条有效记录的末尾 LSN; 0 表示空日志
        """
        if end_lsn <= 0:
            end_lsn = fmt.SEGMENT_HEADER_SIZE
        segno = fmt.segment_of(end_lsn, self.segment_size)
        offset = end_lsn % self.segment_size
        if offset < fmt.SEGMENT_HEADER_SIZE:
            offset = fmt.SEGMENT_HEADER_SIZE
            end_lsn = segno * self.segment_size + offset

        if self._file is not None:
            self._file.close()
            self._file = None
        for extra in self._segment_numbers():
            if extra > segno:
                os.unlink(self._segment_path(extra))
        if not self._segment_path(segno).exists():
            self._create_segment(segno)
        self._open_segment(segno)
        handle = self._handle()
        handle.truncate(offset)
        handle.seek(offset)
        self._offset = offset
        self._next_lsn = end_lsn
        self._durable_lsn = end_lsn
        segments = self._segment_numbers()
        self._oldest_segno = segments[0] if segments else segno

    def close(self) -> None:
        """关闭当前段; 不隐式 fsync, 需要持久化的调用方先 `sync()`。"""
        if self._file is not None:
            self._file.flush()
            self._file.close()
            self._file = None

    def __enter__(self) -> "WalLog":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ---- 内部 -----------------------------------------------------------

    def _segment_path(self, segno: int) -> Path:
        return self.root / fmt.segment_filename(segno)

    def _handle(self) -> BinaryIO:
        """当前段文件句柄。

        :return: 已打开的段文件
        :raises WalStateError: 段文件尚未打开
        """
        if self._file is None:
            raise WalStateError("WAL 段未打开")
        return self._file

    def _segment_numbers(self) -> list[int]:
        numbers = []
        for entry in os.scandir(self.root):
            if not entry.is_file():
                continue
            segno = fmt.parse_segment_filename(entry.name)
            if segno is not None:
                numbers.append(segno)
        numbers.sort()
        return numbers

    def _create_segment(self, segno: int) -> None:
        path = self._segment_path(segno)
        header = fmt.encode_segment_header(
            fmt.SegmentHeader(
                segno=segno,
                generation=self.generation,
                base_lsn=fmt.segment_base(segno, self.segment_size),
                segment_size=self.segment_size,
                page_size=self.page_size,
                store_id=self.store_id,
            )
        )
        with open(path, "xb") as handle:
            handle.write(header)
            handle.flush()
            os.fsync(handle.fileno())
        self._fsync_dir()

    def _open_segment(self, segno: int) -> None:
        if self._file is not None:
            self._file.close()
        self._file = open(self._segment_path(segno), "r+b")
        self._segno = segno

    def _pad_to_segment_end(self) -> None:
        remaining = self.segment_size - self._offset
        if remaining <= 0:
            return
        handle = self._handle()
        handle.seek(self._offset)
        while remaining:
            chunk = min(remaining, len(_PAGE_FILLER))
            handle.write(_PAGE_FILLER[:chunk])
            remaining -= chunk
        self._offset = self.segment_size

    def _rotate(self) -> None:
        handle = self._handle()
        handle.flush()
        os.fsync(handle.fileno())
        next_segno = self._segno + 1
        self._create_segment(next_segno)
        self._open_segment(next_segno)
        self._offset = fmt.SEGMENT_HEADER_SIZE
        self._next_lsn = next_segno * self.segment_size + fmt.SEGMENT_HEADER_SIZE

    def _fsync_dir(self) -> None:
        if os.name != "posix":
            return
        fd = os.open(self.root, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
