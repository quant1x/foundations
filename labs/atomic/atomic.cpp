// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// T1: 锁自由退化。同一份场景在 C++ / Rust / Zig 三侧各实现一遍, 数字只做同机同日相对比较。

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>

namespace {

    // 16 字节结构体: 超出 MSVC STL 的无锁特化范围(1/2/4/8 字节), 落到 _Atomic_storage 的自旋锁。
    struct Pair16 {
        std::uint64_t first;
        std::uint64_t second;
    };

    static_assert(sizeof(Pair16) == 16, "Pair16 必须是 16 字节");

    constexpr long long kIters   = 2'000'000;
    constexpr int       kRepeats = 5;

    std::uint64_t now_ns() {
        return static_cast<std::uint64_t>(
            std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
                .count());
    }

    /// 跑一次: slots=1 全部线程抢一个, slots=64 每线程各写一个。
    template <typename Counter, typename Op>
    double measure(std::uint32_t slots, int threads, Op op) {
        std::vector<Counter>     counters(slots);
        const std::uint64_t      begin = now_ns();
        std::vector<std::thread> pool;
        pool.reserve(static_cast<std::size_t>(threads));
        for (int worker = 0; worker < threads; ++worker) {
            pool.emplace_back([&counters, slots, worker, op] {
                Counter &counter = counters[slots == 1 ? 0 : static_cast<std::size_t>(worker) % slots];
                for (long long round = 0; round < kIters; ++round) {
                    op(counter);
                }
            });
        }
        for (auto &worker : pool) {
            worker.join();
        }
        const double elapsed = static_cast<double>(now_ns() - begin);
        return static_cast<double>(kIters) * threads * 1e9 / elapsed;
    }

    /// K 次重复, 报中位数与最小值; 不做跨机器绝对比较。
    template <typename Counter, typename Op>
    void report(const char *name, std::uint32_t slots, int threads, Op op) {
        std::array<double, kRepeats> samples{};
        for (double &sample : samples) {
            sample = measure<Counter>(slots, threads, op);
        }
        std::sort(samples.begin(), samples.end());
        std::printf("T1 type=%s slots=%u threads=%d median_ops=%.0f min_ops=%.0f runs=%d\n",
                    name,
                    slots,
                    threads,
                    samples[kRepeats / 2],
                    samples[0],
                    kRepeats);
    }

}  // namespace

int main() {
    using Native = std::atomic<std::uint64_t>;
    using Wide   = std::atomic<Pair16>;

    std::printf("T1 native is_always_lock_free=%d\n", static_cast<int>(Native::is_always_lock_free));
    Native native{};
    std::printf("T1 native is_lock_free=%d\n", static_cast<int>(native.is_lock_free()));
    Wide wide{};
    std::printf("T1 wide16 is_always_lock_free=%d is_lock_free=%d\n",
                static_cast<int>(Wide::is_always_lock_free),
                static_cast<int>(wide.is_lock_free()));

    const auto add_native = [](Native &counter) { counter.fetch_add(1, std::memory_order_relaxed); };
    const auto add_wide   = [](Wide &counter) {
        Pair16 current = counter.load(std::memory_order_relaxed);
        Pair16 next{current.first + 1, current.second};
        while (!counter.compare_exchange_weak(current, next, std::memory_order_relaxed)) {
            next = Pair16{current.first + 1, current.second};
        }
    };

    for (std::uint32_t slots : {1U, 64U}) {
        for (int threads : {1, 8}) {
            report<Native>("native", slots, threads, add_native);
            report<Wide>("wide16", slots, threads, add_wide);
        }
    }
    return 0;
}
