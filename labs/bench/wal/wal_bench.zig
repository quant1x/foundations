// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 提交基准: 固定页数/批次的提交吞吐、`sync` 成本与页大小影响。
//!
//! 运行: `zig build wal-bench -Doptimize=ReleaseFast`
//! 每个场景新建临时库; 结果只在本机同一天内可比。

const std = @import("std");
const store_mod = @import("panshi_wal");

const PageStore = store_mod.PageStore;
const StoreConfig = store_mod.StoreConfig;

const segment_size: u64 = 16 << 20;
const pool_bytes: i64 = 64 << 20;
const pages_per_commit: usize = 8;
const commits: usize = 64;
const group_threads: usize = 4;
const checkpoint_segment_size: u64 = 1 << 20;
const checkpoint_pages: usize = 256;

fn makeConfig(page_size: u32, sync: bool) StoreConfig {
    return .{
        .page_size = page_size,
        .segment_size = segment_size,
        .pool_bytes = pool_bytes,
        .auto_checkpoint_bytes = null,
        .flush_interval_ms = 0,
        .sync = sync,
    };
}

fn checkpointConfig(page_size: u32) StoreConfig {
    return .{
        .page_size = page_size,
        .segment_size = checkpoint_segment_size,
        .pool_bytes = pool_bytes,
        .auto_checkpoint_bytes = null,
        .flush_interval_ms = 0,
        .sync = true,
    };
}

fn workspace(io: std.Io, buf: []u8, name: []const u8) ![]const u8 {
    const root = try std.fmt.bufPrint(buf, "temp/wal/zig-bench-{s}", .{name});
    std.Io.Dir.cwd().deleteTree(io, root) catch {};
    try std.Io.Dir.cwd().createDirPath(io, root);
    return root;
}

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

fn fillPages(allocator: std.mem.Allocator, store: *PageStore, count: usize) ![]u32 {
    const tx = try store.begin();
    defer tx.deinit();
    const pages = try allocator.alloc(u32, count);
    errdefer allocator.free(pages);
    for (pages, 0..) |*page, index| {
        page.* = try tx.allocate();
        (try tx.get(page.*))[0] = @intCast(index);
    }
    _ = try tx.commit();
    return pages;
}

fn commitOnce(store: *PageStore, pages: []const u32, round: usize) !void {
    const tx = try beginRetry(store);
    defer tx.deinit();
    for (pages, 0..) |page, index| {
        (try tx.get(page))[0] = @intCast(round + index);
    }
    _ = try tx.commit();
}

fn runSingle(io: std.Io, allocator: std.mem.Allocator, page_size: u32, sync: bool) !void {
    var name_buf: [64]u8 = undefined;
    const name = try std.fmt.bufPrint(&name_buf, "single-{d}-{d}", .{ page_size, @intFromBool(sync) });
    var path_buf: [128]u8 = undefined;
    const root = try workspace(io, &path_buf, name);
    const store = try PageStore.open(io, allocator, root, makeConfig(page_size, sync), null);
    defer store.deinit();
    const pages = try fillPages(allocator, store, pages_per_commit);
    defer allocator.free(pages);

    const start = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    for (0..commits) |round| {
        try commitOnce(store, pages, round);
    }
    const end = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    const seconds: f64 = @as(f64, @floatFromInt(end - start)) / 1_000_000_000.0;
    std.debug.print(
        "commit page_size={d} segment_size={d} pages_per_commit={d} commits={d} threads=1 sync={d} " ++
            "seconds={d:.6} commits_per_sec={d:.1} avg_commit_ms={d:.3}\n",
        .{
            page_size,
            segment_size,
            pages_per_commit,
            commits,
            @intFromBool(sync),
            seconds,
            @as(f64, @floatFromInt(commits)) / seconds,
            seconds * 1000.0 / @as(f64, @floatFromInt(commits)),
        },
    );
}

fn groupWorker(store: *PageStore, pages: []const u32, failed: *std.atomic.Value(bool)) void {
    for (0..commits) |round| {
        commitOnce(store, pages, round) catch {
            failed.store(true, .seq_cst);
            return;
        };
    }
}

fn runCheckpoint(io: std.Io, allocator: std.mem.Allocator, page_size: u32) !void {
    var name_buf: [64]u8 = undefined;
    const name = try std.fmt.bufPrint(&name_buf, "checkpoint-{d}", .{page_size});
    var path_buf: [128]u8 = undefined;
    const root = try workspace(io, &path_buf, name);
    const store = try PageStore.open(io, allocator, root, checkpointConfig(page_size), null);
    defer store.deinit();
    {
        const tx = try store.begin();
        defer tx.deinit();
        for (0..checkpoint_pages) |index| {
            const page = try tx.allocate();
            (try tx.get(page))[0] = @intCast(index);
        }
        _ = try tx.commit();
    }
    const start = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    const stats = try store.checkpoint();
    const end = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    const seconds: f64 = @as(f64, @floatFromInt(end - start)) / 1_000_000_000.0;
    const bytes: f64 = @as(f64, @floatFromInt(stats.pages_written * page_size));
    std.debug.print(
        "checkpoint page_size={d} segment_size={d} pages={d} written={d} segments_removed={d} " ++
            "seconds={d:.6} pages_per_sec={d:.1} mib_per_sec={d:.1}\n",
        .{
            page_size,
            checkpoint_segment_size,
            checkpoint_pages,
            stats.pages_written,
            stats.segments_removed,
            seconds,
            @as(f64, @floatFromInt(stats.pages_written)) / seconds,
            bytes / seconds / (1024.0 * 1024.0),
        },
    );
}

fn runGroup(io: std.Io, allocator: std.mem.Allocator, threads: usize) !void {
    var path_buf: [128]u8 = undefined;
    const root = try workspace(io, &path_buf, "group");
    const store = try PageStore.open(io, allocator, root, makeConfig(4096, true), null);
    defer store.deinit();
    const pages = try fillPages(allocator, store, threads * pages_per_commit);
    defer allocator.free(pages);

    var failed = std.atomic.Value(bool).init(false);
    var workers: [group_threads]std.Thread = undefined;
    const start = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    for (0..threads) |index| {
        workers[index] = try std.Thread.spawn(
            .{},
            groupWorker,
            .{ store, pages[index * pages_per_commit .. (index + 1) * pages_per_commit], &failed },
        );
    }
    for (0..threads) |index| {
        workers[index].join();
    }
    if (failed.load(.seq_cst)) {
        return error.BenchmarkFailed;
    }
    const end = std.Io.Timestamp.now(io, .awake).toNanoseconds();
    const seconds: f64 = @as(f64, @floatFromInt(end - start)) / 1_000_000_000.0;
    const total = threads * commits;
    std.debug.print(
        "group page_size=4096 segment_size={d} pages_per_commit={d} commits={d} threads={d} sync=1 " ++
            "seconds={d:.6} commits_per_sec={d:.1} avg_commit_ms={d:.3}\n",
        .{
            segment_size,
            pages_per_commit,
            total,
            threads,
            seconds,
            @as(f64, @floatFromInt(total)) / seconds,
            seconds * 1000.0 / @as(f64, @floatFromInt(total)),
        },
    );
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const allocator = init.gpa;
    for ([_]u32{ 512, 4096, 16384 }) |page_size| {
        for ([_]bool{ true, false }) |sync| {
            try runSingle(io, allocator, page_size, sync);
        }
    }
    try runGroup(io, allocator, group_threads);
    for ([_]u32{ 4096, 16384 }) |page_size| {
        try runCheckpoint(io, allocator, page_size);
    }
}
