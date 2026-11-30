// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <iterator>
#include <string>
#include <utility>

#include "panshi/wal/pager.h"

namespace panshi::wal {

    namespace {

        File open_crc(const std::filesystem::path &data_path) {
            std::filesystem::path crc_path = data_path;
            crc_path.replace_extension(".crc");
            if (std::filesystem::exists(crc_path)) {
                return File::open(crc_path);
            }
            return File::truncate_create(crc_path);
        }

        std::size_t max_pages_from(std::int64_t pool_bytes, std::uint32_t page_size) {
            if (pool_bytes <= 0) {
                throw WalSizeError("pool_bytes 必须为正, 收到 " + std::to_string(pool_bytes));
            }
            return std::max<std::size_t>(64, static_cast<std::size_t>(pool_bytes / page_size));
        }

    }  // namespace

    Pager::Pager(std::filesystem::path path, std::uint32_t page_size, std::int64_t pool_bytes, WalLog &log)
        : page_size_(page_size)
        , log_(log)
        , max_pages_(max_pages_from(pool_bytes, page_size))
        , file_(File::open(path))
        , crc_(open_crc(path)) {
    }

    std::vector<std::uint8_t> Pager::read(std::uint32_t pgno) {
        const auto found = frames_.find(pgno);
        if (found != frames_.end()) {
            touch(pgno);
            ++hits_;
            return found->second.data;
        }
        ++misses_;
        std::vector<std::uint8_t> data = read_disk(pgno);
        Frame                     frame;
        frame.data = data;
        order_.push_back(pgno);
        frame.order = std::prev(order_.end());
        frames_.emplace(pgno, std::move(frame));
        evict();
        return data;
    }

    void Pager::write(std::uint32_t pgno, std::span<const std::uint8_t> data, std::uint64_t page_lsn) {
        if (data.size() != page_size_) {
            throw WalSizeError("页 " + std::to_string(pgno) + " 长度 " + std::to_string(data.size()) + " 不等于 " +
                               std::to_string(page_size_));
        }
        const auto found = frames_.find(pgno);
        if (found == frames_.end()) {
            Frame frame;
            frame.data.assign(data.begin(), data.end());
            frame.page_lsn = page_lsn;
            frame.dirty    = true;
            order_.push_back(pgno);
            frame.order = std::prev(order_.end());
            frames_.emplace(pgno, std::move(frame));
        } else {
            found->second.data.assign(data.begin(), data.end());
            found->second.page_lsn = page_lsn;
            found->second.dirty    = true;
            touch(pgno);
        }
        evict();
    }

    void Pager::replay_write(std::uint32_t pgno, std::span<const std::uint8_t> data) {
        if (data.size() != page_size_) {
            throw WalSizeError("页 " + std::to_string(pgno) + " 长度 " + std::to_string(data.size()) + " 不等于 " +
                               std::to_string(page_size_));
        }
        const auto found = frames_.find(pgno);
        if (found != frames_.end()) {
            order_.erase(found->second.order);
            frames_.erase(found);
        }
        file_.write_at(static_cast<std::uint64_t>(pgno) * page_size_, data);
        write_crc(pgno, data);
    }

    void Pager::replay_patch(std::uint32_t pgno, std::uint32_t offset, std::span<const std::uint8_t> chunk) {
        const std::uint64_t       start = static_cast<std::uint64_t>(pgno) * page_size_;
        std::vector<std::uint8_t> data(page_size_, 0);
        const std::uint64_t       size = file_.size();
        if (start < size) {
            const auto take = static_cast<std::size_t>(std::min<std::uint64_t>(size - start, page_size_));
            file_.read_exact(start, std::span<std::uint8_t>(data).first(take));
        }
        std::copy(chunk.begin(), chunk.end(), data.begin() + offset);
        const auto found = frames_.find(pgno);
        if (found != frames_.end()) {
            order_.erase(found->second.order);
            frames_.erase(found);
        }
        file_.write_at(start, data);
        write_crc(pgno, data);
    }

    std::vector<std::pair<std::uint32_t, std::vector<std::uint8_t>>> Pager::snapshot_dirty() {
        std::vector<std::pair<std::uint32_t, std::vector<std::uint8_t>>> pages;
        for (auto &entry : frames_) {
            Frame &frame = entry.second;
            if (!frame.dirty) {
                continue;
            }
            std::pair<std::uint32_t, std::vector<std::uint8_t>> page;
            page.first  = entry.first;
            page.second = frame.data;
            pages.push_back(std::move(page));
            frame.dirty = false;
        }
        std::sort(
            pages.begin(), pages.end(), [](const auto &left, const auto &right) { return left.first < right.first; });
        return pages;
    }

    std::size_t Pager::flush(bool sync) {
        std::vector<std::uint32_t> dirty;
        for (const auto &[pgno, frame] : frames_) {
            if (frame.dirty) {
                dirty.push_back(pgno);
            }
        }
        std::sort(dirty.begin(), dirty.end());
        if (dirty.empty()) {
            if (sync) {
                file_.sync();
                crc_.sync();
            }
            return 0;
        }
        for (const auto &run : runs(dirty)) {
            persist_run(run);
        }
        if (sync) {
            file_.sync();
            crc_.sync();
        } else {
            file_.flush();
            crc_.flush();
        }
        return dirty.size();
    }

    void Pager::truncate_pages(std::uint32_t page_count) {
        file_.truncate_to(static_cast<std::uint64_t>(page_count) * page_size_);
        crc_.truncate_to(static_cast<std::uint64_t>(page_count) * 4);
    }

    void Pager::ensure_crcs(std::uint32_t page_count) {
        const auto                data_pages = static_cast<std::uint32_t>(file_.size() / page_size_);
        const std::uint32_t       limit      = std::min(page_count, data_pages);
        std::vector<std::uint8_t> page(page_size_);
        for (std::uint32_t pgno = 0; pgno < limit; ++pgno) {
            const std::uint64_t index = static_cast<std::uint64_t>(pgno) * 4;
            if (index + 4 <= crc_.size()) {
                continue;
            }
            file_.read_exact(static_cast<std::uint64_t>(pgno) * page_size_, page);
            write_crc(pgno, page);
        }
        if (crc_.size() > static_cast<std::uint64_t>(page_count) * 4) {
            crc_.truncate_to(static_cast<std::uint64_t>(page_count) * 4);
        }
        crc_.flush();
    }

    void Pager::write_crc(std::uint32_t pgno, std::span<const std::uint8_t> data) {
        std::array<std::uint8_t, 4> raw{};
        write_u32(raw, 0, crc32c(data));
        crc_.write_at(static_cast<std::uint64_t>(pgno) * 4, raw);
    }

    void Pager::close() {
        file_.close();
        crc_.close();
    }

    std::size_t Pager::dirty_pages() const {
        std::size_t count = 0;
        for (const auto &[pgno, frame] : frames_) {
            if (frame.dirty) {
                ++count;
            }
        }
        return count;
    }

    std::vector<std::uint8_t> Pager::read_disk(std::uint32_t pgno) const {
        const std::uint64_t offset = static_cast<std::uint64_t>(pgno) * page_size_;
        if (offset + page_size_ > file_.size()) {
            throw WalCorruptError("页 " + std::to_string(pgno) + " 超出数据文件长度, 期望 " +
                                  std::to_string(page_size_) + " 字节");
        }
        std::vector<std::uint8_t> data(page_size_);
        file_.read_exact(offset, data);
        const std::uint64_t index = static_cast<std::uint64_t>(pgno) * 4;
        if (index + 4 > crc_.size()) {
            throw WalCorruptError("页 " + std::to_string(pgno) + " 缺少校验值");
        }
        std::array<std::uint8_t, 4> raw{};
        crc_.read_exact(index, raw);
        if (crc32c(data) != read_u32(raw, 0)) {
            throw WalCorruptError("页 " + std::to_string(pgno) + " CRC 不符");
        }
        return data;
    }

    void Pager::touch(std::uint32_t pgno) {
        const auto found = frames_.find(pgno);
        if (found != frames_.end()) {
            order_.splice(order_.end(), order_, found->second.order);
        }
    }

    void Pager::evict() {
        while (frames_.size() > max_pages_) {
            const std::uint32_t pgno  = order_.front();
            const auto          found = frames_.find(pgno);
            if (found == frames_.end()) {
                order_.pop_front();
                continue;
            }
            if (found->second.dirty) {
                persist_run({pgno});
            }
            order_.erase(found->second.order);
            frames_.erase(found);
        }
    }

    std::vector<std::vector<std::uint32_t>> Pager::runs(const std::vector<std::uint32_t> &dirty) const {
        std::vector<std::vector<std::uint32_t>> runs;
        std::vector<std::uint32_t>              current;
        for (const std::uint32_t pgno : dirty) {
            if (!current.empty() &&
                (pgno != current.back() + 1 || (current.size() + 1) * page_size_ > IO_BATCH_BYTES)) {
                runs.push_back(current);
                current.clear();
            }
            current.push_back(pgno);
        }
        if (!current.empty()) {
            runs.push_back(current);
        }
        return runs;
    }

    void Pager::persist_run(const std::vector<std::uint32_t> &run) {
        std::uint64_t             max_lsn = 0;
        std::vector<std::uint8_t> blob;
        blob.reserve(run.size() * page_size_);
        for (const std::uint32_t pgno : run) {
            const auto found = frames_.find(pgno);
            if (found == frames_.end()) {
                continue;
            }
            max_lsn = std::max(max_lsn, found->second.page_lsn);
            blob.insert(blob.end(), found->second.data.begin(), found->second.data.end());
        }
        if (log_.durable_lsn() < max_lsn) {
            log_.sync();
        }
        file_.write_at(static_cast<std::uint64_t>(run.front()) * page_size_, blob);
        for (const std::uint32_t pgno : run) {
            const auto found = frames_.find(pgno);
            if (found != frames_.end()) {
                write_crc(pgno, found->second.data);
                found->second.dirty = false;
            }
        }
    }

}  // namespace panshi::wal
