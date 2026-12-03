// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `simd` 的通用实现: 纯数组逐元素循环, 不依赖具体 ISA。
//!
//! 对外入口是 `simd.rs`; 命中原生核的运算以后在那里分派, 其余绑定到本文件。

use super::{Batch, Float, Int, Mask, Scalar};

pub(crate) fn neg<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].negate())
}

pub(crate) fn abs<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| Scalar::abs(a[i]))
}

pub(crate) fn add<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].add(b[i]))
}

pub(crate) fn sub<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].sub(b[i]))
}

pub(crate) fn mul<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].mul(b[i]))
}

pub(crate) fn div<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].div(b[i]))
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

pub(crate) fn min<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| if b[i] < a[i] { b[i] } else { a[i] })
}

pub(crate) fn max<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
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

pub(crate) fn incr<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].add(T::ONE))
}

pub(crate) fn decr<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].sub(T::ONE))
}

pub(crate) fn incr_if<T: Scalar, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
    select(cond, incr(a), a)
}

pub(crate) fn decr_if<T: Scalar, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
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

pub(crate) fn clip<T: Scalar, const N: usize>(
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
pub(crate) fn reduce_mul<T: Scalar, const N: usize>(a: [T; N]) -> T {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [a[0]; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            buf[i] = buf[i].mul(buf[i + h]);
        }
        n = h;
    }
    buf[0]
}

/// 归约最小值: 每层 `min(高半, 低半)`, NaN 时返回第一个参数(高半)。
pub(crate) fn reduce_min<T: Scalar, const N: usize>(a: [T; N]) -> T {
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
pub(crate) fn reduce_max<T: Scalar, const N: usize>(a: [T; N]) -> T {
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
// ---------------------------------------------------------------------------
// 三角: fdlibm 的 rem_pio2 归约与多项式
// ---------------------------------------------------------------------------

const TWO_OVER_PI: [i32; 66] = [
    0xA2F983, 0x6E4E44, 0x1529FC, 0x2757D1, 0xF534DD, 0xC0DB62, 0x95993C, 0x439041, 0xFE5163,
    0xABDEBB, 0xC561B7, 0x246E3A, 0x424DD2, 0xE00649, 0x2EEA09, 0xD1921C, 0xFE1DEB, 0x1CB129,
    0xA73EE8, 0x8235F5, 0x2EBB44, 0x84E99C, 0x7026B4, 0x5F7E41, 0x3991D6, 0x398353, 0x39F49C,
    0x845F8B, 0xBDF928, 0x3B1FF8, 0x97FFDE, 0x05980F, 0xEF2F11, 0x8B5A0A, 0x6D1F6D, 0x367ECF,
    0x27CB09, 0xB74F46, 0x3F669E, 0x5FEA2D, 0x7527BA, 0xC7EBE5, 0xF17B3D, 0x0739F7, 0x8A5292,
    0xEA6BFB, 0x5FB11F, 0x8D5D08, 0x560330, 0x46FC7B, 0x6BABF0, 0xCFBC20, 0x9AF436, 0x1DA9E3,
    0x91615E, 0xE61B08, 0x659985, 0x5F14A0, 0x68408D, 0xFFD880, 0x4D7327, 0x310606, 0x1556CA,
    0x73A8C9, 0x60E27B, 0xC08C6B,
];

const NPIO2_HW: [i32; 32] = [
    0x3FF921FB, 0x400921FB, 0x4012D97C, 0x401921FB, 0x401F6A7A, 0x4022D97C, 0x4025FDBB, 0x402921FB,
    0x402C463A, 0x402F6A7A, 0x4031475C, 0x4032D97C, 0x40346B9C, 0x4035FDBB, 0x40378FDB, 0x403921FB,
    0x403AB41B, 0x403C463A, 0x403DD85A, 0x403F6A7A, 0x40407E4C, 0x4041475C, 0x4042106C, 0x4042D97C,
    0x4043A28C, 0x40446B9C, 0x404534AC, 0x4045FDBB, 0x4046C6CB, 0x40478FDB, 0x404858EB, 0x404921FB,
];

const PIO2_TABLE: [f64; 8] = [
    f64::from_bits(0x3ff9_21fb_4000_0000),
    f64::from_bits(0x3e74_442d_0000_0000),
    f64::from_bits(0x3cf8_4698_8000_0000),
    f64::from_bits(0x3b78_cc51_6000_0000),
    f64::from_bits(0x39f0_1b83_8000_0000),
    f64::from_bits(0x387a_2520_4000_0000),
    f64::from_bits(0x36e3_8222_8000_0000),
    f64::from_bits(0x3569_f31d_0000_0000),
];

fn high_word(x: f64) -> u32 {
    (x.to_bits() >> 32) as u32
}

fn low_word(x: f64) -> u32 {
    x.to_bits() as u32
}

fn set_high_word(x: f64, v: u32) -> f64 {
    f64::from_bits((x.to_bits() & 0xffff_ffff) | ((v as u64) << 32))
}

/// 乘上 `2^e`, 跨过次正规区间时分成多步。
fn ldexp64(mut x: f64, mut e: i32) -> f64 {
    while e > 1023 {
        x *= f64::from_bits((1023u64 + 1023) << 52);
        e -= 1023;
    }
    while e < -1022 {
        x *= f64::from_bits(1u64 << 52);
        e += 1022;
    }
    x * f64::from_bits(((e + 1023) as u64) << 52)
}

fn kernel_rem_pio2(tx: [f64; 3], y: &mut [f64; 2], e0: i32, nx: i32, prec: i32) -> i32 {
    const INIT_JK: [i32; 4] = [2, 3, 4, 6];
    const TWO24: f64 = 16_777_216.0;
    const TWON24: f64 = f64::from_bits(0x3e70_0000_0000_0000);

    let mut iq = [0i32; 20];
    let mut f = [0.0f64; 20];
    let mut fq = [0.0f64; 20];
    let mut q = [0.0f64; 20];

    let jk = INIT_JK[prec as usize];
    let jp = jk;
    let jx = nx - 1;
    let mut jv = (e0 - 3) / 24;
    if jv < 0 {
        jv = 0;
    }
    let mut q0 = e0 - 24 * (jv + 1);

    let m = jx + jk;
    for i in 0..=m {
        let idx = jv - jx + i;
        f[i as usize] = if idx < 0 {
            0.0
        } else {
            TWO_OVER_PI[idx as usize] as f64
        };
    }
    for i in 0..=jk {
        let mut fw = 0.0f64;
        for j in 0..=jx {
            fw += tx[j as usize] * f[(jx + i - j) as usize];
        }
        q[i as usize] = fw;
    }

    let mut jz = jk;
    let mut n: i32;
    'outer: loop {
        let mut i: i32 = 0;
        let mut j = jz;
        let mut z = q[jz as usize];
        while j > 0 {
            let fw: f64 = (TWON24 * z) as i32 as f64;
            iq[i as usize] = (z - TWO24 * fw) as i32;
            z = q[(j - 1) as usize] + fw;
            i += 1;
            j -= 1;
        }

        z = ldexp64(z, q0);
        z -= 8.0 * (z * 0.125).floor();
        n = z as i32;
        z -= n as f64;
        let mut ih: i32 = 0;
        if q0 > 0 {
            let sh1 = (24 - q0) as u32;
            let ii = iq[(jz - 1) as usize] >> sh1;
            n += ii;
            iq[(jz - 1) as usize] -= ii << sh1;
            ih = iq[(jz - 1) as usize] >> (23 - q0) as u32;
        } else if q0 == 0 {
            ih = iq[(jz - 1) as usize] >> 23;
        } else if z >= 0.5 {
            ih = 2;
        }

        if ih > 0 {
            n += 1;
            let mut carry: i32 = 0;
            for i in 0..jz {
                let jj = iq[i as usize];
                if carry == 0 {
                    if jj != 0 {
                        carry = 1;
                        iq[i as usize] = 0x0100_0000 - jj;
                    }
                } else {
                    iq[i as usize] = 0x00ff_ffff - jj;
                }
            }
            if q0 > 0 {
                match q0 {
                    1 => iq[(jz - 1) as usize] &= 0x7f_ffff,
                    2 => iq[(jz - 1) as usize] &= 0x3f_ffff,
                    _ => {}
                }
            }
            if ih == 2 {
                z = 1.0 - z;
                if carry != 0 {
                    z -= ldexp64(1.0, q0);
                }
            }
        }

        if z == 0.0 {
            let mut jj: i32 = 0;
            let mut i = jz - 1;
            while i >= jk {
                jj |= iq[i as usize];
                i -= 1;
            }
            if jj == 0 {
                let mut k = 1;
                while iq[(jk - k) as usize] == 0 {
                    k += 1;
                }
                let mut i = jz + 1;
                while i <= jz + k {
                    f[(jx + i) as usize] = TWO_OVER_PI[(jv + i) as usize] as f64;
                    let mut fw = 0.0f64;
                    for j in 0..=jx {
                        fw += tx[j as usize] * f[(jx + i - j) as usize];
                    }
                    q[i as usize] = fw;
                    i += 1;
                }
                jz += k;
                continue 'outer;
            }
        }

        if z == 0.0 {
            jz -= 1;
            q0 -= 24;
            while iq[jz as usize] == 0 {
                jz -= 1;
                q0 -= 24;
            }
        } else {
            z = ldexp64(z, -q0);
            if z >= TWO24 {
                let fw: f64 = (TWON24 * z) as i32 as f64;
                iq[jz as usize] = (z - TWO24 * fw) as i32;
                jz += 1;
                q0 += 24;
                iq[jz as usize] = fw as i32;
            } else {
                iq[jz as usize] = z as i32;
            }
        }

        let mut fw2 = ldexp64(1.0, q0);
        let mut i = jz;
        while i >= 0 {
            q[i as usize] = fw2 * (iq[i as usize] as f64);
            fw2 *= TWON24;
            i -= 1;
        }

        i = jz;
        while i >= 0 {
            let mut fw = 0.0f64;
            let mut k = 0;
            while k <= jp && k <= jz - i {
                fw += PIO2_TABLE[k as usize] * q[(i + k) as usize];
                k += 1;
            }
            fq[(jz - i) as usize] = fw;
            i -= 1;
        }

        match prec {
            0 => {
                let mut fw = 0.0f64;
                let mut i = jz;
                while i >= 0 {
                    fw += fq[i as usize];
                    i -= 1;
                }
                y[0] = if ih == 0 { fw } else { -fw };
            }
            1 | 2 => {
                let mut fw = 0.0f64;
                let mut i = jz;
                while i >= 0 {
                    fw += fq[i as usize];
                    i -= 1;
                }
                y[0] = if ih == 0 { fw } else { -fw };
                fw = fq[0] - fw;
                let mut i = 1;
                while i <= jz {
                    fw += fq[i as usize];
                    i += 1;
                }
                y[1] = if ih == 0 { fw } else { -fw };
            }
            _ => {
                let mut i = jz;
                while i > 0 {
                    let fw = fq[(i - 1) as usize] + fq[i as usize];
                    fq[i as usize] += fq[(i - 1) as usize] - fw;
                    fq[(i - 1) as usize] = fw;
                    i -= 1;
                }
                let mut i = jz;
                while i > 1 {
                    let fw = fq[(i - 1) as usize] + fq[i as usize];
                    fq[i as usize] += fq[(i - 1) as usize] - fw;
                    fq[(i - 1) as usize] = fw;
                    i -= 1;
                }
                if ih == 0 {
                    y[0] = fq[0];
                    y[1] = fq[1];
                } else {
                    y[0] = -fq[0];
                    y[1] = -fq[1];
                }
            }
        }
        break;
    }
    n & 7
}

fn rem_pio2(x: f64) -> (i32, f64, f64) {
    const HALF: f64 = 0.5;
    const TWO24: f64 = 16_777_216.0;
    const INVPIO2: f64 = f64::from_bits(0x3fe4_5f30_6dc9_c883);
    const PIO2_1C: f64 = f64::from_bits(0x3ff9_21fb_5440_0000);
    const PIO2_1T_C: f64 = f64::from_bits(0x3dd0_b461_1a62_6331);
    const PIO2_2C: f64 = f64::from_bits(0x3dd0_b461_1a60_0000);
    const PIO2_2T_C: f64 = f64::from_bits(0x3ba3_198a_2e03_7073);
    const PIO2_3C: f64 = f64::from_bits(0x3ba3_198a_2e00_0000);
    const PIO2_3T_C: f64 = f64::from_bits(0x397b_839a_2520_49c1);

    let hx = high_word(x) as i32;
    let ix = hx & 0x7fff_ffff;
    if ix <= 0x3fe9_21fb {
        return (0, x, 0.0);
    }
    if ix < 0x4002_d97c {
        if hx > 0 {
            let mut z = x - PIO2_1C;
            if ix != 0x3ff9_21fb {
                let y0 = z - PIO2_1T_C;
                return (1, y0, (z - y0) - PIO2_1T_C);
            }
            z -= PIO2_2C;
            let y0 = z - PIO2_2T_C;
            return (1, y0, (z - y0) - PIO2_2T_C);
        } else {
            let mut z = x + PIO2_1C;
            if ix != 0x3ff9_21fb {
                let y0 = z + PIO2_1T_C;
                return (-1, y0, (z - y0) + PIO2_1T_C);
            }
            z += PIO2_2C;
            let y0 = z + PIO2_2T_C;
            return (-1, y0, (z - y0) + PIO2_2T_C);
        }
    }
    if ix <= 0x4139_21fb {
        let mut t = x.abs();
        let n: i32 = (t * INVPIO2 + HALF) as i32;
        let fnv = n as f64;
        let mut r = t - fnv * PIO2_1C;
        let mut w = fnv * PIO2_1T_C;
        let mut y0: f64;
        if n < 32 && n > 0 && ix != NPIO2_HW[(n - 1) as usize] {
            y0 = r - w;
        } else {
            let j = ix >> 20;
            y0 = r - w;
            let mut high = high_word(y0);
            let mut i = j - ((high >> 20) & 0x7ff) as i32;
            if i > 16 {
                t = r;
                w = fnv * PIO2_2C;
                r = t - w;
                w = fnv * PIO2_2T_C - ((t - r) - w);
                y0 = r - w;
                high = high_word(y0);
                i = j - ((high >> 20) & 0x7ff) as i32;
                if i > 49 {
                    t = r;
                    w = fnv * PIO2_3C;
                    r = t - w;
                    w = fnv * PIO2_3T_C - ((t - r) - w);
                    y0 = r - w;
                }
            }
        }
        let y1 = (r - y0) - w;
        if hx < 0 {
            return (-n, -y0, -y1);
        }
        return (n, y0, y1);
    }
    if ix >= 0x7ff0_0000 {
        let nn = f64::NAN;
        return (0, nn, nn);
    }
    let low = low_word(x);
    let mut z: f64 = f64::from_bits(low as u64);
    let e0 = (ix >> 20) - 1046;
    z = set_high_word(z, (ix - (e0 << 20)) as u32);
    let mut tx = [0.0f64; 3];
    for slot in tx.iter_mut().take(2) {
        *slot = z as i32 as f64;
        z = (z - *slot) * TWO24;
    }
    tx[2] = z;
    let mut nx: i32 = 3;
    while tx[(nx - 1) as usize] == 0.0 {
        nx -= 1;
    }
    let mut y = [0.0f64; 2];
    let mut n = kernel_rem_pio2(tx, &mut y, e0, nx, 2);
    if hx < 0 {
        y[0] = -y[0];
        y[1] = -y[1];
        n = -n;
    }
    (n, y[0], y[1])
}

fn trig_reduce<T: Float, const N: usize>(x: Batch<T, N>) -> (Batch<T, N>, Batch<T, N>) {
    if x.iter().all(|v| *v <= T::PIO4) {
        return ([T::ZERO; N], x);
    }
    if x.iter().all(|v| *v <= T::PIO2) {
        let n: Batch<T, N> =
            core::array::from_fn(|i| if x[i] > T::PIO4 { T::ONE } else { T::ZERO });
        let xr: Batch<T, N> = core::array::from_fn(|i| {
            if x[i] > T::PIO4 {
                x[i] - T::PIO2_1 - T::PIO2_2 - T::PIO2_3
            } else {
                x[i]
            }
        });
        return (n, xr);
    }
    if x.iter().all(|v| *v <= T::TWENTY_PI) {
        let xi: Batch<T, N> = core::array::from_fn(|i| (x[i] * T::TWO_OVER_PI).nearbyint());
        let n: Batch<T, N> = core::array::from_fn(|i| xi[i].quadrant());
        let xr: Batch<T, N> = core::array::from_fn(|i| {
            let v = T::mul_add(-xi[i], T::PIO2_1, x[i]);
            v - xi[i] * T::PIO2_2 - xi[i] * T::PIO2_3
        });
        return (n, xr);
    }
    if x.iter().all(|v| *v <= T::MEDIUM_PI) {
        let xi: Batch<T, N> = core::array::from_fn(|i| (x[i] * T::TWO_OVER_PI).nearbyint());
        let n: Batch<T, N> = core::array::from_fn(|i| xi[i].quadrant());
        let xr: Batch<T, N> = core::array::from_fn(|i| {
            let mut r = x[i] - xi[i] * T::PIO2_1;
            let mut t = r;
            let mut w = xi[i] * T::PIO2_2;
            r = t - w;
            w = xi[i] * T::PIO2_2T - ((t - r) - w);
            t = r;
            w = xi[i] * T::PIO2_3;
            r = t - w;
            w = xi[i] * T::PIO2_3T - ((t - r) - w);
            r - w
        });
        return (n, xr);
    }
    let mut n = [T::ZERO; N];
    let mut xr = [T::NAN_ALL_BITS; N];
    for i in 0..N {
        let arg = x[i].to_f64();
        if arg.is_infinite() {
            n[i] = T::ZERO;
            xr[i] = T::NAN_ALL_BITS;
        } else {
            let (rn, y0, _) = rem_pio2(arg);
            n[i] = T::from_f64((rn & 3) as f64);
            xr[i] = T::from_f64(y0);
        }
    }
    (n, xr)
}

pub(crate) fn sin<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    let x = abs(a);
    let (n, xr) = trig_reduce(x);
    let two = T::ONE + T::ONE;
    let tmp: Batch<T, N> = core::array::from_fn(|i| if n[i] >= two { T::ONE } else { T::ZERO });
    let swap: Batch<T, N> = core::array::from_fn(|i| T::mul_add(-two, tmp[i], n[i]));
    let sign_bit: Batch<T, N> = core::array::from_fn(|i| {
        a[i].bitofsign().bitwise_xor(if tmp[i] != T::ZERO {
            T::SIGN_MASK
        } else {
            T::ZERO
        })
    });
    let z: Batch<T, N> = core::array::from_fn(|i| xr[i] * xr[i]);
    let se: Batch<T, N> = core::array::from_fn(|i| z[i].sin_eval(xr[i]));
    let ce: Batch<T, N> = core::array::from_fn(|i| z[i].cos_eval());
    core::array::from_fn(|i| {
        let z1 = if swap[i] == T::ZERO { se[i] } else { ce[i] };
        z1.bitwise_xor(sign_bit[i])
    })
}

pub(crate) fn cos<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    let x = abs(a);
    let (n, xr) = trig_reduce(x);
    let two = T::ONE + T::ONE;
    let tmp: Batch<T, N> = core::array::from_fn(|i| if n[i] >= two { T::ONE } else { T::ZERO });
    let swap: Batch<T, N> = core::array::from_fn(|i| T::mul_add(-two, tmp[i], n[i]));
    let sign_bit: Batch<T, N> = core::array::from_fn(|i| {
        if swap[i].bitwise_xor(tmp[i]) != T::ZERO {
            T::SIGN_MASK
        } else {
            T::ZERO
        }
    });
    let z: Batch<T, N> = core::array::from_fn(|i| xr[i] * xr[i]);
    let se: Batch<T, N> = core::array::from_fn(|i| z[i].sin_eval(xr[i]));
    let ce: Batch<T, N> = core::array::from_fn(|i| z[i].cos_eval());
    core::array::from_fn(|i| {
        let z1 = if swap[i] != T::ZERO { se[i] } else { ce[i] };
        z1.bitwise_xor(sign_bit[i])
    })
}

pub(crate) fn tan<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    let x = abs(a);
    let (n, xr) = trig_reduce(x);
    let two = T::ONE + T::ONE;
    let tmp: Batch<T, N> = core::array::from_fn(|i| if n[i] >= two { T::ONE } else { T::ZERO });
    let swap: Batch<T, N> = core::array::from_fn(|i| T::mul_add(-two, tmp[i], n[i]));
    let y: Batch<T, N> = core::array::from_fn(|i| xr[i].tancot_eval());
    core::array::from_fn(|i| {
        let res = if swap[i] == T::ZERO {
            y[i]
        } else {
            -(T::ONE / y[i])
        };
        res.bitwise_xor(a[i].bitofsign())
    })
}

pub(crate) fn sincos<T: Float, const N: usize>(a: Batch<T, N>) -> (Batch<T, N>, Batch<T, N>) {
    let x = abs(a);
    let (n, xr) = trig_reduce(x);
    let two = T::ONE + T::ONE;
    let tmp: Batch<T, N> = core::array::from_fn(|i| if n[i] >= two { T::ONE } else { T::ZERO });
    let swap: Batch<T, N> = core::array::from_fn(|i| T::mul_add(-two, tmp[i], n[i]));
    let z: Batch<T, N> = core::array::from_fn(|i| xr[i] * xr[i]);
    let se: Batch<T, N> = core::array::from_fn(|i| z[i].sin_eval(xr[i]));
    let ce: Batch<T, N> = core::array::from_fn(|i| z[i].cos_eval());
    let sin = core::array::from_fn(|i| {
        let sign = a[i].bitofsign().bitwise_xor(if tmp[i] != T::ZERO {
            T::SIGN_MASK
        } else {
            T::ZERO
        });
        let z1 = if swap[i] == T::ZERO { se[i] } else { ce[i] };
        z1.bitwise_xor(sign)
    });
    let cos = core::array::from_fn(|i| {
        let sign = if swap[i].bitwise_xor(tmp[i]) != T::ZERO {
            T::SIGN_MASK
        } else {
            T::ZERO
        };
        let z1 = if swap[i] != T::ZERO { se[i] } else { ce[i] };
        z1.bitwise_xor(sign)
    });
    (sin, cos)
}

pub(crate) fn asin<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].asin())
}

pub(crate) fn acos<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].acos())
}

pub(crate) fn atan<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].atan())
}

pub(crate) fn atan2<T: Float, const N: usize>(y: Batch<T, N>, x: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| y[i].atan2(x[i]))
}

pub(crate) fn sinh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    let half = T::ONE / (T::ONE + T::ONE);
    let x = abs(a);
    let small: [bool; N] = core::array::from_fn(|i| x[i] < T::ONE);
    let bts: Batch<T, N> = core::array::from_fn(|i| a[i].bitofsign());
    let mut z = [T::ZERO; N];
    if small.iter().any(|b| *b) {
        z = core::array::from_fn(|i| x[i].sinh_kernel());
        if small.iter().all(|b| *b) {
            return core::array::from_fn(|i| z[i].bitwise_xor(bts[i]));
        }
    }
    let test1: [bool; N] = core::array::from_fn(|i| x[i] > T::MAX_LOG - T::LN2);
    let fac: Batch<T, N> = core::array::from_fn(|i| if test1[i] { half } else { T::ONE });
    let tmp: Batch<T, N> = core::array::from_fn(|i| Float::exp(x[i] * fac[i]));
    let r: Batch<T, N> = core::array::from_fn(|i| {
        let tmp1 = half * tmp[i];
        if test1[i] {
            tmp1 * tmp[i]
        } else {
            tmp1 - (half / tmp[i])
        }
    });
    core::array::from_fn(|i| {
        let v = if small[i] { z[i] } else { r[i] };
        v.bitwise_xor(bts[i])
    })
}

pub(crate) fn cosh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].cosh())
}

pub(crate) fn tanh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    let half = T::ONE / (T::ONE + T::ONE);
    let x = abs(a);
    let eighth = half * half * half;
    let five_eighths = half + eighth;
    let small: [bool; N] = core::array::from_fn(|i| x[i] < five_eighths);
    let bts: Batch<T, N> = core::array::from_fn(|i| a[i].bitofsign());
    let mut z = [T::ONE; N];
    if small.iter().any(|b| *b) {
        z = core::array::from_fn(|i| x[i].tanh_kernel());
        if small.iter().all(|b| *b) {
            return core::array::from_fn(|i| z[i].bitwise_xor(bts[i]));
        }
    }
    let r: Batch<T, N> = core::array::from_fn(|i| {
        T::mul_add(
            -(T::ONE + T::ONE),
            T::ONE / (T::ONE + Float::exp(x[i] + x[i])),
            T::ONE,
        )
    });
    core::array::from_fn(|i| {
        let v = if small[i] { z[i] } else { r[i] };
        v.bitwise_xor(bts[i])
    })
}

pub(crate) fn asinh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::asinh_batch(a)
}

pub(crate) fn acosh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::acosh_batch(a)
}

pub(crate) fn atanh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::atanh_batch(a)
}

pub(crate) fn erf<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].erf())
}

pub(crate) fn erfc<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].erfc())
}

pub(crate) fn lgamma<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].lgamma())
}

pub(crate) fn tgamma<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].tgamma())
}

/// 对半树的归约求和, 供整数与 f64 的 `Scalar::reduce_add` 使用。
pub(crate) fn reduce_tree_add<T: Scalar, const N: usize>(a: [T; N]) -> T {
    debug_assert!(N.is_power_of_two() && N <= 64);
    let mut buf = [a[0]; 64];
    buf[..N].copy_from_slice(&a);
    let mut n = N;
    while n > 1 {
        let h = n / 2;
        for i in 0..h {
            buf[i] = buf[i].add(buf[i + h]);
        }
        n = h;
    }
    buf[0]
}

pub(crate) fn shl<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].shl(n))
}

pub(crate) fn shr<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].shr(n))
}

pub(crate) fn shl_var<T: Int, const N: usize>(a: Batch<T, N>, counts: [u32; N]) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].shl(counts[i]))
}

pub(crate) fn shr_var<T: Int, const N: usize>(a: Batch<T, N>, counts: [u32; N]) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].shr(counts[i]))
}

pub(crate) fn rotl<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].rotl(n))
}

pub(crate) fn rotr<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].rotr(n))
}

pub(crate) fn popcount<T: Int, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].popcount())
}

pub(crate) fn sadd<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].saturating_add(b[i]))
}

pub(crate) fn ssub<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].saturating_sub(b[i]))
}

pub(crate) fn avg<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].avg(b[i]))
}

pub(crate) fn avgr<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].avgr(b[i]))
}

pub(crate) fn mul_hi<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].mul_hi(b[i]))
}

pub(crate) fn mul_lo<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].mul_lo(b[i]))
}

pub(crate) fn rem<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| a[i].rem(b[i]))
}
