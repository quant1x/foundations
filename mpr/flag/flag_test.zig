// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

const std = @import("std");
const cli = @import("flag.zig");

fn discardWrite(_: ?*anyopaque, _: []const u8) void {}

const Buffer = struct {
    bytes: std.ArrayList(u8) = .empty,

    fn write(context: ?*anyopaque, data: []const u8) void {
        const self: *Buffer = @ptrCast(@alignCast(context.?));
        self.bytes.appendSlice(std.testing.allocator, data) catch unreachable;
    }

    fn output(self: *Buffer) cli.Output {
        return .{ .context = self, .write_fn = write };
    }

    fn text(self: *Buffer) []const u8 {
        return self.bytes.items;
    }

    fn deinit(self: *Buffer) void {
        self.bytes.deinit(std.testing.allocator);
    }
};

test "basic forms" {
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    const verbose = try fs.boolFlag("v", false, "verbose");
    const count = try fs.intFlag("n", 0, "count");
    const name = try fs.stringFlag("s", "", "name");
    try fs.parse(&.{ "-v", "-n", "3", "--s=x" });
    try std.testing.expect(verbose.*);
    try std.testing.expectEqual(@as(i64, 3), count.*);
    try std.testing.expectEqualStrings("x", name.*);
    try std.testing.expect(fs.parsedFlag());
    try std.testing.expectEqual(@as(usize, 3), fs.nflag());
    try std.testing.expectEqual(@as(usize, 0), fs.narg());
}

test "repeated flag takes last" {
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    const count = try fs.intFlag("n", 0, "count");
    try fs.parse(&.{ "-n=-5", "--n=7" });
    try std.testing.expectEqual(@as(i64, 7), count.*);
    try std.testing.expectEqual(@as(usize, 1), fs.nflag());
}

test "bool forms" {
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    const verbose = try fs.boolFlag("v", false, "verbose");
    try fs.parse(&.{ "-v=false", "rest" });
    try std.testing.expect(!verbose.*);
    try std.testing.expectEqualStrings("rest", fs.arg(0));

    try fs.parse(&.{"--v=1"});
    try std.testing.expect(verbose.*);

    try fs.parse(&.{ "-v", "false" });
    try std.testing.expect(verbose.*);
    try std.testing.expectEqualStrings("false", fs.arg(0));
}

test "stop conditions" {
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    const verbose = try fs.boolFlag("v", false, "verbose");

    try fs.parse(&.{ "run", "-v" });
    try std.testing.expect(!verbose.*);
    try std.testing.expectEqualStrings("run", fs.arg(0));
    try std.testing.expectEqual(@as(usize, 2), fs.narg());

    try fs.parse(&.{ "-v", "--", "-v" });
    try std.testing.expect(verbose.*);
    try std.testing.expectEqual(@as(usize, 1), fs.narg());
    try std.testing.expectEqualStrings("-v", fs.arg(0));

    try fs.parse(&.{"--"});
    try std.testing.expectEqual(@as(usize, 0), fs.narg());

    try fs.parse(&.{"-"});
    try std.testing.expectEqualStrings("-", fs.arg(0));
}

test "errors" {
    var buffer = Buffer{};
    defer buffer.deinit();
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    fs.setOutput(buffer.output());
    _ = try fs.intFlag("n", 0, "count");

    try std.testing.expectError(error.ParseError, fs.parse(&.{"-n=abc"}));
    try std.testing.expectEqualStrings(
        "invalid value \"abc\" for flag -n: parse error\nUsage of demo:\n  -n int\n    \tcount\n",
        buffer.text(),
    );
}

test "unknown flag" {
    var buffer = Buffer{};
    defer buffer.deinit();
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    fs.setOutput(buffer.output());
    try std.testing.expectError(error.ParseError, fs.parse(&.{"-z"}));
    try std.testing.expect(std.mem.startsWith(
        u8,
        buffer.text(),
        "flag provided but not defined: -z\nUsage of demo:\n",
    ));
}

test "help" {
    var buffer = Buffer{};
    defer buffer.deinit();
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    fs.setOutput(buffer.output());
    _ = try fs.boolFlag("v", false, "verbose");
    try std.testing.expectError(error.HelpRequested, fs.parse(&.{"-h"}));
    try std.testing.expectEqualStrings("Usage of demo:\n  -v\tverbose\n", buffer.text());
}

test "integer forms" {
    const cases = [_]struct { text: []const u8, expected: i64 }{
        .{ .text = "10", .expected = 10 },
        .{ .text = "+10", .expected = 10 },
        .{ .text = "-10", .expected = -10 },
        .{ .text = "0x10", .expected = 16 },
        .{ .text = "0b101", .expected = 5 },
        .{ .text = "0o17", .expected = 15 },
        .{ .text = "017", .expected = 15 },
        .{ .text = "0", .expected = 0 },
        .{ .text = "0_7", .expected = 7 },
        .{ .text = "1_000", .expected = 1000 },
        .{ .text = "0x_10", .expected = 16 },
    };
    for (cases) |case| {
        const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
        defer fs.deinit();
        const count = try fs.intFlag("n", 0, "count");
        var buffer = std.ArrayList(u8).empty;
        defer buffer.deinit(std.testing.allocator);
        try buffer.appendSlice(std.testing.allocator, "-n=");
        try buffer.appendSlice(std.testing.allocator, case.text);
        try fs.parse(&.{buffer.items});
        try std.testing.expectEqual(case.expected, count.*);
    }
}

test "integer errors" {
    const invalid = [_][]const u8{ "", "abc", "08", "1_", "_1", "1__0", "0x" };
    for (invalid) |text| {
        const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
        defer fs.deinit();
        fs.setOutput(.{ .write_fn = discardWrite });
        _ = try fs.intFlag("n", 0, "count");
        var buffer = std.ArrayList(u8).empty;
        defer buffer.deinit(std.testing.allocator);
        try buffer.appendSlice(std.testing.allocator, "-n=");
        try buffer.appendSlice(std.testing.allocator, text);
        try std.testing.expectError(error.ParseError, fs.parse(&.{buffer.items}));
    }
}

test "float forms" {
    const cases = [_]struct { text: []const u8, expected: f64 }{
        .{ .text = "3.5", .expected = 3.5 },
        .{ .text = "1e3", .expected = 1000 },
        .{ .text = "-2.25", .expected = -2.25 },
        .{ .text = ".5", .expected = 0.5 },
        .{ .text = "5.", .expected = 5 },
        .{ .text = "1_0.5", .expected = 10.5 },
        .{ .text = "0x1p-2", .expected = 0.25 },
        .{ .text = "0x1.8p3", .expected = 12 },
        .{ .text = "Inf", .expected = std.math.inf(f64) },
        .{ .text = "-Infinity", .expected = -std.math.inf(f64) },
    };
    for (cases) |case| {
        const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
        defer fs.deinit();
        const rate = try fs.floatFlag("r", 0, "rate");
        var buffer = std.ArrayList(u8).empty;
        defer buffer.deinit(std.testing.allocator);
        try buffer.appendSlice(std.testing.allocator, "-r=");
        try buffer.appendSlice(std.testing.allocator, case.text);
        try fs.parse(&.{buffer.items});
        try std.testing.expectEqual(case.expected, rate.*);
    }
}

test "float errors" {
    const invalid = [_][]const u8{
        "",       "1.2.3", "1e",   " 1",    "abc",    "1_.5",   "1._5", "1_e10", "_1.0",  "1.0_",
        "1__0.5", "+NaN",  "-NaN", "0x1.8", "0x1_p0", "0x1p_0", "0x1p", "0x.p0", "0x1p+", "0x1p1_",
    };
    for (invalid) |text| {
        const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
        defer fs.deinit();
        fs.setOutput(.{ .write_fn = discardWrite });
        _ = try fs.floatFlag("r", 0, "rate");
        var buffer = std.ArrayList(u8).empty;
        defer buffer.deinit(std.testing.allocator);
        try buffer.appendSlice(std.testing.allocator, "-r=");
        try buffer.appendSlice(std.testing.allocator, text);
        try std.testing.expectError(error.ParseError, fs.parse(&.{buffer.items}));
    }
    for ([_][]const u8{ "1e400", "0x1p99999" }) |text| {
        const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
        defer fs.deinit();
        fs.setOutput(.{ .write_fn = discardWrite });
        _ = try fs.floatFlag("r", 0, "rate");
        var buffer = std.ArrayList(u8).empty;
        defer buffer.deinit(std.testing.allocator);
        try buffer.appendSlice(std.testing.allocator, "-r=");
        try buffer.appendSlice(std.testing.allocator, text);
        try std.testing.expectError(error.RangeError, fs.parse(&.{buffer.items}));
    }
}

test "usage layout" {
    var buffer = Buffer{};
    defer buffer.deinit();
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    fs.setOutput(buffer.output());
    _ = try fs.boolFlag("v", false, "verbose");
    _ = try fs.intFlag("count", 3, "how many");
    _ = try fs.stringFlag("name", "", "who");
    _ = try fs.floatFlag("rate", 0.5, "rate `ratio`");
    _ = try fs.stringFlag("tag", "x", "tag");
    try fs.printDefaults();
    try std.testing.expectEqualStrings(
        "  -count int\n" ++
            "    \thow many (default 3)\n" ++
            "  -name string\n" ++
            "    \twho\n" ++
            "  -rate ratio\n" ++
            "    \trate ratio (default 0.5)\n" ++
            "  -tag string\n" ++
            "    \ttag (default \"x\")\n" ++
            "  -v\tverbose\n",
        buffer.text(),
    );
}

test "default snapshot" {
    const fs = try cli.FlagSet.init(std.testing.allocator, "demo", .CONTINUE_ON_ERROR);
    defer fs.deinit();
    const count = try fs.intFlag("n", 0, "count");
    try fs.parse(&.{ "-n", "3" });
    try std.testing.expectEqual(@as(i64, 3), count.*);
    try std.testing.expectEqualStrings("0", fs.lookup("n").?.default_value);
}

test "float format" {
    const allocator = std.testing.allocator;
    const cases = [_]struct { value: f64, expected: []const u8 }{
        .{ .value = 3, .expected = "3" },
        .{ .value = 0.5, .expected = "0.5" },
        .{ .value = 1e20, .expected = "1e+20" },
        .{ .value = 1e-5, .expected = "1e-05" },
        .{ .value = -0.0, .expected = "-0" },
    };
    for (cases) |case| {
        const text = try cli.formatFloat(allocator, case.value);
        defer allocator.free(text);
        try std.testing.expectEqualStrings(case.expected, text);
    }
}

const Counter = struct {
    value: i64 = 0,
    buffer: [32]u8 = undefined,

    fn set(context: ?*anyopaque, text: []const u8) !void {
        const self: *Counter = @ptrCast(@alignCast(context.?));
        self.value = try std.fmt.parseInt(i64, text, 10);
    }

    fn str(context: ?*anyopaque) []const u8 {
        const self: *Counter = @ptrCast(@alignCast(context.?));
        return std.fmt.bufPrint(&self.buffer, "{d}", .{self.value}) catch "0";
    }
};

const VisitCounter = struct {
    count: usize = 0,

    fn visit(context: ?*anyopaque, flag: *const cli.Flag) void {
        _ = flag;
        const self: *VisitCounter = @ptrCast(@alignCast(context.?));
        self.count += 1;
    }
};

test "custom value and traversal" {
    const allocator = std.testing.allocator;
    const set = try cli.FlagSet.init(allocator, "test", .CONTINUE_ON_ERROR);
    defer set.deinit();

    var counter = Counter{};
    var custom = cli.CustomValue{
        .context = &counter,
        .type_name = "int",
        .zero_string = "0",
        .string_fn = Counter.str,
        .set_fn = Counter.set,
    };
    _ = try set.varFlag("count", "how many", &custom);
    try set.parse(&.{ "-count=7", "rest" });
    try std.testing.expectEqual(@as(i64, 7), counter.value);
    try std.testing.expectEqual(@as(usize, 1), set.narg());

    var all = VisitCounter{};
    set.visitAll(&all, VisitCounter.visit);
    try std.testing.expectEqual(@as(usize, 1), all.count);
    var only_set = VisitCounter{};
    set.visit(&only_set, VisitCounter.visit);
    try std.testing.expectEqual(@as(usize, 1), only_set.count);
}
