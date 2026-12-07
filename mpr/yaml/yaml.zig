// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! YAML 读取与保注释格式化, 语义以 `mpr/yaml/yaml.py` 为准。
//!
//! 读入 YAML 文本得到 `Document`: 数据是普通值 (标量 / 映射 / 序列), 注释与空行按「文件首、
//! 条目之间、条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回原来的条目。
//!
//! 只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
//! 字面与折叠块标量、跨行裸标量、锚点与别名、core 标签、多文档流, 以及 null / 布尔 / 整数 /
//! 浮点数。**不**实现 `%` 指令、行内 `--- content`, 命中时返回
//! `unsupported`; 多行引号标量按语法错误拒绝。整数按 i64 承载,
//! 超出范围报错; 其余标量语义与 Python spec 一致。规则口径见同目录 `yaml.md`。
//!
//! 内存归调用方传入的 allocator 所有; 一般用 ArenaAllocator 一次性释放。

const std = @import("std");

/// 错误类别, 与 Python 的 YamlError / YamlUnsupportedError 对应。
pub const Kind = enum { syntax, unsupported };

const ParseError = error{ Syntax, Unsupported, OutOfMemory };

/// 解析失败的诊断: 类别、1 起算行号与消息。
pub const Diagnostic = struct {
    kind: Kind,
    line: usize,
    message: []const u8,
};

/// 日历日期: `YYYY-MM-DD` 标量。
pub const Date = struct {
    year: i32,
    month: u8,
    day: u8,
};

/// 节点值: 标量、映射或序列。
pub const Value = union(enum) {
    nil,
    boolean: bool,
    integer: i64,
    float: f64,
    date: Date,
    string: []const u8,
    mapping: *Mapping,
    sequence: *Sequence,
};

/// 节点: 值与根标量首行的行尾注释。
pub const Node = struct {
    value: Value,
    trailing: []const u8 = "",
};

/// 映射条目: 键、值与绑定的注释。
pub const MappingEntry = struct {
    key: []const u8,
    value: Node,
    head: []const []const u8 = &.{},
    trailing: []const u8 = "",
};

/// 映射节点: 按插入顺序保存的条目表。
pub const Mapping = struct {
    entries: []MappingEntry,
    trailing: []const u8 = "",
};

/// 序列项: 值与绑定的注释。
pub const SequenceItem = struct {
    value: Node,
    head: []const []const u8 = &.{},
    trailing: []const u8 = "",
};

/// 序列节点: 有序项表。
pub const Sequence = struct {
    items: []SequenceItem,
    trailing: []const u8 = "",
};

/// 一份 YAML 文档: 根节点加上文件首尾的注释。
pub const Document = struct {
    source: []const u8,
    root: ?Node,
    head: []const []const u8,
    tail: []const []const u8,
};

/// 解析结果: 成功给文档, 失败给诊断。
pub const ParseResult = union(enum) {
    document: Document,
    failure: Diagnostic,
};

/// 多文档解析结果。
pub const StreamResult = union(enum) {
    documents: []const Document,
    failure: Diagnostic,
};

const Segment = struct {
    lines: []const []const u8,
    base: usize,
    marker: ?usize,
};

fn splitLines(allocator: std.mem.Allocator, text: []const u8) ![]const []const u8 {
    var lines = std.ArrayList([]const u8).empty;
    var iterator = std.mem.splitScalar(u8, text, '\n');
    while (iterator.next()) |line| try lines.append(allocator, line);
    if (lines.items.len > 0 and lines.items[lines.items.len - 1].len == 0) _ = lines.pop();
    return lines.toOwnedSlice(allocator);
}

fn documentMarker(line: []const u8) ?struct { kind: []const u8, rest: []const u8 } {
    if (startsWith(line, "---") and (line.len == 3 or line[3] == ' ' or line[3] == '\t')) {
        return .{ .kind = "start", .rest = trimSpace(line[3..]) };
    }
    if (startsWith(line, "...") and (line.len == 3 or line[3] == ' ' or line[3] == '\t')) {
        return .{ .kind = "end", .rest = trimSpace(line[3..]) };
    }
    return null;
}

fn splitStream(allocator: std.mem.Allocator, lines: []const []const u8) ![]const Segment {
    var segments = std.ArrayList(Segment).empty;
    var buffer = std.ArrayList([]const u8).empty;
    var buffer_start: usize = 0;
    var current_marker: ?usize = null;
    var doc_open = false;
    var ended = false;
    var index: usize = 0;
    while (index < lines.len) : (index += 1) {
        const line = lines[index];
        if (documentMarker(line)) |marker| {
            if (marker.rest.len > 0 and marker.rest[0] != '#') return error.Unsupported;
            if (eql(marker.kind, "start")) {
                if (doc_open) {
                    try segments.append(allocator, .{ .lines = try buffer.toOwnedSlice(allocator), .base = buffer_start, .marker = current_marker });
                    buffer = std.ArrayList([]const u8).empty;
                    buffer_start = index + 1;
                } else if (buffer.items.len == 0) {
                    buffer_start = index + 1;
                }
                current_marker = index + 1;
                doc_open = true;
                ended = false;
                if (marker.rest.len > 0) try buffer.append(allocator, marker.rest);
            } else {
                if (marker.rest.len > 0) try buffer.append(allocator, marker.rest);
                if (doc_open or buffer.items.len > 0) {
                    try segments.append(allocator, .{ .lines = try buffer.toOwnedSlice(allocator), .base = buffer_start, .marker = current_marker orelse (index + 1) });
                } else {
                    try segments.append(allocator, .{ .lines = &.{}, .base = index + 1, .marker = index + 1 });
                }
                buffer = std.ArrayList([]const u8).empty;
                buffer_start = index + 1;
                current_marker = null;
                doc_open = false;
                ended = true;
            }
            continue;
        }
        if (startsWith(line, "%")) return error.Unsupported;
        if (ended and !isBlank(line) and !isComment(line)) return error.Syntax;
        try buffer.append(allocator, line);
        if (!isBlank(line) and !isComment(line)) doc_open = true;
    }
    if (doc_open or buffer.items.len > 0 or segments.items.len == 0) {
        try segments.append(allocator, .{ .lines = try buffer.toOwnedSlice(allocator), .base = buffer_start, .marker = current_marker });
    }
    return segments.toOwnedSlice(allocator);
}

/// 解析多份 YAML 文档。
pub fn loadsAll(allocator: std.mem.Allocator, text: []const u8) !StreamResult {
    const normalized = try normalize(allocator, text);
    const lines = try splitLines(allocator, normalized);
    const segments = splitStream(allocator, lines) catch |err| switch (err) {
        error.Syntax => return .{ .failure = .{ .kind = .syntax, .line = 1, .message = "语法错误" } },
        error.Unsupported => return .{ .failure = .{ .kind = .unsupported, .line = 1, .message = "指令或文档标记未实现" } },
        else => return err,
    };
    var documents = std.ArrayList(Document).empty;
    for (segments) |segment| {
        var parser = try Parser.initLines(allocator, segment.lines, normalized);
        defer parser.anchors.deinit();
        const document = parser.parse() catch |err| switch (err) {
            error.Syntax, error.Unsupported => {
                var diagnostic = parser.diag.?;
                diagnostic.line += segment.base;
                return .{ .failure = diagnostic };
            },
            else => return err,
        };
        try documents.append(allocator, document);
    }
    return .{ .documents = try documents.toOwnedSlice(allocator) };
}

/// 解析单份 YAML 文档, 保留注释与空行位置。
pub fn loads(allocator: std.mem.Allocator, text: []const u8) !ParseResult {
    const result = try loadsAll(allocator, text);
    switch (result) {
        .failure => |diagnostic| return .{ .failure = diagnostic },
        .documents => |documents| {
            if (documents.len != 1) {
                return .{ .failure = .{ .kind = .syntax, .line = 1, .message = "存在多份文档, 请用 loadsAll" } };
            }
            return .{ .document = documents[0] };
        },
    }
}

/// 读取 YAML 文件, 按 UTF-8 解码后解析; IO 错误走 error union。
pub fn load(allocator: std.mem.Allocator, io: std.Io, path: []const u8) !ParseResult {
    const file = try std.Io.Dir.cwd().readFileAlloc(io, path, allocator, .limited(64 * 1024 * 1024));
    return loads(allocator, file);
}

/// 读取多份 YAML 文档。
pub fn loadAll(allocator: std.mem.Allocator, io: std.Io, path: []const u8) !StreamResult {
    const file = try std.Io.Dir.cwd().readFileAlloc(io, path, allocator, .limited(64 * 1024 * 1024));
    return loadsAll(allocator, file);
}

/// 写出 YAML 文件: UTF-8、LF、末尾一个换行。
pub fn dump(allocator: std.mem.Allocator, io: std.Io, document: Document, path: []const u8) !void {
    const text = try dumps(allocator, document);
    try std.Io.Dir.cwd().writeFile(io, .{ .sub_path = path, .data = text });
}

/// 格式化输出, 注释按原结构落回条目。
pub fn dumps(allocator: std.mem.Allocator, document: Document) ![]const u8 {
    var lines = std.ArrayList([]const u8).empty;
    try lines.appendSlice(allocator, document.head);
    if (document.root) |root| {
        try emitRoot(allocator, root, &lines);
    }
    try lines.appendSlice(allocator, document.tail);
    while (lines.items.len > 0 and lines.items[lines.items.len - 1].len == 0) {
        _ = lines.pop();
    }
    if (lines.items.len == 0) {
        return "";
    }
    var out = std.ArrayList(u8).empty;
    for (lines.items, 0..) |line, index| {
        if (index > 0) try out.append(allocator, '\n');
        try out.appendSlice(allocator, line);
    }
    try out.append(allocator, '\n');
    return out.toOwnedSlice(allocator);
}

/// 格式化多份文档: 每份文档前写 `---`。
pub fn dumpsAll(allocator: std.mem.Allocator, documents: []const Document) ![]const u8 {
    var out = std.ArrayList(u8).empty;
    for (documents) |document| {
        try out.appendSlice(allocator, "---\n");
        try out.appendSlice(allocator, try dumps(allocator, document));
    }
    return out.toOwnedSlice(allocator);
}

const Constants = struct {
    inline_start: []const u8 = "-?:,[]{}#&*!|>'\"%@`",
    trailing_quotes: []const u8 = ":,[]{}#&*!|>'\"%@`",
};

const constants = Constants{};

fn normalize(allocator: std.mem.Allocator, text: []const u8) ![]const u8 {
    var out = std.ArrayList(u8).empty;
    var index: usize = 0;
    if (text.len >= 3 and std.mem.eql(u8, text[0..3], "\xEF\xBB\xBF")) {
        index = 3;
    }
    while (index < text.len) {
        if (text[index] == '\r') {
            try out.append(allocator, '\n');
            if (index + 1 < text.len and text[index + 1] == '\n') {
                index += 2;
            } else {
                index += 1;
            }
            continue;
        }
        try out.append(allocator, text[index]);
        index += 1;
    }
    return out.toOwnedSlice(allocator);
}

fn trimSpace(text: []const u8) []const u8 {
    return std.mem.trim(u8, text, " \t");
}

fn trimLeft(text: []const u8) []const u8 {
    return std.mem.trimStart(u8, text, " ");
}

fn trimRight(text: []const u8) []const u8 {
    return std.mem.trimEnd(u8, text, " \t");
}

fn startsWith(text: []const u8, prefix: []const u8) bool {
    return std.mem.startsWith(u8, text, prefix);
}

fn eql(text: []const u8, other: []const u8) bool {
    return std.mem.eql(u8, text, other);
}

const SplitComment = struct { content: []const u8, comment: []const u8 };

fn splitComment(text: []const u8) SplitComment {
    var quote: u8 = 0;
    var index: usize = 0;
    while (index < text.len) {
        const character = text[index];
        if (quote == '\'') {
            if (character == '\'') {
                if (index + 1 < text.len and text[index + 1] == '\'') {
                    index += 2;
                    continue;
                }
                quote = 0;
            }
        } else if (quote == '"') {
            if (character == '\\') {
                index += 2;
                continue;
            }
            if (character == '"') {
                quote = 0;
            }
        } else if (character == '\'' or character == '"') {
            quote = character;
        } else if (character == '#' and (index == 0 or text[index - 1] == ' ' or text[index - 1] == '\t')) {
            return .{ .content = trimRight(text[0..index]), .comment = trimRight(text[index..]) };
        }
        index += 1;
    }
    return .{ .content = trimRight(text), .comment = "" };
}

const KeySplit = struct { key: []const u8, rest: []const u8 };

fn splitKey(text: []const u8) ?KeySplit {
    var quote: u8 = 0;
    var depth: i32 = 0;
    var index: usize = 0;
    while (index < text.len) {
        const character = text[index];
        if (quote == '\'') {
            if (character == '\'') {
                if (index + 1 < text.len and text[index + 1] == '\'') {
                    index += 2;
                    continue;
                }
                quote = 0;
            }
        } else if (quote == '"') {
            if (character == '\\') {
                index += 2;
                continue;
            }
            if (character == '"') {
                quote = 0;
            }
        } else if (character == '\'' or character == '"') {
            quote = character;
        } else if (character == '[' or character == '{') {
            depth += 1;
        } else if (character == ']' or character == '}') {
            depth -= 1;
        } else if (character == ':' and depth == 0 and
            (index + 1 == text.len or text[index + 1] == ' ' or text[index + 1] == '\t'))
        {
            return .{ .key = trimRight(text[0..index]), .rest = trimSpace(text[index + 1 ..]) };
        }
        index += 1;
    }
    return null;
}

fn isSequenceLine(text: []const u8) bool {
    return eql(text, "-") or startsWith(text, "- ");
}

fn isExplicitKey(text: []const u8) bool {
    return eql(text, "?") or startsWith(text, "? ");
}

fn isValueIndicator(text: []const u8) bool {
    return eql(text, ":") or startsWith(text, ": ");
}

fn leadingSpaces(text: []const u8, line: usize, parser: ?*Parser) !usize {
    var count: usize = 0;
    while (count < text.len and text[count] == ' ') {
        count += 1;
    }
    if (count < text.len and text[count] == '\t') {
        if (parser) |p| return p.fail(.syntax, line, "缩进不能用 Tab", .{});
        return error.Syntax;
    }
    return count;
}

fn isBlank(text: []const u8) bool {
    return trimSpace(text).len == 0;
}

fn isComment(text: []const u8) bool {
    return startsWith(trimLeft(text), "#");
}

fn flowBalanced(text: []const u8) bool {
    var depth: i32 = 0;
    var quote: u8 = 0;
    var index: usize = 0;
    while (index < text.len) {
        const character = text[index];
        if (quote == '\'') {
            if (character == '\'') {
                if (index + 1 < text.len and text[index + 1] == '\'') {
                    index += 1;
                } else {
                    quote = 0;
                }
            }
        } else if (quote == '"') {
            if (character == '\\') {
                index += 1;
            } else if (character == '"') {
                quote = 0;
            }
        } else if (character == '\'' or character == '"') {
            quote = character;
        } else if (character == '[' or character == '{') {
            depth += 1;
        } else if (character == ']' or character == '}') {
            depth -= 1;
            if (depth < 0) return true;
        }
        index += 1;
    }
    return depth == 0 and quote == 0;
}

const IntKind = enum { not_int, ok, overflow };
const IntResult = union(IntKind) {
    not_int: void,
    ok: i64,
    overflow: void,
};

fn stripUnderscores(allocator: std.mem.Allocator, text: []const u8) !?[]const u8 {
    if (text.len == 0 or text[0] == '_' or text[text.len - 1] == '_' or std.mem.indexOf(u8, text, "__") != null) {
        return null;
    }
    if (std.mem.indexOfScalar(u8, text, '_') == null) {
        return text;
    }
    var out = std.ArrayList(u8).empty;
    for (text) |character| {
        if (character != '_') try out.append(allocator, character);
    }
    const owned: []const u8 = try out.toOwnedSlice(allocator);
    return owned;
}

fn digitValue(character: u8, radix: u8) ?u8 {
    const value: u8 = if (character >= '0' and character <= '9')
        character - '0'
    else if (character >= 'a' and character <= 'f')
        10 + character - 'a'
    else if (character >= 'A' and character <= 'F')
        10 + character - 'A'
    else
        return null;
    return if (value < radix) value else null;
}

fn parseInt(allocator: std.mem.Allocator, text: []const u8) !IntResult {
    const cleaned = (try stripUnderscores(allocator, text)) orelse return .not_int;
    var body = cleaned;
    var negative = false;
    if (body.len > 0 and body[0] == '-') {
        negative = true;
        body = body[1..];
    } else if (body.len > 0 and body[0] == '+') {
        body = body[1..];
    }
    var radix: u8 = 10;
    if (startsWith(body, "0b") or startsWith(body, "0B")) {
        radix = 2;
        body = body[2..];
    } else if (startsWith(body, "0o") or startsWith(body, "0O")) {
        radix = 8;
        body = body[2..];
    } else if (startsWith(body, "0x") or startsWith(body, "0X")) {
        radix = 16;
        body = body[2..];
    }
    if (body.len == 0) return .not_int;
    for (body) |character| {
        if (digitValue(character, radix) == null) return .not_int;
    }
    if (radix == 10 and body.len > 1 and body[0] == '0') return .not_int;
    const magnitude = std.fmt.parseInt(u64, body, radix) catch return .overflow;
    if (negative) {
        if (magnitude > (@as(u64, 1) << 63)) return .overflow;
        if (magnitude == (@as(u64, 1) << 63)) return .{ .ok = std.math.minInt(i64) };
        return .{ .ok = -@as(i64, @intCast(magnitude)) };
    }
    if (magnitude > std.math.maxInt(i64)) return .overflow;
    return .{ .ok = @intCast(magnitude) };
}

fn floatSyntax(text: []const u8) bool {
    var index: usize = 0;
    if (index < text.len and (text[index] == '+' or text[index] == '-')) index += 1;
    const integer_start = index;
    while (index < text.len and text[index] >= '0' and text[index] <= '9') index += 1;
    const integer_digits = index - integer_start;
    var fraction_digits: usize = 0;
    var has_dot = false;
    if (index < text.len and text[index] == '.') {
        has_dot = true;
        index += 1;
        const start = index;
        while (index < text.len and text[index] >= '0' and text[index] <= '9') index += 1;
        fraction_digits = index - start;
    }
    var has_exponent = false;
    if (index < text.len and (text[index] == 'e' or text[index] == 'E')) {
        has_exponent = true;
        index += 1;
        if (index < text.len and (text[index] == '+' or text[index] == '-')) index += 1;
        const start = index;
        while (index < text.len and text[index] >= '0' and text[index] <= '9') index += 1;
        if (index == start) return false;
    }
    return index == text.len and (has_dot or has_exponent) and (integer_digits > 0 or fraction_digits > 0);
}

fn parseFloat(allocator: std.mem.Allocator, text: []const u8) !?f64 {
    const cleaned = (try stripUnderscores(allocator, text)) orelse return null;
    if (!floatSyntax(cleaned)) return null;
    return std.fmt.parseFloat(f64, cleaned) catch null;
}

fn resolvePlain(allocator: std.mem.Allocator, text: []const u8, line: usize, parser: ?*Parser) !Value {
    const nulls = [_][]const u8{ "", "~", "null", "Null", "NULL" };
    const trues = [_][]const u8{ "true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON" };
    const falses = [_][]const u8{ "false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF" };
    const specials = [_][]const u8{ ".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF", "-.inf", "-.Inf", "-.INF", ".nan", ".NaN", ".NAN" };
    for (nulls) |value| {
        if (eql(text, value)) return .nil;
    }
    for (trues) |value| {
        if (eql(text, value)) return .{ .boolean = true };
    }
    for (falses) |value| {
        if (eql(text, value)) return .{ .boolean = false };
    }
    for (specials) |value| {
        if (eql(text, value)) {
            if (std.mem.endsWith(u8, text, "nan") or std.mem.endsWith(u8, text, "NaN") or std.mem.endsWith(u8, text, "NAN")) {
                return .{ .float = std.math.nan(f64) };
            }
            return .{ .float = if (text[0] == '-') -std.math.inf(f64) else std.math.inf(f64) };
        }
    }
    switch (try parseInt(allocator, text)) {
        .ok => |number| return .{ .integer = number },
        .overflow => {
            if (parser) |p| return p.fail(.syntax, line, "整数超出 i64 范围", .{});
            return error.Syntax;
        },
        .not_int => {},
    }
    if (try parseFloat(allocator, text)) |number| {
        return .{ .float = number };
    }
    if (dateSyntax(text)) return parseDate(text, line, parser);
    return .{ .string = text };
}

fn encodeUtf8(allocator: std.mem.Allocator, out: *std.ArrayList(u8), codepoint: u32) !void {
    if (codepoint <= 0x7F) {
        try out.append(allocator, @intCast(codepoint));
    } else if (codepoint <= 0x7FF) {
        try out.append(allocator, @intCast(0xC0 | (codepoint >> 6)));
        try out.append(allocator, @intCast(0x80 | (codepoint & 0x3F)));
    } else if (codepoint <= 0xFFFF) {
        try out.append(allocator, @intCast(0xE0 | (codepoint >> 12)));
        try out.append(allocator, @intCast(0x80 | ((codepoint >> 6) & 0x3F)));
        try out.append(allocator, @intCast(0x80 | (codepoint & 0x3F)));
    } else {
        try out.append(allocator, @intCast(0xF0 | (codepoint >> 18)));
        try out.append(allocator, @intCast(0x80 | ((codepoint >> 12) & 0x3F)));
        try out.append(allocator, @intCast(0x80 | ((codepoint >> 6) & 0x3F)));
        try out.append(allocator, @intCast(0x80 | (codepoint & 0x3F)));
    }
}

fn unquoteSingle(text: []const u8, line: usize, parser: *Parser) ![]const u8 {
    if (text.len < 2 or text[text.len - 1] != '\'') {
        return parser.fail(.syntax, line, "单引号未闭合", .{});
    }
    var out = std.ArrayList(u8).empty;
    var index: usize = 1;
    while (index + 1 < text.len) : (index += 1) {
        if (text[index] == '\'' and index + 2 < text.len and text[index + 1] == '\'') {
            try out.append(parser.allocator, '\'');
            index += 1;
            continue;
        }
        try out.append(parser.allocator, text[index]);
    }
    return out.toOwnedSlice(parser.allocator);
}

fn unquoteDouble(text: []const u8, line: usize, parser: *Parser) ![]const u8 {
    if (text.len < 2 or text[text.len - 1] != '"') {
        return parser.fail(.syntax, line, "双引号未闭合", .{});
    }
    const allocator = parser.allocator;
    const body = text[1 .. text.len - 1];
    var out = std.ArrayList(u8).empty;
    var index: usize = 0;
    while (index < body.len) {
        const character = body[index];
        if (character != '\\') {
            try out.append(allocator, character);
            index += 1;
            continue;
        }
        index += 1;
        if (index >= body.len) {
            return parser.fail(.syntax, line, "双引号转义不完整", .{});
        }
        const marker = body[index];
        switch (marker) {
            '0' => try out.append(allocator, 0),
            'a' => try out.append(allocator, 0x07),
            'b' => try out.append(allocator, 0x08),
            't' => try out.append(allocator, '\t'),
            'n' => try out.append(allocator, '\n'),
            'v' => try out.append(allocator, 0x0b),
            'f' => try out.append(allocator, 0x0c),
            'r' => try out.append(allocator, '\r'),
            'e' => try out.append(allocator, 0x1b),
            '"' => try out.append(allocator, '"'),
            '\\' => try out.append(allocator, '\\'),
            '/' => try out.append(allocator, '/'),
            ' ' => try out.append(allocator, ' '),
            'N' => try out.appendSlice(allocator, "\xC2\x85"),
            '_' => try out.appendSlice(allocator, "\xC2\xA0"),
            'L' => try out.appendSlice(allocator, "\xE2\x80\xA8"),
            'P' => try out.appendSlice(allocator, "\xE2\x80\xA9"),
            'x', 'u', 'U' => {
                const width: usize = if (marker == 'x') 2 else if (marker == 'u') 4 else 8;
                const start = index + 1;
                const end = start + width;
                if (end > body.len) {
                    return parser.fail(.syntax, line, "双引号转义缺十六进制位", .{});
                }
                var codepoint: u32 = 0;
                for (body[start..end]) |digit| {
                    const value = digitValue(digit, 16) orelse {
                        return parser.fail(.syntax, line, "双引号转义缺十六进制位", .{});
                    };
                    codepoint = codepoint * 16 + value;
                }
                if (codepoint > 0x10FFFF or (codepoint >= 0xD800 and codepoint <= 0xDFFF)) {
                    return parser.fail(.syntax, line, "双引号转义码点非法", .{});
                }
                try encodeUtf8(allocator, &out, codepoint);
                index = end;
                continue;
            },
            else => {
                return parser.fail(.syntax, line, "双引号转义不认识", .{});
            },
        }
        index += 1;
    }
    return out.toOwnedSlice(allocator);
}

const core_tags = [_][]const u8{ "!!str", "!!int", "!!float", "!!bool", "!!null", "!!map", "!!seq" };

const Properties = struct {
    anchor: ?[]const u8 = null,
    tag: ?[]const u8 = null,
    rest: []const u8,
};

fn readProperties(text: []const u8, line: usize, parser: *Parser) !Properties {
    var result = Properties{ .rest = text };
    var rest = std.mem.trimStart(u8, text, " \t");
    while (rest.len > 0 and (rest[0] == '&' or rest[0] == '!')) {
        if (rest[0] == '&') {
            const end = std.mem.indexOfAny(u8, rest[1..], " \t[]{},:") orelse (rest.len - 1);
            const name = rest[1 .. 1 + end];
            if (name.len == 0) return parser.fail(.syntax, line, "锚点名不能为空", .{});
            if (result.anchor != null) return parser.fail(.syntax, line, "重复的锚点", .{});
            result.anchor = name;
            rest = std.mem.trimStart(u8, rest[1 + end ..], " \t");
        } else {
            const end = std.mem.indexOfAny(u8, rest[1..], " \t[]{},:") orelse (rest.len - 1);
            const token = rest[0 .. 1 + end];
            if (token.len == 1) return parser.fail(.syntax, line, "标签不能为空", .{});
            if (result.tag != null) return parser.fail(.syntax, line, "重复的标签", .{});
            var known = false;
            for (core_tags) |tag| {
                if (eql(tag, token)) known = true;
            }
            if (!known) return parser.fail(.unsupported, line, "标签 {s} 未实现", .{token});
            result.tag = token;
            rest = std.mem.trimStart(u8, rest[1 + end ..], " \t");
        }
    }
    result.rest = rest;
    return result;
}

fn coerceText(allocator: std.mem.Allocator, tag: []const u8, text: []const u8, line: usize, parser: *Parser) !Value {
    if (eql(tag, "!!str")) return .{ .string = text };
    const resolved = try resolvePlain(allocator, text, line, parser);
    if (eql(tag, "!!null") and resolved == .nil) return resolved;
    if (eql(tag, "!!bool") and resolved == .boolean) return resolved;
    if (eql(tag, "!!int") and resolved == .integer) return resolved;
    if (eql(tag, "!!float")) {
        if (resolved == .float) return resolved;
        if (resolved == .integer) return .{ .float = @floatFromInt(resolved.integer) };
    }
    return parser.fail(.syntax, line, "标签 {s} 与标量 `{s}` 不匹配", .{ tag, text });
}

fn keyText(allocator: std.mem.Allocator, value: Value) ![]const u8 {
    return switch (value) {
        .nil => "null",
        .boolean => |flag| if (flag) "true" else "false",
        .integer => |number| try std.fmt.allocPrint(allocator, "{d}", .{number}),
        .float => |number| try formatFloat(allocator, number),
        .date => |date| try formatDate(allocator, date),
        .string => |text| text,
        .mapping => "{}",
        .sequence => "[]",
    };
}

const ExplicitValue = struct {
    value: Node,
    comment: []const u8,
};

fn dateSyntax(text: []const u8) bool {
    if (text.len != 10 or text[4] != '-' or text[7] != '-') return false;
    for ([_]usize{ 0, 1, 2, 3, 5, 6, 8, 9 }) |index| {
        if (text[index] < '0' or text[index] > '9') return false;
    }
    return true;
}

fn validDate(year: i32, month: u8, day: u8) bool {
    if (year < 1 or month < 1 or month > 12 or day == 0) return false;
    const leap = (@mod(year, 4) == 0 and @mod(year, 100) != 0) or @mod(year, 400) == 0;
    var last: u8 = 31;
    switch (month) {
        2 => last = if (leap) 29 else 28,
        4, 6, 9, 11 => last = 30,
        else => {},
    }
    return day <= last;
}

fn parseDate(text: []const u8, line: usize, parser: ?*Parser) ParseError!Value {
    const year = std.fmt.parseInt(i32, text[0..4], 10) catch 0;
    const month = std.fmt.parseInt(u8, text[5..7], 10) catch 0;
    const day = std.fmt.parseInt(u8, text[8..10], 10) catch 0;
    if (!validDate(year, month, day)) {
        if (parser) |p| return p.fail(.syntax, line, "日期 {s} 不合法", .{text});
        return error.Syntax;
    }
    return .{ .date = .{ .year = year, .month = month, .day = day } };
}

fn formatDate(allocator: std.mem.Allocator, date: Date) ![]const u8 {
    return std.fmt.allocPrint(allocator, "{d:0>4}-{d:0>2}-{d:0>2}", .{ @as(u32, @intCast(date.year)), date.month, date.day });
}

fn mergeSources(node: Node, line: usize, parser: *Parser) ParseError![]const *Mapping {
    switch (node.value) {
        .mapping => |mapping| {
            const sources = try parser.allocator.alloc(*Mapping, 1);
            sources[0] = mapping;
            return sources;
        },
        .sequence => |sequence| {
            var sources = std.ArrayList(*Mapping).empty;
            for (sequence.items) |item| {
                switch (item.value.value) {
                    .mapping => |mapping| try sources.append(parser.allocator, mapping),
                    else => return parser.fail(.syntax, line, "合并键的值必须是映射或映射序列", .{}),
                }
            }
            return sources.toOwnedSlice(parser.allocator);
        },
        else => return parser.fail(.syntax, line, "合并键的值必须是映射或映射序列", .{}),
    }
}

fn scalarFromText(allocator: std.mem.Allocator, text: []const u8, line: usize, parser: *Parser, tag: ?[]const u8) !Value {
    const trimmed = trimSpace(text);
    const quoted = trimmed.len > 0 and (trimmed[0] == '\'' or trimmed[0] == '"');
    const raw = if (trimmed.len > 0 and trimmed[0] == '\'')
        try unquoteSingle(trimmed, line, parser)
    else if (trimmed.len > 0 and trimmed[0] == '"')
        try unquoteDouble(trimmed, line, parser)
    else
        trimmed;
    if (tag) |value| return coerceText(allocator, value, raw, line, parser);
    if (quoted) return .{ .string = raw };
    return resolvePlain(allocator, raw, line, parser);
}

fn fold(allocator: std.mem.Allocator, lines: []const []const u8) ![]const u8 {
    var out = std.ArrayList(u8).empty;
    var previous: []const u8 = "";
    for (lines) |line| {
        if (line.len == 0) {
            try out.append(allocator, '\n');
        } else if (previous.len == 0) {
            try out.appendSlice(allocator, line);
        } else {
            try out.append(allocator, ' ');
            try out.appendSlice(allocator, line);
        }
        previous = line;
    }
    return out.toOwnedSlice(allocator);
}

fn chompValue(allocator: std.mem.Allocator, text: []const u8, chomp: u8) ![]const u8 {
    return switch (chomp) {
        '-' => std.mem.trimEnd(u8, text, "\n"),
        '+' => try std.fmt.allocPrint(allocator, "{s}\n", .{text}),
        else => blk: {
            const body = std.mem.trimEnd(u8, text, "\n");
            break :blk try std.fmt.allocPrint(allocator, "{s}\n", .{body});
        },
    };
}

const FirstEntry = struct { raw_key: []const u8, rest: []const u8, index: usize, trailing: []const u8 };
const FirstItem = struct { text: []const u8, index: usize, trailing: []const u8 };

const Parser = struct {
    allocator: std.mem.Allocator,
    lines: []const []const u8,
    pos: usize = 0,
    diag: ?Diagnostic = null,
    source: []const u8,
    anchors: std.StringHashMap(Node),

    fn init(allocator: std.mem.Allocator, source: []const u8) !Parser {
        return initLines(allocator, try splitLines(allocator, source), source);
    }

    fn initLines(allocator: std.mem.Allocator, lines: []const []const u8, source: []const u8) !Parser {
        return .{
            .allocator = allocator,
            .lines = lines,
            .source = source,
            .anchors = std.StringHashMap(Node).init(allocator),
        };
    }

    fn fail(self: *Parser, kind: Kind, line: usize, comptime fmt: []const u8, args: anytype) ParseError {
        self.diag = .{ .kind = kind, .line = line, .message = try std.fmt.allocPrint(self.allocator, fmt, args) };
        return if (kind == .syntax) error.Syntax else error.Unsupported;
    }

    fn parse(self: *Parser) ParseError!Document {
        const first = self.peekContent() orelse
            return .{ .source = self.source, .root = null, .head = try self.takePending(self.lines.len), .tail = &.{} };
        const indent = try self.indentOf(self.lines[first], first + 1);
        const head = try self.takePending(first);
        const root = try self.parseNode(indent, first);
        var tail = std.ArrayList([]const u8).empty;
        while (self.pos < self.lines.len) {
            const line = self.lines[self.pos];
            if (isBlank(line)) {
                try tail.append(self.allocator, "");
            } else if (isComment(line)) {
                try tail.append(self.allocator, trimRight(trimLeft(line)));
            } else {
                return self.fail(.syntax, self.pos + 1, "文档内容之后还有多余的行", .{});
            }
            self.pos += 1;
        }
        return .{ .source = self.source, .root = root, .head = head, .tail = try tail.toOwnedSlice(self.allocator) };
    }

    fn indentOf(self: *Parser, text: []const u8, line: usize) ParseError!usize {
        var count: usize = 0;
        while (count < text.len and text[count] == ' ') count += 1;
        if (count < text.len and text[count] == '\t') {
            return self.fail(.syntax, line, "缩进不能用 Tab", .{});
        }
        return count;
    }

    fn peekContent(self: *Parser) ?usize {
        var index = self.pos;
        while (index < self.lines.len) : (index += 1) {
            if (!isBlank(self.lines[index]) and !isComment(self.lines[index])) return index;
        }
        return null;
    }

    fn takePending(self: *Parser, index: usize) ParseError![]const []const u8 {
        var pending = std.ArrayList([]const u8).empty;
        while (self.pos < index) {
            const line = self.lines[self.pos];
            try pending.append(self.allocator, if (isBlank(line)) "" else trimRight(trimLeft(line)));
            self.pos += 1;
        }
        return pending.toOwnedSlice(self.allocator);
    }

    fn resolveAlias(self: *Parser, text: []const u8, line: usize) ParseError!Node {
        const trimmed = trimSpace(text);
        if (trimmed.len < 2) return self.fail(.syntax, line, "别名之后还有内容", .{});
        const name = trimmed[1..];
        if (std.mem.indexOfAny(u8, name, " \t[]{},:") != null) {
            return self.fail(.syntax, line, "别名之后还有内容", .{});
        }
        return self.anchors.get(name) orelse self.fail(.syntax, line, "未知别名: {s}", .{name});
    }

    fn finish(self: *Parser, node: Node, anchor: ?[]const u8, tag: ?[]const u8, line: usize) ParseError!Node {
        if (tag) |value| {
            switch (node.value) {
                .mapping => if (!eql(value, "!!map")) return self.fail(.syntax, line, "标签 {s} 与节点形状不符", .{value}),
                .sequence => if (!eql(value, "!!seq")) return self.fail(.syntax, line, "标签 {s} 与节点形状不符", .{value}),
                else => if (eql(value, "!!map") or eql(value, "!!seq")) return self.fail(.syntax, line, "标签 {s} 不能用于标量", .{value}),
            }
        }
        if (anchor) |name| try self.anchors.put(name, node);
        return node;
    }

    fn parseNode(self: *Parser, indent: usize, index: usize) ParseError!Node {
        const text = trimSpace(self.lines[index]);
        const parts = splitComment(text);
        const content = parts.content;
        if (startsWith(content, "%")) return self.fail(.unsupported, index + 1, "指令未实现", .{});
        if (isExplicitKey(content)) return .{ .value = .{ .mapping = try self.parseMapping(indent, null) } };
        if (isSequenceLine(content)) return .{ .value = .{ .sequence = try self.parseSequence(indent, null) } };
        if (startsWith(content, "[") or startsWith(content, "{")) {
            const node = try self.parseFlowAt(content, index);
            switch (node.value) {
                .mapping => |m| m.trailing = parts.comment,
                .sequence => |s| s.trailing = parts.comment,
                else => {},
            }
            return node;
        }
        if (startsWith(content, "|") or startsWith(content, ">")) {
            var node = try self.parseBlockScalar(content, indent, index, null);
            node.trailing = parts.comment;
            return node;
        }
        if (splitKey(content) != null) return .{ .value = .{ .mapping = try self.parseMapping(indent, null) } };
        const properties = try readProperties(content, index + 1, self);
        if (properties.rest.len == 0) {
            self.pos = index + 1;
            var value: Node = .{ .value = .nil };
            if (self.peekContent()) |following| {
                const column = try self.indentOf(self.lines[following], following + 1);
                if (column > indent) value = try self.parseNode(column, following);
            }
            value = try self.finish(value, properties.anchor, properties.tag, index + 1);
            if (parts.comment.len > 0) value.trailing = parts.comment;
            return value;
        }
        if (startsWith(properties.rest, "*")) {
            if (properties.tag != null) return self.fail(.syntax, index + 1, "别名不能带标签", .{});
            self.pos = index + 1;
            return try self.finish(try self.resolveAlias(properties.rest, index + 1), properties.anchor, properties.tag, index + 1);
        }
        if (startsWith(properties.rest, "[") or startsWith(properties.rest, "{")) {
            const node = try self.parseFlowAt(properties.rest, index);
            return try self.finish(node, properties.anchor, properties.tag, index + 1);
        }
        if (startsWith(properties.rest, "|") or startsWith(properties.rest, ">")) {
            return try self.finish(try self.parseBlockScalar(properties.rest, indent, index, properties.tag), properties.anchor, properties.tag, index + 1);
        }
        if (isSequenceLine(properties.rest)) return self.fail(.unsupported, index + 1, "锚点 / 标签后的块集合请换行", .{});
        var node = try self.parsePlain(properties.rest, indent, index, properties.tag);
        node.trailing = parts.comment;
        return try self.finish(node, properties.anchor, properties.tag, index + 1);
    }

    fn rejectContinuation(self: *Parser, indent: usize, line: usize) ParseError!void {
        const following = self.peekContent() orelse return;
        if (try self.indentOf(self.lines[following], following + 1) > indent) {
            return self.fail(.syntax, line, "值之后出现更深缩进的行", .{});
        }
    }

    fn parseMapping(self: *Parser, indent: usize, first: ?FirstEntry) ParseError!*Mapping {
        const mapping = try self.allocator.create(Mapping);
        var entries = std.ArrayList(MappingEntry).empty;
        var explicit = std.StringHashMap(void).init(self.allocator);
        defer explicit.deinit();
        var merged = std.StringHashMap(usize).init(self.allocator);
        defer merged.deinit();
        if (first) |entry| {
            try self.addEntry(&entries, entry.raw_key, entry.rest, indent, entry.index, entry.trailing, &.{}, &explicit, &merged);
        }
        while (self.peekContent()) |index| {
            const line = self.lines[index];
            const column = try self.indentOf(line, index + 1);
            if (column < indent) break;
            if (column > indent) return self.fail(.syntax, index + 1, "缩进不一致", .{});
            const text = trimSpace(line);
            if (isSequenceLine(text)) return self.fail(.syntax, index + 1, "此处应为映射键, 却读到序列项", .{});
            const parts = splitComment(text);
            if (isExplicitKey(parts.content)) {
                const head = try self.takePending(index);
                try self.addExplicit(&entries, parts.content, indent, index, parts.comment, head, &explicit, &merged);
                continue;
            }
            const key_split = splitKey(parts.content) orelse return self.fail(.syntax, index + 1, "此处应为映射键", .{});
            const head = try self.takePending(index);
            try self.addEntry(&entries, key_split.key, key_split.rest, indent, index, parts.comment, head, &explicit, &merged);
        }
        mapping.* = .{ .entries = try entries.toOwnedSlice(self.allocator) };
        return mapping;
    }

    fn addExplicit(self: *Parser, entries: *std.ArrayList(MappingEntry), content: []const u8, indent: usize, index: usize, trailing: []const u8, head: []const []const u8, explicit: *std.StringHashMap(void), merged: *std.StringHashMap(usize)) ParseError!void {
        const rest = trimSpace(content[1..]);
        if (rest.len == 0 or rest[0] == '[' or rest[0] == '{') return self.fail(.unsupported, index + 1, "非标量键未实现", .{});
        if (splitKey(rest) != null) return self.fail(.unsupported, index + 1, "复杂键的值请另起一行", .{});
        const key = try self.parseKey(rest, index + 1);
        self.pos = index + 1;
        const parsed = try self.parseExplicitValue(indent);
        try self.placeEntry(entries, .{ .key = key, .value = parsed.value, .head = head, .trailing = if (trailing.len > 0) trailing else parsed.comment }, explicit, merged, index + 1);
    }

    fn parseExplicitValue(self: *Parser, indent: usize) ParseError!ExplicitValue {
        const following = self.peekContent() orelse return .{ .value = .{ .value = .nil }, .comment = "" };
        const line = self.lines[following];
        const column = try self.indentOf(line, following + 1);
        if (column != indent) return .{ .value = .{ .value = .nil }, .comment = "" };
        const parts = splitComment(trimSpace(line));
        if (!isValueIndicator(parts.content)) return .{ .value = .{ .value = .nil }, .comment = "" };
        self.pos = following + 1;
        const value = try self.parseValue(trimSpace(parts.content[1..]), indent, following);
        return .{ .value = value, .comment = parts.comment };
    }

    fn addEntry(self: *Parser, entries: *std.ArrayList(MappingEntry), raw_key: []const u8, rest: []const u8, indent: usize, index: usize, trailing: []const u8, head: []const []const u8, explicit: *std.StringHashMap(void), merged: *std.StringHashMap(usize)) ParseError!void {
        if (eql(raw_key, "<<")) {
            self.pos = index + 1;
            const value = try self.parseValue(rest, indent, index);
            try self.mergeInto(entries, try mergeSources(value, index + 1, self), explicit, merged);
            return;
        }
        var entry = try self.parseEntry(raw_key, rest, indent, index, trailing);
        entry.head = head;
        try self.placeEntry(entries, entry, explicit, merged, index + 1);
    }

    fn mergeInto(self: *Parser, entries: *std.ArrayList(MappingEntry), sources: []const *Mapping, explicit: *std.StringHashMap(void), merged: *std.StringHashMap(usize)) ParseError!void {
        for (sources) |source| {
            for (source.entries) |item| {
                if (explicit.contains(item.key) or merged.contains(item.key)) continue;
                try merged.put(item.key, entries.items.len);
                try entries.append(self.allocator, .{ .key = item.key, .value = item.value });
            }
        }
    }

    fn placeEntry(self: *Parser, entries: *std.ArrayList(MappingEntry), entry: MappingEntry, explicit: *std.StringHashMap(void), merged: *std.StringHashMap(usize), line: usize) ParseError!void {
        if (explicit.contains(entry.key)) return self.fail(.syntax, line, "键重复: {s}", .{entry.key});
        try explicit.put(entry.key, {});
        if (merged.get(entry.key)) |position| {
            entries.items[position] = entry;
            return;
        }
        try entries.append(self.allocator, entry);
    }

    fn parseEntry(self: *Parser, raw_key: []const u8, rest: []const u8, indent: usize, index: usize, trailing: []const u8) ParseError!MappingEntry {
        const key = try self.parseKey(raw_key, index + 1);
        self.pos = index + 1;
        const value = try self.parseValue(rest, indent, index);
        return .{ .key = key, .value = value, .trailing = trailing };
    }

    fn parseKey(self: *Parser, text: []const u8, line: usize) ParseError![]const u8 {
        if (text.len == 0) return self.fail(.syntax, line, "键不能为空", .{});
        if (text[0] == '\'') return unquoteSingle(text, line, self);
        if (text[0] == '"') return unquoteDouble(text, line, self);
        if (startsWith(text, "*")) {
            const node = try self.resolveAlias(text, line);
            const key = try keyText(self.allocator, node.value);
            switch (node.value) {
                .mapping, .sequence => return self.fail(.unsupported, line, "非标量键未实现", .{}),
                else => {},
            }
            return key;
        }
        const properties = try readProperties(text, line, self);
        if (properties.rest.len == 0) return self.fail(.syntax, line, "键不能为空", .{});
        if (startsWith(properties.rest, "[") or startsWith(properties.rest, "{")) {
            return self.fail(.unsupported, line, "非标量键未实现", .{});
        }
        if (properties.anchor == null and properties.tag == null) return properties.rest;
        const value = try scalarFromText(self.allocator, properties.rest, line, self, properties.tag);
        if (properties.anchor) |anchor| try self.anchors.put(anchor, .{ .value = value });
        return keyText(self.allocator, value);
    }

    fn parseValue(self: *Parser, rest: []const u8, indent: usize, index: usize) ParseError!Node {
        const line = index + 1;
        const properties = try readProperties(rest, line, self);
        if (properties.rest.len == 0) {
            if (self.peekContent()) |following| {
                const column = try self.indentOf(self.lines[following], following + 1);
                if (column > indent) return try self.finish(try self.parseNode(column, following), properties.anchor, properties.tag, line);
                if (column == indent and isSequenceLine(trimSpace(self.lines[following]))) {
                    return try self.finish(.{ .value = .{ .sequence = try self.parseSequence(indent, null) } }, properties.anchor, properties.tag, line);
                }
            }
            return try self.finish(.{ .value = .nil }, properties.anchor, properties.tag, line);
        }
        if (startsWith(properties.rest, "*")) {
            if (properties.tag != null) return self.fail(.syntax, line, "别名不能带标签", .{});
            return try self.finish(try self.resolveAlias(properties.rest, line), properties.anchor, properties.tag, line);
        }
        if (startsWith(properties.rest, "|") or startsWith(properties.rest, ">")) {
            return try self.finish(try self.parseBlockScalar(properties.rest, indent, index, properties.tag), properties.anchor, properties.tag, line);
        }
        if (startsWith(properties.rest, "[") or startsWith(properties.rest, "{")) {
            const node = try self.parseFlowAt(properties.rest, index);
            try self.rejectContinuation(indent, line);
            return try self.finish(node, properties.anchor, properties.tag, line);
        }
        if ((properties.anchor != null or properties.tag != null) and (isSequenceLine(properties.rest) or splitKey(properties.rest) != null)) {
            return self.fail(.unsupported, line, "锚点 / 标签后的块集合请换行", .{});
        }
        return try self.finish(try self.parsePlain(properties.rest, indent, index, properties.tag), properties.anchor, properties.tag, line);
    }

    fn parsePlain(self: *Parser, text: []const u8, parent: usize, index: usize, tag: ?[]const u8) ParseError!Node {
        if (text.len > 0 and (text[0] == '\'' or text[0] == '"')) {
            self.pos = index + 1;
            return .{ .value = try scalarFromText(self.allocator, text, index + 1, self, tag) };
        }
        var pieces = std.ArrayList([]const u8).empty;
        try pieces.append(self.allocator, text);
        var cursor = index + 1;
        while (cursor < self.lines.len) {
            const line = self.lines[cursor];
            if (isComment(line)) break;
            if (isBlank(line)) {
                var look = cursor;
                while (look < self.lines.len and isBlank(self.lines[look])) look += 1;
                if (look >= self.lines.len or isComment(self.lines[look])) break;
                if (try self.indentOf(self.lines[look], look + 1) <= parent) break;
                var filled = cursor;
                while (filled < look) : (filled += 1) try pieces.append(self.allocator, "");
                cursor = look;
                continue;
            }
            if (try self.indentOf(line, cursor + 1) <= parent) break;
            const content = splitComment(trimSpace(line)).content;
            if (splitKey(content) != null) return self.fail(.syntax, cursor + 1, "标量续行不能含 `: `", .{});
            if (isSequenceLine(content)) return self.fail(.syntax, cursor + 1, "标量续行不能以 `- ` 开头", .{});
            try pieces.append(self.allocator, trimSpace(content));
            cursor += 1;
        }
        if (pieces.items.len == 1) {
            self.pos = index + 1;
            return .{ .value = try scalarFromText(self.allocator, text, index + 1, self, tag) };
        }
        self.pos = cursor;
        const folded = try fold(self.allocator, pieces.items);
        const trimmed = std.mem.trimEnd(u8, folded, "\n");
        if (tag) |value| return .{ .value = try coerceText(self.allocator, value, trimmed, index + 1, self) };
        return .{ .value = .{ .string = trimmed } };
    }

    fn parseSequence(self: *Parser, indent: usize, first: ?FirstItem) ParseError!*Sequence {
        const sequence = try self.allocator.create(Sequence);
        var items = std.ArrayList(SequenceItem).empty;
        if (first) |entry| {
            try items.append(self.allocator, try self.parseItem(entry.text, indent, entry.index, entry.trailing, null));
        }
        while (self.peekContent()) |index| {
            const line = self.lines[index];
            const column = try self.indentOf(line, index + 1);
            if (column < indent) break;
            if (column > indent) return self.fail(.syntax, index + 1, "缩进不一致", .{});
            const text = trimSpace(line);
            if (!isSequenceLine(text)) break;
            const head = try self.takePending(index);
            const body = text[1..];
            const child = indent + 1 + body.len - trimLeft(body).len;
            var item = try self.parseItem(trimLeft(body), indent, index, "", child);
            item.head = head;
            try items.append(self.allocator, item);
        }
        sequence.* = .{ .items = try items.toOwnedSlice(self.allocator) };
        return sequence;
    }

    fn parseItem(self: *Parser, text: []const u8, indent: usize, index: usize, trailing: []const u8, child_hint: ?usize) ParseError!SequenceItem {
        const child = child_hint orelse indent + 2;
        const parts = splitComment(text);
        const comment = if (trailing.len > 0) trailing else parts.comment;
        const line = index + 1;
        const properties = try readProperties(parts.content, line, self);
        if (properties.rest.len == 0) {
            self.pos = index + 1;
            var value: Node = .{ .value = .nil };
            if (self.peekContent()) |following| {
                const column = try self.indentOf(self.lines[following], following + 1);
                if (column > indent) value = try self.parseNode(column, following);
            }
            return .{ .value = try self.finish(value, properties.anchor, properties.tag, line), .trailing = comment };
        }
        if (startsWith(properties.rest, "*")) {
            if (properties.tag != null) return self.fail(.syntax, line, "别名不能带标签", .{});
            self.pos = index + 1;
            return .{ .value = try self.finish(try self.resolveAlias(properties.rest, line), properties.anchor, properties.tag, line), .trailing = comment };
        }
        if (isExplicitKey(properties.rest)) return self.fail(.unsupported, line, "序列项里的复杂键请换行", .{});
        if (isSequenceLine(properties.rest)) {
            self.pos = index;
            return .{ .value = try self.finish(.{ .value = .{ .sequence = try self.parseSequence(child, .{ .text = trimLeft(properties.rest[1..]), .index = index, .trailing = comment }) } }, properties.anchor, properties.tag, line) };
        }
        if (splitKey(properties.rest)) |key_split| {
            self.pos = index;
            return .{ .value = try self.finish(.{ .value = .{ .mapping = try self.parseMapping(child, .{ .raw_key = key_split.key, .rest = key_split.rest, .index = index, .trailing = comment }) } }, properties.anchor, properties.tag, line) };
        }
        if (startsWith(properties.rest, "|") or startsWith(properties.rest, ">")) {
            return .{ .value = try self.finish(try self.parseBlockScalar(properties.rest, indent, index, properties.tag), properties.anchor, properties.tag, line), .trailing = comment };
        }
        if (startsWith(properties.rest, "[") or startsWith(properties.rest, "{")) {
            const node = try self.parseFlowAt(properties.rest, index);
            try self.rejectContinuation(indent, line);
            return .{ .value = try self.finish(node, properties.anchor, properties.tag, line), .trailing = comment };
        }
        return .{ .value = try self.finish(try self.parsePlain(properties.rest, indent, index, properties.tag), properties.anchor, properties.tag, line), .trailing = comment };
    }

    fn parseFlowAt(self: *Parser, text: []const u8, index: usize) ParseError!Node {
        var chunk = std.ArrayList(u8).empty;
        try chunk.appendSlice(self.allocator, text);
        var cursor = index;
        while (!flowBalanced(chunk.items)) {
            cursor += 1;
            if (cursor >= self.lines.len) return self.fail(.syntax, index + 1, "流式集合未闭合", .{});
            try chunk.append(self.allocator, ' ');
            try chunk.appendSlice(self.allocator, splitComment(trimSpace(self.lines[cursor])).content);
        }
        const owned = try chunk.toOwnedSlice(self.allocator);
        var parser = FlowParser{ .allocator = self.allocator, .parser = self, .text = owned, .line = index + 1 };
        const node = try parser.parse();
        if (parser.pos != owned.len) return self.fail(.syntax, index + 1, "流式集合之后还有多余内容", .{});
        self.pos = cursor + 1;
        return node;
    }

    fn parseBlockScalar(self: *Parser, header: []const u8, parent: usize, index: usize, tag: ?[]const u8) ParseError!Node {
        if (tag) |value| {
            if (!eql(value, "!!str")) return self.fail(.syntax, index + 1, "标签 {s} 不能用于块标量", .{value});
        }
        const style = header[0];
        const suffix = trimSpace(header[1..]);
        var chomp: u8 = 0;
        var explicit: usize = 0;
        for (suffix) |character| {
            if (character == '+' or character == '-') {
                if (chomp != 0) return self.fail(.syntax, index + 1, "块标量只能有一个截断指示符", .{});
                chomp = character;
            } else if (character >= '1' and character <= '9') {
                explicit = character - '0';
            } else {
                return self.fail(.syntax, index + 1, "块标量指示符不合法", .{});
            }
        }
        var cursor = index + 1;
        var collected = std.ArrayList([]const u8).empty;
        while (cursor < self.lines.len) {
            const line = self.lines[cursor];
            if (isBlank(line)) {
                try collected.append(self.allocator, "");
                cursor += 1;
                continue;
            }
            const column = line.len - trimLeft(line).len;
            if (column <= parent) break;
            try collected.append(self.allocator, line);
            cursor += 1;
        }
        if (chomp != '+') {
            var trimmed: usize = 0;
            while (collected.items.len > 0 and collected.items[collected.items.len - 1].len == 0) {
                _ = collected.pop();
                trimmed += 1;
            }
            cursor -= trimmed;
        }
        var has_content = false;
        for (collected.items) |line| {
            if (trimSpace(line).len > 0) {
                has_content = true;
                break;
            }
        }
        if (!has_content) {
            self.pos = index + 1;
            return .{ .value = .{ .string = "" } };
        }
        var content_indent: usize = if (explicit > 0) parent + explicit else std.math.maxInt(usize);
        if (explicit == 0) {
            for (collected.items) |line| {
                if (trimSpace(line).len == 0) continue;
                content_indent = @min(content_indent, line.len - trimLeft(line).len);
            }
        }
        var body = std.ArrayList([]const u8).empty;
        for (collected.items) |line| {
            if (line.len == 0) {
                try body.append(self.allocator, "");
            } else {
                try body.append(self.allocator, line[@min(content_indent, line.len)..]);
            }
        }
        const text = if (style == '>') try fold(self.allocator, body.items) else try std.mem.join(self.allocator, "\n", body.items);
        self.pos = cursor;
        return .{ .value = .{ .string = try chompValue(self.allocator, text, chomp) } };
    }
};

const FlowParser = struct {
    allocator: std.mem.Allocator,
    parser: *Parser,
    text: []const u8,
    line: usize,
    pos: usize = 0,

    fn parse(self: *FlowParser) ParseError!Node {
        return self.value(false);
    }

    fn skip(self: *FlowParser) void {
        while (self.pos < self.text.len and (self.text[self.pos] == ' ' or self.text[self.pos] == '\t')) self.pos += 1;
    }

    fn value(self: *FlowParser, key: bool) ParseError!Node {
        self.skip();
        const remaining = self.text[self.pos..];
        const properties = try readProperties(remaining, self.line, self.parser);
        self.pos += remaining.len - properties.rest.len;
        self.skip();
        if (self.pos >= self.text.len) return self.parser.fail(.syntax, self.line, "流式集合意外结束", .{});
        const character = self.text[self.pos];
        if ((character == ',' or character == ']' or character == '}' or (key and character == ':')) and
            (properties.anchor != null or properties.tag != null))
        {
            const node: Node = .{ .value = .nil };
            if (properties.anchor) |anchor| try self.parser.anchors.put(anchor, node);
            return node;
        }
        if (character == '*') {
            const start = self.pos + 1;
            const end = std.mem.indexOfAny(u8, self.text[start..], " ,]}:\t") orelse (self.text.len - start);
            const name = self.text[start .. start + end];
            if (name.len == 0) return self.parser.fail(.syntax, self.line, "别名之后还有内容", .{});
            if (properties.tag != null) return self.parser.fail(.syntax, self.line, "别名不能带标签", .{});
            const node = self.parser.anchors.get(name) orelse return self.parser.fail(.syntax, self.line, "未知别名: {s}", .{name});
            if (properties.anchor) |anchor| try self.parser.anchors.put(anchor, node);
            self.pos = start + end;
            return node;
        }
        if (character == '[') {
            const node = try self.parser.finish(.{ .value = .{ .sequence = try self.sequence() } }, properties.anchor, properties.tag, self.line);
            return node;
        }
        if (character == '{') {
            return try self.parser.finish(.{ .value = .{ .mapping = try self.mapping() } }, properties.anchor, properties.tag, self.line);
        }
        if (character == '\'' or character == '"') {
            const start = self.pos;
            self.pos += 1;
            while (self.pos < self.text.len) {
                const current = self.text[self.pos];
                if (character == '\'' and current == '\'') {
                    if (self.pos + 1 < self.text.len and self.text[self.pos + 1] == '\'') {
                        self.pos += 2;
                        continue;
                    }
                    self.pos += 1;
                    break;
                }
                if (character == '"' and current == '\\') {
                    self.pos += 2;
                    continue;
                }
                if (character == '"' and current == '"') {
                    self.pos += 1;
                    break;
                }
                self.pos += 1;
            }
            const node: Node = .{ .value = try scalarFromText(self.allocator, self.text[start..self.pos], self.line, self.parser, properties.tag) };
            if (properties.anchor) |anchor| try self.parser.anchors.put(anchor, node);
            return node;
        }
        const start = self.pos;
        while (self.pos < self.text.len) {
            const current = self.text[self.pos];
            if (current == ',' or current == ']' or current == '}' or (key and current == ':')) break;
            self.pos += 1;
        }
        const raw = trimSpace(self.text[start..self.pos]);
        if (raw.len == 0) return self.parser.fail(.syntax, self.line, "流式集合里的标量为空", .{});
        const node: Node = .{ .value = try scalarFromText(self.allocator, raw, self.line, self.parser, properties.tag) };
        if (properties.anchor) |anchor| try self.parser.anchors.put(anchor, node);
        return node;
    }

    fn sequence(self: *FlowParser) ParseError!*Sequence {
        self.pos += 1;
        const result = try self.allocator.create(Sequence);
        var items = std.ArrayList(SequenceItem).empty;
        while (true) {
            self.skip();
            if (self.pos >= self.text.len) return self.parser.fail(.syntax, self.line, "流式序列未闭合", .{});
            if (self.text[self.pos] == ']') {
                self.pos += 1;
                result.* = .{ .items = try items.toOwnedSlice(self.allocator) };
                return result;
            }
            try items.append(self.allocator, .{ .value = try self.value(false) });
            self.skip();
            if (self.pos < self.text.len and self.text[self.pos] == ',') {
                self.pos += 1;
                self.skip();
                if (self.pos < self.text.len and self.text[self.pos] == ']') {
                    self.pos += 1;
                    result.* = .{ .items = try items.toOwnedSlice(self.allocator) };
                    return result;
                }
            } else if (self.pos < self.text.len and self.text[self.pos] == ']') {
                self.pos += 1;
                result.* = .{ .items = try items.toOwnedSlice(self.allocator) };
                return result;
            } else {
                return self.parser.fail(.syntax, self.line, "流式序列缺 `,` 或 `]`", .{});
            }
        }
    }

    fn mapping(self: *FlowParser) ParseError!*Mapping {
        self.pos += 1;
        const result = try self.allocator.create(Mapping);
        var entries = std.ArrayList(MappingEntry).empty;
        var explicit = std.StringHashMap(void).init(self.allocator);
        defer explicit.deinit();
        var merged = std.StringHashMap(usize).init(self.allocator);
        defer merged.deinit();
        while (true) {
            self.skip();
            if (self.pos >= self.text.len) return self.parser.fail(.syntax, self.line, "流式映射未闭合", .{});
            if (self.text[self.pos] == '}') {
                self.pos += 1;
                result.* = .{ .entries = try entries.toOwnedSlice(self.allocator) };
                return result;
            }
            const quoted = self.text[self.pos] == '\'' or self.text[self.pos] == '"';
            const key_node = try self.value(true);
            const key = switch (key_node.value) {
                .string => |text| text,
                .nil => "null",
                .integer => |number| try std.fmt.allocPrint(self.allocator, "{d}", .{number}),
                .boolean => |flag| if (flag) "true" else "false",
                .float => |number| try formatFloat(self.allocator, number),
                else => return self.parser.fail(.unsupported, self.line, "非标量键未实现", .{}),
            };
            if (!quoted and isExplicitKey(key)) return self.parser.fail(.unsupported, self.line, "流式复杂键未实现", .{});
            self.skip();
            if (self.pos >= self.text.len or self.text[self.pos] != ':') return self.parser.fail(.syntax, self.line, "流式映射缺 `:`", .{});
            self.pos += 1;
            const item_value = try self.value(false);
            if (eql(key, "<<") and !quoted) {
                try self.parser.mergeInto(&entries, try mergeSources(item_value, self.line, self.parser), &explicit, &merged);
            } else {
                try self.parser.placeEntry(&entries, .{ .key = key, .value = item_value }, &explicit, &merged, self.line);
            }
            self.skip();
            if (self.pos < self.text.len and self.text[self.pos] == ',') {
                self.pos += 1;
                self.skip();
                if (self.pos < self.text.len and self.text[self.pos] == '}') {
                    self.pos += 1;
                    result.* = .{ .entries = try entries.toOwnedSlice(self.allocator) };
                    return result;
                }
            } else if (self.pos < self.text.len and self.text[self.pos] == '}') {
                self.pos += 1;
                result.* = .{ .entries = try entries.toOwnedSlice(self.allocator) };
                return result;
            } else {
                return self.parser.fail(.syntax, self.line, "流式映射缺 `,` 或 `}}`", .{});
            }
        }
    }
};

fn spaces(allocator: std.mem.Allocator, count: usize) ![]const u8 {
    const out = try allocator.alloc(u8, count);
    @memset(out, ' ');
    return out;
}

fn trailingText(allocator: std.mem.Allocator, comment: []const u8) ![]const u8 {
    if (comment.len == 0) return "";
    return std.fmt.allocPrint(allocator, "  {s}", .{comment});
}

fn blockScalarText(value: Value) ?[]const u8 {
    return switch (value) {
        .string => |text| blk: {
            if (!std.mem.containsAtLeast(u8, text, 1, "\n")) break :blk null;
            if (std.mem.endsWith(u8, text, "\n\n")) break :blk null;
            if (std.mem.trim(u8, text, "\n").len == 0) break :blk null;
            for (text) |character| {
                if (character != '\n' and character != '\t' and character < ' ') break :blk null;
            }
            break :blk text;
        },
        else => null,
    };
}

fn emitComments(allocator: std.mem.Allocator, comments: []const []const u8, indent: usize, lines: *std.ArrayList([]const u8)) !void {
    const prefix = try spaces(allocator, indent);
    for (comments) |comment| {
        if (comment.len == 0) {
            try lines.append(allocator, "");
        } else {
            try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}", .{ prefix, comment }));
        }
    }
}

fn emitBlockScalar(allocator: std.mem.Allocator, value: []const u8, prefix: []const u8, suffix: []const u8, lines: *std.ArrayList([]const u8), content_indent: usize) !void {
    const body = std.mem.trimEnd(u8, value, "\n");
    const clip = value.len - body.len == 1;
    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}{s}", .{ prefix, if (clip) "|" else "|-", suffix }));
    const content_prefix = try spaces(allocator, content_indent);
    var iterator = std.mem.splitScalar(u8, body, '\n');
    while (iterator.next()) |part| {
        if (part.len == 0) {
            try lines.append(allocator, "");
        } else {
            try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}", .{ content_prefix, part }));
        }
    }
}

fn formatFloat(allocator: std.mem.Allocator, value: f64) ![]const u8 {
    if (std.math.isNan(value)) return ".nan";
    if (std.math.isInf(value)) return if (value < 0) "-.inf" else ".inf";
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
        var zeros: i32 = @as(i32, @intCast(digits.items.len));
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

fn formatString(allocator: std.mem.Allocator, text: []const u8, key: bool) ![]const u8 {
    if (try plainSafe(allocator, text, key)) return text;
    var out = std.ArrayList(u8).empty;
    try out.append(allocator, '"');
    for (text) |character| {
        switch (character) {
            '\\' => try out.appendSlice(allocator, "\\\\"),
            '"' => try out.appendSlice(allocator, "\\\""),
            0 => try out.appendSlice(allocator, "\\0"),
            0x07 => try out.appendSlice(allocator, "\\a"),
            0x08 => try out.appendSlice(allocator, "\\b"),
            '\t' => try out.appendSlice(allocator, "\\t"),
            '\n' => try out.appendSlice(allocator, "\\n"),
            0x0b => try out.appendSlice(allocator, "\\v"),
            0x0c => try out.appendSlice(allocator, "\\f"),
            '\r' => try out.appendSlice(allocator, "\\r"),
            0x1b => try out.appendSlice(allocator, "\\e"),
            else => {
                if (character < ' ') {
                    try out.appendSlice(allocator, try std.fmt.allocPrint(allocator, "\\u{x:0>4}", .{character}));
                } else {
                    try out.append(allocator, character);
                }
            },
        }
    }
    try out.append(allocator, '"');
    return out.toOwnedSlice(allocator);
}

fn plainSafe(allocator: std.mem.Allocator, text: []const u8, key: bool) !bool {
    if (text.len == 0 or !eql(text, trimSpace(text))) return false;
    for (text) |character| {
        if (character < ' ' or character == 0x7f) return false;
    }
    const resolved = resolvePlain(allocator, text, 0, null) catch return false;
    if (resolved != .string) return false;
    if (std.mem.indexOfScalar(u8, constants.inline_start, text[0]) != null) return false;
    if (std.mem.indexOfScalar(u8, constants.trailing_quotes, text[text.len - 1]) != null) return false;
    if (std.mem.indexOf(u8, text, ": ") != null or std.mem.indexOf(u8, text, " #") != null) return false;
    if (key and std.mem.indexOfScalar(u8, text, ':') != null) return false;
    return true;
}

fn inlineScalar(allocator: std.mem.Allocator, value: Value) ![]const u8 {
    return switch (value) {
        .nil => "null",
        .boolean => |flag| if (flag) "true" else "false",
        .integer => |number| try std.fmt.allocPrint(allocator, "{d}", .{number}),
        .float => |number| try formatFloat(allocator, number),
        .date => |date| try formatDate(allocator, date),
        .string => |text| try formatString(allocator, text, false),
        .mapping, .sequence => "{}",
    };
}

fn emitMapping(allocator: std.mem.Allocator, mapping: Mapping, indent: usize, lines: *std.ArrayList([]const u8), first_prefix: []const u8, head_indent: usize, first_trailing: []const u8) std.mem.Allocator.Error!void {
    const indent_text = try spaces(allocator, indent);
    for (mapping.entries, 0..) |entry, position| {
        const compact = position == 0 and first_prefix.len > 0;
        const base = if (compact) first_prefix else indent_text;
        try emitComments(allocator, entry.head, if (compact) head_indent else indent, lines);
        const key = try formatString(allocator, entry.key, true);
        const comment = if (entry.trailing.len > 0) entry.trailing else if (position == 0) first_trailing else "";
        const suffix = try trailingText(allocator, comment);
        switch (entry.value.value) {
            .string => |text| {
                if (blockScalarText(entry.value.value)) |block| {
                    try emitBlockScalar(allocator, block, try std.fmt.allocPrint(allocator, "{s}{s}: ", .{ base, key }), suffix, lines, indent + 2);
                } else {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}: {s}{s}", .{ base, key, try inlineScalar(allocator, entry.value.value), suffix }));
                }
                _ = text;
            },
            .mapping => |value| {
                if (value.entries.len == 0) {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}: {{}}{s}", .{ base, key, suffix }));
                } else {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}:{s}", .{ base, key, suffix }));
                    try emitMapping(allocator, value.*, indent + 2, lines, "", 0, "");
                }
            },
            .sequence => |value| {
                if (value.items.len == 0) {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}: []{s}", .{ base, key, suffix }));
                } else {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}:{s}", .{ base, key, suffix }));
                    try emitSequence(allocator, value.*, indent + 2, lines, "");
                }
            },
            else => {
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}: {s}{s}", .{ base, key, try inlineScalar(allocator, entry.value.value), suffix }));
            },
        }
    }
}

fn emitSequence(allocator: std.mem.Allocator, sequence: Sequence, indent: usize, lines: *std.ArrayList([]const u8), first_trailing: []const u8) std.mem.Allocator.Error!void {
    const prefix = try spaces(allocator, indent);
    for (sequence.items, 0..) |item, position| {
        try emitComments(allocator, item.head, indent, lines);
        const comment = if (item.trailing.len > 0) item.trailing else if (position == 0) first_trailing else "";
        const suffix = try trailingText(allocator, comment);
        switch (item.value.value) {
            .mapping => |value| {
                if (value.entries.len > 0 and comment.len == 0) {
                    try emitMapping(allocator, value.*, indent + 2, lines, try std.fmt.allocPrint(allocator, "{s}- ", .{prefix}), indent, "");
                    continue;
                }
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}-{s}", .{ prefix, suffix }));
                if (value.entries.len == 0) {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{{}}", .{try spaces(allocator, indent + 2)}));
                } else {
                    try emitMapping(allocator, value.*, indent + 2, lines, "", 0, "");
                }
            },
            .sequence => |value| {
                if (value.items.len == 0) {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}- []{s}", .{ prefix, suffix }));
                } else {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}-{s}", .{ prefix, suffix }));
                    try emitSequence(allocator, value.*, indent + 2, lines, "");
                }
            },
            .string => |text| {
                if (blockScalarText(item.value.value)) |block| {
                    try emitBlockScalar(allocator, block, try std.fmt.allocPrint(allocator, "{s}- ", .{prefix}), suffix, lines, indent + 2);
                } else {
                    try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}- {s}{s}", .{ prefix, try inlineScalar(allocator, item.value.value), suffix }));
                }
                _ = text;
            },
            else => {
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}- {s}{s}", .{ prefix, try inlineScalar(allocator, item.value.value), suffix }));
            },
        }
    }
}

fn emitRoot(allocator: std.mem.Allocator, root: Node, lines: *std.ArrayList([]const u8)) std.mem.Allocator.Error!void {
    switch (root.value) {
        .mapping => |mapping| {
            if (mapping.entries.len == 0) {
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "{{}}{s}", .{try trailingText(allocator, mapping.trailing)}));
                return;
            }
            try emitMapping(allocator, mapping.*, 0, lines, "", 0, mapping.trailing);
        },
        .sequence => |sequence| {
            if (sequence.items.len == 0) {
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "[]{s}", .{try trailingText(allocator, sequence.trailing)}));
                return;
            }
            try emitSequence(allocator, sequence.*, 0, lines, sequence.trailing);
        },
        else => {
            if (blockScalarText(root.value)) |block| {
                try emitBlockScalar(allocator, block, "", try trailingText(allocator, root.trailing), lines, 2);
            } else {
                try lines.append(allocator, try std.fmt.allocPrint(allocator, "{s}{s}", .{ try inlineScalar(allocator, root.value), try trailingText(allocator, root.trailing) }));
            }
        },
    }
}
