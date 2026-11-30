// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <span>
#include <string>
#include <vector>

#include "panshi/wal/wal.h"

namespace panshi::wal {

    /// 一条通过校验的 WAL 记录。
    struct WalRecord {
        std::uint64_t             lsn  = 0;
        std::uint8_t              kind = 0;
        std::vector<std::uint8_t> payload;
        std::uint64_t             prev_lsn        = 0;
        std::uint64_t             batch_start_lsn = 0;
        std::uint64_t             end_lsn         = 0;

        /// 含填充的记录字节数。
        [[nodiscard]] std::uint64_t total_len() const { return end_lsn - lsn; }
    };

    /// 一个已提交批次: 若干页记录加一条提交记录。
    struct WalBatch {
        std::uint64_t          start_lsn  = 0;
        std::uint64_t          commit_lsn = 0;
        std::uint32_t          page_count = 0;
        std::vector<WalRecord> records;
        std::uint64_t          end_lsn = 0;
    };

    /// 一次完整扫描的结果。
    struct WalScan {
        std::vector<WalBatch>        batches;
        std::vector<WalRecord>       checkpoints;
        std::vector<WalRecord>       records;
        std::uint64_t                end_lsn = 0;
        std::optional<std::uint64_t> torn_at;
        std::string                  reason;
        std::uint64_t                oldest_lsn = 0;

        /// 最后一条 checkpoint 记录。
        [[nodiscard]] const WalRecord *last_checkpoint() const {
            return checkpoints.empty() ? nullptr : &checkpoints.back();
        }

        /// 最后一条有效记录的起始 LSN; 空日志为 0。
        [[nodiscard]] std::uint64_t last_record_lsn() const { return records.empty() ? 0 : records.back().lsn; }
    };

    /// 扫描一个 WAL 目录下的所有段。
    class WalReader {
    public:
        /// @throws WalSizeError 页大小或段大小非法
        WalReader(std::filesystem::path root,
                  std::uint32_t         page_size,
                  std::uint64_t         segment_size,
                  const StoreId        &store_id);

        /// 从最旧段开始扫描; `from_lsn` 只保留提交末尾晚于该值的批次, checkpoint 与记录
        /// 按自身起始 LSN 过滤; 0 表示全部。
        ///
        /// @throws WalPurgedError `from_lsn` 早于最旧段
        /// @throws WalFormatError 段身份与当前配置不符
        /// @throws WalCorruptError 段号不连续, 或提交记录找不到对应的数据记录
        [[nodiscard]] WalScan scan(std::uint64_t from_lsn = 0) const;

    private:
        void               check_identity(std::span<const std::uint8_t> head, std::uint64_t segno) const;
        [[nodiscard]] bool kind_ok(const RecordHeader &header) const;

        std::filesystem::path root_;
        std::uint32_t         page_size_;
        std::uint64_t         segment_size_;
        StoreId               store_id_;
    };

    /// 把物理记录聚合成已提交批次, 并按需过滤 `from_lsn` 之前的记录。
    ///
    /// @throws WalCorruptError 提交记录的批次起点找不到对应的数据记录
    void aggregate(WalScan &scan);

}  // namespace panshi::wal
