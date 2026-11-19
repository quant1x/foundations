// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! tzdb 引导: 缓存目录、每日探测、下载、校验与原子替换。
//!
//! 与 Python / Rust / Go / C++ 同一份契约（`zone.md` §2.2）。Zig 0.17 的 `std.Io` 统一了
//! 文件、网络与进程，这里显式接收 `io` 与缓存根，不读环境变量。
//!
//! 已知差异：锁只做“独占创建 + 等待”，不清理陈旧锁（10 分钟阈值未实现）。

const std = @import("std");
const tzif = @import("tzif.zig");

const index_url = "https://pypi.org/pypi/tzdata/json";
const user_agent = "panshi (+https://codeberg.org/quant1x/foundations)";
const zoneinfo_prefix = "tzdata/zoneinfo/";
const zones_file = "tzdata/zones";
const zones_list = "zones";
const current_file = "current";
const version_file = "version";
const checked_file = "checked";
const iana_file = "iana";
const max_body: usize = 8 << 20;

pub const Error = error{
    NotInitialized,
    UnknownZone,
    HttpStatus,
    DigestMismatch,
    BadWheel,
    LockTimeout,
    BadIndex,
};

pub const Options = struct {
    io: std.Io,
    allocator: std.mem.Allocator,
    base: []const u8,
    /// 运维托管：只读，不探测、不下载、不建目录。
    managed: bool = false,
};

/// 保证有一份可用数据，返回版本目录（调用方负责释放）。
pub fn ensure(options: Options) ![]u8 {
    if (options.managed) {
        return (try versionDirectory(options)) orelse Error.NotInitialized;
    }
    try std.Io.Dir.cwd().createDirPath(options.io, options.base);
    if (try versionDirectory(options)) |directory| {
        options.allocator.free(directory);
        if (!checkedToday(options)) {
            refresh(options) catch {};
        }
    } else {
        try refresh(options);
    }
    return (try versionDirectory(options)) orelse Error.NotInitialized;
}

/// TZif 目录：`<根>/<版本>/tzdata/zoneinfo`。
pub fn zoneinfoDirectory(options: Options) ![]u8 {
    const version_dir = try ensure(options);
    defer options.allocator.free(version_dir);
    return std.fmt.allocPrint(options.allocator, "{s}/tzdata/zoneinfo", .{version_dir});
}

/// 当前版本的 IANA 版本号；未记录时为空串。
pub fn ianaVersion(options: Options) ![]u8 {
    const version_dir = (try versionDirectory(options)) orelse return options.allocator.alloc(u8, 0);
    defer options.allocator.free(version_dir);
    const path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ version_dir, iana_file });
    defer options.allocator.free(path);
    const text = readFile(options, path) catch return options.allocator.alloc(u8, 0);
    defer options.allocator.free(text);
    return options.allocator.dupe(u8, std.mem.trim(u8, text, " \t\r\n"));
}

fn versionDirectory(options: Options) !?[]u8 {
    const current_path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, current_file });
    defer options.allocator.free(current_path);
    const raw = readFile(options, current_path) catch return null;
    defer options.allocator.free(raw);
    const version = std.mem.trim(u8, raw[0 .. std.mem.indexOfScalar(u8, raw, '\n') orelse raw.len], " \t\r");
    if (version.len == 0 or std.mem.indexOfAny(u8, version, "/\\") != null or
        std.mem.eql(u8, version, ".") or std.mem.eql(u8, version, ".."))
    {
        return null;
    }
    const sentinel_path = try std.fmt.allocPrint(options.allocator, "{s}/{s}/{s}", .{ options.base, version, version_file });
    defer options.allocator.free(sentinel_path);
    const sentinel = readFile(options, sentinel_path) catch return null;
    defer options.allocator.free(sentinel);
    if (!std.mem.eql(u8, std.mem.trim(u8, sentinel, " \t\r\n"), version)) return null;
    return @as(?[]u8, try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, version }));
}

fn checkedToday(options: Options) bool {
    const path = std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, checked_file }) catch return false;
    defer options.allocator.free(path);
    const raw = readFile(options, path) catch return false;
    defer options.allocator.free(raw);
    return std.mem.eql(u8, std.mem.trim(u8, raw, " \t\r\n"), today(options.allocator, options) catch return false);
}

fn today(allocator: std.mem.Allocator, options: Options) ![]u8 {
    const civil = tzif.civilFromEpoch(std.Io.Timestamp.now(options.io, .real).toSeconds());
    return std.fmt.allocPrint(allocator, "{d:0>4}-{d:0>2}-{d:0>2}", .{ civil.year, civil.month, civil.day });
}

fn refresh(options: Options) !void {
    try lock(options);
    defer unlock(options);

    const current = try versionDirectory(options);
    defer if (current) |item| options.allocator.free(item);
    if (current != null and checkedToday(options)) return;

    const index_raw = try httpGet(options, index_url);
    defer options.allocator.free(index_raw);
    const parsed = try std.json.parseFromSlice(std.json.Value, options.allocator, index_raw, .{});
    defer parsed.deinit();
    const index = parsed.value;
    if (index != .object or index.object.get("info") == null or index.object.get("urls") == null) {
        return Error.BadIndex;
    }
    const version_value = index.object.get("info").?.object.get("version") orelse return Error.BadIndex;
    const version = std.mem.trim(u8, version_value.string, " \t\r");
    if (version.len == 0) return Error.BadIndex;
    if (current) |item| {
        if (std.mem.eql(u8, item, version)) {
            try markChecked(options);
            return;
        }
    }

    var wheel_url: ?[]const u8 = null;
    var wheel_digest: ?[]const u8 = null;
    for (index.object.get("urls").?.array.items) |item| {
        const filename = item.object.get("filename") orelse continue;
        if (!std.mem.endsWith(u8, filename.string, "-none-any.whl")) continue;
        if (item.object.get("yanked")) |yanked| {
            if (yanked.bool) continue;
        }
        const url = item.object.get("url") orelse continue;
        const digests = item.object.get("digests") orelse continue;
        const sha = digests.object.get("sha256") orelse continue;
        wheel_url = url.string;
        wheel_digest = sha.string;
        break;
    }
    if (wheel_url == null or wheel_digest == null) return Error.BadIndex;

    const blob = try httpGet(options, wheel_url.?);
    defer options.allocator.free(blob);
    var digest: [32]u8 = undefined;
    std.crypto.hash.sha2.Sha256.hash(blob, &digest, .{});
    const hex = std.fmt.bytesToHex(digest, .lower);
    if (!std.ascii.eqlIgnoreCase(&hex, wheel_digest.?)) return Error.DigestMismatch;

    try install(options, version, blob);
    try markChecked(options);
}

fn lock(options: Options) !void {
    const path = try std.fmt.allocPrint(options.allocator, "{s}/.lock", .{options.base});
    defer options.allocator.free(path);
    var attempt: usize = 0;
    while (attempt < 300) : (attempt += 1) {
        const file = std.Io.Dir.cwd().createFile(options.io, path, .{ .exclusive = true, .truncate = false }) catch |err| switch (err) {
            error.PathAlreadyExists => {
                if (lockStale(options, path)) {
                    std.Io.Dir.cwd().deleteFile(options.io, path) catch {};
                    continue;
                }
                std.Io.sleep(options.io, .fromMilliseconds(100), .real) catch {};
                continue;
            },
            else => return err,
        };
        file.close(options.io);
        return;
    }
    return Error.LockTimeout;
}

fn lockStale(options: Options, path: []const u8) bool {
    const stat = std.Io.Dir.cwd().statFile(options.io, path, .{}) catch return false;
    const now = std.Io.Timestamp.now(options.io, .real);
    return stat.mtime.durationTo(now).nanoseconds > 10 * 60 * std.time.ns_per_s;
}

fn unlock(options: Options) void {
    const path = std.fmt.allocPrint(options.allocator, "{s}/.lock", .{options.base}) catch return;
    defer options.allocator.free(path);
    std.Io.Dir.cwd().deleteFile(options.io, path) catch {};
}

fn markChecked(options: Options) !void {
    const path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, checked_file });
    defer options.allocator.free(path);
    const date = try today(options.allocator, options);
    defer options.allocator.free(date);
    const text = try std.fmt.allocPrint(options.allocator, "{s}\n", .{date});
    defer options.allocator.free(text);
    try writeAtomic(options, path, text);
}

fn install(options: Options, version: []const u8, blob: []const u8) !void {
    const final_dir = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, version });
    defer options.allocator.free(final_dir);
    const marker = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ final_dir, version_file });
    defer options.allocator.free(marker);
    if (readFile(options, marker)) |data| {
        options.allocator.free(data);
        return writeCurrent(options, version);
    } else |_| {}

    const part = try std.fmt.allocPrint(options.allocator, "{s}/{s}.part", .{ options.base, version });
    defer options.allocator.free(part);
    std.Io.Dir.cwd().deleteTree(options.io, part) catch {};
    try std.Io.Dir.cwd().createDirPath(options.io, part);
    errdefer std.Io.Dir.cwd().deleteTree(options.io, part) catch {};

    try unpack(options, part, blob);
    const part_version = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ part, version_file });
    defer options.allocator.free(part_version);
    try writeAtomic(options, part_version, version);
    std.Io.Dir.rename(.cwd(), part, .cwd(), final_dir, options.io) catch |err| {
        std.Io.Dir.cwd().deleteTree(options.io, part) catch {};
        return err;
    };
    try writeCurrent(options, version);
}

fn writeCurrent(options: Options, version: []const u8) !void {
    const path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ options.base, current_file });
    defer options.allocator.free(path);
    try writeAtomic(options, path, version);
}

fn unpack(options: Options, part: []const u8, blob: []const u8) !void {
    const wheel_path = try std.fmt.allocPrint(options.allocator, "{s}/tzdata.whl", .{part});
    defer options.allocator.free(wheel_path);
    try std.Io.Dir.cwd().writeFile(options.io, .{ .sub_path = wheel_path, .data = blob });
    defer std.Io.Dir.cwd().deleteFile(options.io, wheel_path) catch {};

    var file = try std.Io.Dir.cwd().openFile(options.io, wheel_path, .{});
    defer file.close(options.io);
    var buffer: [16384]u8 = undefined;
    var reader = file.reader(options.io, &buffer);
    var iterator = try std.zip.Iterator.init(&reader);
    var iana_buf: [64]u8 = undefined;
    while (try iterator.next()) |entry| {
        var name_buf: [2048]u8 = undefined;
        const name = try entry.getFilename(&reader, &name_buf, .{});
        if (std.mem.eql(u8, name, zones_file)) {
            const payload = try extractEntry(options.allocator, &reader, entry);
            defer options.allocator.free(payload);
            const path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ part, zones_list });
            defer options.allocator.free(path);
            try writeText(options, path, payload);
            continue;
        }
        if (!std.mem.startsWith(u8, name, zoneinfo_prefix)) continue;
        const relative = name[zoneinfo_prefix.len..];
        try guard(relative);
        const payload = try extractEntry(options.allocator, &reader, entry);
        defer options.allocator.free(payload);
        if (std.mem.eql(u8, relative, "tzdata.zi")) {
            const version = ianaOf(payload, &iana_buf);
            if (version.len > 0) {
                const path = try std.fmt.allocPrint(options.allocator, "{s}/{s}", .{ part, iana_file });
                defer options.allocator.free(path);
                try writeText(options, path, version);
            }
            continue;
        }
        if (!std.mem.startsWith(u8, payload, "TZif")) continue;
        const path = try std.fmt.allocPrint(options.allocator, "{s}/tzdata/zoneinfo/{s}", .{ part, relative });
        defer options.allocator.free(path);
        try makeParents(options, path);
        try std.Io.Dir.cwd().writeFile(options.io, .{ .sub_path = path, .data = payload });
    }
}

fn extractEntry(allocator: std.mem.Allocator, reader: *std.Io.File.Reader, entry: std.zip.Iterator.Entry) ![]u8 {
    var out = std.Io.Writer.Allocating.init(allocator);
    errdefer out.deinit();
    try entry.extractTo(reader, &out.writer);
    return out.toOwnedSlice();
}

fn ianaOf(source: []const u8, buffer: []u8) []const u8 {
    var iterator = std.mem.splitScalar(u8, source, '\n');
    while (iterator.next()) |line| {
        if (std.mem.startsWith(u8, line, "# version ")) {
            const version = std.mem.trim(u8, line["# version ".len..], " \t\r");
            if (version.len <= buffer.len) {
                @memcpy(buffer[0..version.len], version);
                return buffer[0..version.len];
            }
        }
    }
    return "";
}

fn guard(relative: []const u8) !void {
    if (relative.len == 0 or relative[0] == '/' or std.mem.indexOfAny(u8, relative, "\\:") != null) {
        return Error.BadWheel;
    }
    var iterator = std.mem.splitScalar(u8, relative, '/');
    while (iterator.next()) |segment| {
        if (segment.len == 0 or std.mem.eql(u8, segment, ".") or std.mem.eql(u8, segment, "..")) {
            return Error.BadWheel;
        }
    }
}

fn makeParents(options: Options, path: []const u8) !void {
    if (std.mem.lastIndexOfScalar(u8, path, '/')) |index| {
        try std.Io.Dir.cwd().createDirPath(options.io, path[0..index]);
    }
}

fn writeText(options: Options, path: []const u8, text: []const u8) !void {
    try std.Io.Dir.cwd().writeFile(options.io, .{ .sub_path = path, .data = text });
}

fn writeAtomic(options: Options, path: []const u8, text: []const u8) !void {
    const temporary = try std.fmt.allocPrint(options.allocator, "{s}.tmp", .{path});
    defer options.allocator.free(temporary);
    try std.Io.Dir.cwd().writeFile(options.io, .{ .sub_path = temporary, .data = text });
    std.Io.Dir.rename(.cwd(), temporary, .cwd(), path, options.io) catch {
        std.Io.Dir.cwd().deleteFile(options.io, path) catch {};
        try std.Io.Dir.rename(.cwd(), temporary, .cwd(), path, options.io);
    };
}

fn readFile(options: Options, path: []const u8) ![]u8 {
    return std.Io.Dir.cwd().readFileAlloc(options.io, path, options.allocator, .limited(max_body));
}

fn httpGet(options: Options, url: []const u8) ![]u8 {
    var client = std.http.Client{ .allocator = options.allocator, .io = options.io };
    defer client.deinit();
    var body = std.Io.Writer.Allocating.init(options.allocator);
    errdefer body.deinit();
    const result = try client.fetch(.{
        .location = .{ .url = url },
        .response_writer = &body.writer,
        .headers = .{ .user_agent = .{ .override = user_agent } },
    });
    if (result.status != .ok) return Error.HttpStatus;
    return body.toOwnedSlice();
}
