// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 段文件管理: 追加记录、轮转段、`sync`、整段回收、崩溃后复位写指针。
//!
//! 语义以 `panshi/wal/log.py` 为准。只管"字节往哪写", 不理解页与事务; 提交批次的语义在
//! `store.zig`, 扫描语义在 `reader.zig`。单写者: 同一目录只允许一个实例写入, 不做跨进程锁。
//!
//! 目录句柄由 `WalLog` 自己创建并持有; `root` 只在 `init` 与目录 `fsync` 时使用, 不保留所有权。

const std = @import("std");
const wal = @import("wal.zig");

const header_size: u64 = wal.SEGMENT_HEADER_SIZE;

pub const WalLog = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    root: []const u8,
    dir: std.Io.Dir,
    page_size: u32,
    segment_size: u64,
    store_id: wal.StoreId,
    generation: u64,
    file: ?wal.File = null,
    segno: u64 = 0,
    offset: u64 = header_size,
    next_lsn: u64 = header_size,
    durable_lsn: u64 = header_size,
    oldest_segno: u64 = 0,

    /// 打开目录; 空目录会先建出第 0 段。
    pub fn init(
        io: std.Io,
        allocator: std.mem.Allocator,
        root: []const u8,
        page_size: u32,
        segment_size: u64,
        store_id: wal.StoreId,
        generation: u64,
    ) !WalLog {
        try wal.validatePageSize(page_size);
        try wal.validateSegmentSize(segment_size, page_size);
        const dir = try std.Io.Dir.cwd().createDirPathOpen(io, root, .{ .open_options = .{ .iterate = true } });
        var self = WalLog{
            .io = io,
            .allocator = allocator,
            .root = root,
            .dir = dir,
            .page_size = page_size,
            .segment_size = segment_size,
            .store_id = store_id,
            .generation = generation,
        };
        errdefer self.deinit();

        const segments = try wal.listSegments(io, allocator, dir);
        defer allocator.free(segments);
        var segno: u64 = 0;
        if (segments.len == 0) {
            try self.createSegment(0);
        } else {
            segno = segments[segments.len - 1];
            self.oldest_segno = segments[0];
        }
        const name = wal.segmentFilename(segno);
        self.file = try wal.File.openAt(io, dir, &name);
        const size = try self.file.?.size();
        if (size < header_size) {
            return error.Corrupt;
        }
        self.segno = segno;
        self.offset = size;
        self.next_lsn = wal.segmentBase(segno, segment_size) + size;
        self.durable_lsn = self.next_lsn;
        return self;
    }

    /// 关闭当前段与目录句柄; 不隐式 `sync`, 需要持久化的调用方先 `sync`。
    pub fn deinit(self: *WalLog) void {
        self.close();
        self.dir.close(self.io);
    }

    /// 追加一条记录(只写进文件, 未 `sync`)。
    ///
    /// 返回本条记录的起始 LSN; 单条记录放不进一个段时返回 `error.Size`。
    pub fn append(self: *WalLog, kind: u8, prev_lsn: u64, batch_start_lsn: u64, payload: []const u8) !u64 {
        const record = try wal.encodeRecord(self.allocator, kind, prev_lsn, batch_start_lsn, payload);
        defer self.allocator.free(record);
        const limit = self.segment_size - header_size;
        if (@as(u64, record.len) > limit) {
            return error.Size;
        }
        if (self.offset + @as(u64, record.len) > self.segment_size) {
            try self.padToSegmentEnd();
            try self.rotate();
        }
        const lsn = wal.segmentBase(self.segno, self.segment_size) + self.offset;
        try self.file.?.writeAt(self.offset, record);
        self.offset += @intCast(record.len);
        self.next_lsn = wal.segmentBase(self.segno, self.segment_size) + self.offset;
        return lsn;
    }

    /// `sync` 当前段, 并把 `durable_lsn` 推进到调用时的 `next_lsn`。
    ///
    /// `sync` 期间可能有并发追加, 因此先记下目标 LSN, 成功后再推进。
    pub fn sync(self: *WalLog) !void {
        const target = self.next_lsn;
        try self.file.?.sync();
        self.markDurable(target);
    }

    /// 打开当前段的独立句柄, 供并发提交在存储锁外 `sync`。
    pub fn syncHandle(self: *WalLog) !wal.File {
        const name = wal.segmentFilename(self.segno);
        return wal.File.openAt(self.io, self.dir, &name);
    }

    /// 把持久点推进到 `lsn`, 不倒退。
    pub fn markDurable(self: *WalLog, lsn: u64) void {
        if (lsn > self.durable_lsn) {
            self.durable_lsn = lsn;
        }
    }

    /// 删除段号小于 `keep_segno` 的整段, 返回删除的段数。
    pub fn recycle(self: *WalLog, keep_segno: u64) !usize {
        return self.recycleLimited(keep_segno, 0);
    }

    pub fn recycleLimited(self: *WalLog, keep_segno: u64, limit: usize) !usize {
        if (keep_segno > self.segno) {
            return error.State;
        }
        var removed: usize = 0;
        const segments = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(segments);
        for (segments) |segno| {
            if (segno >= keep_segno or (limit != 0 and removed >= limit)) {
                break;
            }
            const name = wal.segmentFilename(segno);
            try self.dir.deleteFile(self.io, &name);
            removed += 1;
        }
        const remaining = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(remaining);
        self.oldest_segno = if (remaining.len > 0) remaining[0] else self.segno;
        return removed;
    }

    /// 把写指针复位到 `end_lsn`, 截掉撕裂尾部并删除其后的多余段。
    pub fn rewind(self: *WalLog, end_lsn_arg: u64) !void {
        var end_lsn = end_lsn_arg;
        if (end_lsn == 0) {
            end_lsn = header_size;
        }
        const segno = wal.segmentOf(end_lsn, self.segment_size);
        var offset = end_lsn % self.segment_size;
        if (offset < header_size) {
            offset = header_size;
            end_lsn = wal.segmentBase(segno, self.segment_size) + offset;
        }

        const segments = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(segments);
        self.close();
        for (segments) |extra| {
            if (extra > segno) {
                const name = wal.segmentFilename(extra);
                try self.dir.deleteFile(self.io, &name);
            }
        }
        const name = wal.segmentFilename(segno);
        const exists = blk: {
            _ = self.dir.statFile(self.io, &name, .{}) catch |err| switch (err) {
                error.FileNotFound => break :blk false,
                else => return err,
            };
            break :blk true;
        };
        if (!exists) {
            try self.createSegment(segno);
        }
        self.file = try wal.File.openAt(self.io, self.dir, &name);
        try self.file.?.truncate(offset);
        self.segno = segno;
        self.offset = offset;
        self.next_lsn = end_lsn;
        self.durable_lsn = end_lsn;

        const remaining = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(remaining);
        self.oldest_segno = if (remaining.len > 0) remaining[0] else segno;
    }

    /// 关闭当前段; 不隐式 `sync`。
    pub fn close(self: *WalLog) void {
        if (self.file) |*file| {
            file.close();
            self.file = null;
        }
    }

    /// 现存最旧段的起始 LSN。
    pub fn oldestLsn(self: *const WalLog) u64 {
        return wal.segmentBase(self.oldest_segno, self.segment_size);
    }

    /// 现存段文件数量。
    pub fn segmentCount(self: *WalLog) !usize {
        const segments = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(segments);
        return segments.len;
    }

    /// 现存段文件总字节数。
    pub fn sizeBytes(self: *WalLog) !u64 {
        const segments = try wal.listSegments(self.io, self.allocator, self.dir);
        defer self.allocator.free(segments);
        var total: u64 = 0;
        for (segments) |segno| {
            const name = wal.segmentFilename(segno);
            const stat = try self.dir.statFile(self.io, &name, .{});
            total += stat.size;
        }
        return total;
    }

    fn createSegment(self: *WalLog, segno: u64) !void {
        const header = try wal.encodeSegmentHeader(.{
            .segno = segno,
            .generation = self.generation,
            .base_lsn = wal.segmentBase(segno, self.segment_size),
            .segment_size = self.segment_size,
            .page_size = self.page_size,
            .store_id = self.store_id,
        });
        const name = wal.segmentFilename(segno);
        var file = try wal.File.createAt(self.io, self.dir, &name);
        defer file.close();
        try file.writeAt(0, &header);
        try file.sync();
        try wal.fsyncDir(self.io, self.root);
    }

    fn padToSegmentEnd(self: *WalLog) !void {
        var remaining = self.segment_size - self.offset;
        if (remaining == 0) {
            return;
        }
        const zeros = try self.allocator.alloc(u8, @intCast(@min(remaining, @as(u64, wal.IO_BATCH_BYTES))));
        defer self.allocator.free(zeros);
        @memset(zeros, 0);
        while (remaining > 0) {
            const chunk: u64 = @intCast(@min(remaining, @as(u64, zeros.len)));
            try self.file.?.writeAt(self.offset, zeros[0..@intCast(chunk)]);
            self.offset += chunk;
            remaining -= chunk;
        }
    }

    fn rotate(self: *WalLog) !void {
        try self.file.?.sync();
        const next = self.segno + 1;
        try self.createSegment(next);
        const name = wal.segmentFilename(next);
        self.file = try wal.File.openAt(self.io, self.dir, &name);
        self.segno = next;
        self.offset = header_size;
        self.next_lsn = wal.segmentBase(next, self.segment_size) + self.offset;
    }
};
