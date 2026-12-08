// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// mpr.simd 基准的 C++ 侧: xsimd 薄封装的原生批次开销。
//
// 构建: 见 labs/bench/simd/README.md; 数据 1M 个 f32, 32 轮, 5 次取中位数,
// 每个批次的结果 reduce 成一个标量累加, 防止被优化掉。
// 指标 ns/元素 与 Zig 侧同形, 便于同一架构内对照。

#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdio>
#include <vector>
#include <xsimd/xsimd.hpp>

#include "mpr/simd/simd_xsimd.h"

namespace {

    using batch = mpr::simd::batch_f32;

    constexpr std::size_t kLen     = 1u << 20;
    constexpr std::size_t kPasses  = 32;
    constexpr std::size_t kRepeats = 5;

    volatile float g_sink = 0.0f;

    /// 跑一次 op: 每批结果 reduce 成标量累加, 返回中位 ns/元素。
    template <typename Fn>
    double measure(Fn fn, const std::vector<float> &a, const std::vector<float> &b) {
        const std::size_t lanes = mpr::simd::lanes_f32;
        auto              run   = [&]() {
            float sink = 0.0f;
            for (std::size_t pass = 0; pass < kPasses; ++pass) {
                for (std::size_t i = 0; i < kLen; i += lanes) {
                    sink += fn(batch::load_unaligned(a.data() + i), batch::load_unaligned(b.data() + i));
                }
            }
            return sink;
        };
        run();
        std::array<double, kRepeats> samples{};
        for (double &sample : samples) {
            const auto begin = std::chrono::steady_clock::now();
            g_sink           = run();
            sample           = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
        }
        std::sort(samples.begin(), samples.end());
        return samples[kRepeats / 2] * 1e9 / static_cast<double>(kLen * kPasses);
    }

}  // namespace

int main() {
    std::vector<float> a(kLen);
    std::vector<float> b(kLen);
    for (std::size_t i = 0; i < kLen; ++i) {
        a[i] = 1.0f + static_cast<float>(i % 1000) * 0.001f;
        b[i] = 1.0f + static_cast<float>((i * 7) % 1000) * 0.0005f;
    }

    const auto add    = [](batch x, batch y) { return mpr::simd::reduce_add(mpr::simd::add(x, y)); };
    const auto mul    = [](batch x, batch y) { return mpr::simd::reduce_add(mpr::simd::mul(x, y)); };
    const auto fma    = [](batch x, batch y) { return mpr::simd::reduce_add(mpr::simd::fma(x, y, x)); };
    const auto min    = [](batch x, batch y) { return mpr::simd::reduce_add(mpr::simd::min(x, y)); };
    const auto rsqrt  = [](batch x, batch) { return mpr::simd::reduce_add(mpr::simd::rsqrt(x)); };
    const auto reduce = [](batch x, batch) { return mpr::simd::reduce_add(x); };
    const auto exp    = [](batch x, batch) { return mpr::simd::reduce_add(xsimd::exp(x)); };

    const std::array<std::pair<const char *, double>, 7> results{
        {{"add", measure(add, a, b)},
         {"mul", measure(mul, a, b)},
         {"fma", measure(fma, a, b)},
         {"min", measure(min, a, b)},
         {"rsqrt", measure(rsqrt, a, b)},
         {"reduce", measure(reduce, a, b)},
         {"exp", measure(exp, a, b)}},
    };
    for (const auto &[name, ns] : results) {
        std::printf("op=%s lanes=%zu ns_per_elem=%.4f\n", name, mpr::simd::lanes_f32, ns);
    }
    std::printf("check=%f\n", g_sink);
    return 0;
}
