// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr.csv` 基准的 Zig 侧: 同一份语料上与只看标准库的基线对比。
//!
//! 运行: `zig build csv-bench -Doptimize=ReleaseFast`
//! 每个场景先预热一次, 再重复 `repeats` 次取中位数; 结果只在本机同一天内可比。
//!
//! Zig 主流的几个 CSV 包停在 0.11 / 0.12, 与 0.17 的 `std.Io` 与 Reader API 不兼容,
//! 因此对照侧是只用 `std.mem` 的按字节切分(不还原 `""`, 不去 BOM), 作为生态里"自己写"的成本下限。
//! `loads_into` 无对应实现, 只测本仓。

const std = @import("std");
const csv = @import("csv");

const repeats = 99;
const corpus_path = "labs/bench/csv/corpus.csv";
const want_rows = 5000;

fn now(io: std.Io) i96 {
    return std.Io.Clock.now(.awake, io).nanoseconds;
}

fn seconds(elapsed: i96) f64 {
    return @as(f64, @floatFromInt(elapsed)) / 1e9;
}

fn median(samples: *[repeats]f64) f64 {
    std.mem.sort(f64, samples, {}, std.sort.asc(f64));
    return samples[repeats / 2];
}

fn report(scene: []const u8, lib: []const u8, rows: usize, fields: usize, bytes: usize, elapsed: f64) void {
    std.debug.print("scene={s} lib={s} rows={d} fields={d} bytes={d} med_ms={d:.3} mib_per_sec={d:.2} ns_per_row={d:.1}\n", .{
        scene,
        lib,
        rows,
        fields,
        bytes,
        elapsed * 1000.0,
        @as(f64, @floatFromInt(bytes)) / 1048576.0 / elapsed,
        elapsed * 1e9 / @as(f64, @floatFromInt(rows)),
    });
}

fn rowsOf(result: csv.ParseResult) !csv.Rows {
    return switch (result) {
        .rows => |rows| rows,
        .failure => error.CorpusParseFailed,
    };
}

fn firstField(fields: []const []const u8) anyerror![]const u8 {
    return fields[0];
}

/// 标准库基线: 只用 `std.mem` 按引号状态切分, 不还原 `""`、不去 BOM。
fn stdmemLoads(allocator: std.mem.Allocator, text: []const u8) ![][]const []const u8 {
    var rows = std.ArrayList([]const []const u8).empty;
    var fields = std.ArrayList([]const u8).empty;
    var start: usize = 0;
    var index: usize = 0;
    var quoted = false;
    while (index < text.len) : (index += 1) {
        const byte = text[index];
        if (quoted) {
            if (byte == '"') {
                if (index + 1 < text.len and text[index + 1] == '"') {
                    index += 1;
                } else {
                    quoted = false;
                }
            }
            continue;
        }
        switch (byte) {
            '"' => quoted = true,
            ',' => {
                try fields.append(allocator, text[start..index]);
                start = index + 1;
            },
            '\r', '\n' => {
                try fields.append(allocator, text[start..index]);
                try rows.append(allocator, try fields.toOwnedSlice(allocator));
                fields = .empty;
                if (byte == '\r' and index + 1 < text.len and text[index + 1] == '\n') index += 1;
                start = index + 1;
            },
            else => {},
        }
    }
    return rows.toOwnedSlice(allocator);
}

/// 标准库基线: 最小必要加引号 + `""` 转义, 行尾 LF。
fn stdmemDumps(allocator: std.mem.Allocator, rows: csv.Rows) ![]const u8 {
    var out = std.ArrayList(u8).empty;
    for (rows) |row| {
        for (row, 0..) |cell, index| {
            if (index > 0) try out.append(allocator, ',');
            if (std.mem.indexOfAny(u8, cell, ",\"\r\n") == null) {
                try out.appendSlice(allocator, cell);
                continue;
            }
            try out.append(allocator, '"');
            for (cell) |byte| {
                if (byte == '"') try out.append(allocator, '"');
                try out.append(allocator, byte);
            }
            try out.append(allocator, '"');
        }
        try out.append(allocator, '\n');
    }
    return out.toOwnedSlice(allocator);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const page = std.heap.page_allocator;
    const data = try std.Io.Dir.cwd().readFileAlloc(io, corpus_path, page, .limited(16 << 20));
    defer page.free(data);

    var arena = std.heap.ArenaAllocator.init(page);
    defer arena.deinit();
    const rows = try rowsOf(try csv.loads(arena.allocator(), data));
    const fields = rows[0].len;
    if (rows.len != want_rows) return error.CorpusShapeChanged;

    var samples: [repeats]f64 = undefined;
    for (&samples) |*sample| {
        var round = std.heap.ArenaAllocator.init(page);
        defer round.deinit();
        const begin = now(io);
        const parsed = try rowsOf(try csv.loads(round.allocator(), data));
        const elapsed = now(io) - begin;
        std.mem.doNotOptimizeAway(parsed.len);
        sample.* = seconds(elapsed);
    }
    report("loads", "mpr", rows.len, fields, data.len, median(&samples));

    for (&samples) |*sample| {
        var round = std.heap.ArenaAllocator.init(page);
        defer round.deinit();
        const begin = now(io);
        const parsed = try stdmemLoads(round.allocator(), data);
        const elapsed = now(io) - begin;
        std.mem.doNotOptimizeAway(parsed.len);
        sample.* = seconds(elapsed);
    }
    report("loads", "stdmem", rows.len, fields, data.len, median(&samples));

    const cells = try arena.allocator().alloc(csv.CellRow, rows.len);
    for (rows, 0..) |row, index| {
        const line = try arena.allocator().alloc(csv.Cell, row.len);
        for (row, 0..) |field, column| line[column] = .{ .text = field };
        cells[index] = line;
    }
    const encoded = switch (try csv.dumps(arena.allocator(), cells, .{})) {
        .text => |text| text,
        .failure => return error.CorpusDumpFailed,
    };

    for (&samples) |*sample| {
        var round = std.heap.ArenaAllocator.init(page);
        defer round.deinit();
        const begin = now(io);
        const dumped = try csv.dumps(round.allocator(), cells, .{});
        const elapsed = now(io) - begin;
        switch (dumped) {
            .text => |text| std.mem.doNotOptimizeAway(text.len),
            .failure => return error.CorpusDumpFailed,
        }
        sample.* = seconds(elapsed);
    }
    report("dumps", "mpr", rows.len, fields, encoded.len, median(&samples));

    for (&samples) |*sample| {
        var round = std.heap.ArenaAllocator.init(page);
        defer round.deinit();
        const begin = now(io);
        const text = try stdmemDumps(round.allocator(), rows);
        const elapsed = now(io) - begin;
        std.mem.doNotOptimizeAway(text.len);
        sample.* = seconds(elapsed);
    }
    report("dumps", "stdmem", rows.len, fields, encoded.len, median(&samples));

    for (&samples) |*sample| {
        var round = std.heap.ArenaAllocator.init(page);
        defer round.deinit();
        const begin = now(io);
        const built = try csv.loadsInto([]const u8, round.allocator(), data, firstField, .{});
        const elapsed = now(io) - begin;
        switch (built) {
            .rows => |table| std.mem.doNotOptimizeAway(table.len),
            .failure => return error.CorpusProgressFailed,
        }
        sample.* = seconds(elapsed);
    }
    report("loads_into", "mpr", rows.len, fields, data.len, median(&samples));
}
