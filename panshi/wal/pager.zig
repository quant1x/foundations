// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 数据文件与缓冲池: 定长页读写、LRU 缓存、脏页写回与写前规则。
//!
//! 语义以 `panshi/wal/pager.py` 为准。写前规则: 一页只有在日志里覆盖它的记录已 `sync`
//! (`durable_lsn >= page_lsn`)之后, 才允许写进数据文件。刷盘时把连续脏页合并成一次写,
//! 单次不超过 `IO_BATCH_BYTES`。

const std = @import("std");
const wal = @import("wal.zig");
const log_mod = @import("log.zig");

const Frame = struct {
    data: []u8,
    page_lsn: u64,
    dirty: bool,
};

/// 脏页快照: 页号与页内容副本, 由调用方释放。
pub const PageSnapshot = struct {
    pgno: u32,
    data: []u8,
};

pub const Pager = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    page_size: u32,
    log: *log_mod.WalLog,
    max_pages: usize,
    file: wal.File,
    crc: wal.File,
    crc_path: []u8,
    frames: std.AutoHashMap(u32, Frame),
    order: std.ArrayList(u32),
    hits: u64 = 0,
    misses: u64 = 0,

    /// 打开数据文件; `pool_bytes` 换算成页数, 下限 64 页。
    pub fn init(
        io: std.Io,
        allocator: std.mem.Allocator,
        path: []const u8,
        page_size: u32,
        pool_bytes: i64,
        log: *log_mod.WalLog,
    ) !Pager {
        if (pool_bytes <= 0) {
            return error.Size;
        }
        const pages: usize = @intCast(@divTrunc(pool_bytes, @as(i64, page_size)));
        const extension = std.fs.path.extension(path);
        const stem = path[0 .. path.len - extension.len];
        const crc_path = try std.mem.concat(allocator, u8, &.{ stem, ".crc" });
        errdefer allocator.free(crc_path);
        const crc = wal.File.open(io, crc_path) catch |err| switch (err) {
            error.FileNotFound => try wal.File.createTruncate(io, crc_path),
            else => return err,
        };
        return .{
            .io = io,
            .allocator = allocator,
            .page_size = page_size,
            .log = log,
            .max_pages = @max(64, pages),
            .file = try wal.File.open(io, path),
            .crc = crc,
            .crc_path = crc_path,
            .frames = std.AutoHashMap(u32, Frame).init(allocator),
            .order = .empty,
        };
    }

    pub fn deinit(self: *Pager) void {
        var iterator = self.frames.valueIterator();
        while (iterator.next()) |frame| {
            self.allocator.free(frame.data);
        }
        self.frames.deinit();
        self.order.deinit(self.allocator);
        self.file.close();
        self.crc.close();
        self.allocator.free(self.crc_path);
        self.* = undefined;
    }

    /// 读一页; 命中缓冲池直接返回副本。返回的切片由调用方释放。
    pub fn read(self: *Pager, pgno: u32) ![]u8 {
        if (self.frames.getPtr(pgno)) |frame| {
            self.hits += 1;
            try self.touch(pgno);
            return try self.allocator.dupe(u8, frame.data);
        }
        self.misses += 1;
        const data = try self.readDisk(pgno);
        errdefer self.allocator.free(data);
        const result = try self.allocator.dupe(u8, data);
        errdefer self.allocator.free(result);
        try self.insertFrame(pgno, data, 0, false);
        return result;
    }

    /// 把一页放进缓冲池并标脏。
    pub fn write(self: *Pager, pgno: u32, data: []const u8, page_lsn: u64) !void {
        if (data.len != self.page_size) {
            return error.Size;
        }
        if (self.frames.getPtr(pgno)) |frame| {
            @memcpy(frame.data, data);
            frame.page_lsn = page_lsn;
            frame.dirty = true;
            try self.touch(pgno);
        } else {
            const copy = try self.allocator.dupe(u8, data);
            var owned = true;
            errdefer if (owned) self.allocator.free(copy);
            try self.insertFrame(pgno, copy, page_lsn, true);
            owned = false;
        }
        try self.evict();
    }

    /// 恢复专用: 直接整页覆盖数据文件, 不进缓冲池。
    pub fn replayWrite(self: *Pager, pgno: u32, data: []const u8) !void {
        if (data.len != self.page_size) {
            return error.Size;
        }
        if (self.frames.fetchRemove(pgno)) |old| {
            self.removeOrder(pgno);
            self.allocator.free(old.value.data);
        }
        try self.file.writeAt(@as(u64, pgno) * @as(u64, self.page_size), data);
        try self.writeCrc(pgno, data);
    }

    /// 把脏页按页号顺序写回数据文件, 连续页合并成一次写。
    /// 恢复专用: 在现有页镜像上覆盖一段字节, 不进缓冲池。
    pub fn replayPatch(self: *Pager, pgno: u32, offset: u32, chunk: []const u8) !void {
        const start = @as(u64, pgno) * @as(u64, self.page_size);
        const size = try self.file.size();
        const data = try self.allocator.alloc(u8, self.page_size);
        defer self.allocator.free(data);
        @memset(data, 0);
        if (start < size) {
            const take: usize = @intCast(@min(size - start, self.page_size));
            try self.file.readExact(start, data[0..take]);
        }
        @memcpy(data[offset..][0..chunk.len], chunk);
        if (self.frames.fetchRemove(pgno)) |old| {
            self.removeOrder(pgno);
            self.allocator.free(old.value.data);
        }
        try self.file.writeAt(start, data);
        try self.writeCrc(pgno, data);
    }

    /// 取脏页快照并清脏标记; 之后的修改会重新标脏。
    pub fn snapshotDirty(self: *Pager, allocator: std.mem.Allocator) ![]PageSnapshot {
        var pages: std.ArrayList(PageSnapshot) = .empty;
        errdefer {
            for (pages.items) |page| allocator.free(page.data);
            pages.deinit(allocator);
        }
        var iterator = self.frames.iterator();
        while (iterator.next()) |entry| {
            const frame = entry.value_ptr;
            if (!frame.dirty) continue;
            const data = try allocator.dupe(u8, frame.data);
            try pages.append(allocator, .{ .pgno = entry.key_ptr.*, .data = data });
            frame.dirty = false;
        }
        std.mem.sort(PageSnapshot, pages.items, {}, struct {
            fn lessThan(_: void, left: PageSnapshot, right: PageSnapshot) bool {
                return left.pgno < right.pgno;
            }
        }.lessThan);
        return pages.toOwnedSlice(allocator);
    }

    pub fn flush(self: *Pager, sync: bool) !usize {
        var dirty: std.ArrayList(u32) = .empty;
        defer dirty.deinit(self.allocator);
        var iterator = self.frames.iterator();
        while (iterator.next()) |entry| {
            if (entry.value_ptr.dirty) {
                try dirty.append(self.allocator, entry.key_ptr.*);
            }
        }
        std.mem.sort(u32, dirty.items, {}, std.sort.asc(u32));
        if (dirty.items.len == 0) {
            if (sync) {
                try self.file.sync();
                try self.crc.sync();
            }
            return 0;
        }

        const page_bytes: usize = self.page_size;
        var start: usize = 0;
        for (dirty.items, 0..) |pgno, index| {
            const is_last = index + 1 == dirty.items.len;
            const disjoint = !is_last and dirty.items[index + 1] != pgno + 1;
            const too_big = (index - start + 2) * page_bytes > wal.IO_BATCH_BYTES;
            if (is_last or disjoint or too_big) {
                try self.persistRun(dirty.items[start .. index + 1]);
                start = index + 1;
            }
        }
        if (sync) {
            try self.file.sync();
            try self.crc.sync();
        }
        return dirty.items.len;
    }

    pub fn truncatePages(self: *Pager, page_count: u32) !void {
        try self.file.truncate(@as(u64, page_count) * @as(u64, self.page_size));
        try self.crc.truncate(@as(u64, page_count) * 4);
    }

    /// 为已有页补齐缺失的校验值, 并把校验表截到 `page_count` 项。
    pub fn ensureCrcs(self: *Pager, page_count: u32) !void {
        const data_pages: u32 = @intCast((try self.file.size()) / self.page_size);
        const limit = @min(page_count, data_pages);
        const page = try self.allocator.alloc(u8, self.page_size);
        defer self.allocator.free(page);
        var pgno: u32 = 0;
        while (pgno < limit) : (pgno += 1) {
            if (try self.crc.size() >= @as(u64, pgno) * 4 + 4) {
                continue;
            }
            try self.file.readExact(@as(u64, pgno) * @as(u64, self.page_size), page);
            try self.writeCrc(pgno, page);
        }
        if (try self.crc.size() > @as(u64, page_count) * 4) {
            try self.crc.truncate(@as(u64, page_count) * 4);
        }
    }

    pub fn close(self: *Pager) void {
        self.file.close();
        self.crc.close();
    }

    pub fn cachedPages(self: *const Pager) usize {
        return self.frames.count();
    }

    pub fn dirtyPages(self: *Pager) usize {
        var count: usize = 0;
        var iterator = self.frames.valueIterator();
        while (iterator.next()) |frame| {
            if (frame.dirty) {
                count += 1;
            }
        }
        return count;
    }

    fn readDisk(self: *Pager, pgno: u32) ![]u8 {
        const offset = @as(u64, pgno) * @as(u64, self.page_size);
        const length = try self.file.size();
        if (offset + @as(u64, self.page_size) > length) {
            return error.Corrupt;
        }
        const data = try self.allocator.alloc(u8, self.page_size);
        errdefer self.allocator.free(data);
        try self.file.readExact(offset, data);
        const expected = (try self.readCrc(pgno)) orelse return error.Corrupt;
        if (wal.crc32c(data, 0) != expected) {
            return error.Corrupt;
        }
        return data;
    }

    fn insertFrame(self: *Pager, pgno: u32, data: []u8, page_lsn: u64, dirty: bool) !void {
        errdefer _ = self.frames.remove(pgno);
        try self.frames.put(pgno, .{ .data = data, .page_lsn = page_lsn, .dirty = dirty });
        try self.order.append(self.allocator, pgno);
    }

    fn touch(self: *Pager, pgno: u32) !void {
        self.removeOrder(pgno);
        try self.order.append(self.allocator, pgno);
    }

    fn removeOrder(self: *Pager, pgno: u32) void {
        for (self.order.items, 0..) |item, index| {
            if (item == pgno) {
                _ = self.order.orderedRemove(index);
                return;
            }
        }
    }

    fn evict(self: *Pager) !void {
        while (self.frames.count() > self.max_pages) {
            const pgno = self.order.items[0];
            if (self.frames.getPtr(pgno)) |frame| {
                if (frame.dirty) {
                    try self.persistRun(&.{pgno});
                }
            }
            _ = self.order.orderedRemove(0);
            if (self.frames.fetchRemove(pgno)) |old| {
                self.allocator.free(old.value.data);
            }
        }
    }

    fn readCrc(self: *Pager, pgno: u32) !?u32 {
        var raw: [4]u8 = undefined;
        const count = try self.crc.readAt(@as(u64, pgno) * 4, &raw);
        if (count != 4) {
            return null;
        }
        return std.mem.readInt(u32, &raw, .little);
    }

    fn writeCrc(self: *Pager, pgno: u32, data: []const u8) !void {
        var raw: [4]u8 = undefined;
        std.mem.writeInt(u32, &raw, wal.crc32c(data, 0), .little);
        try self.crc.writeAt(@as(u64, pgno) * 4, &raw);
    }

    fn persistRun(self: *Pager, run: []const u32) !void {
        var max_lsn: u64 = 0;
        var blob: std.ArrayList(u8) = .empty;
        defer blob.deinit(self.allocator);
        for (run) |pgno| {
            if (self.frames.getPtr(pgno)) |frame| {
                max_lsn = @max(max_lsn, frame.page_lsn);
                try blob.appendSlice(self.allocator, frame.data);
            }
        }
        if (self.log.durable_lsn < max_lsn) {
            try self.log.sync();
        }
        try self.file.writeAt(@as(u64, run[0]) * @as(u64, self.page_size), blob.items);
        for (run) |pgno| {
            if (self.frames.getPtr(pgno)) |frame| {
                try self.writeCrc(pgno, frame.data);
                frame.dirty = false;
            }
        }
    }
};
