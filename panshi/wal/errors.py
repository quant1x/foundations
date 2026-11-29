# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal` 的异常体系。

所有可预期的失败都从 `WalError` 派出, 调用方按需捕获具体子类; 底层 `OSError`
不做包装, 直接向上抛, 保留原始 errno 与路径。
"""

__all__ = [
    "WalError",
    "WalFormatError",
    "WalCorruptError",
    "WalPurgedError",
    "WalSizeError",
    "WalStateError",
    "CrashInjected",
]


class WalError(Exception):
    """WAL/页存储的基类异常。"""


class WalFormatError(WalError):
    """磁盘格式不兼容: magic、版本、页大小、段大小或 store_id 与当前配置不一致。"""


class WalCorruptError(WalError):
    """数据损坏: CRC 不符、长度越界、批链断裂、页号越界或数据文件缺页。"""


class WalPurgedError(WalError):
    """请求的 LSN 早于最旧的 WAL 段: 对应记录已被 checkpoint 回收。"""


class WalSizeError(WalError):
    """尺寸参数非法或单条记录放不进一个段。"""


class WalStateError(WalError):
    """调用顺序错误: 未开始事务就提交、事务已结束仍使用、checkpoint 与写事务并发。"""


class CrashInjected(RuntimeError):
    """测试用崩溃注入点被触发, 仅在设置了 `debug_crash_at` 时出现。"""
