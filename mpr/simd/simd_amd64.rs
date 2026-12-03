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

/// # Safety
/// `a` / `b` / `c` 可读 8 个 f32, `out` 可写 8 个 f32; 需要 `fma` 目标特性。
pub(crate) unsafe fn fma_f32(a: *const f32, b: *const f32, c: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        let z = _mm256_loadu_ps(c);
        _mm256_storeu_ps(out, _mm256_fmadd_ps(x, y, z));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn sqrt_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_sqrt_ps(x));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn abs_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let mask = _mm256_castsi256_ps(_mm256_set1_epi32(0x7fff_ffff));
        _mm256_storeu_ps(out, _mm256_and_ps(x, mask));
    }
}

/// # Safety
/// `a` / `b` / `c` 可读 4 个 f64, `out` 可写 4 个 f64; 需要 `fma` 目标特性。
pub(crate) unsafe fn fma_f64(a: *const f64, b: *const f64, c: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        let z = _mm256_loadu_pd(c);
        _mm256_storeu_pd(out, _mm256_fmadd_pd(x, y, z));
    }
}

/// # Safety
/// `a` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn sqrt_f64(a: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        _mm256_storeu_pd(out, _mm256_sqrt_pd(x));
    }
}

/// # Safety
/// `a` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn abs_f64(a: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let mask = _mm256_castsi256_pd(_mm256_set1_epi64x(0x7fff_ffff_ffff_ffff_u64 as i64));
        _mm256_storeu_pd(out, _mm256_and_pd(x, mask));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn min_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        let mask = _mm256_cmp_ps(y, x, _CMP_LT_OQ);
        _mm256_storeu_ps(out, _mm256_blendv_ps(x, y, mask));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn max_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        let mask = _mm256_cmp_ps(y, x, _CMP_GT_OQ);
        _mm256_storeu_ps(out, _mm256_blendv_ps(x, y, mask));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn min_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        let mask = _mm256_cmp_pd(y, x, _CMP_LT_OQ);
        _mm256_storeu_pd(out, _mm256_blendv_pd(x, y, mask));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
pub(crate) unsafe fn max_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        let mask = _mm256_cmp_pd(y, x, _CMP_GT_OQ);
        _mm256_storeu_pd(out, _mm256_blendv_pd(x, y, mask));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn rsqrt_approx_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_rsqrt_ps(x));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
pub(crate) unsafe fn rcp_approx_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_rcp_ps(x));
    }
}
