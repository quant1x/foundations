// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace panshi::data::detail {

    /// 不带时区的墙钟时刻。
    struct Civil {
        int year   = 1970;
        int month  = 1;
        int day    = 1;
        int hour   = 0;
        int minute = 0;
        int second = 0;
    };

    /// 墙钟(按 UTC 解释) → Unix 时间戳。
    std::int64_t epoch_seconds(const Civil &civil);

    /// Unix 时间戳 → 墙钟(按 UTC 解释)。
    Civil civil_from_epoch(std::int64_t timestamp);

    /// 某时刻的偏移、缩写与 DST 标志。
    struct OffsetInfo {
        std::int32_t offset = 0;
        std::string  abbreviation;
        bool         isdst = false;

        bool operator==(const OffsetInfo &) const = default;
    };

    /// 一个 TZif 文件(v1/v2/v3)的解析结果与查询。
    class Tzif {
    public:
        /// 解析 TZif 字节; 结构异常时抛 std::runtime_error。
        static Tzif parse(const std::string &data);

        /// 只用一条 POSIX TZ 字符串构造; 没有转移表, 残缺时抛 std::runtime_error。
        static Tzif from_posix(const std::string &spec);

        /// 区间 [start, end) 内规则发生变化的时刻, 升序。
        [[nodiscard]] std::vector<std::int64_t> transitions_between(std::int64_t start, std::int64_t end) const;

        /// 某时刻的偏移、缩写与 DST 标志。
        [[nodiscard]] OffsetInfo offset_info(std::int64_t timestamp) const;

        /// 某时刻的 UTC 偏移, 单位秒。
        [[nodiscard]] std::int32_t offset_at(std::int64_t timestamp) const;

        /// 墙钟时刻对应的真实时刻个数: 0 缺口, 1 正常, 2 折叠。
        [[nodiscard]] int candidate_count(const Civil &civil) const;

        /// 用跳前偏移把墙钟推成时间戳(缺口与折叠都取较早一侧)。
        [[nodiscard]] std::int64_t resolve_before(const Civil &civil) const;

    private:
        struct Transition {
            std::int64_t at;
            std::uint8_t type;
        };
        struct Type {
            std::int32_t offset;
            bool         dst;
            std::string  abbreviation;
        };
        struct Rule {
            int kind    = 0;  // 0=Jn, 1=n, 2=Mm.w.d
            int a       = 0;
            int b       = 0;
            int c       = 0;
            int seconds = 7200;
        };
        struct Footer {
            bool         valid      = false;
            bool         has_dst    = false;
            std::int32_t std_offset = 0;
            std::int32_t dst_offset = 0;
            std::string  std_abbreviation;
            std::string  dst_abbreviation;
            Rule         start;
            Rule         end;
        };

        std::vector<Transition> transitions_;
        std::vector<Type>       types_;
        Footer                  footer_;
        std::size_t             default_index_ = 0;

        static Footer parse_footer(const std::string &text);

        [[nodiscard]] OffsetInfo footer_info(std::int64_t timestamp) const;
        [[nodiscard]] OffsetInfo type_info(std::uint8_t index) const;
    };

}  // namespace panshi::data::detail
