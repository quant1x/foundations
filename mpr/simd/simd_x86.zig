// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! x86-64 AVX2 + FMA 的原生核 (f32 8 lane / f64 4 lane)。

const std = @import("std");

pub const N32 = 8;
pub const N64 = 4;

fn elem(comptime B: type) type {
    return @typeInfo(B).vector.child;
}

pub fn add(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a + b;
}

pub fn sub(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a - b;
}

pub fn mul(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a * b;
}

pub fn div(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    return a / b;
}

pub fn fma(a: anytype, b: @TypeOf(a), c: @TypeOf(a)) @TypeOf(a) {
    return @mulAdd(@TypeOf(a), a, b, c);
}

pub fn sqrt(a: anytype) @TypeOf(a) {
    return @sqrt(a);
}

pub fn abs(a: anytype) @TypeOf(a) {
    return @abs(a);
}

pub fn min(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("vminps %[a], %[b], %[d]"
            : [d] "=x" (r),
            : [a] "x" (a),
              [b] "x" (b),
        );
    } else {
        asm volatile ("vminpd %[a], %[b], %[d]"
            : [d] "=x" (r),
            : [a] "x" (a),
              [b] "x" (b),
        );
    }
    return r;
}

pub fn max(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("vmaxps %[a], %[b], %[d]"
            : [d] "=x" (r),
            : [a] "x" (a),
              [b] "x" (b),
        );
    } else {
        asm volatile ("vmaxpd %[a], %[b], %[d]"
            : [d] "=x" (r),
            : [a] "x" (a),
              [b] "x" (b),
        );
    }
    return r;
}

pub fn rsqrt(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("vrsqrtps %[s], %[d]"
            : [d] "=x" (r),
            : [s] "x" (a),
        );
    } else {
        // xsimd 的 f64 路径: 转 f32 求近似, 再转回.
        const narrow: @Vector(4, f32) = @floatCast(a);
        var approx: @Vector(4, f32) = undefined;
        asm volatile ("vrsqrtps %[s], %[d]"
            : [d] "=x" (approx),
            : [s] "x" (narrow),
        );
        r = @floatCast(approx);
    }
    return r;
}

pub fn reciprocal(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("vrcpps %[s], %[d]"
            : [d] "=x" (r),
            : [s] "x" (a),
        );
    } else {
        r = @as(B, @splat(1.0)) / a;
    }
    return r;
}

/// 与 xsimd AVX 的 `reduce_add` 同序: 先并半, 再相邻两两相加。
pub fn reduceAdd(a: anytype) elem(@TypeOf(a)) {
    const B = @TypeOf(a);
    const T = elem(B);
    if (comptime T == f32) {
        const lo: @Vector(4, f32) = @shuffle(f32, a, undefined, @Vector(4, i32){ 0, 1, 2, 3 });
        const hi: @Vector(4, f32) = @shuffle(f32, a, undefined, @Vector(4, i32){ 4, 5, 6, 7 });
        const s = lo + hi;
        return (s[0] + s[1]) + (s[2] + s[3]);
    }
    const lo: @Vector(2, f64) = @shuffle(f64, a, undefined, @Vector(2, i32){ 0, 1 });
    const hi: @Vector(2, f64) = @shuffle(f64, a, undefined, @Vector(2, i32){ 2, 3 });
    const s = lo + hi;
    return s[0] + s[1];
}

pub fn load(comptime B: type, p: [*]const elem(B)) B {
    return @as(*align(1) const B, @ptrCast(p)).*;
}

pub fn store(comptime B: type, p: [*]elem(B), v: B) void {
    @as(*align(1) B, @ptrCast(p)).* = v;
}

/// f32 swizzle: `vpermps`, 索引按 8 取模。
pub fn swizzle32(a: @Vector(8, f32), idx: @Vector(8, u32)) @Vector(8, f32) {
    var r: @Vector(8, f32) = undefined;
    asm volatile ("vpermps %[s], %[i], %[d]"
        : [d] "=x" (r),
        : [s] "x" (a),
          [i] "x" (idx),
    );
    return r;
}

/// f64 swizzle: 把 64 位索引展开成 32 位对, 再用 `vpermps`。
pub fn swizzle64(a: @Vector(4, f64), idx: @Vector(4, u32)) @Vector(4, f64) {
    var expanded: @Vector(8, u32) = undefined;
    inline for (0..4) |i| {
        const pair = (idx[i] % 4) * 2;
        expanded[2 * i] = pair;
        expanded[2 * i + 1] = pair + 1;
    }
    const src: @Vector(8, f32) = @bitCast(a);
    var r: @Vector(8, f32) = undefined;
    asm volatile ("vpermps %[s], %[i], %[d]"
        : [d] "=x" (r),
        : [s] "x" (src),
          [i] "x" (expanded),
    );
    return @bitCast(r);
}
