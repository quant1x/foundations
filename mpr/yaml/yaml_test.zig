// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

const std = @import("std");
const testing = std.testing;
const yaml = @import("yaml.zig");

fn parseDocument(allocator: std.mem.Allocator, text: []const u8) !yaml.Document {
    return switch (try yaml.loads(allocator, text)) {
        .document => |document| document,
        .failure => |diagnostic| {
            std.debug.print("解析失败: 第 {d} 行 {s}\n", .{ diagnostic.line, diagnostic.message });
            return error.TestExpectedDocument;
        },
    };
}

fn lookupNode(node: yaml.Node, key: []const u8) yaml.Node {
    const mapping = node.value.mapping;
    for (mapping.entries) |entry| {
        if (std.mem.eql(u8, entry.key, key)) return entry.value;
    }
    unreachable;
}

fn lookup(document: yaml.Document, key: []const u8) yaml.Node {
    return lookupNode(document.root.?, key);
}

fn expectFailure(allocator: std.mem.Allocator, text: []const u8, kind: yaml.Kind) !void {
    switch (try yaml.loads(allocator, text)) {
        .document => return error.TestExpectedFailure,
        .failure => |diagnostic| {
            if (diagnostic.kind != kind) std.debug.print("MISMATCH [{s}] got {s}\n", .{ text, @tagName(diagnostic.kind) });
            try testing.expectEqual(kind, diagnostic.kind);
        },
    }
}

const sample =
    "# 顶部说明\n" ++
    "# 第二行\n" ++
    "\n" ++
    "service: api  # 行尾\n" ++
    "ports:\n" ++
    "- 80\n" ++
    "- 443\n" ++
    "# 分组: 数据库\n" ++
    "database:\n" ++
    "  host: db.local\n" ++
    "  # 端口注释\n" ++
    "  port: 5432\n" ++
    "\n" ++
    "  replicas: 2  # 副本\n" ++
    "# 尾部\n";

const expected =
    "# 顶部说明\n" ++
    "# 第二行\n" ++
    "\n" ++
    "service: api  # 行尾\n" ++
    "ports:\n" ++
    "  - 80\n" ++
    "  - 443\n" ++
    "# 分组: 数据库\n" ++
    "database:\n" ++
    "  host: db.local\n" ++
    "  # 端口注释\n" ++
    "  port: 5432\n" ++
    "\n" ++
    "  replicas: 2  # 副本\n" ++
    "# 尾部\n";

test "plain types" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: hello\nb: true\nc: off\nd: 12\ne: -3\nf: 1.5\ng: .inf\nh: ~\ni:\n" ++
        "j: 0049\nk: 0x1f\nl: 0o17\nm: 0b101\nn: 1_000\no: 2004-03-31\n");
    try testing.expectEqualStrings("hello", lookup(document, "a").value.string);
    try testing.expect(lookup(document, "b").value.boolean);
    try testing.expect(!lookup(document, "c").value.boolean);
    try testing.expectEqual(@as(i64, 12), lookup(document, "d").value.integer);
    try testing.expectEqual(@as(i64, -3), lookup(document, "e").value.integer);
    try testing.expectEqual(@as(f64, 1.5), lookup(document, "f").value.float);
    try testing.expect(std.math.isInf(lookup(document, "g").value.float));
    try testing.expectEqual(yaml.Value.nil, lookup(document, "h").value);
    try testing.expectEqual(yaml.Value.nil, lookup(document, "i").value);
    try testing.expectEqualStrings("0049", lookup(document, "j").value.string);
    try testing.expectEqual(@as(i64, 31), lookup(document, "k").value.integer);
    try testing.expectEqual(@as(i64, 15), lookup(document, "l").value.integer);
    try testing.expectEqual(@as(i64, 5), lookup(document, "m").value.integer);
    try testing.expectEqual(@as(i64, 1000), lookup(document, "n").value.integer);
    try testing.expectEqual(yaml.Date{ .year = 2004, .month = 3, .day = 31 }, lookup(document, "o").value.date);
}

test "quoted strings keep type" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: '1001'\nb: \"true\"\nc: 'it''s'\nd: \"a\\tb\\u4e2d\"\n");
    try testing.expectEqualStrings("1001", lookup(document, "a").value.string);
    try testing.expectEqualStrings("true", lookup(document, "b").value.string);
    try testing.expectEqualStrings("it's", lookup(document, "c").value.string);
    try testing.expectEqualStrings("a\tb中", lookup(document, "d").value.string);
}

test "comments keep their positions" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, sample);
    try testing.expectEqualStrings(expected, try yaml.dumps(allocator, document));
    const again = try parseDocument(allocator, expected);
    try testing.expectEqualStrings(expected, try yaml.dumps(allocator, again));
    const inside = "# 列表\nitems:\n  # 首项\n  - 甲  # 行尾\n  # 次项\n  - 乙\n";
    try testing.expectEqualStrings(inside, try yaml.dumps(allocator, try parseDocument(allocator, inside)));
    try testing.expectEqualStrings("a:\n  # 深注释\n  b: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a:\n    # 深注释\n    b: 1\n")));
    try testing.expectEqualStrings("# 只有注释\n", try yaml.dumps(allocator, try parseDocument(allocator, "# 只有注释\n")));
    try testing.expectEqualStrings("", try yaml.dumps(allocator, try parseDocument(allocator, "")));
    try testing.expectEqualStrings("a: \"x # y\"  # 真注释\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"x # y\"  # 真注释\n")));
}

test "structures" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "keywords:\n- 现金\n- 存款\nnext:\n  - id: 1\n    name: 甲\n");
    const keywords = lookup(document, "keywords").value.sequence;
    try testing.expectEqual(@as(usize, 2), keywords.items.len);
    try testing.expectEqualStrings("现金", keywords.items[0].value.value.string);
    const next = lookup(document, "next").value.sequence;
    try testing.expectEqual(@as(usize, 1), next.items.len);
    try testing.expectEqual(@as(i64, 1), lookupNode(next.items[0].value, "id").value.integer);
    try testing.expectEqualStrings("- id: 1\n  name: 甲\n- id: 2\n", try yaml.dumps(allocator, try parseDocument(allocator, "- id: 1\n  name: 甲\n- id: 2\n")));
    try testing.expectEqualStrings("-\n  - 1\n  - 2\n", try yaml.dumps(allocator, try parseDocument(allocator, "- [1, 2]\n")));
    try testing.expectEqualStrings("-\n  - a\n  - b\n- c\n", try yaml.dumps(allocator, try parseDocument(allocator, "- - a\n  - b\n- c\n")));
    try testing.expectEqualStrings("- null\n", try yaml.dumps(allocator, try parseDocument(allocator, "-\n")));
    try testing.expectEqualStrings("a:\n  - null\nb: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a:\n  -\nb: 1\n")));
    const flow = try parseDocument(allocator, "a: {x: 1, y: [1, 2,],}\nb: [\n  {label: 甲, accounts: [\"1001\"]},\n  {label: 乙}\n]\n");
    try testing.expectEqual(@as(usize, 2), lookup(flow, "b").value.sequence.items.len);
}

test "block scalars" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: |\n  x\n  y\nb: |-\n  x\nc: |+\n  x\n\nd: >\n  x\n  y\n");
    try testing.expectEqualStrings("x\ny\n", lookup(document, "a").value.string);
    try testing.expectEqualStrings("x", lookup(document, "b").value.string);
    try testing.expectEqualStrings("x\n\n", lookup(document, "c").value.string);
    try testing.expectEqualStrings("x y\n", lookup(document, "d").value.string);
    try testing.expectEqualStrings("a: |  # 说明\n  line\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: |  # 说明\n  line\n")));
    try testing.expectEqualStrings("a:\n  - |\n    l1\n    l2\n", try yaml.dumps(allocator, try parseDocument(allocator, "a:\n  - |\n    l1\n    l2\n")));
    try testing.expectEqualStrings("x\n", lookup(try parseDocument(allocator, "a: |2\n  x\n"), "a").value.string);
    try testing.expectEqualStrings("a: |\n  x\n\nb: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: |\n  x\n\nb: 1\n")));
    try testing.expectEqualStrings("a: \"\"\nb: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: |\nb: 1\n")));
    try testing.expectEqualStrings("a: \"x\\n\\n\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: |+\n  x\n\n")));
}

test "formatting" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try testing.expectEqualStrings("a: \"true\"\nb: \"1001\"\nc: 0049\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: 'true'\nb: '1001'\nc: 0049\n")));
    try testing.expectEqualStrings("\"a:b\": 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "\"a:b\": 1\n")));
    try testing.expectEqualStrings("a: 50000000.0\nb: 100000.0\nc: 1e+20\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: 50000000.00\nb: 1e5\nc: 1e20\n")));
    try testing.expectEqualStrings("{}  # c\n", try yaml.dumps(allocator, try parseDocument(allocator, "{}  # c\n")));
    try testing.expectEqualStrings("[]  # c\n", try yaml.dumps(allocator, try parseDocument(allocator, "[]  # c\n")));
    try testing.expectEqualStrings("hello\n", try yaml.dumps(allocator, try parseDocument(allocator, "hello\n")));
    try testing.expectEqualStrings("|\n  x\n", try yaml.dumps(allocator, try parseDocument(allocator, "|\n  x\n")));
    try testing.expectEqualStrings("abc\n", try yaml.dumps(allocator, try parseDocument(allocator, "'abc'\n")));
    try testing.expectEqualStrings("a: \"x,\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"x,\"\n")));
    try testing.expectEqualStrings("a: \"x:\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"x:\"\n")));
    try testing.expectEqualStrings("a: -1.5\nb: 0.0001\nc: 1.234\nd: 1000000000000000.0\ne: .inf\nf: .nan\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: -1.5\nb: 0.0001\nc: 1.234\nd: 1e15\ne: .inf\nf: .nan\n")));
    try testing.expectEqualStrings("a:\n  x: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: {'x': 1}\n")));
}

test "errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a:\n\tb: 1\n",             "a: 1\na: 2\n",               "a: \"x\n",            "a: [1, 2\n",          "a: 1\n  b: 2\n",
        "a: [1]\n  b: 2\n",         "a:\n  b: \"x\"\n    c: 2\n", "a:\n  b: 1\n  - c\n", "a:\n  b: 1\n  c\n",   "a: [1] x\n",
        "a: {a: }\n",               "a: [[1] 2]\n",               "a: {a: [1] b}\n",     "a: {a}\n",            "a: {a: 1, a: 2}\n",
        "[1]]\n",                   "hello\nworld\n",             ": 1\n",               "a: text\n  - item\n", "- \"a\"\n  - b\n",
        "a: 9223372036854775808\n", "a: \"\\U00110000\"\n",       "a: \"x\\\"\n",        "a: \"\\x1\"\n",       "a: \"\\xZZ\"\n",
        "a: \"\\q\"\n",             "a: \"\\uD800\"\n",           "a: |+-\n  x\n",       "[1','}]",             "&x: 1\n",
        "a: [*x]\n",
    };
    for (inputs) |text| try expectFailure(allocator, text, .syntax);
    const unsupported = [_][]const u8{
        "? [1]\n: x\n", "? {a: 1}\n: x\n", "?\n: 1\n",  "? a: 1\n", "- ? a\n  : 1\n", "{? a: 1}\n",
        "%YAML 1.2\n",  "a: {[1]: 2}\n",   "a: [!x]\n",
    };
    for (unsupported) |text| try expectFailure(allocator, text, .unsupported);
}

test "file io" {
    var tmp = testing.tmpDir(.{});
    defer tmp.cleanup();
    try tmp.dir.writeFile(testing.io, .{ .sub_path = "in.yaml", .data = "a: 甲\n" });
    const path = try tmp.dir.realPathFileAlloc(testing.io, "in.yaml", testing.allocator);
    defer testing.allocator.free(path);
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = switch (try yaml.load(allocator, testing.io, path)) {
        .document => |value| value,
        .failure => return error.TestExpectedDocument,
    };
    try testing.expectEqualStrings("a: 甲\n", try yaml.dumps(allocator, document));
    try yaml.dump(allocator, testing.io, try parseDocument(allocator, "b: 2\n"), path);
    const raw = try std.Io.Dir.cwd().readFileAlloc(testing.io, path, testing.allocator, .limited(1 << 20));
    defer testing.allocator.free(raw);
    try testing.expectEqualStrings("b: 2\n", raw);
}

test "root emission shapes" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const cases = [_][2][]const u8{
        .{ "{}  # c\n", "{}  # c\n" },
        .{ "[]  # c\n", "[]  # c\n" },
        .{ "hello  # c\n", "hello  # c\n" },
        .{ "|\n  x\n", "|\n  x\n" },
    };
    for (cases) |item| {
        try testing.expectEqualStrings(item[1], try yaml.dumps(allocator, try parseDocument(allocator, item[0])));
    }
}

test "numeric edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: +3\nb: -9223372036854775808\nc: 0xFF\nd: 1e+5\ne: 1e\nf: 1__0\ng: _1\nh: -.inf\ni: .nan\nj: +\nk: -\nl: 1e15\nm: 0.0001\n");
    try testing.expectEqual(@as(i64, 3), lookup(document, "a").value.integer);
    try testing.expectEqual(std.math.minInt(i64), lookup(document, "b").value.integer);
    try testing.expectEqual(@as(i64, 255), lookup(document, "c").value.integer);
    try testing.expectEqual(@as(f64, 100000.0), lookup(document, "d").value.float);
    try testing.expectEqualStrings("1e", lookup(document, "e").value.string);
    try testing.expectEqualStrings("1__0", lookup(document, "f").value.string);
    try testing.expectEqualStrings("_1", lookup(document, "g").value.string);
    try testing.expect(std.math.isInf(lookup(document, "h").value.float) and lookup(document, "h").value.float < 0);
    try testing.expect(std.math.isNan(lookup(document, "i").value.float));
    try testing.expectEqualStrings("+", lookup(document, "j").value.string);
    try testing.expectEqualStrings("-", lookup(document, "k").value.string);
    try testing.expectEqual(@as(f64, 1e15), lookup(document, "l").value.float);
    try testing.expectEqual(@as(f64, 0.0001), lookup(document, "m").value.float);
    for ([_][]const u8{ "a: 9223372036854775808\n", "a: -9999999999999999999999999999999999999999\n" }) |text| {
        try expectFailure(allocator, text, .syntax);
    }
}

test "flow key types" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: {1: x, 1.5: y, true: z, null: n}\n");
    const value = lookup(document, "a");
    try testing.expectEqualStrings("x", lookupNode(value, "1").value.string);
    try testing.expectEqualStrings("y", lookupNode(value, "1.5").value.string);
    try testing.expectEqualStrings("z", lookupNode(value, "true").value.string);
    try testing.expectEqualStrings("n", lookupNode(value, "null").value.string);
}

test "all escapes" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const text =
        \\a: "\0\a\b\t\n\v\f\r\e\"\\\/\ \N\_\L\P\x41\u0042\u00E9\U0001F600\x01"
        \\
    ;
    const document = try parseDocument(allocator, text);
    try testing.expectEqualStrings(
        "\x00\x07\x08\t\n\x0b\x0c\r\x1b\"\\/ \xc2\x85\xc2\xa0\xe2\x80\xa8\xe2\x80\xa9AB\xc3\xa9\xF0\x9F\x98\x80\x01",
        lookup(document, "a").value.string,
    );
    const once = try yaml.dumps(allocator, document);
    const twice = try yaml.dumps(allocator, try parseDocument(allocator, once));
    try testing.expectEqualStrings(once, twice);
}

test "dash only nested node" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a:\n  -\n    hello\n");
    const sequence = lookup(document, "a").value.sequence;
    try testing.expectEqualStrings("hello", sequence.items[0].value.value.string);
}

test "line endings and bom" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const cases = [_][]const u8{
        "a: 1\r\nb: 2\r\n",
        "a: 1\rb: 2\r",
        "\xEF\xBB\xBFa: 1\nb: 2\n",
    };
    for (cases) |text| {
        try testing.expectEqualStrings("a: 1\nb: 2\n", try yaml.dumps(allocator, try parseDocument(allocator, text)));
    }
}

test "flow and key quotes" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try testing.expectEqualStrings("a:\n  - x\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: ['x']\n")));
    try testing.expectEqualStrings("a:\n  - x'y\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: ['x''y']\n")));
    try testing.expectEqualStrings("a:\n  - a\"b\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: [\"a\\\"b\"]\n")));
    try testing.expectEqualStrings("it's: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "'it''s': 1\n")));
    try testing.expectEqualStrings("a\"b: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "\"a\\\"b\": 1\n")));
}

test "dump fallbacks" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try testing.expectEqualStrings("a: \"'abc\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"'abc\"\n")));
    try testing.expectEqualStrings("a: \"\\\"abc\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: '\"abc'\n")));
    try testing.expectEqualStrings("a: \"&x\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"&x\"\n")));
    try testing.expectEqualStrings("a: \"*x\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"*x\"\n")));
    try testing.expectEqualStrings("a: \"!x\"\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"!x\"\n")));
}

test "emission edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try testing.expectEqualStrings("a: true\nb: false\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: true\nb: false\n")));
    try testing.expectEqualStrings("a: {}\nb: []\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: {}\nb: []\n")));
    try testing.expectEqualStrings("-  # c\n  a: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "- {a: 1}  # c\n")));
    try testing.expectEqualStrings("-  # c\n  {}\n", try yaml.dumps(allocator, try parseDocument(allocator, "- {}  # c\n")));
    try testing.expectEqualStrings("- []  # c\n", try yaml.dumps(allocator, try parseDocument(allocator, "- []  # c\n")));
    try testing.expectEqualStrings("a: hello world\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: hello\n  world\n")));
    try testing.expectEqualStrings("a: |-\n  一\n  二\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: 一\n\n  二\n")));
    try testing.expectEqualStrings("a: |\n  x\n\n  y\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: |\n  x\n\n  y\n")));
    try testing.expectEqualStrings("a: -1.5\nb: 0.0001\nc: 1e-05\nd: 0.0001\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: -1.5\nb: 0.0001\nc: 1e-5\nd: 1e-4\n")));
    try testing.expectEqualStrings("a: 1\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: 1\n\n")));
    try testing.expectEqualStrings("", try yaml.dumps(allocator, try parseDocument(allocator, "\n\n")));
    try testing.expectEqualStrings("a: é\n", try yaml.dumps(allocator, try parseDocument(allocator, "a: \"\\u00E9\"\n")));
}

fn parseStream(allocator: std.mem.Allocator, text: []const u8) ![]const yaml.Document {
    return switch (try yaml.loadsAll(allocator, text)) {
        .documents => |documents| documents,
        .failure => |diagnostic| {
            std.debug.print("多文档解析失败: 第 {d} 行 {s}\n", .{ diagnostic.line, diagnostic.message });
            return error.TestExpectedDocuments;
        },
    };
}

fn expectError(allocator: std.mem.Allocator, text: []const u8) !void {
    switch (try yaml.loads(allocator, text)) {
        .document => return error.TestExpectedFailure,
        .failure => {},
    }
}

fn expectStreamFailure(allocator: std.mem.Allocator, text: []const u8, kind: yaml.Kind) !void {
    switch (try yaml.loadsAll(allocator, text)) {
        .documents => return error.TestExpectedFailure,
        .failure => |diagnostic| try testing.expectEqual(kind, diagnostic.kind),
    }
}

fn expectInt(node: yaml.Node, want: i64) !void {
    try testing.expect(node.value == .integer);
    try testing.expectEqual(want, node.value.integer);
}

fn expectFloat(node: yaml.Node, want: f64) !void {
    try testing.expect(node.value == .float);
    try testing.expectEqual(want, node.value.float);
}

fn expectString(node: yaml.Node, want: []const u8) !void {
    try testing.expect(node.value == .string);
    try testing.expectEqualStrings(want, node.value.string);
}

fn expectBool(node: yaml.Node, want: bool) !void {
    try testing.expect(node.value == .boolean);
    try testing.expectEqual(want, node.value.boolean);
}

fn expectNull(node: yaml.Node) !void {
    try testing.expect(node.value == .nil);
}

fn sequenceItems(node: yaml.Node) []yaml.SequenceItem {
    return node.value.sequence.items;
}

test "advanced anchors and aliases" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "a: &x 1\nb: *x\n");
    try expectInt(lookup(document, "b"), 1);
    document = try parseDocument(allocator, "a: &x\n  k: 1\nb: *x\n");
    try expectInt(lookupNode(lookup(document, "b"), "k"), 1);
    document = try parseDocument(allocator, "- &i 1\n- *i\n");
    {
        const list = sequenceItems(document.root.?);
        try testing.expectEqual(@as(usize, 2), list.len);
        try expectInt(list[0].value, 1);
        try expectInt(list[1].value, 1);
    }
    document = try parseDocument(allocator, "a: [&x 1, *x]\n");
    {
        const list = sequenceItems(lookup(document, "a"));
        try testing.expectEqual(@as(usize, 2), list.len);
        try expectInt(list[0].value, 1);
        try expectInt(list[1].value, 1);
    }
    document = try parseDocument(allocator, "&k key: 1\nv: *k\n");
    try expectString(lookup(document, "v"), "key");
    document = try parseDocument(allocator, "a: &v x\n*v: 1\n");
    try expectInt(lookup(document, "x"), 1);
    document = try parseDocument(allocator, "a: &x 1\nb: &x 2\nc: *x\n");
    try expectInt(lookup(document, "c"), 2);
    document = try parseDocument(allocator, "a: [&x]\n");
    {
        const list = sequenceItems(lookup(document, "a"));
        try testing.expectEqual(@as(usize, 1), list.len);
        try expectNull(list[0].value);
    }
    document = try parseDocument(allocator, "a: &x |\n  t\nb: *x\n");
    try expectString(lookup(document, "b"), "t\n");
}

test "advanced anchor errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a: *x\n",            "&a [*a]\n", "&a\n  *a\n", "a: &\n",                 "a: &x &y 1\n",
        "a: !!str !!int 1\n", "a: *\n",    "a: *x y\n",  "a: &x 1\nb: !!str *x\n",
    };
    for (inputs) |text| try expectError(allocator, text);
    try expectFailure(allocator, "a: &m {k: 1}\n*m: 2\n", .unsupported);
}

test "advanced tags" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "a: !!str 1\nb: !!str null\nc: !!int '12'\nd: !!float 1\ne: !!bool yes\nf: !!null ~\n");
    try expectString(lookup(document, "a"), "1");
    try expectString(lookup(document, "b"), "null");
    try expectInt(lookup(document, "c"), 12);
    try expectFloat(lookup(document, "d"), 1.0);
    try expectBool(lookup(document, "e"), true);
    try expectNull(lookup(document, "f"));
    document = try parseDocument(allocator, "a: &x !!str 1\nb: !!str &y 2\n");
    try expectString(lookup(document, "a"), "1");
    try expectString(lookup(document, "b"), "2");
    document = try parseDocument(allocator, "!!str 1: x\n");
    try expectString(lookup(document, "1"), "x");
    document = try parseDocument(allocator, "a: !!str |\n  x\n");
    try expectString(lookup(document, "a"), "x\n");
    document = try parseDocument(allocator, "a: !!map {b: 1}\nb: !!seq [1]\n");
    try expectInt(lookupNode(lookup(document, "a"), "b"), 1);
    try expectInt(sequenceItems(lookup(document, "b"))[0].value, 1);
}

test "advanced tag errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a: !!int 1.5\n",    "a: !!int 0049\n", "a: !!bool 1\n",   "a: !!null x\n",
        "a: !!float x\n",    "a: !!map 1\n",    "a: !!map [1]\n",  "a: !!seq {a: 1}\n",
        "a: !!int |\n  x\n", "a: !foo 1\n",     "a: !!binary 1\n", "a: ! 1\n",
    };
    for (inputs) |text| try expectError(allocator, text);
}

test "advanced multi document" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var documents = try parseStream(allocator, "---\na: 1\n---\nb: 2\n");
    try testing.expectEqual(@as(usize, 2), documents.len);
    try expectInt(lookup(documents[0], "a"), 1);
    try expectInt(lookup(documents[1], "b"), 2);
    try testing.expectEqualStrings("---\na: 1\n---\nb: 2\n", try yaml.dumpsAll(allocator, documents));
    documents = try parseStream(allocator, "---\n---\n");
    try testing.expectEqual(@as(usize, 2), documents.len);
    try testing.expectEqualStrings("---\n---\n", try yaml.dumpsAll(allocator, documents));
    try testing.expectEqual(@as(usize, 2), (try parseStream(allocator, "a: 1\n...\n---\nb: 2\n")).len);
    documents = try parseStream(allocator, "a: 1\n# t\n---\n# h\nb: 2\n");
    try testing.expectEqual(@as(usize, 1), documents[0].tail.len);
    try testing.expectEqualStrings("# t", documents[0].tail[0]);
    try testing.expectEqual(@as(usize, 1), documents[1].head.len);
    try testing.expectEqualStrings("# h", documents[1].head[0]);
    try testing.expectEqual(@as(usize, 2), (try parseStream(allocator, "\u{feff}---\r\na: 1\r\n---\r\nb: 2\r\n")).len);
    try testing.expectEqualStrings("", try yaml.dumpsAll(allocator, &.{}));
}

test "advanced multi document errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try expectError(allocator, "a: 1\n---\nb: 2\n");
    try expectStreamFailure(allocator, "a: 1\n...\nb: 2\n", .syntax);
    try expectFailure(allocator, "--- a\n", .unsupported);
    try expectFailure(allocator, "%YAML 1.2\n---\na: 1\n", .unsupported);
    switch (try yaml.loadsAll(allocator, "---\na: 1\n---\nb: [1\n")) {
        .documents => return error.TestExpectedFailure,
        .failure => |diagnostic| try testing.expectEqual(@as(usize, 4), diagnostic.line),
    }
}

test "advanced stream edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var documents = try parseStream(allocator, "--- # c\na: 1\n");
    try testing.expectEqualStrings("# c", documents[0].head[0]);
    documents = try parseStream(allocator, "a: 1\n... # c\n");
    try testing.expectEqualStrings("# c", documents[0].tail[0]);
    try testing.expectEqual(@as(usize, 1), (try parseStream(allocator, "...\n")).len);
    try testing.expectEqual(@as(usize, 1), (try parseStream(allocator, "")).len);
    try testing.expectEqual(@as(usize, 1), (try parseStream(allocator, "# pre\n---\na: 1\n")).len);
    try testing.expectEqual(@as(usize, 1), (try parseStream(allocator, "a: 1\n...\n")).len);
}

test "advanced load all file" {
    var tmp = testing.tmpDir(.{});
    defer tmp.cleanup();
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try tmp.dir.writeFile(testing.io, .{ .sub_path = "multi.yaml", .data = "---\na: 1\n---\nb: 2\n" });
    const path = try tmp.dir.realPathFileAlloc(testing.io, "multi.yaml", testing.allocator);
    defer testing.allocator.free(path);
    const documents = switch (try yaml.loadAll(allocator, testing.io, path)) {
        .documents => |value| value,
        .failure => return error.TestExpectedDocuments,
    };
    try testing.expectEqual(@as(usize, 2), documents.len);
    try tmp.dir.writeFile(testing.io, .{ .sub_path = "bad.yaml", .data = "---\na: 1\n---\nb: [1\n" });
    const bad = try tmp.dir.realPathFileAlloc(testing.io, "bad.yaml", testing.allocator);
    defer testing.allocator.free(bad);
    switch (try yaml.loadAll(allocator, testing.io, bad)) {
        .documents => return error.TestExpectedFailure,
        .failure => {},
    }
}

test "advanced tag coercions" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: !!bool no\nb: !!int 0b101\nc: !!int 0o17\nd: !!int 0x1f\n" ++
        "e: !!float .inf\nf: !!float 1.5\ng: !!float -0.5\n");
    try expectBool(lookup(document, "a"), false);
    try expectInt(lookup(document, "b"), 5);
    try expectInt(lookup(document, "c"), 15);
    try expectInt(lookup(document, "d"), 31);
    try expectFloat(lookup(document, "e"), std.math.inf(f64));
    try expectFloat(lookup(document, "f"), 1.5);
    try expectFloat(lookup(document, "g"), -0.5);
}

test "advanced key bool" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: &x true\n*x: 1\n");
    try expectInt(lookup(document, "true"), 1);
}

test "advanced key text" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "a: &v 12\n*v: 1\n");
    try expectInt(lookup(document, "12"), 1);
    document = try parseDocument(allocator, "a: &v 1.5\n*v: 1\n");
    try expectInt(lookup(document, "1.5"), 1);
    document = try parseDocument(allocator, "a: &v ~\n*v: 1\n");
    try expectInt(lookup(document, "null"), 1);
}

test "advanced finish scalar tag" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try expectError(allocator, "a: !!map\n");
    try expectError(allocator, "a: !!seq\n");
    const document = try parseDocument(allocator, "a: !!map\n  b: 1\n");
    try expectInt(lookupNode(lookup(document, "a"), "b"), 1);
}

test "advanced node property edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try testing.expect((try parseDocument(allocator, "&x  # c\n")).root != null);
    try expectError(allocator, "&x\nb: 1\n");
    var document = try parseDocument(allocator, "&x [1, 2]\n");
    {
        const list = sequenceItems(document.root.?);
        try testing.expectEqual(@as(usize, 2), list.len);
        try expectInt(list[0].value, 1);
        try expectInt(list[1].value, 2);
    }
    document = try parseDocument(allocator, "&x |\n  t\n");
    try expectString(document.root.?, "t\n");
    try expectFailure(allocator, "&x - a\n", .unsupported);
    try expectError(allocator, "a: &x 1\nb:\n  !!str *x\n");
    try expectFailure(allocator, "a: &x - b\n", .unsupported);
    try expectFailure(allocator, "&x [1]: 2\n", .unsupported);
    document = try parseDocument(allocator, "a: !!str one\n  two\n");
    try expectString(lookup(document, "a"), "one two");
    try expectError(allocator, "a: &x 1\nb:\n  - !!str *x\n");
}

test "advanced flow property edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a: [&]\n",       "a: [&x &y 1]\n",        "a: [!]\n", "a: [!!str !!int 1]\n",
        "a: [&x 1, *]\n", "a: [&x 1, !!str *x]\n",
    };
    for (inputs) |text| try expectError(allocator, text);
    try expectFailure(allocator, "a: [!foo 1]\n", .unsupported);
    var document = try parseDocument(allocator, "a: [&x 1, &y *x]\n");
    try expectInt(sequenceItems(lookup(document, "a"))[1].value, 1);
    document = try parseDocument(allocator, "a: [&x \"s\", *x]\n");
    try expectString(sequenceItems(lookup(document, "a"))[1].value, "s");
    try expectError(allocator, "a: [!!map [1]]\n");
    try expectError(allocator, "a: [!!seq {b: 1}]\n");
    document = try parseDocument(allocator, "a: [&x [1], *x]\n");
    try expectInt(sequenceItems(sequenceItems(lookup(document, "a"))[1].value)[0].value, 1);
    document = try parseDocument(allocator, "a: [!!map {}]\n");
    try testing.expectEqual(@as(usize, 0), lookup(document, "a").value.sequence.items[0].value.value.mapping.entries.len);
    document = try parseDocument(allocator, "a: [!!seq []]\n");
    try testing.expectEqual(@as(usize, 0), sequenceItems(sequenceItems(lookup(document, "a"))[0].value).len);
    document = try parseDocument(allocator, "a: [!!str]\n");
    try expectNull(sequenceItems(lookup(document, "a"))[0].value);
    try expectFailure(allocator, "a:\n  %foo: 1\n", .unsupported);
}

test "advanced remaining edges" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var tmp = testing.tmpDir(.{});
    defer tmp.cleanup();
    const missing = try std.fs.path.join(allocator, &.{ &tmp.sub_path, "missing-multi.yaml" });
    try testing.expectError(error.FileNotFound, yaml.loadAll(allocator, testing.io, missing));
    var document = try parseDocument(allocator, "a: !!float -.inf\nb: !!float .nan\n");
    try expectFloat(lookup(document, "a"), -std.math.inf(f64));
    try testing.expect(lookup(document, "b").value == .float and std.math.isNan(lookup(document, "b").value.float));
    document = try parseDocument(allocator, "&x  # c\n  k: 1\n");
    try expectInt(lookupNode(document.root.?, "k"), 1);
    document = try parseDocument(allocator, "&x  # c\n  - 1\n");
    try expectInt(sequenceItems(document.root.?)[0].value, 1);
    document = try parseDocument(allocator, "a: &x 1\nb:\n  &y *x\n");
    try expectInt(lookup(document, "b"), 1);
    document = try parseDocument(allocator, "&x [1]  # c\n");
    try expectInt(sequenceItems(document.root.?)[0].value, 1);
    document = try parseDocument(allocator, "&x {a: 1}  # c\n");
    try expectInt(lookupNode(document.root.?, "a"), 1);
}

test "advanced error regions" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "&\n",           "&x\n\tb: 1\n",   "!!map\n  - 1\n", "&x |x\n  t\n", "*x: 1\n",
        "&: 1\n",        "!!int x: 1\n",   "- &\n",          "- *x\n",       "- !!map\n  - 1\n",
        "- !!map - 1\n", "- !!seq a: 1\n", "- !!map [1]\n",  "[!!int x]\n",
    };
    for (inputs) |text| try expectError(allocator, text);
}

test "merge block" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "base: &b\n  a: 1\n  b: 2\nchild:\n  <<: *b\n  b: 3\n");
    try expectInt(lookupNode(lookup(document, "base"), "b"), 2);
    const child = lookup(document, "child");
    try expectInt(lookupNode(child, "a"), 1);
    try expectInt(lookupNode(child, "b"), 3);
    try testing.expectEqual(@as(usize, 2), child.value.mapping.entries.len);
}

test "merge order" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: &a {x: 1, y: 1}\nb: &b {y: 2, z: 2}\nc:\n  <<: [*a, *b]\nd:\n  x: 9\n  <<: *a\n");
    const first = lookup(document, "c");
    try expectInt(lookupNode(first, "x"), 1);
    try expectInt(lookupNode(first, "y"), 1);
    try expectInt(lookupNode(first, "z"), 2);
    const second = lookup(document, "d");
    try expectInt(lookupNode(second, "x"), 9);
    try expectInt(lookupNode(second, "y"), 1);
}

test "merge keeps position" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "b: &b\n  a: 1\n  c: 2\nchild:\n  <<: *b\n  a: 9\n");
    const entries = lookup(document, "child").value.mapping.entries;
    try testing.expectEqual(@as(usize, 2), entries.len);
    try testing.expectEqualStrings("a", entries[0].key);
    try expectInt(entries[0].value, 9);
    try testing.expectEqualStrings("c", entries[1].key);
}

test "merge forms" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "<<: {a: 1}\n");
    try expectInt(lookup(document, "a"), 1);
    document = try parseDocument(allocator, "a: &b {x: 1}\nc: {<<: *b, y: 2}\n");
    try expectInt(lookupNode(lookup(document, "c"), "y"), 2);
    document = try parseDocument(allocator, "a: &b {x: 1}\nc: {y: 2, <<: *b}\n");
    const entries = lookup(document, "c").value.mapping.entries;
    try testing.expectEqual(@as(usize, 2), entries.len);
    try testing.expectEqualStrings("y", entries[0].key);
    try testing.expectEqualStrings("x", entries[1].key);
}

test "merge quoted key" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    for ([_][]const u8{ "'<<': 1\n", "{'<<': 1}\n", "{\"<<\": 1}\n" }) |text| {
        const document = try parseDocument(allocator, text);
        try expectInt(lookup(document, "<<"), 1);
    }
}

test "merge errors" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a: 1\n<<: 2\n", "a: 1\n<<: [1]\n", "a: &s 1\nb:\n  <<: *s\n",
        "a: {<<: 1}\n",  "a: {<<: [1]}\n",  "a: &s 1\nb: {<<: *s}\n",
        "<<: *x\n",
    };
    for (inputs) |text| try expectError(allocator, text);
}

test "merge round trip" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "b: &b\n  a: 1\nc:\n  <<: *b\n  d: 2\n");
    const text = try yaml.dumps(allocator, document);
    try testing.expect(std.mem.indexOf(u8, text, "<<") == null);
    const round = try parseDocument(allocator, text);
    try expectInt(lookupNode(lookup(round, "c"), "a"), 1);
}

test "explicit scalar key" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "? a\n: 1\n");
    try expectInt(lookup(document, "a"), 1);
    document = try parseDocument(allocator, "? a\n: 1\n? b\n: 2\n");
    try expectInt(lookup(document, "b"), 2);
    document = try parseDocument(allocator, "? 'a:b'\n: 1\n");
    try expectInt(lookup(document, "a:b"), 1);
}

test "explicit empty value" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "? a\n");
    try expectNull(lookup(document, "a"));
    document = try parseDocument(allocator, "? a\n:\n");
    try expectNull(lookup(document, "a"));
    document = try parseDocument(allocator, "? a\n? b\n: 2\n");
    try expectNull(lookup(document, "a"));
    try expectInt(lookup(document, "b"), 2);
    document = try parseDocument(allocator, "? a\nb: 2\n");
    try expectNull(lookup(document, "a"));
    try expectInt(lookup(document, "b"), 2);
}

test "explicit block value" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "? a\n: |\n  x\n");
    try expectString(lookup(document, "a"), "x\n");
    document = try parseDocument(allocator, "? a\n: [1, 2]\n");
    try testing.expectEqual(@as(usize, 2), sequenceItems(lookup(document, "a")).len);
    document = try parseDocument(allocator, "? a\n:\n  b: 1\n");
    try expectInt(lookupNode(lookup(document, "a"), "b"), 1);
}

test "explicit nested" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "outer:\n  ? a\n  : 1\n");
    try expectInt(lookupNode(lookup(document, "outer"), "a"), 1);
    document = try parseDocument(allocator, "outer:\n  ? a\nnext: 1\n");
    try expectNull(lookupNode(lookup(document, "outer"), "a"));
    try expectInt(lookup(document, "next"), 1);
}

test "explicit comment" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const head = try parseDocument(allocator, "? a  # 说明\n: 1\n");
    try testing.expectEqualStrings("a: 1  # 说明\n", try yaml.dumps(allocator, head));
    const value = try parseDocument(allocator, "? a\n: 1  # 后置\n");
    try testing.expectEqualStrings("a: 1  # 后置\n", try yaml.dumps(allocator, value));
}

test "explicit merge literal" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "? <<\n: 1\n");
    try expectInt(lookup(document, "<<"), 1);
}

test "explicit duplicate" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    try expectError(allocator, "? a\n: 1\n? a\n: 2\n");
    try expectError(allocator, "? a\n: 1\na: 2\n");
    const inputs = [_][]const u8{
        "? \"a\\q\"\n: 1\n", "? a\n: [1\n", "? a\n\t: 1\n",
    };
    for (inputs) |text| try expectError(allocator, text);
}

test "explicit round trip" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "? a\n: 1\n? b\n: [1]\n");
    const text = try yaml.dumps(allocator, document);
    try testing.expect(std.mem.indexOf(u8, text, "? ") == null);
    const round = try parseDocument(allocator, text);
    try expectInt(lookup(round, "a"), 1);
    try testing.expectEqual(@as(usize, 1), sequenceItems(lookup(round, "b")).len);
}

test "date scalar" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var document = try parseDocument(allocator, "a: 2004-03-31\n");
    try testing.expectEqual(yaml.Date{ .year = 2004, .month = 3, .day = 31 }, lookup(document, "a").value.date);
    document = try parseDocument(allocator, "a: '2004-03-31'\n");
    try expectString(lookup(document, "a"), "2004-03-31");
    document = try parseDocument(allocator, "a: !!str 2004-03-31\n");
    try expectString(lookup(document, "a"), "2004-03-31");
    document = try parseDocument(allocator, "2004-03-31: 1\n");
    try expectInt(lookup(document, "2004-03-31"), 1);
    document = try parseDocument(allocator, "a: &d 2004-03-31\n*d: 1\n");
    try expectInt(lookup(document, "2004-03-31"), 1);
}

test "date valid" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const cases = [_]struct { text: []const u8, date: yaml.Date }{
        .{ .text = "a: 2004-02-29\n", .date = .{ .year = 2004, .month = 2, .day = 29 } },
        .{ .text = "a: 2000-02-29\n", .date = .{ .year = 2000, .month = 2, .day = 29 } },
        .{ .text = "a: 2003-02-01\n", .date = .{ .year = 2003, .month = 2, .day = 1 } },
        .{ .text = "a: 2004-04-30\n", .date = .{ .year = 2004, .month = 4, .day = 30 } },
        .{ .text = "a: 2004-06-15\n", .date = .{ .year = 2004, .month = 6, .day = 15 } },
        .{ .text = "a: 2004-09-01\n", .date = .{ .year = 2004, .month = 9, .day = 1 } },
        .{ .text = "a: 2004-11-01\n", .date = .{ .year = 2004, .month = 11, .day = 1 } },
        .{ .text = "a: 2004-12-31\n", .date = .{ .year = 2004, .month = 12, .day = 31 } },
    };
    for (cases) |case| {
        const document = try parseDocument(allocator, case.text);
        try testing.expectEqual(case.date, lookup(document, "a").value.date);
    }
}

test "date invalid" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const inputs = [_][]const u8{
        "a: 2004-02-31\n", "a: 2004-00-01\n", "a: 2004-01-00\n", "a: 2004-13-01\n",
        "a: 0000-01-01\n", "a: 1900-02-29\n", "a: 2003-02-30\n", "a: 2004-04-31\n",
    };
    for (inputs) |text| try expectError(allocator, text);
    const document = try parseDocument(allocator, "a: \"2004-02-31\"\n");
    try testing.expectEqualStrings("a: \"2004-02-31\"\n", try yaml.dumps(allocator, document));
}

test "date not date" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const cases = [_][2][]const u8{
        .{ "a: 2004-03-3/\n", "2004-03-3/" },
        .{ "a: 2004-03\n", "2004-03" },
        .{ "a: 2004x03-31\n", "2004x03-31" },
        .{ "a: 2004-03x31\n", "2004-03x31" },
        .{ "a: 2004-03-3x\n", "2004-03-3x" },
    };
    for (cases) |case| {
        const document = try parseDocument(allocator, case[0]);
        try expectString(lookup(document, "a"), case[1]);
    }
}

test "date emit" {
    var arena = std.heap.ArenaAllocator.init(testing.allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    const document = try parseDocument(allocator, "a: 2004-03-31\n");
    const text = try yaml.dumps(allocator, document);
    try testing.expectEqualStrings("a: 2004-03-31\n", text);
    const round = try parseDocument(allocator, text);
    try testing.expectEqual(yaml.Date{ .year = 2004, .month = 3, .day = 31 }, lookup(round, "a").value.date);
}

fn loadWithArena(allocator: std.mem.Allocator, text: []const u8) !void {
    var arena = std.heap.ArenaAllocator.init(allocator);
    defer arena.deinit();
    _ = try yaml.loads(arena.allocator(), text);
}

fn dumpWithArena(allocator: std.mem.Allocator, text: []const u8) !void {
    var arena = std.heap.ArenaAllocator.init(allocator);
    defer arena.deinit();
    const document = switch (try yaml.loads(arena.allocator(), text)) {
        .document => |value| value,
        .failure => return error.TestUnexpectedResult,
    };
    _ = try yaml.dumps(arena.allocator(), document);
}

test "allocation failures" {
    try std.testing.checkAllAllocationFailures(testing.allocator, loadWithArena, .{"a: 1\nb: [1, 2]\n"});
    try std.testing.checkAllAllocationFailures(testing.allocator, dumpWithArena, .{"a: 1\nb: [1, 2]\n"});
}
