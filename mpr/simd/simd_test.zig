// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! simd 的用例。
//!
//! 主用例把同一批输入喂给 Zig 实现, 逐行比对 `testdata/simd_xsimd_avx2.txt` ——
//! 那是 xsimd 14.3.0 在 x86-64 AVX2 + FMA 下算出的原始位模式, 由
//! `simd_xsimd_ref.cpp` 生成。数值逐位比较; 两侧同为 NaN 时视为相等 (NaN 的
//! 符号与载荷由编译器与指令选择决定, 不属于本模块的契约)。

const std = @import("std");
const simd = @import("simd.zig");
const generic = @import("simd_generic.zig");

const golden = @embedFile("testdata/simd_xsimd_avx2.txt");
const kScalars = 64;

/// 定长输出缓冲: 参考文本约 250 KiB。
const Out = struct {
    buf: []u8,
    len: usize = 0,

    fn put(self: *Out, comptime fmt: []const u8, args: anytype) !void {
        const s = try std.fmt.bufPrint(self.buf[self.len..], fmt, args);
        self.len += s.len;
    }

    fn writeAll(self: *Out, s: []const u8) !void {
        if (self.len + s.len > self.buf.len) return error.NoSpaceLeft;
        @memcpy(self.buf[self.len..][0..s.len], s);
        self.len += s.len;
    }

    fn items(self: *const Out) []const u8 {
        return self.buf[0..self.len];
    }
};

fn isFloatType(comptime T: type) bool {
    return T == f32 or T == f64;
}

fn BitsOf(comptime T: type) type {
    return switch (T) {
        i8, u8 => u8,
        i16, u16 => u16,
        f32, i32, u32 => u32,
        f64, i64, u64 => u64,
        else => @compileError("unsupported scalar type"),
    };
}

fn bits(v: anytype) BitsOf(@TypeOf(v)) {
    return @bitCast(v);
}

fn typeName(comptime T: type) []const u8 {
    return switch (T) {
        f32 => "f32",
        f64 => "f64",
        i8 => "i8",
        i16 => "i16",
        i32 => "i32",
        u8 => "u8",
        u16 => "u16",
        u32 => "u32",
        i64 => "i64",
        u64 => "u64",
        else => @compileError("unsupported scalar type"),
    };
}

fn sm64(state: *u64) u64 {
    state.* +%= 0x9e3779b97f4a7c15;
    var z = state.*;
    z = (z ^ (z >> 30)) *% 0xbf58476d1ce4e5b9;
    z = (z ^ (z >> 27)) *% 0x94d049bb133111eb;
    return z ^ (z >> 31);
}

/// 与 `simd_xsimd_ref.cpp` 的 `corpus_bits` 逐值相同: 边界值在前, 再补确定性伪随机。
fn corpus(comptime T: type) [kScalars]T {
    const U = BitsOf(T);
    const edges: []const U = switch (T) {
        f32 => &.{
            0x00000000, 0x80000000, 0x00000001, 0x807fffff,
            0x00800000, 0x80800000, 0x3f800000, 0xbf800000,
            0x3fc00000, 0xbfc00000, 0x40200000, 0xc0200000,
            0x3f000000, 0xbf000000, 0x3eaaaaab, 0xbeaaaaab,
            0x42f60000, 0xc2f60000, 0x477fff00, 0xc77fff00,
            0x4b000000, 0x4b800000, 0x4f000000, 0xcf000000,
            0x7f7fffff, 0xff7fffff, 0x7f800000, 0xff800000,
            0x7fc00000, 0xffc00001, 0x7fa00001, 0x34000000,
        },
        f64 => &.{
            0x0000000000000000, 0x8000000000000000,
            0x0000000000000001, 0x800fffffffffffff,
            0x0010000000000000, 0x8010000000000000,
            0x3ff0000000000000, 0xbff0000000000000,
            0x3ff8000000000000, 0xbff8000000000000,
            0x4004000000000000, 0xc004000000000000,
            0x3fe0000000000000, 0xbfe0000000000000,
            0x3fd5555555555555, 0xbfd5555555555555,
            0x405ec00000000000, 0xc05ec00000000000,
            0x40efffe000000000, 0xc0efffe000000000,
            0x4330000000000000, 0x4340000000000000,
            0x41e0000000000000, 0xc1e0000000000000,
            0x7fefffffffffffff, 0xffefffffffffffff,
            0x7ff0000000000000, 0xfff0000000000000,
            0x7ff8000000000000, 0xfff8000000000001,
            0x7ff4000000000001, 0x3cb0000000000000,
        },
        i8 => &.{
            0x00, 0x01, 0xff, 0x7f, 0x80, 0x7e, 0x81, 0x02, 0xfe, 0x40,
            0xc0, 0x03, 0xfd, 0x55, 0xaa, 0x0f, 0xf0, 0x08, 0xf8, 0x12,
        },
        u8 => &.{
            0x00, 0x01, 0x02, 0x03, 0xff, 0xfe, 0x7f, 0x80, 0x10, 0xf0,
            0x55, 0xaa, 0x40, 0xc0, 0x12, 0x0f, 0x08, 0x04, 0xf8, 0x01,
        },
        i16 => &.{
            0x0000, 0x0001, 0xffff, 0x7fff, 0x8000, 0x7ffe, 0x8001, 0x0002,
            0xfffe, 0x4000, 0xc000, 0x0100, 0xff00, 0x5555, 0xaaaa, 0x0003,
            0x00ff, 0xff01, 0x1234, 0xedcc,
        },
        u16 => &.{
            0x0000, 0x0001, 0x0002, 0x0003, 0xffff, 0xfffe, 0x7fff, 0x8000,
            0x0100, 0xff00, 0x5555, 0xaaaa, 0x4000, 0xc000, 0x1234, 0x00ff,
            0x0800, 0x0004, 0xfff8, 0x0001,
        },
        i32 => &.{
            0x00000000, 0x00000001, 0xffffffff, 0x7fffffff, 0x80000000,
            0x7ffffffe, 0x80000001, 0x00000002, 0xfffffffe, 0x40000000,
            0xc0000000, 0x00010000, 0xffff0000, 0x55555555, 0xaaaaaaaa,
            0x7fff0000, 0x80010000, 0x00000003, 0xfffffffd, 0x12345678,
        },
        u32 => &.{
            0x00000000, 0x00000001, 0x00000002, 0x00000003, 0xffffffff,
            0xfffffffe, 0x7fffffff, 0x80000000, 0x00010000, 0xffff0000,
            0x55555555, 0xaaaaaaaa, 0x40000000, 0xc0000000, 0x12345678,
            0x7fff0000, 0x80010000, 0x00000004, 0x00ffffff, 0x01000000,
        },
        i64 => &.{
            0x0000000000000000, 0x0000000000000001, 0xffffffffffffffff,
            0x7fffffffffffffff, 0x8000000000000000, 0x7ffffffffffffffe,
            0x8000000000000001, 0x0000000000000002, 0xfffffffffffffffe,
            0x4000000000000000, 0xc000000000000000, 0x0000000100000000,
            0xffffffff00000000, 0x5555555555555555, 0xaaaaaaaaaaaaaaaa,
            0x0000000000000003, 0x00000000ffffffff, 0xffffffff00000001,
            0x0123456789abcdef, 0xfedcba9876543210,
        },
        u64 => &.{
            0x0000000000000000, 0x0000000000000001, 0x0000000000000002,
            0x0000000000000003, 0xffffffffffffffff, 0xfffffffffffffffe,
            0x7fffffffffffffff, 0x8000000000000000, 0x0000000100000000,
            0xffffffff00000000, 0x5555555555555555, 0xaaaaaaaaaaaaaaaa,
            0x4000000000000000, 0xc000000000000000, 0x0123456789abcdef,
            0xfedcba9876543210, 0x00000000ffffffff, 0xffffffff00000001,
            0x0000000000000004, 0x0000000100000000,
        },
        else => unreachable,
    };
    var out: [kScalars]T = undefined;
    for (edges, 0..) |e, i| out[i] = @bitCast(e);
    var state: u64 = 0x243f6a8885a308d3 ^ @as(u64, @sizeOf(T) * 0x9e37);
    var i: usize = edges.len;
    while (i < kScalars) : (i += 1) {
        var r: U = @truncate(sm64(&state));
        if (comptime T == f32) r = (r & 0x807fffff) | 0x3f000000;
        if (comptime T == f64) r = (r & 0x800fffffffffffff) | 0x3fe0000000000000;
        out[i] = @bitCast(r);
    }
    return out;
}

fn writeHex(w: anytype, v: anytype) !void {
    const b = bits(v);
    if (comptime @bitSizeOf(@TypeOf(b)) == 64) {
        try w.put(" {x:0>16}", .{b});
    } else {
        try w.put(" {x:0>8}", .{b});
    }
}

fn putVec(w: anytype, comptime T: type, comptime R: type, comptime N: usize, name: []const u8, v: @Vector(N, R)) !void {
    try w.put("{s} {s} {d}", .{ name, typeName(T), N });
    inline for (0..N) |i| try writeHex(w, v[i]);
    try w.writeAll("\n");
}

fn putBool(w: anytype, comptime T: type, comptime N: usize, name: []const u8, v: @Vector(N, bool)) !void {
    try w.put("{s} {s} {d}", .{ name, typeName(T), N });
    inline for (0..N) |i| try w.put(" {d}", .{@intFromBool(v[i])});
    try w.writeAll("\n");
}

fn putScalar(w: anytype, comptime T: type, name: []const u8, v: T) !void {
    try w.put("{s} {s} 1", .{ name, typeName(T) });
    try writeHex(w, v);
    try w.writeAll("\n");
}

fn lgammaSafe(comptime T: type, comptime N: usize, v: @Vector(N, T)) bool {
    if (comptime T != f64) return true;
    inline for (0..N) |i| {
        if (v[i] < -34.0) return false;
    }
    return true;
}

fn tgammaSafe(comptime T: type, comptime N: usize, v: @Vector(N, T)) bool {
    const huge: T = 10000.0;
    inline for (0..N) |i| {
        if (v[i] > huge) return false;
    }
    return true;
}

fn castable(comptime T: type, comptime N: usize, v: @Vector(N, T)) bool {
    if (comptime @sizeOf(T) != 8) return true;
    inline for (0..N) |i| {
        if (!(v[i] == v[i]) or v[i] < -9223372036854775808.0 or v[i] >= 9223372036854775808.0) return false;
    }
    return true;
}

/// 与 `simd_xsimd_ref.cpp` 的 `run_type` 同序输出同一批运算结果。
fn runType(w: anytype, comptime T: type, comptime N: usize, xs: [kScalars]T) !void {
    const B = simd.Batch(T, N);
    const M = kScalars / N;
    var vs: [M]B = undefined;
    for (0..M) |i| vs[i] = simd.load(B, xs[i * N ..].ptr);

    for (0..M) |i| try putVec(w, T, T, N, "neg", simd.neg(vs[i]));
    for (0..M) |i| try putVec(w, T, T, N, "incr", simd.incr(vs[i]));
    for (0..M) |i| try putVec(w, T, T, N, "decr", simd.decr(vs[i]));
    for (0..M) |i| try putVec(w, T, T, N, "abs", simd.abs(vs[i]));

    for (0..M) |i| try putVec(w, T, T, N, "add", simd.add(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "sub", simd.sub(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "mul", simd.mul(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| {
        var d = vs[(i * 5 + 3) % M];
        if (comptime !isFloatType(T)) d = simd.select(simd.eq(d, simd.splat(B, 0)), simd.splat(B, 1), d);
        try putVec(w, T, T, N, "div", simd.div(vs[i], d));
    }
    for (0..M) |i| try putVec(w, T, T, N, "min", simd.min(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "max", simd.max(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "select", simd.select(simd.lt(vs[i], vs[(i * 5 + 3) % M]), vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "incr_if", simd.incrIf(vs[i], simd.lt(vs[i], vs[(i * 5 + 3) % M])));
    for (0..M) |i| try putVec(w, T, T, N, "decr_if", simd.decrIf(vs[i], simd.lt(vs[i], vs[(i * 5 + 3) % M])));

    for (0..M) |i| try putVec(w, T, T, N, "bitand", simd.bitwiseAnd(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "bitor", simd.bitwiseOr(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "bitxor", simd.bitwiseXor(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putVec(w, T, T, N, "bitnot", simd.bitwiseNot(vs[i]));
    for (0..M) |i| try putVec(w, T, T, N, "bitandnot", simd.bitwiseAndNot(vs[i], vs[(i * 5 + 3) % M]));

    for (0..M) |i| try putBool(w, T, N, "eq", simd.eq(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putBool(w, T, N, "neq", simd.neq(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putBool(w, T, N, "lt", simd.lt(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putBool(w, T, N, "le", simd.le(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putBool(w, T, N, "gt", simd.gt(vs[i], vs[(i * 5 + 3) % M]));
    for (0..M) |i| try putBool(w, T, N, "ge", simd.ge(vs[i], vs[(i * 5 + 3) % M]));

    for (0..M) |i| try putScalar(w, T, "reduce_add", simd.reduceAdd(vs[i]));
    for (0..M) |i| try putScalar(w, T, "reduce_mul", simd.reduceMul(vs[i]));
    for (0..M) |i| try putScalar(w, T, "reduce_min", simd.reduceMin(vs[i]));
    for (0..M) |i| try putScalar(w, T, "reduce_max", simd.reduceMax(vs[i]));

    for (0..M) |i| try putVec(w, T, T, N, "rotate_left3", simd.rotateLeft(3, vs[i]));
    for (0..M) |i| try putVec(w, T, T, N, "rotate_right3", simd.rotateRight(3, vs[i]));

    if (comptime @sizeOf(T) >= 4) {
        const I = if (@sizeOf(T) == 4) u32 else u64;
        var idx: [N]I = undefined;
        for (0..N) |k| idx[k] = @intCast((k * 3 + 1) % N);
        const iv: @Vector(N, I) = idx;
        for (0..M) |i| try putVec(w, T, T, N, "swizzle", simd.swizzle(vs[i], iv));
    }

    if (comptime isFloatType(T)) {
        for (0..M) |i| try putVec(w, T, T, N, "sqrt", simd.sqrt(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "ceil", simd.ceil(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "floor", simd.floor(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "trunc", simd.trunc(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "round", simd.round(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "nearbyint", simd.nearbyint(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "rint", simd.rint(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "sign", simd.sign(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "signnz", simd.signnz(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "copysign", simd.copysign(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "bitofsign", simd.bitofsign(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "fma", simd.fma(vs[i], vs[(i * 5 + 3) % M], vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "fms", simd.fms(vs[i], vs[(i * 5 + 3) % M], vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "fnma", simd.fnma(vs[i], vs[(i * 5 + 3) % M], vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "fnms", simd.fnms(vs[i], vs[(i * 5 + 3) % M], vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "fmas", simd.fmas(vs[i], vs[(i * 5 + 3) % M], vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "hypot", simd.hypot(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "fdim", simd.fdim(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "fmod", simd.fmod(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "remainder", simd.remainder(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "nextafter", simd.nextafter(vs[i], vs[(i * 5 + 3) % M]));
        {
            const I = simd.IntOf(T);
            var ev: [N]I = undefined;
            for (0..N) |k| ev[k] = @intCast(@as(i32, @intCast((k * 5 + 1) % 21)) - 10);
            const eb: @Vector(N, I) = ev;
            for (0..M) |i| try putVec(w, T, T, N, "ldexp", simd.ldexp(vs[i], eb));
            for (0..M) |i| {
                const fr = simd.frexp(vs[i]);
                try putVec(w, T, T, N, "frexp_frac", fr.frac);
                try putVec(w, T, I, N, "frexp_exp", fr.exp);
            }
        }
        for (0..M) |i| try putVec(w, T, T, N, "exp", simd.exp(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "exp2", simd.exp2(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "log", simd.log(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "log2", simd.log2(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "log10", simd.log10(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "pow", simd.pow(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "cbrt", simd.cbrt(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "expm1", simd.expm1(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "log1p", simd.log1p(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "exp10", simd.exp10(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "sin", simd.sin(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "cos", simd.cos(vs[i]));
        for (0..M) |i| {
            const sc = simd.sincos(vs[i]);
            try putVec(w, T, T, N, "sincos_sin", sc.sin);
            try putVec(w, T, T, N, "sincos_cos", sc.cos);
        }
        for (0..M) |i| try putVec(w, T, T, N, "tan", simd.tan(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "asin", simd.asin(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "acos", simd.acos(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "atan", simd.atan(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "atan2", simd.atan2(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "sinh", simd.sinh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "cosh", simd.cosh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "tanh", simd.tanh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "asinh", simd.asinh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "acosh", simd.acosh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "atanh", simd.atanh(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "erf", simd.erf(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "erfc", simd.erfc(vs[i]));
        for (0..M) |i| {
            if (lgammaSafe(T, N, vs[i])) try putVec(w, T, T, N, "lgamma", simd.lgamma(vs[i]));
        }
        for (0..M) |i| {
            if (tgammaSafe(T, N, vs[i])) try putVec(w, T, T, N, "tgamma", simd.tgamma(vs[i]));
        }
        for (0..M) |i| try putVec(w, T, T, N, "clip", simd.clip(vs[i], vs[(i * 5 + 3) % M], vs[(i * 7 + 1) % M]));
        for (0..M) |i| try putBool(w, T, N, "isnan", simd.isnan(vs[i]));
        for (0..M) |i| try putBool(w, T, N, "isinf", simd.isinf(vs[i]));
        for (0..M) |i| try putBool(w, T, N, "isfinite", simd.isfinite(vs[i]));
        for (0..M) |i| try putBool(w, T, N, "is_flint", simd.isFlint(vs[i]));
        for (0..M) |i| {
            if (castable(T, N, vs[i])) try putVec(w, T, simd.IntOf(T), N, "to_int", simd.toInt(vs[i]));
        }
        for (0..M) |i| {
            if (castable(T, N, vs[i])) try putVec(w, T, T, N, "to_float_int", simd.toFloat(simd.toInt(vs[i])));
        }
    } else {
        for (0..M) |i| try putVec(w, T, T, N, "sadd", simd.sadd(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "ssub", simd.ssub(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "avg", simd.avg(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "avgr", simd.avgr(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "mul_hi", simd.mulHi(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "mul_lo", simd.mulLo(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| {
            var d = vs[(i * 5 + 3) % M];
            d = simd.select(simd.eq(d, simd.splat(B, 0)), simd.splat(B, 1), d);
            try putVec(w, T, T, N, "remainder", simd.remainder(vs[i], d));
        }
        for (0..M) |i| try putVec(w, T, T, N, "nextafter", simd.nextafter(vs[i], vs[(i * 5 + 3) % M]));
        for (0..M) |i| try putVec(w, T, T, N, "sign", simd.sign(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "signnz", simd.signnz(vs[i]));
        for (0..M) |i| try putVec(w, T, T, N, "bitofsign", simd.bitofsign(vs[i]));
        if (comptime @typeInfo(T).int.signedness == .unsigned) {
            for (0..M) |i| try putVec(w, T, T, N, "popcount", simd.popcount(vs[i]));
        }
        for (0..M) |i| try putVec(w, T, T, N, "rotl3", simd.rotl(vs[i], 3));
        for (0..M) |i| try putVec(w, T, T, N, "rotr3", simd.rotr(vs[i], 3));
        for (0..M) |i| try putVec(w, T, T, N, "shl3", simd.bitwiseLshiftConst(vs[i], 3));
        for (0..M) |i| try putVec(w, T, T, N, "shr3", simd.bitwiseRshiftConst(vs[i], 3));
        for (0..M) |i| {
            const mask = simd.splat(B, @as(T, @intCast(8 * @sizeOf(T) - 1)));
            try putVec(w, T, T, N, "shlv", simd.bitwiseLshift(vs[i], simd.bitwiseAnd(vs[(i * 5 + 3) % M], mask)));
        }
        for (0..M) |i| {
            const mask = simd.splat(B, @as(T, @intCast(8 * @sizeOf(T) - 1)));
            try putVec(w, T, T, N, "shrv", simd.bitwiseRshift(vs[i], simd.bitwiseAnd(vs[(i * 5 + 3) % M], mask)));
        }
        if (comptime @typeInfo(T).int.signedness == .signed and @sizeOf(T) >= 4) {
            for (0..M) |i| try putVec(w, T, simd.FloatOf(T), N, "to_float", simd.toFloat(vs[i]));
        }
        for (0..M) |i| try putVec(w, T, T, N, "cast_same", simd.batchCast(T, vs[i]));
    }
}

fn isNanBits(typ: []const u8, hex: []const u8) bool {
    const v = std.fmt.parseInt(u64, hex, 16) catch return false;
    if (std.mem.eql(u8, typ, "f32")) {
        return (v & 0x7f800000) == 0x7f800000 and (v & 0x7fffff) != 0;
    }
    if (std.mem.eql(u8, typ, "f64")) {
        return (v & 0x7ff0000000000000) == 0x7ff0000000000000 and (v & 0xfffffffffffff) != 0;
    }
    return false;
}

fn sameLine(w: []const u8, g: []const u8) bool {
    var wt = std.mem.tokenizeScalar(u8, w, ' ');
    var gt = std.mem.tokenizeScalar(u8, g, ' ');
    var idx: usize = 0;
    var typ: []const u8 = "";
    while (true) {
        const a = wt.next();
        const b = gt.next();
        idx += 1;
        if (a == null and b == null) return true;
        if (a == null or b == null) return false;
        if (!std.mem.eql(u8, a.?, b.?)) {
            if (idx > 3 and isNanBits(typ, a.?) and isNanBits(typ, b.?)) continue;
            return false;
        }
        if (idx == 2) typ = a.?;
    }
}

fn expectText(want: []const u8, got: []const u8) !void {
    var wi = std.mem.splitScalar(u8, want, '\n');
    var gi = std.mem.splitScalar(u8, got, '\n');
    var line: usize = 0;
    while (true) {
        const w = wi.next();
        const g = gi.next();
        line += 1;
        if (w == null and g == null) return;
        if (w == null or g == null) {
            std.debug.print("行数不一致, 第 {d} 行\n", .{line});
            return error.LineCountMismatch;
        }
        if (!sameLine(w.?, g.?)) {
            std.debug.print("第 {d} 行不一致\n  参考 {s}\n  实际 {s}\n", .{ line, w.?, g.? });
            return error.ContentMismatch;
        }
    }
}

test "xsimd 14.3.0 avx2 + fma 逐位一致" {
    var buf: [512 * 1024]u8 = undefined;
    var out = Out{ .buf = &buf };

    inline for ([_]type{ f32, f64, i32, u32, i64, u64, i8, u8, i16, u16 }) |T| {
        const N = if (@sizeOf(T) == 4) 8 else if (@sizeOf(T) == 8) 4 else if (@sizeOf(T) == 2) 16 else 32;
        try runType(&out, T, N, corpus(T));
    }
    try expectText(golden, out.items());
}

test "负零与 NaN 的取负/取最小最大" {
    const B = simd.Batch(f32, 4);
    const zero: B = .{ 0.0, -0.0, 1.0, -1.0 };
    const n = simd.neg(zero);
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(n[0])));
    try std.testing.expectEqual(@as(u32, 0x00000000), @as(u32, @bitCast(n[1])));

    const nan = std.math.nan(f32);
    const a: B = .{ nan, 1.0, nan, 1.0 };
    const b: B = .{ 1.0, nan, nan, nan };
    const lo = simd.min(a, b);
    const hi = simd.max(a, b);
    try std.testing.expect(std.math.isNan(lo[0]));
    try std.testing.expectEqual(@as(f32, 1.0), lo[1]);
    try std.testing.expect(std.math.isNan(lo[2]));
    try std.testing.expectEqual(@as(f32, 1.0), lo[3]);
    try std.testing.expect(std.math.isNan(hi[0]));
    try std.testing.expectEqual(@as(f32, 1.0), hi[1]);
    try std.testing.expect(std.math.isNan(hi[2]));
    try std.testing.expectEqual(@as(f32, 1.0), hi[3]);
}

test "零值相关的取整" {
    const B = simd.Batch(f32, 4);
    const x: B = .{ 0.5, 1.5, 2.5, -0.5 };
    const r = simd.nearbyint(x);
    try std.testing.expectEqual(@as(f32, 0.0), r[0]);
    try std.testing.expectEqual(@as(f32, 2.0), r[1]);
    try std.testing.expectEqual(@as(f32, 2.0), r[2]);
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(r[3])));

    const z: B = .{ -0.0, 0.0, -0.0, 1.5 };
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(simd.ceil(z)[0])));
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(simd.floor(z)[0])));
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(simd.trunc(z)[0])));
    try std.testing.expectEqual(@as(u32, 0x80000000), @as(u32, @bitCast(simd.round(z)[0])));
}

test "指数与对数" {
    const B = simd.Batch(f64, 4);
    const x: B = .{ 0.0, 1.0, 8.0, 1000.0 };
    const e = simd.exp(x);
    try std.testing.expectEqual(@as(f64, 1.0), e[0]);
    const l = simd.log(x);
    try std.testing.expect(l[1] == 0.0);
    try std.testing.expectApproxEqAbs(@as(f64, 3.0), simd.log2(x)[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 3.0), simd.log10(x)[3], 1e-12);

    const fr = simd.frexp(@as(B, .{ 8.0, 0.0, -0.5, 3.0 }));
    try std.testing.expectEqual(@as(f64, 0.5), fr.frac[0]);
    try std.testing.expectEqual(@as(i64, 4), fr.exp[0]);
    try std.testing.expectEqual(@as(i64, 0), fr.exp[1]);
    const back = simd.ldexp(fr.frac, fr.exp);
    try std.testing.expectEqual(@as(f64, 8.0), back[0]);
    try std.testing.expectEqual(@as(f64, -0.5), back[2]);

    const em = simd.expm1(@as(B, .{ 0.0, 1.0, -1.0, 2.0 }));
    try std.testing.expectEqual(@as(f64, 0.0), em[0]);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.e - 1.0), em[1], 1e-12);
    const l1 = simd.log1p(@as(B, .{ 0.0, std.math.e - 1.0, -0.5, 1.0 }));
    try std.testing.expectEqual(@as(f64, 0.0), l1[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 1.0), l1[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, @log(0.5)), l1[2], 1e-12);

    const n = simd.nextafter(@as(B, .{ 1.0, 0.0, 0.0, 0.0 }), @as(B, .{ 2.0, 0.0, 0.0, 0.0 }));
    try std.testing.expectEqual(@as(u64, 0x3ff0000000000001), @as(u64, @bitCast(n[0])));
}

test "幂与开方" {
    const B = simd.Batch(f64, 4);
    const p = simd.pow(@as(B, .{ 2.0, 2.0, -2.0, -2.0 }), @as(B, .{ 10.0, 0.0, 3.0, 2.0 }));
    try std.testing.expectApproxEqAbs(@as(f64, 1024.0), p[0], 1e-9);
    try std.testing.expectEqual(@as(f64, 1.0), p[1]);
    try std.testing.expectApproxEqAbs(@as(f64, -8.0), p[2], 1e-9);
    try std.testing.expectApproxEqAbs(@as(f64, 4.0), p[3], 1e-9);

    const c = simd.cbrt(@as(B, .{ 27.0, -8.0, 1.0, 0.0 }));
    try std.testing.expectApproxEqAbs(@as(f64, 3.0), c[0], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, -2.0), c[1], 1e-12);
    try std.testing.expectEqual(@as(f64, 1.0), c[2]);
}

test "三角" {
    const B = simd.Batch(f64, 4);
    const x: B = .{ 0.0, std.math.pi / 2.0, std.math.pi, std.math.pi / 4.0 };
    const s = simd.sin(x);
    try std.testing.expectEqual(@as(f64, 0.0), s[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 1.0), s[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.0), s[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.sqrt1_2), s[3], 1e-12);

    const c = simd.cos(x);
    try std.testing.expectEqual(@as(f64, 1.0), c[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 0.0), c[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, -1.0), c[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.sqrt1_2), c[3], 1e-12);

    const sc = simd.sincos(x);
    inline for (0..4) |i| {
        try std.testing.expectEqual(s[i], sc.sin[i]);
        try std.testing.expectEqual(c[i], sc.cos[i]);
    }
    const t = simd.tan(@as(B, .{ 0.0, std.math.pi / 4.0, -std.math.pi / 4.0, 1.0 }));
    try std.testing.expectEqual(@as(f64, 0.0), t[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 1.0), t[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, -1.0), t[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.tan(1.0)), t[3], 1e-12);
}

test "反三角与双曲" {
    const B = simd.Batch(f64, 4);
    const x: B = .{ 0.0, 0.5, 1.0, -0.5 };
    try std.testing.expectEqual(@as(f64, 0.0), simd.asin(x)[0]);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.pi / 6.0), simd.asin(x)[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.pi / 3.0), simd.acos(x)[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.pi / 4.0), simd.atan(x)[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, std.math.pi / 4.0), simd.atan2(@as(B, .{ 1.0, 1.0, 0.0, -1.0 }), @as(B, .{ 1.0, -1.0, 1.0, 1.0 }))[0], 1e-12);

    const h: B = .{ 0.0, 1.0, 2.0, -1.0 };
    try std.testing.expectEqual(@as(f64, 0.0), simd.sinh(h)[0]);
    try std.testing.expectEqual(@as(f64, 1.0), simd.cosh(h)[0]);
    try std.testing.expectEqual(@as(f64, 0.0), simd.tanh(h)[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 1.1752011936438014), simd.sinh(h)[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.7615941559557649), simd.tanh(h)[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 1.4436354751788103), simd.asinh(h)[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.0), simd.acosh(@as(B, .{ 1.0, 2.0, 3.0, 4.0 }))[0], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.5493061443340549), simd.atanh(x)[1], 1e-12);
}

test "误差函数" {
    const B = simd.Batch(f64, 4);
    const x: B = .{ 0.0, 0.5, 1.0, 2.0 };
    const e = simd.erf(x);
    try std.testing.expectEqual(@as(f64, 0.0), e[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 0.5204998778130465), e[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.8427007929497149), e[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.9953222650189527), e[3], 1e-12);
    const c = simd.erfc(x);
    try std.testing.expectEqual(@as(f64, 1.0), c[0]);
    try std.testing.expectApproxEqAbs(@as(f64, 0.4795001221869535), c[1], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, 0.004677734981047266), c[3], 1e-12);
}

test "倒数、平方根倒数与转置" {
    const B = simd.Batch(f64, 4);
    const r = simd.reciprocal(@as(B, .{ 1.0, 2.0, 4.0, 0.5 }));
    const ra: [4]f64 = r;
    try std.testing.expectEqualSlices(f64, &.{ 1.0, 0.5, 0.25, 2.0 }, ra[0..]);
    const rs = simd.rsqrt(@as(B, .{ 1.0, 4.0, 16.0, 64.0 }));
    const rsa: [4]f64 = rs;
    try std.testing.expectEqualSlices(f64, &.{ 1.0, 0.5, 0.25, 0.125 }, rsa[0..]);

    var m = [4]B{
        .{ 1, 2, 3, 4 },
        .{ 5, 6, 7, 8 },
        .{ 9, 10, 11, 12 },
        .{ 13, 14, 15, 16 },
    };
    try simd.transpose(&m);
    const r0: [4]f64 = m[0];
    const r3: [4]f64 = m[3];
    try std.testing.expectEqualSlices(f64, &.{ 1, 5, 9, 13 }, r0[0..]);
    try std.testing.expectEqualSlices(f64, &.{ 4, 8, 12, 16 }, r3[0..]);
}

test "伽马函数" {
    const B = simd.Batch(f64, 4);
    const x: B = .{ 0.5, 1.0, 5.0, 10.0 };
    try std.testing.expectApproxEqAbs(@as(f64, std.math.sqrt(std.math.pi)), simd.tgamma(x)[0], 1e-12);
    try std.testing.expectEqual(@as(f64, 1.0), simd.tgamma(x)[1]);
    try std.testing.expectEqual(@as(f64, 24.0), simd.tgamma(x)[2]);
    try std.testing.expectEqual(@as(f64, 362880.0), simd.tgamma(x)[3]);
    try std.testing.expectApproxEqAbs(@as(f64, @log(24.0)), simd.lgamma(@as(B, .{ 1.0, 2.0, 5.0, 10.0 }))[2], 1e-12);
    try std.testing.expectApproxEqAbs(@as(f64, -2.0 * std.math.sqrt(std.math.pi)), simd.tgamma(@as(B, .{ -0.5, 1.0, 2.0, 3.0 }))[0], 1e-12);
}

test "8/16 位标量" {
    const B8 = simd.Batch(i8, 4);
    const U8 = simd.Batch(u8, 4);
    const I16 = simd.Batch(i16, 4);
    try std.testing.expectEqual(@as(i8, 127), simd.sadd(@as(B8, .{ 127, -128, 100, -100 }), @as(B8, .{ 1, -1, 100, -100 }))[0]);
    try std.testing.expectEqual(@as(u8, 255), simd.sadd(@as(U8, .{ 255, 200, 1, 0 }), @as(U8, .{ 1, 100, 1, 0 }))[0]);
    try std.testing.expectEqual(@as(u8, 8), simd.popcount(@as(U8, .{ 0xff, 0x01, 0x80, 0x0f }))[0]);
    try std.testing.expectEqual(@as(i16, 1), simd.mulHi(@as(I16, .{ 256, 1000, -1000, 3 }), @as(I16, .{ 256, 1000, -1000, 3 }))[0]);
    try std.testing.expectEqual(@as(i8, -1), simd.signnz(@as(B8, .{ -3, 0, 5, -1 }))[0]);
    try std.testing.expectEqual(@as(i8, 1), simd.signnz(@as(B8, .{ -3, 0, 5, -1 }))[2]);
}

test "其余洗牌" {
    const B = simd.Batch(i32, 4);
    const a: B = .{ 1, 2, 3, 4 };
    const b: B = .{ 5, 6, 7, 8 };
    try std.testing.expectEqual(@as(B, .{ 1, 5, 2, 6 }), simd.zipLo(a, b));
    try std.testing.expectEqual(@as(B, .{ 3, 7, 4, 8 }), simd.zipHi(a, b));
    try std.testing.expectEqual(@as(B, .{ 256, 512, 768, 1024 }), simd.slideLeft(1, a));
    try std.testing.expectEqual(@as(B, .{ 0x02000000, 0x03000000, 0x04000000, 0 }), simd.slideRight(1, a));
    const m: @Vector(4, bool) = .{ true, false, true, false };
    try std.testing.expectEqual(@as(B, .{ 1, 3, 0, 0 }), simd.compress(a, m));
    try std.testing.expectEqual(@as(B, .{ 1, 0, 3, 0 }), simd.expand(@as(B, .{ 1, 3, 0, 0 }), m));

    const B8 = simd.Batch(i8, 4);
    const idx: @Vector(4, u8) = .{ 1, 0, 3, 2 };
    try std.testing.expectEqual(@as(B8, .{ 2, 1, 4, 3 }), simd.swizzle(@as(B8, .{ 1, 2, 3, 4 }), idx));
}

test "补充 API" {
    const B = simd.Batch(i32, 4);
    const a: B = .{ 7, -7, 8, -8 };
    const b: B = .{ 2, 2, 3, 3 };
    try std.testing.expectEqual(@as(B, .{ 1, -1, 2, -2 }), simd.mod(a, b));
    try std.testing.expectEqual(@as(i32, 8), simd.get(2, a));
    try std.testing.expectEqual(@as(B, .{ 7, -7, 99, -8 }), simd.insert(2, a, 99));
    try std.testing.expect(simd.isEven(@as(B, .{ 2, 3, -4, -5 }))[0]);
    try std.testing.expect(!simd.isEven(@as(B, .{ 2, 3, -4, -5 }))[1]);
    try std.testing.expect(simd.isOdd(@as(B, .{ 2, 3, -4, -5 }))[1]);
    const m: @Vector(4, bool) = .{ false, false, true, true };
    try std.testing.expectEqual(@as(usize, 2), simd.countlZero(m));
    try std.testing.expectEqual(@as(usize, 2), simd.countrOne(m));
    try std.testing.expectEqual(@as(usize, 0), simd.countlOne(m));
    try std.testing.expectEqual(@as(usize, 0), simd.countrZero(m));
    const F = simd.Batch(f32, 4);
    try std.testing.expectEqual(simd.splat(F, std.math.inf(f32)), simd.infinity(F));
}

test "整数除法向零截断" {
    const B = simd.Batch(i32, 4);
    const a: B = .{ -7, 7, -8, 8 };
    const b: B = .{ 2, -2, 3, -3 };
    const q = simd.div(a, b);
    const want: B = .{ -3, -3, -2, -2 };
    try std.testing.expectEqual(want, q);
}

test "内存读写与洗牌" {
    const B = simd.Batch(f32, 4);
    var src = [_]f32{ 1, 2, 3, 4, 5, 6, 7, 8 };
    const v = simd.load(B, &src);
    var dst: [4]f32 = undefined;
    simd.store(B, &dst, v);
    try std.testing.expectEqualSlices(f32, src[0..4], dst[0..]);

    const idx: @Vector(4, u32) = .{ 0, 1, 2, 3 };
    const sw: [4]f32 = simd.swizzle(v, idx);
    try std.testing.expectEqualSlices(f32, src[0..4], sw[0..]);
    const rot: [4]f32 = simd.rotateLeft(1, v);
    try std.testing.expectEqualSlices(f32, &.{ 2, 3, 4, 1 }, rot[0..]);
}

test "分派入口与通用实现对齐" {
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

test "运行期检测的本机内核" {
    const builtin = @import("builtin");
    const first = simd.hostBackend();
    try std.testing.expectEqual(first, simd.hostBackend());
    switch (builtin.cpu.arch) {
        .x86_64 => try std.testing.expect(first == .avx2 or first == .generic),
        .aarch64 => try std.testing.expectEqual(simd.Backend.neon, first),
        else => try std.testing.expectEqual(simd.Backend.generic, first),
    }
    // 按本机目标编译时, 编入的内核必须被本机支持
    try std.testing.expect(simd.hostSupportsBackend());
}
