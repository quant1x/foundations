// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! AArch64 NEON 的原生核 (f32 4 lane / f64 2 lane)。

const std = @import("std");

pub const N32 = 4;
pub const N64 = 2;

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
        asm volatile ("fmin %[d].4s, %[a].4s, %[b].4s"
            : [d] "=w" (r),
            : [a] "w" (a),
              [b] "w" (b),
        );
    } else {
        asm volatile ("fmin %[d].2d, %[a].2d, %[b].2d"
            : [d] "=w" (r),
            : [a] "w" (a),
              [b] "w" (b),
        );
    }
    return r;
}

pub fn max(a: anytype, b: @TypeOf(a)) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("fmax %[d].4s, %[a].4s, %[b].4s"
            : [d] "=w" (r),
            : [a] "w" (a),
              [b] "w" (b),
        );
    } else {
        asm volatile ("fmax %[d].2d, %[a].2d, %[b].2d"
            : [d] "=w" (r),
            : [a] "w" (a),
              [b] "w" (b),
        );
    }
    return r;
}

pub fn rsqrt(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("frsqrte %[d].4s, %[s].4s"
            : [d] "=w" (r),
            : [s] "w" (a),
        );
    } else {
        asm volatile ("frsqrte %[d].2d, %[s].2d"
            : [d] "=w" (r),
            : [s] "w" (a),
        );
    }
    return r;
}

pub fn reciprocal(a: anytype) @TypeOf(a) {
    const B = @TypeOf(a);
    var r: B = undefined;
    if (comptime elem(B) == f32) {
        asm volatile ("frecpe %[d].4s, %[s].4s"
            : [d] "=w" (r),
            : [s] "w" (a),
        );
    } else {
        asm volatile ("frecpe %[d].2d, %[s].2d"
            : [d] "=w" (r),
            : [s] "w" (a),
        );
    }
    return r;
}

/// NEON 的成对求和顺序 (模块定义, 与 xsimd NEON 的 `vaddvq` 一致).
pub fn reduceAdd(a: anytype) elem(@TypeOf(a)) {
    if (comptime elem(@TypeOf(a)) == f32) {
        return (a[0] + a[1]) + (a[2] + a[3]);
    }
    return a[0] + a[1];
}

pub fn load(comptime B: type, p: [*]const elem(B)) B {
    return @as(*align(1) const B, @ptrCast(p)).*;
}

pub fn store(comptime B: type, p: [*]elem(B), v: B) void {
    @as(*align(1) B, @ptrCast(p)).* = v;
}
