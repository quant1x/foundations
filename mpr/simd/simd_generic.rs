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
