// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//
// mimalloc 与 CRT malloc 的自计时基准。
//
// 负载与 `labs/bench/pool/slab_bench.zig`、`labs/bench/pool/slab_c/bench.cpp` 一致: 固定尺寸分配/释放、
// 批量分配后整批释放、多线程各自分配/释放。三种分配器都用同一种调用边界——模板下发、直接调用,
// 不经函数指针, 否则测出来的差值里会混进 harness 自己的间接调用开销。

#include <mimalloc.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <thread>
#include <vector>

namespace {

constexpr std::size_t kSizes[] = {16, 64, 256, 1024, 8192};
constexpr std::uint64_t kPairs[] = {2'000'000, 2'000'000, 1'000'000, 1'000'000, 200'000};
constexpr std::size_t kBatchBlocks = 4096;
constexpr std::size_t kBatchSize = 256;
constexpr std::size_t kBatchRounds = 200;
constexpr std::size_t kThreadCounts[] = {1, 2, 4, 8};
constexpr std::uint64_t kThreadOps = 500'000;
constexpr std::size_t kRepeats = 5;

// 挡住编译器把分配/释放对优化掉; 每个线程各写自己的 sink, 避免所有线程争同一缓存行
thread_local volatile void* g_sink = nullptr;

struct MimallocAllocator {
  const char* name = "mimalloc";

  void* take(std::size_t size) { return mi_malloc(size); }
  void give(void* pointer) { mi_free(pointer); }
};

struct CrtAllocator {
  const char* name = "malloc";

  void* take(std::size_t size) { return std::malloc(size); }
  void give(void* pointer) { std::free(pointer); }
};

double nowNs() {
  using clock = std::chrono::steady_clock;
  return std::chrono::duration<double, std::nano>(clock::now().time_since_epoch()).count();
}

template <typename Allocator>
double churn(Allocator& allocator, std::size_t size, std::uint64_t pairs) {
  const double begin = nowNs();
  for (std::uint64_t index = 0; index < pairs; ++index) {
    void* pointer = allocator.take(size);
    g_sink = pointer;
    allocator.give(pointer);
  }
  return nowNs() - begin;
}

template <typename Allocator>
double batch(Allocator& allocator) {
  std::vector<void*> handles(kBatchBlocks);
  const double begin = nowNs();
  for (std::size_t round = 0; round < kBatchRounds; ++round) {
    for (void*& handle : handles) {
      handle = allocator.take(kBatchSize);
    }
    for (void* handle : handles) {
      allocator.give(handle);
    }
  }
  return nowNs() - begin;
}

template <typename Allocator>
void threadWorker(Allocator allocator) {
  for (std::uint64_t index = 0; index < kThreadOps; ++index) {
    void* pointer = allocator.take(64);
    g_sink = pointer;
    allocator.give(pointer);
  }
}

template <typename Allocator>
double threadsRun(const Allocator& prototype, std::size_t threads) {
  std::vector<std::thread> workers;
  workers.reserve(threads);
  const double begin = nowNs();
  for (std::size_t index = 0; index < threads; ++index) {
    workers.emplace_back(threadWorker<Allocator>, prototype);
  }
  for (std::thread& worker : workers) {
    worker.join();
  }
  return nowNs() - begin;
}

double median(std::vector<double>& samples) {
  std::sort(samples.begin(), samples.end());
  return samples[samples.size() / 2];
}

void report(const char* allocator, const char* scenario, std::size_t size, std::size_t threads,
            std::uint64_t pairs, double nanos) {
  std::printf(
      "allocator=%s scenario=%s size=%zu threads=%zu pairs=%llu ns_per_pair=%.2f\n", allocator, scenario,
      size, threads, static_cast<unsigned long long>(pairs), nanos / static_cast<double>(pairs));
}

template <typename Allocator>
void runAllocator(Allocator& allocator) {
  for (std::size_t index = 0; index < std::size(kSizes); ++index) {
    std::vector<double> samples;
    samples.reserve(kRepeats);
    for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
      samples.push_back(churn(allocator, kSizes[index], kPairs[index]));
    }
    report(allocator.name, "churn", kSizes[index], 1, kPairs[index], median(samples));
  }

  std::vector<double> samples;
  samples.reserve(kRepeats);
  for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
    samples.push_back(batch(allocator));
  }
  report(allocator.name, "batch", kBatchSize, 1, static_cast<std::uint64_t>(kBatchBlocks) * kBatchRounds,
         median(samples));

  for (std::size_t threads : kThreadCounts) {
    std::vector<double> thread_samples;
    thread_samples.reserve(kRepeats);
    for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
      thread_samples.push_back(threadsRun(allocator, threads));
    }
    report(allocator.name, "threads", 64, threads, kThreadOps * threads, median(thread_samples));
  }
}

}  // namespace

int main(int argc, char** argv) {
  // 一次进程只测一个分配器, 避免前后场景互相影响
  const std::string which = argc > 1 ? argv[1] : "";
  if (which == "mimalloc") {
    MimallocAllocator mimalloc;
    runAllocator(mimalloc);
    return 0;
  }
  if (which == "malloc") {
    CrtAllocator crt;
    runAllocator(crt);
    return 0;
  }
  std::fprintf(stderr, "用法: %s <mimalloc|malloc>\n", argv[0]);
  return 1;
}
