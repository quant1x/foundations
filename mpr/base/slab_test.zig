// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 每线程堆 slab 内存池的用例: 分级、页内链、远程释放、空页回收、多线程压力。

const std = @import("std");
const slab = @import("slab.zig");

const Pool = slab.Pool;

fn makePool(capacity: usize, page_size: usize) !Pool {
    return Pool.init(std.testing.allocator, capacity, .{ .page_size = page_size });
}

/// 槽宽为 `size` 的尺寸类下标
fn slotOf(stats: *const slab.Stats, size: u64) usize {
    for (0..stats.nclasses) |slot| {
        if (stats.class_size[slot] == size) {
            return slot;
        }
    }
    return std.math.maxInt(usize);
}

test "init rejects invalid arguments" {
    const allocator = std.testing.allocator;
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 0, .{}));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 4097, .{}));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 4096, .{ .page_size = 1000 }));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 4096, .{ .page_size = 256 }));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 4096, .{ .page_size = 131072 }));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 65536, .{ .min_shift = 2 }));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 65536, .{ .min_shift = 16 }));
    try std.testing.expectError(error.InvalidSize, Pool.init(allocator, 4096, .{ .max_heaps = 0 }));
}

test "default page is 64 KiB" {
    var pool = try Pool.init(std.testing.allocator, 1024 * 1024, .{});
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    try std.testing.expectEqual(@as(usize, 65536), pool.page_size);
    try std.testing.expectEqual(@as(u64, 0), try heap.alloc(8));
    try std.testing.expectEqual(@as(u64, 65536), try heap.alloc(16));
}

test "small classes and alignment" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    const offsets = [_]u64{
        try heap.alloc(8),
        try heap.alloc(8),
        try heap.alloc(16),
        try heap.alloc(24),
        try heap.alloc(2048),
        try heap.alloc(2049),
        try heap.alloc(6000),
    };
    try std.testing.expectEqual([7]u64{ 0, 8, 4096, 8192, 12288, 16384, 24576 }, offsets);

    const stats = pool.stats();
    try std.testing.expectEqual(@as(u64, 9), stats.pages_free);
    try std.testing.expectEqual(@as(u64, 14400), stats.bytes_used);
    try std.testing.expectEqual(@as(u32, 1), stats.heaps_used);
    try std.testing.expectEqual(@as(u64, 512), stats.class_total[0]);
    try std.testing.expectEqual(@as(u64, 2), stats.class_used[0]);
    try std.testing.expectEqual(@as(u64, 1), stats.class_used[slotOf(&stats, 2048)]);
}

test "heap slots are reused and reset reclaims them" {
    var pool = try Pool.init(std.testing.allocator, 1024 * 1024, .{ .max_heaps = 2 });
    defer pool.deinit();

    const first = try pool.acquireHeap();
    const second = try pool.acquireHeap();
    try std.testing.expectError(error.NoHeap, pool.acquireHeap());
    try std.testing.expectEqual(@as(u32, 2), pool.stats().heaps_used);

    // 归还后可以再领, 拿到的是同一个堆槽 (页链继续复用)
    pool.releaseHeap(first);
    try std.testing.expectEqual(@as(u32, 1), pool.stats().heaps_used);
    const reused = try pool.acquireHeap();
    try std.testing.expectEqual(first.id, reused.id);
    try std.testing.expectEqual(@as(u32, 2), pool.stats().heaps_used);
    _ = second;

    // reset 把堆全部收回, 并发号重新从 0 开始
    pool.reset();
    try std.testing.expectEqual(@as(u32, 0), pool.stats().heaps_used);
    const fresh = try pool.acquireHeap();
    try std.testing.expectEqual(@as(u64, 0), try fresh.alloc(8));
}

test "blocks are aligned for max_align_t" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    // 8 字节以上必须 16 对齐, 否则放不下 long double / SSE 类型
    var size: usize = 1;
    while (size <= 2048) : (size += 1) {
        const offset = try heap.alloc(size);
        const want: u64 = if (size <= 8) 8 else 16;
        try std.testing.expectEqual(@as(u64, 0), offset % want);
        try heap.free(offset);
    }
}

test "dense classes keep slack under 1.25x" {
    var pool = try Pool.init(std.testing.allocator, 4 * 1024 * 1024, .{});
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    const stats = pool.stats();
    try std.testing.expect(stats.nclasses >= 40);
    try std.testing.expectEqual(@as(u64, 32768), stats.class_size[stats.nclasses - 1]);

    var previous: u64 = 0;
    for (0..stats.nclasses) |slot| {
        const size = stats.class_size[slot];
        try std.testing.expect(size > previous);
        // 64 字节以上相邻档位不超过 1.25 倍
        if (size > 64) {
            try std.testing.expect(size * 4 <= (previous + 1) * 5);
        }
        previous = size;

        // 请求恰好等于槽宽时落到该尺寸类
        _ = try heap.alloc(size);
        try std.testing.expectEqual(@as(u64, 1), pool.stats().class_used[slot]);
    }
}

test "class exhaustion and slot reuse" {
    var pool = try makePool(512, 512);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    var index: u64 = 0;
    while (index < 64) : (index += 1) {
        try std.testing.expectEqual(index * 8, try heap.alloc(1));
    }
    try std.testing.expectError(error.OutOfMemory, heap.alloc(8));

    try heap.free(40);
    try std.testing.expectEqual(@as(u64, 40), try heap.alloc(8));
    try heap.free(0);
    try std.testing.expectEqual(@as(u64, 0), try heap.alloc(8));
}

test "empty page is reclaimed" {
    var pool = try makePool(512, 512);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    var offsets: [64]u64 = undefined;
    for (&offsets) |*offset| {
        offset.* = try heap.alloc(8);
    }
    for (offsets) |offset| {
        try heap.free(offset);
    }
    try std.testing.expectEqual(@as(u32, 0), pool.stats().pages_free);

    // 没有空闲页时, 空页被回收再绑定到另一个尺寸类
    try std.testing.expectEqual(@as(u64, 0), try heap.alloc(16));
    try std.testing.expectEqual(@as(u32, 0), pool.stats().pages_free);
}

test "invalid pointers are rejected" {
    var pool = try makePool(16384, 4096);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    const small = try heap.alloc(16);
    try std.testing.expectError(error.InvalidPointer, heap.free(small + 8));
    try std.testing.expectError(error.InvalidPointer, heap.free(16384));

    const span = try heap.alloc(6000);
    try std.testing.expectError(error.InvalidPointer, heap.free(span + 4096));
    try std.testing.expectError(error.InvalidPointer, heap.free(span + 100));
    try heap.free(span);
}

test "buddy splits and merges at the stack head" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    const first = try heap.alloc(5000);
    const second = try heap.alloc(5000);
    try std.testing.expectEqual(@as(u64, 0), first);
    try std.testing.expectEqual(@as(u64, 8192), second);

    try heap.free(first);
    try heap.free(second);
    try std.testing.expectEqual(@as(u32, 16), pool.stats().pages_free);

    const merged = try heap.alloc(16000);
    try std.testing.expectEqual(@as(u64, 0), merged);
    try heap.free(merged);
}

test "cross-thread free is collected by the owner" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();
    const owner = try pool.acquireHeap();
    const other = try pool.acquireHeap();

    // 整页 512 个 8 字节槽全部占满, 再由另一个线程逐个释放
    var offsets: [512]u64 = undefined;
    for (&offsets) |*offset| {
        offset.* = try owner.alloc(8);
    }
    try std.testing.expectEqual(@as(u64, 4096), pool.stats().bytes_used);
    for (offsets) |offset| {
        try other.free(offset);
    }

    // 属主再分配时从远程链收编, 复用的就是刚释放的整页
    var reused: [512]u64 = undefined;
    for (&reused) |*offset| {
        offset.* = try owner.alloc(8);
    }
    std.mem.sort(u64, reused[0..], {}, std.sort.asc(u64));
    for (reused, 0..) |offset, index| {
        try std.testing.expectEqual(@as(u64, index) * 8, offset);
    }
    for (reused) |offset| {
        try owner.free(offset);
    }
    try std.testing.expectEqual(@as(u64, 0), pool.stats().bytes_used);
}

test "reset restores the whole pool" {
    var pool = try makePool(16384, 8192);
    defer pool.deinit();
    const heap = try pool.acquireHeap();

    _ = try heap.alloc(8);
    _ = try heap.alloc(3000);
    _ = try heap.alloc(8);
    pool.reset();

    const stats = pool.stats();
    try std.testing.expectEqual(@as(u64, 0), stats.bytes_used);
    try std.testing.expectEqual(@as(u32, 2), stats.pages_free);
    for (0..stats.nclasses) |slot| {
        try std.testing.expectEqual(@as(u64, 0), stats.class_used[slot]);
    }

    try std.testing.expectEqual(@as(u64, 0), try heap.alloc(8));
    pool.reset();
    pool.reset();
    try std.testing.expectEqual(@as(u64, 0), pool.stats().bytes_used);
}

fn uniqueWorker(pool: *Pool, out: []u64) void {
    const heap = pool.acquireHeap() catch @panic("领线程堆失败");
    for (out) |*slot| {
        slot.* = heap.alloc(64) catch @panic("唯一性用例分配失败");
    }
}

test "concurrent allocations are unique" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();

    const threads = 4;
    const per_thread = 100;
    var results: [threads][per_thread]u64 = undefined;
    var workers: [threads]std.Thread = undefined;
    for (0..threads) |index| {
        workers[index] = try std.Thread.spawn(.{}, uniqueWorker, .{ &pool, results[index][0..] });
    }
    for (workers) |worker| {
        worker.join();
    }

    var all: [threads * per_thread]u64 = undefined;
    var count: usize = 0;
    for (results) |row| {
        for (row) |offset| {
            all[count] = offset;
            count += 1;
        }
    }
    std.mem.sort(u64, all[0..], {}, std.sort.asc(u64));
    for (all[0..], 0..) |offset, index| {
        try std.testing.expect(offset % 64 == 0);
        try std.testing.expect(offset + 64 <= pool.capacity);
        if (index > 0) {
            try std.testing.expect(offset > all[index - 1]);
        }
    }

    const heap = try pool.acquireHeap();
    for (all[0..]) |offset| {
        try heap.free(offset);
    }
    try std.testing.expectEqual(@as(u64, 0), pool.stats().bytes_used);
}

const Rng = struct {
    state: u64,

    fn init(seed: u64) Rng {
        return .{ .state = seed | 1 };
    }

    fn next(self: *Rng) u64 {
        var x = self.state;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.state = x;
        return x;
    }
};

fn patternFill(pool: *Pool, offset: u64, size: usize, tag: u8, buffer: []u8) void {
    for (buffer[0..size], 0..) |*byte, index| {
        byte.* = tag ^ @as(u8, @truncate(index *% 31));
    }
    pool.write(offset, buffer[0..size]) catch @panic("压力用例写入失败");
}

fn patternCheck(pool: *Pool, offset: u64, size: usize, tag: u8, buffer: []u8) void {
    pool.read(offset, buffer[0..size]) catch @panic("压力用例读取失败");
    for (buffer[0..size], 0..) |byte, index| {
        if (byte != (tag ^ @as(u8, @truncate(index *% 31)))) {
            @panic("压力用例内容被覆盖");
        }
    }
}

fn stressWorker(pool: *Pool, seed: u64, tag: u8) void {
    const heap = pool.acquireHeap() catch @panic("领线程堆失败");
    const capacity: usize = 64;
    var live: [capacity]u64 = undefined;
    var sizes: [capacity]usize = undefined;
    var count: usize = 0;
    var rng = Rng.init(seed);
    var buffer: [9000]u8 = undefined;
    var step: usize = 0;
    while (step < 3000) : (step += 1) {
        if (count > 0 and (count == capacity or rng.next() % 3 == 0)) {
            const pick = rng.next() % count;
            patternCheck(pool, live[pick], sizes[pick], tag, &buffer);
            heap.free(live[pick]) catch @panic("压力用例释放失败");
            count -= 1;
            live[pick] = live[count];
            sizes[pick] = sizes[count];
            continue;
        }
        const size = 1 + @as(usize, @intCast(rng.next() % 9000));
        const offset = heap.alloc(size) catch {
            if (count == 0) {
                continue;
            }
            const pick = rng.next() % count;
            patternCheck(pool, live[pick], sizes[pick], tag, &buffer);
            heap.free(live[pick]) catch @panic("压力用例释放失败");
            count -= 1;
            live[pick] = live[count];
            sizes[pick] = sizes[count];
            continue;
        };
        patternFill(pool, offset, size, tag, &buffer);
        live[count] = offset;
        sizes[count] = size;
        count += 1;
    }
    while (count > 0) {
        count -= 1;
        patternCheck(pool, live[count], sizes[count], tag, &buffer);
        heap.free(live[count]) catch @panic("压力用例释放失败");
    }
}

test "concurrent stress keeps contents intact" {
    var pool = try makePool(65536, 4096);
    defer pool.deinit();

    const threads = 8;
    var workers: [threads]std.Thread = undefined;
    for (0..threads) |index| {
        workers[index] = try std.Thread.spawn(.{}, stressWorker, .{ &pool, @as(u64, index) + 1, @as(u8, @intCast(index)) });
    }
    for (workers) |worker| {
        worker.join();
    }

    const stats = pool.stats();
    try std.testing.expectEqual(@as(u64, 0), stats.bytes_used);
    for (0..stats.nclasses) |slot| {
        try std.testing.expectEqual(@as(u64, 0), stats.class_used[slot]);
    }
}
