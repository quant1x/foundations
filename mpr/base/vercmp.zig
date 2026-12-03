// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 多版本体系解析、规范化与排序, 语义以 `mpr/base/vercmp.py` 为准.
//!
//! 支持 SemVer / PEP 440 / Go / Debian / RPM / Maven / 纯数字多段七种体系;
//! 跨体系不比较.

const std = @import("std");

pub const Scheme = enum {
    semver,
    pep440,
    go,
    debian,
    rpm,
    maven,
    numeric,
};

pub const VersionError = error{
    InvalidVersion,
    UnknownScheme,
    SchemeMismatch,
};

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z');
}

fn isAlnum(c: u8) bool {
    return isDigit(c) or isAlpha(c);
}

fn schemeOf(name: []const u8) VersionError!Scheme {
    const lower = name;
    if (std.mem.eql(u8, lower, "semver")) return .semver;
    if (std.mem.eql(u8, lower, "pep440") or std.mem.eql(u8, lower, "python") or std.mem.eql(u8, lower, "pypi")) return .pep440;
    if (std.mem.eql(u8, lower, "go")) return .go;
    if (std.mem.eql(u8, lower, "debian") or std.mem.eql(u8, lower, "dpkg")) return .debian;
    if (std.mem.eql(u8, lower, "rpm")) return .rpm;
    if (std.mem.eql(u8, lower, "maven")) return .maven;
    if (std.mem.eql(u8, lower, "numeric")) return .numeric;
    return error.UnknownScheme;
}

const Key = union(enum) {
    digits: []const u8,
    int: i64,
    str: []const u8,
    seq: []const Key,
};

fn dupDigits(a: std.mem.Allocator, text: []const u8) !Key {
    return .{ .digits = try a.dupe(u8, text) };
}

fn dupStr(a: std.mem.Allocator, text: []const u8) !Key {
    return .{ .str = try a.dupe(u8, text) };
}

fn seqKey(a: std.mem.Allocator, items: []const Key) !Key {
    return .{ .seq = try a.dupe(Key, items) };
}

fn digitsKey(text: []const u8) []const u8 {
    var i: usize = 0;
    while (i < text.len and text[i] == '0') i += 1;
    return text[i..];
}

fn cmpDigits(a: []const u8, b: []const u8) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    const order = std.mem.order(u8, a, b);
    return switch (order) {
        .lt => -1,
        .eq => 0,
        .gt => 1,
    };
}

fn cmpKey(a: Key, b: Key) i32 {
    if (std.meta.activeTag(a) != std.meta.activeTag(b)) {
        const rank = struct {
            fn of(k: Key) u8 {
                return switch (k) {
                    .digits => 0,
                    .int => 1,
                    .str => 2,
                    .seq => 3,
                };
            }
        }.of;
        return if (rank(a) < rank(b)) -1 else 1;
    }
    return switch (a) {
        .digits => |x| cmpDigits(x, b.digits),
        .int => |x| if (x < b.int) -1 else if (x > b.int) 1 else 0,
        .str => |x| switch (std.mem.order(u8, x, b.str)) {
            .lt => -1,
            .eq => 0,
            .gt => 1,
        },
        .seq => |x| cmpSeq(x, b.seq),
    };
}

fn cmpSeq(a: []const Key, b: []const Key) i32 {
    const n = @min(a.len, b.len);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const r = cmpKey(a[i], b[i]);
        if (r != 0) return r;
    }
    if (a.len == b.len) return 0;
    return if (a.len < b.len) -1 else 1;
}

const Parsed = struct { key: Key, canonical: []const u8, maven_items: ?*MList = null };

// --- numeric ---

fn parseNumeric(a: std.mem.Allocator, text: []const u8) !Parsed {
    if (text.len == 0) return error.InvalidVersion;
    var keys = std.ArrayList(Key).empty;
    var parts = std.ArrayList([]const u8).empty;
    var it = std.mem.splitScalar(u8, text, '.');
    while (it.next()) |part| {
        if (part.len == 0) return error.InvalidVersion;
        for (part) |c| if (!isDigit(c)) return error.InvalidVersion;
        try keys.append(a, try dupDigits(a, digitsKey(part)));
        try parts.append(a, pepNumber(part));
    }
    while (keys.items.len > 1 and keys.items[keys.items.len - 1].digits.len == 0) _ = keys.pop();
    const canonical = try std.mem.join(a, ".", parts.items);
    return .{ .key = try seqKey(a, keys.items), .canonical = canonical };
}

// --- semver ---

fn readDigitsNoLeadingZero(text: []const u8, pos: *usize) ![]const u8 {
    const start = pos.*;
    while (pos.* < text.len and isDigit(text[pos.*])) pos.* += 1;
    if (pos.* == start) return error.InvalidVersion;
    const digits = text[start..pos.*];
    if (digits.len > 1 and digits[0] == '0') return error.InvalidVersion;
    return digits;
}

fn validIdent(text: []const u8) bool {
    if (text.len == 0) return false;
    for (text) |c| {
        if (!(isAlnum(c) or c == '-')) return false;
    }
    return true;
}

fn parseSemver(a: std.mem.Allocator, text: []const u8) !Parsed {
    var pos: usize = 0;
    if (pos < text.len and text[pos] == 'v') pos += 1;
    const major = try readDigitsNoLeadingZero(text, &pos);
    if (pos >= text.len or text[pos] != '.') return error.InvalidVersion;
    pos += 1;
    const minor = try readDigitsNoLeadingZero(text, &pos);
    if (pos >= text.len or text[pos] != '.') return error.InvalidVersion;
    pos += 1;
    const patch = try readDigitsNoLeadingZero(text, &pos);

    var pre: ?[]const u8 = null;
    var build: ?[]const u8 = null;
    if (pos < text.len and text[pos] == '-') {
        pos += 1;
        const start = pos;
        while (pos < text.len and text[pos] != '+') pos += 1;
        pre = text[start..pos];
    }
    if (pos < text.len and text[pos] == '+') {
        pos += 1;
        build = text[pos..];
        pos = text.len;
    }
    if (pos != text.len) return error.InvalidVersion;

    var pre_key: Key = .{ .seq = try a.dupe(Key, &.{.{ .int = 1 }}) };
    if (pre) |p| {
        var idents = std.ArrayList(Key).empty;
        var it = std.mem.splitScalar(u8, p, '.');
        while (it.next()) |ident| {
            if (!validIdent(ident)) return error.InvalidVersion;
            if (allDigits(ident)) {
                if (ident.len > 1 and ident[0] == '0') return error.InvalidVersion;
                try idents.append(a, try seqKey(a, &.{ .{ .int = 0 }, try dupDigits(a, digitsKey(ident)) }));
            } else {
                try idents.append(a, try seqKey(a, &.{ .{ .int = 1 }, try dupStr(a, ident) }));
            }
        }
        pre_key = try seqKey(a, &.{ .{ .int = 0 }, try seqKey(a, idents.items) });
    }
    const key = try seqKey(a, &.{
        try dupDigits(a, digitsKey(major)),
        try dupDigits(a, digitsKey(minor)),
        try dupDigits(a, digitsKey(patch)),
        pre_key,
    });
    var canonical = try std.fmt.allocPrint(a, "{s}.{s}.{s}", .{ major, minor, patch });
    if (pre) |p| canonical = try std.fmt.allocPrint(a, "{s}-{s}", .{ canonical, p });
    if (build) |b| canonical = try std.fmt.allocPrint(a, "{s}+{s}", .{ canonical, b });
    return .{ .key = key, .canonical = canonical };
}

fn allDigits(text: []const u8) bool {
    if (text.len == 0) return false;
    for (text) |c| if (!isDigit(c)) return false;
    return true;
}

// --- Go ---

fn goNumKey(a: std.mem.Allocator, text: []const u8) !Key {
    return dupDigits(a, text);
}

fn parseGo(a: std.mem.Allocator, text: []const u8) !Parsed {
    var core = text;
    if (std.mem.startsWith(u8, core, "go")) core = core[2..];
    if (std.mem.indexOfScalar(u8, core, '-')) |i| core = core[0..i];
    var pos: usize = 0;
    const major = try readDigitsNoLeadingZero(core, &pos);
    var minor: []const u8 = "0";
    var patch: []const u8 = "0";
    var kind: []const u8 = "";
    var pre: []const u8 = "";
    if (pos < core.len) {
        if (core[pos] != '.') return error.InvalidVersion;
        pos += 1;
        minor = try readDigitsNoLeadingZero(core, &pos);
        if (pos == core.len) {
            patch = if (digitsCmp(minor, "21") < 0) "0" else "";
        } else if (core[pos] == '.') {
            pos += 1;
            patch = try readDigitsNoLeadingZero(core, &pos);
            if (pos != core.len) return error.InvalidVersion;
        } else {
            patch = "";
            const start = pos;
            while (pos < core.len and core[pos] >= 'a' and core[pos] <= 'z') pos += 1;
            if (pos == start) return error.InvalidVersion;
            kind = core[start..pos];
            if (pos < core.len) {
                pre = try readDigitsNoLeadingZero(core, &pos);
                if (pos != core.len) return error.InvalidVersion;
            }
        }
    }
    const patch_key: Key = if (patch.len == 0) .{ .seq = try a.dupe(Key, &.{.{ .int = 0 }}) } else try seqKey(a, &.{ .{ .int = 1 }, try goNumKey(a, patch) });
    const key = try seqKey(a, &.{
        try goNumKey(a, major),
        try goNumKey(a, minor),
        patch_key,
        try dupStr(a, kind),
        try goNumKey(a, pre),
    });
    const canonical = try std.fmt.allocPrint(a, "go{s}", .{core});
    return .{ .key = key, .canonical = canonical };
}

fn digitsCmp(a: []const u8, b: []const u8) i32 {
    return cmpDigits(digitsKey(a), digitsKey(b));
}

// --- Debian ---

fn debNondigitKey(a: std.mem.Allocator, run: []const u8) !Key {
    var items = std.ArrayList(Key).empty;
    for (run) |c| {
        if (c == '~') {
            try items.append(a, .{ .int = -1 });
        } else if (isAlpha(c)) {
            try items.append(a, .{ .int = c });
        } else {
            try items.append(a, .{ .int = @as(i64, c) + 256 });
        }
    }
    try items.append(a, .{ .int = 0 });
    return seqKey(a, items.items);
}

fn debRuns(a: std.mem.Allocator, text: []const u8) !Key {
    var runs = std.ArrayList(Key).empty;
    var i: usize = 0;
    while (true) {
        var end = i;
        while (end < text.len and !isDigit(text[end])) end += 1;
        try runs.append(a, try seqKey(a, &.{ .{ .int = 0 }, try debNondigitKey(a, text[i..end]) }));
        i = end;
        end = i;
        while (end < text.len and isDigit(text[end])) end += 1;
        try runs.append(a, try seqKey(a, &.{ .{ .int = 1 }, try dupDigits(a, digitsKey(text[i..end])) }));
        i = end;
        if (i >= text.len) break;
    }
    try runs.append(a, try seqKey(a, &.{ .{ .int = 0 }, try debNondigitKey(a, "") }));
    return seqKey(a, runs.items);
}

fn validChars(text: []const u8, comptime allowed: []const u8) bool {
    for (text) |c| {
        if (std.mem.indexOfScalar(u8, allowed, c) == null) return false;
    }
    return true;
}

fn parseDebian(a: std.mem.Allocator, text: []const u8) !Parsed {
    var epoch: []const u8 = "0";
    var rest = text;
    if (std.mem.indexOfScalar(u8, text, ':')) |i| {
        epoch = text[0..i];
        rest = text[i + 1 ..];
    }
    if (epoch.len == 0) return error.InvalidVersion;
    for (epoch) |c| if (!isDigit(c)) return error.InvalidVersion;
    var upstream = rest;
    var revision: []const u8 = "";
    if (std.mem.lastIndexOfScalar(u8, rest, '-')) |i| {
        upstream = rest[0..i];
        revision = rest[i + 1 ..];
        if (revision.len == 0) return error.InvalidVersion;
    }
    if (upstream.len == 0 or !isDigit(upstream[0])) return error.InvalidVersion;
    if (!validChars(upstream, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.+~-")) return error.InvalidVersion;
    if (revision.len != 0 and !validChars(revision, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.+~")) return error.InvalidVersion;
    const key = try seqKey(a, &.{
        try dupDigits(a, digitsKey(epoch)),
        try debRuns(a, upstream),
        try debRuns(a, revision),
    });
    return .{ .key = key, .canonical = try a.dupe(u8, text) };
}

// --- RPM ---

fn rpmTokens(a: std.mem.Allocator, text: []const u8) !Key {
    var tokens = std.ArrayList(Key).empty;
    var i: usize = 0;
    while (i < text.len) {
        const c = text[i];
        if (c == '~') {
            try tokens.append(a, try seqKey(a, &.{ .{ .int = 0 }, try seqKey(a, &.{}) }));
            i += 1;
        } else if (c == '^') {
            try tokens.append(a, try seqKey(a, &.{ .{ .int = 2 }, try seqKey(a, &.{}) }));
            i += 1;
        } else if (isDigit(c)) {
            const start = i;
            while (i < text.len and isDigit(text[i])) i += 1;
            try tokens.append(a, try seqKey(a, &.{ .{ .int = 4 }, try dupDigits(a, digitsKey(text[start..i])) }));
        } else if (isAlpha(c)) {
            const start = i;
            while (i < text.len and isAlpha(text[i])) i += 1;
            const lowered = try a.alloc(u8, i - start);
            for (text[start..i], 0..) |ch, j| lowered[j] = std.ascii.toLower(ch);
            try tokens.append(a, try seqKey(a, &.{ .{ .int = 3 }, try seqKey(a, &.{try dupStr(a, lowered)}) }));
        } else {
            i += 1;
        }
    }
    try tokens.append(a, try seqKey(a, &.{ .{ .int = 1 }, try seqKey(a, &.{}) }));
    return seqKey(a, tokens.items);
}

fn parseRpm(a: std.mem.Allocator, text: []const u8) !Parsed {
    var epoch: []const u8 = "0";
    var rest = text;
    if (std.mem.indexOfScalar(u8, text, ':')) |i| {
        epoch = text[0..i];
        rest = text[i + 1 ..];
    }
    if (epoch.len == 0) return error.InvalidVersion;
    for (epoch) |c| if (!isDigit(c)) return error.InvalidVersion;
    var version = rest;
    var release: []const u8 = "";
    if (std.mem.lastIndexOfScalar(u8, rest, '-')) |i| {
        version = rest[0..i];
        release = rest[i + 1 ..];
        if (release.len == 0) return error.InvalidVersion;
    }
    if (version.len == 0) return error.InvalidVersion;
    if (!validChars(version, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._+~^-")) return error.InvalidVersion;
    if (release.len != 0 and !validChars(release, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._+~^")) return error.InvalidVersion;
    const key = try seqKey(a, &.{
        try dupDigits(a, digitsKey(epoch)),
        try rpmTokens(a, version),
        try rpmTokens(a, release),
    });
    return .{ .key = key, .canonical = try a.dupe(u8, text) };
}

// --- Maven ---

const MList = std.ArrayList(MItem);

const MItem = union(enum) {
    int: []const u8,
    str: struct { rank: usize, text: []const u8 },
    list: *MList,
};

const maven_qualifiers = [_][]const u8{ "alpha", "beta", "milestone", "rc", "snapshot", "", "sp" };

fn mavenString(a: std.mem.Allocator, value: []const u8) !MItem {
    const lower = try a.alloc(u8, value.len);
    for (value, 0..) |c, i| lower[i] = std.ascii.toLower(c);
    var qualifier: []const u8 = lower;
    if (std.mem.eql(u8, lower, "ga") or std.mem.eql(u8, lower, "final") or std.mem.eql(u8, lower, "release")) qualifier = "";
    if (std.mem.eql(u8, lower, "cr")) qualifier = "rc";
    var rank: usize = maven_qualifiers.len;
    for (maven_qualifiers, 0..) |q, i| {
        if (std.mem.eql(u8, qualifier, q)) rank = i;
    }
    return .{ .str = .{ .rank = rank, .text = try a.dupe(u8, qualifier) } };
}

fn mavenInt(a: std.mem.Allocator, text: []const u8) !MItem {
    return .{ .int = try a.dupe(u8, digitsKey(text)) };
}

fn mavenNull(item: MItem) bool {
    return switch (item) {
        .int => |s| s.len == 0,
        .str => |s| s.rank == 5,
        .list => |items| items.items.len == 0,
    };
}

fn mavenNormalize(a: std.mem.Allocator, items: []const MItem) ![]MItem {
    var normalized = std.ArrayList(MItem).empty;
    for (items) |item| {
        switch (item) {
            .list => |sub| {
                const norm = try mavenNormalize(a, sub.items);
                const replacement = try a.create(MList);
                replacement.* = .empty;
                try replacement.appendSlice(a, norm);
                try normalized.append(a, .{ .list = replacement });
            },
            else => try normalized.append(a, item),
        }
    }
    var index = normalized.items.len;
    while (index > 0) {
        index -= 1;
        const item = normalized.items[index];
        if (mavenNull(item)) {
            _ = normalized.orderedRemove(index);
        } else if (item != .list) {
            break;
        }
    }
    return try a.dupe(MItem, normalized.items);
}

fn mavenParse(a: std.mem.Allocator, text: []const u8) !*MList {
    const lower = try a.alloc(u8, text.len);
    for (text, 0..) |c, i| lower[i] = std.ascii.toLower(c);
    const root = try a.create(MList);
    root.* = .empty;
    var stack = std.ArrayList(*MList).empty;
    try stack.append(a, root);
    var digit = false;
    var start: usize = 0;
    var index: usize = 0;
    while (index < lower.len) : (index += 1) {
        const c = lower[index];
        if (c == '.' or c == '-') {
            if (index > start) {
                const chunk = lower[start..index];
                const cur = stack.items[stack.items.len - 1];
                try cur.append(a, if (digit) try mavenInt(a, chunk) else try mavenString(a, chunk));
            }
            start = index + 1;
            if (c == '-') {
                const child = try a.create(MList);
                child.* = .empty;
                const cur = stack.items[stack.items.len - 1];
                try cur.append(a, .{ .list = child });
                try stack.append(a, child);
            }
            digit = false;
        } else if (isDigit(c)) {
            if (!digit and index > start) {
                const cur = stack.items[stack.items.len - 1];
                try cur.append(a, try mavenString(a, lower[start..index]));
                start = index;
                const child = try a.create(MList);
                child.* = .empty;
                try cur.append(a, .{ .list = child });
                try stack.append(a, child);
            }
            digit = true;
        } else {
            if (digit and index > start) {
                const cur = stack.items[stack.items.len - 1];
                try cur.append(a, try mavenInt(a, lower[start..index]));
                start = index;
                const child = try a.create(MList);
                child.* = .empty;
                try cur.append(a, .{ .list = child });
                try stack.append(a, child);
            }
            digit = false;
        }
    }
    if (lower.len > start) {
        const chunk = lower[start..];
        const cur = stack.items[stack.items.len - 1];
        try cur.append(a, if (digit) try mavenInt(a, chunk) else try mavenString(a, chunk));
    }
    const normalized = try mavenNormalize(a, root.items);
    const out = try a.create(MList);
    out.* = .empty;
    try out.appendSlice(a, normalized);
    return out;
}

fn mavenCmpNull(item: MItem) i32 {
    return switch (item) {
        .int => |s| cmpDigits(s, ""),
        .str => |s| if (s.rank < 5) -1 else if (s.rank > 5) 1 else 0,
        .list => |items| if (items.items.len == 0) 0 else mavenCmpItem(items.items[0], null),
    };
}

fn mavenKind(item: MItem) i32 {
    return switch (item) {
        .int => 3,
        .list => 2,
        .str => 1,
    };
}

fn mavenCmpItem(left: ?MItem, right: ?MItem) i32 {
    if (left == null and right == null) return 0;
    if (left == null) return -mavenCmpNull(right.?);
    if (right == null) return mavenCmpNull(left.?);
    const l = left.?;
    const r = right.?;
    if (std.meta.activeTag(l) != std.meta.activeTag(r)) {
        return if (mavenKind(l) < mavenKind(r)) -1 else 1;
    }
    return switch (l) {
        .int => |x| cmpDigits(x, r.int),
        .str => |x| blk: {
            if (x.rank != r.str.rank) break :blk if (x.rank < r.str.rank) -1 else 1;
            break :blk switch (std.mem.order(u8, x.text, r.str.text)) {
                .lt => -1,
                .eq => 0,
                .gt => 1,
            };
        },
        .list => |x| mavenCmpSeq(x.items, r.list.items),
    };
}

fn mavenCmpSeq(left: []const MItem, right: []const MItem) i32 {
    const n = @max(left.len, right.len);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const l: ?MItem = if (i < left.len) left[i] else null;
        const r: ?MItem = if (i < right.len) right[i] else null;
        const result = mavenCmpItem(l, r);
        if (result != 0) return result;
    }
    return 0;
}

fn parseMaven(a: std.mem.Allocator, text: []const u8) !Parsed {
    for (text) |c| {
        if (!(isDigit(c) or isAlpha(c) or c == '.' or c == '-' or c == '_')) return error.InvalidVersion;
    }
    const root = try mavenParse(a, text);
    return .{ .key = .{ .int = 0 }, .canonical = try a.dupe(u8, text), .maven_items = root };
}
// --- PEP 440 ---

fn eqIgnoreCase(a: []const u8, b: []const u8) bool {
    if (a.len != b.len) return false;
    for (a, b) |x, y| {
        if (std.ascii.toLower(x) != std.ascii.toLower(y)) return false;
    }
    return true;
}

fn pepNumber(text: []const u8) []const u8 {
    const d = digitsKey(text);
    return if (d.len == 0) "0" else d;
}

fn pepLabel(text: []const u8, pos: *usize) ?[]const u8 {
    const labels = [_]struct { name: []const u8, norm: []const u8 }{
        .{ .name = "alpha", .norm = "a" },    .{ .name = "beta", .norm = "b" },
        .{ .name = "preview", .norm = "rc" }, .{ .name = "pre", .norm = "rc" },
        .{ .name = "rc", .norm = "rc" },      .{ .name = "a", .norm = "a" },
        .{ .name = "b", .norm = "b" },        .{ .name = "c", .norm = "rc" },
    };
    for (labels) |l| {
        if (pos.* + l.name.len <= text.len and eqIgnoreCase(text[pos.* .. pos.* + l.name.len], l.name)) {
            pos.* += l.name.len;
            return l.norm;
        }
    }
    return null;
}

fn parsePep440(a: std.mem.Allocator, text: []const u8) !Parsed {
    var pos: usize = 0;
    if (pos < text.len and (text[pos] == 'v' or text[pos] == 'V')) pos += 1;
    var epoch: []const u8 = "0";
    {
        const save = pos;
        while (pos < text.len and isDigit(text[pos])) pos += 1;
        if (pos < text.len and text[pos] == '!') {
            epoch = text[save..pos];
            pos += 1;
        } else pos = save;
    }
    const rel_start = pos;
    while (pos < text.len and isDigit(text[pos])) pos += 1;
    if (pos == rel_start) return error.InvalidVersion;
    while (pos < text.len and text[pos] == '.') {
        const before = pos;
        pos += 1;
        const s = pos;
        while (pos < text.len and isDigit(text[pos])) pos += 1;
        if (pos == s) {
            pos = before;
            break;
        }
    }
    const release_text = text[rel_start..pos];

    var pre: ?[]const u8 = null;
    var pre_n: []const u8 = "0";
    var post: ?[]const u8 = null;
    var dev: ?[]const u8 = null;
    var local: ?[]const u8 = null;

    // pre
    {
        const save = pos;
        if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
        if (pepLabel(text, &pos)) |norm| {
            pre = norm;
            if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
            const s = pos;
            while (pos < text.len and isDigit(text[pos])) pos += 1;
            if (pos > s) pre_n = pepNumber(text[s..pos]);
        } else pos = save;
    }
    // post
    {
        const save = pos;
        if (pos < text.len and text[pos] == '-') {
            pos += 1;
            const s = pos;
            while (pos < text.len and isDigit(text[pos])) pos += 1;
            if (pos > s) post = pepNumber(text[s..pos]) else pos = save;
        } else {
            if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
            if (pos + 4 <= text.len and eqIgnoreCase(text[pos .. pos + 4], "post")) {
                pos += 4;
            } else if (pos + 3 <= text.len and eqIgnoreCase(text[pos .. pos + 3], "rev")) {
                pos += 3;
            } else if (pos + 1 <= text.len and eqIgnoreCase(text[pos .. pos + 1], "r")) {
                pos += 1;
            } else pos = save;
            if (pos != save) {
                if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
                const s = pos;
                while (pos < text.len and isDigit(text[pos])) pos += 1;
                post = if (pos > s) pepNumber(text[s..pos]) else "0";
            }
        }
    }
    // dev
    {
        const save = pos;
        if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
        if (pos + 3 <= text.len and eqIgnoreCase(text[pos .. pos + 3], "dev")) {
            pos += 3;
            if (pos < text.len and (text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
            const s = pos;
            while (pos < text.len and isDigit(text[pos])) pos += 1;
            dev = if (pos > s) pepNumber(text[s..pos]) else "0";
        } else pos = save;
    }
    // local
    if (pos < text.len and text[pos] == '+') {
        pos += 1;
        const s = pos;
        while (pos < text.len and (isAlnum(text[pos]) or text[pos] == '-' or text[pos] == '_' or text[pos] == '.')) pos += 1;
        if (pos == s) return error.InvalidVersion;
        local = text[s..pos];
    }
    if (pos != text.len) return error.InvalidVersion;

    var release_keys = std.ArrayList(Key).empty;
    var rel_parts = std.ArrayList([]const u8).empty;
    var rit = std.mem.splitScalar(u8, release_text, '.');
    while (rit.next()) |part| {
        try rel_parts.append(a, pepNumber(part));
        try release_keys.append(a, try dupDigits(a, digitsKey(part)));
    }
    while (release_keys.items.len > 1 and release_keys.items[release_keys.items.len - 1].digits.len == 0) _ = release_keys.pop();

    const pre_key: Key = if (pre) |p| blk: {
        const rank: i64 = if (std.mem.eql(u8, p, "a")) 0 else if (std.mem.eql(u8, p, "b")) 1 else 2;
        break :blk try seqKey(a, &.{ .{ .int = 1 }, .{ .int = rank }, try dupDigits(a, digitsKey(pre_n)) });
    } else if (post == null and dev != null) .{ .seq = try a.dupe(Key, &.{.{ .int = 0 }}) } else .{ .seq = try a.dupe(Key, &.{.{ .int = 2 }}) };
    const post_key: Key = if (post) |p| try seqKey(a, &.{ .{ .int = 1 }, try dupDigits(a, digitsKey(p)) }) else .{ .seq = try a.dupe(Key, &.{.{ .int = 0 }}) };
    const dev_key: Key = if (dev) |d| try seqKey(a, &.{ .{ .int = 1 }, try dupDigits(a, digitsKey(d)) }) else .{ .seq = try a.dupe(Key, &.{.{ .int = 2 }}) };
    var local_key: Key = .{ .seq = try a.dupe(Key, &.{.{ .int = 0 }}) };
    var local_parts = std.ArrayList([]const u8).empty;
    if (local) |l| {
        var segments = std.ArrayList(Key).empty;
        var lit = std.mem.tokenizeAny(u8, l, "-_.");
        while (lit.next()) |part| {
            const lower = try a.alloc(u8, part.len);
            for (part, 0..) |c, i| lower[i] = std.ascii.toLower(c);
            try local_parts.append(a, lower);
            if (allDigits(lower)) {
                try segments.append(a, try seqKey(a, &.{ .{ .int = 1 }, try dupDigits(a, digitsKey(lower)) }));
            } else {
                try segments.append(a, try seqKey(a, &.{ .{ .int = 0 }, try dupStr(a, lower) }));
            }
        }
        local_key = try seqKey(a, &.{ .{ .int = 1 }, try seqKey(a, segments.items) });
    }

    const key = try seqKey(a, &.{
        try dupDigits(a, digitsKey(epoch)),
        try seqKey(a, release_keys.items),
        pre_key,
        post_key,
        dev_key,
        local_key,
    });
    var canonical = std.ArrayList(u8).empty;
    if (!std.mem.eql(u8, pepNumber(epoch), "0")) {
        try canonical.appendSlice(a, pepNumber(epoch));
        try canonical.append(a, '!');
    }
    try canonical.appendSlice(a, try std.mem.join(a, ".", rel_parts.items));
    if (pre) |p| {
        try canonical.appendSlice(a, p);
        try canonical.appendSlice(a, pre_n);
    }
    if (post) |p| try canonical.appendSlice(a, try std.fmt.allocPrint(a, ".post{s}", .{p}));
    if (dev) |d| try canonical.appendSlice(a, try std.fmt.allocPrint(a, ".dev{s}", .{d}));
    if (local) |_| {
        try canonical.append(a, '+');
        try canonical.appendSlice(a, try std.mem.join(a, ".", local_parts.items));
    }
    return .{ .key = key, .canonical = canonical.items };
}

// --- Version ---

pub const Version = struct {
    scheme: Scheme,
    text: []const u8,
    canonical: []const u8,
    key: Key,
    maven_items: ?*MList = null,
    arena: *std.heap.ArenaAllocator,
    gpa: std.mem.Allocator,

    pub fn deinit(self: *Version) void {
        self.arena.deinit();
        self.gpa.destroy(self.arena);
    }

    pub fn parse(gpa: std.mem.Allocator, text: []const u8, scheme: Scheme) !Version {
        const arena = try gpa.create(std.heap.ArenaAllocator);
        arena.* = std.heap.ArenaAllocator.init(gpa);
        errdefer {
            arena.deinit();
            gpa.destroy(arena);
        }
        const a = arena.allocator();
        const trimmed = std.mem.trim(u8, text, " \t\r\n");
        if (trimmed.len == 0) return error.InvalidVersion;
        const parsed = switch (scheme) {
            .numeric => try parseNumeric(a, trimmed),
            .semver => try parseSemver(a, trimmed),
            .pep440 => try parsePep440(a, trimmed),
            .go => try parseGo(a, trimmed),
            .debian => try parseDebian(a, trimmed),
            .rpm => try parseRpm(a, trimmed),
            .maven => try parseMaven(a, trimmed),
        };
        return .{
            .scheme = scheme,
            .text = try a.dupe(u8, trimmed),
            .canonical = parsed.canonical,
            .key = parsed.key,
            .maven_items = parsed.maven_items,
            .arena = arena,
            .gpa = gpa,
        };
    }

    pub fn compare(self: *const Version, other: *const Version) VersionError!i32 {
        if (self.scheme != other.scheme) return error.SchemeMismatch;
        if (self.scheme == .maven) return mavenCmpSeq(self.maven_items.?.items, other.maven_items.?.items);
        return cmpKey(self.key, other.key);
    }
};

pub fn compareVersions(gpa: std.mem.Allocator, left: []const u8, right: []const u8, scheme: Scheme) !i32 {
    var a = try Version.parse(gpa, left, scheme);
    defer a.deinit();
    var b = try Version.parse(gpa, right, scheme);
    defer b.deinit();
    return a.compare(&b);
}

pub fn sortVersions(gpa: std.mem.Allocator, texts: []const []const u8, scheme: Scheme) ![][]const u8 {
    const Item = struct { text: []const u8, version: Version };
    var items = try gpa.alloc(Item, texts.len);
    defer gpa.free(items);
    var count: usize = 0;
    errdefer for (items[0..count]) |*item| item.version.deinit();
    for (texts, 0..) |text, i| {
        items[i] = .{ .text = text, .version = try Version.parse(gpa, text, scheme) };
        count += 1;
    }
    defer for (items) |*item| item.version.deinit();
    std.mem.sort(Item, items, {}, struct {
        fn less(_: void, x: Item, y: Item) bool {
            const r = if (x.version.scheme == .maven)
                mavenCmpSeq(x.version.maven_items.?.items, y.version.maven_items.?.items)
            else
                cmpKey(x.version.key, y.version.key);
            return r < 0;
        }
    }.less);
    const result = try gpa.alloc([]const u8, texts.len);
    for (items, 0..) |item, i| result[i] = item.text;
    return result;
}
