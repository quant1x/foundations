// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <variant>
#include <vector>

#include "mpr/csv/csv.h"

using mpr::csv::Cell;
using mpr::csv::CellRow;
using mpr::csv::CellRows;
using mpr::csv::dump;
using mpr::csv::dumps;
using mpr::csv::Error;
using mpr::csv::IntoOptions;
using mpr::csv::load;
using mpr::csv::load_into;
using mpr::csv::loads;
using mpr::csv::loads_into;
using mpr::csv::ReadOptions;
using mpr::csv::Row;
using mpr::csv::Rows;
using mpr::csv::Table;
using mpr::csv::WriteOptions;

namespace {

    int failures = 0;

    void check(const std::string &name, bool condition) {
        if (condition) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name << '\n';
        }
    }

    void check_string(const std::string &name, const std::string &got, const std::string &want) {
        if (got == want) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name << "\n  got:  " << got << "\n  want: " << want << '\n';
        }
    }

    std::string joined(const Row &row) {
        std::string out;
        for (std::size_t index = 0; index < row.size(); ++index) {
            if (index > 0) {
                out.push_back('|');
            }
            out += row[index];
        }
        return out;
    }

    void check_row(const std::string &name, const Row &row, const std::string &want) {
        check_string(name, joined(row), want);
    }

    Cell text(std::string value) {
        return Cell{std::move(value)};
    }

    Cell integer(std::int64_t value) {
        return Cell{value};
    }

    Cell number(double value) {
        return Cell{value};
    }

    Cell boolean(bool value) {
        return Cell{value};
    }

    Cell null() {
        return Cell{nullptr};
    }

    template <typename Function>
    void check_csv_error(const std::string &name, std::size_t line, Function &&function) {
        try {
            function();
            ++failures;
            std::cout << "FAIL " << name << " (没有抛错)\n";
        } catch (const Error &error) {
            check(name + " line", error.line() == line);
        } catch (const std::exception &error) {
            ++failures;
            std::cout << "FAIL " << name << " (异常类型不对): " << error.what() << '\n';
        }
    }

    template <typename Function>
    void check_invalid(const std::string &name, Function &&function) {
        try {
            function();
            ++failures;
            std::cout << "FAIL " << name << " (没有抛错)\n";
        } catch (const std::invalid_argument &) {
            std::cout << "ok   " << name << '\n';
        } catch (const std::exception &error) {
            ++failures;
            std::cout << "FAIL " << name << " (异常类型不对): " << error.what() << '\n';
        }
    }

    template <typename Function>
    void check_runtime(const std::string &name, Function &&function) {
        try {
            function();
            ++failures;
            std::cout << "FAIL " << name << " (没有抛错)\n";
        } catch (const std::runtime_error &) {
            std::cout << "ok   " << name << '\n';
        } catch (const std::exception &error) {
            ++failures;
            std::cout << "FAIL " << name << " (异常类型不对): " << error.what() << '\n';
        }
    }

    std::string read_bytes(const std::filesystem::path &path) {
        std::ifstream stream(path, std::ios::binary);
        std::string   data((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        return data;
    }

}  // namespace

int main() {
    // loads
    {
        const Rows rows = loads("a,b\nc,d\n");
        check("loads size", rows.size() == 2);
        check_row("loads row 0", rows.at(0), "a|b");
        check_row("loads row 1", rows.at(1), "c|d");
    }
    check("loads empty", loads("").empty());
    check("loads blank lines", loads("\n\r\n\r").empty());
    {
        const Rows rows = loads("a\nb\r\nc\rd");
        check("loads line endings size", rows.size() == 4);
        check_row("loads line endings row 3", rows.at(3), "d");
    }
    {
        const Rows rows = loads("\n\na\n\n\nb\n\n");
        check("loads skip blank size", rows.size() == 2);
        check_row("loads skip blank row 1", rows.at(1), "b");
    }
    {
        const Rows rows = loads("\xEF\xBB\xBF"
                                "a,b\n");
        check_row("loads bom", rows.at(0), "a|b");
    }
    {
        const Rows rows = loads("\"a,b\",\"c\"\"d\",\"e\nf\"\n");
        check("loads quoted size", rows.at(0).size() == 3);
        check_row("loads quoted", rows.at(0), "a,b|c\"d|e\nf");
    }
    {
        const Rows rows = loads("\"a\r\nb\",\"c\r\"");
        check_row("loads quoted crlf", rows.at(0), "a\r\nb|c\r");
    }
    {
        const Rows rows = loads("\"\",a,\n");
        check_row("loads empty fields", rows.at(0), "|a|");
    }
    {
        const Rows rows = loads(" a , b \n");
        check_row("loads whitespace", rows.at(0), " a | b ");
    }
    {
        const Rows rows = loads("|a;b|;c", ReadOptions{';', '|'});
        check_row("loads custom dialect", rows.at(0), "a;b|c");
    }
    check_csv_error("loads unclosed", 2, [] { (void)loads("a,b\n\"c"); });
    check_csv_error("loads junk", 2, [] { (void)loads("a\n\"b\"c"); });
    check_csv_error("loads quote in unquoted", 1, [] { (void)loads("a\"b,c\n"); });
    check_invalid("loads same dialect", [] { (void)loads("a", ReadOptions{',', ','}); });
    check_invalid("loads newline dialect", [] { (void)loads("a", ReadOptions{'\n', '"'}); });
    check_invalid("loads non ascii", [] { (void)loads("a", ReadOptions{static_cast<char>(0x80), '"'}); });

    // dumps
    check_string("dumps basic", dumps({{text("a"), text("b")}, {text("c"), text("d")}}), "a,b\nc,d\n");
    check_string("dumps empty", dumps(CellRows{}), "");
    check_string("dumps quote comma", dumps({{text("a,b")}}), "\"a,b\"\n");
    check_string("dumps quote quote", dumps({{text("a\"b")}}), "\"a\"\"b\"\n");
    check_string("dumps quote newline", dumps({{text("a\nb")}}), "\"a\nb\"\n");
    check_string("dumps quote cr", dumps({{text("a\rb")}}), "\"a\rb\"\n");
    check_string("dumps plain", dumps({{text("plain")}}), "plain\n");
    check_string("dumps single empty", dumps({{text("")}}), "\"\"\n");
    check_string("dumps empty middle", dumps({{text("a"), text("")}}), "a,\n");
    check_string("dumps null", dumps({{text("a"), null()}}), "a,\n");
    check_string("dumps scalars",
                 dumps({{boolean(true),
                         boolean(false),
                         integer(12),
                         integer(-3),
                         number(1.5),
                         number(1.0),
                         number(std::numeric_limits<double>::infinity()),
                         number(-std::numeric_limits<double>::infinity()),
                         number(std::numeric_limits<double>::quiet_NaN())}}),
                 "true,false,12,-3,1.5,1.0,inf,-inf,nan\n");
    check_string("dumps float exponent", dumps({{number(1e20)}}), "1e+20\n");
    check_string("dumps float small", dumps({{number(1e-5)}}), "1e-05\n");
    check_string("dumps float negative", dumps({{number(-1.5)}}), "-1.5\n");
    check_string("dumps float fraction", dumps({{number(0.001)}}), "0.001\n");
    check_string(
        "dumps custom dialect", dumps({{text("a;b"), text("c")}}, WriteOptions{';', '|', "\r\n"}), "|a;b|;c\r\n");
    check_string(
        "dumps custom lineterminator", dumps({{text("a")}, {text("b")}}, WriteOptions{',', '"', "\r"}), "a\rb\r");
    check_invalid("dumps empty row", [] { (void)dumps(CellRows{{}}); });
    check_invalid("dumps bad lineterminator", [] { (void)dumps({{text("a")}}, WriteOptions{',', '"', "x"}); });
    check_invalid("dumps bad dialect", [] { (void)dumps({{text("a")}}, WriteOptions{',', ',', "\n"}); });
    check_invalid("dumps rows empty row", [] {
        const Rows rows = {Row{}};
        (void)dumps(rows);
    });
    check_invalid("dumps rows bad lineterminator", [] {
        const Rows rows = {{"a"}};
        (void)dumps(rows, WriteOptions{',', '"', "x"});
    });
    {
        const CellRows    rows       = {{text("a"), text("b")}, {text("c,d"), text("e\"f")}};
        const std::string text_value = dumps(rows);
        const Rows        back       = loads(text_value);
        check("dumps round trip size", back.size() == 2);
        check_row("dumps round trip row 1", back.at(1), "c,d|e\"f");
        check_string("dumps round trip stable",
                     dumps({{text(back.at(1).at(0)), text(back.at(1).at(1))}}),
                     text_value.substr(text_value.find('\n') + 1));
    }

    // files
    const std::filesystem::path base = std::filesystem::temp_directory_path() / "mpr_csv_test";
    std::filesystem::remove_all(base);
    std::filesystem::create_directories(base);
    {
        const std::filesystem::path path = base / "sample.csv";
        dump({{text("code"), text("name")}, {text("sh600000"), text("浦发银行")}}, path);
        const Rows rows = load(path);
        check("file load size", rows.size() == 2);
        check_row("file load row", rows.at(1), "sh600000|浦发银行");
        check_string("file bytes", read_bytes(path), "code,name\nsh600000," + std::string("浦发银行") + "\n");
    }
    {
        const Rows rows = loads("a,b\n");
        check_string("dumps rows", dumps(rows), "a,b\n");
        const std::filesystem::path path = base / "rows.csv";
        dump(rows, path);
        check_string("dump rows", read_bytes(path), "a,b\n");
    }
    {
        const std::filesystem::path path = base / "crlf.csv";
        dump({{text("a")}, {text("b")}}, path, WriteOptions{',', '"', "\r\n"});
        check_string("file crlf", read_bytes(path), "a\r\nb\r\n");
    }
    {
        const std::filesystem::path path = base / "bom.csv";
        std::ofstream               stream(path, std::ios::binary);
        stream << "\xEF\xBB\xBF"
                  "a,b\n";
        stream.close();
        const Rows rows = load(path);
        check_row("file bom", rows.at(0), "a|b");
    }
    {
        const std::filesystem::path path = base / "bad.csv";
        std::ofstream               stream(path, std::ios::binary);
        stream << "a,b\n\"c";
        stream.close();
        try {
            (void)load(path);
            ++failures;
            std::cout << "FAIL file error (没有抛错)\n";
        } catch (const Error &error) {
            const std::string message = error.what();
            check("file error line", error.line() == 2);
            check("file error path", message.find(path.string()) != std::string::npos);
        }
    }
    try {
        (void)load(base / "missing.csv");
        ++failures;
        std::cout << "FAIL file missing (没有抛错)\n";
    } catch (const std::runtime_error &) {
        std::cout << "ok   file missing\n";
    }
    check_runtime("file dump missing dir", [&] { (void)dump({{text("a")}}, base / "missing" / "out.csv"); });

    // zero copy
    {
        const std::string data = "code,close\nsh600000,10.5\n";
        struct Bar {
            std::string_view code;
            double           close;
        };
        const Table<Bar> table = loads_into<Bar>(
            data,
            [](std::span<const std::string_view> fields) { return Bar{fields[0], std::stod(std::string(fields[1]))}; },
            IntoOptions{',', '"', true});
        check("into size", table.rows().size() == 1);
        check_string("into code", std::string(table.rows().at(0).code), "sh600000");
        check("into close", table.rows().at(0).close == 10.5);
        const char *begin = data.data();
        const char *end   = data.data() + data.size();
        check("into zero copy", table.rows().at(0).code.data() >= begin && table.rows().at(0).code.data() < end);
    }
    {
        const std::string             data  = "\"a\"\"b\",c\n";
        const Table<std::string_view> table = loads_into<std::string_view>(
            data, [](std::span<const std::string_view> fields) { return fields[0]; });
        check_string("into escaped", std::string(table.rows().at(0)), "a\"b");
        const char *begin = data.data();
        const char *end   = data.data() + data.size();
        check("into escaped copied", table.rows().at(0).data() < begin || table.rows().at(0).data() >= end);
    }
    check("into empty", loads_into<int>("", [](std::span<const std::string_view>) { return 1; }).rows().empty());
    {
        const std::string             data  = "\n\na,b\nc,d";
        const Table<std::string_view> table = loads_into<std::string_view>(
            data, [](std::span<const std::string_view> fields) { return fields[0]; });
        check("into blank lines and tail", table.rows().size() == 2);
        check_string("into blank lines first", std::string(table.rows().at(0)), "a");
    }
    check("into header only",
          loads_into<int>(
              "a,b\n", [](std::span<const std::string_view>) { return 1; }, IntoOptions{',', '"', true})
              .rows()
              .empty());
    {
        const std::string             data  = "\xEF\xBB\xBF"
                                              "a,b\n";
        const Table<std::string_view> table = loads_into<std::string_view>(
            data, [](std::span<const std::string_view> fields) { return fields[0]; });
        check_string("into bom", std::string(table.rows().at(0)), "a");
    }
    check_csv_error("into parse error", 1, [] {
        (void)loads_into<int>("\"c", [](std::span<const std::string_view>) { return 1; });
    });
    check_invalid("into bad dialect", [] {
        (void)loads_into<int>(
            "a", [](std::span<const std::string_view>) { return 1; }, IntoOptions{static_cast<char>(0x80), '"', false});
    });
    {
        try {
            (void)loads_into<int>(
                "a\nb\n",
                [](std::span<const std::string_view>) -> int { throw std::runtime_error("bad"); },
                IntoOptions{',', '"', true});
            ++failures;
            std::cout << "FAIL into factory error (没有抛错)\n";
        } catch (const Error &error) {
            check("into factory error line", error.line() == 2);
            check("into factory error message", std::string(error.what()).find("构造行对象失败") != std::string::npos);
        }
    }
    {
        try {
            (void)loads_into<int>("a\n", [](std::span<const std::string_view>) -> int { throw Error(7, "自定义"); });
            ++failures;
            std::cout << "FAIL into rethrow (没有抛错)\n";
        } catch (const Error &error) {
            check("into rethrow line", error.line() == 7);
            check("into rethrow message", error.raw_message() == "自定义");
        }
    }
    {
        const std::filesystem::path path = base / "into.csv";
        std::ofstream               stream(path, std::ios::binary);
        stream << "a,b\nc,d\n";
        stream.close();
        const Table<std::string_view> table = load_into<std::string_view>(
            path, [](std::span<const std::string_view> fields) { return fields[0]; });
        check_string("file into", std::string(table.rows().at(1)), "c");
    }
    try {
        (void)load_into<int>(base / "bad.csv", [](std::span<const std::string_view>) { return 1; });
        ++failures;
        std::cout << "FAIL file into error (没有抛错)\n";
    } catch (const Error &error) {
        check("file into error line", error.line() == 2);
        check("file into error path", std::string(error.what()).find((base / "bad.csv").string()) != std::string::npos);
    }
    try {
        (void)load_into<int>(base / "missing.csv", [](std::span<const std::string_view>) { return 1; });
        ++failures;
        std::cout << "FAIL file into missing (没有抛错)\n";
    } catch (const std::runtime_error &) {
        std::cout << "ok   file into missing\n";
    }
    std::filesystem::remove_all(base);

    if (failures != 0) {
        std::cerr << failures << " 项失败\n";
        return 1;
    }
    std::cout << "全部通过\n";
    return 0;
}
