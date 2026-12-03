// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 原生加速层的用例: 在支持的架构上与通用实现逐 lane 对齐.

const std = @import("std");
const native = @import("native.zig");
const simd = @import("simd.zig");

test "native f32 / f64 core" {
    const n = native.lanes(f32);
    const B = native.Batch(f32);
    var left: [n]f32 = undefined;
    var right: [n]f32 = undefined;
    for (0..n) |i| {
        left[i] = @as(f32, @floatFromInt(i + 1)) * 0.25;
        right[i] = @as(f32, @floatFromInt(i + 2)) * 0.5;
    }
    const a: B = left;
    const b: B = right;

    const sum = native.add(a, b);
    const diff = native.sub(a, b);
    const prod = native.mul(a, b);
    const quot = native.div(a, b);
    const fused = native.fma(a, b, a);
    try std.testing.expectEqual(simd.add(a, b), sum);
    try std.testing.expectEqual(simd.sub(a, b), diff);
    try std.testing.expectEqual(simd.mul(a, b), prod);
    try std.testing.expectEqual(simd.div(a, b), quot);
    try std.testing.expectEqual(simd.fma(a, b, a), fused);
    try std.testing.expectEqual(simd.sqrt(a), native.sqrt(a));
    try std.testing.expectEqual(simd.min(a, b), native.min(a, b));
    try std.testing.expectEqual(simd.max(a, b), native.max(a, b));
    try std.testing.expectEqual(simd.abs(native.sub(a, b)), native.abs(native.sub(a, b)));
    try std.testing.expectEqual(simd.reduceAdd(a), native.reduceAdd(a));

    const approx = native.rsqrt(a);
    const rcp = native.reciprocal(a);
    inline for (0..n) |i| {
        const exact = 1.0 / @sqrt(a[i]);
        try std.testing.expect(@abs(approx[i] - exact) / exact < 1.5e-3);
        const exact_rcp = 1.0 / a[i];
        try std.testing.expect(@abs(rcp[i] - exact_rcp) / exact_rcp < 1.5e-3);
    }

    var buffer: [n]f32 = undefined;
    native.store(B, &buffer, a);
    try std.testing.expectEqualSlices(f32, left[0..], buffer[0..]);
    const loaded = native.load(B, &buffer);
    try std.testing.expectEqual(a, loaded);

    try std.testing.expectEqual(simd.exp(a), native.exp(a));
    try std.testing.expectEqual(simd.log(a), native.log(a));
    try std.testing.expectEqual(simd.sin(a), native.sin(a));
    try std.testing.expectEqual(simd.select(simd.lt(a, b), a, b), native.select(native.lt(a, b), a, b));

    var idx_array: [n]u32 = undefined;
    for (0..n) |i| idx_array[i] = @intCast((i * 3 + 1) % n);
    const idx: @Vector(n, u32) = idx_array;
    try std.testing.expectEqual(simd.swizzle(a, idx), native.swizzle(a, idx));

    const D = native.Batch(f64);
    const dn = native.lanes(f64);
    var dl: [dn]f64 = undefined;
    var dr: [dn]f64 = undefined;
    for (0..dn) |i| {
        dl[i] = @as(f64, @floatFromInt(i + 1)) * 0.25;
        dr[i] = @as(f64, @floatFromInt(i + 2)) * 0.5;
    }
    const da: D = dl;
    const db: D = dr;
    try std.testing.expectEqual(simd.add(da, db), native.add(da, db));
    try std.testing.expectEqual(simd.mul(da, db), native.mul(da, db));
    try std.testing.expectEqual(simd.min(da, db), native.min(da, db));
    try std.testing.expectEqual(simd.max(da, db), native.max(da, db));
    try std.testing.expectEqual(simd.reduceAdd(da), native.reduceAdd(da));
    var didx_array: [dn]u32 = undefined;
    for (0..dn) |i| didx_array[i] = @intCast((i * 3 + 1) % dn);
    const didx: @Vector(dn, u32) = didx_array;
    try std.testing.expectEqual(simd.swizzle(da, didx), native.swizzle(da, didx));
}
