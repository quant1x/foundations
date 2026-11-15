// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <limits>
#include <system_error>

#include "mpr/flag/flag.hpp"

namespace mpr::flag {

    namespace {

        constexpr std::int64_t kInt64Min = std::numeric_limits<std::int64_t>::min();
        constexpr std::int64_t kInt64Max = std::numeric_limits<std::int64_t>::max();

        int digit_value(char ch) {
            if (ch >= '0' && ch <= '9') {
                return ch - '0';
            }
            if (ch >= 'a' && ch <= 'f') {
                return ch - 'a' + 10;
            }
            if (ch >= 'A' && ch <= 'F') {
                return ch - 'A' + 10;
            }
            return -1;
        }

        bool valid_digit(char ch, int base) {
            const int value = digit_value(ch);
            return value >= 0 && value < base;
        }

        bool valid_underscores(std::string_view text, int base) {
            for (std::size_t index = 0; index < text.size(); ++index) {
                if (text[index] != '_') {
                    continue;
                }
                if (index == 0 || index + 1 >= text.size()) {
                    return false;
                }
                if (!valid_digit(text[index - 1], base) || !valid_digit(text[index + 1], base)) {
                    return false;
                }
            }
            return true;
        }

        std::string remove_underscores(std::string_view text) {
            std::string out;
            out.reserve(text.size());
            for (char ch : text) {
                if (ch != '_') {
                    out.push_back(ch);
                }
            }
            return out;
        }

        bool is_space(char ch) {
            return ch == ' ' || ch == '\t' || ch == '\n' || ch == '\r' || ch == '\f' || ch == '\v';
        }

        bool parse_bool(std::string_view text) {
            if (text == "1" || text == "t" || text == "T" || text == "TRUE" || text == "true" || text == "True") {
                return true;
            }
            if (text == "0" || text == "f" || text == "F" || text == "FALSE" || text == "false" || text == "False") {
                return false;
            }
            throw FlagError("parse error");
        }

        std::int64_t parse_int64(std::string_view text) {
            bool negative = false;
            if (!text.empty() && (text.front() == '+' || text.front() == '-')) {
                negative = text.front() == '-';
                text.remove_prefix(1);
            }
            if (text.empty()) {
                throw FlagError("parse error");
            }

            int  base     = 10;
            bool prefixed = false;
            if (text.size() > 1 && text.front() == '0') {
                const char prefix = static_cast<char>(std::tolower(static_cast<unsigned char>(text[1])));
                if (prefix == 'x') {
                    base = 16;
                    text.remove_prefix(2);
                } else if (prefix == 'b') {
                    base = 2;
                    text.remove_prefix(2);
                } else if (prefix == 'o') {
                    base = 8;
                    text.remove_prefix(2);
                } else {
                    base = 8;
                    text.remove_prefix(1);
                }
                prefixed = true;
            }
            if (prefixed && !text.empty() && text.front() == '_') {
                text.remove_prefix(1);
            }
            if (text.empty()) {
                throw FlagError("parse error");
            }
            for (char ch : text) {
                if (ch != '_' && !valid_digit(ch, base)) {
                    throw FlagError("parse error");
                }
            }
            if (!valid_underscores(text, base)) {
                throw FlagError("parse error");
            }

            std::uint64_t magnitude = 0;
            for (char ch : text) {
                if (ch == '_') {
                    continue;
                }
                const auto digit = static_cast<std::uint64_t>(digit_value(ch));
                if (magnitude >
                    (std::numeric_limits<std::uint64_t>::max() - digit) / static_cast<std::uint64_t>(base)) {
                    throw FlagError("value out of range");
                }
                magnitude = magnitude * static_cast<std::uint64_t>(base) + digit;
            }

            const std::uint64_t limit = negative ? (std::uint64_t{1} << 63) : ((std::uint64_t{1} << 63) - 1);
            if (magnitude > limit) {
                throw FlagError("value out of range");
            }
            if (negative) {
                if (magnitude == (std::uint64_t{1} << 63)) {
                    return kInt64Min;
                }
                return -static_cast<std::int64_t>(magnitude);
            }
            return static_cast<std::int64_t>(magnitude);
        }

        std::pair<std::string, std::string> split_exponent(std::string_view exponent) {
            std::string sign;
            if (!exponent.empty() && (exponent.front() == '+' || exponent.front() == '-')) {
                sign.assign(1, exponent.front());
                exponent.remove_prefix(1);
            }
            if (exponent.empty() ||
                !std::all_of(
                    exponent.begin(), exponent.end(), [](char ch) { return (ch >= '0' && ch <= '9') || ch == '_'; }) ||
                !valid_underscores(exponent, 10)) {
                throw FlagError("parse error");
            }
            return {sign, remove_underscores(exponent)};
        }

        std::string clean_decimal(bool negative, std::string_view body) {
            const auto             separator    = body.find('e');
            const std::string_view mantissa     = body.substr(0, separator);
            const bool             has_exponent = separator != std::string_view::npos;
            const std::string_view exponent     = has_exponent ? body.substr(separator + 1) : std::string_view{};

            if (mantissa.empty() || mantissa.find_first_of("0123456789") == std::string_view::npos ||
                std::count(mantissa.begin(), mantissa.end(), '.') > 1 ||
                !std::all_of(mantissa.begin(),
                             mantissa.end(),
                             [](char ch) { return (ch >= '0' && ch <= '9') || ch == '.' || ch == '_'; }) ||
                !valid_underscores(mantissa, 10)) {
                throw FlagError("parse error");
            }

            std::string cleaned;
            if (negative) {
                cleaned.push_back('-');
            }
            std::string digits = remove_underscores(mantissa);
            if (digits.front() == '.') {
                cleaned.push_back('0');
            }
            cleaned += digits;
            if (digits.back() == '.') {
                cleaned.push_back('0');
            }
            if (has_exponent) {
                const auto [sign, exp_digits] = split_exponent(exponent);
                cleaned.push_back('e');
                cleaned += sign;
                cleaned += exp_digits;
            }
            return cleaned;
        }

        std::string clean_hex_float(bool negative, std::string_view body) {
            body.remove_prefix(2);  // "0x"
            const auto separator = body.find('p');
            if (separator == std::string_view::npos) {
                throw FlagError("parse error");
            }
            std::string_view       mantissa = body.substr(0, separator);
            const std::string_view exponent = body.substr(separator + 1);

            if (mantissa.empty() || mantissa.find_first_of("0123456789abcdef") == std::string_view::npos ||
                std::count(mantissa.begin(), mantissa.end(), '.') > 1 ||
                !std::all_of(mantissa.begin(), mantissa.end(), [](char ch) {
                    return (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') || ch == '.' || ch == '_';
                })) {
                throw FlagError("parse error");
            }
            if (!mantissa.empty() && mantissa.front() == '_') {
                mantissa.remove_prefix(1);
            }
            if (mantissa.empty() || !valid_underscores(mantissa, 16)) {
                throw FlagError("parse error");
            }
            const auto [sign, exp_digits] = split_exponent(exponent);

            std::string cleaned;
            if (negative) {
                cleaned.push_back('-');
            }
            cleaned += "0x";
            cleaned += remove_underscores(mantissa);
            cleaned.push_back('p');
            cleaned += sign;
            cleaned += exp_digits;
            return cleaned;
        }

        bool negative_exponent(std::string_view text) {
            const auto pos = text.find('e');
            return pos != std::string_view::npos && pos + 1 < text.size() && text[pos + 1] == '-';
        }

        double parse_decimal(const std::string &cleaned) {
            double     value  = 0.0;
            const auto result = std::from_chars(cleaned.data(), cleaned.data() + cleaned.size(), value);
            if (result.ec == std::errc() && result.ptr == cleaned.data() + cleaned.size()) {
                if (std::isinf(value)) {
                    throw FlagError("value out of range");
                }
                return value;
            }
            if (result.ec == std::errc::result_out_of_range) {
                // 下溢按 0 处理(与 Go / Python 一致), 上溢报越界。
                if (negative_exponent(cleaned)) {
                    return std::copysign(0.0, cleaned.front() == '-' ? -1.0 : 1.0);
                }
                throw FlagError("value out of range");
            }
            throw FlagError("parse error");
        }

        double parse_hex_float(const std::string &cleaned) {
            const bool       negative = cleaned.front() == '-';
            std::string_view body     = cleaned;
            if (negative) {
                body.remove_prefix(1);
            }
            body.remove_prefix(2);  // "0x"
            const auto             separator     = body.find('p');
            const std::string_view mantissa      = body.substr(0, separator);
            const std::string_view exponent_text = body.substr(separator + 1);

            std::string_view exp_digits = exponent_text;
            if (!exp_digits.empty() && exp_digits.front() == '+') {
                exp_digits.remove_prefix(1);
            }

            std::int64_t exponent = 0;
            const auto exp_result = std::from_chars(exp_digits.data(), exp_digits.data() + exp_digits.size(), exponent);
            if (exp_result.ec != std::errc() || exp_result.ptr != exp_digits.data() + exp_digits.size()) {
                throw FlagError("value out of range");
            }

            const auto             dot       = mantissa.find('.');
            const std::string_view int_part  = mantissa.substr(0, dot);
            const std::string_view frac_part = dot == std::string_view::npos ? std::string_view{}
                                                                             : mantissa.substr(dot + 1);
            std::string            digits(int_part);
            digits += frac_part;
            const auto first_significant = digits.find_first_not_of('0');
            if (first_significant == std::string::npos) {
                return negative ? -0.0 : 0.0;
            }
            const std::string_view significant(digits.data() + first_significant, digits.size() - first_significant);

            const std::size_t total    = significant.size();
            const std::size_t consumed = std::min<std::size_t>(total, 15);
            std::uint64_t     value    = 0;
            bool              sticky   = false;
            for (std::size_t index = 0; index < significant.size(); ++index) {
                const auto digit = static_cast<std::uint64_t>(digit_value(significant[index]));
                if (index < consumed) {
                    value = value * 16 + digit;
                } else if (digit != 0) {
                    sticky = true;
                }
            }
            if (sticky) {
                value |= 1;
            }

            const std::int64_t shift  = exponent +
                                        4 * (static_cast<std::int64_t>(total) - static_cast<std::int64_t>(consumed)) -
                                        4 * static_cast<std::int64_t>(frac_part.size());
            double             scaled = 0.0;
            if (shift > 1024) {
                scaled = std::numeric_limits<double>::infinity();
            } else if (shift < -1200) {
                scaled = 0.0;
            } else {
                scaled = std::ldexp(static_cast<double>(value), static_cast<int>(shift));
            }
            if (std::isinf(scaled)) {
                throw FlagError("value out of range");
            }
            return negative ? -scaled : scaled;
        }

        double parse_float64(std::string_view text) {
            if (text.empty() || is_space(text.front()) || is_space(text.back())) {
                throw FlagError("parse error");
            }
            std::string lower(text);
            std::transform(lower.begin(), lower.end(), lower.begin(), [](unsigned char ch) {
                return static_cast<char>(std::tolower(ch));
            });

            bool             has_sign = false;
            bool             negative = false;
            std::string_view body     = lower;
            if (!body.empty() && (body.front() == '+' || body.front() == '-')) {
                has_sign = true;
                negative = body.front() == '-';
                body.remove_prefix(1);
            }
            if (body == "nan") {
                if (has_sign) {
                    throw FlagError("parse error");
                }
                return std::numeric_limits<double>::quiet_NaN();
            }
            if (body == "inf" || body == "infinity") {
                return negative ? -std::numeric_limits<double>::infinity() : std::numeric_limits<double>::infinity();
            }

            if (body.starts_with("0x")) {
                const std::string cleaned = clean_hex_float(negative, body);
                return parse_hex_float(cleaned);
            }
            const std::string cleaned = clean_decimal(negative, body);
            return parse_decimal(cleaned);
        }

        std::string format_float(double value) {
            if (std::isnan(value)) {
                return "NaN";
            }
            if (std::isinf(value)) {
                return value > 0 ? "+Inf" : "-Inf";
            }
            const double magnitude = std::fabs(value);
            const auto   format    = (magnitude != 0.0 && (magnitude < 1e-4 || magnitude >= 1e16))
                                         ? std::chars_format::scientific
                                         : std::chars_format::fixed;
            char         buffer[64];
            const auto   result = std::to_chars(buffer, buffer + sizeof(buffer), value, format);
            if (result.ec != std::errc()) {
                return {};
            }
            return {buffer, result.ptr};
        }

        std::string escape_quotes(std::string_view text) {
            std::string out;
            out.reserve(text.size());
            for (char ch : text) {
                if (ch == '\\' || ch == '"') {
                    out.push_back('\\');
                }
                out.push_back(ch);
            }
            return out;
        }

    }  // namespace

    FlagError::FlagError(const std::string &message) : std::runtime_error(message) {
    }

    HelpRequested::HelpRequested() : FlagError("flag: help requested") {
    }

    BoolFlag::BoolFlag(bool value) : value_(std::make_shared<bool>(value)) {
    }

    bool BoolFlag::get() const {
        return *value_;
    }

    std::string BoolFlag::string() const {
        return *value_ ? "true" : "false";
    }

    void BoolFlag::set(std::string_view text) {
        *value_ = parse_bool(text);
    }

    bool BoolFlag::is_bool_flag() const {
        return true;
    }

    std::string BoolFlag::zero_string() const {
        return "false";
    }

    std::string_view BoolFlag::type_name() const {
        return "";
    }

    StringFlag::StringFlag(std::string value) : value_(std::make_shared<std::string>(std::move(value))) {
    }

    std::string StringFlag::get() const {
        return *value_;
    }

    std::string StringFlag::string() const {
        return *value_;
    }

    void StringFlag::set(std::string_view text) {
        *value_ = std::string(text);
    }

    std::string_view StringFlag::type_name() const {
        return "string";
    }

    bool StringFlag::quotes_default() const {
        return true;
    }

    IntFlag::IntFlag(std::int64_t value) : value_(std::make_shared<std::int64_t>(value)) {
    }

    std::int64_t IntFlag::get() const {
        return *value_;
    }

    std::string IntFlag::string() const {
        return std::to_string(*value_);
    }

    void IntFlag::set(std::string_view text) {
        *value_ = parse_int64(text);
    }

    std::string IntFlag::zero_string() const {
        return "0";
    }

    std::string_view IntFlag::type_name() const {
        return "int";
    }

    FloatFlag::FloatFlag(double value) : value_(std::make_shared<double>(value)) {
    }

    double FloatFlag::get() const {
        return *value_;
    }

    std::string FloatFlag::string() const {
        return format_float(*value_);
    }

    void FloatFlag::set(std::string_view text) {
        *value_ = parse_float64(text);
    }

    std::string FloatFlag::zero_string() const {
        return "0";
    }

    std::string_view FloatFlag::type_name() const {
        return "float";
    }

    FuncFlag::FuncFlag(std::function<void(std::string_view)> callback)
        : callback_(std::make_shared<std::function<void(std::string_view)>>(std::move(callback))) {
    }

    std::string FuncFlag::string() const {
        return {};
    }

    void FuncFlag::set(std::string_view text) {
        (*callback_)(text);
    }

    FlagSet::FlagSet(std::string name, ErrorHandling error_handling)
        : name_(std::move(name)), error_handling_(error_handling), output_(&std::cerr) {
    }

    const std::string &FlagSet::name() const {
        return name_;
    }

    bool FlagSet::parsed() const {
        return parsed_;
    }

    std::size_t FlagSet::nflag() const {
        return actual_.size();
    }

    std::size_t FlagSet::narg() const {
        return args_.size();
    }

    const std::vector<std::string> &FlagSet::args() const {
        return args_;
    }

    const std::string &FlagSet::arg(std::size_t index) const {
        return args_.at(index);
    }

    std::ostream &FlagSet::output() const {
        return *output_;
    }

    void FlagSet::set_output(std::ostream &output) {
        output_ = &output;
    }

    const Flag *FlagSet::lookup(const std::string &name) const {
        const auto it = formal_.find(name);
        return it == formal_.end() ? nullptr : &it->second;
    }

    void FlagSet::set(const std::string &name, const std::string &value) {
        const auto it = formal_.find(name);
        if (it == formal_.end()) {
            throw FlagError("no such flag -" + name);
        }
        it->second.value->set(value);
        actual_.insert(name);
    }

    void FlagSet::visit_all(const std::function<void(const Flag &)> &visit) const {
        for (const auto &[name, flag] : formal_) {
            visit(flag);
        }
    }

    void FlagSet::visit(const std::function<void(const Flag &)> &visit) const {
        for (const auto &name : actual_) {
            const auto it = formal_.find(name);
            if (it != formal_.end()) {
                visit(it->second);
            }
        }
    }

    BoolFlag FlagSet::bool_flag(const std::string &name, bool default_value, const std::string &usage) {
        auto flag = std::make_shared<BoolFlag>(default_value);
        var(flag, name, usage);
        return *flag;
    }

    StringFlag
    FlagSet::string_flag(const std::string &name, const std::string &default_value, const std::string &usage) {
        auto flag = std::make_shared<StringFlag>(default_value);
        var(flag, name, usage);
        return *flag;
    }

    IntFlag FlagSet::int_flag(const std::string &name, std::int64_t default_value, const std::string &usage) {
        auto flag = std::make_shared<IntFlag>(default_value);
        var(flag, name, usage);
        return *flag;
    }

    FloatFlag FlagSet::float_flag(const std::string &name, double default_value, const std::string &usage) {
        auto flag = std::make_shared<FloatFlag>(default_value);
        var(flag, name, usage);
        return *flag;
    }

    FuncFlag
    FlagSet::func(const std::string &name, const std::string &usage, std::function<void(std::string_view)> callback) {
        auto flag = std::make_shared<FuncFlag>(std::move(callback));
        var(flag, name, usage);
        return *flag;
    }

    std::shared_ptr<Value>
    FlagSet::var(std::shared_ptr<Value> value, const std::string &name, const std::string &usage) {
        if (formal_.find(name) != formal_.end()) {
            const std::string prefix = name_.empty() ? "" : name_ + " ";
            throw std::invalid_argument(prefix + "flag redefined: " + name);
        }
        const std::string default_value = value->string();
        formal_.emplace(name, Flag{name, usage, value, default_value});
        return value;
    }

    void FlagSet::parse(const std::vector<std::string> &args) {
        parsed_ = true;
        args_   = args;
        for (;;) {
            try {
                if (!parse_one()) {
                    return;
                }
            } catch (const HelpRequested &) {
                if (error_handling_ == ErrorHandling::EXIT_ON_ERROR) {
                    std::exit(0);
                }
                if (error_handling_ == ErrorHandling::PANIC_ON_ERROR) {
                    std::terminate();
                }
                throw;
            } catch (const FlagError &) {
                if (error_handling_ == ErrorHandling::EXIT_ON_ERROR) {
                    std::exit(2);
                }
                if (error_handling_ == ErrorHandling::PANIC_ON_ERROR) {
                    std::terminate();
                }
                throw;
            }
        }
    }

    void FlagSet::parse(int argc, char *argv[]) {
        std::vector<std::string> args;
        for (int index = 1; index < argc; ++index) {
            args.emplace_back(argv[index]);
        }
        parse(args);
    }

    void FlagSet::usage() {
        if (name_.empty()) {
            *output_ << "Usage:\n";
        } else {
            *output_ << "Usage of " << name_ << ":\n";
        }
        print_defaults();
    }

    void FlagSet::print_defaults() {
        for (const auto &[name, flag] : formal_) {
            std::string line                = "  -" + flag.name;
            const auto [placeholder, usage] = unquote_usage(flag);
            if (!placeholder.empty()) {
                line += " " + placeholder;
            }
            if (line.size() <= 4) {
                line.push_back('\t');
            } else {
                line += "\n    \t";
            }
            for (char ch : usage) {
                if (ch == '\n') {
                    line += "\n    \t";
                } else {
                    line.push_back(ch);
                }
            }
            if (flag.default_value != flag.value->zero_string()) {
                if (flag.value->quotes_default()) {
                    line += " (default \"" + escape_quotes(flag.default_value) + "\")";
                } else {
                    line += " (default " + flag.default_value + ")";
                }
            }
            *output_ << line << '\n';
        }
    }

    FlagError FlagSet::fail(const std::string &message) {
        *output_ << message << '\n';
        usage();
        return FlagError(message);
    }

    bool FlagSet::parse_one() {
        if (args_.empty()) {
            return false;
        }
        const std::string text = args_.front();
        if (text.size() < 2 || text.front() != '-') {
            return false;
        }

        std::size_t minuses = 1;
        if (text[1] == '-') {
            ++minuses;
            if (text.size() == 2) {
                args_.erase(args_.begin());
                return false;
            }
        }

        const std::string name_part = text.substr(minuses);
        if (name_part.empty() || name_part.front() == '-' || name_part.front() == '=') {
            throw fail("bad flag syntax: " + text);
        }
        args_.erase(args_.begin());

        std::string name = name_part;
        std::string value;
        bool        has_value = false;
        const auto  equals    = name.find('=');
        if (equals != std::string::npos && equals > 0) {
            value     = name.substr(equals + 1);
            has_value = true;
            name.resize(equals);
        }

        const auto it = formal_.find(name);
        if (it == formal_.end()) {
            if (name == "help" || name == "h") {
                usage();
                throw HelpRequested();
            }
            throw fail("flag provided but not defined: -" + name);
        }
        auto &flag = it->second;

        if (flag.value->is_bool_flag()) {
            if (has_value) {
                try {
                    flag.value->set(value);
                } catch (const FlagError &error) {
                    throw fail("invalid boolean value \"" + escape_quotes(value) + "\" for -" + name + ": " +
                               error.what());
                }
            } else {
                try {
                    flag.value->set("true");
                } catch (const FlagError &error) {
                    throw fail("invalid boolean flag " + name + ": " + error.what());
                }
            }
        } else {
            if (!has_value && !args_.empty()) {
                value = args_.front();
                args_.erase(args_.begin());
                has_value = true;
            }
            if (!has_value) {
                throw fail("flag needs an argument: -" + name);
            }
            try {
                flag.value->set(value);
            } catch (const FlagError &error) {
                throw fail("invalid value \"" + escape_quotes(value) + "\" for flag -" + name + ": " + error.what());
            }
        }

        actual_.insert(name);
        return true;
    }

    std::pair<std::string, std::string> unquote_usage(const Flag &flag) {
        const auto start = flag.usage.find('`');
        if (start != std::string::npos) {
            const auto end = flag.usage.find('`', start + 1);
            if (end != std::string::npos) {
                std::string name  = flag.usage.substr(start + 1, end - start - 1);
                std::string usage = flag.usage.substr(0, start) + name + flag.usage.substr(end + 1);
                return {std::move(name), std::move(usage)};
            }
        }
        return {std::string(flag.value->type_name()), flag.usage};
    }

}  // namespace mpr::flag
