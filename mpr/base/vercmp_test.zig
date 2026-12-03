// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! vercmp 的对等用例: 与 Python spec 同一批阶梯与等价样本.

const std = @import("std");
const vc = @import("vercmp.zig");

fn ladder(scheme: vc.Scheme, values: []const []const u8) !void {
    const allocator = std.testing.allocator;
    var index: usize = 0;
    while (index + 1 < values.len) : (index += 1) {
        const result = try vc.compareVersions(allocator, values[index], values[index + 1], scheme);
        try std.testing.expect(result < 0);
    }
}

fn equal(scheme: vc.Scheme, left: []const u8, right: []const u8) !void {
    const allocator = std.testing.allocator;
    try std.testing.expectEqual(@as(i32, 0), try vc.compareVersions(allocator, left, right, scheme));
}

test "semver" {
    try ladder(.semver, &.{
        "1.0.0-alpha",  "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
        "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1",       "1.0.0",
    });
    try ladder(.semver, &.{ "1.0.0-1", "1.0.0-alpha" });
    try equal(.semver, "1.0.0+build.1", "1.0.0+build.2");
    try equal(.semver, "v1.2.3", "1.2.3");
    try ladder(.semver, &.{ "1.9.0", "1.10.0", "1.10.1", "2.0.0" });
}

test "pep440" {
    try ladder(.pep440, &.{
        "1.0.dev1", "1.0a1", "1.0a2", "1.0b1", "1.0rc1", "1.0", "1.0.post1", "1.0.1",
    });
    try ladder(.pep440, &.{ "1.0.dev1", "1.0a1.dev1", "1.0a1", "1.0" });
    try equal(.pep440, "1.0", "1.0.0");
    try equal(.pep440, "0!1.0", "1.0");
    try ladder(.pep440, &.{ "2.0", "1!0.1" });
    try ladder(.pep440, &.{ "1.0+abc", "1.0+abc.1", "1.0+1" });
    try equal(.pep440, "1.0+ABC", "1.0+abc");
    try ladder(.pep440, &.{ "1.0.post1.dev1", "1.0.post1" });
}

test "go" {
    try ladder(.go, &.{ "go1.21", "go1.21beta1", "go1.21rc1", "go1.21rc2", "go1.21.0", "go1.21.1" });
    try equal(.go, "go1.20", "go1.20.0");
    try equal(.go, "go1", "go1.0.0");
    try ladder(.go, &.{ "go1.21", "go1.21.0" });
    try equal(.go, "go1.21", "go1.21-custom");
    try ladder(.go, &.{ "go1.21beta9", "go1.21foo1", "go1.21rc1" });
    try equal(.go, "1.21.0", "go1.21.0");
}

test "debian" {
    try ladder(.debian, &.{ "1.0~rc1", "1.0", "1.0a", "1.0.1" });
    try equal(.debian, "1.0", "1.0-0");
    try ladder(.debian, &.{ "2.0", "1:0.1" });
    try ladder(.debian, &.{ "1.0-1", "1.0-1+b1", "1.0-2" });
    try ladder(.debian, &.{ "1.0-1~bpo1", "1.0-1" });
    try ladder(.debian, &.{ "1.0~~", "1.0~", "1.0" });
}

test "rpm" {
    try ladder(.rpm, &.{ "1.0~rc1", "1.0", "1.0^git1", "1.0.1" });
    try ladder(.rpm, &.{ "1.0a", "1.0.1" });
    try ladder(.rpm, &.{ "1.0-1~rc1", "1.0-1", "1.0-2" });
    try ladder(.rpm, &.{ "2.0", "1:0.1" });
}

test "maven" {
    try ladder(.maven, &.{
        "1.0-alpha", "1.0-beta", "1.0-milestone", "1.0-rc", "1.0-snapshot", "1.0", "1.0-sp",
    });
    try equal(.maven, "1.0", "1.0.0");
    try equal(.maven, "1", "1.0.0.0");
    try equal(.maven, "1.0-alpha", "1.0.0-alpha");
    try equal(.maven, "1.0", "1.0-ga");
    try equal(.maven, "1.0-rc1", "1.0-cr1");
    try ladder(.maven, &.{ "1.0-rc1", "1.0" });
    try ladder(.maven, &.{ "1.0-sp", "1.0-xyz" });
}

test "numeric" {
    try ladder(.numeric, &.{ "1.9", "1.10", "1.10.0.1", "2.0" });
    try equal(.numeric, "1.0", "1.0.0.0");
}

fn canonical(scheme: vc.Scheme, text: []const u8, want: []const u8) !void {
    var version = try vc.Version.parse(std.testing.allocator, text, scheme);
    defer version.deinit();
    try std.testing.expectEqualStrings(want, version.canonical);
}

test "canonical forms" {
    try canonical(.semver, "v1.2.3-rc.1+build.5", "1.2.3-rc.1+build.5");
    try canonical(.pep440, "1.0.post1", "1.0.post1");
    try canonical(.pep440, "1!2.0", "1!2.0");
    try canonical(.go, "1.27rc3", "go1.27rc3");
    try canonical(.numeric, "01.002.0", "1.2.0");
    try canonical(.maven, "1.0-RC1", "1.0-RC1");
}

test "invalid inputs" {
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.0", .semver));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "01.0.0", .semver));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.0.0-01", .semver));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "", .semver));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.*", .pep440));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "go1.21.3rc1", .go));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.0_1", .debian));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.0/1", .rpm));
    try std.testing.expectError(error.InvalidVersion, vc.Version.parse(std.testing.allocator, "1.0/1", .maven));
}

test "sort and scheme aliases" {
    const allocator = std.testing.allocator;
    const sorted = try vc.sortVersions(allocator, &.{ "1.10", "1.9", "2.0", "1.10.0.1" }, .numeric);
    defer allocator.free(sorted);
    try std.testing.expectEqualStrings("1.9", sorted[0]);
    try std.testing.expectEqualStrings("1.10", sorted[1]);
    try std.testing.expectEqualStrings("1.10.0.1", sorted[2]);
    try std.testing.expectEqualStrings("2.0", sorted[3]);

    var first = try vc.Version.parse(allocator, "1.0", .pep440);
    defer first.deinit();
    var second = try vc.Version.parse(allocator, "1.0.0", .pep440);
    defer second.deinit();
    try std.testing.expectEqual(@as(i32, 0), try first.compare(&second));
}
