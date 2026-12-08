// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <array>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

#include "mpr/csv/csv.h"

namespace mpr::csv {

    Error::Error(std::size_t line, const std::string &message)
        : std::runtime_error(line == 0 ? message : "第 " + std::to_string(line) + " 行: " + message)
        , line_(line)
        , raw_message_(message) {
    }

    std::size_t Error::line() const noexcept {
        return line_;
    }

    const std::string &Error::raw_message() const noexcept {
        return raw_message_;
    }

    namespace {

        void check_dialect(char delimiter, char quotechar) {
            if (delimiter == '\r' || delimiter == '\n' || quotechar == '\r' || quotechar == '\n') {
                throw std::invalid_argument("delimiter / quotechar 不能是 CR 或 LF");
            }
            if (delimiter == quotechar) {
                throw std::invalid_argument("delimiter 与 quotechar 不能相同");
            }
        }

        void check_into_dialect(char delimiter, char quotechar) {
            check_dialect(delimiter, quotechar);
            if (static_cast<unsigned char>(delimiter) > 0x7F || static_cast<unsigned char>(quotechar) > 0x7F) {
                throw std::invalid_argument("delimiter / quotechar 必须是单字节 ASCII 字符");
            }
        }

        std::string_view strip_bom(std::string_view data) {
            if (data.size() >= 3 && static_cast<unsigned char>(data[0]) == 0xEF &&
                static_cast<unsigned char>(data[1]) == 0xBB && static_cast<unsigned char>(data[2]) == 0xBF) {
                return data.substr(3);
            }
            return data;
        }

        std::size_t consume_newline(std::string_view data, std::size_t index) {
            if (data[index] == '\r' && index + 1 < data.size() && data[index + 1] == '\n') {
                return index + 2;
            }
            return index + 1;
        }

        // 8 字节一组比较四个字符, 命中后回落逐字节定位; 只用于未加引号字段。
        std::size_t
        scan_unquoted(std::string_view data, std::size_t index, char delimiter, char quotechar, std::size_t line) {
            constexpr std::uint64_t ones  = 0x0101010101010101ULL;
            constexpr std::uint64_t highs = 0x8080808080808080ULL;
            const auto              splat = [](char value) {
                return static_cast<std::uint64_t>(static_cast<unsigned char>(value)) * 0x0101010101010101ULL;
            };
            const std::uint64_t needles[4] = {splat(delimiter), splat(quotechar), splat('\r'), splat('\n')};
            const std::size_t   length     = data.size();
            while (index + 8 <= length) {
                std::uint64_t word = 0;
                std::memcpy(&word, data.data() + index, sizeof(word));
                bool hit = false;
                for (const std::uint64_t needle : needles) {
                    const std::uint64_t diff = word ^ needle;
                    if (((diff - ones) & ~diff & highs) != 0) {
                        hit = true;
                        break;
                    }
                }
                if (hit) {
                    break;
                }
                index += 8;
            }
            while (index < length) {
                const char current = data[index];
                if (current == delimiter || current == '\r' || current == '\n') {
                    break;
                }
                if (current == quotechar) {
                    throw Error(line, "未加引号的字段里出现引号");
                }
                ++index;
            }
            return index;
        }

        std::string_view parse_field(std::string_view data,
                                     std::size_t     &index,
                                     std::size_t     &line,
                                     char             delimiter,
                                     char             quotechar,
                                     detail::Storage &storage) {
            const std::size_t length = data.size();
            if (index >= length || data[index] != quotechar) {
                const std::size_t start = index;
                index                   = scan_unquoted(data, index, delimiter, quotechar, line);
                return data.substr(start, index - start);
            }

            ++index;
            const std::size_t start   = index;
            std::size_t       segment = start;
            std::string       owned;
            bool              escaped = false;
            while (true) {
                if (index >= length) {
                    throw Error(line, "引号未闭合");
                }
                const char current = data[index];
                if (current == quotechar) {
                    if (index + 1 < length && data[index + 1] == quotechar) {
                        if (!escaped) {
                            escaped = true;
                            owned.reserve(length - start);
                        }
                        owned.append(data.substr(segment, index - segment));
                        owned.push_back(quotechar);
                        index += 2;
                        segment = index;
                        continue;
                    }
                    ++index;
                    break;
                }
                if (current == '\r') {
                    index += (index + 1 < length && data[index + 1] == '\n') ? 2 : 1;
                    ++line;
                    continue;
                }
                if (current == '\n') {
                    ++index;
                    ++line;
                    continue;
                }
                ++index;
            }
            if (index < length && data[index] != delimiter && data[index] != '\r' && data[index] != '\n') {
                throw Error(line, "引号闭合后有多余字符");
            }
            const std::size_t end = index - 1;
            if (!escaped) {
                return data.substr(start, end - start);
            }
            owned.append(data.substr(segment, end - segment));
            storage.escaped.push_back(std::move(owned));
            return storage.escaped.back();
        }

        std::string format_float(double value) {
            if (std::isnan(value)) {
                return "nan";
            }
            if (std::isinf(value)) {
                return value < 0 ? "-inf" : "inf";
            }
            char        buffer[64];
            const auto  result = std::to_chars(buffer, buffer + sizeof(buffer), value, std::chars_format::scientific);
            std::string text(buffer, result.ptr);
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

        void append_text(std::string &out, std::string_view text, const WriteOptions &options, bool single) {
            if (text.empty() && single) {
                out.append(2, options.quotechar);
                return;
            }
            bool need_quote = false;
            for (const char character : text) {
                if (character == options.delimiter || character == options.quotechar || character == '\r' ||
                    character == '\n') {
                    need_quote = true;
                    break;
                }
            }
            if (!need_quote) {
                out.append(text);
                return;
            }
            out.push_back(options.quotechar);
            std::size_t start = 0;
            while (true) {
                const std::size_t at = text.find(options.quotechar, start);
                if (at == std::string_view::npos) {
                    out.append(text.substr(start));
                    break;
                }
                out.append(text.substr(start, at - start));
                out.append(2, options.quotechar);
                start = at + 1;
            }
            out.push_back(options.quotechar);
        }

        void append_cell(std::string &out, const Cell &cell, const WriteOptions &options, bool single) {
            std::visit(
                [&](const auto &value) {
                    using Type = std::decay_t<decltype(value)>;
                    if constexpr (std::is_same_v<Type, std::nullptr_t>) {
                        append_text(out, {}, options, single);
                    } else if constexpr (std::is_same_v<Type, bool>) {
                        append_text(out, value ? "true" : "false", options, single);
                    } else if constexpr (std::is_same_v<Type, std::int64_t>) {
                        std::array<char, 24> buffer{};
                        const auto           end = std::to_chars(buffer.data(), buffer.data() + buffer.size(), value);
                        out.append(buffer.data(), end.ptr);
                    } else if constexpr (std::is_same_v<Type, double>) {
                        const std::string text = format_float(value);
                        append_text(out, text, options, single);
                    } else {
                        append_text(out, value, options, single);
                    }
                },
                cell);
        }

        CellRows to_cells(const Rows &rows) {
            CellRows cells;
            cells.reserve(rows.size());
            for (const Row &row : rows) {
                CellRow cell_row;
                cell_row.reserve(row.size());
                for (const std::string &field : row) {
                    cell_row.emplace_back(field);
                }
                cells.push_back(std::move(cell_row));
            }
            return cells;
        }

    }  // namespace

    namespace detail {

        Rows parse_rows(std::string_view data, char delimiter, char quotechar) {
            check_into_dialect(delimiter, quotechar);
            data = strip_bom(data);
            Rows rows;
            rows.reserve(data.size() / 48 + 1);
            Storage     storage;
            std::size_t index = 0;
            std::size_t line  = 1;
            while (index < data.size()) {
                if (data[index] == '\r' || data[index] == '\n') {
                    index = consume_newline(data, index);
                    ++line;
                    continue;
                }
                Row row;
                row.reserve(8);
                while (true) {
                    row.emplace_back(parse_field(data, index, line, delimiter, quotechar, storage));
                    if (index >= data.size()) {
                        break;
                    }
                    if (data[index] == delimiter) {
                        ++index;
                        continue;
                    }
                    index = consume_newline(data, index);
                    ++line;
                    break;
                }
                rows.push_back(std::move(row));
            }
            return rows;
        }

    }  // namespace detail

    Rows loads(std::string_view text, const ReadOptions &options) {
        return detail::parse_rows(text, options.delimiter, options.quotechar);
    }

    Rows load(const std::filesystem::path &path, const ReadOptions &options) {
        const std::string data = detail::read_file(path);
        try {
            return loads(data, options);
        } catch (const Error &error) {
            throw Error(error.line(), path.string() + ": " + error.raw_message());
        }
    }

    std::string dumps(const CellRows &rows, const WriteOptions &options) {
        check_dialect(options.delimiter, options.quotechar);
        if (options.lineterminator != "\n" && options.lineterminator != "\r\n" && options.lineterminator != "\r") {
            throw std::invalid_argument("lineterminator 只能是 \\n / \\r\\n / \\r");
        }
        std::string out;
        out.reserve(rows.size() * 24);
        for (const CellRow &row : rows) {
            if (row.empty()) {
                throw std::invalid_argument("空记录无法表示; 请至少给一个字段");
            }
            const bool single = row.size() == 1;
            for (std::size_t index = 0; index < row.size(); ++index) {
                if (index > 0) {
                    out.push_back(options.delimiter);
                }
                append_cell(out, row[index], options, single);
            }
            out += options.lineterminator;
        }
        return out;
    }

    std::string dumps(const Rows &rows, const WriteOptions &options) {
        check_dialect(options.delimiter, options.quotechar);
        if (options.lineterminator != "\n" && options.lineterminator != "\r\n" && options.lineterminator != "\r") {
            throw std::invalid_argument("lineterminator 只能是 \n / \r\n / \r");
        }
        std::string out;
        out.reserve(rows.size() * 24);
        for (const Row &row : rows) {
            if (row.empty()) {
                throw std::invalid_argument("空记录无法表示; 请至少给一个字段");
            }
            const bool single = row.size() == 1;
            for (std::size_t index = 0; index < row.size(); ++index) {
                if (index > 0) {
                    out.push_back(options.delimiter);
                }
                append_text(out, row[index], options, single);
            }
            out += options.lineterminator;
        }
        return out;
    }

    void dump(const CellRows &rows, const std::filesystem::path &path, const WriteOptions &options) {
        const std::string text = dumps(rows, options);
        std::ofstream     stream(path, std::ios::binary);
        if (!stream) {
            throw std::runtime_error(path.string() + ": 无法写入文件");
        }
        stream.write(text.data(), static_cast<std::streamsize>(text.size()));
    }

    void dump(const Rows &rows, const std::filesystem::path &path, const WriteOptions &options) {
        dump(to_cells(rows), path, options);
    }

    namespace detail {

        void parse_into(std::string_view                                                               data,
                        char                                                                           delimiter,
                        char                                                                           quotechar,
                        bool                                                                           header,
                        Storage                                                                       &storage,
                        const std::function<void(std::size_t, const std::vector<std::string_view> &)> &on_row) {
            check_into_dialect(delimiter, quotechar);
            data                                  = strip_bom(data);
            std::size_t                   index   = 0;
            std::size_t                   line    = 1;
            bool                          skipped = !header;
            std::vector<std::string_view> fields;
            fields.reserve(8);
            while (index < data.size()) {
                if (data[index] == '\r' || data[index] == '\n') {
                    index = consume_newline(data, index);
                    ++line;
                    continue;
                }
                const std::size_t row_line = line;
                fields.clear();
                while (true) {
                    fields.push_back(parse_field(data, index, line, delimiter, quotechar, storage));
                    if (index >= data.size()) {
                        break;
                    }
                    if (data[index] == delimiter) {
                        ++index;
                        continue;
                    }
                    index = consume_newline(data, index);
                    ++line;
                    break;
                }
                if (skipped) {
                    on_row(row_line, fields);
                } else {
                    skipped = true;
                }
            }
        }

        std::string read_file(const std::filesystem::path &path) {
            std::ifstream stream(path, std::ios::binary);
            if (!stream) {
                throw std::runtime_error(path.string() + ": 无法读取文件");
            }
            std::ostringstream buffer;
            buffer << stream.rdbuf();
            return buffer.str();
        }

    }  // namespace detail

}  // namespace mpr::csv
