// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 跨进程写者锁: POSIX 用 `flock`, Windows 用 `LockFileEx`。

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

fn lock(file: std.Io.File) !void {
    if (builtin.os.tag == .windows) {
        var overlapped = Overlapped{};
        if (!LockFileEx(
            file.handle,
            LOCKFILE_EXCLUSIVE_LOCK | LOCKFILE_FAIL_IMMEDIATELY,
            0,
            1,
            0,
            &overlapped,
        ).toBool()) {
            return error.State;
        }
        return;
    }
    if (std.c.flock(file.handle, std.posix.LOCK.EX | std.posix.LOCK.NB) != 0) {
        return error.State;
    }
}

fn unlock(file: std.Io.File) void {
    if (builtin.os.tag == .windows) {
        var overlapped = Overlapped{};
        _ = UnlockFileEx(file.handle, 0, 1, 0, &overlapped);
        return;
    }
    _ = std.c.flock(file.handle, std.posix.LOCK.UN);
}

/// 持有写者锁的文件句柄。
pub const LockFile = struct {
    io: std.Io,
    file: std.Io.File,
    locked: bool = false,

    pub fn acquire(io: std.Io, path: []const u8) !LockFile {
        const file = std.Io.Dir.cwd().openFile(io, path, .{ .mode = .read_write }) catch |err| switch (err) {
            error.FileNotFound => try std.Io.Dir.cwd().createFile(io, path, .{ .read = true, .truncate = false }),
            else => return err,
        };
        lock(file) catch {
            file.close(io);
            return error.State;
        };
        return .{ .io = io, .file = file, .locked = true };
    }

    pub fn release(self: *LockFile) void {
        if (!self.locked) {
            return;
        }
        unlock(self.file);
        self.locked = false;
        self.file.close(self.io);
    }
};
