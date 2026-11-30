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
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread::JoinHandle;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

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
pub struct PageStore {
    root: PathBuf,
    data_path: PathBuf,
    config: StoreConfig,
    store_id: [u8; fmt::STORE_ID_SIZE],
    recovery: RecoveryReport,
    debug_crash_at: Option<CrashStage>,
    inner: Arc<Mutex<Inner>>,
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

        let redo_lsn = scan
            .last_checkpoint()
            .map_or(0, |checkpoint| checkpoint.end_lsn);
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
        }));
        let flush_thread = config
            .flush_interval_ms
            .map(|interval| start_flush_thread(Arc::clone(&inner), interval));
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
    pub fn get(&mut self, pgno: u32) -> Result<Vec<u8>> {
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

    /// 开始一个写事务; Rust 的 `&mut self` 已保证同一时刻只有一个。
    pub fn begin(&mut self) -> PageTx<'_> {
        PageTx {
            store: self,
            copies: BTreeMap::new(),
            new_pages: BTreeSet::new(),
            freed: BTreeSet::new(),
        }
    }

    /// 把缓冲池中的脏页写回数据文件(不 `fsync`)。
    ///
    /// # 返回
    /// 写回的页数。
    pub fn flush(&mut self) -> Result<usize> {
        let mut inner = self.lock_inner();
        inner.flush_pages(false)
    }

    /// 刷盘并推进 redo 点, 回收 redo 之前的整段。
    ///
    /// # 错误
    /// I/O 失败或注入崩溃。
    pub fn checkpoint(&mut self) -> Result<CheckpointStats> {
        let mut inner = self.lock_inner();
        self.checkpoint_locked(&mut inner)
    }

    fn checkpoint_locked(&self, inner: &mut Inner) -> Result<CheckpointStats> {
        inner.log.sync()?;
        let pages = inner.flush_pages(true)?;
        self.maybe_crash(CrashStage::AfterDataFlush)?;
        let checkpoint_lsn = inner.log.append(
            fmt::KIND_CHECKPOINT,
            inner.last_record_lsn,
            0,
            &inner.page_count.to_le_bytes(),
        )?;
        inner.log.sync()?;
        inner.images.clear();
        inner.last_record_lsn = checkpoint_lsn;
        inner.last_checkpoint_lsn = checkpoint_lsn;
        self.maybe_crash(CrashStage::AfterCheckpointRecord)?;
        let removed = inner
            .log
            .recycle(fmt::segment_of(checkpoint_lsn, self.config.segment_size))?;
        Ok(CheckpointStats {
            pages_written: pages,
            redo_lsn: checkpoint_lsn
                + fmt::align(fmt::RECORD_HEADER_SIZE + 4, fmt::ALIGNMENT) as u64,
            segments_removed: removed,
        })
    }

    fn auto_checkpoint(&self, inner: &mut Inner) -> Result<()> {
        let reached = self
            .config
            .auto_checkpoint_bytes
            .is_some_and(|limit| inner.log.next_lsn() - inner.last_checkpoint_lsn >= limit);
        if reached {
            self.checkpoint_locked(inner)?;
        }
        Ok(())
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

/// 起后台刷脏线程并返回停止信号与句柄。
fn start_flush_thread(inner: Arc<Mutex<Inner>>, interval_ms: u64) -> FlushRunner {
    let stop = Arc::new((Mutex::new(false), Condvar::new()));
    let signal = Arc::clone(&stop);
    let handle = std::thread::spawn(move || {
        let _ = flush_until_stopped(&inner, &signal, Duration::from_millis(interval_ms));
    });
    FlushRunner { stop, handle }
}

/// 后台按间隔把脏页写回数据文件; 遇到 I/O 错误即停止, 与 Go 侧 goroutine 同口径。
fn flush_until_stopped(
    inner: &Mutex<Inner>,
    stop: &(Mutex<bool>, Condvar),
    interval: Duration,
) -> Result<()> {
    let (flag, wake) = stop;
    loop {
        let guard = flag.lock().expect("刷脏停止标志");
        let (guard, _) = wake.wait_timeout(guard, interval).expect("等待刷脏间隔");
        let stopped = *guard;
        drop(guard);
        if stopped {
            return Ok(());
        }
        let mut state = inner.lock().expect("存储锁");
        state.flush_pages(false)?;
    }
}

/// 只读视图: 读页 0 与 WAL, 把最后一个 checkpoint 之后的已提交批次重放到内存。
///
/// 写者独占 `store.lock` 不影响本类型: 数据文件只会被刷脏写到脏页, 而有 WAL 记录的页在
/// 重放里会被整页镜像或增量覆盖, 没有 WAL 记录的页又不会被刷脏改写, 所以读者看到的
/// 始终是已提交状态, 不需要与写者抢锁。
pub struct StoreReader {
    data_path: PathBuf,
    header: fmt::Page0Header,
    pages: std::collections::BTreeMap<u32, Vec<u8>>,
}

impl StoreReader {
    /// 打开库目录建立只读视图。
    ///
    /// # 错误
    /// 数据文件缺失或打不开、页 0 或段头格式不符、WAL 段被回收。
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let root = path.as_ref();
        let data_path = root.join("store.data");
        let mut file = File::open(&data_path)?;
        let mut head = [0u8; fmt::PAGE0_HEADER_SIZE];
        let count = file.read(&mut head)?;
        let header = fmt::decode_page0(&head[..count])?;
        let scan = WalReader::new(
            &root.join("wal"),
            header.page_size,
            header.segment_size,
            header.store_id,
        )?
        .scan(0)?;
        let mut reader = Self {
            data_path,
            header,
            pages: std::collections::BTreeMap::new(),
        };
        reader.replay(&scan)?;
        Ok(reader)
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
    /// 页号越界或数据文件缺页时返回 [`WalError::Corrupt`]。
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
            Some(p) => Ok(p),
            None => self.read_file(pgno),
        }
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
        Ok(data)
    }

    fn replay(&mut self, scan: &WalScan) -> Result<()> {
        let redo_lsn = scan
            .last_checkpoint()
            .map_or(0, |checkpoint| checkpoint.end_lsn);
        for batch in &scan.batches {
            if batch.start_lsn < redo_lsn {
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
            }
        }
        Ok(())
    }
}

/// 单写者事务: 页副本、分配、释放与提交。
pub struct PageTx<'a> {
    store: &'a mut PageStore,
    copies: BTreeMap<u32, Vec<u8>>,
    new_pages: BTreeSet<u32>,
    freed: BTreeSet<u32>,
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

    /// 提交事务: 变化页按页号升序写 WAL, 成功后发布到缓冲池。
    ///
    /// # 返回
    /// 提交记录的 LSN; 无变化时返回当前 WAL 末尾, 不写任何记录。
    pub fn commit(self) -> Result<u64> {
        let store = self.store;
        let mut inner = store.lock_inner();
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
        if store.config.sync {
            inner.log.sync()?;
        }
        store.maybe_crash(CrashStage::AfterWalSync)?;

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
        store.maybe_crash(CrashStage::AfterPoolApply)?;
        store.auto_checkpoint(&mut inner)?;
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
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 1);
        assert_eq!(store.store_id(), STORE_ID);

        let mut tx = store.begin();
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

        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 3);
        assert_eq!(store.get(second).unwrap(), vec![0x22; 512]);
        assert!(store.recovery().replayed_batches >= 1);
    }

    #[test]
    fn free_list_reuse() {
        let root = workspace("rust-store-free");
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
        let a = tx.allocate().unwrap();
        let b = tx.allocate().unwrap();
        tx.commit().unwrap();
        assert_eq!((a, b), (1, 2));

        let mut tx = store.begin();
        tx.free(a).unwrap();
        tx.commit().unwrap();
        assert_eq!(store.stats().free_pages, 1);

        let mut tx = store.begin();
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
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x77);
        tx.commit().unwrap();
        let stats = store.checkpoint().unwrap();
        assert!(stats.pages_written >= 2);
        assert!(stats.redo_lsn > 0);
        assert_eq!(store.stats().dirty_pages, 0);
        drop(store);

        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.recovery().replayed_batches, 0);
        assert_eq!(store.get(page).unwrap()[0], 0x77);
        assert_eq!(store.page_count(), 2);
    }

    #[test]
    fn auto_checkpoint_and_reopen() {
        let root = workspace("rust-store-auto");
        let mut cfg = config();
        cfg.auto_checkpoint_bytes = Some(2048);
        let mut store = PageStore::open(&root, cfg.clone(), Some(STORE_ID)).unwrap();
        for index in 0..8u8 {
            let mut tx = store.begin();
            let page = tx.allocate().unwrap();
            tx.get(page).unwrap().fill(index + 1);
            tx.commit().unwrap();
        }
        assert!(store.stats().checkpoint_lsn > 0);
        assert_eq!(store.stats().segment_count, 1);
        store.checkpoint().unwrap();
        drop(store);

        let mut store = PageStore::open(&root, cfg, Some(STORE_ID)).unwrap();
        assert_eq!(store.page_count(), 9);
        assert_eq!(store.get(8).unwrap()[0], 8);
        assert_eq!(store.recovery().replayed_batches, 0);
    }

    #[test]
    fn crash_after_wal_sync_keeps_commit() {
        let root = workspace("rust-store-crash");
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();
        store.checkpoint().unwrap();
        drop(store);

        let mut store =
            PageStore::open_with_crash(&root, config(), Some(STORE_ID), CrashStage::AfterWalSync)
                .unwrap();
        let mut tx = store.begin();
        tx.get(page).unwrap().fill(0x22);
        let error = tx.commit().unwrap_err();
        assert!(matches!(error, WalError::Injected(_)));
        let durable = store.stats().durable_lsn;
        drop(store);

        truncate_wal(&root, durable);
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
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
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert!(matches!(store.get(0), Err(WalError::Corrupt(_))));
        assert!(matches!(store.get(9), Err(WalError::Corrupt(_))));
        assert_eq!(store.root(), root.as_path());
        assert_eq!(store.data_path(), root.join("store.data"));

        let mut tx = store.begin();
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
        let tx = store.begin();
        assert_eq!(tx.commit().unwrap(), before);
    }

    #[test]
    fn random_store_id_and_free_list_corruption() {
        let root = workspace("rust-store-random-id");
        let store = PageStore::open(&root, config(), None).unwrap();
        assert_ne!(store.store_id(), [0u8; 16]);
        drop(store);

        let mut store = PageStore::open(&root, config(), None).unwrap();
        let mut tx = store.begin();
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

        let mut store = PageStore::open(&root, config(), None).unwrap();
        let mut tx = store.begin();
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
        let mut store = PageStore::open(
            &root,
            StoreConfig {
                sync: false,
                ..config()
            },
            Some(STORE_ID),
        )
        .unwrap();
        let mut tx = store.begin();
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
        let mut store = PageStore::open(&root, config, Some(store_id)).unwrap();

        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();

        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x22);
        tx.commit().unwrap();

        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x33);
        tx.commit().unwrap();

        let mut tx = store.begin();
        tx.free(2).unwrap();
        tx.commit().unwrap();

        let mut tx = store.begin();
        tx.get(1).unwrap().fill(0x44);
        tx.commit().unwrap();

        let mut tx = store.begin();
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
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x11);
        tx.commit().unwrap();
        let mut tx = store.begin();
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

        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.get(page).unwrap()[0], 0x11);
        assert_eq!(store.get(page).unwrap()[7], 0x12);

        // 页内容与上次 WAL 镜像一致: 不写记录也不写提交流。
        let mut tx = store.begin();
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
            let mut store = PageStore::open(&root, flush_config, Some(STORE_ID)).unwrap();
            assert!(store.flush_thread.is_some());
            let mut tx = store.begin();
            page = tx.allocate().unwrap();
            tx.get(page).unwrap().fill(0x5A);
            tx.commit().unwrap();
            // 间隔 1ms, 等 500ms 足以让后台线程至少醒一次。
            std::thread::sleep(Duration::from_millis(500));
            assert_eq!(store.stats().dirty_pages, 0);
        }
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        assert_eq!(store.get(page).unwrap()[0], 0x5A);
    }

    #[test]
    fn reader_sees_committed_pages() {
        let root = workspace("rust-store-reader");
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
        let page = tx.allocate().unwrap();
        tx.get(page).unwrap().fill(0x31);
        tx.commit().unwrap();

        // 写者仍持有排它锁, 读者不需要抢锁
        let reader = StoreReader::open(&root).unwrap();
        assert_eq!(reader.page_count(), store.page_count());
        assert_eq!(reader.get(page).unwrap()[0], 0x31);

        // 第二次提交走增量记录
        let mut tx = store.begin();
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
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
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
    fn reader_reports_short_page() {
        let root = workspace("rust-store-reader-truncated");
        let mut store = PageStore::open(&root, config(), Some(STORE_ID)).unwrap();
        let mut tx = store.begin();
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
