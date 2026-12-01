// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! slab 与 libc malloc 的自计时基准: 同一台机器、同一批负载, 只做相对比较。
//!
//! 负载与 `labs/bench/pool/mimalloc/bench.cpp`、`labs/bench/pool/slab_c/bench.cpp` 保持一致:
//! 固定尺寸分配/释放、批量分配后整批释放、多线程各自分配/释放。计时不含内容访问,
//! 结果用 `std.mem.doNotOptimizeAway` 挡住优化消除。
//!
//! 这里走导出的 C ABI (`slab_heap_alloc` / `slab_heap_free`), 与 C11 版基准同一条调用边界;
//! 直接调模块内部 API 会被编译期内联, 与 C 列不是一个口径。

const std = @import("std");
const slab = @import("slab");

/// 与另两个 harness 相同的尺寸与迭代数
const sizes = [_]usize{ 16, 64, 256, 1024, 8192 };
const churn_pairs = [_]u64{ 2_000_000, 2_000_000, 1_000_000, 1_000_000, 200_000 };
const batch_blocks: usize = 4096;
const batch_size: usize = 256;
const batch_rounds: usize = 200;
const thread_counts = [_]usize{ 1, 2, 4, 8 };
const thread_ops: u64 = 500_000;
const repeats: usize = 5;
const capacity: u64 = 64 * 1024 * 1024;
const page_size: u64 = 65536;
const max_heaps: u32 = 512;

/// 一次分配/释放的两个端点, 都经导出函数
const Alloc = struct {
    heap: *slab.HeapHandle,

    fn take(self: Alloc, size: usize) u64 {
        var offset: u64 = 0;
        if (slab.slab_heap_alloc(self.heap, size, &offset) != 0) {
            @panic("slab 分配失败");
        }
        return offset;
    }

    fn give(self: Alloc, offset: u64) void {
        if (slab.slab_heap_free(self.heap, offset) != 0) {
            @panic("slab 释放失败");
        }
    }
};

fn nowNs(io: std.Io) i96 {
    return std.Io.Clock.now(.awake, io).nanoseconds;
}

fn median(samples: *[repeats]f64) f64 {
    std.mem.sort(f64, samples, {}, std.sort.asc(f64));
    return samples[repeats / 2];
}

fn churnSlab(alloc: Alloc, size: usize, pairs: u64, io: std.Io) f64 {
    const begin = nowNs(io);
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const offset = alloc.take(size);
        std.mem.doNotOptimizeAway(offset);
        alloc.give(offset);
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

fn batchSlab(alloc: Alloc, io: std.Io) f64 {
    var handles: [batch_blocks]u64 = undefined;
    const begin = nowNs(io);
    var round: usize = 0;
    while (round < batch_rounds) : (round += 1) {
        for (&handles) |*handle| {
            handle.* = alloc.take(batch_size);
        }
        for (handles) |handle| {
            alloc.give(handle);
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

fn threadWorker(pool: *slab.Handle, pairs: u64) void {
    var code: c_int = 0;
    const handle = slab.slab_heap_new(pool, &code) orelse @panic("领线程堆失败");
    defer slab.slab_heap_destroy(handle);
    const alloc: Alloc = .{ .heap = handle };
    var index: u64 = 0;
    while (index < pairs) : (index += 1) {
        const offset = alloc.take(64);
        std.mem.doNotOptimizeAway(offset);
        alloc.give(offset);
    }
}

fn threadsSlab(pool: *slab.Handle, threads: usize, io: std.Io) f64 {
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

fn reportChurn(comptime which: enum { slab, malloc }, alloc: Alloc, io: std.Io) void {
    for (sizes, churn_pairs) |size, pairs| {
        var samples: [repeats]f64 = undefined;
        for (&samples) |*sample| {
            sample.* = switch (which) {
                .slab => churnSlab(alloc, size, pairs, io),
                .malloc => churnMalloc(size, pairs, io),
            };
        }
        report(@tagName(which), "churn", size, 1, median(&samples), pairs);
    }
}

fn reportBatch(comptime which: enum { slab, malloc }, alloc: Alloc, io: std.Io) void {
    var samples: [repeats]f64 = undefined;
    for (&samples) |*sample| {
        sample.* = switch (which) {
            .slab => batchSlab(alloc, io),
            .malloc => batchMalloc(io),
        };
    }
    report(@tagName(which), "batch", batch_size, 1, median(&samples), @as(u64, batch_blocks) * batch_rounds);
}

fn reportThreads(comptime which: enum { slab, malloc }, pool: *slab.Handle, io: std.Io) void {
    for (thread_counts) |threads| {
        var samples: [repeats]f64 = undefined;
        for (&samples) |*sample| {
            sample.* = switch (which) {
                .slab => threadsSlab(pool, threads, io),
                .malloc => threadsMalloc(threads, io),
            };
        }
        report(@tagName(which), "threads", 64, threads, median(&samples), thread_ops * threads);
    }
}

/// 一次进程只测一个分配器: 同一进程里连着跑几个, 后跑的会被先跑的预热/频率状态影响
pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const args = try init.minimal.args.toSlice(init.arena.allocator());
    if (args.len < 2) {
        std.debug.print("用法: {s} <slab|malloc>\n", .{args[0]});
        return error.MissingAllocator;
    }
    const name = args[1];

    var code: c_int = 0;
    const pool = slab.slab_new(capacity, page_size, 3, max_heaps, &code) orelse return error.SlabInit;
    defer slab.slab_destroy(pool);
    const handle = slab.slab_heap_new(pool, &code) orelse return error.SlabHeap;
    defer slab.slab_heap_destroy(handle);
    const alloc: Alloc = .{ .heap = handle };

    if (std.mem.eql(u8, name, "slab")) {
        reportChurn(.slab, alloc, io);
        reportBatch(.slab, alloc, io);
        reportThreads(.slab, pool, io);
    } else if (std.mem.eql(u8, name, "malloc")) {
        reportChurn(.malloc, alloc, io);
        reportBatch(.malloc, alloc, io);
        reportThreads(.malloc, pool, io);
    } else {
        std.debug.print("未知分配器: {s} (可选 slab / malloc)\n", .{name});
        return error.UnknownAllocator;
    }
}
