// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! AVX2 目标文件的调用侧。
//!
//! 函数体在 `simd_avx2_abi.zig`，那份文件按 AVX2 + FMA 单独编译成目标文件，需要消费方
//! 链接（`build.zig` 的 `mpr_simd_avx2`）。这里的声明只是 `extern`，不链接时会在链接期报
//! 未定义符号 —— 所以只有确实要双对象的消费方才 import 本文件。
//!
//! 调用前必须确认 `simd.hostBackend() == .avx2`，否则执行到 AVX2 指令就是非法指令。

const simd = @import("simd.zig");
const abi = @import("simd_abi.zig");

pub extern fn simd_avx2_add_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) void;
pub extern fn simd_avx2_mul_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) void;
pub extern fn simd_avx2_fma_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, c: [*]const f32, n: usize) void;
pub extern fn simd_avx2_min_f32(dst: [*]f32, a: [*]const f32, b: [*]const f32, n: usize) void;
pub extern fn simd_avx2_rsqrt_f32(dst: [*]f32, a: [*]const f32, n: usize) void;
pub extern fn simd_avx2_reduce_add_f32(a: [*]const f32, n: usize) f32;

/// 目标文件导出的函数表。
pub extern fn simd_avx2_abi() *const abi.Table;

/// 把目标文件的函数表交给模块；启动时调用一次，之后 `simd.add` 等入口即可走 AVX2 核。
pub fn install() void {
    simd.setAbi(simd_avx2_abi());
}
