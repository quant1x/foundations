// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// zone 的用例: 固定偏移、非法名、缺口 / 折叠、全量清单、托管目录与对拍样本。
//
// 样本在内存里现拼 TZif, 仓库不保存任何 TZif 字节; 常规用例不出网。

#ifdef _WIN32
#define NOMINMAX
#endif

#include <openssl/evp.h>
#include <rapidjson/document.h>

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

#include "region.h"
#include "zone.h"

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

    /// 拼一个只带 POSIX 尾部的 TZif v2: 两份头与数据块, 尾部一行规则。
    std::string build_tzif_v2(const std::vector<std::tuple<std::int32_t, bool, std::string>> &types,
                              const std::string                                              &footer) {
        std::string               designations;
        std::vector<std::uint8_t> indexes;
        for (const auto &[offset, is_dst, name] : types) {
            (void)offset;
            (void)is_dst;
            indexes.push_back(static_cast<std::uint8_t>(designations.size()));
            designations += name;
            designations.push_back('\0');
        }
        std::string out;
        for (int pass = 0; pass < 2; ++pass) {
            out += "TZif2";
            out.append(15, '\0');
            put_u32(out, 0);
            put_u32(out, 0);
            put_u32(out, 0);
            put_u32(out, 0);
            put_u32(out, static_cast<std::uint32_t>(types.size()));
            put_u32(out, static_cast<std::uint32_t>(designations.size()));
            for (std::size_t index = 0; index < types.size(); ++index) {
                const auto &[offset, is_dst, name] = types[index];
                (void)name;
                put_i32(out, offset);
                out.push_back(static_cast<char>(is_dst ? 1 : 0));
                out.push_back(static_cast<char>(indexes[index]));
            }
            out += designations;
        }
        out.push_back('\n');
        out += footer;
        out.push_back('\n');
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

    std::string sha256_hex(const std::string &data) {
        unsigned char digest[EVP_MAX_MD_SIZE];
        unsigned int  length  = 0;
        EVP_MD_CTX   *context = EVP_MD_CTX_new();
        EVP_DigestInit_ex(context, EVP_sha256(), nullptr);
        EVP_DigestUpdate(context, data.data(), data.size());
        EVP_DigestFinal_ex(context, digest, &length);
        EVP_MD_CTX_free(context);
        static const char *hex = "0123456789abcdef";
        std::string        text;
        for (unsigned int index = 0; index < length; ++index) {
            text.push_back(hex[digest[index] >> 4]);
            text.push_back(hex[digest[index] & 0x0F]);
        }
        return text;
    }
}  // namespace

int main() {
    const fs::path    base        = fs::temp_directory_path() /
                                    ("panshi-zone-cpp-" +
                                     std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    const std::string fixed_bytes = build_tzif({}, {{8 * 3600, false, "CST"}});
    const std::string dst_bytes   = build_tzif({{spring, 1}, {autumn, 0}},
                                               {{-5 * 3600, false, "EST"}, {-4 * 3600, true, "EDT"}});
    const std::string posix_bytes = build_tzif_v2({{-5 * 3600, false, "EST"}, {-4 * 3600, true, "EDT"}},
                                                  "EST5EDT,M3.2.0,M11.1.0");
    write_file(base / "2026.6" / "tzdata" / "zoneinfo" / "Test" / "Fixed", fixed_bytes);
    write_file(base / "2026.6" / "tzdata" / "zoneinfo" / "Test" / "Dst", dst_bytes);
    write_file(base / "2026.6" / "tzdata" / "zoneinfo" / "Test" / "Posix", posix_bytes);
    write_file(base / "2026.6" / "version", "2026.6\n");
    write_file(base / "2026.6" / "zones", "Test/Dst\nTest/Fixed\nTest/Posix\n");
    write_file(base / "current", "2026.6\n");
    set_env("PANSHI_TZDB_DIR", base.string());

    {
        std::ifstream       stream(std::string(PANSHI_SOURCE_DIR) + "/panshi/data/zone_samples.json", std::ios::binary);
        std::string         raw((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        rapidjson::Document samples;
        samples.Parse(raw.c_str());
        check("样本可解析", !samples.HasParseError() && samples.IsObject());

        const auto &hashes = samples["sha256"];
        check("TZif 摘要一致",
              std::string(hashes["Test/Fixed"].GetString()) == sha256_hex(fixed_bytes) &&
                  std::string(hashes["Test/Dst"].GetString()) == sha256_hex(dst_bytes) &&
                  std::string(hashes["Test/Posix"].GetString()) == sha256_hex(posix_bytes));

        const auto names    = panshi::data::zones();
        bool       names_ok = names.size() == samples["zones"].Size();
        for (rapidjson::SizeType index = 0; names_ok && index < names.size(); ++index) {
            names_ok = names[index] == samples["zones"][index].GetString();
        }
        check("清单与样本一致", names_ok);

        bool offsets_ok = true;
        for (const auto &item : samples["offsets"].GetArray()) {
            offsets_ok &= panshi::data::load(item["zone"].GetString()).offset_at(item["timestamp"].GetInt64()) ==
                          item["offset"].GetInt();
        }
        check("偏移与样本一致", offsets_ok);

        bool infos_ok = true;
        for (const auto &item : samples["infos"].GetArray()) {
            const auto info = panshi::data::load(item["zone"].GetString()).offset_info(item["timestamp"].GetInt64());
            infos_ok &= info.offset == item["offset"].GetInt() &&
                        info.abbreviation == item["abbreviation"].GetString() && info.isdst == item["isdst"].GetBool();
        }
        check("缩写与 DST 标志与样本一致", infos_ok);

        bool posix_ok = true;
        for (const auto &item : samples["posix"].GetArray()) {
            const auto info =
                panshi::data::load_posix(item["spec"].GetString()).offset_info(item["timestamp"].GetInt64());
            posix_ok &= info.offset == item["offset"].GetInt() &&
                        info.abbreviation == item["abbreviation"].GetString() && info.isdst == item["isdst"].GetBool();
        }
        check("POSIX 与样本一致", posix_ok);

        bool transitions_ok = true;
        for (const auto &item : samples["transitions"].GetArray()) {
            const auto times = panshi::data::transitions(
                item["zone"].GetString(), item["start"].GetInt64(), item["end"].GetInt64());
            const auto &expected = item["times"].GetArray();
            transitions_ok &= times.size() == expected.Size();
            for (rapidjson::SizeType index = 0; transitions_ok && index < times.size(); ++index) {
                transitions_ok &= times[index] == expected[index].GetInt64();
            }
        }
        check("转移时刻与样本一致", transitions_ok);

        bool civils_ok = true;
        for (const auto &item : samples["civils"].GetArray()) {
            const auto               &parts = item["civil"].GetArray();
            const panshi::data::Civil civil{parts[0].GetInt(),
                                            parts[1].GetInt(),
                                            parts[2].GetInt(),
                                            parts[3].GetInt(),
                                            parts[4].GetInt(),
                                            parts[5].GetInt()};
            const auto                zone = panshi::data::load(item["zone"].GetString());
            const char               *kind = nullptr;
            switch (zone.classify(civil)) {
                case panshi::data::LocalKind::OK:
                    kind = "ok";
                    break;
                case panshi::data::LocalKind::GAP:
                    kind = "gap";
                    break;
                case panshi::data::LocalKind::FOLD:
                    kind = "fold";
                    break;
            }
            civils_ok &= std::string(kind) == item["kind"].GetString() &&
                         zone.to_timestamp(civil) == item["timestamp"].GetInt64();
        }
        check("墙钟与样本一致", civils_ok);
    }

    check("UTC 偏移为 0", panshi::data::load("UTC").offset_at(0) == 0);
    check("Etc/GMT+8 是 UTC-8", panshi::data::load("Etc/GMT+8").offset_at(0) == -8 * 3600);
    check("Etc/GMT-8 是 UTC+8", panshi::data::load("Etc/GMT-8").offset_at(0) == 8 * 3600);
    check("Etc/GMT+8 缩写", panshi::data::load("Etc/GMT+8").offset_info(0).abbreviation == "-08");
    check("UTC 缩写", panshi::data::load("UTC").offset_info(0).abbreviation == "UTC");
    check("POSIX 固定偏移", panshi::data::load_posix("CST-8").offset_info(0).offset == 8 * 3600);
    {
        bool rejected = false;
        for (const std::string &bad : {"", "EST", "EST5EDT", "CST-8x"}) {
            try {
                (void)panshi::data::load_posix(bad);
            } catch (const panshi::data::ZoneError &) {
                rejected = true;
            }
            check("POSIX 残缺被拒 " + bad, rejected);
            rejected = false;
        }
    }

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
        check("zones 含全部区",
              names.size() == 3 && names[0] == "Test/Dst" && names[1] == "Test/Fixed" && names[2] == "Test/Posix");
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
