// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! AVX2 核的 C ABI 出口。
//!
//! 这份文件按含 AVX2 + FMA 的 `-mcpu` **单独编译成目标文件**（见 `build.zig` 的
//! `mpr_simd_avx2`），由消费方链接进自己的产物，只在运行期确认 `hostBackend() == .avx2`
//! 之后调用。这样一份基线二进制里可以同时含基线与 AVX2 两套代码。
//!
//! 参数是裸指针加批次长度，`n` 必须是原生宽度的倍数（f32 为 8）；不做尾部处理，
//! 尾部由调用方按标量补齐。

const amd64 = @import("simd_amd64.zig");
const abi = @import("simd_abi.zig");

const F32 = @Vector(8, f32);
const LANES = 8;

/// `dst = a + b`
export fn simd_avx2_add_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void {
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        amd64.store(F32, dst + i, amd64.add(amd64.load(F32, a + i), amd64.load(F32, b + i)));
    }
}

/// `dst = a * b`
export fn simd_avx2_mul_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void {
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        amd64.store(F32, dst + i, amd64.mul(amd64.load(F32, a + i), amd64.load(F32, b + i)));
    }
}

/// `dst = a * b + c`
export fn simd_avx2_fma_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, c: [*]const f32, n: usize) callconv(.c) void {
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        const x = amd64.load(F32, a + i);
        const y = amd64.load(F32, b + i);
        const z = amd64.load(F32, c + i);
        amd64.store(F32, dst + i, amd64.fma(x, y, z));
    }
}

/// `dst = min(a, b)`，NaN 与相等时取第一个参数
export fn simd_avx2_min_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void {
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        amd64.store(F32, dst + i, amd64.min(amd64.load(F32, a + i), amd64.load(F32, b + i)));
    }
}

/// `dst = 1 / sqrt(a)`，走 `rsqrtps` 近似
export fn simd_avx2_rsqrt_f32(dst: [*]f32, a: [*]const f32, n: usize) callconv(.c) void {
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        amd64.store(F32, dst + i, amd64.rsqrt(amd64.load(F32, a + i)));
    }
}

/// 整批归约求和：按 8 lane 归约后标量累加
export fn simd_avx2_reduce_add_f32(a: [*]const f32, n: usize) callconv(.c) f32 {
    var sum: f32 = 0;
    var i: usize = 0;
    while (i < n) : (i += LANES) {
        sum += amd64.reduceAdd(amd64.load(F32, a + i));
    }
    return sum;
}

const table = abi.Table{
    .add_f32 = simd_avx2_add_f32,
    .mul_f32 = simd_avx2_mul_f32,
    .fma_f32 = simd_avx2_fma_f32,
    .min_f32 = simd_avx2_min_f32,
    .rsqrt_f32 = simd_avx2_rsqrt_f32,
    .reduce_add_f32 = simd_avx2_reduce_add_f32,
};

/// 函数表; 消费方取到后交给 `simd.setAbi`。
export fn simd_avx2_abi() *const abi.Table {
    return &table;
}
