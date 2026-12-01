// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//
// mimalloc 与 CRT malloc 的自计时基准。
//
// 负载与 `labs/bench/pool/slab_bench.zig` 保持一致: 固定尺寸分配/释放、批量分配后整批释放、
// 多线程各自分配/释放。mimalloc 以它自己的 CMake 工程原生构建并静态链接, 不经过任何
// 跨语言绑定; 结果只做同机相对比较。

#include <mimalloc.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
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

double nowNs() {
  using clock = std::chrono::steady_clock;
  return std::chrono::duration<double, std::nano>(clock::now().time_since_epoch()).count();
}

using AllocFn = void* (*)(std::size_t);
using FreeFn = void (*)(void*);

double churn(AllocFn alloc_fn, FreeFn free_fn, std::size_t size, std::uint64_t pairs) {
  const double begin = nowNs();
  for (std::uint64_t index = 0; index < pairs; ++index) {
    void* pointer = alloc_fn(size);
    g_sink = pointer;
    free_fn(pointer);
  }
  return nowNs() - begin;
}

double batch(AllocFn alloc_fn, FreeFn free_fn) {
  std::vector<void*> handles(kBatchBlocks);
  const double begin = nowNs();
  for (std::size_t round = 0; round < kBatchRounds; ++round) {
    for (void*& handle : handles) {
      handle = alloc_fn(kBatchSize);
    }
    for (void* handle : handles) {
      free_fn(handle);
    }
  }
  return nowNs() - begin;
}

void threadWorker(AllocFn alloc_fn, FreeFn free_fn) {
  for (std::uint64_t index = 0; index < kThreadOps; ++index) {
    void* pointer = alloc_fn(64);
    g_sink = pointer;
    free_fn(pointer);
  }
}

double threadsRun(AllocFn alloc_fn, FreeFn free_fn, std::size_t threads) {
  std::vector<std::thread> workers;
  workers.reserve(threads);
  const double begin = nowNs();
  for (std::size_t index = 0; index < threads; ++index) {
    workers.emplace_back(threadWorker, alloc_fn, free_fn);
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

void runAllocator(const char* name, AllocFn alloc_fn, FreeFn free_fn) {
  for (std::size_t index = 0; index < std::size(kSizes); ++index) {
    std::vector<double> samples;
    samples.reserve(kRepeats);
    for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
      samples.push_back(churn(alloc_fn, free_fn, kSizes[index], kPairs[index]));
    }
    report(name, "churn", kSizes[index], 1, kPairs[index], median(samples));
  }

  std::vector<double> samples;
  samples.reserve(kRepeats);
  for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
    samples.push_back(batch(alloc_fn, free_fn));
  }
  report(name, "batch", kBatchSize, 1, static_cast<std::uint64_t>(kBatchBlocks) * kBatchRounds, median(samples));

  for (std::size_t threads : kThreadCounts) {
    std::vector<double> thread_samples;
    thread_samples.reserve(kRepeats);
    for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
      thread_samples.push_back(threadsRun(alloc_fn, free_fn, threads));
    }
    report(name, "threads", 64, threads, kThreadOps * threads, median(thread_samples));
  }
}

}  // namespace

int main() {
  runAllocator("mimalloc", mi_malloc, mi_free);
  runAllocator("malloc", std::malloc, std::free);
  return 0;
}
