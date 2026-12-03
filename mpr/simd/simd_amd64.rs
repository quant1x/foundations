// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! x86-64 AVX2 核: f32 8 lane / f64 4 lane。
//!
//! 只在编译期打开了 `avx2` 目标特性时编入 (`-C target-feature=+avx2`), 与 Go 的
//! `GOAMD64=v3`、Zig 的目标 CPU 选择同一个口径: 不做运行时派发。

use core::arch::x86_64::*;

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn add_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_add_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn sub_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_sub_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn mul_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_mul_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn div_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_div_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn add_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_add_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn sub_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_sub_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn mul_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_mul_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn div_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_div_pd(x, y));
    }
}
