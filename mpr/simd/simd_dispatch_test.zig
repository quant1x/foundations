// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 分派入口与通用实现的用例: 命中 AVX2 / NEON 时走原生核, 其余回落通用实现,
//! 两条路径逐 lane 对齐; 近似指令 (`rsqrt` / `reciprocal`) 按 1.5e-3 比对。

const std = @import("std");
const simd = @import("simd.zig");
const generic = @import("simd_generic.zig");

test "分派入口 f32 / f64 与通用实现对齐" {
    const n = 8;
    const B = @Vector(n, f32);
    var left: [n]f32 = undefined;
    var right: [n]f32 = undefined;
    for (0..n) |i| {
        left[i] = @as(f32, @floatFromInt(i + 1)) * 0.25;
        right[i] = @as(f32, @floatFromInt(i + 2)) * 0.5;
    }
    const a: B = left;
    const b: B = right;

    try std.testing.expectEqual(generic.add(a, b), simd.add(a, b));
    try std.testing.expectEqual(generic.sub(a, b), simd.sub(a, b));
    try std.testing.expectEqual(generic.mul(a, b), simd.mul(a, b));
    try std.testing.expectEqual(generic.div(a, b), simd.div(a, b));
    try std.testing.expectEqual(generic.fma(a, b, a), simd.fma(a, b, a));
    try std.testing.expectEqual(generic.sqrt(a), simd.sqrt(a));
    try std.testing.expectEqual(generic.min(a, b), simd.min(a, b));
    try std.testing.expectEqual(generic.max(a, b), simd.max(a, b));
    try std.testing.expectEqual(generic.abs(generic.sub(a, b)), simd.abs(generic.sub(a, b)));
    try std.testing.expectEqual(generic.reduceAdd(a), simd.reduceAdd(a));
    try std.testing.expectEqual(generic.exp(a), simd.exp(a));
    try std.testing.expectEqual(generic.log(a), simd.log(a));
    try std.testing.expectEqual(generic.sin(a), simd.sin(a));
    try std.testing.expectEqual(generic.select(generic.lt(a, b), a, b), simd.select(generic.lt(a, b), a, b));

    try std.testing.expectEqual(generic.rsqrt(a), simd.rsqrt(a));
    try std.testing.expectEqual(generic.reciprocal(a), simd.reciprocal(a));

    const approx = simd.rsqrtApprox(a);
    const rcp = simd.reciprocalApprox(a);
    inline for (0..n) |i| {
        const exact = 1.0 / @sqrt(a[i]);
        try std.testing.expect(@abs(approx[i] - exact) / exact < 1.5e-3);
        const exact_rcp = 1.0 / a[i];
        try std.testing.expect(@abs(rcp[i] - exact_rcp) / exact_rcp < 1.5e-3);
    }

    var buffer: [n]f32 = undefined;
    simd.store(B, &buffer, a);
    try std.testing.expectEqualSlices(f32, left[0..], buffer[0..]);
    try std.testing.expectEqual(a, simd.load(B, &buffer));

    var idx_array: [n]u32 = undefined;
    for (0..n) |i| idx_array[i] = @intCast((i * 3 + 1) % n);
    const idx: @Vector(n, u32) = idx_array;
    try std.testing.expectEqual(generic.swizzle(a, idx), simd.swizzle(a, idx));

    const dn = 4;
    const D = @Vector(dn, f64);
    var dl: [dn]f64 = undefined;
    var dr: [dn]f64 = undefined;
    for (0..dn) |i| {
        dl[i] = @as(f64, @floatFromInt(i + 1)) * 0.25;
        dr[i] = @as(f64, @floatFromInt(i + 2)) * 0.5;
    }
    const da: D = dl;
    const db: D = dr;
    try std.testing.expectEqual(generic.add(da, db), simd.add(da, db));
    try std.testing.expectEqual(generic.mul(da, db), simd.mul(da, db));
    try std.testing.expectEqual(generic.min(da, db), simd.min(da, db));
    try std.testing.expectEqual(generic.max(da, db), simd.max(da, db));
    try std.testing.expectEqual(generic.reduceAdd(da), simd.reduceAdd(da));
    var didx_array: [dn]u32 = undefined;
    for (0..dn) |i| didx_array[i] = @intCast((i * 3 + 1) % dn);
    const didx: @Vector(dn, u32) = didx_array;
    try std.testing.expectEqual(generic.swizzle(da, didx), simd.swizzle(da, didx));
}
