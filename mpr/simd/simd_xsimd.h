// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// simd 的 C++ 薄封装: 只做类型别名与转发, 语义全部来自 xsimd 14.3.0。
//
// 不过载出与 xsimd 不同的语义: 这里每个函数都是 xsimd 同名入口的一行转发,
// min/max 的 NaN 取舍、取整模式、近似倒数的精度都继承锚点。批次宽度由 xsimd
// 按编译目标选(SSE2 下 f32 为 4, AVX2 下为 8), 与其它语言的“原生宽度”同义。

#pragma once

#include <cstddef>
#include <xsimd/xsimd.hpp>

namespace mpr::simd {

    /// 定长批次, 宽度由目标 ISA 决定。
    template <typename T>
    using batch = xsimd::batch<T>;

    using batch_f32 = batch<float>;
    using batch_f64 = batch<double>;

    /// 批次的 lane 数。
    inline constexpr std::size_t lanes_f32 = batch_f32::size;
    inline constexpr std::size_t lanes_f64 = batch_f64::size;

    /// 构造
    inline batch_f32 splat(float value) {
        return batch_f32(value);
    }
    inline batch_f64 splat(double value) {
        return batch_f64(value);
    }

    /// 读写
    inline batch_f32 load(const float *p) {
        return xsimd::load_unaligned(p);
    }
    inline batch_f64 load(const double *p) {
        return xsimd::load_unaligned(p);
    }
    inline void store(float *p, batch_f32 value) {
        xsimd::store_unaligned(p, value);
    }
    inline void store(double *p, batch_f64 value) {
        xsimd::store_unaligned(p, value);
    }

    /// 算术
    inline batch_f32 add(batch_f32 a, batch_f32 b) {
        return a + b;
    }
    inline batch_f64 add(batch_f64 a, batch_f64 b) {
        return a + b;
    }
    inline batch_f32 sub(batch_f32 a, batch_f32 b) {
        return a - b;
    }
    inline batch_f64 sub(batch_f64 a, batch_f64 b) {
        return a - b;
    }
    inline batch_f32 mul(batch_f32 a, batch_f32 b) {
        return a * b;
    }
    inline batch_f64 mul(batch_f64 a, batch_f64 b) {
        return a * b;
    }
    inline batch_f32 div(batch_f32 a, batch_f32 b) {
        return a / b;
    }
    inline batch_f64 div(batch_f64 a, batch_f64 b) {
        return a / b;
    }
    inline batch_f32 neg(batch_f32 a) {
        return -a;
    }
    inline batch_f64 neg(batch_f64 a) {
        return -a;
    }

    /// FMA 家族, 单次舍入
    inline batch_f32 fma(batch_f32 a, batch_f32 b, batch_f32 c) {
        return xsimd::fma(a, b, c);
    }
    inline batch_f64 fma(batch_f64 a, batch_f64 b, batch_f64 c) {
        return xsimd::fma(a, b, c);
    }
    inline batch_f32 fms(batch_f32 a, batch_f32 b, batch_f32 c) {
        return xsimd::fms(a, b, c);
    }
    inline batch_f64 fms(batch_f64 a, batch_f64 b, batch_f64 c) {
        return xsimd::fms(a, b, c);
    }
    inline batch_f32 fnma(batch_f32 a, batch_f32 b, batch_f32 c) {
        return xsimd::fnma(a, b, c);
    }
    inline batch_f64 fnma(batch_f64 a, batch_f64 b, batch_f64 c) {
        return xsimd::fnma(a, b, c);
    }
    inline batch_f32 fnms(batch_f32 a, batch_f32 b, batch_f32 c) {
        return xsimd::fnms(a, b, c);
    }
    inline batch_f64 fnms(batch_f64 a, batch_f64 b, batch_f64 c) {
        return xsimd::fnms(a, b, c);
    }

    /// 开方、倒数与绝对值
    inline batch_f32 sqrt(batch_f32 a) {
        return xsimd::sqrt(a);
    }
    inline batch_f64 sqrt(batch_f64 a) {
        return xsimd::sqrt(a);
    }
    inline batch_f32 rsqrt(batch_f32 a) {
        return xsimd::rsqrt(a);
    }
    inline batch_f64 rsqrt(batch_f64 a) {
        return xsimd::rsqrt(a);
    }
    inline batch_f32 reciprocal(batch_f32 a) {
        return xsimd::reciprocal(a);
    }
    inline batch_f64 reciprocal(batch_f64 a) {
        return xsimd::reciprocal(a);
    }
    inline batch_f32 abs(batch_f32 a) {
        return xsimd::abs(a);
    }
    inline batch_f64 abs(batch_f64 a) {
        return xsimd::abs(a);
    }

    /// 最值与截断
    inline batch_f32 min(batch_f32 a, batch_f32 b) {
        return xsimd::min(a, b);
    }
    inline batch_f64 min(batch_f64 a, batch_f64 b) {
        return xsimd::min(a, b);
    }
    inline batch_f32 max(batch_f32 a, batch_f32 b) {
        return xsimd::max(a, b);
    }
    inline batch_f64 max(batch_f64 a, batch_f64 b) {
        return xsimd::max(a, b);
    }
    inline batch_f32 clip(batch_f32 a, batch_f32 lo, batch_f32 hi) {
        return xsimd::clip(a, lo, hi);
    }
    inline batch_f64 clip(batch_f64 a, batch_f64 lo, batch_f64 hi) {
        return xsimd::clip(a, lo, hi);
    }

    /// 归约
    inline float reduce_add(batch_f32 a) {
        return xsimd::reduce_add(a);
    }
    inline double reduce_add(batch_f64 a) {
        return xsimd::reduce_add(a);
    }

}  // namespace mpr::simd
