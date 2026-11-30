// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 时区契约: 全量 tzdb 的访问与墙钟换算。
//!
//! 语义与 `panshi/data/zone.py` 一致。调用方给出缓存根与 `io`；下载与探测在 `tzdb.zig`。
//! 地区码映射属业务口径，见 `region.zig`。

const std = @import("std");
const tzif = @import("tzif.zig");
const tzdb = @import("tzdb.zig");

pub const Civil = tzif.Civil;

/// 墙钟时刻在该时区的类型。
pub const LocalKind = enum { ok, gap, fold };

/// 某时刻的偏移、缩写与 DST 标志。
pub const OffsetInfo = tzif.OffsetInfo;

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
    /// 运维托管：只读，不探测、不下载。
    managed: bool = false,
};

/// 一个可用的时区：命名时区读 TZif，固定偏移不触盘。
pub const Zone = struct {
    tzif_data: ?tzif.Tzif = null,
    fixed: i32 = 0,
    fixed_abbreviation: []const u8 = "",

    pub fn deinit(self: *Zone) void {
        if (self.tzif_data) |*data| data.deinit();
        self.* = undefined;
    }

    /// 某时刻的偏移、缩写与 DST 标志。
    pub fn offsetInfo(self: *const Zone, timestamp: i64) OffsetInfo {
        if (self.tzif_data) |*data| return data.offsetInfo(timestamp);
        return .{ .offset = self.fixed, .abbreviation = self.fixed_abbreviation, .isdst = false };
    }

    /// 某时刻的 UTC 偏移，单位秒。
    pub fn offsetAt(self: *const Zone, timestamp: i64) i32 {
        return self.offsetInfo(timestamp).offset;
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
        return .{ .fixed = offset, .fixed_abbreviation = fixedAbbreviation(key) };
    }
    const directory = try tzdb.ensure(options(cache));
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

/// 把 POSIX TZ 字符串解析成 [`Zone`]，不读盘、不碰 tzdb。
///
/// 结果没有转移表，全部时刻按规则推算；只有标准时间时不带夏令时。
pub fn loadPosix(allocator: std.mem.Allocator, spec: []const u8) !Zone {
    const parsed = try tzif.Tzif.fromPosix(allocator, spec);
    return .{ .tzif_data = parsed };
}

/// 区间 [start, end) 内该时区规则发生变化的时刻，升序；调用方负责释放。
pub fn transitions(cache: Cache, name: []const u8, start: i64, end: i64) ![]i64 {
    var zone = try load(cache, name);
    defer zone.deinit();
    const data = zone.tzif_data orelse return cache.allocator.alloc(i64, 0);
    return data.transitionsBetween(cache.allocator, start, end);
}

/// 当前 tzdb 的全部时区名，去重后排序；调用方用 [`freeZoneNames`] 释放。
pub fn zones(cache: Cache) ![][]const u8 {
    const directory = try tzdb.ensure(options(cache));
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
    return tzdb.ianaVersion(options(cache));
}

fn options(cache: Cache) tzdb.Options {
    return .{ .io = cache.io, .allocator = cache.allocator, .base = cache.base, .managed = cache.managed };
}

fn readFile(cache: Cache, path: []const u8) ![]u8 {
    return std.Io.Dir.cwd().readFileAlloc(cache.io, path, cache.allocator, .limited(1 << 20));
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

/// 固定偏移的缩写表：前 15 个是 UTC-n，后 15 个是 UTC+n，与 tzdata 一致。
const fixed_abbreviations = [30][]const u8{
    "-00", "-01", "-02", "-03", "-04", "-05", "-06", "-07", "-08", "-09", "-10", "-11", "-12", "-13", "-14",
    "+00", "+01", "+02", "+03", "+04", "+05", "+06", "+07", "+08", "+09", "+10", "+11", "+12", "+13", "+14",
};

/// 固定偏移的缩写：`UTC`，或 `-08` / `+08`。
fn fixedAbbreviation(name: []const u8) []const u8 {
    if (!std.mem.startsWith(u8, name, "Etc/GMT")) return "UTC";
    const rest = name["Etc/GMT".len..];
    const negative = rest[0] == '+';
    const hours = std.fmt.parseInt(usize, rest[1..], 10) catch 0;
    return fixed_abbreviations[(if (negative) @as(usize, 0) else 15) + hours];
}
