// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// 原子操作陷阱的 C++ 侧实验: T1 锁自由退化、T2 缓存行颠簸、T3 伪共享。
// 同一组场景在 Rust / Zig 侧各有一份实现, 数字只做同机同日相对比较。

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

    // T3 布局: 相邻 8 字节 vs 64 / 128 字节对齐。
    struct NativeSlot {
        std::atomic<std::uint64_t> value{};
    };

#ifdef _MSC_VER
#pragma warning(push)
// C4324: 对齐说明符带来的填充, 这里正是想要的布局。
#pragma warning(disable : 4324)
#endif
    struct alignas(64) Line64 {
        std::atomic<std::uint64_t> value{};
    };

    struct alignas(128) Line128 {
        std::atomic<std::uint64_t> value{};
    };
#ifdef _MSC_VER
#pragma warning(pop)
#endif

    constexpr long long kIters   = 2'000'000;
    constexpr int       kRepeats = 5;

    std::uint64_t now_ns() {
        return static_cast<std::uint64_t>(
            std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
                .count());
    }

    /// 跑一次: slots=1 全部线程抢一个, slots>1 每线程各写一个。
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

    /// K 次重复, 报中位数与最小值, 以及由吞吐换算的单次操作耗时。
    template <typename Counter, typename Op>
    void report(const char *tag, const char *name, std::uint32_t slots, int threads, Op op) {
        std::array<double, kRepeats> samples{};
        for (double &sample : samples) {
            sample = measure<Counter>(slots, threads, op);
        }
        std::sort(samples.begin(), samples.end());
        const double median = samples[kRepeats / 2];
        std::printf("%s type=%s slots=%u threads=%d median_ops=%.0f min_ops=%.0f ns_per_op=%.2f runs=%d\n",
                    tag,
                    name,
                    slots,
                    threads,
                    median,
                    samples[0],
                    1e9 / median,
                    kRepeats);
    }

    /// T3 用: 每个线程独占一个槽位, 槽位类型决定步长(紧邻 / 64 / 128 字节)。
    template <typename Slot>
    void report_slots(const char *tag, const char *layout, int threads) {
        std::array<double, kRepeats> samples{};
        for (double &sample : samples) {
            std::vector<Slot>        cells(static_cast<std::size_t>(threads));
            const std::uint64_t      begin = now_ns();
            std::vector<std::thread> pool;
            pool.reserve(static_cast<std::size_t>(threads));
            for (int worker = 0; worker < threads; ++worker) {
                pool.emplace_back([&cells, worker] {
                    std::atomic<std::uint64_t> &counter = cells[static_cast<std::size_t>(worker)].value;
                    for (long long round = 0; round < kIters; ++round) {
                        counter.fetch_add(1, std::memory_order_relaxed);
                    }
                });
            }
            for (auto &worker : pool) {
                worker.join();
            }
            sample = static_cast<double>(kIters) * threads * 1e9 / static_cast<double>(now_ns() - begin);
        }
        std::sort(samples.begin(), samples.end());
        const double median = samples[kRepeats / 2];
        std::printf("%s layout=%s threads=%d median_ops=%.0f min_ops=%.0f ns_per_op=%.2f runs=%d\n",
                    tag,
                    layout,
                    threads,
                    median,
                    samples[0],
                    1e9 / median,
                    kRepeats);
    }

    // T4: ABA 与 CAS 活锁。
    struct Node {
        int   value = 0;
        Node *next  = nullptr;
    };

    /// 用单线程可控交错复刻 ABA: 慢线程读到 top 之后, 快线程 pop 两次再把旧节点 push 回来。
    /// 只比较指针的 CAS 会成功并把已摘除的节点重新挂回去; 带版本号的比较会失败。
    void aba_demo(bool versioned) {
        Node  a{1, nullptr};
        Node  b{2, nullptr};
        Node  c{3, nullptr};
        Node *top             = &c;
        c.next                = &b;
        b.next                = &a;
        std::uint64_t version = 0;

        Node         *expected      = top;
        Node         *expected_next = top->next;
        std::uint64_t seen_version  = version;

        top = top->next;  // 快线程 pop c
        ++version;
        top = top->next;  // 快线程 pop b
        ++version;
        c.next = top;  // 快线程 push c
        top    = &c;
        ++version;

        const bool matched = versioned ? (top == expected && version == seen_version) : (top == expected);
        if (matched) {
            top = expected_next;  // 把已摘除的 b 重新挂回去, 栈被写坏
        }
        std::printf("T4 aba versioned=%d stale_cas_ok=%d top_value=%d\n",
                    versioned ? 1 : 0,
                    matched ? 1 : 0,
                    top != nullptr ? top->value : -1);
    }

    /// 8 线程各自把同一个计数器加 20 万次, 统计 CAS 失败次数; 弱 CAS 允许伪失败, 通常更差。
    void cas_retries(bool weak) {
        std::atomic<std::uint64_t> counter{0};
        std::atomic<std::uint64_t> failures{0};
        constexpr int              kThreads   = 8;
        constexpr int              kPerThread = 200'000;
        std::vector<std::thread>   pool;
        pool.reserve(kThreads);
        for (int worker = 0; worker < kThreads; ++worker) {
            pool.emplace_back([&counter, &failures, weak] {
                for (int round = 0; round < kPerThread; ++round) {
                    std::uint64_t expected = counter.load(std::memory_order_relaxed);
                    for (;;) {
                        const std::uint64_t desired = expected + 1;
                        const bool          ok      = weak ? counter.compare_exchange_weak(expected, desired)
                                                           : counter.compare_exchange_strong(expected, desired);
                        if (ok) {
                            break;
                        }
                        failures.fetch_add(1, std::memory_order_relaxed);
                    }
                }
            });
        }
        for (auto &worker : pool) {
            worker.join();
        }
        const double successes = static_cast<double>(kThreads) * kPerThread;
        const double failed    = static_cast<double>(failures.load());
        std::printf("T4 cas mode=%s successes=%.0f failures=%.0f attempts_per_success=%.2f\n",
                    weak ? "weak" : "strong",
                    successes,
                    failed,
                    (successes + failed) / successes);
    }

    /// T5: 生产者-消费者, ping-pong 一次一轮, 避免"数据被下一次覆盖"带来的假失败。
    void ordering_demo(bool release) {
        std::atomic<std::uint32_t> flag{0};
        std::atomic<std::uint32_t> ack{0};
        std::atomic<std::uint32_t> left{0};
        std::atomic<std::uint32_t> right{0};
        std::atomic<std::uint32_t> mismatches{0};
        constexpr std::uint32_t    kRounds     = 50'000;
        const auto                 load_order  = release ? std::memory_order_acquire : std::memory_order_relaxed;
        const auto                 store_order = release ? std::memory_order_release : std::memory_order_relaxed;

        std::thread consumer([&] {
            for (std::uint32_t round = 1; round <= kRounds; ++round) {
                while (flag.load(load_order) != round) {
                    std::this_thread::yield();
                }
                const std::uint32_t a = left.load(std::memory_order_relaxed);
                const std::uint32_t b = right.load(std::memory_order_relaxed);
                if (a != round || b != round * 2) {
                    mismatches.fetch_add(1, std::memory_order_relaxed);
                }
                ack.store(round, store_order);
            }
        });
        for (std::uint32_t round = 1; round <= kRounds; ++round) {
            left.store(round, std::memory_order_relaxed);
            right.store(round * 2, std::memory_order_relaxed);
            flag.store(round, store_order);
            while (ack.load(load_order) != round) {
                std::this_thread::yield();
            }
        }
        consumer.join();
        std::printf("T5 ordering mode=%s mismatches=%u rounds=%u\n",
                    release ? "release-acquire" : "relaxed",
                    mismatches.load(std::memory_order_relaxed),
                    kRounds);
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
    std::printf("T3 stride packed=%zu line64=%zu line128=%zu\n", sizeof(Native), sizeof(Line64), sizeof(Line128));

    const auto add_native = [](Native &counter) { counter.fetch_add(1, std::memory_order_relaxed); };
    const auto add_wide   = [](Wide &counter) {
        Pair16 current = counter.load(std::memory_order_relaxed);
        Pair16 next{current.first + 1, current.second};
        while (!counter.compare_exchange_weak(current, next, std::memory_order_relaxed)) {
            next = Pair16{current.first + 1, current.second};
        }
    };

    // T1: 锁自由退化。
    for (std::uint32_t slots : {1U, 64U}) {
        for (int threads : {1, 8}) {
            report<Native>("T1", "native", slots, threads, add_native);
            report<Wide>("T1", "wide16", slots, threads, add_wide);
        }
    }

    // T2: 同一计数器上的线程数递增。
    for (int threads : {2, 4, 8}) {
        report<Native>("T2", "native", 1, threads, add_native);
    }

    // T3: 每线程各写自己的计数器, 只改步长。
    report_slots<NativeSlot>("T3", "adjacent", 8);
    report_slots<Line64>("T3", "pad64", 8);
    report_slots<Line128>("T3", "pad128", 8);

    // T4: ABA 与活锁。
    aba_demo(false);
    aba_demo(true);
    cas_retries(false);
    cas_retries(true);

    // T5: 顺序陷阱。
    ordering_demo(false);
    ordering_demo(true);
    return 0;
}
