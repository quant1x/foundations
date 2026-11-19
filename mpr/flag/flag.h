// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <ostream>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mpr::flag {

    /// 参数出错时的处理方式, 对应 Python 的 ErrorHandling。
    enum class ErrorHandling {
        CONTINUE_ON_ERROR,
        EXIT_ON_ERROR,
        PANIC_ON_ERROR,
    };

    /// 解析失败。
    class FlagError : public std::runtime_error {
    public:
        explicit FlagError(const std::string &message);
    };

    /// `-h` / `-help` 请求帮助: usage 已打印。
    class HelpRequested : public FlagError {
    public:
        HelpRequested();
    };

    /// flag 取值的统一接口, 对应 Go 的 flag.Value。
    class Value {
    public:
        virtual ~Value() = default;

        /// 当前值的字符串形式。
        [[nodiscard]] virtual std::string string() const = 0;

        /// 解析并写入取值; 非法输入抛 FlagError。
        virtual void set(std::string_view text) = 0;

        /// 是否布尔 flag: 为真时省略值即取 true, 不再消费下一个参数。
        [[nodiscard]] virtual bool is_bool_flag() const { return false; }

        /// 零值的字符串形式, 用于决定 usage 里是否打印 (default ...)。
        [[nodiscard]] virtual std::string zero_string() const { return {}; }

        /// usage 里未用反引号指定占位名时展示的类型名。
        [[nodiscard]] virtual std::string_view type_name() const { return "value"; }

        /// 默认值是否按字符串加引号展示。
        [[nodiscard]] virtual bool quotes_default() const { return false; }
    };

    /// 布尔 flag 的句柄; 拷贝共享同一份取值。
    class BoolFlag : public Value {
    public:
        explicit BoolFlag(bool value);

        [[nodiscard]] bool get() const;

        [[nodiscard]] std::string      string() const override;
        void                           set(std::string_view text) override;
        [[nodiscard]] bool             is_bool_flag() const override;
        [[nodiscard]] std::string      zero_string() const override;
        [[nodiscard]] std::string_view type_name() const override;

    private:
        std::shared_ptr<bool> value_;
    };

    /// 字符串 flag 的句柄; 拷贝共享同一份取值。
    class StringFlag : public Value {
    public:
        explicit StringFlag(std::string value);

        [[nodiscard]] std::string get() const;

        [[nodiscard]] std::string      string() const override;
        void                           set(std::string_view text) override;
        [[nodiscard]] std::string_view type_name() const override;
        [[nodiscard]] bool             quotes_default() const override;

    private:
        std::shared_ptr<std::string> value_;
    };

    /// 整数 flag 的句柄(int64 口径); 拷贝共享同一份取值。
    class IntFlag : public Value {
    public:
        explicit IntFlag(std::int64_t value);

        [[nodiscard]] std::int64_t get() const;

        [[nodiscard]] std::string      string() const override;
        void                           set(std::string_view text) override;
        [[nodiscard]] std::string      zero_string() const override;
        [[nodiscard]] std::string_view type_name() const override;

    private:
        std::shared_ptr<std::int64_t> value_;
    };

    /// 浮点 flag 的句柄(float64 口径); 拷贝共享同一份取值。
    class FloatFlag : public Value {
    public:
        explicit FloatFlag(double value);

        [[nodiscard]] double get() const;

        [[nodiscard]] std::string      string() const override;
        void                           set(std::string_view text) override;
        [[nodiscard]] std::string      zero_string() const override;
        [[nodiscard]] std::string_view type_name() const override;

    private:
        std::shared_ptr<double> value_;
    };

    /// 把取值直接交给回调的 flag; 不保存状态。
    class FuncFlag : public Value {
    public:
        explicit FuncFlag(std::function<void(std::string_view)> callback);

        [[nodiscard]] std::string string() const override;
        void                      set(std::string_view text) override;

    private:
        std::shared_ptr<std::function<void(std::string_view)>> callback_;
    };

    /// 注册到 FlagSet 的一项 flag。
    struct Flag {
        std::string            name;
        std::string            usage;
        std::shared_ptr<Value> value;
        std::string            default_value;
    };

    /// 一组 flag 及其解析状态, 对应 Go 的 flag.FlagSet。
    class FlagSet {
    public:
        explicit FlagSet(std::string name = "", ErrorHandling error_handling = ErrorHandling::CONTINUE_ON_ERROR);

        [[nodiscard]] const std::string              &name() const;
        [[nodiscard]] bool                            parsed() const;
        [[nodiscard]] std::size_t                     nflag() const;
        [[nodiscard]] std::size_t                     narg() const;
        [[nodiscard]] const std::vector<std::string> &args() const;
        [[nodiscard]] const std::string              &arg(std::size_t index) const;

        [[nodiscard]] std::ostream &output() const;
        void                        set_output(std::ostream &output);

        [[nodiscard]] const Flag *lookup(const std::string &name) const;
        void                      set(const std::string &name, const std::string &value);
        void                      visit_all(const std::function<void(const Flag &)> &visit) const;
        void                      visit(const std::function<void(const Flag &)> &visit) const;

        BoolFlag   bool_flag(const std::string &name, bool default_value, const std::string &usage);
        StringFlag string_flag(const std::string &name, const std::string &default_value, const std::string &usage);
        IntFlag    int_flag(const std::string &name, std::int64_t default_value, const std::string &usage);
        FloatFlag  float_flag(const std::string &name, double default_value, const std::string &usage);
        FuncFlag
        func(const std::string &name, const std::string &usage, std::function<void(std::string_view)> callback);

        std::shared_ptr<Value> var(std::shared_ptr<Value> value, const std::string &name, const std::string &usage);

        void parse(const std::vector<std::string> &args);
        void parse(int argc, char *argv[]);

        void usage();
        void print_defaults();

    private:
        FlagError fail(const std::string &message);
        bool      parse_one();

        std::string                 name_;
        ErrorHandling               error_handling_;
        std::ostream               *output_;
        std::map<std::string, Flag> formal_;
        std::set<std::string>       actual_;
        std::vector<std::string>    args_;
        bool                        parsed_ = false;
    };

    /// 取出 usage 里反引号包住的占位名, 对应 Go 的 UnquoteUsage。
    std::pair<std::string, std::string> unquote_usage(const Flag &flag);

}  // namespace mpr::flag
