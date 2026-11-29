# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""只读扫描 WAL 段: 校验段头与记录、聚合成已提交批次、定位撕裂尾部。

扫描结果同时给出物理视图(`records`, 含未提交记录)与逻辑视图(`batches`, 只含已提交批次),
供打开恢复与诊断使用。扫描停在第一条无效记录处, 之后的字节视为撕裂尾部。
"""

from dataclasses import dataclass
import os
from pathlib import Path
import struct

from .errors import WalCorruptError, WalFormatError, WalPurgedError
from . import format as fmt

__all__ = ["WalRecord", "WalBatch", "WalScan", "WalReader"]


@dataclass(frozen=True)
class WalRecord:
    """一条通过校验的 WAL 记录。

    :ivar lsn: 记录起始 LSN
    :ivar kind: 记录类型
    :ivar payload: 载荷
    :ivar prev_lsn: 上一条记录的起始 LSN
    :ivar batch_start_lsn: 所属批次的起始 LSN
    :ivar end_lsn: 记录末尾的对齐位置, 也是下一条记录的起始 LSN
    """

    lsn: int
    kind: int
    payload: bytes
    prev_lsn: int
    batch_start_lsn: int
    end_lsn: int

    @property
    def total_len(self) -> int:
        """含填充的记录字节数。"""
        return self.end_lsn - self.lsn


@dataclass(frozen=True)
class WalBatch:
    """一个已提交批次: 若干页记录加一条提交记录。

    :ivar start_lsn: 批次首条记录的 LSN
    :ivar commit_lsn: 提交记录的 LSN
    :ivar page_count: 提交时数据文件的页数
    :ivar records: 批次内的页记录, 按写入顺序
    :ivar end_lsn: 提交记录的末尾 LSN
    """

    start_lsn: int
    commit_lsn: int
    page_count: int
    records: tuple[WalRecord, ...]
    end_lsn: int


@dataclass(frozen=True)
class WalScan:
    """一次完整扫描的结果。

    :ivar batches: 已提交批次, 按提交顺序
    :ivar checkpoints: checkpoint 记录, 按写入顺序
    :ivar records: 所有有效记录(含未提交), 按写入顺序
    :ivar end_lsn: 最后一条有效记录的末尾 LSN
    :ivar torn_at: 第一条无效记录的 LSN; 无撕裂为 `None`
    :ivar reason: 停止扫描的原因; 正常结束为空串
    :ivar oldest_lsn: 最旧段的起始 LSN
    """

    batches: tuple[WalBatch, ...]
    checkpoints: tuple[WalRecord, ...]
    records: tuple[WalRecord, ...]
    end_lsn: int
    torn_at: int | None
    reason: str
    oldest_lsn: int

    @property
    def last_checkpoint(self) -> WalRecord | None:
        """最后一条 checkpoint 记录。"""
        return self.checkpoints[-1] if self.checkpoints else None

    @property
    def last_record_lsn(self) -> int:
        """最后一条有效记录的起始 LSN; 空日志为 0。"""
        return self.records[-1].lsn if self.records else 0


class WalReader:
    """扫描一个 WAL 目录下的所有段。

    :param root: WAL 段目录; 不存在时扫描结果为空
    :param page_size: 期望的页大小
    :param segment_size: 期望的段大小
    :param store_id: 期望的库标识
    :raises WalFormatError: 段头记录的页大小/段大小/库标识/版本与期望不符
    :raises WalCorruptError: 段号不连续
    """

    def __init__(
        self,
        root: Path | str,
        *,
        page_size: int,
        segment_size: int,
        store_id: bytes,
    ) -> None:
        fmt.validate_page_size(page_size)
        fmt.validate_segment_size(segment_size, page_size)
        fmt.validate_store_id(store_id)
        self.root = Path(root)
        self.page_size = page_size
        self.segment_size = segment_size
        self.store_id = bytes(store_id)

    def scan(self, from_lsn: int = 0) -> WalScan:
        """从最旧段开始扫描。

        :param from_lsn: 只保留起始 LSN 不小于该值的批次与记录; 0 表示全部
        :return: 扫描结果
        :raises WalPurgedError: `from_lsn` 早于最旧段
        :raises WalFormatError: 段身份与当前配置不符
        :raises WalCorruptError: 段号不连续, 或提交记录找不到对应的数据记录
        """
        segments = self._segment_numbers()
        if not segments:
            return WalScan((), (), (), 0, None, "", 0)
        oldest_lsn = fmt.segment_base(segments[0], self.segment_size)
        if from_lsn and from_lsn < oldest_lsn:
            raise WalPurgedError(f"LSN {from_lsn} 早于最旧段起点 {oldest_lsn}")
        for previous, following in zip(segments, segments[1:]):
            if following != previous + 1:
                raise WalCorruptError(f"WAL 段号不连续: {previous} 之后是 {following}")

        records: list[WalRecord] = []
        checkpoints: list[WalRecord] = []
        batches: list[WalBatch] = []
        expected_prev: int | None = None
        last_end = oldest_lsn + fmt.SEGMENT_HEADER_SIZE
        torn_at: int | None = None
        reason = ""

        for index, segno in enumerate(segments):
            seg_base = fmt.segment_base(segno, self.segment_size)
            path = self.root / fmt.segment_filename(segno)
            size = os.path.getsize(path)
            if size < fmt.SEGMENT_HEADER_SIZE:
                torn_at, reason = seg_base, "段头不完整"
                break

            with open(path, "rb") as handle:
                head = handle.read(fmt.SEGMENT_HEADER_SIZE)
                self._check_identity(head, segno)
                offset = fmt.SEGMENT_HEADER_SIZE
                count_before = len(records)
                while offset + fmt.RECORD_HEADER_SIZE <= size:
                    handle.seek(offset)
                    raw = handle.read(fmt.RECORD_HEADER_SIZE)
                    if len(raw) < fmt.RECORD_HEADER_SIZE:
                        break
                    total_len = struct.unpack_from("<I", raw, 0)[0]
                    if total_len == 0:
                        offset = self.segment_size
                        break
                    limit = fmt.RECORD_HEADER_SIZE + 8 + self.page_size
                    if total_len < fmt.RECORD_HEADER_SIZE or total_len > limit:
                        torn_at, reason = seg_base + offset, f"记录长度越界: {total_len}"
                        break
                    if offset + total_len > self.segment_size:
                        torn_at, reason = seg_base + offset, "记录跨段"
                        break
                    if offset + total_len > size:
                        torn_at, reason = seg_base + offset, "记录未写完整"
                        break
                    body = handle.read(total_len - fmt.RECORD_HEADER_SIZE)
                    if len(body) != total_len - fmt.RECORD_HEADER_SIZE:
                        torn_at, reason = seg_base + offset, "载荷未写完整"
                        break
                    try:
                        header, payload = fmt.decode_record(raw + body)
                    except WalFormatError as exc:
                        torn_at, reason = seg_base + offset, str(exc)
                        break
                    if not self._kind_ok(header):
                        torn_at, reason = seg_base + offset, f"记录类型 {header.kind} 与载荷长度不符"
                        break
                    lsn = seg_base + offset
                    if header.batch_start_lsn > lsn:
                        torn_at, reason = seg_base + offset, "批次起点晚于记录"
                        break
                    if header.kind == fmt.KIND_CHECKPOINT and header.batch_start_lsn != 0:
                        torn_at, reason = seg_base + offset, "checkpoint 不是独立记录"
                        break
                    if expected_prev is not None and header.prev_lsn != expected_prev:
                        torn_at, reason = (
                            seg_base + offset,
                            f"记录链断裂: prev_lsn={header.prev_lsn}, 期望 {expected_prev}",
                        )
                        break
                    record = WalRecord(
                        lsn=lsn,
                        kind=header.kind,
                        payload=payload,
                        prev_lsn=header.prev_lsn,
                        batch_start_lsn=header.batch_start_lsn,
                        end_lsn=lsn + fmt.align(header.total_len),
                    )
                    records.append(record)
                    expected_prev = lsn
                    last_end = record.end_lsn
                    offset += fmt.align(header.total_len)
                if torn_at is not None:
                    break
                if len(records) == count_before and index != len(segments) - 1:
                    torn_at, reason = seg_base, "空段之后还有段"
                    break
        if torn_at is None and records:
            last_end = records[-1].end_lsn

        batches, checkpoints = self._aggregate(records)
        if from_lsn:
            batches = [batch for batch in batches if batch.start_lsn >= from_lsn]
            checkpoints = [item for item in checkpoints if item.lsn >= from_lsn]
            records = [item for item in records if item.lsn >= from_lsn]
        return WalScan(
            batches=tuple(batches),
            checkpoints=tuple(checkpoints),
            records=tuple(records),
            end_lsn=last_end,
            torn_at=torn_at,
            reason=reason,
            oldest_lsn=oldest_lsn,
        )

    # ---- 内部 -----------------------------------------------------------

    def _segment_numbers(self) -> list[int]:
        if not self.root.exists():
            return []
        numbers = []
        for entry in os.scandir(self.root):
            if not entry.is_file():
                continue
            segno = fmt.parse_segment_filename(entry.name)
            if segno is not None:
                numbers.append(segno)
        numbers.sort()
        return numbers

    def _check_identity(self, head: bytes, segno: int) -> None:
        if len(head) < fmt.SEGMENT_HEADER_SIZE:
            raise WalCorruptError(f"段 {segno} 段头不完整")
        magic, version = struct.unpack_from("<IH", head, 0)
        if magic != fmt.SEGMENT_MAGIC:
            raise WalFormatError(f"段 {segno} 的 magic 不符: 0x{magic:08X}")
        if version != fmt.FORMAT_VERSION:
            raise WalFormatError(f"段 {segno} 的格式版本 {version} 不支持, 当前 {fmt.FORMAT_VERSION}")
        header_segno = struct.unpack_from("<Q", head, 8)[0]
        if header_segno != segno:
            raise WalCorruptError(f"段文件名 {segno} 与段头段号 {header_segno} 不符")
        segment_size, page_size = struct.unpack_from("<II", head, 32)
        store_id = bytes(head[40:56])
        if page_size != self.page_size:
            raise WalFormatError(
                f"page_size 不一致: 段 {segno} 是 {page_size}, 当前配置 {self.page_size}"
            )
        if segment_size != self.segment_size:
            raise WalFormatError(
                f"segment_size 不一致: 段 {segno} 是 {segment_size}, 当前配置 {self.segment_size}"
            )
        if store_id != self.store_id:
            raise WalFormatError(f"store_id 不一致: 段 {segno} 不属于当前库")
        fmt.decode_segment_header(head)

    def _kind_ok(self, header: fmt.RecordHeader) -> bool:
        if header.kind == fmt.KIND_PAGE:
            return header.payload_len == 8 + self.page_size
        if header.kind == fmt.KIND_COMMIT:
            return header.payload_len == 4
        if header.kind == fmt.KIND_CHECKPOINT:
            return header.payload_len == 4
        return False

    def _aggregate(
        self, records: list[WalRecord]
    ) -> tuple[list[WalBatch], list[WalRecord]]:
        batches: list[WalBatch] = []
        checkpoints: list[WalRecord] = []
        pending_start: int | None = None
        pending: list[WalRecord] = []
        for record in records:
            if record.kind == fmt.KIND_CHECKPOINT:
                pending_start, pending = None, []
                checkpoints.append(record)
            elif record.kind == fmt.KIND_PAGE:
                if pending_start != record.batch_start_lsn:
                    pending_start, pending = record.batch_start_lsn, []
                pending.append(record)
            else:
                if pending_start != record.batch_start_lsn:
                    raise WalCorruptError(
                        f"提交记录 LSN {record.lsn} 找不到对应的数据记录(批次起点 "
                        f"{record.batch_start_lsn})"
                    )
                page_count = int.from_bytes(record.payload, "little")
                batches.append(
                    WalBatch(
                        start_lsn=record.batch_start_lsn,
                        commit_lsn=record.lsn,
                        page_count=page_count,
                        records=tuple(pending),
                        end_lsn=record.end_lsn,
                    )
                )
                pending_start, pending = None, []
        return batches, checkpoints
