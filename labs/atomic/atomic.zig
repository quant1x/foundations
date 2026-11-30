// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 原子操作陷阱的 Zig 侧实验: T1 锁自由退化、T2 缓存行颠簸、T3 伪共享。
//! Zig 侧没有 16 字节结构体原子: `@atomic*` 只接受 bool / int / float / enum / packed struct / pointer。

const std = @import("std");

const iterations: u64 = 2_000_000;
const repeats: usize = 5;

/// T3 的三种步长: 紧邻 8 字节 / 64 字节对齐 / 128 字节对齐。
const Adjacent = struct {
    value: std.atomic.Value(u64),
};

const Line64 = struct {
    value: std.atomic.Value(u64) align(64),
};

const Line128 = struct {
    value: std.atomic.Value(u64) align(128),
};

fn nowNs(io: std.Io) i96 {
    return std.Io.Clock.now(.awake, io).nanoseconds;
}

fn slotWorker(comptime Slot: type, cells: []Slot, index: usize) void {
    const counter = &cells[index].value;
    var round: u64 = 0;
    while (round < iterations) : (round += 1) {
        _ = counter.fetchAdd(1, .monotonic);
    }
}

fn worker(counters: []std.atomic.Value(u64), slots: usize, index: usize) void {
    const counter = &counters[if (slots == 1) 0 else index % slots];
    var round: u64 = 0;
    while (round < iterations) : (round += 1) {
        _ = counter.fetchAdd(1, .monotonic);
    }
}

fn measure(io: std.Io, allocator: std.mem.Allocator, slots: usize, threads: usize) !f64 {
    const counters = try allocator.alloc(std.atomic.Value(u64), slots);
    defer allocator.free(counters);
    for (counters) |*counter| {
        counter.* = std.atomic.Value(u64).init(0);
    }
    const workers = try allocator.alloc(std.Thread, threads);
    defer allocator.free(workers);
    const begin = nowNs(io);
    for (workers, 0..) |*slot, index| {
        slot.* = try std.Thread.spawn(.{}, worker, .{ counters, slots, index });
    }
    for (workers) |thread| {
        thread.join();
    }
    const elapsed: f64 = @floatFromInt(nowNs(io) - begin);
    return @as(f64, @floatFromInt(iterations * threads)) * 1e9 / elapsed;
}

fn measureSlots(
    comptime Slot: type,
    io: std.Io,
    allocator: std.mem.Allocator,
    threads: usize,
) !f64 {
    const cells = try allocator.alloc(Slot, threads);
    defer allocator.free(cells);
    for (cells) |*cell| {
        cell.* = .{ .value = std.atomic.Value(u64).init(0) };
    }
    const workers = try allocator.alloc(std.Thread, threads);
    defer allocator.free(workers);
    const begin = nowNs(io);
    for (workers, 0..) |*slot, index| {
        slot.* = try std.Thread.spawn(.{}, slotWorker, .{ Slot, cells, index });
    }
    for (workers) |thread| {
        thread.join();
    }
    const elapsed: f64 = @floatFromInt(nowNs(io) - begin);
    return @as(f64, @floatFromInt(iterations * threads)) * 1e9 / elapsed;
}

fn sorted(samples: *[repeats]f64) void {
    std.mem.sort(f64, samples, {}, std.sort.asc(f64));
}

fn report(tag: []const u8, io: std.Io, allocator: std.mem.Allocator, slots: usize, threads: usize) !void {
    var samples: [repeats]f64 = undefined;
    for (&samples) |*sample| {
        sample.* = try measure(io, allocator, slots, threads);
    }
    sorted(&samples);
    const median = samples[repeats / 2];
    std.debug.print(
        "{s} type=native slots={d} threads={d} median_ops={d:.0} min_ops={d:.0} ns_per_op={d:.2} runs={d}\n",
        .{ tag, slots, threads, median, samples[0], 1e9 / median, repeats },
    );
}

fn reportSlots(
    comptime Slot: type,
    tag: []const u8,
    layout: []const u8,
    io: std.Io,
    allocator: std.mem.Allocator,
    threads: usize,
) !void {
    var samples: [repeats]f64 = undefined;
    for (&samples) |*sample| {
        sample.* = try measureSlots(Slot, io, allocator, threads);
    }
    sorted(&samples);
    const median = samples[repeats / 2];
    std.debug.print(
        "{s} layout={s} threads={d} median_ops={d:.0} min_ops={d:.0} ns_per_op={d:.2} runs={d}\n",
        .{ tag, layout, threads, median, samples[0], 1e9 / median, repeats },
    );
}

const Node = struct {
    value: i32,
    next: ?usize,
};

/// 单线程可控交错复刻 ABA: 慢线程读到栈顶之后, 快线程 pop 两次再把旧节点 push 回来。
fn abaDemo(versioned: bool) void {
    var nodes = [_]Node{
        .{ .value = 1, .next = null },
        .{ .value = 2, .next = 0 },
        .{ .value = 3, .next = 1 },
    };
    var top: usize = 2;
    var version: u64 = 0;

    const expected = top;
    const expected_next = nodes[top].next;
    const seen_version = version;

    top = nodes[top].next orelse unreachable;
    version += 1;
    top = nodes[top].next orelse unreachable;
    version += 1;
    nodes[2].next = top;
    top = 2;
    version += 1;

    const matched = if (versioned) top == expected and version == seen_version else top == expected;
    if (matched) {
        top = expected_next orelse unreachable;
    }
    std.debug.print("T4 aba versioned={d} stale_cas_ok={d} top_value={d}\n", .{
        @intFromBool(versioned),
        @intFromBool(matched),
        nodes[top].value,
    });
}

fn casWorker(comptime weak: bool, counter: *std.atomic.Value(u64), failures: *std.atomic.Value(u64)) void {
    const per_thread: usize = 200_000;
    var round: usize = 0;
    while (round < per_thread) : (round += 1) {
        var expected = counter.load(.monotonic);
        while (true) {
            const desired = expected + 1;
            const outcome = if (weak)
                counter.cmpxchgWeak(expected, desired, .monotonic, .monotonic)
            else
                counter.cmpxchgStrong(expected, desired, .monotonic, .monotonic);
            if (outcome == null) {
                break;
            }
            expected = outcome.?;
            _ = failures.fetchAdd(1, .monotonic);
        }
    }
}

/// 8 线程各自把同一个计数器加 20 万次, 统计 CAS 失败次数; 弱 CAS 允许伪失败。
fn casRetries(comptime weak: bool) !void {
    const threads: usize = 8;
    var counter = std.atomic.Value(u64).init(0);
    var failures = std.atomic.Value(u64).init(0);
    var workers: [threads]std.Thread = undefined;
    for (&workers) |*slot| {
        slot.* = try std.Thread.spawn(.{}, casWorker, .{ weak, &counter, &failures });
    }
    for (workers) |handle| {
        handle.join();
    }
    const successes: f64 = @floatFromInt(threads * 200_000);
    const failed: f64 = @floatFromInt(failures.load(.monotonic));
    std.debug.print("T4 cas mode={s} successes={d:.0} failures={d:.0} attempts_per_success={d:.2}\n", .{
        if (weak) "weak" else "strong",
        successes,
        failed,
        (successes + failed) / successes,
    });
}

const Ordering = enum { relaxed, acquire_release };

/// T5: 生产者-消费者, ping-pong 一次一轮, 避免"数据被下一次覆盖"带来的假失败。
fn orderingDemo(comptime mode: Ordering) !void {
    const rounds: u32 = 50_000;
    const load_order: std.builtin.AtomicOrder = if (mode == .acquire_release) .acquire else .monotonic;
    const store_order: std.builtin.AtomicOrder = if (mode == .acquire_release) .release else .monotonic;
    var flag = std.atomic.Value(u32).init(0);
    var ack = std.atomic.Value(u32).init(0);
    var left = std.atomic.Value(u32).init(0);
    var right = std.atomic.Value(u32).init(0);
    var mismatches = std.atomic.Value(u32).init(0);

    const consumer = try std.Thread.spawn(.{}, struct {
        fn run(
            f: *std.atomic.Value(u32),
            a: *std.atomic.Value(u32),
            l: *std.atomic.Value(u32),
            r: *std.atomic.Value(u32),
            m: *std.atomic.Value(u32),
            comptime load: std.builtin.AtomicOrder,
            comptime store: std.builtin.AtomicOrder,
        ) void {
            var round: u32 = 1;
            while (round <= rounds) : (round += 1) {
                while (f.load(load) != round) {
                    std.Thread.yield() catch {};
                }
                const left_value = l.load(.monotonic);
                const right_value = r.load(.monotonic);
                if (left_value != round or right_value != round * 2) {
                    _ = m.fetchAdd(1, .monotonic);
                }
                a.store(round, store);
            }
        }
    }.run, .{ &flag, &ack, &left, &right, &mismatches, load_order, store_order });

    var round: u32 = 1;
    while (round <= rounds) : (round += 1) {
        left.store(round, .monotonic);
        right.store(round * 2, .monotonic);
        flag.store(round, store_order);
        while (ack.load(load_order) != round) {
            std.Thread.yield() catch {};
        }
    }
    consumer.join();
    std.debug.print("T5 ordering mode={s} mismatches={d} rounds={d}\n", .{
        if (mode == .acquire_release) "release-acquire" else "relaxed",
        mismatches.load(.monotonic),
        rounds,
    });
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const allocator = init.gpa;
    std.debug.print("T1 wide16 unsupported reason=@atomic 内建不接受 16 字节结构体\n", .{});
    std.debug.print("T3 stride adjacent={d} line64={d} line128={d}\n", .{
        @sizeOf(Adjacent),
        @sizeOf(Line64),
        @sizeOf(Line128),
    });

    for ([_]usize{ 1, 64 }) |slots| {
        for ([_]usize{ 1, 8 }) |threads| {
            try report("T1", io, allocator, slots, threads);
        }
    }
    for ([_]usize{ 2, 4, 8 }) |threads| {
        try report("T2", io, allocator, 1, threads);
    }
    try reportSlots(Adjacent, "T3", "adjacent", io, allocator, 8);
    try reportSlots(Line64, "T3", "pad64", io, allocator, 8);
    try reportSlots(Line128, "T3", "pad128", io, allocator, 8);
    abaDemo(false);
    abaDemo(true);
    try casRetries(false);
    try casRetries(true);
    try orderingDemo(.relaxed);
    try orderingDemo(.acquire_release);
}
