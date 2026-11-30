// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! slab_mt 与 libc malloc 的自计时基准: 同一台机器、同一批负载, 只做相对比较。
//!
//! 负载与 `labs/bench/pool/mimalloc/bench.cpp`、`labs/bench/pool/slab_c/bench.cpp` 保持一致:
//! 固定尺寸分配/释放、批量分配后整批释放、多线程各自分配/释放。计时不含内容访问,
//! 结果用 `std.mem.doNotOptimizeAway` 挡住优化消除。

const std = @import("std");
const slab = @import("slab_mt");

/// 与另两个 harness 相同的尺寸与迭代数
const sizes = [_]usize{ 16, 64, 256, 1024, 8192 };
const churn_pairs = [_]u64{ 2_000_000, 2_000_000, 1_000_000, 1_000_000, 200_000 };
const batch_blocks: usize = 4096;
const batch_size: usize = 256;
const batch_rounds: usize = 200;
const thread_counts = [_]usize{ 1, 2, 4, 8 };
const thread_ops: u64 = 500_000;
const repeats: usize = 5;

fn nowNs(io: std.Io) i96 {
    return std.Io.Clock.now(.awake, io).nanoseconds;
}

fn median(samples: *[repeats]f64) f64 {
    std.mem.sort(f64, samples, {}, std.sort.asc(f64));
    return samples[repeats / 2];
}

fn churnSlab(heap: *slab.Heap, size: usize, pairs: u64, io: std.Io) f64 {
    const begin = nowNs(io);
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const offset = heap.alloc(size) catch @panic("slab_mt 分配失败");
        std.mem.doNotOptimizeAway(offset);
        heap.free(offset) catch @panic("slab_mt 释放失败");
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn churnMalloc(size: usize, pairs: u64, io: std.Io) f64 {
    const begin = nowNs(io);
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const memory = std.c.malloc(size) orelse @panic("malloc 失败");
        std.mem.doNotOptimizeAway(memory);
        std.c.free(memory);
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn batchSlab(heap: *slab.Heap, io: std.Io) f64 {
    var handles: [batch_blocks]u64 = undefined;
    const begin = nowNs(io);
    var round: usize = 0;
    while (round < batch_rounds) : (round += 1) {
        for (&handles) |*handle| {
            handle.* = heap.alloc(batch_size) catch @panic("slab_mt 分配失败");
        }
        for (handles) |handle| {
            heap.free(handle) catch @panic("slab_mt 释放失败");
        }
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn batchMalloc(io: std.Io) f64 {
    var handles: [batch_blocks]?*anyopaque = undefined;
    const begin = nowNs(io);
    var round: usize = 0;
    while (round < batch_rounds) : (round += 1) {
        for (&handles) |*handle| {
            handle.* = std.c.malloc(batch_size) orelse @panic("malloc 失败");
        }
        for (handles) |handle| {
            std.c.free(handle);
        }
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn threadWorker(pool: *slab.Pool, pairs: u64) void {
    const heap = pool.acquireHeap() catch @panic("领线程堆失败");
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const offset = heap.alloc(64) catch @panic("slab_mt 分配失败");
        std.mem.doNotOptimizeAway(offset);
        heap.free(offset) catch @panic("slab_mt 释放失败");
    }
}

fn threadsSlab(pool: *slab.Pool, threads: usize, io: std.Io) f64 {
    const begin = nowNs(io);
    var workers: [8]std.Thread = undefined;
    for (workers[0..threads]) |*worker| {
        worker.* = std.Thread.spawn(.{}, threadWorker, .{ pool, thread_ops }) catch @panic("建线程失败");
    }
    for (workers[0..threads]) |worker| {
        worker.join();
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn threadMallocWorker(pairs: u64) void {
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const memory = std.c.malloc(64) orelse @panic("malloc 失败");
        std.mem.doNotOptimizeAway(memory);
        std.c.free(memory);
    }
}

fn threadsMalloc(threads: usize, io: std.Io) f64 {
    const begin = nowNs(io);
    var workers: [8]std.Thread = undefined;
    for (workers[0..threads]) |*worker| {
        worker.* = std.Thread.spawn(.{}, threadMallocWorker, .{thread_ops}) catch @panic("建线程失败");
    }
    for (workers[0..threads]) |worker| {
        worker.join();
    }
    return @floatFromInt(nowNs(io) - begin);
}

fn report(allocator: []const u8, scenario: []const u8, size: usize, threads: usize, nanos: f64, pairs: u64) void {
    const per_pair = nanos / @as(f64, @floatFromInt(pairs));
    std.debug.print(
        "allocator={s} scenario={s} size={d} threads={d} pairs={d} ns_per_pair={d:.2}\n",
        .{ allocator, scenario, size, threads, pairs, per_pair },
    );
}

fn reportChurn(comptime which: enum { slab_mt, malloc }, heap: *slab.Heap, io: std.Io) void {
    for (sizes, churn_pairs) |size, pairs| {
        var samples: [repeats]f64 = undefined;
        for (&samples) |*sample| {
            sample.* = switch (which) {
                .slab_mt => churnSlab(heap, size, pairs, io),
                .malloc => churnMalloc(size, pairs, io),
            };
        }
        report(@tagName(which), "churn", size, 1, median(&samples), pairs);
    }
}

fn reportBatch(comptime which: enum { slab_mt, malloc }, heap: *slab.Heap, io: std.Io) void {
    var samples: [repeats]f64 = undefined;
    for (&samples) |*sample| {
        sample.* = switch (which) {
            .slab_mt => batchSlab(heap, io),
            .malloc => batchMalloc(io),
        };
    }
    report(@tagName(which), "batch", batch_size, 1, median(&samples), @as(u64, batch_blocks) * batch_rounds);
}

fn reportThreads(comptime which: enum { slab_mt, malloc }, pool: *slab.Pool, io: std.Io) void {
    for (thread_counts) |threads| {
        var samples: [repeats]f64 = undefined;
        for (&samples) |*sample| {
            sample.* = switch (which) {
                .slab_mt => threadsSlab(pool, threads, io),
                .malloc => threadsMalloc(threads, io),
            };
        }
        report(@tagName(which), "threads", 64, threads, median(&samples), thread_ops * threads);
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    var pool = try slab.Pool.init(init.gpa, 64 * 1024 * 1024, .{ .max_heaps = 512 });
    defer pool.deinit();

    const heap = try pool.acquireHeap();
    reportChurn(.slab_mt, heap, io);
    reportChurn(.malloc, heap, io);
    reportBatch(.slab_mt, heap, io);
    reportBatch(.malloc, heap, io);
    reportThreads(.slab_mt, &pool, io);
    reportThreads(.malloc, &pool, io);
}
