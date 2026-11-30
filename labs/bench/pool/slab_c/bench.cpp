// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//
// C11 版 slab_mt、mimalloc 与 CRT malloc 的自计时基准。
//
// 负载与 `labs/bench/slab_mt_bench.zig`、`labs/bench/mimalloc/bench.cpp` 一致。
// slab_mt 用 C11 实现（`mpr/base/slab_mt.c`）直接链接，mimalloc 用其自带 CMake 工程静态链接，
// 两者都是 C/C++ 原生调用，没有跨语言绑定。

#include <mimalloc.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <thread>
#include <vector>

#include "slab_mt.h"

namespace {

constexpr std::size_t kSizes[] = {16, 64, 256, 1024, 8192};
constexpr std::uint64_t kPairs[] = {2'000'000, 2'000'000, 1'000'000, 1'000'000, 200'000};
constexpr std::size_t kBatchBlocks = 4096;
constexpr std::size_t kBatchSize = 256;
constexpr std::size_t kBatchRounds = 200;
constexpr std::size_t kThreadCounts[] = {1, 2, 4, 8};
constexpr std::uint64_t kThreadOps = 500'000;
constexpr std::size_t kRepeats = 5;
constexpr std::uint64_t kCapacity = 64ull * 1024 * 1024;
constexpr std::uint64_t kPageSize = 65536;
constexpr std::uint32_t kMaxHeaps = 512;

// 挡住编译器把分配/释放对优化掉; 每个线程各写自己的 sink
thread_local volatile void* g_sink = nullptr;

enum allocator_kind { ALLOC_SLAB_C, ALLOC_MIMALLOC, ALLOC_MALLOC };

struct Allocator {
  const char* name;
  allocator_kind kind;
  void* ctx;
  void* (*alloc)(void*, std::size_t);
  void (*free)(void*, void*);
};

slab_mt_pool* g_pool = nullptr;

void* slab_alloc(void* ctx, std::size_t size) {
  std::uint64_t offset = 0;
  if (slab_mt_heap_alloc(static_cast<slab_mt_heap*>(ctx), size, &offset) != SLAB_MT_OK) {
    return nullptr;
  }
  return reinterpret_cast<void*>(static_cast<std::uintptr_t>(offset) + 1);
}

void slab_free(void* ctx, void* pointer) {
  const std::uint64_t offset = static_cast<std::uint64_t>(reinterpret_cast<std::uintptr_t>(pointer)) - 1;
  (void)slab_mt_heap_free(static_cast<slab_mt_heap*>(ctx), offset);
}

void* mi_alloc(void*, std::size_t size) { return mi_malloc(size); }
void mi_dealloc(void*, void* pointer) { mi_free(pointer); }
void* crt_alloc(void*, std::size_t size) { return std::malloc(size); }
void crt_dealloc(void*, void* pointer) { std::free(pointer); }

double nowNs() {
  using clock = std::chrono::steady_clock;
  return std::chrono::duration<double, std::nano>(clock::now().time_since_epoch()).count();
}

double churn(const Allocator& allocator, std::size_t size, std::uint64_t pairs) {
  const double begin = nowNs();
  for (std::uint64_t index = 0; index < pairs; ++index) {
    void* pointer = allocator.alloc(allocator.ctx, size);
    g_sink = pointer;
    allocator.free(allocator.ctx, pointer);
  }
  return nowNs() - begin;
}

double batch(const Allocator& allocator) {
  std::vector<void*> handles(kBatchBlocks);
  const double begin = nowNs();
  for (std::size_t round = 0; round < kBatchRounds; ++round) {
    for (void*& handle : handles) {
      handle = allocator.alloc(allocator.ctx, kBatchSize);
    }
    for (void* handle : handles) {
      allocator.free(allocator.ctx, handle);
    }
  }
  return nowNs() - begin;
}

void threadWorker(Allocator allocator) {
  if (allocator.kind == ALLOC_SLAB_C) {
    int code = 0;
    allocator.ctx = slab_mt_heap_new(g_pool, &code);
    if (allocator.ctx == nullptr) {
      std::fprintf(stderr, "slab_mt_heap_new failed: %d\n", code);
      return;
    }
  }
  for (std::uint64_t index = 0; index < kThreadOps; ++index) {
    void* pointer = allocator.alloc(allocator.ctx, 64);
    g_sink = pointer;
    allocator.free(allocator.ctx, pointer);
  }
}

double threadsRun(const Allocator& allocator, std::size_t threads) {
  std::vector<std::thread> workers;
  workers.reserve(threads);
  const double begin = nowNs();
  for (std::size_t index = 0; index < threads; ++index) {
    workers.emplace_back(threadWorker, allocator);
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

void runAllocator(const Allocator& allocator) {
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
  report(allocator.name, "batch", kBatchSize, 1,
         static_cast<std::uint64_t>(kBatchBlocks) * kBatchRounds, median(samples));

  for (std::size_t threads : kThreadCounts) {
    std::vector<double> thread_samples;
    thread_samples.reserve(kRepeats);
    for (std::size_t repeat = 0; repeat < kRepeats; ++repeat) {
      thread_samples.push_back(threadsRun(allocator, threads));
    }
    report(allocator.name, "threads", 64, threads, kThreadOps * threads, median(thread_samples));
  }
}

void memoryReport() {
  int code = 0;
  slab_mt_pool* pool = slab_mt_new(kCapacity, kPageSize, 3, 1, &code);
  if (pool == nullptr) {
    return;
  }
  slab_mt_stats_t stats;
  if (slab_mt_stats(pool, &stats) != SLAB_MT_OK) {
    slab_mt_destroy(pool);
    return;
  }
  const std::size_t sizes[] = {9, 17, 33, 65, 129, 257, 513, 1025, 2049, 4097, 8193};
  for (std::size_t size : sizes) {
    std::uint64_t slab_class = 0;
    for (std::uint32_t index = 0; index < stats.nclasses; ++index) {
      if (stats.class_size[index] >= size) {
        slab_class = stats.class_size[index];
        break;
      }
    }
    void* pointer = mi_malloc(size);
    const std::size_t usable = mi_usable_size(pointer);
    mi_free(pointer);
    std::cout << "memory size=" << size << " slab_class=" << slab_class
              << " mimalloc_usable=" << usable << std::endl;
  }
  slab_mt_destroy(pool);
}

}  // namespace

int main() {
  int code = 0;
  g_pool = slab_mt_new(kCapacity, kPageSize, 3, kMaxHeaps, &code);
  if (g_pool == nullptr) {
    std::fprintf(stderr, "slab_mt_new failed: %d\n", code);
    return 1;
  }
  slab_mt_heap* heap = slab_mt_heap_new(g_pool, &code);
  if (heap == nullptr) {
    std::fprintf(stderr, "slab_mt_heap_new failed: %d\n", code);
    return 1;
  }

  const Allocator slab_c{"slab_c", ALLOC_SLAB_C, heap, slab_alloc, slab_free};
  const Allocator mimalloc{"mimalloc", ALLOC_MIMALLOC, nullptr, mi_alloc, mi_dealloc};
  const Allocator crt{"malloc", ALLOC_MALLOC, nullptr, crt_alloc, crt_dealloc};

  memoryReport();
  runAllocator(slab_c);
  runAllocator(mimalloc);
  runAllocator(crt);

  slab_mt_destroy(g_pool);
  return 0;
}
