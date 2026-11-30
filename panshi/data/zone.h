// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#include "tzif.h"

namespace panshi::data {

    /// 不带时区的墙钟时刻。
    using Civil = detail::Civil;

    /// 墙钟时刻在该时区的类型。
    enum class LocalKind {
        OK,
        GAP,
        FOLD,
    };

    /// 某时刻的偏移、缩写与 DST 标志。
    struct OffsetInfo {
        std::int32_t offset = 0;
        std::string  abbreviation;
        bool         isdst = false;
    };

    /// 时区解析或换算失败的原因。
    class ZoneError : public std::runtime_error {
    public:
        explicit ZoneError(const std::string &message);
    };

    /// 一个可用的时区: 命名时区读 TZif, 固定偏移不触盘。
    class Zone {
    public:
        /// 某时刻的偏移、缩写与 DST 标志。
        [[nodiscard]] OffsetInfo offset_info(std::int64_t timestamp) const;

        /// 某时刻的 UTC 偏移, 单位秒。
        [[nodiscard]] int offset_at(std::int64_t timestamp) const;

        /// 墙钟时刻的类型。
        [[nodiscard]] LocalKind classify(const Civil &civil) const;

        /// 墙钟转 Unix 时间戳, 单位秒; 缺口取跳前偏移, 折叠取较早一次。
        [[nodiscard]] std::int64_t to_timestamp(const Civil &civil) const;

        /// 区间 [start, end) 内规则发生变化的时刻, 升序。
        [[nodiscard]] std::vector<std::int64_t> transitions_between(std::int64_t start, std::int64_t end) const;

    private:
        friend Zone load(std::string_view name);
        friend Zone load_posix(std::string_view spec);

        Zone() = default;

        std::shared_ptr<const detail::Tzif> tzif_;
        int                                 fixed_ = 0;
        std::string                         fixed_abbreviation_;
    };

    /// 按时区名取 [`Zone`]; 固定偏移直接构造, 不触发下载。
    Zone load(std::string_view name);

    /// 把 POSIX TZ 字符串解析成 [`Zone`], 不读盘、不碰 tzdb。
    Zone load_posix(std::string_view spec);

    /// 区间 [start, end) 内该时区规则发生变化的时刻, 升序。
    std::vector<std::int64_t> transitions(std::string_view name, std::int64_t start, std::int64_t end);

    /// 当前 tzdb 的全部时区名, 去重后排序。
    std::vector<std::string> zones();

    /// 某个时区名是否可用; 固定偏移直接为真, 不触盘。
    bool contains(std::string_view name);

    /// 当前版本的 IANA 版本号(如 2026f); 未记录时为空串。
    std::string iana_version();

}  // namespace panshi::data
