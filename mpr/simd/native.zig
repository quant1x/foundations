// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 原生宽度 SIMD 加速层: 按目标架构选择 AVX2 / NEON 核。
//!
//! 通用 `@Vector` 实现 (`simd.zig`) 继续作为无语义差异的兜底; 这里只覆盖
//! 已迁移的热点运算。未迁移的函数直接回落通用实现, 调用方无需区分。

const std = @import("std");
const builtin = @import("builtin");
const simd = @import("simd.zig");
const x86 = @import("native_x86.zig");
const arm = @import("native_arm.zig");

pub const Backend = enum {
    avx2,
    neon,
    generic,
};

pub const backend: Backend = blk: {
    if (builtin.cpu.arch == .x86_64 and std.Target.x86.featureSetHas(builtin.cpu.features, .avx2)) break :blk .avx2;
    if (builtin.cpu.arch == .aarch64 and std.Target.aarch64.featureSetHas(builtin.cpu.features, .neon)) break :blk .neon;
    break :blk .generic;
};

/// 当前架构下的原生 lane 数。
pub fn lanes(comptime T: type) comptime_int {
    return switch (T) {
        f32 => switch (backend) {
            .avx2 => 8,
            .neon => 4,
            .generic => 4,
        },
        f64 => switch (backend) {
            .avx2 => 4,
            .neon => 2,
            .generic => 2,
        },
        else => @compileError("native only supports f32 / f64"),
    };
}

pub fn Batch(comptime T: type) type {
    return @Vector(lanes(T), T);
}

pub fn add(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.add(a, b);
    if (comptime backend == .neon) return arm.add(a, b);
    return simd.add(a, b);
}

pub fn sub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.sub(a, b);
    if (comptime backend == .neon) return arm.sub(a, b);
    return simd.sub(a, b);
}

pub fn mul(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.mul(a, b);
    if (comptime backend == .neon) return arm.mul(a, b);
    return simd.mul(a, b);
}

pub fn div(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.div(a, b);
    if (comptime backend == .neon) return arm.div(a, b);
    return simd.div(a, b);
}

pub fn fma(a: anytype, b: @TypeOf(a), c: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.fma(a, b, c);
    if (comptime backend == .neon) return arm.fma(a, b, c);
    return simd.fma(a, b, c);
}

pub fn sqrt(a: anytype) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.sqrt(a);
    if (comptime backend == .neon) return arm.sqrt(a);
    return simd.sqrt(a);
}

/// 近似平方根倒数: AVX2 `vrsqrtps` / NEON `frsqrte`; 通用后端用精确值。
pub fn rsqrt(a: anytype) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.rsqrt(a);
    if (comptime backend == .neon) return arm.rsqrt(a);
    return simd.rsqrt(a);
}

/// 近似倒数: AVX2 `vrcpps` / NEON `frecpe`; 通用后端用精确值。
pub fn reciprocal(a: anytype) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.reciprocal(a);
    if (comptime backend == .neon) return arm.reciprocal(a);
    return simd.reciprocal(a);
}

pub fn min(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.min(a, b);
    if (comptime backend == .neon) return arm.min(a, b);
    return simd.min(a, b);
}

pub fn max(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.max(a, b);
    if (comptime backend == .neon) return arm.max(a, b);
    return simd.max(a, b);
}

pub fn abs(a: anytype) @TypeOf(a) {
    if (comptime backend == .avx2) return x86.abs(a);
    if (comptime backend == .neon) return arm.abs(a);
    return simd.abs(a);
}

pub fn reduceAdd(a: anytype) @typeInfo(@TypeOf(a)).vector.child {
    if (comptime backend == .avx2) return x86.reduceAdd(a);
    if (comptime backend == .neon) return arm.reduceAdd(a);
    return simd.reduceAdd(a);
}

pub fn load(comptime B: type, p: [*]const @typeInfo(B).vector.child) B {
    if (comptime backend == .avx2) return x86.load(B, p);
    if (comptime backend == .neon) return arm.load(B, p);
    return simd.load(B, p);
}

pub fn store(comptime B: type, p: [*]@typeInfo(B).vector.child, v: B) void {
    if (comptime backend == .avx2) return x86.store(B, p, v);
    if (comptime backend == .neon) return arm.store(B, p, v);
    simd.store(B, p, v);
}
