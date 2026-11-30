// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 页存储门脸: 事务、页分配、提交、checkpoint 与打开即恢复。
//!
//! 与 Python 侧 `panshi/wal/store.py` 同义。一个库目录由 `store.data` 与 `wal/` 组成;
//! 写事务在私有页副本上修改, 提交时按页号升序把整页镜像写进 WAL, `fsync` 后才发布到缓冲池。

use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread::JoinHandle;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use crate::wal::errors::{Result, WalError};
use crate::wal::format as fmt;
use crate::wal::lock::FileLock;
use crate::wal::log::WalLog;
use crate::wal::pager::Pager;
use crate::wal::reader::{WalReader, WalScan};

/// 业务侧传入的库配置, 一经建库即成为格式身份的一部分。
#[derive(Debug, Clone)]
pub struct StoreConfig {
    pub page_size: u32,
    pub segment_size: u64,
    pub pool_bytes: usize,
    pub auto_checkpoint_bytes: Option<u64>,
    pub flush_interval_ms: Option<u64>,
    pub sync: bool,
}

impl Default for StoreConfig {
    fn default() -> Self {
        Self {
            page_size: fmt::DEFAULT_PAGE_SIZE,
            segment_size: fmt::DEFAULT_SEGMENT_SIZE,
            pool_bytes: fmt::DEFAULT_POOL_BYTES,
            auto_checkpoint_bytes: Some(fmt::DEFAULT_AUTO_CHECKPOINT_BYTES),
            flush_interval_ms: None,
            sync: true,
        }
    }
}

impl StoreConfig {
    /// 校验尺寸参数。
    ///
    /// # 错误
    /// 页大小、段大小或缓冲池非法时返回 [`WalError::Size`]。
    pub fn validate(&self) -> Result<()> {
        fmt::validate_page_size(self.page_size)?;
        fmt::validate_segment_size(self.segment_size, self.page_size)?;
        if self.pool_bytes == 0 {
            return Err(WalError::Size("pool_bytes 必须为正".to_string()));
        }
        if self.auto_checkpoint_bytes == Some(0) {
            return Err(WalError::Size(
                "auto_checkpoint_bytes 必须为正或 None".to_string(),
            ));
        }
        if self.flush_interval_ms == Some(0) {
            return Err(WalError::Size(
                "flush_interval_ms 必须为正或 None".to_string(),
            ));
        }
        Ok(())
    }
}

/// 库的运行时统计。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoreStats {
    pub page_count: u32,
    pub free_pages: u32,
    pub cached_pages: usize,
    pub dirty_pages: usize,
    pub pool_hits: u64,
    pub pool_misses: u64,
    pub oldest_lsn: u64,
    pub next_lsn: u64,
    pub durable_lsn: u64,
    pub segment_count: usize,
    pub wal_bytes: u64,
    pub checkpoint_lsn: u64,
    pub commits: u64,
}

/// 一次 checkpoint 的结果。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CheckpointStats {
    pub pages_written: usize,
    pub redo_lsn: u64,
    pub segments_removed: u64,
}

/// 打开时恢复过程的结论。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RecoveryReport {
    pub torn_at: Option<u64>,
    pub reason: String,
    pub replayed_batches: u64,
    pub replayed_pages: u64,
    pub end_lsn: u64,
    pub checkpoint_lsn: u64,
}

/// 测试用崩溃注入点。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CrashStage {
    AfterWalAppend,
    AfterWalSync,
    AfterDataFlush,
    AfterCheckpointRecord,
    AfterPoolApply,
}

impl CrashStage {
    fn message(self) -> String {
        let name = match self {
            CrashStage::AfterWalAppend => "after_wal_append",
            CrashStage::AfterWalSync => "after_wal_sync",
            CrashStage::AfterDataFlush => "after_data_flush",
            CrashStage::AfterCheckpointRecord => "after_checkpoint_record",
            CrashStage::AfterPoolApply => "after_pool_apply",
        };
        format!("注入崩溃点: {name}")
    }
}

/// 受同一把锁保护的运行期状态: WAL 与缓冲池必须成对使用, 后台刷脏线程也走这把锁。
struct Inner {
    log: WalLog,
    pager: Pager,
    page_count: u32,
    free_pages: u32,
    last_record_lsn: u64,
    last_checkpoint_lsn: u64,
    images: std::collections::HashMap<u32, Vec<u8>>,
    commits: u64,
    syncing: bool,
    sync_error: Option<String>,
    maintenance_error: Option<String>,
    syncs: u64,
}

impl Inner {
    fn read_page(&mut self, pgno: u32) -> Result<Vec<u8>> {
        self.pager.read(&mut self.log, pgno)
    }

    fn write_page(&mut self, pgno: u32, data: &[u8], lsn: u64) -> Result<()> {
        self.pager.write(&mut self.log, pgno, data, lsn)
    }

    fn flush_pages(&mut self, sync: bool) -> Result<usize> {
        self.pager.flush(&mut self.log, sync)
    }
}

/// 后台刷脏线程的停止信号与句柄。
struct FlushRunner {
    stop: Arc<(Mutex<bool>, Condvar)>,
    handle: JoinHandle<()>,
}

/// 以 WAL 为核心的页存储。
///
/// 提交先按页号升序把变化页写进 WAL, 追加完成后放进缓冲池并释放事务位; `commit` 等本批
/// LSN 落盘后返回。并发提交共享同一次 `fsync`, 后一批可以在前一批等待落盘时继续追加。
pub struct PageStore {
    root: PathBuf,
    data_path: PathBuf,
    config: StoreConfig,
    store_id: [u8; fmt::STORE_ID_SIZE],
    recovery: RecoveryReport,
    debug_crash_at: Option<CrashStage>,
    inner: Arc<Mutex<Inner>>,
    writes: Arc<AtomicBool>,
    sync_cv: Condvar,
    #[cfg(test)]
    sync_fail: AtomicBool,
    checkpoint_lock: Arc<Mutex<()>>,
    flush_thread: Option<FlushRunner>,
    _lock: FileLock,
}

impl PageStore {
    /// 打开或建库。
    ///
    /// # 参数
    /// - `path`: 库目录
    /// - `config`: 页大小、段大小、缓冲池与 checkpoint 配置
    /// - `store_id`: 仅建库时生效的 16 字节库标识; `None` 自动生成
    ///
    /// # 错误
    /// 配置非法、页 0 或段头身份不符、数据文件与 WAL 状态矛盾。
    pub fn open(
        path: impl AsRef<Path>,
        config: StoreConfig,
        store_id: Option<[u8; fmt::STORE_ID_SIZE]>,
    ) -> Result<Self> {
        Self::open_impl(path.as_ref(), config, store_id, None)
    }

    /// 带崩溃注入点打开; 仅用于用例。
    ///
    /// # 参数
    /// - `path`: 库目录
    /// - `config`: 库配置
    /// - `store_id`: 建库时的库标识
    /// - `stage`: 注入点
    pub fn open_with_crash(
        path: impl AsRef<Path>,
        config: StoreConfig,
        store_id: Option<[u8; fmt::STORE_ID_SIZE]>,
        stage: CrashStage,
    ) -> Result<Self> {
        Self::open_impl(path.as_ref(), config, store_id, Some(stage))
    }

    fn open_impl(
        path: &Path,
        config: StoreConfig,
        store_id: Option<[u8; fmt::STORE_ID_SIZE]>,
        debug: Option<CrashStage>,
    ) -> Result<Self> {
        config.validate()?;
        fs::create_dir_all(path)?;
        let lock_file = crate::wal::lock::acquire(&path.join("store.lock"), false, false)?;
        let data_path = path.join("store.data");
        let wal_dir = path.join("wal");
        let header = open_data(&data_path, &wal_dir, &config, store_id)?;
        let sid = header.store_id;

        let scan = WalReader::new(&wal_dir, config.page_size, config.segment_size, sid)?.scan(0)?;
        let mut log = WalLog::open(
            &wal_dir,
            config.page_size,
            config.segment_size,
            sid,
            header.generation,
        )?;
        let mut pager = Pager::open(&data_path, config.page_size, config.pool_bytes)?;
        pager.ensure_crcs(header.page_count)?;

        let redo_lsn = match scan.last_checkpoint() {
            Some(checkpoint) => fmt::decode_checkpoint_payload(&checkpoint.payload)?.0,
            None => 0,
        };
        let mut replayed_batches = 0u64;
        let mut replayed_pages = 0u64;
        for batch in &scan.batches {
            if batch.start_lsn < redo_lsn {
                continue;
            }
            replayed_batches += 1;
            for record in &batch.records {
                if record.kind == fmt::KIND_PAGE_DELTA {
                    let (pgno, offset, chunk) =
                        fmt::decode_delta(&record.payload, config.page_size)?;
                    pager.replay_patch(pgno, offset, &chunk)?;
                } else {
                    let pgno = u32::from_le_bytes(
                        record.payload[0..4].try_into().expect("载荷长度已校验"),
                    );
                    pager.replay_write(pgno, &record.payload[8..])?;
                }
                replayed_pages += 1;
            }
        }
        pager.flush(&mut log, true)?;
        let refreshed = fmt::decode_page0(&pager.read(&mut log, 0)?)?;
        pager.truncate_pages(refreshed.page_count)?;
        log.resume(scan.end_lsn)?;
        fsync_dir(path)?;
        let last_record_lsn = scan.last_record_lsn();
        let last_checkpoint_lsn = scan.last_checkpoint().map_or(0, |item| item.lsn);
        let torn_at = scan.torn_at;
        let reason = scan.reason;
        let end_lsn = scan.end_lsn;

        let inner = Arc::new(Mutex::new(Inner {
            log,
            pager,
            page_count: refreshed.page_count,
            free_pages: refreshed.free_pages,
            last_record_lsn,
            last_checkpoint_lsn,
            images: std::collections::HashMap::new(),
            commits: 0,
            syncing: false,
            sync_error: None,
            maintenance_error: None,
            syncs: 0,
        }));
        let writes = Arc::new(AtomicBool::new(false));
        let checkpoint_lock = Arc::new(Mutex::new(()));
        let crc_path = data_path.with_extension("crc");
        let maintenance_interval = config
            .flush_interval_ms
            .or_else(|| config.auto_checkpoint_bytes.map(|_| 100));
        let flush_thread = maintenance_interval.map(|interval| {
            start_flush_thread(Maintenance {
                inner: Arc::clone(&inner),
                writes: Arc::clone(&writes),
                checkpoint_lock: Arc::clone(&checkpoint_lock),
                config: config.clone(),
                data_path: data_path.clone(),
                crc_path,
                interval: Duration::from_millis(interval),
                flush_enabled: config.flush_interval_ms.is_some(),
                auto_checkpoint_bytes: config.auto_checkpoint_bytes,
            })
        });
        Ok(Self {
            root: path.to_path_buf(),
            data_path,
            config,
            store_id: sid,
            recovery: RecoveryReport {
                torn_at,
                reason,
                replayed_batches,
                replayed_pages,
                end_lsn,
                checkpoint_lsn: last_checkpoint_lsn,
            },
            debug_crash_at: debug,
            inner,
            writes,
            sync_cv: Condvar::new(),
            #[cfg(test)]
            sync_fail: AtomicBool::new(false),
            checkpoint_lock,
            flush_thread,
            _lock: lock_file,
        })
    }

    fn lock_inner(&self) -> MutexGuard<'_, Inner> {
        self.inner.lock().expect("存储锁")
    }

    /// 建库时确定、随数据文件与段文件复制的 16 字节库标识。
    #[must_use]
    pub fn store_id(&self) -> [u8; fmt::STORE_ID_SIZE] {
        self.store_id
    }

    /// 已提交的页数(含页 0)。
    #[must_use]
    pub fn page_count(&self) -> u32 {
        self.lock_inner().page_count
    }

    /// 读取一页的已提交内容。
    ///
    /// # 错误
    /// 页号越界时返回 [`WalError::Corrupt`]。
    pub fn get(&self, pgno: u32) -> Result<Vec<u8>> {
        let mut inner = self.lock_inner();
        if pgno < 1 || pgno >= inner.page_count {
            return Err(WalError::Corrupt(format!(
                "页号 {pgno} 越界: 当前页数 {}, 可用 1..{}",
                inner.page_count,
                inner.page_count - 1
            )));
        }
        inner.read_page(pgno)
    }

    /// 取运行时统计。
    #[must_use]
    pub fn stats(&self) -> StoreStats {
        let inner = self.lock_inner();
        StoreStats {
            page_count: inner.page_count,
            free_pages: inner.free_pages,
            cached_pages: inner.pager.cached_pages(),
            dirty_pages: inner.pager.dirty_pages(),
            pool_hits: inner.pager.hits(),
            pool_misses: inner.pager.misses(),
            oldest_lsn: inner.log.oldest_lsn(),
            next_lsn: inner.log.next_lsn(),
            durable_lsn: inner.log.durable_lsn(),
            segment_count: inner.log.segment_count(),
            wal_bytes: inner.log.size_bytes(),
            checkpoint_lsn: inner.last_checkpoint_lsn,
            commits: inner.commits,
        }
    }

    /// 取打开时的恢复结论。
    #[must_use]
    pub fn recovery(&self) -> &RecoveryReport {
        &self.recovery
    }

    /// 开始一个写事务; 同一时刻只允许一个未提交事务。
    ///
    /// 提交者在等待 WAL 落盘期间已经释放事务位, 所以另一个线程可以开始下一个事务;
    /// 两者的提交仍按 WAL 追加顺序串行。
    ///
    /// # 错误
    /// 已有未结束的写事务时返回 [`WalError::State`]。
    pub fn begin(&self) -> Result<PageTx<'_>> {
        if self.writes.swap(true, Ordering::AcqRel) {
            return Err(WalError::State("已有未结束的写事务".to_string()));
        }
        Ok(PageTx {
            store: self,
            copies: BTreeMap::new(),
            new_pages: BTreeSet::new(),
            freed: BTreeSet::new(),
            finished: false,
        })
    }

    /// 把缓冲池中的脏页写回数据文件(不 `fsync`)。
    ///
    /// # 返回
    /// 写回的页数。
    pub fn flush(&self) -> Result<usize> {
        let mut inner = self.lock_inner();
        inner.flush_pages(false)
    }

    /// 刷盘并推进 redo 点, 回收 redo 之前的整段。
    ///
    /// # 错误
    /// I/O 失败或注入崩溃。
    pub fn checkpoint(&self) -> Result<CheckpointStats> {
        let _guard = self
            .checkpoint_lock
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        let mut inner = self.lock_inner();
        if let Some(message) = &inner.maintenance_error {
            return Err(WalError::Io(std::io::Error::other(message.clone())));
        }
        while inner.syncing {
            inner = self
                .sync_cv
                .wait(inner)
                .unwrap_or_else(std::sync::PoisonError::into_inner);
        }
        self.checkpoint_locked(&mut inner, None)
    }

    fn checkpoint_locked(
        &self,
        inner: &mut Inner,
        recycle_limit: Option<usize>,
    ) -> Result<CheckpointStats> {
        inner.log.sync()?;
        let pages = inner.flush_pages(true)?;
        self.maybe_crash(CrashStage::AfterDataFlush)?;
        let redo_lsn = inner.log.next_lsn()
            + fmt::align(
                fmt::RECORD_HEADER_SIZE + fmt::CHECKPOINT_PAYLOAD_SIZE,
                fmt::ALIGNMENT,
            ) as u64;
        let checkpoint_lsn = inner.log.append(
            fmt::KIND_CHECKPOINT,
            inner.last_record_lsn,
            0,
            &fmt::encode_checkpoint_payload(redo_lsn, inner.page_count),
        )?;
        inner.log.sync()?;
        inner.images.clear();
        inner.last_record_lsn = checkpoint_lsn;
        inner.last_checkpoint_lsn = checkpoint_lsn;
        self.maybe_crash(CrashStage::AfterCheckpointRecord)?;
        let removed = inner.log.recycle_limited(
            fmt::segment_of(redo_lsn, self.config.segment_size),
            recycle_limit,
        )?;
        Ok(CheckpointStats {
            pages_written: pages,
            redo_lsn,
            segments_removed: removed,
        })
    }

    fn await_durable(&self, commit_lsn: u64) -> Result<()> {
        if !self.config.sync {
            return Ok(());
        }
        loop {
            let mut inner = self.lock_inner();
            if inner.log.durable_lsn() >= commit_lsn {
                return Ok(());
            }
            if let Some(message) = &inner.sync_error {
                return Err(WalError::Io(std::io::Error::other(message.clone())));
            }
            if inner.syncing {
                let guard = self
                    .sync_cv
                    .wait(inner)
                    .unwrap_or_else(std::sync::PoisonError::into_inner);
                drop(guard);
                continue;
            }
            let target = inner.log.next_lsn();
            let handle = inner.log.try_clone()?;
            inner.syncing = true;
            drop(inner);
            #[cfg(test)]
            let synced = if self.sync_fail.load(Ordering::Acquire) {
                Err(std::io::Error::other("注入的 fsync 失败"))
            } else {
                handle.sync_all()
            };
            #[cfg(not(test))]
            let synced = handle.sync_all();
            if let Err(error) = synced {
                let mut inner = self.lock_inner();
                inner.sync_error = Some(error.to_string());
                inner.syncing = false;
                self.sync_cv.notify_all();
                return Err(WalError::Io(error));
            }
            let mut inner = self.lock_inner();
            inner.log.mark_durable(target);
            inner.syncs += 1;
            inner.syncing = false;
            self.sync_cv.notify_all();
        }
    }

    fn maybe_crash(&self, stage: CrashStage) -> Result<()> {
        if self.debug_crash_at == Some(stage) {
            return Err(WalError::Injected(stage.message()));
        }
        Ok(())
    }

    /// 库目录。
    #[must_use]
    pub fn root(&self) -> &Path {
        &self.root
    }

    /// 数据文件路径。
    #[must_use]
    pub fn data_path(&self) -> &Path {
        &self.data_path
    }
}

impl Drop for PageStore {
    fn drop(&mut self) {
        if let Some(flush) = self.flush_thread.take() {
            let (flag, wake) = &*flush.stop;
            *flag.lock().expect("刷脏停止标志") = true;
            wake.notify_all();
            let _ = flush.handle.join();
        }
    }
}

/// 记录后台维护失败, 后续提交据此拒绝。
fn store_maintenance_outcome(inner: &Mutex<Inner>, outcome: Result<()>) {
    let Some(message) = outcome.err().map(|error| error.to_string()) else {
        return;
    };
    let mut state = inner
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    state.maintenance_error = Some(message);
}

/// 后台两阶段 checkpoint: 锁内取快照与持久点, 锁外写页, 再锁内写记录与回收。
fn background_checkpoint(
    inner: &Mutex<Inner>,
    checkpoint_lock: &Mutex<()>,
    config: &StoreConfig,
    data_path: &Path,
    crc_path: &Path,
    recycle_limit: Option<usize>,
) -> Result<CheckpointStats> {
    let _guard = checkpoint_lock
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    let (target_lsn, page_count, snapshot) = {
        let mut state = inner.lock().expect("存储锁");
        if let Some(message) = &state.maintenance_error {
            return Err(WalError::Io(std::io::Error::other(message.clone())));
        }
        state.log.sync()?;
        let target = state.log.next_lsn();
        (target, state.page_count, state.pager.snapshot_dirty())
    };

    let pages_written = write_snapshot_pages(data_path, crc_path, &snapshot, config.page_size)?;

    let removed = {
        let mut state = inner.lock().expect("存储锁");
        let last_record_lsn = state.last_record_lsn;
        let checkpoint_lsn = state.log.append(
            fmt::KIND_CHECKPOINT,
            last_record_lsn,
            0,
            &fmt::encode_checkpoint_payload(target_lsn, page_count),
        )?;
        state.log.sync()?;
        state.images.clear();
        state.last_record_lsn = checkpoint_lsn;
        state.last_checkpoint_lsn = checkpoint_lsn;
        state.log.recycle_limited(
            fmt::segment_of(target_lsn, config.segment_size),
            recycle_limit,
        )?
    };
    Ok(CheckpointStats {
        pages_written,
        redo_lsn: target_lsn,
        segments_removed: removed,
    })
}

/// 把快照页与校验值写到数据文件与校验表, 然后 `fsync` 两者。
fn write_snapshot_pages(
    data_path: &Path,
    crc_path: &Path,
    pages: &[(u32, Vec<u8>)],
    page_size: u32,
) -> Result<usize> {
    let data = std::fs::OpenOptions::new().write(true).open(data_path)?;
    let crc = std::fs::OpenOptions::new().write(true).open(crc_path)?;
    for (pgno, page) in pages {
        write_at(&data, page, u64::from(*pgno) * u64::from(page_size))?;
        write_at(
            &crc,
            &fmt::crc32c(page, 0).to_le_bytes(),
            u64::from(*pgno) * 4,
        )?;
    }
    data.sync_all()?;
    crc.sync_all()?;
    Ok(pages.len())
}

#[cfg(unix)]
fn write_at(file: &File, data: &[u8], offset: u64) -> std::io::Result<()> {
    use std::os::unix::fs::FileExt;
    file.write_at(data, offset).map(|_| ())
}

#[cfg(windows)]
fn write_at(file: &File, data: &[u8], offset: u64) -> std::io::Result<()> {
    use std::os::windows::fs::FileExt;
    file.seek_write(data, offset).map(|_| ())
}

/// 后台维护所需的参数。
struct Maintenance {
    inner: Arc<Mutex<Inner>>,
    writes: Arc<AtomicBool>,
    checkpoint_lock: Arc<Mutex<()>>,
    config: StoreConfig,
    data_path: PathBuf,
    crc_path: PathBuf,
    interval: Duration,
    flush_enabled: bool,
    auto_checkpoint_bytes: Option<u64>,
}

impl Maintenance {
    /// 按间隔刷脏, 并在 WAL 超过阈值时分批 checkpoint/回收。
    fn run(&self, stop: &(Mutex<bool>, Condvar)) -> Result<()> {
        let (flag, wake) = stop;
        loop {
            let guard = flag.lock().expect("刷脏停止标志");
            let (guard, _) = wake
                .wait_timeout(guard, self.interval)
                .expect("等待刷脏间隔");
            let stopped = *guard;
            drop(guard);
            if stopped {
                return Ok(());
            }
            let mut state = self.inner.lock().expect("存储锁");
            if self.flush_enabled {
                state.flush_pages(false)?;
            }
            let keep = fmt::segment_of(state.last_checkpoint_lsn, self.config.segment_size);
            let backlog = state.log.oldest_lsn() < keep * self.config.segment_size;
            let due = self
                .auto_checkpoint_bytes
                .is_some_and(|limit| state.log.next_lsn() - state.last_checkpoint_lsn >= limit);
            if (due || backlog) && !self.writes.load(Ordering::Acquire) && !state.syncing {
                drop(state);
                background_checkpoint(
                    &self.inner,
                    &self.checkpoint_lock,
                    &self.config,
                    &self.data_path,
                    &self.crc_path,
                    Some(4),
                )?;
            }
        }
    }
}

/// 起后台刷脏线程并返回停止信号与句柄。
fn start_flush_thread(maintenance: Maintenance) -> FlushRunner {
    let stop = Arc::new((Mutex::new(false), Condvar::new()));
    let signal = Arc::clone(&stop);
    let handle = std::thread::spawn(move || {
        let outcome = maintenance.run(&signal);
        store_maintenance_outcome(&maintenance.inner, outcome);
    });
    FlushRunner { stop, handle }
}

/// 只读视图: 读页 0 与 WAL, 把最后一个 checkpoint 之后的已提交批次重放到内存。
///
/// 打开时建立一次快照; [`refresh`](StoreReader::refresh) 从自己的 `end_lsn` 继续扫描,
/// 把新提交的批次叠到内存页上。写者独占 `store.lock` 不影响本类型: 数据文件只会被刷脏
/// 写到脏页, 而有 WAL 记录的页在重放里会被整页镜像或增量覆盖。
pub struct StoreReader {
    data_path: PathBuf,
    wal_dir: PathBuf,
    crc_path: PathBuf,
    header: fmt::Page0Header,
    pages: std::collections::BTreeMap<u32, Vec<u8>>,
    end_lsn: u64,
}

impl StoreReader {
    /// 打开库目录建立只读视图。
    ///
    /// # 错误
    /// 数据文件缺失或打不开、页 0 或段头格式不符、WAL 段被回收。
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let root = path.as_ref();
        let mut reader = Self {
            data_path: root.join("store.data"),
            wal_dir: root.join("wal"),
            crc_path: root.join("store.crc"),
            header: fmt::Page0Header {
                page_size: 0,
                page_count: 0,
                free_head: 0,
                free_pages: 0,
                generation: 0,
                segment_size: 0,
                store_id: [0; fmt::STORE_ID_SIZE],
            },
            pages: std::collections::BTreeMap::new(),
            end_lsn: 0,
        };
        reader.reload()?;
        Ok(reader)
    }

    /// 已重放到的提交末尾 LSN; 没有已提交批次时等于重放起点。
    #[must_use]
    pub fn end_lsn(&self) -> u64 {
        self.end_lsn
    }

    /// 追到当前 WAL 可见的末尾, 返回本次重放的记录数。
    ///
    /// WAL 段已被 checkpoint 回收时从数据文件与最新 checkpoint 重新建立快照。
    ///
    /// # 错误
    /// 段身份不符、WAL 结构损坏或数据文件缺页。
    pub fn refresh(&mut self) -> Result<usize> {
        match self.scan(self.end_lsn) {
            Ok(scan) => self.apply(&scan, self.end_lsn),
            Err(WalError::Purged(_)) => self.reload(),
            Err(error) => Err(error),
        }
    }

    /// 轮询到 `end_lsn() >= lsn`。
    ///
    /// # 参数
    /// - `lsn`: 目标提交 LSN
    /// - `timeout`: 最长等待时间; `None` 表示一直等
    ///
    /// # 返回
    /// 是否在超时前到达目标。
    pub fn wait_for_lsn(&mut self, lsn: u64, timeout: Option<Duration>) -> Result<bool> {
        if self.end_lsn >= lsn {
            return Ok(true);
        }
        let deadline = timeout.map(|value| Instant::now() + value);
        loop {
            self.refresh()?;
            if self.end_lsn >= lsn {
                return Ok(true);
            }
            if deadline.is_some_and(|value| Instant::now() >= value) {
                return Ok(false);
            }
            std::thread::sleep(Duration::from_millis(10));
        }
    }

    /// 已提交的页数(含页 0), 跟随重放后的页 0。
    #[must_use]
    pub fn page_count(&self) -> u32 {
        match self.pages.get(&0) {
            Some(page0) => fmt::decode_page0(page0).map_or(0, |header| header.page_count),
            None => self.header.page_count,
        }
    }

    /// 读取一页的已提交内容。
    ///
    /// # 错误
    /// 页号越界、数据文件缺页或页校验不符时返回 [`WalError::Corrupt`]。
    pub fn get(&self, pgno: u32) -> Result<Vec<u8>> {
        let page_count = self.page_count();
        if pgno < 1 || pgno >= page_count {
            return Err(WalError::Corrupt(format!(
                "页号 {pgno} 越界: 当前页数 {page_count}, 可用 1..{}",
                page_count - 1
            )));
        }
        if let Some(page) = self.pages.get(&pgno) {
            return Ok(page.clone());
        }
        self.read_file(pgno)
    }

    fn take_page(&mut self, pgno: u32) -> Result<Vec<u8>> {
        match self.pages.remove(&pgno) {
            Some(page) => Ok(page),
            None => self.read_file(pgno),
        }
    }

    fn reload(&mut self) -> Result<usize> {
        let mut file = File::open(&self.data_path)?;
        let mut head = [0u8; fmt::PAGE0_HEADER_SIZE];
        let count = file.read(&mut head)?;
        self.header = fmt::decode_page0(&head[..count])?;
        let size = fs::metadata(&self.data_path)?.len();
        if size < u64::from(self.header.page_size) {
            return Err(WalError::Corrupt(format!(
                "数据文件只有 {size} 字节, 不足一页"
            )));
        }
        self.pages.clear();
        let scan = self.scan(0)?;
        let redo_lsn = match scan.last_checkpoint() {
            Some(checkpoint) => fmt::decode_checkpoint_payload(&checkpoint.payload)?.0,
            None => 0,
        };
        self.end_lsn = redo_lsn;
        self.apply(&scan, redo_lsn)
    }

    fn scan(&self, from_lsn: u64) -> Result<WalScan> {
        WalReader::new(
            &self.wal_dir,
            self.header.page_size,
            self.header.segment_size,
            self.header.store_id,
        )?
        .scan(from_lsn)
    }

    fn apply(&mut self, scan: &WalScan, from_lsn: u64) -> Result<usize> {
        let mut applied = 0usize;
        for batch in &scan.batches {
            if batch.end_lsn <= from_lsn {
                continue;
            }
            for record in &batch.records {
                if record.kind == fmt::KIND_PAGE_DELTA {
                    let (pgno, offset, chunk) =
                        fmt::decode_delta(&record.payload, self.header.page_size)?;
                    let mut page = self.take_page(pgno)?;
                    page[offset as usize..offset as usize + chunk.len()].copy_from_slice(&chunk);
                    self.pages.insert(pgno, page);
                } else {
                    let pgno = u32::from_le_bytes(
                        record.payload[0..4].try_into().expect("载荷长度已校验"),
                    );
                    self.pages.insert(pgno, record.payload[8..].to_vec());
                }
                applied += 1;
            }
            self.end_lsn = batch.end_lsn;
        }
        Ok(applied)
    }

    fn read_file(&self, pgno: u32) -> Result<Vec<u8>> {
        let mut file = File::open(&self.data_path)?;
        let offset = u64::from(pgno) * u64::from(self.header.page_size);
        file.seek(SeekFrom::Start(offset))?;
        let mut data = vec![0u8; self.header.page_size as usize];
        let count = file.read(&mut data)?;
        if count != self.header.page_size as usize {
            return Err(WalError::Corrupt(format!(
                "数据文件缺页 {pgno}: 只读到 {count} 字节"
            )));
        }
        let mut crc = File::open(&self.crc_path)
            .map_err(|error| WalError::Corrupt(format!("页 {pgno} 缺少校验表: {error}")))?;
        crc.seek(SeekFrom::Start(u64::from(pgno) * 4))?;
        let mut raw = [0u8; 4];
        if crc.read(&mut raw)? != 4 {
            return Err(WalError::Corrupt(format!("页 {pgno} 缺少校验值")));
        }
        if fmt::crc32c(&data, 0) != u32::from_le_bytes(raw) {
            return Err(WalError::Corrupt(format!("页 {pgno} CRC 不符")));
        }
        Ok(data)
    }
}

/// 单写者事务: 页副本、分配、释放与提交。
///
/// 同一时刻只允许一个未提交事务; 提交者在等待落盘时释放事务位, 后来者可以接着开始。
pub struct PageTx<'a> {
    store: &'a PageStore,
    copies: BTreeMap<u32, Vec<u8>>,
    new_pages: BTreeSet<u32>,
    freed: BTreeSet<u32>,
    finished: bool,
}

impl Drop for PageTx<'_> {
    fn drop(&mut self) {
        if !self.finished {
            self.store.writes.store(false, Ordering::Release);
        }
    }
}

impl PageTx<'_> {
    /// 事务视图下的页数(含本次分配)。
    #[must_use]
    pub fn page_count(&self) -> u32 {
        match self.copies.get(&0) {
            Some(page) => fmt::decode_page0(page).map_or(0, |header| header.page_count),
            None => self.store.lock_inner().page_count,
        }
    }

    /// 取一页的私有副本, 可原地修改。
    ///
    /// # 错误
    /// 页号越界、页已在本次事务里释放。
    pub fn get(&mut self, pgno: u32) -> Result<&mut [u8]> {
        let limit = self.page_count();
        if pgno < 1 || pgno >= limit {
            return Err(WalError::Corrupt(format!(
                "页号 {pgno} 越界: 当前页数 {limit}, 可用 1..{}",
                limit - 1
            )));
        }
        if self.freed.contains(&pgno) {
            return Err(WalError::State(format!("页 {pgno} 已在本次事务中释放")));
        }
        self.ensure_page(pgno)?;
        Ok(self.copies.get_mut(&pgno).expect("刚插入").as_mut_slice())
    }

    /// 分配一页: 优先复用空闲页, 否则追加到文件末尾。
    ///
    /// # 错误
    /// 空闲页链表损坏。
    pub fn allocate(&mut self) -> Result<u32> {
        self.ensure_page0()?;
        let mut header = self.page0_header()?;
        let pgno;
        if header.free_head != 0 {
            pgno = header.free_head;
            if pgno < 1 || pgno >= header.page_count {
                return Err(WalError::Corrupt(format!("空闲页链表指向非法页号 {pgno}")));
            }
            self.ensure_page(pgno)?;
            let page = self.copies.get(&pgno).expect("刚读取");
            let next = u32::from_le_bytes(page[0..4].try_into().expect("页长已校验"));
            header.free_head = next;
            header.free_pages -= 1;
            self.copies
                .insert(pgno, vec![0u8; self.store.config.page_size as usize]);
            self.new_pages.insert(pgno);
            self.freed.remove(&pgno);
        } else {
            pgno = header.page_count;
            header.page_count += 1;
            self.copies
                .insert(pgno, vec![0u8; self.store.config.page_size as usize]);
            self.new_pages.insert(pgno);
        }
        self.store_page0(&header)?;
        Ok(pgno)
    }

    /// 释放一页, 压入空闲页链表。
    ///
    /// # 错误
    /// 页号越界或重复释放。
    pub fn free(&mut self, pgno: u32) -> Result<()> {
        let limit = self.page_count();
        if pgno < 1 || pgno >= limit {
            return Err(WalError::Corrupt(format!(
                "页号 {pgno} 越界: 当前页数 {limit}"
            )));
        }
        if self.freed.contains(&pgno) {
            return Err(WalError::State(format!("页 {pgno} 已释放")));
        }
        self.ensure_page0()?;
        let mut header = self.page0_header()?;
        self.ensure_page(pgno)?;
        let free_head = header.free_head;
        {
            let page = self.copies.get_mut(&pgno).expect("刚读取");
            page.fill(0);
            page[0..4].copy_from_slice(&free_head.to_le_bytes());
        }
        header.free_head = pgno;
        header.free_pages += 1;
        self.store_page0(&header)?;
        self.freed.insert(pgno);
        Ok(())
    }

    /// 提交事务: 变化页按页号升序写 WAL, 发布到缓冲池, 等本批落盘后返回。
    ///
    /// 页面在 WAL 追加完成时就进入缓冲池, 事务位同时释放; 后来者可以在本次 `fsync`
    /// 期间继续准备并提交, 多批提交共享同一次落盘。
    ///
    /// # 返回
    /// 提交记录的 LSN; 无变化时返回当前 WAL 末尾, 不写任何记录。
    pub fn commit(mut self) -> Result<u64> {
        let store = self.store;
        let mut inner = store.lock_inner();
        if let Some(message) = &inner.sync_error {
            return Err(WalError::Io(std::io::Error::other(message.clone())));
        }
        if let Some(message) = &inner.maintenance_error {
            return Err(WalError::Io(std::io::Error::other(message.clone())));
        }
        let mut changed: Vec<u32> = Vec::new();
        for (pgno, data) in &self.copies {
            if self.new_pages.contains(pgno) {
                changed.push(*pgno);
            } else {
                let base = inner.read_page(*pgno)?;
                if *data != base {
                    changed.push(*pgno);
                }
            }
        }
        changed.sort_unstable();
        let page_count = match self.copies.get(&0) {
            Some(page0) => fmt::decode_page0(page0)?.page_count,
            None => inner.page_count,
        };
        if changed.is_empty() {
            return Ok(inner.log.next_lsn());
        }

        let batch_start = inner.log.next_lsn();
        let mut prev = inner.last_record_lsn;
        let mut written = 0usize;
        for pgno in &changed {
            let page = self.copies[pgno].clone();
            let base = inner.images.get(pgno).cloned();
            if let Some(base) = base {
                let span = diff_span(&base, &page);
                if span.is_none() {
                    continue;
                }
                let (offset, chunk) = span.expect("已判有差异");
                if 12 + chunk.len() < 8 + store.config.page_size as usize {
                    let payload = fmt::encode_delta_payload(*pgno, offset, &chunk)?;
                    prev = inner
                        .log
                        .append(fmt::KIND_PAGE_DELTA, prev, batch_start, &payload)?;
                } else {
                    prev = append_full(
                        &mut inner,
                        store.config.page_size,
                        *pgno,
                        &page,
                        prev,
                        batch_start,
                    )?;
                }
            } else {
                prev = append_full(
                    &mut inner,
                    store.config.page_size,
                    *pgno,
                    &page,
                    prev,
                    batch_start,
                )?;
            }
            inner.images.insert(*pgno, page);
            written += 1;
        }
        if written == 0 {
            return Ok(inner.log.next_lsn());
        }
        let commit_lsn = inner.log.append(
            fmt::KIND_COMMIT,
            prev,
            batch_start,
            &page_count.to_le_bytes(),
        )?;
        store.maybe_crash(CrashStage::AfterWalAppend)?;

        for pgno in &changed {
            inner.write_page(*pgno, &self.copies[pgno], commit_lsn)?;
        }
        if let Some(page0) = self.copies.get(&0) {
            let header = fmt::decode_page0(page0)?;
            inner.page_count = header.page_count;
            inner.free_pages = header.free_pages;
        }
        inner.last_record_lsn = commit_lsn;
        inner.commits += 1;
        self.finished = true;
        store.writes.store(false, Ordering::Release);
        drop(inner);

        store.await_durable(commit_lsn)?;
        store.maybe_crash(CrashStage::AfterWalSync)?;
        store.maybe_crash(CrashStage::AfterPoolApply)?;
        Ok(commit_lsn)
    }

    fn ensure_page0(&mut self) -> Result<()> {
        if !self.copies.contains_key(&0) {
            let mut inner = self.store.lock_inner();
            let data = inner.read_page(0)?;
            self.copies.insert(0, data);
        }
        Ok(())
    }

    fn ensure_page(&mut self, pgno: u32) -> Result<()> {
        if !self.copies.contains_key(&pgno) {
            let mut inner = self.store.lock_inner();
            let data = inner.read_page(pgno)?;
            self.copies.insert(pgno, data);
        }
        Ok(())
    }

    fn page0_header(&self) -> Result<fmt::Page0Header> {
        fmt::decode_page0(self.copies.get(&0).expect("已就位"))
    }

    fn store_page0(&mut self, header: &fmt::Page0Header) -> Result<()> {
        let raw = fmt::encode_page0(header)?;
        let page = self.copies.get_mut(&0).expect("已就位");
        page[..fmt::PAGE0_HEADER_SIZE].copy_from_slice(&raw);
        Ok(())
    }
}

fn diff_span(base: &[u8], page: &[u8]) -> Option<(u32, Vec<u8>)> {
    let mut start = 0usize;
    while start < page.len() && base[start] == page[start] {
        start += 1;
    }
    if start == page.len() {
        return None;
    }
    let mut end = page.len() - 1;
    while base[end] == page[end] {
        end -= 1;
    }
    Some((start as u32, page[start..=end].to_vec()))
}

fn append_full(
    inner: &mut Inner,
    page_size: u32,
    pgno: u32,
    page: &[u8],
    prev: u64,
    batch_start: u64,
) -> Result<u64> {
    let mut payload = Vec::with_capacity(8 + page_size as usize);
    payload.extend_from_slice(&pgno.to_le_bytes());
    payload.extend_from_slice(&[0u8; 4]);
    payload.extend_from_slice(page);
    inner
        .log
        .append(fmt::KIND_PAGE, prev, batch_start, &payload)
}

fn open_data(
    data_path: &Path,
    wal_dir: &Path,
    config: &StoreConfig,
    store_id: Option<[u8; fmt::STORE_ID_SIZE]>,
) -> Result<fmt::Page0Header> {
    let size = fs::metadata(data_path).map_or(0, |meta| meta.len());
    if size > 0 {
        if size < fmt::PAGE0_HEADER_SIZE as u64 {
            return Err(WalError::Corrupt(format!(
                "数据文件只有 {size} 字节, 不足页 0 头"
            )));
        }
        let mut handle = File::open(data_path)?;
        let mut head = [0u8; fmt::PAGE0_HEADER_SIZE];
        handle.read_exact(&mut head)?;
        let header = fmt::decode_page0(&head)?;
        if header.page_size != config.page_size {
            return Err(WalError::Format(format!(
                "page_size 不一致: 库是 {}, 配置是 {}",
                header.page_size, config.page_size
            )));
        }
        if header.segment_size != config.segment_size {
            return Err(WalError::Format(format!(
                "segment_size 不一致: 库是 {}, 配置是 {}",
                header.segment_size, config.segment_size
            )));
        }
        if size < u64::from(header.page_size) {
            return Err(WalError::Corrupt(format!(
                "数据文件只有 {size} 字节, 不足一页"
            )));
        }
        store_id
            .filter(|expected| header.store_id != *expected)
            .map_or(Ok(()), |_| {
                Err(WalError::Format("store_id 与已有库不一致".to_string()))
            })?;
        return Ok(header);
    }

    let orphan = if wal_dir.exists() {
        let mut found = false;
        for entry in fs::read_dir(wal_dir)? {
            let entry = entry?;
            found |= entry
                .file_name()
                .to_str()
                .and_then(fmt::parse_segment_filename)
                .is_some();
        }
        found
    } else {
        false
    };
    orphan
        .then(|| WalError::Corrupt("数据文件缺失但 WAL 段存在, 拒绝建库".to_string()))
        .map_or(Ok(()), Err)?;
    let identifier = store_id.unwrap_or_else(random_store_id);
    let header = fmt::Page0Header {
        page_size: config.page_size,
        page_count: 1,
        free_head: 0,
        free_pages: 0,
        generation: 1,
        segment_size: config.segment_size,
        store_id: identifier,
    };
    let raw = fmt::encode_page0(&header)?;
    let mut file = OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(true)
        .open(data_path)?;
    file.write_all(&raw)?;
    file.write_all(&vec![
        0u8;
        config.page_size as usize - fmt::PAGE0_HEADER_SIZE
    ])?;
    file.sync_all()?;
    #[cfg(unix)]
    fsync_dir(data_path.parent().unwrap_or(Path::new(".")))?;
    Ok(header)
}
fn random_store_id() -> [u8; fmt::STORE_ID_SIZE] {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |duration| duration.as_nanos());
    let mut state = nanos ^ (u128::from(std::process::id()) << 64);
    let mut out = [0u8; fmt::STORE_ID_SIZE];
    for chunk in out.chunks_mut(8) {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
        chunk.copy_from_slice(&(state as u64).to_le_bytes());
    }
    out
}

#[cfg(unix)]
fn fsync_dir(path: &Path) -> Result<()> {
    File::open(path)?.sync_all()?;
    Ok(())
}

#[cfg(not(unix))]
fn fsync_dir(_path: &Path) -> Result<()> {
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};

    const STORE_ID: [u8; 16] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];

    fn config() -> StoreConfig {
        StoreConfig {
            page_size: 512,
            segment_size: 1024 * 1024,
            pool_bytes: 64 * 512,
            auto_checkpoint_bytes: None,
            flush_interval_ms: None,
            sync: true,
        }
    }

    fn workspace(name: &str) -> PathBuf {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("仓库根")
            .join("temp")
            .join("wal")
            .join(name);
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(&root).expect("建目录");
        root
    }

    fn sha(path: &Path) -> String {
        let bytes = fs::read(path).expect("读文件");
        let mut hasher = Sha256::new();
        hasher.update(&bytes);
        let digest = hasher.finalize();
        let mut out = String::with_capacity(digest.len() * 2);
        for byte in digest {
            out.push_str(&format!("{byte:02x}"));
        }
        out
    }

    #[test]
    fn commit_and_reopen() {
        let root = workspace("rust-store-basic");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 1);
        assert_eq!(store.store_id(), STORE_ID);

        let mut tx = store.begin().unwrap();
        let first = tx.allocate().unwrap();
        let second = tx.allocate().unwrap();
        tx.get(first).unwrap().fill(0x11);
        tx.get(second).unwrap().fill(0x22);
        let commit = tx.commit().unwrap();
        assert_eq!((first, second), (1, 2));
        assert_eq!(store.page_count(), 3);
        assert!(commit >= 64);
        assert_eq!(store.get(first).unwrap(), vec![0x11; 512]);
        drop(store);

        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 3);
        assert_eq!(store.get(second).unwrap(), vec![0x22; 512]);
        assert!(store.recovery().replayed_batches >= 1);
    }

    #[test]
    fn concurrent_commits_group() {
        let root = workspace("rust-store-group");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let pages: Vec<u32> = (0..4).map(|_| tx.allocate().unwrap()).collect();
        tx.commit().unwrap();

        let shared = &store;
        std::thread::scope(|scope| {
            for (index, pgno) in pages.iter().copied().enumerate() {
                scope.spawn(move || {
                    for round in 0..3u8 {
                        let mut attempt = shared.begin();
                        while matches!(attempt, Err(WalError::State(_))) {
                            std::thread::yield_now();
                            attempt = shared.begin();
                        }
                        let mut tx = attempt.expect("开始事务");
                        tx.get(pgno).unwrap()[0] = (index as u8 + 1) * 10 + round;
                        tx.commit().unwrap();
                    }
                });
            }
        });
        for (index, pgno) in pages.iter().copied().enumerate() {
            assert_eq!(store.get(pgno).unwrap()[0], (index as u8 + 1) * 10 + 2);
        }
    }

    #[test]
    fn maintenance_error_rejects_commits() {
        let root = workspace("rust-maintenance-error");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        store_maintenance_outcome(&store.inner, Ok(()));
        assert!(store.lock_inner().maintenance_error.is_none());
        store_maintenance_outcome(
            &store.inner,
            Err(WalError::Io(std::io::Error::other("后台维护失败"))),
        );

        let mut tx = store.begin().unwrap();
        tx.allocate().unwrap();
        assert!(matches!(tx.commit(), Err(WalError::Io(_))));
        let mut tx = store.begin().unwrap();
        tx.allocate().unwrap();
        assert!(tx.commit().is_err());
    }

    #[test]
    fn maintenance_error_rejects_checkpoint() {
        let root = workspace("rust-maintenance-checkpoint");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        store_maintenance_outcome(
            &store.inner,
            Err(WalError::Io(std::io::Error::other("后台维护失败"))),
        );
        assert!(store.checkpoint().is_err());
        let crc_path = store.data_path.with_extension("crc");
        assert!(
            background_checkpoint(
                &store.inner,
                &store.checkpoint_lock,
                &store.config,
                &store.data_path,
                &crc_path,
                None
            )
            .is_err()
        );
    }

    #[test]
    fn group_sync_error_and_wait() {
        let root = workspace("rust-store-sync-error");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap()[0] = 0x31;
        tx.commit().unwrap();

        let target = store.lock_inner().log.next_lsn() + 1;
        store.lock_inner().syncing = true;
        std::thread::scope(|scope| {
            scope.spawn(|| {
                std::thread::sleep(Duration::from_millis(20));
                let mut inner = store.lock_inner();
                inner.log.mark_durable(target);
                inner.syncing = false;
                store.sync_cv.notify_all();
            });
            store.await_durable(target).unwrap();
        });

        store.lock_inner().syncing = true;
        std::thread::scope(|scope| {
            scope.spawn(|| {
                std::thread::sleep(Duration::from_millis(20));
                let mut inner = store.lock_inner();
                inner.syncing = false;
                store.sync_cv.notify_all();
            });
            store.checkpoint().unwrap();
        });

        store.sync_fail.store(true, Ordering::Release);
        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap()[0] = 0x32;
        assert!(tx.commit().is_err());
        assert!(store.await_durable(u64::MAX).is_err());
        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap()[0] = 0x33;
        assert!(tx.commit().is_err());
    }

    #[test]
    fn concurrent_commit_and_reader_stress() {
        let root = workspace("rust-store-stress");
        let mut stress_config = config();
        stress_config.pool_bytes = 4096 * 512;
        stress_config.flush_interval_ms = Some(1);
        let store = PageStore::open(&root, stress_config, Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let pages: Vec<u32> = (0..32).map(|_| tx.allocate().unwrap()).collect();
        tx.commit().unwrap();

        let stop = AtomicBool::new(false);
        let shared = &store;
        std::thread::scope(|scope| {
            let reader_root = root.clone();
            let reader_stop = &stop;
            let reader = scope.spawn(move || {
                let mut reader = StoreReader::open(&reader_root).unwrap();
                let mut max_end = 0;
                while !reader_stop.load(Ordering::Acquire) {
                    reader.refresh().unwrap();
                    max_end = max_end.max(reader.end_lsn());
                    for page in 1..reader.page_count().min(33) {
                        assert!(reader.get(page).unwrap()[0] <= 4);
                    }
                    std::thread::sleep(Duration::from_millis(1));
                }
                reader.refresh().unwrap();
                assert!(reader.end_lsn() >= max_end);
            });

            let mut writers = Vec::new();
            for thread in 0..4usize {
                let slice = &pages[thread * 8..(thread + 1) * 8];
                writers.push(scope.spawn(move || {
                    for round in 0..40usize {
                        let mut attempt = shared.begin();
                        while matches!(attempt, Err(WalError::State(_))) {
                            std::thread::yield_now();
                            attempt = shared.begin();
                        }
                        let mut tx = attempt.unwrap();
                        for page in slice {
                            tx.get(*page).unwrap()[0] = (thread + 1) as u8;
                            tx.get(*page).unwrap()[1] = round as u8;
                        }
                        tx.commit().unwrap();
                        std::thread::sleep(Duration::from_millis(1));
                    }
                }));
            }
            for writer in writers {
                writer.join().unwrap();
            }
            stop.store(true, Ordering::Release);
            reader.join().unwrap();
        });
        for page in &pages {
            let data = store.get(*page).unwrap();
            assert_eq!(data[0], ((*page - 1) / 8 + 1) as u8);
            assert_eq!(data[1], 39);
        }
    }

    #[test]
    fn reader_process_helper() {
        use std::io::Write as _;

        if std::env::var("PANSHI_WAL_READER_HELPER").as_deref() != Ok("1") {
            return;
        }
        let root = std::env::var("PANSHI_WAL_READER_ROOT").expect("根目录");
        let stop = std::env::var("PANSHI_WAL_READER_STOP").expect("停止标记");
        let mut reader = StoreReader::open(&root).unwrap();
        let mut stdout = std::io::stdout();
        writeln!(stdout, "ready").unwrap();
        stdout.flush().unwrap();
        let mut last = 0u64;
        while !Path::new(&stop).exists() {
            reader.refresh().unwrap();
            let current = reader.end_lsn();
            assert!(current >= last, "水位倒退: {last} -> {current}");
            last = current;
            for pgno in [1u32, 9, 17, 25] {
                assert!(reader.get(pgno).unwrap()[0] <= 4, "读者看到未提交值");
            }
            std::thread::sleep(Duration::from_millis(2));
        }
        reader.refresh().unwrap();
        writeln!(stdout, "done {}", reader.end_lsn()).unwrap();
        stdout.flush().unwrap();
    }

    #[test]
    fn reader_cross_process_stress() {
        use std::io::{BufRead, BufReader};
        use std::process::{Command, Stdio};

        let root = workspace("rust-reader-process-stress");
        let mut stress_config = config();
        stress_config.pool_bytes = 4096 * 512;
        stress_config.flush_interval_ms = Some(1);
        let store = PageStore::open(&root, stress_config, Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let pages: Vec<u32> = (0..32).map(|_| tx.allocate().unwrap()).collect();
        tx.commit().unwrap();

        let initial_end = StoreReader::open(&root).unwrap().end_lsn();
        let stop_path = root.join("reader.stop");
        let mut child = Command::new(std::env::current_exe().unwrap())
            .args(["reader_process_helper", "--nocapture"])
            .env("PANSHI_WAL_READER_HELPER", "1")
            .env("PANSHI_WAL_READER_ROOT", &root)
            .env("PANSHI_WAL_READER_STOP", &stop_path)
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let mut lines = BufReader::new(child.stdout.take().unwrap()).lines();
        loop {
            let line = lines.next().expect("子进程输出结束").unwrap();
            if line.trim() == "ready" {
                break;
            }
        }

        let shared = &store;
        std::thread::scope(|scope| {
            let mut writers = Vec::new();
            for thread in 0..4usize {
                let slice = &pages[thread * 8..(thread + 1) * 8];
                writers.push(scope.spawn(move || {
                    for round in 0..40usize {
                        let mut attempt = shared.begin();
                        while matches!(attempt, Err(WalError::State(_))) {
                            std::thread::yield_now();
                            attempt = shared.begin();
                        }
                        let mut tx = attempt.unwrap();
                        for page in slice {
                            tx.get(*page).unwrap()[0] = (thread + 1) as u8;
                            tx.get(*page).unwrap()[1] = round as u8;
                        }
                        tx.commit().unwrap();
                        std::thread::sleep(Duration::from_millis(1));
                    }
                }));
            }
            for writer in writers {
                writer.join().unwrap();
            }
        });

        fs::write(&stop_path, b"stop").unwrap();
        let done = lines.next().expect("子进程未输出结果").unwrap();
        let status = child.wait().unwrap();
        assert!(status.success(), "子进程失败: {status}");
        let end: u64 = done
            .trim()
            .strip_prefix("done ")
            .expect("结果格式")
            .parse()
            .unwrap();
        assert!(
            end > initial_end,
            "子进程水位未推进: {end} <= {initial_end}"
        );
        for page in &pages {
            let data = store.get(*page).unwrap();
            assert_eq!(data[0], ((*page - 1) / 8 + 1) as u8);
            assert_eq!(data[1], 39);
        }
    }

    #[test]
    fn torn_tail_every_offset_recovers() {
        let base = workspace("rust-torn-base");
        let store = PageStore::open(&base, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let first = tx.allocate().unwrap();
        tx.get(first).unwrap()[5] = 0x11;
        tx.commit().unwrap();
        let mut tx = store.begin().unwrap();
        tx.get(first).unwrap()[5] = 0x12;
        tx.commit().unwrap();
        let mut tx = store.begin().unwrap();
        let second = tx.allocate().unwrap();
        tx.get(second).unwrap()[0] = 0x22;
        tx.commit().unwrap();
        drop(store);

        let segment = fs::read_dir(base.join("wal"))
            .unwrap()
            .filter_map(|entry| entry.ok())
            .map(|entry| entry.file_name())
            .max()
            .expect("至少一个段");
        let blob = fs::read(base.join("wal").join(&segment)).unwrap();
        let data = fs::read(base.join("store.data")).unwrap();
        let crc = fs::read(base.join("store.crc")).unwrap();

        let work = workspace("rust-torn-work");
        fs::create_dir_all(work.join("wal")).unwrap();
        let mut last_count = 1;
        let mut visible = std::collections::BTreeSet::new();
        for cut in 0..=blob.len() {
            fs::write(work.join("store.data"), &data).unwrap();
            fs::write(work.join("store.crc"), &crc).unwrap();
            fs::write(work.join("wal").join(&segment), &blob[..cut]).unwrap();
            let opened = PageStore::open(&work, config(), Some(STORE_ID));
            if let Err(error) = &opened {
                assert!(
                    matches!(error, WalError::Format(_) | WalError::Corrupt(_)),
                    "截断 {cut}: 未预期错误 {error}"
                );
                continue;
            }
            let store = opened.unwrap();
            let count = store.page_count();
            assert!(
                count >= last_count,
                "截断 {cut}: 页数回退 {count} < {last_count}"
            );
            last_count = count;
            for page in 1..count {
                let bytes = store.get(page).unwrap();
                assert_eq!(bytes.len(), 512);
            }
            if count > 1 {
                visible.insert(store.get(1).unwrap()[5]);
            }
            if cut == blob.len() {
                assert_eq!(count, 3);
            }
        }
        assert_eq!(visible, [0x11, 0x12].into_iter().collect());
    }

    #[test]
    fn free_list_reuse() {
        let root = workspace("rust-store-free");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let a = tx.allocate().unwrap();
        let b = tx.allocate().unwrap();
        tx.commit().unwrap();
        assert_eq!((a, b), (1, 2));

        let mut tx = store.begin().unwrap();
        tx.free(a).unwrap();
        tx.commit().unwrap();
        assert_eq!(store.stats().free_pages, 1);

        let mut tx = store.begin().unwrap();
        let reused = tx.allocate().unwrap();
        tx.get(reused).unwrap()[0] = 0x33;
        tx.commit().unwrap();
        assert_eq!(reused, a);
        assert_eq!(store.page_count(), 3);
        assert_eq!(store.stats().free_pages, 0);
        assert_eq!(store.get(reused).unwrap()[0], 0x33);
    }

    #[test]
    fn checkpoint_and_reopen() {
        let root = workspace("rust-store-checkpoint");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x77);
        tx.commit().unwrap();
        let stats = store.checkpoint().unwrap();
        assert!(stats.pages_written >= 2);
        assert!(stats.redo_lsn > 0);
        assert_eq!(store.stats().dirty_pages, 0);
        drop(store);

        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.recovery().replayed_batches, 0);
        assert_eq!(store.get(page).unwrap()[0], 0x77);
        assert_eq!(store.page_count(), 2);
    }

    #[test]
    fn auto_checkpoint_and_reopen() {
        let root = workspace("rust-store-auto");
        let mut cfg = config();
        cfg.auto_checkpoint_bytes = Some(2048);
        let store = PageStore::open(&root, cfg.clone(), Some(STORE_ID)).unwrap();
        for index in 0..8u8 {
            let mut tx = store.begin().unwrap();
            let page = tx.allocate().unwrap();
            tx.get(page).unwrap().fill(index + 1);
            tx.commit().unwrap();
        }
        let deadline = Instant::now() + Duration::from_secs(2);
        while store.stats().checkpoint_lsn == 0 && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(10));
        }
        assert!(store.stats().checkpoint_lsn > 0);
        assert_eq!(store.stats().segment_count, 1);
        store.checkpoint().unwrap();
        drop(store);

        let store = PageStore::open(&root, cfg, Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 9);
        assert_eq!(store.get(8).unwrap()[0], 8);
        assert_eq!(store.recovery().replayed_batches, 0);
    }

    #[test]
    fn crash_after_wal_sync_keeps_commit() {
        let root = workspace("rust-store-crash");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);

        let store =
            PageStore::open_with_crash(&root, config(), Some(STORE_ID), CrashStage::AfterWalSync)
                .unwrap();
        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap().fill(0x22);
        let error = tx.commit().unwrap_err();
        assert!(matches!(error, WalError::Injected(_)));
        let durable = store.stats().durable_lsn;
        drop(store);

        truncate_wal(&root, durable);
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.get(page).unwrap()[0], 0x22);
    }

    fn truncate_wal(root: &Path, durable: u64) {
        let wal = root.join("wal");
        for entry in fs::read_dir(&wal).unwrap() {
            let entry = entry.unwrap();
            let segno = entry
                .file_name()
                .to_str()
                .and_then(fmt::parse_segment_filename)
                .unwrap();
            let base = fmt::segment_base(segno, 1024 * 1024);
            let size = fs::metadata(entry.path()).unwrap().len();
            let keep = durable.saturating_sub(base).min(size);
            OpenOptions::new()
                .write(true)
                .open(entry.path())
                .unwrap()
                .set_len(keep)
                .unwrap();
        }
    }

    #[test]
    fn config_and_crash_stage_messages() {
        let cfg = StoreConfig::default();
        assert!(cfg.validate().is_ok());
        assert!(matches!(
            StoreConfig {
                pool_bytes: 0,
                ..StoreConfig::default()
            }
            .validate(),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            StoreConfig {
                auto_checkpoint_bytes: Some(0),
                ..StoreConfig::default()
            }
            .validate(),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            StoreConfig {
                flush_interval_ms: Some(0),
                ..StoreConfig::default()
            }
            .validate(),
            Err(WalError::Size(_))
        ));
        for stage in [
            CrashStage::AfterWalAppend,
            CrashStage::AfterDataFlush,
            CrashStage::AfterCheckpointRecord,
            CrashStage::AfterPoolApply,
        ] {
            assert!(stage.message().contains("注入崩溃点"));
        }
    }

    #[test]
    fn api_error_paths() {
        let root = workspace("rust-store-api-errors");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert!(matches!(store.get(0), Err(WalError::Corrupt(_))));
        assert!(matches!(store.get(9), Err(WalError::Corrupt(_))));
        assert_eq!(store.root(), root.as_path());
        assert_eq!(store.data_path(), root.join("store.data"));

        let mut tx = store.begin().unwrap();
        assert!(matches!(tx.get(0), Err(WalError::Corrupt(_))));
        assert!(matches!(tx.get(9), Err(WalError::Corrupt(_))));
        assert!(matches!(tx.free(0), Err(WalError::Corrupt(_))));
        assert!(matches!(tx.free(9), Err(WalError::Corrupt(_))));
        let page = tx.allocate().unwrap();
        tx.free(page).unwrap();
        assert!(matches!(tx.free(page), Err(WalError::State(_))));
        assert!(matches!(tx.get(page), Err(WalError::State(_))));
        tx.commit().unwrap();
        assert!(store.flush().is_ok());

        let before = store.stats().next_lsn;
        let tx = store.begin().unwrap();
        assert_eq!(tx.commit().unwrap(), before);
    }

    #[test]
    fn random_store_id_and_free_list_corruption() {
        let root = workspace("rust-store-random-id");
        let store = PageStore::open(&root, config(), None).unwrap();
        assert_ne!(store.store_id(), [0u8; 16]);
        drop(store);

        let store = PageStore::open(&root, config(), None).unwrap();
        let mut tx = store.begin().unwrap();
        tx.allocate().unwrap();
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);

        let path = root.join("store.data");
        let mut bytes = fs::read(&path).unwrap();
        let mut header = fmt::decode_page0(&bytes[..64]).unwrap();
        header.free_head = 99;
        bytes[..64].copy_from_slice(&fmt::encode_page0(&header).unwrap());
        fs::write(&path, bytes).unwrap();

        let store = PageStore::open(&root, config(), None).unwrap();
        let mut tx = store.begin().unwrap();
        assert!(matches!(tx.allocate(), Err(WalError::Corrupt(_))));
    }

    #[test]
    fn open_data_error_paths() {
        let short = workspace("rust-store-short-data");
        fs::write(short.join("store.data"), [0u8; 10]).unwrap();
        assert!(matches!(
            PageStore::open(&short, config(), Some(STORE_ID)),
            Err(WalError::Corrupt(_))
        ));

        let orphan = workspace("rust-store-orphan-wal");
        fs::create_dir(orphan.join("wal")).unwrap();
        fs::write(orphan.join("wal").join("notes.txt"), b"x").unwrap();
        let header = fmt::encode_segment_header(&fmt::SegmentHeader {
            segno: 0,
            generation: 1,
            base_lsn: 0,
            segment_size: 1024 * 1024,
            page_size: 512,
            store_id: STORE_ID,
        })
        .unwrap();
        fs::write(orphan.join("wal").join(fmt::segment_filename(0)), header).unwrap();
        assert!(matches!(
            PageStore::open(&orphan, config(), Some(STORE_ID)),
            Err(WalError::Corrupt(_))
        ));

        let root = workspace("rust-store-open-mismatch");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        drop(store);
        assert!(matches!(
            PageStore::open(
                &root,
                StoreConfig {
                    page_size: 1024,
                    ..config()
                },
                Some(STORE_ID)
            ),
            Err(WalError::Format(_))
        ));
        assert!(matches!(
            PageStore::open(
                &root,
                StoreConfig {
                    segment_size: 2 * 1024 * 1024,
                    ..config()
                },
                Some(STORE_ID)
            ),
            Err(WalError::Format(_))
        ));
        assert!(matches!(
            PageStore::open(&root, config(), Some([7u8; 16])),
            Err(WalError::Format(_))
        ));

        let truncated = workspace("rust-store-truncated");
        let store = PageStore::open(&truncated, config(), Some(STORE_ID)).unwrap();
        drop(store);
        let path = truncated.join("store.data");
        let bytes = fs::read(&path).unwrap();
        fs::write(&path, &bytes[..100]).unwrap();
        assert!(matches!(
            PageStore::open(&truncated, config(), Some(STORE_ID)),
            Err(WalError::Corrupt(_))
        ));

        let root = workspace("rust-store-nosync");
        let store = PageStore::open(
            &root,
            StoreConfig {
                sync: false,
                ..config()
            },
            Some(STORE_ID),
        )
        .unwrap();
        let mut tx = store.begin().unwrap();
        tx.allocate().unwrap();
        tx.commit().unwrap();
    }

    #[test]
    fn golden_matches_python() {
        let expected: serde_json::Value =
            serde_json::from_str(include_str!("fixtures/golden.json")).expect("金样本 JSON");
        let root = workspace("rust-store-golden");
        let page_size = expected["page_size"].as_u64().unwrap() as u32;
        let segment_size = expected["segment_size"].as_u64().unwrap();
        let pool_bytes = expected["pool_bytes"].as_u64().unwrap() as usize;
        let store_id: [u8; 16] = hex16(expected["store_id"].as_str().unwrap());
        let config = StoreConfig {
            page_size,
            segment_size,
            pool_bytes,
            auto_checkpoint_bytes: None,
            flush_interval_ms: None,
            sync: true,
        };
        let store = PageStore::open(&root, config, Some(store_id)).unwrap();

        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();

        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x22);
        tx.commit().unwrap();

        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x33);
        tx.commit().unwrap();

        let mut tx = store.begin().unwrap();
        tx.free(2).unwrap();
        tx.commit().unwrap();

        let mut tx = store.begin().unwrap();
        tx.get(1).unwrap().fill(0x44);
        tx.commit().unwrap();

        let mut tx = store.begin().unwrap();
        tx.get(1).unwrap()[0] = 0x45;
        tx.commit().unwrap();

        store.checkpoint().unwrap();
        drop(store);

        assert_eq!(
            fs::metadata(root.join("store.data")).unwrap().len() as u64,
            expected["data_size"].as_u64().unwrap()
        );
        assert_eq!(
            sha(&root.join("store.data")),
            expected["data_sha256"].as_str().unwrap()
        );
        for segment in expected["segments"].as_array().unwrap() {
            let name = segment["name"].as_str().unwrap();
            assert_eq!(
                sha(&root.join("wal").join(name)),
                segment["sha256"].as_str().unwrap(),
                "{name}"
            );
        }
        let first = fs::read(
            root.join("wal")
                .join(expected["segments"][0]["name"].as_str().unwrap()),
        )
        .unwrap();
        assert_eq!(
            hex(&first[..120]),
            expected["wal_header_sample"].as_str().unwrap()
        );
    }

    #[test]
    fn golden_matrix_matches_python() {
        let expected: serde_json::Value =
            serde_json::from_str(include_str!("fixtures/golden_matrix.json"))
                .expect("组合金样本 JSON");
        let root = workspace("rust-store-golden-matrix");
        let page_size = expected["page_size"].as_u64().unwrap() as u32;
        let segment_size = expected["segment_size"].as_u64().unwrap();
        let pool_bytes = expected["pool_bytes"].as_u64().unwrap() as usize;
        let store_id: [u8; 16] = hex16(expected["store_id"].as_str().unwrap());
        let config = StoreConfig {
            page_size,
            segment_size,
            pool_bytes,
            auto_checkpoint_bytes: None,
            flush_interval_ms: None,
            sync: true,
        };
        let store = PageStore::open(&root, config.clone(), Some(store_id)).unwrap();

        for value in [0x11u8, 0x22, 0x33] {
            let mut tx = store.begin().unwrap();
            for _ in 0..700 {
                let page = tx.allocate().unwrap();
                tx.get(page).unwrap().fill(value);
            }
            tx.commit().unwrap();
        }
        let mut tx = store.begin().unwrap();
        for page in [1, 10, 700] {
            tx.get(page).unwrap()[0] = 0x44;
        }
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        let mut tx = store.begin().unwrap();
        tx.get(1).unwrap()[1] = 0x55;
        let extra = tx.allocate().unwrap();
        tx.get(extra).unwrap().fill(0x66);
        tx.commit().unwrap();
        drop(store);

        let data_path = root.join("store.data");
        assert_eq!(sha(&data_path), expected["data_sha256"].as_str().unwrap());
        let mut segments = fs::read_dir(root.join("wal"))
            .unwrap()
            .map(|entry| entry.unwrap().file_name().into_string().unwrap())
            .filter(|name| fmt::parse_segment_filename(name).is_some())
            .collect::<Vec<_>>();
        segments.sort();
        let expected_segments = expected["segments"].as_array().unwrap();
        assert_eq!(segments.len(), expected_segments.len());
        for (name, segment) in segments.iter().zip(expected_segments) {
            assert_eq!(name, segment["name"].as_str().unwrap());
            assert_eq!(
                sha(&root.join("wal").join(name)),
                segment["sha256"].as_str().unwrap()
            );
        }
        let last = root.join("wal").join(segments.last().unwrap());
        let keep = expected["crash_keep_bytes"].as_u64().unwrap() as usize;
        let bytes = fs::read(&last).unwrap();
        fs::write(&last, &bytes[..keep]).unwrap();

        let store = PageStore::open(&root, config.clone(), Some(store_id)).unwrap();
        assert_eq!(
            store.page_count(),
            expected["recovered_page_count"].as_u64().unwrap() as u32
        );
        let prefix = store.get(1).unwrap();
        let expected_prefix = expected["recovered_page_1_prefix"]
            .as_array()
            .unwrap()
            .iter()
            .map(|value| value.as_u64().unwrap() as u8)
            .collect::<Vec<_>>();
        assert_eq!(&prefix[..expected_prefix.len()], expected_prefix.as_slice());
        drop(store);
        assert_eq!(
            sha(&data_path),
            expected["recovered_data_sha256"].as_str().unwrap()
        );
    }

    #[test]
    fn writer_lock_blocks_second_open() {
        let root = workspace("rust-store-lock");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert!(matches!(
            PageStore::open(&root, config(), Some(STORE_ID)),
            Err(WalError::State(_))
        ));
        drop(store);
        assert!(PageStore::open(&root, config(), Some(STORE_ID)).is_ok());
    }

    #[test]
    fn delta_records_replay_and_skip() {
        let root = workspace("rust-store-delta");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();
        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap()[7] = 0x12;
        tx.commit().unwrap();

        let scan = WalReader::new(&root.join("wal"), 512, 1 << 20, STORE_ID)
            .unwrap()
            .scan(0)
            .unwrap();
        assert!(
            scan.records
                .iter()
                .any(|item| item.kind == fmt::KIND_PAGE_DELTA)
        );
        drop(store);

        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.get(page).unwrap()[0], 0x11);
        assert_eq!(store.get(page).unwrap()[7], 0x12);

        // 页内容与上次 WAL 镜像一致: 不写记录也不写提交流。
        let mut tx = store.begin().unwrap();
        let copy = {
            let data = tx.get(page).unwrap();
            data[0] = 0x22;
            data.to_vec()
        };
        {
            let mut inner = tx.store.lock_inner();
            inner.images.insert(page, copy);
        }
        let before = tx.store.lock_inner().log.next_lsn();
        assert_eq!(tx.commit().unwrap(), before);
    }

    #[test]
    fn background_flush_writes_dirty_pages() {
        let root = workspace("rust-flush-thread");
        let mut flush_config = config();
        flush_config.flush_interval_ms = Some(1);
        let page;
        {
            let store = PageStore::open(&root, flush_config, Some(STORE_ID)).unwrap();
            assert!(store.flush_thread.is_some());
            let mut tx = store.begin().unwrap();
            page = tx.allocate().unwrap();
            tx.get(page).unwrap().fill(0x5A);
            tx.commit().unwrap();
            // 间隔 1ms, 等 500ms 足以让后台线程至少醒一次。
            std::thread::sleep(Duration::from_millis(500));
            assert_eq!(store.stats().dirty_pages, 0);
        }
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.get(page).unwrap()[0], 0x5A);
    }

    #[test]
    fn reader_sees_committed_pages() {
        let root = workspace("rust-store-reader");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x31);
        tx.commit().unwrap();

        // 写者仍持有排它锁, 读者不需要抢锁
        let reader = StoreReader::open(&root).unwrap();
        assert_eq!(reader.page_count(), store.page_count());
        assert_eq!(reader.get(page).unwrap()[0], 0x31);

        // 第二次提交走增量记录
        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap()[..4].copy_from_slice(&[0x11, 0x22, 0x33, 0x44]);
        tx.commit().unwrap();
        let reader = StoreReader::open(&root).unwrap();
        let data = reader.get(page).unwrap();
        assert_eq!(&data[..4], &[0x11, 0x22, 0x33, 0x44]);
        assert_eq!(data[4], 0x31);
        assert!(matches!(reader.get(0), Err(WalError::Corrupt(_))));
        assert!(matches!(reader.get(99), Err(WalError::Corrupt(_))));

        // checkpoint 之后页只存在于数据文件
        store.checkpoint().unwrap();
        let reader = StoreReader::open(&root).unwrap();
        assert_eq!(reader.get(page).unwrap()[0], 0x11);
        drop(store);

        let missing = workspace("rust-store-reader-missing");
        assert!(matches!(StoreReader::open(&missing), Err(WalError::Io(_))));
        let short = workspace("rust-store-reader-short");
        fs::write(short.join("store.data"), [0u8; 10]).unwrap();
        assert!(matches!(
            StoreReader::open(&short),
            Err(WalError::Format(_))
        ));
    }

    #[test]
    fn reader_delta_without_base_reads_file() {
        let root = workspace("rust-store-reader-delta");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x71);
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);

        // 手工写一条没有整页基线的增量记录: 重放窗口里没有该页时, 读者改读数据文件。
        let wal_dir = root.join("wal");
        let scan = WalReader::new(&wal_dir, 512, 1 << 20, STORE_ID)
            .unwrap()
            .scan(0)
            .unwrap();
        let mut log = WalLog::open(&wal_dir, 512, 1 << 20, STORE_ID, 1).unwrap();
        log.resume(scan.end_lsn).unwrap();
        let batch_start = log.next_lsn();
        let payload = fmt::encode_delta_payload(page, 0, &[0x72]).unwrap();
        let prev = log
            .append(
                fmt::KIND_PAGE_DELTA,
                scan.last_record_lsn(),
                batch_start,
                &payload,
            )
            .unwrap();
        log.append(fmt::KIND_COMMIT, prev, batch_start, &2u32.to_le_bytes())
            .unwrap();
        log.sync().unwrap();
        drop(log);

        let reader = StoreReader::open(&root).unwrap();
        assert_eq!(&reader.get(page).unwrap()[..2], &[0x72, 0x71]);
    }

    #[test]
    fn reader_follows_and_checks_crc() {
        let root = workspace("rust-store-reader-follow");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x41);
        tx.commit().unwrap();
        let mut reader = StoreReader::open(&root).unwrap();
        let mut late = StoreReader::open(&root).unwrap();
        let first_end = reader.end_lsn();
        assert!(first_end > 0);
        assert_eq!(reader.get(page).unwrap()[0], 0x41);

        let mut tx = store.begin().unwrap();
        tx.get(page).unwrap()[0] = 0x42;
        let second = tx.commit().unwrap();
        assert_eq!(reader.get(page).unwrap()[0], 0x41);
        assert!(reader.refresh().unwrap() >= 1);
        assert!(reader.end_lsn() > first_end);
        assert_eq!(reader.get(page).unwrap()[0], 0x42);
        assert!(
            reader
                .wait_for_lsn(reader.end_lsn(), Some(Duration::from_millis(100)))
                .unwrap()
        );
        assert!(
            late.wait_for_lsn(second, Some(Duration::from_secs(1)))
                .unwrap()
        );
        assert!(
            !reader
                .wait_for_lsn(u64::MAX, Some(Duration::from_millis(20)))
                .unwrap()
        );

        store.checkpoint().unwrap();
        drop(store);
        drop(reader);

        let data_path = root.join("store.data");
        let mut bytes = fs::read(&data_path).unwrap();
        bytes[512] ^= 0xFF;
        fs::write(&data_path, &bytes).unwrap();
        let reader = StoreReader::open(&root).unwrap();
        assert!(matches!(reader.get(page), Err(WalError::Corrupt(_))));

        let missing = workspace("rust-store-reader-crc-missing");
        let store = PageStore::open(&missing, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap()[0] = 0x43;
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);
        fs::remove_file(missing.join("store.crc")).unwrap();
        let reader = StoreReader::open(&missing).unwrap();
        assert!(matches!(reader.get(page), Err(WalError::Corrupt(_))));
    }

    #[test]
    fn reader_refresh_errors_and_purge() {
        let root = workspace("rust-store-reader-purge");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap()[0] = 0x44;
        tx.commit().unwrap();
        let mut reader = StoreReader::open(&root).unwrap();
        let old_end = reader.end_lsn();
        store.lock_inner().log.rotate_for_test().unwrap();
        store.checkpoint().unwrap();
        reader.refresh().unwrap();
        assert!(reader.end_lsn() > old_end);
        assert_eq!(reader.get(page).unwrap()[0], 0x44);
        drop(store);
        drop(reader);

        let corrupt = workspace("rust-store-reader-wal-corrupt");
        let store = PageStore::open(&corrupt, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap()[0] = 0x45;
        tx.commit().unwrap();
        let mut reader = StoreReader::open(&corrupt).unwrap();
        drop(store);
        let segment = corrupt.join("wal").join(fmt::segment_filename(0));
        let mut bytes = fs::read(&segment).unwrap();
        bytes[0] ^= 0xFF;
        fs::write(&segment, &bytes).unwrap();
        assert!(matches!(reader.refresh(), Err(WalError::Format(_))));
        assert!(matches!(
            reader.wait_for_lsn(reader.end_lsn() + 1, Some(Duration::from_millis(20))),
            Err(WalError::Format(_))
        ));

        let short = workspace("rust-store-reader-crc-short");
        let store = PageStore::open(&short, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap()[0] = 0x46;
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);
        fs::write(short.join("store.crc"), []).unwrap();
        let reader = StoreReader::open(&short).unwrap();
        assert!(matches!(reader.get(page), Err(WalError::Corrupt(_))));
    }

    #[test]
    fn reader_rejects_header_only_data() {
        let root = workspace("rust-store-reader-header-only");
        let header = fmt::Page0Header {
            page_size: 512,
            page_count: 2,
            free_head: 0,
            free_pages: 0,
            generation: 1,
            segment_size: 1 << 20,
            store_id: STORE_ID,
        };
        fs::write(root.join("store.data"), fmt::encode_page0(&header).unwrap()).unwrap();
        assert!(matches!(
            StoreReader::open(&root),
            Err(WalError::Corrupt(_))
        ));
    }

    #[test]
    fn reader_reports_short_page() {
        let root = workspace("rust-store-reader-truncated");
        let store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin().unwrap();
        let first = tx.allocate().unwrap();
        let second = tx.allocate().unwrap();
        tx.get(first).unwrap().fill(0x61);
        tx.get(second).unwrap().fill(0x62);
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);
        let data_path = root.join("store.data");
        let keep = u64::from(config().page_size) * 2;
        let bytes = fs::read(&data_path).unwrap();
        fs::write(&data_path, &bytes[..keep as usize]).unwrap();
        let reader = StoreReader::open(&root).unwrap();
        assert!(matches!(reader.get(second), Err(WalError::Corrupt(_))));
    }

    #[test]
    fn diff_span_detects_edges() {
        assert!(diff_span(b"aa", b"aa").is_none());
        assert_eq!(diff_span(b"abcd", b"aXcY").unwrap().0, 1);
        assert_eq!(diff_span(b"abcd", b"aXcY").unwrap().1, b"XcY".to_vec());
    }

    fn hex16(text: &str) -> [u8; 16] {
        let mut out = [0u8; 16];
        for (index, chunk) in text.as_bytes().chunks(2).enumerate() {
            out[index] = u8::from_str_radix(std::str::from_utf8(chunk).unwrap(), 16).unwrap();
        }
        out
    }

    fn hex(bytes: &[u8]) -> String {
        let mut out = String::with_capacity(bytes.len() * 2);
        for byte in bytes {
            out.push_str(&format!("{byte:02x}"));
        }
        out
    }
}
