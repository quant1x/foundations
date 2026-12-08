// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr.csv` 基准的 Zig 侧: 同一份语料上的解析、格式化与零拷贝行构造。
//!
//! 运行: `zig build csv-bench -Doptimize=ReleaseFast`
//! 每个场景先预热一次, 再重复 `repeats` 次取中位数; 结果只在本机同一天内可比。

const std = @import("std");
const csv = @import("csv");

const repeats = 9;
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

fn report(scene: []const u8, rows: usize, fields: usize, bytes: usize, elapsed: f64) void {
    std.debug.print("scene={s} rows={d} fields={d} bytes={d} med_ms={d:.3} mib_per_sec={d:.2} ns_per_row={d:.1}\n", .{
        scene,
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
    report("loads", rows.len, fields, data.len, median(&samples));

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
    report("dumps", rows.len, fields, encoded.len, median(&samples));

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
    report("loads_into", rows.len, fields, data.len, median(&samples));
}
