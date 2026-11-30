// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 页存储门脸: 事务、页分配、提交、checkpoint 与打开即恢复。
//!
//! 语义以 `panshi/wal/store.py` 为准。一个库目录由 `store.data`(定长页) 与 `wal/`(段文件)
//! 组成。写事务在私有页副本上修改, 提交时按页号升序把变化页的整页镜像写进 WAL, `sync`
//! 成功后放进缓冲池 —— 读者只看到已提交状态。打开时从最后一个 checkpoint 起重放整页镜像,
//! 并截掉撕裂尾部。

const std = @import("std");
const wal = @import("wal.zig");
const log_mod = @import("log.zig");
const pager_mod = @import("pager.zig");
const reader_mod = @import("reader.zig");
const lock_mod = @import("lock.zig");

/// 一次提交在锁内得到的结果; `wrote=false` 表示没有记录需要落盘。
const CommitResult = struct {
    lsn: u64,
    wrote: bool,
};

/// 业务侧传入的库配置, 一经建库即成为格式身份的一部分。
pub const StoreConfig = struct {
    /// 页大小, 512..65536 的 2 的幂; 不随 OS 页大小漂移。
    page_size: u32 = wal.DEFAULT_PAGE_SIZE,
    /// WAL 段大小, 1 MiB..1 GiB 的 2 的幂。
    segment_size: u64 = wal.DEFAULT_SEGMENT_SIZE,
    /// 缓冲池字节数。
    pool_bytes: i64 = wal.DEFAULT_POOL_BYTES,
    /// WAL 增长到该字节数时由后台维护线程 checkpoint; `null` 关闭。
    auto_checkpoint_bytes: ?u64 = wal.DEFAULT_AUTO_CHECKPOINT_BYTES,
    /// 后台维护间隔(毫秒); 0 时自动 checkpoint 仍以 100ms 运行。
    flush_interval_ms: u32 = 0,
    /// 提交是否 `sync` WAL; `false` 只用于测试与非持久场景。
    sync: bool = true,
};

/// 库的运行时统计。
pub const StoreStats = struct {
    page_count: u32 = 0,
    free_pages: u32 = 0,
    cached_pages: usize = 0,
    dirty_pages: usize = 0,
    pool_hits: u64 = 0,
    pool_misses: u64 = 0,
    oldest_lsn: u64 = 0,
    next_lsn: u64 = 0,
    durable_lsn: u64 = 0,
    segment_count: usize = 0,
    wal_bytes: u64 = 0,
    checkpoint_lsn: u64 = 0,
    commits: u64 = 0,
};

/// 一次 checkpoint 的结果。
pub const CheckpointStats = struct {
    pages_written: usize = 0,
    redo_lsn: u64 = 0,
    segments_removed: usize = 0,
};

/// 打开时恢复过程的结论。
pub const RecoveryReport = struct {
    torn_at: ?u64 = null,
    reason: []const u8 = "",
    replayed_batches: u64 = 0,
    replayed_pages: u64 = 0,
    end_lsn: u64 = 0,
    checkpoint_lsn: u64 = 0,
};

const Replayed = struct {
    batches: u64,
    pages: u64,
};

/// 单写者事务: 页副本、分配、释放与提交。
///
/// 由 `PageStore.begin()` 创建; `commit()` 或 `rollback()` 之后不可再用。
/// 调用方负责在事务结束后调用 `deinit`。
pub const PageTx = struct {
    store: *PageStore,
    copies: std.AutoHashMap(u32, []u8),
    new_pages: std.AutoHashMap(u32, void),
    freed: std.AutoHashMap(u32, void),
    done: bool = false,

    /// 释放页副本与自身; 未提交的事务在这里被丢弃。
    pub fn deinit(self: *PageTx) void {
        if (!self.done) {
            self.store.finishTx(self);
        }
        var iterator = self.copies.valueIterator();
        while (iterator.next()) |page| {
            self.store.allocator.free(page.*);
        }
        self.copies.deinit();
        self.new_pages.deinit();
        self.freed.deinit();
        self.store.allocator.destroy(self);
    }

    /// 事务视图下的页数(含本次分配)。
    pub fn pageCount(self: *PageTx) !u32 {
        if (self.copies.get(0)) |page0| {
            return (try wal.decodePage0(page0)).page_count;
        }
        return self.store.page_count;
    }

    /// 取一页的私有副本, 可原地修改; 生命周期到事务结束。
    pub fn get(self: *PageTx, pgno: u32) ![]u8 {
        self.store.lockStore();
        defer self.store.unlockStore();
        try self.ensureAlive();
        const limit = try self.pageCount();
        if (pgno < 1 or pgno >= limit) {
            return error.Corrupt;
        }
        if (self.freed.contains(pgno)) {
            return error.State;
        }
        if (self.copies.getPtr(pgno)) |page| {
            return page.*;
        }
        const data = try self.store.pager.read(pgno);
        errdefer self.store.allocator.free(data);
        try self.copies.put(pgno, data);
        return data;
    }

    /// 分配一页: 优先复用空闲页, 否则追加到文件末尾。
    pub fn allocate(self: *PageTx) !u32 {
        self.store.lockStore();
        defer self.store.unlockStore();
        try self.ensureAlive();
        try self.ensurePage0();
        var header = try wal.decodePage0(self.copies.get(0).?);
        var pgno: u32 = 0;
        if (header.free_head != 0) {
            pgno = header.free_head;
            if (pgno < 1 or pgno >= header.page_count) {
                return error.Corrupt;
            }
            var free_page: []u8 = undefined;
            if (self.copies.getPtr(pgno)) |page| {
                free_page = page.*;
            } else {
                const data = try self.store.pager.read(pgno);
                errdefer self.store.allocator.free(data);
                try self.copies.put(pgno, data);
                free_page = data;
            }
            header.free_head = wal.readU32(free_page, 0);
            header.free_pages -= 1;
            const blank = try self.store.allocator.alloc(u8, self.store.config.page_size);
            @memset(blank, 0);
            self.store.allocator.free(free_page);
            self.copies.put(pgno, blank) catch |err| {
                self.store.allocator.free(blank);
                return err;
            };
            try self.new_pages.put(pgno, {});
            _ = self.freed.remove(pgno);
        } else {
            pgno = header.page_count;
            header.page_count += 1;
            const blank = try self.store.allocator.alloc(u8, self.store.config.page_size);
            @memset(blank, 0);
            self.copies.put(pgno, blank) catch |err| {
                self.store.allocator.free(blank);
                return err;
            };
            try self.new_pages.put(pgno, {});
        }
        try self.storePage0(header);
        return pgno;
    }

    /// 释放一页, 压入空闲页链表。
    pub fn free(self: *PageTx, pgno: u32) !void {
        self.store.lockStore();
        defer self.store.unlockStore();
        try self.ensureAlive();
        const limit = try self.pageCount();
        if (pgno < 1 or pgno >= limit) {
            return error.Corrupt;
        }
        if (self.freed.contains(pgno)) {
            return error.State;
        }
        try self.ensurePage0();
        var header = try wal.decodePage0(self.copies.get(0).?);
        var page: []u8 = undefined;
        if (self.copies.getPtr(pgno)) |slot| {
            page = slot.*;
        } else {
            const data = try self.store.pager.read(pgno);
            errdefer self.store.allocator.free(data);
            try self.copies.put(pgno, data);
            page = data;
        }
        @memset(page, 0);
        wal.writeU32(page, 0, header.free_head);
        header.free_head = pgno;
        header.free_pages += 1;
        try self.storePage0(header);
        try self.freed.put(pgno, {});
    }

    /// 提交事务: 追加 WAL 后释放事务位, 等本批落盘后返回。
    pub fn commit(self: *PageTx) !u64 {
        self.store.lockStore();
        self.ensureAlive() catch |err| {
            self.store.unlockStore();
            return err;
        };
        const result = self.store.commitTx(self) catch |err| {
            self.store.unlockStore();
            return err;
        };
        self.store.unlockStore();
        if (result.wrote) {
            try self.store.awaitDurable(result.lsn);
            try self.store.maybeCrash("after_wal_sync");
            try self.store.maybeCrash("after_pool_apply");
            self.store.lockStore();
            defer self.store.unlockStore();
        }
        return result.lsn;
    }

    /// 回滚事务: 丢弃全部私有副本。
    pub fn rollback(self: *PageTx) !void {
        self.store.lockStore();
        defer self.store.unlockStore();
        try self.ensureAlive();
        self.store.finishTx(self);
    }

    fn finish(self: *PageTx) void {
        self.done = true;
        self.store.tx_open = false;
        self.store.active_tx = null;
    }

    fn ensureAlive(self: *PageTx) !void {
        if (self.done) {
            return error.State;
        }
    }

    fn ensurePage0(self: *PageTx) !void {
        if (self.copies.contains(0)) {
            return;
        }
        const data = try self.store.pager.read(0);
        errdefer self.store.allocator.free(data);
        try self.copies.put(0, data);
    }

    fn storePage0(self: *PageTx, header: wal.Page0Header) !void {
        const encoded = try wal.encodePage0(header);
        const page0 = self.copies.getPtr(0) orelse return error.State;
        @memcpy(page0.*[0..wal.PAGE0_HEADER_SIZE], &encoded);
    }
};

/// 以 WAL 为核心的页存储: 事务、页分配、提交、checkpoint 与打开即恢复。
///
/// 提交先按页号升序把变化页写进 WAL, 追加完成后放进缓冲池并释放事务位; `commit` 等本批
/// LSN 落盘后返回。并发提交共享同一次 `sync`, 后一批可以在前一批等待落盘时继续追加。
pub const PageStore = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    root: []const u8,
    wal_path: []const u8,
    data_path: []const u8,
    config: StoreConfig,
    store_id: wal.StoreId,
    page_count: u32,
    free_head: u32,
    free_pages: u32,
    log: log_mod.WalLog,
    pager: pager_mod.Pager,
    last_record_lsn: u64 = 0,
    last_checkpoint_lsn: u64 = 0,
    commits: u64 = 0,
    images: std.AutoHashMap(u32, []u8),
    lock: ?lock_mod.LockFile = null,
    lock_path: ?[]u8 = null,
    recovery: RecoveryReport,
    tx_open: bool = false,
    active_tx: ?*PageTx = null,
    closed: bool = false,
    mutex: std.Io.Mutex = .init,
    checkpoint_mutex: std.Io.Mutex = .init,
    flush_cv: std.Io.Condition = .init,
    sync_cv: std.Io.Condition = .init,
    syncing: bool = false,
    sync_error: ?anyerror = null,
    debug_crash_at: ?[]const u8 = null,
    flush_stop: bool = false,
    flush_thread: ?std.Thread = null,
    /// 后台线程遇到 I/O 错误时记录下原始错误后退出。
    flush_error: ?anyerror = null,

    /// 打开或建库; `store_id` 只在建库时生效, `null` 表示随机生成。
    pub fn open(
        io: std.Io,
        allocator: std.mem.Allocator,
        path: []const u8,
        config: StoreConfig,
        store_id: ?wal.StoreId,
    ) !*PageStore {
        return openImpl(io, allocator, path, config, store_id, null);
    }

    /// 打开或建库, 并启用测试崩溃注入点。
    pub fn openWithCrash(
        io: std.Io,
        allocator: std.mem.Allocator,
        path: []const u8,
        config: StoreConfig,
        store_id: ?wal.StoreId,
        stage: ?[]const u8,
    ) !*PageStore {
        return openImpl(io, allocator, path, config, store_id, stage);
    }

    fn openImpl(
        io: std.Io,
        allocator: std.mem.Allocator,
        path: []const u8,
        config: StoreConfig,
        store_id: ?wal.StoreId,
        stage: ?[]const u8,
    ) !*PageStore {
        try validateConfig(config);
        var lock_opt: ?lock_mod.LockFile = null;
        const lock_file_path = try std.fs.path.join(allocator, &.{ path, "store.lock" });
        errdefer allocator.free(lock_file_path);
        errdefer if (lock_opt) |*held| held.release();
        lock_opt = try lock_mod.LockFile.acquire(io, lock_file_path, false, false);

        const root = try allocator.dupe(u8, path);
        errdefer allocator.free(root);
        const data_path = try std.fs.path.join(allocator, &.{ path, "store.data" });
        errdefer allocator.free(data_path);
        const wal_path = try std.fs.path.join(allocator, &.{ path, "wal" });
        errdefer allocator.free(wal_path);

        const self = try allocator.create(PageStore);
        errdefer allocator.destroy(self);
        self.io = io;
        self.allocator = allocator;
        self.root = root;
        self.wal_path = wal_path;
        self.data_path = data_path;
        self.config = config;
        self.page_count = 1;
        self.free_head = 0;
        self.free_pages = 0;
        self.last_record_lsn = 0;
        self.last_checkpoint_lsn = 0;
        self.commits = 0;
        self.images = std.AutoHashMap(u32, []u8).init(allocator);
        self.recovery = .{};
        self.tx_open = false;
        self.active_tx = null;
        self.closed = false;
        self.mutex = .init;
        self.checkpoint_mutex = .init;
        self.flush_cv = .init;
        self.sync_cv = .init;
        self.syncing = false;
        self.sync_error = null;
        self.debug_crash_at = stage;
        self.flush_stop = false;
        self.flush_thread = null;
        self.flush_error = null;
        self.log = undefined;
        self.pager = undefined;

        try std.Io.Dir.cwd().createDirPath(io, path);
        const header = try self.openData(store_id);
        self.store_id = header.store_id;
        self.page_count = header.page_count;
        self.free_pages = header.free_pages;

        const reader = try reader_mod.WalReader.init(
            io,
            allocator,
            self.wal_path,
            config.page_size,
            config.segment_size,
            self.store_id,
        );
        var scan = try reader.scan(0);
        defer scan.deinit();

        self.log = try log_mod.WalLog.init(
            io,
            allocator,
            self.wal_path,
            config.page_size,
            config.segment_size,
            self.store_id,
            header.generation,
        );
        errdefer self.log.deinit();

        self.pager = try pager_mod.Pager.init(
            io,
            allocator,
            self.data_path,
            config.page_size,
            config.pool_bytes,
            &self.log,
        );
        errdefer self.pager.deinit();
        try self.pager.ensureCrcs(header.page_count);

        const replayed = try self.replay(&scan);
        _ = try self.pager.flush(true);

        const page0 = try self.pager.read(0);
        defer self.allocator.free(page0);
        const refreshed = try wal.decodePage0(page0);
        self.page_count = refreshed.page_count;
        self.free_head = refreshed.free_head;
        self.free_pages = refreshed.free_pages;
        try self.pager.truncatePages(self.page_count);
        try self.log.rewind(scan.end_lsn);

        self.last_checkpoint_lsn = if (scan.lastCheckpoint()) |last| last.lsn else 0;
        self.last_record_lsn = scan.lastRecordLsn();
        const reason = try allocator.dupe(u8, scan.reason);
        errdefer allocator.free(reason);
        self.recovery = .{
            .torn_at = scan.torn_at,
            .reason = reason,
            .replayed_batches = replayed.batches,
            .replayed_pages = replayed.pages,
            .end_lsn = scan.end_lsn,
            .checkpoint_lsn = self.last_checkpoint_lsn,
        };
        try wal.fsyncDir(io, path);
        if (config.flush_interval_ms > 0 or config.auto_checkpoint_bytes != null) {
            self.flush_thread = try std.Thread.spawn(.{}, flushLoop, .{self});
        }
        self.lock = lock_opt;
        self.lock_path = lock_file_path;
        lock_opt = null;
        return self;
    }

    /// 关闭文件; 释放本实例与路径。
    pub fn deinit(self: *PageStore) void {
        self.close();
        self.pager.deinit();
        self.log.deinit();
        var images = self.images.valueIterator();
        while (images.next()) |value| {
            self.allocator.free(value.*);
        }
        self.images.deinit();
        if (self.lock_path) |path| {
            if (self.lock) |*held| held.release();
            self.lock = null;
            self.allocator.free(path);
            self.lock_path = null;
        }
        self.allocator.free(self.recovery.reason);
        self.allocator.free(self.data_path);
        self.allocator.free(self.wal_path);
        self.allocator.free(self.root);
        self.allocator.destroy(self);
    }

    /// 建库时确定、随数据文件与段文件复制的 16 字节库标识。
    pub fn storeId(self: *const PageStore) wal.StoreId {
        return self.store_id;
    }

    /// 已提交的页数(含页 0)。
    pub fn pageCount(self: *const PageStore) u32 {
        return self.page_count;
    }

    /// 读取一页的已提交内容; 返回的切片由调用方释放。
    pub fn get(self: *PageStore, pgno: u32) ![]u8 {
        self.lockStore();
        defer self.unlockStore();
        if (pgno < 1 or pgno >= self.page_count) {
            return error.Corrupt;
        }
        return self.pager.read(pgno);
    }

    pub fn stats(self: *PageStore) !StoreStats {
        self.lockStore();
        defer self.unlockStore();
        return .{
            .page_count = self.page_count,
            .free_pages = self.free_pages,
            .cached_pages = self.pager.cachedPages(),
            .dirty_pages = self.pager.dirtyPages(),
            .pool_hits = self.pager.hits,
            .pool_misses = self.pager.misses,
            .oldest_lsn = self.log.oldestLsn(),
            .next_lsn = self.log.next_lsn,
            .durable_lsn = self.log.durable_lsn,
            .segment_count = try self.log.segmentCount(),
            .wal_bytes = try self.log.sizeBytes(),
            .checkpoint_lsn = self.last_checkpoint_lsn,
            .commits = self.commits,
        };
    }

    /// 打开时的恢复结论。
    pub fn recoveryReport(self: *const PageStore) *const RecoveryReport {
        return &self.recovery;
    }

    /// 开始一个写事务; 同一时刻只允许一个未提交事务。
    ///
    /// 提交者在等待 WAL 落盘期间已经释放事务位, 所以另一个线程可以开始下一个事务;
    /// 两者的提交仍按 WAL 追加顺序串行。
    pub fn begin(self: *PageStore) !*PageTx {
        self.lockStore();
        defer self.unlockStore();
        if (self.tx_open) {
            return error.State;
        }
        const tx = try self.allocator.create(PageTx);
        tx.* = .{
            .store = self,
            .copies = std.AutoHashMap(u32, []u8).init(self.allocator),
            .new_pages = std.AutoHashMap(u32, void).init(self.allocator),
            .freed = std.AutoHashMap(u32, void).init(self.allocator),
        };
        self.tx_open = true;
        self.active_tx = tx;
        return tx;
    }

    /// 把缓冲池中的脏页写回数据文件(不 `sync`), 返回写回的页数。
    pub fn flush(self: *PageStore) !usize {
        self.lockStore();
        defer self.unlockStore();
        return self.pager.flush(false);
    }

    /// 刷盘并推进 redo 点, 回收 redo 之前的整段。
    pub fn checkpoint(self: *PageStore) !CheckpointStats {
        self.checkpoint_mutex.lockUncancelable(self.io);
        defer self.checkpoint_mutex.unlock(self.io);
        self.lockStore();
        defer self.unlockStore();
        if (self.flush_error) |err| {
            return err;
        }
        while (self.syncing) {
            self.sync_cv.waitUncancelable(self.io, &self.mutex);
        }
        return self.checkpointLocked(0);
    }

    fn checkpointLocked(self: *PageStore, recycle_limit: usize) !CheckpointStats {
        if (self.tx_open) {
            return error.State;
        }
        try self.log.sync();
        const pages = try self.pager.flush(true);
        try self.maybeCrash("after_data_flush");
        const redo_lsn = self.log.next_lsn +
            wal.alignUp(@as(u64, wal.RECORD_HEADER_SIZE) + wal.CHECKPOINT_PAYLOAD_SIZE, wal.ALIGNMENT);
        const payload = wal.encodeCheckpointPayload(redo_lsn, self.page_count);
        const checkpoint_lsn = try self.log.append(wal.KIND_CHECKPOINT, self.last_record_lsn, 0, &payload);
        try self.log.sync();
        try self.maybeCrash("after_checkpoint_record");
        var images = self.images.valueIterator();
        while (images.next()) |value| {
            self.allocator.free(value.*);
        }
        self.images.clearRetainingCapacity();
        self.last_record_lsn = checkpoint_lsn;
        self.last_checkpoint_lsn = checkpoint_lsn;
        const removed = try self.log.recycleLimited(
            wal.segmentOf(redo_lsn, self.config.segment_size),
            recycle_limit,
        );
        return .{
            .pages_written = pages,
            .redo_lsn = redo_lsn,
            .segments_removed = removed,
        };
    }

    /// 结束未完成事务并关闭文件; 需要持久化的调用方先 `commit` 或 `checkpoint`。
    pub fn close(self: *PageStore) void {
        if (self.closed) {
            return;
        }
        self.stopFlushThread();
        self.lockStore();
        defer self.unlockStore();
        while (self.syncing) {
            self.sync_cv.waitUncancelable(self.io, &self.mutex);
        }
        self.closed = true;
        if (self.active_tx) |tx| {
            tx.done = true;
        }
        self.active_tx = null;
        self.tx_open = false;
        self.pager.close();
        self.log.close();
    }

    fn commitTx(self: *PageStore, tx: *PageTx) !CommitResult {
        if (self.sync_error) |err| {
            return err;
        }
        if (self.flush_error) |err| {
            return err;
        }
        var changed: std.ArrayList(u32) = .empty;
        defer changed.deinit(self.allocator);
        var iterator = tx.copies.iterator();
        while (iterator.next()) |entry| {
            const pgno = entry.key_ptr.*;
            if (tx.new_pages.contains(pgno)) {
                try changed.append(self.allocator, pgno);
                continue;
            }
            const base = try self.pager.read(pgno);
            defer self.allocator.free(base);
            if (!std.mem.eql(u8, entry.value_ptr.*, base)) {
                try changed.append(self.allocator, pgno);
            }
        }
        std.mem.sort(u32, changed.items, {}, std.sort.asc(u32));
        const page_count = try tx.pageCount();
        if (changed.items.len == 0) {
            self.finishTx(tx);
            return .{ .lsn = self.log.next_lsn, .wrote = false };
        }

        const batch_start = self.log.next_lsn;
        var prev = self.last_record_lsn;
        var written: usize = 0;
        for (changed.items) |pgno| {
            const page = tx.copies.get(pgno).?;
            if (self.images.getPtr(pgno)) |base_ptr| {
                const base = base_ptr.*;
                var start_index: usize = 0;
                while (start_index < page.len and base[start_index] == page[start_index]) : (start_index += 1) {}
                if (start_index == page.len) {
                    continue;
                }
                var end_index: usize = page.len - 1;
                while (base[end_index] == page[end_index]) : (end_index -= 1) {}
                const chunk = page[start_index .. end_index + 1];
                if (12 + chunk.len < 8 + self.config.page_size) {
                    const payload = try wal.encodeDeltaPayload(self.allocator, pgno, @intCast(start_index), chunk);
                    defer self.allocator.free(payload);
                    prev = try self.log.append(wal.KIND_PAGE_DELTA, prev, batch_start, payload);
                } else {
                    prev = try self.appendFull(pgno, page, prev, batch_start);
                }
                self.allocator.free(base_ptr.*);
                base_ptr.* = try self.allocator.dupe(u8, page);
            } else {
                prev = try self.appendFull(pgno, page, prev, batch_start);
                try self.images.put(pgno, try self.allocator.dupe(u8, page));
            }
            written += 1;
        }
        if (written == 0) {
            tx.finish();
            return .{ .lsn = self.log.next_lsn, .wrote = false };
        }
        var count_bytes: [4]u8 = undefined;
        wal.writeU32(&count_bytes, 0, page_count);
        const commit_lsn = try self.log.append(wal.KIND_COMMIT, prev, batch_start, &count_bytes);
        try self.maybeCrash("after_wal_append");
        for (changed.items) |pgno| {
            try self.pager.write(pgno, tx.copies.get(pgno).?, commit_lsn);
        }
        if (tx.copies.get(0)) |page0| {
            const header = try wal.decodePage0(page0);
            self.page_count = header.page_count;
            self.free_head = header.free_head;
            self.free_pages = header.free_pages;
        }
        self.last_record_lsn = commit_lsn;
        self.commits += 1;
        self.finishTx(tx);
        return .{ .lsn = commit_lsn, .wrote = true };
    }

    fn finishTx(self: *PageStore, tx: *PageTx) void {
        tx.done = true;
        self.tx_open = false;
        self.active_tx = null;
    }

    fn appendFull(self: *PageStore, pgno: u32, page: []const u8, prev: u64, batch_start: u64) !u64 {
        const payload = try self.allocator.alloc(u8, 8 + self.config.page_size);
        defer self.allocator.free(payload);
        @memset(payload, 0);
        wal.writeU32(payload, 0, pgno);
        @memcpy(payload[8..], page);
        return self.log.append(wal.KIND_PAGE, prev, batch_start, payload);
    }

    fn maybeCrash(self: *const PageStore, stage: []const u8) !void {
        if (self.debug_crash_at) |value| {
            if (std.mem.eql(u8, value, stage)) {
                return error.Injected;
            }
        }
    }

    fn autoCheckpointDue(self: *const PageStore) bool {
        const limit = self.config.auto_checkpoint_bytes orelse return false;
        const keep = wal.segmentOf(self.last_checkpoint_lsn, self.config.segment_size);
        const backlog = self.log.oldestLsn() < keep * self.config.segment_size;
        return self.log.next_lsn - self.last_checkpoint_lsn >= limit or backlog;
    }

    /// 等待 `commit_lsn` 落盘; 并发提交共享同一次 `sync`。
    fn awaitDurable(self: *PageStore, commit_lsn: u64) !void {
        if (!self.config.sync) {
            return;
        }
        self.lockStore();
        defer self.unlockStore();
        while (true) {
            if (self.log.durable_lsn >= commit_lsn) {
                return;
            }
            if (self.sync_error) |err| {
                return err;
            }
            if (self.syncing) {
                self.sync_cv.waitUncancelable(self.io, &self.mutex);
                continue;
            }
            const target = self.log.next_lsn;
            var handle = self.log.syncHandle() catch |err| {
                self.sync_error = err;
                self.syncing = false;
                self.sync_cv.broadcast(self.io);
                return err;
            };
            self.syncing = true;
            self.unlockStore();
            handle.sync() catch |err| {
                handle.close();
                self.lockStore();
                self.sync_error = err;
                self.syncing = false;
                self.sync_cv.broadcast(self.io);
                return err;
            };
            handle.close();
            self.lockStore();
            self.log.markDurable(target);
            self.syncing = false;
            self.sync_cv.broadcast(self.io);
        }
    }

    fn lockStore(self: *PageStore) void {
        self.mutex.lockUncancelable(self.io);
    }

    fn unlockStore(self: *PageStore) void {
        self.mutex.unlock(self.io);
    }

    /// 后台按间隔把脏页写回数据文件; 遇到 I/O 错误记录后退出。
    fn flushLoop(self: *PageStore) void {
        const interval: u32 = if (self.config.flush_interval_ms > 0)
            self.config.flush_interval_ms
        else
            100;
        const timeout: std.Io.Timeout = .{ .duration = .{
            .raw = .fromMilliseconds(@intCast(interval)),
            .clock = .real,
        } };
        while (true) {
            self.lockStore();
            const waited = self.flush_cv.waitTimeout(self.io, &self.mutex, timeout);
            if (self.flush_stop) {
                self.unlockStore();
                return;
            }
            if (waited) |_| {} else |err| switch (err) {
                error.Timeout => {},
                else => {
                    self.unlockStore();
                    return;
                },
            }
            if (self.config.flush_interval_ms > 0) {
                _ = self.pager.flush(false) catch |err| {
                    self.flush_error = err;
                    self.unlockStore();
                    return;
                };
            }
            const due = !self.tx_open and !self.syncing and self.autoCheckpointDue();
            self.unlockStore();
            if (due) {
                self.backgroundCheckpoint(4) catch |err| {
                    self.flush_error = err;
                    return;
                };
            }
        }
    }

    /// 两阶段 checkpoint: 锁内取快照, 锁外刷盘, 再锁内写记录与回收。
    fn backgroundCheckpoint(self: *PageStore, recycle_limit: usize) !void {
        self.checkpoint_mutex.lockUncancelable(self.io);
        defer self.checkpoint_mutex.unlock(self.io);

        self.lockStore();
        if (self.tx_open or self.syncing or self.flush_error != null) {
            self.unlockStore();
            return;
        }
        try self.log.sync();
        const target_lsn = self.log.next_lsn;
        const page_count = self.page_count;
        const snapshot = self.pager.snapshotDirty(self.allocator) catch |err| {
            self.unlockStore();
            return err;
        };
        self.unlockStore();
        defer {
            for (snapshot) |page| self.allocator.free(page.data);
            self.allocator.free(snapshot);
        }

        try self.writeSnapshot(snapshot);

        self.lockStore();
        defer self.unlockStore();
        const payload = wal.encodeCheckpointPayload(target_lsn, page_count);
        const checkpoint_lsn = try self.log.append(wal.KIND_CHECKPOINT, self.last_record_lsn, 0, &payload);
        try self.log.sync();
        var images = self.images.valueIterator();
        while (images.next()) |value| {
            self.allocator.free(value.*);
        }
        self.images.clearRetainingCapacity();
        self.last_record_lsn = checkpoint_lsn;
        self.last_checkpoint_lsn = checkpoint_lsn;
        _ = try self.log.recycleLimited(
            wal.segmentOf(target_lsn, self.config.segment_size),
            recycle_limit,
        );
    }

    /// 把快照页与校验值写到数据文件与校验表, 然后 fsync 两者。
    fn writeSnapshot(self: *PageStore, pages: []const pager_mod.PageSnapshot) !void {
        var data = try wal.File.open(self.io, self.data_path);
        defer data.close();
        var crc_buf: [192]u8 = undefined;
        const crc_path = try std.fmt.bufPrint(&crc_buf, "{s}/store.crc", .{self.root});
        var crc = try wal.File.open(self.io, crc_path);
        defer crc.close();
        for (pages) |page| {
            try data.writeAt(@as(u64, page.pgno) * self.config.page_size, page.data);
            var bytes: [4]u8 = undefined;
            wal.writeU32(&bytes, 0, wal.crc32c(page.data, 0));
            try crc.writeAt(@as(u64, page.pgno) * 4, &bytes);
        }
        try data.sync();
        try crc.sync();
    }

    /// 停掉后台线程并等待其退出; 没有线程时直接返回。
    fn stopFlushThread(self: *PageStore) void {
        const thread = self.flush_thread orelse return;
        self.lockStore();
        self.flush_stop = true;
        self.flush_cv.signal(self.io);
        self.unlockStore();
        thread.join();
        self.flush_thread = null;
    }

    fn replay(self: *PageStore, scan: *const reader_mod.WalScan) !Replayed {
        const redo: u64 = if (scan.lastCheckpoint()) |last| (try wal.decodeCheckpointPayload(last.payload)).redo_lsn else 0;
        var batches: u64 = 0;
        var pages: u64 = 0;
        for (scan.batches) |batch| {
            if (batch.start_lsn < redo) {
                continue;
            }
            batches += 1;
            for (batch.records) |record| {
                if (record.kind == wal.KIND_PAGE_DELTA) {
                    const delta = try wal.decodeDelta(record.payload, self.config.page_size);
                    try self.pager.replayPatch(delta.pgno, delta.offset, delta.chunk);
                } else {
                    const pgno = wal.readU32(record.payload, 0);
                    try self.pager.replayWrite(pgno, record.payload[8..]);
                }
                pages += 1;
            }
        }
        return .{ .batches = batches, .pages = pages };
    }

    fn openData(self: *PageStore, store_id: ?wal.StoreId) !wal.Page0Header {
        const stat: ?std.Io.File.Stat = blk: {
            const value = std.Io.Dir.cwd().statFile(self.io, self.data_path, .{}) catch |err| switch (err) {
                error.FileNotFound => break :blk null,
                else => return err,
            };
            break :blk value;
        };
        if (stat) |info| {
            if (info.size > 0) {
                if (info.size < wal.PAGE0_HEADER_SIZE) {
                    return error.Corrupt;
                }
                var file = try wal.File.open(self.io, self.data_path);
                defer file.close();
                var raw: [wal.PAGE0_HEADER_SIZE]u8 = undefined;
                try file.readExact(0, &raw);
                const header = try wal.decodePage0(&raw);
                if (header.page_size != self.config.page_size) {
                    return error.Format;
                }
                if (info.size < header.page_size) {
                    return error.Corrupt;
                }
                if (header.segment_size != self.config.segment_size) {
                    return error.Format;
                }
                if (store_id) |expected| {
                    if (!std.mem.eql(u8, &header.store_id, &expected)) {
                        return error.Format;
                    }
                }
                return header;
            }
        }

        const wal_dir = std.Io.Dir.cwd().openDir(self.io, self.wal_path, .{ .iterate = true }) catch |err| switch (err) {
            error.FileNotFound => null,
            else => return err,
        };
        if (wal_dir) |dir| {
            defer dir.close(self.io);
            const segments = try wal.listSegments(self.io, self.allocator, dir);
            defer self.allocator.free(segments);
            if (segments.len > 0) {
                return error.Corrupt;
            }
        }

        var identifier: wal.StoreId = undefined;
        if (store_id) |expected| {
            identifier = expected;
        } else {
            self.io.random(&identifier);
        }
        const header = wal.Page0Header{
            .page_size = self.config.page_size,
            .page_count = 1,
            .free_head = 0,
            .free_pages = 0,
            .generation = 1,
            .segment_size = self.config.segment_size,
            .store_id = identifier,
        };
        const encoded = try wal.encodePage0(header);
        const raw = try self.allocator.alloc(u8, self.config.page_size);
        defer self.allocator.free(raw);
        @memset(raw, 0);
        @memcpy(raw[0..wal.PAGE0_HEADER_SIZE], &encoded);
        var file = try wal.File.createTruncate(self.io, self.data_path);
        defer file.close();
        try file.writeAt(0, raw);
        try file.sync();
        try wal.fsyncDir(self.io, self.root);
        return header;
    }
};

fn validateConfig(config: StoreConfig) !void {
    try wal.validatePageSize(config.page_size);
    try wal.validateSegmentSize(config.segment_size, config.page_size);
    if (config.pool_bytes <= 0) {
        return error.Size;
    }
    if (config.auto_checkpoint_bytes) |limit| {
        if (limit == 0) {
            return error.Size;
        }
    }
}

/// 只读视图: 读页 0 与 WAL, 把最后一个 checkpoint 之后的已提交批次重放到内存。
///
/// 打开时建立一次快照; `refresh()` 从自己的 `endLsn()` 继续扫描, 把新提交的批次叠到内存页上。
/// 写者独占 `store.lock` 不影响本类型: 数据文件只会被刷脏写到脏页, 而有 WAL 记录的页在重放里
/// 会被整页镜像或增量覆盖。
pub const StoreReader = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    data_path: []u8,
    wal_path: []u8,
    crc_path: []u8,
    header: wal.Page0Header,
    pages: std.AutoHashMap(u32, []u8),
    page_count: u32,
    end_lsn: u64 = 0,

    /// 打开库目录建立只读视图。
    pub fn open(io: std.Io, allocator: std.mem.Allocator, path: []const u8) !StoreReader {
        const data_path = try std.fs.path.join(allocator, &.{ path, "store.data" });
        const wal_path = std.fs.path.join(allocator, &.{ path, "wal" }) catch |err| {
            allocator.free(data_path);
            return err;
        };
        const crc_path = std.fs.path.join(allocator, &.{ path, "store.crc" }) catch |err| {
            allocator.free(data_path);
            allocator.free(wal_path);
            return err;
        };
        var self = StoreReader{
            .io = io,
            .allocator = allocator,
            .data_path = data_path,
            .wal_path = wal_path,
            .crc_path = crc_path,
            .header = undefined,
            .pages = std.AutoHashMap(u32, []u8).init(allocator),
            .page_count = 0,
        };
        errdefer self.deinit();
        _ = try self.reload();
        return self;
    }

    /// 已重放到的提交末尾 LSN; 没有已提交批次时等于重放起点。
    pub fn endLsn(self: *const StoreReader) u64 {
        return self.end_lsn;
    }

    /// 追到当前 WAL 可见的末尾, 返回本次重放的记录数。
    ///
    /// WAL 段已被 checkpoint 回收时从数据文件与最新 checkpoint 重新建立快照。
    pub fn refresh(self: *StoreReader) !usize {
        var scan = self.scanWal(self.end_lsn) catch |err| switch (err) {
            error.Purged => return self.reload(),
            else => return err,
        };
        defer scan.deinit();
        return self.apply(&scan, self.end_lsn);
    }

    /// 轮询到 `endLsn() >= lsn`; `timeout_ms` 为 null 表示一直等。
    pub fn waitForLsn(self: *StoreReader, lsn: u64, timeout_ms: ?u64) !bool {
        if (self.end_lsn >= lsn) {
            return true;
        }
        var elapsed: u64 = 0;
        while (true) {
            _ = try self.refresh();
            if (self.end_lsn >= lsn) {
                return true;
            }
            if (timeout_ms) |limit| {
                if (elapsed >= limit) {
                    return false;
                }
            }
            std.Io.sleep(self.io, .fromMilliseconds(10), .real) catch {};
            elapsed += 10;
        }
    }

    /// 已提交的页数(含页 0), 跟随重放后的页 0。
    pub fn pageCount(self: *const StoreReader) u32 {
        return self.page_count;
    }

    /// 读取一页的已提交内容; 返回的切片由调用方释放。
    pub fn get(self: *StoreReader, pgno: u32) ![]u8 {
        if (pgno < 1 or pgno >= self.page_count) {
            return error.Corrupt;
        }
        if (self.pages.get(pgno)) |page| {
            return try self.allocator.dupe(u8, page);
        }
        return try self.readFile(pgno);
    }

    /// 释放重放页与路径。
    pub fn deinit(self: *StoreReader) void {
        self.clearPages();
        self.pages.deinit();
        self.allocator.free(self.data_path);
        self.allocator.free(self.wal_path);
        self.allocator.free(self.crc_path);
    }

    fn clearPages(self: *StoreReader) void {
        var pages = self.pages.valueIterator();
        while (pages.next()) |page| {
            self.allocator.free(page.*);
        }
        self.pages.clearRetainingCapacity();
    }

    fn reload(self: *StoreReader) !usize {
        var file = try wal.File.open(self.io, self.data_path);
        defer file.close();
        const size = try file.size();
        const head_len: usize = @intCast(@min(size, wal.PAGE0_HEADER_SIZE));
        const head = try self.allocator.alloc(u8, head_len);
        defer self.allocator.free(head);
        if (head_len > 0) {
            _ = try file.readAt(0, head);
        }
        self.header = try wal.decodePage0(head);
        if (size < self.header.page_size) {
            return error.Corrupt;
        }
        self.clearPages();
        self.page_count = self.header.page_count;
        var scan = try self.scanWal(0);
        defer scan.deinit();
        const redo: u64 = if (scan.lastCheckpoint()) |last| (try wal.decodeCheckpointPayload(last.payload)).redo_lsn else 0;
        self.end_lsn = redo;
        return self.apply(&scan, redo);
    }

    fn scanWal(self: *StoreReader, from_lsn: u64) !reader_mod.WalScan {
        var scanner = try reader_mod.WalReader.init(
            self.io,
            self.allocator,
            self.wal_path,
            self.header.page_size,
            self.header.segment_size,
            self.header.store_id,
        );
        return scanner.scan(from_lsn);
    }

    fn readFile(self: *StoreReader, pgno: u32) ![]u8 {
        var file = try wal.File.open(self.io, self.data_path);
        defer file.close();
        const data = try self.allocator.alloc(u8, self.header.page_size);
        errdefer self.allocator.free(data);
        const offset: u64 = @as(u64, pgno) * self.header.page_size;
        const count = try file.readAt(offset, data);
        if (count != data.len) {
            return error.Corrupt;
        }
        var crc_file = wal.File.open(self.io, self.crc_path) catch return error.Corrupt;
        defer crc_file.close();
        var raw: [4]u8 = undefined;
        const crc_count = try crc_file.readAt(@as(u64, pgno) * 4, &raw);
        if (crc_count != 4) {
            return error.Corrupt;
        }
        if (wal.crc32c(data, 0) != wal.readU32(&raw, 0)) {
            return error.Corrupt;
        }
        return data;
    }

    fn apply(self: *StoreReader, scan: *const reader_mod.WalScan, from_lsn: u64) !usize {
        var applied: usize = 0;
        for (scan.batches) |batch| {
            if (batch.end_lsn <= from_lsn) {
                continue;
            }
            for (batch.records) |record| {
                if (record.kind == wal.KIND_PAGE_DELTA) {
                    const delta = try wal.decodeDelta(record.payload, self.header.page_size);
                    const base: []u8 = if (self.pages.fetchRemove(delta.pgno)) |entry|
                        entry.value
                    else
                        try self.readFile(delta.pgno);
                    @memcpy(base[delta.offset .. delta.offset + delta.chunk.len], delta.chunk);
                    try self.pages.put(delta.pgno, base);
                } else {
                    const pgno = wal.readU32(record.payload, 0);
                    const page = try self.allocator.dupe(u8, record.payload[8..]);
                    errdefer self.allocator.free(page);
                    if (try self.pages.fetchPut(pgno, page)) |old| {
                        self.allocator.free(old.value);
                    }
                }
                applied += 1;
            }
            self.end_lsn = batch.end_lsn;
        }
        if (self.pages.get(0)) |page0| {
            self.page_count = (try wal.decodePage0(page0)).page_count;
        }
        return applied;
    }
};
