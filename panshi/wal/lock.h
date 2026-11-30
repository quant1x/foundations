// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <filesystem>

#include "panshi/wal/file.h"

namespace panshi::wal {

    /// 跨进程文件锁: 整文件、共享 / 排它、阻塞 / 非阻塞。
    ///
    /// POSIX 走 `flock`(整文件劝告锁); Windows 走 `LockFileEx`, 范围与 APR 一致
    /// (`0xFFFFFFFF` 字节)。同进程内按路径登记持有者, 冲突直接失败——Windows 的字节
    /// 范围锁按进程记账, 同一进程换个句柄再锁不会失败, 不登记就会让第二个写者自己
    /// 放行自己。
    class FileLock {
    public:
        FileLock() = default;
        ~FileLock() { release(); }

        FileLock(const FileLock &)            = delete;
        FileLock &operator=(const FileLock &) = delete;
        FileLock(FileLock &&other) noexcept;
        FileLock &operator=(FileLock &&other) noexcept;

        /// 释放锁并关闭句柄; 重复调用无副作用, 失败不抛出。
        void release() noexcept;

        [[nodiscard]] bool is_open() const { return file_.is_open(); }

    private:
        friend FileLock acquire_lock(const std::filesystem::path &path, bool shared, bool blocking);

        FileLock(File file, std::filesystem::path path, bool shared);

        File                  file_;
        std::filesystem::path path_;
        bool                  shared_ = false;
    };

    /// 取整文件锁。
    ///
    /// @param path     锁文件路径; 不存在时创建
    /// @param shared   共享锁(读者); `false` 为排它锁(写者)
    /// @param blocking 是否等待; 仅约束跨进程锁, 同进程冲突直接失败
    /// @return 锁句柄, 析构即释放
    /// @throws WalStateError 同进程或跨进程已有冲突的锁
    /// @throws std::system_error 锁文件打不开
    FileLock acquire_lock(const std::filesystem::path &path, bool shared = false, bool blocking = true);

}  // namespace panshi::wal
