// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 时区契约: 全量 tzdb 的访问与墙钟换算。
//!
//! 语义与 `panshi/data/zone.py` 一致。Zig 侧**不下载数据**（0.17 的 `std.Io` 重写尚未
//! 稳定）：调用方给出缓存根，本模块只读 `<根>/<版本>/tzdata/zoneinfo` 与清单。
//! 地区码映射属业务口径，见 `region.zig`。

const std = @import("std");
const tzif = @import("tzif.zig");

pub const Civil = tzif.Civil;

/// 墙钟时刻在该时区的类型。
pub const LocalKind = enum { ok, gap, fold };

/// 时区解析或换算失败的原因。
pub const ZoneError = error{
    InvalidName,
    UnknownZone,
    NotInitialized,
};

/// 缓存位置与运行时依赖。
pub const Cache = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    /// 缓存根，形如 `<home>/.quant1x/meta/tzdb`。
    base: []const u8,
};

/// 一个可用的时区：命名时区读 TZif，固定偏移不触盘。
pub const Zone = struct {
    tzif_data: ?tzif.Tzif = null,
    fixed: i32 = 0,

    pub fn deinit(self: *Zone) void {
        if (self.tzif_data) |*data| data.deinit();
        self.* = undefined;
    }

    /// 某时刻的 UTC 偏移，单位秒。
    pub fn offsetAt(self: *const Zone, timestamp: i64) i32 {
        if (self.tzif_data) |*data| return data.offsetAt(timestamp);
        return self.fixed;
    }

    /// 墙钟时刻的类型。
    pub fn classify(self: *const Zone, civil: Civil) LocalKind {
        const data = self.tzif_data orelse return .ok;
        return switch (data.candidateCount(civil)) {
            0 => .gap,
            1 => .ok,
            else => .fold,
        };
    }

    /// 墙钟转 Unix 时间戳，单位秒；缺口取跳前偏移，折叠取较早一次。
    pub fn toTimestamp(self: *const Zone, civil: Civil) i64 {
        if (self.tzif_data) |*data| return data.resolveBefore(civil);
        return tzif.epochSeconds(civil) - @as(i64, self.fixed);
    }
};

/// 按时区名取 [`Zone`]；固定偏移直接构造，不触盘。
pub fn load(cache: Cache, name: []const u8) !Zone {
    const key = try canonical(cache.allocator, name);
    defer cache.allocator.free(key);
    if (parseFixed(key)) |offset| {
        return .{ .fixed = offset };
    }
    const directory = try versionDirectory(cache);
    defer cache.allocator.free(directory);
    const path = try std.fmt.allocPrint(cache.allocator, "{s}/tzdata/zoneinfo/{s}", .{ directory, key });
    defer cache.allocator.free(path);
    const bytes = readFile(cache, path) catch |err| switch (err) {
        error.FileNotFound => return ZoneError.UnknownZone,
        else => return err,
    };
    defer cache.allocator.free(bytes);
    const parsed = try tzif.Tzif.parse(cache.allocator, bytes);
    return .{ .tzif_data = parsed };
}

/// 当前 tzdb 的全部时区名，去重后排序；调用方用 [`freeZoneNames`] 释放。
pub fn zones(cache: Cache) ![][]const u8 {
    const directory = try versionDirectory(cache);
    defer cache.allocator.free(directory);
    const path = try std.fmt.allocPrint(cache.allocator, "{s}/zones", .{directory});
    defer cache.allocator.free(path);
    const text = try readFile(cache, path);
    defer cache.allocator.free(text);

    var names: std.ArrayList([]const u8) = .empty;
    errdefer {
        for (names.items) |item| cache.allocator.free(item);
        names.deinit(cache.allocator);
    }
    var iterator = std.mem.splitScalar(u8, text, '\n');
    while (iterator.next()) |line| {
        const trimmed = std.mem.trim(u8, line, " \t\r");
        if (trimmed.len == 0 or trimmed[0] == '#') continue;
        try names.append(cache.allocator, try cache.allocator.dupe(u8, trimmed));
    }
    std.mem.sort([]const u8, names.items, {}, lessThan);
    return names.toOwnedSlice(cache.allocator);
}

/// 释放 [`zones`] 返回的清单。
pub fn freeZoneNames(allocator: std.mem.Allocator, names: [][]const u8) void {
    for (names) |item| allocator.free(item);
    allocator.free(names);
}

/// 某个时区名是否可用；固定偏移直接为真，不触盘。
pub fn contains(cache: Cache, name: []const u8) !bool {
    const key = try canonical(cache.allocator, name);
    defer cache.allocator.free(key);
    if (parseFixed(key) != null) return true;
    const names = try zones(cache);
    defer freeZoneNames(cache.allocator, names);
    for (names) |item| {
        if (std.mem.eql(u8, item, key)) return true;
    }
    return false;
}

/// 当前版本的 IANA 版本号（如 `2026f`）；未记录时返回空串。
pub fn ianaVersion(cache: Cache) ![]u8 {
    const directory = try versionDirectory(cache);
    defer cache.allocator.free(directory);
    const path = try std.fmt.allocPrint(cache.allocator, "{s}/iana", .{directory});
    defer cache.allocator.free(path);
    const text = readFile(cache, path) catch return cache.allocator.alloc(u8, 0);
    defer cache.allocator.free(text);
    return cache.allocator.dupe(u8, std.mem.trim(u8, text, " \t\r\n"));
}

fn readFile(cache: Cache, path: []const u8) ![]u8 {
    return std.Io.Dir.cwd().readFileAlloc(cache.io, path, cache.allocator, .limited(1 << 20));
}

fn versionDirectory(cache: Cache) ![]u8 {
    const current_path = try std.fmt.allocPrint(cache.allocator, "{s}/current", .{cache.base});
    defer cache.allocator.free(current_path);
    const current = readFile(cache, current_path) catch return ZoneError.NotInitialized;
    defer cache.allocator.free(current);
    const version = std.mem.trim(u8, current[0 .. std.mem.indexOfScalar(u8, current, '\n') orelse current.len], " \t\r");
    if (version.len == 0 or std.mem.indexOfAny(u8, version, "/\\") != null or
        std.mem.eql(u8, version, ".") or std.mem.eql(u8, version, ".."))
    {
        return ZoneError.NotInitialized;
    }
    const sentinel_path = try std.fmt.allocPrint(cache.allocator, "{s}/{s}/version", .{ cache.base, version });
    defer cache.allocator.free(sentinel_path);
    const sentinel = readFile(cache, sentinel_path) catch return ZoneError.NotInitialized;
    defer cache.allocator.free(sentinel);
    if (!std.mem.eql(u8, std.mem.trim(u8, sentinel, " \t\r\n"), version)) return ZoneError.NotInitialized;
    return std.fmt.allocPrint(cache.allocator, "{s}/{s}", .{ cache.base, version });
}

fn canonical(allocator: std.mem.Allocator, name: []const u8) ![]u8 {
    const text = std.mem.trim(u8, name, " \t\r\n");
    if (text.len == 0 or text[0] == '/' or std.mem.indexOfAny(u8, text, "\\:") != null) {
        return ZoneError.InvalidName;
    }
    var result: std.ArrayList(u8) = .empty;
    errdefer result.deinit(allocator);
    var iterator = std.mem.splitScalar(u8, text, '/');
    while (iterator.next()) |segment| {
        if (segment.len == 0 or std.mem.eql(u8, segment, ".")) continue;
        if (std.mem.eql(u8, segment, "..")) return ZoneError.InvalidName;
        if (result.items.len > 0) try result.append(allocator, '/');
        try result.appendSlice(allocator, segment);
    }
    if (result.items.len == 0) return ZoneError.InvalidName;
    return result.toOwnedSlice(allocator);
}

fn parseFixed(name: []const u8) ?i32 {
    if (std.mem.eql(u8, name, "UTC") or std.mem.eql(u8, name, "Etc/UTC")) return 0;
    const prefix = "Etc/GMT";
    if (!std.mem.startsWith(u8, name, prefix)) return null;
    var rest = name[prefix.len..];
    if (rest.len == 0 or (rest[0] != '+' and rest[0] != '-')) return null;
    const negative = rest[0] == '+'; // POSIX 写法与直觉相反
    rest = rest[1..];
    if (rest.len == 0 or rest.len > 2) return null;
    const hours = std.fmt.parseInt(i32, rest, 10) catch return null;
    if (hours > 14) return null;
    return (if (negative) -hours else hours) * 3600;
}

fn lessThan(_: void, left: []const u8, right: []const u8) bool {
    return std.mem.lessThan(u8, left, right);
}
