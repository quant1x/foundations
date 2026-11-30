// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 只读扫描 WAL 段: 校验段头与记录、聚合成已提交批次、定位撕裂尾部。
//!
//! 语义以 `panshi/wal/reader.py` 为准。扫描结果同时给出物理视图(`records`, 含未提交记录)
//! 与逻辑视图(`batches`, 只含已提交批次), 供打开恢复与诊断使用。扫描停在第一条无效记录处,
//! 之后的字节视为撕裂尾部。

const std = @import("std");
const wal = @import("wal.zig");

/// 一条通过校验的 WAL 记录。
pub const WalRecord = struct {
    /// 记录起始 LSN。
    lsn: u64,
    kind: u8,
    /// 载荷, 由扫描结果持有。
    payload: []const u8,
    /// 上一条记录的起始 LSN。
    prev_lsn: u64,
    /// 所属批次的起始 LSN。
    batch_start_lsn: u64,
    /// 记录末尾的对齐位置, 也是下一条记录的起始 LSN。
    end_lsn: u64,

    /// 含填充的记录字节数。
    pub fn totalLen(self: *const WalRecord) u64 {
        return self.end_lsn - self.lsn;
    }
};

/// 一个已提交批次: 若干页记录加一条提交记录。
pub const WalBatch = struct {
    start_lsn: u64,
    commit_lsn: u64,
    page_count: u32,
    records: []const WalRecord,
    end_lsn: u64,
};

/// 一次完整扫描的结果, 自带 arena: 用 `deinit` 释放。
pub const WalScan = struct {
    arena: std.heap.ArenaAllocator,
    batches: []const WalBatch = &.{},
    checkpoints: []const WalRecord = &.{},
    records: []const WalRecord = &.{},
    end_lsn: u64 = 0,
    torn_at: ?u64 = null,
    reason: []const u8 = "",
    oldest_lsn: u64 = 0,

    pub fn deinit(self: *WalScan) void {
        self.arena.deinit();
    }

    /// 最后一条 checkpoint 记录。
    pub fn lastCheckpoint(self: *const WalScan) ?*const WalRecord {
        if (self.checkpoints.len == 0) {
            return null;
        }
        return &self.checkpoints[self.checkpoints.len - 1];
    }

    /// 最后一条有效记录的起始 LSN; 空日志为 0。
    pub fn lastRecordLsn(self: *const WalScan) u64 {
        if (self.records.len == 0) {
            return 0;
        }
        return self.records[self.records.len - 1].lsn;
    }
};

/// 扫描一个 WAL 目录下的所有段。
pub const WalReader = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    root: []const u8,
    page_size: u32,
    segment_size: u64,
    store_id: wal.StoreId,

    pub fn init(
        io: std.Io,
        allocator: std.mem.Allocator,
        root: []const u8,
        page_size: u32,
        segment_size: u64,
        store_id: wal.StoreId,
    ) !WalReader {
        try wal.validatePageSize(page_size);
        try wal.validateSegmentSize(segment_size, page_size);
        return .{
            .io = io,
            .allocator = allocator,
            .root = root,
            .page_size = page_size,
            .segment_size = segment_size,
            .store_id = store_id,
        };
    }

    /// 从最旧段开始扫描; `from_lsn` 只保留提交末尾晚于该值的批次, checkpoint 与记录按
    /// 自身起始 LSN 过滤; 0 表示全部。
    pub fn scan(self: *const WalReader, from_lsn: u64) !WalScan {
        var arena = std.heap.ArenaAllocator.init(self.allocator);
        errdefer arena.deinit();
        const allocator = arena.allocator();

        const dir = std.Io.Dir.cwd().openDir(self.io, self.root, .{ .iterate = true }) catch |err| switch (err) {
            error.FileNotFound => return WalScan{ .arena = arena },
            else => return err,
        };
        defer dir.close(self.io);

        const segments = try wal.listSegments(self.io, allocator, dir);
        if (segments.len == 0) {
            return WalScan{ .arena = arena };
        }
        const oldest_lsn = wal.segmentBase(segments[0], self.segment_size);
        if (from_lsn != 0 and from_lsn < oldest_lsn) {
            return error.Purged;
        }
        var index: usize = 1;
        while (index < segments.len) : (index += 1) {
            if (segments[index] != segments[index - 1] + 1) {
                return error.Corrupt;
            }
        }

        var torn_at: ?u64 = null;
        var reason: []const u8 = "";
        var records: std.ArrayList(WalRecord) = .empty;
        var expected_prev: ?u64 = null;
        var last_end = oldest_lsn + wal.SEGMENT_HEADER_SIZE;

        for (segments, 0..) |segno, segment_index| {
            const seg_base = wal.segmentBase(segno, self.segment_size);
            const name = wal.segmentFilename(segno);
            var file = try wal.File.openAt(self.io, dir, &name);
            defer file.close();
            const data = try file.readAll(allocator);
            if (data.len < wal.SEGMENT_HEADER_SIZE) {
                torn_at = seg_base;
                reason = "段头不完整";
                break;
            }
            try self.checkIdentity(data[0..wal.SEGMENT_HEADER_SIZE], segno);

            var offset: usize = wal.SEGMENT_HEADER_SIZE;
            const count_before = records.items.len;
            while (offset + wal.RECORD_HEADER_SIZE <= data.len) {
                const total_len = wal.readU32(data, offset);
                if (total_len == 0) {
                    break;
                }
                const limit = @as(u64, wal.RECORD_HEADER_SIZE) + 8 + self.page_size;
                if (total_len < wal.RECORD_HEADER_SIZE or @as(u64, total_len) > limit) {
                    torn_at = seg_base + offset;
                    reason = try std.fmt.allocPrint(allocator, "记录长度越界: {d}", .{total_len});
                    break;
                }
                if (@as(u64, offset) + total_len > self.segment_size) {
                    torn_at = seg_base + offset;
                    reason = "记录跨段";
                    break;
                }
                if (offset + total_len > data.len) {
                    torn_at = seg_base + offset;
                    reason = "记录未写完整";
                    break;
                }
                const decoded = wal.decodeRecord(data[offset..][0..@intCast(total_len)]) catch |err| {
                    torn_at = seg_base + offset;
                    reason = @errorName(err);
                    break;
                };
                if (!self.kindOk(decoded.header)) {
                    torn_at = seg_base + offset;
                    reason = "记录类型与载荷长度不符";
                    break;
                }
                if (decoded.header.kind == wal.KIND_PAGE_DELTA) {
                    _ = wal.decodeDelta(decoded.payload, self.page_size) catch {
                        torn_at = seg_base + offset;
                        reason = "增量载荷非法";
                        break;
                    };
                }
                const lsn = seg_base + offset;
                if (decoded.header.batch_start_lsn > lsn) {
                    torn_at = lsn;
                    reason = "批次起点晚于记录";
                    break;
                }
                if (decoded.header.kind == wal.KIND_CHECKPOINT and decoded.header.batch_start_lsn != 0) {
                    torn_at = lsn;
                    reason = "checkpoint 不是独立记录";
                    break;
                }
                if (expected_prev) |expected| {
                    if (decoded.header.prev_lsn != expected) {
                        torn_at = lsn;
                        reason = "记录链断裂";
                        break;
                    }
                }
                const end_lsn = lsn + wal.alignUp(total_len, wal.ALIGNMENT);
                try records.append(allocator, .{
                    .lsn = lsn,
                    .kind = decoded.header.kind,
                    .payload = try allocator.dupe(u8, decoded.payload),
                    .prev_lsn = decoded.header.prev_lsn,
                    .batch_start_lsn = decoded.header.batch_start_lsn,
                    .end_lsn = end_lsn,
                });
                expected_prev = lsn;
                last_end = end_lsn;
                offset += @intCast(wal.alignUp(total_len, wal.ALIGNMENT));
            }
            if (torn_at != null) {
                break;
            }
            if (records.items.len == count_before and segment_index + 1 != segments.len) {
                torn_at = seg_base;
                reason = "空段之后还有段";
                break;
            }
        }
        if (torn_at == null and records.items.len > 0) {
            last_end = records.items[records.items.len - 1].end_lsn;
        }
        var record_slice = try records.toOwnedSlice(allocator);

        var batches: std.ArrayList(WalBatch) = .empty;
        var checkpoints: std.ArrayList(WalRecord) = .empty;
        try aggregate(allocator, record_slice, &batches, &checkpoints);
        var batch_slice = try batches.toOwnedSlice(allocator);
        var checkpoint_slice = try checkpoints.toOwnedSlice(allocator);

        if (from_lsn != 0) {
            batch_slice = batch_slice[firstBatchAfter(batch_slice, from_lsn)..];
            record_slice = record_slice[firstRecordAtLeast(record_slice, from_lsn)..];
            checkpoint_slice = checkpoint_slice[firstRecordAtLeast(checkpoint_slice, from_lsn)..];
        }
        return WalScan{
            .arena = arena,
            .batches = batch_slice,
            .checkpoints = checkpoint_slice,
            .records = record_slice,
            .end_lsn = last_end,
            .torn_at = torn_at,
            .reason = reason,
            .oldest_lsn = oldest_lsn,
        };
    }

    fn checkIdentity(self: *const WalReader, head: []const u8, segno: u64) !void {
        if (wal.readU32(head, 0) != wal.SEGMENT_MAGIC) {
            return error.Format;
        }
        if (wal.readU16(head, 4) != wal.FORMAT_VERSION) {
            return error.Format;
        }
        if (wal.readU64(head, 8) != segno) {
            return error.Corrupt;
        }
        if (wal.readU32(head, 36) != self.page_size) {
            return error.Format;
        }
        if (@as(u64, wal.readU32(head, 32)) != self.segment_size) {
            return error.Format;
        }
        var store_id: wal.StoreId = undefined;
        @memcpy(&store_id, head[40..56]);
        if (!std.mem.eql(u8, &store_id, &self.store_id)) {
            return error.Format;
        }
        _ = try wal.decodeSegmentHeader(head);
    }

    fn kindOk(self: *const WalReader, header: wal.RecordHeader) bool {
        return switch (header.kind) {
            wal.KIND_PAGE => header.payload_len == 8 + self.page_size,
            wal.KIND_PAGE_DELTA => header.payload_len >= 12 and header.payload_len < 8 + self.page_size,
            wal.KIND_COMMIT => header.payload_len == 4,
            wal.KIND_CHECKPOINT => header.payload_len == wal.CHECKPOINT_PAYLOAD_SIZE,
            else => false,
        };
    }
};

/// 把物理记录聚合成已提交批次与 checkpoint 列表。
fn aggregate(
    allocator: std.mem.Allocator,
    records: []const WalRecord,
    batches: *std.ArrayList(WalBatch),
    checkpoints: *std.ArrayList(WalRecord),
) !void {
    var pending: std.ArrayList(WalRecord) = .empty;
    var pending_start: u64 = 0;
    var has_pending = false;
    for (records) |record| {
        switch (record.kind) {
            wal.KIND_CHECKPOINT => {
                has_pending = false;
                pending.clearRetainingCapacity();
                try checkpoints.append(allocator, record);
            },
            wal.KIND_PAGE, wal.KIND_PAGE_DELTA => {
                if (!has_pending or pending_start != record.batch_start_lsn) {
                    pending_start = record.batch_start_lsn;
                    has_pending = true;
                    pending.clearRetainingCapacity();
                }
                try pending.append(allocator, record);
            },
            else => {
                if (!has_pending or pending_start != record.batch_start_lsn) {
                    return error.Corrupt;
                }
                try batches.append(allocator, .{
                    .start_lsn = pending_start,
                    .commit_lsn = record.lsn,
                    .page_count = wal.readU32(record.payload, 0),
                    .records = try pending.toOwnedSlice(allocator),
                    .end_lsn = record.end_lsn,
                });
                has_pending = false;
                pending = .empty;
            },
        }
    }
}

fn firstRecordAtLeast(records: []const WalRecord, from_lsn: u64) usize {
    var index: usize = 0;
    while (index < records.len and records[index].lsn < from_lsn) : (index += 1) {}
    return index;
}

fn firstBatchAfter(batches: []const WalBatch, from_lsn: u64) usize {
    var index: usize = 0;
    while (index < batches.len and batches[index].end_lsn <= from_lsn) : (index += 1) {}
    return index;
}
