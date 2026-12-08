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
    /// 用例直接链接 libc (C ABI / `c_allocator`)。
    libc: bool = false,
    /// 用例链接按 AVX2 + FMA 单独编译的目标文件（双对象路径）。
    avx2_object: bool = false,
};

const offline_tests = [_]TestCase{
    .{ .name = "mpr_flag", .path = "mpr/flag/flag_test.zig" },
    .{ .name = "mpr_argparser_parser", .path = "mpr/argparser/parser_test.zig" },
    .{ .name = "mpr_argparser_complete", .path = "mpr/argparser/complete_test.zig" },
    .{ .name = "mpr_argparser_help", .path = "mpr/argparser/help_test.zig" },
    .{ .name = "mpr_globmatch", .path = "mpr/base/globmatch_test.zig" },
    .{ .name = "mpr_yaml", .path = "mpr/yaml/yaml_test.zig" },
    .{ .name = "mpr_csv", .path = "mpr/csv/csv_test.zig" },
    .{ .name = "mpr_device", .path = "mpr/base/device_test.zig" },
    .{ .name = "mpr_vercmp", .path = "mpr/base/vercmp_test.zig" },
    .{ .name = "mpr_simd", .path = "mpr/simd/simd_test.zig" },
    .{ .name = "mpr_simd_avx2", .path = "mpr/simd/simd_avx2_test.zig", .avx2_object = true },
    .{ .name = "mpr_slab", .path = "mpr/base/slab_test.zig", .libc = true },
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
    _ = b.addModule("mpr_vercmp", .{
        .root_source_file = b.path("mpr/base/vercmp.zig"),
        .target = target,
        .optimize = optimize,
    });
    const mpr_simd_module = b.addModule("mpr_simd", .{
        .root_source_file = b.path("mpr/simd/simd.zig"),
        .target = target,
        .optimize = optimize,
    });
    const slab_module = b.addModule("mpr_slab", .{
        .root_source_file = b.path("mpr/base/slab.zig"),
        .target = target,
        .optimize = optimize,
    });
    const mpr_csv_module = b.addModule("mpr_csv", .{
        .root_source_file = b.path("mpr/csv/csv.zig"),
        .target = target,
        .optimize = optimize,
    });

    // labs/bench/simd: 通用实现与原生加速层的吞吐对比, `zig build simd-bench -Doptimize=ReleaseFast`。
    const simd_bench = b.addExecutable(.{
        .name = "simd-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("labs/bench/simd/simd_bench.zig"),
            .target = target,
            .optimize = optimize,
            .imports = &.{
                .{ .name = "simd", .module = mpr_simd_module },
            },
        }),
    });
    b.installArtifact(simd_bench);
    const simd_bench_run = b.addRunArtifact(simd_bench);
    b.step("simd-bench", "构建并跑 simd 通用/原生吞吐对比").dependOn(&simd_bench_run.step);

    // labs/bench/pool: slab 与 libc malloc 的自计时基准, `zig build slab-bench -Doptimize=ReleaseFast`。
    const slab_bench = b.addExecutable(.{
        .name = "slab-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("labs/bench/pool/slab_bench.zig"),
            .target = target,
            .optimize = optimize,
            .link_libc = true,
            .imports = &.{
                .{ .name = "slab", .module = slab_module },
            },
        }),
    });
    // 一次进程只测一个分配器: 装一份到 zig-out/bin, 每个分配器各起一个进程
    const slab_bench_install = b.addInstallArtifact(slab_bench, .{});
    const slab_bench_step = b.step("slab-bench", "构建并跑 slab / malloc 基准");
    for ([_][]const u8{ "slab", "malloc" }) |allocator_name| {
        const run = b.addRunArtifact(slab_bench);
        run.addArg(allocator_name);
        run.step.dependOn(&slab_bench_install.step);
        slab_bench_step.dependOn(&run.step);
    }

    // 无锁 slab 的 C ABI 动态库: `zig build slab-lib`，供 Python ctypes 加载。
    const slab_lib = b.addLibrary(.{
        .name = "slab",
        .linkage = .dynamic,
        .root_module = b.createModule(.{
            .root_source_file = b.path("mpr/base/slab.zig"),
            .target = target,
            .optimize = optimize,
            .link_libc = true,
        }),
    });
    const installslab_python = b.addInstallArtifact(slab_lib, .{});
    b.step("slab-lib", "构建无锁 slab 的 C ABI 动态库").dependOn(&installslab_python.step);

    // labs/bench/wal: 提交与 checkpoint 基准, `zig build wal-bench -Doptimize=ReleaseFast`，手动跑，不进 test。
    const wal_bench = b.addExecutable(.{
        .name = "panshi-wal-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("labs/bench/wal/wal_bench.zig"),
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

    // labs/bench/csv: CSV 解析与格式化基准, `zig build csv-bench -Doptimize=ReleaseFast`，手动跑，不进 test。
    const csv_bench = b.addExecutable(.{
        .name = "mpr-csv-bench",
        .root_module = b.createModule(.{
            .root_source_file = b.path("labs/bench/csv/csv_bench.zig"),
            .target = target,
            .optimize = optimize,
            .imports = &.{
                .{ .name = "csv", .module = mpr_csv_module },
            },
        }),
    });
    b.installArtifact(csv_bench);
    const csv_bench_run = b.addRunArtifact(csv_bench);
    b.step("csv-bench", "跑 CSV 解析与格式化基准").dependOn(&csv_bench_run.step);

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

    // 双对象路径: AVX2 核按含 avx2 + fma 的 -mcpu 单独编成目标文件, 由用例链接。
    const avx2_object: ?*std.Build.Step.Compile = if (target.result.cpu.arch == .x86_64) blk: {
        const avx2_target = b.resolveTargetQuery(.{
            .cpu_arch = .x86_64,
            .os_tag = target.result.os.tag,
            .abi = target.result.abi,
            .cpu_features_add = std.Target.x86.featureSet(&.{ .avx, .avx2, .fma }),
        });
        break :blk b.addObject(.{
            .name = "mpr_simd_avx2",
            .root_module = b.createModule(.{
                .root_source_file = b.path("mpr/simd/simd_avx2_abi.zig"),
                .target = avx2_target,
                .optimize = optimize,
            }),
        });
    } else null;

    const test_step = b.step("test", "运行全部离线用例");
    for (offline_tests) |item| {
        if (item.avx2_object and avx2_object == null) continue;
        const module = b.createModule(.{
            .root_source_file = b.path(item.path),
            .target = target,
            .optimize = optimize,
            .link_libc = item.libc,
        });
        if (item.avx2_object) module.addObject(avx2_object.?);
        if (item.wal_reader) {
            module.addImport("panshi_wal", panshi_wal_module);
            module.addImport("build_options", wal_reader_options.createModule());
        }
        const artifact = b.addTest(.{
            .name = item.name,
            .root_module = module,
        });
        test_step.dependOn(&b.addRunArtifact(artifact).step);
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
