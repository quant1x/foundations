// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! tzdb 下载引导的真实用例：需要网络，手动运行。
//!
//! 运行：zig test panshi/data/tzdb_live_test.zig

const std = @import("std");
const tzdb = @import("tzdb.zig");
const zone = @import("zone.zig");

const testing = std.testing;

test "从 PyPI 下载并可用" {
    const allocator = testing.allocator;
    var tmp = std.testing.tmpDir(.{});
    defer tmp.cleanup();
    const base = try std.fmt.allocPrint(allocator, ".zig-cache/tmp/{s}", .{&tmp.sub_path});
    defer allocator.free(base);

    const options = tzdb.Options{ .io = testing.io, .allocator = allocator, .base = base };
    const directory = try tzdb.ensure(options);
    defer allocator.free(directory);

    const iana = try tzdb.ianaVersion(options);
    defer allocator.free(iana);
    try testing.expect(iana.len > 0);

    const cache = zone.Cache{ .io = testing.io, .allocator = allocator, .base = base, .managed = true };
    var shanghai = try zone.load(cache, "Asia/Shanghai");
    defer shanghai.deinit();
    try testing.expectEqual(@as(i32, 8 * 3600), shanghai.offsetAt(0));

    const names = try zone.zones(cache);
    defer zone.freeZoneNames(allocator, names);
    try testing.expect(names.len > 500);
}
