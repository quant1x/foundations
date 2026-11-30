// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <optional>
#include <string>

#include "tzdb.h"
#include "zone.h"

namespace panshi::data {
    namespace {
        std::string trimmed(std::string_view text) {
            const auto not_space = [](unsigned char ch) { return std::isspace(ch) == 0; };
            auto       begin     = std::find_if(text.begin(), text.end(), not_space);
            auto       end       = std::find_if(text.rbegin(), text.rend(), not_space).base();
            return begin < end ? std::string(begin, end) : std::string{};
        }

        std::string canonical(std::string_view name) {
            const auto text = trimmed(name);
            if (text.empty() || text.front() == '/' || text.find('\\') != std::string::npos ||
                text.find(':') != std::string::npos) {
                throw ZoneError("非法时区名: " + std::string(name));
            }
            std::string result;
            std::size_t start = 0;
            while (start <= text.size()) {
                const auto end  = text.find('/', start);
                const auto part = text.substr(start, end == std::string::npos ? std::string::npos : end - start);
                if (part == "..") {
                    throw ZoneError("非法时区名: " + std::string(name));
                }
                if (!part.empty() && part != ".") {
                    if (!result.empty()) {
                        result.push_back('/');
                    }
                    result += part;
                }
                if (end == std::string::npos) {
                    break;
                }
                start = end + 1;
            }
            if (result.empty()) {
                throw ZoneError("非法时区名: " + std::string(name));
            }
            return result;
        }

        std::optional<int> fixed_offset(const std::string &name) {
            if (name == "UTC" || name == "Etc/UTC") {
                return 0;
            }
            constexpr std::string_view prefix = "Etc/GMT";
            if (name.rfind(prefix, 0) != 0) {
                return std::nullopt;
            }
            std::string rest = name.substr(prefix.size());
            if (rest.empty() || (rest.front() != '+' && rest.front() != '-')) {
                return std::nullopt;
            }
            const bool negative = rest.front() == '+';  // POSIX 写法与直觉相反
            rest.erase(rest.begin());
            if (rest.empty() || rest.size() > 2 || !std::all_of(rest.begin(), rest.end(), ::isdigit)) {
                return std::nullopt;
            }
            const int hours = std::stoi(rest);
            if (hours > 14) {
                return std::nullopt;
            }
            return (negative ? -hours : hours) * 3600;
        }

        std::string fixed_abbreviation(const std::string &name) {
            constexpr std::string_view prefix = "Etc/GMT";
            if (name.rfind(prefix, 0) != 0) {
                return "UTC";
            }
            const std::string rest   = name.substr(prefix.size());
            std::string       text   = rest.front() == '+' ? "-" : "+";
            const std::string digits = rest.substr(1);
            if (digits.size() == 1) {
                text.push_back('0');
            }
            text += digits;
            return text;
        }

        std::string read_bytes(const std::filesystem::path &path) {
            std::ifstream stream(path, std::ios::binary);
            if (!stream) {
                throw ZoneError("tzdb 里没有这个时区: " + path.filename().string());
            }
            return std::string((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        }
    }  // namespace

    ZoneError::ZoneError(const std::string &message) : std::runtime_error(message) {
    }

    Zone load(std::string_view name) {
        const auto key = canonical(name);
        if (const auto offset = fixed_offset(key)) {
            Zone zone;
            zone.fixed_              = *offset;
            zone.fixed_abbreviation_ = fixed_abbreviation(key);
            return zone;
        }
        std::filesystem::path directory;
        try {
            directory = detail::zoneinfo_dir();
        } catch (const std::exception &error) {
            throw ZoneError("tzdb 无法就绪: " + std::string(error.what()));
        }
        std::string bytes;
        try {
            bytes = read_bytes(directory / std::filesystem::path(key));
        } catch (const ZoneError &) {
            throw ZoneError("tzdb 里没有这个时区: " + key);
        }
        try {
            Zone zone;
            zone.tzif_ = std::make_shared<const detail::Tzif>(detail::Tzif::parse(bytes));
            return zone;
        } catch (const std::exception &error) {
            throw ZoneError("解析 TZif 失败 " + key + ": " + error.what());
        }
    }

    OffsetInfo Zone::offset_info(std::int64_t timestamp) const {
        if (!tzif_) {
            return OffsetInfo{fixed_, fixed_abbreviation_, false};
        }
        const auto info = tzif_->offset_info(timestamp);
        return OffsetInfo{info.offset, info.abbreviation, info.isdst};
    }

    Zone load_posix(std::string_view spec) {
        try {
            Zone zone;
            zone.tzif_ = std::make_shared<const detail::Tzif>(detail::Tzif::from_posix(std::string(spec)));
            return zone;
        } catch (const std::exception &error) {
            throw ZoneError("POSIX TZ 非法: " + std::string(spec) + ": " + error.what());
        }
    }

    std::vector<std::int64_t> transitions(std::string_view name, std::int64_t start, std::int64_t end) {
        return load(name).transitions_between(start, end);
    }

    std::vector<std::int64_t> Zone::transitions_between(std::int64_t start, std::int64_t end) const {
        return tzif_ ? tzif_->transitions_between(start, end) : std::vector<std::int64_t>{};
    }

    int Zone::offset_at(std::int64_t timestamp) const {
        return offset_info(timestamp).offset;
    }

    LocalKind Zone::classify(const Civil &civil) const {
        if (!tzif_) {
            return LocalKind::OK;
        }
        switch (tzif_->candidate_count(civil)) {
            case 0:
                return LocalKind::GAP;
            case 1:
                return LocalKind::OK;
            default:
                return LocalKind::FOLD;
        }
    }

    std::int64_t Zone::to_timestamp(const Civil &civil) const {
        if (!tzif_) {
            return epoch_seconds(civil) - fixed_;
        }
        return tzif_->resolve_before(civil);
    }

    std::vector<std::string> zones() {
        return detail::listing(detail::ensure());
    }

    bool contains(std::string_view name) {
        const auto key = canonical(name);
        if (fixed_offset(key)) {
            return true;
        }
        const auto names = zones();
        return std::find(names.begin(), names.end(), key) != names.end();
    }

    std::string iana_version() {
        return detail::iana_version();
    }

}  // namespace panshi::data
