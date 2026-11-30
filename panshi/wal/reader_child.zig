// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 跨进程读者压力的子进程入口: 打开只读视图并持续刷新, 直到停止标记出现。
//!
//! 参数依次是库目录、就绪标记、停止标记与水位输出文件。

const std = @import("std");
const store = @import("panshi_wal");

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const allocator = init.gpa;
    const args = try init.minimal.args.toSlice(init.arena.allocator());
    if (args.len != 5) {
        return error.InvalidArguments;
    }
    var reader = try store.StoreReader.open(io, allocator, args[1]);
    defer reader.deinit();

    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = args[2], .data = "" });
    var last: u64 = 0;
    while (!exists(io, args[3])) {
        _ = try reader.refresh();
        const current = reader.endLsn();
        if (current < last) {
            return error.WatermarkRegressed;
        }
        last = current;
        for ([_]u32{ 1, 9, 17, 25 }) |pgno| {
            const page = try reader.get(pgno);
            defer allocator.free(page);
            if (page[0] > 4) {
                return error.UncommittedValue;
            }
        }
        std.Io.sleep(io, .fromMilliseconds(2), .real) catch {};
    }
    _ = try reader.refresh();
    const text = try std.fmt.allocPrint(allocator, "{d}", .{last});
    defer allocator.free(text);
    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = args[4], .data = text });
}

fn exists(io: std.Io, path: []const u8) bool {
    std.Io.Dir.cwd().access(io, path, .{}) catch return false;
    return true;
}
