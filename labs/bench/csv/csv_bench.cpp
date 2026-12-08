// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// mpr.csv 基准的 C++ 侧: 同一份语料上的解析、格式化与零拷贝行构造。
//
// 构建: cmake --build build/release-dynamic --config Release --target mpr_csv_bench
// 运行: build/release-dynamic/Release/mpr_csv_bench.exe
// 每个场景先预热一次, 再重复 kRepeats 次取中位数; 结果只在本机同一天内可比。

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "mpr/csv/csv.h"

#ifndef MPR_CSV_CORPUS
#define MPR_CSV_CORPUS "labs/bench/csv/corpus.csv"
#endif

namespace {

    using namespace mpr::csv;

    constexpr std::size_t kRepeats = 9;

    /// 让结果不被优化掉: 写入 volatile 指针即可阻止编译器判定结果无效。
    volatile const void *g_sink = nullptr;

    /// 跑一次预热与 kRepeats 次计时, 返回中位耗时 (秒)。
    template <typename Fn>
    double measure(Fn &&run) {
        run();
        std::array<double, kRepeats> samples{};
        for (double &sample : samples) {
            const auto begin = std::chrono::steady_clock::now();
            run();
            sample = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
        }
        std::sort(samples.begin(), samples.end());
        return samples[kRepeats / 2];
    }

    std::string read_file(const char *path) {
        std::ifstream stream(path, std::ios::binary);
        if (!stream) {
            std::fprintf(stderr, "读不到语料: %s\n", path);
            std::exit(1);
        }
        return std::string(std::istreambuf_iterator<char>(stream), std::istreambuf_iterator<char>());
    }

    void report(const char *scene, std::size_t rows, std::size_t fields, std::size_t bytes, double seconds) {
        std::printf("scene=%s rows=%zu fields=%zu bytes=%zu med_ms=%.3f mib_per_sec=%.2f ns_per_row=%.1f\n",
                    scene,
                    rows,
                    fields,
                    bytes,
                    seconds * 1000.0,
                    static_cast<double>(bytes) / 1048576.0 / seconds,
                    seconds * 1e9 / static_cast<double>(rows));
    }

}  // namespace

int main() {
    const std::string data   = read_file(MPR_CSV_CORPUS);
    const Rows        rows   = loads(data);
    const std::size_t fields = rows.at(0).size();

    double seconds = measure([&] {
        const Rows table = loads(data);
        g_sink           = &table;
    });
    report("loads", rows.size(), fields, data.size(), seconds);

    const std::string encoded = dumps(rows);
    seconds                   = measure([&] {
        const std::string text = dumps(rows);
        g_sink                 = &text;
    });
    report("dumps", rows.size(), fields, encoded.size(), seconds);

    seconds = measure([&] {
        const auto table = loads_into<std::string_view>(
            data, [](std::span<const std::string_view> values) { return values.front(); });
        g_sink = &table;
    });
    report("loads_into", rows.size(), fields, data.size(), seconds);
    return 0;
}
