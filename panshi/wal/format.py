# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""WAL 段与页存储的磁盘格式: 字段布局、编解码、校验和与尺寸校验。

一页数据文件由定长页组成, 第 0 页是元数据页; WAL 由定长段文件组成, 段内顺序追加记录。
所有整数小端、所有记录按 8 字节对齐, 与主机字节序、`usize` 宽度、OS 页大小都无关 ——
同一份参数下, 任一受支持主机产出的字节流必须逐字节相同。

段头 64 字节::

    0  u32 magic          4  u16 version       6  u16 header_size
    8  u64 segno         16  u64 generation   24  u64 base_lsn
    32 u32 segment_size  36  u32 page_size    40  u8  store_id[16]
    56 u32 crc32c        60  u32 reserved

记录头 32 字节, 载荷紧随其后, 整条记录按 8 字节对齐::

    0  u32 total_len      4  u32 crc32c        8  u64 prev_lsn
    16 u64 batch_start_lsn   24 u8 kind       25 u8 flags
    26 u16 reserved       28 u32 payload_len

页 0 头 64 字节(其余留空)::

    0  u32 magic          4  u16 version       6  u16 reserved
    8  u32 page_size     12  u32 page_count   16  u32 free_head
    20 u32 free_pages    24  u64 generation   32  u64 segment_size
    40 u8  store_id[16]  56  u32 crc32c       60  u32 reserved

checkpoint 记录载荷 12 字节, 是唯一带独立字段的记录类型::

    0  u64 redo_lsn      8  u32 page_count

`redo_lsn` 是重放起点: 数据文件已覆盖该点之前的全部提交。手动 checkpoint 取记录之后,
后台 checkpoint 取开始刷盘时的 WAL 末尾, 因此并发提交的记录虽然位于 checkpoint 记录之前,
仍会从 `redo_lsn` 起重放。

CRC 一律是 CRC-32C(Castagnoli): 初值 `0xFFFFFFFF`、反射、末尾异或 `0xFFFFFFFF`,
标准校验值 `crc32c(b"123456789") == 0xE3069283`。
"""

from dataclasses import dataclass
import struct

from .errors import WalFormatError, WalSizeError

__all__ = [
    "FORMAT_VERSION",
    "SEGMENT_MAGIC",
    "PAGE0_MAGIC",
    "SEGMENT_HEADER_SIZE",
    "RECORD_HEADER_SIZE",
    "PAGE0_HEADER_SIZE",
    "CHECKPOINT_PAYLOAD_SIZE",
    "ALIGNMENT",
    "STORE_ID_SIZE",
    "KIND_COMMIT",
    "KIND_PAGE",
    "KIND_CHECKPOINT",
    "KIND_PAGE_DELTA",
    "DEFAULT_PAGE_SIZE",
    "MIN_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "DEFAULT_SEGMENT_SIZE",
    "MIN_SEGMENT_SIZE",
    "MAX_SEGMENT_SIZE",
    "DEFAULT_POOL_BYTES",
    "DEFAULT_AUTO_CHECKPOINT_BYTES",
    "IO_BATCH_BYTES",
    "SegmentHeader",
    "RecordHeader",
    "Page0Header",
    "align",
    "crc32c",
    "segment_of",
    "segment_base",
    "segment_filename",
    "parse_segment_filename",
    "record_size",
    "max_record_size",
    "validate_page_size",
    "validate_segment_size",
    "validate_store_id",
    "encode_segment_header",
    "decode_segment_header",
    "encode_record",
    "decode_record",
    "encode_page0",
    "decode_page0",
    "encode_checkpoint_payload",
    "decode_checkpoint_payload",
]

FORMAT_VERSION = 3
SEGMENT_MAGIC = 0x57414C31  # "WAL1"
PAGE0_MAGIC = 0x50534731  # "PSG1"

SEGMENT_HEADER_SIZE = 64
RECORD_HEADER_SIZE = 32
PAGE0_HEADER_SIZE = 64
CHECKPOINT_PAYLOAD_SIZE = 12
ALIGNMENT = 8
STORE_ID_SIZE = 16

KIND_COMMIT = 1
KIND_PAGE = 2
KIND_CHECKPOINT = 3
KIND_PAGE_DELTA = 4

DEFAULT_PAGE_SIZE = 4096
MIN_PAGE_SIZE = 512
MAX_PAGE_SIZE = 65536
DEFAULT_SEGMENT_SIZE = 16 * 1024 * 1024
MIN_SEGMENT_SIZE = 1024 * 1024
MAX_SEGMENT_SIZE = 1024 * 1024 * 1024
DEFAULT_POOL_BYTES = 64 * 1024 * 1024
DEFAULT_AUTO_CHECKPOINT_BYTES = 64 * 1024 * 1024
# 刷盘时单次写调用的上限: 连续脏页合并成一段, 超过就拆开, 避免一次长阻塞
IO_BATCH_BYTES = 1024 * 1024

_SEGMENT_SUFFIX = ".wal"


@dataclass(frozen=True)
class SegmentHeader:
    """WAL 段头的解码结果。"""

    segno: int
    generation: int
    base_lsn: int
    segment_size: int
    page_size: int
    store_id: bytes


@dataclass(frozen=True)
class RecordHeader:
    """一条 WAL 记录头的解码结果。"""

    total_len: int
    crc: int
    prev_lsn: int
    batch_start_lsn: int
    kind: int
    payload_len: int


@dataclass(frozen=True)
class Page0Header:
    """数据文件第 0 页(元数据页)的解码结果。"""

    page_size: int
    page_count: int
    free_head: int
    free_pages: int
    generation: int
    segment_size: int
    store_id: bytes


def _make_crc32c_tables() -> tuple[tuple[int, ...], ...]:
    """生成 CRC-32C 查找表(反射多项式 0x82F63B78)

    :return: 256 项查找表
    """
    polynomial = 0x82F63B78
    base = []
    for index in range(256):
        crc = index
        for _ in range(8):
            crc = (crc >> 1) ^ polynomial if crc & 1 else crc >> 1
        base.append(crc)
    tables = [tuple(base)]
    for _ in range(7):
        previous = tables[-1]
        tables.append(tuple((previous[index] >> 8) ^ base[previous[index] & 0xFF] for index in range(256)))
    return tuple(tables)


_CRC32C_TABLES = _make_crc32c_tables()


def crc32c(data: bytes, seed: int = 0) -> int:
    """计算 CRC-32C(Castagnoli), 支持分段累加。

    :param data: 待校验字节
    :param seed: 上一段的返回值; 首段传 0
    :return: 32 位校验值
    """
    crc = seed ^ 0xFFFFFFFF
    t0, t1, t2, t3, t4, t5, t6, t7 = _CRC32C_TABLES
    length = len(data)
    index = 0
    limit = length - 7
    while index < limit:
        crc ^= struct.unpack_from("<I", data, index)[0]
        word = struct.unpack_from("<I", data, index + 4)[0]
        crc = (
            t7[crc & 0xFF]
            ^ t6[(crc >> 8) & 0xFF]
            ^ t5[(crc >> 16) & 0xFF]
            ^ t4[(crc >> 24) & 0xFF]
            ^ t3[word & 0xFF]
            ^ t2[(word >> 8) & 0xFF]
            ^ t1[(word >> 16) & 0xFF]
            ^ t0[(word >> 24) & 0xFF]
        )
        index += 8
    limit = length - 3
    if index < limit:
        crc ^= struct.unpack_from("<I", data, index)[0]
        crc = (
            t3[crc & 0xFF]
            ^ t2[(crc >> 8) & 0xFF]
            ^ t1[(crc >> 16) & 0xFF]
            ^ t0[(crc >> 24) & 0xFF]
        )
        index += 4
    while index < length:
        crc = t0[(crc ^ data[index]) & 0xFF] ^ (crc >> 8)
        index += 1
    return crc ^ 0xFFFFFFFF


def align(value: int, alignment: int = ALIGNMENT) -> int:
    """把长度向上对齐到 `alignment` 的整数倍。

    :param value: 原始长度
    :param alignment: 对齐宽度, 必须是 2 的幂
    :return: 对齐后的长度
    """
    return (value + alignment - 1) // alignment * alignment


def segment_of(lsn: int, segment_size: int) -> int:
    """LSN 落在哪个段。

    :param lsn: 逻辑日志字节偏移
    :param segment_size: 段大小(字节)
    :return: 段号
    """
    return lsn // segment_size


def segment_base(segno: int, segment_size: int) -> int:
    """段的起始 LSN。

    :param segno: 段号
    :param segment_size: 段大小(字节)
    :return: 该段第一条字节的 LSN
    """
    return segno * segment_size


def segment_filename(segno: int) -> str:
    """段文件名: 16 位小写十六进制段号加 `.wal`。

    :param segno: 段号
    :return: 文件名
    """
    return f"{segno:016x}{_SEGMENT_SUFFIX}"


def parse_segment_filename(name: str) -> int | None:
    """解析段文件名, 不是段文件就返回 `None`。

    :param name: 文件名(不含目录)
    :return: 段号, 或 `None`
    """
    if len(name) != 20 or not name.endswith(_SEGMENT_SUFFIX):
        return None
    stem = name[:16]
    if any(ch not in "0123456789abcdef" for ch in stem):
        return None
    return int(stem, 16)


def record_size(page_size: int) -> int:
    """一条整页记录对齐后的字节数。

    :param page_size: 页大小
    :return: 记录头 + 页号/填充 + 整页镜像, 再按 8 字节对齐
    """
    return align(RECORD_HEADER_SIZE + 8 + page_size)


def max_record_size(page_size: int) -> int:
    """单条记录允许的最大字节数。

    :param page_size: 页大小
    :return: 整页记录的大小
    """
    return record_size(page_size)


def validate_page_size(page_size: int) -> None:
    """校验页大小: 512..65536 之间的 2 的幂。

    :param page_size: 页大小
    :raises WalSizeError: 不是 2 的幂或越界
    """
    if page_size & (page_size - 1) or not MIN_PAGE_SIZE <= page_size <= MAX_PAGE_SIZE:
        raise WalSizeError(
            f"page_size 必须是 {MIN_PAGE_SIZE}..{MAX_PAGE_SIZE} 之间的 2 的幂, 收到 {page_size}"
        )


def validate_segment_size(segment_size: int, page_size: int) -> None:
    """校验段大小: 2 的幂、1 MiB..1 GiB、是页大小的整数倍且放得下 4 条整页记录。

    :param segment_size: 段大小
    :param page_size: 页大小
    :raises WalSizeError: 任一条件不满足
    """
    if segment_size & (segment_size - 1) or not MIN_SEGMENT_SIZE <= segment_size <= MAX_SEGMENT_SIZE:
        raise WalSizeError(
            f"segment_size 必须是 {MIN_SEGMENT_SIZE}..{MAX_SEGMENT_SIZE} 之间的 2 的幂, "
            f"收到 {segment_size}"
        )
    if segment_size % page_size:
        raise WalSizeError(f"segment_size {segment_size} 不是 page_size {page_size} 的整数倍")


def validate_store_id(store_id: bytes) -> None:
    """校验库标识: 恰好 16 字节。

    :param store_id: 库标识
    :raises WalSizeError: 长度不是 16
    """
    if len(store_id) != STORE_ID_SIZE:
        raise WalSizeError(f"store_id 必须是 {STORE_ID_SIZE} 字节, 收到 {len(store_id)}")


def encode_segment_header(header: SegmentHeader) -> bytes:
    """编码段头。

    :param header: 段头字段
    :return: 64 字节段头
    """
    validate_page_size(header.page_size)
    validate_segment_size(header.segment_size, header.page_size)
    validate_store_id(header.store_id)
    buf = bytearray(SEGMENT_HEADER_SIZE)
    struct.pack_into(
        "<IHHQQQII",
        buf,
        0,
        SEGMENT_MAGIC,
        FORMAT_VERSION,
        SEGMENT_HEADER_SIZE,
        header.segno,
        header.generation,
        header.base_lsn,
        header.segment_size,
        header.page_size,
    )
    buf[40:56] = header.store_id
    struct.pack_into("<I", buf, 56, crc32c(bytes(buf[:56])))
    return bytes(buf)


def decode_segment_header(data: bytes) -> SegmentHeader:
    """解码并校验段头。

    :param data: 段文件开头至少 64 字节
    :return: 段头字段
    :raises WalFormatError: 长度不足、magic/版本/段长/页大小/CRC 不符
    """
    if len(data) < SEGMENT_HEADER_SIZE:
        raise WalFormatError(f"段头长度不足: {len(data)}")
    magic, version, header_size, segno, generation, base_lsn, segment_size, page_size = (
        struct.unpack_from("<IHHQQQII", data, 0)
    )
    if magic != SEGMENT_MAGIC:
        raise WalFormatError(f"段头 magic 不符: 0x{magic:08X}")
    if version != FORMAT_VERSION:
        raise WalFormatError(f"段格式版本不支持: {version}, 当前 {FORMAT_VERSION}")
    if header_size != SEGMENT_HEADER_SIZE:
        raise WalFormatError(f"段头长度字段不符: {header_size}")
    if base_lsn != segment_base(segno, segment_size):
        raise WalFormatError(f"段头 base_lsn {base_lsn} 与段号 {segno} / 段长 {segment_size} 不符")
    crc = struct.unpack_from("<I", data, 56)[0]
    if crc != crc32c(bytes(data[:56])):
        raise WalFormatError("段头 CRC 不符")
    validate_page_size(page_size)
    validate_segment_size(segment_size, page_size)
    store_id = bytes(data[40:56])
    return SegmentHeader(
        segno=segno,
        generation=generation,
        base_lsn=base_lsn,
        segment_size=segment_size,
        page_size=page_size,
        store_id=store_id,
    )


def encode_record(kind: int, prev_lsn: int, batch_start_lsn: int, payload: bytes) -> bytes:
    """编码一条记录, 并按 8 字节补齐。

    :param kind: 记录类型, 见 `KIND_*`
    :param prev_lsn: 上一条记录的起始 LSN; 日志第一条传 0
    :param batch_start_lsn: 所属批次首条记录的 LSN; 独立记录传自身 LSN
    :param payload: 载荷(不含对齐填充)
    :return: 补齐后的完整记录
    """
    total_len = RECORD_HEADER_SIZE + len(payload)
    buf = bytearray(align(total_len))
    struct.pack_into(
        "<IIQQBBHI",
        buf,
        0,
        total_len,
        0,
        prev_lsn,
        batch_start_lsn,
        kind,
        0,
        0,
        len(payload),
    )
    buf[RECORD_HEADER_SIZE:total_len] = payload
    struct.pack_into("<I", buf, 4, crc32c(bytes(buf[:total_len])))
    return bytes(buf)


def decode_record(data: bytes) -> tuple[RecordHeader, bytes]:
    """解码并校验一条记录(不含对齐填充的部分)。

    :param data: 从记录头开始的字节, 长度至少 `total_len`
    :return: (记录头, 载荷)
    :raises WalFormatError: 长度越界或 CRC 不符
    """
    if len(data) < RECORD_HEADER_SIZE:
        raise WalFormatError(f"记录头长度不足: {len(data)}")
    total_len, crc, prev_lsn, batch_start_lsn, kind, _, _, payload_len = struct.unpack_from(
        "<IIQQBBHI", data, 0
    )
    if total_len < RECORD_HEADER_SIZE or total_len > len(data):
        raise WalFormatError(f"记录长度越界: total_len={total_len}, 可用 {len(data)}")
    if payload_len != total_len - RECORD_HEADER_SIZE:
        raise WalFormatError(f"载荷长度不符: payload_len={payload_len}, total_len={total_len}")
    body = bytearray(data[:total_len])
    struct.pack_into("<I", body, 4, 0)
    if crc != crc32c(bytes(body)):
        raise WalFormatError("记录 CRC 不符")
    return (
        RecordHeader(
            total_len=total_len,
            crc=crc,
            prev_lsn=prev_lsn,
            batch_start_lsn=batch_start_lsn,
            kind=kind,
            payload_len=payload_len,
        ),
        bytes(data[RECORD_HEADER_SIZE:total_len]),
    )


def encode_delta_payload(pgno: int, offset: int, chunk: bytes) -> bytes:
    """编码增量页载荷: 页号 + 起始偏移 + 长度 + 字节区间。

    :param pgno: 页号
    :param offset: 区间在页内的起始偏移
    :param chunk: 变化的字节, 长度必须小于页大小减 4
    :return: 载荷
    :raises WalSizeError: 区间为空或不在页内
    """
    if not chunk or offset < 0 or offset + len(chunk) > MAX_PAGE_SIZE:
        raise WalSizeError(f"增量区间非法: offset={offset}, len={len(chunk)}")
    return pgno.to_bytes(4, "little") + offset.to_bytes(4, "little") + len(chunk).to_bytes(4, "little") + chunk


def decode_delta(payload: bytes, page_size: int) -> tuple[int, int, bytes]:
    """解码并校验增量页载荷。

    :param payload: 记录载荷
    :param page_size: 页大小
    :return: (页号, 起始偏移, 字节区间)
    :raises WalFormatError: 长度、区间或尺寸不符
    """
    if len(payload) < 12:
        raise WalFormatError(f"增量载荷长度不足: {len(payload)}")
    pgno, offset, length = struct.unpack_from("<III", payload, 0)
    if length == 0 or len(payload) != 12 + length:
        raise WalFormatError(f"增量长度不符: length={length}, payload={len(payload)}")
    if offset + length > page_size:
        raise WalFormatError(f"增量区间越界: offset={offset}, length={length}")
    if 12 + length >= 8 + page_size:
        raise WalFormatError("增量载荷不小于整页载荷")
    return pgno, offset, payload[12:]


def encode_checkpoint_payload(redo_lsn: int, page_count: int) -> bytes:
    """编码 checkpoint 载荷。

    :param redo_lsn: 重放起点 LSN
    :param page_count: 该 checkpoint 覆盖到的页数(含页 0)
    :return: 12 字节载荷
    """
    return struct.pack("<QI", redo_lsn, page_count)


def decode_checkpoint_payload(payload: bytes) -> tuple[int, int]:
    """解码 checkpoint 载荷。

    :param payload: 12 字节载荷
    :return: `(redo_lsn, page_count)`
    :raises WalFormatError: 载荷长度不符
    """
    if len(payload) != CHECKPOINT_PAYLOAD_SIZE:
        raise WalFormatError(f"checkpoint 载荷长度 {len(payload)} 不等于 {CHECKPOINT_PAYLOAD_SIZE}")
    return struct.unpack("<QI", payload)


def encode_page0(header: Page0Header) -> bytes:
    """编码数据文件第 0 页的头 64 字节。

    :param header: 元数据字段
    :return: 64 字节头, 其余字节由调用方补零
    """
    validate_page_size(header.page_size)
    validate_segment_size(header.segment_size, header.page_size)
    validate_store_id(header.store_id)
    buf = bytearray(PAGE0_HEADER_SIZE)
    struct.pack_into(
        "<IHHIIIIQQ",
        buf,
        0,
        PAGE0_MAGIC,
        FORMAT_VERSION,
        0,
        header.page_size,
        header.page_count,
        header.free_head,
        header.free_pages,
        header.generation,
        header.segment_size,
    )
    buf[40:56] = header.store_id
    struct.pack_into("<I", buf, 56, crc32c(bytes(buf[:56])))
    return bytes(buf)


def decode_page0(page: bytes) -> Page0Header:
    """解码并校验数据文件第 0 页。

    :param page: 完整页(至少 64 字节)
    :return: 元数据字段
    :raises WalFormatError: magic/版本/CRC 不符
    """
    if len(page) < PAGE0_HEADER_SIZE:
        raise WalFormatError(f"页 0 长度不足: {len(page)}")
    magic, version, _, page_size, page_count, free_head, free_pages, generation, segment_size = (
        struct.unpack_from("<IHHIIIIQQ", page, 0)
    )
    if magic != PAGE0_MAGIC:
        raise WalFormatError(f"页 0 magic 不符: 0x{magic:08X}")
    if version != FORMAT_VERSION:
        raise WalFormatError(f"库格式版本不支持: {version}, 当前 {FORMAT_VERSION}")
    crc = struct.unpack_from("<I", page, 56)[0]
    if crc != crc32c(bytes(page[:56])):
        raise WalFormatError("页 0 CRC 不符")
    validate_page_size(page_size)
    validate_segment_size(segment_size, page_size)
    return Page0Header(
        page_size=page_size,
        page_count=page_count,
        free_head=free_head,
        free_pages=free_pages,
        generation=generation,
        segment_size=segment_size,
        store_id=bytes(page[40:56]),
    )
