// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <limits>
#include <sstream>
#include <type_traits>
#include <unordered_map>
#include <unordered_set>

#include "mpr/yaml/yaml.h"

namespace mpr::yaml {

    namespace {

        constexpr std::string_view inline_start    = "-?:,[]{}#&*!|>'\"%@`";
        constexpr std::string_view trailing_quotes = ":,[]{}#&*!|>'\"%@`";

        const std::vector<std::string_view> null_values = {"", "~", "null", "Null", "NULL"};
        const std::vector<std::string_view> true_values = {
            "true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON"};
        const std::vector<std::string_view> false_values = {
            "false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF"};
        const std::vector<std::string_view> special_floats = {
            ".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF", "-.inf", "-.Inf", "-.INF", ".nan", ".NaN", ".NAN"};
        const std::vector<std::string_view> core_tags = {
            "!!str", "!!int", "!!float", "!!bool", "!!null", "!!map", "!!seq"};

        std::string fold(const std::vector<std::string> &lines);
        std::string chomp_value(const std::string &text, char chomp);
        std::string format_float(double value);

        bool contains(const std::vector<std::string_view> &values, std::string_view text) {
            return std::find(values.begin(), values.end(), text) != values.end();
        }

        std::string message_with_line(ErrorKind kind, std::size_t line, const std::string &message) {
            (void)kind;
            if (line > 0) {
                return "第 " + std::to_string(line) + " 行: " + message;
            }
            return message;
        }

        std::string_view trim_space(std::string_view text) {
            std::size_t begin = 0;
            std::size_t end   = text.size();
            while (begin < end && (text[begin] == ' ' || text[begin] == '\t')) {
                ++begin;
            }
            while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t')) {
                --end;
            }
            return text.substr(begin, end - begin);
        }

        std::string_view trim_right(std::string_view text) {
            std::size_t end = text.size();
            while (end > 0 && (text[end - 1] == ' ' || text[end - 1] == '\t')) {
                --end;
            }
            return text.substr(0, end);
        }

        std::string_view trim_left(std::string_view text) {
            std::size_t begin = 0;
            while (begin < text.size() && text[begin] == ' ') {
                ++begin;
            }
            return text.substr(begin);
        }

        std::vector<std::string> split_lines(std::string_view text) {
            if (text.substr(0, 3) == "\xEF\xBB\xBF") {
                text.remove_prefix(3);
            }
            std::string normalized(text);
            normalized.erase(std::remove(normalized.begin(), normalized.end(), '\r'), normalized.end());
            std::vector<std::string> lines;
            std::size_t              start = 0;
            while (true) {
                auto end = normalized.find('\n', start);
                if (end == std::string::npos) {
                    lines.push_back(normalized.substr(start));
                    break;
                }
                lines.push_back(normalized.substr(start, end - start));
                start = end + 1;
            }
            if (lines.back().empty()) {
                lines.pop_back();
            }
            return lines;
        }

        std::pair<std::string_view, std::string_view> split_comment(std::string_view text) {
            std::uint8_t quote = 0;
            std::size_t  index = 0;
            while (index < text.size()) {
                const char character = text[index];
                if (quote == '\'') {
                    if (character == '\'') {
                        if (index + 1 < text.size() && text[index + 1] == '\'') {
                            index += 2;
                            continue;
                        }
                        quote = 0;
                    }
                } else if (quote == '"') {
                    if (character == '\\') {
                        index += 2;
                        continue;
                    }
                    if (character == '"') {
                        quote = 0;
                    }
                } else if (character == '\'' || character == '"') {
                    quote = static_cast<std::uint8_t>(character);
                } else if (character == '#' && (index == 0 || text[index - 1] == ' ' || text[index - 1] == '\t')) {
                    return {trim_right(text.substr(0, index)), trim_right(text.substr(index))};
                }
                ++index;
            }
            return {trim_right(text), {}};
        }

        struct KeySplit {
            std::string_view key;
            std::string_view rest;
        };

        std::optional<KeySplit> split_key(std::string_view text) {
            std::uint8_t quote = 0;
            int          depth = 0;
            std::size_t  index = 0;
            while (index < text.size()) {
                const char character = text[index];
                if (quote == '\'') {
                    if (character == '\'') {
                        if (index + 1 < text.size() && text[index + 1] == '\'') {
                            index += 2;
                            continue;
                        }
                        quote = 0;
                    }
                } else if (quote == '"') {
                    if (character == '\\') {
                        index += 2;
                        continue;
                    }
                    if (character == '"') {
                        quote = 0;
                    }
                } else if (character == '\'' || character == '"') {
                    quote = static_cast<std::uint8_t>(character);
                } else if (character == '[' || character == '{') {
                    ++depth;
                } else if (character == ']' || character == '}') {
                    --depth;
                } else if (character == ':' && depth == 0 &&
                           (index + 1 == text.size() || text[index + 1] == ' ' || text[index + 1] == '\t')) {
                    return KeySplit{trim_right(text.substr(0, index)), trim_space(text.substr(index + 1))};
                }
                ++index;
            }
            return std::nullopt;
        }

        bool is_sequence_line(std::string_view text) {
            return text == "-" || text.substr(0, 2) == "- ";
        }

        bool is_explicit_key(std::string_view text) {
            return text == "?" || text.starts_with("? ");
        }

        bool is_value_indicator(std::string_view text) {
            return text == ":" || text.starts_with(": ");
        }

        std::size_t leading_spaces(std::string_view text, std::size_t line) {
            const std::size_t count = std::min(text.find_first_not_of(' '), text.size());
            if (text.find('\t') == count) {
                throw Error(ErrorKind::syntax, line, "缩进不能用 Tab");
            }
            return count;
        }

        bool is_blank(std::string_view text) {
            return trim_space(text).empty();
        }

        bool is_comment(std::string_view text) {
            return trim_left(text).substr(0, 1) == "#";
        }

        bool flow_balanced(std::string_view text) {
            int          depth = 0;
            std::uint8_t quote = 0;
            std::size_t  index = 0;
            while (index < text.size()) {
                const char character = text[index];
                if (quote == '\'') {
                    if (character == '\'') {
                        if (index + 1 < text.size() && text[index + 1] == '\'') {
                            ++index;
                        } else {
                            quote = 0;
                        }
                    }
                } else if (quote == '"') {
                    if (character == '\\') {
                        ++index;
                    } else if (character == '"') {
                        quote = 0;
                    }
                } else if (character == '\'' || character == '"') {
                    quote = static_cast<std::uint8_t>(character);
                } else if (character == '[' || character == '{') {
                    ++depth;
                } else if (character == ']' || character == '}') {
                    --depth;
                    if (depth < 0) {
                        return true;
                    }
                }
                ++index;
            }
            return depth == 0 && quote == 0;
        }

        std::optional<std::string> strip_underscores(std::string_view text) {
            if (text.starts_with('_') || text.ends_with('_') || text.find("__") != std::string_view::npos) {
                return std::nullopt;
            }
            std::string cleaned;
            cleaned.reserve(text.size());
            for (const char character : text) {
                if (character != '_') {
                    cleaned.push_back(character);
                }
            }
            return cleaned;
        }

        bool is_digit(char character, int radix) {
            int value = -1;
            if (character >= '0' && character <= '9') {
                value = character - '0';
            } else if (character >= 'a' && character <= 'f') {
                value = 10 + (character - 'a');
            } else if (character >= 'A' && character <= 'F') {
                value = 10 + (character - 'A');
            }
            return value >= 0 && value < radix;
        }

        enum class IntKind { not_int, ok, overflow };

        struct IntResult {
            IntKind      kind  = IntKind::not_int;
            std::int64_t value = 0;
        };

        IntResult parse_int(std::string_view text) {
            const auto cleaned = strip_underscores(text);
            if (!cleaned) {
                return {};
            }
            std::string_view body     = *cleaned;
            const bool       negative = body.starts_with('-');
            if (negative || body.starts_with('+')) {
                body.remove_prefix(1);
            }
            int radix = 10;
            if (body.substr(0, 2) == "0b" || body.substr(0, 2) == "0B") {
                radix = 2;
                body.remove_prefix(2);
            } else if (body.substr(0, 2) == "0o" || body.substr(0, 2) == "0O") {
                radix = 8;
                body.remove_prefix(2);
            } else if (body.substr(0, 2) == "0x" || body.substr(0, 2) == "0X") {
                radix = 16;
                body.remove_prefix(2);
            }
            if (body.empty()) {
                return {};
            }
            for (const char character : body) {
                if (!is_digit(character, radix)) {
                    return {};
                }
            }
            if (radix == 10 && body.size() > 1 && body.front() == '0') {
                return {};
            }
            std::uint64_t magnitude = 0;
            for (const char character : body) {
                const int digit = character <= '9' ? character - '0'
                                                   : (character <= 'F' ? 10 + character - 'A' : 10 + character - 'a');
                if (magnitude > (std::numeric_limits<std::uint64_t>::max() - static_cast<std::uint64_t>(digit)) /
                                    static_cast<std::uint64_t>(radix)) {
                    return {IntKind::overflow, 0};
                }
                magnitude = magnitude * static_cast<std::uint64_t>(radix) + static_cast<std::uint64_t>(digit);
            }
            if (negative) {
                constexpr std::uint64_t limit = std::uint64_t{1} << 63;
                if (magnitude > limit) {
                    return {IntKind::overflow, 0};
                }
                if (magnitude == limit) {
                    return {IntKind::ok, std::numeric_limits<std::int64_t>::min()};
                }
                return {IntKind::ok, -static_cast<std::int64_t>(magnitude)};
            }
            if (magnitude > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max())) {
                return {IntKind::overflow, 0};
            }
            return {IntKind::ok, static_cast<std::int64_t>(magnitude)};
        }

        bool float_syntax(std::string_view text) {
            std::size_t index = 0;
            if (text.starts_with('+') || text.starts_with('-')) {
                ++index;
            }
            const std::size_t integer_start = index;
            while (index < text.size() && text[index] >= '0' && text[index] <= '9') {
                ++index;
            }
            const std::size_t integer_digits  = index - integer_start;
            std::size_t       fraction_digits = 0;
            bool              has_dot         = false;
            if (index < text.size() && text[index] == '.') {
                has_dot = true;
                ++index;
                const std::size_t start = index;
                while (index < text.size() && text[index] >= '0' && text[index] <= '9') {
                    ++index;
                }
                fraction_digits = index - start;
            }
            bool has_exponent = false;
            if (index < text.size() && (text[index] == 'e' || text[index] == 'E')) {
                has_exponent = true;
                ++index;
                if (index < text.size() && (text[index] == '+' || text[index] == '-')) {
                    ++index;
                }
                const std::size_t start = index;
                while (index < text.size() && text[index] >= '0' && text[index] <= '9') {
                    ++index;
                }
                if (index == start) {
                    return false;
                }
            }
            return index == text.size() && (has_dot || has_exponent) && (integer_digits > 0 || fraction_digits > 0);
        }

        std::optional<double> parse_float(std::string_view text) {
            const auto cleaned = strip_underscores(text);
            if (!cleaned || !float_syntax(*cleaned)) {
                return std::nullopt;
            }
            // float_syntax 已确认整串是合法浮点字面量, strtod 不会在中途停下。
            return std::strtod(cleaned->c_str(), nullptr);
        }

        bool date_syntax(std::string_view text) {
            if (text.size() != 10 || text[4] != '-' || text[7] != '-') {
                return false;
            }
            for (const std::size_t index : {0U, 1U, 2U, 3U, 5U, 6U, 8U, 9U}) {
                if (text[index] < '0' || text[index] > '9') {
                    return false;
                }
            }
            return true;
        }

        bool valid_date(std::int32_t year, std::uint32_t month, std::uint32_t day) {
            if (year < 1 || month < 1 || month > 12 || day == 0) {
                return false;
            }
            const bool    leap = (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
            std::uint32_t last = 31;
            if (month == 2) {
                last = leap ? 29 : 28;
            } else if (month == 4 || month == 6 || month == 9 || month == 11) {
                last = 30;
            }
            return day <= last;
        }

        Value parse_date(std::string_view text, std::size_t line) {
            Date date;
            date.year  = std::stoi(std::string(text.substr(0, 4)));
            date.month = static_cast<std::uint32_t>(std::stoul(std::string(text.substr(5, 2))));
            date.day   = static_cast<std::uint32_t>(std::stoul(std::string(text.substr(8, 2))));
            if (!valid_date(date.year, date.month, date.day)) {
                throw Error(ErrorKind::syntax, line, "日期 " + std::string(text) + " 不合法");
            }
            return Value(date);
        }

        Value resolve_plain(std::string_view text, std::size_t line) {
            if (contains(null_values, text)) {
                return nullptr;
            }
            if (contains(true_values, text)) {
                return true;
            }
            if (contains(false_values, text)) {
                return false;
            }
            if (contains(special_floats, text)) {
                std::string lowered(text);
                std::transform(lowered.begin(), lowered.end(), lowered.begin(), [](unsigned char character) {
                    return static_cast<char>(std::tolower(character));
                });
                if (lowered.ends_with("nan")) {
                    return std::numeric_limits<double>::quiet_NaN();
                }
                return lowered.front() == '-' ? -std::numeric_limits<double>::infinity()
                                              : std::numeric_limits<double>::infinity();
            }
            const IntResult integer = parse_int(text);
            if (integer.kind == IntKind::ok) {
                return integer.value;
            }
            if (integer.kind == IntKind::overflow) {
                throw Error(ErrorKind::syntax, line, "整数超出 int64 范围");
            }
            if (const auto number = parse_float(text)) {
                return *number;
            }
            if (date_syntax(text)) {
                return parse_date(text, line);
            }
            return std::string(text);
        }

        std::string encode_utf8(char32_t codepoint) {
            std::string out;
            if (codepoint <= 0x7F) {
                out.push_back(static_cast<char>(codepoint));
            } else if (codepoint <= 0x7FF) {
                out.push_back(static_cast<char>(0xC0 | (codepoint >> 6)));
                out.push_back(static_cast<char>(0x80 | (codepoint & 0x3F)));
            } else if (codepoint <= 0xFFFF) {
                out.push_back(static_cast<char>(0xE0 | (codepoint >> 12)));
                out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3F)));
                out.push_back(static_cast<char>(0x80 | (codepoint & 0x3F)));
            } else {
                out.push_back(static_cast<char>(0xF0 | (codepoint >> 18)));
                out.push_back(static_cast<char>(0x80 | ((codepoint >> 12) & 0x3F)));
                out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3F)));
                out.push_back(static_cast<char>(0x80 | (codepoint & 0x3F)));
            }
            return out;
        }

        std::string unquote_single(std::string_view text, std::size_t line) {
            if (text.size() < 2 || text.back() != '\'') {
                throw Error(ErrorKind::syntax, line, "单引号未闭合");
            }
            std::string out(text.substr(1, text.size() - 2));
            std::string replaced;
            for (std::size_t index = 0; index < out.size(); ++index) {
                if (out[index] == '\'' && index + 1 < out.size() && out[index + 1] == '\'') {
                    replaced.push_back('\'');
                    ++index;
                } else {
                    replaced.push_back(out[index]);
                }
            }
            return replaced;
        }

        std::string unquote_double(std::string_view text, std::size_t line) {
            if (text.size() < 2 || text.back() != '"') {
                throw Error(ErrorKind::syntax, line, "双引号未闭合");
            }
            const std::string_view body = text.substr(1, text.size() - 2);
            std::string            out;
            std::size_t            index = 0;
            while (index < body.size()) {
                const char character = body[index];
                if (character != '\\') {
                    out.push_back(character);
                    ++index;
                    continue;
                }
                ++index;
                if (index >= body.size()) {
                    throw Error(ErrorKind::syntax, line, "双引号转义不完整");
                }
                const char marker = body[index];
                switch (marker) {
                    case '0':
                        out.push_back('\0');
                        break;
                    case 'a':
                        out.push_back('\x07');
                        break;
                    case 'b':
                        out.push_back('\x08');
                        break;
                    case 't':
                        out.push_back('\t');
                        break;
                    case 'n':
                        out.push_back('\n');
                        break;
                    case 'v':
                        out.push_back('\x0b');
                        break;
                    case 'f':
                        out.push_back('\x0c');
                        break;
                    case 'r':
                        out.push_back('\r');
                        break;
                    case 'e':
                        out.push_back('\x1b');
                        break;
                    case '"':
                        out.push_back('"');
                        break;
                    case '\\':
                        out.push_back('\\');
                        break;
                    case '/':
                        out.push_back('/');
                        break;
                    case ' ':
                        out.push_back(' ');
                        break;
                    case 'N':
                        out += "\xC2\x85";
                        break;
                    case '_':
                        out += "\xC2\xA0";
                        break;
                    case 'L':
                        out += "\xE2\x80\xA8";
                        break;
                    case 'P':
                        out += "\xE2\x80\xA9";
                        break;
                    case 'x':
                    case 'u':
                    case 'U': {
                        const std::size_t width = marker == 'x' ? 2 : (marker == 'u' ? 4 : 8);
                        const std::size_t start = index + 1;
                        const std::size_t end   = start + width;
                        if (end > body.size()) {
                            throw Error(
                                ErrorKind::syntax, line, "双引号转义 \\" + std::string(1, marker) + " 缺十六进制位");
                        }
                        std::uint32_t code = 0;
                        for (std::size_t position = start; position < end; ++position) {
                            const char digit = body[position];
                            int        value = -1;
                            if (digit >= '0' && digit <= '9') {
                                value = digit - '0';
                            } else if (digit >= 'a' && digit <= 'f') {
                                value = 10 + digit - 'a';
                            } else if (digit >= 'A' && digit <= 'F') {
                                value = 10 + digit - 'A';
                            }
                            if (value < 0) {
                                throw Error(ErrorKind::syntax,
                                            line,
                                            "双引号转义 \\" + std::string(1, marker) + " 缺十六进制位");
                            }
                            code = code * 16 + static_cast<std::uint32_t>(value);
                        }
                        if (code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF)) {
                            throw Error(
                                ErrorKind::syntax, line, "双引号转义 \\" + std::string(1, marker) + " 码点非法");
                        }
                        out += encode_utf8(static_cast<char32_t>(code));
                        index = end;
                        continue;
                    }
                    default:
                        throw Error(ErrorKind::syntax, line, "双引号转义 \\" + std::string(1, marker) + " 不认识");
                }
                ++index;
            }
            return out;
        }

        Value coerce_text(std::string_view tag, const Value &raw, std::size_t line) {
            const std::string &text = std::get<std::string>(raw.data);
            if (tag == "!!str") {
                return text;
            }
            const Value resolved = resolve_plain(text, line);
            if (tag == "!!null") {
                if (std::holds_alternative<std::nullptr_t>(resolved.data)) {
                    return resolved;
                }
            } else if (tag == "!!bool") {
                if (std::holds_alternative<bool>(resolved.data)) {
                    return resolved;
                }
            } else if (tag == "!!int") {
                if (std::holds_alternative<std::int64_t>(resolved.data)) {
                    return resolved;
                }
            } else if (tag == "!!float") {
                if (std::holds_alternative<double>(resolved.data)) {
                    return resolved;
                }
                if (const auto *number = std::get_if<std::int64_t>(&resolved.data)) {
                    return static_cast<double>(*number);
                }
            }
            throw Error(ErrorKind::syntax, line, "标签 " + std::string(tag) + " 与标量 `" + text + "` 不匹配");
        }

        Value scalar_from_text(std::string_view text, std::size_t line, std::string_view tag = {}) {
            text              = trim_space(text);
            const bool quoted = text.starts_with('\'') || text.starts_with('"');
            Value      raw;
            if (text.starts_with('\'')) {
                raw = unquote_single(text, line);
            } else if (text.starts_with('"')) {
                raw = unquote_double(text, line);
            } else {
                raw = std::string(text);
            }
            if (tag.empty()) {
                return quoted ? raw : resolve_plain(text, line);
            }
            return coerce_text(tag, raw, line);
        }

        struct Properties {
            std::optional<std::string> anchor;
            std::optional<std::string> tag;
            std::string_view           rest;
        };

        Properties read_properties(std::string_view text, std::size_t line) {
            Properties  result;
            std::size_t pos  = 0;
            auto        skip = [&]() { pos = std::min(text.find_first_not_of(" \t", pos), text.size()); };
            skip();
            while (pos < text.size() && (text[pos] == '&' || text[pos] == '!')) {
                if (text[pos] == '&') {
                    const std::size_t start = pos;
                    const std::size_t end   = text.find_first_of(" \t[]{},:", start + 1);
                    pos                     = end == std::string_view::npos ? text.size() : end;
                    if (pos == start + 1) {
                        throw Error(ErrorKind::syntax, line, "锚点名不能为空");
                    }
                    if (result.anchor) {
                        throw Error(ErrorKind::syntax, line, "重复的锚点");
                    }
                    result.anchor = std::string(text.substr(start + 1, pos - start - 1));
                } else {
                    const std::size_t start = pos;
                    const std::size_t end   = text.find_first_of(" \t[]{},", start + 1);
                    pos                     = end == std::string_view::npos ? text.size() : end;
                    if (pos == start + 1) {
                        throw Error(ErrorKind::syntax, line, "标签不能为空");
                    }
                    if (result.tag) {
                        throw Error(ErrorKind::syntax, line, "重复的标签");
                    }
                    const std::string_view token = text.substr(start, pos - start);
                    if (std::find(core_tags.begin(), core_tags.end(), token) == core_tags.end()) {
                        throw Error(ErrorKind::unsupported, line, "标签 " + std::string(token) + " 未实现");
                    }
                    result.tag = std::string(token);
                }
                skip();
            }
            result.rest = text.substr(pos);
            return result;
        }

        std::string key_text(const Value &value) {
            return std::visit(
                [](const auto &data) -> std::string {
                    using Type = std::decay_t<decltype(data)>;
                    if constexpr (std::is_same_v<Type, std::nullptr_t>) {
                        return "null";
                    } else if constexpr (std::is_same_v<Type, bool>) {
                        return data ? "true" : "false";
                    } else if constexpr (std::is_same_v<Type, std::int64_t>) {
                        return std::to_string(data);
                    } else if constexpr (std::is_same_v<Type, double>) {
                        return format_float(data);
                    } else if constexpr (std::is_same_v<Type, Date>) {
                        return data.text();
                    } else if constexpr (std::is_same_v<Type, std::string>) {
                        return data;
                    } else if constexpr (std::is_same_v<Type, std::shared_ptr<Mapping>>) {
                        return "{}";
                    } else {
                        return "[]";
                    }
                },
                value.data);
        }

        struct FirstEntry {
            std::string raw_key;
            std::string rest;
            std::size_t index = 0;
            std::string trailing;
        };

        /// 把合并键的值拆成若干映射。
        std::vector<std::shared_ptr<Mapping>> merge_sources(const Value &node, std::size_t line) {
            if (const auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&node.data)) {
                return {*mapping};
            }
            if (const auto *sequence = std::get_if<std::shared_ptr<Sequence>>(&node.data)) {
                std::vector<std::shared_ptr<Mapping>> sources;
                for (const SequenceItem &item : (*sequence)->items) {
                    const auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&item.value.data);
                    if (mapping == nullptr) {
                        throw Error(ErrorKind::syntax, line, "合并键的值必须是映射或映射序列");
                    }
                    sources.push_back(*mapping);
                }
                return sources;
            }
            throw Error(ErrorKind::syntax, line, "合并键的值必须是映射或映射序列");
        }

        /// 把若干映射的条目并进目标映射, 先到的优先。
        void merge_into(Mapping                                      &mapping,
                        const std::vector<std::shared_ptr<Mapping>>  &sources,
                        const std::unordered_set<std::string>        &explicit_keys,
                        std::unordered_map<std::string, std::size_t> &merged) {
            for (const auto &source : sources) {
                for (const MappingEntry &item : source->entries) {
                    if (explicit_keys.contains(item.key) || merged.contains(item.key)) {
                        continue;
                    }
                    merged.emplace(item.key, mapping.entries.size());
                    mapping.entries.push_back(MappingEntry{item.key, item.value, {}, {}});
                }
            }
        }

        /// 放一个显式条目: 同名时覆盖已合并的值并保留位置。
        void place_entry(Mapping                                            &mapping,
                         MappingEntry                                        entry,
                         std::unordered_set<std::string>                    &explicit_keys,
                         const std::unordered_map<std::string, std::size_t> &merged,
                         std::size_t                                         line) {
            if (!explicit_keys.insert(entry.key).second) {
                throw Error(ErrorKind::syntax, line, "键重复: " + entry.key);
            }
            const auto position = merged.find(entry.key);
            if (position != merged.end()) {
                mapping.entries[position->second] = std::move(entry);
                return;
            }
            mapping.entries.push_back(std::move(entry));
        }

        struct FirstItem {
            std::string text;
            std::size_t index = 0;
            std::string trailing;
        };

        class Parser {
        public:
            explicit Parser(std::vector<std::string> lines) : lines_(std::move(lines)) {}

            Document parse() {
                const auto first = peek_content();
                if (!first) {
                    return Document{std::nullopt, take_pending(lines_.size()), {}};
                }
                const std::size_t        indent = leading_spaces(lines_[*first], *first + 1);
                auto                     head   = take_pending(*first);
                Value                    root   = parse_node(indent, *first);
                std::vector<std::string> tail;
                while (pos_ < lines_.size()) {
                    const std::string_view line = lines_[pos_];
                    if (is_blank(line)) {
                        tail.emplace_back();
                    } else if (is_comment(line)) {
                        tail.emplace_back(trim_right(trim_left(line)));
                    } else {
                        throw Error(ErrorKind::syntax, pos_ + 1, "文档内容之后还有多余的行");
                    }
                    ++pos_;
                }
                return Document{std::move(root), std::move(head), std::move(tail)};
            }

        private:
            std::optional<std::size_t> peek_content() const {
                for (std::size_t index = pos_; index < lines_.size(); ++index) {
                    if (!is_blank(lines_[index]) && !is_comment(lines_[index])) {
                        return index;
                    }
                }
                return std::nullopt;
            }

            std::vector<std::string> take_pending(std::size_t index) {
                std::vector<std::string> pending;
                while (pos_ < index) {
                    const std::string_view line = lines_[pos_];
                    pending.push_back(is_blank(line) ? std::string() : std::string(trim_right(trim_left(line))));
                    ++pos_;
                }
                return pending;
            }

            Value resolve_alias(std::string_view text, std::size_t line) const {
                const std::string_view trimmed = trim_space(text);
                if (trimmed.size() < 2) {
                    throw Error(ErrorKind::syntax, line, "别名之后还有内容");
                }
                const std::string_view name = trimmed.substr(1);
                if (name.find_first_of(" \t[]{}:,") != std::string_view::npos) {
                    throw Error(ErrorKind::syntax, line, "别名之后还有内容");
                }
                const auto found = anchors_.find(std::string(name));
                if (found == anchors_.end()) {
                    throw Error(ErrorKind::syntax, line, "未知别名: " + std::string(name));
                }
                return found->second;
            }

            Value finish(Value                             node,
                         const std::optional<std::string> &anchor,
                         const std::optional<std::string> &tag,
                         std::size_t                       line) {
                if (tag) {
                    if (*tag == "!!map") {
                        if (!std::holds_alternative<std::shared_ptr<Mapping>>(node.data)) {
                            throw Error(ErrorKind::syntax, line, "标签 " + *tag + " 与节点形状不符");
                        }
                    } else if (*tag == "!!seq") {
                        if (!std::holds_alternative<std::shared_ptr<Sequence>>(node.data)) {
                            throw Error(ErrorKind::syntax, line, "标签 " + *tag + " 与节点形状不符");
                        }
                    } else if (std::holds_alternative<std::shared_ptr<Mapping>>(node.data) ||
                               std::holds_alternative<std::shared_ptr<Sequence>>(node.data)) {
                        throw Error(ErrorKind::syntax, line, "标签 " + *tag + " 与节点形状不符");
                    }
                }
                if (anchor) {
                    anchors_[*anchor] = node;
                }
                return node;
            }

            Value parse_node(std::size_t indent, std::size_t index) {
                const std::string_view text    = trim_space(lines_[index]);
                const auto [content, trailing] = split_comment(text);
                if (content.substr(0, 1) == "%") {
                    throw Error(ErrorKind::unsupported, index + 1, "指令未实现");
                }
                if (is_explicit_key(content)) {
                    return parse_mapping(indent, std::nullopt);
                }
                if (is_sequence_line(content)) {
                    return parse_sequence(indent, std::nullopt);
                }
                if (content.substr(0, 1) == "[" || content.substr(0, 1) == "{") {
                    Value             node = parse_flow_at(content, index);
                    const std::string comment(trailing);
                    if (auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&node.data)) {
                        (*mapping)->trailing = comment;
                    }
                    if (auto *sequence = std::get_if<std::shared_ptr<Sequence>>(&node.data)) {
                        (*sequence)->trailing = comment;
                    }
                    return node;
                }
                if (content.substr(0, 1) == "|" || content.substr(0, 1) == ">") {
                    Value value    = parse_block_scalar(content, indent, index);
                    value.trailing = std::string(trailing);
                    return value;
                }
                if (split_key(content)) {
                    return parse_mapping(indent, std::nullopt);
                }
                const Properties  properties = read_properties(content, index + 1);
                const std::size_t line       = index + 1;
                if (properties.rest.empty()) {
                    pos_ = index + 1;
                    Value value;
                    if (const auto following = peek_content()) {
                        const std::size_t column = leading_spaces(lines_[*following], *following + 1);
                        if (column > indent) {
                            value = parse_node(column, *following);
                        }
                    }
                    value = finish(std::move(value), properties.anchor, properties.tag, line);
                    if (!trailing.empty()) {
                        if (auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&value.data)) {
                            (*mapping)->trailing = std::string(trailing);
                        } else if (auto *sequence = std::get_if<std::shared_ptr<Sequence>>(&value.data)) {
                            (*sequence)->trailing = std::string(trailing);
                        } else {
                            value.trailing = std::string(trailing);
                        }
                    }
                    return value;
                }
                if (properties.rest.starts_with('*')) {
                    if (properties.tag) {
                        throw Error(ErrorKind::syntax, line, "别名不能带标签");
                    }
                    pos_ = index + 1;
                    return finish(resolve_alias(properties.rest, line), properties.anchor, properties.tag, line);
                }
                if (properties.rest.substr(0, 1) == "[" || properties.rest.substr(0, 1) == "{") {
                    Value             node = parse_flow_at(properties.rest, index);
                    const std::string comment(trailing);
                    if (auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&node.data)) {
                        (*mapping)->trailing = comment;
                    }
                    if (auto *sequence = std::get_if<std::shared_ptr<Sequence>>(&node.data)) {
                        (*sequence)->trailing = comment;
                    }
                    return finish(std::move(node), properties.anchor, properties.tag, line);
                }
                if (properties.rest.substr(0, 1) == "|" || properties.rest.substr(0, 1) == ">") {
                    Value value = parse_block_scalar(properties.rest, indent, index, properties.tag.value_or(""));
                    return finish(std::move(value), properties.anchor, properties.tag, line);
                }
                if (is_sequence_line(properties.rest)) {
                    throw Error(ErrorKind::unsupported, line, "锚点 / 标签后的块集合请换行");
                }
                Value value    = parse_plain(properties.rest, indent, index, properties.tag.value_or(""));
                value.trailing = std::string(trailing);
                return finish(std::move(value), properties.anchor, properties.tag, line);
            }

            void reject_continuation(std::size_t indent, std::size_t line) const {
                const auto following = peek_content();
                if (!following) {
                    return;
                }
                if (leading_spaces(lines_[*following], *following + 1) > indent) {
                    throw Error(ErrorKind::syntax, line, "值之后出现更深缩进的行");
                }
            }

            Value parse_mapping(std::size_t indent, const std::optional<FirstEntry> &first) {
                auto                                         mapping = std::make_shared<Mapping>();
                std::unordered_set<std::string>              explicit_keys;
                std::unordered_map<std::string, std::size_t> merged;
                if (first) {
                    add_entry(*mapping,
                              first->raw_key,
                              first->rest,
                              indent,
                              first->index,
                              first->trailing,
                              {},
                              explicit_keys,
                              merged);
                }
                while (const auto index = peek_content()) {
                    const std::string_view line   = lines_[*index];
                    const std::size_t      column = leading_spaces(line, *index + 1);
                    if (column < indent) {
                        break;
                    }
                    if (column > indent) {
                        throw Error(ErrorKind::syntax, *index + 1, "缩进不一致");
                    }
                    const std::string_view text = trim_space(line);
                    if (is_sequence_line(text)) {
                        throw Error(ErrorKind::syntax, *index + 1, "此处应为映射键, 却读到序列项");
                    }
                    const auto [content, inline_comment] = split_comment(text);
                    if (is_explicit_key(content)) {
                        add_explicit(*mapping,
                                     content,
                                     indent,
                                     *index,
                                     std::string(inline_comment),
                                     take_pending(*index),
                                     explicit_keys,
                                     merged);
                        continue;
                    }
                    const auto key_split = split_key(content);
                    if (!key_split) {
                        throw Error(ErrorKind::syntax, *index + 1, "此处应为映射键");
                    }
                    add_entry(*mapping,
                              std::string(key_split->key),
                              std::string(key_split->rest),
                              indent,
                              *index,
                              std::string(inline_comment),
                              take_pending(*index),
                              explicit_keys,
                              merged);
                }
                return Value(mapping);
            }

            void add_explicit(Mapping                                      &mapping,
                              std::string_view                              content,
                              std::size_t                                   indent,
                              std::size_t                                   index,
                              const std::string                            &trailing,
                              std::vector<std::string>                      head,
                              std::unordered_set<std::string>              &explicit_keys,
                              std::unordered_map<std::string, std::size_t> &merged) {
                const std::string_view rest = trim_space(content.substr(1));
                if (rest.empty() || rest.starts_with('[') || rest.starts_with('{')) {
                    throw Error(ErrorKind::unsupported, index + 1, "非标量键未实现");
                }
                if (split_key(rest)) {
                    throw Error(ErrorKind::unsupported, index + 1, "复杂键的值请另起一行");
                }
                const std::string key = parse_key(rest, index + 1);
                pos_                  = index + 1;
                auto [value, comment] = parse_explicit_value(indent);
                MappingEntry entry{key, std::move(value), std::move(head), trailing.empty() ? comment : trailing};
                place_entry(mapping, std::move(entry), explicit_keys, merged, index + 1);
            }

            std::pair<Value, std::string> parse_explicit_value(std::size_t indent) {
                const auto next = peek_content();
                if (!next) {
                    return {Value{}, {}};
                }
                const std::string_view line = lines_[*next];
                if (leading_spaces(line, *next + 1) != indent) {
                    return {Value{}, {}};
                }
                const auto [content, inline_comment] = split_comment(trim_space(line));
                if (!is_value_indicator(content)) {
                    return {Value{}, {}};
                }
                pos_        = *next + 1;
                Value value = parse_value(trim_space(content.substr(1)), indent, *next);
                return {std::move(value), std::string(inline_comment)};
            }

            void add_entry(Mapping                                      &mapping,
                           const std::string                            &raw_key,
                           const std::string                            &rest,
                           std::size_t                                   indent,
                           std::size_t                                   index,
                           const std::string                            &trailing,
                           std::vector<std::string>                      head,
                           std::unordered_set<std::string>              &explicit_keys,
                           std::unordered_map<std::string, std::size_t> &merged) {
                if (raw_key == "<<") {
                    pos_        = index + 1;
                    Value value = parse_value(rest, indent, index);
                    merge_into(mapping, merge_sources(value, index + 1), explicit_keys, merged);
                    return;
                }
                MappingEntry entry = parse_entry(raw_key, rest, indent, index, trailing);
                entry.head         = std::move(head);
                place_entry(mapping, std::move(entry), explicit_keys, merged, index + 1);
            }

            MappingEntry parse_entry(const std::string &raw_key,
                                     const std::string &rest,
                                     std::size_t        indent,
                                     std::size_t        index,
                                     const std::string &trailing) {
                const std::string key = parse_key(raw_key, index + 1);
                pos_                  = index + 1;
                Value value           = parse_value(rest, indent, index);
                return MappingEntry{key, std::move(value), {}, trailing};
            }

            std::string parse_key(std::string_view text, std::size_t line) {
                if (text.empty()) {
                    throw Error(ErrorKind::syntax, line, "键不能为空");
                }
                if (text.front() == '\'') {
                    return unquote_single(text, line);
                }
                if (text.front() == '"') {
                    return unquote_double(text, line);
                }
                if (text.starts_with('*')) {
                    const Value       node = resolve_alias(text, line);
                    const std::string key  = key_text(node);
                    if (std::holds_alternative<std::shared_ptr<Mapping>>(node.data) ||
                        std::holds_alternative<std::shared_ptr<Sequence>>(node.data)) {
                        throw Error(ErrorKind::unsupported, line, "非标量键未实现");
                    }
                    return key;
                }
                const Properties properties = read_properties(text, line);
                if (properties.rest.empty()) {
                    throw Error(ErrorKind::syntax, line, "键不能为空");
                }
                if (properties.rest.substr(0, 1) == "[" || properties.rest.substr(0, 1) == "{") {
                    throw Error(ErrorKind::unsupported, line, "非标量键未实现");
                }
                if (!properties.anchor && !properties.tag) {
                    return std::string(properties.rest);
                }
                Value value = scalar_from_text(properties.rest, line, properties.tag.value_or(""));
                if (properties.anchor) {
                    anchors_[*properties.anchor] = value;
                }
                return key_text(value);
            }

            Value parse_value(std::string_view rest, std::size_t indent, std::size_t index) {
                const std::size_t line       = index + 1;
                const Properties  properties = read_properties(rest, line);
                if (properties.rest.empty()) {
                    if (const auto following = peek_content()) {
                        const std::size_t column = leading_spaces(lines_[*following], *following + 1);
                        if (column > indent) {
                            return finish(parse_node(column, *following), properties.anchor, properties.tag, line);
                        }
                        if (column == indent && is_sequence_line(trim_space(lines_[*following]))) {
                            return finish(
                                parse_sequence(indent, std::nullopt), properties.anchor, properties.tag, line);
                        }
                    }
                    return finish(Value(nullptr), properties.anchor, properties.tag, line);
                }
                if (properties.rest.starts_with('*')) {
                    if (properties.tag) {
                        throw Error(ErrorKind::syntax, line, "别名不能带标签");
                    }
                    return finish(resolve_alias(properties.rest, line), properties.anchor, properties.tag, line);
                }
                if (properties.rest.substr(0, 1) == "|" || properties.rest.substr(0, 1) == ">") {
                    return finish(parse_block_scalar(properties.rest, indent, index, properties.tag.value_or("")),
                                  properties.anchor,
                                  properties.tag,
                                  line);
                }
                if (properties.rest.substr(0, 1) == "[" || properties.rest.substr(0, 1) == "{") {
                    Value node = parse_flow_at(properties.rest, index);
                    reject_continuation(indent, line);
                    return finish(std::move(node), properties.anchor, properties.tag, line);
                }
                if ((properties.anchor || properties.tag) &&
                    (is_sequence_line(properties.rest) || split_key(properties.rest))) {
                    throw Error(ErrorKind::unsupported, line, "锚点 / 标签后的块集合请换行");
                }
                return finish(parse_plain(properties.rest, indent, index, properties.tag.value_or("")),
                              properties.anchor,
                              properties.tag,
                              line);
            }

            Value parse_plain(std::string_view text, std::size_t parent, std::size_t index, std::string_view tag = {}) {
                if (text.starts_with('\'') || text.starts_with('"')) {
                    pos_ = index + 1;
                    return scalar_from_text(text, index + 1, tag);
                }
                std::vector<std::string> pieces{std::string(text)};
                std::size_t              cursor = index + 1;
                while (cursor < lines_.size()) {
                    const std::string_view line = lines_[cursor];
                    if (is_comment(line)) {
                        break;
                    }
                    if (is_blank(line)) {
                        std::size_t look = cursor;
                        while (look < lines_.size() && is_blank(lines_[look])) {
                            ++look;
                        }
                        if (look >= lines_.size() || is_comment(lines_[look])) {
                            break;
                        }
                        if (leading_spaces(lines_[look], look + 1) <= parent) {
                            break;
                        }
                        for (std::size_t filled = cursor; filled < look; ++filled) {
                            pieces.emplace_back();
                        }
                        cursor = look;
                        continue;
                    }
                    if (leading_spaces(line, cursor + 1) <= parent) {
                        break;
                    }
                    const auto [content, ignored] = split_comment(trim_space(line));
                    (void)ignored;
                    if (split_key(content)) {
                        throw Error(ErrorKind::syntax, cursor + 1, "标量续行不能含 `: `");
                    }
                    if (is_sequence_line(content)) {
                        throw Error(ErrorKind::syntax, cursor + 1, "标量续行不能以 `- ` 开头");
                    }
                    pieces.push_back(std::string(trim_space(content)));
                    ++cursor;
                }
                if (pieces.size() == 1) {
                    pos_ = index + 1;
                    return scalar_from_text(text, index + 1, tag);
                }
                pos_                     = cursor;
                const std::string folded = fold(pieces);
                if (!tag.empty()) {
                    return coerce_text(tag, Value(folded), index + 1);
                }
                return folded;
            }

            Value parse_sequence(std::size_t indent, const std::optional<FirstItem> &first) {
                auto sequence = std::make_shared<Sequence>();
                if (first) {
                    sequence->items.push_back(parse_item(first->text, indent, first->index, first->trailing, 0));
                }
                while (const auto index = peek_content()) {
                    const std::string_view line   = lines_[*index];
                    const std::size_t      column = leading_spaces(line, *index + 1);
                    if (column < indent) {
                        break;
                    }
                    if (column > indent) {
                        throw Error(ErrorKind::syntax, *index + 1, "缩进不一致");
                    }
                    const std::string_view text = trim_space(line);
                    if (!is_sequence_line(text)) {
                        break;
                    }
                    auto                   head  = take_pending(*index);
                    const std::string_view body  = text.substr(1);
                    const std::size_t      child = indent + 1 + body.size() - trim_left(body).size();
                    SequenceItem           item  = parse_item(std::string(trim_left(body)), indent, *index, {}, child);
                    item.head                    = std::move(head);
                    sequence->items.push_back(std::move(item));
                }
                return Value(sequence);
            }

            SequenceItem parse_item(const std::string &text,
                                    std::size_t        indent,
                                    std::size_t        index,
                                    const std::string &trailing,
                                    std::size_t        child) {
                if (child == 0) {
                    child = indent + 2;
                }
                const auto [content, inline_comment] = split_comment(text);
                const std::string comment            = trailing.empty() ? std::string(inline_comment) : trailing;
                const std::size_t line               = index + 1;
                const Properties  properties         = read_properties(content, line);
                if (properties.rest.empty()) {
                    pos_ = index + 1;
                    Value value;
                    if (const auto following = peek_content()) {
                        const std::size_t column = leading_spaces(lines_[*following], *following + 1);
                        if (column > indent) {
                            value = parse_node(column, *following);
                        }
                    }
                    return SequenceItem{finish(std::move(value), properties.anchor, properties.tag, line), {}, comment};
                }
                if (properties.rest.starts_with('*')) {
                    if (properties.tag) {
                        throw Error(ErrorKind::syntax, line, "别名不能带标签");
                    }
                    pos_ = index + 1;
                    return SequenceItem{
                        finish(resolve_alias(properties.rest, line), properties.anchor, properties.tag, line),
                        {},
                        comment};
                }
                if (is_explicit_key(properties.rest)) {
                    throw Error(ErrorKind::unsupported, line, "序列项里的复杂键请换行");
                }
                if (is_sequence_line(properties.rest)) {
                    pos_ = index;
                    FirstItem first{std::string(trim_left(properties.rest.substr(1))), index, comment};
                    return SequenceItem{
                        finish(parse_sequence(child, first), properties.anchor, properties.tag, line), {}, {}};
                }
                if (const auto key_split = split_key(properties.rest)) {
                    pos_ = index;
                    FirstEntry first{std::string(key_split->key), std::string(key_split->rest), index, comment};
                    return SequenceItem{
                        finish(parse_mapping(child, first), properties.anchor, properties.tag, line), {}, {}};
                }
                if (properties.rest.substr(0, 1) == "|" || properties.rest.substr(0, 1) == ">") {
                    return SequenceItem{
                        finish(parse_block_scalar(properties.rest, indent, index, properties.tag.value_or("")),
                               properties.anchor,
                               properties.tag,
                               line),
                        {},
                        comment};
                }
                if (properties.rest.substr(0, 1) == "[" || properties.rest.substr(0, 1) == "{") {
                    Value node = parse_flow_at(properties.rest, index);
                    reject_continuation(indent, line);
                    return SequenceItem{finish(std::move(node), properties.anchor, properties.tag, line), {}, comment};
                }
                return SequenceItem{finish(parse_plain(properties.rest, indent, index, properties.tag.value_or("")),
                                           properties.anchor,
                                           properties.tag,
                                           line),
                                    {},
                                    comment};
            }

            Value parse_flow_at(std::string_view text, std::size_t index) {
                std::string chunk(text);
                std::size_t cursor = index;
                while (!flow_balanced(chunk)) {
                    ++cursor;
                    if (cursor >= lines_.size()) {
                        throw Error(ErrorKind::syntax, index + 1, "流式集合未闭合");
                    }
                    const auto [part, ignored] = split_comment(trim_space(lines_[cursor]));
                    (void)ignored;
                    chunk.push_back(' ');
                    chunk += part;
                }
                FlowParser parser(chunk, index + 1, anchors_);
                Value      node = parser.parse();
                if (parser.position() != chunk.size()) {
                    throw Error(ErrorKind::syntax, index + 1, "流式集合之后还有多余内容");
                }
                pos_ = cursor + 1;
                return node;
            }

            Value parse_block_scalar(std::string_view header,
                                     std::size_t      parent,
                                     std::size_t      index,
                                     std::string_view tag = {}) {
                if (!tag.empty() && tag != "!!str") {
                    throw Error(ErrorKind::syntax, index + 1, "标签 " + std::string(tag) + " 不能用于块标量");
                }
                const char             style           = header.front();
                const std::string_view suffix          = trim_space(header.substr(1));
                char                   chomp           = '\0';
                std::size_t            explicit_indent = 0;
                for (const char character : suffix) {
                    if (character == '+' || character == '-') {
                        if (chomp != '\0') {
                            throw Error(ErrorKind::syntax, index + 1, "块标量只能有一个截断指示符");
                        }
                        chomp = character;
                    } else if (character >= '1' && character <= '9') {
                        explicit_indent = static_cast<std::size_t>(character - '0');
                    } else {
                        throw Error(ErrorKind::syntax, index + 1, "块标量指示符 `" + std::string(suffix) + "` 不合法");
                    }
                }
                std::size_t                   cursor = index + 1;
                std::vector<std::string_view> collected;
                while (cursor < lines_.size()) {
                    const std::string_view line = lines_[cursor];
                    if (is_blank(line)) {
                        collected.emplace_back();
                        ++cursor;
                        continue;
                    }
                    const std::size_t column = line.size() - trim_left(line).size();
                    if (column <= parent) {
                        break;
                    }
                    collected.push_back(line);
                    ++cursor;
                }
                if (chomp != '+') {
                    std::size_t trimmed = 0;
                    while (!collected.empty() && collected.back().empty()) {
                        collected.pop_back();
                        ++trimmed;
                    }
                    cursor -= trimmed;
                }
                const bool has_content = std::any_of(collected.begin(), collected.end(), [](std::string_view line) {
                    return !trim_space(line).empty();
                });
                if (!has_content) {
                    pos_ = index + 1;
                    return std::string();
                }
                std::size_t content_indent = explicit_indent > 0 ? parent + explicit_indent : std::size_t(-1);
                if (explicit_indent == 0) {
                    for (const std::string_view line : collected) {
                        if (trim_space(line).empty()) {
                            continue;
                        }
                        content_indent = std::min(content_indent, line.size() - trim_left(line).size());
                    }
                }
                std::vector<std::string> body;
                body.reserve(collected.size());
                for (const std::string_view line : collected) {
                    if (line.empty()) {
                        body.emplace_back();
                    } else {
                        body.emplace_back(line.substr(std::min(content_indent, line.size())));
                    }
                }
                std::string text;
                if (style == '>') {
                    text = fold(body);
                } else {
                    for (std::size_t position = 0; position < body.size(); ++position) {
                        if (position > 0) {
                            text.push_back('\n');
                        }
                        text += body[position];
                    }
                }
                pos_ = cursor;
                return chomp_value(text, chomp);
            }

            std::vector<std::string>               lines_;
            std::size_t                            pos_ = 0;
            std::unordered_map<std::string, Value> anchors_;

            class FlowParser {
            public:
                FlowParser(std::string_view text, std::size_t line, std::unordered_map<std::string, Value> &anchors)
                    : text_(text), line_(line), anchors_(anchors) {}

                [[nodiscard]] std::size_t position() const { return pos_; }

                Value parse() { return value(false); }

            private:
                void skip() { pos_ = std::min(text_.find_first_not_of(" \t", pos_), text_.size()); }

                Properties read_properties_flow() {
                    skip();
                    const std::string_view rest       = text_.substr(pos_);
                    Properties             properties = read_properties(rest, line_);
                    pos_ += rest.size() - properties.rest.size();
                    return properties;
                }

                Value
                finish(Value node, const std::optional<std::string> &anchor, const std::optional<std::string> &tag) {
                    if (tag) {
                        if (*tag == "!!map") {
                            if (!std::holds_alternative<std::shared_ptr<Mapping>>(node.data)) {
                                throw Error(ErrorKind::syntax, line_, "标签 " + *tag + " 与节点形状不符");
                            }
                        } else if (*tag == "!!seq") {
                            if (!std::holds_alternative<std::shared_ptr<Sequence>>(node.data)) {
                                throw Error(ErrorKind::syntax, line_, "标签 " + *tag + " 与节点形状不符");
                            }
                        } else {
                            throw Error(ErrorKind::syntax, line_, "标签 " + *tag + " 与节点形状不符");
                        }
                    }
                    if (anchor) {
                        anchors_[*anchor] = node;
                    }
                    return node;
                }

                Value value(bool key) {
                    skip();
                    const Properties properties = read_properties_flow();
                    skip();
                    const char character = text_.at(pos_);
                    if ((character == ',' || character == ']' || character == '}' || (key && character == ':')) &&
                        (properties.anchor || properties.tag)) {
                        Value node(nullptr);
                        if (properties.anchor) {
                            anchors_[*properties.anchor] = node;
                        }
                        return node;
                    }
                    if (character == '*') {
                        const std::size_t start     = pos_;
                        const std::size_t end       = text_.find_first_of(" ,]}:\t", start + 1);
                        pos_                        = std::min(end, text_.size());
                        const std::string_view name = text_.substr(start + 1, pos_ - start - 1);
                        if (name.empty()) {
                            throw Error(ErrorKind::syntax, line_, "别名之后还有内容");
                        }
                        if (properties.tag) {
                            throw Error(ErrorKind::syntax, line_, "别名不能带标签");
                        }
                        const auto found = anchors_.find(std::string(name));
                        if (found == anchors_.end()) {
                            throw Error(ErrorKind::syntax, line_, "未知别名: " + std::string(name));
                        }
                        Value node = found->second;
                        if (properties.anchor) {
                            anchors_[*properties.anchor] = node;
                        }
                        return node;
                    }
                    if (character == '[') {
                        return finish(sequence(), properties.anchor, properties.tag);
                    }
                    if (character == '{') {
                        return finish(mapping(), properties.anchor, properties.tag);
                    }
                    if (character == '\'' || character == '"') {
                        const std::size_t start = pos_;
                        ++pos_;
                        while (pos_ < text_.size()) {
                            const char current = text_[pos_];
                            if (character == '\'' && current == '\'') {
                                if (text_.at(pos_ + 1) == '\'') {
                                    pos_ += 2;
                                    continue;
                                }
                                ++pos_;
                                break;
                            }
                            if (character == '"' && current == '\\') {
                                pos_ += 2;
                                continue;
                            }
                            if (character == '"' && current == '"') {
                                ++pos_;
                                break;
                            }
                            ++pos_;
                        }
                        Value node = scalar_from_text(
                            text_.substr(start, pos_ - start), line_, properties.tag.value_or(""));
                        if (properties.anchor) {
                            anchors_[*properties.anchor] = node;
                        }
                        return node;
                    }
                    const std::size_t start    = pos_;
                    const std::size_t stop     = text_.find_first_of(",]}", pos_);
                    const std::size_t colon    = key ? text_.find(':', pos_) : std::string_view::npos;
                    pos_                       = std::min({stop, colon, text_.size()});
                    const std::string_view raw = trim_space(text_.substr(start, pos_ - start));
                    if (raw.empty()) {
                        throw Error(ErrorKind::syntax, line_, "流式集合里的标量为空");
                    }
                    Value node = scalar_from_text(raw, line_, properties.tag.value_or(""));
                    if (properties.anchor) {
                        anchors_[*properties.anchor] = node;
                    }
                    return node;
                }

                Value sequence() {
                    ++pos_;
                    auto sequence = std::make_shared<Sequence>();
                    while (true) {
                        skip();
                        const char character = text_.at(pos_);
                        if (character == ']') {
                            ++pos_;
                            return Value(sequence);
                        }
                        sequence->items.push_back(SequenceItem{value(false), {}, {}});
                        skip();
                        if (text_.at(pos_) == ',') {
                            ++pos_;
                            skip();
                            if (text_.at(pos_) == ']') {
                                ++pos_;
                                return Value(sequence);
                            }
                        } else if (text_.at(pos_) == ']') {
                            ++pos_;
                            return Value(sequence);
                        } else {
                            throw Error(ErrorKind::syntax, line_, "流式序列缺 `,` 或 `]`");
                        }
                    }
                }

                Value mapping() {
                    ++pos_;
                    auto                                         mapping = std::make_shared<Mapping>();
                    std::unordered_set<std::string>              explicit_keys;
                    std::unordered_map<std::string, std::size_t> merged;
                    while (true) {
                        skip();
                        const char character = text_.at(pos_);
                        if (character == '}') {
                            ++pos_;
                            return Value(mapping);
                        }
                        const bool quoted   = character == '\'' || character == '"';
                        Value      key_node = value(true);
                        if (std::holds_alternative<std::shared_ptr<Mapping>>(key_node.data) ||
                            std::holds_alternative<std::shared_ptr<Sequence>>(key_node.data)) {
                            throw Error(ErrorKind::unsupported, line_, "非标量键未实现");
                        }
                        const std::string key = key_text(key_node);
                        if (!quoted && is_explicit_key(key)) {
                            throw Error(ErrorKind::unsupported, line_, "流式复杂键未实现");
                        }
                        skip();
                        if (text_.at(pos_) != ':') {
                            throw Error(ErrorKind::syntax, line_, "流式映射缺 `:`");
                        }
                        ++pos_;
                        Value item = value(false);
                        if (key == "<<" && !quoted) {
                            merge_into(*mapping, merge_sources(item, line_), explicit_keys, merged);
                        } else {
                            place_entry(
                                *mapping, MappingEntry{key, std::move(item), {}, {}}, explicit_keys, merged, line_);
                        }
                        skip();
                        if (text_.at(pos_) == ',') {
                            ++pos_;
                            skip();
                            if (text_.at(pos_) == '}') {
                                ++pos_;
                                return Value(mapping);
                            }
                        } else if (text_.at(pos_) == '}') {
                            ++pos_;
                            return Value(mapping);
                        } else {
                            throw Error(ErrorKind::syntax, line_, "流式映射缺 `,` 或 `}`");
                        }
                    }
                }

                std::string_view                        text_;
                std::size_t                             line_;
                std::size_t                             pos_ = 0;
                std::unordered_map<std::string, Value> &anchors_;
            };
        };

        std::string chomp_value(const std::string &text, char chomp) {
            std::string body = text;
            while (body.back() == '\n') {
                body.pop_back();
            }
            if (chomp == '-') {
                return body;
            }
            if (chomp == '+') {
                return text + "\n";
            }
            return body + "\n";
        }

        std::string fold(const std::vector<std::string> &lines) {
            std::string out;
            std::string previous;
            for (const std::string &line : lines) {
                if (line.empty()) {
                    out.push_back('\n');
                } else if (previous.empty()) {
                    out += line;
                } else {
                    out.push_back(' ');
                    out += line;
                }
                previous = line;
            }
            return out;
        }

        std::string format_float(double value) {
            if (std::isnan(value)) {
                return ".nan";
            }
            if (std::isinf(value)) {
                return value < 0 ? "-.inf" : ".inf";
            }
            char        buffer[64];
            const auto  result = std::to_chars(buffer, buffer + sizeof(buffer), value, std::chars_format::scientific);
            std::string text(buffer, result.ptr);
            // scientific 一定带指数部分与符号, 直接按 `e` 切分; from_chars 不接受 `+` 号。
            const std::size_t exponent_at = text.rfind('e');
            const char       *first       = text.data() + exponent_at + 1;
            const char       *last        = text.data() + text.size();
            const bool        below_zero  = *first == '-';
            ++first;
            int exponent = 0;
            std::from_chars(first, last, exponent);
            if (below_zero) {
                exponent = -exponent;
            }
            if (exponent < -4 || exponent >= 16) {
                return text;
            }
            std::string mantissa = text.substr(0, exponent_at);
            std::string sign;
            if (mantissa.front() == '-') {
                sign = "-";
                mantissa.erase(mantissa.begin());
            }
            const std::size_t dot = mantissa.find('.');
            if (dot != std::string::npos) {
                mantissa.erase(dot, 1);
            }
            const long  decimal = static_cast<long>(exponent) + 1;
            std::string fixed;
            if (decimal <= 0) {
                fixed = "0." + std::string(static_cast<std::size_t>(-decimal), '0') + mantissa;
            } else if (decimal >= static_cast<long>(mantissa.size())) {
                fixed = mantissa +
                        std::string(static_cast<std::size_t>(decimal - static_cast<long>(mantissa.size())), '0');
            } else {
                fixed = mantissa.substr(0, static_cast<std::size_t>(decimal)) + "." +
                        mantissa.substr(static_cast<std::size_t>(decimal));
            }
            if (fixed.find('.') == std::string::npos) {
                fixed += ".0";
            }
            return sign + fixed;
        }

        bool plain_safe(const std::string &text, bool key) {
            if (text.empty() || trim_space(text) != text) {
                return false;
            }
            for (const unsigned char character : text) {
                if (character < 0x20 || character == 0x7F) {
                    return false;
                }
            }
            try {
                const Value resolved = resolve_plain(text, 0);
                if (!std::holds_alternative<std::string>(resolved.data)) {
                    return false;
                }
            } catch (const Error &) {
                return false;
            }
            if (inline_start.find(text.front()) != std::string_view::npos) {
                return false;
            }
            if (trailing_quotes.find(text.back()) != std::string_view::npos) {
                return false;
            }
            if (text.find(": ") != std::string::npos || text.find(" #") != std::string::npos) {
                return false;
            }
            return !(key && text.find(':') != std::string::npos);
        }

        std::string format_string(const std::string &text, bool key) {
            if (plain_safe(text, key)) {
                return text;
            }
            std::string out = "\"";
            for (const unsigned char character : text) {
                switch (character) {
                    case '\\':
                        out += "\\\\";
                        break;
                    case '"':
                        out += "\\\"";
                        break;
                    case 0x00:
                        out += "\\0";
                        break;
                    case 0x07:
                        out += "\\a";
                        break;
                    case 0x08:
                        out += "\\b";
                        break;
                    case '\t':
                        out += "\\t";
                        break;
                    case '\n':
                        out += "\\n";
                        break;
                    case 0x0b:
                        out += "\\v";
                        break;
                    case 0x0c:
                        out += "\\f";
                        break;
                    case '\r':
                        out += "\\r";
                        break;
                    case 0x1b:
                        out += "\\e";
                        break;
                    default:
                        if (character < 0x20) {
                            char escaped[7];
                            std::snprintf(escaped, sizeof(escaped), "\\u%04x", character);
                            out += escaped;
                        } else {
                            out.push_back(static_cast<char>(character));
                        }
                }
            }
            out.push_back('"');
            return out;
        }

        std::string inline_scalar(const Value &value) {
            return std::visit(
                [](const auto &data) -> std::string {
                    using Type = std::decay_t<decltype(data)>;
                    if constexpr (std::is_same_v<Type, std::nullptr_t>) {
                        return "null";
                    } else if constexpr (std::is_same_v<Type, bool>) {
                        return data ? "true" : "false";
                    } else if constexpr (std::is_same_v<Type, std::int64_t>) {
                        return std::to_string(data);
                    } else if constexpr (std::is_same_v<Type, double>) {
                        return format_float(data);
                    } else if constexpr (std::is_same_v<Type, Date>) {
                        return data.text();
                    } else if constexpr (std::is_same_v<Type, std::string>) {
                        return format_string(data, false);
                    } else if constexpr (std::is_same_v<Type, std::shared_ptr<Mapping>>) {
                        return "{}";
                    } else {
                        return "[]";
                    }
                },
                value.data);
        }

        const std::string *block_scalar_text(const Value &value) {
            const auto *text = std::get_if<std::string>(&value.data);
            if (!text || text->find('\n') == std::string::npos ||
                (text->size() >= 2 && text->compare(text->size() - 2, 2, "\n\n") == 0)) {
                return nullptr;
            }
            if (text->find_first_not_of("\n") == std::string::npos) {
                return nullptr;
            }
            for (const unsigned char character : *text) {
                if (character != '\n' && character != '\t' && character < ' ') {
                    return nullptr;
                }
            }
            return text;
        }

        std::string trailing_text(const std::string &comment) {
            return comment.empty() ? std::string() : "  " + comment;
        }

        void
        emit_comments(const std::vector<std::string> &comments, std::size_t indent, std::vector<std::string> &lines) {
            const std::string prefix(indent, ' ');
            for (const std::string &comment : comments) {
                lines.push_back(comment.empty() ? std::string() : prefix + comment);
            }
        }

        void emit_block_scalar(const std::string        &value,
                               const std::string        &prefix,
                               const std::string        &suffix,
                               std::vector<std::string> &lines,
                               std::size_t               content_indent) {
            std::string body = value;
            while (body.back() == '\n') {
                body.pop_back();
            }
            const bool clip = value.size() - body.size() == 1;
            lines.push_back(prefix + (clip ? "|" : "|-") + suffix);
            const std::string content_prefix(content_indent, ' ');
            std::size_t       start = 0;
            while (true) {
                const std::size_t      end  = body.find('\n', start);
                const std::string_view part = end == std::string::npos
                                                  ? std::string_view(body).substr(start)
                                                  : std::string_view(body).substr(start, end - start);
                lines.push_back(part.empty() ? std::string() : content_prefix + std::string(part));
                if (end == std::string::npos) {
                    break;
                }
                start = end + 1;
            }
        }

        void emit_sequence(const Sequence           &sequence,
                           std::size_t               indent,
                           std::vector<std::string> &lines,
                           std::string_view          first_trailing);

        void emit_mapping(const Mapping            &mapping,
                          std::size_t               indent,
                          std::vector<std::string> &lines,
                          std::string_view          first_prefix,
                          std::size_t               head_indent,
                          std::string_view          first_trailing) {
            const std::string indent_text(indent, ' ');
            for (std::size_t position = 0; position < mapping.entries.size(); ++position) {
                const MappingEntry &entry   = mapping.entries[position];
                const bool          compact = position == 0 && !first_prefix.empty();
                const std::string   base    = compact ? std::string(first_prefix) : indent_text;
                emit_comments(entry.head, compact ? head_indent : indent, lines);
                const std::string key     = format_string(entry.key, true);
                const std::string comment = !entry.trailing.empty()
                                                ? entry.trailing
                                                : (position == 0 ? std::string(first_trailing) : std::string());
                const std::string suffix  = trailing_text(comment);
                if (const auto *scalar = std::get_if<std::string>(&entry.value.data);
                    scalar && block_scalar_text(entry.value)) {
                    emit_block_scalar(*scalar, base + key + ": ", suffix, lines, indent + 2);
                } else if (const auto *mapping_value = std::get_if<std::shared_ptr<Mapping>>(&entry.value.data)) {
                    if ((*mapping_value)->entries.empty()) {
                        lines.push_back(base + key + ": " + inline_scalar(entry.value) + suffix);
                    } else {
                        lines.push_back(base + key + ":" + suffix);
                        emit_mapping(**mapping_value, indent + 2, lines, {}, 0, {});
                    }
                } else if (const auto *sequence_value = std::get_if<std::shared_ptr<Sequence>>(&entry.value.data)) {
                    if ((*sequence_value)->items.empty()) {
                        lines.push_back(base + key + ": " + inline_scalar(entry.value) + suffix);
                    } else {
                        lines.push_back(base + key + ":" + suffix);
                        emit_sequence(**sequence_value, indent + 2, lines, {});
                    }
                } else {
                    lines.push_back(base + key + ": " + inline_scalar(entry.value) + suffix);
                }
            }
        }

        void emit_sequence(const Sequence           &sequence,
                           std::size_t               indent,
                           std::vector<std::string> &lines,
                           std::string_view          first_trailing) {
            const std::string prefix(indent, ' ');
            for (std::size_t position = 0; position < sequence.items.size(); ++position) {
                const SequenceItem &item = sequence.items[position];
                emit_comments(item.head, indent, lines);
                const std::string comment = !item.trailing.empty()
                                                ? item.trailing
                                                : (position == 0 ? std::string(first_trailing) : std::string());
                const std::string suffix  = trailing_text(comment);
                if (const auto *mapping_value = std::get_if<std::shared_ptr<Mapping>>(&item.value.data)) {
                    if (!(*mapping_value)->entries.empty() && comment.empty()) {
                        emit_mapping(**mapping_value, indent + 2, lines, prefix + "- ", indent, {});
                        continue;
                    }
                    lines.push_back(prefix + "-" + suffix);
                    if ((*mapping_value)->entries.empty()) {
                        lines.push_back(std::string(indent + 2, ' ') + "{}");
                    } else {
                        emit_mapping(**mapping_value, indent + 2, lines, {}, 0, {});
                    }
                } else if (const auto *sequence_value = std::get_if<std::shared_ptr<Sequence>>(&item.value.data)) {
                    if ((*sequence_value)->items.empty()) {
                        lines.push_back(prefix + "- []" + suffix);
                    } else {
                        lines.push_back(prefix + "-" + suffix);
                        emit_sequence(**sequence_value, indent + 2, lines, {});
                    }
                } else if (const auto *scalar = std::get_if<std::string>(&item.value.data);
                           scalar && block_scalar_text(item.value)) {
                    emit_block_scalar(*scalar, prefix + "- ", suffix, lines, indent + 2);
                } else {
                    lines.push_back(prefix + "- " + inline_scalar(item.value) + suffix);
                }
            }
        }

        void emit_root(const Value &root, std::vector<std::string> &lines) {
            if (const auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&root.data)) {
                if ((*mapping)->entries.empty()) {
                    lines.push_back("{}" + trailing_text((*mapping)->trailing));
                    return;
                }
                emit_mapping(**mapping, 0, lines, {}, 0, (*mapping)->trailing);
                return;
            }
            if (const auto *sequence = std::get_if<std::shared_ptr<Sequence>>(&root.data)) {
                if ((*sequence)->items.empty()) {
                    lines.push_back("[]" + trailing_text((*sequence)->trailing));
                    return;
                }
                emit_sequence(**sequence, 0, lines, (*sequence)->trailing);
                return;
            }
            if (const std::string *text = block_scalar_text(root)) {
                emit_block_scalar(*text, "", trailing_text(root.trailing), lines, 2);
                return;
            }
            lines.push_back(inline_scalar(root) + trailing_text(root.trailing));
        }

        struct Segment {
            std::vector<std::string>   lines;
            std::size_t                base = 0;
            std::optional<std::size_t> marker;
        };

        std::optional<std::pair<std::string, std::string>> document_marker(std::string_view line) {
            if (line.substr(0, 3) == "---" && (line.size() == 3 || line[3] == ' ' || line[3] == '\t')) {
                return std::pair<std::string, std::string>{"start", std::string(trim_space(line.substr(3)))};
            }
            if (line.substr(0, 3) == "..." && (line.size() == 3 || line[3] == ' ' || line[3] == '\t')) {
                return std::pair<std::string, std::string>{"end", std::string(trim_space(line.substr(3)))};
            }
            return std::nullopt;
        }

        std::vector<Segment> split_stream(const std::vector<std::string> &lines) {
            std::vector<Segment>     segments;
            std::vector<std::string> buffer;
            std::size_t              buffer_start   = 0;
            std::size_t              current_marker = 0;
            bool                     doc_open       = false;
            bool                     ended          = false;
            std::size_t              index          = 0;
            while (index < lines.size()) {
                const std::string_view line = lines[index];
                if (const auto marker = document_marker(line)) {
                    const std::string &kind = marker->first;
                    const std::string &rest = marker->second;
                    if (!rest.empty() && rest.front() != '#') {
                        throw Error(ErrorKind::unsupported, index + 1, "文档标记后请换行");
                    }
                    if (kind == "start") {
                        if (doc_open) {
                            segments.push_back(Segment{
                                std::move(buffer),
                                buffer_start,
                                current_marker == 0 ? std::nullopt : std::optional<std::size_t>(current_marker)});
                            buffer       = {};
                            buffer_start = index + 1;
                        } else if (buffer.empty()) {
                            buffer_start = index + 1;
                        }
                        current_marker = index + 1;
                        doc_open       = true;
                        ended          = false;
                        if (!rest.empty()) {
                            buffer.push_back(rest);
                        }
                    } else {
                        if (!rest.empty()) {
                            buffer.push_back(rest);
                        }
                        if (doc_open || !buffer.empty()) {
                            segments.push_back(Segment{std::move(buffer),
                                                       buffer_start,
                                                       current_marker == 0
                                                           ? std::optional<std::size_t>(index + 1)
                                                           : std::optional<std::size_t>(current_marker)});
                        } else {
                            segments.push_back(Segment{{}, index + 1, index + 1});
                        }
                        buffer         = {};
                        buffer_start   = index + 1;
                        current_marker = 0;
                        doc_open       = false;
                        ended          = true;
                    }
                    ++index;
                    continue;
                }
                if (line.substr(0, 1) == "%") {
                    throw Error(ErrorKind::unsupported, index + 1, "指令未实现");
                }
                if (ended && !is_blank(line) && !is_comment(line)) {
                    throw Error(ErrorKind::syntax, index + 1, "文档结束标记之后出现内容");
                }
                buffer.push_back(std::string(line));
                if (!is_blank(line) && !is_comment(line)) {
                    doc_open = true;
                }
                ++index;
            }
            if (doc_open || !buffer.empty() || segments.empty()) {
                segments.push_back(
                    Segment{std::move(buffer),
                            buffer_start,
                            current_marker == 0 ? std::nullopt : std::optional<std::size_t>(current_marker)});
            }
            return segments;
        }

        std::pair<std::vector<Document>, std::vector<Segment>> parse_stream(std::string_view text) {
            const std::vector<Segment> segments = split_stream(split_lines(text));
            std::vector<Document>      documents;
            for (const Segment &segment : segments) {
                try {
                    Parser parser(segment.lines);
                    documents.push_back(parser.parse());
                } catch (const Error &error) {
                    throw Error(error.kind(), error.line() + segment.base, error.raw_message());
                }
            }
            return {std::move(documents), segments};
        }

    }  // namespace

    Error::Error(ErrorKind kind, std::size_t line, const std::string &message)
        : std::runtime_error(message_with_line(kind, line, message)), kind_(kind), line_(line), raw_message_(message) {
    }

    ErrorKind Error::kind() const noexcept {
        return kind_;
    }

    std::size_t Error::line() const noexcept {
        return line_;
    }

    const std::string &Error::raw_message() const noexcept {
        return raw_message_;
    }

    std::vector<Document> loads_all(std::string_view text) {
        return parse_stream(text).first;
    }

    Document loads(std::string_view text) {
        auto [documents, segments] = parse_stream(text);
        if (documents.size() != 1) {
            const std::size_t line = segments[1].marker.value();
            throw Error(ErrorKind::syntax, line, "存在多份文档, 请用 loads_all");
        }
        return std::move(documents.front());
    }

    Document load(const std::filesystem::path &path) {
        std::ifstream stream(path, std::ios::binary);
        if (!stream) {
            throw std::runtime_error(path.string() + ": 打不开文件");
        }
        const std::string content((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        try {
            return loads(content);
        } catch (const Error &error) {
            throw Error(error.kind(), error.line(), path.string() + ": " + error.raw_message());
        }
    }

    std::vector<Document> load_all(const std::filesystem::path &path) {
        std::ifstream stream(path, std::ios::binary);
        if (!stream) {
            throw std::runtime_error(path.string() + ": 打不开文件");
        }
        const std::string content((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        try {
            return loads_all(content);
        } catch (const Error &error) {
            throw Error(error.kind(), error.line(), path.string() + ": " + error.raw_message());
        }
    }

    std::string dumps(const Document &document) {
        std::vector<std::string> lines = document.head;
        if (document.root) {
            emit_root(*document.root, lines);
        }
        lines.insert(lines.end(), document.tail.begin(), document.tail.end());
        while (!lines.empty() && lines.back().empty()) {
            lines.pop_back();
        }
        if (lines.empty()) {
            return {};
        }
        std::string out;
        for (std::size_t index = 0; index < lines.size(); ++index) {
            if (index > 0) {
                out.push_back('\n');
            }
            out += lines[index];
        }
        out.push_back('\n');
        return out;
    }

    std::string dumps_all(const std::vector<Document> &documents) {
        std::string out;
        for (const Document &document : documents) {
            out += "---\n";
            out += dumps(document);
        }
        return out;
    }

    void dump(const Document &document, const std::filesystem::path &path) {
        std::ofstream stream(path, std::ios::binary);
        if (!stream) {
            throw std::runtime_error(path.string() + ": 打不开文件");
        }
        const std::string text = dumps(document);
        stream.write(text.data(), static_cast<std::streamsize>(text.size()));
        stream.close();
        if (!stream) {
            throw std::runtime_error(path.string() + ": 写入失败");
        }
    }

    std::string Date::text() const {
        char buffer[11];
        std::snprintf(buffer, sizeof(buffer), "%04d-%02u-%02u", year, month, day);
        return std::string(buffer);
    }

    bool operator==(const Date &left, const Date &right) {
        return left.year == right.year && left.month == right.month && left.day == right.day;
    }

}  // namespace mpr::yaml
