# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.reader` 的用例: 批次聚合、撕裂定位、身份校验与回收后读取。

运行: python -m panshi.wal.reader_test
"""

import os
from pathlib import Path
import shutil

from panshi.wal.errors import WalCorruptError, WalFormatError, WalPurgedError
from panshi.wal import format as fmt
from panshi.wal.log import WalLog
from panshi.wal.reader import WalReader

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


def open_log(root: Path) -> WalLog:
    """按测试口径打开日志

    :param root: 段目录
    :return: 日志实例
    """
    return WalLog(root, page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)


def reader(root: Path, **overrides) -> WalReader:
    """按测试口径创建扫描器

    :param root: 段目录
    :param overrides: 覆盖默认的 page_size / segment_size / store_id
    :return: 扫描器
    """
    options = {
        "page_size": PAGE_SIZE,
        "segment_size": SEGMENT_SIZE,
        "store_id": STORE_ID,
    }
    options.update(overrides)
    return WalReader(root, **options)


def page_payload(pgno: int, fill: int) -> bytes:
    """构造整页载荷

    :param pgno: 页号
    :param fill: 页内填充字节
    :return: 页号 + 4 字节填充 + 整页镜像
    """
    return pgno.to_bytes(4, "little") + b"\x00" * 4 + bytes([fill]) * PAGE_SIZE


def write_batch(log: WalLog, pages: dict[int, int], page_count: int) -> tuple[int, int]:
    """写一个完整批次(按页号升序), 返回 (批次起点, 提交 LSN)

    :param log: 日志实例
    :param pages: 页号到填充字节的映射
    :param page_count: 提交时的页数
    :return: (批次起点 LSN, 提交记录 LSN)
    """
    start = log.next_lsn
    prev = _last_lsn(log)
    for pgno in sorted(pages):
        prev = log.append(fmt.KIND_PAGE, prev, start, page_payload(pgno, pages[pgno]))
    commit = log.append(fmt.KIND_COMMIT, prev, start, page_count.to_bytes(4, "little"))
    return start, commit


def _last_lsn(log: WalLog) -> int:
    """读回日志最后一条记录的起始 LSN, 供测试拼接记录链

    :param log: 日志实例
    :return: LSN; 空日志为 0
    """
    log.flush()
    scan = reader(log.root).scan()
    return scan.last_record_lsn


# 空目录
root = workspace("reader-empty")
scan = reader(root).scan()
check("空目录无记录", not scan.records and not scan.batches)
check("空目录 end_lsn", scan.end_lsn == 0)

# 只有段头的空日志
root = workspace("reader-header")
log = open_log(root)
log.close()
scan = reader(root).scan()
check("空日志 end_lsn", scan.end_lsn == fmt.SEGMENT_HEADER_SIZE)
check("空日志无批次", not scan.batches)

# 单批
root = workspace("reader-batch")
log = open_log(root)
start, commit = write_batch(log, {1: 0x11, 2: 0x22}, page_count=3)
log.sync()
scan = reader(root).scan()
check("单批数量", len(scan.batches) == 1)
batch = scan.batches[0]
check(
    "批次字段",
    batch.start_lsn == start
    and batch.commit_lsn == commit
    and batch.page_count == 3
    and [int.from_bytes(r.payload[:4], "little") for r in batch.records] == [1, 2],
)
check("批次结束 LSN", scan.end_lsn == batch.end_lsn)
check("物理记录数", len(scan.records) == 3)

# 未提交尾部
root = workspace("reader-uncommitted")
log = open_log(root)
log.append(fmt.KIND_PAGE, 0, log.next_lsn, page_payload(1, 0x33))
log.sync()
scan = reader(root).scan()
check("未提交不进批次", not scan.batches)
check("未提交仍在物理视图", len(scan.records) == 1)
check("未提交不影响 end_lsn", scan.end_lsn == scan.records[0].end_lsn)

# 两批 + checkpoint
root = workspace("reader-checkpoint")
log = open_log(root)
write_batch(log, {1: 0x11}, 2)
checkpoint_lsn = log.next_lsn
log.append(
    fmt.KIND_CHECKPOINT,
    _last_lsn(log),
    0,
    fmt.encode_checkpoint_payload(0, 2),
)
write_batch(log, {1: 0x44}, 2)
log.sync()
scan = reader(root).scan()
check("checkpoint 计数", len(scan.checkpoints) == 1 and scan.checkpoints[0].lsn == checkpoint_lsn)
check("checkpoint 后仍有批次", len(scan.batches) == 2)
check("最后 checkpoint", scan.last_checkpoint is not None and scan.last_checkpoint.lsn == checkpoint_lsn)

# 撕裂尾部
root = workspace("reader-torn")
log = open_log(root)
start, commit = write_batch(log, {1: 0x11}, 2)
log.sync()
log.close()
path = root / fmt.segment_filename(0)
os.truncate(path, path.stat().st_size - 5)
scan = reader(root).scan()
check("撕裂定位", scan.torn_at == commit, f"torn_at={scan.torn_at}, commit={commit}")
check("撕裂前的批次保留", not scan.batches)
check("撕裂前 end_lsn", scan.end_lsn == scan.records[-1].end_lsn)

# 坏 CRC
root = workspace("reader-crc")
log = open_log(root)
write_batch(log, {1: 0x11}, 2)
log.sync()
log.close()
path = root / fmt.segment_filename(0)
raw = bytearray(path.read_bytes())
raw[fmt.SEGMENT_HEADER_SIZE + fmt.RECORD_HEADER_SIZE + 10] ^= 0xFF
path.write_bytes(raw)
scan = reader(root).scan()
check("CRC 损坏定位", scan.torn_at == fmt.SEGMENT_HEADER_SIZE)
check("CRC 损坏后无批次", not scan.batches)

# 记录链断裂
root = workspace("reader-chain")
log = open_log(root)
write_batch(log, {1: 0x11}, 2)
log.append(fmt.KIND_PAGE, 999, log.next_lsn, page_payload(2, 0x22))
log.sync()
scan = reader(root).scan()
check("链断定位", scan.torn_at == scan.records[-1].end_lsn)
check("链断前的批次保留", len(scan.batches) == 1)

# 身份不符
root = workspace("reader-identity")
log = open_log(root)
write_batch(log, {1: 0x11}, 2)
log.sync()
log.close()
for label, overrides in (
    ("页大小", {"page_size": 1024}),
    ("段大小", {"segment_size": 2 * 1024 * 1024}),
    ("库标识", {"store_id": bytes(range(1, 17))}),
):
    try:
        reader(root, **overrides).scan()
    except WalFormatError:
        check(f"身份不符报错-{label}", True)
    else:
        check(f"身份不符报错-{label}", False, "未抛 WalFormatError")

# from_lsn 过滤与回收后越界
root = workspace("reader-from")
log = open_log(root)
first_start, first_commit = write_batch(log, {1: 0x11}, 2)
second_start, _ = write_batch(log, {1: 0x22}, 2)
log.sync()
scan = reader(root).scan(from_lsn=second_start)
check("from_lsn 只留后批", len(scan.batches) == 1 and scan.batches[0].start_lsn == second_start)
check("from_lsn 过滤物理记录", all(r.lsn >= second_start for r in scan.records))
scan_mid = reader(root).scan(from_lsn=second_start + 1)
check(
    "from_lsn 落在批次中间仍保留整批",
    len(scan_mid.batches) == 1 and scan_mid.batches[0].start_lsn == second_start,
)
scan_after = reader(root).scan(from_lsn=scan.batches[0].end_lsn)
check("from_lsn 到批次末尾不再保留", not scan_after.batches)

prev = _last_lsn(log)
while log.segment_count < 2:
    prev = log.append(fmt.KIND_PAGE, prev, prev, page_payload(3, 0x33))
log.sync()
log.recycle(1)
try:
    reader(root).scan(from_lsn=SEGMENT_SIZE - 8)
except WalPurgedError:
    check("早于最旧段报错", True)
else:
    check("早于最旧段报错", False, "未抛 WalPurgedError")
log.close()

# 段号不连续
root = workspace("reader-gap")
for segno in (0, 1, 2):
    header = fmt.encode_segment_header(
        fmt.SegmentHeader(
            segno=segno,
            generation=1,
            base_lsn=fmt.segment_base(segno, SEGMENT_SIZE),
            segment_size=SEGMENT_SIZE,
            page_size=PAGE_SIZE,
            store_id=STORE_ID,
        )
    )
    (root / fmt.segment_filename(segno)).write_bytes(header)
os.unlink(root / fmt.segment_filename(1))
try:
    reader(root).scan()
except WalCorruptError:
    check("段号不连续报错", True)
else:
    check("段号不连续报错", False, "未抛 WalCorruptError")

# 提交记录缺数据记录
root = workspace("reader-orphan-commit")
log = open_log(root)
log.append(fmt.KIND_COMMIT, 0, log.next_lsn, (2).to_bytes(4, "little"))
log.sync()
try:
    reader(root).scan()
except WalCorruptError:
    check("孤立提交报错", True)
else:
    check("孤立提交报错", False, "未抛 WalCorruptError")
log.close()

# ---- 记录级与段头级的失败分支 -------------------------------------------


def write_raw(root: Path, data: bytes) -> None:
    """把记录写到第一段的第一条记录位置

    :param root: 段目录
    :param data: 记录字节
    """
    with open(root / fmt.segment_filename(0), "r+b") as handle:
        handle.seek(fmt.SEGMENT_HEADER_SIZE)
        handle.write(data)


def empty_log(name: str) -> Path:
    """建一个只有段头的日志

    :param name: 测试目录名
    :return: 段目录
    """
    root = workspace(name)
    open_log(root).close()
    return root


def patch_header(root: Path, patch) -> None:
    """改写第一段段头

    :param root: 段目录
    :param patch: 接收 bytearray 的修改函数
    """
    path = root / fmt.segment_filename(0)
    data = bytearray(path.read_bytes())
    patch(data)
    path.write_bytes(data)


root = workspace("reader-total-len")
log = open_log(root)
write_batch(log, {1: 0x11}, 2)
log.sync()
scan = reader(root).scan()
record = scan.records[0]
check("记录含填充长度", record.total_len == record.end_lsn - record.lsn)
check("最后记录 LSN", scan.last_record_lsn == scan.records[-1].lsn)
log.close()

root = workspace("reader-short")
(root / fmt.segment_filename(0)).write_bytes(b"\x00" * 10)
scan = reader(root).scan()
check("段头不足定位", scan.torn_at == 0 and scan.reason == "段头不完整")

root = empty_log("reader-bad-length")
write_raw(root, (10).to_bytes(4, "little") + b"\x00" * 28)
scan = reader(root).scan()
check("记录长度越界", scan.torn_at == fmt.SEGMENT_HEADER_SIZE and "记录长度越界" in scan.reason)

root = empty_log("reader-bad-crc")
bad = bytearray(fmt.encode_record(fmt.KIND_PAGE, 0, 0, page_payload(1, 0x11)))
bad[40] ^= 0xFF
write_raw(root, bytes(bad))
check("坏 CRC 停在原地", reader(root).scan().torn_at == fmt.SEGMENT_HEADER_SIZE)

root = empty_log("reader-unknown-kind")
write_raw(root, fmt.encode_record(9, 0, 0, b""))
scan = reader(root).scan()
check("未知类型", scan.torn_at == fmt.SEGMENT_HEADER_SIZE and "记录类型 9" in scan.reason)

root = empty_log("reader-batch-start")
write_raw(root, fmt.encode_record(fmt.KIND_PAGE, 0, 72, page_payload(1, 0x11)))
check("批次起点晚于记录", reader(root).scan().torn_at == fmt.SEGMENT_HEADER_SIZE)

root = empty_log("reader-checkpoint")
write_raw(
    root, fmt.encode_record(fmt.KIND_CHECKPOINT, 0, 64, fmt.encode_checkpoint_payload(0, 0))
)
check("checkpoint 非独立记录", reader(root).scan().torn_at == fmt.SEGMENT_HEADER_SIZE)

root = empty_log("reader-chain")
first = fmt.encode_record(fmt.KIND_PAGE, 0, 0, page_payload(1, 0x11))
second = fmt.encode_record(fmt.KIND_PAGE, 999, 0, page_payload(2, 0x22))
write_raw(root, first + second)
check("记录链断裂", reader(root).scan().torn_at is not None)

root = workspace("reader-empty-first")
for segno in (0, 1):
    header = fmt.encode_segment_header(
        fmt.SegmentHeader(
            segno=segno,
            generation=1,
            base_lsn=fmt.segment_base(segno, SEGMENT_SIZE),
            segment_size=SEGMENT_SIZE,
            page_size=PAGE_SIZE,
            store_id=STORE_ID,
        )
    )
    (root / fmt.segment_filename(segno)).write_bytes(header)
(root / "nested").mkdir()
(root / "notes.txt").write_bytes(b"x")
scan = reader(root).scan()
check("空段之后还有段", scan.torn_at == 0 and scan.reason == "空段之后还有段")

root = empty_log("reader-bad-magic")
patch_header(root, lambda data: data.__setitem__(0, data[0] ^ 0xFF))
try:
    reader(root).scan()
except WalFormatError:
    check("段头 magic 不符", True)
else:
    check("段头 magic 不符", False, "未抛 WalFormatError")

root = empty_log("reader-bad-version")
patch_header(
    root,
    lambda data: data.__setitem__(
        slice(4, 6), (fmt.FORMAT_VERSION + 1).to_bytes(2, "little")
    ),
)
try:
    reader(root).scan()
except WalFormatError:
    check("段头版本不符", True)
else:
    check("段头版本不符", False, "未抛 WalFormatError")

root = empty_log("reader-bad-segno")
patch_header(root, lambda data: data.__setitem__(slice(8, 16), (1).to_bytes(8, "little")))
try:
    reader(root).scan()
except WalCorruptError:
    check("段号与文件名不符", True)
else:
    check("段号与文件名不符", False, "未抛 WalCorruptError")

root = workspace("reader-delta")
log = WalLog(root, page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)
start = log.next_lsn
payload = fmt.encode_delta_payload(1, 8, b"abcd")
delta_lsn = log.append(fmt.KIND_PAGE_DELTA, 0, start, payload)
log.append(fmt.KIND_COMMIT, delta_lsn, start, (2).to_bytes(4, "little"))
log.sync()
scan = reader(root).scan()
check("增量进入批次", len(scan.batches) == 1 and scan.batches[0].records[0].kind == fmt.KIND_PAGE_DELTA)
log.close()

root = workspace("reader-bad-delta")
log = WalLog(root, page_size=PAGE_SIZE, segment_size=SEGMENT_SIZE, store_id=STORE_ID)
start = log.next_lsn
bad = (1).to_bytes(4, "little") + (0).to_bytes(4, "little") + (0).to_bytes(4, "little")
log.append(fmt.KIND_PAGE_DELTA, 0, start, bad)
log.sync()
scan = reader(root).scan()
check("坏增量记撕裂", scan.torn_at is not None and not scan.records)
log.close()

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
