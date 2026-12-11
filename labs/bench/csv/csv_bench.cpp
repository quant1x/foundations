// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// mpr.csv 基准的 C++ 侧: 同一份语料上与 csv2 对比。
//
// 构建: cmake --build build/release-dynamic --config Release --target mpr_csv_bench
// 运行: build/release-dynamic/Release/mpr_csv_bench.exe
// 每个场景先预热一次, 再重复 kRepeats 次取中位数; 结果只在本机同一天内可比。
// 对照库: csv2 0.2、vincentlaucsb/csv-parser 2.3.0、Ben Strasser 的 fast-cpp-csv-parser。
// 后者按行切分、不支持引号内换行, 只在 corpus_singleline.csv 上跑(场景名 loads_singleline)。
// loads_into 无对应实现, 只测本仓。

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <csv.hpp>
#include <csv2/reader.hpp>
#include <csv2/writer.hpp>
#include <fstream>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "mpr/csv/csv.h"

#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4244 4267 4458 4996)
#endif
#include "csv.h"
#if defined(_MSC_VER)
#pragma warning(pop)
#endif

#ifndef MPR_CSV_CORPUS
#define MPR_CSV_CORPUS "labs/bench/csv/corpus.csv"
#endif

#ifndef MPR_CSV_CORPUS_SINGLELINE
#define MPR_CSV_CORPUS_SINGLELINE "labs/bench/csv/corpus_singleline.csv"
#endif

namespace {

    using namespace mpr::csv;

    constexpr std::size_t kRepeats = 9;

    /// 让结果不被优化掉: 写入 volatile 指针即可阻止编译器判定结果无效。
    volatile const void *g_sink = nullptr;

    /// csv2 只要求流有 `operator<<` 与 `close()`; 用它把格式化结果收进字符串。
    struct StringOut {
        std::string data;

        StringOut &operator<<(char character) {
            data.push_back(character);
            return *this;
        }

        StringOut &operator<<(const char *text) {
            data += text;
            return *this;
        }

        StringOut &operator<<(const std::string &text) {
            data += text;
            return *this;
        }

        void close() {}
    };

    using Csv2Reader = csv2::Reader<csv2::delimiter<','>,
                                    csv2::quote_character<'"'>,
                                    csv2::first_row_is_header<false>,
                                    csv2::trim_policy::no_trimming>;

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

    void report(
        const char *scene, const char *lib, std::size_t rows, std::size_t fields, std::size_t bytes, double seconds) {
        std::printf("scene=%s lib=%s rows=%zu fields=%zu bytes=%zu med_ms=%.3f mib_per_sec=%.2f "
                    "ns_per_row=%.1f\n",
                    scene,
                    lib,
                    rows,
                    fields,
                    bytes,
                    seconds * 1000.0,
                    static_cast<double>(bytes) / 1048576.0 / seconds,
                    seconds * 1e9 / static_cast<double>(rows));
    }

    /// csv2 解析: 每个单元格 `read_value` 还原转义, 结果与本仓 Rows 同形。
    Rows loads_csv2(std::string_view text) {
        Csv2Reader reader;
        if (!reader.parse_view(text)) {
            return {};
        }
        Rows rows;
        for (auto row_it = reader.begin(); row_it != reader.end(); ++row_it) {
            Row row;
            for (auto cell_it = (*row_it).begin(); cell_it != (*row_it).end(); ++cell_it) {
                std::string field;
                (*cell_it).read_value(field);
                row.push_back(std::move(field));
            }
            rows.push_back(std::move(row));
        }
        return rows;
    }

    /// csv-parser 2.3.0 解析: 内存字符串、关表头、不修剪空白, 结果与本仓 Rows 同形。
    Rows loads_csvparser(std::string_view text) {
        Rows rows;
        for (auto &row : csv::parse_no_header(csv::string_view(text.data(), text.size()))) {
            Row line;
            line.reserve(row.size());
            for (auto &cell : row) {
                line.push_back(cell.get<std::string>());
            }
            rows.push_back(std::move(line));
        }
        return rows;
    }

    /// fast-cpp-csv-parser 解析: 不修剪、双引号转义, 每次读 6 列到 std::string。
    /// 该库按行切分, 只适用于没有引号内换行的语料。
    Rows loads_fcpp(const std::string &text) {
        using Reader = io::CSVReader<6, io::trim_chars<>, io::double_quote_escape<',', '"'>>;
        Reader      reader(MPR_CSV_CORPUS_SINGLELINE, text.data(), text.data() + text.size());
        Rows        rows;
        std::string columns[6];
        while (reader.read_row(columns[0], columns[1], columns[2], columns[3], columns[4], columns[5])) {
            Row row;
            row.reserve(6);
            for (const std::string &column : columns) {
                row.push_back(column);
            }
            rows.push_back(std::move(row));
        }
        return rows;
    }

    /// csv2 格式化: 字段按最小必要加引号, 行尾 LF。
    std::string dumps_csv2(const Rows &rows) {
        StringOut out;
        {
            csv2::Writer<csv2::delimiter<','>, StringOut> writer(out);
            writer.write_rows(rows);
        }
        return std::move(out.data);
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
    report("loads", "mpr", rows.size(), fields, data.size(), seconds);

    const Rows csv2_rows = loads_csv2(data);
    seconds              = measure([&] {
        const Rows table = loads_csv2(data);
        g_sink           = &table;
    });
    report("loads", "csv2", csv2_rows.size(), fields, data.size(), seconds);

    const Rows csvparser_rows = loads_csvparser(data);
    seconds                   = measure([&] {
        const Rows table = loads_csvparser(data);
        g_sink           = &table;
    });
    report("loads", "csv-parser", csvparser_rows.size(), fields, data.size(), seconds);

    const std::string encoded = dumps(rows);
    seconds                   = measure([&] {
        const std::string text = dumps(rows);
        g_sink                 = &text;
    });
    report("dumps", "mpr", rows.size(), fields, encoded.size(), seconds);

    const std::string csv2_text = dumps_csv2(rows);
    seconds                     = measure([&] {
        const std::string text = dumps_csv2(rows);
        g_sink                 = &text;
    });
    report("dumps", "csv2", rows.size(), fields, csv2_text.size(), seconds);

    {
        const std::string single = read_file(MPR_CSV_CORPUS_SINGLELINE);
        const Rows        base   = loads(single);

        double single_seconds = measure([&] {
            const Rows table = loads(single);
            g_sink           = &table;
        });
        report("loads_singleline", "mpr", base.size(), fields, single.size(), single_seconds);

        const Rows single_csv2 = loads_csv2(single);
        single_seconds         = measure([&] {
            const Rows table = loads_csv2(single);
            g_sink           = &table;
        });
        report("loads_singleline", "csv2", single_csv2.size(), fields, single.size(), single_seconds);

        const Rows single_parser = loads_csvparser(single);
        single_seconds           = measure([&] {
            const Rows table = loads_csvparser(single);
            g_sink           = &table;
        });
        report("loads_singleline", "csv-parser", single_parser.size(), fields, single.size(), single_seconds);

        const Rows single_fcpp = loads_fcpp(single);
        single_seconds         = measure([&] {
            const Rows table = loads_fcpp(single);
            g_sink           = &table;
        });
        report("loads_singleline", "fcpp", single_fcpp.size(), fields, single.size(), single_seconds);
    }

    seconds = measure([&] {
        const auto table = loads_into<std::string_view>(
            data, [](std::span<const std::string_view> values) { return values.front(); });
        g_sink = &table;
    });
    report("loads_into", "mpr", rows.size(), fields, data.size(), seconds);
    return 0;
}
