// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 双对象用例：基线的用例二进制 + 按 AVX2 + FMA 单独编译的目标文件。
//!
//! 目标文件由 `build.zig` 的 `mpr_simd_avx2` 产出并链进本用例；不支持 AVX2 的机器上整条
//! 用例跳过，所以它不会在别的架构上执行到非法指令。

const std = @import("std");
const simd = @import("simd.zig");
const generic = @import("simd_generic.zig");
const avx2 = @import("simd_avx2.zig");

const N = 8;
const F32 = @Vector(N, f32);

const a = [N]f32{ 0.5, -1.25, 3, 1e-8, -7.5, 2.25, 1e8, 0 };
const b = [N]f32{ 1.5, 2, -0.5, 3, 0.25, -4, 1e-8, 1 };
const c = [N]f32{ 0.25, -1, 2, 0.5, 1, 3, -2.5, 0.75 };

test "AVX2 目标文件与通用实现一致" {
    if (simd.hostBackend() != .avx2) return error.SkipZigTest;

    const av: F32 = a;
    const bv: F32 = b;
    const cv: F32 = c;

    var got: [N]f32 = undefined;
    avx2.simd_avx2_add_f32(&got, &a, &b, N);
    try std.testing.expectEqual(generic.add(av, bv), @as(F32, got));

    avx2.simd_avx2_mul_f32(&got, &a, &b, N);
    try std.testing.expectEqual(generic.mul(av, bv), @as(F32, got));

    avx2.simd_avx2_fma_f32(&got, &a, &b, &c, N);
    try std.testing.expectEqual(generic.fma(av, bv, cv), @as(F32, got));

    avx2.simd_avx2_min_f32(&got, &a, &b, N);
    try std.testing.expectEqual(generic.min(av, bv), @as(F32, got));

    // 近似倒数平方根: 正数域上与精确值的相对误差在用例口径内(负数/零会得到 NaN/inf)
    const pos = [N]f32{ 0.5, 1.25, 3, 1e-8, 7.5, 2.25, 1e8, 0.25 };
    avx2.simd_avx2_rsqrt_f32(&got, &pos, N);
    const exact: [N]f32 = generic.rsqrt(@as(F32, pos));
    for (0..N) |i| {
        const scale = @abs(exact[i]);
        try std.testing.expect(@abs(got[i] - exact[i]) <= 1.5e-3 * scale);
    }

    // 归约: 批次顺序由实现决定, 只核对相对误差
    const sum = avx2.simd_avx2_reduce_add_f32(&a, N);
    var want: f32 = 0;
    for (a) |v| want += v;
    try std.testing.expect(@abs(sum - want) <= 1e-5 * @abs(want));
}

test "函数表注入后公开入口走 AVX2 核" {
    if (simd.hostBackend() != .avx2) return error.SkipZigTest;
    avx2.install();
    try std.testing.expect(simd.abiActive());
    try std.testing.expect(simd.abiCovers(F32));

    const av: F32 = a;
    const bv: F32 = b;
    const cv: F32 = c;

    try std.testing.expectEqual(generic.add(av, bv), simd.add(av, bv));
    try std.testing.expectEqual(generic.mul(av, bv), simd.mul(av, bv));
    try std.testing.expectEqual(generic.fma(av, bv, cv), simd.fma(av, bv, cv));
    try std.testing.expectEqual(generic.min(av, bv), simd.min(av, bv));

    const pos = [N]f32{ 0.5, 1.25, 3, 1e-8, 7.5, 2.25, 1e8, 0.25 };
    const pv: F32 = pos;
    const approx: [N]f32 = simd.rsqrtApprox(pv);
    const exact: [N]f32 = generic.rsqrt(pv);
    for (0..N) |i| {
        try std.testing.expect(@abs(approx[i] - exact[i]) <= 1.5e-3 * @abs(exact[i]));
    }

    const sum = simd.reduceAdd(av);
    var want: f32 = 0;
    for (a) |v| want += v;
    try std.testing.expect(@abs(sum - want) <= 1e-5 * @abs(want));
}
