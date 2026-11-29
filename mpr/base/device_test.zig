// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 操作系统页大小的对等用例, 与 Python / Rust / Go / C++ 同一口径。

const std = @import("std");
const device = @import("device.zig");

test "page size is sane" {
    const size = try device.osPageSize();
    try std.testing.expect(size >= 512);
    try std.testing.expect((size & (size - 1)) == 0);
    try std.testing.expectEqual(size, try device.osPageSize());
}
