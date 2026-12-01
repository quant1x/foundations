// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//
// C11 版 slab、mimalloc 与 CRT malloc 的自计时基准。
//
// 负载与 `labs/bench/pool/slab_bench.zig`、`labs/bench/pool/mimalloc/bench.cpp` 一致。
// slab 用 C11 实现（`mpr/base/slab.c`）直接链接，mimalloc 用其自带 CMake 工程静态链接，
// 两者都是 C/C++ 原生调用，没有跨语言绑定。

#include <mimalloc.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <string>
#include <cstdlib>
#include <iostream>
#include <thread>
#include <type_traits>
#include <vector>

#include "slab.h"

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

// 三种分配器各写一个薄封装, 用模板下发, 避免函数指针带来的额外一层间接调用:
// 三列必须是同一种调用边界, 否则测出来的差值里混着 harness 自己的开销。
struct SlabAllocator {
  slab_heap* heap = nullptr;
  const char* name = "slab_c";

  void* take(std::size_t size) {
    std::uint64_t offset = 0;
    if (slab_heap_alloc(heap, size, &offset) != SLAB_OK) {
      return nullptr;
    }
    return reinterpret_cast<void*>(static_cast<std::uintptr_t>(offset) + 1);
  }
  void give(void* pointer) {
    const std::uint64_t offset = static_cast<std::uint64_t>(reinterpret_cast<std::uintptr_t>(pointer)) - 1;
    (void)slab_heap_free(heap, offset);
  }
};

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

slab_pool* g_pool = nullptr;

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
    Allocator per_thread = prototype;
    if constexpr (std::is_same_v<Allocator, SlabAllocator>) {
      int code = 0;
      per_thread.heap = slab_heap_new(g_pool, &code);
      if (per_thread.heap == nullptr) {
        std::fprintf(stderr, "slab_heap_new failed: %d\n", code);
        continue;
      }
    }
    workers.emplace_back(threadWorker<Allocator>, per_thread);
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
  slab_pool* pool = slab_new(kCapacity, kPageSize, 3, 1, &code);
  if (pool == nullptr) {
    return;
  }
  slab_stats_t stats;
  if (slab_stats(pool, &stats) != SLAB_OK) {
    slab_destroy(pool);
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
  slab_destroy(pool);
}

}  // namespace

int main(int argc, char** argv) {
  // 一次进程只测一个分配器: 同一进程里连着跑, 后跑的会被先跑的预热与频率状态影响
  const char* which = argc > 1 ? argv[1] : "";
  const bool want_slab = std::string(which) == "slab_c";
  const bool want_mimalloc = std::string(which) == "mimalloc";
  const bool want_crt = std::string(which) == "malloc";
  if (!want_slab && !want_mimalloc && !want_crt) {
    std::fprintf(stderr, "用法: %s <slab_c|mimalloc|malloc>\n", argv[0]);
    return 1;
  }

  int code = 0;
  g_pool = slab_new(kCapacity, kPageSize, 3, kMaxHeaps, &code);
  if (g_pool == nullptr) {
    std::fprintf(stderr, "slab_new failed: %d\n", code);
    return 1;
  }
  slab_heap* heap = slab_heap_new(g_pool, &code);
  if (heap == nullptr) {
    std::fprintf(stderr, "slab_heap_new failed: %d\n", code);
    return 1;
  }

  SlabAllocator slab_c;
  slab_c.heap = heap;
  MimallocAllocator mimalloc;
  CrtAllocator crt;

  if (want_slab) {
    memoryReport();
    runAllocator(slab_c);
  }
  if (want_mimalloc) {
    runAllocator(mimalloc);
  }
  if (want_crt) {
    runAllocator(crt);
  }

  slab_destroy(g_pool);
  return 0;
}
