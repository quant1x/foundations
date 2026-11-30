// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! zone 的用例：固定偏移、非法名、缺口 / 折叠、全量清单与托管目录。
//!
//! 样本在内存里现拼 TZif，仓库不保存任何 TZif 字节；用例不出网。
//! 运行：zig test panshi/data/zone_test.zig

const std = @import("std");
const zone = @import("zone.zig");
const tzif = @import("tzif.zig");
const region = @import("region.zig");

const testing = std.testing;

const TzType = struct { offset: i32, dst: bool, name: []const u8 };
const TzTransition = struct { at: i32, kind: u8 };

const Samples = struct {
    zones: []const []const u8,
    sha256: std.json.Value,
    offsets: []const struct { zone: []const u8, timestamp: i64, offset: i32 },
    civils: []const struct { zone: []const u8, civil: [6]i32, kind: []const u8, timestamp: i64 },
    infos: []const struct { zone: []const u8, timestamp: i64, offset: i32, abbreviation: []const u8, isdst: bool },
    posix: []const struct { spec: []const u8, timestamp: i64, offset: i32, abbreviation: []const u8, isdst: bool },
    transitions: []const struct { zone: []const u8, start: i64, end: i64, times: []const i64 },
};

const spring = 1_710_054_000; // 2024-03-10T07:00Z 前拨
const autumn = 1_730_613_600; // 2024-11-03T06:00Z 回拨

fn putU32(list: *std.ArrayList(u8), allocator: std.mem.Allocator, value: u32) !void {
    var bytes: [4]u8 = undefined;
    std.mem.writeInt(u32, &bytes, value, .big);
    try list.appendSlice(allocator, &bytes);
}

/// 拼一个 TZif v1(RFC 8536)：头 + 转移时刻 + 类型索引 + 类型记录 + 缩写。
fn buildTzif(allocator: std.mem.Allocator, transitions: []const TzTransition, types: []const TzType) ![]u8 {
    var designations: std.ArrayList(u8) = .empty;
    defer designations.deinit(allocator);
    var indices: std.ArrayList(u8) = .empty;
    defer indices.deinit(allocator);
    for (types) |item| {
        try indices.append(allocator, @intCast(designations.items.len));
        try designations.appendSlice(allocator, item.name);
        try designations.append(allocator, 0);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(allocator);
    try out.appendSlice(allocator, "TZif\x00");
    try out.appendNTimes(allocator, 0, 15);
    try putU32(&out, allocator, 0);
    try putU32(&out, allocator, 0);
    try putU32(&out, allocator, 0);
    try putU32(&out, allocator, @intCast(transitions.len));
    try putU32(&out, allocator, @intCast(types.len));
    try putU32(&out, allocator, @intCast(designations.items.len));
    for (transitions) |item| {
        var bytes: [4]u8 = undefined;
        std.mem.writeInt(i32, &bytes, item.at, .big);
        try out.appendSlice(allocator, &bytes);
    }
    for (transitions) |item| try out.append(allocator, item.kind);
    for (types, 0..) |item, index| {
        var bytes: [4]u8 = undefined;
        std.mem.writeInt(i32, &bytes, item.offset, .big);
        try out.appendSlice(allocator, &bytes);
        try out.append(allocator, @intFromBool(item.dst));
        try out.append(allocator, indices.items[index]);
    }
    try out.appendSlice(allocator, designations.items);
    return out.toOwnedSlice(allocator);
}

/// 拼一个只带 POSIX 尾部的 TZif v2：两份头与数据块，尾部一行规则。
fn buildTzifV2(allocator: std.mem.Allocator, types: []const TzType, footer: []const u8) ![]u8 {
    var designations: std.ArrayList(u8) = .empty;
    defer designations.deinit(allocator);
    var indices: std.ArrayList(u8) = .empty;
    defer indices.deinit(allocator);
    for (types) |item| {
        try indices.append(allocator, @intCast(designations.items.len));
        try designations.appendSlice(allocator, item.name);
        try designations.append(allocator, 0);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(allocator);
    for (0..2) |_| {
        try out.appendSlice(allocator, "TZif2");
        try out.appendNTimes(allocator, 0, 15);
        try putU32(&out, allocator, 0);
        try putU32(&out, allocator, 0);
        try putU32(&out, allocator, 0);
        try putU32(&out, allocator, 0);
        try putU32(&out, allocator, @intCast(types.len));
        try putU32(&out, allocator, @intCast(designations.items.len));
        for (types, 0..) |item, index| {
            var bytes: [4]u8 = undefined;
            std.mem.writeInt(i32, &bytes, item.offset, .big);
            try out.appendSlice(allocator, &bytes);
            try out.append(allocator, @intFromBool(item.dst));
            try out.append(allocator, indices.items[index]);
        }
        try out.appendSlice(allocator, designations.items);
    }
    try out.append(allocator, 10);
    try out.appendSlice(allocator, footer);
    try out.append(allocator, 10);
    return out.toOwnedSlice(allocator);
}

const Fixture = struct {
    tmp: std.testing.TmpDir,
    base: []u8,
    allocator: std.mem.Allocator,

    fn init(allocator: std.mem.Allocator) !Fixture {
        var tmp = std.testing.tmpDir(.{});
        const base = try std.fmt.allocPrint(allocator, ".zig-cache/tmp/{s}", .{&tmp.sub_path});
        try tmp.dir.createDirPath(testing.io, "2026.6/tzdata/zoneinfo/Test");
        const fixed = try buildTzif(allocator, &.{}, &.{.{ .offset = 8 * 3600, .dst = false, .name = "CST" }});
        defer allocator.free(fixed);
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/tzdata/zoneinfo/Test/Fixed", .data = fixed });
        const dst = try buildTzif(
            allocator,
            &.{ .{ .at = spring, .kind = 1 }, .{ .at = autumn, .kind = 0 } },
            &.{ .{ .offset = -5 * 3600, .dst = false, .name = "EST" }, .{ .offset = -4 * 3600, .dst = true, .name = "EDT" } },
        );
        defer allocator.free(dst);
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/tzdata/zoneinfo/Test/Dst", .data = dst });
        const posix = try buildTzifV2(
            allocator,
            &.{ .{ .offset = -5 * 3600, .dst = false, .name = "EST" }, .{ .offset = -4 * 3600, .dst = true, .name = "EDT" } },
            "EST5EDT,M3.2.0,M11.1.0",
        );
        defer allocator.free(posix);
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/tzdata/zoneinfo/Test/Posix", .data = posix });
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/version", .data = "2026.6\n" });
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/zones", .data = "Test/Dst\nTest/Fixed\nTest/Posix\n" });
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "2026.6/iana", .data = "2026f\n" });
        try tmp.dir.writeFile(testing.io, .{ .sub_path = "current", .data = "2026.6\n" });
        return .{ .tmp = tmp, .base = base, .allocator = allocator };
    }

    fn cache(self: *const Fixture) zone.Cache {
        return .{ .io = testing.io, .allocator = self.allocator, .base = self.base, .managed = true };
    }

    fn deinit(self: *Fixture) void {
        self.allocator.free(self.base);
        self.tmp.cleanup();
    }
};

test "固定偏移不触盘" {
    const allocator = testing.allocator;
    const cache = zone.Cache{ .io = testing.io, .allocator = allocator, .base = "/does-not-exist" };
    var utc = try zone.load(cache, "UTC");
    defer utc.deinit();
    try testing.expectEqual(@as(i32, 0), utc.offsetAt(0));
    var west = try zone.load(cache, "Etc/GMT+8");
    defer west.deinit();
    try testing.expectEqual(@as(i32, -8 * 3600), west.offsetAt(0));
    try testing.expectEqualStrings("-08", west.offsetInfo(0).abbreviation);
    var east = try zone.load(cache, "Etc/GMT-8");
    defer east.deinit();
    try testing.expectEqual(@as(i32, 8 * 3600), east.offsetAt(0));
    try testing.expectEqualStrings("+08", east.offsetInfo(0).abbreviation);
    try testing.expectEqualStrings("UTC", utc.offsetInfo(0).abbreviation);
}

test "非法名被拒" {
    const allocator = testing.allocator;
    const cache = zone.Cache{ .io = testing.io, .allocator = allocator, .base = "/does-not-exist" };
    for ([_][]const u8{ "../etc/passwd", "/abs/path", "Test\\Dst", "", "Test/../Dst" }) |name| {
        try testing.expectError(zone.ZoneError.InvalidName, zone.load(cache, name));
    }
}

test "缺口与折叠" {
    const allocator = testing.allocator;
    var fixture = try Fixture.init(allocator);
    defer fixture.deinit();
    var dst = try zone.load(fixture.cache(), "Test/Dst");
    defer dst.deinit();

    try testing.expectEqual(@as(i32, -4 * 3600), dst.offsetAt(1_720_000_000));
    try testing.expectEqual(zone.LocalKind.gap, dst.classify(.{ .year = 2024, .month = 3, .day = 10, .hour = 2, .minute = 30 }));
    try testing.expectEqual(zone.LocalKind.fold, dst.classify(.{ .year = 2024, .month = 11, .day = 3, .hour = 1, .minute = 30 }));
    try testing.expectEqual(zone.LocalKind.ok, dst.classify(.{ .year = 2024, .month = 7, .day = 1, .hour = 12 }));

    try testing.expectEqual(@as(i64, spring) + 1800, dst.toTimestamp(.{ .year = 2024, .month = 3, .day = 10, .hour = 2, .minute = 30 }));
    try testing.expectEqual(@as(i64, autumn) - 1800, dst.toTimestamp(.{ .year = 2024, .month = 11, .day = 3, .hour = 1, .minute = 30 }));
}

test "托管目录与全量清单" {
    const allocator = testing.allocator;
    var fixture = try Fixture.init(allocator);
    defer fixture.deinit();
    const cache = fixture.cache();

    var fixed = try zone.load(cache, "Test/Fixed");
    defer fixed.deinit();
    try testing.expectEqual(@as(i32, 8 * 3600), fixed.offsetAt(0));

    const names = try zone.zones(cache);
    defer zone.freeZoneNames(allocator, names);
    try testing.expectEqual(@as(usize, 3), names.len);
    try testing.expectEqualStrings("Test/Dst", names[0]);
    try testing.expectEqualStrings("Test/Fixed", names[1]);
    try testing.expectEqualStrings("Test/Posix", names[2]);

    try testing.expect(try zone.contains(cache, "Test/Fixed"));
    try testing.expect(!try zone.contains(cache, "Mars/Olympus"));
    try testing.expect(try zone.contains(cache, "UTC"));

    const iana = try zone.ianaVersion(cache);
    defer allocator.free(iana);
    try testing.expectEqualStrings("2026f", iana);
}

fn expectHash(expected: std.json.Value, name: []const u8, bytes: []const u8) !void {
    var digest: [32]u8 = undefined;
    std.crypto.hash.sha2.Sha256.hash(bytes, &digest, .{});
    const hex = std.fmt.bytesToHex(digest, .lower);
    const value = expected.object.get(name) orelse return error.TestUnexpectedResult;
    try testing.expectEqualStrings(&hex, value.string);
}

test "与 Python 样本一致" {
    const allocator = testing.allocator;
    var fixture = try Fixture.init(allocator);
    defer fixture.deinit();
    const raw = try std.Io.Dir.cwd().readFileAlloc(testing.io, "panshi/data/zone_samples.json", allocator, .limited(1 << 20));
    defer allocator.free(raw);
    const parsed = try std.json.parseFromSlice(Samples, allocator, raw, .{});
    defer parsed.deinit();
    const samples = parsed.value;

    const fixed = try buildTzif(allocator, &.{}, &.{.{ .offset = 8 * 3600, .dst = false, .name = "CST" }});
    defer allocator.free(fixed);
    const dst = try buildTzif(
        allocator,
        &.{ .{ .at = spring, .kind = 1 }, .{ .at = autumn, .kind = 0 } },
        &.{ .{ .offset = -5 * 3600, .dst = false, .name = "EST" }, .{ .offset = -4 * 3600, .dst = true, .name = "EDT" } },
    );
    defer allocator.free(dst);
    const posix = try buildTzifV2(
        allocator,
        &.{ .{ .offset = -5 * 3600, .dst = false, .name = "EST" }, .{ .offset = -4 * 3600, .dst = true, .name = "EDT" } },
        "EST5EDT,M3.2.0,M11.1.0",
    );
    defer allocator.free(posix);
    try expectHash(samples.sha256, "Test/Fixed", fixed);
    try expectHash(samples.sha256, "Test/Dst", dst);
    try expectHash(samples.sha256, "Test/Posix", posix);

    const names = try zone.zones(fixture.cache());
    defer zone.freeZoneNames(allocator, names);
    try testing.expectEqual(samples.zones.len, names.len);
    for (samples.zones, names) |expected, actual| try testing.expectEqualStrings(expected, actual);

    for (samples.offsets) |case| {
        var item = try zone.load(fixture.cache(), case.zone);
        defer item.deinit();
        try testing.expectEqual(case.offset, item.offsetAt(case.timestamp));
    }
    for (samples.infos) |case| {
        var item = try zone.load(fixture.cache(), case.zone);
        defer item.deinit();
        const info = item.offsetInfo(case.timestamp);
        try testing.expectEqual(case.offset, info.offset);
        try testing.expectEqualStrings(case.abbreviation, info.abbreviation);
        try testing.expectEqual(case.isdst, info.isdst);
    }
    for (samples.posix) |case| {
        var item = try zone.loadPosix(allocator, case.spec);
        defer item.deinit();
        const info = item.offsetInfo(case.timestamp);
        try testing.expectEqual(case.offset, info.offset);
        try testing.expectEqualStrings(case.abbreviation, info.abbreviation);
        try testing.expectEqual(case.isdst, info.isdst);
    }
    for (samples.transitions) |case| {
        const times = try zone.transitions(fixture.cache(), case.zone, case.start, case.end);
        defer allocator.free(times);
        try testing.expectEqualSlices(i64, case.times, times);
    }
    for (samples.civils) |case| {
        var item = try zone.load(fixture.cache(), case.zone);
        defer item.deinit();
        const civil = tzif.Civil{
            .year = case.civil[0],
            .month = @intCast(case.civil[1]),
            .day = @intCast(case.civil[2]),
            .hour = @intCast(case.civil[3]),
            .minute = @intCast(case.civil[4]),
            .second = @intCast(case.civil[5]),
        };
        const kind = switch (item.classify(civil)) {
            .ok => "ok",
            .gap => "gap",
            .fold => "fold",
        };
        try testing.expectEqualStrings(case.kind, kind);
        try testing.expectEqual(case.timestamp, item.toTimestamp(civil));
    }
}

test "POSIX 规格" {
    const allocator = testing.allocator;
    var plain = try zone.loadPosix(allocator, "CST-8");
    defer plain.deinit();
    try testing.expectEqual(@as(i32, 8 * 3600), plain.offsetInfo(0).offset);
    try testing.expectEqualStrings("CST", plain.offsetInfo(0).abbreviation);

    var rule = try zone.loadPosix(allocator, "EST5EDT,M3.2.0,M11.1.0");
    defer rule.deinit();
    try testing.expectEqual(@as(i32, -4 * 3600), rule.offsetInfo(1_720_000_000).offset);
    try testing.expectEqual(@as(i32, -5 * 3600), rule.offsetInfo(1_710_000_000).offset);

    for ([_][]const u8{ "", "EST", "EST5EDT", "CST-8x" }) |bad| {
        try testing.expectError(error.Malformed, zone.loadPosix(allocator, bad));
    }
}

test "地区映射" {
    try testing.expectEqualStrings("Asia/Shanghai", region.timezoneOf("CN"));
    try testing.expectEqualStrings("UTC", region.timezoneOf("DE"));
    try testing.expectEqualStrings("UTC", region.timezoneOf(""));
}

test "墙钟与时间戳互逆" {
    const civil = tzif.Civil{ .year = 2024, .month = 7, .day = 1, .hour = 0 };
    const seconds = tzif.epochSeconds(civil);
    const back = tzif.civilFromEpoch(seconds);
    try testing.expectEqual(civil.year, back.year);
    try testing.expectEqual(civil.month, back.month);
    try testing.expectEqual(civil.day, back.day);
    try testing.expectEqual(civil.hour, back.hour);
}
