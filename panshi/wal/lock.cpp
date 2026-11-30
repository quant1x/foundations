// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cerrno>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <system_error>
#include <utility>

#include "panshi/wal/lock.h"
#include "panshi/wal/wal.h"

#ifdef _WIN32
#include <io.h>
#include <windows.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

namespace panshi::wal {

    namespace {

        std::mutex                 registry_mutex;
        std::set<std::string>      writers;
        std::map<std::string, int> readers;

        std::string lock_key(const std::filesystem::path &path) {
            return std::filesystem::absolute(path).lexically_normal().string();
        }

        void reserve(const std::string &key, bool shared) {
            std::lock_guard guard(registry_mutex);
            if (shared) {
                if (writers.contains(key)) {
                    throw WalStateError("库正在被写入");
                }
                ++readers[key];
                return;
            }
            if (writers.contains(key) || readers.contains(key)) {
                throw WalStateError("库已被其他写者占用");
            }
            writers.insert(key);
        }

        void drop_registry(const std::string &key, bool shared) {
            std::lock_guard guard(registry_mutex);
            if (!shared) {
                writers.erase(key);
                return;
            }
            const auto entry = readers.find(key);
            if (entry == readers.end()) {
                return;
            }
            if (--entry->second <= 0) {
                readers.erase(entry);
            }
        }

#ifdef _WIN32
        constexpr DWORD lock_bytes_low  = 0xFFFFFFFF;
        constexpr DWORD lock_bytes_high = 0xFFFFFFFF;

        HANDLE native_handle(const File &file) {
            return reinterpret_cast<HANDLE>(::_get_osfhandle(file.descriptor()));
        }

        void apply(File &file, bool shared, bool blocking, const std::filesystem::path &path) {
            OVERLAPPED overlapped{};
            DWORD      flags = shared ? 0 : LOCKFILE_EXCLUSIVE_LOCK;
            if (!blocking) {
                flags |= LOCKFILE_FAIL_IMMEDIATELY;
            }
            if (::LockFileEx(native_handle(file), flags, 0, lock_bytes_low, lock_bytes_high, &overlapped) != 0) {
                return;
            }
            const DWORD error = ::GetLastError();
            if (error == ERROR_LOCK_VIOLATION) {
                throw WalStateError(shared ? "库正在被写入" : "库已被其他写者占用");
            }
            throw std::system_error(static_cast<int>(error), std::system_category(), "锁定 " + path.string());
        }

        void revoke(File &file) noexcept {
            OVERLAPPED overlapped{};
            ::UnlockFileEx(native_handle(file), 0, lock_bytes_low, lock_bytes_high, &overlapped);
        }
#else
        void apply(File &file, bool shared, bool blocking, const std::filesystem::path &path) {
            struct flock request{};
            request.l_type    = shared ? F_RDLCK : F_WRLCK;
            request.l_whence  = SEEK_SET;
            request.l_start   = 0;
            request.l_len     = 0;
            const int command = blocking ? F_SETLKW : F_SETLK;
            while (::fcntl(file.descriptor(), command, &request) != 0) {
                if (errno == EINTR) {
                    continue;
                }
                if (errno == EACCES || errno == EAGAIN) {
                    throw WalStateError(shared ? "库正在被写入" : "库已被其他写者占用");
                }
                throw std::system_error(errno, std::generic_category(), "锁定 " + path.string());
            }
        }

        void revoke(File &file) noexcept {
            struct flock request{};
            request.l_type   = F_UNLCK;
            request.l_whence = SEEK_SET;
            request.l_start  = 0;
            request.l_len    = 0;
            ::fcntl(file.descriptor(), F_SETLK, &request);
        }
#endif

    }  // namespace

    FileLock::FileLock(File file, std::filesystem::path path, bool shared)
        : file_(std::move(file)), path_(std::move(path)), shared_(shared) {
    }

    FileLock::FileLock(FileLock &&other) noexcept
        : file_(std::move(other.file_)), path_(std::move(other.path_)), shared_(other.shared_) {
        other.shared_ = false;
    }

    FileLock &FileLock::operator=(FileLock &&other) noexcept {
        if (this != &other) {
            release();
            file_         = std::move(other.file_);
            path_         = std::move(other.path_);
            shared_       = other.shared_;
            other.shared_ = false;
        }
        return *this;
    }

    void FileLock::release() noexcept {
        if (!file_.is_open()) {
            return;
        }
        revoke(file_);
        try {
            file_.close();
        } catch (...) {
            // 锁已撤销; 关闭失败只影响句柄回收, 由 File 的析构兜底。
        }
        drop_registry(lock_key(path_), shared_);
    }

    FileLock acquire_lock(const std::filesystem::path &path, bool shared, bool blocking) {
        const std::string key = lock_key(path);
        reserve(key, shared);
        File file;
        try {
            file = std::filesystem::exists(path) ? File::open(path) : File::truncate_create(path);
            apply(file, shared, blocking, path);
        } catch (...) {
            drop_registry(key, shared);
            throw;
        }
        return FileLock(std::move(file), path, shared);
    }

}  // namespace panshi::wal
