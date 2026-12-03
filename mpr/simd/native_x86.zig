// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! x86-64 AVX2 + FMA 的 f32 核心核。
//!
//! 逐元素算术由 `@Vector(8, f32)` 直接落到 `vaddps` / `vmulps` / `vfmadd*`;
//! `vrsqrtps` / `vrcpps` 用内联汇编, 因为 Zig 没有对应的内置函数。

const std = @import("std");

pub const N = 8;
pub const B = @Vector(N, f32);

pub fn add(a: B, b: B) B {
    return a + b;
}

pub fn sub(a: B, b: B) B {
    return a - b;
}

pub fn mul(a: B, b: B) B {
    return a * b;
}

pub fn div(a: B, b: B) B {
    return a / b;
}

pub fn fma(a: B, b: B, c: B) B {
    return @mulAdd(B, a, b, c);
}

pub fn sqrt(a: B) B {
    return @sqrt(a);
}

pub fn min(a: B, b: B) B {
    var r: B = undefined;
    asm volatile ("vminps %[a], %[b], %[d]"
        : [d] "=x" (r),
        : [a] "x" (a),
          [b] "x" (b),
    );
    return r;
}

pub fn max(a: B, b: B) B {
    var r: B = undefined;
    asm volatile ("vmaxps %[a], %[b], %[d]"
        : [d] "=x" (r),
        : [a] "x" (a),
          [b] "x" (b),
    );
    return r;
}

pub fn abs(a: B) B {
    return @abs(a);
}

pub fn rsqrt(a: B) B {
    var r: B = undefined;
    asm volatile ("vrsqrtps %[s], %[d]"
        : [d] "=x" (r),
        : [s] "x" (a),
    );
    return r;
}

pub fn reciprocal(a: B) B {
    var r: B = undefined;
    asm volatile ("vrcpps %[s], %[d]"
        : [d] "=x" (r),
        : [s] "x" (a),
    );
    return r;
}

/// 与 xsimd AVX 的 `reduce_add` 同序: 先并半, 再相邻两两相加。
pub fn reduceAdd(a: B) f32 {
    const lo: @Vector(4, f32) = @shuffle(f32, a, undefined, @Vector(4, i32){ 0, 1, 2, 3 });
    const hi: @Vector(4, f32) = @shuffle(f32, a, undefined, @Vector(4, i32){ 4, 5, 6, 7 });
    const s = lo + hi;
    return (s[0] + s[1]) + (s[2] + s[3]);
}

pub fn load(comptime Batch: type, p: [*]const f32) Batch {
    return @as(*align(1) const Batch, @ptrCast(p)).*;
}

pub fn store(comptime Batch: type, p: [*]f32, v: Batch) void {
    @as(*align(1) Batch, @ptrCast(p)).* = v;
}
