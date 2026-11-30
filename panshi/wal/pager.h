// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <list>
#include <span>
#include <unordered_map>
#include <utility>
#include <vector>

#include "panshi/wal/file.h"
#include "panshi/wal/log.h"

namespace panshi::wal {

    /// 数据文件的页读写与缓冲池。
    ///
    /// 写前规则: 一页只有在日志里覆盖它的记录已 `fsync` (`durable_lsn >= page_lsn`)之后, 才允许
    /// 写进数据文件。刷盘时把连续脏页合并成一次写, 单次不超过 `IO_BATCH_BYTES`。
    class Pager {
    public:
        /// @throws WalSizeError `pool_bytes` 非正
        Pager(std::filesystem::path path, std::uint32_t page_size, std::int64_t pool_bytes, WalLog &log);

        Pager(const Pager &)            = delete;
        Pager &operator=(const Pager &) = delete;

        /// 读一页; 命中缓冲池直接返回副本。
        ///
        /// @throws WalCorruptError 页超出数据文件长度
        std::vector<std::uint8_t> read(std::uint32_t pgno);

        /// 把一页放进缓冲池并标脏。
        ///
        /// @throws WalSizeError 页长度与页大小不符
        void write(std::uint32_t pgno, std::span<const std::uint8_t> data, std::uint64_t page_lsn);

        /// 恢复专用: 直接整页覆盖数据文件, 不进缓冲池。
        void replay_write(std::uint32_t pgno, std::span<const std::uint8_t> data);

        /// 恢复专用: 在现有页镜像上覆盖一段字节, 不进缓冲池。
        void replay_patch(std::uint32_t pgno, std::uint32_t offset, std::span<const std::uint8_t> chunk);

        /// 把脏页按页号顺序写回数据文件, 连续页合并成一次写。
        ///
        /// @param sync 写完后是否 `fsync` 数据文件(checkpoint 用)
        /// @return 写回的页数
        std::size_t flush(bool sync);

        /// 取脏页快照并清脏标记; 之后的修改会重新标脏。
        std::vector<std::pair<std::uint32_t, std::vector<std::uint8_t>>> snapshot_dirty();

        void truncate_pages(std::uint32_t page_count);

        /// 为已有页补齐缺失的校验值, 并把校验表截到 `page_count` 项。
        void ensure_crcs(std::uint32_t page_count);

        void close();

        [[nodiscard]] std::size_t   cached_pages() const { return frames_.size(); }
        [[nodiscard]] std::size_t   dirty_pages() const;
        [[nodiscard]] std::uint64_t hits() const { return hits_; }
        [[nodiscard]] std::uint64_t misses() const { return misses_; }

    private:
        struct Frame {
            std::vector<std::uint8_t>          data;
            std::uint64_t                      page_lsn = 0;
            bool                               dirty    = false;
            std::list<std::uint32_t>::iterator order;
        };

        std::vector<std::uint8_t>               read_disk(std::uint32_t pgno) const;
        void                                    write_crc(std::uint32_t pgno, std::span<const std::uint8_t> data);
        void                                    touch(std::uint32_t pgno);
        void                                    evict();
        std::vector<std::vector<std::uint32_t>> runs(const std::vector<std::uint32_t> &dirty) const;
        void                                    persist_run(const std::vector<std::uint32_t> &run);

        std::uint32_t                            page_size_;
        WalLog                                  &log_;
        std::size_t                              max_pages_;
        File                                     file_;
        File                                     crc_;
        std::unordered_map<std::uint32_t, Frame> frames_;
        std::list<std::uint32_t>                 order_;
        std::uint64_t                            hits_   = 0;
        std::uint64_t                            misses_ = 0;
    };

}  // namespace panshi::wal
