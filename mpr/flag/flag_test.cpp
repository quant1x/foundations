// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include "mpr/flag/flag.hpp"

using mpr::flag::Flag;
using mpr::flag::FlagError;
using mpr::flag::FlagSet;
using mpr::flag::HelpRequested;
using mpr::flag::unquote_usage;
using mpr::flag::Value;

namespace {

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

    std::pair<std::string, std::string> error_case(const std::vector<std::string> &args) {
        FlagSet            fs("demo");
        std::ostringstream out;
        fs.set_output(out);
        fs.bool_flag("v", false, "verbose");
        fs.int_flag("n", 0, "count");
        try {
            fs.parse(args);
        } catch (const FlagError &error) {
            return {error.what(), out.str()};
        }
        return {"", out.str()};
    }

    class CsvValue : public Value {
    public:
        [[nodiscard]] std::string string() const override {
            std::string out;
            for (std::size_t index = 0; index < items.size(); ++index) {
                if (index != 0) {
                    out.push_back(',');
                }
                out += items[index];
            }
            return out;
        }

        void set(std::string_view text) override {
            items.clear();
            std::size_t start = 0;
            while (start <= text.size()) {
                const auto end = text.find(',', start);
                items.emplace_back(text.substr(start, end - start));
                if (end == std::string_view::npos) {
                    break;
                }
                start = end + 1;
            }
        }

        [[nodiscard]] std::string_view type_name() const override { return "csv"; }

        std::vector<std::string> items;
    };

    void test_basic_forms() {
        FlagSet fs("demo");
        auto    verbose = fs.bool_flag("v", false, "verbose");
        auto    count   = fs.int_flag("n", 0, "count");
        auto    name    = fs.string_flag("s", "", "name");
        fs.parse({"-v", "-n", "3", "--s=x"});
        check("基本解析", verbose.get() && count.get() == 3 && name.get() == "x");
        check("parsed", fs.parsed());
        check("nflag", fs.nflag() == 3);
        check("args 为空", fs.args().empty() && fs.narg() == 0);
    }

    void test_repeated_flag() {
        FlagSet fs("demo");
        auto    count = fs.int_flag("n", 0, "count");
        fs.parse({"-n=-5", "--n=7"});
        check("重复 flag 后者覆盖", count.get() == 7 && fs.nflag() == 1);
    }

    void test_equals_value() {
        FlagSet fs("demo");
        auto    name = fs.string_flag("s", "", "name");
        fs.parse({"-s=a=b"});
        check("等号后的值可含等号", name.get() == "a=b");
        fs.parse({"-s="});
        check("等号后可为空", name.get().empty());
    }

    void test_bool_forms() {
        FlagSet fs("demo");
        auto    verbose = fs.bool_flag("v", false, "verbose");
        fs.parse({"-v=false", "rest"});
        check("布尔显式取假", !verbose.get());
        check("布尔显式取值后继续解析", fs.args() == std::vector<std::string>{"rest"});

        fs.parse({"--v=1"});
        check("布尔取 1", verbose.get());

        fs.parse({"-v", "false"});
        check("布尔不消费下一个参数", verbose.get());
        check("布尔后的 false 是位置参数", fs.args() == std::vector<std::string>{"false"});
    }

    void test_next_argument() {
        FlagSet fs("demo");
        auto    count = fs.int_flag("n", 0, "count");
        fs.parse({"-n", "-5"});
        check("非布尔取下一个参数", count.get() == -5);
    }

    void test_stop_conditions() {
        FlagSet fs("demo");
        auto    verbose = fs.bool_flag("v", false, "verbose");
        fs.parse({"run", "-v"});
        check("首个非 flag 参数即停止", !verbose.get());
        check("停止后保留剩余参数", fs.args() == std::vector<std::string>{"run", "-v"});

        fs.parse({"-v", "--", "-v"});
        check("-- 终止解析", verbose.get());
        check("-- 自身不保留", fs.args() == std::vector<std::string>{"-v"});

        fs.parse({"--"});
        check("仅 -- 时剩余为空", fs.args().empty());

        fs.parse({"-"});
        check("单个 - 是位置参数", fs.args() == std::vector<std::string>{"-"});

        fs.parse({"a", "b"});
        check("位置参数", fs.args() == std::vector<std::string>{"a", "b"});
        check("arg 下标", fs.arg(1) == "b" && fs.narg() == 2);
    }

    void test_errors() {
        auto [message, output] = error_case({"-z"});
        check("未定义 flag", message == "flag provided but not defined: -z", message);
        check("错误后打印 usage", output.rfind("flag provided but not defined: -z\nUsage of demo:\n", 0) == 0, output);

        check("三连字符", error_case({"---x"}).first == "bad flag syntax: ---x");
        check("等号开头", error_case({"--=x"}).first == "bad flag syntax: --=x");
        check("单横线后等号", error_case({"-=x"}).first == "bad flag syntax: -=x");
        check("缺少取值", error_case({"-n"}).first == "flag needs an argument: -n");
        check("负数按 flag 名处理", error_case({"-n", "1", "-5"}).first == "flag provided but not defined: -5");
        check("布尔取值报错", error_case({"-v=maybe"}).first == "invalid boolean value \"maybe\" for -v: parse error");
    }

    void test_help() {
        FlagSet            fs("demo");
        std::ostringstream out;
        fs.set_output(out);
        fs.bool_flag("v", false, "verbose");
        try {
            fs.parse({"-h"});
            check("-h 抛 HelpRequested", false, "未抛出");
        } catch (const HelpRequested &) {
            check("-h 抛 HelpRequested", true);
        }
        check("-h 打印 usage", out.str() == "Usage of demo:\n  -v\tverbose\n", out.str());

        FlagSet            fs2("demo");
        std::ostringstream out2;
        fs2.set_output(out2);
        try {
            fs2.parse({"--help"});
            check("--help 触发帮助", false, "未抛出");
        } catch (const HelpRequested &) {
            check("--help 触发帮助", out2.str().rfind("Usage of demo:\n", 0) == 0);
        }
    }

    void test_custom_h() {
        FlagSet fs("demo");
        auto    host = fs.string_flag("h", "", "host");
        fs.parse({"-h", "example"});
        check("自定义 -h 覆盖内建帮助", host.get() == "example");
    }

    void test_integers() {
        const std::vector<std::pair<std::string, std::int64_t>> cases = {
            {"10", 10},
            {"+10", 10},
            {"-10", -10},
            {"0x10", 16},
            {"0X10", 16},
            {"0b101", 5},
            {"0o17", 15},
            {"017", 15},
            {"0", 0},
            {"0_7", 7},
            {"1_000", 1000},
            {"0x_10", 16},
        };
        for (const auto &[text, expected] : cases) {
            FlagSet fs("demo");
            auto    count = fs.int_flag("n", 0, "count");
            fs.parse({"-n=" + text});
            check("整数 " + text, count.get() == expected, std::to_string(count.get()));
        }

        for (const std::string &text : {"", "abc", "08", "1_", "_1", "1__0", "0x"}) {
            FlagSet            fs("demo");
            std::ostringstream out;
            fs.set_output(out);
            fs.int_flag("n", 0, "count");
            try {
                fs.parse({"-n=" + text});
                check("非法整数 " + text, false, "未报错");
            } catch (const FlagError &error) {
                check("非法整数 " + text,
                      std::string(error.what()) == "invalid value \"" + text + "\" for flag -n: parse error",
                      error.what());
            }
        }

        for (const std::string &text : {"9223372036854775808", "-9223372036854775809"}) {
            FlagSet            fs("demo");
            std::ostringstream out;
            fs.set_output(out);
            fs.int_flag("n", 0, "count");
            try {
                fs.parse({"-n=" + text});
                check("整数越界 " + text, false, "未报错");
            } catch (const FlagError &error) {
                check("整数越界 " + text,
                      std::string(error.what()) == "invalid value \"" + text + "\" for flag -n: value out of range",
                      error.what());
            }
        }

        FlagSet fs("demo");
        auto    count = fs.int_flag("n", 0, "count");
        fs.parse({"-n=-9223372036854775808"});
        check("int64 下界可取", count.get() == std::numeric_limits<std::int64_t>::min());
    }

    void test_floats() {
        const std::vector<std::pair<std::string, double>> cases = {
            {"3.5", 3.5},
            {"1e3", 1000.0},
            {"-2.25", -2.25},
            {".5", 0.5},
            {"5.", 5.0},
            {"1_0.5", 10.5},
            {"1e1_0", 1e10},
            {"0x1p-2", 0.25},
            {"0x1p0", 1.0},
            {"0x_1p0", 1.0},
            {"0x1p1_0", 1024.0},
            {"0x.8p0", 0.5},
            {"0x1.p0", 1.0},
            {"0x1.8p3", 12.0},
            {"Inf", std::numeric_limits<double>::infinity()},
            {"+Inf", std::numeric_limits<double>::infinity()},
            {"-Infinity", -std::numeric_limits<double>::infinity()},
        };
        for (const auto &[text, expected] : cases) {
            FlagSet fs("demo");
            auto    rate = fs.float_flag("r", 0.0, "rate");
            fs.parse({"-r", text});
            check("浮点 " + text, rate.get() == expected, std::to_string(rate.get()));
        }

        FlagSet fs("demo");
        auto    rate = fs.float_flag("r", 0.0, "rate");
        fs.parse({"-r=NaN"});
        check("浮点 NaN", std::isnan(rate.get()));

        for (const std::string &text :
             {"",       "1.2.3", "1e",   " 1",    "abc",    "1_.5",   "1._5", "1_e10", "_1.0",  "1.0_",
              "1__0.5", "+NaN",  "-NaN", "0x1.8", "0x1_p0", "0x1p_0", "0x1p", "0x.p0", "0x1p+", "0x1p1_"}) {
            FlagSet            bad("demo");
            std::ostringstream out;
            bad.set_output(out);
            bad.float_flag("r", 0.0, "rate");
            try {
                bad.parse({"-r=" + text});
                check("非法浮点 " + text, false, "未报错");
            } catch (const FlagError &error) {
                check("非法浮点 " + text,
                      std::string(error.what()) == "invalid value \"" + text + "\" for flag -r: parse error",
                      error.what());
            }
        }

        for (const std::string &text : {"1e400", "0x1p99999"}) {
            FlagSet            bad("demo");
            std::ostringstream out;
            bad.set_output(out);
            bad.float_flag("r", 0.0, "rate");
            try {
                bad.parse({"-r=" + text});
                check("浮点溢出 " + text, false, "未报错");
            } catch (const FlagError &error) {
                check("浮点溢出 " + text,
                      std::string(error.what()) == "invalid value \"" + text + "\" for flag -r: value out of range",
                      error.what());
            }
        }
    }

    void test_usage() {
        FlagSet fs("demo");
        fs.bool_flag("v", false, "verbose");
        fs.int_flag("count", 3, "how many");
        fs.string_flag("name", "", "who");
        fs.float_flag("rate", 0.5, "rate `ratio`");
        fs.string_flag("tag", "x", "tag");
        std::ostringstream out;
        fs.set_output(out);
        fs.print_defaults();
        const std::string expected = "  -count int\n"
                                     "    \thow many (default 3)\n"
                                     "  -name string\n"
                                     "    \twho\n"
                                     "  -rate ratio\n"
                                     "    \trate ratio (default 0.5)\n"
                                     "  -tag string\n"
                                     "    \ttag (default \"x\")\n"
                                     "  -v\tverbose\n";
        check("usage 版式", out.str() == expected, out.str());
    }

    void test_bool_default() {
        FlagSet fs("demo");
        fs.bool_flag("on", true, "enabled");
        std::ostringstream out;
        fs.set_output(out);
        fs.print_defaults();
        check("布尔默认值", out.str() == "  -on\n    \tenabled (default true)\n", out.str());
    }

    void test_duplicate_registration() {
        FlagSet fs("demo");
        fs.int_flag("n", 0, "count");
        try {
            fs.string_flag("n", "", "name");
            check("重名注册报错", false, "未抛出");
        } catch (const std::invalid_argument &error) {
            check("重名注册报错", std::string(error.what()) == "demo flag redefined: n", error.what());
        }
    }

    void test_visit_and_set() {
        FlagSet fs("demo");
        auto    count = fs.int_flag("n", 0, "count");
        fs.bool_flag("v", false, "verbose");
        fs.parse({"-v"});

        std::vector<std::string> visited;
        fs.visit([&](const Flag &flag) { visited.push_back(flag.name); });
        check("visit 只列已设置项", visited == std::vector<std::string>{"v"});

        std::vector<std::string> all;
        fs.visit_all([&](const Flag &flag) { all.push_back(flag.name); });
        check("visit_all 升序列全量", all == std::vector<std::string>{"n", "v"});

        fs.set("n", "7");
        check("programmatic set", count.get() == 7 && fs.nflag() == 2);
        try {
            fs.set("x", "1");
            check("set 未定义 flag", false, "未抛出");
        } catch (const FlagError &error) {
            check("set 未定义 flag", std::string(error.what()) == "no such flag -x", error.what());
        }
    }

    void test_custom_value() {
        FlagSet fs("demo");
        auto    csv = std::make_shared<CsvValue>();
        fs.var(csv, "csv", "comma separated");
        fs.parse({"-csv", "a,b", "-csv=c"});
        check("自定义 Value", csv->items == std::vector<std::string>{"c"});
    }

    void test_func() {
        FlagSet                  fs("demo");
        std::vector<std::string> seen;
        fs.func("f", "callback", [&](std::string_view text) { seen.emplace_back(text); });
        fs.parse({"-f", "a", "-f=b"});
        check("func 每次调用", seen == std::vector<std::string>{"a", "b"});

        FlagSet            bad("demo");
        std::ostringstream out;
        bad.set_output(out);
        bad.func("f", "callback", [](std::string_view) { throw FlagError("nope"); });
        try {
            bad.parse({"-f", "x"});
            check("func 报错透传", false, "未抛出");
        } catch (const FlagError &error) {
            check("func 报错透传", std::string(error.what()) == "invalid value \"x\" for flag -f: nope", error.what());
        }
    }

    void test_default_snapshot() {
        FlagSet fs("demo");
        auto    count = fs.int_flag("n", 0, "count");
        fs.parse({"-n", "3"});
        check("default 保留注册时快照", fs.lookup("n")->default_value == "0");
        check("句柄读到解析后的值", count.get() == 3 && fs.lookup("n")->value->string() == "3");
    }

    void test_unquote_usage() {
        FlagSet fs("demo");
        fs.string_flag("file", "", "read `path` now");
        auto [placeholder, usage] = unquote_usage(*fs.lookup("file"));
        check("反引号占位名", placeholder == "path" && usage == "read path now");

        FlagSet fs2("demo");
        fs2.string_flag("file", "", "read `path now");
        auto [placeholder2, usage2] = unquote_usage(*fs2.lookup("file"));
        check("单个反引号退回类型名", placeholder2 == "string" && usage2 == "read `path now");
    }

    void test_float_format() {
        check("浮点格式 3", mpr::flag::FloatFlag(3.0).string() == "3");
        check("浮点格式 0.5", mpr::flag::FloatFlag(0.5).string() == "0.5");
        check("浮点格式 1e20", mpr::flag::FloatFlag(1e20).string() == "1e+20", mpr::flag::FloatFlag(1e20).string());
        check("浮点格式 1e-5", mpr::flag::FloatFlag(1e-5).string() == "1e-05", mpr::flag::FloatFlag(1e-5).string());
        check("浮点格式 -0", mpr::flag::FloatFlag(-0.0).string() == "-0");
        check("浮点格式 inf", mpr::flag::FloatFlag(std::numeric_limits<double>::infinity()).string() == "+Inf");
        check("浮点格式 nan", mpr::flag::FloatFlag(std::numeric_limits<double>::quiet_NaN()).string() == "NaN");
    }

}  // namespace

int main() {
    test_basic_forms();
    test_repeated_flag();
    test_equals_value();
    test_bool_forms();
    test_next_argument();
    test_stop_conditions();
    test_errors();
    test_help();
    test_custom_h();
    test_integers();
    test_floats();
    test_usage();
    test_bool_default();
    test_duplicate_registration();
    test_visit_and_set();
    test_custom_value();
    test_func();
    test_default_snapshot();
    test_unquote_usage();
    test_float_format();

    std::cout << '\n';
    if (failures != 0) {
        std::cout << "FAILED: " << failures << " checks\n";
        return 1;
    }
    std::cout << "all checks passed\n";
    return 0;
}
