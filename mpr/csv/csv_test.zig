// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

const std = @import("std");
const testing = std.testing;
const csv = @import("csv.zig");

fn rowsOf(result: csv.ParseResult) !csv.Rows {
    return switch (result) {
        .rows => |rows| rows,
        .failure => error.TestExpectedRows,
    };
}

fn dumpText(result: csv.DumpResult) ![]const u8 {
    return switch (result) {
        .text => |text| text,
        .failure => error.TestExpectedText,
    };
}

const Bar = struct {
    code: []const u8,
    close: f64,
};

fn makeBar(fields: []const []const u8) anyerror!Bar {
    return .{ .code = fields[0], .close = try std.fmt.parseFloat(f64, fields[1]) };
}

test "loads basic" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const rows = try rowsOf(try csv.loads(arena.allocator(), "a,b\nc,d\n"));
    try testing.expectEqual(@as(usize, 2), rows.len);
    try testing.expectEqualStrings("a", rows[0][0]);
    try testing.expectEqualStrings("d", rows[1][1]);
}

test "loads empty and blank" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    try testing.expectEqual(@as(usize, 0), (try rowsOf(try csv.loads(arena.allocator(), ""))).len);
    try testing.expectEqual(@as(usize, 0), (try rowsOf(try csv.loads(arena.allocator(), "\n\r\n\r"))).len);
    const rows = try rowsOf(try csv.loads(arena.allocator(), "\n\na\n\n\nb\n\n"));
    try testing.expectEqual(@as(usize, 2), rows.len);
    try testing.expectEqualStrings("b", rows[1][0]);
}

test "loads line endings and bom" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const rows = try rowsOf(try csv.loads(arena.allocator(), "\u{FEFF}a\nb\r\nc\rd"));
    try testing.expectEqual(@as(usize, 4), rows.len);
    try testing.expectEqualStrings("d", rows[3][0]);
}

test "loads quoted" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const rows = try rowsOf(try csv.loads(arena.allocator(), "\"a,b\",\"c\"\"d\",\"e\nf\"\n"));
    try testing.expectEqual(@as(usize, 3), rows[0].len);
    try testing.expectEqualStrings("a,b", rows[0][0]);
    try testing.expectEqualStrings("c\"d", rows[0][1]);
    try testing.expectEqualStrings("e\nf", rows[0][2]);
    const crlf = try rowsOf(try csv.loads(arena.allocator(), "\"a\r\nb\""));
    try testing.expectEqualStrings("a\r\nb", crlf[0][0]);
    const cr = try rowsOf(try csv.loads(arena.allocator(), "\"a\rb\""));
    try testing.expectEqualStrings("a\rb", cr[0][0]);
}

test "loads errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const cases = [_]struct { text: []const u8, line: usize }{
        .{ .text = "a,b\n\"c", .line = 2 },
        .{ .text = "a\n\"b\"c", .line = 2 },
        .{ .text = "a\"b,c\n", .line = 1 },
    };
    for (cases) |item| {
        switch (try csv.loads(arena.allocator(), item.text)) {
            .rows => return error.TestExpectedFailure,
            .failure => |diag| try testing.expectEqual(item.line, diag.line),
        }
    }
}

test "dumps basic and quoting" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const row0 = [_]csv.Cell{ .{ .text = "a" }, .{ .text = "b" } };
    const row1 = [_]csv.Cell{ .{ .text = "c,d" }, .{ .text = "e\"f" } };
    const rows = [_]csv.CellRow{ &row0, &row1 };
    try testing.expectEqualStrings("a,b\n\"c,d\",\"e\"\"f\"\n", try dumpText(try csv.dumps(allocator, &rows, .{})));
    const single = [_]csv.Cell{.{ .text = "" }};
    const empty = [_]csv.CellRow{&single};
    try testing.expectEqualStrings("\"\"\n", try dumpText(try csv.dumps(allocator, &empty, .{})));
    // 多字节字段走 SWAR 的高位字节路径; 含逗号时仍要加引号。
    const row2 = [_]csv.Cell{ .{ .text = "浦发银行" }, .{ .text = "银行,证券" } };
    const rows2 = [_]csv.CellRow{&row2};
    try testing.expectEqualStrings("浦发银行,\"银行,证券\"\n", try dumpText(try csv.dumps(allocator, &rows2, .{})));
}

test "dumps scalars and floats" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const row = [_]csv.Cell{
        .{ .boolean = true },
        .{ .integer = 12 },
        .{ .float = 1.5 },
        .{ .float = 1.0 },
        .{ .float = std.math.inf(f64) },
        .{ .float = -std.math.inf(f64) },
        .{ .float = std.math.nan(f64) },
    };
    const rows = [_]csv.CellRow{&row};
    try testing.expectEqualStrings("true,12,1.5,1.0,inf,-inf,nan\n", try dumpText(try csv.dumps(allocator, &rows, .{})));
    const cases = [_]struct { value: f64, want: []const u8 }{
        .{ .value = 1e20, .want = "1e+20\n" },
        .{ .value = 1e-5, .want = "1e-05\n" },
        .{ .value = -1.5, .want = "-1.5\n" },
        .{ .value = 0.001, .want = "0.001\n" },
        .{ .value = 1e15, .want = "1000000000000000.0\n" },
    };
    for (cases) |item| {
        const one = [_]csv.Cell{.{ .float = item.value }};
        const oneRows = [_]csv.CellRow{&one};
        try testing.expectEqualStrings(item.want, try dumpText(try csv.dumps(allocator, &oneRows, .{})));
    }
}

test "dumps errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const empty = [_]csv.CellRow{&[_]csv.Cell{}};
    try testing.expectError(error.TestExpectedText, dumpText(try csv.dumps(allocator, &empty, .{})));
    const row = [_]csv.Cell{.{ .text = "a" }};
    const rows = [_]csv.CellRow{&row};
    try testing.expectError(error.Invalid, csv.dumps(allocator, &rows, .{ .delimiter = '\n' }));
    try testing.expectError(error.Invalid, csv.dumps(allocator, &rows, .{ .lineterminator = "x" }));
    try testing.expectError(error.Invalid, csv.dump(allocator, testing.io, &empty, "unused.csv", .{}));
}

test "loads into zero copy" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const data = "code,close\nsh600000,10.5\n";
    const result = try csv.loadsInto(Bar, arena.allocator(), data, makeBar, .{ .header = true });
    const rows = switch (result) {
        .rows => |rows| rows,
        .failure => return error.TestExpectedRows,
    };
    try testing.expectEqual(@as(usize, 1), rows.len);
    try testing.expectEqualStrings("sh600000", rows[0].code);
    try testing.expectEqual(@as(f64, 10.5), rows[0].close);
}

test "loads into escaped" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const data = "\"a\"\"b\",c\n";
    const result = try csv.loadsInto([]const u8, arena.allocator(), data, makeField, .{});
    const rows = switch (result) {
        .rows => |rows| rows,
        .failure => return error.TestExpectedRows,
    };
    try testing.expectEqualStrings("a\"b", rows[0]);
}

fn makeField(fields: []const []const u8) anyerror![]const u8 {
    return fields[0];
}

fn failBar(fields: []const []const u8) anyerror!Bar {
    _ = fields;
    return error.BadFactory;
}

test "loads into errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    switch (try csv.loadsInto([]const u8, arena.allocator(), "a,b\n\"c", makeField, .{})) {
        .rows => return error.TestExpectedFailure,
        .failure => |diag| try testing.expectEqual(@as(usize, 2), diag.line),
    }
    switch (try csv.loadsInto(Bar, arena.allocator(), "a\nb\n", failBar, .{ .header = true })) {
        .rows => return error.TestExpectedFailure,
        .failure => |diag| try testing.expectEqual(@as(usize, 2), diag.line),
    }
    try testing.expectError(error.Invalid, csv.loadsInto(Bar, arena.allocator(), "a", failBar, .{ .delimiter = 0x80 }));
}

test "file io" {
    var tmp = testing.tmpDir(.{});
    defer tmp.cleanup();
    try tmp.dir.writeFile(testing.io, .{ .sub_path = "in.csv", .data = "a,b\nc,d\n" });
    const path = try tmp.dir.realPathFileAlloc(testing.io, "in.csv", testing.allocator);
    defer testing.allocator.free(path);
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const rows = try rowsOf(try csv.load(allocator, testing.io, path));
    try testing.expectEqualStrings("d", rows[1][1]);
    const row = [_]csv.Cell{.{ .text = "x" }};
    const cells = [_]csv.CellRow{&row};
    try csv.dump(allocator, testing.io, &cells, path, .{});
    const raw = try std.Io.Dir.cwd().readFileAlloc(testing.io, path, testing.allocator, .limited(1 << 20));
    defer testing.allocator.free(raw);
    try testing.expectEqualStrings("x\n", raw);
}
