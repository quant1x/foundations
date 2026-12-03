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

pub fn swizzle(a: anytype, idx: @Vector(lanes(simd.scalarOf(@TypeOf(a))), u32)) @TypeOf(a) {
    if (comptime backend == .avx2) {
        if (comptime simd.scalarOf(@TypeOf(a)) == f32) return x86.swizzle32(a, idx);
        return x86.swizzle64(a, idx);
    }
    if (comptime backend == .neon) {
        if (comptime simd.scalarOf(@TypeOf(a)) == f32) return arm.swizzle32(a, idx);
        return arm.swizzle64(a, idx);
    }
    return simd.swizzle(a, idx);
}

// --- 超越函数: 原生宽度下的 common 多项式实现 ---
pub fn exp(a: anytype) @TypeOf(a) {
    return simd.exp(a);
}
pub fn exp2(a: anytype) @TypeOf(a) {
    return simd.exp2(a);
}
pub fn exp10(a: anytype) @TypeOf(a) {
    return simd.exp10(a);
}
pub fn expm1(a: anytype) @TypeOf(a) {
    return simd.expm1(a);
}
pub fn log(a: anytype) @TypeOf(a) {
    return simd.log(a);
}
pub fn log2(a: anytype) @TypeOf(a) {
    return simd.log2(a);
}
pub fn log10(a: anytype) @TypeOf(a) {
    return simd.log10(a);
}
pub fn log1p(a: anytype) @TypeOf(a) {
    return simd.log1p(a);
}
pub fn pow(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return simd.pow(a, b);
}
pub fn cbrt(a: anytype) @TypeOf(a) {
    return simd.cbrt(a);
}
pub fn sin(a: anytype) @TypeOf(a) {
    return simd.sin(a);
}
pub fn cos(a: anytype) @TypeOf(a) {
    return simd.cos(a);
}
pub const Sincos = simd.Sincos;
pub fn sincos(a: anytype) Sincos(@TypeOf(a)) {
    return simd.sincos(a);
}
pub fn tan(a: anytype) @TypeOf(a) {
    return simd.tan(a);
}
pub fn asin(a: anytype) @TypeOf(a) {
    return simd.asin(a);
}
pub fn acos(a: anytype) @TypeOf(a) {
    return simd.acos(a);
}
pub fn atan(a: anytype) @TypeOf(a) {
    return simd.atan(a);
}
pub fn atan2(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return simd.atan2(a, b);
}
pub fn sinh(a: anytype) @TypeOf(a) {
    return simd.sinh(a);
}
pub fn cosh(a: anytype) @TypeOf(a) {
    return simd.cosh(a);
}
pub fn tanh(a: anytype) @TypeOf(a) {
    return simd.tanh(a);
}
pub fn asinh(a: anytype) @TypeOf(a) {
    return simd.asinh(a);
}
pub fn acosh(a: anytype) @TypeOf(a) {
    return simd.acosh(a);
}
pub fn atanh(a: anytype) @TypeOf(a) {
    return simd.atanh(a);
}
pub fn erf(a: anytype) @TypeOf(a) {
    return simd.erf(a);
}
pub fn erfc(a: anytype) @TypeOf(a) {
    return simd.erfc(a);
}
pub fn tgamma(a: anytype) @TypeOf(a) {
    return simd.tgamma(a);
}
pub fn lgamma(a: anytype) @TypeOf(a) {
    return simd.lgamma(a);
}

// --- 比较 / 选择 / 转换: 原生宽度, LLVM 选 vcmpps / vblendvps / vcvttps2dq 等 ---
pub fn eq(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.eq(a, b);
}
pub fn neq(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.neq(a, b);
}
pub fn lt(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.lt(a, b);
}
pub fn le(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.le(a, b);
}
pub fn gt(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.gt(a, b);
}
pub fn ge(a: anytype, b: @TypeOf(a)) simd.BoolOf(@TypeOf(a)) {
    return simd.ge(a, b);
}
pub fn select(cond: anytype, a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return simd.select(cond, a, b);
}
pub fn batchCast(comptime U: type, a: anytype) @Vector(lanes(simd.scalarOf(@TypeOf(a))), U) {
    return simd.batchCast(U, a);
}
