# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.format` 的用例: 校验和、编解码、尺寸校验与文件名。

运行: python -m panshi.wal.format_test
"""

from panshi.wal.errors import WalFormatError, WalSizeError
from panshi.wal import format as fmt
import struct

_failures = []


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


def expect_error(name: str, error: type[Exception], func, *args, **kwargs) -> None:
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


STORE_ID = bytes(range(fmt.STORE_ID_SIZE))

# 校验和
check("crc 空串", fmt.crc32c(b"") == 0)
check("crc 标准向量", fmt.crc32c(b"123456789") == 0xE3069283, f"{fmt.crc32c(b'123456789'):08X}")
check("crc 分段累加", fmt.crc32c(b"56789", fmt.crc32c(b"1234")) == fmt.crc32c(b"123456789"))

# 对齐与 LSN 换算
check("align 8", fmt.align(1) == 8 and fmt.align(8) == 8 and fmt.align(9) == 16)
check(
    "段号与基址",
    fmt.segment_of(2 * 1024 * 1024 + 7, 1024 * 1024) == 2
    and fmt.segment_base(2, 1024 * 1024) == 2 * 1024 * 1024,
)

# 文件名
check("文件名格式", fmt.segment_filename(1) == "0000000000000001.wal")
check("文件名解析", fmt.parse_segment_filename("0000000000000001.wal") == 1)
check("非段文件返回 None", fmt.parse_segment_filename("store.data") is None)
check("大写十六进制不认", fmt.parse_segment_filename("000000000000000A.wal") is None)
check("长度不符不认", fmt.parse_segment_filename("00000000000000001.wal") is None)

# 尺寸校验
for size in (4096, 8192, 65536):
    check(f"合法页大小 {size}", fmt.validate_page_size(size) is None)
for size in (0, 256, 1000, 131072, -4096):
    expect_error(f"非法页大小 {size}", WalSizeError, fmt.validate_page_size, size)
check("合法段大小", fmt.validate_segment_size(16 * 1024 * 1024, 4096) is None)
expect_error("段大小非 2 的幂", WalSizeError, fmt.validate_segment_size, 3 << 20, 4096)
expect_error("段大小过小", WalSizeError, fmt.validate_segment_size, 512 * 1024, 4096)
expect_error("段大小非页整数倍", WalSizeError, fmt.validate_segment_size, 1 << 20, 3000)
expect_error("store_id 长度", WalSizeError, fmt.validate_store_id, b"x" * 15)

# 段头
header = fmt.SegmentHeader(
    segno=3,
    generation=1,
    base_lsn=3 * 1024 * 1024,
    segment_size=1024 * 1024,
    page_size=4096,
    store_id=STORE_ID,
)
blob = fmt.encode_segment_header(header)
check("段头长度", len(blob) == fmt.SEGMENT_HEADER_SIZE)
check("段头往返", fmt.decode_segment_header(blob) == header)
corrupt = bytearray(blob)
corrupt[20] ^= 0xFF
expect_error("段头 CRC 检出", WalFormatError, fmt.decode_segment_header, bytes(corrupt))
corrupt = bytearray(blob)
corrupt[0] ^= 0xFF
expect_error("段头 magic 检出", WalFormatError, fmt.decode_segment_header, bytes(corrupt))
expect_error("段头长度不足", WalFormatError, fmt.decode_segment_header, blob[:10])

# 记录
payload = b"\x01\x02\x03"
record = fmt.encode_record(fmt.KIND_PAGE, 4096, 4096, payload)
check("记录按 8 字节对齐", len(record) % 8 == 0 and len(record) == fmt.align(32 + len(payload)))
decoded, body = fmt.decode_record(record)
check(
    "记录往返",
    body == payload
    and decoded.prev_lsn == 4096
    and decoded.batch_start_lsn == 4096
    and decoded.kind == fmt.KIND_PAGE
    and decoded.payload_len == len(payload),
)
corrupt = bytearray(record)
corrupt[fmt.RECORD_HEADER_SIZE] ^= 0xFF
expect_error("记录 CRC 检出", WalFormatError, fmt.decode_record, bytes(corrupt))
expect_error("记录头长度不足", WalFormatError, fmt.decode_record, record[:16])
check(
    "整页记录尺寸",
    fmt.record_size(4096) == fmt.align(32 + 8 + 4096)
    and fmt.max_record_size(4096) == fmt.record_size(4096),
)

# 页 0
page0 = fmt.Page0Header(
    page_size=4096,
    page_count=7,
    free_head=3,
    free_pages=2,
    generation=1,
    segment_size=16 * 1024 * 1024,
    store_id=STORE_ID,
)
head = fmt.encode_page0(page0)
check("页 0 头长度", len(head) == fmt.PAGE0_HEADER_SIZE)
check("页 0 往返", fmt.decode_page0(head) == page0)
corrupt = bytearray(head)
corrupt[12] ^= 0x01
expect_error("页 0 CRC 检出", WalFormatError, fmt.decode_page0, bytes(corrupt))
expect_error("页 0 长度不足", WalFormatError, fmt.decode_page0, head[:10])

# ---- 解码失败的分支: 改字段后重新封 CRC, 让校验走到对应的 if ----------


def reseal_segment(buf: bytearray) -> bytes:
    """重算段头 CRC

    :param buf: 段头字节
    :return: 重新封好的段头
    """
    struct.pack_into("<I", buf, 56, fmt.crc32c(bytes(buf[:56])))
    return bytes(buf)


def reseal_record(buf: bytearray, total: int) -> bytes:
    """重算记录 CRC

    :param buf: 记录字节
    :param total: 记录总长
    :return: 重新封好的记录
    """
    struct.pack_into("<I", buf, 4, 0)
    struct.pack_into("<I", buf, 4, fmt.crc32c(bytes(buf[:total])))
    return bytes(buf)


blob = bytearray(fmt.encode_segment_header(header))
struct.pack_into("<H", blob, 4, fmt.FORMAT_VERSION + 1)
expect_error("段头版本不符", WalFormatError, fmt.decode_segment_header, reseal_segment(blob))

blob = bytearray(fmt.encode_segment_header(header))
struct.pack_into("<H", blob, 6, 32)
expect_error("段头长度字段不符", WalFormatError, fmt.decode_segment_header, reseal_segment(blob))

blob = bytearray(fmt.encode_segment_header(header))
struct.pack_into("<Q", blob, 24, 1)
expect_error("段头 base_lsn 不符", WalFormatError, fmt.decode_segment_header, reseal_segment(blob))

page = bytearray(fmt.encode_page0(page0))
struct.pack_into("<I", page, 0, 0xDEADBEEF)
expect_error("页 0 magic 不符", WalFormatError, fmt.decode_page0, reseal_segment(page))

page = bytearray(fmt.encode_page0(page0))
struct.pack_into("<H", page, 4, fmt.FORMAT_VERSION + 1)
struct.pack_into("<I", page, 56, fmt.crc32c(bytes(page[:56])))
expect_error("页 0 版本不符", WalFormatError, fmt.decode_page0, bytes(page))

redo, count = fmt.decode_checkpoint_payload(fmt.encode_checkpoint_payload(1234, 7))
check("checkpoint 载荷往返", redo == 1234 and count == 7)
expect_error("checkpoint 载荷长度不足", WalFormatError, fmt.decode_checkpoint_payload, b"short")

delta = fmt.encode_delta_payload(3, 10, b"abcd")
pgno, offset, chunk = fmt.decode_delta(delta, 512)
check("增量往返", pgno == 3 and offset == 10 and chunk == b"abcd")
expect_error("增量载荷长度不足", WalFormatError, fmt.decode_delta, b"short", 512)
bad = bytearray(delta)
struct.pack_into("<I", bad, 8, 3)
expect_error("增量长度不符", WalFormatError, fmt.decode_delta, bytes(bad), 512)
bad = bytearray(delta)
struct.pack_into("<I", bad, 4, 510)
expect_error("增量区间越界", WalFormatError, fmt.decode_delta, bytes(bad), 512)
expect_error("增量不小于整页", WalFormatError, fmt.decode_delta, fmt.encode_delta_payload(1, 0, bytes(510)), 512)
expect_error("增量区间为空", WalSizeError, fmt.encode_delta_payload, 1, 0, b"")
expect_error("增量偏移越界", WalSizeError, fmt.encode_delta_payload, 1, fmt.MAX_PAGE_SIZE, b"x")

record = fmt.encode_record(fmt.KIND_PAGE, 0, 0, b"\x01\x02\x03")
expect_error("记录长度越界", WalFormatError, fmt.decode_record, record[: fmt.RECORD_HEADER_SIZE])

raw = bytearray(record)
struct.pack_into("<I", raw, 28, 0)
expect_error(
    "记录载荷长度不符",
    WalFormatError,
    fmt.decode_record,
    reseal_record(raw, fmt.RECORD_HEADER_SIZE + 3),
)

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
