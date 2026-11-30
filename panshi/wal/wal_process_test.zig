// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 跨进程读者压力: 写者在本进程, 只读视图由 `panshi-wal-reader` 子进程承担。
//!
//! 子进程路径由构建脚本经 `build_options` 传入, 因此随 `zig build test` 运行;
//! 单独 `zig test` 该文件时没有子进程可执行文件, 会因缺少路径而失败。

const std = @import("std");
const testing = std.testing;
const build_options = @import("build_options");
const store_mod = @import("panshi_wal");

const PageStore = store_mod.PageStore;
const io = testing.io;

fn beginRetry(store: *PageStore) !*store_mod.PageTx {
    while (true) {
        const tx = store.begin() catch |err| {
            if (err != error.State) {
                return err;
            }
            std.Thread.yield() catch {};
            continue;
        };
        return tx;
    }
}

fn testConfig() store_mod.StoreConfig {
    return .{
        .page_size = 512,
        .segment_size = 1024 * 1024,
        .pool_bytes = 64 * 512,
        .sync = true,
    };
}

fn resetWorkspace(buf: []u8, name: []const u8) ![]const u8 {
    const root = try std.fmt.bufPrint(buf, "temp/wal/zig-{s}", .{name});
    std.Io.Dir.cwd().deleteTree(io, root) catch {};
    try std.Io.Dir.cwd().createDirPath(io, root);
    return root;
}

fn exists(path: []const u8) bool {
    std.Io.Dir.cwd().access(io, path, .{}) catch return false;
    return true;
}

const Worker = struct {
    fn run(
        io_arg: std.Io,
        store: *PageStore,
        slice: []const u32,
        thread: usize,
        failed: *std.atomic.Value(bool),
    ) void {
        writeRounds(io_arg, store, slice, thread) catch {
            failed.store(true, .seq_cst);
        };
    }

    fn writeRounds(io_arg: std.Io, store: *PageStore, slice: []const u32, thread: usize) !void {
        for (0..40) |round| {
            const tx = try beginRetry(store);
            defer tx.deinit();
            for (slice) |page| {
                const data = try tx.get(page);
                data[0] = @intCast(thread + 1);
                data[1] = @intCast(round);
            }
            _ = try tx.commit();
            std.Io.sleep(io_arg, .fromMilliseconds(1), .real) catch {};
        }
    }
};

test "跨进程读者压力" {
    const allocator = testing.allocator;
    var root_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&root_buf, "reader-process-stress");
    var config = testConfig();
    config.pool_bytes = 4096 * 512;
    config.flush_interval_ms = 1;
    const store_ptr = try PageStore.open(io, allocator, root, config, null);
    defer store_ptr.deinit();

    const tx = try store_ptr.begin();
    defer tx.deinit();
    var pages: [32]u32 = undefined;
    for (&pages) |*page| {
        page.* = try tx.allocate();
    }
    _ = try tx.commit();

    const initial_end = blk: {
        var probe = try store_mod.StoreReader.open(io, allocator, root);
        defer probe.deinit();
        break :blk probe.endLsn();
    };

    var ready_buf: [192]u8 = undefined;
    const ready = try std.fmt.bufPrint(&ready_buf, "{s}/reader.ready", .{root});
    var stop_buf: [192]u8 = undefined;
    const stop = try std.fmt.bufPrint(&stop_buf, "{s}/reader.stop", .{root});
    var end_buf: [192]u8 = undefined;
    const end_path = try std.fmt.bufPrint(&end_buf, "{s}/reader.end", .{root});

    var child = try std.process.spawn(io, .{
        .argv = &.{ build_options.reader_exe, root, ready, stop, end_path },
        .stdin = .ignore,
        .stdout = .ignore,
        .stderr = .inherit,
    });
    defer child.kill(io);

    var attempts: usize = 0;
    while (!exists(ready) and attempts < 500) : (attempts += 1) {
        std.Io.sleep(io, .fromMilliseconds(10), .real) catch {};
    }
    try testing.expect(exists(ready));

    var failed = std.atomic.Value(bool).init(false);
    var writers: [4]std.Thread = undefined;
    for (0..4) |thread| {
        writers[thread] = try std.Thread.spawn(.{}, Worker.run, .{
            io,
            store_ptr,
            pages[thread * 8 .. (thread + 1) * 8],
            thread,
            &failed,
        });
    }
    for (&writers) |*writer| {
        writer.join();
    }
    try testing.expect(!failed.load(.seq_cst));

    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = stop, .data = "stop" });
    const term = try child.wait(io);
    try testing.expect(term.success());
    const text = try std.Io.Dir.cwd().readFileAlloc(io, end_path, allocator, .limited(64));
    defer allocator.free(text);
    const reported = try std.fmt.parseInt(u64, std.mem.trim(u8, text, " \r\n"), 10);
    try testing.expect(reported > initial_end);

    for (pages) |page| {
        const data = try store_ptr.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, @intCast((page - 1) / 8 + 1)), data[0]);
        try testing.expectEqual(@as(u8, 39), data[1]);
    }
}
