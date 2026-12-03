// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! Go `flag` 包语义的命令行解析, 与 Python spec `mpr/flag/flag.py` 同口径。
//!
//! 解析规则: `-name` 与 `--name` 等价, 值写在 `=` 之后或紧跟下一个参数; 布尔 flag 省略取值即为真;
//! 遇到第一个非 flag 参数或 `--` 即停止解析, 其余原样留给调用方。
const std = @import("std");

/// 参数出错时的处理方式。
pub const ErrorHandling = enum {
    CONTINUE_ON_ERROR,
    EXIT_ON_ERROR,
    PANIC_ON_ERROR,
};

/// 解析失败。
pub const FlagError = error{
    ParseError,
    RangeError,
    HelpRequested,
};

/// 错误与 usage 的输出去向。
pub const Output = struct {
    context: ?*anyopaque = null,
    write_fn: *const fn (?*anyopaque, []const u8) void,

    /// 写出全部字节。
    pub fn writeAll(self: Output, bytes: []const u8) void {
        self.write_fn(self.context, bytes);
    }
};

/// 默认输出去向: 写到 stderr。
fn stderrWrite(_: ?*anyopaque, bytes: []const u8) void {
    std.debug.print("{s}", .{bytes});
}

/// string 取值的存储: 解析时会指向 arena 里新分配的字符串。
const StringStorage = struct {
    value: []const u8,
};

/// 自定义取值: 与 Go 的 `flag.Value` 对应, 由调用方提供 set / string。
pub const CustomValue = struct {
    context: ?*anyopaque = null,
    type_name: []const u8 = "value",
    is_bool: bool = false,
    zero_string: []const u8 = "",
    string_fn: *const fn (?*anyopaque) []const u8,
    set_fn: *const fn (?*anyopaque, []const u8) anyerror!void,
};

/// 取值: 内建类型直接指向存储; custom_value 走调用方 vtable; func_value 收回调。
pub const Value = union(enum) {
    bool_value: *bool,
    string_value: *StringStorage,
    int_value: *i64,
    float_value: *f64,
    func_value: *const fn ([]const u8) anyerror!void,
    custom_value: *CustomValue,
};

/// 注册到 FlagSet 的一项 flag。
pub const Flag = struct {
    name: []const u8,
    usage: []const u8,
    value: Value,
    default_value: []const u8,
};

/// 一组 flag 及其解析状态。
pub const FlagSet = struct {
    gpa: std.mem.Allocator,
    arena: std.heap.ArenaAllocator,
    name: []const u8,
    error_handling: ErrorHandling,
    output: Output,
    formal: std.StringHashMap(*Flag),
    actual: std.StringHashMap(*Flag),
    args: std.ArrayList([]const u8),
    position: usize,
    parsed: bool,

    /// 新建解析器; 所有内部字符串由解析器自己的 arena 管理。
    pub fn init(gpa: std.mem.Allocator, name: []const u8, error_handling: ErrorHandling) !*FlagSet {
        const self = try gpa.create(FlagSet);
        errdefer gpa.destroy(self);
        self.* = .{
            .gpa = gpa,
            .arena = std.heap.ArenaAllocator.init(gpa),
            .name = "",
            .error_handling = error_handling,
            .output = .{ .write_fn = stderrWrite },
            .formal = undefined,
            .actual = undefined,
            .args = .empty,
            .position = 0,
            .parsed = false,
        };
        const arena_allocator = self.arena.allocator();
        self.name = try arena_allocator.dupe(u8, name);
        self.formal = std.StringHashMap(*Flag).init(arena_allocator);
        self.actual = std.StringHashMap(*Flag).init(arena_allocator);
        return self;
    }

    /// 释放解析器与全部内部字符串。
    pub fn deinit(self: *FlagSet) void {
        self.arena.deinit();
        self.gpa.destroy(self);
    }

    /// 解析器名字。
    pub fn nameOf(self: *const FlagSet) []const u8 {
        return self.name;
    }

    /// 是否已经解析过。
    pub fn parsedFlag(self: *const FlagSet) bool {
        return self.parsed;
    }

    /// 已设置的 flag 个数。
    pub fn nflag(self: *const FlagSet) usize {
        return self.actual.count();
    }

    /// 还没被消耗的位置参数个数。
    pub fn narg(self: *const FlagSet) usize {
        return self.args.items.len - self.position;
    }

    /// 还没被消耗的位置参数。
    pub fn remaining(self: *const FlagSet) []const []const u8 {
        return self.args.items[self.position..];
    }

    /// 第 index 个未消耗的位置参数。
    pub fn arg(self: *const FlagSet, index: usize) []const u8 {
        return self.remaining()[index];
    }

    /// 换掉错误与 usage 的输出去向。
    pub fn setOutput(self: *FlagSet, output: Output) void {
        self.output = output;
    }

    /// 按名字查已注册的 flag。
    pub fn lookup(self: *const FlagSet, name: []const u8) ?*Flag {
        return self.formal.get(name);
    }

    /// 注册自定义取值; 重名时 panic。
    pub fn addValue(self: *FlagSet, name: []const u8, usage_text: []const u8, value: Value) !*Flag {
        if (self.formal.contains(name)) {
            std.debug.panic("flag redefined: {s}", .{name});
        }
        const flag = try self.allocator().create(Flag);
        flag.* = .{
            .name = try self.allocator().dupe(u8, name),
            .usage = try self.allocator().dupe(u8, usage_text),
            .value = value,
            .default_value = try self.valueString(value, true),
        };
        try self.formal.put(flag.name, flag);
        return flag;
    }

    /// 注册 bool flag, 返回取值的存储地址。
    pub fn boolFlag(self: *FlagSet, name: []const u8, default: bool, usage_text: []const u8) !*bool {
        const storage = try self.allocator().create(bool);
        storage.* = default;
        _ = try self.addValue(name, usage_text, .{ .bool_value = storage });
        return storage;
    }

    /// 注册 string flag, 返回取值的存储地址。
    pub fn stringFlag(self: *FlagSet, name: []const u8, default: []const u8, usage_text: []const u8) !*[]const u8 {
        const storage = try self.allocator().create(StringStorage);
        storage.* = .{ .value = try self.allocator().dupe(u8, default) };
        _ = try self.addValue(name, usage_text, .{ .string_value = storage });
        return &storage.value;
    }

    /// 注册 int flag, 返回取值的存储地址。
    pub fn intFlag(self: *FlagSet, name: []const u8, default: i64, usage_text: []const u8) !*i64 {
        const storage = try self.allocator().create(i64);
        storage.* = default;
        _ = try self.addValue(name, usage_text, .{ .int_value = storage });
        return storage;
    }

    /// 注册 float flag, 返回取值的存储地址。
    pub fn floatFlag(self: *FlagSet, name: []const u8, default: f64, usage_text: []const u8) !*f64 {
        const storage = try self.allocator().create(f64);
        storage.* = default;
        _ = try self.addValue(name, usage_text, .{ .float_value = storage });
        return storage;
    }

    /// 注册 func flag: 每次取值都交给回调。
    pub fn funcFlag(
        self: *FlagSet,
        name: []const u8,
        usage_text: []const u8,
        callback: *const fn ([]const u8) anyerror!void,
    ) !void {
        _ = try self.addValue(name, usage_text, .{ .func_value = callback });
    }

    /// 按名字设置取值, 不经过命令行参数。
    pub fn set(self: *FlagSet, name: []const u8, text: []const u8) !void {
        const flag = self.formal.get(name) orelse return error.ParseError;
        try self.setValue(flag.value, text);
        try self.actual.put(flag.name, flag);
    }

    /// 解析参数。
    pub fn parse(self: *FlagSet, arguments: []const []const u8) !void {
        self.parsed = true;
        self.position = 0;
        self.args.clearRetainingCapacity();
        for (arguments) |argument| {
            try self.args.append(self.allocator(), try self.allocator().dupe(u8, argument));
        }
        while (true) {
            const seen = self.parseOne() catch |err| {
                switch (self.error_handling) {
                    .CONTINUE_ON_ERROR => return err,
                    .EXIT_ON_ERROR => std.process.exit(if (err == error.HelpRequested) 0 else 2),
                    .PANIC_ON_ERROR => std.debug.panic("{s}", .{@errorName(err)}),
                }
            };
            if (!seen) {
                return;
            }
        }
    }

    /// 打印 `Usage of <name>:` 与全部 flag 的用法。
    pub fn usage(self: *FlagSet) !void {
        if (self.name.len == 0) {
            self.output.writeAll("Usage:\n");
        } else {
            self.output.writeAll(try std.fmt.allocPrint(self.allocator(), "Usage of {s}:\n", .{self.name}));
        }
        try self.printDefaults();
    }

    /// 注册自定义取值。
    pub fn varFlag(self: *FlagSet, name: []const u8, usage_text: []const u8, custom: *CustomValue) !*CustomValue {
        _ = try self.addValue(name, usage_text, .{ .custom_value = custom });
        return custom;
    }

    /// 遍历全部 flag, 按名字升序。
    pub fn visitAll(self: *FlagSet, context: ?*anyopaque, callback: *const fn (?*anyopaque, *const Flag) void) void {
        self.visitMap(&self.formal, context, callback);
    }

    /// 遍历已设置的 flag, 按名字升序。
    pub fn visit(self: *FlagSet, context: ?*anyopaque, callback: *const fn (?*anyopaque, *const Flag) void) void {
        self.visitMap(&self.actual, context, callback);
    }

    fn visitMap(self: *FlagSet, map: *std.StringHashMap(*Flag), context: ?*anyopaque, callback: *const fn (?*anyopaque, *const Flag) void) void {
        var names = std.ArrayList([]const u8).empty;
        var iterator = map.keyIterator();
        while (iterator.next()) |name| {
            names.append(self.allocator(), name.*) catch return;
        }
        std.mem.sort([]const u8, names.items, {}, struct {
            fn less(_: void, lhs: []const u8, rhs: []const u8) bool {
                return std.mem.lessThan(u8, lhs, rhs);
            }
        }.less);
        for (names.items) |name| {
            if (map.get(name)) |flag| callback(context, flag);
        }
    }

    /// 打印全部 flag 的用法。
    pub fn printDefaults(self: *FlagSet) !void {
        var names = std.ArrayList([]const u8).empty;
        var iterator = self.formal.keyIterator();
        while (iterator.next()) |name| {
            try names.append(self.allocator(), name.*);
        }
        std.mem.sort([]const u8, names.items, {}, struct {
            /// 名字升序, 供 printDefaults 排序。
            fn less(_: void, lhs: []const u8, rhs: []const u8) bool {
                return std.mem.lessThan(u8, lhs, rhs);
            }
        }.less);

        for (names.items) |name| {
            const flag = self.formal.get(name).?;
            var line = std.ArrayList(u8).empty;
            try line.appendSlice(self.allocator(), "  -");
            try line.appendSlice(self.allocator(), flag.name);
            const parts = try self.unquoteUsage(flag);
            if (parts.name.len != 0) {
                try line.append(self.allocator(), ' ');
                try line.appendSlice(self.allocator(), parts.name);
            }
            if (line.items.len <= 4) {
                try line.append(self.allocator(), '\t');
            } else {
                try line.appendSlice(self.allocator(), "\n    \t");
            }
            for (parts.usage) |ch| {
                if (ch == '\n') {
                    try line.appendSlice(self.allocator(), "\n    \t");
                } else {
                    try line.append(self.allocator(), ch);
                }
            }
            if (!std.mem.eql(u8, flag.default_value, zeroString(flag.value))) {
                if (quotesDefault(flag.value)) {
                    try line.appendSlice(self.allocator(), " (default \"");
                    for (flag.default_value) |ch| {
                        if (ch == '\\' or ch == '"') {
                            try line.append(self.allocator(), '\\');
                        }
                        try line.append(self.allocator(), ch);
                    }
                    try line.appendSlice(self.allocator(), "\")");
                } else {
                    try line.appendSlice(self.allocator(), " (default ");
                    try line.appendSlice(self.allocator(), flag.default_value);
                    try line.append(self.allocator(), ')');
                }
            }
            try line.append(self.allocator(), '\n');
            self.output.writeAll(line.items);
        }
    }

    /// 内部字符串统一走 arena。
    fn allocator(self: *FlagSet) std.mem.Allocator {
        return self.arena.allocator();
    }

    /// 打印错误与 usage。
    fn printError(self: *FlagSet, comptime format: []const u8, args: anytype) !void {
        const message = try std.fmt.allocPrint(self.allocator(), format, args);
        self.output.writeAll(message);
        self.output.writeAll("\n");
        try self.usage();
    }

    /// 解析一个选项; 返回 false 表示本词不是选项。
    fn parseOne(self: *FlagSet) !bool {
        if (self.position >= self.args.items.len) {
            return false;
        }
        const text = self.args.items[self.position];
        if (text.len < 2 or text[0] != '-') {
            return false;
        }

        var minuses: usize = 1;
        if (text[1] == '-') {
            minuses += 1;
            if (text.len == 2) {
                self.position += 1;
                return false;
            }
        }

        const name_part = text[minuses..];
        if (name_part.len == 0 or name_part[0] == '-' or name_part[0] == '=') {
            try self.printError("bad flag syntax: {s}", .{text});
            return error.ParseError;
        }
        self.position += 1;

        var name = name_part;
        var value: []const u8 = "";
        var has_value = false;
        if (std.mem.indexOfScalar(u8, name, '=')) |equals| {
            if (equals > 0) {
                value = name[equals + 1 ..];
                has_value = true;
                name = name[0..equals];
            }
        }

        const flag = self.formal.get(name) orelse {
            if (std.mem.eql(u8, name, "help") or std.mem.eql(u8, name, "h")) {
                try self.usage();
                return error.HelpRequested;
            }
            try self.printError("flag provided but not defined: -{s}", .{name});
            return error.ParseError;
        };

        if (isBoolValue(flag.value)) {
            if (has_value) {
                self.setValue(flag.value, value) catch |err| {
                    try self.printError("invalid boolean value \"{s}\" for -{s}: {s}", .{
                        value, name, describeError(err),
                    });
                    return error.ParseError;
                };
            } else {
                self.setValue(flag.value, "true") catch |err| {
                    try self.printError("invalid boolean flag {s}: {s}", .{ name, describeError(err) });
                    return error.ParseError;
                };
            }
        } else {
            if (!has_value and self.position < self.args.items.len) {
                value = self.args.items[self.position];
                self.position += 1;
                has_value = true;
            }
            if (!has_value) {
                try self.printError("flag needs an argument: -{s}", .{name});
                return error.ParseError;
            }
            self.setValue(flag.value, value) catch |err| {
                try self.printError("invalid value \"{s}\" for flag -{s}: {s}", .{
                    value, name, describeError(err),
                });
                return if (err == error.RangeError) error.RangeError else error.ParseError;
            };
        }

        try self.actual.put(flag.name, flag);
        return true;
    }

    /// 按取值类型写入文本; 类型不符回 ParseError。
    fn setValue(self: *FlagSet, value: Value, text: []const u8) !void {
        switch (value) {
            .bool_value => |storage| storage.* = try parseBool(text),
            .string_value => |storage| storage.value = try self.allocator().dupe(u8, text),
            .int_value => |storage| storage.* = try parseInt64(self.allocator(), text),
            .float_value => |storage| storage.* = try parseFloat64(text),
            .func_value => |callback| try callback(text),
            .custom_value => |custom| try custom.set_fn(custom.context, text),
        }
    }

    /// 取值的字符串形式; snapshot 为真时复制一份到 arena。
    fn valueString(self: *FlagSet, value: Value, snapshot: bool) ![]const u8 {
        return switch (value) {
            .bool_value => |storage| if (storage.*) "true" else "false",
            .string_value => |storage| if (snapshot) try self.allocator().dupe(u8, storage.value) else storage.value,
            .int_value => |storage| try std.fmt.allocPrint(self.allocator(), "{d}", .{storage.*}),
            .float_value => |storage| try formatFloat(self.allocator(), storage.*),
            .func_value => "",
            .custom_value => |custom| custom.string_fn(custom.context),
        };
    }

    /// 从用法里取出反引号包住的占位符; 没有就给类型名, 返回值是(占位符, 去掉反引号的用法)。
    fn unquoteUsage(self: *FlagSet, flag: *Flag) !struct { name: []const u8, usage: []const u8 } {
        const usage_text = flag.usage;
        if (std.mem.indexOfScalar(u8, usage_text, '`')) |start| {
            if (std.mem.indexOfScalar(u8, usage_text[start + 1 ..], '`')) |offset| {
                const end = start + 1 + offset;
                const name = usage_text[start + 1 .. end];
                const replaced = try std.fmt.allocPrint(self.allocator(), "{s}{s}{s}", .{
                    usage_text[0..start], name, usage_text[end + 1 ..],
                });
                return .{ .name = name, .usage = replaced };
            }
        }
        return .{ .name = typeName(flag.value), .usage = usage_text };
    }
};

/// 把内部错误码换成与 Go 一致的说明。
fn describeError(err: anyerror) []const u8 {
    return switch (err) {
        error.ParseError => "parse error",
        error.RangeError => "value out of range",
        else => @errorName(err),
    };
}

/// 各类型的零值表示, 用于判断要不要打印默认值。
fn zeroString(value: Value) []const u8 {
    return switch (value) {
        .bool_value => "false",
        .string_value => "",
        .int_value => "0",
        .float_value => "0",
        .func_value => "",
        .custom_value => |custom| custom.zero_string,
    };
}

/// 各类型在帮助里的占位符名; 空串表示不占位。
fn typeName(value: Value) []const u8 {
    return switch (value) {
        .bool_value => "",
        .string_value => "string",
        .int_value => "int",
        .float_value => "float",
        .func_value => "value",
        .custom_value => |custom| custom.type_name,
    };
}

/// 只有 string 的默认值加引号。
fn quotesDefault(value: Value) bool {
    return value == .string_value;
}

/// 是否布尔 flag (自定义值可声明 is_bool)。
fn isBoolValue(value: Value) bool {
    return switch (value) {
        .bool_value => true,
        .custom_value => |custom| custom.is_bool,
        else => false,
    };
}

/// 按 Go 的 strconv 口径解析布尔。
fn parseBool(text: []const u8) !bool {
    const truthy = [_][]const u8{ "1", "t", "T", "TRUE", "true", "True" };
    const falsy = [_][]const u8{ "0", "f", "F", "FALSE", "false", "False" };
    for (truthy) |value| {
        if (std.mem.eql(u8, text, value)) {
            return true;
        }
    }
    for (falsy) |value| {
        if (std.mem.eql(u8, text, value)) {
            return false;
        }
    }
    return error.ParseError;
}

/// 单个字符的进制值; 非数字字符给 null。
fn digitValue(ch: u8) ?u8 {
    if (ch >= '0' and ch <= '9') {
        return ch - '0';
    }
    if (ch >= 'a' and ch <= 'f') {
        return ch - 'a' + 10;
    }
    if (ch >= 'A' and ch <= 'F') {
        return ch - 'A' + 10;
    }
    return null;
}

/// 下划线只许夹在两个同进制数字之间。
fn validUnderscores(text: []const u8, base: u8) bool {
    for (text, 0..) |ch, index| {
        if (ch != '_') {
            continue;
        }
        if (index == 0 or index + 1 >= text.len) {
            return false;
        }
        const previous = digitValue(text[index - 1]) orelse return false;
        const next = digitValue(text[index + 1]) orelse return false;
        if (previous >= base or next >= base) {
            return false;
        }
    }
    return true;
}

/// 解析整数: 可选正负号、0x/0o/0b 前缀与下划线分隔, 越界回 RangeError。
fn parseInt64(allocator: std.mem.Allocator, text: []const u8) !i64 {
    var body = text;
    var negative = false;
    if (body.len > 0 and (body[0] == '+' or body[0] == '-')) {
        negative = body[0] == '-';
        body = body[1..];
    }
    if (body.len == 0) {
        return error.ParseError;
    }

    var base: u8 = 10;
    var prefixed = false;
    if (body.len > 1 and body[0] == '0') {
        switch (std.ascii.toLower(body[1])) {
            'x' => {
                base = 16;
                body = body[2..];
            },
            'b' => {
                base = 2;
                body = body[2..];
            },
            'o' => {
                base = 8;
                body = body[2..];
            },
            else => {
                base = 8;
                body = body[1..];
            },
        }
        prefixed = true;
    }
    if (prefixed and body.len > 0 and body[0] == '_') {
        body = body[1..];
    }
    if (body.len == 0) {
        return error.ParseError;
    }
    for (body) |ch| {
        if (ch == '_') {
            continue;
        }
        const digit = digitValue(ch) orelse return error.ParseError;
        if (digit >= base) {
            return error.ParseError;
        }
    }
    if (!validUnderscores(body, base)) {
        return error.ParseError;
    }

    var cleaned = std.ArrayList(u8).empty;
    for (body) |ch| {
        if (ch != '_') {
            try cleaned.append(allocator, ch);
        }
    }
    const magnitude = std.fmt.parseInt(u64, cleaned.items, base) catch |err| switch (err) {
        error.Overflow => return error.RangeError,
        else => return error.ParseError,
    };
    const limit: u64 = if (negative) (@as(u64, 1) << 63) else ((@as(u64, 1) << 63) - 1);
    if (magnitude > limit) {
        return error.RangeError;
    }
    if (negative) {
        if (magnitude == (@as(u64, 1) << 63)) {
            return std.math.minInt(i64);
        }
        return -@as(i64, @intCast(magnitude));
    }
    return @intCast(magnitude);
}

/// 解析浮点: 支持 nan/inf、十进制与带 p 指数的十六进制形式。
fn parseFloat64(text: []const u8) !f64 {
    if (text.len == 0 or !std.mem.eql(u8, std.mem.trim(u8, text, " \t\r\n"), text)) {
        return error.ParseError;
    }
    var body = text;
    var has_sign = false;
    var negative = false;
    if (body[0] == '+' or body[0] == '-') {
        has_sign = true;
        negative = body[0] == '-';
        body = body[1..];
    }
    if (std.ascii.eqlIgnoreCase(body, "nan")) {
        if (has_sign) {
            return error.ParseError;
        }
        return std.math.nan(f64);
    }
    if (std.ascii.eqlIgnoreCase(body, "inf") or std.ascii.eqlIgnoreCase(body, "infinity")) {
        return if (negative) -std.math.inf(f64) else std.math.inf(f64);
    }
    if (body.len >= 2 and body[0] == '0' and std.ascii.toLower(body[1]) == 'x') {
        if (std.mem.indexOfAny(u8, body, "pP") == null) {
            return error.ParseError;
        }
    }
    const value = std.fmt.parseFloat(f64, text) catch return error.ParseError;
    if (value == std.math.inf(f64) or value == -std.math.inf(f64)) {
        return error.RangeError;
    }
    return value;
}

/// 按 Python repr 口径输出浮点: 特殊值直写, 绝对值过大过小走科学计数。
pub fn formatFloat(allocator: std.mem.Allocator, value: f64) ![]const u8 {
    if (value != value) {
        return "NaN";
    }
    if (value == std.math.inf(f64)) {
        return "+Inf";
    }
    if (value == -std.math.inf(f64)) {
        return "-Inf";
    }
    const magnitude = @abs(value);
    if (magnitude != 0 and (magnitude < 1e-4 or magnitude >= 1e16)) {
        const raw = try std.fmt.allocPrint(allocator, "{e}", .{value});
        const position = std.mem.indexOfScalar(u8, raw, 'e') orelse return raw;
        const mantissa = raw[0..position];
        var exponent = raw[position + 1 ..];
        var sign: u8 = '+';
        if (exponent.len > 0 and (exponent[0] == '+' or exponent[0] == '-')) {
            sign = exponent[0];
            exponent = exponent[1..];
        }
        var out = std.ArrayList(u8).empty;
        try out.appendSlice(allocator, mantissa);
        try out.append(allocator, 'e');
        try out.append(allocator, sign);
        var padding: usize = if (exponent.len < 2) 2 - exponent.len else 0;
        while (padding > 0) : (padding -= 1) {
            try out.append(allocator, '0');
        }
        try out.appendSlice(allocator, exponent);
        allocator.free(raw);
        return out.toOwnedSlice(allocator);
    }
    return std.fmt.allocPrint(allocator, "{d}", .{value});
}
