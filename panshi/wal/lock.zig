// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 跨进程文件锁: 整文件、共享 / 排它、阻塞 / 非阻塞。
//!
//! POSIX 走 `flock`; Windows 走 `LockFileEx`, 范围 `0xFFFFFFFF` 字节。同进程内按路径
//! 登记持有者, 冲突直接失败——Windows 的字节范围锁按进程记账, 同一进程换个句柄再锁
//! 不会失败, 不登记就会让第二个写者自己放行自己。

const std = @import("std");
const builtin = @import("builtin");
const windows = std.os.windows;

const Overlapped = extern struct {
    internal: usize = 0,
    internal_high: usize = 0,
    offset: u32 = 0,
    offset_high: u32 = 0,
    event: ?*anyopaque = null,
};

extern "kernel32" fn LockFileEx(
    handle: windows.HANDLE,
    flags: u32,
    reserved: u32,
    low: u32,
    high: u32,
    overlapped: *Overlapped,
) callconv(.winapi) windows.BOOL;

extern "kernel32" fn UnlockFileEx(
    handle: windows.HANDLE,
    reserved: u32,
    low: u32,
    high: u32,
    overlapped: *Overlapped,
) callconv(.winapi) windows.BOOL;

const LOCKFILE_FAIL_IMMEDIATELY: u32 = 0x0000_0001;
const LOCKFILE_EXCLUSIVE_LOCK: u32 = 0x0000_0002;
const LOCK_BYTES: u32 = 0xFFFF_FFFF;

const Holder = struct {
    writers: usize = 0,
    readers: usize = 0,
};

var registry_mutex = std.atomic.Mutex.unlocked;
var registry: std.StringHashMapUnmanaged(Holder) = .empty;
const registry_allocator = std.heap.page_allocator;

fn lockRegistry() void {
    while (!registry_mutex.tryLock()) {
        std.Thread.yield() catch {};
    }
}

fn unlockRegistry() void {
    registry_mutex.unlock();
}

/// 登记一个持有者; 冲突返回 `error.State`。
fn reserve(path: []const u8, shared: bool) !void {
    lockRegistry();
    defer unlockRegistry();
    if (registry.getPtr(path)) |holder| {
        if (shared) {
            if (holder.writers > 0) return error.State;
            holder.readers += 1;
            return;
        }
        if (holder.writers > 0 or holder.readers > 0) return error.State;
        holder.writers += 1;
        return;
    }
    const key = try registry_allocator.dupe(u8, path);
    errdefer registry_allocator.free(key);
    try registry.put(registry_allocator, key, if (shared) .{ .readers = 1 } else .{ .writers = 1 });
}

/// 撤销登记; 最后一个持有者离开时连同键一起释放。
fn drop(path: []const u8, shared: bool) void {
    lockRegistry();
    defer unlockRegistry();
    const holder = registry.getPtr(path) orelse return;
    if (shared) {
        holder.readers -= 1;
    } else {
        holder.writers -= 1;
    }
    if (holder.writers == 0 and holder.readers == 0) {
        if (registry.fetchRemove(path)) |entry| registry_allocator.free(entry.key);
    }
}

fn lock(file: std.Io.File, shared: bool, blocking: bool) !void {
    if (builtin.os.tag == .windows) {
        var overlapped = Overlapped{};
        var flags: u32 = if (shared) 0 else LOCKFILE_EXCLUSIVE_LOCK;
        if (!blocking) flags |= LOCKFILE_FAIL_IMMEDIATELY;
        if (!LockFileEx(file.handle, flags, 0, LOCK_BYTES, LOCK_BYTES, &overlapped).toBool()) {
            return error.State;
        }
        return;
    }
    var operation: i32 = if (shared) std.posix.LOCK.SH else std.posix.LOCK.EX;
    if (!blocking) operation |= std.posix.LOCK.NB;
    if (std.c.flock(file.handle, operation) != 0) {
        return error.State;
    }
}

fn unlock(file: std.Io.File) void {
    if (builtin.os.tag == .windows) {
        var overlapped = Overlapped{};
        _ = UnlockFileEx(file.handle, 0, LOCK_BYTES, LOCK_BYTES, &overlapped);
        return;
    }
    _ = std.c.flock(file.handle, std.posix.LOCK.UN);
}

/// 持有整文件锁的句柄; `path` 由调用方持有, 必须在释放前保持有效。
pub const LockFile = struct {
    io: std.Io,
    file: std.Io.File,
    path: []const u8,
    shared: bool,
    locked: bool = false,

    /// 取整文件锁; `shared` 为读者锁, `blocking` 为 false 时不等待。
    pub fn acquire(io: std.Io, path: []const u8, shared: bool, blocking: bool) !LockFile {
        try reserve(path, shared);
        errdefer drop(path, shared);
        const file = std.Io.Dir.cwd().openFile(io, path, .{ .mode = .read_write }) catch |err| switch (err) {
            error.FileNotFound => try std.Io.Dir.cwd().createFile(io, path, .{ .read = true, .truncate = false }),
            else => return err,
        };
        errdefer file.close(io);
        try lock(file, shared, blocking);
        return .{ .io = io, .file = file, .path = path, .shared = shared, .locked = true };
    }

    /// 释放锁并关闭句柄; 重复调用无副作用。
    pub fn release(self: *LockFile) void {
        if (!self.locked) {
            return;
        }
        unlock(self.file);
        self.locked = false;
        self.file.close(self.io);
        drop(self.path, self.shared);
    }
};
