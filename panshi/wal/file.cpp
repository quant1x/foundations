// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cerrno>
#include <cstring>
#include <string>
#include <system_error>
#include <utility>

#include "panshi/wal/file.h"

#ifdef _WIN32
#include <io.h>
#include <share.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

namespace panshi::wal {

    namespace {

#ifdef _WIN32
        using FileOffset = __int64;

        int seek(std::FILE *handle, FileOffset offset, int origin) {
            return ::_fseeki64(handle, offset, origin);
        }
        FileOffset tell(std::FILE *handle) {
            return ::_ftelli64(handle);
        }
#else
        using FileOffset = off_t;

        int seek(std::FILE *handle, FileOffset offset, int origin) {
            return ::fseeko(handle, offset, origin);
        }
        FileOffset tell(std::FILE *handle) {
            return ::ftello(handle);
        }
#endif

        std::FILE *open_handle(const std::filesystem::path &path, const char *mode) {
#ifdef _WIN32
            const std::wstring wide_mode(mode, mode + std::strlen(mode));
            return ::_wfsopen(path.c_str(), wide_mode.c_str(), _SH_DENYNO);
#else
            return std::fopen(path.c_str(), mode);
#endif
        }

    }  // namespace

    File::~File() {
        if (handle_ != nullptr) {
            std::fclose(handle_);
            handle_ = nullptr;
        }
    }

    File::File(File &&other) noexcept : handle_(other.handle_) {
        other.handle_ = nullptr;
    }

    File &File::operator=(File &&other) noexcept {
        if (this != &other) {
            if (handle_ != nullptr) {
                std::fclose(handle_);
            }
            handle_       = other.handle_;
            other.handle_ = nullptr;
        }
        return *this;
    }

    File File::open(const std::filesystem::path &path) {
        std::FILE *handle = open_handle(path, "r+b");
        if (handle == nullptr) {
            throw std::system_error(errno, std::generic_category(), "打开 " + path.string());
        }
        return File(handle);
    }

    File File::create(const std::filesystem::path &path) {
        std::FILE *handle = open_handle(path, "wbx");
        if (handle == nullptr) {
            throw std::system_error(errno, std::generic_category(), "创建 " + path.string());
        }
        return File(handle);
    }

    File File::truncate_create(const std::filesystem::path &path) {
        std::FILE *handle = open_handle(path, "w+b");
        if (handle == nullptr) {
            throw std::system_error(errno, std::generic_category(), "创建 " + path.string());
        }
        return File(handle);
    }

    std::uint64_t File::size() const {
        const FileOffset position = tell(handle_);
        if (position < 0) {
            throw std::runtime_error("读取文件位置失败");
        }
        if (seek(handle_, 0, SEEK_END) != 0) {
            throw std::runtime_error("定位文件尾失败");
        }
        const FileOffset end = tell(handle_);
        if (end < 0 || seek(handle_, position, SEEK_SET) != 0) {
            throw std::runtime_error("读取文件长度失败");
        }
        return static_cast<std::uint64_t>(end);
    }

    void File::write_at(std::uint64_t offset, std::span<const std::uint8_t> data) {
        if (seek(handle_, static_cast<FileOffset>(offset), SEEK_SET) != 0) {
            throw std::runtime_error("定位写偏移失败");
        }
        if (!data.empty() && std::fwrite(data.data(), 1, data.size(), handle_) != data.size()) {
            throw std::runtime_error("写入文件失败");
        }
    }

    void File::read_exact(std::uint64_t offset, std::span<std::uint8_t> data) const {
        if (seek(handle_, static_cast<FileOffset>(offset), SEEK_SET) != 0) {
            throw std::runtime_error("定位读偏移失败");
        }
        const std::size_t count = std::fread(data.data(), 1, data.size(), handle_);
        if (count != data.size()) {
            throw std::runtime_error("读到文件尾: 期望 " + std::to_string(data.size()) + " 字节, 实际 " +
                                     std::to_string(count));
        }
    }

    std::vector<std::uint8_t> File::read_all() const {
        const auto                length = size();
        std::vector<std::uint8_t> data(static_cast<std::size_t>(length));
        if (!data.empty()) {
            read_exact(0, data);
        }
        return data;
    }

    void File::truncate_to(std::uint64_t size) {
        if (std::fflush(handle_) != 0) {
            throw std::runtime_error("刷新文件缓冲失败");
        }
#ifdef _WIN32
        if (::_chsize_s(::_fileno(handle_), static_cast<__int64>(size)) != 0) {
            throw std::system_error(errno, std::generic_category(), "截断文件");
        }
#else
        if (::ftruncate(::fileno(handle_), static_cast<off_t>(size)) != 0) {
            throw std::system_error(errno, std::generic_category(), "截断文件");
        }
#endif
    }

    void File::flush() {
        if (std::fflush(handle_) != 0) {
            throw std::runtime_error("刷新文件缓冲失败");
        }
    }

    void File::sync() {
        if (std::fflush(handle_) != 0) {
            throw std::runtime_error("刷新文件缓冲失败");
        }
#ifdef _WIN32
        if (::_commit(::_fileno(handle_)) != 0) {
            throw std::system_error(errno, std::generic_category(), "fsync");
        }
#else
        if (::fsync(::fileno(handle_)) != 0) {
            throw std::system_error(errno, std::generic_category(), "fsync");
        }
#endif
    }

    void File::close() {
        if (handle_ == nullptr) {
            return;
        }
        std::FILE *handle = handle_;
        handle_           = nullptr;
        if (std::fflush(handle) != 0) {
            std::fclose(handle);
            throw std::runtime_error("刷新文件缓冲失败");
        }
        if (std::fclose(handle) != 0) {
            throw std::runtime_error("关闭文件失败");
        }
    }

    int File::descriptor() const {
        if (handle_ == nullptr) {
            throw std::runtime_error("文件未打开");
        }
#ifdef _WIN32
        return ::_fileno(handle_);
#else
        return ::fileno(handle_);
#endif
    }

    void fsync_dir(const std::filesystem::path &path) {
#ifndef _WIN32
        const int fd = ::open(path.c_str(), O_RDONLY);
        if (fd < 0) {
            throw std::system_error(errno, std::generic_category(), "打开目录 " + path.string());
        }
        const int status = ::fsync(fd);
        ::close(fd);
        if (status != 0) {
            throw std::system_error(errno, std::generic_category(), "目录 fsync " + path.string());
        }
#else
        (void)path;
#endif
    }

}  // namespace panshi::wal
