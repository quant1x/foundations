// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// zone 的用例: 固定偏移、非法名、缺口 / 折叠、全量清单与托管目录。
//
// 样本在内存里现拼 TZif, 仓库不保存任何 TZif 字节; 常规用例不出网。

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "region.hpp"
#include "zone.hpp"

#ifdef _WIN32
#include <process.h>
#else
#include <unistd.h>
#endif

namespace {
    namespace fs = std::filesystem;
    using panshi::data::LocalKind;

    int failures = 0;

    void check(const std::string &name, bool condition, const std::string &detail = "") {
        if (condition) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name;
            if (!detail.empty()) {
                std::cout << " | " << detail;
            }
            std::cout << '\n';
        }
    }

    void set_env(const char *key, const std::string &value) {
#ifdef _WIN32
        _putenv_s(key, value.c_str());
#else
        setenv(key, value.c_str(), 1);
#endif
    }

    void put_u32(std::string &out, std::uint32_t value) {
        for (int shift = 24; shift >= 0; shift -= 8) {
            out.push_back(static_cast<char>((value >> shift) & 0xFF));
        }
    }

    void put_i32(std::string &out, std::int32_t value) {
        put_u32(out, static_cast<std::uint32_t>(value));
    }

    /// 拼一个 TZif v1(RFC 8536): 头 + 转移时刻 + 类型索引 + 类型记录 + 缩写。
    std::string build_tzif(const std::vector<std::pair<std::int32_t, std::uint8_t>>       &transitions,
                           const std::vector<std::tuple<std::int32_t, bool, std::string>> &types) {
        std::string               designations;
        std::vector<std::uint8_t> indexes;
        for (const auto &[offset, is_dst, name] : types) {
            (void)offset;
            (void)is_dst;
            indexes.push_back(static_cast<std::uint8_t>(designations.size()));
            designations += name;
            designations.push_back('\0');
        }

        std::string out = "TZif";
        out.push_back('\0');
        out.append(15, '\0');
        put_u32(out, 0);
        put_u32(out, 0);
        put_u32(out, 0);
        put_u32(out, static_cast<std::uint32_t>(transitions.size()));
        put_u32(out, static_cast<std::uint32_t>(types.size()));
        put_u32(out, static_cast<std::uint32_t>(designations.size()));
        for (const auto &[moment, kind] : transitions) {
            (void)kind;
            put_i32(out, moment);
        }
        for (const auto &[moment, kind] : transitions) {
            (void)moment;
            out.push_back(static_cast<char>(kind));
        }
        for (std::size_t index = 0; index < types.size(); ++index) {
            const auto &[offset, is_dst, name] = types[index];
            (void)name;
            put_i32(out, offset);
            out.push_back(static_cast<char>(is_dst ? 1 : 0));
            out.push_back(static_cast<char>(indexes[index]));
        }
        out += designations;
        return out;
    }

    void write_file(const fs::path &path, const std::string &content) {
        fs::create_directories(path.parent_path());
        std::ofstream stream(path, std::ios::binary | std::ios::trunc);
        stream.write(content.data(), static_cast<std::streamsize>(content.size()));
    }

    panshi::data::Civil civil(int year, int month, int day, int hour, int minute) {
        return panshi::data::Civil{year, month, day, hour, minute, 0};
    }

    constexpr std::int32_t spring = 1'710'054'000;  // 2024-03-10T07:00Z 前拨
    constexpr std::int32_t autumn = 1'730'613'600;  // 2024-11-03T06:00Z 回拨
}  // namespace

int main() {
    const fs::path base = fs::temp_directory_path() /
                          ("panshi-zone-cpp-" +
                           std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    write_file(base / "2026.6" / "tzdata" / "zoneinfo" / "Test" / "Fixed", build_tzif({}, {{8 * 3600, false, "CST"}}));
    write_file(base / "2026.6" / "tzdata" / "zoneinfo" / "Test" / "Dst",
               build_tzif({{spring, 1}, {autumn, 0}}, {{-5 * 3600, false, "EST"}, {-4 * 3600, true, "EDT"}}));
    write_file(base / "2026.6" / "version", "2026.6\n");
    write_file(base / "2026.6" / "zones", "Test/Dst\nTest/Fixed\n");
    write_file(base / "current", "2026.6\n");
    set_env("PANSHI_TZDB_DIR", base.string());

    check("UTC 偏移为 0", panshi::data::load("UTC").offset_at(0) == 0);
    check("Etc/GMT+8 是 UTC-8", panshi::data::load("Etc/GMT+8").offset_at(0) == -8 * 3600);
    check("Etc/GMT-8 是 UTC+8", panshi::data::load("Etc/GMT-8").offset_at(0) == 8 * 3600);

    check("固定 +8", panshi::data::load("Test/Fixed").offset_at(0) == 8 * 3600);
    check(
        "DST 夏季 -4",
        panshi::data::load("Test/Dst").offset_at(static_cast<std::int64_t>(std::chrono::seconds{1720000000}.count())) ==
            -4 * 3600);

    for (const std::string &bad : {"../etc/passwd", "/abs/path", "Test\\Dst", "", "Test/../Dst"}) {
        bool rejected = false;
        try {
            (void)panshi::data::load(bad);
        } catch (const panshi::data::ZoneError &) {
            rejected = true;
        }
        check("非法名被拒 " + bad, rejected);
    }

    const auto gap   = civil(2024, 3, 10, 2, 30);
    const auto fold  = civil(2024, 11, 3, 1, 30);
    const auto plain = civil(2024, 7, 1, 12, 0);
    {
        const auto zone = panshi::data::load("Test/Dst");
        check("春季缺口", zone.classify(gap) == LocalKind::GAP);
        check("秋季折叠", zone.classify(fold) == LocalKind::FOLD);
        check("正常时刻", zone.classify(plain) == LocalKind::OK);
        check("缺口取跳前偏移", zone.to_timestamp(gap) == static_cast<std::int64_t>(spring) + 1800);
        check("折叠取较早一次", zone.to_timestamp(fold) == static_cast<std::int64_t>(autumn) - 1800);
    }

    {
        const auto names = panshi::data::zones();
        check("zones 有序", std::is_sorted(names.begin(), names.end()));
        check("zones 含全部区", names.size() == 2 && names[0] == "Test/Dst" && names[1] == "Test/Fixed");
        check("contains 已知", panshi::data::contains("Test/Fixed"));
        check("contains 未知", !panshi::data::contains("Mars/Olympus"));
        check("contains 固定偏移", panshi::data::contains("UTC") && panshi::data::contains("Etc/GMT+8"));
    }

    check("region CN", panshi::data::timezone_of("CN") == "Asia/Shanghai");
    check("region 未登记退 UTC", panshi::data::timezone_of("DE") == "UTC");

    fs::remove_all(base);
    set_env("PANSHI_TZDB_DIR", "");

    std::cout << (failures == 0 ? "\nall passed\n" : "\nFAILED\n");
    return failures == 0 ? 0 : 1;
}
