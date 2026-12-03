// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! SIMD batch 原语的通用实现: 纯 `@Vector`, 不依赖具体 ISA。
//!
//! 对外入口是 `simd.zig` —— 命中 AVX2 / NEON 的运算在那里分派到原生核, 其余
//! 绑定到本文件。语义锚定 xsimd 14.3.0 (BSD-3-Clause): 结果与 xsimd 在
//! x86-64 AVX2 + FMA 构建下逐位一致。对拍方式见 `simd.md` §4.6。
//!
//! **支持的元素类型**: `f32` / `f64` / `i8` / `i16` / `i32` / `i64` / `u8` /
//! `u16` / `u32` / `u64`。8 / 16 位标量覆盖算术、比较、位运算、归约与转换;
//! 洗牌采用本模块自定义语义 (xsimd 各 ISA 的实现不一致)。
//!
//! **批次长度**: 任意 2 的幂; 与 xsimd AVX2 对齐时用 f32 / i32 / u32 取 8,
//! f64 / i64 / u64 取 4。归约沿用 xsimd 的分组顺序 (f32 求和先并半、再相邻两两,
//! 其余按对半树), 长度不同则分组不同。
//!
//! **NaN 口径**: 浮点比较沿用 IEEE (NaN 与任何值比较为假, `neq` 为真);
//! `min` / `max` 沿用 xsimd 的 SIMD 语义 —— 任一侧为 NaN 时返回**第一个参数**,
//! 相等时也返回第一个参数 (含 ±0 的符号)。`fmin` / `fmax` 在 xsimd 里就是
//! `min` / `max` 的别名, 不是 C 的 `fmin` / `fmax`。
//!
//! **不保证逐位一致的部分**: `rsqrt` / `reciprocal` 在这里是精确实现, 不是
//! xsimd 的 `rcpps` / `rsqrtps` 近似值; NaN 的载荷与符号位不在对拍范围内
//! (只要求同为 NaN)。

const std = @import("std");

/// 本模块支持的元素类型。
pub const scalar_types = [_]type{ f32, f64, i8, i16, i32, i64, u8, u16, u32, u64 };

/// 批次的最大长度; 与 xsimd 的寄存器宽度无关, 只是向量类型本身的约束。
pub const max_lanes = 64;

fn isSupportedScalar(comptime T: type) bool {
    inline for (scalar_types) |S| {
        if (T == S) return true;
    }
    return false;
}

fn isFloat(comptime T: type) bool {
    return T == f32 or T == f64;
}

fn isInt(comptime T: type) bool {
    return isSupportedScalar(T) and !isFloat(T);
}

fn isSigned(comptime T: type) bool {
    return switch (T) {
        i8, i16, i32, i64 => true,
        else => false,
    };
}

fn shamt(comptime T: type) type {
    return std.math.Log2Int(T);
}

fn sh(comptime T: type, comptime v: usize) shamt(T) {
    return @intCast(v);
}

fn bitsOf(comptime T: type) comptime_int {
    return @bitSizeOf(T);
}

/// 同宽度的有符号整数类型 (f32 → i32, u64 → i64)。
pub fn IntOf(comptime T: type) type {
    return switch (T) {
        i8, u8 => i8,
        i16, u16 => i16,
        f32, i32, u32 => i32,
        f64, i64, u64 => i64,
        else => @compileError("unsupported scalar type: " ++ @typeName(T)),
    };
}

/// 同宽度的无符号整数类型。
pub fn UintOf(comptime T: type) type {
    return switch (T) {
        i8, u8 => u8,
        i16, u16 => u16,
        f32, i32, u32 => u32,
        f64, i64, u64 => u64,
        else => @compileError("unsupported scalar type: " ++ @typeName(T)),
    };
}

/// 同宽度的浮点类型 (i32 / u32 → f32, i64 / u64 → f64)。
pub fn FloatOf(comptime T: type) type {
    return switch (T) {
        f32, i8, i16, i32, u8, u16, u32 => f32,
        f64, i64, u64 => f64,
        else => @compileError("unsupported scalar type: " ++ @typeName(T)),
    };
}

/// `T` 的 `N` 路批次。`T` 必须是 `scalar_types` 之一, `N` 必须是 2 的幂。
pub fn Batch(comptime T: type, comptime N: usize) type {
    if (comptime !isSupportedScalar(T)) {
        @compileError("unsupported scalar type: " ++ @typeName(T));
    }
    if (N == 0 or N > max_lanes or !std.math.isPowerOfTwo(N)) {
        @compileError("lane count must be a power of two in 1..=64");
    }
    return @Vector(N, T);
}

/// 与 `B` 同长度的布尔批次 (比较结果与 `select` 的条件)。
pub fn BoolOf(comptime B: type) type {
    return @Vector(lanesOf(B), bool);
}

pub fn scalarOf(comptime B: type) type {
    return @typeInfo(B).vector.child;
}

pub fn lanesOf(comptime B: type) comptime_int {
    return @typeInfo(B).vector.len;
}

fn checkBatch(comptime B: type) void {
    switch (@typeInfo(B)) {
        .vector => |v| if (comptime !isSupportedScalar(v.child)) {
            @compileError("unsupported scalar type: " ++ @typeName(v.child));
        },
        else => @compileError("not a batch type: " ++ @typeName(B)),
    }
}

/// 标量广播成一个批次。
pub fn splat(comptime B: type, value: scalarOf(B)) B {
    return @splat(value);
}

/// 从标量指针广播 (xsimd 的 `broadcast`)。
pub fn broadcast(comptime B: type, p: *const scalarOf(B)) B {
    return @splat(p.*);
}

/// 非对齐读: 与 xsimd 的 `load` / `load_unaligned` 同义。
pub fn load(comptime B: type, p: [*]const scalarOf(B)) B {
    checkBatch(B);
    return @as(*align(1) const B, @ptrCast(p)).*;
}

/// 非对齐读 (显式别名)。
pub const loadUnaligned = load;

/// 对齐读; 未对齐时行为未定义, 与 xsimd 的 `load_aligned` 一致。
pub fn loadAligned(comptime B: type, p: [*]const scalarOf(B)) B {
    checkBatch(B);
    return @as(*const B, @ptrCast(@alignCast(p))).*;
}

/// 非对齐写。
pub fn store(comptime B: type, p: [*]scalarOf(B), v: B) void {
    checkBatch(B);
    @as(*align(1) B, @ptrCast(p)).* = v;
}

pub const storeUnaligned = store;

/// 对齐写; 未对齐时行为未定义。
pub fn storeAligned(comptime B: type, p: [*]scalarOf(B), v: B) void {
    checkBatch(B);
    @as(*B, @ptrCast(@alignCast(p))).* = v;
}

// ---------------------------------------------------------------------------
// 位级工具
// ---------------------------------------------------------------------------

fn signMask(comptime T: type) UintOf(T) {
    return @as(UintOf(T), 1) << sh(UintOf(T), bitsOf(T) - 1);
}

fn asUint(v: anytype) @Vector(lanesOf(@TypeOf(v)), UintOf(scalarOf(@TypeOf(v)))) {
    return @bitCast(v);
}

/// 取符号位: 整数返回 0 / -1, 浮点返回 `+0.0` / `-0.0`。
pub fn bitofsign(v: anytype) @TypeOf(v) {
    const B = @TypeOf(v);
    const T = scalarOf(B);
    if (isFloat(T)) {
        const U = @Vector(lanesOf(B), UintOf(T));
        return @bitCast(@as(U, @bitCast(v)) & @as(U, @splat(signMask(T))));
    }
    if (comptime !isSigned(T)) return splat(B, 0);
    return @bitCast(@as(@Vector(lanesOf(B), IntOf(T)), @bitCast(v)) >> @splat(sh(IntOf(T), bitsOf(T) - 1)));
}

// ---------------------------------------------------------------------------
// 算术
// ---------------------------------------------------------------------------

fn wrapAdd(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @addWithOverflow(a, b)[0];
}

fn wrapSub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @subWithOverflow(a, b)[0];
}

fn wrapMul(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @mulWithOverflow(a, b)[0];
}

/// 逐元素相加; 整数按二进制补码回绕 (与 SIMD 指令一致)。
pub fn add(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime isFloat(scalarOf(@TypeOf(a)))) return a + b;
    return wrapAdd(a, b);
}

pub fn sub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime isFloat(scalarOf(@TypeOf(a)))) return a - b;
    return wrapSub(a, b);
}

fn rem(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @rem(a, b);
}

fn divTruncConst(a: anytype, comptime d: anytype) @TypeOf(a) {
    return @divTrunc(a, splat(@TypeOf(a), d));
}

pub fn mul(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime isFloat(scalarOf(@TypeOf(a)))) return a * b;
    return wrapMul(a, b);
}

/// 逐元素相除; 整数向零截断。
pub fn div(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime isFloat(scalarOf(@TypeOf(a)))) return a / b;
    return @divTrunc(a, b);
}

/// 取负; 浮点翻转符号位 (因此 -0.0 取负得 +0.0), 整数按补码回绕。
pub fn neg(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) {
        const U = @Vector(lanesOf(B), UintOf(T));
        return @bitCast(asUint(a) ^ @as(U, @splat(signMask(T))));
    }
    return sub(splat(B, 0), a);
}

pub fn pos(a: anytype) @TypeOf(a) {
    return a;
}

pub fn incr(a: anytype) @TypeOf(a) {
    return add(a, splat(@TypeOf(a), 1));
}

pub fn decr(a: anytype) @TypeOf(a) {
    return sub(a, splat(@TypeOf(a), 1));
}

pub fn incrIf(a: anytype, mask: BoolOf(@TypeOf(a))) @TypeOf(a) {
    return select(mask, incr(a), a);
}

pub fn decrIf(a: anytype, mask: BoolOf(@TypeOf(a))) @TypeOf(a) {
    return select(mask, decr(a), a);
}

/// 饱和加; 浮点退化为普通加法。
pub fn sadd(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return add(a, b);
    if (comptime isSigned(T)) {
        const max_v = splat(B, std.math.maxInt(T));
        const min_v = splat(B, std.math.minInt(T));
        const self_pos = min(sub(max_v, b), a);
        const self_neg = max(sub(min_v, b), a);
        return add(b, select(ge(b, splat(B, 0)), self_pos, self_neg));
    }
    const diffmax = sub(splat(B, std.math.maxInt(T)), a);
    return add(a, min(diffmax, b));
}

/// 饱和减; 浮点退化为普通减法。
pub fn ssub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return sub(a, b);
    if (comptime isSigned(T)) {
        const max_v = splat(B, std.math.maxInt(T));
        const min_v = splat(B, std.math.minInt(T));
        const under = max(add(min_v, b), a);
        const over = min(add(max_v, b), a);
        return sub(select(ge(b, splat(B, 0)), under, over), b);
    }
    return sub(a, min(a, b));
}

/// 向下取整的平均值 (xsimd 的 `avg`)。
pub fn avg(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return div(add(a, b), splat(B, 2));
    if (comptime !isSigned(T)) {
        return add(bitwiseAnd(a, b), bitwiseRshiftConst(bitwiseXor(a, b), 1));
    }
    const t = add(bitwiseAnd(a, b), bitwiseRshiftConst(bitwiseXor(a, b), 1));
    const t_u: @Vector(lanesOf(B), UintOf(T)) = @bitCast(t);
    const sgn = bitwiseRshiftConst(t_u, bitsOf(T) - 1);
    return add(t, bitwiseAnd(@as(B, @bitCast(sgn)), bitwiseXor(a, b)));
}

/// 四舍五入的平均值 (xsimd 的 `avgr`)。
pub fn avgr(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return avg(a, b);
    const adj = if (isSigned(T))
        bitwiseAnd(bitwiseXor(a, b), splat(B, 1))
    else
        bitwiseRshiftConst(bitwiseLshiftConst(bitwiseXor(a, b), bitsOf(T) - 1), bitsOf(T) - 1);
    return add(avg(a, b), adj);
}

/// 逐元素乘法, 返回完整积的高半部分 (xsimd 的 `mul_hi`)。
pub fn mulHi(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    var out: B = undefined;
    inline for (0..lanesOf(B)) |i| {
        const x = a[i];
        const y = b[i];
        out[i] = switch (T) {
            i8 => @truncate((@as(i16, x) * @as(i16, y)) >> 8),
            u8 => @truncate((@as(u16, x) * @as(u16, y)) >> 8),
            i16 => @truncate((@as(i32, x) * @as(i32, y)) >> 16),
            u16 => @truncate((@as(u32, x) * @as(u32, y)) >> 16),
            i32 => @truncate((@as(i64, x) * @as(i64, y)) >> 32),
            u32 => @truncate((@as(u64, x) * @as(u64, y)) >> 32),
            i64 => @truncate((@as(i128, x) * @as(i128, y)) >> 64),
            u64 => @truncate((@as(u128, x) * @as(u128, y)) >> 64),
            else => @compileError("mulHi supports integers only"),
        };
    }
    return out;
}

/// 逐元素乘法, 返回积的低半部分 (= 回绕乘法)。
pub fn mulLo(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return mul(a, b);
}

// ---------------------------------------------------------------------------
// FMA 家族
// ---------------------------------------------------------------------------

/// `x * y + z`, 单次舍入。
pub fn fma(x: anytype, y: @TypeOf(x), z: @TypeOf(x)) @TypeOf(x) {
    if (comptime !isFloat(scalarOf(@TypeOf(x)))) @compileError("fma requires a floating point batch");
    return @mulAdd(@TypeOf(x), x, y, z);
}

/// `x * y - z`, 单次舍入。
pub fn fms(x: anytype, y: @TypeOf(x), z: @TypeOf(x)) @TypeOf(x) {
    return @mulAdd(@TypeOf(x), x, y, neg(z));
}

/// `-(x * y) + z`, 单次舍入。
pub fn fnma(x: anytype, y: @TypeOf(x), z: @TypeOf(x)) @TypeOf(x) {
    return @mulAdd(@TypeOf(x), neg(x), y, z);
}

/// `-(x * y) - z`, 单次舍入。
pub fn fnms(x: anytype, y: @TypeOf(x), z: @TypeOf(x)) @TypeOf(x) {
    return @mulAdd(@TypeOf(x), neg(x), y, neg(z));
}

/// 偶数 lane 做 `x*y-z`、奇数 lane 做 `x*y+z` (xsimd 的 `fmas`, 即 AVX 的 `vfmaddsub`)。
pub fn fmas(x: anytype, y: @TypeOf(x), z: @TypeOf(x)) @TypeOf(x) {
    const B = @TypeOf(x);
    const mask: BoolOf(B) = comptime blk: {
        var m: [lanesOf(B)]bool = undefined;
        for (0..lanesOf(B)) |i| m[i] = (i % 2) == 0;
        break :blk m;
    };
    return fma(x, y, select(mask, neg(z), z));
}

// ---------------------------------------------------------------------------
// 取值与符号
// ---------------------------------------------------------------------------

/// 绝对值; 有符号整数最小值保持原值, 浮点清符号位。
pub fn abs(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return @abs(a);
    if (comptime !isSigned(T)) return a;
    const s = bitofsign(a);
    return sub(bitwiseXor(a, s), s);
}

pub const fabs = abs;

/// 逐元素平方根 (IEEE 精确舍入)。
pub fn sqrt(a: anytype) @TypeOf(a) {
    return @sqrt(a);
}

/// 逐元素倒数; 精确除法, 不是 xsimd 的 `rcpps` 近似值。
pub fn reciprocal(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime !isFloat(scalarOf(B))) @compileError("reciprocal requires a floating point batch");
    return div(splat(B, 1), a);
}

/// 逐元素平方根倒数; 精确实现, 不是 xsimd 的 `rsqrtps` 近似值。
pub fn rsqrt(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    if (comptime !isFloat(scalarOf(B))) @compileError("rsqrt requires a floating point batch");
    return div(splat(B, 1), sqrt(a));
}

/// `sqrt(fma(x, x, y * y))`; 与 xsimd 的 `hypot` 同式。
pub fn hypot(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    return sqrt(fma(x, x, mul(y, y)));
}

/// `max(0, x - y)`; 与 xsimd 的 `fdim` 同式 (NaN 一侧时返回 0)。
pub fn fdim(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    return max(splat(@TypeOf(x), 0), sub(x, y));
}

/// `-trunc(x / y) * y + x`; 与 xsimd 的 `fmod` 同式 (用融合乘加)。
pub fn fmod(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    return fnma(trunc(div(x, y)), y, x);
}

/// 浮点余数, 商取最近偶数; 与 xsimd 的 `remainder` 同式。
pub fn remainder(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime isFloat(T)) return fnma(nearbyint(div(x, y)), y, x);
    const m = rem(x, y);
    return select(le(m, divTruncConst(y, 2)), m, sub(m, y));
}

/// 朝 `to` 方向的下一个可表示浮点数; 整数批次原样返回 (与 xsimd 一致)。
pub fn nextafter(from: anytype, to: @TypeOf(from)) @TypeOf(from) {
    const B = @TypeOf(from);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) return from;
    const U = UintOf(T);
    const Uv = @Vector(lanesOf(B), U);
    const bits_from: Uv = @bitCast(from);
    const up: B = @bitCast(@addWithOverflow(bits_from, @as(Uv, @splat(1)))[0]);
    const down: B = @bitCast(@subWithOverflow(bits_from, @as(Uv, @splat(1)))[0]);
    const up2 = select(eq(from, splat(B, std.math.inf(T))), from, up);
    const down2 = select(eq(from, splat(B, -std.math.inf(T))), from, down);
    return select(eq(from, to), from, select(gt(to, from), up2, down2));
}

/// `x * 2^e`; 指数按 xsimd 的掩码拼装, 超出范围的行为不在契约内。
pub fn ldexp(x: anytype, e: @Vector(lanesOf(@TypeOf(x)), IntOf(scalarOf(@TypeOf(x))))) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("ldexp requires a floating point batch");
    const U = UintOf(T);
    const Uv = @Vector(lanesOf(B), U);
    const maxexp: U = if (T == f32) 127 else 1023;
    const nmb: usize = if (T == f32) 23 else 52;
    const ue: Uv = @bitCast(e);
    const biased = @addWithOverflow(ue, @as(Uv, @splat(maxexp)))[0];
    const ik = biased << @splat(sh(U, nmb));
    return mul(x, @as(B, @bitCast(ik)));
}

/// `frexp` 的结果: `x = frac * 2^exp`, `frac` 的绝对值在 [0.5, 1)。
pub fn Frexp(comptime B: type) type {
    return struct {
        frac: B,
        exp: @Vector(lanesOf(B), IntOf(scalarOf(B))),
    };
}

/// 把浮点拆成尾数与二进制指数; 0 的指数与尾数都是 0。
pub fn frexp(x: anytype) Frexp(@TypeOf(x)) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("frexp requires a floating point batch");
    const U = UintOf(T);
    const Uv = @Vector(lanesOf(B), U);
    const m1: U = if (T == f32) 0x7f800000 else 0x7ff0000000000000;
    const m2: U = if (T == f32) 0x3f000000 else 0x3fe0000000000000;
    const maxexpm1: U = if (T == f32) 126 else 1022;
    const nmb: usize = if (T == f32) 23 else 52;
    const bitsx: Uv = @bitCast(x);
    const r1 = bitsx & @as(Uv, @splat(m1));
    const eu = @subWithOverflow(r1 >> @splat(sh(U, nmb)), @as(Uv, @splat(maxexpm1)))[0];
    const e: @Vector(lanesOf(B), IntOf(T)) = @bitCast(eu);
    const zero_exp = splat(B, 0);
    const nonzero = neq(x, zero_exp);
    const frac_bits = (bitsx & @as(Uv, @splat(~m1))) | @as(Uv, @splat(m2));
    return .{
        .frac = select(nonzero, @as(B, @bitCast(frac_bits)), zero_exp),
        .exp = select(nonzero, e, @as(@Vector(lanesOf(B), IntOf(T)), @splat(0))),
    };
}

pub fn sign(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    const one = splat(B, 1);
    const zero = splat(B, 0);
    const res = sub(select(gt(a, zero), one, zero), select(lt(a, zero), one, zero));
    if (comptime T == f32) return select(isnan(a), splat(B, @bitCast(@as(u32, 0xffffffff))), res);
    if (comptime T == f64) return select(isnan(a), splat(B, @bitCast(@as(u64, 0xffffffffffffffff))), res);
    return res;
}

pub fn signnz(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isInt(T)) {
        if (comptime !isSigned(T)) return splat(B, 1);
        return bitwiseOr(bitwiseRshiftConst(a, bitsOf(T) - 1), splat(B, 1));
    }
    const one = splat(B, 1);
    const res = bitwiseOr(one, bitwiseAnd(bitofsign(a), a));
    if (comptime T == f32) return select(isnan(a), splat(B, @bitCast(@as(u32, 0xffffffff))), res);
    return select(isnan(a), splat(B, @bitCast(@as(u64, 0xffffffffffffffff))), res);
}

/// 把 `other` 的符号位贴到 `a` 上。
pub fn copysign(a: anytype, other: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("copysign requires a floating point batch");
    return @bitCast(@as(@Vector(lanesOf(B), UintOf(T)), @bitCast(abs(a))) |
        @as(@Vector(lanesOf(B), UintOf(T)), @bitCast(bitofsign(other))));
}

// ---------------------------------------------------------------------------
// 比较与选择
// ---------------------------------------------------------------------------

pub fn eq(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a == b;
}

pub fn neq(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a != b;
}

pub fn lt(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a < b;
}

pub fn le(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a <= b;
}

pub fn gt(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a > b;
}

pub fn ge(a: anytype, b: @TypeOf(a)) BoolOf(@TypeOf(a)) {
    return a >= b;
}

/// `cond ? true_br : false_br`。
pub fn select(cond: anytype, true_br: anytype, false_br: @TypeOf(true_br)) @TypeOf(true_br) {
    return @select(scalarOf(@TypeOf(true_br)), cond, true_br, false_br);
}

pub fn logicalAnd(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a & b;
}

pub fn logicalOr(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a | b;
}

pub fn logicalNot(a: anytype) @TypeOf(a) {
    return !a;
}

/// 全部 lane 为真。
pub fn all(a: anytype) bool {
    var res = true;
    inline for (0..lanesOf(@TypeOf(a))) |i| res = res and a[i];
    return res;
}

/// 任一 lane 为真。
pub fn any(a: anytype) bool {
    var res = false;
    inline for (0..lanesOf(@TypeOf(a))) |i| res = res or a[i];
    return res;
}

/// 全部 lane 为假。
pub fn none(a: anytype) bool {
    return !any(a);
}

/// 为真的 lane 数。
pub fn count(a: anytype) usize {
    var res: usize = 0;
    inline for (0..lanesOf(@TypeOf(a))) |i| res += @intFromBool(a[i]);
    return res;
}

// ---------------------------------------------------------------------------
// min / max / clip
// ---------------------------------------------------------------------------

/// 逐元素较小值; 任一侧为 NaN 或两侧相等时返回**第一个参数**。
pub fn min(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return select(lt(b, a), b, a);
}

/// 逐元素较大值; 任一侧为 NaN 或两侧相等时返回**第一个参数**。
pub fn max(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return select(gt(b, a), b, a);
}

pub const fmin = min;
pub const fmax = max;

/// `min(hi, max(x, lo))`; 参数顺序与 xsimd 一致。
pub fn clip(x: anytype, lo: @TypeOf(x), hi: @TypeOf(x)) @TypeOf(x) {
    return min(hi, max(x, lo));
}

// ---------------------------------------------------------------------------
// 位运算
// ---------------------------------------------------------------------------

pub fn bitwiseAnd(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @as(@TypeOf(a), @bitCast(asUint(a) & asUint(b)));
}

pub fn bitwiseOr(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @as(@TypeOf(a), @bitCast(asUint(a) | asUint(b)));
}

pub fn bitwiseXor(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @as(@TypeOf(a), @bitCast(asUint(a) ^ asUint(b)));
}

pub fn bitwiseNot(a: anytype) @TypeOf(a) {
    return @as(@TypeOf(a), @bitCast(~asUint(a)));
}

/// `a & ~b`。
pub fn bitwiseAndNot(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return @as(@TypeOf(a), @bitCast(asUint(a) & ~asUint(b)));
}

fn shiftAmountType(comptime T: type) type {
    return std.math.Log2Int(T);
}

/// 逐 lane 左移; 移位数取自同类型批次, 超过位宽时结果由目标指令决定, 调用方应保证 `< bits`。
pub fn bitwiseLshift(a: anytype, counts: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("shift requires an integer batch");
    const S = @Vector(lanesOf(B), shiftAmountType(T));
    return @as(B, @bitCast(@as(@Vector(lanesOf(B), UintOf(T)), @bitCast(a)) << @as(S, @intCast(counts))));
}

pub fn bitwiseRshift(a: anytype, counts: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("shift requires an integer batch");
    const S = @Vector(lanesOf(B), shiftAmountType(T));
    if (isSigned(T)) return a >> @as(S, @intCast(counts));
    return @as(B, @bitCast(@as(@Vector(lanesOf(B), UintOf(T)), @bitCast(a)) >> @as(S, @intCast(counts))));
}

/// 常量移位数左移。
pub fn bitwiseLshiftConst(a: anytype, comptime s: usize) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("shift requires an integer batch");
    const n = @as(shiftAmountType(T), @intCast(s));
    return @as(B, @bitCast(@as(@Vector(lanesOf(B), UintOf(T)), @bitCast(a)) << @splat(n)));
}

/// 常量移位数右移; 有符号数做算术右移。
pub fn bitwiseRshiftConst(a: anytype, comptime s: usize) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("shift requires an integer batch");
    const n = @as(shiftAmountType(T), @intCast(s));
    return a >> @splat(n);
}

/// 逐 lane 循环左移 `s` 位。
pub fn rotl(a: anytype, s: u32) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    const bits: u32 = @intCast(bitsOf(T));
    const k = s % bits;
    if (k == 0) return a;
    const u = asUint(a);
    const r = (u << @splat(@as(shiftAmountType(T), @intCast(k)))) |
        (u >> @splat(@as(shiftAmountType(T), @intCast(bits - k))));
    return @bitCast(r);
}

/// 逐 lane 循环右移 `s` 位。
pub fn rotr(a: anytype, s: u32) @TypeOf(a) {
    const bits: u32 = @intCast(bitsOf(scalarOf(@TypeOf(a))));
    const k = s % bits;
    if (k == 0) return a;
    return rotl(a, bits - k);
}

/// 每个 lane 的 1 的个数。
pub fn popcount(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("popcount requires an integer batch");
    return @popCount(a);
}

/// 逐位重解释; 目标类型必须同宽。
pub fn bitwiseCast(comptime U: type, a: anytype) @Vector(lanesOf(@TypeOf(a)), U) {
    if (comptime bitsOf(U) != bitsOf(scalarOf(@TypeOf(a)))) {
        @compileError("bitwiseCast requires equal element widths");
    }
    return @bitCast(a);
}

// ---------------------------------------------------------------------------
// 取整
// ---------------------------------------------------------------------------

fn maxFlint(comptime T: type) T {
    return switch (T) {
        f32 => 16777216.0,
        f64 => 9007199254740992.0,
        else => @compileError("maxFlint requires a float"),
    };
}

/// 向零取整; 保留 -0.0 的符号 (AVX2 的 `roundps` 语义)。
pub fn trunc(a: anytype) @TypeOf(a) {
    if (comptime isInt(scalarOf(@TypeOf(a)))) return a;
    return @trunc(a);
}

/// 向上取整; 保留 -0.0 的符号。
pub fn ceil(a: anytype) @TypeOf(a) {
    if (comptime isInt(scalarOf(@TypeOf(a)))) return a;
    return @ceil(a);
}

/// 向下取整; 保留 -0.0 的符号。
pub fn floor(a: anytype) @TypeOf(a) {
    if (comptime isInt(scalarOf(@TypeOf(a)))) return a;
    return @floor(a);
}

/// 四舍五入, 半值远离零; 与 xsimd 同式。
pub fn round(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    const v = abs(a);
    const c = ceil(v);
    const cp = select(gt(sub(c, splat(B, 0.5)), v), sub(c, splat(B, 1)), c);
    return select(gt(v, splat(B, maxFlint(T))), a, copysign(cp, a));
}

/// 按最近偶数取整。
///
/// xsimd 在 AVX2 用 `roundps` 的 nearest-int 立即数; 这里用「加 2^23 / 2^52
/// 再减回」的等价位运算, 对 |x| 小于该阈值的结果与硬件一致, 并保留 -0.0 的符号。
pub fn nearbyint(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isInt(T)) return a;
    const magic: T = if (T == f32) 8388608.0 else 4503599627370496.0;
    const v = abs(a);
    const shifted = sub(add(v, splat(B, magic)), splat(B, magic));
    const res = select(lt(v, splat(B, magic)), copysign(shifted, a), a);
    const quiet: UintOf(T) = if (T == f32) 0x00400000 else 0x0008000000000000;
    return select(isnan(a), @as(B, @bitCast(asUint(a) | @as(@Vector(lanesOf(B), UintOf(T)), @splat(quiet)))), res);
}

pub const rint = nearbyint;

// ---------------------------------------------------------------------------
// 类型转换
// ---------------------------------------------------------------------------

fn intBounds(comptime U: type) struct { lo: f128, hi: f128 } {
    if (@typeInfo(U).int.signedness == .signed) {
        const half = @as(f128, @floatFromInt(@as(u128, 1) << (bitsOf(U) - 1)));
        return .{ .lo = -half, .hi = half };
    }
    return .{ .lo = 0, .hi = @as(f128, @floatFromInt(@as(u128, 1) << bitsOf(U))) };
}

fn floatToInt(comptime U: type, a: anytype) @Vector(lanesOf(@TypeOf(a)), U) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    const bounds = comptime intBounds(U);
    const hi: T = @floatCast(bounds.hi);
    const lo: T = @floatCast(bounds.lo);
    const bad = logicalOr(neq(a, a), logicalOr(ge(a, splat(B, hi)), lt(a, splat(B, lo))));
    const safe = select(bad, splat(B, 0), a);
    const converted = @as(@Vector(lanesOf(B), U), @intFromFloat(safe));
    const fill = if (@typeInfo(U).int.signedness == .signed) splat(@Vector(lanesOf(B), U), std.math.minInt(U)) else splat(@Vector(lanesOf(B), U), 0);
    return select(bad, fill, converted);
}

/// 数值转换 (逐 lane); 浮点转整数向零截断, 越界与 NaN 取该类型最小值 (无符号取 0)。
pub fn batchCast(comptime U: type, a: anytype) @Vector(lanesOf(@TypeOf(a)), U) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime T == U) return a;
    if (comptime isFloat(T) and isFloat(U)) return @floatCast(a);
    if (comptime isFloat(T) and isInt(U)) return floatToInt(U, a);
    if (comptime isInt(T) and isFloat(U)) return @floatFromInt(a);
    if (comptime bitsOf(T) == bitsOf(U)) return @bitCast(a);
    @compileError("整数跨宽度转换未落地");
}

/// 浮点转同宽有符号整数 (f32 → i32, f64 → i64)。
pub fn toInt(a: anytype) @Vector(lanesOf(@TypeOf(a)), IntOf(scalarOf(@TypeOf(a)))) {
    const B = @TypeOf(a);
    if (comptime !isFloat(scalarOf(B))) @compileError("toInt requires a float batch");
    return batchCast(IntOf(scalarOf(B)), a);
}

/// 整数转同宽浮点。
pub fn toFloat(a: anytype) @Vector(lanesOf(@TypeOf(a)), FloatOf(scalarOf(@TypeOf(a)))) {
    return batchCast(FloatOf(scalarOf(@TypeOf(a))), a);
}

// ---------------------------------------------------------------------------
// 谓词
// ---------------------------------------------------------------------------

pub fn isnan(a: anytype) BoolOf(@TypeOf(a)) {
    if (comptime isInt(scalarOf(@TypeOf(a)))) return @splat(false);
    return a != a;
}

pub fn isinf(a: anytype) BoolOf(@TypeOf(a)) {
    const B = @TypeOf(a);
    if (comptime isInt(scalarOf(B))) return @splat(false);
    return eq(abs(a), splat(B, std.math.inf(scalarOf(B))));
}

pub fn isfinite(a: anytype) BoolOf(@TypeOf(a)) {
    const B = @TypeOf(a);
    if (comptime isInt(scalarOf(B))) return @splat(true);
    return eq(sub(a, a), splat(B, 0));
}

/// 是否为有限整数 (浮点)。
pub fn isFlint(a: anytype) BoolOf(@TypeOf(a)) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime isInt(T)) return @splat(true);
    const nan: B = if (comptime T == f32)
        splat(B, @bitCast(@as(u32, 0xffffffff)))
    else
        splat(B, @bitCast(@as(u64, 0xffffffffffffffff)));
    const frac = select(isnan(sub(a, a)), nan, sub(a, trunc(a)));
    return eq(frac, splat(B, 0));
}

// ---------------------------------------------------------------------------
// 超越函数
// ---------------------------------------------------------------------------

fn bitConst(comptime T: type, comptime v: comptime_int) T {
    return @bitCast(@as(UintOf(T), @truncate(v)));
}

fn polyCoef(comptime B: type, comptime c: u64) B {
    return splat(B, bitConst(scalarOf(B), c));
}

fn hornerAt(comptime B: type, comptime cs: []const u64, comptime i: usize, x: B) B {
    if (i + 1 == cs.len) return polyCoef(B, cs[i]);
    return fma(x, hornerAt(B, cs, i + 1, x), polyCoef(B, cs[i]));
}

fn horner(comptime B: type, comptime cs: []const u64, x: B) B {
    return hornerAt(B, cs, 0, x);
}

fn invLog2(comptime T: type) T {
    return @as(T, 1.442695040888963407359924681001892137426645954152986);
}

fn maxLog(comptime T: type) T {
    return if (T == f32) @as(f32, 88.3762626647949) else @as(f64, 709.78271289338400);
}

fn minLog(comptime T: type) T {
    return if (T == f32) @as(f32, -88.3762626647949) else @as(f64, -708.3964185322641);
}

fn smallestPos(comptime T: type) T {
    return if (T == f32) bitConst(f32, 0x00800000) else bitConst(f64, 0x0010000000000000);
}

fn expF32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(mul(splat(B, invLog2(f32)), a));
    const x0 = fnma(k, splat(B, bitConst(f32, 0x3f318000)), a);
    const x = fnma(k, splat(B, bitConst(f32, 0xb95e8083)), x0);
    const y = horner(B, &.{ 0x3f000000, 0x3e2aa9a5, 0x3d2aa957, 0x3c098d8b, 0x3ab778cf }, x);
    var r = add(fma(y, mul(x, x), x), splat(B, 1));
    r = select(le(a, splat(B, minLog(f32))), splat(B, 0), ldexp(r, toInt(k)));
    return select(ge(a, splat(B, maxLog(f32))), splat(B, std.math.inf(f32)), r);
}

fn expF64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(mul(splat(B, invLog2(f64)), a));
    const hi = fnma(k, splat(B, bitConst(f64, 0x3fe62e42fee00000)), a);
    const lo = mul(k, splat(B, bitConst(f64, 0x3dea39ef35793c76)));
    const x = sub(hi, lo);
    const t = mul(x, x);
    const c = fnma(t, horner(B, &.{ 0x3fc555555555553e, 0xbf66c16c16bebd93, 0x3f11566aaf25de2c, 0xbebbbd41c5d26bf1, 0x3e66376972bea4d0 }, t), x);
    const two = splat(B, 2);
    const fin = sub(splat(B, 1), sub(sub(lo, div(mul(x, c), sub(two, c))), hi));
    var r = select(le(a, splat(B, minLog(f64))), splat(B, 0), ldexp(fin, toInt(k)));
    r = select(ge(a, splat(B, maxLog(f64))), splat(B, std.math.inf(f64)), r);
    return r;
}

/// 自然指数; 与 xsimd 的 common `exp` 同式。
pub fn exp(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return expF32(a);
    if (comptime T == f64) return expF64(a);
    @compileError("exp requires a floating point batch");
}

fn exp2F32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(a);
    const x = sub(a, k);
    const y = horner(B, &.{ 0x3e75fdf1, 0x3d6356eb, 0x3c1d9422, 0x3ab01218, 0x3922c8c4 }, x);
    var r = add(fma(y, mul(x, x), mul(x, splat(B, bitConst(f32, 0x3f317218)))), splat(B, 1));
    r = select(le(a, splat(B, -127)), splat(B, 0), ldexp(r, toInt(k)));
    return select(ge(a, splat(B, 127)), splat(B, std.math.inf(f32)), r);
}

fn exp2F64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(a);
    const x = mul(sub(a, k), splat(B, bitConst(f64, 0x3fe62e42fefa39ef)));
    const t = mul(x, x);
    const c = fnma(t, horner(B, &.{ 0x3fc555555555553e, 0xbf66c16c16bebd93, 0x3f11566aaf25de2c, 0xbebbbd41c5d26bf1, 0x3e66376972bea4d0 }, t), x);
    const two = splat(B, 2);
    const fin = add(add(splat(B, 1), x), div(mul(x, c), sub(two, c)));
    var r = select(le(a, splat(B, -1023)), splat(B, 0), ldexp(fin, toInt(k)));
    r = select(ge(a, splat(B, 1023)), splat(B, std.math.inf(f64)), r);
    return r;
}

/// 2 的幂; 与 xsimd 的 common `exp2` 同式。
pub fn exp2(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return exp2F32(a);
    if (comptime T == f64) return exp2F64(a);
    @compileError("exp2 requires a floating point batch");
}

fn logReductionF32(a: anytype, comptime scale: u32, comptime ksub: i32) struct { x: @TypeOf(a), k: @Vector(lanesOf(@TypeOf(a)), i32) } {
    const B = @TypeOf(a);
    const IV = @Vector(lanesOf(B), i32);
    const UV = @Vector(lanesOf(B), u32);
    const isnez = neq(a, splat(B, 0));
    const denorm = logicalAnd(lt(a, splat(B, smallestPos(f32))), isnez);
    var k: IV = select(denorm, splat(IV, -ksub), splat(IV, 0));
    var x = select(denorm, mul(a, splat(B, @as(f32, @floatFromInt(scale)))), a);
    var ix: UV = @bitCast(x);
    ix = @addWithOverflow(ix, @as(UV, @splat(0x3f800000 - 0x3f3504f3)))[0];
    const esh: IV = @bitCast(ix >> @splat(@as(u5, 23)));
    k = @addWithOverflow(k, @subWithOverflow(esh, @as(IV, @splat(0x7f)))[0])[0];
    ix = @addWithOverflow(ix & @as(UV, @splat(0x007fffff)), @as(UV, @splat(0x3f3504f3)))[0];
    x = @bitCast(ix);
    return .{ .x = x, .k = k };
}

fn logPolyF32(x: anytype) struct { f: @TypeOf(x), s: @TypeOf(x), hfsq: @TypeOf(x), r: @TypeOf(x) } {
    const B = @TypeOf(x);
    const f = sub(x, splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3eccce13, 0x3e789e26 }, w));
    const t2 = mul(z, horner(B, &.{ 0x3f2aaaaa, 0x3e91e9ee }, w));
    const r = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    return .{ .f = f, .s = s, .hfsq = hfsq, .r = r };
}

fn logF32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const red = logReductionF32(a, 8388608, 23);
    const p = logPolyF32(red.x);
    const dk = toFloat(red.k);
    const inner = fma(p.s, add(p.hfsq, p.r), mul(dk, splat(B, bitConst(f32, 0xb95e8083))));
    const r = fma(dk, splat(B, bitConst(f32, 0x3f318000)), add(sub(inner, p.hfsq), p.f));
    const zz = select(neq(a, splat(B, 0)), select(eq(a, splat(B, std.math.inf(f32))), splat(B, std.math.inf(f32)), r), splat(B, -std.math.inf(f32)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f32, 0xffffffff)), zz);
}

fn logF64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const IV = @Vector(lanesOf(B), i64);
    const UV = @Vector(lanesOf(B), u64);
    const isnez = neq(a, splat(B, 0));
    const denorm = logicalAnd(lt(a, splat(B, smallestPos(f64))), isnez);
    var k: IV = select(denorm, splat(IV, -54), splat(IV, 0));
    var x = select(denorm, mul(a, splat(B, 18014398509481984.0)), a);
    var hx: IV = @bitCast(@as(UV, @bitCast(a)) >> @splat(@as(u6, 32)));
    hx = @addWithOverflow(hx, @as(IV, @splat(0x3ff00000 - 0x3fe6a09e)))[0];
    k = @addWithOverflow(k, @subWithOverflow(hx >> @splat(@as(u6, 20)), @as(IV, @splat(0x3ff)))[0])[0];
    const dk = toFloat(k);
    hx = @addWithOverflow(hx & @as(IV, @splat(0x000fffff)), @as(IV, @splat(0x3fe6a09e)))[0];
    const low: UV = @as(UV, @bitCast(x)) & @as(UV, @splat(0xffffffff));
    x = @bitCast((@as(UV, @bitCast(hx)) << @splat(@as(u6, 32))) | low);
    const f = sub(x, splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3fd999999997fa04, 0x3fcc71c51d8e78af, 0x3fc39a09d078c69f }, w));
    const t2 = mul(z, horner(B, &.{ 0x3fe5555555555593, 0x3fd2492494229359, 0x3fc7466496cb03de, 0x3fc2f112df3e5244 }, w));
    const rr = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    const inner = fma(s, add(hfsq, rr), mul(dk, splat(B, bitConst(f64, 0x3dea39ef35793c76))));
    const r = fma(dk, splat(B, bitConst(f64, 0x3fe62e42fee00000)), add(sub(inner, hfsq), f));
    const zz = select(isnez, select(eq(a, splat(B, std.math.inf(f64))), splat(B, std.math.inf(f64)), r), splat(B, -std.math.inf(f64)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f64, 0xffffffffffffffff)), zz);
}

/// 自然对数; 与 xsimd 的 common `log` 同式。
pub fn log(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return logF32(a);
    if (comptime T == f64) return logF64(a);
    @compileError("log requires a floating point batch");
}

fn log2F32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const red = logReductionF32(a, 33554432, 25);
    const p = logPolyF32(red.x);
    const dk = toFloat(red.k);
    const r = fma(add(fms(p.s, add(p.hfsq, p.r), p.hfsq), p.f), splat(B, invLog2(f32)), dk);
    const zz = select(neq(a, splat(B, 0)), select(eq(a, splat(B, std.math.inf(f32))), splat(B, std.math.inf(f32)), r), splat(B, -std.math.inf(f32)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f32, 0xffffffff)), zz);
}

fn log2F64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const IV = @Vector(lanesOf(B), i64);
    const UV = @Vector(lanesOf(B), u64);
    const isnez = neq(a, splat(B, 0));
    const denorm = logicalAnd(lt(a, splat(B, smallestPos(f64))), isnez);
    var k: IV = select(denorm, splat(IV, -54), splat(IV, 0));
    var x = select(denorm, mul(a, splat(B, 18014398509481984.0)), a);
    var hx: IV = @bitCast(@as(UV, @bitCast(a)) >> @splat(@as(u6, 32)));
    hx = @addWithOverflow(hx, @as(IV, @splat(0x3ff00000 - 0x3fe6a09e)))[0];
    k = @addWithOverflow(k, @subWithOverflow(hx >> @splat(@as(u6, 20)), @as(IV, @splat(0x3ff)))[0])[0];
    hx = @addWithOverflow(hx & @as(IV, @splat(0x000fffff)), @as(IV, @splat(0x3fe6a09e)))[0];
    const low: UV = @as(UV, @bitCast(x)) & @as(UV, @splat(0xffffffff));
    x = @bitCast((@as(UV, @bitCast(hx)) << @splat(@as(u6, 32))) | low);
    const f = sub(x, splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3fd999999997fa04, 0x3fcc71c51d8e78af, 0x3fc39a09d078c69f }, w));
    const t2 = mul(z, horner(B, &.{ 0x3fe5555555555593, 0x3fd2492494229359, 0x3fc7466496cb03de, 0x3fc2f112df3e5244 }, w));
    const rr = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    var hi = sub(f, hfsq);
    hi = @bitCast(@as(UV, @bitCast(hi)) & @as(UV, @splat(0xffffffff00000000)));
    const lo = fma(s, add(hfsq, rr), sub(sub(f, hi), hfsq));
    var val_hi = mul(hi, splat(B, bitConst(f64, 0x3ff7154765200000)));
    var val_lo = fma(add(lo, hi), splat(B, bitConst(f64, 0x3de705fc2eefa200)), mul(lo, splat(B, bitConst(f64, 0x3ff7154765200000))));
    const dk = toFloat(k);
    const w1 = add(dk, val_hi);
    val_lo = add(val_lo, add(sub(dk, w1), val_hi));
    val_hi = w1;
    const r = add(val_lo, val_hi);
    const zz = select(isnez, select(eq(a, splat(B, std.math.inf(f64))), splat(B, std.math.inf(f64)), r), splat(B, -std.math.inf(f64)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f64, 0xffffffffffffffff)), zz);
}

/// 立方根; 与 xsimd 的 common `cbrt` 同式。
pub fn cbrt(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("cbrt requires a floating point batch");
    const IV = @Vector(lanesOf(B), IntOf(T));
    var z = abs(a);
    const denormal = lt(z, splat(B, smallestPos(T)));
    const twotonmb: T = if (T == f32) 8388608.0 else 4503599627370496.0;
    z = select(denormal, mul(z, splat(B, twotonmb)), z);
    const f: B = if (T == f32)
        select(denormal, splat(B, bitConst(f32, 0x3ba14518)), splat(B, 1))
    else
        select(denormal, splat(B, bitConst(f64, 0x3ed428a2f98d7286)), splat(B, 1));
    const fr = frexp(z);
    var x = horner(B, if (T == f32) &.{ 0x3ece0609, 0x3f91eb77, 0xbf745265, 0x3f0bf0fe, 0xbe09e49a } else &.{ 0x3fd9c0c12122a4fe, 0x3ff23d6ee505873a, 0xbfee8a4ca3ba37b8, 0x3fe17e1fc7e59d58, 0xbfc13c93386fdff6 }, fr.frac);
    const flag = ge(fr.exp, splat(IV, 0));
    var e1: IV = @intCast(@abs(fr.exp));
    var re = e1;
    e1 = @divTrunc(e1, splat(IV, 3));
    re = sub(re, mul(e1, splat(IV, 3)));
    const e = mul(e1, sign(fr.exp));
    const cbrt2: B = if (T == f32)
        select(flag, splat(B, bitConst(f32, 0x3fa14518)), splat(B, bitConst(f32, 0x3f4b2ff5)))
    else
        select(flag, splat(B, bitConst(f64, 0x3ff428a2f98d728b)), splat(B, bitConst(f64, 0x3fe965fea53d6e3d)));
    const cbrt4: B = if (T == f32)
        select(flag, splat(B, bitConst(f32, 0x3fcb2ff5)), splat(B, bitConst(f32, 0x3f214518)))
    else
        select(flag, splat(B, bitConst(f64, 0x3ff965fea53d6e3d)), splat(B, bitConst(f64, 0x3fe428a2f98d728b)));
    var fact = select(eq(re, splat(IV, 1)), cbrt2, splat(B, 1));
    fact = select(eq(re, splat(IV, 2)), cbrt4, fact);
    x = ldexp(mul(x, fact), e);
    const third = splat(B, 1.0 / 3.0);
    x = sub(x, mul(sub(x, div(z, mul(x, x))), third));
    if (comptime T == f64) x = sub(x, mul(sub(x, div(z, mul(x, x))), third));
    x = mul(bitwiseOr(x, bitofsign(a)), f);
    return select(logicalOr(eq(a, splat(B, 0)), isinf(a)), a, x);
}

/// 幂; 与 xsimd 的 common `pow` 同式 (由 log / exp 组合)。
pub fn pow(base: anytype, exponent: @TypeOf(base)) @TypeOf(base) {
    const B = @TypeOf(base);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("pow requires a floating point batch");
    const zero = splat(B, 0);
    const one = splat(B, 1);
    const inf_exp = isinf(exponent);
    const unit = logicalOr(logicalOr(eq(exponent, zero), eq(base, one)), logicalAnd(eq(base, neg(one)), inf_exp));
    const zero_pos = logicalAnd(eq(base, zero), gt(exponent, zero));
    const log_arg = select(zero_pos, one, abs(base));
    const exp_arg = select(unit, zero, mul(exponent, log(log_arg)));
    var z = select(zero_pos, zero, exp(exp_arg));
    const negative_base = lt(base, zero);
    const abs_exp = abs(exponent);
    const half_trunc = trunc(mul(abs_exp, splat(B, 0.5)));
    const re = sub(abs_exp, add(half_trunc, half_trunc));
    const odd = eq(re, one);
    const int_exp = logicalOr(eq(re, zero), odd);
    z = select(logicalAnd(odd, negative_base), neg(z), z);
    const invalid = logicalAnd(negative_base, logicalNot(logicalOr(int_exp, inf_exp)));
    const nan = if (comptime T == f32)
        splat(B, bitConst(f32, 0xffffffff))
    else
        splat(B, bitConst(f64, 0xffffffffffffffff));
    return select(invalid, nan, z);
}

fn horner1At(comptime B: type, comptime cs: []const u64, comptime i: usize, x: B) B {
    if (i + 1 == cs.len) return add(x, polyCoef(B, cs[i]));
    return fma(x, horner1At(B, cs, i + 1, x), polyCoef(B, cs[i]));
}

fn horner1(comptime B: type, comptime cs: []const u64, x: B) B {
    return horner1At(B, cs, 0, x);
}

fn exp10F32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(mul(splat(B, @as(f32, 3.32192809488736234787031942949)), a));
    var x = fnma(k, splat(B, bitConst(f32, 0x3e9a0000)), a);
    x = sub(x, mul(k, splat(B, bitConst(f32, 0x39826a14))));
    const y = mul(horner(B, &.{ 0x40135d8e, 0x4029a926, 0x400237da, 0x3f95eb4c, 0x3f0aacef, 0x3e54dff1 }, x), x);
    const r = add(splat(B, 1), y);
    return select(le(a, splat(B, @as(f32, -37.89999771118164))), splat(B, 0), select(ge(a, splat(B, @as(f32, 38.23080825805664))), splat(B, std.math.inf(f32)), ldexp(r, toInt(k))));
}

fn exp10F64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const k = nearbyint(mul(splat(B, @as(f64, 3.32192809488736234787031942949)), a));
    var x = fnma(k, splat(B, bitConst(f64, 0x3fd3440000000000)), a);
    x = fnma(k, splat(B, bitConst(f64, 0x3ed3509f79fef312)), x);
    const xx = mul(x, x);
    const px = mul(x, horner(B, &.{ 0x40a2b4798e134a01, 0x40796b7a050349e4, 0x40277d9474c55934, 0x3fa4fd75f3062dd4 }, xx));
    const x2 = div(px, sub(horner1(B, &.{ 0x40a03f37650df6e2, 0x4093e05eefd67782, 0x405545fdce51ca08 }, xx), px));
    const r = add(splat(B, 1), add(x2, x2));
    return select(le(a, splat(B, @as(f64, -308.2547155599167))), splat(B, 0), select(ge(a, splat(B, @as(f64, 308.2547155599167))), splat(B, std.math.inf(f64)), ldexp(r, toInt(k))));
}

/// 10 的幂; 与 xsimd 的 common `exp10` 同式。
pub fn exp10(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return exp10F32(a);
    if (comptime T == f64) return exp10F64(a);
    @compileError("exp10 requires a floating point batch");
}

fn log10F32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const UV = @Vector(lanesOf(B), u32);
    const red = logReductionF32(a, 33554432, 25);
    const p = logPolyF32(red.x);
    const dk = toFloat(red.k);
    const ivln10hi = splat(B, @as(f32, 4.3432617188e-01));
    const ivln10lo = splat(B, @as(f32, -3.1689971365e-05));
    const log10_2hi = splat(B, @as(f32, 3.0102920532e-01));
    const log10_2lo = splat(B, @as(f32, 7.9034151668e-07));
    var hibits = sub(p.f, p.hfsq);
    hibits = @bitCast(@as(UV, @bitCast(hibits)) & @as(UV, @splat(0xfffff000)));
    const lobits = fma(p.s, add(p.hfsq, p.r), sub(sub(p.f, hibits), p.hfsq));
    const r = fma(dk, log10_2hi, fma(hibits, ivln10hi, fma(lobits, ivln10hi, fma(add(lobits, hibits), ivln10lo, mul(dk, log10_2lo)))));
    const zz = select(neq(a, splat(B, 0)), select(eq(a, splat(B, std.math.inf(f32))), splat(B, std.math.inf(f32)), r), splat(B, -std.math.inf(f32)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f32, 0xffffffff)), zz);
}

fn log10F64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const IV = @Vector(lanesOf(B), i64);
    const UV = @Vector(lanesOf(B), u64);
    const isnez = neq(a, splat(B, 0));
    const denorm = logicalAnd(lt(a, splat(B, smallestPos(f64))), isnez);
    var k: IV = select(denorm, splat(IV, -54), splat(IV, 0));
    var x = select(denorm, mul(a, splat(B, 18014398509481984.0)), a);
    var hx: IV = @bitCast(@as(UV, @bitCast(a)) >> @splat(@as(u6, 32)));
    hx = @addWithOverflow(hx, @as(IV, @splat(0x3ff00000 - 0x3fe6a09e)))[0];
    k = @addWithOverflow(k, @subWithOverflow(hx >> @splat(@as(u6, 20)), @as(IV, @splat(0x3ff)))[0])[0];
    const dk = toFloat(k);
    hx = @addWithOverflow(hx & @as(IV, @splat(0x000fffff)), @as(IV, @splat(0x3fe6a09e)))[0];
    const low: UV = @as(UV, @bitCast(x)) & @as(UV, @splat(0xffffffff));
    x = @bitCast((@as(UV, @bitCast(hx)) << @splat(@as(u6, 32))) | low);
    const f = sub(x, splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3fd999999997fa04, 0x3fcc71c51d8e78af, 0x3fc39a09d078c69f }, w));
    const t2 = mul(z, horner(B, &.{ 0x3fe5555555555593, 0x3fd2492494229359, 0x3fc7466496cb03de, 0x3fc2f112df3e5244 }, w));
    const rr = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    var hi = sub(f, hfsq);
    hi = @bitCast(@as(UV, @bitCast(hi)) & @as(UV, @splat(0xffffffff00000000)));
    const lo = add(sub(sub(f, hi), hfsq), mul(s, add(hfsq, rr)));
    const ivln10hi = splat(B, @as(f64, 4.34294481878168880939e-01));
    const ivln10lo = splat(B, @as(f64, 2.50829467116452752298e-11));
    const log10_2hi = splat(B, @as(f64, 3.01029995663611771306e-01));
    const log10_2lo = splat(B, @as(f64, 3.69423907715893078616e-13));
    const val_hi = mul(hi, ivln10hi);
    const y = mul(dk, log10_2hi);
    var val_lo = add(add(mul(dk, log10_2lo), mul(add(lo, hi), ivln10lo)), mul(lo, ivln10hi));
    const w1 = add(y, val_hi);
    val_lo = add(val_lo, add(sub(y, w1), val_hi));
    const r = add(val_lo, w1);
    const zz = select(isnez, select(eq(a, splat(B, std.math.inf(f64))), splat(B, std.math.inf(f64)), r), splat(B, -std.math.inf(f64)));
    return select(logicalNot(ge(a, splat(B, 0))), splat(B, bitConst(f64, 0xffffffffffffffff)), zz);
}

/// 以 10 为底的对数; 与 xsimd 的 common `log10` 同式。
pub fn log10(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return log10F32(a);
    if (comptime T == f64) return log10F64(a);
    @compileError("log10 requires a floating point batch");
}

/// 以 2 为底的对数; 与 xsimd 的 common `log2` 同式。
pub fn log2(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return log2F32(a);
    if (comptime T == f64) return log2F64(a);
    @compileError("log2 requires a floating point batch");
}
fn expm1F32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const UV = @Vector(lanesOf(B), u32);
    const k = nearbyint(mul(splat(B, invLog2(f32)), a));
    var x = fnma(k, splat(B, bitConst(f32, 0x3f318000)), a);
    x = fnma(k, splat(B, bitConst(f32, 0xb95e8083)), x);
    const hx = mul(x, splat(B, 0.5));
    const hxs = mul(x, hx);
    const r = horner(B, &.{ 0x3F800000, 0xBD08887F, 0x3ACF6DB4 }, hxs);
    const t = fnma(r, hx, splat(B, 3));
    var e = mul(hxs, div(sub(r, t), sub(splat(B, 6), mul(x, t))));
    e = fms(x, e, hxs);
    const ik = toInt(k);
    const ik_u: UV = @bitCast(ik);
    const two2mk: B = @bitCast(@subWithOverflow(@as(UV, @splat(127)), ik_u)[0] << @splat(@as(u5, 23)));
    const y = sub(sub(splat(B, 1), two2mk), sub(e, x));
    return ldexp(y, ik);
}

fn expm1F64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const UV = @Vector(lanesOf(B), u64);
    const k = nearbyint(mul(splat(B, invLog2(f64)), a));
    const hi = fnma(k, splat(B, bitConst(f64, 0x3fe62e42fee00000)), a);
    const lo = mul(k, splat(B, bitConst(f64, 0x3dea39ef35793c76)));
    const x = sub(hi, lo);
    const hxs = mul(mul(x, x), splat(B, 0.5));
    const r = horner(B, &.{ 0x3FF0000000000000, 0xBFA11111111110F4, 0x3F5A01A019FE5585, 0xBF14CE199EAADBB7, 0x3ED0CFCA86E65239, 0xBE8AFDB76E09C32D }, hxs);
    const t = sub(splat(B, 3), mul(mul(r, splat(B, 0.5)), x));
    var e = mul(hxs, div(sub(r, t), sub(splat(B, 6), mul(x, t))));
    const c = sub(sub(hi, x), lo);
    e = sub(sub(mul(x, sub(e, c)), c), hxs);
    const ik = toInt(k);
    const ik_u: UV = @bitCast(ik);
    const two2mk: B = @bitCast(@subWithOverflow(@as(UV, @splat(1023)), ik_u)[0] << @splat(@as(u6, 52)));
    const ct1 = sub(sub(splat(B, 1), two2mk), sub(e, x));
    const ct2 = add(splat(B, 1), sub(x, add(e, two2mk)));
    const y = select(lt(k, splat(B, 20)), ct1, ct2);
    return ldexp(y, ik);
}

/// `e^x - 1`; 与 xsimd 的 common `expm1` 同式。
pub fn expm1(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) {
        const r = expm1F32(a);
        return select(lt(a, splat(@TypeOf(a), bitConst(f32, 0xc17f1402))), splat(@TypeOf(a), -1), select(gt(a, splat(@TypeOf(a), maxLog(f32))), splat(@TypeOf(a), std.math.inf(f32)), r));
    }
    if (comptime T == f64) {
        const r = expm1F64(a);
        return select(lt(a, splat(@TypeOf(a), bitConst(f64, 0xc04205966f2b4f12))), splat(@TypeOf(a), -1), select(gt(a, splat(@TypeOf(a), maxLog(f64))), splat(@TypeOf(a), std.math.inf(f64)), r));
    }
    @compileError("expm1 requires a floating point batch");
}

fn log1pF32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const UV = @Vector(lanesOf(B), u32);
    const IV = @Vector(lanesOf(B), i32);
    const uf = add(a, splat(B, 1));
    const isnez = neq(uf, splat(B, 0));
    var iu: UV = @bitCast(uf);
    iu = @addWithOverflow(iu, @as(UV, @splat(0x3f800000 - 0x3f3504f3)))[0];
    const k: IV = @bitCast(iu >> @splat(@as(u5, 23)));
    const kk = @subWithOverflow(k, @as(IV, @splat(0x7f)))[0];
    iu = @addWithOverflow(iu & @as(UV, @splat(0x007fffff)), @as(UV, @splat(0x3f3504f3)))[0];
    const f = sub(@as(B, @bitCast(iu)), splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3eccce13, 0x3e789e26 }, w));
    const t2 = mul(z, horner(B, &.{ 0x3f2aaaaa, 0x3e91e9ee }, w));
    const rr = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    const dk = toFloat(kk);
    const corr = div(select(ge(kk, splat(IV, 2)), sub(splat(B, 1), sub(uf, a)), sub(a, sub(uf, splat(B, 1)))), uf);
    const inner = fma(s, add(hfsq, rr), add(mul(dk, splat(B, bitConst(f32, 0xb95e8083))), corr));
    const r = fma(dk, splat(B, bitConst(f32, 0x3f318000)), add(sub(inner, hfsq), f));
    const zz = select(isnez, select(eq(a, splat(B, std.math.inf(f32))), splat(B, std.math.inf(f32)), r), splat(B, -std.math.inf(f32)));
    return select(logicalNot(ge(uf, splat(B, 0))), splat(B, bitConst(f32, 0xffffffff)), zz);
}

fn log1pF64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const IV = @Vector(lanesOf(B), i64);
    const UV = @Vector(lanesOf(B), u64);
    const uf = add(a, splat(B, 1));
    const isnez = neq(uf, splat(B, 0));
    var hu: IV = @bitCast(@as(UV, @bitCast(uf)) >> @splat(@as(u6, 32)));
    hu = @addWithOverflow(hu, @as(IV, @splat(0x3ff00000 - 0x3fe6a09e)))[0];
    const k = @subWithOverflow(hu >> @splat(@as(u6, 20)), @as(IV, @splat(0x3ff)))[0];
    const corr = div(select(ge(k, splat(IV, 2)), sub(splat(B, 1), sub(uf, a)), sub(a, sub(uf, splat(B, 1)))), uf);
    hu = @addWithOverflow(hu & @as(IV, @splat(0x000fffff)), @as(IV, @splat(0x3fe6a09e)))[0];
    const low: UV = @as(UV, @bitCast(uf)) & @as(UV, @splat(0xffffffff));
    const f = sub(@as(B, @bitCast((@as(UV, @bitCast(hu)) << @splat(@as(u6, 32))) | low)), splat(B, 1));
    const s = div(f, add(splat(B, 2), f));
    const z = mul(s, s);
    const w = mul(z, z);
    const t1 = mul(w, horner(B, &.{ 0x3fd999999997fa04, 0x3fcc71c51d8e78af, 0x3fc39a09d078c69f }, w));
    const t2 = mul(z, horner(B, &.{ 0x3fe5555555555593, 0x3fd2492494229359, 0x3fc7466496cb03de, 0x3fc2f112df3e5244 }, w));
    const rr = add(t2, t1);
    const hfsq = mul(mul(splat(B, 0.5), f), f);
    const dk = toFloat(k);
    const inner = fma(s, add(hfsq, rr), add(mul(dk, splat(B, bitConst(f64, 0x3dea39ef35793c76))), corr));
    const r = fma(dk, splat(B, bitConst(f64, 0x3fe62e42fee00000)), add(sub(inner, hfsq), f));
    const zz = select(isnez, select(eq(a, splat(B, std.math.inf(f64))), splat(B, std.math.inf(f64)), r), splat(B, -std.math.inf(f64)));
    return select(logicalNot(ge(uf, splat(B, 0))), splat(B, bitConst(f64, 0xffffffffffffffff)), zz);
}

/// `log(1 + x)`, 小量时避免精度损失; 与 xsimd 的 common `log1p` 同式。
pub fn log1p(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return log1pF32(a);
    if (comptime T == f64) return log1pF64(a);
    @compileError("log1p requires a floating point batch");
}
// --- fdlibm rem_pio2 (scalar, 供三角归约的大参数分支使用) ---

const two_over_pi = [_]i32{
    0xA2F983, 0x6E4E44, 0x1529FC, 0x2757D1, 0xF534DD, 0xC0DB62,
    0x95993C, 0x439041, 0xFE5163, 0xABDEBB, 0xC561B7, 0x246E3A,
    0x424DD2, 0xE00649, 0x2EEA09, 0xD1921C, 0xFE1DEB, 0x1CB129,
    0xA73EE8, 0x8235F5, 0x2EBB44, 0x84E99C, 0x7026B4, 0x5F7E41,
    0x3991D6, 0x398353, 0x39F49C, 0x845F8B, 0xBDF928, 0x3B1FF8,
    0x97FFDE, 0x05980F, 0xEF2F11, 0x8B5A0A, 0x6D1F6D, 0x367ECF,
    0x27CB09, 0xB74F46, 0x3F669E, 0x5FEA2D, 0x7527BA, 0xC7EBE5,
    0xF17B3D, 0x0739F7, 0x8A5292, 0xEA6BFB, 0x5FB11F, 0x8D5D08,
    0x560330, 0x46FC7B, 0x6BABF0, 0xCFBC20, 0x9AF436, 0x1DA9E3,
    0x91615E, 0xE61B08, 0x659985, 0x5F14A0, 0x68408D, 0xFFD880,
    0x4D7327, 0x310606, 0x1556CA, 0x73A8C9, 0x60E27B, 0xC08C6B,
};

const npio2_hw = [_]i32{
    0x3FF921FB, 0x400921FB, 0x4012D97C, 0x401921FB,
    0x401F6A7A, 0x4022D97C, 0x4025FDBB, 0x402921FB,
    0x402C463A, 0x402F6A7A, 0x4031475C, 0x4032D97C,
    0x40346B9C, 0x4035FDBB, 0x40378FDB, 0x403921FB,
    0x403AB41B, 0x403C463A, 0x403DD85A, 0x403F6A7A,
    0x40407E4C, 0x4041475C, 0x4042106C, 0x4042D97C,
    0x4043A28C, 0x40446B9C, 0x404534AC, 0x4045FDBB,
    0x4046C6CB, 0x40478FDB, 0x404858EB, 0x404921FB,
};

const pio2_table = [_]f64{
    1.57079625129699707031e+00,
    7.54978941586159635335e-08,
    5.39030252995776476554e-15,
    3.28200341580791294123e-22,
    1.27065575308067607349e-29,
    1.22933308981111328932e-36,
    2.73370053816464559624e-44,
    2.16741683877804819444e-51,
};

fn highWord(x: f64) u32 {
    return @truncate(@as(u64, @bitCast(x)) >> 32);
}

fn lowWord(x: f64) u32 {
    return @truncate(@as(u64, @bitCast(x)));
}

fn setHighWord(x: f64, v: u32) f64 {
    return @bitCast((@as(u64, @bitCast(x)) & 0xffffffff) | (@as(u64, v) << 32));
}

fn kernelRemPio2(tx: [3]f64, y: *[2]f64, e0: i32, nx: i32, prec: i32, ipio2: []const i32) i32 {
    const init_jk = [_]i32{ 2, 3, 4, 6 };
    const two24: f64 = 1.67772160000000000000e+07;
    const twon24: f64 = 5.96046447753906250000e-08;

    var iq: [20]i32 = std.mem.zeroes([20]i32);
    var f: [20]f64 = std.mem.zeroes([20]f64);
    var fq: [20]f64 = std.mem.zeroes([20]f64);
    var q: [20]f64 = std.mem.zeroes([20]f64);

    const jk = init_jk[@intCast(prec)];
    const jp = jk;
    const jx = nx - 1;
    var jv = @divTrunc(e0 - 3, 24);
    if (jv < 0) jv = 0;
    var q0 = e0 - 24 * (jv + 1);

    var j = jv - jx;
    const m = jx + jk;
    var i: i32 = 0;
    while (i <= m) : (i += 1) {
        f[@intCast(i)] = if (j < 0) 0 else @floatFromInt(ipio2[@intCast(j)]);
        j += 1;
    }
    i = 0;
    while (i <= jk) : (i += 1) {
        var fw: f64 = 0;
        j = 0;
        while (j <= jx) : (j += 1) {
            fw += tx[@intCast(j)] * f[@intCast(jx + i - j)];
        }
        q[@intCast(i)] = fw;
    }

    var jz = jk;
    var n: i32 = 0;
    outer: while (true) {
        // distill q[] into iq[] reversingly
        i = 0;
        j = jz;
        var z = q[@intCast(jz)];
        while (j > 0) : ({
            i += 1;
            j -= 1;
        }) {
            const fw: f64 = @floatFromInt(@as(i32, @intFromFloat(twon24 * z)));
            iq[@intCast(i)] = @intFromFloat(z - two24 * fw);
            z = q[@intCast(j - 1)] + fw;
        }

        z = std.math.ldexp(z, q0);
        z -= 8.0 * @floor(z * 0.125);
        n = @intFromFloat(z);
        z -= @floatFromInt(n);
        var ih: i32 = 0;
        if (q0 > 0) {
            const sh1: u5 = @intCast(24 - q0);
            const ii = iq[@intCast(jz - 1)] >> sh1;
            n += ii;
            iq[@intCast(jz - 1)] -= ii << sh1;
            ih = iq[@intCast(jz - 1)] >> @intCast(23 - q0);
        } else if (q0 == 0) {
            ih = iq[@intCast(jz - 1)] >> 23;
        } else if (z >= 0.5) {
            ih = 2;
        }

        if (ih > 0) {
            n += 1;
            var carry: i32 = 0;
            i = 0;
            while (i < jz) : (i += 1) {
                const jj = iq[@intCast(i)];
                if (carry == 0) {
                    if (jj != 0) {
                        carry = 1;
                        iq[@intCast(i)] = 0x1000000 - jj;
                    }
                } else {
                    iq[@intCast(i)] = 0xffffff - jj;
                }
            }
            if (q0 > 0) {
                switch (q0) {
                    1 => iq[@intCast(jz - 1)] &= 0x7fffff,
                    2 => iq[@intCast(jz - 1)] &= 0x3fffff,
                    else => {},
                }
            }
            if (ih == 2) {
                z = 1.0 - z;
                if (carry != 0) z -= std.math.ldexp(@as(f64, 1.0), q0);
            }
        }

        // check if recomputation is needed
        if (z == 0) {
            var jj: i32 = 0;
            i = jz - 1;
            while (i >= jk) : (i -= 1) jj |= iq[@intCast(i)];
            if (jj == 0) {
                var k: i32 = 1;
                while (iq[@intCast(jk - k)] == 0) : (k += 1) {}
                i = jz + 1;
                while (i <= jz + k) : (i += 1) {
                    f[@intCast(jx + i)] = @floatFromInt(ipio2[@intCast(jv + i)]);
                    var fw: f64 = 0;
                    j = 0;
                    while (j <= jx) : (j += 1) fw += tx[@intCast(j)] * f[@intCast(jx + i - j)];
                    q[@intCast(i)] = fw;
                }
                jz += k;
                continue :outer;
            }
        }

        // chop off zero terms
        if (z == 0.0) {
            jz -= 1;
            q0 -= 24;
            while (iq[@intCast(jz)] == 0) {
                jz -= 1;
                q0 -= 24;
            }
        } else {
            z = std.math.ldexp(z, -q0);
            if (z >= two24) {
                const fw: f64 = @floatFromInt(@as(i32, @intFromFloat(twon24 * z)));
                iq[@intCast(jz)] = @intFromFloat(z - two24 * fw);
                jz += 1;
                q0 += 24;
                iq[@intCast(jz)] = @intFromFloat(fw);
            } else {
                iq[@intCast(jz)] = @intFromFloat(z);
            }
        }

        var fw2 = std.math.ldexp(@as(f64, 1.0), q0);
        i = jz;
        while (i >= 0) : (i -= 1) {
            q[@intCast(i)] = fw2 * @as(f64, @floatFromInt(iq[@intCast(i)]));
            fw2 *= twon24;
        }

        i = jz;
        while (i >= 0) : (i -= 1) {
            var fw: f64 = 0;
            var k: i32 = 0;
            while (k <= jp and k <= jz - i) : (k += 1) {
                fw += pio2_table[@intCast(k)] * q[@intCast(i + k)];
            }
            fq[@intCast(jz - i)] = fw;
        }

        switch (prec) {
            0 => {
                var fw: f64 = 0;
                i = jz;
                while (i >= 0) : (i -= 1) fw += fq[@intCast(i)];
                y[0] = if (ih == 0) fw else -fw;
            },
            1, 2 => {
                var fw: f64 = 0;
                i = jz;
                while (i >= 0) : (i -= 1) fw += fq[@intCast(i)];
                y[0] = if (ih == 0) fw else -fw;
                fw = fq[0] - fw;
                i = 1;
                while (i <= jz) : (i += 1) fw += fq[@intCast(i)];
                y[1] = if (ih == 0) fw else -fw;
            },
            else => {
                i = jz;
                while (i > 0) : (i -= 1) {
                    const fw = fq[@intCast(i - 1)] + fq[@intCast(i)];
                    fq[@intCast(i)] += fq[@intCast(i - 1)] - fw;
                    fq[@intCast(i - 1)] = fw;
                }
                i = jz;
                while (i > 1) : (i -= 1) {
                    const fw = fq[@intCast(i - 1)] + fq[@intCast(i)];
                    fq[@intCast(i)] += fq[@intCast(i - 1)] - fw;
                    fq[@intCast(i - 1)] = fw;
                }
                var fw: f64 = 0;
                i = jz;
                while (i >= 2) : (i -= 1) fw += fq[@intCast(i)];
                if (ih == 0) {
                    y[0] = fq[0];
                    y[1] = fq[1];
                } else {
                    y[0] = -fq[0];
                    y[1] = -fq[1];
                }
                _ = &fw;
            },
        }
        break;
    }
    return n & 7;
}

const RemPio2 = struct { n: i32, y0: f64, y1: f64 };

fn remPio2(x: f64) RemPio2 {
    const zero = 0.0;
    const half = 5.00000000000000000000e-01;
    const two24 = 1.67772160000000000000e+07;
    const invpio2 = 6.36619772367581382433e-01;
    const pio2_1 = 1.57079632673412561417e+00;
    const pio2_1t = 6.07710050650619224932e-11;
    const pio2_2 = 6.07710050630396597660e-11;
    const pio2_2t = 2.02226624879595063154e-21;
    const pio2_3 = 2.02226624871116645580e-21;
    const pio2_3t = 8.47842766036889956997e-32;

    const hx: i32 = @bitCast(highWord(x));
    const ix = hx & 0x7fffffff;
    if (ix <= 0x3fe921fb) return .{ .n = 0, .y0 = x, .y1 = 0 };
    if (ix < 0x4002d97c) {
        if (hx > 0) {
            var z = x - pio2_1;
            if (ix != 0x3ff921fb) {
                const y0 = z - pio2_1t;
                return .{ .n = 1, .y0 = y0, .y1 = (z - y0) - pio2_1t };
            }
            z -= pio2_2;
            const y0 = z - pio2_2t;
            return .{ .n = 1, .y0 = y0, .y1 = (z - y0) - pio2_2t };
        } else {
            var z = x + pio2_1;
            if (ix != 0x3ff921fb) {
                const y0 = z + pio2_1t;
                return .{ .n = -1, .y0 = y0, .y1 = (z - y0) + pio2_1t };
            }
            z += pio2_2;
            const y0 = z + pio2_2t;
            return .{ .n = -1, .y0 = y0, .y1 = (z - y0) + pio2_2t };
        }
    }
    if (ix <= 0x413921fb) {
        var t = @abs(x);
        const n: i32 = @intFromFloat(t * invpio2 + half);
        const fn_ = @as(f64, @floatFromInt(n));
        var r = t - fn_ * pio2_1;
        var w = fn_ * pio2_1t;
        var y0: f64 = undefined;
        if ((n < 32) and (n > 0) and (ix != npio2_hw[@intCast(n - 1)])) {
            y0 = r - w;
        } else {
            const j = ix >> 20;
            y0 = r - w;
            var high = highWord(y0);
            var i = j - @as(i32, @intCast((high >> 20) & 0x7ff));
            if (i > 16) {
                t = r;
                w = fn_ * pio2_2;
                r = t - w;
                w = fn_ * pio2_2t - ((t - r) - w);
                y0 = r - w;
                high = highWord(y0);
                i = j - @as(i32, @intCast((high >> 20) & 0x7ff));
                if (i > 49) {
                    t = r;
                    w = fn_ * pio2_3;
                    r = t - w;
                    w = fn_ * pio2_3t - ((t - r) - w);
                    y0 = r - w;
                }
            }
        }
        const y1 = (r - y0) - w;
        if (hx < 0) return .{ .n = -n, .y0 = -y0, .y1 = -y1 };
        return .{ .n = n, .y0 = y0, .y1 = y1 };
    }
    if (ix >= 0x7ff00000) {
        const nn = x - x;
        return .{ .n = 0, .y0 = nn, .y1 = nn };
    }
    const low = lowWord(x);
    var z: f64 = @bitCast(@as(u64, low));
    const e0 = (ix >> 20) - 1046;
    z = setHighWord(z, @intCast(ix - (e0 << 20)));
    var tx: [3]f64 = undefined;
    var i: i32 = 0;
    while (i < 2) : (i += 1) {
        tx[@intCast(i)] = @floatFromInt(@as(i32, @intFromFloat(z)));
        z = (z - tx[@intCast(i)]) * two24;
    }
    tx[2] = z;
    var nx: i32 = 3;
    while (tx[@intCast(nx - 1)] == zero) nx -= 1;
    var y: [2]f64 = undefined;
    var n = kernelRemPio2(tx, &y, e0, nx, 2, &two_over_pi);
    if (hx < 0) {
        y[0] = -y[0];
        y[1] = -y[1];
        n = -n;
    }
    return .{ .n = n, .y0 = y[0], .y1 = y[1] };
}

// --- trig ---

fn trigConst(comptime T: type, comptime which: enum { pio4, pio2, pio2_1, pio2_1t, pio2_2, pio2_2t, pio2_3, pio2_3t, twentypi, twoopi, mediumpi }) T {
    return switch (which) {
        .pio4 => if (T == f32) bitConst(f32, 0x3f490fdb) else bitConst(f64, 0x3fe921fb54442d18),
        .pio2 => if (T == f32) bitConst(f32, 0x3fc90fdb) else bitConst(f64, 0x3ff921fb54442d18),
        .pio2_1 => if (T == f32) bitConst(f32, 0x3fc90f80) else bitConst(f64, 0x3ff921fb54400000),
        .pio2_1t => if (T == f32) bitConst(f32, 0x37354443) else bitConst(f64, 0x3dd0b4611a626331),
        .pio2_2 => if (T == f32) bitConst(f32, 0x37354400) else bitConst(f64, 0x3dd0b4611a600000),
        .pio2_2t => if (T == f32) bitConst(f32, 0x2e85a308) else bitConst(f64, 0x3ba3198a2e037073),
        .pio2_3 => if (T == f32) bitConst(f32, 0x2e85a300) else bitConst(f64, 0x3ba3198a2e000000),
        .pio2_3t => if (T == f32) bitConst(f32, 0x248d3132) else bitConst(f64, 0x397b839a252049c1),
        .twentypi => if (T == f32) bitConst(f32, 0x427b53d1) else bitConst(f64, 0x404f6a7a2955385e),
        .twoopi => if (T == f32) bitConst(f32, 0x3f22f983) else bitConst(f64, 0x3fe45f306dc9c883),
        .mediumpi => if (T == f32) bitConst(f32, 0x43490fdb) else bitConst(f64, 0x412921fb54442d18),
    };
}

fn signmaskFloat(comptime T: type) T {
    return if (T == f32) bitConst(f32, 0x80000000) else bitConst(f64, 0x8000000000000000);
}

fn quadrantOf(x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime T == f32) {
        const iv = toInt(x) & splat(@Vector(lanesOf(B), i32), 3);
        return toFloat(iv);
    }
    const a = mul(x, splat(B, 0.25));
    return mul(sub(a, floor(a)), splat(B, 4));
}

fn trigoReduce(x: anytype) struct { n: @TypeOf(x), xr: @TypeOf(x) } {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    const nanval: T = if (T == f32) bitConst(f32, 0xffffffff) else bitConst(f64, 0xffffffffffffffff);
    if (all(le(x, splat(B, trigConst(T, .pio4))))) {
        return .{ .n = splat(B, 0), .xr = x };
    }
    if (all(le(x, splat(B, trigConst(T, .pio2))))) {
        const over = gt(x, splat(B, trigConst(T, .pio4)));
        var xrv = sub(x, splat(B, trigConst(T, .pio2_1)));
        xrv = sub(xrv, splat(B, trigConst(T, .pio2_2)));
        xrv = sub(xrv, splat(B, trigConst(T, .pio2_3)));
        return .{ .n = select(over, splat(B, 1), splat(B, 0)), .xr = select(over, xrv, x) };
    }
    if (all(le(x, splat(B, trigConst(T, .twentypi))))) {
        const xi = nearbyint(mul(x, splat(B, trigConst(T, .twoopi))));
        var xrv = fnma(xi, splat(B, trigConst(T, .pio2_1)), x);
        xrv = sub(xrv, mul(xi, splat(B, trigConst(T, .pio2_2))));
        xrv = sub(xrv, mul(xi, splat(B, trigConst(T, .pio2_3))));
        return .{ .n = quadrantOf(xi), .xr = xrv };
    }
    if (all(le(x, splat(B, trigConst(T, .mediumpi))))) {
        const fnv = nearbyint(mul(x, splat(B, trigConst(T, .twoopi))));
        var r = sub(x, mul(fnv, splat(B, trigConst(T, .pio2_1))));
        var w = mul(fnv, splat(B, trigConst(T, .pio2_1t)));
        var t = r;
        w = mul(fnv, splat(B, trigConst(T, .pio2_2)));
        r = sub(t, w);
        w = sub(mul(fnv, splat(B, trigConst(T, .pio2_2t))), sub(sub(t, r), w));
        t = r;
        w = mul(fnv, splat(B, trigConst(T, .pio2_3)));
        r = sub(t, w);
        w = sub(mul(fnv, splat(B, trigConst(T, .pio2_3t))), sub(sub(t, r), w));
        return .{ .n = quadrantOf(fnv), .xr = sub(r, w) };
    }
    const src: [lanesOf(B)]T = x;
    var ns: [lanesOf(B)]T = undefined;
    var xrs: [lanesOf(B)]T = undefined;
    inline for (0..lanesOf(B)) |i| {
        const arg: f64 = @floatCast(src[i]);
        if (std.math.isInf(arg)) {
            ns[i] = 0;
            xrs[i] = nanval;
        } else {
            const rr = remPio2(arg);
            ns[i] = @floatFromInt(rr.n & 3);
            xrs[i] = @floatCast(rr.y0);
        }
    }
    return .{ .n = ns, .xr = xrs };
}

fn sinEval(z: anytype, x: @TypeOf(z)) @TypeOf(z) {
    const B = @TypeOf(z);
    const T = scalarOf(B);
    if (comptime T == f32) {
        const y = horner(B, &.{ 0xbe2aaaa2, 0x3c08839d, 0xb94ca1f9 }, z);
        return fma(mul(y, z), x, x);
    }
    const y = horner(B, &.{ 0xbfc5555555555548, 0x3f8111111110f7d0, 0xbf2a01a019bfdf03, 0x3ec71de3567d4896, 0xbe5ae5e5a9291691, 0x3de5d8fd1fcf0ec1 }, z);
    return fma(mul(y, z), x, x);
}

fn cosEval(z: anytype) @TypeOf(z) {
    const B = @TypeOf(z);
    const T = scalarOf(B);
    if (comptime T == f32) {
        const y = horner(B, &.{ 0x3d2aaaa5, 0xbab60619, 0x37ccf5ce }, z);
        return add(splat(B, 1), fma(z, splat(B, -0.5), mul(mul(y, z), z)));
    }
    const y = horner(B, &.{ 0x3fe0000000000000, 0xbfa5555555555551, 0x3f56c16c16c15d47, 0xbefa01a019ddbcd9, 0x3e927e4f8e06d9a5, 0xbe21eea7c1e514d4, 0x3da8ff831ad9b219 }, z);
    return sub(splat(B, 1), mul(y, z));
}

fn baseTancotEval(z: anytype) @TypeOf(z) {
    const B = @TypeOf(z);
    const T = scalarOf(B);
    if (comptime T == f32) {
        const zz = mul(z, z);
        const y = horner(B, &.{ 0x3eaaaa6f, 0x3e0896dd, 0x3d5ac5c9, 0x3cc821b5, 0x3b4c779c, 0x3c19c53b }, zz);
        return fma(y, mul(zz, z), z);
    }
    const zz = mul(z, z);
    const num = horner(B, &.{ 0xc1711fead3299176, 0x413199eca5fc9ddd, 0xc0c992d8d24f3f38 }, zz);
    const den = horner1(B, &.{ 0xc189afe03cbe5a31, 0x4177d98fc2ead8ef, 0xc13427bc582abc96, 0x40cab8a5eeb36572 }, zz);
    return fma(z, mul(zz, div(num, den)), z);
}

/// 正弦; 与 xsimd 的 common `sin` 同式 (含 fdlibm 大参数归约)。
pub fn sin(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("sin requires a floating point batch");
    const x = abs(a);
    const red = trigoReduce(x);
    const tmp = select(ge(red.n, splat(B, 2)), splat(B, 1), splat(B, 0));
    const swap = fma(splat(B, -2), tmp, red.n);
    const sign_bit = bitwiseXor(bitofsign(a), select(neq(tmp, splat(B, 0)), splat(B, signmaskFloat(T)), splat(B, 0)));
    const z = mul(red.xr, red.xr);
    const se = sinEval(z, red.xr);
    const ce = cosEval(z);
    const z1 = select(eq(swap, splat(B, 0)), se, ce);
    return bitwiseXor(z1, sign_bit);
}

/// 余弦; 与 xsimd 的 common `cos` 同式。
pub fn cos(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("cos requires a floating point batch");
    const x = abs(a);
    const red = trigoReduce(x);
    const tmp = select(ge(red.n, splat(B, 2)), splat(B, 1), splat(B, 0));
    const swap = fma(splat(B, -2), tmp, red.n);
    const sign_bit = select(neq(bitwiseXor(swap, tmp), splat(B, 0)), splat(B, signmaskFloat(T)), splat(B, 0));
    const z = mul(red.xr, red.xr);
    const se = sinEval(z, red.xr);
    const ce = cosEval(z);
    const z1 = select(neq(swap, splat(B, 0)), se, ce);
    return bitwiseXor(z1, sign_bit);
}

pub fn Sincos(comptime B: type) type {
    return struct { sin: B, cos: B };
}

/// 同时算正弦与余弦; 与 xsimd 的 common `sincos` 同式。
pub fn sincos(a: anytype) Sincos(@TypeOf(a)) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("sincos requires a floating point batch");
    const x = abs(a);
    const red = trigoReduce(x);
    const tmp = select(ge(red.n, splat(B, 2)), splat(B, 1), splat(B, 0));
    const swap = fma(splat(B, -2), tmp, red.n);
    const z = mul(red.xr, red.xr);
    const se = sinEval(z, red.xr);
    const ce = cosEval(z);
    const sin_sign = bitwiseXor(bitofsign(a), select(neq(tmp, splat(B, 0)), splat(B, signmaskFloat(T)), splat(B, 0)));
    const sin_z1 = select(eq(swap, splat(B, 0)), se, ce);
    const cos_sign = select(neq(bitwiseXor(swap, tmp), splat(B, 0)), splat(B, signmaskFloat(T)), splat(B, 0));
    const cos_z1 = select(neq(swap, splat(B, 0)), se, ce);
    return .{ .sin = bitwiseXor(sin_z1, sin_sign), .cos = bitwiseXor(cos_z1, cos_sign) };
}

/// 正切; 与 xsimd 的 common `tan` 同式。
pub fn tan(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("tan requires a floating point batch");
    const x = abs(a);
    const red = trigoReduce(x);
    const tmp = select(ge(red.n, splat(B, 2)), splat(B, 1), splat(B, 0));
    const swap = fma(splat(B, -2), tmp, red.n);
    const y = baseTancotEval(red.xr);
    const res = select(eq(swap, splat(B, 0)), y, neg(div(splat(B, 1), y)));
    return bitwiseXor(res, bitofsign(a));
}
fn avgFloat(x1: anytype, x2: @TypeOf(x1)) @TypeOf(x1) {
    const B = @TypeOf(x1);
    return fma(x1, splat(B, 0.5), mul(x2, splat(B, 0.5)));
}

fn kernelAtan(x: anytype, recx: @TypeOf(x)) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime T == f32) {
        const flag1 = lt(x, splat(B, bitConst(f32, 0x401a827a)));
        const flag2 = logicalAnd(ge(x, splat(B, bitConst(f32, 0x3ed413cd))), flag1);
        var yy = select(flag1, splat(B, 0), splat(B, bitConst(f32, 0x3fc90fdb)));
        yy = select(flag2, splat(B, bitConst(f32, 0x3f490fdb)), yy);
        var xx = select(flag1, x, neg(recx));
        xx = select(flag2, div(sub(x, splat(B, 1)), add(x, splat(B, 1))), xx);
        const z = mul(xx, xx);
        var z1 = horner(B, &.{ 0xbeaaaa2a, 0x3e4c925f, 0xbe0e1b85, 0x3da4f0d1 }, z);
        z1 = fma(xx, mul(z1, z), xx);
        z1 = select(flag2, add(z1, splat(B, bitConst(f32, 0xb2bbbd2e))), z1);
        z1 = select(logicalNot(flag1), add(z1, splat(B, bitConst(f32, 0xb33bbd2e))), z1);
        return add(yy, z1);
    }
    const flag1 = lt(x, splat(B, bitConst(f64, 0x4003504f333f9de6)));
    const flag2 = logicalAnd(ge(x, splat(B, bitConst(f64, 0x3fda827999fcef31))), flag1);
    var yy = select(flag1, splat(B, 0), splat(B, bitConst(f64, 0x3ff921fb54442d18)));
    yy = select(flag2, splat(B, bitConst(f64, 0x3fe921fb54442d18)), yy);
    var xx = select(flag1, x, neg(recx));
    xx = select(flag2, div(sub(x, splat(B, 1)), add(x, splat(B, 1))), xx);
    var z = mul(xx, xx);
    z = mul(z, div(horner(B, &.{ 0xc0503669fd28ec8e, 0xc05eb8bf2d05ba25, 0xc052c08c36880273, 0xc03028545b6b807a, 0xbfec007fa1f72594 }, z), horner1(B, &.{ 0x4068519efbbd62ec, 0x407e563f13b049ea, 0x407b0e18d2e2be3b, 0x4064a0dd43b8fa25, 0x4038dbc45b14603c }, z)));
    z = fma(xx, z, xx);
    z = select(flag2, add(z, splat(B, bitConst(f64, 0x3c81a62633145c07))), z);
    z = add(z, select(flag1, splat(B, 0), splat(B, bitConst(f64, 0x3c91a62633145c07))));
    return add(yy, z);
}

/// 反正切; 与 xsimd 的 common `atan` 同式。
pub fn atan(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("atan requires a floating point batch");
    const absa = abs(a);
    const x = kernelAtan(absa, div(splat(B, 1), absa));
    return bitwiseXor(x, bitofsign(a));
}

/// 两参数反正切; 与 xsimd 的 common `atan2` 同式。
pub fn atan2(y: anytype, x: @TypeOf(y)) @TypeOf(y) {
    const B = @TypeOf(y);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("atan2 requires a floating point batch");
    const q = select(eq(y, splat(B, 0)), splat(B, 0), abs(div(y, x)));
    const q_p = div(splat(B, 1), q);
    const z = kernelAtan(q, q_p);
    const base = select(gt(signnz(x), splat(B, 0)), z, sub(splat(B, bitConst(T, if (T == f32) 0x40490fdb else 0x400921fb54442d18)), z));
    return mul(base, signnz(y));
}

fn asinF32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    var x = abs(a);
    const sgn = bitofsign(a);
    const large = gt(x, splat(B, 0.5));
    var z = select(large, mul(splat(B, 0.5), sub(splat(B, 1), x)), mul(x, x));
    x = select(large, sqrt(z), x);
    var z1 = horner(B, &.{ 0x3e2aaae4, 0x3d9980f6, 0x3d3a3ec7, 0x3cc617e3, 0x3d2cb352 }, z);
    z1 = fma(z1, mul(z, x), x);
    z = select(large, sub(splat(B, bitConst(f32, 0x3fc90fdb)), add(z1, z1)), z1);
    return bitwiseXor(z, sgn);
}

fn asinF64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const x = abs(a);
    const small = lt(x, splat(B, bitConst(f64, 0x3e50000000000000)));
    const ct1 = splat(B, bitConst(f64, 0x3fe4000000000000));
    var zz1 = sub(splat(B, 1), x);
    const vp = div(mul(zz1, horner(B, &.{ 0x403c896240f3081d, 0xc03991aaac01ab68, 0x401bdff5baf33e6a, 0xbfe2079259f9290f, 0x3f684fc3988e9f08 }, zz1)), horner1(B, &.{ 0x40756709b0b644be, 0xc077fe08959063ee, 0x40626219af6a7f42, 0xc035f2a2b6bf5d8c }, zz1));
    zz1 = sqrt(add(zz1, zz1));
    var z = sub(splat(B, bitConst(f64, 0x3fe921fb54442d18)), zz1);
    zz1 = fms(zz1, vp, splat(B, bitConst(f64, 0x3c91a62633145c07)));
    z = sub(z, zz1);
    zz1 = add(z, splat(B, bitConst(f64, 0x3fe921fb54442d18)));
    const zz2 = mul(a, a);
    z = div(mul(zz2, horner(B, &.{ 0xc020656c06ceafd5, 0x40339007da779259, 0xc0304331de27907b, 0x4015c74b178a2dd9, 0xbfe34341333e5c16, 0x3f716b9b0bd48ad3 }, zz2)), horner1(B, &.{ 0xc04898220a3607ac, 0x4061705684ffbf9d, 0xc06265bb6d3576d7, 0x40519fc025fe9054, 0xc02d7b590b5e0eab }, zz2));
    const zz3 = fma(x, z, x);
    const nan = splat(B, bitConst(f64, 0xffffffffffffffff));
    const inner = select(small, x, select(gt(x, ct1), zz1, zz3));
    return select(gt(x, splat(B, 1)), nan, bitwiseXor(inner, bitofsign(a)));
}

/// 反正弦; 与 xsimd 的 common `asin` 同式。
pub fn asin(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return asinF32(a);
    if (comptime T == f64) return asinF64(a);
    @compileError("asin requires a floating point batch");
}

/// 反余弦; 与 xsimd 的 common `acos` 同式。
pub fn acos(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("acos requires a floating point batch");
    var x = abs(a);
    const larger = gt(x, splat(B, 0.5));
    x = select(larger, sqrt(fma(splat(B, -0.5), x, splat(B, 0.5))), a);
    x = asin(x);
    x = select(larger, add(x, x), x);
    x = select(lt(a, splat(B, -0.5)), sub(splat(B, bitConst(T, if (T == f32) 0x40490fdb else 0x400921fb54442d18)), x), x);
    return select(larger, x, sub(splat(B, bitConst(T, if (T == f32) 0x3fc90fdb else 0x3ff921fb54442d18)), x));
}

fn sinhKernel(x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    const sq = mul(x, x);
    if (comptime T == f32) {
        return mul(horner(B, &.{ 0x3f800000, 0x3e2aaacc, 0x3c087bbe, 0x39559e2f }, sq), x);
    }
    return fma(x, mul(div(horner(B, &.{ 0xc115782bdbf6ab05, 0xc0c694b8c71d6182, 0xc064773a398ff4fe, 0xbfe9435fe8bb3cd6 }, sq), horner1(B, &.{ 0xc1401a20e4f90044, 0x40e1a7ba7ed72245, 0xc0715b6096e96484 }, sq)), sq), x);
}

/// 双曲正弦; 与 xsimd 的 common `sinh` 同式。
pub fn sinh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("sinh requires a floating point batch");
    const x = abs(a);
    const lt1 = lt(x, splat(B, 1));
    const bts = bitofsign(a);
    var z = splat(B, 0);
    if (any(lt1)) {
        z = sinhKernel(x);
        if (all(lt1)) return bitwiseXor(z, bts);
    }
    const test1 = gt(x, sub(splat(B, maxLog(T)), splat(B, bitConst(T, if (T == f32) 0x3f317218 else 0x3fe62e42fefa39ef))));
    const fac = select(test1, splat(B, 0.5), splat(B, 1));
    const tmp = exp(mul(x, fac));
    const tmp1 = mul(splat(B, 0.5), tmp);
    const r = select(test1, mul(tmp1, tmp), sub(tmp1, div(splat(B, 0.5), tmp)));
    return bitwiseXor(select(lt1, z, r), bts);
}

/// 双曲余弦; 与 xsimd 的 common `cosh` 同式。
pub fn cosh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("cosh requires a floating point batch");
    const x = abs(a);
    const test1 = gt(x, sub(splat(B, maxLog(T)), splat(B, bitConst(T, if (T == f32) 0x3f317218 else 0x3fe62e42fefa39ef))));
    const fac = select(test1, splat(B, 0.5), splat(B, 1));
    const tmp = exp(mul(x, fac));
    const tmp1 = mul(splat(B, 0.5), tmp);
    return select(test1, mul(tmp1, tmp), avgFloat(tmp, div(splat(B, 1), tmp)));
}

fn tanhKernel(x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    const sq = mul(x, x);
    if (comptime T == f32) {
        return fma(mul(horner(B, &.{ 0xbeaaaa99, 0x3e088393, 0xbd5c1e2d, 0x3ca9134e, 0xbbbaf0ea }, sq), sq), x, x);
    }
    const p = horner(B, &.{ 0xc0993ac030580563, 0xc058d26a0e26682d, 0xbfeedc5baafd6f4b }, sq);
    const q = horner1(B, &.{ 0x40b2ec102442040c, 0x40a176fa0e5535fa, 0x405c33f28a581b86 }, sq);
    return fma(div(mul(sq, p), q), x, x);
}

/// 双曲正切; 与 xsimd 的 common `tanh` 同式。
pub fn tanh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("tanh requires a floating point batch");
    const x = abs(a);
    const small = lt(x, splat(B, 5.0 / 8.0));
    const bts = bitofsign(a);
    var z = splat(B, 1);
    if (any(small)) {
        z = tanhKernel(x);
        if (all(small)) return bitwiseXor(z, bts);
    }
    const r = fma(splat(B, -2), div(splat(B, 1), add(splat(B, 1), exp(add(x, x)))), splat(B, 1));
    return bitwiseXor(select(small, z, r), bts);
}

/// 反双曲正弦; 与 xsimd 的 common `asinh` 同式。
pub fn asinh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("asinh requires a floating point batch");
    const oneosqrt: T = if (T == f32) bitConst(f32, 0x453504f3) else bitConst(f64, 0x4190000000000000);
    const log2v: T = if (T == f32) bitConst(f32, 0x3f317218) else bitConst(f64, 0x3fe62e42fefa39ef);
    const x = abs(a);
    if (comptime T == f32) {
        const lthalf = lt(x, splat(B, 0.5));
        const x2 = mul(x, x);
        const bts = bitofsign(a);
        var z = splat(B, 0);
        if (any(lthalf)) {
            z = mul(horner(B, &.{ 0x3f800000, 0xbe2aa9ad, 0x3d9949b1, 0xbd2ee581, 0x3ca4d6e6 }, x2), x);
            if (all(lthalf)) return bitwiseXor(z, bts);
        }
        const tmp = select(gt(x, splat(B, oneosqrt)), x, avgFloat(x, hypot(splat(B, 1), x)));
        const r = select(lthalf, z, add(log(tmp), splat(B, log2v)));
        const nan = splat(B, bitConst(f32, 0xffffffff));
        return select(isnan(a), nan, bitwiseXor(r, bts));
    }
    const huge = gt(x, splat(B, oneosqrt));
    var z = select(huge, sub(x, splat(B, 1)), add(x, div(mul(x, x), add(splat(B, 1), hypot(splat(B, 1), x)))));
    z = select(eq(x, splat(B, std.math.inf(f64))), x, z);
    const l1pz = log1p(z);
    z = select(huge, add(l1pz, splat(B, log2v)), l1pz);
    return bitwiseXor(bitofsign(a), z);
}

/// 反双曲余弦; 与 xsimd 的 common `acosh` 同式。
pub fn acosh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("acosh requires a floating point batch");
    const oneotwo: T = if (T == f32) bitConst(f32, 0x4a800000) else bitConst(f64, 0x4320000000000000);
    const log2v: T = if (T == f32) bitConst(f32, 0x3f317218) else bitConst(f64, 0x3fe62e42fefa39ef);
    const x = sub(a, splat(B, 1));
    const big = gt(x, splat(B, oneotwo));
    const z = select(big, a, add(x, sqrt(add(add(x, x), mul(x, x)))));
    const l1pz = log1p(z);
    return select(big, add(l1pz, splat(B, log2v)), l1pz);
}

/// 反双曲正切; 与 xsimd 的 common `atanh` 同式。
pub fn atanh(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("atanh requires a floating point batch");
    const x = abs(a);
    const t = add(x, x);
    const z = sub(splat(B, 1), x);
    const small = lt(x, splat(B, 0.5));
    const tmp = div(select(small, x, t), z);
    const arg = select(small, fma(t, tmp, t), tmp);
    return bitwiseXor(bitofsign(a), mul(splat(B, 0.5), log1p(arg)));
}
fn erf1(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) {
        return horner(B, &.{ 0x3f906eba, 0xbec0937e, 0x3de70f22, 0xbcdb61f4, 0x3ba4468d, 0xba1fc83b }, x);
    }
    return div(horner(B, &.{ 0x3ff20dd750429b61, 0x3fc16500f106c0a5, 0x3fa4a59a4f02579c, 0x3f53b7664358865a, 0x3f110512d5b20332 }, x), horner(B, &.{ 0x3ff0000000000000, 0x3fdd0a84eb1ca867, 0x3fb64536ca92ea2f, 0x3f8166f75999dbd1, 0x3f37ea4332348252 }, x));
}

fn erfc2(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) {
        return horner(B, &.{ 0x3f0a0e8b, 0xbf918a62, 0x3e243828, 0x3ec4ca6e, 0x3e1175c7, 0x3e2006f0, 0xbfaea865, 0x4050b063, 0xc0cd1a85, 0x40d67e3b, 0xc0283611 }, x);
    }
    return div(horner(B, &.{ 0x3feffffffbbb552b, 0x3ff54dfe9b258a60, 0x3fec1986509e687b, 0x3fd53dd7a67c7e9f, 0x3fb2488a6b5cb5e5, 0x3f7cf4cfe0aacbb4, 0x0 }, x), horner(B, &.{ 0x3ff0000000000000, 0x4003adeae79b9708, 0x40053b1052dca8bd, 0x3ff9e677c2777c3c, 0x3fe307622fcff772, 0x3fc033c113a7deee, 0x3f89a996639b0d00 }, x));
}

fn erfc3(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) {
        return mul(sub(splat(B, 1), x), horner(B, &.{ 0x3f7ffffe, 0xbe036d7e, 0xbfa11698, 0xbffc9284, 0xc016c985, 0x3f2cff3b, 0xc010d956, 0x401b5680, 0x41aa8e55 }, x));
    }
    return div(horner(B, &.{ 0x3fefff5a9e697ae2, 0x3ff9fa202deb88e5, 0x3ff44744306832ae, 0x3fe29be1cff90d94, 0x3fc42210f88b9d43, 0x3f971d0907ea7a92, 0x0 }, x), horner(B, &.{ 0x3ff0000000000000, 0x400602f24bf3fdb6, 0x400afd487397568f, 0x400315ffdfd5ce91, 0x3ff0cfd4cb6cde9f, 0x3fd1d7ab774bb837, 0x3fa47bd61bbb3843 }, x));
}

/// 误差函数; 与 xsimd 的 common `erf` 同式。
pub fn erf(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("erf requires a floating point batch");
    const x = abs(a);
    const xx = mul(x, x);
    if (comptime T == f32) {
        const t1 = lt(x, splat(B, @as(f32, 2.0 / 3.0)));
        const r1 = mul(a, erf1(f32, xx));
        const z = sub(div(x, add(splat(B, 1), x)), splat(B, @as(f32, 0.4)));
        const r2 = sub(splat(B, 1), mul(exp(neg(xx)), erfc2(f32, z)));
        const r2s = select(lt(a, splat(B, 0)), neg(r2), r2);
        var r = select(t1, r1, r2s);
        r = select(isinf(a), sign(a), r);
        return r;
    }
    const t1 = lt(x, splat(B, @as(f64, 0.65)));
    const t2 = lt(x, splat(B, @as(f64, 2.2)));
    const r1 = mul(a, erf1(f64, xx));
    const ex = exp(neg(xx));
    const one = splat(B, 1);
    const z2 = sub(one, mul(ex, erfc2(f64, x)));
    const r2 = select(lt(a, splat(B, 0)), neg(z2), z2);
    const z3 = sub(one, mul(ex, erfc3(f64, x)));
    const r3 = select(lt(a, splat(B, 0)), neg(z3), z3);
    var r = select(t1, r1, select(t2, r2, r3));
    r = select(isinf(a), sign(a), r);
    return r;
}

/// 互补误差函数; 与 xsimd 的 common `erfc` 同式。
pub fn erfc(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("erfc requires a floating point batch");
    const x = abs(a);
    const xx = mul(x, x);
    const neg_a = lt(a, splat(B, 0));
    if (comptime T == f32) {
        const t1 = lt(mul(splat(B, 3), x), splat(B, 2));
        const z = div(x, add(splat(B, 1), x));
        const r1 = erfc3(f32, z);
        const r2 = mul(exp(neg(xx)), erfc2(f32, sub(z, splat(B, @as(f32, 0.4)))));
        var r = select(t1, r1, r2);
        r = select(eq(x, splat(B, std.math.inf(f32))), splat(B, 0), r);
        return select(neg_a, sub(splat(B, 2), r), r);
    }
    const t1 = lt(x, splat(B, @as(f64, 0.65)));
    const t2 = lt(x, splat(B, @as(f64, 2.2)));
    const r1 = sub(splat(B, 1), mul(x, erf1(f64, xx)));
    const ex = exp(neg(xx));
    const z2 = mul(ex, erfc2(f64, x));
    const z3 = mul(ex, erfc3(f64, x));
    var r = select(t1, r1, select(t2, z2, z3));
    r = select(eq(x, splat(B, std.math.inf(f64))), splat(B, 0), r);
    return select(neg_a, sub(splat(B, 2), r), r);
}
fn sinPi(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    const xi = nearbyint(mul(a, splat(B, 2)));
    const xr = mul(sub(a, mul(xi, splat(B, 0.5))), splat(B, bitConst(T, if (T == f32) 0x40490fdb else 0x400921fb54442d18)));
    const n = quadrantOf(xi);
    const tmp = select(ge(n, splat(B, 2)), splat(B, 1), splat(B, 0));
    const swap = fma(splat(B, -2), tmp, n);
    const sign_bit = bitwiseXor(bitofsign(a), select(neq(tmp, splat(B, 0)), splat(B, signmaskFloat(T)), splat(B, 0)));
    const z = mul(xr, xr);
    const se = sinEval(z, xr);
    const ce = cosEval(z);
    const z1 = select(eq(swap, splat(B, 0)), se, ce);
    return bitwiseXor(z1, sign_bit);
}

fn gammalnB(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) return horner(B, &.{ 0x3ed87730, 0x3ea51a64, 0xbd89f07e, 0x3ca89ed8, 0xbbf164fd, 0x3b3ba883, 0xbaabeab1, 0x3a1ebb94 }, x);
    @compileError("gammalnB is f32 only");
}

fn gammalnC(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) return horner(B, &.{ 0xbf13c468, 0x3f528d34, 0xbecd27a8, 0x3e8a898b, 0xbe53c04f, 0x3e2d4dab, 0xbe22d329, 0x3e0c3c4f }, x);
    @compileError("gammalnC is f32 only");
}

fn gammaln2(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) return horner(B, &.{ 0x3daaaa94, 0xbb358701, 0x3a31fd69 }, x);
    @compileError("gammaln2 is f32 only");
}

fn gammaln1(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f64) return div(horner(B, &.{ 0xc12a0c675418055e, 0xc13a45890219f20b, 0xc131bc82f994db51, 0xc1143d73f89089e5, 0xc0e2f234355bb93e, 0xc09589018ff36761 }, x), horner(B, &.{ 0xc13ece4b6a11e14a, 0xc1435255892ff34c, 0xc131628671950043, 0xc10aeb84b9744c9b, 0xc0d0aa0d7b89d757, 0xc075fd0d1cf312b2, 0x3ff0000000000000 }, x));
    @compileError("gammaln1 is f64 only");
}

fn gammalnA(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f64) return horner(B, &.{ 0x3fb555555555554b, 0xbf66c16c16b0a5a1, 0x3f4a019f20dc5ebb, 0xbf437fbdb580e943, 0x3f4a985027336661 }, x);
    @compileError("gammalnA is f64 only");
}

fn lgammaF32(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const nanv = splat(B, bitConst(f32, 0xffffffff));
    const infv = splat(B, std.math.inf(f32));
    var inf_result = logicalAnd(le(a, splat(B, 0)), isFlint(a));
    const x = select(inf_result, nanv, a);
    const q = abs(x);
    inf_result = logicalOr(eq(x, infv), inf_result);
    const ltza = lt(a, splat(B, 0));
    const r1 = lgammaOtherF32(q);
    const r = select(inf_result, infv, lgammaNegativeF32(q, r1));
    const r2 = select(ltza, r, r1);
    return select(eq(a, splat(B, -std.math.inf(f32))), nanv, select(inf_result, infv, r2));
}

fn lgammaNegativeF32(q: anytype, w: @TypeOf(q)) @TypeOf(q) {
    const B = @TypeOf(q);
    const p = floor(q);
    var z = sub(q, p);
    z = select(lt(z, splat(B, 0.5)), sub(z, splat(B, 1)), z);
    z = mul(q, sinPi(z));
    const invpi = splat(B, bitConst(f32, 0x3ea2f983));
    return sub(neg(log(mul(invpi, abs(z)))), w);
}

fn lgammaOtherF32(xin: anytype) @TypeOf(xin) {
    const B = @TypeOf(xin);
    const x = xin;
    const xlt650 = lt(x, splat(B, @as(f32, 6.5)));
    var r0x = x;
    var r0z = x;
    var r0s = splat(B, 1);
    var p = splat(B, bitConst(f32, 0xffffffff));
    var z = splat(B, 1);
    var tx = select(xlt650, x, splat(B, 0));
    var nx = splat(B, 0);
    const xge150 = ge(x, splat(B, @as(f32, 1.5)));
    var txgt250 = gt(tx, splat(B, @as(f32, 2.5)));
    while (any(logicalAnd(xge150, txgt250))) {
        nx = select(txgt250, sub(nx, splat(B, 1)), nx);
        tx = select(txgt250, add(x, nx), tx);
        z = select(txgt250, mul(z, tx), z);
        txgt250 = gt(tx, splat(B, @as(f32, 2.5)));
    }
    r0x = select(xge150, sub(add(x, nx), splat(B, 2)), x);
    r0z = select(xge150, z, r0z);
    r0s = select(xge150, splat(B, 1), r0s);

    const xge125 = ge(x, splat(B, @as(f32, 1.25)));
    const xge125t = logicalAnd(xge125, logicalNot(xge150));
    if (any(xge125)) {
        r0x = select(xge125t, sub(x, splat(B, 1)), r0x);
        r0z = select(xge125t, mul(z, x), r0z);
        r0s = select(xge125t, splat(B, -1), r0s);
    }

    const xge075 = ge(x, splat(B, @as(f32, 0.75)));
    const kernelC = logicalAnd(xge075, logicalNot(xge125));
    if (any(kernelC)) {
        r0x = select(kernelC, sub(x, splat(B, 1)), x);
        r0z = select(kernelC, splat(B, 1), r0z);
        r0s = select(kernelC, splat(B, -1), r0s);
        p = gammalnC(f32, r0x);
    }

    var txlt150 = logicalAnd(lt(tx, splat(B, @as(f32, 1.5))), logicalNot(xge075));
    const orig = txlt150;
    while (any(txlt150)) {
        z = select(txlt150, mul(z, tx), z);
        nx = select(txlt150, add(nx, splat(B, 1)), nx);
        tx = select(txlt150, add(x, nx), tx);
        txlt150 = logicalAnd(lt(tx, splat(B, @as(f32, 1.5))), logicalNot(xge075));
    }
    r0x = select(orig, sub(add(r0x, nx), splat(B, 2)), r0x);
    r0z = select(orig, z, r0z);
    r0s = select(orig, splat(B, -1), r0s);
    p = select(kernelC, p, gammalnB(f32, r0x));

    r0z = select(xlt650, abs(r0z), x);
    const m = log(r0z);
    const rr1 = fma(r0x, p, mul(r0s, m));
    var rr2 = fma(sub(x, splat(B, 0.5)), m, sub(splat(B, bitConst(f32, 0x3f6b3f8e)), x));
    rr2 = add(rr2, div(gammaln2(f32, div(splat(B, 1), mul(x, x))), x));
    return select(xlt650, rr1, rr2);
}

fn lgammaF64(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const nanv = splat(B, bitConst(f64, 0xffffffffffffffff));
    const infv = splat(B, std.math.inf(f64));
    var inf_result = logicalAnd(le(a, splat(B, 0)), isFlint(a));
    const x0 = select(inf_result, nanv, a);
    const q = abs(x0);
    inf_result = eq(q, infv);
    const big = lt(a, splat(B, -34));
    var r = nanv;
    if (any(big)) r = lgammaLargeNegative(q);
    const r1 = lgammaOtherF64(select(big, splat(B, 1), a));
    const r2 = select(big, r, r1);
    return select(eq(a, splat(B, -std.math.inf(f64))), nanv, select(inf_result, infv, r2));
}

fn lgammaLargeNegative(q: anytype) @TypeOf(q) {
    const B = @TypeOf(q);
    const w = lgamma(q);
    const p = floor(q);
    var z = sub(q, p);
    z = select(lt(z, splat(B, 0.5)), sub(z, splat(B, 1)), z);
    z = abs(mul(q, sinPi(z)));
    const logpi = splat(B, bitConst(f64, 0x3ff250d048e7a1bd));
    return sub(sub(logpi, log(z)), w);
}

fn lgammaOtherF64(xx: anytype) @TypeOf(xx) {
    const B = @TypeOf(xx);
    var x = xx;
    const small = lt(x, splat(B, 13));
    var z = splat(B, 1);
    var p = splat(B, 0);
    var u = select(small, x, splat(B, 0));
    var t1 = ge(u, splat(B, 3));
    while (any(t1)) {
        p = select(t1, sub(p, splat(B, 1)), p);
        u = select(t1, add(x, p), u);
        z = select(t1, mul(z, u), z);
        t1 = ge(u, splat(B, 3));
    }
    var t2 = lt(u, splat(B, 2));
    while (any(t2)) {
        z = select(t2, div(z, u), z);
        p = select(t2, add(p, splat(B, 1)), p);
        u = select(t2, add(x, p), u);
        t2 = lt(u, splat(B, 2));
    }
    z = abs(z);
    x = add(x, sub(p, splat(B, 2)));
    const r1 = add(mul(x, gammaln1(f64, x)), log(z));
    var r2 = fma(sub(xx, splat(B, 0.5)), log(xx), sub(splat(B, bitConst(f64, 0x3fed67f1c864beb5)), xx));
    const pp = div(splat(B, 1), mul(xx, xx));
    r2 = add(r2, div(gammalnA(f64, pp), xx));
    return select(small, r1, r2);
}

/// 伽马函数的对数; 与 xsimd 的 common `lgamma` 同式。
pub fn lgamma(a: anytype) @TypeOf(a) {
    const T = scalarOf(@TypeOf(a));
    if (comptime T == f32) return lgammaF32(a);
    if (comptime T == f64) return lgammaF64(a);
    @compileError("lgamma requires a floating point batch");
}

fn stirlingKernel(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) return horner(B, &.{ 0x3daaaaab, 0x3b638e39, 0xbb2fb930, 0xb970b359 }, x);
    return horner(B, &.{ 0x3fb5555555555986, 0x3f6c71c71b98c5fd, 0xbf65f72607d44fd7, 0xbf2e166b27e61d7c, 0x3f49cc72592d7293 }, x);
}

fn stirling(comptime T: type, a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const split = splat(B, if (T == f32) bitConst(f32, 0x41d628f6) else bitConst(f64, 0x4061e083ba3443d4));
    const large = splat(B, if (T == f32) bitConst(f32, 0x420c28f3) else bitConst(f64, 0x4065800000000000));
    const x = select(ge(a, splat(B, 0)), a, splat(B, bitConst(T, if (T == f32) 0xffffffff else 0xffffffffffffffff)));
    var w = div(splat(B, 1), x);
    w = fma(w, stirlingKernel(T, w), splat(B, 1));
    var y = exp(neg(x));
    const small = lt(x, split);
    var z = sub(x, splat(B, 0.5));
    z = select(small, z, mul(splat(B, 0.5), z));
    const v = exp(mul(z, log(abs(x))));
    y = mul(y, v);
    y = select(small, y, mul(y, v));
    y = mul(y, mul(splat(B, bitConst(T, if (T == f32) 0x40206c99 else 0x40040d931ff62704)), w));
    y = select(isinf(x), x, y);
    return select(gt(x, large), splat(B, std.math.inf(T)), y);
}

fn tgammaKernel(comptime T: type, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    if (comptime T == f32) return horner(B, &.{ 0x3f800000, 0x3ed87799, 0x3ed2d411, 0x3da82a34, 0x3d93ae7c, 0x3b91db14, 0x3ba90c99, 0x3ad28b22 }, x);
    return div(horner(B, &.{ 0x3ff0000000000000, 0x3fdfa1373993e312, 0x3fca8da9dcae7d31, 0x3fa863d918c423d3, 0x3f8557cde9db14b0, 0x3f5384e3e686bfab, 0x3f24fcb839982153 }, x), horner(B, &.{ 0x3ff0000000000000, 0x3fb24944c9cd3c51, 0xbfce071a9d4287c2, 0x3fa25779e33fde67, 0x3f8831ed5b1bb117, 0xbf7240e4e750b44a, 0x3f41ae8a29152573, 0xbef8487a8400d3af }, x));
}

fn tgammaLargeNegative(comptime T: type, a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const st = stirling(T, a);
    const p = floor(a);
    const sgn = select(isFlint(mul(p, splat(B, 0.5))), splat(B, -1), splat(B, 1));
    var z = sub(a, p);
    z = select(lt(z, splat(B, 0.5)), sub(z, splat(B, 1)), z);
    z = abs(mul(a, sinPi(z)));
    return div(mul(sgn, splat(B, bitConst(T, if (T == f32) 0x40490fdb else 0x400921fb54442d18))), mul(z, st));
}

fn tgammaOther(comptime T: type, a: anytype, mask: BoolOf(@TypeOf(a))) @TypeOf(a) {
    const B = @TypeOf(a);
    var x = select(mask, splat(B, 2), a);
    const inf_result = eq(a, splat(B, std.math.inf(T)));
    x = select(inf_result, splat(B, 2), x);
    const huge_thr: T = if (T == f32) 36.0 else 173.0;
    x = select(gt(x, splat(B, huge_thr)), splat(B, 2), x);
    var z = splat(B, 1);
    var t1 = ge(x, splat(B, 3));
    while (any(t1)) {
        x = select(t1, sub(x, splat(B, 1)), x);
        z = select(t1, mul(z, x), z);
        t1 = ge(x, splat(B, 3));
    }
    t1 = lt(x, splat(B, 0));
    while (any(t1)) {
        z = select(t1, div(z, x), z);
        x = select(t1, add(x, splat(B, 1)), x);
        t1 = lt(x, splat(B, 0));
    }
    var t2 = lt(x, splat(B, 2));
    while (any(t2)) {
        z = select(t2, div(z, x), z);
        x = select(t2, add(x, splat(B, 1)), x);
        t2 = lt(x, splat(B, 2));
    }
    x = mul(z, tgammaKernel(T, sub(x, splat(B, 2))));
    return select(inf_result, a, x);
}

/// 伽马函数; 与 xsimd 的 common `tgamma` 同式。
pub fn tgamma(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const T = scalarOf(B);
    if (comptime !isFloat(T)) @compileError("tgamma requires a floating point batch");
    const nanv = splat(B, bitConst(T, if (T == f32) 0xffffffff else 0xffffffffffffffff));
    var nan_result = logicalAnd(lt(a, splat(B, 0)), isFlint(a));
    nan_result = logicalOr(isnan(a), nan_result);
    const q = abs(a);
    const big = lt(a, splat(B, -33));
    const r = tgammaLargeNegative(T, q);
    const r1 = tgammaOther(T, a, big);
    var r2 = select(big, r, r1);
    const huge_thr: T = if (T == f32) 36.0 else 173.0;
    r2 = select(gt(a, splat(B, huge_thr)), splat(B, std.math.inf(T)), r2);
    const zres = select(eq(a, splat(B, 0)), copysign(splat(B, std.math.inf(T)), a), select(nan_result, nanv, r2));
    return zres;
}
// ---------------------------------------------------------------------------
// 归约
// ---------------------------------------------------------------------------

const ReduceOp = enum { add, mul, min, max };

fn applyReduce(comptime op: ReduceOp, a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return switch (op) {
        .add => add(a, b),
        .mul => mul(a, b),
        .min => min(a, b),
        .max => max(a, b),
    };
}

fn reduceRec(comptime T: type, comptime n: usize, v: @Vector(n, T), comptime op: ReduceOp) T {
    if (n == 1) return v[0];
    const h = n / 2;
    const lo: @Vector(h, T) = @shuffle(T, v, undefined, iotaMask(h, 0, 1));
    const hi: @Vector(h, T) = @shuffle(T, v, undefined, iotaMask(h, @intCast(h), 1));
    const s = switch (op) {
        .add, .mul => applyReduce(op, lo, hi),
        .min, .max => applyReduce(op, hi, lo),
    };
    return reduceRec(T, h, s, op);
}

fn reduceAddF32(comptime n: usize, v: @Vector(n, f32)) f32 {
    if (n == 1) return v[0];
    if (n == 2) return v[0] + v[1];
    if (n == 4) return (v[0] + v[1]) + (v[2] + v[3]);
    const h = n / 2;
    const lo: @Vector(h, f32) = @shuffle(f32, v, undefined, iotaMask(h, 0, 1));
    const hi: @Vector(h, f32) = @shuffle(f32, v, undefined, iotaMask(h, @intCast(h), 1));
    return reduceAddF32(h, add(lo, hi));
}

/// 归约求和; f32 按 xsimd AVX2 的「先并半, 再相邻两两」顺序, 其余类型按对半树。
pub fn reduceAdd(a: anytype) scalarOf(@TypeOf(a)) {
    if (comptime scalarOf(@TypeOf(a)) == f32) return reduceAddF32(lanesOf(@TypeOf(a)), a);
    return reduceRec(scalarOf(@TypeOf(a)), lanesOf(@TypeOf(a)), a, .add);
}

pub fn reduceMul(a: anytype) scalarOf(@TypeOf(a)) {
    return reduceRec(scalarOf(@TypeOf(a)), lanesOf(@TypeOf(a)), a, .mul);
}

/// 归约最小值; 每层取 `min(高半, 低半)`, NaN 传播顺序与 xsimd 一致。
pub fn reduceMin(a: anytype) scalarOf(@TypeOf(a)) {
    return reduceRec(scalarOf(@TypeOf(a)), lanesOf(@TypeOf(a)), a, .min);
}

pub fn reduceMax(a: anytype) scalarOf(@TypeOf(a)) {
    return reduceRec(scalarOf(@TypeOf(a)), lanesOf(@TypeOf(a)), a, .max);
}

// ---------------------------------------------------------------------------
// 洗牌
// ---------------------------------------------------------------------------

fn iotaMask(comptime n: usize, comptime start: i32, comptime step: i32) @Vector(n, i32) {
    var mask: [n]i32 = undefined;
    for (0..n) |i| mask[i] = start + @as(i32, @intCast(i)) * step;
    return mask;
}

fn rotateMask(comptime n: usize, comptime m: usize) @Vector(n, i32) {
    var mask: [n]i32 = undefined;
    for (0..n) |i| mask[i] = @intCast((i + m) % n);
    return mask;
}

/// 按索引向量重排 lane; 索引按 lane 数取模 (与 AVX2 的 `permutevar` 一致)。
pub fn swizzle(a: anytype, indices: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const I = @TypeOf(indices);
    const n = lanesOf(B);
    if (lanesOf(I) != n) @compileError("index batch length mismatch");
    const src: [n]scalarOf(B) = a;
    var out: B = undefined;
    inline for (0..n) |i| {
        const idx: UintOf(scalarOf(I)) = @bitCast(indices[i]);
        const raw: usize = @intCast(idx);
        out[i] = src[raw & (n - 1)];
    }
    return out;
}

/// 整批向左循环移 `M` 个 lane。
pub fn rotateLeft(comptime M: usize, a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const n = lanesOf(B);
    const m = M % n;
    return @shuffle(scalarOf(B), a, undefined, rotateMask(n, m));
}

/// 整批向右循环移 `M` 个 lane。
pub fn rotateRight(comptime M: usize, a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    const n = lanesOf(B);
    const m = M % n;
    return rotateLeft(n - m, a);
}

/// 原地转置 `N` 个批次组成的 `N x N` 矩阵; `matrix.len` 必须等于批次长度。
pub fn transpose(matrix: anytype) !void {
    const M = @TypeOf(matrix);
    const B = std.meta.Elem(M);
    const N = lanesOf(B);
    if (matrix.len != N) return error.InvalidLength;
    const T = scalarOf(B);
    var tmp: [N][N]T = undefined;
    for (0..N) |i| tmp[i] = matrix[i];
    for (0..N) |i| {
        var row: [N]T = undefined;
        for (0..N) |j| row[j] = tmp[j][i];
        matrix[i] = row;
    }
}

/// 低半区交错: 结果 [x0, y0, x1, y1, ...]，只取各自前 N/2 个 lane。
pub fn zipLo(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    const B = @TypeOf(x);
    const n = lanesOf(B);
    var out: B = undefined;
    inline for (0..n / 2) |i| {
        out[2 * i] = x[i];
        out[2 * i + 1] = y[i];
    }
    return out;
}

/// 高半区交错: 结果 [x[N/2], y[N/2], x[N/2+1], y[N/2+1], ...]。
pub fn zipHi(x: anytype, y: @TypeOf(x)) @TypeOf(x) {
    const B = @TypeOf(x);
    const n = lanesOf(B);
    var out: B = undefined;
    inline for (0..n / 2) |i| {
        out[2 * i] = x[n / 2 + i];
        out[2 * i + 1] = y[n / 2 + i];
    }
    return out;
}

/// 整批按字节向左滑 `bytes` 个字节 (低字节补 0); 只支持整数批次。
pub fn slideLeft(comptime bytes: usize, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("slideLeft requires an integer batch");
    const n = lanesOf(B) * @sizeOf(T);
    const src: [n]u8 = @bitCast(x);
    var dst: [n]u8 = std.mem.zeroes([n]u8);
    for (0..n) |i| {
        if (i >= bytes) dst[i] = src[i - bytes];
    }
    return @bitCast(dst);
}

/// 整批按字节向右滑 `bytes` 个字节 (高字节补 0); 只支持整数批次。
pub fn slideRight(comptime bytes: usize, x: anytype) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    if (comptime !isInt(T)) @compileError("slideRight requires an integer batch");
    const n = lanesOf(B) * @sizeOf(T);
    const src: [n]u8 = @bitCast(x);
    var dst: [n]u8 = std.mem.zeroes([n]u8);
    for (0..n) |i| {
        if (i + bytes < n) dst[i] = src[i + bytes];
    }
    return @bitCast(dst);
}

/// 按 `mask` 取出 lane 并压到前面, 其余补 0。
pub fn compress(x: anytype, mask: BoolOf(@TypeOf(x))) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    const src: [lanesOf(B)]T = x;
    var out: [lanesOf(B)]T = std.mem.zeroes([lanesOf(B)]T);
    var j: usize = 0;
    inline for (0..lanesOf(B)) |i| {
        if (mask[i]) {
            out[j] = src[i];
            j += 1;
        }
    }
    return out;
}

/// 把 `x` 的前几个 lane 依次放进 `mask` 选中的槽位, 其余补 0。
pub fn expand(x: anytype, mask: BoolOf(@TypeOf(x))) @TypeOf(x) {
    const B = @TypeOf(x);
    const T = scalarOf(B);
    const src: [lanesOf(B)]T = x;
    var out: [lanesOf(B)]T = std.mem.zeroes([lanesOf(B)]T);
    var j: usize = 0;
    inline for (0..lanesOf(B)) |i| {
        if (mask[i]) {
            out[i] = src[j];
            j += 1;
        }
    }
    return out;
}

/// 正无穷批次。
pub fn infinity(comptime B: type) B {
    if (comptime !isFloat(scalarOf(B))) @compileError("infinity requires a floating point batch");
    return splat(B, std.math.inf(scalarOf(B)));
}

/// 负无穷批次。
pub fn minusInfinity(comptime B: type) B {
    if (comptime !isFloat(scalarOf(B))) @compileError("minusInfinity requires a floating point batch");
    return splat(B, -std.math.inf(scalarOf(B)));
}

/// 整数取余; 与 xsimd 的 `mod` 同义 (`%`)。
pub fn mod(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    if (comptime !isInt(scalarOf(@TypeOf(a)))) @compileError("mod requires an integer batch");
    return @rem(a, b);
}

/// 是否为偶数; 浮点按有限整数判断, 整数看最低位。
pub fn isEven(a: anytype) BoolOf(@TypeOf(a)) {
    const B = @TypeOf(a);
    if (comptime isFloat(scalarOf(B))) return isFlint(mul(a, splat(B, 0.5)));
    return eq(bitwiseAnd(a, splat(B, 1)), splat(B, 0));
}

/// 是否为奇数。
pub fn isOdd(a: anytype) BoolOf(@TypeOf(a)) {
    return logicalNot(isEven(a));
}

/// 布尔批次的类型转换; 本模块的布尔批次不带元素类型, 因此是恒等。
pub fn batchBoolCast(comptime B: type, a: anytype) B {
    return a;
}

/// 取编译期下标 `I` 的 lane。
pub fn get(comptime I: usize, a: anytype) scalarOf(@TypeOf(a)) {
    const arr: [lanesOf(@TypeOf(a))]scalarOf(@TypeOf(a)) = a;
    return arr[I];
}

/// 返回把编译期下标 `I` 改为 `val` 的副本。
pub fn insert(comptime I: usize, a: anytype, val: scalarOf(@TypeOf(a))) @TypeOf(a) {
    var arr: [lanesOf(@TypeOf(a))]scalarOf(@TypeOf(a)) = a;
    arr[I] = val;
    return arr;
}

/// 前导 `false` 的个数 (与 xsimd 的 `countl_zero` 同义)。
pub fn countlZero(mask: anytype) usize {
    const arr: [lanesOf(@TypeOf(mask))]bool = mask;
    var i: usize = 0;
    while (i < arr.len and !arr[i]) i += 1;
    return i;
}

/// 前导 `true` 的个数。
pub fn countlOne(mask: anytype) usize {
    const arr: [lanesOf(@TypeOf(mask))]bool = mask;
    var i: usize = 0;
    while (i < arr.len and arr[i]) i += 1;
    return i;
}

/// 尾部 `false` 的个数。
pub fn countrZero(mask: anytype) usize {
    const arr: [lanesOf(@TypeOf(mask))]bool = mask;
    var i: usize = arr.len;
    while (i > 0 and !arr[i - 1]) i -= 1;
    return arr.len - i;
}

/// 尾部 `true` 的个数。
pub fn countrOne(mask: anytype) usize {
    const arr: [lanesOf(@TypeOf(mask))]bool = mask;
    var i: usize = arr.len;
    while (i > 0 and arr[i - 1]) i -= 1;
    return arr.len - i;
}
