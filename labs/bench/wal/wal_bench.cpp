// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// WAL 提交基准: 固定页数/批次的提交吞吐、`fsync` 成本与页大小影响。
//
// 构建: cmake --build build/release-dynamic --config Release --target panshi_wal_bench
// 运行: build/release-dynamic/Release/panshi_wal_bench.exe
// 每个场景新建临时库; 结果只在本机同一天内可比。

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

#include "panshi/wal/store.h"

namespace {

    namespace fs = std::filesystem;
    using namespace panshi::wal;

    constexpr std::uint64_t kSegmentSize           = 16U << 20U;
    constexpr std::int64_t  kPoolBytes             = 64LL << 20LL;
    constexpr std::size_t   kPagesPerCommit        = 8;
    constexpr std::size_t   kCommits               = 64;
    constexpr std::size_t   kGroupThreads          = 4;
    constexpr std::uint64_t kCheckpointSegmentSize = 1U << 20U;
    constexpr std::size_t   kCheckpointPages       = 256;

    StoreConfig make_config(std::uint32_t page_size, bool sync) {
        StoreConfig config;
        config.page_size             = page_size;
        config.segment_size          = kSegmentSize;
        config.pool_bytes            = kPoolBytes;
        config.auto_checkpoint_bytes = std::nullopt;
        config.flush_interval_ms     = 0;
        config.sync                  = sync;
        return config;
    }

    StoreConfig make_checkpoint_config(std::uint32_t page_size) {
        StoreConfig config;
        config.page_size             = page_size;
        config.segment_size          = kCheckpointSegmentSize;
        config.pool_bytes            = kPoolBytes;
        config.auto_checkpoint_bytes = std::nullopt;
        config.flush_interval_ms     = 0;
        config.sync                  = true;
        return config;
    }

    fs::path workspace(const std::string &name) {
        const auto      stamp = std::chrono::steady_clock::now().time_since_epoch().count();
        const fs::path  root  = fs::temp_directory_path() / ("panshi-wal-bench-" + std::to_string(stamp) + "-" + name);
        std::error_code error;
        fs::remove_all(root, error);
        return root;
    }

    std::vector<std::uint32_t> fill_pages(PageStore &store, std::size_t count) {
        auto                       tx = store.begin();
        std::vector<std::uint32_t> pages;
        pages.reserve(count);
        for (std::size_t index = 0; index < count; ++index) {
            pages.push_back(tx->allocate());
        }
        for (std::size_t index = 0; index < pages.size(); ++index) {
            tx->get(pages[index])[0] = static_cast<std::uint8_t>(index);
        }
        tx->commit();
        return pages;
    }

    void commit_once(PageStore &store, const std::vector<std::uint32_t> &pages, std::size_t round) {
        std::unique_ptr<PageTx> tx;
        while (!tx) {
            try {
                tx = store.begin();
            } catch (const WalStateError &) {
                std::this_thread::yield();
            }
        }
        for (std::size_t index = 0; index < pages.size(); ++index) {
            tx->get(pages[index])[0] = static_cast<std::uint8_t>(round + index);
        }
        tx->commit();
    }

    void run_single(std::uint32_t page_size, bool sync) {
        const fs::path root = workspace("single-" + std::to_string(page_size) + "-" + std::to_string(sync));
        PageStore      store(root, make_config(page_size, sync));
        auto           pages = fill_pages(store, kPagesPerCommit);
        const auto     start = std::chrono::steady_clock::now();
        for (std::size_t round = 0; round < kCommits; ++round) {
            commit_once(store, pages, round);
        }
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        std::cout << "commit page_size=" << page_size << " segment_size=" << kSegmentSize
                  << " pages_per_commit=" << kPagesPerCommit << " commits=" << kCommits
                  << " threads=1 sync=" << (sync ? 1 : 0) << " seconds=" << seconds
                  << " commits_per_sec=" << (static_cast<double>(kCommits) / seconds)
                  << " avg_commit_ms=" << (seconds * 1000.0 / static_cast<double>(kCommits)) << '\n';
        store.close();
        std::error_code error;
        fs::remove_all(root, error);
    }

    void run_checkpoint(std::uint32_t page_size) {
        const fs::path root = workspace("checkpoint-" + std::to_string(page_size));
        PageStore      store(root, make_checkpoint_config(page_size));
        {
            auto tx = store.begin();
            for (std::size_t index = 0; index < kCheckpointPages; ++index) {
                const auto page  = tx->allocate();
                tx->get(page)[0] = static_cast<std::uint8_t>(index);
            }
            tx->commit();
        }
        const auto   start   = std::chrono::steady_clock::now();
        const auto   stats   = store.checkpoint();
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        const double bytes   = static_cast<double>(stats.pages_written) * page_size;
        std::cout << "checkpoint page_size=" << page_size << " segment_size=" << kCheckpointSegmentSize
                  << " pages=" << kCheckpointPages << " written=" << stats.pages_written
                  << " segments_removed=" << stats.segments_removed << " seconds=" << seconds
                  << " pages_per_sec=" << static_cast<double>(stats.pages_written) / seconds
                  << " mib_per_sec=" << bytes / seconds / (1024.0 * 1024.0) << '\n';
        store.close();
        store.close();
        std::error_code error;
        fs::remove_all(root, error);
    }

    void run_group(std::size_t threads) {
        const fs::path           root = workspace("group-" + std::to_string(threads));
        PageStore                store(root, make_config(4096, true));
        auto                     pages = fill_pages(store, threads * kPagesPerCommit);
        std::atomic<bool>        failed{false};
        const auto               start = std::chrono::steady_clock::now();
        std::vector<std::thread> workers;
        workers.reserve(threads);
        for (std::size_t thread = 0; thread < threads; ++thread) {
            workers.emplace_back([&store, &pages, &failed, thread] {
                try {
                    std::vector<std::uint32_t> slice(
                        pages.begin() + static_cast<std::ptrdiff_t>(thread * kPagesPerCommit),
                        pages.begin() + static_cast<std::ptrdiff_t>((thread + 1) * kPagesPerCommit));
                    for (std::size_t round = 0; round < kCommits; ++round) {
                        commit_once(store, slice, round);
                    }
                } catch (...) {
                    failed.store(true);
                }
            });
        }
        for (auto &worker : workers) {
            worker.join();
        }
        if (failed.load()) {
            throw std::runtime_error("组提交失败");
        }
        const double      seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        const std::size_t total   = threads * kCommits;
        std::cout << "group page_size=4096 segment_size=" << kSegmentSize << " pages_per_commit=" << kPagesPerCommit
                  << " commits=" << total << " threads=" << threads << " sync=1 seconds=" << seconds
                  << " commits_per_sec=" << (static_cast<double>(total) / seconds)
                  << " avg_commit_ms=" << (seconds * 1000.0 / static_cast<double>(total)) << '\n';
        store.close();
        std::error_code error;
        fs::remove_all(root, error);
    }

}  // namespace

int main() {
    for (const std::uint32_t page_size : {512U, 4096U, 16384U}) {
        for (const bool sync : {true, false}) {
            run_single(page_size, sync);
        }
    }
    run_group(kGroupThreads);
    run_checkpoint(4096);
    run_checkpoint(16384);
    return 0;
}
