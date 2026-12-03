// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! SIMD batch 原语: 定长数组上的逐元素运算与归约。
//!
//! 语义锚定 xsimd 14.3.0 (BSD-3-Clause): 与 xsimd 在 x86-64 AVX2 + FMA 构建下
//! 逐位一致。通用实现见 `simd_generic.rs`; `simd_amd64.rs` 在
//! `-C target-feature=+avx2` 下提供算术、FMA、开方、绝对值、min/max、归约与洗牌的原生核。

use core::ops::{Add, Div, Mul, Neg, Sub};

fn stirling_kernel_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0xb970b359);
    h = f32::mul_add(x, h, f32::from_bits(0xbb2fb930));
    h = f32::mul_add(x, h, f32::from_bits(0x3b638e39));
    h = f32::mul_add(x, h, f32::from_bits(0x3daaaaab));
    h
}

fn stirling_kernel_f64(x: f64) -> f64 {
    let mut h = f64::from_bits(0x3f49cc72592d7293);
    h = f64::mul_add(x, h, f64::from_bits(0xbf2e166b27e61d7c));
    h = f64::mul_add(x, h, f64::from_bits(0xbf65f72607d44fd7));
    h = f64::mul_add(x, h, f64::from_bits(0x3f6c71c71b98c5fd));
    h = f64::mul_add(x, h, f64::from_bits(0x3fb5555555555986));
    h
}

fn tgamma_kernel_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0x3ad28b22);
    h = f32::mul_add(x, h, f32::from_bits(0x3ba90c99));
    h = f32::mul_add(x, h, f32::from_bits(0x3b91db14));
    h = f32::mul_add(x, h, f32::from_bits(0x3d93ae7c));
    h = f32::mul_add(x, h, f32::from_bits(0x3da82a34));
    h = f32::mul_add(x, h, f32::from_bits(0x3ed2d411));
    h = f32::mul_add(x, h, f32::from_bits(0x3ed87799));
    h = f32::mul_add(x, h, f32::from_bits(0x3f800000));
    h
}

fn tgamma_kernel_f64(x: f64) -> f64 {
    let mut n = f64::from_bits(0x3f24fcb839982153);
    n = f64::mul_add(x, n, f64::from_bits(0x3f5384e3e686bfab));
    n = f64::mul_add(x, n, f64::from_bits(0x3f8557cde9db14b0));
    n = f64::mul_add(x, n, f64::from_bits(0x3fa863d918c423d3));
    n = f64::mul_add(x, n, f64::from_bits(0x3fca8da9dcae7d31));
    n = f64::mul_add(x, n, f64::from_bits(0x3fdfa1373993e312));
    n = f64::mul_add(x, n, f64::from_bits(0x3ff0000000000000));
    let mut d = f64::from_bits(0xbef8487a8400d3af);
    d = f64::mul_add(x, d, f64::from_bits(0x3f41ae8a29152573));
    d = f64::mul_add(x, d, f64::from_bits(0xbf7240e4e750b44a));
    d = f64::mul_add(x, d, f64::from_bits(0x3f8831ed5b1bb117));
    d = f64::mul_add(x, d, f64::from_bits(0x3fa25779e33fde67));
    d = f64::mul_add(x, d, f64::from_bits(0xbfce071a9d4287c2));
    d = f64::mul_add(x, d, f64::from_bits(0x3fb24944c9cd3c51));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff0000000000000));
    n / d
}

fn stirling_f32(a: f32) -> f32 {
    let split = f32::from_bits(0x41d6_28f6);
    let large = f32::from_bits(0x420c_28f3);
    let x = if a >= 0.0 {
        a
    } else {
        f32::from_bits(0xffff_ffff)
    };
    let mut w = 1.0 / x;
    w = f32::mul_add(w, stirling_kernel_f32(w), 1.0);
    let mut y = Float::exp(-x);
    let small = x < split;
    let z = if small { x - 0.5 } else { 0.5 * (x - 0.5) };
    let v = Float::exp(z * Float::log(x.abs()));
    y *= v;
    if !small {
        y *= v;
    }
    y *= f32::from_bits(0x4020_6c99) * w;
    if x.is_infinite() {
        y = x;
    }
    if x > large { f32::INFINITY } else { y }
}

fn tgamma_large_negative_f32(a: f32) -> f32 {
    let st = stirling_f32(a);
    let p = a.floor();
    let sgn = if is_flint_f32(p * 0.5) { -1.0 } else { 1.0 };
    let mut z = a - p;
    if z < 0.5 {
        z -= 1.0;
    }
    z = (a * sin_pi(z)).abs();
    (sgn * f32::from_bits(0x4049_0fdb)) / (z * st)
}

fn tgamma_other_f32(a: f32, mask: bool) -> f32 {
    let huge = 36.0f32;
    let mut x = if mask { 2.0 } else { a };
    let inf_result = a == f32::INFINITY;
    if inf_result {
        x = 2.0;
    }
    if x > huge {
        x = 2.0;
    }
    let mut z = 1.0f32;
    while x >= 3.0 {
        x -= 1.0;
        z *= x;
    }
    while x < 0.0 {
        z /= x;
        x += 1.0;
    }
    while x < 2.0 {
        z /= x;
        x += 1.0;
    }
    let r = z * tgamma_kernel_f32(x - 2.0);
    if inf_result { a } else { r }
}

fn tgamma_f32(a: f32) -> f32 {
    let nanv = f32::from_bits(0xffff_ffff);
    let nan_result = (a < 0.0 && is_flint_f32(a)) || a.is_nan();
    let q = a.abs();
    let big = a < -33.0;
    let r = tgamma_large_negative_f32(q);
    let r1 = tgamma_other_f32(a, big);
    let mut r2 = if big { r } else { r1 };
    if a > 36.0 {
        r2 = f32::INFINITY;
    }
    if a == 0.0 {
        f32::INFINITY.with_sign(a)
    } else if nan_result {
        nanv
    } else {
        r2
    }
}

fn stirling_f64(a: f64) -> f64 {
    let split = f64::from_bits(0x4061_e083_ba34_43d4);
    let large = f64::from_bits(0x4065_8000_0000_0000);
    let x = if a >= 0.0 {
        a
    } else {
        f64::from_bits(0xffff_ffff_ffff_ffff)
    };
    let mut w = 1.0 / x;
    w = f64::mul_add(w, stirling_kernel_f64(w), 1.0);
    let mut y = Float::exp(-x);
    let small = x < split;
    let z = if small { x - 0.5 } else { 0.5 * (x - 0.5) };
    let v = Float::exp(z * Float::log(x.abs()));
    y *= v;
    if !small {
        y *= v;
    }
    y *= f64::from_bits(0x4004_0d93_1ff6_2704) * w;
    if x.is_infinite() {
        y = x;
    }
    if x > large { f64::INFINITY } else { y }
}

fn tgamma_large_negative_f64(a: f64) -> f64 {
    let st = stirling_f64(a);
    let p = a.floor();
    let sgn = if is_flint_f64(p * 0.5) { -1.0 } else { 1.0 };
    let mut z = a - p;
    if z < 0.5 {
        z -= 1.0;
    }
    z = (a * sin_pi(z)).abs();
    (sgn * f64::from_bits(0x4009_21fb_5444_2d18)) / (z * st)
}

fn tgamma_other_f64(a: f64, mask: bool) -> f64 {
    let huge = 173.0f64;
    let mut x = if mask { 2.0 } else { a };
    let inf_result = a == f64::INFINITY;
    if inf_result {
        x = 2.0;
    }
    if x > huge {
        x = 2.0;
    }
    let mut z = 1.0f64;
    while x >= 3.0 {
        x -= 1.0;
        z *= x;
    }
    while x < 0.0 {
        z /= x;
        x += 1.0;
    }
    while x < 2.0 {
        z /= x;
        x += 1.0;
    }
    let r = z * tgamma_kernel_f64(x - 2.0);
    if inf_result { a } else { r }
}

fn tgamma_f64(a: f64) -> f64 {
    let nanv = f64::from_bits(0xffff_ffff_ffff_ffff);
    let nan_result = (a < 0.0 && is_flint_f64(a)) || a.is_nan();
    let q = a.abs();
    let big = a < -33.0;
    let r = tgamma_large_negative_f64(q);
    let r1 = tgamma_other_f64(a, big);
    let mut r2 = if big { r } else { r1 };
    if a > 173.0 {
        r2 = f64::INFINITY;
    }
    if a == 0.0 {
        f64::INFINITY.with_sign(a)
    } else if nan_result {
        nanv
    } else {
        r2
    }
}

fn gammaln_b_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0x3a1ebb94);
    h = f32::mul_add(x, h, f32::from_bits(0xbaabeab1));
    h = f32::mul_add(x, h, f32::from_bits(0x3b3ba883));
    h = f32::mul_add(x, h, f32::from_bits(0xbbf164fd));
    h = f32::mul_add(x, h, f32::from_bits(0x3ca89ed8));
    h = f32::mul_add(x, h, f32::from_bits(0xbd89f07e));
    h = f32::mul_add(x, h, f32::from_bits(0x3ea51a64));
    h = f32::mul_add(x, h, f32::from_bits(0x3ed87730));
    h
}

fn gammaln_c_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0x3e0c3c4f);
    h = f32::mul_add(x, h, f32::from_bits(0xbe22d329));
    h = f32::mul_add(x, h, f32::from_bits(0x3e2d4dab));
    h = f32::mul_add(x, h, f32::from_bits(0xbe53c04f));
    h = f32::mul_add(x, h, f32::from_bits(0x3e8a898b));
    h = f32::mul_add(x, h, f32::from_bits(0xbecd27a8));
    h = f32::mul_add(x, h, f32::from_bits(0x3f528d34));
    h = f32::mul_add(x, h, f32::from_bits(0xbf13c468));
    h
}

fn gammaln2_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0x3a31fd69);
    h = f32::mul_add(x, h, f32::from_bits(0xbb358701));
    h = f32::mul_add(x, h, f32::from_bits(0x3daaaa94));
    h
}

fn gammaln1_f64(x: f64) -> f64 {
    let mut n = f64::from_bits(0xc09589018ff36761);
    n = f64::mul_add(x, n, f64::from_bits(0xc0e2f234355bb93e));
    n = f64::mul_add(x, n, f64::from_bits(0xc1143d73f89089e5));
    n = f64::mul_add(x, n, f64::from_bits(0xc131bc82f994db51));
    n = f64::mul_add(x, n, f64::from_bits(0xc13a45890219f20b));
    n = f64::mul_add(x, n, f64::from_bits(0xc12a0c675418055e));
    let mut d = f64::from_bits(0x3ff0000000000000);
    d = f64::mul_add(x, d, f64::from_bits(0xc075fd0d1cf312b2));
    d = f64::mul_add(x, d, f64::from_bits(0xc0d0aa0d7b89d757));
    d = f64::mul_add(x, d, f64::from_bits(0xc10aeb84b9744c9b));
    d = f64::mul_add(x, d, f64::from_bits(0xc131628671950043));
    d = f64::mul_add(x, d, f64::from_bits(0xc1435255892ff34c));
    d = f64::mul_add(x, d, f64::from_bits(0xc13ece4b6a11e14a));
    n / d
}

fn gammaln_a_f64(x: f64) -> f64 {
    let mut h = f64::from_bits(0x3f4a985027336661);
    h = f64::mul_add(x, h, f64::from_bits(0xbf437fbdb580e943));
    h = f64::mul_add(x, h, f64::from_bits(0x3f4a019f20dc5ebb));
    h = f64::mul_add(x, h, f64::from_bits(0xbf66c16c16b0a5a1));
    h = f64::mul_add(x, h, f64::from_bits(0x3fb555555555554b));
    h
}

fn sin_pi<T: Float>(a: T) -> T {
    let two = T::ONE + T::ONE;
    let xi = (a * two).nearbyint();
    let xr = (a - xi * (T::ONE / two)) * T::PI;
    let n = xi.quadrant();
    let tmp = if n >= two { T::ONE } else { T::ZERO };
    let swap = T::mul_add(-two, tmp, n);
    let sign_bit = a.bitofsign().bitwise_xor(if tmp != T::ZERO {
        T::SIGN_MASK
    } else {
        T::ZERO
    });
    let z = xr * xr;
    let se = z.sin_eval(xr);
    let ce = z.cos_eval();
    let z1 = if swap == T::ZERO { se } else { ce };
    z1.bitwise_xor(sign_bit)
}

fn is_flint_f32(x: f32) -> bool {
    !x.is_nan() && !x.is_infinite() && x == x.trunc()
}

fn is_flint_f64(x: f64) -> bool {
    !x.is_nan() && !x.is_infinite() && x == x.trunc()
}

fn lgamma_negative_f32(q: f32, w: f32) -> f32 {
    let p = q.floor();
    let mut z = q - p;
    if z < 0.5 {
        z -= 1.0;
    }
    z = q * sin_pi(z);
    let invpi = f32::from_bits(0x3ea2_f983);
    -(Float::log(invpi * z.abs())) - w
}

fn lgamma_other_f32(x: f32) -> f32 {
    let xlt650 = x < 6.5;
    let mut r0x = x;
    let mut r0z = x;
    let mut r0s = 1.0f32;
    let mut p = f32::from_bits(0xffff_ffff);
    let mut z = 1.0f32;
    let mut tx = if xlt650 { x } else { 0.0 };
    let mut nx = 0.0f32;
    let xge150 = x >= 1.5;
    let mut txgt250 = tx > 2.5;
    while xge150 && txgt250 {
        nx -= 1.0;
        tx = x + nx;
        z *= tx;
        txgt250 = tx > 2.5;
    }
    if xge150 {
        r0x = (x + nx) - 2.0;
        r0z = z;
        r0s = 1.0;
    }

    let xge125 = x >= 1.25;
    if xge125 && !xge150 {
        r0x = x - 1.0;
        r0z = z * x;
        r0s = -1.0;
    }

    let xge075 = x >= 0.75;
    let kernel_c = xge075 && !xge125;
    if kernel_c {
        r0x = x - 1.0;
        r0z = 1.0;
        r0s = -1.0;
        p = gammaln_c_f32(r0x);
    }

    let mut txlt150 = tx < 1.5 && !xge075;
    let orig = txlt150;
    while txlt150 {
        z *= tx;
        nx += 1.0;
        tx = x + nx;
        txlt150 = tx < 1.5 && !xge075;
    }
    if orig {
        r0x = (r0x + nx) - 2.0;
        r0z = z;
        r0s = -1.0;
    }
    if !kernel_c {
        p = gammaln_b_f32(r0x);
    }

    let zz = if xlt650 { r0z.abs() } else { x };
    let m = Float::log(zz);
    let rr1 = f32::mul_add(r0x, p, r0s * m);
    let mut rr2 = f32::mul_add(x - 0.5, m, f32::from_bits(0x3f6b_3f8e) - x);
    rr2 += gammaln2_f32(1.0 / (x * x)) / x;
    if xlt650 { rr1 } else { rr2 }
}

fn lgamma_f32(a: f32) -> f32 {
    let nanv = f32::from_bits(0xffff_ffff);
    let infv = f32::INFINITY;
    let mut inf_result = a <= 0.0 && is_flint_f32(a);
    let x = if inf_result { nanv } else { a };
    let q = x.abs();
    inf_result = x == infv || inf_result;
    let ltza = a < 0.0;
    let r1 = lgamma_other_f32(q);
    let r = if inf_result {
        infv
    } else {
        lgamma_negative_f32(q, r1)
    };
    let r2 = if ltza { r } else { r1 };
    if a == f32::NEG_INFINITY {
        nanv
    } else if inf_result {
        infv
    } else {
        r2
    }
}

fn lgamma_large_negative_f64(q: f64) -> f64 {
    let w = Float::lgamma(q);
    let p = q.floor();
    let mut z = q - p;
    if z < 0.5 {
        z -= 1.0;
    }
    z = (q * sin_pi(z)).abs();
    let logpi = f64::from_bits(0x3ff2_50d0_48e7_a1bd);
    (logpi - Float::log(z)) - w
}

fn lgamma_other_f64(xx: f64) -> f64 {
    let small = xx < 13.0;
    let mut z = 1.0f64;
    let mut p = 0.0f64;
    let mut u = if small { xx } else { 0.0 };
    let mut t1 = u >= 3.0;
    while t1 {
        p -= 1.0;
        u = xx + p;
        z *= u;
        t1 = u >= 3.0;
    }
    let mut t2 = u < 2.0;
    while t2 {
        z /= u;
        p += 1.0;
        u = xx + p;
        t2 = u < 2.0;
    }
    z = z.abs();
    let x = xx + (p - 2.0);
    let r1 = x * gammaln1_f64(x) + Float::log(z);
    let mut r2 = f64::mul_add(
        xx - 0.5,
        Float::log(xx),
        f64::from_bits(0x3fed_67f1_c864_beb5) - xx,
    );
    let pp = 1.0 / (xx * xx);
    r2 += gammaln_a_f64(pp) / xx;
    if small { r1 } else { r2 }
}

fn lgamma_f64(a: f64) -> f64 {
    let nanv = f64::from_bits(0xffff_ffff_ffff_ffff);
    let infv = f64::INFINITY;
    let mut inf_result = a <= 0.0 && is_flint_f64(a);
    let x0 = if inf_result { nanv } else { a };
    let q = x0.abs();
    inf_result = q == infv;
    let big = a < -34.0;
    let r = if big {
        lgamma_large_negative_f64(q)
    } else {
        nanv
    };
    let r1 = lgamma_other_f64(if big { 1.0 } else { a });
    let r2 = if big { r } else { r1 };
    if a == f64::NEG_INFINITY {
        nanv
    } else if inf_result {
        infv
    } else {
        r2
    }
}

fn erf1_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0xba1fc83b);
    h = f32::mul_add(x, h, f32::from_bits(0x3ba4468d));
    h = f32::mul_add(x, h, f32::from_bits(0xbcdb61f4));
    h = f32::mul_add(x, h, f32::from_bits(0x3de70f22));
    h = f32::mul_add(x, h, f32::from_bits(0xbec0937e));
    h = f32::mul_add(x, h, f32::from_bits(0x3f906eba));
    h
}

fn erfc2_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0xc0283611);
    h = f32::mul_add(x, h, f32::from_bits(0x40d67e3b));
    h = f32::mul_add(x, h, f32::from_bits(0xc0cd1a85));
    h = f32::mul_add(x, h, f32::from_bits(0x4050b063));
    h = f32::mul_add(x, h, f32::from_bits(0xbfaea865));
    h = f32::mul_add(x, h, f32::from_bits(0x3e2006f0));
    h = f32::mul_add(x, h, f32::from_bits(0x3e1175c7));
    h = f32::mul_add(x, h, f32::from_bits(0x3ec4ca6e));
    h = f32::mul_add(x, h, f32::from_bits(0x3e243828));
    h = f32::mul_add(x, h, f32::from_bits(0xbf918a62));
    h = f32::mul_add(x, h, f32::from_bits(0x3f0a0e8b));
    h
}

fn erfc3_f32(x: f32) -> f32 {
    let mut h = f32::from_bits(0x41aa8e55);
    h = f32::mul_add(x, h, f32::from_bits(0x401b5680));
    h = f32::mul_add(x, h, f32::from_bits(0xc010d956));
    h = f32::mul_add(x, h, f32::from_bits(0x3f2cff3b));
    h = f32::mul_add(x, h, f32::from_bits(0xc016c985));
    h = f32::mul_add(x, h, f32::from_bits(0xbffc9284));
    h = f32::mul_add(x, h, f32::from_bits(0xbfa11698));
    h = f32::mul_add(x, h, f32::from_bits(0xbe036d7e));
    h = f32::mul_add(x, h, f32::from_bits(0x3f7ffffe));
    (1.0 - x) * h
}

fn erf1_f64(x: f64) -> f64 {
    let mut n = f64::from_bits(0x3f110512d5b20332);
    n = f64::mul_add(x, n, f64::from_bits(0x3f53b7664358865a));
    n = f64::mul_add(x, n, f64::from_bits(0x3fa4a59a4f02579c));
    n = f64::mul_add(x, n, f64::from_bits(0x3fc16500f106c0a5));
    n = f64::mul_add(x, n, f64::from_bits(0x3ff20dd750429b61));
    let mut d = f64::from_bits(0x3f37ea4332348252);
    d = f64::mul_add(x, d, f64::from_bits(0x3f8166f75999dbd1));
    d = f64::mul_add(x, d, f64::from_bits(0x3fb64536ca92ea2f));
    d = f64::mul_add(x, d, f64::from_bits(0x3fdd0a84eb1ca867));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff0000000000000));
    n / d
}

fn erfc2_f64(x: f64) -> f64 {
    let mut n = f64::from_bits(0x0000000000000000);
    n = f64::mul_add(x, n, f64::from_bits(0x3f7cf4cfe0aacbb4));
    n = f64::mul_add(x, n, f64::from_bits(0x3fb2488a6b5cb5e5));
    n = f64::mul_add(x, n, f64::from_bits(0x3fd53dd7a67c7e9f));
    n = f64::mul_add(x, n, f64::from_bits(0x3fec1986509e687b));
    n = f64::mul_add(x, n, f64::from_bits(0x3ff54dfe9b258a60));
    n = f64::mul_add(x, n, f64::from_bits(0x3feffffffbbb552b));
    let mut d = f64::from_bits(0x3f89a996639b0d00);
    d = f64::mul_add(x, d, f64::from_bits(0x3fc033c113a7deee));
    d = f64::mul_add(x, d, f64::from_bits(0x3fe307622fcff772));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff9e677c2777c3c));
    d = f64::mul_add(x, d, f64::from_bits(0x40053b1052dca8bd));
    d = f64::mul_add(x, d, f64::from_bits(0x4003adeae79b9708));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff0000000000000));
    n / d
}

fn erfc3_f64(x: f64) -> f64 {
    let mut n = f64::from_bits(0x0000000000000000);
    n = f64::mul_add(x, n, f64::from_bits(0x3f971d0907ea7a92));
    n = f64::mul_add(x, n, f64::from_bits(0x3fc42210f88b9d43));
    n = f64::mul_add(x, n, f64::from_bits(0x3fe29be1cff90d94));
    n = f64::mul_add(x, n, f64::from_bits(0x3ff44744306832ae));
    n = f64::mul_add(x, n, f64::from_bits(0x3ff9fa202deb88e5));
    n = f64::mul_add(x, n, f64::from_bits(0x3fefff5a9e697ae2));
    let mut d = f64::from_bits(0x3fa47bd61bbb3843);
    d = f64::mul_add(x, d, f64::from_bits(0x3fd1d7ab774bb837));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff0cfd4cb6cde9f));
    d = f64::mul_add(x, d, f64::from_bits(0x400315ffdfd5ce91));
    d = f64::mul_add(x, d, f64::from_bits(0x400afd487397568f));
    d = f64::mul_add(x, d, f64::from_bits(0x400602f24bf3fdb6));
    d = f64::mul_add(x, d, f64::from_bits(0x3ff0000000000000));
    n / d
}

#[path = "simd_generic.rs"]
mod generic;

#[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
mod simd_amd64;

/// 定长批次: 元素类型 `T`, lane 数 `N`(2 的幂, 上限 64)。
pub type Batch<T, const N: usize> = [T; N];

/// 元素级标量: 浮点与整数共用的算术契约。
pub trait Scalar: Copy + PartialOrd {
    /// 加法单位元。
    const ZERO: Self;
    /// 乘法单位元。
    const ONE: Self;
    /// 加法 (整数按二进制补码回绕)。
    fn add(self, other: Self) -> Self;
    /// 减法 (整数按二进制补码回绕)。
    fn sub(self, other: Self) -> Self;
    /// 乘法 (整数按二进制补码回绕)。
    fn mul(self, other: Self) -> Self;
    /// 除法 (整数向零截断)。
    fn div(self, other: Self) -> Self;
    /// 取负 (无符号按补码回绕)。
    fn negate(self) -> Self;
    /// 绝对值 (有符号最小值保持原值)。
    fn abs(self) -> Self;
    /// 归约求和: f32 按 xsimd AVX 的「先并半、4 lane 相邻两两」, 其余按对半树。
    fn reduce_add<const N: usize>(a: [Self; N]) -> Self;
    /// 饱和加法 (浮点退化为普通加法)。
    fn saturating_add(self, other: Self) -> Self;
    /// 饱和减法 (浮点退化为普通减法)。
    fn saturating_sub(self, other: Self) -> Self;
    /// 向下取整的平均值。
    fn avg(self, other: Self) -> Self;
    /// 四舍五入的平均值。
    fn avgr(self, other: Self) -> Self;

    /// 批级加法; 默认走通用实现, 原生核按目标特性覆盖。
    fn add_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::add(a, b)
    }

    /// 批级减法。
    fn sub_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::sub(a, b)
    }

    /// 批级乘法。
    fn mul_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::mul(a, b)
    }

    /// 批级除法。
    fn div_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::div(a, b)
    }

    /// 是否为偶数 (浮点按有限整数判断)。
    fn is_even(self) -> bool;

    /// 批级洗牌, 索引按 lane 数取模。
    fn swizzle_batch<const N: usize>(a: [Self; N], indices: [u32; N]) -> [Self; N] {
        core::array::from_fn(|i| a[(indices[i] as usize) & (N - 1)])
    }

    /// 批级相等比较; NaN 与任何值比较为假。
    fn eq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::eq(a, b)
    }

    /// 批级不等; NaN 与任何值比较为真。
    fn neq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::neq(a, b)
    }

    /// 批级小于。
    fn lt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::lt(a, b)
    }

    /// 批级小于等于。
    fn le_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::le(a, b)
    }

    /// 批级大于。
    fn gt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::gt(a, b)
    }

    /// 批级大于等于。
    fn ge_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        generic::ge(a, b)
    }

    /// 批级按掩码选择: 真取 `a`, 假取 `b`。
    fn select_batch<const N: usize>(cond: [bool; N], a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::select(cond, a, b)
    }
}

/// 整数批次的位运算契约。
pub trait Int: Scalar {
    /// 位宽。
    const BITS: u32;
    /// 同宽浮点类型。
    type F: Float;

    /// 批级整数转浮点。
    fn to_float_batch<const N: usize>(a: [Self; N]) -> [Self::F; N];

    /// 左移 (按位模式移位)。
    fn shl(self, n: u32) -> Self;
    /// 右移: 有符号做算术右移, 无符号做逻辑右移。
    fn shr(self, n: u32) -> Self;
    /// 逐 lane 循环左移。
    fn rotl(self, n: u32) -> Self;
    /// 逐 lane 循环右移。
    fn rotr(self, n: u32) -> Self;
    /// 置位数。
    fn popcount(self) -> Self;
    /// 向零截断的取余。
    fn rem(self, other: Self) -> Self;
    /// 写本机序字节。
    fn write_ne_bytes(self, out: &mut [u8]);
    /// 读本机序字节。
    fn read_ne_bytes(src: &[u8]) -> Self;
    /// 全宽的乘积取高半。
    fn mul_hi(self, other: Self) -> Self;
    /// 全宽的乘积取低半。
    fn mul_lo(self, other: Self) -> Self;
}

macro_rules! impl_int {
    ($($ty:ty => $wide:ty, $fty:ty),* $(,)?) => {
        $(
            impl Int for $ty {
                const BITS: u32 = <$ty>::BITS;
                type F = $fty;

                fn to_float_batch<const N: usize>(a: [Self; N]) -> [$fty; N] {
                    core::array::from_fn(|i| a[i] as $fty)
                }

                fn shl(self, n: u32) -> Self {
                    self.wrapping_shl(n)
                }

                fn shr(self, n: u32) -> Self {
                    self.wrapping_shr(n)
                }

                fn rotl(self, n: u32) -> Self {
                    self.rotate_left(n)
                }

                fn rotr(self, n: u32) -> Self {
                    self.rotate_right(n)
                }

                fn popcount(self) -> Self {
                    self.count_ones() as $ty
                }

                fn mul_hi(self, other: Self) -> Self {
                    ((self as $wide * other as $wide) >> <$ty>::BITS) as $ty
                }

                fn mul_lo(self, other: Self) -> Self {
                    self.wrapping_mul(other)
                }

                fn rem(self, other: Self) -> Self {
                    self % other
                }

                fn write_ne_bytes(self, out: &mut [u8]) {
                    out.copy_from_slice(&self.to_ne_bytes());
                }

                fn read_ne_bytes(src: &[u8]) -> Self {
                    Self::from_ne_bytes(src.try_into().unwrap())
                }
            }
        )*
    };
}

impl_int!(
    i8 => i16, f32,
    i16 => i32, f32,
    i32 => i64, f32,
    i64 => i128, f64,
    u8 => u16, f32,
    u16 => u32, f32,
    u32 => u64, f32,
    u64 => u128, f64,
);

pub trait Float:
    Scalar
    + Add<Output = Self>
    + Sub<Output = Self>
    + Mul<Output = Self>
    + Div<Output = Self>
    + Neg<Output = Self>
{
    /// π/4。
    const PIO4: Self;
    /// π/2。
    const PIO2: Self;
    /// π/2 的高位片段。
    const PIO2_1: Self;
    /// π/2 减去高位后的第一段。
    const PIO2_1T: Self;
    /// π/2 的第二段。
    const PIO2_2: Self;
    /// π/2 的第二段余项。
    const PIO2_2T: Self;
    /// π/2 的第三段。
    const PIO2_3: Self;
    /// π/2 的第三段余项。
    const PIO2_3T: Self;
    /// 20π, 中等参数归约的上界。
    const TWENTY_PI: Self;
    /// 2/π。
    const TWO_OVER_PI: Self;
    /// 中等参数归约的另一上界。
    const MEDIUM_PI: Self;
    /// 符号位本身 (`-0.0`)。
    const SIGN_MASK: Self;
    /// π。
    const PI: Self;
    /// ln 2。
    const LN2: Self;
    /// 1/sqrt(eps) 一类的大参数分界。
    const ONE_OSQRT: Self;
    /// 2^23 (f32) / 2^52 (f64), 反双曲余弦的大参数分界。
    const ONE_OTWO: Self;
    /// `exp` 的溢出上界。
    const MAX_LOG: Self;

    /// 全部位的 NaN, `pow` 的非法组合用它。
    const NAN_ALL_BITS: Self;

    /// 正无穷。
    const INFINITY: Self;

    /// `self * b + c`, 单次舍入。
    fn mul_add(self, b: Self, c: Self) -> Self;

    /// 逐元素平方根 (IEEE 精确舍入)。
    fn sqrt(self) -> Self;

    /// 批级 FMA; 默认走通用实现, 原生核按目标特性覆盖。
    fn fma_batch<const N: usize>(a: [Self; N], b: [Self; N], c: [Self; N]) -> [Self; N] {
        generic::fma(a, b, c)
    }

    /// 批级平方根。
    fn sqrt_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        generic::sqrt(a)
    }

    /// 批级绝对值。
    fn abs_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        generic::abs(a)
    }

    /// 批级浮点转整数。
    fn to_int_batch<const N: usize>(a: [Self; N]) -> [Self::Exp; N];

    /// 批级平方根倒数近似 (无原生指令时退回精确值)。
    fn rsqrt_approx_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        generic::rsqrt(a)
    }

    /// 批级倒数近似 (无原生指令时退回精确值)。
    fn reciprocal_approx_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        generic::reciprocal(a)
    }

    /// 批级较小值 (NaN 或相等时取第一个参数)。
    fn min_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::min(a, b)
    }

    /// 批级较大值 (NaN 或相等时取第一个参数)。
    fn max_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        generic::max(a, b)
    }

    /// 向负无穷取整 (保留 `-0.0` 的符号)。
    fn floor(self) -> Self;

    /// 向正无穷取整。
    fn ceil(self) -> Self;

    /// 向零取整。
    fn trunc(self) -> Self;

    /// 四舍五入, 半值远离零。
    fn round(self) -> Self;

    /// 按最近偶数取整 (与 `rint` 同义)。
    fn nearbyint(self) -> Self;

    /// 自然指数 `e^self`。
    fn exp(self) -> Self;

    /// 2 的幂 `2^self`。
    fn exp2(self) -> Self;

    /// 自然对数。
    fn log(self) -> Self;

    /// 以 2 为底的对数。
    fn log2(self) -> Self;

    /// 以 10 为底的对数。
    fn log10(self) -> Self;

    /// `10^self`。
    fn exp10(self) -> Self;

    /// `e^self - 1`, 小值不丢精度。
    fn expm1(self) -> Self;

    /// `ln(1 + self)`, 小量不丢精度。
    fn log1p(self) -> Self;

    /// 二进制指数的载体类型: f32 用 `i32`, f64 用 `i64`。
    type Exp: Copy;

    /// 拆成 `(尾数, 指数)`, 满足 `x = frac * 2^exp`, `|frac| ∈ [0.5, 1)`; 0 的指数与尾数都是 0。
    fn frexp(self) -> (Self, Self::Exp);

    /// 乘上 `2^e`。
    fn ldexp(self, e: Self::Exp) -> Self;

    /// 立方根。
    fn cbrt(self) -> Self;

    /// `self^exponent`, 规则同 xsimd 的 common `pow`。
    fn pow(self, exponent: Self) -> Self;

    /// 象限号: f32 走 `to_int(x) & 3`, f64 走小数部分。
    fn quadrant(self) -> Self;

    /// 正弦多项式, `self = x²`。
    fn sin_eval(self, x: Self) -> Self;

    /// 余弦多项式, `self = x²`。
    fn cos_eval(self) -> Self;

    /// 正切 / 余切共用多项式 (以 `self` 为自变量)。
    fn tancot_eval(self) -> Self;

    /// 反正弦。
    fn asin(self) -> Self;

    /// `atan` 的内核: `self = |x|`, `recx = 1 / |x|`。
    fn kernel_atan(self, recx: Self) -> Self;

    /// `sinh` 的小参数多项式 (`|x| < 1`)。
    fn sinh_kernel(self) -> Self;

    /// `tanh` 的小参数多项式 (`|x| < 5/8`)。
    fn tanh_kernel(self) -> Self;

    /// 反双曲正弦 (整批, f32 带 any/all 分支)。
    fn asinh_batch<const N: usize>(a: [Self; N]) -> [Self; N];

    /// 反双曲余弦 (整批)。
    fn acosh_batch<const N: usize>(a: [Self; N]) -> [Self; N];

    /// 反双曲正切 (整批)。
    fn atanh_batch<const N: usize>(a: [Self; N]) -> [Self; N];

    /// 误差函数。
    fn erf(self) -> Self;

    /// 互补误差函数。
    fn erfc(self) -> Self;

    /// 伽马函数的对数。
    fn lgamma(self) -> Self;

    /// 伽马函数。
    fn tgamma(self) -> Self;

    /// 双曲余弦。
    fn cosh(self) -> Self
    where
        Self: Sized,
    {
        let half = Self::ONE / (Self::ONE + Self::ONE);
        let x = self.abs();
        let test1 = x > Self::MAX_LOG - Self::LN2;
        let fac = if test1 { half } else { Self::ONE };
        let tmp = Float::exp(x * fac);
        let tmp1 = tmp * half;
        if test1 {
            tmp1 * tmp
        } else {
            Self::mul_add(tmp, half, (Self::ONE / tmp) * half)
        }
    }

    /// 反余弦。
    fn acos(self) -> Self
    where
        Self: Sized,
    {
        let half = Self::ONE / (Self::ONE + Self::ONE);
        let x = self.abs();
        let larger = x > half;
        let x2 = if larger {
            Self::mul_add(-half, x, half).sqrt()
        } else {
            self
        };
        let mut v = Self::asin(x2);
        if larger {
            v = v + v;
        }
        if self < -half {
            v = Self::PI - v;
        }
        if larger { v } else { Self::PIO2 - v }
    }

    /// 反正切。
    fn atan(self) -> Self
    where
        Self: Sized,
    {
        let x = self.abs();
        x.kernel_atan(Self::ONE / x).bitwise_xor(self.bitofsign())
    }

    /// 两参数反正切 `atan2(self, x)`。
    fn atan2(self, x: Self) -> Self
    where
        Self: Sized,
    {
        let q = if self == Self::ZERO {
            Self::ZERO
        } else {
            (self / x).abs()
        };
        let z = q.kernel_atan(Self::ONE / q);
        let base = if x.sign_nonzero() > Self::ZERO {
            z
        } else {
            Self::PI - z
        };
        base * self.sign_nonzero()
    }

    /// 升到 f64 (大参数归约用)。
    fn to_f64(self) -> f64;

    /// 从 f64 降回本类型。
    fn from_f64(v: f64) -> Self;

    /// 是否为 NaN。
    fn is_nan(self) -> bool;

    /// 是否为有限值 (非 NaN、非 ±inf)。
    fn is_finite(self) -> bool;

    /// 朝 `to` 方向的下一个可表示值; 相等或 `self` 为 ±inf 时返回 `self`。
    fn next_toward(self, to: Self) -> Self;

    /// 按位与。
    fn bitwise_and(self, other: Self) -> Self;

    /// 按位或。
    fn bitwise_or(self, other: Self) -> Self;

    /// 按位异或。
    fn bitwise_xor(self, other: Self) -> Self;

    /// 按位取反。
    fn bitwise_not(self) -> Self;

    /// `self & !other`。
    fn bitwise_andnot(self, other: Self) -> Self;

    /// 符号位本身: 正数得 `+0.0`, 负数得 `-0.0`。
    fn bitofsign(self) -> Self;

    /// 符号: 正数得 `1.0`, 负数得 `-1.0`, `±0.0` 得 `0.0`, NaN 得全 1 位的 NaN。
    fn sign_of(self) -> Self;

    /// 非零符号: 正数与 `+0.0` 得 `1.0`, 负数与 `-0.0` 得 `-1.0`, NaN 得全 1 位的 NaN。
    fn sign_nonzero(self) -> Self;

    /// 把 `self` 的绝对值配上 `sign` 的符号位。
    fn with_sign(self, sign: Self) -> Self;
}

macro_rules! impl_scalar_signed {
    ($($ty:ty => $uty:ty),* $(,)?) => {
        $(
            impl Scalar for $ty {
                const ZERO: Self = 0;
                const ONE: Self = 1;

                fn add(self, other: Self) -> Self {
                    self.wrapping_add(other)
                }

                fn sub(self, other: Self) -> Self {
                    self.wrapping_sub(other)
                }

                fn mul(self, other: Self) -> Self {
                    self.wrapping_mul(other)
                }

                fn div(self, other: Self) -> Self {
                    self / other
                }

                fn negate(self) -> Self {
                    self.wrapping_neg()
                }

                fn abs(self) -> Self {
                    self.wrapping_abs()
                }

                fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
                    generic::reduce_tree_add(a)
                }

                fn saturating_add(self, other: Self) -> Self {
                    <$ty>::saturating_add(self, other)
                }

                fn saturating_sub(self, other: Self) -> Self {
                    <$ty>::saturating_sub(self, other)
                }

                fn avg(self, other: Self) -> Self {
                    let t = (self & other).wrapping_add((self ^ other) >> 1);
                    let sgn = ((t as $uty) >> (<$ty>::BITS - 1)) as $ty;
                    t.wrapping_add(sgn & (self ^ other))
                }

                fn avgr(self, other: Self) -> Self {
                    self.avg(other).wrapping_add((self ^ other) & 1)
                }

                fn is_even(self) -> bool {
                    self & 1 == 0
                }
            }
        )*
    };
}

macro_rules! impl_scalar_unsigned {
    ($($ty:ty),* $(,)?) => {
        $(
            impl Scalar for $ty {
                const ZERO: Self = 0;
                const ONE: Self = 1;

                fn add(self, other: Self) -> Self {
                    self.wrapping_add(other)
                }

                fn sub(self, other: Self) -> Self {
                    self.wrapping_sub(other)
                }

                fn mul(self, other: Self) -> Self {
                    self.wrapping_mul(other)
                }

                fn div(self, other: Self) -> Self {
                    self / other
                }

                fn negate(self) -> Self {
                    self.wrapping_neg()
                }

                fn abs(self) -> Self {
                    self
                }

                fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
                    generic::reduce_tree_add(a)
                }

                fn saturating_add(self, other: Self) -> Self {
                    <$ty>::saturating_add(self, other)
                }

                fn saturating_sub(self, other: Self) -> Self {
                    <$ty>::saturating_sub(self, other)
                }

                fn avg(self, other: Self) -> Self {
                    (self & other).wrapping_add((self ^ other) >> 1)
                }

                fn avgr(self, other: Self) -> Self {
                    self.avg(other).wrapping_add((self ^ other) & 1)
                }

                fn is_even(self) -> bool {
                    self & 1 == 0
                }
            }
        )*
    };
}

impl_scalar_signed!(i8 => u8, i16 => u16, i32 => u32, i64 => u64);
impl_scalar_unsigned!(u8, u16, u32, u64);

impl Scalar for f32 {
    const ZERO: Self = 0.0;
    const ONE: Self = 1.0;

    fn eq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<0>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::eq(a, b)
    }

    fn neq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<4>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::neq(a, b)
    }

    fn lt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<1>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::lt(a, b)
    }

    fn le_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<2>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::le(a, b)
    }

    fn gt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<14>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::gt(a, b)
    }

    fn ge_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f32::<13>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::ge(a, b)
    }

    fn select_batch<const N: usize>(cond: [bool; N], a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe {
                simd_amd64::select_f32(cond.as_ptr(), a.as_ptr(), b.as_ptr(), out.as_mut_ptr())
            };
            return out;
        }
        generic::select(cond, a, b)
    }

    fn add_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::add_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::add(a, b)
    }

    fn sub_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::sub_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::sub(a, b)
    }

    fn mul_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::mul_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::mul(a, b)
    }

    fn div_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::div_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::div(a, b)
    }

    fn add(self, other: Self) -> Self {
        self + other
    }

    fn sub(self, other: Self) -> Self {
        self - other
    }

    fn mul(self, other: Self) -> Self {
        self * other
    }

    fn div(self, other: Self) -> Self {
        self / other
    }

    fn negate(self) -> Self {
        -self
    }

    fn abs(self) -> Self {
        f32::abs(self)
    }

    fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            return unsafe { simd_amd64::reduce_add_f32(a.as_ptr()) };
        }
        generic::reduce_add_f32(a)
    }

    fn swizzle_batch<const N: usize>(a: [Self; N], indices: [u32; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::swizzle_f32(a.as_ptr(), indices.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        core::array::from_fn(|i| a[(indices[i] as usize) & (N - 1)])
    }

    fn saturating_add(self, other: Self) -> Self {
        self + other
    }

    fn saturating_sub(self, other: Self) -> Self {
        self - other
    }

    fn avg(self, other: Self) -> Self {
        (self + other) / (Self::ONE + Self::ONE)
    }

    fn avgr(self, other: Self) -> Self {
        self.avg(other)
    }

    fn is_even(self) -> bool {
        let half = self * 0.5;
        !half.is_nan() && !half.is_infinite() && half == half.trunc()
    }
}

impl Float for f32 {
    fn to_int_batch<const N: usize>(a: [Self; N]) -> [i32; N] {
        core::array::from_fn(|i| a[i].cast_to())
    }

    fn rsqrt_approx_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::rsqrt_approx_f32(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::rsqrt(a)
    }

    fn reciprocal_approx_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::rcp_approx_f32(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::reciprocal(a)
    }

    fn fma_batch<const N: usize>(a: [Self; N], b: [Self; N], c: [Self; N]) -> [Self; N] {
        #[cfg(all(
            target_arch = "x86_64",
            target_feature = "avx2",
            target_feature = "fma"
        ))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::fma_f32(a.as_ptr(), b.as_ptr(), c.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::fma(a, b, c)
    }

    fn sqrt_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::sqrt_f32(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::sqrt(a)
    }

    fn min_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::min_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::min(a, b)
    }

    fn max_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::max_f32(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::max(a, b)
    }

    fn abs_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 8 {
            let mut out = [0.0f32; N];
            unsafe { simd_amd64::abs_f32(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::abs(a)
    }

    const NAN_ALL_BITS: Self = f32::from_bits(0xffff_ffff);
    const INFINITY: Self = f32::INFINITY;
    const PIO4: Self = f32::from_bits(0x3f49_0fdb);
    const PIO2: Self = f32::from_bits(0x3fc9_0fdb);
    const PIO2_1: Self = f32::from_bits(0x3fc9_0f80);
    const PIO2_1T: Self = f32::from_bits(0x3735_4443);
    const PIO2_2: Self = f32::from_bits(0x3735_4400);
    const PIO2_2T: Self = f32::from_bits(0x2e85_a308);
    const PIO2_3: Self = f32::from_bits(0x2e85_a300);
    const PIO2_3T: Self = f32::from_bits(0x248d_3132);
    const TWENTY_PI: Self = f32::from_bits(0x427b_53d1);
    const TWO_OVER_PI: Self = f32::from_bits(0x3f22_f983);
    const MEDIUM_PI: Self = f32::from_bits(0x4349_0fdb);
    const SIGN_MASK: Self = f32::from_bits(0x8000_0000);
    const PI: Self = f32::from_bits(0x4049_0fdb);
    const LN2: Self = f32::from_bits(0x3f31_7218);
    const ONE_OSQRT: Self = f32::from_bits(0x4535_04f3);
    const ONE_OTWO: Self = f32::from_bits(0x4a80_0000);
    const MAX_LOG: Self = f32::from_bits(0x42b0_c0a5);

    fn mul_add(self, b: Self, c: Self) -> Self {
        f32::mul_add(self, b, c)
    }

    fn sqrt(self) -> Self {
        f32::sqrt(self)
    }

    fn floor(self) -> Self {
        f32::floor(self)
    }

    fn ceil(self) -> Self {
        f32::ceil(self)
    }

    fn trunc(self) -> Self {
        f32::trunc(self)
    }

    fn round(self) -> Self {
        f32::round(self)
    }

    fn nearbyint(self) -> Self {
        f32::round_ties_even(self)
    }

    fn exp(self) -> Self {
        let k = (self * core::f32::consts::LOG2_E).round_ties_even();
        let x0 = f32::mul_add(-k, f32::from_bits(0x3f31_8000), self);
        let x = f32::mul_add(-k, f32::from_bits(0xb95e_8083), x0);
        let mut h = f32::from_bits(0x3ab7_78cf);
        h = f32::mul_add(x, h, f32::from_bits(0x3c09_8d8b));
        h = f32::mul_add(x, h, f32::from_bits(0x3d2a_a957));
        h = f32::mul_add(x, h, f32::from_bits(0x3e2a_a9a5));
        h = f32::mul_add(x, h, f32::from_bits(0x3f00_0000));
        let r = f32::mul_add(h, x * x, x) + 1.0;
        let exp_min_log = -88.376_262_664_794_9_f64 as f32;
        let exp_max_log = 88.376_262_664_794_9_f64 as f32;
        if self <= exp_min_log {
            return 0.0;
        }
        let scaled = r * f32::from_bits((k as i32 as u32).wrapping_add(127) << 23);
        if self >= exp_max_log {
            f32::INFINITY
        } else {
            scaled
        }
    }

    fn exp2(self) -> Self {
        let k = f32::round_ties_even(self);
        let x = self - k;
        let mut h = f32::from_bits(0x3922_c8c4);
        h = f32::mul_add(x, h, f32::from_bits(0x3ab0_1218));
        h = f32::mul_add(x, h, f32::from_bits(0x3c1d_9422));
        h = f32::mul_add(x, h, f32::from_bits(0x3d63_56eb));
        h = f32::mul_add(x, h, f32::from_bits(0x3e75_fdf1));
        let r = f32::mul_add(h, x * x, x * f32::from_bits(0x3f31_7218)) + 1.0;
        if self <= -127.0 {
            return 0.0;
        }
        let scaled = r * f32::from_bits((k as i32 as u32).wrapping_add(127) << 23);
        if self >= 127.0 { f32::INFINITY } else { scaled }
    }

    fn log(self) -> Self {
        const SMALLEST: f32 = f32::from_bits(0x0080_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i32 = if denorm { -23 } else { 0 };
        let mut x = if denorm { self * 8_388_608.0 } else { self };
        let mut ix: u32 = x
            .to_bits()
            .wrapping_add(0x3f80_0000u32.wrapping_sub(0x3f35_04f3));
        let esh = (ix >> 23) as i32;
        k = k.wrapping_add(esh.wrapping_sub(0x7f));
        ix = (ix & 0x007f_ffff).wrapping_add(0x3f35_04f3);
        x = f32::from_bits(ix);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f32::mul_add(w, f32::from_bits(0x3e78_9e26), f32::from_bits(0x3ecc_ce13));
        let t2 = z * f32::mul_add(w, f32::from_bits(0x3e91_e9ee), f32::from_bits(0x3f2a_aaaa));
        let r = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let dk = k as f32;
        let inner = f32::mul_add(s, hfsq + r, dk * f32::from_bits(0xb95e_8083));
        let rr = f32::mul_add(dk, f32::from_bits(0x3f31_8000), (inner - hfsq) + f);
        let zz = if self != 0.0 {
            if self == f32::INFINITY {
                f32::INFINITY
            } else {
                rr
            }
        } else {
            f32::NEG_INFINITY
        };
        if self < 0.0 || f32::is_nan(self) {
            f32::from_bits(0xffff_ffff)
        } else {
            zz
        }
    }

    fn log2(self) -> Self {
        const SMALLEST: f32 = f32::from_bits(0x0080_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i32 = if denorm { -25 } else { 0 };
        let mut x = if denorm { self * 33_554_432.0 } else { self };
        let mut ix: u32 = x
            .to_bits()
            .wrapping_add(0x3f80_0000u32.wrapping_sub(0x3f35_04f3));
        let esh = (ix >> 23) as i32;
        k = k.wrapping_add(esh.wrapping_sub(0x7f));
        ix = (ix & 0x007f_ffff).wrapping_add(0x3f35_04f3);
        x = f32::from_bits(ix);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f32::mul_add(w, f32::from_bits(0x3e78_9e26), f32::from_bits(0x3ecc_ce13));
        let t2 = z * f32::mul_add(w, f32::from_bits(0x3e91_e9ee), f32::from_bits(0x3f2a_aaaa));
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let dk = k as f32;
        let arg = f32::mul_add(s, hfsq + rr, -hfsq) + f;
        let r = f32::mul_add(arg, core::f32::consts::LOG2_E, dk);
        let zz = if self != 0.0 {
            if self == f32::INFINITY {
                f32::INFINITY
            } else {
                r
            }
        } else {
            f32::NEG_INFINITY
        };
        if self < 0.0 || f32::is_nan(self) {
            f32::from_bits(0xffff_ffff)
        } else {
            zz
        }
    }

    fn log10(self) -> Self {
        const SMALLEST: f32 = f32::from_bits(0x0080_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i32 = if denorm { -25 } else { 0 };
        let mut x = if denorm { self * 33_554_432.0 } else { self };
        let mut ix: u32 = x
            .to_bits()
            .wrapping_add(0x3f80_0000u32.wrapping_sub(0x3f35_04f3));
        let esh = (ix >> 23) as i32;
        k = k.wrapping_add(esh.wrapping_sub(0x7f));
        ix = (ix & 0x007f_ffff).wrapping_add(0x3f35_04f3);
        x = f32::from_bits(ix);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f32::mul_add(w, f32::from_bits(0x3e78_9e26), f32::from_bits(0x3ecc_ce13));
        let t2 = z * f32::mul_add(w, f32::from_bits(0x3e91_e9ee), f32::from_bits(0x3f2a_aaaa));
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let hibits = f32::from_bits((f - hfsq).to_bits() & 0xffff_f000);
        let lobits = f32::mul_add(s, hfsq + rr, (f - hibits) - hfsq);
        let dk = k as f32;
        let ivln10hi = f32::from_bits(0x3ede_6000);
        let ivln10lo = f32::from_bits(0xb804_ead9);
        let log10_2hi = f32::from_bits(0x3e9a_2080);
        let log10_2lo = f32::from_bits(0x3554_27db);
        let r = f32::mul_add(
            dk,
            log10_2hi,
            f32::mul_add(
                hibits,
                ivln10hi,
                f32::mul_add(
                    lobits,
                    ivln10hi,
                    f32::mul_add(lobits + hibits, ivln10lo, dk * log10_2lo),
                ),
            ),
        );
        let zz = if self != 0.0 {
            if self == f32::INFINITY {
                f32::INFINITY
            } else {
                r
            }
        } else {
            f32::NEG_INFINITY
        };
        if self < 0.0 || f32::is_nan(self) {
            f32::from_bits(0xffff_ffff)
        } else {
            zz
        }
    }

    fn exp10(self) -> Self {
        let k = (self * core::f32::consts::LOG2_10).round_ties_even();
        let x0 = f32::mul_add(-k, f32::from_bits(0x3e9a_0000), self);
        let x = x0 - k * f32::from_bits(0x3982_6a14);
        let mut h = f32::from_bits(0x3e54_dff1);
        h = f32::mul_add(x, h, f32::from_bits(0x3f0a_acef));
        h = f32::mul_add(x, h, f32::from_bits(0x3f95_eb4c));
        h = f32::mul_add(x, h, f32::from_bits(0x4002_37da));
        h = f32::mul_add(x, h, f32::from_bits(0x4029_a926));
        h = f32::mul_add(x, h, f32::from_bits(0x4013_5d8e));
        let r = 1.0 + h * x;
        if self <= f32::from_bits(0xc217_9999) {
            return 0.0;
        }
        let scaled = r * f32::from_bits((k as i32 as u32).wrapping_add(127) << 23);
        if self >= f32::from_bits(0x4218_ec59) {
            f32::INFINITY
        } else {
            scaled
        }
    }

    fn expm1(self) -> Self {
        let k = (self * core::f32::consts::LOG2_E).round_ties_even();
        let x0 = f32::mul_add(-k, f32::from_bits(0x3f31_8000), self);
        let x = f32::mul_add(-k, f32::from_bits(0xb95e_8083), x0);
        let hx = x * 0.5;
        let hxs = x * hx;
        let mut r = f32::from_bits(0x3acf_6db4);
        r = f32::mul_add(hxs, r, f32::from_bits(0xbd08_887f));
        r = f32::mul_add(hxs, r, 1.0);
        let t = f32::mul_add(-r, hx, 3.0);
        let e = hxs * ((r - t) / (6.0 - x * t));
        let e = f32::mul_add(x, e, -hxs);
        let ik = k as i32 as u32;
        let two2mk = f32::from_bits(127u32.wrapping_sub(ik) << 23);
        let y = (1.0 - two2mk) - (e - x);
        let scaled = y * f32::from_bits((k as i32 as u32).wrapping_add(127) << 23);
        if self < f32::from_bits(0xc17f_1402) {
            return -1.0;
        }
        if self > 88.376_262_664_794_9_f64 as f32 {
            f32::INFINITY
        } else {
            scaled
        }
    }

    fn log1p(self) -> Self {
        let uf = self + 1.0;
        let isnez = uf != 0.0;
        let mut iu: u32 = uf
            .to_bits()
            .wrapping_add(0x3f80_0000u32.wrapping_sub(0x3f35_04f3));
        let kk = ((iu >> 23) as i32).wrapping_sub(0x7f);
        iu = (iu & 0x007f_ffff).wrapping_add(0x3f35_04f3);
        let f = f32::from_bits(iu) - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f32::mul_add(w, f32::from_bits(0x3e78_9e26), f32::from_bits(0x3ecc_ce13));
        let t2 = z * f32::mul_add(w, f32::from_bits(0x3e91_e9ee), f32::from_bits(0x3f2a_aaaa));
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let dk = kk as f32;
        let corr = if kk >= 2 {
            (1.0 - (uf - self)) / uf
        } else {
            (self - (uf - 1.0)) / uf
        };
        let inner = f32::mul_add(s, hfsq + rr, dk * f32::from_bits(0xb95e_8083) + corr);
        let r = f32::mul_add(dk, f32::from_bits(0x3f31_8000), (inner - hfsq) + f);
        let zz = if isnez {
            if self == f32::INFINITY {
                f32::INFINITY
            } else {
                r
            }
        } else {
            f32::NEG_INFINITY
        };
        if uf < 0.0 || f32::is_nan(uf) {
            f32::from_bits(0xffff_ffff)
        } else {
            zz
        }
    }

    type Exp = i32;

    fn frexp(self) -> (Self, Self::Exp) {
        let bits = self.to_bits();
        let e = ((bits & 0x7f80_0000) >> 23).wrapping_sub(126) as i32;
        let frac = f32::from_bits((bits & !0x7f80_0000) | 0x3f00_0000);
        if self != 0.0 { (frac, e) } else { (0.0, 0) }
    }

    fn ldexp(self, e: Self::Exp) -> Self {
        self * f32::from_bits((e as u32).wrapping_add(127) << 23)
    }

    fn cbrt(self) -> Self {
        const SMALLEST: f32 = f32::from_bits(0x0080_0000);
        let z0 = self.abs();
        let denormal = z0 < SMALLEST;
        let z = if denormal { z0 * 8_388_608.0 } else { z0 };
        let f = if denormal {
            f32::from_bits(0x3ba1_4518)
        } else {
            1.0
        };
        let (frac, exp) = z.frexp();
        let mut h = f32::from_bits(0xbe09_e49a);
        h = f32::mul_add(frac, h, f32::from_bits(0x3f0b_f0fe));
        h = f32::mul_add(frac, h, f32::from_bits(0xbf74_5265));
        h = f32::mul_add(frac, h, f32::from_bits(0x3f91_eb77));
        let mut x = f32::mul_add(frac, h, f32::from_bits(0x3ece_0609));
        let flag = exp >= 0;
        let e1a = exp.unsigned_abs();
        let e1 = e1a / 3;
        let re = e1a - e1 * 3;
        let e = (e1 as i32) * exp.signum();
        let cbrt2 = if flag {
            f32::from_bits(0x3fa1_4518)
        } else {
            f32::from_bits(0x3f4b_2ff5)
        };
        let cbrt4 = if flag {
            f32::from_bits(0x3fcb_2ff5)
        } else {
            f32::from_bits(0x3f21_4518)
        };
        let mut fact = if re == 1 { cbrt2 } else { 1.0 };
        if re == 2 {
            fact = cbrt4;
        }
        x = (x * fact).ldexp(e);
        let third = 1.0 / 3.0;
        x -= (x - z / (x * x)) * third;
        x = f32::from_bits(x.to_bits() | self.bitofsign().to_bits()) * f;
        if self == 0.0 || self.is_infinite() {
            self
        } else {
            x
        }
    }

    fn pow(self, exponent: Self) -> Self {
        let inf_exp = exponent.is_infinite();
        let unit = exponent == Self::ZERO || self == Self::ONE || (self == -Self::ONE && inf_exp);
        let zero_pos = self == Self::ZERO && exponent > Self::ZERO;
        let log_arg = if zero_pos { Self::ONE } else { self.abs() };
        let mut arg = exponent * Float::log(log_arg);
        if unit {
            arg = Self::ZERO;
        }
        // 这里必须走 Float::exp: 具体类型上的 arg.exp() 会命中 f32 / f64 的固有版 (libm),
        // 与本模块逐位对齐 xsimd 的实现不是一条路径。
        let mut z = Float::exp(arg);
        if zero_pos {
            z = Self::ZERO;
        }
        if self < Self::ZERO {
            let half = (exponent.abs() * (Self::ONE / (Self::ONE + Self::ONE))).trunc();
            let rem = exponent.abs() - (half + half);
            let odd = rem == Self::ONE;
            if odd {
                z = -z;
            }
            if rem != Self::ZERO && !odd && !inf_exp {
                z = Self::NAN_ALL_BITS;
            }
        }
        z
    }

    fn quadrant(self) -> Self {
        ((self as i32) & 3) as f32
    }

    fn sin_eval(self, x: Self) -> Self {
        let mut h = f32::from_bits(0xb94c_a1f9);
        h = f32::mul_add(self, h, f32::from_bits(0x3c08_839d));
        h = f32::mul_add(self, h, f32::from_bits(0xbe2a_aaa2));
        f32::mul_add(h * self, x, x)
    }

    fn cos_eval(self) -> Self {
        let mut h = f32::from_bits(0x37cc_f5ce);
        h = f32::mul_add(self, h, f32::from_bits(0xbab6_0619));
        h = f32::mul_add(self, h, f32::from_bits(0x3d2a_aaa5));
        1.0 + f32::mul_add(self, -0.5, (h * self) * self)
    }

    fn to_f64(self) -> f64 {
        self as f64
    }

    fn from_f64(v: f64) -> Self {
        v as f32
    }

    fn tancot_eval(self) -> Self {
        let zz = self * self;
        let mut h = f32::from_bits(0x3c19_c53b);
        h = f32::mul_add(zz, h, f32::from_bits(0x3b4c_779c));
        h = f32::mul_add(zz, h, f32::from_bits(0x3cc8_21b5));
        h = f32::mul_add(zz, h, f32::from_bits(0x3d5a_c5c9));
        h = f32::mul_add(zz, h, f32::from_bits(0x3e08_96dd));
        h = f32::mul_add(zz, h, f32::from_bits(0x3eaa_aa6f));
        f32::mul_add(h, zz * self, self)
    }

    fn asin(self) -> Self {
        let x = self.abs();
        let sgn = self.bitofsign();
        let large = x > 0.5;
        let z = if large { 0.5 * (1.0 - x) } else { x * x };
        let x2 = if large { z.sqrt() } else { x };
        let mut h = f32::from_bits(0x3d2c_b352);
        h = f32::mul_add(z, h, f32::from_bits(0x3cc6_17e3));
        h = f32::mul_add(z, h, f32::from_bits(0x3d3a_3ec7));
        h = f32::mul_add(z, h, f32::from_bits(0x3d99_80f6));
        h = f32::mul_add(z, h, f32::from_bits(0x3e2a_aae4));
        let z1 = f32::mul_add(h, z * x2, x2);
        let r = if large {
            f32::from_bits(0x3fc9_0fdb) - (z1 + z1)
        } else {
            z1
        };
        r.bitwise_xor(sgn)
    }

    fn kernel_atan(self, recx: Self) -> Self {
        let flag1 = self < f32::from_bits(0x401a_827a);
        let flag2 = self >= f32::from_bits(0x3ed4_13cd) && flag1;
        let mut yy = if flag1 {
            0.0
        } else {
            f32::from_bits(0x3fc9_0fdb)
        };
        if flag2 {
            yy = f32::from_bits(0x3f49_0fdb);
        }
        let mut xx = if flag1 { self } else { -recx };
        if flag2 {
            xx = (self - 1.0) / (self + 1.0);
        }
        let z = xx * xx;
        let mut h = f32::from_bits(0x3da4_f0d1);
        h = f32::mul_add(z, h, f32::from_bits(0xbe0e_1b85));
        h = f32::mul_add(z, h, f32::from_bits(0x3e4c_925f));
        h = f32::mul_add(z, h, f32::from_bits(0xbeaa_aa2a));
        let mut z1 = f32::mul_add(xx, h * z, xx);
        if flag2 {
            z1 += f32::from_bits(0xb2bb_bd2e);
        }
        if !flag1 {
            z1 += f32::from_bits(0xb33b_bd2e);
        }
        yy + z1
    }

    fn sinh_kernel(self) -> Self {
        let sq = self * self;
        let mut h = f32::from_bits(0x3955_9e2f);
        h = f32::mul_add(sq, h, f32::from_bits(0x3c08_7bbe));
        h = f32::mul_add(sq, h, f32::from_bits(0x3e2a_aacc));
        h = f32::mul_add(sq, h, 1.0);
        h * self
    }

    fn tanh_kernel(self) -> Self {
        let sq = self * self;
        let mut h = f32::from_bits(0xbbba_f0ea);
        h = f32::mul_add(sq, h, f32::from_bits(0x3ca9_134e));
        h = f32::mul_add(sq, h, f32::from_bits(0xbd5c_1e2d));
        h = f32::mul_add(sq, h, f32::from_bits(0x3e08_8393));
        h = f32::mul_add(sq, h, f32::from_bits(0xbeaa_aa99));
        f32::mul_add(h * sq, self, self)
    }

    fn asinh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        let x: [f32; N] = core::array::from_fn(|i| a[i].abs());
        let lthalf: [bool; N] = core::array::from_fn(|i| x[i] < 0.5);
        let bts: [f32; N] = core::array::from_fn(|i| a[i].bitofsign());
        let mut z = [0.0f32; N];
        if lthalf.iter().any(|b| *b) {
            z = core::array::from_fn(|i| {
                let x2 = x[i] * x[i];
                let mut h = f32::from_bits(0x3ca4_d6e6);
                h = f32::mul_add(x2, h, f32::from_bits(0xbd2e_e581));
                h = f32::mul_add(x2, h, f32::from_bits(0x3d99_49b1));
                h = f32::mul_add(x2, h, f32::from_bits(0xbe2a_a9ad));
                h = f32::mul_add(x2, h, 1.0);
                h * x[i]
            });
            if lthalf.iter().all(|b| *b) {
                return core::array::from_fn(|i| z[i].bitwise_xor(bts[i]));
            }
        }
        let tmp: [f32; N] = core::array::from_fn(|i| {
            if x[i] > f32::ONE_OSQRT {
                x[i]
            } else {
                f32::mul_add(x[i], 0.5, f32::mul_add(1.0, 1.0, x[i] * x[i]).sqrt() * 0.5)
            }
        });
        let r: [f32; N] = core::array::from_fn(|i| {
            if lthalf[i] {
                z[i]
            } else {
                Float::log(tmp[i]) + f32::LN2
            }
        });
        core::array::from_fn(|i| {
            if a[i].is_nan() {
                f32::NAN_ALL_BITS
            } else {
                r[i].bitwise_xor(bts[i])
            }
        })
    }

    fn acosh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        core::array::from_fn(|i| {
            let x = a[i] - 1.0;
            if x > f32::ONE_OTWO {
                Float::log1p(a[i]) + f32::LN2
            } else {
                Float::log1p(x + ((x + x) + x * x).sqrt())
            }
        })
    }

    fn atanh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        core::array::from_fn(|i| {
            let x = a[i].abs();
            let t = x + x;
            let z = 1.0 - x;
            let small = x < 0.5;
            let tmp = if small { x / z } else { t / z };
            let arg = if small { f32::mul_add(t, tmp, t) } else { tmp };
            a[i].bitofsign().bitwise_xor(0.5 * Float::log1p(arg))
        })
    }

    fn erf(self) -> Self {
        let x = self.abs();
        let xx = x * x;
        let t1 = x < 2.0f32 / 3.0f32;
        let r1 = self * erf1_f32(xx);
        let z = x / (1.0 + x) - 0.4f32;
        let r2 = 1.0 - Float::exp(-xx) * erfc2_f32(z);
        let r2s = if self < 0.0 { -r2 } else { r2 };
        let mut r = if t1 { r1 } else { r2s };
        if self.is_infinite() {
            r = self.sign_of();
        }
        r
    }

    fn erfc(self) -> Self {
        let x = self.abs();
        let xx = x * x;
        let neg_a = self < 0.0;
        let t1 = 3.0 * x < 2.0;
        let z = x / (1.0 + x);
        let r1 = erfc3_f32(z);
        let r2 = Float::exp(-xx) * erfc2_f32(z - 0.4f32);
        let mut r = if t1 { r1 } else { r2 };
        if x == f32::INFINITY {
            r = 0.0;
        }
        if neg_a { 2.0 - r } else { r }
    }

    fn lgamma(self) -> Self {
        lgamma_f32(self)
    }

    fn tgamma(self) -> Self {
        tgamma_f32(self)
    }

    fn is_nan(self) -> bool {
        f32::is_nan(self)
    }

    fn is_finite(self) -> bool {
        f32::is_finite(self)
    }

    fn next_toward(self, to: Self) -> Self {
        if self == to {
            return self;
        }
        let up = f32::from_bits(self.to_bits().wrapping_add(1));
        let down = f32::from_bits(self.to_bits().wrapping_sub(1));
        let up = if self == f32::INFINITY { self } else { up };
        let down = if self == f32::NEG_INFINITY {
            self
        } else {
            down
        };
        if to > self { up } else { down }
    }

    fn bitofsign(self) -> Self {
        const MASK: u32 = 0x8000_0000;
        f32::from_bits(self.to_bits() & MASK)
    }

    fn sign_of(self) -> Self {
        if f32::is_nan(self) {
            return f32::from_bits(0xffff_ffff);
        }
        if self > 0.0 {
            1.0
        } else if self < 0.0 {
            -1.0
        } else {
            0.0
        }
    }

    fn sign_nonzero(self) -> Self {
        if f32::is_nan(self) {
            return f32::from_bits(0xffff_ffff);
        }
        const SIGN: u32 = 0x8000_0000;
        f32::from_bits((self.to_bits() & SIGN) | 1.0f32.to_bits())
    }

    fn with_sign(self, sign: Self) -> Self {
        self.copysign(sign)
    }

    fn bitwise_and(self, other: Self) -> Self {
        f32::from_bits(self.to_bits() & other.to_bits())
    }

    fn bitwise_or(self, other: Self) -> Self {
        f32::from_bits(self.to_bits() | other.to_bits())
    }

    fn bitwise_xor(self, other: Self) -> Self {
        f32::from_bits(self.to_bits() ^ other.to_bits())
    }

    fn bitwise_not(self) -> Self {
        f32::from_bits(!self.to_bits())
    }

    fn bitwise_andnot(self, other: Self) -> Self {
        f32::from_bits(self.to_bits() & !other.to_bits())
    }
}

impl Scalar for f64 {
    const ZERO: Self = 0.0;
    const ONE: Self = 1.0;

    fn eq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<0>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::eq(a, b)
    }

    fn neq_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<4>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::neq(a, b)
    }

    fn lt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<1>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::lt(a, b)
    }

    fn le_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<2>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::le(a, b)
    }

    fn gt_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<14>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::gt(a, b)
    }

    fn ge_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [bool; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [false; N];
            unsafe { simd_amd64::cmp_f64::<13>(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::ge(a, b)
    }

    fn select_batch<const N: usize>(cond: [bool; N], a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe {
                simd_amd64::select_f64(cond.as_ptr(), a.as_ptr(), b.as_ptr(), out.as_mut_ptr())
            };
            return out;
        }
        generic::select(cond, a, b)
    }

    fn add_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::add_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::add(a, b)
    }

    fn sub_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::sub_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::sub(a, b)
    }

    fn mul_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::mul_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::mul(a, b)
    }

    fn div_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::div_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::div(a, b)
    }

    fn add(self, other: Self) -> Self {
        self + other
    }

    fn sub(self, other: Self) -> Self {
        self - other
    }

    fn mul(self, other: Self) -> Self {
        self * other
    }

    fn div(self, other: Self) -> Self {
        self / other
    }

    fn negate(self) -> Self {
        -self
    }

    fn abs(self) -> Self {
        f64::abs(self)
    }

    fn reduce_add<const N: usize>(a: [Self; N]) -> Self {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            return unsafe { simd_amd64::reduce_add_f64(a.as_ptr()) };
        }
        generic::reduce_add_f64(a)
    }

    fn swizzle_batch<const N: usize>(a: [Self; N], indices: [u32; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::swizzle_f64(a.as_ptr(), indices.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        core::array::from_fn(|i| a[(indices[i] as usize) & (N - 1)])
    }

    fn saturating_add(self, other: Self) -> Self {
        self + other
    }

    fn saturating_sub(self, other: Self) -> Self {
        self - other
    }

    fn avg(self, other: Self) -> Self {
        (self + other) / (Self::ONE + Self::ONE)
    }

    fn avgr(self, other: Self) -> Self {
        self.avg(other)
    }

    fn is_even(self) -> bool {
        let half = self * 0.5;
        !half.is_nan() && !half.is_infinite() && half == half.trunc()
    }
}

impl Float for f64 {
    fn to_int_batch<const N: usize>(a: [Self; N]) -> [i64; N] {
        core::array::from_fn(|i| a[i].cast_to())
    }

    fn fma_batch<const N: usize>(a: [Self; N], b: [Self; N], c: [Self; N]) -> [Self; N] {
        #[cfg(all(
            target_arch = "x86_64",
            target_feature = "avx2",
            target_feature = "fma"
        ))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::fma_f64(a.as_ptr(), b.as_ptr(), c.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::fma(a, b, c)
    }

    fn sqrt_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::sqrt_f64(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::sqrt(a)
    }

    fn min_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::min_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::min(a, b)
    }

    fn max_batch<const N: usize>(a: [Self; N], b: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::max_f64(a.as_ptr(), b.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::max(a, b)
    }

    fn abs_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        #[cfg(all(target_arch = "x86_64", target_feature = "avx2"))]
        if N == 4 {
            let mut out = [0.0f64; N];
            unsafe { simd_amd64::abs_f64(a.as_ptr(), out.as_mut_ptr()) };
            return out;
        }
        generic::abs(a)
    }

    const NAN_ALL_BITS: Self = f64::from_bits(0xffff_ffff_ffff_ffff);
    const INFINITY: Self = f64::INFINITY;
    const PIO4: Self = f64::from_bits(0x3fe9_21fb_5444_2d18);
    const PIO2: Self = f64::from_bits(0x3ff9_21fb_5444_2d18);
    const PIO2_1: Self = f64::from_bits(0x3ff9_21fb_5440_0000);
    const PIO2_1T: Self = f64::from_bits(0x3dd0_b461_1a62_6331);
    const PIO2_2: Self = f64::from_bits(0x3dd0_b461_1a60_0000);
    const PIO2_2T: Self = f64::from_bits(0x3ba3_198a_2e03_7073);
    const PIO2_3: Self = f64::from_bits(0x3ba3_198a_2e00_0000);
    const PIO2_3T: Self = f64::from_bits(0x397b_839a_2520_49c1);
    const TWENTY_PI: Self = f64::from_bits(0x404f_6a7a_2955_385e);
    const TWO_OVER_PI: Self = f64::from_bits(0x3fe4_5f30_6dc9_c883);
    const MEDIUM_PI: Self = f64::from_bits(0x4129_21fb_5444_2d18);
    const SIGN_MASK: Self = f64::from_bits(0x8000_0000_0000_0000);
    const PI: Self = f64::from_bits(0x4009_21fb_5444_2d18);
    const LN2: Self = f64::from_bits(0x3fe6_2e42_fefa_39ef);
    const ONE_OSQRT: Self = f64::from_bits(0x4190_0000_0000_0000);
    const ONE_OTWO: Self = f64::from_bits(0x4320_0000_0000_0000);
    const MAX_LOG: Self = f64::from_bits(0x4086_2e42_fefa_39ef);

    fn mul_add(self, b: Self, c: Self) -> Self {
        f64::mul_add(self, b, c)
    }

    fn sqrt(self) -> Self {
        f64::sqrt(self)
    }

    fn floor(self) -> Self {
        f64::floor(self)
    }

    fn ceil(self) -> Self {
        f64::ceil(self)
    }

    fn trunc(self) -> Self {
        f64::trunc(self)
    }

    fn round(self) -> Self {
        f64::round(self)
    }

    fn nearbyint(self) -> Self {
        f64::round_ties_even(self)
    }

    fn exp(self) -> Self {
        let k = (self * core::f64::consts::LOG2_E).round_ties_even();
        let hi = f64::mul_add(-k, f64::from_bits(0x3fe6_2e42_fee0_0000), self);
        let lo = k * f64::from_bits(0x3dea_39ef_3579_3c76);
        let x = hi - lo;
        let t = x * x;
        let mut h = f64::from_bits(0x3e66_3769_72be_a4d0);
        h = f64::mul_add(t, h, f64::from_bits(0xbebb_bd41_c5d2_6bf1));
        h = f64::mul_add(t, h, f64::from_bits(0x3f11_566a_af25_de2c));
        h = f64::mul_add(t, h, f64::from_bits(0xbf66_c16c_16be_bd93));
        h = f64::mul_add(t, h, f64::from_bits(0x3fc5_5555_5555_553e));
        let c = f64::mul_add(-t, h, x);
        let fin = 1.0 - ((lo - (x * c) / (2.0 - c)) - hi);
        if self <= -708.396_418_532_264_1_f64 {
            return 0.0;
        }
        let scaled = fin * f64::from_bits((k as i64 as u64).wrapping_add(1023) << 52);
        if self >= 709.782_712_893_384_f64 {
            f64::INFINITY
        } else {
            scaled
        }
    }

    fn exp2(self) -> Self {
        let k = f64::round_ties_even(self);
        let x = (self - k) * f64::from_bits(0x3fe6_2e42_fefa_39ef);
        let t = x * x;
        let mut h = f64::from_bits(0x3e66_3769_72be_a4d0);
        h = f64::mul_add(t, h, f64::from_bits(0xbebb_bd41_c5d2_6bf1));
        h = f64::mul_add(t, h, f64::from_bits(0x3f11_566a_af25_de2c));
        h = f64::mul_add(t, h, f64::from_bits(0xbf66_c16c_16be_bd93));
        h = f64::mul_add(t, h, f64::from_bits(0x3fc5_5555_5555_553e));
        let c = f64::mul_add(-t, h, x);
        let fin = (1.0 + x) + (x * c) / (2.0 - c);
        if self <= -1023.0 {
            return 0.0;
        }
        let scaled = fin * f64::from_bits((k as i64 as u64).wrapping_add(1023) << 52);
        if self >= 1023.0 {
            f64::INFINITY
        } else {
            scaled
        }
    }

    fn log(self) -> Self {
        const SMALLEST: f64 = f64::from_bits(0x0010_0000_0000_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i64 = if denorm { -54 } else { 0 };
        let x0 = if denorm {
            self * 18_014_398_509_481_984.0
        } else {
            self
        };
        let mut hx: i64 = (self.to_bits() >> 32) as i64;
        hx = hx.wrapping_add(0x3ff0_0000 - 0x3fe6_a09e);
        k = k.wrapping_add((hx >> 20).wrapping_sub(0x3ff));
        let dk = k as f64;
        hx = (hx & 0x000f_ffff).wrapping_add(0x3fe6_a09e);
        let low = x0.to_bits() & 0xffff_ffff;
        let x = f64::from_bits(((hx as u64) << 32) | low);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::from_bits(0x3fc3_9a09_d078_c69f),
                f64::from_bits(0x3fcc_71c5_1d8e_78af),
            ),
            f64::from_bits(0x3fd9_9999_9997_fa04),
        );
        let t2 = z * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::mul_add(
                    w,
                    f64::from_bits(0x3fc2_f112_df3e_5244),
                    f64::from_bits(0x3fc7_4664_96cb_03de),
                ),
                f64::from_bits(0x3fd2_4924_9422_9359),
            ),
            f64::from_bits(0x3fe5_5555_5555_5593),
        );
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let inner = f64::mul_add(s, hfsq + rr, dk * f64::from_bits(0x3dea_39ef_3579_3c76));
        let r = f64::mul_add(
            dk,
            f64::from_bits(0x3fe6_2e42_fee0_0000),
            (inner - hfsq) + f,
        );
        let zz = if isnez {
            if self == f64::INFINITY {
                f64::INFINITY
            } else {
                r
            }
        } else {
            f64::NEG_INFINITY
        };
        if self < 0.0 || f64::is_nan(self) {
            f64::from_bits(0xffff_ffff_ffff_ffff)
        } else {
            zz
        }
    }

    fn log2(self) -> Self {
        const SMALLEST: f64 = f64::from_bits(0x0010_0000_0000_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i64 = if denorm { -54 } else { 0 };
        let x0 = if denorm {
            self * 18_014_398_509_481_984.0
        } else {
            self
        };
        let mut hx: i64 = (self.to_bits() >> 32) as i64;
        hx = hx.wrapping_add(0x3ff0_0000 - 0x3fe6_a09e);
        k = k.wrapping_add((hx >> 20).wrapping_sub(0x3ff));
        hx = (hx & 0x000f_ffff).wrapping_add(0x3fe6_a09e);
        let low = x0.to_bits() & 0xffff_ffff;
        let x = f64::from_bits(((hx as u64) << 32) | low);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::from_bits(0x3fc3_9a09_d078_c69f),
                f64::from_bits(0x3fcc_71c5_1d8e_78af),
            ),
            f64::from_bits(0x3fd9_9999_9997_fa04),
        );
        let t2 = z * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::mul_add(
                    w,
                    f64::from_bits(0x3fc2_f112_df3e_5244),
                    f64::from_bits(0x3fc7_4664_96cb_03de),
                ),
                f64::from_bits(0x3fd2_4924_9422_9359),
            ),
            f64::from_bits(0x3fe5_5555_5555_5593),
        );
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let hi = f64::from_bits((f - hfsq).to_bits() & 0xffff_ffff_0000_0000);
        let lo = f64::mul_add(s, hfsq + rr, (f - hi) - hfsq);
        let mut val_hi = hi * f64::from_bits(0x3ff7_1547_6520_0000);
        let mut val_lo = f64::mul_add(
            lo + hi,
            f64::from_bits(0x3de7_05fc_2eef_a200),
            lo * f64::from_bits(0x3ff7_1547_6520_0000),
        );
        let dk = k as f64;
        let w1 = dk + val_hi;
        val_lo += (dk - w1) + val_hi;
        val_hi = w1;
        let r = val_lo + val_hi;
        let zz = if isnez {
            if self == f64::INFINITY {
                f64::INFINITY
            } else {
                r
            }
        } else {
            f64::NEG_INFINITY
        };
        if self < 0.0 || f64::is_nan(self) {
            f64::from_bits(0xffff_ffff_ffff_ffff)
        } else {
            zz
        }
    }

    fn log10(self) -> Self {
        const SMALLEST: f64 = f64::from_bits(0x0010_0000_0000_0000);
        let isnez = self != 0.0;
        let denorm = self < SMALLEST && isnez;
        let mut k: i64 = if denorm { -54 } else { 0 };
        let x0 = if denorm {
            self * 18_014_398_509_481_984.0
        } else {
            self
        };
        let mut hx: i64 = (self.to_bits() >> 32) as i64;
        hx = hx.wrapping_add(0x3ff0_0000 - 0x3fe6_a09e);
        k = k.wrapping_add((hx >> 20).wrapping_sub(0x3ff));
        let dk = k as f64;
        hx = (hx & 0x000f_ffff).wrapping_add(0x3fe6_a09e);
        let low = x0.to_bits() & 0xffff_ffff;
        let x = f64::from_bits(((hx as u64) << 32) | low);
        let f = x - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::from_bits(0x3fc3_9a09_d078_c69f),
                f64::from_bits(0x3fcc_71c5_1d8e_78af),
            ),
            f64::from_bits(0x3fd9_9999_9997_fa04),
        );
        let t2 = z * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::mul_add(
                    w,
                    f64::from_bits(0x3fc2_f112_df3e_5244),
                    f64::from_bits(0x3fc7_4664_96cb_03de),
                ),
                f64::from_bits(0x3fd2_4924_9422_9359),
            ),
            f64::from_bits(0x3fe5_5555_5555_5593),
        );
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let hi = f64::from_bits((f - hfsq).to_bits() & 0xffff_ffff_0000_0000);
        let lo = ((f - hi) - hfsq) + s * (hfsq + rr);
        let ivln10hi = f64::from_bits(0x3fdb_cb7b_1520_0000);
        let ivln10lo = f64::from_bits(0x3dbb_9438_ca9a_add5);
        let log10_2hi = f64::from_bits(0x3fd3_4413_509f_6000);
        let log10_2lo = f64::from_bits(0x3d59_fef3_11f1_2b36);
        let val_hi = hi * ivln10hi;
        let y = dk * log10_2hi;
        let mut val_lo = dk * log10_2lo + (lo + hi) * ivln10lo + lo * ivln10hi;
        let w1 = y + val_hi;
        val_lo += (y - w1) + val_hi;
        let r = val_lo + w1;
        let zz = if isnez {
            if self == f64::INFINITY {
                f64::INFINITY
            } else {
                r
            }
        } else {
            f64::NEG_INFINITY
        };
        if self < 0.0 || f64::is_nan(self) {
            f64::from_bits(0xffff_ffff_ffff_ffff)
        } else {
            zz
        }
    }

    fn exp10(self) -> Self {
        let k = (self * core::f64::consts::LOG2_10).round_ties_even();
        let x0 = f64::mul_add(-k, f64::from_bits(0x3fd3_4400_0000_0000), self);
        let x = f64::mul_add(-k, f64::from_bits(0x3ed3_509f_79fe_f312), x0);
        let xx = x * x;
        let mut p = f64::from_bits(0x3fa4_fd75_f306_2dd4);
        p = f64::mul_add(xx, p, f64::from_bits(0x4027_7d94_74c5_5934));
        p = f64::mul_add(xx, p, f64::from_bits(0x4079_6b7a_0503_49e4));
        p = f64::mul_add(xx, p, f64::from_bits(0x40a2_b479_8e13_4a01));
        let px = x * p;
        let mut d = xx + f64::from_bits(0x4055_45fd_ce51_ca08);
        d = f64::mul_add(xx, d, f64::from_bits(0x4093_e05e_efd6_7782));
        d = f64::mul_add(xx, d, f64::from_bits(0x40a0_3f37_650d_f6e2));
        let x2 = px / (d - px);
        let r = 1.0 + (x2 + x2);
        if self <= f64::from_bits(0xc073_4413_509f_79fe) {
            return 0.0;
        }
        let scaled = r * f64::from_bits((k as i64 as u64).wrapping_add(1023) << 52);
        if self >= f64::from_bits(0x4073_4413_509f_79fe) {
            f64::INFINITY
        } else {
            scaled
        }
    }

    fn expm1(self) -> Self {
        let k = (self * core::f64::consts::LOG2_E).round_ties_even();
        let hi = f64::mul_add(-k, f64::from_bits(0x3fe6_2e42_fee0_0000), self);
        let lo = k * f64::from_bits(0x3dea_39ef_3579_3c76);
        let x = hi - lo;
        let hxs = (x * x) * 0.5;
        let mut r = f64::from_bits(0xbe8a_fdb7_6e09_c32d);
        r = f64::mul_add(hxs, r, f64::from_bits(0x3ed0_cfca_86e6_5239));
        r = f64::mul_add(hxs, r, f64::from_bits(0xbf14_ce19_9eaa_dbb7));
        r = f64::mul_add(hxs, r, f64::from_bits(0x3f5a_01a0_19fe_5585));
        r = f64::mul_add(hxs, r, f64::from_bits(0xbfa1_1111_1111_10f4));
        r = f64::mul_add(hxs, r, 1.0);
        let t = 3.0 - (r * 0.5) * x;
        let e = hxs * ((r - t) / (6.0 - x * t));
        let c = (hi - x) - lo;
        let e = (x * (e - c)) - c - hxs;
        let ik = k as i64 as u64;
        let two2mk = f64::from_bits(1023u64.wrapping_sub(ik) << 52);
        let ct1 = (1.0 - two2mk) - (e - x);
        let ct2 = 1.0 + (x - (e + two2mk));
        let y = if k < 20.0 { ct1 } else { ct2 };
        let scaled = y * f64::from_bits((k as i64 as u64).wrapping_add(1023) << 52);
        if self < f64::from_bits(0xc042_0596_6f2b_4f12) {
            return -1.0;
        }
        if self > 709.782_712_893_384_f64 {
            f64::INFINITY
        } else {
            scaled
        }
    }

    fn log1p(self) -> Self {
        let uf = self + 1.0;
        let isnez = uf != 0.0;
        let mut hu: i64 = (uf.to_bits() >> 32) as i64;
        hu = hu.wrapping_add(0x3ff0_0000 - 0x3fe6_a09e);
        let k = (hu >> 20).wrapping_sub(0x3ff);
        let corr = if k >= 2 {
            (1.0 - (uf - self)) / uf
        } else {
            (self - (uf - 1.0)) / uf
        };
        hu = (hu & 0x000f_ffff).wrapping_add(0x3fe6_a09e);
        let low = uf.to_bits() & 0xffff_ffff;
        let f = f64::from_bits(((hu as u64) << 32) | low) - 1.0;
        let s = f / (2.0 + f);
        let z = s * s;
        let w = z * z;
        let t1 = w * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::from_bits(0x3fc3_9a09_d078_c69f),
                f64::from_bits(0x3fcc_71c5_1d8e_78af),
            ),
            f64::from_bits(0x3fd9_9999_9997_fa04),
        );
        let t2 = z * f64::mul_add(
            w,
            f64::mul_add(
                w,
                f64::mul_add(
                    w,
                    f64::from_bits(0x3fc2_f112_df3e_5244),
                    f64::from_bits(0x3fc7_4664_96cb_03de),
                ),
                f64::from_bits(0x3fd2_4924_9422_9359),
            ),
            f64::from_bits(0x3fe5_5555_5555_5593),
        );
        let rr = t2 + t1;
        let hfsq = (0.5 * f) * f;
        let dk = k as f64;
        let inner = f64::mul_add(
            s,
            hfsq + rr,
            dk * f64::from_bits(0x3dea_39ef_3579_3c76) + corr,
        );
        let r = f64::mul_add(
            dk,
            f64::from_bits(0x3fe6_2e42_fee0_0000),
            (inner - hfsq) + f,
        );
        let zz = if isnez {
            if self == f64::INFINITY {
                f64::INFINITY
            } else {
                r
            }
        } else {
            f64::NEG_INFINITY
        };
        if uf >= 0.0 {
            zz
        } else {
            f64::from_bits(0xffff_ffff_ffff_ffff)
        }
    }

    type Exp = i64;

    fn frexp(self) -> (Self, Self::Exp) {
        let bits = self.to_bits();
        let e = ((bits & 0x7ff0_0000_0000_0000) >> 52).wrapping_sub(1022) as i64;
        let frac = f64::from_bits((bits & !0x7ff0_0000_0000_0000) | 0x3fe0_0000_0000_0000);
        if self != 0.0 { (frac, e) } else { (0.0, 0) }
    }

    fn ldexp(self, e: Self::Exp) -> Self {
        self * f64::from_bits((e as u64).wrapping_add(1023) << 52)
    }

    fn cbrt(self) -> Self {
        const SMALLEST: f64 = f64::from_bits(0x0010_0000_0000_0000);
        let z0 = self.abs();
        let denormal = z0 < SMALLEST;
        let z = if denormal {
            z0 * 4_503_599_627_370_496.0
        } else {
            z0
        };
        let f = if denormal {
            f64::from_bits(0x3ed4_28a2_f98d_7286)
        } else {
            1.0
        };
        let (frac, exp) = z.frexp();
        let mut h = f64::from_bits(0xbfc1_3c93_386f_dff6);
        h = f64::mul_add(frac, h, f64::from_bits(0x3fe1_7e1f_c7e5_9d58));
        h = f64::mul_add(frac, h, f64::from_bits(0xbfee_8a4c_a3ba_37b8));
        h = f64::mul_add(frac, h, f64::from_bits(0x3ff2_3d6e_e505_873a));
        let mut x = f64::mul_add(frac, h, f64::from_bits(0x3fd9_c0c1_2122_a4fe));
        let flag = exp >= 0;
        let e1a = exp.unsigned_abs();
        let e1 = e1a / 3;
        let re = e1a - e1 * 3;
        let e = (e1 as i64) * exp.signum();
        let cbrt2 = if flag {
            f64::from_bits(0x3ff4_28a2_f98d_728b)
        } else {
            f64::from_bits(0x3fe9_65fe_a53d_6e3d)
        };
        let cbrt4 = if flag {
            f64::from_bits(0x3ff9_65fe_a53d_6e3d)
        } else {
            f64::from_bits(0x3fe4_28a2_f98d_728b)
        };
        let mut fact = if re == 1 { cbrt2 } else { 1.0 };
        if re == 2 {
            fact = cbrt4;
        }
        x = (x * fact).ldexp(e);
        let third = 1.0 / 3.0;
        x -= (x - z / (x * x)) * third;
        x -= (x - z / (x * x)) * third;
        x = f64::from_bits(x.to_bits() | self.bitofsign().to_bits()) * f;
        if self == 0.0 || self.is_infinite() {
            self
        } else {
            x
        }
    }

    fn pow(self, exponent: Self) -> Self {
        let inf_exp = exponent.is_infinite();
        let unit = exponent == Self::ZERO || self == Self::ONE || (self == -Self::ONE && inf_exp);
        let zero_pos = self == Self::ZERO && exponent > Self::ZERO;
        let log_arg = if zero_pos { Self::ONE } else { self.abs() };
        let mut arg = exponent * Float::log(log_arg);
        if unit {
            arg = Self::ZERO;
        }
        // 这里必须走 Float::exp: 具体类型上的 arg.exp() 会命中 f32 / f64 的固有版 (libm),
        // 与本模块逐位对齐 xsimd 的实现不是一条路径。
        let mut z = Float::exp(arg);
        if zero_pos {
            z = Self::ZERO;
        }
        if self < Self::ZERO {
            let half = (exponent.abs() * (Self::ONE / (Self::ONE + Self::ONE))).trunc();
            let rem = exponent.abs() - (half + half);
            let odd = rem == Self::ONE;
            if odd {
                z = -z;
            }
            if rem != Self::ZERO && !odd && !inf_exp {
                z = Self::NAN_ALL_BITS;
            }
        }
        z
    }

    fn quadrant(self) -> Self {
        let a = self * 0.25;
        (a - Float::floor(a)) * 4.0
    }

    fn sin_eval(self, x: Self) -> Self {
        let mut h = f64::from_bits(0x3de5_d8fd_1fcf_0ec1);
        h = f64::mul_add(self, h, f64::from_bits(0xbe5a_e5e5_a929_1691));
        h = f64::mul_add(self, h, f64::from_bits(0x3ec7_1de3_567d_4896));
        h = f64::mul_add(self, h, f64::from_bits(0xbf2a_01a0_19bf_df03));
        h = f64::mul_add(self, h, f64::from_bits(0x3f81_1111_1110_f7d0));
        h = f64::mul_add(self, h, f64::from_bits(0xbfc5_5555_5555_5548));
        f64::mul_add(h * self, x, x)
    }

    fn cos_eval(self) -> Self {
        let mut h = f64::from_bits(0x3da8_ff83_1ad9_b219);
        h = f64::mul_add(self, h, f64::from_bits(0xbe21_eea7_c1e5_14d4));
        h = f64::mul_add(self, h, f64::from_bits(0x3e92_7e4f_8e06_d9a5));
        h = f64::mul_add(self, h, f64::from_bits(0xbefa_01a0_19dd_bcd9));
        h = f64::mul_add(self, h, f64::from_bits(0x3f56_c16c_16c1_5d47));
        h = f64::mul_add(self, h, f64::from_bits(0xbfa5_5555_5555_5551));
        h = f64::mul_add(self, h, f64::from_bits(0x3fe0_0000_0000_0000));
        1.0 - h * self
    }

    fn to_f64(self) -> f64 {
        self
    }

    fn from_f64(v: f64) -> Self {
        v
    }

    fn tancot_eval(self) -> Self {
        let zz = self * self;
        let mut num = f64::from_bits(0xc0c9_92d8_d24f_3f38);
        num = f64::mul_add(zz, num, f64::from_bits(0x4131_99ec_a5fc_9ddd));
        num = f64::mul_add(zz, num, f64::from_bits(0xc171_1fea_d329_9176));
        let mut den = zz + f64::from_bits(0x40ca_b8a5_eeb3_6572);
        den = f64::mul_add(zz, den, f64::from_bits(0xc134_27bc_582a_bc96));
        den = f64::mul_add(zz, den, f64::from_bits(0x4177_d98f_c2ea_d8ef));
        den = f64::mul_add(zz, den, f64::from_bits(0xc189_afe0_3cbe_5a31));
        f64::mul_add(self, zz * (num / den), self)
    }

    fn asin(self) -> Self {
        let x = self.abs();
        let small = x < f64::from_bits(0x3e50_0000_0000_0000);
        let ct1 = f64::from_bits(0x3fe4_0000_0000_0000);
        let mut zz1 = 1.0 - x;
        let mut vp = zz1
            * (f64::mul_add(
                zz1,
                f64::mul_add(
                    zz1,
                    f64::mul_add(
                        zz1,
                        f64::mul_add(
                            zz1,
                            f64::from_bits(0x3f68_4fc3_988e_9f08),
                            f64::from_bits(0xbfe2_0792_59f9_290f),
                        ),
                        f64::from_bits(0x401b_dff5_baf3_3e6a),
                    ),
                    f64::from_bits(0xc039_91aa_ac01_ab68),
                ),
                f64::from_bits(0x403c_8962_40f3_081d),
            ));
        let mut den = zz1 + f64::from_bits(0xc035_f2a2_b6bf_5d8c);
        den = f64::mul_add(zz1, den, f64::from_bits(0x4062_6219_af6a_7f42));
        den = f64::mul_add(zz1, den, f64::from_bits(0xc077_fe08_9590_63ee));
        den = f64::mul_add(zz1, den, f64::from_bits(0x4075_6709_b0b6_44be));
        vp /= den;
        zz1 = (zz1 + zz1).sqrt();
        let mut zpi = f64::from_bits(0x3fe9_21fb_5444_2d18) - zz1;
        zz1 = f64::mul_add(zz1, vp, -f64::from_bits(0x3c91_a626_3314_5c07));
        zpi -= zz1;
        let zz1 = zpi + f64::from_bits(0x3fe9_21fb_5444_2d18);
        let zz2 = self * self;
        let mut num = f64::from_bits(0x3f71_6b9b_0bd4_8ad3);
        num = f64::mul_add(zz2, num, f64::from_bits(0xbfe3_4341_333e_5c16));
        num = f64::mul_add(zz2, num, f64::from_bits(0x4015_c74b_178a_2dd9));
        num = f64::mul_add(zz2, num, f64::from_bits(0xc030_4331_de27_907b));
        num = f64::mul_add(zz2, num, f64::from_bits(0x4033_9007_da77_9259));
        num = f64::mul_add(zz2, num, f64::from_bits(0xc020_656c_06ce_afd5));
        let mut den = zz2 + f64::from_bits(0xc02d_7b59_0b5e_0eab);
        den = f64::mul_add(zz2, den, f64::from_bits(0x4051_9fc0_25fe_9054));
        den = f64::mul_add(zz2, den, f64::from_bits(0xc062_65bb_6d35_76d7));
        den = f64::mul_add(zz2, den, f64::from_bits(0x4061_7056_84ff_bf9d));
        den = f64::mul_add(zz2, den, f64::from_bits(0xc048_9822_0a36_07ac));
        let z3 = zz2 * (num / den);
        let zz3 = f64::mul_add(x, z3, x);
        let inner = if small {
            x
        } else if x > ct1 {
            zz1
        } else {
            zz3
        };
        if x > 1.0 {
            f64::from_bits(0xffff_ffff_ffff_ffff)
        } else {
            inner.bitwise_xor(self.bitofsign())
        }
    }

    fn kernel_atan(self, recx: Self) -> Self {
        let flag1 = self < f64::from_bits(0x4003_504f_333f_9de6);
        let flag2 = self >= f64::from_bits(0x3fda_8279_99fc_ef31) && flag1;
        let mut yy = if flag1 {
            0.0
        } else {
            f64::from_bits(0x3ff9_21fb_5444_2d18)
        };
        if flag2 {
            yy = f64::from_bits(0x3fe9_21fb_5444_2d18);
        }
        let mut xx = if flag1 { self } else { -recx };
        if flag2 {
            xx = (self - 1.0) / (self + 1.0);
        }
        let z = xx * xx;
        let mut num = f64::from_bits(0xbfec_007f_a1f7_2594);
        num = f64::mul_add(z, num, f64::from_bits(0xc030_2854_5b6b_807a));
        num = f64::mul_add(z, num, f64::from_bits(0xc052_c08c_3688_0273));
        num = f64::mul_add(z, num, f64::from_bits(0xc05e_b8bf_2d05_ba25));
        num = f64::mul_add(z, num, f64::from_bits(0xc050_3669_fd28_ec8e));
        let mut den = z + f64::from_bits(0x4038_dbc4_5b14_603c);
        den = f64::mul_add(z, den, f64::from_bits(0x4064_a0dd_43b8_fa25));
        den = f64::mul_add(z, den, f64::from_bits(0x407b_0e18_d2e2_be3b));
        den = f64::mul_add(z, den, f64::from_bits(0x407e_563f_13b0_49ea));
        den = f64::mul_add(z, den, f64::from_bits(0x4068_519e_fbbd_62ec));
        let mut z1 = f64::mul_add(xx, z * (num / den), xx);
        if flag2 {
            z1 += f64::from_bits(0x3c81_a626_3314_5c07);
        }
        if !flag1 {
            z1 += f64::from_bits(0x3c91_a626_3314_5c07);
        }
        yy + z1
    }

    fn sinh_kernel(self) -> Self {
        let sq = self * self;
        let mut num = f64::from_bits(0xbfe9_435f_e8bb_3cd6);
        num = f64::mul_add(sq, num, f64::from_bits(0xc064_773a_398f_f4fe));
        num = f64::mul_add(sq, num, f64::from_bits(0xc0c6_94b8_c71d_6182));
        num = f64::mul_add(sq, num, f64::from_bits(0xc115_782b_dbf6_ab05));
        let mut den = sq + f64::from_bits(0xc071_5b60_96e9_6484);
        den = f64::mul_add(sq, den, f64::from_bits(0x40e1_a7ba_7ed7_2245));
        den = f64::mul_add(sq, den, f64::from_bits(0xc140_1a20_e4f9_0044));
        f64::mul_add(self, (num / den) * sq, self)
    }

    fn tanh_kernel(self) -> Self {
        let sq = self * self;
        let mut p = f64::from_bits(0xbfee_dc5b_aafd_6f4b);
        p = f64::mul_add(sq, p, f64::from_bits(0xc058_d26a_0e26_682d));
        p = f64::mul_add(sq, p, f64::from_bits(0xc099_3ac0_3058_0563));
        let mut q = sq + f64::from_bits(0x405c_33f2_8a58_1b86);
        q = f64::mul_add(sq, q, f64::from_bits(0x40a1_76fa_0e55_35fa));
        q = f64::mul_add(sq, q, f64::from_bits(0x40b2_ec10_2442_040c));
        f64::mul_add((sq * p) / q, self, self)
    }

    fn asinh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        core::array::from_fn(|i| {
            let x = a[i].abs();
            let huge = x > f64::ONE_OSQRT;
            let mut z = if huge {
                x - 1.0
            } else {
                x + (x * x) / (1.0 + f64::mul_add(1.0, 1.0, x * x).sqrt())
            };
            if x == f64::INFINITY {
                z = x;
            }
            let l1pz = Float::log1p(z);
            let r = if huge { l1pz + f64::LN2 } else { l1pz };
            a[i].bitofsign().bitwise_xor(r)
        })
    }

    fn acosh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        core::array::from_fn(|i| {
            let x = a[i] - 1.0;
            if x > f64::ONE_OTWO {
                Float::log1p(a[i]) + f64::LN2
            } else {
                Float::log1p(x + ((x + x) + x * x).sqrt())
            }
        })
    }

    fn atanh_batch<const N: usize>(a: [Self; N]) -> [Self; N] {
        core::array::from_fn(|i| {
            let x = a[i].abs();
            let t = x + x;
            let z = 1.0 - x;
            let small = x < 0.5;
            let tmp = if small { x / z } else { t / z };
            let arg = if small { f64::mul_add(t, tmp, t) } else { tmp };
            a[i].bitofsign().bitwise_xor(0.5 * Float::log1p(arg))
        })
    }

    fn erf(self) -> Self {
        let x = self.abs();
        let xx = x * x;
        let t1 = x < 0.65;
        let t2 = x < 2.2;
        let r1 = self * erf1_f64(xx);
        let ex = Float::exp(-xx);
        let z2 = 1.0 - ex * erfc2_f64(x);
        let r2 = if self < 0.0 { -z2 } else { z2 };
        let z3 = 1.0 - ex * erfc3_f64(x);
        let r3 = if self < 0.0 { -z3 } else { z3 };
        let mut r = if t1 {
            r1
        } else if t2 {
            r2
        } else {
            r3
        };
        if self.is_infinite() {
            r = self.sign_of();
        }
        r
    }

    fn erfc(self) -> Self {
        let x = self.abs();
        let xx = x * x;
        let neg_a = self < 0.0;
        let t1 = x < 0.65;
        let t2 = x < 2.2;
        let r1 = 1.0 - x * erf1_f64(xx);
        let ex = Float::exp(-xx);
        let z2 = ex * erfc2_f64(x);
        let z3 = ex * erfc3_f64(x);
        let mut r = if t1 {
            r1
        } else if t2 {
            z2
        } else {
            z3
        };
        if x == f64::INFINITY {
            r = 0.0;
        }
        if neg_a { 2.0 - r } else { r }
    }

    fn lgamma(self) -> Self {
        lgamma_f64(self)
    }

    fn tgamma(self) -> Self {
        tgamma_f64(self)
    }

    fn is_nan(self) -> bool {
        f64::is_nan(self)
    }

    fn is_finite(self) -> bool {
        f64::is_finite(self)
    }

    fn next_toward(self, to: Self) -> Self {
        if self == to {
            return self;
        }
        let up = f64::from_bits(self.to_bits().wrapping_add(1));
        let down = f64::from_bits(self.to_bits().wrapping_sub(1));
        let up = if self == f64::INFINITY { self } else { up };
        let down = if self == f64::NEG_INFINITY {
            self
        } else {
            down
        };
        if to > self { up } else { down }
    }

    fn bitofsign(self) -> Self {
        const MASK: u64 = 0x8000_0000_0000_0000;
        f64::from_bits(self.to_bits() & MASK)
    }

    fn sign_of(self) -> Self {
        if f64::is_nan(self) {
            return f64::from_bits(0xffff_ffff_ffff_ffff);
        }
        if self > 0.0 {
            1.0
        } else if self < 0.0 {
            -1.0
        } else {
            0.0
        }
    }

    fn sign_nonzero(self) -> Self {
        if f64::is_nan(self) {
            return f64::from_bits(0xffff_ffff_ffff_ffff);
        }
        const SIGN: u64 = 0x8000_0000_0000_0000;
        f64::from_bits((self.to_bits() & SIGN) | 1.0f64.to_bits())
    }

    fn with_sign(self, sign: Self) -> Self {
        self.copysign(sign)
    }

    fn bitwise_and(self, other: Self) -> Self {
        f64::from_bits(self.to_bits() & other.to_bits())
    }

    fn bitwise_or(self, other: Self) -> Self {
        f64::from_bits(self.to_bits() | other.to_bits())
    }

    fn bitwise_xor(self, other: Self) -> Self {
        f64::from_bits(self.to_bits() ^ other.to_bits())
    }

    fn bitwise_not(self) -> Self {
        f64::from_bits(!self.to_bits())
    }

    fn bitwise_andnot(self, other: Self) -> Self {
        f64::from_bits(self.to_bits() & !other.to_bits())
    }
}

/// 逐元素取负 (浮点按位翻符号位, `0.0` 得 `-0.0`)。
pub fn neg<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::neg(a)
}

/// 逐元素绝对值。
pub fn abs<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::abs(a)
}

/// 浮点绝对值; 原生核按目标特性加速。
pub fn fabs<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::abs_batch(a)
}

/// 逐元素加法。
pub fn add<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::add_batch(a, b)
}

/// 逐元素减法。
pub fn sub<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::sub_batch(a, b)
}

/// 逐元素乘法。
pub fn mul<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::mul_batch(a, b)
}

/// 逐元素除法。
pub fn div<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::div_batch(a, b)
}

/// 逐元素平方根。
pub fn sqrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::sqrt_batch(a)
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
pub fn min<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::min(a, b)
}

/// 浮点较小值; 原生核按目标特性加速。
pub fn fmin<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::min_batch(a, b)
}

/// 浮点较大值; 原生核按目标特性加速。
pub fn fmax<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    T::max_batch(a, b)
}

/// 逐元素较大值; 任一侧为 NaN 或两侧相等时返回**第一个参数**。
pub fn max<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::max(a, b)
}

/// 逐 lane 的比较结果。
pub type Mask<const N: usize> = [bool; N];

/// 逐元素相等; NaN 与任何值比较为假。
pub fn eq<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::eq_batch(a, b)
}

/// 逐元素不等; NaN 与任何值比较为真。
pub fn neq<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::neq_batch(a, b)
}

/// 逐元素小于。
pub fn lt<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::lt_batch(a, b)
}

/// 逐元素小于等于。
pub fn le<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::le_batch(a, b)
}

/// 逐元素大于。
pub fn gt<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::gt_batch(a, b)
}

/// 逐元素大于等于。
pub fn ge<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Mask<N> {
    T::ge_batch(a, b)
}

/// 按掩码选择: `cond` 为真时取 `a`, 否则取 `b`。
pub fn select<T: Scalar, const N: usize>(
    cond: Mask<N>,
    a: Batch<T, N>,
    b: Batch<T, N>,
) -> Batch<T, N> {
    T::select_batch(cond, a, b)
}

/// 逐元素加一。
pub fn incr<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::incr(a)
}

/// 逐元素减一。
pub fn decr<T: Scalar, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::decr(a)
}

/// 掩码为真的 lane 加一。
pub fn incr_if<T: Scalar, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
    generic::incr_if(a, cond)
}

/// 掩码为真的 lane 减一。
pub fn decr_if<T: Scalar, const N: usize>(a: Batch<T, N>, cond: Mask<N>) -> Batch<T, N> {
    generic::decr_if(a, cond)
}

/// `x * y - z`, 单次舍入。
pub fn fms<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    generic::fms(x, y, z)
}

/// `-(x * y) + z`, 单次舍入。
pub fn fnma<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    generic::fnma(x, y, z)
}

/// `-(x * y) - z`, 单次舍入。
pub fn fnms<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    generic::fnms(x, y, z)
}

/// 偶数 lane 做 `x * y - z`、奇数 lane 做 `x * y + z`, 各自单次舍入 (`vfmaddsub`)。
pub fn fmas<T: Float, const N: usize>(
    x: Batch<T, N>,
    y: Batch<T, N>,
    z: Batch<T, N>,
) -> Batch<T, N> {
    generic::fmas(x, y, z)
}

/// `min(hi, max(x, lo))`; 参数顺序与 xsimd 一致。
pub fn clip<T: Scalar, const N: usize>(
    x: Batch<T, N>,
    lo: Batch<T, N>,
    hi: Batch<T, N>,
) -> Batch<T, N> {
    generic::clip(x, lo, hi)
}

/// 逐元素倒数; 精确除法, 不是 `rcpps` 的近似值。
pub fn reciprocal<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::reciprocal(a)
}

/// 逐元素平方根倒数; 精确实现, 不是 `rsqrtps` 的近似值。
pub fn rsqrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::rsqrt(a)
}

/// 向负无穷取整 (保留 `-0.0` 的符号)。
pub fn floor<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::floor(a)
}

/// 向正无穷取整。
pub fn ceil<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::ceil(a)
}

/// 向零取整。
pub fn trunc<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::trunc(a)
}

/// 四舍五入, 半值远离零。
pub fn round<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::round(a)
}

/// 按最近偶数取整。
pub fn nearbyint<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::nearbyint(a)
}

/// 按最近偶数取整, 与 [`nearbyint`] 同义。
pub fn rint<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::nearbyint(a)
}

/// 逐元素符号: 正 `1`、负 `-1`、零 `0`; NaN 保持 NaN。
pub fn sign<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::sign(a)
}

/// 逐元素非零符号: 正 `1`、负 `-1`(含 `-0.0`); NaN 保持 NaN。
pub fn signnz<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::signnz(a)
}

/// 把 `a` 的绝对值配上 `other` 的符号位。
pub fn copysign<T: Float, const N: usize>(a: Batch<T, N>, other: Batch<T, N>) -> Batch<T, N> {
    generic::copysign(a, other)
}

/// 符号位本身: 正数得 `+0.0`, 负数得 `-0.0`。
pub fn bitofsign<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::bitofsign(a)
}

/// 归约连乘, 按对半树。
pub fn reduce_mul<T: Scalar, const N: usize>(a: Batch<T, N>) -> T {
    generic::reduce_mul(a)
}

/// 归约最小值; 每层取 `min(高半, 低半)`, NaN 的传播顺序与 xsimd 一致。
pub fn reduce_min<T: Scalar, const N: usize>(a: Batch<T, N>) -> T {
    generic::reduce_min(a)
}

/// 归约最大值; 每层取 `max(高半, 低半)`。
pub fn reduce_max<T: Scalar, const N: usize>(a: Batch<T, N>) -> T {
    generic::reduce_max(a)
}

/// `sqrt(x^2 + y^2)`, 平方和按 `fma(x, x, y*y)` 单次舍入。
pub fn hypot<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    generic::hypot(x, y)
}

/// `max(0, x - y)`; NaN 一侧返回 0。
pub fn fdim<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    generic::fdim(x, y)
}

/// `-trunc(x / y) * y + x`, 用融合乘加。
pub fn fmod<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    generic::fmod(x, y)
}

/// 浮点余数, 商取最近偶数。
pub fn remainder<T: Float, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    generic::remainder(x, y)
}

/// 朝 `to` 方向取下一个可表示值。
pub fn nextafter<T: Float, const N: usize>(from: Batch<T, N>, to: Batch<T, N>) -> Batch<T, N> {
    generic::nextafter(from, to)
}

/// 逐元素判断是否为 NaN。
pub fn isnan<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    generic::isnan(a)
}

/// 逐元素判断是否为 ±inf。
pub fn isinf<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    generic::isinf(a)
}

/// 逐元素判断是否为有限值。
pub fn isfinite<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    generic::isfinite(a)
}

/// 逐元素判断是否为有限整数。
pub fn is_flint<T: Float, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    generic::is_flint(a)
}

/// 逐元素按位与。
pub fn bitwise_and<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::bitwise_and(a, b)
}

/// 逐元素按位或。
pub fn bitwise_or<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::bitwise_or(a, b)
}

/// 逐元素按位异或。
pub fn bitwise_xor<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::bitwise_xor(a, b)
}

/// 逐元素按位取反。
pub fn bitwise_not<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::bitwise_not(a)
}

/// 逐元素 `a & !b`。
pub fn bitwise_andnot<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::bitwise_andnot(a, b)
}

/// 自然指数 `e^a`, 与 xsimd 的 common `exp` 同式。
pub fn exp<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::exp(a)
}

/// 2 的幂 `2^a`, 与 xsimd 的 common `exp2` 同式。
pub fn exp2<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::exp2(a)
}

/// 自然对数, 与 xsimd 的 common `log` 同式。
pub fn log<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::log(a)
}

/// 以 2 为底的对数, 与 xsimd 的 common `log2` 同式。
pub fn log2<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::log2(a)
}

/// 以 10 为底的对数, 与 xsimd 的 common `log10` 同式。
pub fn log10<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::log10(a)
}

/// `10^a`, 与 xsimd 的 common `exp10` 同式。
pub fn exp10<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::exp10(a)
}

/// `e^a - 1`, 小值不丢精度; 与 xsimd 的 common `expm1` 同式。
pub fn expm1<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::expm1(a)
}

/// `ln(1 + a)`, 小量不丢精度; 与 xsimd 的 common `log1p` 同式。
pub fn log1p<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::log1p(a)
}

/// 拆成 `(尾数, 指数)`; 0 的指数与尾数都是 0。
pub fn frexp<T: Float, const N: usize>(a: Batch<T, N>) -> (Batch<T, N>, [T::Exp; N]) {
    generic::frexp(a)
}

/// 逐元素乘上 `2^e`。
pub fn ldexp<T: Float, const N: usize>(a: Batch<T, N>, e: [T::Exp; N]) -> Batch<T, N> {
    generic::ldexp(a, e)
}

/// 立方根, 与 xsimd 的 common `cbrt` 同式。
pub fn cbrt<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::cbrt(a)
}

/// `a^b`, 与 xsimd 的 common `pow` 同式。
pub fn pow<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::pow(a, b)
}

/// 正弦, 与 xsimd 的 common `sin` 同式 (含 fdlibm 大参数归约)。
pub fn sin<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::sin(a)
}

/// 余弦, 与 xsimd 的 common `cos` 同式。
pub fn cos<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::cos(a)
}

/// 正切, 与 xsimd 的 common `tan` 同式。
pub fn tan<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::tan(a)
}

/// 同时算正弦与余弦, 与 xsimd 的 common `sincos` 同式。
pub fn sincos<T: Float, const N: usize>(a: Batch<T, N>) -> (Batch<T, N>, Batch<T, N>) {
    generic::sincos(a)
}

/// 反正弦, 与 xsimd 的 common `asin` 同式。
pub fn asin<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::asin(a)
}

/// 反余弦, 与 xsimd 的 common `acos` 同式。
pub fn acos<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::acos(a)
}

/// 反正切, 与 xsimd 的 common `atan` 同式。
pub fn atan<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::atan(a)
}

/// 两参数反正切, 与 xsimd 的 common `atan2` 同式。
pub fn atan2<T: Float, const N: usize>(y: Batch<T, N>, x: Batch<T, N>) -> Batch<T, N> {
    generic::atan2(y, x)
}

/// 双曲正弦, 与 xsimd 的 common `sinh` 同式。
pub fn sinh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::sinh(a)
}

/// 双曲余弦, 与 xsimd 的 common `cosh` 同式。
pub fn cosh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::cosh(a)
}

/// 双曲正切, 与 xsimd 的 common `tanh` 同式。
pub fn tanh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::tanh(a)
}

/// 反双曲正弦, 与 xsimd 的 common `asinh` 同式。
pub fn asinh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::asinh(a)
}

/// 反双曲余弦, 与 xsimd 的 common `acosh` 同式。
pub fn acosh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::acosh(a)
}

/// 反双曲正切, 与 xsimd 的 common `atanh` 同式。
pub fn atanh<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::atanh(a)
}

/// 误差函数, 与 xsimd 的 common `erf` 同式。
pub fn erf<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::erf(a)
}

/// 互补误差函数, 与 xsimd 的 common `erfc` 同式。
pub fn erfc<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::erfc(a)
}

/// 伽马函数的对数, 与 xsimd 的 common `lgamma` 同式。
pub fn lgamma<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::lgamma(a)
}

/// 伽马函数, 与 xsimd 的 common `tgamma` 同式。
pub fn tgamma<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::tgamma(a)
}

/// 逐 lane 左移 `n` 位。
pub fn shl<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    generic::shl(a, n)
}

/// 逐 lane 右移 `n` 位 (有符号算术右移)。
pub fn shr<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    generic::shr(a, n)
}

/// 逐 lane 左移, 位移量逐 lane 给出。
pub fn shl_var<T: Int, const N: usize>(a: Batch<T, N>, counts: [u32; N]) -> Batch<T, N> {
    generic::shl_var(a, counts)
}

/// 逐 lane 右移, 位移量逐 lane 给出。
pub fn shr_var<T: Int, const N: usize>(a: Batch<T, N>, counts: [u32; N]) -> Batch<T, N> {
    generic::shr_var(a, counts)
}

/// 逐 lane 循环左移 `n` 位。
pub fn rotl<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    generic::rotl(a, n)
}

/// 逐 lane 循环右移 `n` 位。
pub fn rotr<T: Int, const N: usize>(a: Batch<T, N>, n: u32) -> Batch<T, N> {
    generic::rotr(a, n)
}

/// 逐 lane 置位数。
pub fn popcount<T: Int, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    generic::popcount(a)
}

/// 饱和加法 (浮点退化为普通加法)。
pub fn sadd<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::sadd(a, b)
}

/// 饱和减法 (浮点退化为普通减法)。
pub fn ssub<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::ssub(a, b)
}

/// 向下取整的平均值。
pub fn avg<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::avg(a, b)
}

/// 四舍五入的平均值。
pub fn avgr<T: Scalar, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::avgr(a, b)
}

/// 全宽乘积取高半。
pub fn mul_hi<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::mul_hi(a, b)
}

/// 全宽乘积取低半。
pub fn mul_lo<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::mul_lo(a, b)
}

/// 把一个标量广播成整个批次。
pub fn splat<T: Copy, const N: usize>(value: T) -> Batch<T, N> {
    [value; N]
}

/// 广播 (与 [`splat`] 同义, 对应 xsimd 的 `broadcast`)。
pub fn broadcast<T: Copy, const N: usize>(value: T) -> Batch<T, N> {
    [value; N]
}

/// 非对齐读: 从等长数组拷一份。
pub fn load<T: Copy, const N: usize>(src: &[T; N]) -> Batch<T, N> {
    *src
}

/// 非对齐读 (显式别名)。
pub fn load_unaligned<T: Copy, const N: usize>(src: &[T; N]) -> Batch<T, N> {
    *src
}

/// 对齐读; Rust 的数组天然对齐, 与 [`load`] 同义。
pub fn load_aligned<T: Copy, const N: usize>(src: &[T; N]) -> Batch<T, N> {
    *src
}

/// 非对齐写。
pub fn store<T: Copy, const N: usize>(dst: &mut [T; N], v: Batch<T, N>) {
    *dst = v;
}

/// 非对齐写 (显式别名)。
pub fn store_unaligned<T: Copy, const N: usize>(dst: &mut [T; N], v: Batch<T, N>) {
    *dst = v;
}

/// 对齐写; 与 [`store`] 同义。
pub fn store_aligned<T: Copy, const N: usize>(dst: &mut [T; N], v: Batch<T, N>) {
    *dst = v;
}

/// 掩码是否全为真。
pub fn all<const N: usize>(mask: Mask<N>) -> bool {
    mask.iter().all(|v| *v)
}

/// 掩码是否有任一为真。
pub fn any<const N: usize>(mask: Mask<N>) -> bool {
    mask.iter().any(|v| *v)
}

/// 掩码是否全为假。
pub fn none<const N: usize>(mask: Mask<N>) -> bool {
    !any(mask)
}

/// 掩码中为真的 lane 数。
pub fn count<const N: usize>(mask: Mask<N>) -> usize {
    mask.iter().filter(|v| **v).count()
}

/// 整批向左循环移 `m` 个 lane。
pub fn rotate_left<T: Copy, const N: usize>(a: Batch<T, N>, m: usize) -> Batch<T, N> {
    let m = m % N;
    core::array::from_fn(|i| a[(i + m) % N])
}

/// 整批向右循环移 `m` 个 lane。
pub fn rotate_right<T: Copy, const N: usize>(a: Batch<T, N>, m: usize) -> Batch<T, N> {
    let m = m % N;
    core::array::from_fn(|i| a[(i + N - m) % N])
}

/// 数值转换: 浮点转整数向零截断, 越界与 NaN 取该类型最小值 (无符号取 0)。
pub trait Cast<U>: Copy {
    /// 转换成 `U`。
    fn cast_to(self) -> U;
}

fn float_to_i32(x: f32) -> i32 {
    let hi = 2147483648.0f32;
    let lo = -2147483648.0f32;
    if x.is_nan() || x >= hi || x < lo {
        i32::MIN
    } else {
        x as i32
    }
}

fn float_to_i64(x: f64) -> i64 {
    let hi = 9223372036854775808.0f64;
    let lo = -9223372036854775808.0f64;
    if x.is_nan() || x >= hi || x < lo {
        i64::MIN
    } else {
        x as i64
    }
}

impl Cast<i32> for f32 {
    fn cast_to(self) -> i32 {
        float_to_i32(self)
    }
}

impl Cast<i64> for f64 {
    fn cast_to(self) -> i64 {
        float_to_i64(self)
    }
}

impl Cast<f32> for i32 {
    fn cast_to(self) -> f32 {
        self as f32
    }
}

impl Cast<f64> for i64 {
    fn cast_to(self) -> f64 {
        self as f64
    }
}

impl Cast<f64> for f32 {
    fn cast_to(self) -> f64 {
        self as f64
    }
}

impl Cast<f32> for f64 {
    fn cast_to(self) -> f32 {
        self as f32
    }
}

impl Cast<u32> for i32 {
    fn cast_to(self) -> u32 {
        self as u32
    }
}

impl Cast<i32> for u32 {
    fn cast_to(self) -> i32 {
        self as i32
    }
}

impl Cast<u64> for i64 {
    fn cast_to(self) -> u64 {
        self as u64
    }
}

impl Cast<i64> for u64 {
    fn cast_to(self) -> i64 {
        self as i64
    }
}

impl Cast<u8> for i8 {
    fn cast_to(self) -> u8 {
        self as u8
    }
}

impl Cast<i8> for u8 {
    fn cast_to(self) -> i8 {
        self as i8
    }
}

impl Cast<u16> for i16 {
    fn cast_to(self) -> u16 {
        self as u16
    }
}

impl Cast<i16> for u16 {
    fn cast_to(self) -> i16 {
        self as i16
    }
}

/// 同宽按位重解释。
pub trait Reinterpret<U>: Copy {
    /// 按位重解释成 `U`。
    fn reinterpret(self) -> U;
}

impl Reinterpret<i32> for f32 {
    fn reinterpret(self) -> i32 {
        self.to_bits() as i32
    }
}

impl Reinterpret<u32> for f32 {
    fn reinterpret(self) -> u32 {
        self.to_bits()
    }
}

impl Reinterpret<f32> for i32 {
    fn reinterpret(self) -> f32 {
        f32::from_bits(self as u32)
    }
}

impl Reinterpret<f32> for u32 {
    fn reinterpret(self) -> f32 {
        f32::from_bits(self)
    }
}

impl Reinterpret<i64> for f64 {
    fn reinterpret(self) -> i64 {
        self.to_bits() as i64
    }
}

impl Reinterpret<u64> for f64 {
    fn reinterpret(self) -> u64 {
        self.to_bits()
    }
}

impl Reinterpret<f64> for i64 {
    fn reinterpret(self) -> f64 {
        f64::from_bits(self as u64)
    }
}

impl Reinterpret<f64> for u64 {
    fn reinterpret(self) -> f64 {
        f64::from_bits(self)
    }
}

/// 逐 lane 数值转换。
pub fn batch_cast<T, U, const N: usize>(a: Batch<T, N>) -> Batch<U, N>
where
    T: Cast<U>,
{
    core::array::from_fn(|i| a[i].cast_to())
}

/// 逐 lane 按位重解释 (元素宽度必须相同)。
pub fn bitwise_cast<T, U, const N: usize>(a: Batch<T, N>) -> Batch<U, N>
where
    T: Reinterpret<U>,
{
    core::array::from_fn(|i| a[i].reinterpret())
}

/// 浮点批次转同宽整数 (向零截断; NaN 与越界取最小值)。
pub fn to_int<T: Float, const N: usize>(a: Batch<T, N>) -> [T::Exp; N] {
    T::to_int_batch(a)
}

/// 整数批次转同宽浮点。
pub fn to_float<T: Int, const N: usize>(a: Batch<T, N>) -> [T::F; N] {
    T::to_float_batch(a)
}

/// 平方根倒数的近似值: AVX2 走 `vrsqrtps`, 其它构建退回精确实现。
pub fn rsqrt_approx<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::rsqrt_approx_batch(a)
}

/// 倒数的近似值: AVX2 走 `vrcpps`, 其它构建退回精确实现。
pub fn reciprocal_approx<T: Float, const N: usize>(a: Batch<T, N>) -> Batch<T, N> {
    T::reciprocal_approx_batch(a)
}

/// 点积: 逐 lane 相乘后按 `reduce_add` 的顺序归约。
pub fn dot<T: Float, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> T {
    reduce_add(mul(a, b))
}

/// 平方和, 累加顺序与 [`dot`] 相同。
pub fn sum_squares<T: Float, const N: usize>(a: Batch<T, N>) -> T {
    dot(a, a)
}

/// 欧氏范数。
pub fn norm<T: Float, const N: usize>(a: Batch<T, N>) -> T {
    Float::sqrt(sum_squares(a))
}

/// 取编译期下标 `I` 的 lane。
pub fn get<T: Copy, const N: usize, const I: usize>(a: Batch<T, N>) -> T {
    a[I]
}

/// 返回把编译期下标 `I` 改为 `val` 的副本。
pub fn insert<T: Copy, const N: usize, const I: usize>(a: Batch<T, N>, val: T) -> Batch<T, N> {
    let mut out = a;
    out[I] = val;
    out
}

/// 逐 lane 判断偶数。
pub fn is_even<T: Scalar, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| a[i].is_even())
}

/// 逐 lane 判断奇数。
pub fn is_odd<T: Scalar, const N: usize>(a: Batch<T, N>) -> Mask<N> {
    core::array::from_fn(|i| !a[i].is_even())
}

/// 前导 `false` 的个数。
pub fn countl_zero<const N: usize>(mask: Mask<N>) -> usize {
    mask.iter().take_while(|v| !**v).count()
}

/// 前导 `true` 的个数。
pub fn countl_one<const N: usize>(mask: Mask<N>) -> usize {
    mask.iter().take_while(|v| **v).count()
}

/// 尾部 `false` 的个数。
pub fn countr_zero<const N: usize>(mask: Mask<N>) -> usize {
    mask.iter().rev().take_while(|v| !**v).count()
}

/// 尾部 `true` 的个数。
pub fn countr_one<const N: usize>(mask: Mask<N>) -> usize {
    mask.iter().rev().take_while(|v| **v).count()
}

/// 正无穷批次。
pub fn infinity<T: Float, const N: usize>() -> Batch<T, N> {
    [T::INFINITY; N]
}

/// 整数取余 (向零截断, 与 `%` 一致)。
pub fn rem<T: Int, const N: usize>(a: Batch<T, N>, b: Batch<T, N>) -> Batch<T, N> {
    generic::rem(a, b)
}

/// 整批按字节向左滑 `bytes` 个字节 (低字节补 0)。
pub fn slide_left<T: Int, const N: usize>(x: Batch<T, N>, bytes: usize) -> Batch<T, N> {
    let b = core::mem::size_of::<T>();
    let total = N * b;
    let mut src = [0u8; 512];
    let mut dst = [0u8; 512];
    for i in 0..N {
        x[i].write_ne_bytes(&mut src[i * b..(i + 1) * b]);
    }
    dst[bytes..total].copy_from_slice(&src[..total - bytes]);
    let mut out = [x[0]; N];
    for i in 0..N {
        out[i] = T::read_ne_bytes(&dst[i * b..(i + 1) * b]);
    }
    out
}

/// 整批按字节向右滑 `bytes` 个字节 (高字节补 0)。
pub fn slide_right<T: Int, const N: usize>(x: Batch<T, N>, bytes: usize) -> Batch<T, N> {
    let b = core::mem::size_of::<T>();
    let total = N * b;
    let mut src = [0u8; 512];
    let mut dst = [0u8; 512];
    for i in 0..N {
        x[i].write_ne_bytes(&mut src[i * b..(i + 1) * b]);
    }
    if bytes < total {
        dst[..total - bytes].copy_from_slice(&src[bytes..total]);
    }
    let mut out = [x[0]; N];
    for i in 0..N {
        out[i] = T::read_ne_bytes(&dst[i * b..(i + 1) * b]);
    }
    out
}

/// 按索引取 lane, 索引按 lane 数取模。
pub fn swizzle<T: Scalar, const N: usize>(a: Batch<T, N>, indices: [u32; N]) -> Batch<T, N> {
    T::swizzle_batch(a, indices)
}

/// 原地转置 `N x N` 矩阵。
pub fn transpose<T: Copy, const N: usize>(matrix: &mut [[T; N]; N]) {
    for i in 0..N {
        for j in (i + 1)..N {
            let tmp = matrix[i][j];
            matrix[i][j] = matrix[j][i];
            matrix[j][i] = tmp;
        }
    }
}

/// 低半区交错: `[x0, y0, x1, y1, ...]`。
pub fn zip_lo<T: Copy, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| if i % 2 == 0 { x[i / 2] } else { y[i / 2] })
}

/// 高半区交错: `[x[N/2], y[N/2], ...]`。
pub fn zip_hi<T: Copy, const N: usize>(x: Batch<T, N>, y: Batch<T, N>) -> Batch<T, N> {
    core::array::from_fn(|i| {
        if i % 2 == 0 {
            x[N / 2 + i / 2]
        } else {
            y[N / 2 + i / 2]
        }
    })
}

/// 按掩码把 lane 压到前面, 其余补 0。
pub fn compress<T: Copy + Default, const N: usize>(x: Batch<T, N>, mask: Mask<N>) -> Batch<T, N> {
    let mut out = [T::default(); N];
    let mut j = 0;
    for i in 0..N {
        if mask[i] {
            out[j] = x[i];
            j += 1;
        }
    }
    out
}

/// 把前几个 lane 依次放进掩码选中的槽位, 其余补 0。
pub fn expand<T: Copy + Default, const N: usize>(x: Batch<T, N>, mask: Mask<N>) -> Batch<T, N> {
    let mut out = [T::default(); N];
    let mut j = 0;
    for i in 0..N {
        if mask[i] {
            out[i] = x[j];
            j += 1;
        }
    }
    out
}

/// 归约求和, 累加顺序见 [`Float::reduce_add`]。
pub fn reduce_add<T: Scalar, const N: usize>(a: Batch<T, N>) -> T {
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
                    "{op} i={i} k={k} a={:08x} got={:08x} want={:08x}",
                    batch32(&s, i)[k].to_bits(),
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
            let b0 = batch32(&s, i);
            let b1 = batch32(&s, (i * 5 + 3) % 8);
            let got = f(b0, b1);
            for k in 0..8 {
                assert!(
                    same32(got[k], w[k]),
                    "{op} i={i} k={k} a={:08x} b={:08x} got={:08x} want={:08x}",
                    b0[k].to_bits(),
                    b1[k].to_bits(),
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
                    "{op} i={i} k={k} a={:08x} got={:08x} want={:08x}",
                    a[k].to_bits(),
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
            let b0 = batch32(&s, i);
            let b1 = batch32(&s, (i * 5 + 3) % 8);
            let got = f(b0, b1);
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

    fn check_clip32() {
        let s = corpus32();
        let want = want32("clip");
        assert_eq!(want.len(), 8);
        for (i, w) in want.iter().enumerate() {
            let got = clip(
                batch32(&s, i),
                batch32(&s, (i * 5 + 3) % 8),
                batch32(&s, (i * 7 + 1) % 8),
            );
            for k in 0..8 {
                assert!(same32(got[k], w[k]), "clip i={i} k={k}");
            }
        }
    }

    fn check_clip64() {
        let s = corpus64();
        let want = want64("clip");
        assert_eq!(want.len(), 16);
        for (i, w) in want.iter().enumerate() {
            let got = clip(
                batch64(&s, i),
                batch64(&s, (i * 5 + 3) % 16),
                batch64(&s, (i * 7 + 1) % 16),
            );
            for k in 0..4 {
                assert!(same64(got[k], w[k]), "clip i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_incr_decr() {
        check_un32("incr", incr::<f32, 8>);
        check_un32("decr", decr::<f32, 8>);
        check_un64("incr", incr::<f64, 4>);
        check_un64("decr", decr::<f64, 4>);
    }

    #[test]
    fn golden_incr_decr_if() {
        let s = corpus32();
        for op in ["incr_if", "decr_if"] {
            let want = want32(op);
            assert_eq!(want.len(), 8, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch32(&s, i);
                let b = batch32(&s, (i * 5 + 3) % 8);
                let cond = lt(a, b);
                let got = if op == "incr_if" {
                    incr_if(a, cond)
                } else {
                    decr_if(a, cond)
                };
                for k in 0..8 {
                    assert!(same32(got[k], w[k]), "{op} i={i} k={k}");
                }
            }
        }

        let s = corpus64();
        for op in ["incr_if", "decr_if"] {
            let want = want64(op);
            assert_eq!(want.len(), 16, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch64(&s, i);
                let b = batch64(&s, (i * 5 + 3) % 16);
                let cond = lt(a, b);
                let got = if op == "incr_if" {
                    incr_if(a, cond)
                } else {
                    decr_if(a, cond)
                };
                for k in 0..4 {
                    assert!(same64(got[k], w[k]), "{op} i={i} k={k}");
                }
            }
        }
    }

    #[test]
    fn golden_fma_family() {
        check_tri32("fms", fms::<f32, 8>);
        check_tri32("fnma", fnma::<f32, 8>);
        check_tri32("fnms", fnms::<f32, 8>);
        check_tri32("fmas", fmas::<f32, 8>);
        check_tri64("fms", fms::<f64, 4>);
        check_tri64("fnma", fnma::<f64, 4>);
        check_tri64("fnms", fnms::<f64, 4>);
        check_tri64("fmas", fmas::<f64, 4>);
    }

    #[test]
    fn golden_clip() {
        check_clip32();
        check_clip64();
    }

    #[test]
    fn exact_reciprocal_rsqrt() {
        let a: [f32; 8] = [1.0, 4.0, 16.0, 64.0, 0.25, 2.0, 0.5, 8.0];
        let r = rsqrt(a);
        let q = reciprocal(a);
        for k in 0..8 {
            assert_eq!(r[k], 1.0 / a[k].sqrt(), "rsqrt k={k}");
            assert_eq!(q[k], 1.0 / a[k], "reciprocal k={k}");
        }

        let a: [f64; 4] = [1.0, 4.0, 16.0, 64.0];
        let r = rsqrt(a);
        let q = reciprocal(a);
        for k in 0..4 {
            assert_eq!(r[k], 1.0 / a[k].sqrt(), "rsqrt k={k}");
            assert_eq!(q[k], 1.0 / a[k], "reciprocal k={k}");
        }
    }

    fn check_reduce32(op: &str, f: fn([f32; 8]) -> f32) {
        let s = corpus32();
        let want = want32_scalar(op);
        assert_eq!(want.len(), 8, "{op}");
        for (i, &w) in want.iter().enumerate() {
            let got = f(batch32(&s, i));
            assert!(
                same32(got, w),
                "{op} f32 i={i} got={:08x} want={:08x}",
                got.to_bits(),
                w
            );
        }
    }

    fn check_reduce64(op: &str, f: fn([f64; 4]) -> f64) {
        let s = corpus64();
        let want = want64_scalar(op);
        assert_eq!(want.len(), 16, "{op}");
        for (i, &w) in want.iter().enumerate() {
            let got = f(batch64(&s, i));
            assert!(
                same64(got, w),
                "{op} f64 i={i} got={:016x} want={:016x}",
                got.to_bits(),
                w
            );
        }
    }

    #[test]
    fn golden_rounding() {
        for op in ["floor", "ceil", "trunc", "round", "nearbyint", "rint"] {
            check_un32(
                op,
                match op {
                    "floor" => floor::<f32, 8>,
                    "ceil" => ceil::<f32, 8>,
                    "trunc" => trunc::<f32, 8>,
                    "round" => round::<f32, 8>,
                    "nearbyint" => nearbyint::<f32, 8>,
                    _ => rint::<f32, 8>,
                },
            );
        }
        for op in ["floor", "ceil", "trunc", "round", "nearbyint", "rint"] {
            check_un64(
                op,
                match op {
                    "floor" => floor::<f64, 4>,
                    "ceil" => ceil::<f64, 4>,
                    "trunc" => trunc::<f64, 4>,
                    "round" => round::<f64, 4>,
                    "nearbyint" => nearbyint::<f64, 4>,
                    _ => rint::<f64, 4>,
                },
            );
        }
    }

    #[test]
    fn golden_sign() {
        check_un32("sign", sign::<f32, 8>);
        check_un32("signnz", signnz::<f32, 8>);
        check_un32("bitofsign", bitofsign::<f32, 8>);
        check_bin32("copysign", copysign::<f32, 8>);
        check_un64("sign", sign::<f64, 4>);
        check_un64("signnz", signnz::<f64, 4>);
        check_un64("bitofsign", bitofsign::<f64, 4>);
        check_bin64("copysign", copysign::<f64, 4>);
    }

    #[test]
    fn golden_reduce_other() {
        check_reduce32("reduce_mul", reduce_mul::<f32, 8>);
        check_reduce32("reduce_min", reduce_min::<f32, 8>);
        check_reduce32("reduce_max", reduce_max::<f32, 8>);
        check_reduce64("reduce_mul", reduce_mul::<f64, 4>);
        check_reduce64("reduce_min", reduce_min::<f64, 4>);
        check_reduce64("reduce_max", reduce_max::<f64, 4>);
    }

    #[test]
    fn golden_more_binary() {
        for op in ["hypot", "fdim", "fmod", "remainder", "nextafter"] {
            check_bin32(
                op,
                match op {
                    "hypot" => hypot::<f32, 8>,
                    "fdim" => fdim::<f32, 8>,
                    "fmod" => fmod::<f32, 8>,
                    "remainder" => remainder::<f32, 8>,
                    _ => nextafter::<f32, 8>,
                },
            );
            check_bin64(
                op,
                match op {
                    "hypot" => hypot::<f64, 4>,
                    "fdim" => fdim::<f64, 4>,
                    "fmod" => fmod::<f64, 4>,
                    "remainder" => remainder::<f64, 4>,
                    _ => nextafter::<f64, 4>,
                },
            );
        }
    }

    fn check_mask_un32(op: &str, f: fn([f32; 8]) -> [bool; 8]) {
        let s = corpus32();
        let want = want_mask(op, "f32");
        assert_eq!(want.len(), 8, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch32(&s, i));
            for k in 0..8 {
                assert_eq!(got[k], w[k], "{op} i={i} k={k}");
            }
        }
    }

    fn check_mask_un64(op: &str, f: fn([f64; 4]) -> [bool; 4]) {
        let s = corpus64();
        let want = want_mask(op, "f64");
        assert_eq!(want.len(), 16, "{op}");
        for (i, w) in want.iter().enumerate() {
            let got = f(batch64(&s, i));
            for k in 0..4 {
                assert_eq!(got[k], w[k], "{op} i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_predicates() {
        for op in ["isnan", "isinf", "isfinite", "is_flint"] {
            check_mask_un32(
                op,
                match op {
                    "isnan" => isnan::<f32, 8>,
                    "isinf" => isinf::<f32, 8>,
                    "isfinite" => isfinite::<f32, 8>,
                    _ => is_flint::<f32, 8>,
                },
            );
            check_mask_un64(
                op,
                match op {
                    "isnan" => isnan::<f64, 4>,
                    "isinf" => isinf::<f64, 4>,
                    "isfinite" => isfinite::<f64, 4>,
                    _ => is_flint::<f64, 4>,
                },
            );
        }
    }

    #[test]
    fn golden_bitwise() {
        for op in ["bitand", "bitor", "bitxor", "bitandnot"] {
            check_bin32(
                op,
                match op {
                    "bitand" => bitwise_and::<f32, 8>,
                    "bitor" => bitwise_or::<f32, 8>,
                    "bitxor" => bitwise_xor::<f32, 8>,
                    _ => bitwise_andnot::<f32, 8>,
                },
            );
            check_bin64(
                op,
                match op {
                    "bitand" => bitwise_and::<f64, 4>,
                    "bitor" => bitwise_or::<f64, 4>,
                    "bitxor" => bitwise_xor::<f64, 4>,
                    _ => bitwise_andnot::<f64, 4>,
                },
            );
        }
        check_un32("bitnot", bitwise_not::<f32, 8>);
        check_un64("bitnot", bitwise_not::<f64, 4>);
    }

    #[test]
    fn golden_exp() {
        check_un32("exp", exp::<f32, 8>);
        check_un32("exp2", exp2::<f32, 8>);
        check_un64("exp", exp::<f64, 4>);
        check_un64("exp2", exp2::<f64, 4>);
    }

    #[test]
    fn golden_log() {
        check_un32("log", log::<f32, 8>);
        check_un64("log", log::<f64, 4>);
    }

    #[test]
    fn golden_log2() {
        check_un32("log2", log2::<f32, 8>);
        check_un64("log2", log2::<f64, 4>);
    }

    #[test]
    fn golden_log10() {
        check_un32("log10", log10::<f32, 8>);
        check_un64("log10", log10::<f64, 4>);
    }

    #[test]
    fn golden_exp10() {
        check_un32("exp10", exp10::<f32, 8>);
        check_un64("exp10", exp10::<f64, 4>);
    }

    #[test]
    fn golden_expm1() {
        check_un32("expm1", expm1::<f32, 8>);
        check_un64("expm1", expm1::<f64, 4>);
    }

    #[test]
    fn golden_log1p() {
        check_un32("log1p", log1p::<f32, 8>);
        check_un64("log1p", log1p::<f64, 4>);
    }

    #[test]
    fn golden_frexp_ldexp() {
        let s = corpus32();
        let want_frac = want32("frexp_frac");
        let want_exp = want32("frexp_exp");
        let want_ld = want32("ldexp");
        assert_eq!(want_frac.len(), 8);
        for i in 0..8 {
            let a = batch32(&s, i);
            let (frac, exp) = frexp(a);
            for k in 0..8 {
                assert!(same32(frac[k], want_frac[i][k]), "frexp_frac i={i} k={k}");
                assert_eq!(exp[k] as u32, want_exp[i][k], "frexp_exp i={i} k={k}");
            }
            let e: [i32; 8] = core::array::from_fn(|k| (((k * 5 + 1) % 21) as i32) - 10);
            let back = ldexp(a, e);
            for k in 0..8 {
                assert!(same32(back[k], want_ld[i][k]), "ldexp i={i} k={k}");
            }
        }

        let s = corpus64();
        let want_frac = want64("frexp_frac");
        let want_exp = want64("frexp_exp");
        let want_ld = want64("ldexp");
        assert_eq!(want_frac.len(), 16);
        for i in 0..16 {
            let a = batch64(&s, i);
            let (frac, exp) = frexp(a);
            for k in 0..4 {
                assert!(same64(frac[k], want_frac[i][k]), "frexp_frac i={i} k={k}");
                assert_eq!(exp[k] as u64, want_exp[i][k], "frexp_exp i={i} k={k}");
            }
            let e: [i64; 4] = core::array::from_fn(|k| (((k * 5 + 1) % 21) as i64) - 10);
            let back = ldexp(a, e);
            for k in 0..4 {
                assert!(same64(back[k], want_ld[i][k]), "ldexp i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_cbrt() {
        check_un32("cbrt", cbrt::<f32, 8>);
        check_un64("cbrt", cbrt::<f64, 4>);
    }

    #[test]
    fn golden_pow() {
        check_bin32("pow", pow::<f32, 8>);
        check_bin64("pow", pow::<f64, 4>);
    }

    #[test]
    fn golden_trig() {
        check_un32("sin", sin::<f32, 8>);
        check_un32("cos", cos::<f32, 8>);
        check_un64("sin", sin::<f64, 4>);
        check_un64("cos", cos::<f64, 4>);
    }

    fn check_sincos32() {
        let s = corpus32();
        let want_sin = want32("sincos_sin");
        let want_cos = want32("sincos_cos");
        assert_eq!(want_sin.len(), 8);
        for (i, w) in want_sin.iter().enumerate() {
            let (sin, cos) = sincos(batch32(&s, i));
            for k in 0..8 {
                assert!(same32(sin[k], w[k]), "sincos_sin i={i} k={k}");
                assert!(same32(cos[k], want_cos[i][k]), "sincos_cos i={i} k={k}");
            }
        }
    }

    fn check_sincos64() {
        let s = corpus64();
        let want_sin = want64("sincos_sin");
        let want_cos = want64("sincos_cos");
        assert_eq!(want_sin.len(), 16);
        for (i, w) in want_sin.iter().enumerate() {
            let (sin, cos) = sincos(batch64(&s, i));
            for k in 0..4 {
                assert!(same64(sin[k], w[k]), "sincos_sin i={i} k={k}");
                assert!(same64(cos[k], want_cos[i][k]), "sincos_cos i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_tan_sincos() {
        check_un32("tan", tan::<f32, 8>);
        check_un64("tan", tan::<f64, 4>);
        check_sincos32();
        check_sincos64();
    }

    #[test]
    fn golden_inverse_trig() {
        check_un32("asin", asin::<f32, 8>);
        check_un32("acos", acos::<f32, 8>);
        check_un32("atan", atan::<f32, 8>);
        check_bin32("atan2", atan2::<f32, 8>);
        check_un64("asin", asin::<f64, 4>);
        check_un64("acos", acos::<f64, 4>);
        check_un64("atan", atan::<f64, 4>);
        check_bin64("atan2", atan2::<f64, 4>);
    }

    #[test]
    fn golden_hyperbolic() {
        check_un32("sinh", sinh::<f32, 8>);
        check_un32("cosh", cosh::<f32, 8>);
        check_un32("tanh", tanh::<f32, 8>);
        check_un64("sinh", sinh::<f64, 4>);
        check_un64("cosh", cosh::<f64, 4>);
        check_un64("tanh", tanh::<f64, 4>);
    }

    #[test]
    fn golden_inverse_hyperbolic() {
        check_un32("asinh", asinh::<f32, 8>);
        check_un32("acosh", acosh::<f32, 8>);
        check_un32("atanh", atanh::<f32, 8>);
        check_un64("asinh", asinh::<f64, 4>);
        check_un64("acosh", acosh::<f64, 4>);
        check_un64("atanh", atanh::<f64, 4>);
    }

    #[test]
    fn golden_erf() {
        check_un32("erf", erf::<f32, 8>);
        check_un32("erfc", erfc::<f32, 8>);
        check_un64("erf", erf::<f64, 4>);
        check_un64("erfc", erfc::<f64, 4>);
    }

    #[test]
    fn golden_lgamma() {
        check_un32("lgamma", lgamma::<f32, 8>);

        // 生成器对 f64 的 lgamma 会跳过含 x < -34 的整批 (参考实现那边不收敛).
        let s = corpus64();
        let want = want64("lgamma");
        let mut w = 0;
        for i in 0..16 {
            let a = batch64(&s, i);
            if a.iter().any(|v| *v < -34.0) {
                continue;
            }
            let got = lgamma(a);
            let expect = want[w];
            w += 1;
            for k in 0..4 {
                assert!(
                    same64(got[k], expect[k]),
                    "lgamma f64 i={i} k={k} got={:016x} want={:016x}",
                    got[k].to_bits(),
                    expect[k]
                );
            }
        }
        assert_eq!(w, want.len());
    }

    #[test]
    fn golden_tgamma() {
        // 生成器对 |x| > 10000 的整批跳过 (参考实现会挂起), 这里按同样判定取参考行.
        let s = corpus32();
        let want = want32("tgamma");
        let mut w = 0;
        for i in 0..8 {
            let a = batch32(&s, i);
            if a.iter().any(|v| *v > 10000.0) {
                continue;
            }
            let got = tgamma(a);
            let expect = want[w];
            w += 1;
            for k in 0..8 {
                assert!(
                    same32(got[k], expect[k]),
                    "tgamma f32 i={i} k={k} got={:08x} want={:08x}",
                    got[k].to_bits(),
                    expect[k]
                );
            }
        }
        assert_eq!(w, want.len());

        let s = corpus64();
        let want = want64("tgamma");
        let mut w = 0;
        for i in 0..16 {
            let a = batch64(&s, i);
            if a.iter().any(|v| *v > 10000.0) {
                continue;
            }
            let got = tgamma(a);
            let expect = want[w];
            w += 1;
            for k in 0..4 {
                assert!(
                    same64(got[k], expect[k]),
                    "tgamma f64 i={i} k={k} got={:016x} want={:016x}",
                    got[k].to_bits(),
                    expect[k]
                );
            }
        }
        assert_eq!(w, want.len());
    }

    fn corpus_i32() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0,
            1,
            0xffff_ffff,
            0x7fff_ffff,
            0x8000_0000,
            0x7fff_fffe,
            0x8000_0001,
            2,
            0xffff_fffe,
            0x4000_0000,
            0xc000_0000,
            0x0001_0000,
            0xffff_0000,
            0x5555_5555,
            0xaaaa_aaaa,
            0x7fff_0000,
            0x8001_0000,
            3,
            0xffff_fffd,
            0x1234_5678,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (4 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn corpus_u32() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0,
            1,
            2,
            3,
            0xffff_ffff,
            0xffff_fffe,
            0x7fff_ffff,
            0x8000_0000,
            0x0001_0000,
            0xffff_0000,
            0x5555_5555,
            0xaaaa_aaaa,
            0x4000_0000,
            0xc000_0000,
            0x1234_5678,
            0x7fff_0000,
            0x8001_0000,
            4,
            0x00ff_ffff,
            0x0100_0000,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (4 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn batch_i32(s: &[u32; 64], i: usize) -> [i32; 8] {
        core::array::from_fn(|k| s[i * 8 + k] as i32)
    }

    fn batch_u32(s: &[u32; 64], i: usize) -> [u32; 8] {
        core::array::from_fn(|k| s[i * 8 + k])
    }

    fn want_bits32(op: &str, typ: &str) -> Vec<[u32; 8]> {
        let prefix = format!("{op} {typ} 8 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| {
                let mut it = l.split_whitespace().skip(3);
                core::array::from_fn(|_| u32::from_str_radix(it.next().unwrap(), 16).unwrap())
            })
            .collect()
    }

    fn want_bits32_scalar(op: &str, typ: &str) -> Vec<u32> {
        let prefix = format!("{op} {typ} 1 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| u32::from_str_radix(l.split_whitespace().nth(3).unwrap(), 16).unwrap())
            .collect()
    }

    #[test]
    fn golden_int32() {
        let s = corpus_i32();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits32(op, "i32");
            assert_eq!(want.len(), 8, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let b = batch_i32(&s, (i * 5 + 3) % 8);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }

        // 除数为 0 的 lane 按生成器的约定换成 1.
        let want = want_bits32("div", "i32");
        for (i, w) in want.iter().enumerate() {
            let a = batch_i32(&s, i);
            let b = batch_i32(&s, (i * 5 + 3) % 8);
            let d: [i32; 8] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..8 {
                assert_eq!(got[k] as u32, w[k], "div i32 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits32(op, "i32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits32_scalar(op, "i32");
            assert_eq!(want.len(), 8, "{op}");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!(got as u32, w, "{op} i32 i={i}");
            }
        }

        let s = corpus_u32();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits32(op, "u32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let b = batch_u32(&s, (i * 5 + 3) % 8);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }

        let want = want_bits32("div", "u32");
        for (i, w) in want.iter().enumerate() {
            let a = batch_u32(&s, i);
            let b = batch_u32(&s, (i * 5 + 3) % 8);
            let d: [u32; 8] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..8 {
                assert_eq!(got[k], w[k], "div u32 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits32(op, "u32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits32_scalar(op, "u32");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!(got, w, "{op} u32 i={i}");
            }
        }
    }

    #[test]
    fn golden_int_bits() {
        let s = corpus_i32();
        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits32(op, "i32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits32(op, "i32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let c = batch_i32(&s, (i * 5 + 3) % 8);
                let counts: [u32; 8] = core::array::from_fn(|k| (c[k] as u32) & 31);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }

        let s = corpus_u32();
        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits32(op, "u32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits32(op, "u32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let c = batch_u32(&s, (i * 5 + 3) % 8);
                let counts: [u32; 8] = core::array::from_fn(|k| c[k] & 31);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }

        let want = want_bits32("popcount", "u32");
        for (i, w) in want.iter().enumerate() {
            let got = popcount(batch_u32(&s, i));
            for k in 0..8 {
                assert_eq!(got[k], w[k], "popcount u32 i={i} k={k}");
            }
        }
    }

    #[test]
    fn golden_int_saturating() {
        let s = corpus_i32();
        for op in ["sadd", "ssub", "avg", "avgr", "mul_hi", "mul_lo"] {
            let want = want_bits32(op, "i32");
            assert_eq!(want.len(), 8, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let b = batch_i32(&s, (i * 5 + 3) % 8);
                let got = match op {
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    "avgr" => avgr(a, b),
                    "mul_hi" => mul_hi(a, b),
                    _ => mul_lo(a, b),
                };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }

        let s = corpus_u32();
        for op in ["sadd", "ssub", "avg", "avgr", "mul_hi", "mul_lo"] {
            let want = want_bits32(op, "u32");
            assert_eq!(want.len(), 8, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let b = batch_u32(&s, (i * 5 + 3) % 8);
                let got = match op {
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    "avgr" => avgr(a, b),
                    "mul_hi" => mul_hi(a, b),
                    _ => mul_lo(a, b),
                };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }
    }

    fn want_bits64(op: &str, typ: &str) -> Vec<[u64; 4]> {
        let prefix = format!("{op} {typ} 4 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| {
                let mut it = l.split_whitespace().skip(3);
                core::array::from_fn(|_| u64::from_str_radix(it.next().unwrap(), 16).unwrap())
            })
            .collect()
    }

    fn want_bits64_scalar(op: &str, typ: &str) -> Vec<u64> {
        let prefix = format!("{op} {typ} 1 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| u64::from_str_radix(l.split_whitespace().nth(3).unwrap(), 16).unwrap())
            .collect()
    }

    fn corpus_i64() -> [u64; 64] {
        const EDGES: [u64; 20] = [
            0,
            0x1,
            0xffffffffffffffff,
            0x7fffffffffffffff,
            0x8000000000000000,
            0x7ffffffffffffffe,
            0x8000000000000001,
            0x2,
            0xfffffffffffffffe,
            0x4000000000000000,
            0xc000000000000000,
            0x100000000,
            0xffffffff00000000,
            0x5555555555555555,
            0xaaaaaaaaaaaaaaaa,
            0x3,
            0xffffffff,
            0xffffffff00000001,
            0x123456789abcdef,
            0xfedcba9876543210,
        ];
        let mut out = [0u64; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (8 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state);
        }
        out
    }

    fn batch_i64(s: &[u64; 64], i: usize) -> [i64; 4] {
        core::array::from_fn(|k| s[i * 4 + k] as i64)
    }

    #[test]
    fn golden_corpus_i64() {
        let s = corpus_i64();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits64(op, "i64");
            assert_eq!(want.len(), 16, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let b = batch_i64(&s, (i * 5 + 3) % 16);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..4 {
                    assert_eq!(got[k] as u64, w[k], "{op} i64 i={i} k={k}");
                }
            }
        }

        let want = want_bits64("div", "i64");
        for (i, w) in want.iter().enumerate() {
            let a = batch_i64(&s, i);
            let b = batch_i64(&s, (i * 5 + 3) % 16);
            let d: [i64; 4] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..4 {
                assert_eq!(got[k] as u64, w[k], "div i64 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits64(op, "i64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..4 {
                    assert_eq!(got[k] as u64, w[k], "{op} i64 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits64_scalar(op, "i64");
            assert_eq!(want.len(), 16, "{op}");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!(got as u64, w, "{op} i64 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits64(op, "i64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..4 {
                    assert_eq!(got[k] as u64, w[k], "{op} i64 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits64(op, "i64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let c = batch_i64(&s, (i * 5 + 3) % 16);
                let counts: [u32; 4] = core::array::from_fn(|k| (c[k] & 63) as u32);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..4 {
                    assert_eq!(got[k] as u64, w[k], "{op} i64 i={i} k={k}");
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits64(op, "i64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i64(&s, i);
                let b = batch_i64(&s, (i * 5 + 3) % 16);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..4 {
                    assert_eq!(got[k] as u64, w[k], "{op} i64 i={i} k={k}");
                }
            }
        }
    }

    fn corpus_u64() -> [u64; 64] {
        const EDGES: [u64; 20] = [
            0,
            0x1,
            0x2,
            0x3,
            0xffffffffffffffff,
            0xfffffffffffffffe,
            0x7fffffffffffffff,
            0x8000000000000000,
            0x100000000,
            0xffffffff00000000,
            0x5555555555555555,
            0xaaaaaaaaaaaaaaaa,
            0x4000000000000000,
            0xc000000000000000,
            0x123456789abcdef,
            0xfedcba9876543210,
            0xffffffff,
            0xffffffff00000001,
            0x4,
            0x100000000,
        ];
        let mut out = [0u64; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (8 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state);
        }
        out
    }

    fn batch_u64(s: &[u64; 64], i: usize) -> [u64; 4] {
        core::array::from_fn(|k| s[i * 4 + k])
    }

    #[test]
    fn golden_corpus_u64() {
        let s = corpus_u64();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits64(op, "u64");
            assert_eq!(want.len(), 16, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let b = batch_u64(&s, (i * 5 + 3) % 16);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..4 {
                    assert_eq!(got[k], w[k], "{op} u64 i={i} k={k}");
                }
            }
        }

        let want = want_bits64("div", "u64");
        for (i, w) in want.iter().enumerate() {
            let a = batch_u64(&s, i);
            let b = batch_u64(&s, (i * 5 + 3) % 16);
            let d: [u64; 4] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..4 {
                assert_eq!(got[k], w[k], "div u64 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits64(op, "u64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..4 {
                    assert_eq!(got[k], w[k], "{op} u64 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits64_scalar(op, "u64");
            assert_eq!(want.len(), 16, "{op}");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!(got, w, "{op} u64 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits64(op, "u64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..4 {
                    assert_eq!(got[k], w[k], "{op} u64 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits64(op, "u64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let c = batch_u64(&s, (i * 5 + 3) % 16);
                let counts: [u32; 4] = core::array::from_fn(|k| (c[k] & 63) as u32);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..4 {
                    assert_eq!(got[k], w[k], "{op} u64 i={i} k={k}");
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits64(op, "u64");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u64(&s, i);
                let b = batch_u64(&s, (i * 5 + 3) % 16);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..4 {
                    assert_eq!(got[k], w[k], "{op} u64 i={i} k={k}");
                }
            }
        }
    }

    #[test]
    fn golden_int64_popcount() {
        let s = corpus_u64();
        let want = want_bits64("popcount", "u64");
        for (i, w) in want.iter().enumerate() {
            let got = popcount(batch_u64(&s, i));
            for k in 0..4 {
                assert_eq!(got[k], w[k], "popcount u64 i={i} k={k}");
            }
        }
    }

    fn want_bits(op: &str, typ: &str) -> Vec<Vec<u32>> {
        let prefix = format!("{op} {typ} ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| {
                l.split_whitespace()
                    .skip(3)
                    .map(|t| u32::from_str_radix(t, 16).unwrap())
                    .collect()
            })
            .collect()
    }

    fn want_bits_scalar(op: &str, typ: &str) -> Vec<u32> {
        let prefix = format!("{op} {typ} 1 ");
        GOLDEN
            .lines()
            .filter(|l| l.starts_with(&prefix))
            .map(|l| u32::from_str_radix(l.split_whitespace().nth(3).unwrap(), 16).unwrap())
            .collect()
    }

    fn corpus_i8() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0, 0x1, 0xff, 0x7f, 0x80, 0x7e, 0x81, 0x2, 0xfe, 0x40, 0xc0, 0x3, 0xfd, 0x55, 0xaa,
            0xf, 0xf0, 0x8, 0xf8, 0x12,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ 0x9e37u64;
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn batch_i8(s: &[u32; 64], i: usize) -> [i8; 32] {
        core::array::from_fn(|k| s[i * 32 + k] as i8)
    }

    #[test]
    fn golden_corpus_i8() {
        let s = corpus_i8();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits(op, "i8");
            assert_eq!(want.len(), 2, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let b = batch_i8(&s, (i * 5 + 3) % 2);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} i8 i={i} k={k}");
                }
            }
        }

        let want = want_bits("div", "i8");
        for (i, w) in want.iter().enumerate() {
            let a = batch_i8(&s, i);
            let b = batch_i8(&s, (i * 5 + 3) % 2);
            let d: [i8; 32] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..32 {
                assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "div i8 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits(op, "i8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} i8 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits_scalar(op, "i8");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!((got as u32) & 0xff, w & 0xff, "{op} i8 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits(op, "i8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} i8 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits(op, "i8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let c = batch_i8(&s, (i * 5 + 3) % 2);
                let counts: [u32; 32] = core::array::from_fn(|k| (c[k] as u32) & 7);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} i8 i={i} k={k}");
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits(op, "i8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i8(&s, i);
                let b = batch_i8(&s, (i * 5 + 3) % 2);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} i8 i={i} k={k}");
                }
            }
        }
    }

    fn corpus_u8() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0, 0x1, 0x2, 0x3, 0xff, 0xfe, 0x7f, 0x80, 0x10, 0xf0, 0x55, 0xaa, 0x40, 0xc0, 0x12,
            0xf, 0x8, 0x4, 0xf8, 0x1,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ 0x9e37u64;
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn batch_u8(s: &[u32; 64], i: usize) -> [u8; 32] {
        core::array::from_fn(|k| s[i * 32 + k] as u8)
    }

    #[test]
    fn golden_corpus_u8() {
        let s = corpus_u8();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits(op, "u8");
            assert_eq!(want.len(), 2, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let b = batch_u8(&s, (i * 5 + 3) % 2);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} u8 i={i} k={k}");
                }
            }
        }

        let want = want_bits("div", "u8");
        for (i, w) in want.iter().enumerate() {
            let a = batch_u8(&s, i);
            let b = batch_u8(&s, (i * 5 + 3) % 2);
            let d: [u8; 32] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..32 {
                assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "div u8 i={i} k={k}");
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits(op, "u8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} u8 i={i} k={k}");
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits_scalar(op, "u8");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!((got as u32) & 0xff, w & 0xff, "{op} u8 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits(op, "u8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} u8 i={i} k={k}");
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits(op, "u8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let c = batch_u8(&s, (i * 5 + 3) % 2);
                let counts: [u32; 32] = core::array::from_fn(|k| (c[k] as u32) & 7);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} u8 i={i} k={k}");
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits(op, "u8");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u8(&s, i);
                let b = batch_u8(&s, (i * 5 + 3) % 2);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..32 {
                    assert_eq!((got[k] as u32) & 0xff, w[k] & 0xff, "{op} u8 i={i} k={k}");
                }
            }
        }

        let want = want_bits("popcount", "u8");
        for (i, w) in want.iter().enumerate() {
            let got = popcount(batch_u8(&s, i));
            for k in 0..32 {
                assert_eq!(
                    (got[k] as u32) & 0xff,
                    w[k] & 0xff,
                    "popcount u8 i={i} k={k}"
                );
            }
        }
    }

    fn corpus_i16() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0, 0x1, 0xffff, 0x7fff, 0x8000, 0x7ffe, 0x8001, 0x2, 0xfffe, 0x4000, 0xc000, 0x100,
            0xff00, 0x5555, 0xaaaa, 0x3, 0xff, 0xff01, 0x1234, 0xedcc,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (2 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn batch_i16(s: &[u32; 64], i: usize) -> [i16; 16] {
        core::array::from_fn(|k| s[i * 16 + k] as i16)
    }

    #[test]
    fn golden_corpus_i16() {
        let s = corpus_i16();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits(op, "i16");
            assert_eq!(want.len(), 4, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let b = batch_i16(&s, (i * 5 + 3) % 4);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} i16 i={i} k={k}"
                    );
                }
            }
        }

        let want = want_bits("div", "i16");
        for (i, w) in want.iter().enumerate() {
            let a = batch_i16(&s, i);
            let b = batch_i16(&s, (i * 5 + 3) % 4);
            let d: [i16; 16] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..16 {
                assert_eq!(
                    (got[k] as u32) & 0xffff,
                    w[k] & 0xffff,
                    "div i16 i={i} k={k}"
                );
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits(op, "i16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} i16 i={i} k={k}"
                    );
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits_scalar(op, "i16");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!((got as u32) & 0xffff, w & 0xffff, "{op} i16 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits(op, "i16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} i16 i={i} k={k}"
                    );
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits(op, "i16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let c = batch_i16(&s, (i * 5 + 3) % 4);
                let counts: [u32; 16] = core::array::from_fn(|k| (c[k] as u32) & 15);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} i16 i={i} k={k}"
                    );
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits(op, "i16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i16(&s, i);
                let b = batch_i16(&s, (i * 5 + 3) % 4);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} i16 i={i} k={k}"
                    );
                }
            }
        }
    }

    fn corpus_u16() -> [u32; 64] {
        const EDGES: [u32; 20] = [
            0, 0x1, 0x2, 0x3, 0xffff, 0xfffe, 0x7fff, 0x8000, 0x100, 0xff00, 0x5555, 0xaaaa,
            0x4000, 0xc000, 0x1234, 0xff, 0x800, 0x4, 0xfff8, 0x1,
        ];
        let mut out = [0u32; 64];
        out[..20].copy_from_slice(&EDGES);
        let mut state = 0x243f_6a88_85a3_08d3u64 ^ (2 * 0x9e37u64);
        for slot in out.iter_mut().skip(20) {
            *slot = sm64(&mut state) as u32;
        }
        out
    }

    fn batch_u16(s: &[u32; 64], i: usize) -> [u16; 16] {
        core::array::from_fn(|k| s[i * 16 + k] as u16)
    }

    #[test]
    fn golden_corpus_u16() {
        let s = corpus_u16();
        for op in ["add", "sub", "mul", "min", "max"] {
            let want = want_bits(op, "u16");
            assert_eq!(want.len(), 4, "{op}");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let b = batch_u16(&s, (i * 5 + 3) % 4);
                let got = match op {
                    "add" => add(a, b),
                    "sub" => sub(a, b),
                    "mul" => mul(a, b),
                    "min" => min(a, b),
                    _ => max(a, b),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} u16 i={i} k={k}"
                    );
                }
            }
        }

        let want = want_bits("div", "u16");
        for (i, w) in want.iter().enumerate() {
            let a = batch_u16(&s, i);
            let b = batch_u16(&s, (i * 5 + 3) % 4);
            let d: [u16; 16] = core::array::from_fn(|k| if b[k] == 0 { 1 } else { b[k] });
            let got = div(a, d);
            for k in 0..16 {
                assert_eq!(
                    (got[k] as u32) & 0xffff,
                    w[k] & 0xffff,
                    "div u16 i={i} k={k}"
                );
            }
        }

        for op in ["incr", "decr"] {
            let want = want_bits(op, "u16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let got = if op == "incr" { incr(a) } else { decr(a) };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} u16 i={i} k={k}"
                    );
                }
            }
        }

        for op in ["reduce_add", "reduce_mul", "reduce_min", "reduce_max"] {
            let want = want_bits_scalar(op, "u16");
            for (i, &w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let got = match op {
                    "reduce_add" => reduce_add(a),
                    "reduce_mul" => reduce_mul(a),
                    "reduce_min" => reduce_min(a),
                    _ => reduce_max(a),
                };
                assert_eq!((got as u32) & 0xffff, w & 0xffff, "{op} u16 i={i}");
            }
        }

        for op in ["shl3", "shr3", "rotl3", "rotr3"] {
            let want = want_bits(op, "u16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let got = match op {
                    "shl3" => shl(a, 3),
                    "shr3" => shr(a, 3),
                    "rotl3" => rotl(a, 3),
                    _ => rotr(a, 3),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} u16 i={i} k={k}"
                    );
                }
            }
        }
        for op in ["shlv", "shrv"] {
            let want = want_bits(op, "u16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let c = batch_u16(&s, (i * 5 + 3) % 4);
                let counts: [u32; 16] = core::array::from_fn(|k| (c[k] as u32) & 15);
                let got = if op == "shlv" {
                    shl_var(a, counts)
                } else {
                    shr_var(a, counts)
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} u16 i={i} k={k}"
                    );
                }
            }
        }

        for op in ["mul_hi", "mul_lo", "sadd", "ssub", "avg", "avgr"] {
            let want = want_bits(op, "u16");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u16(&s, i);
                let b = batch_u16(&s, (i * 5 + 3) % 4);
                let got = match op {
                    "mul_hi" => mul_hi(a, b),
                    "mul_lo" => mul_lo(a, b),
                    "sadd" => sadd(a, b),
                    "ssub" => ssub(a, b),
                    "avg" => avg(a, b),
                    _ => avgr(a, b),
                };
                for k in 0..16 {
                    assert_eq!(
                        (got[k] as u32) & 0xffff,
                        w[k] & 0xffff,
                        "{op} u16 i={i} k={k}"
                    );
                }
            }
        }

        let want = want_bits("popcount", "u16");
        for (i, w) in want.iter().enumerate() {
            let got = popcount(batch_u16(&s, i));
            for k in 0..16 {
                assert_eq!(
                    (got[k] as u32) & 0xffff,
                    w[k] & 0xffff,
                    "popcount u16 i={i} k={k}"
                );
            }
        }
    }

    #[test]
    fn golden_fminmax() {
        check_bin32("min", fmin::<f32, 8>);
        check_bin32("max", fmax::<f32, 8>);
        check_bin64("min", fmin::<f64, 4>);
        check_bin64("max", fmax::<f64, 4>);
    }

    #[test]
    fn batch_io_and_masks() {
        let v = splat::<f32, 8>(1.5);
        assert_eq!(v, [1.5; 8]);
        assert_eq!(broadcast::<u32, 4>(7), [7; 4]);

        let src: [f64; 4] = [1.0, 2.0, 3.0, 4.0];
        let got = load(&src);
        assert_eq!(got, src);
        let mut dst = [0.0f64; 4];
        store(&mut dst, got);
        assert_eq!(dst, src);

        let m: Mask<4> = [true, false, true, true];
        assert!(!all(m));
        assert!(any(m));
        assert!(!none(m));
        assert_eq!(count(m), 3);
        assert!(all::<4>([true; 4]));
        assert!(none::<4>([false; 4]));

        let a: [i32; 4] = [1, 2, 3, 4];
        assert_eq!(rotate_left(a, 1), [2, 3, 4, 1]);
        assert_eq!(rotate_right(a, 1), [4, 1, 2, 3]);
        assert_eq!(rotate_left(a, 6), [3, 4, 1, 2]);
    }

    #[test]
    fn golden_batch_rotate() {
        let s = corpus_i32();
        for op in ["rotate_left3", "rotate_right3"] {
            let want = want_bits32(op, "i32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_i32(&s, i);
                let got = if op == "rotate_left3" {
                    rotate_left(a, 3)
                } else {
                    rotate_right(a, 3)
                };
                for k in 0..8 {
                    assert_eq!(got[k] as u32, w[k], "{op} i32 i={i} k={k}");
                }
            }
        }

        let s = corpus_u32();
        for op in ["rotate_left3", "rotate_right3"] {
            let want = want_bits32(op, "u32");
            for (i, w) in want.iter().enumerate() {
                let a = batch_u32(&s, i);
                let got = if op == "rotate_left3" {
                    rotate_left(a, 3)
                } else {
                    rotate_right(a, 3)
                };
                for k in 0..8 {
                    assert_eq!(got[k], w[k], "{op} u32 i={i} k={k}");
                }
            }
        }
    }

    #[test]
    fn misc_api() {
        let a: [i32; 4] = [10, 20, 30, 40];
        assert_eq!(get::<i32, 4, 2>(a), 30);
        assert_eq!(insert::<i32, 4, 1>(a, 99), [10, 99, 30, 40]);
        assert_eq!(is_even([2, 3, 4, 5]), [true, false, true, false]);
        assert_eq!(is_odd([2, 3, 4, 5]), [false, true, false, true]);
        assert!(is_even([2.0f32, 4.0, 6.0, 8.0]).iter().all(|v| *v));
        assert!(is_odd([1.0f32, 3.0, 5.0, 7.0]).iter().all(|v| *v));

        let m: Mask<6> = [false, false, true, true, false, true];
        assert_eq!(countl_zero(m), 2);
        assert_eq!(countl_one(m), 0);
        assert_eq!(countr_zero(m), 0);
        assert_eq!(countr_one(m), 1);

        assert_eq!(infinity::<f32, 4>(), [f32::INFINITY; 4]);
        assert_eq!(rem([7i32, -7, 7, -7], [2, 2, -2, -2]), [1, -1, 1, -1]);

        let a: [f32; 4] = [1.0, 2.0, 3.0, 4.0];
        assert_eq!(swizzle(a, [0, 3, 2, 5]), [1.0, 4.0, 3.0, 2.0]);

        let mut m = [[1, 2], [3, 4]];
        transpose(&mut m);
        assert_eq!(m, [[1, 3], [2, 4]]);

        let x: [i32; 4] = [1, 2, 3, 4];
        let y: [i32; 4] = [5, 6, 7, 8];
        assert_eq!(zip_lo(x, y), [1, 5, 2, 6]);
        assert_eq!(zip_hi(x, y), [3, 7, 4, 8]);

        let mask: Mask<4> = [true, false, true, false];
        assert_eq!(compress(x, mask), [1, 3, 0, 0]);
        assert_eq!(expand([9, 8, 7, 6], mask), [9, 0, 8, 0]);
    }

    #[test]
    fn golden_swizzle() {
        let s = corpus32();
        let idx: [u32; 8] = core::array::from_fn(|k| ((k * 3 + 1) % 8) as u32);
        for (i, w) in want32("swizzle").iter().enumerate() {
            let got = swizzle(batch32(&s, i), idx);
            for k in 0..8 {
                assert!(same32(got[k], w[k]), "swizzle f32 i={i} k={k}");
            }
        }

        let s = corpus64();
        let idx: [u32; 4] = core::array::from_fn(|k| ((k * 3 + 1) % 4) as u32);
        for (i, w) in want64("swizzle").iter().enumerate() {
            let got = swizzle(batch64(&s, i), idx);
            for k in 0..4 {
                assert!(same64(got[k], w[k]), "swizzle f64 i={i} k={k}");
            }
        }

        let s = corpus_i32();
        let idx: [u32; 8] = core::array::from_fn(|k| ((k * 3 + 1) % 8) as u32);
        for (i, w) in want_bits32("swizzle", "i32").iter().enumerate() {
            let got = swizzle(batch_i32(&s, i), idx);
            for k in 0..8 {
                assert_eq!(got[k] as u32, w[k], "swizzle i32 i={i} k={k}");
            }
        }

        let s = corpus_u32();
        for (i, w) in want_bits32("swizzle", "u32").iter().enumerate() {
            let got = swizzle(batch_u32(&s, i), idx);
            for k in 0..8 {
                assert_eq!(got[k], w[k], "swizzle u32 i={i} k={k}");
            }
        }
    }

    #[test]
    fn casts_and_bitcasts() {
        let a: [f32; 8] = [1.9, -1.9, 0.0, 2.5, -2.5, 1e20, f32::NAN, -1e20];
        let got: [i32; 8] = to_int(a);
        assert_eq!(got, [1, -1, 0, 2, -2, i32::MIN, i32::MIN, i32::MIN]);

        let b: [i32; 4] = [1, 2, 3, 4];
        let f: [f32; 4] = to_float(b);
        assert_eq!(f, [1.0, 2.0, 3.0, 4.0]);

        let c: [i32; 4] = batch_cast([1.9f32, -1.9, 2.0, 3.0]);
        assert_eq!(c, [1, -1, 2, 3]);

        let d: [i32; 4] = bitwise_cast([1.0f32, -1.0, 2.0, 0.0]);
        assert_eq!(
            d,
            [0x3f80_0000u32 as i32, 0xbf80_0000u32 as i32, 0x4000_0000, 0]
        );
        let e: [f32; 4] = bitwise_cast([0x3f80_0000u32 as i32, 0, 0, 0]);
        assert_eq!(e, [1.0, 0.0, 0.0, 0.0]);
    }

    #[test]
    fn slides() {
        let x: [u32; 4] = [0x1122_3344, 0x5566_7788, 0x99aa_bbcc, 0xddee_ff00];
        // 与 Zig 的语义一致: 字节索引增大 = lane 向高下标移动.
        let l = slide_left(x, 4);
        assert_eq!(l, [0, 0x1122_3344, 0x5566_7788, 0x99aa_bbcc]);
        let r = slide_right(x, 4);
        assert_eq!(r, [0x5566_7788, 0x99aa_bbcc, 0xddee_ff00, 0]);
    }

    #[test]
    fn golden_conversions() {
        let s = corpus32();
        let want = want_bits32("to_int", "f32");
        assert_eq!(want.len(), 8);
        for (i, w) in want.iter().enumerate() {
            let got: [i32; 8] = to_int(batch32(&s, i));
            for k in 0..8 {
                assert_eq!(got[k] as u32, w[k], "to_int f32 i={i} k={k}");
            }
        }

        // f64 的 to_int 在生成器里只对可转换的整批输出.
        let s = corpus64();
        let want = want_bits64("to_int", "f64");
        let mut w = 0;
        for i in 0..16 {
            let a = batch64(&s, i);
            let castable = a
                .iter()
                .all(|v| !v.is_nan() && *v >= -9223372036854775808.0 && *v < 9223372036854775808.0);
            if !castable {
                continue;
            }
            let got: [i64; 4] = to_int(a);
            let expect = want[w];
            w += 1;
            for k in 0..4 {
                assert_eq!(got[k] as u64, expect[k], "to_int f64 i={i} k={k}");
            }
        }
        assert_eq!(w, want.len());

        let s = corpus_i32();
        let want = want_bits32("to_float", "i32");
        for (i, w) in want.iter().enumerate() {
            let got: [f32; 8] = to_float(batch_i32(&s, i));
            for k in 0..8 {
                assert_eq!(got[k].to_bits(), w[k], "to_float i32 i={i} k={k}");
            }
        }

        let s = corpus_i64();
        let want = want_bits64("to_float", "i64");
        for (i, w) in want.iter().enumerate() {
            let got: [f64; 4] = to_float(batch_i64(&s, i));
            for k in 0..4 {
                assert_eq!(got[k].to_bits(), w[k], "to_float i64 i={i} k={k}");
            }
        }
    }

    #[test]
    fn dot_and_approx() {
        let a: [f32; 8] = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0];
        let b: [f32; 8] = [2.0; 8];
        assert_eq!(dot(a, b), 72.0);
        assert_eq!(
            sum_squares([1.0f32, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]),
            204.0
        );
        assert_eq!(norm([3.0f32, 4.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]), 5.0);

        let a: [f32; 8] = [1.0, 4.0, 16.0, 64.0, 0.25, 2.0, 0.5, 8.0];
        let r = rsqrt_approx(a);
        let q = reciprocal_approx(a);
        for k in 0..8 {
            let exact = 1.0 / a[k].sqrt();
            assert!((r[k] - exact).abs() / exact < 1.5e-3, "rsqrt k={k}");
            let exact = 1.0 / a[k];
            assert!((q[k] - exact).abs() / exact < 1.5e-3, "rcp k={k}");
        }
    }
}
