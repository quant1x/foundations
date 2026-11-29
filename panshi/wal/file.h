// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <span>
#include <vector>

namespace panshi::wal {

    /// 数据文件与段文件的统一读写口: 按偏移读写、截断、`fsync`。
    ///
    /// 只支持单写者; 所有偏移都是字节数, 由调用方保证不越过文件长度(读)或按页对齐(写)。
    class File {
    public:
        File() = default;
        ~File();

        File(const File &)            = delete;
        File &operator=(const File &) = delete;
        File(File &&other) noexcept;
        File &operator=(File &&other) noexcept;

        /// 打开已有文件做读写。
        ///
        /// @throws std::system_error 文件打不开
        static File open(const std::filesystem::path &path);

        /// 创建新文件; 已存在即失败。
        ///
        /// @throws std::system_error 文件已存在或创建失败
        static File create(const std::filesystem::path &path);

        /// 创建或截断文件。
        ///
        /// @throws std::system_error 打开失败
        static File truncate_create(const std::filesystem::path &path);

        [[nodiscard]] std::uint64_t size() const;

        void write_at(std::uint64_t offset, std::span<const std::uint8_t> data);

        /// 从偏移读满 `data.size()` 字节。
        ///
        /// @throws std::runtime_error 读到文件尾
        void read_exact(std::uint64_t offset, std::span<std::uint8_t> data) const;

        [[nodiscard]] std::vector<std::uint8_t> read_all() const;

        void truncate_to(std::uint64_t size);

        /// 把用户态缓冲交给操作系统(不做 `fsync`)。
        void flush();

        /// 把用户态缓冲交给操作系统并 `fsync`。
        void sync();

        void close();

        [[nodiscard]] bool is_open() const { return handle_ != nullptr; }

        /// 底层文件描述符, 供平台文件锁使用。
        [[nodiscard]] int descriptor() const;

    private:
        explicit File(std::FILE *handle) : handle_(handle) {}

        std::FILE *handle_ = nullptr;
    };

    /// POSIX 上把目录项刷盘; Windows 没有等价操作, 依赖文件系统元数据日志。
    void fsync_dir(const std::filesystem::path &path);

}  // namespace panshi::wal
