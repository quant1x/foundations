# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""以 WAL 为核心的崩溃安全页存储。

对外入口是 [`PageStore`][panshi.wal.store.PageStore]; WAL 段、记录与页 0 的格式在
[`format`][panshi.wal.format], 只读扫描工具在 [`reader`][panshi.wal.reader]。
"""

from .errors import (
    CrashInjected,
    WalCorruptError,
    WalError,
    WalFormatError,
    WalPurgedError,
    WalSizeError,
    WalStateError,
)
from .reader import WalBatch, WalReader, WalRecord, WalScan
from .store import (
    CheckpointStats,
    Page,
    PageStore,
    PageTx,
    RecoveryReport,
    StoreReader,
    StoreConfig,
    StoreStats,
)

__all__ = [
    "PageStore",
    "PageTx",
    "StoreReader",
    "Page",
    "StoreConfig",
    "StoreStats",
    "CheckpointStats",
    "RecoveryReport",
    "WalReader",
    "WalRecord",
    "WalBatch",
    "WalScan",
    "WalError",
    "WalFormatError",
    "WalCorruptError",
    "WalPurgedError",
    "WalSizeError",
    "WalStateError",
    "CrashInjected",
]
