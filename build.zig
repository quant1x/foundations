// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

const std = @import("std");

// Zig 侧的构建入口：暴露模块，并把离线用例挂到 `zig build test`。
// 真实下载用例单独放在 `test-live`，默认不跑。

const TestCase = struct {
    name: []const u8,
    path: []const u8,
    /// 需要 `panshi-wal-reader` 子进程与 `build_options.reader_exe` 的用例。
    wal_reader: bool = false,
};

const offline_tests = [_]TestCase{
    .{ .name = "mpr_flag", .path = "mpr/flag/flag_test.zig" },
    .{ .name = "mpr_argparser_parser", .path = "mpr/argparser/parser_test.zig" },
    .{ .name = "mpr_argparser_complete", .path = "mpr/argparser/complete_test.zig" },
    .{ .name = "mpr_argparser_help", .path = "mpr/argparser/help_test.zig" },
    .{ .name = "mpr_globmatch", .path = "mpr/base/globmatch_test.zig" },
    .{ .name = "mpr_device", .path = "mpr/base/device_test.zig" },
    .{ .name = "panshi_data_zone", .path = "panshi/data/zone_test.zig" },
    .{ .name = "panshi_wal", .path = "panshi/wal/wal_test.zig" },
    .{ .name = "panshi_wal_process", .path = "panshi/wal/wal_process_test.zig", .wal_reader = true },
};

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});

    // labs/atomic: 原子操作陷阱实验, `zig build atomic-lab -Doptimize=ReleaseFast`。
    const atomic_lab = b.addExecutable(.{
        .name = "atomic-lab",
        .root_module = b.createModule(.{
            .root_source_file = b.path("labs/atomic/atomic.zig"),
            .target = target,
            .optimize = optimize,
        }),
    });
    b.installArtifact(atomic_lab);
    const atomic_run = b.addRunArtifact(atomic_lab);
    b.step("atomic-lab", "跑 labs/atomic 的 T1 场景").dependOn(&atomic_run.step);

    // 对外模块：消费者用 `@import("panshi_data")` 等拿到公开声明。
    _ = b.addModule("panshi_data", .{
        .root_source_file = b.path("panshi/data/zone.zig"),
        .target = target,
        .optimize = optimize,
    });
    _ = b.addModule("mpr_flag", .{
        .root_source_file = b.path("mpr/flag/flag.zig"),
        .target = target,
        .optimize = optimize,
    });
    _ = b.addModule("mpr_argparser", .{
        .root_source_file = b.path("mpr/argparser/parser.zig"),
        .target = target,
        .optimize = optimize,
    });
    _ = b.addModule("mpr_globmatch", .{
        .root_source_file = b.path("mpr/base/globmatch.zig"),
        .target = target,
        .optimize = optimize,
    });
    const panshi_wal_module = b.addModule("panshi_wal", .{
        .root_source_file = b.path("panshi/wal/store.zig"),
        .target = target,
        .optimize = optimize,
    });
    _ = b.addModule("mpr_device", .{
        .root_source_file = b.path("mpr/base/device.zig"),
        .target = target,
        .optimize = optimize,
    });

    // WAL 提交基准: `zig build wal-bench -Doptimize=ReleaseFast`，手动跑，不进 test。
    const wal_bench = b.addExecutable(.{
        .name = "panshi-wal-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("panshi/benchmark/wal_bench.zig"),
            .target = target,
            .optimize = optimize,
            .imports = &.{
                .{ .name = "panshi_wal", .module = panshi_wal_module },
            },
        }),
    });
    b.installArtifact(wal_bench);
    const wal_bench_run = b.addRunArtifact(wal_bench);
    b.step("wal-bench", "跑 WAL 提交基准").dependOn(&wal_bench_run.step);

    // 跨进程读者压力的子进程: 路径经 build_options 传给对应用例。
    const wal_reader = b.addExecutable(.{
        .name = "panshi-wal-reader",
        .root_module = b.createModule(.{
            .root_source_file = b.path("panshi/wal/reader_child.zig"),
            .target = target,
            .optimize = optimize,
            .imports = &.{
                .{ .name = "panshi_wal", .module = panshi_wal_module },
            },
        }),
    });
    const wal_reader_options = b.addOptions();
    wal_reader_options.addOptionPath("reader_exe", wal_reader.getEmittedBin());

    const test_step = b.step("test", "运行全部离线用例");
    for (offline_tests) |item| {
        const module = b.createModule(.{
            .root_source_file = b.path(item.path),
            .target = target,
            .optimize = optimize,
        });
        if (item.wal_reader) {
            module.addImport("panshi_wal", panshi_wal_module);
            module.addImport("build_options", wal_reader_options.createModule());
        }
        test_step.dependOn(&b.addRunArtifact(b.addTest(.{
            .name = item.name,
            .root_module = module,
        })).step);
    }

    const live_step = b.step("test-live", "运行真实下载用例（需要网络）");
    live_step.dependOn(&b.addRunArtifact(b.addTest(.{
        .name = "panshi_data_tzdb_live",
        .root_module = b.createModule(.{
            .root_source_file = b.path("panshi/data/tzdb_live_test.zig"),
            .target = target,
            .optimize = optimize,
        }),
    })).step);
}
