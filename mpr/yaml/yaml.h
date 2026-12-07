// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <variant>
#include <vector>

namespace mpr::yaml {

    /// 错误类别, 与 Python 的 YamlError / YamlUnsupportedError 对应。
    enum class ErrorKind {
        syntax,       ///< 语法错误
        unsupported,  ///< 写法合法但本轮未实现
    };

    /// 解析失败, 带 1 起算的行号。
    class Error : public std::runtime_error {
    public:
        Error(ErrorKind kind, std::size_t line, const std::string &message);

        /// 错误类别。
        [[nodiscard]] ErrorKind kind() const noexcept;

        /// 1 起算的行号。
        [[nodiscard]] std::size_t line() const noexcept;

        /// 未带行号前缀的失败原因。
        [[nodiscard]] const std::string &raw_message() const noexcept;

    private:
        ErrorKind   kind_;
        std::size_t line_;
        std::string raw_message_;
    };

    struct Mapping;
    struct Sequence;

    /// 日历日期: `YYYY-MM-DD` 标量, 与 Python 的 `datetime.date` 对应。
    struct Date {
        std::int32_t  year  = 0;  ///< 年 (1–9999)
        std::uint32_t month = 0;  ///< 月 (1–12)
        std::uint32_t day   = 0;  ///< 日 (1–31)

        /// 按 `YYYY-MM-DD` 输出。
        [[nodiscard]] std::string text() const;
    };

    /// 两个日期是否相同。
    bool operator==(const Date &left, const Date &right);

    /// 节点值: 标量、映射或序列。
    ///
    /// 映射 / 序列用 `shared_ptr` 承载, 便于递归与共享子树; 文档格式只读, 不提供深拷贝。
    struct Value {
        using Data = std::variant<std::nullptr_t,
                                  bool,
                                  std::int64_t,
                                  double,
                                  Date,
                                  std::string,
                                  std::shared_ptr<Mapping>,
                                  std::shared_ptr<Sequence>>;

        Data        data{nullptr};  ///< 节点数据
        std::string trailing;       ///< 根标量首行的行尾注释 (含 `#`)

        Value() = default;
        Value(std::nullptr_t) {}  ///< NOLINT: 隐式构造空值
        Value(bool value) : data(value) {}
        Value(std::int64_t value) : data(value) {}
        Value(double value) : data(value) {}
        Value(Date value) : data(value) {}
        Value(std::string value) : data(std::move(value)) {}
        Value(std::shared_ptr<Mapping> value) : data(std::move(value)) {}
        Value(std::shared_ptr<Sequence> value) : data(std::move(value)) {}
    };

    /// 映射条目: 键、值与绑定的注释。
    struct MappingEntry {
        std::string              key;       ///< 键
        Value                    value;     ///< 值节点
        std::vector<std::string> head;      ///< 条目之前的独立注释与空行 (`""` 为空行)
        std::string              trailing;  ///< 该条目首行的行尾注释
    };

    /// 映射节点: 按插入顺序保存的条目表。
    struct Mapping {
        std::vector<MappingEntry> entries;   ///< 条目表, 键不重复
        std::string               trailing;  ///< 根节点首行的行尾注释
    };

    /// 序列项: 值与绑定的注释。
    struct SequenceItem {
        Value                    value;     ///< 值节点
        std::vector<std::string> head;      ///< 该项之前的独立注释与空行
        std::string              trailing;  ///< 该项首行的行尾注释
    };

    /// 序列节点: 有序项表。
    struct Sequence {
        std::vector<SequenceItem> items;     ///< 项表
        std::string               trailing;  ///< 根节点首行的行尾注释
    };

    /// 一份 YAML 文档: 根节点加上文件首尾的注释。
    struct Document {
        std::optional<Value>     root;  ///< 根节点; 空文档为 `nullopt`
        std::vector<std::string> head;  ///< 根节点之前的注释与空行 (`""` 为空行)
        std::vector<std::string> tail;  ///< 根节点之后的注释与空行
    };

    /// 解析 YAML 文本, 保留注释与空行位置。
    ///
    /// @param text YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
    /// @return 文档对象
    /// @throws Error 语法错误、多文档或命中未实现的写法
    Document loads(std::string_view text);

    /// 解析多份 YAML 文档。
    ///
    /// @param text YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
    /// @return 文档表; 空文本返回一个空文档
    /// @throws Error 语法错误或命中未实现的写法
    std::vector<Document> loads_all(std::string_view text);

    /// 读取 YAML 文件, 按 UTF-8 解码后解析。
    ///
    /// @param path 文件路径
    /// @return 文档对象
    /// @throws std::runtime_error 文件不可读, 消息带路径
    /// @throws Error 语法错误、多文档或命中未实现的写法
    Document load(const std::filesystem::path &path);

    /// 读取多份 YAML 文档。
    ///
    /// @param path 文件路径
    /// @return 文档表
    /// @throws std::runtime_error 文件不可读, 消息带路径
    /// @throws Error 语法错误或命中未实现的写法
    std::vector<Document> load_all(const std::filesystem::path &path);

    /// 格式化输出, 注释按原结构落回条目。
    ///
    /// @param document 文档
    /// @return UTF-8 文本, LF 行尾, 非空时末尾恰好一个换行
    std::string dumps(const Document &document);

    /// 格式化多份文档: 每份文档前写 `---`。
    ///
    /// @param documents 文档表
    /// @return UTF-8 文本; 空表返回空串
    std::string dumps_all(const std::vector<Document> &documents);

    /// 写出 YAML 文件: UTF-8、LF、末尾一个换行。
    ///
    /// @param document 文档
    /// @param path 目标路径; 父目录必须已存在
    /// @throws std::runtime_error 目录不存在或不可写
    void dump(const Document &document, const std::filesystem::path &path);

}  // namespace mpr::yaml
