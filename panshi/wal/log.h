// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>

#include "panshi/wal/file.h"
#include "panshi/wal/wal.h"

namespace panshi::wal {

    /// 单个目录下的 WAL 段集合: 顺序追加、按段轮转、`fsync`、整段回收、崩溃后复位写指针。
    ///
    /// 只管"字节往哪写", 不理解页与事务; 提交批次的语义在 `PageStore`, 扫描语义在 `WalReader`。
    /// 单写者: 同一目录只允许一个实例写入, 不做跨进程锁。
    class WalLog {
    public:
        /// 打开目录; 空目录会先建出第 0 段。
        ///
        /// @throws WalSizeError 页大小或段大小非法
        /// @throws WalCorruptError 现存段文件缺少段头
        WalLog(std::filesystem::path root,
               std::uint32_t         page_size,
               std::uint64_t         segment_size,
               const StoreId        &store_id,
               std::uint64_t         generation = 1);

        ~WalLog();

        WalLog(const WalLog &)            = delete;
        WalLog &operator=(const WalLog &) = delete;

        /// 追加一条记录(只写进文件, 未 `fsync`)。
        ///
        /// @return 本条记录的起始 LSN
        /// @throws WalSizeError 单条记录放不进一个段
        std::uint64_t append(std::uint8_t                  kind,
                             std::uint64_t                 prev_lsn,
                             std::uint64_t                 batch_start_lsn,
                             std::span<const std::uint8_t> payload);

        /// 把用户态缓冲交给操作系统(不做 `fsync`)。
        void flush();

        /// `fsync` 当前段, 并把 `durable_lsn` 推进到调用时的 `next_lsn`。
        ///
        /// `fsync` 期间可能有并发追加, 因此先记下目标 LSN, 成功后再推进。
        void sync();

        /// 克隆当前段句柄, 供并发提交在存储锁外 `fsync`。
        [[nodiscard]] File sync_handle() const;

        /// 把持久点推进到 `lsn`, 不倒退。
        void mark_durable(std::uint64_t lsn);

        /// 删除段号小于 `keep_segno` 的整段。
        ///
        /// @return 删除的段数
        /// @throws WalStateError `keep_segno` 超过当前写入段
        std::size_t recycle(std::uint64_t keep_segno);

        /// 删除段号小于 `keep_segno` 的整段, 单次最多删除 `limit` 段。
        std::size_t recycle_limited(std::uint64_t keep_segno, std::size_t limit);

        /// 把写指针复位到 `end_lsn`, 截掉撕裂尾部并删除其后的多余段。
        void resume(std::uint64_t end_lsn);

        void close();

        /// 下一条记录的起始 LSN。
        [[nodiscard]] std::uint64_t next_lsn() const { return next_lsn_; }

        /// 已 `fsync` 落盘的末尾 LSN。
        [[nodiscard]] std::uint64_t durable_lsn() const { return durable_lsn_; }

        /// 现存最旧段的起始 LSN。
        [[nodiscard]] std::uint64_t oldest_lsn() const { return segment_base(oldest_segno_, segment_size_); }

        /// 现存段文件数量。
        [[nodiscard]] std::size_t segment_count() const { return list_segments(root_).size(); }

        /// 现存段文件总字节数。
        [[nodiscard]] std::uint64_t size_bytes() const;

    private:
        void                                create_segment(std::uint64_t segno);
        void                                pad_to_segment_end();
        void                                rotate();
        [[nodiscard]] std::filesystem::path segment_path(std::uint64_t segno) const;

        std::filesystem::path root_;
        std::uint32_t         page_size_;
        std::uint64_t         segment_size_;
        StoreId               store_id_;
        std::uint64_t         generation_;
        File                  file_;
        std::uint64_t         segno_        = 0;
        std::uint64_t         offset_       = SEGMENT_HEADER_SIZE;
        std::uint64_t         next_lsn_     = SEGMENT_HEADER_SIZE;
        std::uint64_t         durable_lsn_  = SEGMENT_HEADER_SIZE;
        std::uint64_t         oldest_segno_ = 0;
    };

}  // namespace panshi::wal
