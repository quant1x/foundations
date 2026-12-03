// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `simd` 的通用实现: 纯数组逐元素循环, 不依赖具体 ISA。
//!
//! 对外入口是 `simd.rs`; 命中原生核的运算以后在那里分派, 其余绑定到本文件。

use super::{Batch, Float, Mask};

pub(crate) fn neg<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| -a[i])
}

pub(crate) fn abs<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].abs())
}

pub(crate) fn add<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] + b[i])
}

pub(crate) fn sub<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] - b[i])
}

pub(crate) fn mul<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] * b[i])
}

pub(crate) fn div<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] / b[i])
}

pub(crate) fn sqrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].sqrt())
}

pub(crate) fn fma<T: Float, const N: usize>(
    a: Batch<T, N>,
    b: Batch<T, N>,
    c: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].mul_add(b[i], c[i]))
}

pub(crate) fn min<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| if b[i] < a[i] { b[i] } else { a[i] })
}

pub(crate) fn max<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| if b[i] > a[i] { b[i] } else { a[i] })
}

pub(crate) fn eq<T: PartialEq, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] == b[i])
}

pub(crate) fn neq<T: PartialEq, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] != b[i])
}

pub(crate) fn lt<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] < b[i])
}

pub(crate) fn le<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] <= b[i])
}

pub(crate) fn gt<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] > b[i])
}

pub(crate) fn ge<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i] >= b[i])
}

pub(crate) fn select<T: Copy, const N: usize>(
    cond: Mask<N>,
    a: Batch<T, N>,
    b: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| if cond[i] { a[i] } else { b[i] })
}

pub(crate) fn incr<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] + T::ONE)
}

pub(crate) fn decr<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i] - T::ONE)
}

pub(crate) fn incr_if<T: Float, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
    select(cond, incr(a), a)
}

pub(crate) fn decr_if<T: Float, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
    select(cond, decr(a), a)
}

pub(crate) fn fms<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| x[i].mul_add(y[i], -z[i]))
}

pub(crate) fn fnma<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| (-x[i]).mul_add(y[i], z[i]))
}

pub(crate) fn fnms<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| (-x[i]).mul_add(y[i], -z[i]))
}

pub(crate) fn fmas<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| {
        if i % 2 == 0 {
            x[i].mul_add(y[i], -z[i])
        } else {
            x[i].mul_add(y[i], z[i])
        }
    })
}

pub(crate) fn clip<T: Float, const N: usize>(
    x: Batch<T, N>,
    lo: Batch<T, N>,
    hi: Batch<T, N>,
) -> Batch<T, N> {
    min(hi, max(x, lo))
}

pub(crate) fn reciprocal<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| T::ONE / a[i])
}

pub(crate) fn rsqrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| T::ONE / a[i].sqrt())
}

pub(crate) fn floor<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].floor())
}

pub(crate) fn ceil<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].ceil())
}

pub(crate) fn trunc<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].trunc())
}

pub(crate) fn round<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].round())
}

pub(crate) fn nearbyint<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].nearbyint())
}

pub(crate) fn sign<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].sign_of())
}

pub(crate) fn signnz<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].sign_nonzero())
}

pub(crate) fn copysign<T: Float, const N: usize>(
    a: Batch<T, N>,
    other: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].with_sign(other[i]))
}

pub(crate) fn bitofsign<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitofsign())
}

pub(crate) fn hypot<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| x[i].mul_add(x[i], y[i] * y[i]).sqrt())
}

pub(crate) fn fdim<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    let zero = core::array::from_fn(|_| T::ZERO);
    max(zero, sub(x, y))
}

pub(crate) fn fmod<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| (-(x[i] / y[i]).trunc()).mul_add(y[i], x[i]))
}

pub(crate) fn remainder<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| (-(x[i] / y[i]).nearbyint()).mul_add(y[i], x[i]))
}

pub(crate) fn nextafter<T: Float, const N: usize>(
    from: Batch<T, N>,
    to: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| from[i].next_toward(to[i]))
}

pub(crate) fn isnan<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i].is_nan())
}

pub(crate) fn isinf<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| !a[i].is_finite() && !a[i].is_nan())
}

pub(crate) fn isfinite<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i].is_finite())
}

pub(crate) fn is_flint<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i].is_finite() && a[i] == a[i].trunc())
}

pub(crate) fn bitwise_and<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitwise_and(b[i]))
}

pub(crate) fn bitwise_or<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitwise_or(b[i]))
}

pub(crate) fn bitwise_xor<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitwise_xor(b[i]))
}

pub(crate) fn bitwise_not<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitwise_not())
}

pub(crate) fn bitwise_andnot<T: Float, const N: usize>(
    a: Batch<T, N>,
    b: Batch<T, N>,
) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].bitwise_andnot(b[i]))
}

pub(crate) fn exp<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].exp())
}

pub(crate) fn exp2<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].exp2())
}

pub(crate) fn log<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].log())
}

pub(crate) fn log2<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].log2())
}

pub(crate) fn log10<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].log10())
}

pub(crate) fn exp10<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].exp10())
}

pub(crate) fn expm1<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].expm1())
}

pub(crate) fn log1p<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].log1p())
}

pub(crate) fn frexp<T: Float, const N: usize>(a: Batch<T, N>) -> (Batch<T, N>, [T::Exp; N]) {
    let frac = core::array::from_fn(|i| a[i].frexp().0);
    let exp = core::array::from_fn(|i| a[i].frexp().1);
    (frac, exp)
}

pub(crate) fn ldexp<T: Float, const N: usize>(a: Batch<T, N>, e: [T::Exp; N]) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].ldexp(e[i]))
}

pub(crate) fn cbrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].cbrt())
}

pub(crate) fn pow<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].pow(b[i]))
}

/// f32 的归约顺序与 xsimd AVX 一致: 先并半, 到 4 lane 时按 `(0+1)+(2+3)`。
pub(crate) fn reduce_add_f32<const N: usize>(a: [f32; N]) -> f32 {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [0.0f32; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 4 {
        let h = n / 2;
        for i in 0..h {
            buf[i] += buf[i + h];
        }
        n = h;
    }
    match n {
        1 => buf[0],
        2 => buf[0] + buf[1],
        _ => (buf[0] + buf[1]) + (buf[2] + buf[3]),
    }
}

/// f64 的归约按对半树: 每层 `lo[i] + hi[i]`, 直到剩一个 lane。
pub(crate) fn reduce_add_f64<const N: usize>(a: [f64; N]) -> f64 {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [0.0f64; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            buf[i] += buf[i + h];
        }
        n = h;
    }
    buf[0]
}

/// 归约连乘: 每层 `lo * hi`, 按对半树。
pub(crate) fn reduce_mul<T: Float, const N: usize>(a: [T; N]) -> T {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [a[0]; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            buf[i] = buf[i] * buf[i + h];
        }
        n = h;
    }
    buf[0]
}

/// 归约最小值: 每层 `min(高半, 低半)`, NaN 时返回第一个参数(高半)。
pub(crate) fn reduce_min<T: Float, const N: usize>(a: [T; N]) -> T {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [a[0]; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            let hi = buf[i + h];
            let lo = buf[i];
            buf[i] = if lo < hi { lo } else { hi };
        }
        n = h;
    }
    buf[0]
}

/// 归约最大值: 每层 `max(高半, 低半)`, NaN 时返回第一个参数(高半)。
pub(crate) fn reduce_max<T: Float, const N: usize>(a: [T; N]) -> T {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [a[0]; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            let hi = buf[i + h];
            let lo = buf[i];
            buf[i] = if lo > hi { lo } else { hi };
        }
        n = h;
    }
    buf[0]
}
