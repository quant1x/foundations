// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <functional>
#include <memory>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <variant>
#include <vector>

namespace mpr::csv {

    /// 解析失败, 带 1 起算的行号。
    class Error : public std::runtime_error {
    public:
        Error(std::size_t line, const std::string &message);

        /// 1 起算的行号; 0 表示没有行号。
        [[nodiscard]] std::size_t line() const noexcept;

        /// 未带行号前缀的失败原因。
        [[nodiscard]] const std::string &raw_message() const noexcept;

    private:
        std::size_t line_;
        std::string raw_message_;
    };

    /// 读取方言。
    struct ReadOptions {
        char delimiter = ',';  ///< 字段分隔符
        char quotechar = '"';  ///< 引号字符
    };

    /// 写出行方。
    struct WriteOptions {
        char        delimiter      = ',';   ///< 字段分隔符
        char        quotechar      = '"';   ///< 引号字符
        std::string lineterminator = "\n";  ///< 记录行尾
    };

    /// 零拷贝读取选项。
    struct IntoOptions {
        char delimiter = ',';    ///< 字段分隔符
        char quotechar = '"';    ///< 引号字符
        bool header    = false;  ///< 是否跳过第一条记录
    };

    /// 一条记录: 字段是原样的字符串。
    using Row = std::vector<std::string>;

    /// 记录表。
    using Rows = std::vector<Row>;

    /// 写出单元格: 空值 / 布尔 / 整数 / 浮点 / 字符串。
    using Cell = std::variant<std::nullptr_t, bool, std::int64_t, double, std::string>;

    /// 写出记录。
    using CellRow = std::vector<Cell>;

    /// 写出记录表。
    using CellRows = std::vector<CellRow>;

    /// 解析 CSV 文本。
    ///
    /// @param text CSV 全文; 接受 LF / CRLF / CR 行尾与开头的 UTF-8 BOM
    /// @param options 读取方言
    /// @return 记录表; 空文本与完全空行不产生记录
    /// @throws Error 引号未闭合、引号闭合后有多余字符、未加引号的字段里出现引号
    /// @throws std::invalid_argument delimiter / quotechar 不合法
    Rows loads(std::string_view text, const ReadOptions &options = {});

    /// 读取 CSV 文件, 按 UTF-8 字节解析。
    ///
    /// @param path 文件路径
    /// @param options 读取方言
    /// @return 记录表
    /// @throws std::runtime_error 文件不可读, 消息带路径
    /// @throws Error 解析失败, 消息带路径与行号
    Rows load(const std::filesystem::path &path, const ReadOptions &options = {});

    /// 格式化 CSV 文本。
    ///
    /// @param rows 记录表; 每条记录至少一个字段
    /// @param options 写出行方
    /// @return CSV 文本; 空记录表返回空串
    /// @throws std::invalid_argument 记录为空或方言不合法
    std::string dumps(const CellRows &rows, const WriteOptions &options = {});

    /// 格式化文本记录。
    ///
    /// @param rows 记录表; 字段按原样写出
    /// @param options 写出行方
    /// @return CSV 文本; 空记录表返回空串
    /// @throws std::invalid_argument 记录为空或方言不合法
    std::string dumps(const Rows &rows, const WriteOptions &options = {});

    /// 写出 CSV 文件: UTF-8、无 BOM, 行尾由 lineterminator 决定。
    ///
    /// @param rows 记录表
    /// @param path 目标路径; 父目录必须已存在
    /// @param options 写出行方
    /// @throws std::runtime_error 目录不存在或不可写
    /// @throws std::invalid_argument 记录为空或方言不合法
    void dump(const CellRows &rows, const std::filesystem::path &path, const WriteOptions &options = {});

    /// 写出文本记录。
    ///
    /// @param rows 记录表; 字段按原样写出
    /// @param path 目标路径; 父目录必须已存在
    /// @param options 写出行方
    /// @throws std::runtime_error 目录不存在或不可写
    /// @throws std::invalid_argument 记录为空或方言不合法
    void dump(const Rows &rows, const std::filesystem::path &path, const WriteOptions &options = {});

    namespace detail {

        /// 零拷贝视图的保活存储: 文件字节与转义字段的副本。
        struct Storage {
            std::string             input;    ///< load_into 读入的文件字节
            std::deque<std::string> escaped;  ///< 含转义的字段副本; deque 保证引用稳定
        };

        /// 逐条解析并回调; 字段视图在回调期间与 storage 存活期间有效。
        void parse_into(std::string_view                                                               data,
                        char                                                                           delimiter,
                        char                                                                           quotechar,
                        bool                                                                           header,
                        Storage                                                                       &storage,
                        const std::function<void(std::size_t, const std::vector<std::string_view> &)> &on_row);

        /// 按二进制读入整个文件。
        std::string read_file(const std::filesystem::path &path);

    }  // namespace detail

    /// 零拷贝读取结果: 行对象加上字段视图的保活存储。
    template <typename T>
    class Table {
    public:
        Table() = default;

        Table(std::vector<T> rows, std::shared_ptr<void> keepalive)
            : rows_(std::move(rows)), keepalive_(std::move(keepalive)) {}

        /// 行对象表。
        [[nodiscard]] std::vector<T> &rows() noexcept { return rows_; }

        /// 行对象表。
        [[nodiscard]] const std::vector<T> &rows() const noexcept { return rows_; }

    private:
        std::vector<T>        rows_;
        std::shared_ptr<void> keepalive_;
    };

    namespace detail {

        template <typename T, typename Factory>
        std::vector<T>
        build_rows(std::string_view data, Factory &factory, const IntoOptions &options, Storage &storage) {
            std::vector<T> rows;
            rows.reserve(data.size() / 48 + 1);
            parse_into(data,
                       options.delimiter,
                       options.quotechar,
                       options.header,
                       storage,
                       [&](std::size_t line, const std::vector<std::string_view> &fields) {
                           try {
                               rows.push_back(std::invoke(factory, std::span<const std::string_view>(fields)));
                           } catch (const Error &) {
                               throw;
                           } catch (const std::exception &error) {
                               throw Error(line, std::string("构造行对象失败: ") + error.what());
                           }
                       });
            return rows;
        }

    }  // namespace detail

    /// 零拷贝解析: 字段以 std::string_view 交给工厂, 直接构造行对象。
    ///
    /// 无转义字段指向输入 buffer, 输入在返回的 Table 与行对象存活期间不能释放; 含 `""`
    /// 的字段复制一次, 由返回的 Table 持有。工厂签名为 `T(std::span<const std::string_view>)`。
    ///
    /// @tparam T 行对象类型
    /// @param data CSV 字节流
    /// @param factory 行工厂
    /// @param options 读取选项
    /// @return 行对象表与保活存储
    /// @throws Error 解析失败或工厂抛异常, 消息带行号
    /// @throws std::invalid_argument 方言不合法
    template <typename T, typename Factory>
    Table<T> loads_into(std::string_view data, Factory &&factory, const IntoOptions &options = {}) {
        auto           storage = std::make_shared<detail::Storage>();
        std::vector<T> rows    = detail::build_rows<T>(data, factory, options, *storage);
        return Table<T>(std::move(rows), std::move(storage));
    }

    /// 零拷贝读取文件: 文件字节由返回的 Table 持有。
    ///
    /// @tparam T 行对象类型
    /// @param path 文件路径
    /// @param factory 行工厂
    /// @param options 读取选项
    /// @return 行对象表与保活存储
    /// @throws std::runtime_error 文件不可读, 消息带路径
    /// @throws Error 解析失败或工厂抛异常, 消息带路径与行号
    /// @throws std::invalid_argument 方言不合法
    template <typename T, typename Factory>
    Table<T> load_into(const std::filesystem::path &path, Factory &&factory, const IntoOptions &options = {}) {
        auto storage   = std::make_shared<detail::Storage>();
        storage->input = detail::read_file(path);
        try {
            std::vector<T> rows = detail::build_rows<T>(storage->input, factory, options, *storage);
            return Table<T>(std::move(rows), std::move(storage));
        } catch (const Error &error) {
            throw Error(error.line(), path.string() + ": " + error.raw_message());
        }
    }

}  // namespace mpr::csv
