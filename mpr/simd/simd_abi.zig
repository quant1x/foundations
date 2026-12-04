// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 双对象路径的 C ABI 表：只有函数指针类型，不含实现。
//!
//! 表由 `simd_avx2_abi.zig`（按 AVX2 + FMA 单独编译的目标文件）填好并导出，
//! 消费方在启动时交给 `simd.setAbi`；`simd.zig` 只认指针，不引用外部符号，
//! 所以没链接目标文件时也不会出现未定义符号。
//!
//! 只收原生宽度上的 f32 运算（8 lane）：`rsqrt` 是近似版，精确版没有 ABI 出口。

pub const Table = struct {
    add_f32: *const fn (dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void,
    mul_f32: *const fn (dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void,
    fma_f32: *const fn (dst: [*]f32, a: [*]const f32, b: [*]const f32, c: [*]const f32, n: usize) callconv(.c) void,
    min_f32: *const fn (dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) callconv(.c) void,
    rsqrt_f32: *const fn (dst: [*]f32, a: [*]const f32, n: usize) callconv(.c) void,
    reduce_add_f32: *const fn (a: [*]const f32, n: usize) callconv(.c) f32,
};
