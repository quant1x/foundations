// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 页存储的对等用例, 与 Python spec 同一份金样本。
//!
//! 运行: `zig test panshi/wal/wal_test.zig` 或 `zig build test`。

const std = @import("std");
const testing = std.testing;

const wal = @import("wal.zig");
const log_mod = @import("log.zig");
const reader_mod = @import("reader.zig");
const store_mod = @import("store.zig");
const lock_mod = @import("lock.zig");

const WalLog = log_mod.WalLog;
const WalReader = reader_mod.WalReader;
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

fn truncateWal(io_arg: std.Io, allocator: std.mem.Allocator, root: []const u8, durable: u64, segment_size: u64) !void {
    var wal_buf: [160]u8 = undefined;
    const wal_path = try std.fmt.bufPrint(&wal_buf, "{s}/wal", .{root});
    const dir = try std.Io.Dir.cwd().openDir(io_arg, wal_path, .{ .iterate = true });
    defer dir.close(io_arg);
    const segments = try wal.listSegments(io_arg, allocator, dir);
    defer allocator.free(segments);
    for (segments) |segno| {
        var path_buf: [200]u8 = undefined;
        const path = try std.fmt.bufPrint(&path_buf, "{s}/{s}", .{ wal_path, wal.segmentFilename(segno) });
        const base = segno * segment_size;
        if (base >= durable) {
            try std.Io.Dir.cwd().deleteFile(io_arg, path);
        } else {
            var file = try wal.File.open(io_arg, path);
            try file.truncate(durable - base);
            file.close();
        }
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

fn testStoreId() wal.StoreId {
    var id = std.mem.zeroes(wal.StoreId);
    id[0] = 1;
    id[1] = 2;
    id[2] = 3;
    return id;
}

fn resetWorkspace(buf: []u8, name: []const u8) ![]const u8 {
    const root = try std.fmt.bufPrint(buf, "temp/wal/zig-{s}", .{name});
    std.Io.Dir.cwd().deleteTree(io, root) catch {};
    try std.Io.Dir.cwd().createDirPath(io, root);
    return root;
}

fn expectFailure(result: anytype, expected: anyerror) !void {
    if (result) |_| {
        return error.TestUnexpectedResult;
    } else |err| {
        try testing.expectEqual(expected, err);
    }
}

fn fillPage(page: []u8, value: u8) void {
    @memset(page, value);
}

fn pagePayload(allocator: std.mem.Allocator, pgno: u32, value: u8, page_size: u32) ![]u8 {
    const payload = try allocator.alloc(u8, 8 + page_size);
    @memset(payload, value);
    wal.writeU32(payload, 0, pgno);
    return payload;
}

fn sha256Hex(data: []const u8) [64]u8 {
    var digest: [32]u8 = undefined;
    std.crypto.hash.sha2.Sha256.hash(data, &digest, .{});
    return std.fmt.bytesToHex(digest, .lower);
}

test "crc32c 向量与分段" {
    try testing.expectEqual(@as(u32, 0xE3069283), wal.crc32c("123456789", 0));
    const text = "123456789";
    const head = wal.crc32c(text[0..4], 0);
    try testing.expectEqual(wal.crc32c(text, 0), wal.crc32c(text[4..], head));
}

test "对齐、段号与文件名" {
    try testing.expectEqual(@as(u64, 8), wal.alignUp(1, @as(u64, wal.ALIGNMENT)));
    try testing.expectEqual(@as(u64, 8), wal.alignUp(8, @as(u64, wal.ALIGNMENT)));
    try testing.expectEqual(@as(u64, 40), wal.alignUp(33, @as(u64, wal.ALIGNMENT)));
    try testing.expectEqual(@as(u64, 0), wal.segmentOf(0, 1 << 20));
    try testing.expectEqual(@as(u64, 1), wal.segmentOf(1 << 20, 1 << 20));
    try testing.expectEqual(@as(u64, 2 << 20), wal.segmentBase(2, 1 << 20));

    const name = wal.segmentFilename(0);
    try testing.expectEqualStrings("0000000000000000.wal", &name);
    try testing.expectEqual(@as(?u64, 0x1234), wal.parseSegmentFilename(&wal.segmentFilename(0x1234)));
    try testing.expectEqual(@as(?u64, null), wal.parseSegmentFilename("000000000000000A.wal"));
    try testing.expectEqual(@as(?u64, null), wal.parseSegmentFilename("0000000000000000.walx"));
    try testing.expectEqual(@as(?u64, null), wal.parseSegmentFilename("000000000000000g.wal"));
    try testing.expectEqual(@as(?u64, null), wal.parseSegmentFilename("1.wal"));

    try testing.expectEqual(@as(u64, 552), wal.recordSize(512));
    try testing.expectEqual(@as(u64, 4136), wal.maxRecordSize(4096));
}

test "尺寸校验" {
    try wal.validatePageSize(512);
    try wal.validatePageSize(4096);
    try wal.validatePageSize(65536);
    try expectFailure(wal.validatePageSize(1000), error.Size);
    try expectFailure(wal.validatePageSize(256), error.Size);
    try expectFailure(wal.validatePageSize(131072), error.Size);
    try wal.validateSegmentSize(1 << 20, 4096);
    try expectFailure(wal.validateSegmentSize(3 << 20, 4096), error.Size);
    try expectFailure(wal.validateSegmentSize(1 << 20, 3000), error.Size);
}

test "段头编解码" {
    const header = wal.SegmentHeader{
        .segno = 3,
        .generation = 2,
        .base_lsn = wal.segmentBase(3, 1 << 20),
        .segment_size = 1 << 20,
        .page_size = 512,
        .store_id = testStoreId(),
    };
    const encoded = try wal.encodeSegmentHeader(header);
    const decoded = try wal.decodeSegmentHeader(&encoded);
    try testing.expectEqual(header.segno, decoded.segno);
    try testing.expectEqual(header.generation, decoded.generation);
    try testing.expectEqual(header.base_lsn, decoded.base_lsn);
    try testing.expectEqual(header.segment_size, decoded.segment_size);
    try testing.expectEqual(header.page_size, decoded.page_size);
    try testing.expectEqualSlices(u8, &header.store_id, &decoded.store_id);
    try expectFailure(wal.decodeSegmentHeader(encoded[0..10]), error.Format);

    var broken = encoded;
    broken[0] ^= 0xFF;
    try expectFailure(wal.decodeSegmentHeader(&broken), error.Format);
    broken = encoded;
    broken[4] = wal.FORMAT_VERSION + 1;
    try expectFailure(wal.decodeSegmentHeader(&broken), error.Format);
    broken = encoded;
    broken[6] = 32;
    try expectFailure(wal.decodeSegmentHeader(&broken), error.Format);
    broken = encoded;
    broken[24] ^= 1;
    try expectFailure(wal.decodeSegmentHeader(&broken), error.Format);
    broken = encoded;
    broken[56] ^= 0xFF;
    try expectFailure(wal.decodeSegmentHeader(&broken), error.Format);
}

test "记录编解码" {
    const allocator = testing.allocator;
    const record_bytes = try wal.encodeRecord(allocator, wal.KIND_PAGE, 40, 40, "abcd");
    defer allocator.free(record_bytes);
    try testing.expectEqual(@as(usize, 40), record_bytes.len);
    const record = try wal.decodeRecord(record_bytes);
    try testing.expectEqual(@as(u32, 36), record.header.total_len);
    try testing.expectEqual(@as(u32, 4), record.header.payload_len);
    try testing.expectEqual(wal.KIND_PAGE, record.header.kind);
    try testing.expectEqual(@as(u64, 40), record.header.prev_lsn);
    try testing.expectEqual(@as(u64, 40), record.header.batch_start_lsn);
    try testing.expectEqualStrings("abcd", record.payload);

    var broken = try allocator.dupe(u8, record_bytes);
    defer allocator.free(broken);
    broken[32] ^= 0xFF;
    try expectFailure(wal.decodeRecord(broken), error.Format);
    @memcpy(broken, record_bytes);
    wal.writeU32(broken, 0, 0);
    try expectFailure(wal.decodeRecord(broken), error.Format);
    @memcpy(broken, record_bytes);
    wal.writeU32(broken, 0, 4096);
    try expectFailure(wal.decodeRecord(broken), error.Format);
    @memcpy(broken, record_bytes);
    wal.writeU32(broken, 28, 3);
    try expectFailure(wal.decodeRecord(broken), error.Format);
    try expectFailure(wal.decodeRecord(record_bytes[0..10]), error.Format);
}

test "页 0 编解码" {
    const page0 = wal.Page0Header{
        .page_size = 512,
        .page_count = 3,
        .free_head = 2,
        .free_pages = 1,
        .generation = 1,
        .segment_size = 1 << 20,
        .store_id = testStoreId(),
    };
    const encoded = try wal.encodePage0(page0);
    const decoded = try wal.decodePage0(&encoded);
    try testing.expectEqual(page0.page_size, decoded.page_size);
    try testing.expectEqual(page0.page_count, decoded.page_count);
    try testing.expectEqual(page0.free_head, decoded.free_head);
    try testing.expectEqual(page0.free_pages, decoded.free_pages);
    try testing.expectEqual(page0.segment_size, decoded.segment_size);
    try testing.expectEqualSlices(u8, &page0.store_id, &decoded.store_id);

    var broken = encoded;
    broken[0] ^= 0xFF;
    try expectFailure(wal.decodePage0(&broken), error.Format);
    broken = encoded;
    broken[4] = wal.FORMAT_VERSION + 1;
    try expectFailure(wal.decodePage0(&broken), error.Format);
    broken = encoded;
    broken[56] ^= 0xFF;
    try expectFailure(wal.decodePage0(&broken), error.Format);
    try expectFailure(wal.decodePage0(encoded[0..10]), error.Format);
}

test "金样本" {
    const allocator = testing.allocator;
    const raw = try std.Io.Dir.cwd().readFileAlloc(io, "panshi/wal/fixtures/golden.json", allocator, .limited(1 << 20));
    defer allocator.free(raw);
    const parsed = try std.json.parseFromSlice(std.json.Value, allocator, raw, .{});
    defer parsed.deinit();
    const doc = parsed.value.object;

    var config = store_mod.StoreConfig{
        .page_size = @intCast(doc.get("page_size").?.integer),
        .segment_size = @intCast(doc.get("segment_size").?.integer),
        .pool_bytes = doc.get("pool_bytes").?.integer,
        .sync = true,
    };
    config.auto_checkpoint_bytes = null;
    var store_id: wal.StoreId = undefined;
    _ = try std.fmt.hexToBytes(&store_id, doc.get("store_id").?.string);

    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "golden");
    const store = try PageStore.open(io, allocator, root, config, store_id);
    defer store.deinit();

    const fillAndCommit = struct {
        fn run(s: *PageStore, value: u8) !void {
            const tx = try s.begin();
            defer tx.deinit();
            const pgno = try tx.allocate();
            fillPage(try tx.get(pgno), value);
            _ = try tx.commit();
        }
    }.run;
    try fillAndCommit(store, 0x11);
    try fillAndCommit(store, 0x22);
    try fillAndCommit(store, 0x33);
    {
        const tx = try store.begin();
        defer tx.deinit();
        try tx.free(2);
        _ = try tx.commit();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        fillPage(try tx.get(1), 0x44);
        _ = try tx.commit();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        (try tx.get(1))[0] = 0x45;
        _ = try tx.commit();
    }
    _ = try store.checkpoint();

    var file_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&file_buf, "{s}/store.data", .{root});
    const data = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(data);
    try testing.expectEqual(@as(u64, @intCast(doc.get("data_size").?.integer)), data.len);
    try testing.expectEqualStrings(doc.get("data_sha256").?.string, &sha256Hex(data));

    for (doc.get("segments").?.array.items) |segment| {
        const name = segment.object.get("name").?.string;
        var segment_buf: [200]u8 = undefined;
        const segment_path = try std.fmt.bufPrint(&segment_buf, "{s}/wal/{s}", .{ root, name });
        const bytes = try std.Io.Dir.cwd().readFileAlloc(io, segment_path, allocator, .limited(2 << 20));
        defer allocator.free(bytes);
        try testing.expectEqualStrings(segment.object.get("sha256").?.string, &sha256Hex(bytes));
    }

    var sample_buf: [200]u8 = undefined;
    const first_path = try std.fmt.bufPrint(&sample_buf, "{s}/wal/{s}", .{ root, doc.get("segments").?.array.items[0].object.get("name").?.string });
    const first = try std.Io.Dir.cwd().readFileAlloc(io, first_path, allocator, .limited(2 << 20));
    defer allocator.free(first);
    const sample = std.fmt.bytesToHex(first[0..120], .lower);
    try testing.expectEqualStrings(doc.get("wal_header_sample").?.string, &sample);
}

test "组合金样本" {
    const allocator = testing.allocator;
    const raw = try std.Io.Dir.cwd().readFileAlloc(io, "panshi/wal/fixtures/golden_matrix.json", allocator, .limited(1 << 20));
    defer allocator.free(raw);
    const parsed = try std.json.parseFromSlice(std.json.Value, allocator, raw, .{});
    defer parsed.deinit();
    const doc = parsed.value.object;

    var config = store_mod.StoreConfig{
        .page_size = @intCast(doc.get("page_size").?.integer),
        .segment_size = @intCast(doc.get("segment_size").?.integer),
        .pool_bytes = doc.get("pool_bytes").?.integer,
        .sync = true,
    };
    config.auto_checkpoint_bytes = null;
    var store_id: wal.StoreId = undefined;
    _ = try std.fmt.hexToBytes(&store_id, doc.get("store_id").?.string);

    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "golden-matrix");
    {
        const store = try PageStore.open(io, allocator, root, config, store_id);
        for ([_]u8{ 0x11, 0x22, 0x33 }) |value| {
            const tx = try store.begin();
            defer tx.deinit();
            for (0..700) |_| {
                const pgno = try tx.allocate();
                fillPage(try tx.get(pgno), value);
            }
            _ = try tx.commit();
        }
        {
            const tx = try store.begin();
            defer tx.deinit();
            for ([_]u32{ 1, 10, 700 }) |pgno| {
                (try tx.get(pgno))[0] = 0x44;
            }
            _ = try tx.commit();
        }
        _ = try store.checkpoint();
        {
            const tx = try store.begin();
            defer tx.deinit();
            (try tx.get(1))[1] = 0x55;
            const extra = try tx.allocate();
            fillPage(try tx.get(extra), 0x66);
            _ = try tx.commit();
        }
        store.deinit();
    }

    var file_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&file_buf, "{s}/store.data", .{root});
    const data = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(4 << 20));
    defer allocator.free(data);
    try testing.expectEqualStrings(doc.get("data_sha256").?.string, &sha256Hex(data));

    const segments = doc.get("segments").?.array.items;
    for (segments) |segment| {
        const name = segment.object.get("name").?.string;
        var segment_buf: [200]u8 = undefined;
        const segment_path = try std.fmt.bufPrint(&segment_buf, "{s}/wal/{s}", .{ root, name });
        const bytes = try std.Io.Dir.cwd().readFileAlloc(io, segment_path, allocator, .limited(4 << 20));
        defer allocator.free(bytes);
        try testing.expectEqualStrings(segment.object.get("sha256").?.string, &sha256Hex(bytes));
    }

    const last_name = segments[segments.len - 1].object.get("name").?.string;
    var last_buf: [200]u8 = undefined;
    const last_path = try std.fmt.bufPrint(&last_buf, "{s}/wal/{s}", .{ root, last_name });
    var last_file = try wal.File.open(io, last_path);
    try last_file.truncate(@intCast(doc.get("crash_keep_bytes").?.integer));
    last_file.close();

    {
        const store = try PageStore.open(io, allocator, root, config, store_id);
        defer store.deinit();
        try testing.expectEqual(@as(u32, @intCast(doc.get("recovered_page_count").?.integer)), store.pageCount());
        const prefix = try store.get(1);
        defer allocator.free(prefix);
        const expected = doc.get("recovered_page_1_prefix").?.array.items;
        for (expected, 0..) |value, index| {
            try testing.expectEqual(@as(u8, @intCast(value.integer)), prefix[index]);
        }
    }
    const recovered = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(4 << 20));
    defer allocator.free(recovered);
    try testing.expectEqualStrings(doc.get("recovered_data_sha256").?.string, &sha256Hex(recovered));
}

test "事务与重开" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "transaction");
    const id = testStoreId();
    const store = try PageStore.open(io, allocator, root, testConfig(), id);
    try testing.expectEqual(@as(u32, 1), store.pageCount());
    try testing.expectEqualSlices(u8, &id, &store.storeId());

    {
        const tx = try store.begin();
        defer tx.deinit();
        const first = try tx.allocate();
        const second = try tx.allocate();
        try testing.expectEqual(@as(u32, 1), first);
        try testing.expectEqual(@as(u32, 2), second);
        fillPage(try tx.get(first), 0x11);
        fillPage(try tx.get(second), 0x22);
        try expectFailure(store.begin(), error.State);
        _ = try tx.commit();
    }
    try testing.expectEqual(@as(u32, 3), store.pageCount());
    const one = try store.get(1);
    defer allocator.free(one);
    try testing.expectEqual(@as(u8, 0x11), one[0]);
    try expectFailure(store.get(0), error.Corrupt);
    try expectFailure(store.get(3), error.Corrupt);

    {
        const tx = try store.begin();
        defer tx.deinit();
        fillPage(try tx.get(1), 0x33);
        _ = try tx.commit();
    }
    const updated = try store.get(1);
    defer allocator.free(updated);
    try testing.expectEqual(@as(u8, 0x33), updated[0]);

    {
        const tx = try store.begin();
        defer tx.deinit();
        const page = try tx.allocate();
        fillPage(try tx.get(page), 0x44);
        try tx.rollback();
        try testing.expectEqual(@as(u32, 3), store.pageCount());
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        try tx.free(1);
        _ = try tx.commit();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        try testing.expectEqual(@as(u32, 1), try tx.allocate());
        try tx.rollback();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        try expectFailure(tx.free(0), error.Corrupt);
        try expectFailure(tx.free(99), error.Corrupt);
        try tx.rollback();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        try tx.free(2);
        try expectFailure(tx.free(2), error.State);
        try expectFailure(tx.get(2), error.State);
        try tx.rollback();
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        const next = store.log.next_lsn;
        try testing.expectEqual(next, try tx.commit());
        try expectFailure(tx.allocate(), error.State);
        try expectFailure(tx.commit(), error.State);
    }
    store.deinit();

    const reopened = try PageStore.open(io, allocator, root, testConfig(), id);
    defer reopened.deinit();
    try testing.expectEqual(@as(u32, 3), reopened.pageCount());
    try testing.expect(reopened.recoveryReport().replayed_batches >= 1);
    const reread = try reopened.get(2);
    defer allocator.free(reread);
    try testing.expectEqual(@as(u8, 0x22), reread[0]);
}

test "组提交" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "group");
    const store = try PageStore.open(io, allocator, root, testConfig(), testStoreId());
    defer store.deinit();

    var pages: [4]u32 = undefined;
    {
        const tx = try store.begin();
        defer tx.deinit();
        for (&pages) |*pgno| {
            pgno.* = try tx.allocate();
        }
        _ = try tx.commit();
    }

    const Worker = struct {
        fn run(target: *PageStore, pgno: u32, index: usize, failed: *std.atomic.Value(bool)) void {
            var round: u8 = 0;
            while (round < 3) : (round += 1) {
                const tx = blk: {
                    while (true) {
                        break :blk target.begin() catch |err| {
                            if (err != error.State) {
                                failed.store(true, .seq_cst);
                                return;
                            }
                            std.Thread.yield() catch {};
                            continue;
                        };
                    }
                };
                defer tx.deinit();
                const page = tx.get(pgno) catch {
                    failed.store(true, .seq_cst);
                    return;
                };
                page[0] = @intCast((index + 1) * 10 + round);
                _ = tx.commit() catch {
                    failed.store(true, .seq_cst);
                    return;
                };
            }
        }
    };

    var failed = std.atomic.Value(bool).init(false);
    var threads: [pages.len]std.Thread = undefined;
    for (&threads, 0..) |*thread, index| {
        thread.* = try std.Thread.spawn(.{}, Worker.run, .{ store, pages[index], index, &failed });
    }
    for (&threads) |*thread| {
        thread.join();
    }
    try testing.expect(!failed.load(.seq_cst));
    for (pages, 0..) |pgno, index| {
        const data = try store.get(pgno);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, @intCast((index + 1) * 10 + 2)), data[0]);
    }
}

test "checkpoint 与自动 checkpoint" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "checkpoint");
    const id = testStoreId();
    const store = try PageStore.open(io, allocator, root, testConfig(), id);
    {
        const tx = try store.begin();
        defer tx.deinit();
        const page = try tx.allocate();
        fillPage(try tx.get(page), 0x66);
        _ = try tx.commit();
    }
    try testing.expect((try store.stats()).dirty_pages > 0);
    {
        const tx = try store.begin();
        defer tx.deinit();
        try expectFailure(store.checkpoint(), error.State);
        try tx.rollback();
    }
    const stats = try store.checkpoint();
    try testing.expect(stats.pages_written >= 1);
    try testing.expect(stats.redo_lsn > 0);
    try testing.expectEqual(@as(usize, 0), (try store.stats()).dirty_pages);
    store.deinit();

    const reopened = try PageStore.open(io, allocator, root, testConfig(), id);
    defer reopened.deinit();
    const page = try reopened.get(1);
    defer allocator.free(page);
    try testing.expectEqual(@as(u8, 0x66), page[0]);
    try testing.expect(reopened.recoveryReport().checkpoint_lsn > 0);

    var auto_buf: [128]u8 = undefined;
    const auto_root = try resetWorkspace(&auto_buf, "auto-checkpoint");
    var auto_config = testConfig();
    auto_config.auto_checkpoint_bytes = 1;
    {
        const auto_store = try PageStore.open(io, allocator, auto_root, auto_config, id);
        defer auto_store.deinit();
        const tx = try auto_store.begin();
        defer tx.deinit();
        const auto_page = try tx.allocate();
        fillPage(try tx.get(auto_page), 0x77);
        _ = try tx.commit();
        var attempts: usize = 0;
        while (attempts < 200) : (attempts += 1) {
            if ((try auto_store.stats()).checkpoint_lsn > 0) break;
            std.Io.sleep(io, .fromMilliseconds(10), .real) catch {};
        }
        const auto_stats = try auto_store.stats();
        try testing.expect(auto_stats.checkpoint_lsn > 0);
        try testing.expectEqual(@as(usize, 1), auto_stats.segment_count);
    }
    const auto_reopened = try PageStore.open(io, allocator, auto_root, auto_config, id);
    defer auto_reopened.deinit();
    const auto_page = try auto_reopened.get(1);
    defer allocator.free(auto_page);
    try testing.expectEqual(@as(u8, 0x77), auto_page[0]);
}

test "恢复幂等与撕裂尾部" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "stable");
    const id = testStoreId();
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        defer store.deinit();
        const tx = try store.begin();
        defer tx.deinit();
        const page = try tx.allocate();
        fillPage(try tx.get(page), 0x88);
        _ = try tx.commit();
    }
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        store.deinit();
    }
    var data_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&data_buf, "{s}/store.data", .{root});
    const before = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(before);
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        store.deinit();
    }
    const after = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(after);
    try testing.expectEqualSlices(u8, before, after);

    var torn_buf: [128]u8 = undefined;
    const torn_root = try resetWorkspace(&torn_buf, "torn");
    {
        const store = try PageStore.open(io, allocator, torn_root, testConfig(), id);
        defer store.deinit();
        for ([_]u8{ 0x11, 0x22 }) |value| {
            const tx = try store.begin();
            defer tx.deinit();
            const page = try tx.allocate();
            fillPage(try tx.get(page), value);
            _ = try tx.commit();
        }
    }
    var segment_buf: [200]u8 = undefined;
    const segment_path = try std.fmt.bufPrint(&segment_buf, "{s}/wal/{s}", .{ torn_root, &wal.segmentFilename(0) });
    {
        var file = try wal.File.open(io, segment_path);
        defer file.close();
        try file.truncate((try file.size()) - 5);
    }
    {
        const store = try PageStore.open(io, allocator, torn_root, testConfig(), id);
        defer store.deinit();
        try testing.expect(store.recoveryReport().torn_at != null);
        const page = try store.get(1);
        defer allocator.free(page);
        try testing.expectEqual(@as(u8, 0x11), page[0]);
        try testing.expectEqual(@as(u32, 2), store.pageCount());
    }
}

test "身份不匹配与缺文件" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "identity");
    const id = testStoreId();
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        store.deinit();
    }
    var wrong_page = testConfig();
    wrong_page.page_size = 1024;
    try expectFailure(PageStore.open(io, allocator, root, wrong_page, id), error.Format);
    var wrong_segment = testConfig();
    wrong_segment.segment_size = 2 << 20;
    try expectFailure(PageStore.open(io, allocator, root, wrong_segment, id), error.Format);
    var other = id;
    other[0] = 9;
    try expectFailure(PageStore.open(io, allocator, root, testConfig(), other), error.Format);

    var pool_buf: [128]u8 = undefined;
    const pool_root = try resetWorkspace(&pool_buf, "bad-pool");
    var bad_pool = testConfig();
    bad_pool.pool_bytes = 0;
    try expectFailure(PageStore.open(io, allocator, pool_root, bad_pool, id), error.Size);

    var orphan_buf: [128]u8 = undefined;
    const orphan_root = try resetWorkspace(&orphan_buf, "orphan");
    {
        const store = try PageStore.open(io, allocator, orphan_root, testConfig(), id);
        store.deinit();
    }
    var data_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&data_buf, "{s}/store.data", .{orphan_root});
    try std.Io.Dir.cwd().deleteFile(io, data_path);
    try expectFailure(PageStore.open(io, allocator, orphan_root, testConfig(), id), error.Corrupt);

    var truncated_buf: [128]u8 = undefined;
    const truncated_root = try resetWorkspace(&truncated_buf, "truncated");
    {
        const store = try PageStore.open(io, allocator, truncated_root, testConfig(), id);
        store.deinit();
    }
    var truncated_path_buf: [160]u8 = undefined;
    const truncated_path = try std.fmt.bufPrint(&truncated_path_buf, "{s}/store.data", .{truncated_root});
    var file = try wal.File.open(io, truncated_path);
    defer file.close();
    try file.truncate(100);
    try expectFailure(PageStore.open(io, allocator, truncated_root, testConfig(), id), error.Corrupt);
}

test "日志与扫描" {
    const allocator = testing.allocator;
    const id = testStoreId();
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "reader-write");

    {
        const reader = try WalReader.init(io, allocator, root, 512, 1 << 20, id);
        var scan = try reader.scan(0);
        defer scan.deinit();
        try testing.expectEqual(@as(u64, 0), scan.end_lsn);
        try testing.expectEqual(@as(usize, 0), scan.records.len);
        try testing.expect(scan.lastCheckpoint() == null);
    }

    var log = try WalLog.init(io, allocator, root, 512, 1 << 20, id, 1);
    defer log.deinit();
    try testing.expectEqual(@as(usize, 1), try log.segmentCount());
    try testing.expectEqual(@as(u64, wal.SEGMENT_HEADER_SIZE), log.next_lsn);

    const start = log.next_lsn;
    const page_payload = try pagePayload(allocator, 1, 0x11, 512);
    defer allocator.free(page_payload);
    const first = try log.append(wal.KIND_PAGE, 0, start, page_payload);
    const count_bytes = [_]u8{ 2, 0, 0, 0 };
    const last = try log.append(wal.KIND_COMMIT, first, start, &count_bytes);
    try log.sync();
    try testing.expectEqual(last + 40, log.next_lsn);
    try testing.expectEqual(log.next_lsn, log.durable_lsn);

    const reader = try WalReader.init(io, allocator, root, 512, 1 << 20, id);
    var scan = try reader.scan(0);
    defer scan.deinit();
    try testing.expectEqual(@as(usize, 1), scan.batches.len);
    try testing.expectEqual(@as(usize, 2), scan.records.len);
    try testing.expectEqual(@as(u32, 2), scan.batches[0].page_count);
    try testing.expectEqual(@as(usize, 1), scan.batches[0].records.len);
    try testing.expectEqual(last, scan.lastRecordLsn());
    try testing.expect(scan.torn_at == null);
    try testing.expectEqual(last + 40, scan.end_lsn);

    var filtered = try reader.scan(last);
    defer filtered.deinit();
    try testing.expectEqual(@as(usize, 1), filtered.records.len);
    try testing.expectEqual(@as(usize, 1), filtered.batches.len);

    var middle = try reader.scan(last + 1);
    defer middle.deinit();
    try testing.expectEqual(@as(usize, 1), middle.batches.len);

    var after = try reader.scan(scan.end_lsn);
    defer after.deinit();
    try testing.expectEqual(@as(usize, 0), after.batches.len);

    const orphan_start = log.next_lsn;
    const second_payload = try pagePayload(allocator, 2, 0x22, 512);
    defer allocator.free(second_payload);
    const orphan = try log.append(wal.KIND_PAGE, last, orphan_start, second_payload);
    try log.sync();
    var pending = try reader.scan(0);
    defer pending.deinit();
    try testing.expectEqual(@as(usize, 1), pending.batches.len);
    try testing.expectEqual(@as(usize, 3), pending.records.len);

    const checkpoint_lsn = log.next_lsn;
    _ = try log.append(wal.KIND_CHECKPOINT, orphan, 0, &wal.encodeCheckpointPayload(0, 2));
    try log.sync();
    var with_checkpoint = try reader.scan(0);
    defer with_checkpoint.deinit();
    try testing.expectEqual(@as(usize, 1), with_checkpoint.checkpoints.len);
    try testing.expectEqual(checkpoint_lsn, with_checkpoint.lastCheckpoint().?.lsn);
}

test "checkpoint 非独立记录与孤立提交" {
    const allocator = testing.allocator;
    const id = testStoreId();
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "reader-checkpoint");
    {
        var log = try WalLog.init(io, allocator, root, 512, 1 << 20, id, 1);
        defer log.deinit();
        const count_bytes = [_]u8{ 1, 0, 0, 0 };
        _ = try log.append(wal.KIND_CHECKPOINT, 0, 64, &count_bytes);
        try log.sync();
    }
    const reader = try WalReader.init(io, allocator, root, 512, 1 << 20, id);
    var scan = try reader.scan(0);
    defer scan.deinit();
    try testing.expect(scan.torn_at != null);
    try testing.expectEqual(@as(usize, 0), scan.records.len);

    var commit_buf: [128]u8 = undefined;
    const commit_root = try resetWorkspace(&commit_buf, "reader-commit");
    {
        var log = try WalLog.init(io, allocator, commit_root, 512, 1 << 20, id, 1);
        defer log.deinit();
        const count_bytes = [_]u8{ 1, 0, 0, 0 };
        _ = try log.append(wal.KIND_COMMIT, 0, 64, &count_bytes);
        try log.sync();
    }
    const commit_reader = try WalReader.init(io, allocator, commit_root, 512, 1 << 20, id);
    try expectFailure(commit_reader.scan(0), error.Corrupt);
}

test "轮转、回收与断段" {
    const allocator = testing.allocator;
    const id = testStoreId();
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "reader-rotate");

    var log = try WalLog.init(io, allocator, root, 512, 1 << 20, id, 1);
    defer log.deinit();
    var appended: usize = 0;
    var prev: u64 = 0;
    while (wal.segmentOf(log.next_lsn, 1 << 20) == 0) {
        const payload = try pagePayload(allocator, 1, 0xAB, 512);
        defer allocator.free(payload);
        prev = try log.append(wal.KIND_PAGE, prev, wal.SEGMENT_HEADER_SIZE, payload);
        appended += 1;
    }
    const payload = try pagePayload(allocator, 2, 0x22, 512);
    defer allocator.free(payload);
    const extra = try log.append(wal.KIND_PAGE, prev, wal.SEGMENT_HEADER_SIZE, payload);
    try log.sync();
    try testing.expectEqual(@as(usize, 2), try log.segmentCount());
    try testing.expectEqual(@as(u64, 1), wal.segmentOf(extra, 1 << 20));

    const reader = try WalReader.init(io, allocator, root, 512, 1 << 20, id);
    var scan = try reader.scan(0);
    defer scan.deinit();
    try testing.expectEqual(appended + 1, scan.records.len);
    try testing.expect(scan.torn_at == null);

    try testing.expectEqual(@as(usize, 1), try log.recycle(1));
    try testing.expectEqual(@as(usize, 1), try log.segmentCount());
    try testing.expectEqual(@as(u64, 1 << 20), log.oldestLsn());
    try expectFailure(reader.scan(64), error.Purged);
    const resume_point = log.next_lsn;
    try log.rewind(resume_point);
    try testing.expectEqual(resume_point, log.next_lsn);

    var gap_buf: [128]u8 = undefined;
    const gap_root = try resetWorkspace(&gap_buf, "reader-gap");
    {
        var gap_log = try WalLog.init(io, allocator, gap_root, 512, 1 << 20, id, 1);
        defer gap_log.deinit();
        var gap_prev: u64 = 0;
        var segment: u64 = 0;
        while (segment < 2) {
            const gap_payload = try pagePayload(allocator, 1, 0xCD, 512);
            defer allocator.free(gap_payload);
            gap_prev = try gap_log.append(wal.KIND_PAGE, gap_prev, wal.SEGMENT_HEADER_SIZE, gap_payload);
            segment = wal.segmentOf(gap_log.next_lsn, 1 << 20);
        }
        try gap_log.sync();
        try testing.expectEqual(@as(usize, 3), try gap_log.segmentCount());
    }
    var gap_path_buf: [200]u8 = undefined;
    const gap_segment = try std.fmt.bufPrint(&gap_path_buf, "{s}/{s}", .{ gap_root, &wal.segmentFilename(1) });
    try std.Io.Dir.cwd().deleteFile(io, gap_segment);
    const gap_reader = try WalReader.init(io, allocator, gap_root, 512, 1 << 20, id);
    try expectFailure(gap_reader.scan(0), error.Corrupt);
}

test "撕裂尾部与身份校验" {
    const allocator = testing.allocator;
    const id = testStoreId();
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "reader-torn");
    {
        var log = try WalLog.init(io, allocator, root, 512, 1 << 20, id, 1);
        defer log.deinit();
        const payload = try pagePayload(allocator, 1, 0x44, 512);
        defer allocator.free(payload);
        _ = try log.append(wal.KIND_PAGE, 0, 64, payload);
        try log.sync();
    }
    var segment_buf: [200]u8 = undefined;
    const segment_path = try std.fmt.bufPrint(&segment_buf, "{s}/{s}", .{ root, &wal.segmentFilename(0) });
    {
        var file = try wal.File.open(io, segment_path);
        defer file.close();
        var garbage = std.mem.zeroes([32]u8);
        wal.writeU32(&garbage, 0, 999999);
        try file.writeAt(try file.size(), &garbage);
    }
    const reader = try WalReader.init(io, allocator, root, 512, 1 << 20, id);
    var scan = try reader.scan(0);
    defer scan.deinit();
    try testing.expect(scan.torn_at != null);
    try testing.expectEqual(@as(usize, 1), scan.records.len);

    var other = id;
    other[3] = 9;
    const other_reader = try WalReader.init(io, allocator, root, 512, 1 << 20, other);
    try expectFailure(other_reader.scan(0), error.Format);
}

test "页校验" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "crc");
    const id = testStoreId();
    var page_no: u32 = 0;
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        defer store.deinit();
        const tx = try store.begin();
        defer tx.deinit();
        page_no = try tx.allocate();
        fillPage(try tx.get(page_no), 0x99);
        _ = try tx.commit();
        _ = try store.checkpoint();
        var crc_buf: [160]u8 = undefined;
        const crc_path = try std.fmt.bufPrint(&crc_buf, "{s}/store.crc", .{root});
        const stat = try std.Io.Dir.cwd().statFile(io, crc_path, .{});
        try testing.expectEqual(@as(u64, store.pageCount()) * 4, stat.size);
    }

    var crc_buf: [160]u8 = undefined;
    const crc_path = try std.fmt.bufPrint(&crc_buf, "{s}/store.crc", .{root});
    try std.Io.Dir.cwd().deleteFile(io, crc_path);
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        defer store.deinit();
        const data = try store.get(page_no);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x99), data[0]);
    }

    var data_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&data_buf, "{s}/store.data", .{root});
    var bytes = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(bytes);
    bytes[512] ^= 0xFF;
    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = data_path, .data = bytes });
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        defer store.deinit();
        try expectFailure(store.get(page_no), error.Corrupt);
    }
}

test "写者锁" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "writer-lock");
    const id = testStoreId();
    const store = try PageStore.open(io, allocator, root, testConfig(), id);
    try expectFailure(PageStore.open(io, allocator, root, testConfig(), id), error.State);
    store.deinit();
    const again = try PageStore.open(io, allocator, root, testConfig(), id);
    again.deinit();
}

test "后台刷脏" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "flush-thread");
    const id = testStoreId();
    var config = testConfig();
    config.flush_interval_ms = 1;
    var page: u32 = 0;
    {
        const store = try PageStore.open(io, allocator, root, config, id);
        {
            const tx = try store.begin();
            defer tx.deinit();
            page = try tx.allocate();
            fillPage(try tx.get(page), 0x5A);
            _ = try tx.commit();
        }
        var attempts: usize = 0;
        while (attempts < 200) : (attempts += 1) {
            if ((try store.stats()).dirty_pages == 0) {
                break;
            }
            std.Io.sleep(io, .fromMilliseconds(5), .real) catch {};
        }
        try testing.expectEqual(@as(usize, 0), (try store.stats()).dirty_pages);
        store.deinit();
    }
    {
        const store = try PageStore.open(io, allocator, root, testConfig(), id);
        const data = try store.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x5A), data[0]);
        store.deinit();
    }
}

test "只读视图" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "store-reader");
    const id = testStoreId();
    const store = try PageStore.open(io, allocator, root, testConfig(), id);
    var page: u32 = 0;
    {
        const tx = try store.begin();
        defer tx.deinit();
        page = try tx.allocate();
        fillPage(try tx.get(page), 0x31);
        _ = try tx.commit();
    }
    {
        var reader = try store_mod.StoreReader.open(io, allocator, root);
        defer reader.deinit();
        try testing.expectEqual(store.pageCount(), reader.pageCount());
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x31), data[0]);
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        const view = try tx.get(page);
        view[0] = 0x11;
        view[1] = 0x22;
        view[2] = 0x33;
        view[3] = 0x44;
        _ = try tx.commit();
    }
    {
        var reader = try store_mod.StoreReader.open(io, allocator, root);
        defer reader.deinit();
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x11), data[0]);
        try testing.expectEqual(@as(u8, 0x31), data[4]);
        try expectFailure(reader.get(0), error.Corrupt);
        try expectFailure(reader.get(99), error.Corrupt);
    }
    _ = try store.checkpoint();
    {
        var reader = try store_mod.StoreReader.open(io, allocator, root);
        defer reader.deinit();
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x11), data[0]);
    }
    store.deinit();

    var missing_buf: [128]u8 = undefined;
    const missing = try resetWorkspace(&missing_buf, "store-reader-missing");
    try expectFailure(store_mod.StoreReader.open(io, allocator, missing), error.FileNotFound);

    var short_buf: [128]u8 = undefined;
    const short_root = try resetWorkspace(&short_buf, "store-reader-short");
    var short_data_buf: [160]u8 = undefined;
    const short_data = try std.fmt.bufPrint(&short_data_buf, "{s}/store.data", .{short_root});
    var short_file = try wal.File.createTruncate(io, short_data);
    try short_file.writeAt(0, "0123456789");
    short_file.close();
    try expectFailure(store_mod.StoreReader.open(io, allocator, short_root), error.Format);

    var header_only_buf: [128]u8 = undefined;
    const header_only = try resetWorkspace(&header_only_buf, "store-reader-header-only");
    var header_only_data_buf: [160]u8 = undefined;
    const header_only_data = try std.fmt.bufPrint(&header_only_data_buf, "{s}/store.data", .{header_only});
    const encoded_header = try wal.encodePage0(.{
        .page_size = 512,
        .page_count = 2,
        .free_head = 0,
        .free_pages = 0,
        .generation = 1,
        .segment_size = 1 << 20,
        .store_id = id,
    });
    var header_only_file = try wal.File.createTruncate(io, header_only_data);
    try header_only_file.writeAt(0, &encoded_header);
    header_only_file.close();
    try expectFailure(store_mod.StoreReader.open(io, allocator, header_only), error.Corrupt);

    var cut_buf: [128]u8 = undefined;
    const cut_root = try resetWorkspace(&cut_buf, "store-reader-truncated");
    var cut_data_buf: [160]u8 = undefined;
    const cut_data = try std.fmt.bufPrint(&cut_data_buf, "{s}/store.data", .{cut_root});
    var second: u32 = 0;
    {
        const store2 = try PageStore.open(io, allocator, cut_root, testConfig(), id);
        defer store2.deinit();
        {
            const tx = try store2.begin();
            defer tx.deinit();
            const first = try tx.allocate();
            second = try tx.allocate();
            fillPage(try tx.get(first), 0x61);
            fillPage(try tx.get(second), 0x62);
            _ = try tx.commit();
        }
        _ = try store2.checkpoint();
    }
    var cut_file = try wal.File.open(io, cut_data);
    try cut_file.truncate(2 * testConfig().page_size);
    cut_file.close();
    var cut_reader = try store_mod.StoreReader.open(io, allocator, cut_root);
    defer cut_reader.deinit();
    try expectFailure(cut_reader.get(second), error.Corrupt);
}

test "只读视图跟随与页校验" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "store-reader-follow");
    const id = testStoreId();
    const store = try PageStore.open(io, allocator, root, testConfig(), id);
    var page: u32 = 0;
    {
        const tx = try store.begin();
        defer tx.deinit();
        page = try tx.allocate();
        fillPage(try tx.get(page), 0x41);
        _ = try tx.commit();
    }
    var reader = try store_mod.StoreReader.open(io, allocator, root);
    defer reader.deinit();
    const first_end = reader.endLsn();
    try testing.expect(first_end > 0);
    {
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x41), data[0]);
    }
    {
        const tx = try store.begin();
        defer tx.deinit();
        (try tx.get(page))[0] = 0x42;
        _ = try tx.commit();
    }
    {
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x41), data[0]);
    }
    try testing.expect((try reader.refresh()) >= 1);
    try testing.expect(reader.endLsn() > first_end);
    {
        const data = try reader.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, 0x42), data[0]);
    }
    try testing.expect(try reader.waitForLsn(reader.endLsn(), 100));
    try testing.expect(!try reader.waitForLsn(std.math.maxInt(u64), 20));
    _ = try store.checkpoint();
    store.deinit();

    var data_buf: [160]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&data_buf, "{s}/store.data", .{root});
    var bytes = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(bytes);
    bytes[512] ^= 0xFF;
    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = data_path, .data = bytes });
    {
        var broken = try store_mod.StoreReader.open(io, allocator, root);
        defer broken.deinit();
        try expectFailure(broken.get(page), error.Corrupt);
    }

    var missing_buf: [128]u8 = undefined;
    const missing = try resetWorkspace(&missing_buf, "store-reader-crc-missing");
    var missing_page: u32 = 0;
    {
        const store2 = try PageStore.open(io, allocator, missing, testConfig(), id);
        defer store2.deinit();
        const tx = try store2.begin();
        defer tx.deinit();
        missing_page = try tx.allocate();
        fillPage(try tx.get(missing_page), 0x43);
        _ = try tx.commit();
        _ = try store2.checkpoint();
    }
    var crc_buf: [160]u8 = undefined;
    const crc_path = try std.fmt.bufPrint(&crc_buf, "{s}/store.crc", .{missing});
    try std.Io.Dir.cwd().deleteFile(io, crc_path);
    {
        var absent = try store_mod.StoreReader.open(io, allocator, missing);
        defer absent.deinit();
        try expectFailure(absent.get(missing_page), error.Corrupt);
    }
}

test "并发压力: 提交 + 刷脏 + 读者" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "stress");
    const store = try PageStore.open(io, allocator, root, .{
        .page_size = 512,
        .segment_size = 1 << 20,
        .pool_bytes = 4096 * 512,
        .sync = true,
        .flush_interval_ms = 1,
    }, testStoreId());
    defer store.deinit();

    var pages: [32]u32 = undefined;
    {
        const tx = try store.begin();
        defer tx.deinit();
        for (&pages) |*page| {
            page.* = try tx.allocate();
        }
        _ = try tx.commit();
    }

    var stop = std.atomic.Value(bool).init(false);
    var failed = std.atomic.Value(bool).init(false);
    const Reader = struct {
        fn run(
            io_arg: std.Io,
            alloc: std.mem.Allocator,
            root_arg: []const u8,
            stop_flag: *std.atomic.Value(bool),
            fail: *std.atomic.Value(bool),
        ) void {
            var reader = store_mod.StoreReader.open(io_arg, alloc, root_arg) catch {
                fail.store(true, .seq_cst);
                return;
            };
            defer reader.deinit();
            while (!stop_flag.load(.seq_cst)) {
                _ = reader.refresh() catch {
                    fail.store(true, .seq_cst);
                    return;
                };
                var page: u32 = 1;
                while (page <= 32) : (page += 1) {
                    if (page >= reader.pageCount()) continue;
                    const data = reader.get(page) catch {
                        fail.store(true, .seq_cst);
                        return;
                    };
                    defer alloc.free(data);
                    if (data[0] > 4) {
                        fail.store(true, .seq_cst);
                        return;
                    }
                }
                std.Io.sleep(io_arg, .fromMilliseconds(2), .real) catch {};
            }
            _ = reader.refresh() catch {
                fail.store(true, .seq_cst);
                return;
            };
        }
    };
    const Writer = struct {
        fn run(
            io_arg: std.Io,
            target: *PageStore,
            slice: []const u32,
            thread: usize,
            fail: *std.atomic.Value(bool),
        ) void {
            for (0..40) |round| {
                const tx = beginRetry(target) catch {
                    fail.store(true, .seq_cst);
                    return;
                };
                defer tx.deinit();
                for (slice) |page| {
                    (tx.get(page) catch {
                        fail.store(true, .seq_cst);
                        return;
                    })[0] = @intCast(thread + 1);
                    (tx.get(page) catch {
                        fail.store(true, .seq_cst);
                        return;
                    })[1] = @intCast(round);
                }
                _ = tx.commit() catch {
                    fail.store(true, .seq_cst);
                    return;
                };
                std.Io.sleep(io_arg, .fromMilliseconds(1), .real) catch {};
            }
        }
    };

    var reader_thread = try std.Thread.spawn(.{}, Reader.run, .{ io, allocator, root, &stop, &failed });
    var writers: [4]std.Thread = undefined;
    for (0..4) |thread| {
        writers[thread] = try std.Thread.spawn(.{}, Writer.run, .{
            io,
            store,
            pages[thread * 8 .. (thread + 1) * 8],
            thread,
            &failed,
        });
    }
    for (&writers) |*thread| thread.join();
    stop.store(true, .seq_cst);
    reader_thread.join();
    try testing.expect(!failed.load(.seq_cst));
    for (pages, 0..) |page, index| {
        const data = try store.get(page);
        defer allocator.free(data);
        try testing.expectEqual(@as(u8, @intCast(index / 8 + 1)), data[0]);
        try testing.expectEqual(@as(u8, 39), data[1]);
    }
}

test "崩溃矩阵" {
    const allocator = testing.allocator;
    const id = testStoreId();
    var page: u32 = 0;
    const CommitCase = struct { stage: []const u8, expected: u8 };
    for ([_]CommitCase{
        .{ .stage = "after_wal_append", .expected = 0x11 },
        .{ .stage = "after_wal_sync", .expected = 0x22 },
        .{ .stage = "after_pool_apply", .expected = 0x22 },
    }) |case| {
        var name_buf: [64]u8 = undefined;
        const name = try std.fmt.bufPrint(&name_buf, "crash-{s}", .{case.stage});
        var path_buf: [128]u8 = undefined;
        const root = try resetWorkspace(&path_buf, name);
        {
            const store = try PageStore.open(io, allocator, root, testConfig(), id);
            defer store.deinit();
            const tx = try store.begin();
            defer tx.deinit();
            page = try tx.allocate();
            fillPage(try tx.get(page), 0x11);
            _ = try tx.commit();
            _ = try store.checkpoint();
        }
        var durable: u64 = 0;
        {
            const crashing = try PageStore.openWithCrash(io, allocator, root, testConfig(), id, case.stage);
            defer crashing.deinit();
            const tx = try crashing.begin();
            defer tx.deinit();
            fillPage(try tx.get(page), 0x22);
            try expectFailure(tx.commit(), error.Injected);
            durable = (try crashing.stats()).durable_lsn;
        }
        try truncateWal(io, allocator, root, durable, testConfig().segment_size);
        {
            const store = try PageStore.open(io, allocator, root, testConfig(), id);
            defer store.deinit();
            const data = try store.get(page);
            defer allocator.free(data);
            try testing.expectEqual(@as(u8, case.expected), data[0]);
            try testing.expectEqual(@as(u32, 2), store.pageCount());
        }
    }

    for ([_][]const u8{ "after_data_flush", "after_checkpoint_record" }) |stage| {
        var name_buf: [64]u8 = undefined;
        const name = try std.fmt.bufPrint(&name_buf, "crash-{s}", .{stage});
        var path_buf: [128]u8 = undefined;
        const root = try resetWorkspace(&path_buf, name);
        {
            const store = try PageStore.open(io, allocator, root, testConfig(), id);
            defer store.deinit();
            const tx = try store.begin();
            defer tx.deinit();
            page = try tx.allocate();
            fillPage(try tx.get(page), 0x11);
            _ = try tx.commit();
            _ = try store.checkpoint();
            const tx2 = try store.begin();
            defer tx2.deinit();
            fillPage(try tx2.get(page), 0x22);
            _ = try tx2.commit();
        }
        {
            const crashing = try PageStore.openWithCrash(io, allocator, root, testConfig(), id, stage);
            defer crashing.deinit();
            try expectFailure(crashing.checkpoint(), error.Injected);
        }
        {
            const store = try PageStore.open(io, allocator, root, testConfig(), id);
            defer store.deinit();
            const data = try store.get(page);
            defer allocator.free(data);
            try testing.expectEqual(@as(u8, 0x22), data[0]);
            _ = try store.checkpoint();
        }
    }
}

test "撕裂尾部穷举" {
    const allocator = testing.allocator;
    var base_buf: [128]u8 = undefined;
    const base = try resetWorkspace(&base_buf, "tear-base");
    {
        const store = try PageStore.open(io, allocator, base, testConfig(), testStoreId());
        defer store.deinit();
        {
            const tx = try store.begin();
            defer tx.deinit();
            fillPage(try tx.get(try tx.allocate()), 0x11);
            _ = try tx.commit();
        }
        {
            const tx = try store.begin();
            defer tx.deinit();
            (try tx.get(1))[5] = 0x12;
            _ = try tx.commit();
        }
        {
            const tx = try store.begin();
            defer tx.deinit();
            fillPage(try tx.get(try tx.allocate()), 0x22);
            _ = try tx.commit();
        }
    }

    var wal_buf: [160]u8 = undefined;
    const wal_path = try std.fmt.bufPrint(&wal_buf, "{s}/wal", .{base});
    const dir = try std.Io.Dir.cwd().openDir(io, wal_path, .{ .iterate = true });
    defer dir.close(io);
    const segments = try wal.listSegments(io, allocator, dir);
    defer allocator.free(segments);
    const segno = segments[segments.len - 1];
    var seg_buf: [200]u8 = undefined;
    const seg_path = try std.fmt.bufPrint(&seg_buf, "{s}/{s}", .{ wal_path, wal.segmentFilename(segno) });
    const blob = try std.Io.Dir.cwd().readFileAlloc(io, seg_path, allocator, .limited(1 << 20));
    defer allocator.free(blob);
    var data_buf: [200]u8 = undefined;
    const data_path = try std.fmt.bufPrint(&data_buf, "{s}/store.data", .{base});
    const data_bytes = try std.Io.Dir.cwd().readFileAlloc(io, data_path, allocator, .limited(1 << 20));
    defer allocator.free(data_bytes);
    var crc_buf: [200]u8 = undefined;
    const crc_path = try std.fmt.bufPrint(&crc_buf, "{s}/store.crc", .{base});
    const crc_bytes = try std.Io.Dir.cwd().readFileAlloc(io, crc_path, allocator, .limited(1 << 20));
    defer allocator.free(crc_bytes);

    var work_buf: [128]u8 = undefined;
    const work = try resetWorkspace(&work_buf, "tear-work");
    var work_wal_buf: [160]u8 = undefined;
    const work_wal = try std.fmt.bufPrint(&work_wal_buf, "{s}/wal", .{work});
    try std.Io.Dir.cwd().createDirPath(io, work_wal);
    var work_data_buf: [200]u8 = undefined;
    const work_data = try std.fmt.bufPrint(&work_data_buf, "{s}/store.data", .{work});
    var work_crc_buf: [200]u8 = undefined;
    const work_crc = try std.fmt.bufPrint(&work_crc_buf, "{s}/store.crc", .{work});
    var work_seg_buf: [200]u8 = undefined;
    const work_seg = try std.fmt.bufPrint(&work_seg_buf, "{s}/{s}", .{ work_wal, wal.segmentFilename(segno) });

    var last_count: u32 = 1;
    var visible: [256]bool = undefined;
    for (&visible) |*flag| {
        flag.* = false;
    }
    var cut: usize = 0;
    while (cut <= blob.len) : (cut += 1) {
        try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = work_data, .data = data_bytes });
        try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = work_crc, .data = crc_bytes });
        try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = work_seg, .data = blob[0..cut] });
        const store = PageStore.open(io, allocator, work, testConfig(), testStoreId()) catch |err| switch (err) {
            error.Format, error.Corrupt => continue,
            else => return err,
        };
        defer store.deinit();
        const count = store.pageCount();
        if (count < last_count) {
            return error.PageCountRegressed;
        }
        last_count = count;
        var page: u32 = 1;
        while (page < count) : (page += 1) {
            const page_bytes = try store.get(page);
            defer allocator.free(page_bytes);
            if (page_bytes.len != testConfig().page_size) {
                return error.ShortPage;
            }
        }
        if (count > 1) {
            const page_bytes = try store.get(1);
            defer allocator.free(page_bytes);
            visible[page_bytes[5]] = true;
        }
        if (cut == blob.len and count != 3) {
            return error.FullSegmentPages;
        }
    }
    for (visible, 0..) |seen, value| {
        if (seen and value != 0x11 and value != 0x12) {
            return error.UnexpectedVisibleValue;
        }
    }
    try testing.expect(visible[0x11] and visible[0x12]);
}

test "后台维护失败拒绝提交" {
    const allocator = testing.allocator;
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "maintenance-error");
    const store = try PageStore.open(io, allocator, root, testConfig(), testStoreId());
    defer store.deinit();
    store.flush_error = error.Boom;

    const tx = try store.begin();
    defer tx.deinit();
    _ = try tx.allocate();
    try expectFailure(tx.commit(), error.Boom);
}

test "文件锁" {
    var path_buf: [128]u8 = undefined;
    const root = try resetWorkspace(&path_buf, "file-lock");
    var lock_buf: [160]u8 = undefined;
    const path = try std.fmt.bufPrint(&lock_buf, "{s}/store.lock", .{root});

    var writer = try lock_mod.LockFile.acquire(io, path, false, true);
    try testing.expect(writer.locked);
    try expectFailure(lock_mod.LockFile.acquire(io, path, false, false), error.State);
    try expectFailure(lock_mod.LockFile.acquire(io, path, true, false), error.State);
    writer.release();
    try testing.expect(!writer.locked);
    writer.release();

    var first = try lock_mod.LockFile.acquire(io, path, true, true);
    var second = try lock_mod.LockFile.acquire(io, path, true, false);
    try testing.expect(second.locked);
    try expectFailure(lock_mod.LockFile.acquire(io, path, false, false), error.State);
    second.release();
    first.release();

    var reopened = try lock_mod.LockFile.acquire(io, path, false, false);
    reopened.release();

    try expectFailure(lock_mod.LockFile.acquire(io, "temp/wal/zig-missing/store.lock", false, false), error.FileNotFound);
    if (lock_mod.LockFile.acquire(io, root, false, false)) |_| {
        return error.TestUnexpectedResult;
    } else |_| {}

    var after = try lock_mod.LockFile.acquire(io, path, false, false);
    after.release();
}
