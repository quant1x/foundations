// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <string>
#include <unordered_map>

#include "region.hpp"

namespace panshi::data {
    namespace {
        constexpr const char *kDefaultTimezone = "UTC";

        const std::unordered_map<std::string, std::string> &table() {
            static const std::unordered_map<std::string, std::string> mapping = {
                {"CN", "Asia/Shanghai"},
                {"HK", "Asia/Hong_Kong"},
                {"MO", "Asia/Macau"},
                {"TW", "Asia/Taipei"},
                {"SG", "Asia/Singapore"},
                {"JP", "Asia/Tokyo"},
                {"US", "America/New_York"},
                {"GB", "Europe/London"},
                {"EU", "Europe/Berlin"},
                {"GH", "Africa/Accra"},
                {"DJ", "Africa/Djibouti"},
                {"SL", "Africa/Freetown"},
                // UEMOA 八国
                {"BJ", "Africa/Porto-Novo"},
                {"BF", "Africa/Ouagadougou"},
                {"CI", "Africa/Abidjan"},
                {"GW", "Africa/Bissau"},
                {"ML", "Africa/Bamako"},
                {"NE", "Africa/Niamey"},
                {"SN", "Africa/Dakar"},
                {"TG", "Africa/Lome"},
            };
            return mapping;
        }
    }  // namespace

    std::string timezone_of(std::string_view iso_code) {
        const auto found = table().find(std::string(iso_code));
        return found == table().end() ? std::string(kDefaultTimezone) : found->second;
    }

}  // namespace panshi::data
