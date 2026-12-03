// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! SIMD batch 原语: 定长数组上的逐元素运算与归约。
//!
//! 语义锚定 xsimd 14.3.0 (BSD-3-Clause): 与 xsimd 在 x86-64 AVX2 + FMA 构建下
//! 逐位一致。目前只有通用实现 (`simd_generic.rs`); amd64 / arm64 原生核待补。

use core::ops::{Add, Div, Mul, Neg, Sub};

#[path = "simd_generic.rs"]
mod generic;

/// 定长批次: 元素类型 `T`, lane 数 `N`(2 的幂, 上限 64)。
pub type Batch<T, const N: usize> = [T; N];

/// 本模块的浮点元素类型。
pub trait Float:
    Copy
    + PartialOrd
    + Add<Output = Self>
    + Sub<Output = Self>
    + Mul<Output = Self>
    + Div<Output = Self>
    + Neg<Output = Self>
{
    /// `self * b + c`, 单次舍入。
    fn mul_add(self, b: Self, c: Self) -> Self;

    /// 逐元素平方根 (IEEE 精确舍入)。
    fn sqrt(self) -> Self;

    /// 逐元素绝对值 (清符号位, `-0.0` 得 `0.0`)。
    fn abs(self) -> Self;

    /// 归约求和: f32 按 xsimd AVX 的「先并半、4 lane 相邻两两」, f64 按对半树。
    fn reduce_add<const N: usize>(a: [Self; N]) -> Self;
}

impl Float for f32 {
    fn mul_add(self, b: Self, c: Self) -> Self {
        f32::mul_add(self, b, c)
    }

    fn sqrt(self) -> Self {
        f32::sqrt(self)
    }

    fn abs(self) -> Self {
        f32::abs(self)
    }

    fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
        generic::reduce_add_f32(a)
    }
}

impl Float for f64 {
    fn mul_add(self, b: Self, c: Self) -> Self {
        f64::mul_add(self, b, c)
    }

    fn sqrt(self) -> Self {
        f64::sqrt(self)
    }

    fn abs(self) -> Self {
        f64::abs(self)
    }

    fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
        generic::reduce_add_f64(a)
    }
}

/// 逐元素取负 (浮点按位翻符号位, `0.0` 得 `-0.0`)。
pub fn neg<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::neg(a)
}

/// 逐元素绝对值。
pub fn abs<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::abs(a)
}

/// 逐元素加法。
pub fn add<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::add(a, b)
}

/// 逐元素减法。
pub fn sub<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::sub(a, b)
}

/// 逐元素乘法。
pub fn mul<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::mul(a, b)
}

/// 逐元素除法。
pub fn div<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::div(a, b)
}

/// 逐元素平方根。
pub fn sqrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::sqrt(a)
}

/// `a * b + c`, 单次舍入。
pub fn fma<T: Float, const N: usize>(
    a: Batch<T, N>,
    b: Batch<T, N>,
    c: Batch<T, N>,
) -> Batch<T, N> {
    generic::fma(a, b, c)
}

/// 逐元素较小值; 任一侧为 NaN 或两侧相等时返回**第一个参数**。
pub fn min<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::min(a, b)
}

/// 逐元素较大值; 任一侧为 NaN 或两侧相等时返回**第一个参数**。
pub fn max<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::max(a, b)
}

/// 逐 lane 的比较结果。
pub type Mask<const N: usize> = [bool; N];

/// 逐元素相等; NaN 与任何值比较为假。
pub fn eq<T: PartialEq, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::eq(a, b)
}

/// 逐元素不等; NaN 与任何值比较为真。
pub fn neq<T: PartialEq, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::neq(a, b)
}

/// 逐元素小于。
pub fn lt<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::lt(a, b)
}

/// 逐元素小于等于。
pub fn le<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::le(a, b)
}

/// 逐元素大于。
pub fn gt<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::gt(a, b)
}

/// 逐元素大于等于。
pub fn ge<T: PartialOrd, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    generic::ge(a, b)
}

/// 按掩码选择: `cond` 为真时取 `a`, 否则取 `b`。
pub fn select<T: Copy, const N: usize>(
    cond: Mask<N>,
    a: Batch<T, N>,
    b: Batch<T, N>,
) -> Batch<T, N> {
    generic::select(cond, a, b)
}

/// 归约求和, 累加顺序见 [`Float::reduce_add`]。
pub fn reduce_add<T: Float, const N: usize>(a: Batch<T, N>) -> T {
    T::reduce_add(a)
}

#[cfg(test)]
mod tests {
    use super::*;

    const GOLDEN: &str = include_str!("testdata/simd_xsimd_avx2.txt");

    fn sm64(state: &mut u64) -> u64 {
        *state = state.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = *state;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        z ^ (z >> 31)
    }

    fn corpus32() -> [u32; 64] {
        const EDGES: [u32; 32] = [
            0x0000_0000,
            0x8000_0000,
            0x0000_0001,
            0x807f_ffff,
            0x0080_0000,
            0x8080_0000,
            0x3f80_0000,
            0xbf80_0000,
            0x3fc0_0000,
            0xbfc0_0000,
            0x4020_0000,
            0xc020_0000,
            0x3f00_0000,
            0xbf00_0000,
            0x3eaa_aaab,
            0xbeaa_aaab,
            0x42f6_0000,
            0xc2f6_0000,
            0x477f_ff00,
            0xc77f_ff00,
            0x4b00_0000,
            0x4b80_0000,
            0x4f00_0000,
            0xcf00_0000,
            0x7f7f_ffff,
            0xff7f_ffff,
            0x7f80_0000,
            0xff80_0000,
            0x7fc0_0000,
            0xffc0_0001,
            0x7fa0_0001,
            0x3400_0000,
        ];
        let mut out = [0u32; 64];
        out[..32].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (4 * 0x9e37u64);
        for slot in out.iter_mut().skip(32) {
            *slot = (sm64(&mut state) as u32 & 0x807f_ffff) | 0x3f00_0000;
        }
        out
    }

    fn corpus64() -> [u64; 64] {
        const EDGES: [u64; 32] = [
            0x0000_0000_0000_0000,
            0x8000_0000_0000_0000,
            0x0000_0000_0000_0001,
            0x800f_ffff_ffff_ffff,
            0x0010_0000_0000_0000,
            0x8010_0000_0000_0000,
            0x3ff0_0000_0000_0000,
            0xbff0_0000_0000_0000,
            0x3ff8_0000_0000_0000,
            0xbff8_0000_0000_0000,
            0x4004_0000_0000_0000,
            0xc004_0000_0000_0000,
            0x3fe0_0000_0000_0000,
            0xbfe0_0000_0000_0000,
            0x3fd5_5555_5555_5555,
            0xbfd5_5555_5555_5555,
            0x405e_c000_0000_0000,
            0xc05e_c000_0000_0000,
            0x40ef_ffe0_0000_0000,
            0xc0ef_ffe0_0000_0000,
            0x4330_0000_0000_0000,
            0x4340_0000_0000_0000,
            0x41e0_0000_0000_0000,
            0xc1e0_0000_0000_0000,
            0x7fef_ffff_ffff_ffff,
            0xffef_ffff_ffff_ffff,
            0x7ff0_0000_0000_0000,
            0xfff0_0000_0000_0000,
            0x7ff8_0000_0000_0000,
            0xfff8_0000_0000_0001,
            0x7ff4_0000_0000_0001,
            0x3cb0_0000_0000_0000,
        ];
        let mut out = [0u64; 64];
        out[..32].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (8 * 0x9e37u64);
        for slot in out.iter_mut().skip(32) {
            *slot = (sm64(&mut state) & 0x800f_ffff_ffff_ffff) | 0x3fe0_0000_0000_0000;
        }
        out
    }

    fn batch32(s: &[u32; 64], i: usize) -> [f32; 8] {
        core::array::from_fn(|k| f32::from_bits(s[i * 8 + k]))
    }

    fn batch64(s: &[u64; 64], i: usize) -> [f64; 4] {
        core::array::from_fn(|k| f64::from_bits(s[i * 4 + k]))
    }

    fn want32(op: &str) -> Vec<[u32; 8]> {
        let prefix = format!("{op} f32 8 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| {
                let mut it = l.split_whitespace().skip(3);
                core::array::from_fn(|_| u32::from_str_radix(it.next().unwrap(), 16).unwrap())
            })
            .collect()
    }

    fn want64(op: &str) -> Vec<[u64; 4]> {
        let prefix = format!("{op} f64 4 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| {
                let mut it = l.split_whitespace().skip(3);
                core::array::from_fn(|_| u64::from_str_radix(it.next().unwrap(), 16).unwrap())
            })
            .collect()
    }

    fn want32_scalar(op: &str) -> Vec<u32> {
        let prefix = format!("{op} f32 1 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| u32::from_str_radix(l.split_whitespace().nth(3).unwrap(), 16).unwrap())
            .collect()
    }

    fn want64_scalar(op: &str) -> Vec<u64> {
        let prefix = format!("{op} f64 1 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| u64::from_str_radix(l.split_whitespace().nth(3).unwrap(), 16).unwrap())
            .collect()
    }

    fn same32(got: f32, want_bits: u32) -> bool {
        let want = f32::from_bits(want_bits);
        if got.is_nan() || want.is_nan() {
            return got.is_nan() && want.is_nan();
        }
        got.to_bits() == want_bits
    }

    fn same64(got: f64, want_bits: u64) -> bool {
        let want = f64::from_bits(want_bits);
        if got.is_nan() || want.is_nan() {
            return got.is_nan() && want.is_nan();
        }
        got.to_bits() == want_bits
    }

    fn check_un32(op: &str, f: fn([f32; 8]) -> [f32; 8]) {
        let s = corpus32();
        let want = want32(op);
        assert_eq!(want.len(), 8, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch32(&s, i));
            for k in 0..8 {
                assert!(
                    same32(got[k], w[k]),
                    "{op} i={i} k={k} got={:08x} want={:08x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    fn check_bin32(op: &str, f: fn([f32; 8], [f32; 8]) -> [f32; 8]) {
        let s = corpus32();
        let want = want32(op);
        assert_eq!(want.len(), 8, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch32(&s, i), batch32(&s, (i * 5 + 3) % 8));
            for k in 0..8 {
                assert!(
                    same32(got[k], w[k]),
                    "{op} i={i} k={k} got={:08x} want={:08x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    fn check_tri32(op: &str, f: fn([f32; 8], [f32; 8], [f32; 8]) -> [f32; 8]) {
        let s = corpus32();
        let want = want32(op);
        assert_eq!(want.len(), 8, "{op}");
        for (i, w) in want.iter().enumerate() {
            let a = batch32(&s, i);
            let got = f(a, batch32(&s, (i * 5 + 3) % 8), a);
            for k in 0..8 {
                assert!(
                    same32(got[k], w[k]),
                    "{op} i={i} k={k} got={:08x} want={:08x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    fn check_un64(op: &str, f: fn([f64; 4]) -> [f64; 4]) {
        let s = corpus64();
        let want = want64(op);
        assert_eq!(want.len(), 16, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch64(&s, i));
            for k in 0..4 {
                assert!(
                    same64(got[k], w[k]),
                    "{op} i={i} k={k} got={:016x} want={:016x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    fn check_bin64(op: &str, f: fn([f64; 4], [f64; 4]) -> [f64; 4]) {
        let s = corpus64();
        let want = want64(op);
        assert_eq!(want.len(), 16, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch64(&s, i), batch64(&s, (i * 5 + 3) % 16));
            for k in 0..4 {
                assert!(
                    same64(got[k], w[k]),
                    "{op} i={i} k={k} got={:016x} want={:016x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    fn check_tri64(op: &str, f: fn([f64; 4], [f64; 4], [f64; 4]) -> [f64; 4]) {
        let s = corpus64();
        let want = want64(op);
        assert_eq!(want.len(), 16, "{op}");
        for (i, w) in want.iter().enumerate() {
            let a = batch64(&s, i);
            let got = f(a, batch64(&s, (i * 5 + 3) % 16), a);
            for k in 0..4 {
                assert!(
                    same64(got[k], w[k]),
                    "{op} i={i} k={k} got={:016x} want={:016x}",
                    got[k].to_bits(),
                    want[i][k]
                );
            }
        }
    }

    #[test]
    fn golden_unary() {
        check_un32("neg", neg::<f32, 8>);
        check_un32("abs", abs::<f32, 8>);
        check_un32("sqrt", sqrt::<f32, 8>);
        check_un64("neg", neg::<f64, 4>);
        check_un64("abs", abs::<f64, 4>);
        check_un64("sqrt", sqrt::<f64, 4>);
    }

    #[test]
    fn golden_binary() {
        check_bin32("add", add::<f32, 8>);
        check_bin32("sub", sub::<f32, 8>);
        check_bin32("mul", mul::<f32, 8>);
        check_bin32("div", div::<f32, 8>);
        check_bin32("min", min::<f32, 8>);
        check_bin32("max", max::<f32, 8>);
        check_bin64("add", add::<f64, 4>);
        check_bin64("sub", sub::<f64, 4>);
        check_bin64("mul", mul::<f64, 4>);
        check_bin64("div", div::<f64, 4>);
        check_bin64("min", min::<f64, 4>);
        check_bin64("max", max::<f64, 4>);
    }

    #[test]
    fn golden_fma() {
        check_tri32("fma", fma::<f32, 8>);
        check_tri64("fma", fma::<f64, 4>);
    }

    #[test]
    fn golden_reduce_add() {
        let s = corpus32();
        let want = want32_scalar("reduce_add");
        assert_eq!(want.len(), 8);
        for (i, &w) in want.iter().enumerate() {
            let got = reduce_add(batch32(&s, i));
            assert!(
                same32(got, w),
                "reduce_add f32 i={i} got={:08x} want={:08x}",
                got.to_bits(),
                w
            );
        }

        let s = corpus64();
        let want = want64_scalar("reduce_add");
        assert_eq!(want.len(), 16);
        for (i, &w) in want.iter().enumerate() {
            let got = reduce_add(batch64(&s, i));
            assert!(
                same64(got, w),
                "reduce_add f64 i={i} got={:016x} want={:016x}",
                got.to_bits(),
                w
            );
        }
    }

    fn want_mask(op: &str, typ: &str) -> Vec<Vec<bool>> {
        let prefix = format!("{op} {typ} ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| l.split_whitespace().skip(3).map(|t| t == "1").collect())
            .collect()
    }

    fn check_cmp32(op: &str, f: fn([f32; 8], [f32; 8]) -> [bool; 8]) {
        let s = corpus32();
        let want = want_mask(op, "f32");
        assert_eq!(want.len(), 8, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch32(&s, i), batch32(&s, (i * 5 + 3) % 8));
            for k in 0..8 {
                assert_eq!(got[k], w[k], "{op} i={i} k={k}");
            }
        }
    }

    fn check_cmp64(op: &str, f: fn([f64; 4], [f64; 4]) -> [bool; 4]) {
        let s = corpus64();
        let want = want_mask(op, "f64");
        assert_eq!(want.len(), 16, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch64(&s, i), batch64(&s, (i * 5 + 3) % 16));
            for k in 0..4 {
                assert_eq!(got[k], w[k], "{op} i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_compare() {
        check_cmp32("eq", eq::<f32, 8>);
        check_cmp32("neq", neq::<f32, 8>);
        check_cmp32("lt", lt::<f32, 8>);
        check_cmp32("le", le::<f32, 8>);
        check_cmp32("gt", gt::<f32, 8>);
        check_cmp32("ge", ge::<f32, 8>);
        check_cmp64("eq", eq::<f64, 4>);
        check_cmp64("neq", neq::<f64, 4>);
        check_cmp64("lt", lt::<f64, 4>);
        check_cmp64("le", le::<f64, 4>);
        check_cmp64("gt", gt::<f64, 4>);
        check_cmp64("ge", ge::<f64, 4>);
    }

    #[test]
    fn golden_select() {
        let s = corpus32();
        let want = want32("select");
        assert_eq!(want.len(), 8);
        for (i, w) in want.iter().enumerate() {
            let a = batch32(&s, i);
            let b = batch32(&s, (i * 5 + 3) % 8);
            let got = select(lt(a, b), a, b);
            for k in 0..8 {
                assert!(same32(got[k], w[k]), "select i={i} k={k}");
            }
        }

        let s = corpus64();
        let want = want64("select");
        assert_eq!(want.len(), 16);
        for (i, w) in want.iter().enumerate() {
            let a = batch64(&s, i);
            let b = batch64(&s, (i * 5 + 3) % 16);
            let got = select(lt(a, b), a, b);
            for k in 0..4 {
                assert!(same64(got[k], w[k]), "select i={i} k={k}");
            }
        }
    }
}
