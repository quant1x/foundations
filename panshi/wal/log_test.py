# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.log` 的用例: 追加、轮转、sync、整段回收与崩溃复位。

运行: python -m panshi.wal.log_test
"""

from pathlib import Path
import shutil
from unittest.mock import patch

from panshi.wal.errors import WalCorruptError, WalSizeError, WalStateError
from panshi.wal import format as fmt
from panshi.wal.log import WalLog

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
    return WalLog(
        root,
        page_size=PAGE_SIZE,
        segment_size=SEGMENT_SIZE,
        store_id=STORE_ID,
    )


def payload(page: int) -> bytes:
    """构造一条整页载荷

    :param page: 页号
    :return: 页号 + 4 字节填充 + 整页镜像
    """
    return page.to_bytes(4, "little") + b"\x00" * 4 + bytes([page & 0xFF]) * PAGE_SIZE


# 空日志: 只有段 0 的段头
root = workspace("log-fresh")
log = open_log(root)
check("空日志段数", log.segment_count == 1)
check("空日志起点", log.next_lsn == fmt.SEGMENT_HEADER_SIZE == 64)
check("空日志最旧段", log.oldest_lsn == 0)
check("空日志文件大小", (root / fmt.segment_filename(0)).stat().st_size == 64)

# 追加与 durable_lsn
lsn1 = log.append(fmt.KIND_PAGE, 0, 0, payload(1))
lsn2 = log.append(fmt.KIND_PAGE, lsn1, lsn1, payload(2))
check("追加 LSN 递增", lsn2 > lsn1 >= fmt.SEGMENT_HEADER_SIZE)
check("未 sync 的 durable_lsn 不动", log.durable_lsn == fmt.SEGMENT_HEADER_SIZE)
log.sync()
check("sync 后 durable_lsn 追平", log.durable_lsn == log.next_lsn)
check("记录按 8 字节对齐", (log.next_lsn - fmt.SEGMENT_HEADER_SIZE) % 8 == 0)

# 重开: 写指针落在文件末尾
log.close()
log = open_log(root)
check("重开后写指针接续", log.next_lsn == lsn2 + fmt.record_size(PAGE_SIZE))
check("重开后最旧段", log.oldest_lsn == 0)
log.close()

# 轮转: 填满一段后补零并开新段
root = workspace("log-rotate")
log = open_log(root)
prev = 0
count = 0
while log.segment_count < 2:
    prev = log.append(fmt.KIND_PAGE, prev, prev, payload(count))
    count += 1
check("轮转后段数", log.segment_count == 2, f"segments={log.segment_count}")
check("第一段写满", (root / fmt.segment_filename(0)).stat().st_size == SEGMENT_SIZE)
check("新段从段头后开始", log.next_lsn > SEGMENT_SIZE + fmt.SEGMENT_HEADER_SIZE)
with open(root / fmt.segment_filename(0), "rb") as handle:
    handle.seek(SEGMENT_SIZE - 8)
    check("段尾补零", handle.read(8) == b"\x00" * 8)
log.sync()
removed = log.recycle(1)
check("回收整段", removed == 1 and log.oldest_lsn == SEGMENT_SIZE)
check("回收后段数", log.segment_count == 1)
try:
    log.recycle(9)
except WalStateError:
    check("回收越过当前段报错", True)
else:
    check("回收越过当前段报错", False, "未抛 WalStateError")
log.close()

# 回收限速: 单次只删一段
root = workspace("log-recycle-limit")
log = open_log(root)
log._rotate()
log._rotate()
removed = log.recycle(2, limit=1)
check("限速回收只删一段", removed == 1 and log.segment_count == 2)
log.close()

# 单条记录放不进段
root = workspace("log-too-large")
log = open_log(root)
try:
    log.append(fmt.KIND_PAGE, 0, 0, b"x" * SEGMENT_SIZE)
except WalSizeError:
    check("超大记录报错", True)
else:
    check("超大记录报错", False, "未抛 WalSizeError")
log.close()

# 复位: 截掉撕裂尾部, 其后的记录重新接上
root = workspace("log-resume")
log = open_log(root)
first = log.append(fmt.KIND_PAGE, 0, 0, payload(1))
second = log.append(fmt.KIND_PAGE, first, first, payload(2))
log.sync()
end = log.next_lsn
log.close()
with open(root / fmt.segment_filename(0), "ab") as handle:
    handle.write(b"\xAA" * 100)
log = open_log(root)
check("重开时读到尾部残字节", log.next_lsn == end + 100)
log.resume(end)
check("复位后截掉残字节", (root / fmt.segment_filename(0)).stat().st_size == end)
check("复位后写指针", log.next_lsn == end)
third = log.append(fmt.KIND_PAGE, second, second, payload(3))
check("复位后继续追加", third == end)
log.close()

# 复位到起点
root = workspace("log-resume-zero")
log = open_log(root)
log.append(fmt.KIND_PAGE, 0, 0, payload(1))
log.resume(0)
check("复位到起点", log.next_lsn == fmt.SEGMENT_HEADER_SIZE)
check("复位到起点后文件长度", (root / fmt.segment_filename(0)).stat().st_size == 64)
log.close()

# 段文件不足 64 字节
root = workspace("log-tiny")
(root / fmt.segment_filename(0)).write_bytes(b"\x00" * 10)
try:
    open_log(root)
except WalCorruptError:
    check("段头不足报错", True)
else:
    check("段头不足报错", False, "未抛 WalCorruptError")

# 复位到段边界: 落到下一段的段头之后
root = workspace("log-resume-boundary")
log = open_log(root)
log.append(fmt.KIND_PAGE, 0, 0, payload(1))
log.resume(SEGMENT_SIZE)
check("复位到段边界", log.next_lsn == SEGMENT_SIZE + fmt.SEGMENT_HEADER_SIZE)
check("复位创建下一段", (root / fmt.segment_filename(1)).exists())
log.close()

# 复位删除多余的段
root = workspace("log-resume-delete")
log = open_log(root)
previous = 0
while log.segment_count < 2:
    previous = log.append(fmt.KIND_PAGE, previous, previous, payload(2))
log.resume(fmt.SEGMENT_HEADER_SIZE)
check("复位删除后段数", log.segment_count == 1)
check("复位删除后无第二段", not (root / fmt.segment_filename(1)).exists())
log.close()

# 记录刚好填满一段: 下一次追加先遇到 remaining == 0 再轮转
root = workspace("log-exact-fill")
log = open_log(root)
filler = b"\x00" * (SEGMENT_SIZE - fmt.SEGMENT_HEADER_SIZE - fmt.RECORD_HEADER_SIZE)
filled = log.append(fmt.KIND_PAGE, 0, 0, filler)
check("刚好填满一段", log.next_lsn == SEGMENT_SIZE)
log.append(fmt.KIND_PAGE, filled, filled, b"\x01" * 8)
check("填满后轮转", log.segment_count == 2)
log.close()

# 上下文管理
root = workspace("log-context")
with open_log(root) as log:
    log.append(fmt.KIND_PAGE, 0, 0, payload(3))
check("上下文管理关闭文件", log._file is None)

# 关闭后追加
root = workspace("log-closed")
log = open_log(root)
log.close()
try:
    log.append(fmt.KIND_PAGE, 0, 0, payload(4))
except WalStateError:
    check("关闭后追加报错", True)
else:
    check("关闭后追加报错", False, "未抛 WalStateError")

# 段目录里的非文件条目不计入段
root = workspace("log-dir-entry")
(root / "nested").mkdir()
log = open_log(root)
check("跳过目录条目", log.segment_count == 1)
log.close()

# POSIX 目录 fsync: 在 Windows 上也要走到
root = workspace("log-fsync-dir")
log = open_log(root)
with (
    patch("panshi.wal.log.os.name", "posix"),
    patch("panshi.wal.log.os.open", return_value=7) as opened,
    patch("panshi.wal.log.os.fsync") as synced,
    patch("panshi.wal.log.os.close") as closed,
):
    log._fsync_dir()
check("目录 fsync 调用", opened.called and synced.called and closed.called)
log.close()

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
