// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! CSV 行级读写与零拷贝行构造, 语义以 `mpr/csv/csv.py` 为准。
//!
//! `loads` / `load` 返回记录表, 字段是输入或 allocator 上的切片; `dumps` / `dump` 接受
//! `Cell` 记录。`loadsInto` 把字段以 `[]const u8` 交给 comptime 工厂: 无转义字段指向输入,
//! 含 `""` 的字段只在该字段上分配一次。读方言的 delimiter / quotechar 必须是单字节 ASCII;
//! 写方言允许任意非 CR / LF 字节。整数按 i64 承载; 规则口径见同目录 `csv.md`。

const std = @import("std");

/// 记录: 字段是原样的字节切片。
pub const Row = []const []const u8;

/// 记录表。
pub const Rows = []const Row;

/// 写出单元格。
pub const Cell = union(enum) {
    null,
    boolean: bool,
    integer: i64,
    float: f64,
    text: []const u8,
};

/// 写出记录。
pub const CellRow = []const Cell;

/// 写出记录表。
pub const CellRows = []const CellRow;

/// 读取方言。
pub const ReadOptions = struct {
    delimiter: u8 = ',',
    quotechar: u8 = '"',
};

/// 零拷贝读取选项。
pub const IntoOptions = struct {
    delimiter: u8 = ',',
    quotechar: u8 = '"',
    header: bool = false,
};

/// 写出行方。
pub const WriteOptions = struct {
    delimiter: u8 = ',',
    quotechar: u8 = '"',
    lineterminator: []const u8 = "\n",
};

/// 解析失败的诊断: 1 起算行号与消息。
pub const Diagnostic = struct {
    line: usize,
    message: []const u8,
};

/// 解析结果。
pub const ParseResult = union(enum) {
    rows: Rows,
    failure: Diagnostic,
};

/// 泛型行构造结果。
pub fn IntoResult(comptime T: type) type {
    return union(enum) {
        rows: []const T,
        failure: Diagnostic,
    };
}

/// 格式化结果。
pub const DumpResult = union(enum) {
    text: []const u8,
    failure: Diagnostic,
};

const ParseError = error{ Invalid, OutOfMemory };
const Bom = "\xEF\xBB\xBF";

/// 解析 CSV 文本; 字段借用 `text` 或 allocator。
pub fn loads(allocator: std.mem.Allocator, text: []const u8) !ParseResult {
    const result = try loadsInto(Row, allocator, text, makeRow, .{});
    return switch (result) {
        .rows => |rows| .{ .rows = rows },
        .failure => |diag| .{ .failure = diag },
    };
}

/// 读取 CSV 文件; 文件字节由 allocator 持有, 行字段借用它。
pub fn load(allocator: std.mem.Allocator, io: std.Io, path: []const u8) !ParseResult {
    const file = try std.Io.Dir.cwd().readFileAlloc(io, path, allocator, .limited(64 * 1024 * 1024));
    return loads(allocator, file);
}

/// 零拷贝解析: 字段以 `[]const u8` 交给工厂, 直接构造行对象。
pub fn loadsInto(
    comptime T: type,
    allocator: std.mem.Allocator,
    text: []const u8,
    comptime factory: fn ([]const []const u8) anyerror!T,
    options: IntoOptions,
) !IntoResult(T) {
    const delimiter = try readDialect(options.delimiter, options.quotechar);
    const source = if (std.mem.startsWith(u8, text, Bom)) text[Bom.len..] else text;
    var diag = Diagnostic{ .line = 0, .message = "" };
    var rows = std.ArrayList(T).empty;
    try rows.ensureTotalCapacity(allocator, source.len / 48 + 1);
    var index: usize = 0;
    var line: usize = 1;
    var skipped = !options.header;
    while (index < source.len) {
        if (source[index] == '\r' or source[index] == '\n') {
            index = consumeNewline(source, index);
            line += 1;
            continue;
        }
        const row_line = line;
        var fields = std.ArrayList([]const u8).empty;
        try fields.ensureTotalCapacity(allocator, 8);
        while (true) {
            const field = parseField(allocator, source, &index, &line, delimiter, options.quotechar, &diag) catch |err| switch (err) {
                error.Invalid => return .{ .failure = diag },
                else => return err,
            };
            try fields.append(allocator, field);
            if (index >= source.len) break;
            if (source[index] == delimiter) {
                index += 1;
                continue;
            }
            index = consumeNewline(source, index);
            line += 1;
            break;
        }
        const owned = try fields.toOwnedSlice(allocator);
        if (!skipped) {
            skipped = true;
            continue;
        }
        const row = factory(owned) catch {
            diag = .{ .line = row_line, .message = "构造行对象失败" };
            return .{ .failure = diag };
        };
        try rows.append(allocator, row);
    }
    return .{ .rows = try rows.toOwnedSlice(allocator) };
}

/// 零拷贝读取文件; 文件字节由 allocator 持有。
pub fn loadInto(
    comptime T: type,
    allocator: std.mem.Allocator,
    io: std.Io,
    path: []const u8,
    comptime factory: fn ([]const []const u8) anyerror!T,
    options: IntoOptions,
) !IntoResult(T) {
    const file = try std.Io.Dir.cwd().readFileAlloc(io, path, allocator, .limited(64 * 1024 * 1024));
    return loadsInto(T, allocator, file, factory, options);
}

/// 格式化 CSV 文本。
pub fn dumps(allocator: std.mem.Allocator, rows: CellRows, options: WriteOptions) !DumpResult {
    try writeDialect(options.delimiter, options.quotechar, options.lineterminator);
    var specials: [256]bool = undefined;
    @memset(&specials, false);
    specials[options.delimiter] = true;
    specials[options.quotechar] = true;
    specials['\r'] = true;
    specials['\n'] = true;
    var out = std.ArrayList(u8).empty;
    try out.ensureTotalCapacity(allocator, rows.len * 64 + 64);
    for (rows) |row| {
        if (row.len == 0) {
            return .{ .failure = .{ .line = 0, .message = "空记录无法表示; 请至少给一个字段" } };
        }
        const single = row.len == 1;
        for (row, 0..) |cell, index| {
            if (index > 0) try out.append(allocator, options.delimiter);
            try appendCell(allocator, &out, cell, options.delimiter, options.quotechar, single, &specials);
        }
        try out.appendSlice(allocator, options.lineterminator);
    }
    return .{ .text = try out.toOwnedSlice(allocator) };
}

/// 写出 CSV 文件: UTF-8、无 BOM, 行尾由 lineterminator 决定。
pub fn dump(
    allocator: std.mem.Allocator,
    io: std.Io,
    rows: CellRows,
    path: []const u8,
    options: WriteOptions,
) !void {
    switch (try dumps(allocator, rows, options)) {
        .failure => return error.Invalid,
        .text => |text| try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = path, .data = text }),
    }
}

fn makeRow(fields: []const []const u8) anyerror!Row {
    return fields;
}

fn readDialect(delimiter: u8, quotechar: u8) !u8 {
    try checkDialect(delimiter, quotechar);
    if (delimiter > 0x7F or quotechar > 0x7F) {
        return error.Invalid;
    }
    return delimiter;
}

fn writeDialect(delimiter: u8, quotechar: u8, lineterminator: []const u8) !void {
    try checkDialect(delimiter, quotechar);
    if (!std.mem.eql(u8, lineterminator, "\n") and
        !std.mem.eql(u8, lineterminator, "\r\n") and
        !std.mem.eql(u8, lineterminator, "\r"))
    {
        return error.Invalid;
    }
}

fn checkDialect(delimiter: u8, quotechar: u8) !void {
    if (delimiter == '\r' or delimiter == '\n' or quotechar == '\r' or quotechar == '\n') {
        return error.Invalid;
    }
    if (delimiter == quotechar) return error.Invalid;
}

fn consumeNewline(text: []const u8, index: usize) usize {
    if (text[index] == '\r' and index + 1 < text.len and text[index + 1] == '\n') {
        return index + 2;
    }
    return index + 1;
}

fn parseField(
    allocator: std.mem.Allocator,
    text: []const u8,
    index: *usize,
    line: *usize,
    delimiter: u8,
    quotechar: u8,
    diag: *Diagnostic,
) ParseError![]const u8 {
    const length = text.len;
    if (index.* >= length or text[index.*] != quotechar) {
        const start = index.*;
        while (index.* < length and text[index.*] != delimiter and text[index.*] != '\r' and text[index.*] != '\n') {
            if (text[index.*] == quotechar) {
                diag.* = .{ .line = line.*, .message = "未加引号的字段里出现引号" };
                return error.Invalid;
            }
            index.* += 1;
        }
        return text[start..index.*];
    }

    index.* += 1;
    const start = index.*;
    var segment = start;
    var owned = std.ArrayList(u8).empty;
    var escaped = false;
    while (true) {
        if (index.* >= length) {
            diag.* = .{ .line = line.*, .message = "引号未闭合" };
            return error.Invalid;
        }
        const current = text[index.*];
        if (current == quotechar) {
            if (index.* + 1 < length and text[index.* + 1] == quotechar) {
                if (!escaped) escaped = true;
                try owned.appendSlice(allocator, text[segment..index.*]);
                try owned.append(allocator, quotechar);
                index.* += 2;
                segment = index.*;
                continue;
            }
            index.* += 1;
            break;
        }
        if (current == '\r') {
            index.* += if (index.* + 1 < length and text[index.* + 1] == '\n') 2 else 1;
            line.* += 1;
            continue;
        }
        if (current == '\n') {
            index.* += 1;
            line.* += 1;
            continue;
        }
        index.* += 1;
    }
    if (index.* < length and text[index.*] != delimiter and text[index.*] != '\r' and text[index.*] != '\n') {
        diag.* = .{ .line = line.*, .message = "引号闭合后有多余字符" };
        return error.Invalid;
    }
    const end = index.* - 1;
    if (!escaped) return text[start..end];
    try owned.appendSlice(allocator, text[segment..end]);
    return owned.toOwnedSlice(allocator);
}

inline fn appendCell(
    allocator: std.mem.Allocator,
    out: *std.ArrayList(u8),
    cell: Cell,
    delimiter: u8,
    quotechar: u8,
    single: bool,
    specials: *const [256]bool,
) !void {
    switch (cell) {
        .null => try appendText(allocator, out, "", delimiter, quotechar, single, specials),
        .boolean => |value| try appendText(allocator, out, if (value) "true" else "false", delimiter, quotechar, single, specials),
        .integer => |value| {
            var buffer: [20]u8 = undefined;
            const text = std.fmt.bufPrint(&buffer, "{d}", .{value}) catch unreachable;
            try appendText(allocator, out, text, delimiter, quotechar, single, specials);
        },
        .float => |value| {
            const text = try formatFloat(allocator, value);
            try appendText(allocator, out, text, delimiter, quotechar, single, specials);
        },
        .text => |value| try appendText(allocator, out, value, delimiter, quotechar, single, specials),
    }
}

/// 判断字段是否含分隔符 / 引号 / CR / LF; 8 字节一组用 SWAR, 尾部查表。
inline fn hasSpecial(text: []const u8, delimiter: u8, quotechar: u8, specials: *const [256]bool) bool {
    const ones: u64 = 0x0101010101010101;
    const highs: u64 = 0x8080808080808080;
    const needles = [4]u64{
        @as(u64, delimiter) * ones,
        @as(u64, quotechar) * ones,
        @as(u64, '\r') * ones,
        @as(u64, '\n') * ones,
    };
    var index: usize = 0;
    while (index + 8 <= text.len) : (index += 8) {
        const word = std.mem.readInt(u64, text[index..][0..8], .little);
        inline for (needles) |needle| {
            const diff = word ^ needle;
            if ((diff -% ones) & ~diff & highs != 0) return true;
        }
    }
    while (index < text.len) : (index += 1) {
        if (specials[text[index]]) return true;
    }
    return false;
}

inline fn appendText(
    allocator: std.mem.Allocator,
    out: *std.ArrayList(u8),
    text: []const u8,
    delimiter: u8,
    quotechar: u8,
    single: bool,
    specials: *const [256]bool,
) !void {
    if (text.len == 0 and single) {
        try out.ensureUnusedCapacity(allocator, 2);
        out.appendAssumeCapacity(quotechar);
        out.appendAssumeCapacity(quotechar);
        return;
    }
    if (!hasSpecial(text, delimiter, quotechar, specials)) {
        try out.ensureUnusedCapacity(allocator, text.len);
        out.appendSliceAssumeCapacity(text);
        return;
    }
    try out.ensureUnusedCapacity(allocator, text.len * 2 + 2);
    out.appendAssumeCapacity(quotechar);
    for (text) |character| {
        if (character == quotechar) out.appendAssumeCapacity(quotechar);
        out.appendAssumeCapacity(character);
    }
    out.appendAssumeCapacity(quotechar);
}

fn formatFloat(allocator: std.mem.Allocator, value: f64) ![]const u8 {
    if (std.math.isNan(value)) return "nan";
    if (std.math.isInf(value)) return if (value < 0) "-inf" else "inf";
    const scientific = try std.fmt.allocPrint(allocator, "{e}", .{value});
    const exponent_at = std.mem.indexOfScalar(u8, scientific, 'e') orelse return scientific;
    const mantissa = scientific[0..exponent_at];
    const exponent = std.fmt.parseInt(i32, scientific[exponent_at + 1 ..], 10) catch return scientific;
    if (exponent < -4 or exponent >= 16) {
        var sign: []const u8 = "+";
        var digits = scientific[exponent_at + 1 ..];
        if (digits.len > 0 and digits[0] == '-') {
            sign = "-";
            digits = digits[1..];
        }
        var padded = std.ArrayList(u8).empty;
        if (digits.len < 2) try padded.append(allocator, '0');
        try padded.appendSlice(allocator, digits);
        return std.fmt.allocPrint(allocator, "{s}e{s}{s}", .{ mantissa, sign, padded.items });
    }
    var sign: []const u8 = "";
    var body = mantissa;
    if (body.len > 0 and body[0] == '-') {
        sign = "-";
        body = body[1..];
    }
    var digits = std.ArrayList(u8).empty;
    for (body) |character| {
        if (character != '.') try digits.append(allocator, character);
    }
    const decimal: i32 = exponent + 1;
    var out = std.ArrayList(u8).empty;
    try out.appendSlice(allocator, sign);
    if (decimal <= 0) {
        try out.appendSlice(allocator, "0.");
        var zeros: i32 = 0;
        while (zeros < -decimal) : (zeros += 1) try out.append(allocator, '0');
        try out.appendSlice(allocator, digits.items);
    } else if (decimal >= @as(i32, @intCast(digits.items.len))) {
        try out.appendSlice(allocator, digits.items);
        var zeros: i32 = @intCast(digits.items.len);
        while (zeros < decimal) : (zeros += 1) try out.append(allocator, '0');
    } else {
        const position: usize = @intCast(decimal);
        try out.appendSlice(allocator, digits.items[0..position]);
        try out.append(allocator, '.');
        try out.appendSlice(allocator, digits.items[position..]);
    }
    if (std.mem.indexOfScalar(u8, out.items, '.') == null) try out.appendSlice(allocator, ".0");
    return out.toOwnedSlice(allocator);
}
