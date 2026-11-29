// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 操作系统页大小, 与 Python 侧 `mpr/base/device.py` 的 `os_page_size` 同义。
//!
//! 该值只用于决定一次读写覆盖几个缓存页, **不进任何持久化格式**: 库的页大小由调用方
//! 显式配置, 否则同一份数据在不同主机上无法互相打开。

const std = @import("std");

/// 返回操作系统的内存页大小, 即页缓存的读改写粒度。
///
/// 返回页大小(字节), 恒为 2 的幂; 系统返回值非法时返回 `error.InvalidPageSize`。
pub fn osPageSize() !usize {
    const size = std.heap.pageSize();
    if (size == 0 or (size & (size - 1)) != 0) {
        return error.InvalidPageSize;
    }
    return size;
}
