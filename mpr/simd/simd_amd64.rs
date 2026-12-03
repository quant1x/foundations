// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! x86-64 AVX2 核: f32 8 lane / f64 4 lane。
//!
//! 只在编译期打开了 `avx2` 目标特性时编入 (`-C target-feature=+avx2`), 与 Go 的
//! `GOAMD64=v3`、Zig 的目标 CPU 选择同一个口径: 不做运行时派发。

use core::arch::x86_64::*;

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn add_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_add_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn sub_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_sub_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn mul_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_mul_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn div_f32(a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let y = _mm256_loadu_ps(b);
        _mm256_storeu_ps(out, _mm256_div_ps(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn add_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_add_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn sub_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_sub_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn mul_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_mul_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` 可读 4 个 f64, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn div_f64(a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let y = _mm256_loadu_pd(b);
        _mm256_storeu_pd(out, _mm256_div_pd(x, y));
    }
}

/// # Safety
/// `a` / `b` / `c` 可读 8 个 f32, `out` 可写 8 个 f32; 需要 `fma` 目标特性。
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn sqrt_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_sqrt_ps(x));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn abs_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let mask = _mm256_castsi256_ps(_mm256_set1_epi32(0x7fff_ffff));
        _mm256_storeu_ps(out, _mm256_and_ps(x, mask));
    }
}

/// # Safety
/// `a` / `b` / `c` 可读 4 个 f64, `out` 可写 4 个 f64; 需要 `fma` 目标特性。
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn sqrt_f64(a: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        _mm256_storeu_pd(out, _mm256_sqrt_pd(x));
    }
}

/// # Safety
/// `a` 可读 4 个 f64, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn abs_f64(a: *const f64, out: *mut f64) {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let mask = _mm256_castsi256_pd(_mm256_set1_epi64x(0x7fff_ffff_ffff_ffff_u64 as i64));
        _mm256_storeu_pd(out, _mm256_and_pd(x, mask));
    }
}

/// # Safety
/// `a` / `b` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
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
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn rsqrt_approx_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_rsqrt_ps(x));
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn rcp_approx_f32(a: *const f32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        _mm256_storeu_ps(out, _mm256_rcp_ps(x));
    }
}

/// # Safety
/// `a` 可读 8 个 f32; 归约顺序与 xsimd 的 `reduce_add` 一致。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn reduce_add_f32(a: *const f32) -> f32 {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let lo = _mm256_castps256_ps128(x);
        let hi = _mm256_extractf128_ps(x, 1);
        let s = _mm_add_ps(lo, hi);
        let h = _mm_hadd_ps(s, s);
        let h2 = _mm_hadd_ps(h, h);
        _mm_cvtss_f32(h2)
    }
}

/// # Safety
/// `a` 可读 4 个 f64; 归约顺序与 xsimd 的对半树一致。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn reduce_add_f64(a: *const f64) -> f64 {
    unsafe {
        let x = _mm256_loadu_pd(a);
        let lo = _mm256_castpd256_pd128(x);
        let hi = _mm256_extractf128_pd(x, 1);
        let s = _mm_add_pd(lo, hi);
        let h = _mm_hadd_pd(s, s);
        _mm_cvtsd_f64(h)
    }
}

/// # Safety
/// `a` 可读 8 个 f32, `idx` 可读 8 个 u32, `out` 可写 8 个 f32。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn swizzle_f32(a: *const f32, idx: *const u32, out: *mut f32) {
    unsafe {
        let x = _mm256_loadu_ps(a);
        let i = _mm256_loadu_si256(idx as *const __m256i);
        _mm256_storeu_ps(out, _mm256_permutevar8x32_ps(x, i));
    }
}

/// # Safety
/// `a` 可读 4 个 f64, `idx` 可读 4 个 u32, `out` 可写 4 个 f64。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn swizzle_f64(a: *const f64, idx: *const u32, out: *mut f64) {
    unsafe {
        // f64 没有 qword 变址 permute: 把 64 位索引展开成 32 位对, 复用 vpermps.
        let mut expanded = [0u32; 8];
        for i in 0..4 {
            let pair = (*idx.add(i) & 3) * 2;
            expanded[2 * i] = pair;
            expanded[2 * i + 1] = pair + 1;
        }
        let x = _mm256_loadu_ps(a as *const f32);
        let iv = _mm256_loadu_si256(expanded.as_ptr() as *const __m256i);
        let r = _mm256_permutevar8x32_ps(x, iv);
        _mm256_storeu_ps(out as *mut f32, r);
    }
}

/// 逐 lane 比较, 谓词取 x86 的 IMM8: 0=EQ_OQ, 1=LT_OS, 2=LE_OS, 4=NEQ_UQ, 13=GE_OS, 14=GT_OS。
/// 结果按 lane 写 `bool`(1 字节), 由 `movemask` 的位展开。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn cmp_f32<const PRED: i32>(a: *const f32, b: *const f32, out: *mut bool) {
    unsafe {
        let m = _mm256_cmp_ps::<PRED>(_mm256_loadu_ps(a), _mm256_loadu_ps(b));
        let bits = _mm256_movemask_ps(m) as u32;
        for i in 0..8 {
            *out.add(i) = (bits >> i) & 1 != 0;
        }
    }
}

/// f64 的逐 lane 比较, 谓词同上。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn cmp_f64<const PRED: i32>(a: *const f64, b: *const f64, out: *mut bool) {
    unsafe {
        let m = _mm256_cmp_pd::<PRED>(_mm256_loadu_pd(a), _mm256_loadu_pd(b));
        let bits = _mm256_movemask_pd(m) as u32;
        for i in 0..4 {
            *out.add(i) = (bits >> i) & 1 != 0;
        }
    }
}

/// 按 `bool` 掩码选择: 真取 `a`, 假取 `b`。掩码字节经符号扩展成 32 位 lane 后走 `vblendvps`。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn select_f32(c: *const bool, a: *const f32, b: *const f32, out: *mut f32) {
    unsafe {
        let m8 = _mm_loadl_epi64(c as *const __m128i);
        // bool 是 1 字节的 1, 符号扩展后符号位不置位; 取负换成 0xFFFF_FFFF 再给 blendv 用。
        let mask = _mm256_sub_epi32(_mm256_setzero_si256(), _mm256_cvtepi8_epi32(m8));
        let r = _mm256_blendv_ps(
            _mm256_loadu_ps(b),
            _mm256_loadu_ps(a),
            _mm256_castsi256_ps(mask),
        );
        _mm256_storeu_ps(out, r);
    }
}

/// f64 的选择: 4 个字节符号扩展成 64 位 lane 后走 `vblendvpd`。
#[target_feature(enable = "avx2,fma")]
pub(crate) unsafe fn select_f64(c: *const bool, a: *const f64, b: *const f64, out: *mut f64) {
    unsafe {
        let m4 = _mm_cvtsi32_si128(core::ptr::read_unaligned(c as *const i32));
        let mask = _mm256_sub_epi64(_mm256_setzero_si256(), _mm256_cvtepi8_epi64(m4));
        let r = _mm256_blendv_pd(
            _mm256_loadu_pd(b),
            _mm256_loadu_pd(a),
            _mm256_castsi256_pd(mask),
        );
        _mm256_storeu_pd(out, r);
    }
}
