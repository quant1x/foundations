// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! AArch64 NEON 的 f32 核心核。
//!
//! 逐元素算术由 `@Vector(4, f32)` 落到 `fadd` / `fmul` / `fmla`;
//! `frsqrte` / `frecpe` 用内联汇编。

const std = @import("std");

pub const N = 4;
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
    asm volatile ("fmin %[d].4s, %[a].4s, %[b].4s"
        : [d] "=w" (r),
        : [a] "w" (a),
          [b] "w" (b),
    );
    return r;
}

pub fn max(a: B, b: B) B {
    var r: B = undefined;
    asm volatile ("fmax %[d].4s, %[a].4s, %[b].4s"
        : [d] "=w" (r),
        : [a] "w" (a),
          [b] "w" (b),
    );
    return r;
}

pub fn abs(a: B) B {
    return @abs(a);
}

pub fn rsqrt(a: B) B {
    var r: B = undefined;
    asm volatile ("frsqrte %[d].4s, %[s].4s"
        : [d] "=w" (r),
        : [s] "w" (a),
    );
    return r;
}

pub fn reciprocal(a: B) B {
    var r: B = undefined;
    asm volatile ("frecpe %[d].4s, %[s].4s"
        : [d] "=w" (r),
        : [s] "w" (a),
    );
    return r;
}

/// NEON 的成对求和顺序 (模块定义, 与 xsimd NEON 的 `vaddvq` 一致).
pub fn reduceAdd(a: B) f32 {
    return (a[0] + a[1]) + (a[2] + a[3]);
}

pub fn load(comptime Batch: type, p: [*]const f32) Batch {
    return @as(*align(1) const Batch, @ptrCast(p)).*;
}

pub fn store(comptime Batch: type, p: [*]f32, v: Batch) void {
    @as(*align(1) Batch, @ptrCast(p)).* = v;
}
