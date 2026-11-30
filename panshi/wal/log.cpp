// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <string>
#include <system_error>
#include <vector>

#include "panshi/wal/log.h"

namespace panshi::wal {

    WalLog::WalLog(std::filesystem::path root,
                   std::uint32_t         page_size,
                   std::uint64_t         segment_size,
                   const StoreId        &store_id,
                   std::uint64_t         generation)
        : root_(std::move(root))
        , page_size_(page_size)
        , segment_size_(segment_size)
        , store_id_(store_id)
        , generation_(generation) {
        validate_page_size(page_size_);
        validate_segment_size(segment_size_, page_size_);
        std::error_code error;
        std::filesystem::create_directories(root_, error);
        if (error) {
            throw std::system_error(error, "创建 WAL 目录 " + root_.string());
        }

        const auto    segments = list_segments(root_);
        std::uint64_t segno    = 0;
        if (segments.empty()) {
            create_segment(0);
        } else {
            segno         = segments.back();
            oldest_segno_ = segments.front();
        }
        file_ = File::open(segment_path(segno));
        if (file_.size() < SEGMENT_HEADER_SIZE) {
            throw WalCorruptError("段文件 " + segment_path(segno).string() + " 缺少段头");
        }
        segno_       = segno;
        offset_      = file_.size();
        next_lsn_    = segment_base(segno_, segment_size_) + offset_;
        durable_lsn_ = next_lsn_;
    }

    WalLog::~WalLog() {
        try {
            close();
        } catch (...) {
            // 析构不抛出: 关闭失败由显式 close() 的调用方负责。
        }
    }

    std::uint64_t WalLog::append(std::uint8_t                  kind,
                                 std::uint64_t                 prev_lsn,
                                 std::uint64_t                 batch_start_lsn,
                                 std::span<const std::uint8_t> payload) {
        const std::vector<std::uint8_t> record = encode_record(kind, prev_lsn, batch_start_lsn, payload);
        const std::uint64_t             limit  = segment_size_ - SEGMENT_HEADER_SIZE;
        if (record.size() > limit) {
            throw WalSizeError("记录 " + std::to_string(record.size()) + " 字节放不进段 " +
                               std::to_string(segment_size_) + ", 上限 " + std::to_string(limit));
        }
        if (offset_ + record.size() > segment_size_) {
            pad_to_segment_end();
            rotate();
        }
        const std::uint64_t lsn = segment_base(segno_, segment_size_) + offset_;
        file_.write_at(offset_, record);
        offset_ += record.size();
        next_lsn_ = segment_base(segno_, segment_size_) + offset_;
        return lsn;
    }

    void WalLog::flush() {
        file_.flush();
    }

    void WalLog::sync() {
        const std::uint64_t target = next_lsn_;
        file_.sync();
        mark_durable(target);
    }

    File WalLog::sync_handle() const {
        return File::open(segment_path(segno_));
    }

    void WalLog::mark_durable(std::uint64_t lsn) {
        if (lsn > durable_lsn_) {
            durable_lsn_ = lsn;
        }
    }

    std::size_t WalLog::recycle(std::uint64_t keep_segno) {
        return recycle_limited(keep_segno, 0);
    }

    std::size_t WalLog::recycle_limited(std::uint64_t keep_segno, std::size_t limit) {
        if (keep_segno > segno_) {
            throw WalStateError("keep_segno " + std::to_string(keep_segno) + " 超过当前段 " + std::to_string(segno_));
        }
        std::size_t removed = 0;
        for (const std::uint64_t segno : list_segments(root_)) {
            if (segno >= keep_segno || (limit != 0 && removed >= limit)) {
                break;
            }
            std::filesystem::remove(segment_path(segno));
            ++removed;
        }
        const auto segments = list_segments(root_);
        oldest_segno_       = segments.empty() ? segno_ : segments.front();
        return removed;
    }

    void WalLog::resume(std::uint64_t end_lsn) {
        if (end_lsn == 0) {
            end_lsn = SEGMENT_HEADER_SIZE;
        }
        const std::uint64_t segno  = segment_of(end_lsn, segment_size_);
        std::uint64_t       offset = end_lsn % segment_size_;
        if (offset < SEGMENT_HEADER_SIZE) {
            offset  = SEGMENT_HEADER_SIZE;
            end_lsn = segment_base(segno, segment_size_) + offset;
        }

        const auto segments = list_segments(root_);
        file_.close();
        for (const std::uint64_t extra : segments) {
            if (extra > segno) {
                std::filesystem::remove(segment_path(extra));
            }
        }
        if (!std::filesystem::exists(segment_path(segno))) {
            create_segment(segno);
        }
        file_ = File::open(segment_path(segno));
        file_.truncate_to(offset);
        segno_               = segno;
        offset_              = offset;
        next_lsn_            = end_lsn;
        durable_lsn_         = end_lsn;
        const auto remaining = list_segments(root_);
        oldest_segno_        = remaining.empty() ? segno : remaining.front();
    }

    void WalLog::close() {
        file_.close();
    }

    std::uint64_t WalLog::size_bytes() const {
        std::uint64_t total = 0;
        for (const std::uint64_t segno : list_segments(root_)) {
            total += std::filesystem::file_size(segment_path(segno));
        }
        return total;
    }

    std::filesystem::path WalLog::segment_path(std::uint64_t segno) const {
        return root_ / segment_filename(segno);
    }

    void WalLog::create_segment(std::uint64_t segno) {
        SegmentHeader header;
        header.segno        = segno;
        header.generation   = generation_;
        header.base_lsn     = segment_base(segno, segment_size_);
        header.segment_size = segment_size_;
        header.page_size    = page_size_;
        header.store_id     = store_id_;
        const auto encoded  = encode_segment_header(header);
        File       file     = File::create(segment_path(segno));
        file.write_at(0, encoded);
        file.sync();
        file.close();
        fsync_dir(root_);
    }

    void WalLog::pad_to_segment_end() {
        std::uint64_t remaining = segment_size_ - offset_;
        if (remaining == 0) {
            return;
        }
        const std::vector<std::uint8_t> zeros(
            static_cast<std::size_t>(std::min<std::uint64_t>(remaining, IO_BATCH_BYTES)));
        while (remaining > 0) {
            const auto chunk = static_cast<std::size_t>(std::min<std::uint64_t>(remaining, zeros.size()));
            file_.write_at(offset_, std::span<const std::uint8_t>(zeros).first(chunk));
            offset_ += chunk;
            remaining -= chunk;
        }
    }

    void WalLog::rotate() {
        file_.sync();
        const std::uint64_t next = segno_ + 1;
        create_segment(next);
        file_     = File::open(segment_path(next));
        segno_    = next;
        offset_   = SEGMENT_HEADER_SIZE;
        next_lsn_ = segment_base(next, segment_size_) + offset_;
    }

}  // namespace panshi::wal
