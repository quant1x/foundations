// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <chrono>
#include <mutex>
#include <random>
#include <string>
#include <system_error>
#include <utility>

#include "panshi/wal/file.h"
#include "panshi/wal/lock.h"
#include "panshi/wal/log.h"
#include "panshi/wal/pager.h"
#include "panshi/wal/reader.h"
#include "panshi/wal/store.h"

namespace panshi::wal {

    namespace {

        void validate_config(const StoreConfig &config) {
            validate_page_size(config.page_size);
            validate_segment_size(config.segment_size, config.page_size);
            if (config.pool_bytes <= 0) {
                throw WalSizeError("pool_bytes 必须为正, 收到 " + std::to_string(config.pool_bytes));
            }
            if (config.auto_checkpoint_bytes && *config.auto_checkpoint_bytes == 0) {
                throw WalSizeError("auto_checkpoint_bytes 必须为正或 std::nullopt");
            }
            if (config.flush_interval_ms < 0) {
                throw WalSizeError("flush_interval_ms 不能为负");
            }
        }

        std::optional<std::pair<std::uint32_t, std::span<const std::uint8_t>>>
        diff_span(const std::vector<std::uint8_t> &base, const std::vector<std::uint8_t> &page) {
            std::size_t start = 0;
            while (start < page.size() && base[start] == page[start]) {
                ++start;
            }
            if (start == page.size()) {
                return std::nullopt;
            }
            std::size_t end = page.size() - 1;
            while (base[end] == page[end]) {
                --end;
            }
            return std::pair<std::uint32_t, std::span<const std::uint8_t>>{
                static_cast<std::uint32_t>(start), std::span<const std::uint8_t>(page).subspan(start, end - start + 1)};
        }

        std::vector<std::uint8_t> uint32_bytes(std::uint32_t value) {
            std::vector<std::uint8_t> buf(4);
            write_u32(buf, 0, value);
            return buf;
        }

    }  // namespace

    // ---- StoreReader ------------------------------------------------------

    StoreReader::StoreReader(std::filesystem::path path)
        : data_path_(std::move(path) / "store.data")
        , wal_dir_(data_path_.parent_path() / "wal")
        , crc_path_(data_path_.parent_path() / "store.crc") {
        reload();
    }

    std::size_t StoreReader::refresh() {
        try {
            const WalScan scan = scan_wal(end_lsn_);
            return apply(scan, end_lsn_);
        } catch (const WalPurgedError &) {
            return reload();
        }
    }

    bool StoreReader::wait_for_lsn(std::uint64_t lsn, std::optional<std::chrono::milliseconds> timeout) {
        if (end_lsn_ >= lsn) {
            return true;
        }
        std::optional<std::chrono::steady_clock::time_point> deadline;
        if (timeout.has_value()) {
            deadline = std::chrono::steady_clock::now() + *timeout;
        }
        while (true) {
            refresh();
            if (end_lsn_ >= lsn) {
                return true;
            }
            if (deadline.has_value() && std::chrono::steady_clock::now() >= *deadline) {
                return false;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
    }

    std::uint32_t StoreReader::page_count() const {
        const auto entry = pages_.find(0);
        if (entry == pages_.end()) {
            return header_.page_count;
        }
        return decode_page0(entry->second).page_count;
    }

    std::vector<std::uint8_t> StoreReader::get(std::uint32_t pgno) const {
        const std::uint32_t count = page_count();
        if (pgno < 1 || pgno >= count) {
            throw WalCorruptError("页号 " + std::to_string(pgno) + " 越界: 当前页数 " + std::to_string(count));
        }
        const auto entry = pages_.find(pgno);
        if (entry != pages_.end()) {
            return entry->second;
        }
        return read_file(pgno);
    }

    std::size_t StoreReader::reload() {
        File                file      = File::open(data_path_);
        const std::uint64_t size      = file.size();
        const std::size_t   head_size = static_cast<std::size_t>(std::min<std::uint64_t>(size, PAGE0_HEADER_SIZE));
        std::vector<std::uint8_t> head(head_size);
        if (!head.empty()) {
            file.read_exact(0, head);
        }
        header_ = decode_page0(head);
        if (file.size() < header_.page_size) {
            throw WalCorruptError("数据文件只有 " + std::to_string(file.size()) + " 字节, 不足一页");
        }
        pages_.clear();
        const WalScan       scan       = scan_wal(0);
        const WalRecord    *checkpoint = scan.last_checkpoint();
        const std::uint64_t redo = checkpoint != nullptr ? decode_checkpoint_payload(checkpoint->payload).redo_lsn : 0;
        end_lsn_                 = redo;
        return apply(scan, redo);
    }

    WalScan StoreReader::scan_wal(std::uint64_t from_lsn) const {
        const WalReader reader(wal_dir_, header_.page_size, header_.segment_size, header_.store_id);
        return reader.scan(from_lsn);
    }

    std::vector<std::uint8_t> StoreReader::read_file(std::uint32_t pgno) const {
        File                      file   = File::open(data_path_);
        const std::uint64_t       offset = static_cast<std::uint64_t>(pgno) * header_.page_size;
        std::vector<std::uint8_t> data(header_.page_size);
        if (file.size() < offset + header_.page_size) {
            throw WalCorruptError("数据文件缺页 " + std::to_string(pgno));
        }
        file.read_exact(offset, data);
        std::vector<std::uint8_t> raw(4);
        try {
            File crc = File::open(crc_path_);
            if (crc.size() < static_cast<std::uint64_t>(pgno) * 4 + 4) {
                throw WalCorruptError("页 " + std::to_string(pgno) + " 缺少校验值");
            }
            crc.read_exact(static_cast<std::uint64_t>(pgno) * 4, raw);
        } catch (const std::system_error &error) {
            throw WalCorruptError("页 " + std::to_string(pgno) + " 缺少校验表: " + error.what());
        }
        if (crc32c(data) != read_u32(raw, 0)) {
            throw WalCorruptError("页 " + std::to_string(pgno) + " CRC 不符");
        }
        return data;
    }

    std::size_t StoreReader::apply(const WalScan &scan, std::uint64_t from_lsn) {
        std::size_t applied = 0;
        for (const WalBatch &batch : scan.batches) {
            if (batch.end_lsn <= from_lsn) {
                continue;
            }
            for (const WalRecord &record : batch.records) {
                if (record.kind == KIND_PAGE_DELTA) {
                    const DecodedDelta        delta = decode_delta(record.payload, header_.page_size);
                    std::vector<std::uint8_t> page;
                    const auto                entry = pages_.find(delta.pgno);
                    if (entry != pages_.end()) {
                        page = std::move(entry->second);
                        pages_.erase(entry);
                    } else {
                        page = read_file(delta.pgno);
                    }
                    std::copy(delta.chunk.begin(),
                              delta.chunk.end(),
                              page.begin() + static_cast<std::ptrdiff_t>(delta.offset));
                    pages_[delta.pgno] = std::move(page);
                } else {
                    const std::uint32_t pgno = read_u32(record.payload, 0);
                    pages_[pgno] = std::vector<std::uint8_t>(record.payload.begin() + 8, record.payload.end());
                }
                ++applied;
            }
            end_lsn_ = batch.end_lsn;
        }
        return applied;
    }

    // ---- PageStore --------------------------------------------------------

    PageStore::PageStore(std::filesystem::path      path,
                         const StoreConfig         &config,
                         std::optional<StoreId>     store_id,
                         std::optional<std::string> debug_crash_at)
        : root_(std::move(path)), config_(config), debug_crash_at_(std::move(debug_crash_at)) {
        validate_config(config_);
        std::error_code error;
        std::filesystem::create_directories(root_, error);
        if (error) {
            throw std::system_error(error, "创建库目录 " + root_.string());
        }
        data_path_ = root_ / "store.data";
        wal_dir_   = root_ / "wal";
        lock_      = acquire_lock(root_ / "store.lock");
        try {
            const Page0Header header = open_data(store_id);
            store_id_                = header.store_id;
            page_count_              = header.page_count;
            free_pages_              = header.free_pages;

            const WalReader reader(wal_dir_, config_.page_size, config_.segment_size, store_id_);
            const WalScan   scan = reader.scan(0);
            log_                 = std::make_unique<WalLog>(
                wal_dir_, config_.page_size, config_.segment_size, store_id_, header.generation);
            pager_ = std::make_unique<Pager>(data_path_, config_.page_size, config_.pool_bytes, *log_);
            pager_->ensure_crcs(header.page_count);

            const auto [batches, pages] = replay(scan);
            pager_->flush(true);
            const Page0Header refreshed = decode_page0(pager_->read(0));
            page_count_                 = refreshed.page_count;
            free_head_                  = refreshed.free_head;
            free_pages_                 = refreshed.free_pages;
            pager_->truncate_pages(page_count_);
            log_->resume(scan.end_lsn);

            last_checkpoint_lsn_ = scan.last_checkpoint() != nullptr ? scan.last_checkpoint()->lsn : 0;
            last_record_lsn_     = scan.last_record_lsn();
            recovery_ = RecoveryReport{scan.torn_at, scan.reason, batches, pages, scan.end_lsn, last_checkpoint_lsn_};
            fsync_dir(root_);
            if (config_.flush_interval_ms > 0 || config_.auto_checkpoint_bytes.has_value()) {
                flush_thread_ = std::thread([this] { flush_loop(); });
            }
        } catch (...) {
            lock_.release();
            throw;
        }
    }

    PageStore::~PageStore() {
        try {
            close();
        } catch (...) {
            // 析构不抛出: 文件由 File 的析构兜底关闭。
        }
    }

    std::uint32_t PageStore::page_count() const {
        std::lock_guard lock(mutex_);
        return page_count_;
    }

    std::vector<std::uint8_t> PageStore::get(std::uint32_t pgno) {
        std::lock_guard lock(mutex_);
        if (pgno < 1 || pgno >= page_count_) {
            throw WalCorruptError("页号 " + std::to_string(pgno) + " 越界: 当前页数 " + std::to_string(page_count_));
        }
        return pager_->read(pgno);
    }

    StoreStats PageStore::stats() {
        std::lock_guard lock(mutex_);
        StoreStats      stats;
        stats.page_count     = page_count_;
        stats.free_pages     = free_pages_;
        stats.cached_pages   = pager_->cached_pages();
        stats.dirty_pages    = pager_->dirty_pages();
        stats.pool_hits      = pager_->hits();
        stats.pool_misses    = pager_->misses();
        stats.oldest_lsn     = log_->oldest_lsn();
        stats.next_lsn       = log_->next_lsn();
        stats.durable_lsn    = log_->durable_lsn();
        stats.segment_count  = log_->segment_count();
        stats.wal_bytes      = log_->size_bytes();
        stats.checkpoint_lsn = last_checkpoint_lsn_;
        stats.commits        = commits_;
        return stats;
    }

    std::unique_ptr<PageTx> PageStore::begin() {
        std::lock_guard lock(mutex_);
        if (tx_open_) {
            throw WalStateError("已有未结束的写事务");
        }
        std::unique_ptr<PageTx> tx(new PageTx(*this));
        tx_open_   = true;
        active_tx_ = tx.get();
        return tx;
    }

    std::size_t PageStore::flush() {
        std::lock_guard lock(mutex_);
        return pager_->flush(false);
    }

    CheckpointStats PageStore::checkpoint() {
        std::unique_lock lock(mutex_);
        sync_cv_.wait(lock, [this] { return !syncing_; });
        return checkpoint_locked(0);
    }

    CheckpointStats PageStore::checkpoint_locked(std::size_t recycle_limit) {
        require_no_tx();
        log_->sync();
        const std::size_t pages = pager_->flush(true);
        maybe_crash("after_data_flush");
        const std::uint64_t redo_lsn       = log_->next_lsn() + align_up(RECORD_HEADER_SIZE + CHECKPOINT_PAYLOAD_SIZE);
        const std::uint64_t checkpoint_lsn = log_->append(
            KIND_CHECKPOINT, last_record_lsn_, 0, encode_checkpoint_payload(redo_lsn, page_count_));
        log_->sync();
        maybe_crash("after_checkpoint_record");
        images_.clear();
        last_record_lsn_          = checkpoint_lsn;
        last_checkpoint_lsn_      = checkpoint_lsn;
        const std::size_t removed = log_->recycle_limited(segment_of(redo_lsn, config_.segment_size), recycle_limit);
        return CheckpointStats{pages, redo_lsn, removed};
    }

    void PageStore::close() {
        if (flush_thread_.joinable()) {
            {
                std::lock_guard stop_lock(flush_cv_mutex_);
                flush_stop_ = true;
            }
            flush_cv_.notify_all();
            flush_thread_.join();
        }
        std::unique_lock lock(mutex_);
        sync_cv_.wait(lock, [this] { return !syncing_; });
        if (closed_) {
            return;
        }
        closed_ = true;
        if (active_tx_ != nullptr) {
            active_tx_->done_ = true;
            active_tx_        = nullptr;
        }
        tx_open_ = false;
        if (pager_) {
            pager_->close();
        }
        if (log_) {
            log_->close();
        }
        lock_.release();
    }

    Page0Header PageStore::open_data(const std::optional<StoreId> &store_id) {
        std::error_code     error;
        const bool          exists = std::filesystem::exists(data_path_, error);
        const std::uint64_t size   = exists ? std::filesystem::file_size(data_path_, error) : 0;
        if (exists && size > 0) {
            if (size < PAGE0_HEADER_SIZE) {
                throw WalCorruptError("数据文件只有 " + std::to_string(size) + " 字节, 不足页 0 头");
            }
            std::vector<std::uint8_t> raw(PAGE0_HEADER_SIZE);
            File                      file = File::open(data_path_);
            file.read_exact(0, raw);
            const Page0Header header = decode_page0(raw);
            if (header.page_size != config_.page_size) {
                throw WalFormatError("page_size 不一致: 库是 " + std::to_string(header.page_size) + ", 配置是 " +
                                     std::to_string(config_.page_size));
            }
            if (size < header.page_size) {
                throw WalCorruptError("数据文件只有 " + std::to_string(size) + " 字节, 不足一页");
            }
            if (header.segment_size != config_.segment_size) {
                throw WalFormatError("segment_size 不一致: 库是 " + std::to_string(header.segment_size) + ", 配置是 " +
                                     std::to_string(config_.segment_size));
            }
            if (store_id && header.store_id != *store_id) {
                throw WalFormatError("store_id 与已有库不一致");
            }
            return header;
        }

        if (!list_segments(wal_dir_).empty()) {
            throw WalCorruptError("数据文件缺失但 WAL 段存在, 拒绝建库");
        }
        StoreId identifier{};
        if (store_id) {
            identifier = *store_id;
        } else {
            std::random_device device;
            for (auto &byte : identifier) {
                byte = static_cast<std::uint8_t>(device());
            }
        }
        Page0Header header;
        header.page_size    = config_.page_size;
        header.page_count   = 1;
        header.segment_size = config_.segment_size;
        header.store_id     = identifier;
        header.generation   = 1;

        std::vector<std::uint8_t> raw(config_.page_size, 0);
        const auto                encoded = encode_page0(header);
        std::copy(encoded.begin(), encoded.end(), raw.begin());
        File file = File::truncate_create(data_path_);
        file.write_at(0, raw);
        file.sync();
        file.close();
        fsync_dir(root_);
        return header;
    }

    std::pair<std::uint64_t, std::uint64_t> PageStore::replay(const WalScan &scan) {
        const WalRecord    *checkpoint = scan.last_checkpoint();
        const std::uint64_t redo = checkpoint != nullptr ? decode_checkpoint_payload(checkpoint->payload).redo_lsn : 0;
        std::uint64_t       batches = 0;
        std::uint64_t       pages   = 0;
        for (const WalBatch &batch : scan.batches) {
            if (batch.start_lsn < redo) {
                continue;
            }
            ++batches;
            for (const WalRecord &record : batch.records) {
                if (record.kind == KIND_PAGE_DELTA) {
                    const DecodedDelta delta = decode_delta(record.payload, config_.page_size);
                    pager_->replay_patch(delta.pgno, delta.offset, delta.chunk);
                } else {
                    const std::uint32_t pgno = read_u32(record.payload, 0);
                    pager_->replay_write(pgno, std::span<const std::uint8_t>(record.payload).subspan(8));
                }
                ++pages;
            }
        }
        return {batches, pages};
    }

    std::uint64_t PageStore::commit(PageTx &tx) {
        std::unique_lock lock(mutex_);
        if (sync_error_) {
            std::rethrow_exception(sync_error_);
        }
        if (checkpoint_error_) {
            std::rethrow_exception(checkpoint_error_);
        }
        std::vector<std::uint32_t> changed;
        for (const auto &[pgno, data] : tx.copies_) {
            if (tx.new_pages_.contains(pgno)) {
                changed.push_back(pgno);
                continue;
            }
            if (data != pager_->read(pgno)) {
                changed.push_back(pgno);
            }
        }
        std::sort(changed.begin(), changed.end());
        const std::uint32_t page_count = tx.page_count();
        if (changed.empty()) {
            tx.finish();
            return log_->next_lsn();
        }

        const std::uint64_t batch_start = log_->next_lsn();
        std::uint64_t       prev        = last_record_lsn_;
        std::size_t         written     = 0;
        for (const std::uint32_t pgno : changed) {
            const std::vector<std::uint8_t> &page  = tx.copies_.at(pgno);
            const auto                       found = images_.find(pgno);
            if (found != images_.end()) {
                const auto span = diff_span(found->second, page);
                if (!span.has_value()) {
                    continue;
                }
                const auto [offset, chunk] = *span;
                if (12 + chunk.size() < 8 + config_.page_size) {
                    const auto payload = encode_delta_payload(pgno, offset, chunk);
                    prev               = log_->append(KIND_PAGE_DELTA, prev, batch_start, payload);
                } else {
                    prev = append_full_page(pgno, page, prev, batch_start);
                }
            } else {
                prev = append_full_page(pgno, page, prev, batch_start);
            }
            images_.insert_or_assign(pgno, page);
            ++written;
        }
        if (written == 0) {
            tx.finish();
            return log_->next_lsn();
        }
        const std::uint64_t commit_lsn = log_->append(KIND_COMMIT, prev, batch_start, uint32_bytes(page_count));
        maybe_crash("after_wal_append");
        for (const std::uint32_t pgno : changed) {
            pager_->write(pgno, tx.copies_.at(pgno), commit_lsn);
        }
        if (tx.copies_.contains(0)) {
            const Page0Header header = tx.page0();
            page_count_              = header.page_count;
            free_head_               = header.free_head;
            free_pages_              = header.free_pages;
        }
        last_record_lsn_ = commit_lsn;
        ++commits_;
        tx.finish();
        lock.unlock();

        await_durable(commit_lsn);
        maybe_crash("after_wal_sync");
        maybe_crash("after_pool_apply");
        return commit_lsn;
    }

    std::uint64_t PageStore::append_full_page(std::uint32_t                 pgno,
                                              std::span<const std::uint8_t> page,
                                              std::uint64_t                 prev,
                                              std::uint64_t                 batch_start) {
        std::vector<std::uint8_t> payload(8 + config_.page_size, 0);
        write_u32(payload, 0, pgno);
        std::copy(page.begin(), page.end(), payload.begin() + 8);
        return log_->append(KIND_PAGE, prev, batch_start, payload);
    }

    void PageStore::flush_loop() {
        const auto       interval = std::chrono::milliseconds(config_.flush_interval_ms > 0 ? config_.flush_interval_ms
                                                                                            : 100);
        std::unique_lock lock(flush_cv_mutex_);
        while (!flush_stop_) {
            if (flush_cv_.wait_for(lock, interval) != std::cv_status::timeout) {
                continue;
            }
            lock.unlock();
            std::size_t removed = 0;
            try {
                std::unique_lock store_lock(mutex_);
                if (config_.flush_interval_ms > 0) {
                    pager_->flush(false);
                }
                const std::uint64_t keep    = segment_of(last_checkpoint_lsn_, config_.segment_size);
                const bool          backlog = log_->oldest_lsn() < keep * config_.segment_size;
                if (!tx_open_ && !syncing_ && config_.auto_checkpoint_bytes &&
                    (log_->next_lsn() - last_checkpoint_lsn_ >= *config_.auto_checkpoint_bytes || backlog)) {
                    removed = checkpoint_locked(4).segments_removed;
                } else {
                    store_lock.unlock();
                    lock.lock();
                    continue;
                }
                (void)removed;
            } catch (...) {
                std::lock_guard store_lock(mutex_);
                checkpoint_error_ = std::current_exception();
                return;
            }
            lock.lock();
        }
    }

    void PageStore::await_durable(std::uint64_t commit_lsn) {
        if (!config_.sync) {
            return;
        }
        std::unique_lock lock(mutex_);
        while (true) {
            if (log_->durable_lsn() >= commit_lsn) {
                return;
            }
            if (sync_error_) {
                std::rethrow_exception(sync_error_);
            }
            if (syncing_) {
                sync_cv_.wait(lock);
                continue;
            }
            log_->flush();
            const std::uint64_t target = log_->next_lsn();
            File                handle = log_->sync_handle();
            syncing_                   = true;
            lock.unlock();
            try {
                handle.sync();
            } catch (...) {
                lock.lock();
                sync_error_ = std::current_exception();
                syncing_    = false;
                sync_cv_.notify_all();
                throw;
            }
            lock.lock();
            log_->mark_durable(target);
            syncing_ = false;
            sync_cv_.notify_all();
        }
    }

    void PageStore::require_no_tx() const {
        if (tx_open_) {
            throw WalStateError("有未结束的写事务, 不能 checkpoint");
        }
    }

    void PageStore::maybe_crash(const char *stage) const {
        if (debug_crash_at_.has_value() && *debug_crash_at_ == stage) {
            throw WalCrashInjected(std::string("注入崩溃: ") + stage);
        }
    }

    // ---- PageTx -----------------------------------------------------------

    std::uint32_t PageTx::page_count() {
        const auto found = copies_.find(0);
        if (found != copies_.end()) {
            return decode_page0(found->second).page_count;
        }
        return store_.page_count_;
    }

    std::span<std::uint8_t> PageTx::get(std::uint32_t pgno) {
        ensure_alive();
        const std::uint32_t limit = page_count();
        if (pgno < 1 || pgno >= limit) {
            throw WalCorruptError("页号 " + std::to_string(pgno) + " 越界: 当前页数 " + std::to_string(limit));
        }
        if (freed_.contains(pgno)) {
            throw WalStateError("页 " + std::to_string(pgno) + " 已在本次事务中释放");
        }
        auto found = copies_.find(pgno);
        if (found == copies_.end()) {
            std::vector<std::uint8_t> data;
            {
                std::lock_guard lock(store_.mutex_);
                data = store_.pager_->read(pgno);
            }
            found = copies_.emplace(pgno, std::move(data)).first;
        }
        return std::span<std::uint8_t>(found->second);
    }

    std::uint32_t PageTx::allocate() {
        ensure_alive();
        ensure_page0();
        Page0Header   header = page0();
        std::uint32_t pgno   = 0;
        if (header.free_head != 0) {
            pgno = header.free_head;
            if (pgno < 1 || pgno >= header.page_count) {
                throw WalCorruptError("空闲页链表指向非法页号 " + std::to_string(pgno));
            }
            auto found = copies_.find(pgno);
            if (found == copies_.end()) {
                std::vector<std::uint8_t> data;
                {
                    std::lock_guard lock(store_.mutex_);
                    data = store_.pager_->read(pgno);
                }
                found = copies_.emplace(pgno, std::move(data)).first;
            }
            header.free_head = read_u32(found->second, 0);
            --header.free_pages;
            copies_.at(pgno).assign(store_.config_.page_size, 0);
            new_pages_.insert(pgno);
            freed_.erase(pgno);
        } else {
            pgno = header.page_count;
            ++header.page_count;
            copies_.emplace(pgno, std::vector<std::uint8_t>(store_.config_.page_size, 0));
            new_pages_.insert(pgno);
        }
        store_page0(header);
        return pgno;
    }

    void PageTx::free(std::uint32_t pgno) {
        ensure_alive();
        const std::uint32_t limit = page_count();
        if (pgno < 1 || pgno >= limit) {
            throw WalCorruptError("页号 " + std::to_string(pgno) + " 越界: 当前页数 " + std::to_string(limit));
        }
        if (freed_.contains(pgno)) {
            throw WalStateError("页 " + std::to_string(pgno) + " 已释放");
        }
        ensure_page0();
        Page0Header header = page0();
        auto        found  = copies_.find(pgno);
        if (found == copies_.end()) {
            std::vector<std::uint8_t> data;
            {
                std::lock_guard lock(store_.mutex_);
                data = store_.pager_->read(pgno);
            }
            found = copies_.emplace(pgno, std::move(data)).first;
        }
        std::vector<std::uint8_t> &page = found->second;
        std::fill(page.begin(), page.end(), std::uint8_t{0});
        write_u32(page, 0, header.free_head);
        header.free_head = pgno;
        ++header.free_pages;
        store_page0(header);
        freed_.insert(pgno);
    }

    std::uint64_t PageTx::commit() {
        ensure_alive();
        return store_.commit(*this);
    }

    void PageTx::rollback() {
        ensure_alive();
        copies_.clear();
        new_pages_.clear();
        freed_.clear();
        finish();
    }

    void PageTx::ensure_alive() const {
        if (done_) {
            throw WalStateError("事务已结束");
        }
    }

    void PageTx::ensure_page0() {
        if (copies_.contains(0)) {
            return;
        }
        std::vector<std::uint8_t> data;
        {
            std::lock_guard lock(store_.mutex_);
            data = store_.pager_->read(0);
        }
        copies_.emplace(0, std::move(data));
    }

    Page0Header PageTx::page0() const {
        return decode_page0(copies_.at(0));
    }

    void PageTx::store_page0(const Page0Header &header) {
        const auto                 encoded = encode_page0(header);
        std::vector<std::uint8_t> &page    = copies_.at(0);
        std::copy(encoded.begin(), encoded.end(), page.begin());
    }

    void PageTx::finish() {
        done_             = true;
        store_.tx_open_   = false;
        store_.active_tx_ = nullptr;
    }

}  // namespace panshi::wal
