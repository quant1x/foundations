// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! TZif(RFC 8536)v1/v2/v3 解析: 转移表、类型记录与 POSIX footer。
//!
//! 与 `panshi/data/tzif.cpp` 同一口径; 只做字节解析, 不碰文件与网络。

const std = @import("std");

/// 不带时区的墙钟时刻。
pub const Civil = struct {
    year: i32 = 1970,
    month: u8 = 1,
    day: u8 = 1,
    hour: u8 = 0,
    minute: u8 = 0,
    second: u8 = 0,
};

const Transition = struct {
    at: i64,
    kind: u8,
};

const TypeInfo = struct {
    offset: i32,
    dst: bool,
    abbreviation: []const u8,
};

const Rule = struct {
    kind: u8 = 0, // 0=Jn, 1=n, 2=Mm.w.d
    a: i32 = 0,
    b: i32 = 0,
    c: i32 = 0,
    seconds: i32 = 7200,
};

const Footer = struct {
    valid: bool = false,
    has_dst: bool = false,
    std_offset: i32 = 0,
    dst_offset: i32 = 0,
    std_abbreviation: []const u8 = "",
    dst_abbreviation: []const u8 = "",
    start: Rule = .{},
    end: Rule = .{},
};

/// 某时刻的偏移、缩写与 DST 标志。
pub const OffsetInfo = struct {
    offset: i32,
    abbreviation: []const u8,
    isdst: bool,
};

const Counts = struct {
    isutcnt: u32 = 0,
    isstdcnt: u32 = 0,
    leapcnt: u32 = 0,
    timecnt: u32 = 0,
    typecnt: u32 = 0,
    charcnt: u32 = 0,
};

pub const ParseError = error{Malformed} || std.mem.Allocator.Error;

/// 一个 TZif 文件的解析结果与查询。
pub const Tzif = struct {
    allocator: std.mem.Allocator,
    transitions: []Transition,
    types: []TypeInfo,
    designations: []u8,
    footer: Footer,
    default_index: usize,

    pub fn deinit(self: *Tzif) void {
        self.allocator.free(self.transitions);
        self.allocator.free(self.types);
        self.allocator.free(self.designations);
        if (self.footer.std_abbreviation.len > 0) self.allocator.free(self.footer.std_abbreviation);
        if (self.footer.dst_abbreviation.len > 0) self.allocator.free(self.footer.dst_abbreviation);
        self.* = undefined;
    }

    pub fn parse(allocator: std.mem.Allocator, data: []const u8) ParseError!Tzif {
        if (data.len < 44 or !std.mem.eql(u8, data[0..4], "TZif")) return error.Malformed;
        const modern = data[4] == '2' or data[4] == '3' or data[4] == '4';
        var counts = readCounts(data, 0) orelse return error.Malformed;
        var offset: usize = 44;
        var width: usize = 4;
        if (modern) {
            offset += blockSize(counts, 4);
            if (offset + 44 > data.len) return error.Malformed;
            counts = readCounts(data, offset) orelse return error.Malformed;
            offset += 44;
            width = 8;
        }

        if (counts.typecnt == 0 or counts.typecnt > 256 or counts.charcnt == 0) return error.Malformed;
        const transitions = try allocator.alloc(Transition, counts.timecnt);
        errdefer allocator.free(transitions);
        const types = try allocator.alloc(TypeInfo, counts.typecnt);
        errdefer allocator.free(types);

        var cursor = offset;
        for (transitions) |*transition| {
            if (cursor + width > data.len) return error.Malformed;
            transition.at = if (width == 8)
                std.mem.readInt(i64, data[cursor..][0..8], .big)
            else
                @as(i64, std.mem.readInt(i32, data[cursor..][0..4], .big));
            transition.kind = 0;
            cursor += width;
        }
        for (transitions) |*transition| {
            if (cursor >= data.len) return error.Malformed;
            transition.kind = data[cursor];
            cursor += 1;
        }
        var abbrinds: [256]u8 = undefined;
        for (types, 0..) |*type_info, index| {
            if (cursor + 6 > data.len) return error.Malformed;
            type_info.offset = std.mem.readInt(i32, data[cursor..][0..4], .big);
            type_info.dst = data[cursor + 4] != 0;
            abbrinds[index] = data[cursor + 5];
            cursor += 6;
        }
        if (cursor + counts.charcnt > data.len) return error.Malformed;
        const designations = try allocator.dupe(u8, data[cursor .. cursor + counts.charcnt]);
        errdefer allocator.free(designations);
        for (types, 0..) |*type_info, index| {
            const start = abbrinds[index];
            if (start >= designations.len) return error.Malformed;
            const rest = designations[start..];
            const end = std.mem.indexOfScalar(u8, rest, 0) orelse rest.len;
            type_info.abbreviation = rest[0..end];
        }
        cursor += counts.charcnt;
        var default_index: usize = 0;
        for (types, 0..) |type_info, index| {
            if (!type_info.dst) {
                default_index = index;
                break;
            }
        }
        cursor += @as(usize, counts.leapcnt) * (width + 4);
        cursor += counts.isstdcnt;
        cursor += counts.isutcnt;

        var footer: Footer = .{};
        if (modern and cursor < data.len and data[cursor] == '\n') {
            const end = std.mem.indexOfScalarPos(u8, data, cursor + 1, '\n') orelse data.len;
            footer = try parseFooter(allocator, data[cursor + 1 .. end]);
        }
        return .{
            .allocator = allocator,
            .transitions = transitions,
            .types = types,
            .designations = designations,
            .footer = footer,
            .default_index = default_index,
        };
    }

    /// 只用一条 POSIX TZ 字符串构造；没有转移表，残缺时返回 error.Malformed。
    pub fn fromPosix(allocator: std.mem.Allocator, spec: []const u8) ParseError!Tzif {
        const text = std.mem.trim(u8, spec, " \t\r\n");
        const footer = try parseFooter(allocator, text);
        const transitions = try allocator.alloc(Transition, 0);
        errdefer allocator.free(transitions);
        const types = try allocator.alloc(TypeInfo, 1);
        errdefer allocator.free(types);
        types[0] = .{ .offset = footer.std_offset, .dst = false, .abbreviation = footer.std_abbreviation };
        const designations = try allocator.alloc(u8, 0);
        return .{
            .allocator = allocator,
            .transitions = transitions,
            .types = types,
            .designations = designations,
            .footer = footer,
            .default_index = 0,
        };
    }

    /// 区间 `[start, end)` 内规则发生变化的时刻，升序；调用方负责释放。
    pub fn transitionsBetween(self: *const Tzif, allocator: std.mem.Allocator, start: i64, end: i64) ![]i64 {
        if (end <= start) return allocator.alloc(i64, 0);
        var candidates: std.ArrayList(i64) = .empty;
        defer candidates.deinit(allocator);
        for (self.transitions) |item| {
            if (start <= item.at and item.at < end) try candidates.append(allocator, item.at);
        }
        if (self.footer.valid and self.footer.has_dst) {
            const anchor = if (self.transitions.len == 0) start else @max(start, self.transitions[self.transitions.len - 1].at + 1);
            const first = civilFromEpoch(anchor).year;
            const last = civilFromEpoch(end).year;
            var year = first;
            while (year <= last) : (year += 1) {
                const starts = ruleDay(self.footer.start, year) * kSecondsPerDay +
                    self.footer.start.seconds - self.footer.std_offset;
                if (start <= starts and starts < end) try candidates.append(allocator, starts);
                const ends = ruleDay(self.footer.end, year) * kSecondsPerDay +
                    self.footer.end.seconds - self.footer.dst_offset;
                if (start <= ends and ends < end) try candidates.append(allocator, ends);
            }
        }
        std.mem.sort(i64, candidates.items, {}, std.sort.asc(i64));
        var changes: std.ArrayList(i64) = .empty;
        errdefer changes.deinit(allocator);
        var previous: ?i64 = null;
        for (candidates.items) |at| {
            if (previous != null and previous.? == at) continue;
            previous = at;
            const before = self.offsetInfo(at - 1);
            const after = self.offsetInfo(at);
            if (before.offset != after.offset or before.isdst != after.isdst or
                !std.mem.eql(u8, before.abbreviation, after.abbreviation))
            {
                try changes.append(allocator, at);
            }
        }
        return changes.toOwnedSlice(allocator);
    }

    /// 某时刻的偏移、缩写与 DST 标志。
    pub fn offsetInfo(self: *const Tzif, timestamp: i64) OffsetInfo {
        if (self.transitions.len == 0) {
            return if (self.footer.valid) self.footerInfo(timestamp) else self.typeInfo(self.default_index);
        }
        if (timestamp < self.transitions[0].at) {
            return self.typeInfo(self.default_index);
        }
        if (timestamp > self.transitions[self.transitions.len - 1].at and self.footer.valid) {
            return self.footerInfo(timestamp);
        }
        var low: usize = 0;
        var high: usize = self.transitions.len;
        while (low < high) {
            const middle = (low + high) / 2;
            if (self.transitions[middle].at <= timestamp) {
                low = middle + 1;
            } else {
                high = middle;
            }
        }
        return self.typeInfo(self.transitions[low - 1].kind);
    }

    /// 某时刻的 UTC 偏移，单位秒。
    pub fn offsetAt(self: *const Tzif, timestamp: i64) i32 {
        return self.offsetInfo(timestamp).offset;
    }

    fn typeInfo(self: *const Tzif, index: usize) OffsetInfo {
        const type_info = self.types[index];
        return .{ .offset = type_info.offset, .abbreviation = type_info.abbreviation, .isdst = type_info.dst };
    }

    pub fn candidateCount(self: *const Tzif, civil: Civil) usize {
        const wall = epochSeconds(civil);
        var offsets = [3]i32{
            self.offsetAt(wall - kSecondsPerDay),
            self.offsetAt(wall),
            self.offsetAt(wall + kSecondsPerDay),
        };
        std.mem.sort(i32, &offsets, {}, std.sort.asc(i32));
        var count: usize = 0;
        var previous: ?i32 = null;
        for (offsets) |offset| {
            if (previous != null and previous.? == offset) continue;
            previous = offset;
            const instant = wall - offset;
            if (instant + self.offsetAt(instant) == wall) count += 1;
        }
        return count;
    }

    pub fn resolveBefore(self: *const Tzif, civil: Civil) i64 {
        const wall = epochSeconds(civil);
        var offsets = [3]i32{
            self.offsetAt(wall - kSecondsPerDay),
            self.offsetAt(wall),
            self.offsetAt(wall + kSecondsPerDay),
        };
        std.mem.sort(i32, &offsets, {}, std.sort.asc(i32));
        var earliest: ?i64 = null;
        var previous: ?i32 = null;
        for (offsets) |offset| {
            if (previous != null and previous.? == offset) continue;
            previous = offset;
            const instant = wall - offset;
            if (instant + self.offsetAt(instant) == wall) {
                if (earliest == null or instant < earliest.?) earliest = instant;
            }
        }
        if (earliest) |value| return value;
        return wall - self.offsetAt(wall - kSecondsPerDay);
    }

    fn footerInfo(self: *const Tzif, timestamp: i64) OffsetInfo {
        if (!self.footer.has_dst) return .{
            .offset = self.footer.std_offset,
            .abbreviation = self.footer.std_abbreviation,
            .isdst = false,
        };
        const year = civilFromEpoch(timestamp).year;
        const start = ruleDay(self.footer.start, year) * kSecondsPerDay +
            self.footer.start.seconds - self.footer.std_offset;
        const end = ruleDay(self.footer.end, year) * kSecondsPerDay +
            self.footer.end.seconds - self.footer.dst_offset;
        const dst = if (start < end)
            (timestamp >= start and timestamp < end)
        else
            (timestamp >= start or timestamp < end);
        if (dst) return .{
            .offset = self.footer.dst_offset,
            .abbreviation = self.footer.dst_abbreviation,
            .isdst = true,
        };
        return .{
            .offset = self.footer.std_offset,
            .abbreviation = self.footer.std_abbreviation,
            .isdst = false,
        };
    }
};

const kSecondsPerDay: i64 = 86_400;

/// 墙钟(按 UTC 解释) → Unix 时间戳。
pub fn epochSeconds(civil: Civil) i64 {
    return daysFromCivil(civil.year, civil.month, civil.day) * kSecondsPerDay +
        @as(i64, civil.hour) * 3600 + @as(i64, civil.minute) * 60 + @as(i64, civil.second);
}

/// Unix 时间戳 → 墙钟(按 UTC 解释)。
pub fn civilFromEpoch(timestamp: i64) Civil {
    const days = @divFloor(timestamp, kSecondsPerDay);
    var seconds = timestamp - days * kSecondsPerDay;
    var z = days + 719468;
    const era = @divFloor(if (z >= 0) z else z - 146096, 146097);
    z -= era * 146097;
    const doe: u32 = @intCast(z);
    const yoe: u32 = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const year: i64 = @as(i64, yoe) + era * 400;
    const doy: u32 = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const mp: u32 = (5 * doy + 2) / 153;
    const day: u32 = doy - (153 * mp + 2) / 5 + 1;
    const month: u32 = if (mp < 10) mp + 3 else mp - 9;
    var civil = Civil{
        .year = @intCast(year + @intFromBool(month <= 2)),
        .month = @intCast(month),
        .day = @intCast(day),
    };
    civil.hour = @intCast(@divFloor(seconds, 3600));
    seconds -= @as(i64, civil.hour) * 3600;
    civil.minute = @intCast(@divFloor(seconds, 60));
    civil.second = @intCast(seconds - @as(i64, civil.minute) * 60);
    return civil;
}

fn daysFromCivil(year_in: i32, month: u8, day: u8) i64 {
    var year = year_in;
    year -= @intFromBool(month <= 2);
    const era = @divFloor(if (year >= 0) @as(i64, year) else @as(i64, year) - 399, 400);
    const yoe: u32 = @intCast(@as(i64, year) - era * 400);
    const mp: i64 = @as(i64, month) + (if (month > 2) @as(i64, -3) else 9);
    const doy: u32 = @intCast(@divTrunc(153 * mp + 2, 5) + @as(i64, day) - 1);
    const doe: u32 = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + @as(i64, doe) - 719468;
}

fn weekdayFromDays(days: i64) u8 {
    return @intCast(@mod(days + 4, 7));
}

fn isLeap(year: i32) bool {
    return (@mod(year, 4) == 0 and @mod(year, 100) != 0) or @mod(year, 400) == 0;
}

fn daysInMonth(year: i32, month: u8) u8 {
    const table = [12]u8{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    if (month == 2 and isLeap(year)) return 29;
    return table[month - 1];
}

fn ruleDay(rule: Rule, year: i32) i64 {
    const jan1 = daysFromCivil(year, 1, 1);
    if (rule.kind == 0) {
        var offset: i64 = rule.a - 1;
        if (isLeap(year) and rule.a >= 60) offset += 1;
        return jan1 + offset;
    }
    if (rule.kind == 1) {
        return jan1 + rule.a;
    }
    const first = daysFromCivil(year, @intCast(rule.a), 1);
    const weekday = weekdayFromDays(first);
    var day: i32 = 1 + @mod(rule.c - @as(i32, weekday) + 7, 7) + (rule.b - 1) * 7;
    const last: i32 = daysInMonth(year, @intCast(rule.a));
    while (day > last) day -= 7;
    return daysFromCivil(year, @intCast(rule.a), @intCast(day));
}

fn readCounts(data: []const u8, offset: usize) ?Counts {
    if (offset + 44 > data.len) return null;
    return .{
        .isutcnt = std.mem.readInt(u32, data[offset + 20 ..][0..4], .big),
        .isstdcnt = std.mem.readInt(u32, data[offset + 24 ..][0..4], .big),
        .leapcnt = std.mem.readInt(u32, data[offset + 28 ..][0..4], .big),
        .timecnt = std.mem.readInt(u32, data[offset + 32 ..][0..4], .big),
        .typecnt = std.mem.readInt(u32, data[offset + 36 ..][0..4], .big),
        .charcnt = std.mem.readInt(u32, data[offset + 40 ..][0..4], .big),
    };
}

fn blockSize(counts: Counts, width: usize) usize {
    return @as(usize, counts.timecnt) * (width + 1) +
        @as(usize, counts.typecnt) * 6 + counts.charcnt +
        @as(usize, counts.leapcnt) * (width + 4) + counts.isstdcnt + counts.isutcnt;
}

fn parseFooter(allocator: std.mem.Allocator, text: []const u8) ParseError!Footer {
    if (text.len == 0) return error.Malformed;
    var position: usize = 0;
    var footer = Footer{};
    const std_name = readName(text, &position);
    if (std_name.len == 0) return error.Malformed;
    footer.std_offset = -(parseOffset(text, &position) catch return error.Malformed);
    footer.dst_offset = footer.std_offset;
    footer.std_abbreviation = try allocator.dupe(u8, std_name);
    errdefer allocator.free(footer.std_abbreviation);
    footer.valid = true;
    if (position == text.len) return footer;
    const dst_name = readName(text, &position);
    if (dst_name.len == 0) return error.Malformed;
    footer.dst_abbreviation = try allocator.dupe(u8, dst_name);
    errdefer allocator.free(footer.dst_abbreviation);
    footer.has_dst = true;
    footer.dst_offset = footer.std_offset + 3600;
    if (position < text.len and text[position] != ',') {
        footer.dst_offset = -(parseOffset(text, &position) catch return error.Malformed);
    }
    if (position >= text.len or text[position] != ',') return error.Malformed;
    position += 1;
    if (!parseRule(text, &position, &footer.start)) return error.Malformed;
    if (position < text.len and text[position] == '/') {
        position += 1;
        footer.start.seconds = parseOffset(text, &position) catch return error.Malformed;
    }
    if (position >= text.len or text[position] != ',') return error.Malformed;
    position += 1;
    if (!parseRule(text, &position, &footer.end)) return error.Malformed;
    if (position < text.len and text[position] == '/') {
        position += 1;
        footer.end.seconds = parseOffset(text, &position) catch return error.Malformed;
    }
    if (position != text.len) return error.Malformed;
    return footer;
}

fn readName(text: []const u8, position: *usize) []const u8 {
    if (position.* < text.len and text[position.*] == '<') {
        if (std.mem.indexOfScalarPos(u8, text, position.*, '>')) |end| {
            const name = text[position.* + 1 .. end];
            position.* = end + 1;
            return name;
        }
        position.* = text.len;
        return "";
    }
    const start = position.*;
    while (position.* < text.len and std.ascii.isAlphabetic(text[position.*])) position.* += 1;
    return text[start..position.*];
}

fn parseOffset(text: []const u8, position: *usize) !i32 {
    var sign: i32 = 1;
    if (position.* < text.len and (text[position.*] == '+' or text[position.*] == '-')) {
        sign = if (text[position.*] == '-') -1 else 1;
        position.* += 1;
    }
    var hours: i32 = 0;
    if (!readNumber(text, position, &hours)) return error.Malformed;
    var minutes: i32 = 0;
    var seconds: i32 = 0;
    if (position.* < text.len and text[position.*] == ':') {
        position.* += 1;
        _ = readNumber(text, position, &minutes);
        if (position.* < text.len and text[position.*] == ':') {
            position.* += 1;
            _ = readNumber(text, position, &seconds);
        }
    }
    return sign * (hours * 3600 + minutes * 60 + seconds);
}

fn readNumber(text: []const u8, position: *usize, out: *i32) bool {
    if (position.* >= text.len or !std.ascii.isDigit(text[position.*])) return false;
    out.* = 0;
    while (position.* < text.len and std.ascii.isDigit(text[position.*])) {
        out.* = out.* * 10 + @as(i32, text[position.*] - '0');
        position.* += 1;
    }
    return true;
}

fn parseRule(text: []const u8, position: *usize, rule: *Rule) bool {
    if (position.* >= text.len) return false;
    if (text[position.*] == 'J') {
        position.* += 1;
        rule.kind = 0;
        return readNumber(text, position, &rule.a);
    }
    if (text[position.*] == 'M') {
        position.* += 1;
        rule.kind = 2;
        if (!readNumber(text, position, &rule.a)) return false;
        position.* += 1;
        if (!readNumber(text, position, &rule.b)) return false;
        position.* += 1;
        return readNumber(text, position, &rule.c);
    }
    rule.kind = 1;
    return readNumber(text, position, &rule.a);
}
