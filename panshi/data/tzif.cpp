// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "tzif.h"

namespace panshi::data::detail {
    namespace {
        constexpr std::int64_t kSecondsPerDay = 86'400;

        std::uint32_t be32(const char *data) {
            return (static_cast<std::uint32_t>(static_cast<unsigned char>(data[0])) << 24) |
                   (static_cast<std::uint32_t>(static_cast<unsigned char>(data[1])) << 16) |
                   (static_cast<std::uint32_t>(static_cast<unsigned char>(data[2])) << 8) |
                   static_cast<std::uint32_t>(static_cast<unsigned char>(data[3]));
        }

        std::int32_t bei32(const char *data) {
            return static_cast<std::int32_t>(be32(data));
        }

        std::int64_t bei64(const char *data) {
            std::uint64_t value = 0;
            for (int index = 0; index < 8; ++index) {
                value = (value << 8) | static_cast<unsigned char>(data[index]);
            }
            return static_cast<std::int64_t>(value);
        }

        std::int64_t floor_div(std::int64_t value, std::int64_t divisor) {
            const std::int64_t quotient = value / divisor;
            return (value % divisor != 0 && ((value < 0) != (divisor < 0))) ? quotient - 1 : quotient;
        }

        std::int64_t days_from_civil(int year, int month, int day) {
            year -= month <= 2;
            const int      era = (year >= 0 ? year : year - 399) / 400;
            const unsigned yoe = static_cast<unsigned>(year - era * 400);
            const unsigned doy = static_cast<unsigned>((153 * (month + (month > 2 ? -3 : 9)) + 2) / 5 + day - 1);
            const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
            return static_cast<std::int64_t>(era) * 146097 + static_cast<std::int64_t>(doe) - 719468;
        }

        int weekday_from_days(std::int64_t days) {
            const std::int64_t value = (days + 4) % 7;  // 1970-01-01 是周四
            return static_cast<int>((value + 7) % 7);
        }

        bool is_leap(int year) {
            return (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
        }

        int days_in_month(int year, int month) {
            static const int table[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
            if (month == 2 && is_leap(year)) {
                return 29;
            }
            return table[month - 1];
        }

        struct Counts {
            std::uint32_t isutcnt  = 0;
            std::uint32_t isstdcnt = 0;
            std::uint32_t leapcnt  = 0;
            std::uint32_t timecnt  = 0;
            std::uint32_t typecnt  = 0;
            std::uint32_t charcnt  = 0;
        };

        Counts read_counts(const std::string &data, std::size_t offset) {
            if (offset + 44 > data.size()) {
                throw std::runtime_error("TZif 头部不完整");
            }
            Counts counts;
            counts.isutcnt  = be32(data.data() + offset + 20);
            counts.isstdcnt = be32(data.data() + offset + 24);
            counts.leapcnt  = be32(data.data() + offset + 28);
            counts.timecnt  = be32(data.data() + offset + 32);
            counts.typecnt  = be32(data.data() + offset + 36);
            counts.charcnt  = be32(data.data() + offset + 40);
            if (counts.typecnt == 0 || counts.typecnt > 256 || counts.charcnt == 0) {
                throw std::runtime_error("TZif type 数非法");
            }
            return counts;
        }

        std::size_t block_size(const Counts &counts, int width) {
            return static_cast<std::size_t>(counts.timecnt) * (width + 1) +
                   static_cast<std::size_t>(counts.typecnt) * 6 + counts.charcnt +
                   static_cast<std::size_t>(counts.leapcnt) * (width + 4) + counts.isstdcnt + counts.isutcnt;
        }
    }  // namespace

    std::int64_t epoch_seconds(const Civil &civil) {
        return days_from_civil(civil.year, civil.month, civil.day) * kSecondsPerDay + civil.hour * 3600 +
               civil.minute * 60 + civil.second;
    }

    Civil civil_from_epoch(std::int64_t timestamp) {
        const std::int64_t days    = floor_div(timestamp, kSecondsPerDay);
        std::int64_t       seconds = timestamp - days * kSecondsPerDay;
        // Howard Hinnant 的 civil_from_days
        std::int64_t       z     = days + 719468;
        const std::int64_t era   = (z >= 0 ? z : z - 146096) / 146097;
        const unsigned     doe   = static_cast<unsigned>(z - era * 146097);
        const unsigned     yoe   = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
        const std::int64_t year  = static_cast<std::int64_t>(yoe) + era * 400;
        const unsigned     doy   = doe - (365 * yoe + yoe / 4 - yoe / 100);
        const unsigned     mp    = (5 * doy + 2) / 153;
        const unsigned     day   = doy - (153 * mp + 2) / 5 + 1;
        const unsigned     month = mp < 10 ? mp + 3 : mp - 9;
        Civil              civil;
        civil.year  = static_cast<int>(year + (month <= 2));
        civil.month = static_cast<int>(month);
        civil.day   = static_cast<int>(day);
        civil.hour  = static_cast<int>(seconds / 3600);
        seconds %= 3600;
        civil.minute = static_cast<int>(seconds / 60);
        civil.second = static_cast<int>(seconds % 60);
        return civil;
    }

    namespace {
        std::int32_t parse_offset(std::string_view text, std::size_t &position) {
            int sign = 1;
            if (position < text.size() && (text[position] == '+' || text[position] == '-')) {
                sign = text[position] == '-' ? -1 : 1;
                ++position;
            }
            const auto number = [&](int &out) {
                if (position >= text.size() || !std::isdigit(static_cast<unsigned char>(text[position]))) {
                    return false;
                }
                out = 0;
                while (position < text.size() && std::isdigit(static_cast<unsigned char>(text[position]))) {
                    out = out * 10 + (text[position] - '0');
                    ++position;
                }
                return true;
            };
            int hours   = 0;
            int minutes = 0;
            int seconds = 0;
            if (!number(hours)) {
                throw std::runtime_error("TZif footer 偏移非法");
            }
            if (position < text.size() && text[position] == ':') {
                ++position;
                number(minutes);
                if (position < text.size() && text[position] == ':') {
                    ++position;
                    number(seconds);
                }
            }
            return sign * (hours * 3600 + minutes * 60 + seconds);
        }

        std::string read_name(std::string_view text, std::size_t &position) {
            if (position < text.size() && text[position] == '<') {
                const auto end = text.find('>', position);
                if (end == std::string_view::npos) {
                    throw std::runtime_error("TZif footer 名字未闭合");
                }
                std::string name(text.substr(position + 1, end - position - 1));
                position = end + 1;
                return name;
            }
            const auto start = position;
            while (position < text.size() && std::isalpha(static_cast<unsigned char>(text[position]))) {
                ++position;
            }
            return std::string(text.substr(start, position - start));
        }

        void parse_rule(std::string_view text, std::size_t &position, int &kind, int &a, int &b, int &c) {
            if (position >= text.size()) {
                throw std::runtime_error("TZif footer 规则缺失");
            }
            if (text[position] == 'J') {
                kind = 0;
                ++position;
                a = 0;
                while (position < text.size() && std::isdigit(static_cast<unsigned char>(text[position]))) {
                    a = a * 10 + (text[position] - '0');
                    ++position;
                }
                return;
            }
            if (text[position] == 'M') {
                kind = 2;
                ++position;
                const auto number = [&]() {
                    int value = 0;
                    while (position < text.size() && std::isdigit(static_cast<unsigned char>(text[position]))) {
                        value = value * 10 + (text[position] - '0');
                        ++position;
                    }
                    return value;
                };
                a = number();
                ++position;  // '.'
                b = number();
                ++position;  // '.'
                c = number();
                return;
            }
            kind = 1;
            a    = 0;
            while (position < text.size() && std::isdigit(static_cast<unsigned char>(text[position]))) {
                a = a * 10 + (text[position] - '0');
                ++position;
            }
        }

        std::int64_t rule_day(int kind, int a, int b, int c, int year) {
            const std::int64_t jan1 = days_from_civil(year, 1, 1);
            if (kind == 0) {  // Jn: 1..365, 不含 2 月 29
                std::int64_t offset = a - 1;
                if (is_leap(year) && a >= 60) {
                    ++offset;
                }
                return jan1 + offset;
            }
            if (kind == 1) {  // n: 0..365, 含 2 月 29
                return jan1 + a;
            }
            // Mm.w.d
            const std::int64_t first   = days_from_civil(year, a, 1);
            const int          weekday = weekday_from_days(first);
            int                day     = 1 + ((c - weekday + 7) % 7) + (b - 1) * 7;
            const int          last    = days_in_month(year, a);
            while (day > last) {
                day -= 7;
            }
            return days_from_civil(year, a, day);
        }
    }  // namespace

    Tzif Tzif::parse(const std::string &data) {
        if (data.size() < 44 || data.compare(0, 4, "TZif") != 0) {
            throw std::runtime_error("不是合法的 TZif");
        }
        const char  version = data[4];
        const bool  modern  = version == '2' || version == '3' || version == '4';
        Counts      counts  = read_counts(data, 0);
        std::size_t offset  = 44;
        int         width   = 4;
        if (modern) {
            offset += block_size(counts, 4);
            if (offset + 44 > data.size()) {
                throw std::runtime_error("TZif 缺少 64 位块");
            }
            counts = read_counts(data, offset);
            offset += 44;
            width = 8;
        }

        Tzif result;
        result.types_.resize(counts.typecnt);
        for (std::uint32_t index = 0; index < counts.timecnt; ++index) {
            Transition transition{};
            transition.at = width == 8 ? bei64(data.data() + offset) : bei32(data.data() + offset);
            offset += width;
            result.transitions_.push_back(transition);
        }
        for (std::uint32_t index = 0; index < counts.timecnt; ++index) {
            result.transitions_[index].type = static_cast<std::uint8_t>(data[offset + index]);
        }
        offset += counts.timecnt;
        std::vector<std::uint8_t> abbrinds(counts.typecnt);
        for (std::uint32_t index = 0; index < counts.typecnt; ++index) {
            result.types_[index].offset = bei32(data.data() + offset);
            result.types_[index].dst    = data[offset + 4] != 0;
            abbrinds[index]             = static_cast<std::uint8_t>(data[offset + 5]);
            offset += 6;
        }
        for (std::uint32_t index = 0; index < counts.typecnt; ++index) {
            if (abbrinds[index] >= counts.charcnt) {
                throw std::runtime_error("TZif 缩写下标越界");
            }
            const char *begin  = data.data() + offset + abbrinds[index];
            const auto *stop   = static_cast<const char *>(std::memchr(begin, 0, counts.charcnt - abbrinds[index]));
            const auto  length = stop == nullptr ? counts.charcnt - abbrinds[index]
                                                 : static_cast<std::size_t>(stop - begin);
            result.types_[index].abbreviation.assign(begin, length);
        }
        offset += counts.charcnt;
        result.default_index_ = 0;
        for (std::uint32_t index = 0; index < counts.typecnt; ++index) {
            if (!result.types_[index].dst) {
                result.default_index_ = index;
                break;
            }
        }
        offset += static_cast<std::size_t>(counts.leapcnt) * (width + 4);
        offset += counts.isstdcnt;
        offset += counts.isutcnt;

        if (modern && offset < data.size() && data[offset] == '\n') {
            const auto end = data.find('\n', offset + 1);
            if (end == std::string::npos) {
                throw std::runtime_error("TZif footer 未闭合");
            }
            result.footer_ = parse_footer(data.substr(offset + 1, end - offset - 1));
        }
        return result;
    }

    Tzif::Footer Tzif::parse_footer(const std::string &text) {
        std::size_t position = 0;
        Footer      footer;
        footer.std_abbreviation = read_name(text, position);
        if (footer.std_abbreviation.empty()) {
            throw std::runtime_error("TZif footer 缺少标准时区名");
        }
        footer.std_offset = -parse_offset(text, position);
        footer.dst_offset = footer.std_offset;
        footer.valid      = true;
        if (position == text.size()) {
            return footer;
        }
        footer.dst_abbreviation = read_name(text, position);
        if (footer.dst_abbreviation.empty()) {
            throw std::runtime_error("TZif footer 缺少夏令时名");
        }
        footer.has_dst    = true;
        footer.dst_offset = footer.std_offset + 3600;
        if (position < text.size() && text[position] != ',') {
            footer.dst_offset = -parse_offset(text, position);
        }
        if (position >= text.size() || text[position] != ',') {
            throw std::runtime_error("TZif footer 有夏令时名但没有换季规则");
        }
        ++position;
        parse_rule(text, position, footer.start.kind, footer.start.a, footer.start.b, footer.start.c);
        if (position < text.size() && text[position] == '/') {
            ++position;
            footer.start.seconds = parse_offset(text, position);
        }
        if (position >= text.size() || text[position] != ',') {
            throw std::runtime_error("TZif footer 缺少结束规则");
        }
        ++position;
        parse_rule(text, position, footer.end.kind, footer.end.a, footer.end.b, footer.end.c);
        if (position < text.size() && text[position] == '/') {
            ++position;
            footer.end.seconds = parse_offset(text, position);
        }
        if (position != text.size()) {
            throw std::runtime_error("TZif footer 尾部有多余内容");
        }
        return footer;
    }

    Tzif Tzif::from_posix(const std::string &spec) {
        Tzif   zone;
        Footer footer = parse_footer(spec);
        zone.types_.push_back(Type{footer.std_offset, false, footer.std_abbreviation});
        zone.default_index_ = 0;
        zone.footer_        = std::move(footer);
        return zone;
    }

    std::vector<std::int64_t> Tzif::transitions_between(std::int64_t start, std::int64_t end) const {
        if (end <= start) {
            return {};
        }
        std::vector<std::int64_t> candidates;
        for (const auto &item : transitions_) {
            if (start <= item.at && item.at < end) {
                candidates.push_back(item.at);
            }
        }
        if (footer_.valid && footer_.has_dst) {
            const std::int64_t first =
                civil_from_epoch(std::max(start, transitions_.empty() ? start : transitions_.back().at + 1)).year;
            const auto add = [&](const Rule &rule, std::int32_t offset) {
                for (std::int64_t year = first; year <= civil_from_epoch(end).year; ++year) {
                    const std::int64_t at = rule_day(rule.kind, rule.a, rule.b, rule.c, static_cast<int>(year)) *
                                                kSecondsPerDay +
                                            rule.seconds - offset;
                    if (start <= at && at < end) {
                        candidates.push_back(at);
                    }
                }
            };
            add(footer_.start, footer_.std_offset);
            add(footer_.end, footer_.dst_offset);
        }
        std::sort(candidates.begin(), candidates.end());
        candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());
        std::vector<std::int64_t> changes;
        for (const auto at : candidates) {
            if (!(offset_info(at - 1) == offset_info(at))) {
                changes.push_back(at);
            }
        }
        return changes;
    }

    OffsetInfo Tzif::offset_info(std::int64_t timestamp) const {
        if (transitions_.empty()) {
            return footer_.valid ? footer_info(timestamp) : type_info(static_cast<std::uint8_t>(default_index_));
        }
        if (timestamp < transitions_.front().at) {
            return type_info(static_cast<std::uint8_t>(default_index_));
        }
        if (timestamp > transitions_.back().at && footer_.valid) {
            return footer_info(timestamp);
        }
        std::size_t low  = 0;
        std::size_t high = transitions_.size();
        while (low < high) {
            const std::size_t middle = (low + high) / 2;
            if (transitions_[middle].at <= timestamp) {
                low = middle + 1;
            } else {
                high = middle;
            }
        }
        return type_info(transitions_[low - 1].type);
    }

    std::int32_t Tzif::offset_at(std::int64_t timestamp) const {
        return offset_info(timestamp).offset;
    }

    OffsetInfo Tzif::type_info(std::uint8_t index) const {
        const auto &type = types_[index];
        return OffsetInfo{type.offset, type.abbreviation, type.dst};
    }

    OffsetInfo Tzif::footer_info(std::int64_t timestamp) const {
        if (!footer_.has_dst) {
            return OffsetInfo{footer_.std_offset, footer_.std_abbreviation, false};
        }
        const int          year = civil_from_epoch(timestamp).year;
        const std::int64_t start =
            rule_day(footer_.start.kind, footer_.start.a, footer_.start.b, footer_.start.c, year) * kSecondsPerDay +
            footer_.start.seconds - footer_.std_offset;
        const std::int64_t end = rule_day(footer_.end.kind, footer_.end.a, footer_.end.b, footer_.end.c, year) *
                                     kSecondsPerDay +
                                 footer_.end.seconds - footer_.dst_offset;
        const bool         dst = start < end ? (timestamp >= start && timestamp < end)
                                             : (timestamp >= start || timestamp < end);
        if (dst) {
            return OffsetInfo{footer_.dst_offset, footer_.dst_abbreviation, true};
        }
        return OffsetInfo{footer_.std_offset, footer_.std_abbreviation, false};
    }

    namespace {
        std::vector<std::int64_t> candidates(const Tzif &zone, const Civil &civil) {
            const std::int64_t        wall    = epoch_seconds(civil);
            std::vector<std::int32_t> offsets = {
                zone.offset_at(wall - kSecondsPerDay),
                zone.offset_at(wall),
                zone.offset_at(wall + kSecondsPerDay),
            };
            std::sort(offsets.begin(), offsets.end());
            offsets.erase(std::unique(offsets.begin(), offsets.end()), offsets.end());
            std::vector<std::int64_t> instants;
            for (const auto offset : offsets) {
                const std::int64_t instant = wall - offset;
                if (instant + zone.offset_at(instant) == wall) {
                    instants.push_back(instant);
                }
            }
            std::sort(instants.begin(), instants.end());
            return instants;
        }
    }  // namespace

    int Tzif::candidate_count(const Civil &civil) const {
        return static_cast<int>(candidates(*this, civil).size());
    }

    std::int64_t Tzif::resolve_before(const Civil &civil) const {
        const auto instants = candidates(*this, civil);
        if (!instants.empty()) {
            return instants.front();
        }
        const std::int64_t wall = epoch_seconds(civil);
        return wall - offset_at(wall - kSecondsPerDay);
    }

}  // namespace panshi::data::detail
