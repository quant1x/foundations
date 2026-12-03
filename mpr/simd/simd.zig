// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! SIMD batch 原语: 定长向量上的逐元素运算、比较、归约与内存搬运。
//!
//! 语义锚定 xsimd 14.3.0 (BSD-3-Clause): 同一个函数在 Zig 侧的结果与 xsimd
//! 在 x86-64 AVX2 + FMA 构建下逐位一致。对拍方式见 `simd.md` §4.6。
//!
//! **支持的元素类型**: `f32` / `f64` / `i32` / `i64` / `u32` / `u64`。
//! 8 / 16 位标量在 xsimd 里各 ISA 的洗牌口 (swizzle) 语义不一致, 本模块暂不收录。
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
//! **不保证逐位一致的部分**: `rsqrt` / `reciprocal` 在 xsimd 里用近似指令
//! (`rcpps` / `rsqrtps`), 结果随 ISA 与 CPU 变化, 本模块不提供; NaN 的载荷与
//! 符号位不在对拍范围内 (只要求同为 NaN)。

const std = @import("std");

/// 本模块支持的元素类型。
pub const scalar_types = [_]type{ f32, f64, i32, i64, u32, u64 };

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
        i32, i64 => true,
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
        f32, i32, u32 => i32,
        f64, i64, u64 => i64,
        else => @compileError("unsupported scalar type: " ++ @typeName(T)),
    };
}

/// 同宽度的无符号整数类型。
pub fn UintOf(comptime T: type) type {
    return switch (T) {
        f32, i32, u32 => u32,
        f64, i64, u64 => u64,
        else => @compileError("unsupported scalar type: " ++ @typeName(T)),
    };
}

/// 同宽度的浮点类型 (i32 / u32 → f32, i64 / u64 → f64)。
pub fn FloatOf(comptime T: type) type {
    return switch (T) {
        f32, i32, u32 => f32,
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

/// 偶数 lane 做 `x*y+z`、奇数 lane 做 `x*y-z` (xsimd 的 `fmas`)。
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
