// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// 薄封装的用例: 转发后的结果与标量逐元素写法一致。
// xsimd 的语义本身就是锚点, 这里只验证封装没有引错入口或搞错参数顺序。

#include <cmath>
#include <cstddef>
#include <cstring>
#include <iostream>
#include <string>

#include "mpr/simd/simd_xsimd.h"

namespace {

    int failures = 0;

    void check(const std::string &name, bool condition) {
        if (condition) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name << '\n';
        }
    }

    template <typename T>
    bool same(T a, T b) {
        return std::memcmp(&a, &b, sizeof(T)) == 0;
    }

}  // namespace

int main() {
    using namespace mpr::simd;

    // 宽度随目标 ISA 变化, 只断言与 xsimd 的批次一致
    check("f32 宽度", lanes_f32 == xsimd::batch<float>::size);
    check("f64 宽度", lanes_f64 == xsimd::batch<double>::size);
    check("f32 宽度为 2 的幂", (lanes_f32 & (lanes_f32 - 1)) == 0);

    float  a32[lanes_f32];
    float  b32[lanes_f32];
    float  out32[lanes_f32];
    double a64[lanes_f64];
    double b64[lanes_f64];
    double out64[lanes_f64];
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        a32[i] = static_cast<float>(i) + 0.5F;
        b32[i] = static_cast<float>(i) * 0.25F - 1.0F;
    }
    for (std::size_t i = 0; i < lanes_f64; ++i) {
        a64[i] = static_cast<double>(i) + 0.5;
        b64[i] = static_cast<double>(i) * 0.25 - 1.0;
    }

    const batch_f32 va = load(a32);
    const batch_f32 vb = load(b32);
    const batch_f64 wa = load(a64);
    const batch_f64 wb = load(b64);

    store(out32, add(va, vb));
    bool ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        ok = ok && out32[i] == a32[i] + b32[i];
    }
    check("f32 add", ok);

    store(out64, mul(wa, wb));
    ok = true;
    for (std::size_t i = 0; i < lanes_f64; ++i) {
        ok = ok && out64[i] == a64[i] * b64[i];
    }
    check("f64 mul", ok);

    store(out32, fma(va, vb, splat(1.0F)));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        ok = ok && out32[i] == std::fma(a32[i], b32[i], 1.0F);
    }
    check("f32 fma 单次舍入", ok);

    store(out32, fms(va, vb, va));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        ok = ok && out32[i] == std::fma(a32[i], b32[i], -a32[i]);
    }
    check("f32 fms", ok);

    // min/max: 相等时取第一个参数, 与标量写法一致
    store(out32, min(va, vb));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        const float want = b32[i] < a32[i] ? b32[i] : a32[i];
        ok               = ok && out32[i] == want;
    }
    check("f32 min", ok);

    store(out32, max(va, vb));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        const float want = b32[i] > a32[i] ? b32[i] : a32[i];
        ok               = ok && out32[i] == want;
    }
    check("f32 max", ok);

    // clip 与 abs/neg 的位模式
    store(out32, clip(va, splat(1.0F), splat(2.0F)));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        const float want = a32[i] < 1.0F ? 1.0F : (a32[i] > 2.0F ? 2.0F : a32[i]);
        ok               = ok && out32[i] == want;
    }
    check("f32 clip", ok);

    store(out32, neg(abs(neg(va))));
    ok = true;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        ok = ok && same(out32[i], -std::fabs(a32[i]));
    }
    check("f32 abs/neg 位模式", ok);

    // 归约: 与 xsimd 的树同序, 只与自身入口对齐
    float sum = 0.0F;
    for (std::size_t i = 0; i < lanes_f32; ++i) {
        sum += a32[i];
    }
    check("f32 reduce_add", std::fabs(reduce_add(va) - sum) <= 1e-6F * std::fabs(sum));

    if (failures != 0) {
        std::cout << "FAILED: " << failures << '\n';
        return 1;
    }
    std::cout << "all checks passed\n";
    return 0;
}
