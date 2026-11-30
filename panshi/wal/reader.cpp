// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <string>
#include <utility>

#include "panshi/wal/file.h"
#include "panshi/wal/reader.h"

namespace panshi::wal {

    WalReader::WalReader(std::filesystem::path root,
                         std::uint32_t         page_size,
                         std::uint64_t         segment_size,
                         const StoreId        &store_id)
        : root_(std::move(root)), page_size_(page_size), segment_size_(segment_size), store_id_(store_id) {
        validate_page_size(page_size_);
        validate_segment_size(segment_size_, page_size_);
    }

    WalScan WalReader::scan(std::uint64_t from_lsn) const {
        WalScan    scan;
        const auto segments = list_segments(root_);
        if (segments.empty()) {
            return scan;
        }
        scan.oldest_lsn = segment_base(segments.front(), segment_size_);
        if (from_lsn != 0 && from_lsn < scan.oldest_lsn) {
            throw WalPurgedError("LSN " + std::to_string(from_lsn) + " 早于最旧段起点 " +
                                 std::to_string(scan.oldest_lsn));
        }
        for (std::size_t index = 1; index < segments.size(); ++index) {
            if (segments[index] != segments[index - 1] + 1) {
                throw WalCorruptError("WAL 段号不连续: " + std::to_string(segments[index - 1]) + " 之后是 " +
                                      std::to_string(segments[index]));
            }
        }

        std::optional<std::uint64_t> expected_prev;
        std::uint64_t                last_end = scan.oldest_lsn + SEGMENT_HEADER_SIZE;

        for (std::size_t index = 0; index < segments.size(); ++index) {
            const std::uint64_t segno    = segments[index];
            const std::uint64_t seg_base = segment_base(segno, segment_size_);
            File                file     = File::open(root_ / segment_filename(segno));
            const auto          data     = file.read_all();
            if (data.size() < SEGMENT_HEADER_SIZE) {
                scan.torn_at = seg_base;
                scan.reason  = "段头不完整";
                break;
            }
            check_identity(std::span<const std::uint8_t>(data).first(SEGMENT_HEADER_SIZE), segno);

            std::size_t       offset       = SEGMENT_HEADER_SIZE;
            const std::size_t count_before = scan.records.size();
            while (offset + RECORD_HEADER_SIZE <= data.size()) {
                const std::uint32_t total_len = read_u32(data, offset);
                if (total_len == 0) {
                    break;
                }
                const std::uint64_t limit = RECORD_HEADER_SIZE + 8 + page_size_;
                if (total_len < RECORD_HEADER_SIZE || total_len > limit) {
                    scan.torn_at = seg_base + offset;
                    scan.reason  = "记录长度越界: " + std::to_string(total_len);
                    break;
                }
                if (offset + total_len > segment_size_) {
                    scan.torn_at = seg_base + offset;
                    scan.reason  = "记录跨段";
                    break;
                }
                if (offset + total_len > data.size()) {
                    scan.torn_at = seg_base + offset;
                    scan.reason  = "记录未写完整";
                    break;
                }
                DecodedRecord decoded;
                try {
                    decoded = decode_record(std::span<const std::uint8_t>(data).subspan(offset, total_len));
                } catch (const WalFormatError &error) {
                    scan.torn_at = seg_base + offset;
                    scan.reason  = error.what();
                    break;
                }
                if (!kind_ok(decoded.header)) {
                    scan.torn_at = seg_base + offset;
                    scan.reason  = "记录类型 " + std::to_string(decoded.header.kind) + " 与载荷长度不符";
                    break;
                }
                if (decoded.header.kind == KIND_PAGE_DELTA) {
                    try {
                        decode_delta(decoded.payload, page_size_);
                    } catch (const WalFormatError &error) {
                        scan.torn_at = seg_base + offset;
                        scan.reason  = error.what();
                        break;
                    }
                }
                const std::uint64_t lsn = seg_base + offset;
                if (decoded.header.batch_start_lsn > lsn) {
                    scan.torn_at = lsn;
                    scan.reason  = "批次起点晚于记录";
                    break;
                }
                if (decoded.header.kind == KIND_CHECKPOINT && decoded.header.batch_start_lsn != 0) {
                    scan.torn_at = lsn;
                    scan.reason  = "checkpoint 不是独立记录";
                    break;
                }
                if (expected_prev && decoded.header.prev_lsn != *expected_prev) {
                    scan.torn_at = lsn;
                    scan.reason  = "记录链断裂: prev_lsn=" + std::to_string(decoded.header.prev_lsn) + ", 期望 " +
                                   std::to_string(*expected_prev);
                    break;
                }
                WalRecord record;
                record.lsn             = lsn;
                record.kind            = decoded.header.kind;
                record.payload         = std::move(decoded.payload);
                record.prev_lsn        = decoded.header.prev_lsn;
                record.batch_start_lsn = decoded.header.batch_start_lsn;
                record.end_lsn         = lsn + align_up(decoded.header.total_len);
                last_end               = record.end_lsn;
                expected_prev          = lsn;
                offset += align_up(decoded.header.total_len);
                scan.records.push_back(std::move(record));
            }
            if (scan.torn_at) {
                break;
            }
            if (scan.records.size() == count_before && index + 1 != segments.size()) {
                scan.torn_at = seg_base;
                scan.reason  = "空段之后还有段";
                break;
            }
        }
        if (!scan.torn_at && !scan.records.empty()) {
            last_end = scan.records.back().end_lsn;
        }
        scan.end_lsn = last_end;
        aggregate(scan);
        if (from_lsn != 0) {
            std::erase_if(scan.batches, [from_lsn](const WalBatch &batch) { return batch.end_lsn <= from_lsn; });
            std::erase_if(scan.checkpoints, [from_lsn](const WalRecord &item) { return item.lsn < from_lsn; });
            std::erase_if(scan.records, [from_lsn](const WalRecord &item) { return item.lsn < from_lsn; });
        }
        return scan;
    }

    void aggregate(WalScan &scan) {
        std::vector<WalRecord> pending;
        std::uint64_t          pending_start = 0;
        bool                   has_pending   = false;
        for (const WalRecord &record : scan.records) {
            if (record.kind == KIND_CHECKPOINT) {
                has_pending = false;
                pending.clear();
                scan.checkpoints.push_back(record);
            } else if (record.kind == KIND_PAGE || record.kind == KIND_PAGE_DELTA) {
                if (!has_pending || pending_start != record.batch_start_lsn) {
                    pending_start = record.batch_start_lsn;
                    has_pending   = true;
                    pending.clear();
                }
                pending.push_back(record);
            } else {
                if (!has_pending || pending_start != record.batch_start_lsn) {
                    throw WalCorruptError("提交记录 LSN " + std::to_string(record.lsn) +
                                          " 找不到对应的数据记录(批次起点 " + std::to_string(record.batch_start_lsn) +
                                          ")");
                }
                WalBatch batch;
                batch.start_lsn  = pending_start;
                batch.commit_lsn = record.lsn;
                batch.page_count = read_u32(record.payload, 0);
                batch.records    = pending;
                batch.end_lsn    = record.end_lsn;
                scan.batches.push_back(std::move(batch));
                has_pending = false;
                pending.clear();
            }
        }
    }

    void WalReader::check_identity(std::span<const std::uint8_t> head, std::uint64_t segno) const {
        const std::uint32_t magic   = read_u32(head, 0);
        const std::uint16_t version = read_u16(head, 4);
        if (magic != SEGMENT_MAGIC) {
            throw WalFormatError("段 " + std::to_string(segno) + " 的 magic 不符");
        }
        if (version != FORMAT_VERSION) {
            throw WalFormatError("段 " + std::to_string(segno) + " 的格式版本 " + std::to_string(version) +
                                 " 不支持, 当前 " + std::to_string(FORMAT_VERSION));
        }
        if (read_u64(head, 8) != segno) {
            throw WalCorruptError("段文件名 " + std::to_string(segno) + " 与段头段号 " +
                                  std::to_string(read_u64(head, 8)) + " 不符");
        }
        const std::uint64_t segment_size = read_u32(head, 32);
        const std::uint32_t page_size    = read_u32(head, 36);
        if (page_size != page_size_) {
            throw WalFormatError("page_size 不一致: 段 " + std::to_string(segno) + " 是 " + std::to_string(page_size) +
                                 ", 当前配置 " + std::to_string(page_size_));
        }
        if (segment_size != segment_size_) {
            throw WalFormatError("segment_size 不一致: 段 " + std::to_string(segno) + " 是 " +
                                 std::to_string(segment_size) + ", 当前配置 " + std::to_string(segment_size_));
        }
        StoreId store_id{};
        std::copy(head.begin() + 40, head.begin() + 56, store_id.begin());
        if (store_id != store_id_) {
            throw WalFormatError("store_id 不一致: 段 " + std::to_string(segno) + " 不属于当前库");
        }
        decode_segment_header(head);
    }

    bool WalReader::kind_ok(const RecordHeader &header) const {
        switch (header.kind) {
            case KIND_PAGE:
                return header.payload_len == 8 + page_size_;
            case KIND_COMMIT:
                return header.payload_len == 4;
            case KIND_CHECKPOINT:
                return header.payload_len == CHECKPOINT_PAYLOAD_SIZE;
            case KIND_PAGE_DELTA:
                return header.payload_len >= 12 && header.payload_len < 8 + page_size_;
            default:
                return false;
        }
    }

}  // namespace panshi::wal
