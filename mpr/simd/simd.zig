// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! SIMD batch 原语: 对外只有这一个入口。
//!
//! 已迁移的热点运算按目标架构走 AVX2 (`simd_amd64.zig`) / NEON (`simd_arm64.zig`) 核,
//! 其余运算与未命中架构的构建回落 `simd_generic.zig` 的通用 `@Vector` 实现。
//! 两条路径逐 lane 语义相同, 调用方无需区分; 需要对照通用实现时用 `simd.generic`。

const std = @import("std");
const builtin = @import("builtin");
const g = @import("simd_generic.zig");
const amd64 = @import("simd_amd64.zig");
const arm64 = @import("simd_arm64.zig");
const cpu = @import("simd_cpu.zig");
const abi = @import("simd_abi.zig");

pub const Backend = cpu.Backend;

pub const backend: Backend = blk: {
    if (builtin.cpu.arch == .x86_64 and std.Target.x86.featureSetHas(builtin.cpu.features, .avx2)) break :blk .avx2;
    if (builtin.cpu.arch == .aarch64 and std.Target.aarch64.featureSetHas(builtin.cpu.features, .neon)) break :blk .neon;
    break :blk .generic;
};

/// 本机运行期支持的内核; 首次调用做 CPUID 与 XGETBV, 之后读缓存。
pub fn hostBackend() Backend {
    return cpu.hostBackend();
}

/// 本机是否支持构建里编入的原生核。
///
/// 按目标机编译时恒为 true; 把带 AVX2 的产物分发到老机器时为 false, 此时应当拒绝进入
/// 原生核, 而不是等执行到非法指令。
pub fn hostSupportsBackend() bool {
    return backend == .generic or cpu.hostBackend() == backend;
}

/// 当前架构下的原生 lane 数; 原生核只覆盖 f32 / f64, 其余类型按通用宽度返回。
///
/// x86_64 上固定取 AVX2 的宽度(f32 8 / f64 4), 与双对象表里的核一致 —— 基线构建
/// 也用这个宽度跑通用实现, 这样运行期换核不会改变对外的 `@Vector` 类型。
pub fn lanes(comptime T: type) comptime_int {
    const x86 = builtin.cpu.arch == .x86_64;
    return switch (T) {
        f32 => if (x86) 8 else 4,
        f64 => if (x86) 4 else 2,
        else => 4,
    };
}

/// 双对象路径的函数指针表; 由消费方在启动时注入, 只读一次。
var active_abi: ?*const abi.Table = null;

/// 注入/清除 AVX2 目标文件导出的函数表。
///
/// 只应在启动阶段调用一次, 之后不再改; 表本身由目标文件静态持有, 生命周期长于本模块。
pub fn setAbi(table: ?*const abi.Table) void {
    active_abi = table;
}

/// 双对象路径当前是否可用(表已注入且本机支持 AVX2)。
pub fn abiActive() bool {
    return active_abi != null and cpu.hostBackend() == .avx2;
}

/// 给定批次是否由双对象表接管(表已注入、本机支持 AVX2、且类型在表的覆盖范围内)。
pub fn abiCovers(comptime B: type) bool {
    if (comptime !abiEligible(B)) return false;
    return activeTable() != null;
}

/// 表里的核只覆盖 x86_64 上 f32 的 8 lane 批次。
fn abiEligible(comptime B: type) bool {
    return comptime builtin.cpu.arch == .x86_64 and g.scalarOf(B) == f32 and g.lanesOf(B) == 8;
}

/// 取可用的表; 本机不支持 AVX2 时返回 null, 调用方回落到通用实现。
fn activeTable() ?*const abi.Table {
    const table = active_abi orelse return null;
    if (cpu.hostBackend() != .avx2) return null;
    return table;
}

/// 原生核只覆盖 f32 / f64 的原生宽度; 其余类型与宽度走通用实现。
fn useNative(comptime B: type) bool {
    if (comptime backend == .generic) return false;
    const T = g.scalarOf(B);
    if (comptime T != f32 and T != f64) return false;
    return g.lanesOf(B) == lanes(T);
}

pub fn add(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.add(a, b);
        return arm64.add(a, b);
    }
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| {
            var out: B = undefined;
            table.add_f32(@ptrCast(&out), @ptrCast(&a), @ptrCast(&b), lanes(f32));
            return out;
        }
    }
    return g.add(a, b);
}

pub fn sub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.sub(a, b);
        return arm64.sub(a, b);
    }
    return g.sub(a, b);
}

pub fn mul(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.mul(a, b);
        return arm64.mul(a, b);
    }
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| {
            var out: B = undefined;
            table.mul_f32(@ptrCast(&out), @ptrCast(&a), @ptrCast(&b), lanes(f32));
            return out;
        }
    }
    return g.mul(a, b);
}

pub fn div(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.div(a, b);
        return arm64.div(a, b);
    }
    return g.div(a, b);
}

pub fn fma(a: anytype, b: @TypeOf(a), c: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.fma(a, b, c);
        return arm64.fma(a, b, c);
    }
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| {
            var out: B = undefined;
            table.fma_f32(@ptrCast(&out), @ptrCast(&a), @ptrCast(&b), @ptrCast(&c), lanes(f32));
            return out;
        }
    }
    return g.fma(a, b, c);
}

pub fn sqrt(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.sqrt(a);
        return arm64.sqrt(a);
    }
    return g.sqrt(a);
}

pub fn rsqrt(a: anytype) @TypeOf(a) {
    return g.rsqrt(a);
}

pub fn reciprocal(a: anytype) @TypeOf(a) {
    return g.reciprocal(a);
}

/// 平方根倒数的近似值: AVX2 `vrsqrtps` / NEON `frsqrte`; 通用后端退回精确实现。
pub fn rsqrtApprox(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.rsqrt(a);
        return arm64.rsqrt(a);
    }
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| {
            var out: B = undefined;
            table.rsqrt_f32(@ptrCast(&out), @ptrCast(&a), lanes(f32));
            return out;
        }
    }
    return g.rsqrt(a);
}

/// 倒数的近似值: AVX2 `vrcpps` / NEON `frecpe`; 通用后端退回精确实现。
pub fn reciprocalApprox(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.reciprocal(a);
        return arm64.reciprocal(a);
    }
    return g.reciprocal(a);
}

/// min / max 用通用 select 实现: 基准显示内联汇编的屏障反而更慢,
/// 且能保持 xsimd「NaN 返回第一个参数」的语义.
pub fn min(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| {
            var out: B = undefined;
            table.min_f32(@ptrCast(&out), @ptrCast(&a), @ptrCast(&b), lanes(f32));
            return out;
        }
    }
    return g.min(a, b);
}

pub fn max(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return g.max(a, b);
}

pub fn abs(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.abs(a);
        return arm64.abs(a);
    }
    return g.abs(a);
}

pub fn reduceAdd(a: anytype) @typeInfo(@TypeOf(a)).vector.child {
    const B = @TypeOf(a);
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.reduceAdd(a);
        return arm64.reduceAdd(a);
    }
    if (comptime abiEligible(B)) {
        if (activeTable()) |table| return table.reduce_add_f32(@ptrCast(&a), lanes(f32));
    }
    return g.reduceAdd(a);
}

pub fn load(comptime B: type, p: [*]const @typeInfo(B).vector.child) B {
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.load(B, p);
        return arm64.load(B, p);
    }
    return g.load(B, p);
}

pub fn store(comptime B: type, p: [*]@typeInfo(B).vector.child, v: B) void {
    if (comptime useNative(B)) {
        if (comptime backend == .avx2) return amd64.store(B, p, v);
        return arm64.store(B, p, v);
    }
    g.store(B, p, v);
}

pub fn swizzle(a: anytype, indices: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const I = @TypeOf(indices);
    if (comptime useNative(B) and g.scalarOf(I) == u32 and g.lanesOf(I) == g.lanesOf(B)) {
        if (comptime backend == .avx2) {
            if (comptime g.scalarOf(B) == f32) return amd64.swizzle32(a, indices);
            return amd64.swizzle64(a, indices);
        }
        if (comptime g.scalarOf(B) == f32) return arm64.swizzle32(a, indices);
        return arm64.swizzle64(a, indices);
    }
    return g.swizzle(a, indices);
}

// --- 超越函数: 原生宽度下的 common 多项式实现 ---
pub fn exp(a: anytype) @TypeOf(a) {
    return g.exp(a);
}
pub fn exp2(a: anytype) @TypeOf(a) {
    return g.exp2(a);
}
pub fn exp10(a: anytype) @TypeOf(a) {
    return g.exp10(a);
}
pub fn expm1(a: anytype) @TypeOf(a) {
    return g.expm1(a);
}
pub fn log(a: anytype) @TypeOf(a) {
    return g.log(a);
}
pub fn log2(a: anytype) @TypeOf(a) {
    return g.log2(a);
}
pub fn log10(a: anytype) @TypeOf(a) {
    return g.log10(a);
}
pub fn log1p(a: anytype) @TypeOf(a) {
    return g.log1p(a);
}
pub fn pow(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return g.pow(a, b);
}
pub fn cbrt(a: anytype) @TypeOf(a) {
    return g.cbrt(a);
}
pub fn sin(a: anytype) @TypeOf(a) {
    return g.sin(a);
}
pub fn cos(a: anytype) @TypeOf(a) {
    return g.cos(a);
}
pub const Sincos = g.Sincos;
pub fn sincos(a: anytype) Sincos(@TypeOf(a)) {
    return g.sincos(a);
}
pub fn tan(a: anytype) @TypeOf(a) {
    return g.tan(a);
}
pub fn asin(a: anytype) @TypeOf(a) {
    return g.asin(a);
}
pub fn acos(a: anytype) @TypeOf(a) {
    return g.acos(a);
}
pub fn atan(a: anytype) @TypeOf(a) {
    return g.atan(a);
}
pub fn atan2(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return g.atan2(a, b);
}
pub fn sinh(a: anytype) @TypeOf(a) {
    return g.sinh(a);
}
pub fn cosh(a: anytype) @TypeOf(a) {
    return g.cosh(a);
}
pub fn tanh(a: anytype) @TypeOf(a) {
    return g.tanh(a);
}
pub fn asinh(a: anytype) @TypeOf(a) {
    return g.asinh(a);
}
pub fn acosh(a: anytype) @TypeOf(a) {
    return g.acosh(a);
}
pub fn atanh(a: anytype) @TypeOf(a) {
    return g.atanh(a);
}
pub fn erf(a: anytype) @TypeOf(a) {
    return g.erf(a);
}
pub fn erfc(a: anytype) @TypeOf(a) {
    return g.erfc(a);
}
pub fn tgamma(a: anytype) @TypeOf(a) {
    return g.tgamma(a);
}
pub fn lgamma(a: anytype) @TypeOf(a) {
    return g.lgamma(a);
}

// --- 比较 / 选择 / 转换: 原生宽度, LLVM 选 vcmpps / vblendvps / vcvttps2dq 等 ---
pub fn eq(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.eq(a, b);
}
pub fn neq(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.neq(a, b);
}
pub fn lt(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.lt(a, b);
}
pub fn le(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.le(a, b);
}
pub fn gt(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.gt(a, b);
}
pub fn ge(a: anytype, b: @TypeOf(a)) g.BoolOf(@TypeOf(a)) {
    return g.ge(a, b);
}
pub fn select(cond: anytype, a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return g.select(cond, a, b);
}
pub fn batchCast(comptime U: type, a: anytype) @Vector(g.lanesOf(@TypeOf(a)), U) {
    return g.batchCast(U, a);
}

// --- 未迁移的运算: 直接绑定通用实现 ---
/// 通用实现，供对照与基准使用；常规调用走上面的分派入口。
pub const generic = g;
pub const Batch = g.Batch;
pub const BoolOf = g.BoolOf;
pub const FloatOf = g.FloatOf;
pub const Frexp = g.Frexp;
pub const IntOf = g.IntOf;
pub const UintOf = g.UintOf;
pub const all = g.all;
pub const any = g.any;
pub const avg = g.avg;
pub const avgr = g.avgr;
pub const batchBoolCast = g.batchBoolCast;
pub const bitofsign = g.bitofsign;
pub const bitwiseAnd = g.bitwiseAnd;
pub const bitwiseAndNot = g.bitwiseAndNot;
pub const bitwiseCast = g.bitwiseCast;
pub const bitwiseLshift = g.bitwiseLshift;
pub const bitwiseLshiftConst = g.bitwiseLshiftConst;
pub const bitwiseNot = g.bitwiseNot;
pub const bitwiseOr = g.bitwiseOr;
pub const bitwiseRshift = g.bitwiseRshift;
pub const bitwiseRshiftConst = g.bitwiseRshiftConst;
pub const bitwiseXor = g.bitwiseXor;
pub const broadcast = g.broadcast;
pub const ceil = g.ceil;
pub const clip = g.clip;
pub const compress = g.compress;
pub const copysign = g.copysign;
pub const count = g.count;
pub const countlOne = g.countlOne;
pub const countlZero = g.countlZero;
pub const countrOne = g.countrOne;
pub const countrZero = g.countrZero;
pub const decr = g.decr;
pub const decrIf = g.decrIf;
pub const expand = g.expand;
pub const fabs = g.fabs;
pub const fdim = g.fdim;
pub const floor = g.floor;
pub const fmas = g.fmas;
pub const fmax = g.fmax;
pub const fmin = g.fmin;
pub const fmod = g.fmod;
pub const fms = g.fms;
pub const fnma = g.fnma;
pub const fnms = g.fnms;
pub const frexp = g.frexp;
pub const get = g.get;
pub const hypot = g.hypot;
pub const incr = g.incr;
pub const incrIf = g.incrIf;
pub const infinity = g.infinity;
pub const insert = g.insert;
pub const isEven = g.isEven;
pub const isFlint = g.isFlint;
pub const isOdd = g.isOdd;
pub const isfinite = g.isfinite;
pub const isinf = g.isinf;
pub const isnan = g.isnan;
pub const lanesOf = g.lanesOf;
pub const ldexp = g.ldexp;
pub const loadAligned = g.loadAligned;
pub const loadUnaligned = g.loadUnaligned;
pub const logicalAnd = g.logicalAnd;
pub const logicalNot = g.logicalNot;
pub const logicalOr = g.logicalOr;
pub const max_lanes = g.max_lanes;
pub const minusInfinity = g.minusInfinity;
pub const mod = g.mod;
pub const mulHi = g.mulHi;
pub const mulLo = g.mulLo;
pub const nearbyint = g.nearbyint;
pub const neg = g.neg;
pub const nextafter = g.nextafter;
pub const none = g.none;
pub const popcount = g.popcount;
pub const pos = g.pos;
pub const reduceMax = g.reduceMax;
pub const reduceMin = g.reduceMin;
pub const reduceMul = g.reduceMul;
pub const remainder = g.remainder;
pub const rint = g.rint;
pub const rotateLeft = g.rotateLeft;
pub const rotateRight = g.rotateRight;
pub const rotl = g.rotl;
pub const rotr = g.rotr;
pub const round = g.round;
pub const sadd = g.sadd;
pub const scalarOf = g.scalarOf;
pub const scalar_types = g.scalar_types;
pub const sign = g.sign;
pub const signnz = g.signnz;
pub const slideLeft = g.slideLeft;
pub const slideRight = g.slideRight;
pub const splat = g.splat;
pub const ssub = g.ssub;
pub const storeAligned = g.storeAligned;
pub const storeUnaligned = g.storeUnaligned;
pub const toFloat = g.toFloat;
pub const toInt = g.toInt;
pub const transpose = g.transpose;
pub const trunc = g.trunc;
pub const zipHi = g.zipHi;
pub const zipLo = g.zipLo;
