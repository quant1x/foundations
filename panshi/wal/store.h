// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

#include "panshi/wal/lock.h"
#include "panshi/wal/reader.h"
#include "panshi/wal/wal.h"

namespace panshi::wal {

    class PageTx;
    class PageStore;
    class Pager;
    class WalLog;

    /// 业务侧传入的库配置, 一经建库即成为格式身份的一部分。
    struct StoreConfig {
        /// 页大小, 512..65536 的 2 的幂; 不随 OS 页大小漂移。
        std::uint32_t page_size = DEFAULT_PAGE_SIZE;
        /// WAL 段大小, 1 MiB..1 GiB 的 2 的幂。
        std::uint64_t segment_size = DEFAULT_SEGMENT_SIZE;
        /// 缓冲池字节数。
        std::int64_t pool_bytes = DEFAULT_POOL_BYTES;
        /// WAL 增长到该字节数时由后台维护线程 checkpoint; `std::nullopt` 关闭。
        std::optional<std::uint64_t> auto_checkpoint_bytes = DEFAULT_AUTO_CHECKPOINT_BYTES;
        /// 后台维护线程的间隔(毫秒); 0 时自动 checkpoint 仍以 100ms 运行。
        std::int64_t flush_interval_ms = 0;
        /// 提交是否 `fsync` WAL; `false` 只用于测试与非持久场景。
        bool sync = true;
    };

    /// 库的运行时统计。
    struct StoreStats {
        std::uint32_t page_count     = 0;
        std::uint32_t free_pages     = 0;
        std::size_t   cached_pages   = 0;
        std::size_t   dirty_pages    = 0;
        std::uint64_t pool_hits      = 0;
        std::uint64_t pool_misses    = 0;
        std::uint64_t oldest_lsn     = 0;
        std::uint64_t next_lsn       = 0;
        std::uint64_t durable_lsn    = 0;
        std::size_t   segment_count  = 0;
        std::uint64_t wal_bytes      = 0;
        std::uint64_t checkpoint_lsn = 0;
        std::uint64_t commits        = 0;
    };

    /// 一次 checkpoint 的结果。
    struct CheckpointStats {
        std::size_t   pages_written    = 0;
        std::uint64_t redo_lsn         = 0;
        std::size_t   segments_removed = 0;
    };

    /// 打开时恢复过程的结论。
    struct RecoveryReport {
        std::optional<std::uint64_t> torn_at;
        std::string                  reason;
        std::uint64_t                replayed_batches = 0;
        std::uint64_t                replayed_pages   = 0;
        std::uint64_t                end_lsn          = 0;
        std::uint64_t                checkpoint_lsn   = 0;
    };

    /// 单写者事务: 页副本、分配、释放与提交。
    ///
    /// 事务由 `PageStore::begin()` 创建; `commit()` 或 `rollback()` 之后不可再用。
    class PageTx {
    public:
        PageTx(const PageTx &)            = delete;
        PageTx &operator=(const PageTx &) = delete;

        /// 事务视图下的页数(含本次分配)。
        [[nodiscard]] std::uint32_t page_count();

        /// 取一页的私有副本, 可原地修改。
        ///
        /// @throws WalStateError 事务已结束, 或该页在本次事务里已释放
        /// @throws WalCorruptError 页号越界
        std::span<std::uint8_t> get(std::uint32_t pgno);

        /// 分配一页: 优先复用空闲页, 否则追加到文件末尾。
        ///
        /// @throws WalStateError 事务已结束
        /// @throws WalCorruptError 空闲页链表指向非法页号
        std::uint32_t allocate();

        /// 释放一页, 压入空闲页链表。
        ///
        /// @throws WalStateError 事务已结束, 或该页已释放
        /// @throws WalCorruptError 页号越界
        void free(std::uint32_t pgno);

        /// 提交事务: 变化页按页号升序写 WAL, 发布到缓冲池, 等本批落盘后返回。
        ///
        /// 页面在 WAL 追加完成时就进入缓冲池, 事务位同时释放; 后来者可以在本次 `fsync`
        /// 期间继续准备并提交, 多批提交共享同一次落盘。
        ///
        /// @return 提交记录的 LSN; 无变化时返回当前 WAL 末尾, 不写任何记录
        /// @throws WalStateError 事务已结束
        std::uint64_t commit();

        /// 回滚事务: 丢弃全部私有副本。
        ///
        /// @throws WalStateError 事务已结束
        void rollback();

    private:
        friend class PageStore;

        explicit PageTx(PageStore &store) : store_(store) {}

        void                      ensure_alive() const;
        void                      ensure_page0();
        [[nodiscard]] Page0Header page0() const;
        void                      store_page0(const Page0Header &header);
        void                      finish();

        PageStore                                         &store_;
        std::map<std::uint32_t, std::vector<std::uint8_t>> copies_;
        std::set<std::uint32_t>                            new_pages_;
        std::set<std::uint32_t>                            freed_;
        bool                                               done_ = false;
    };

    /// 只读视图: 读页 0 与 WAL, 把最后一个 checkpoint 之后的已提交批次重放到内存。
    ///
    /// 打开时建立一次快照; `refresh()` 从自己的 `end_lsn()` 继续扫描, 把新提交的批次叠到
    /// 内存页上。写者独占 `store.lock` 不影响本类型: 数据文件只会被刷脏写到脏页, 而有 WAL
    /// 记录的页在重放里会被整页镜像或增量覆盖。
    class StoreReader {
    public:
        /// 打开库目录建立只读视图。
        ///
        /// @param path 库目录
        /// @throws std::system_error 数据文件缺失或打不开
        /// @throws WalFormatError 页 0 或段头格式不符
        /// @throws WalCorruptError 数据文件缺页或页校验不符
        explicit StoreReader(std::filesystem::path path);

        /// 已重放到的提交末尾 LSN; 没有已提交批次时等于重放起点。
        [[nodiscard]] std::uint64_t end_lsn() const { return end_lsn_; }

        /// 追到当前 WAL 可见的末尾, 返回本次重放的记录数。
        ///
        /// WAL 段已被 checkpoint 回收时从数据文件与最新 checkpoint 重新建立快照。
        std::size_t refresh();

        /// 轮询到 `end_lsn() >= lsn`; `timeout` 为空表示一直等。
        ///
        /// @return 是否在超时前到达目标
        bool wait_for_lsn(std::uint64_t lsn, std::optional<std::chrono::milliseconds> timeout);

        /// 已提交的页数(含页 0), 跟随重放后的页 0。
        [[nodiscard]] std::uint32_t page_count() const;

        /// 读取一页的已提交内容。
        ///
        /// @param pgno 页号
        /// @return 页内容
        /// @throws WalCorruptError 页号越界、数据文件缺页或页校验不符
        [[nodiscard]] std::vector<std::uint8_t> get(std::uint32_t pgno) const;

    private:
        [[nodiscard]] std::vector<std::uint8_t> read_file(std::uint32_t pgno) const;
        std::size_t                             reload();
        std::size_t                             apply(const WalScan &scan, std::uint64_t from_lsn);
        [[nodiscard]] WalScan                   scan_wal(std::uint64_t from_lsn) const;

        std::filesystem::path                              data_path_;
        std::filesystem::path                              wal_dir_;
        std::filesystem::path                              crc_path_;
        Page0Header                                        header_;
        std::map<std::uint32_t, std::vector<std::uint8_t>> pages_;
        std::uint64_t                                      end_lsn_ = 0;
    };

    /// 以 WAL 为核心的页存储: 事务、页分配、提交、checkpoint 与打开即恢复。
    ///
    /// 一个库目录由 `store.data`(定长页) 与 `wal/`(段文件) 组成。提交先按页号升序把变化页
    /// 写进 WAL, 追加完成后放进缓冲池并释放事务位; `commit` 等本批 LSN 落盘后返回。
    /// 并发提交共享同一次 `fsync`, 后一批可以在前一批等待落盘时继续追加。
    class PageStore {
    public:
        /// 打开或建库。
        ///
        /// @param path 库目录; 不存在时自动建库
        /// @param config 页大小、段大小、缓冲池与 checkpoint 配置
        /// @param store_id 仅建库时生效的 16 字节库标识; `std::nullopt` 随机生成
        /// @throws WalFormatError 页 0 或段头的格式身份与配置不符
        /// @throws WalCorruptError 数据文件与 WAL 段状态互相矛盾
        /// @throws WalSizeError 配置非法
        explicit PageStore(std::filesystem::path      path,
                           const StoreConfig         &config         = {},
                           std::optional<StoreId>     store_id       = std::nullopt,
                           std::optional<std::string> debug_crash_at = std::nullopt);

        ~PageStore();

        PageStore(const PageStore &)            = delete;
        PageStore &operator=(const PageStore &) = delete;

        /// 建库时确定、随数据文件与段文件复制的 16 字节库标识。
        [[nodiscard]] const StoreId &store_id() const { return store_id_; }

        /// 已提交的页数(含页 0)。
        [[nodiscard]] std::uint32_t page_count() const;

        /// 读取一页的已提交内容。
        ///
        /// @throws WalCorruptError 页号越界
        std::vector<std::uint8_t> get(std::uint32_t pgno);

        [[nodiscard]] StoreStats stats();

        /// 打开时的恢复结论。
        [[nodiscard]] const RecoveryReport &recovery() const { return recovery_; }

        /// 开始一个写事务; 同一时刻只允许一个未提交事务。
        ///
        /// 提交者在等待 WAL 落盘期间已经释放事务位, 所以另一个线程可以开始下一个事务;
        /// 两者的提交仍按 WAL 追加顺序串行。
        ///
        /// @throws WalStateError 已有未结束的事务
        std::unique_ptr<PageTx> begin();

        /// 把缓冲池中的脏页写回数据文件(不 `fsync`)。
        ///
        /// @return 写回的页数
        std::size_t flush();

        /// 刷盘并推进 redo 点, 回收 redo 之前的整段。
        ///
        /// @throws WalStateError 有未结束的写事务
        CheckpointStats checkpoint();

        void close();

    private:
        friend class PageTx;

        [[nodiscard]] Page0Header               open_data(const std::optional<StoreId> &store_id);
        std::pair<std::uint64_t, std::uint64_t> replay(const WalScan &scan);
        std::uint64_t                           commit(PageTx &tx);
        void                                    await_durable(std::uint64_t commit_lsn);
        std::uint64_t                           append_full_page(std::uint32_t                 pgno,
                                                                 std::span<const std::uint8_t> page,
                                                                 std::uint64_t                 prev,
                                                                 std::uint64_t                 batch_start);
        CheckpointStats                         checkpoint_locked(std::size_t recycle_limit);
        void                                    background_checkpoint();
        void                                    flush_loop();
        void                                    require_no_tx() const;
        void                                    maybe_crash(const char *stage) const;

        std::filesystem::path                                        root_;
        std::filesystem::path                                        data_path_;
        std::filesystem::path                                        wal_dir_;
        StoreConfig                                                  config_;
        StoreId                                                      store_id_{};
        std::uint32_t                                                page_count_ = 1;
        std::uint32_t                                                free_head_  = 0;
        std::uint32_t                                                free_pages_ = 0;
        std::unique_ptr<WalLog>                                      log_;
        std::unique_ptr<Pager>                                       pager_;
        std::uint64_t                                                last_record_lsn_     = 0;
        std::uint64_t                                                last_checkpoint_lsn_ = 0;
        std::unordered_map<std::uint32_t, std::vector<std::uint8_t>> images_;
        std::uint64_t                                                commits_ = 0;
        std::optional<std::string>                                   debug_crash_at_;
        RecoveryReport                                               recovery_;
        bool                                                         tx_open_   = false;
        PageTx                                                      *active_tx_ = nullptr;
        bool                                                         closed_    = false;
        mutable std::recursive_mutex                                 mutex_;
        std::mutex                                                   checkpoint_mutex_;
        std::condition_variable_any                                  sync_cv_;
        bool                                                         syncing_ = false;
        std::exception_ptr                                           sync_error_;
        std::exception_ptr                                           checkpoint_error_;
        FileLock                                                     lock_;
        std::thread                                                  flush_thread_;
        std::mutex                                                   flush_cv_mutex_;
        std::condition_variable                                      flush_cv_;
        bool                                                         flush_stop_ = false;
    };

}  // namespace panshi::wal
