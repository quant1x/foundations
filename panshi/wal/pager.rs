// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 数据文件与缓冲池: 定长页读写、LRU 缓存、脏页写回、页校验与写前规则。
//!
//! 与 Python 侧 `panshi/wal/pager.py` 同义。一页只有在
//! `log.durable_lsn() >= page_lsn` 之后才允许写进数据文件; 连续脏页合并成一次写。
//! 每页的 CRC-32C 存在旁路表 `store.crc`(每页 4 字节), 数据文件 `sync` 之后才 `sync` 校验表。

use std::collections::{HashMap, VecDeque};
use std::fs::{File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::Path;

use crate::wal::errors::{Result, WalError};
use crate::wal::format as fmt;
use crate::wal::log::WalLog;

struct Frame {
    data: Vec<u8>,
    page_lsn: u64,
    dirty: bool,
}

/// 数据文件的页读写与缓冲池。
pub struct Pager {
    file: File,
    crc: File,
    page_size: usize,
    max_pages: usize,
    pool: HashMap<u32, Frame>,
    order: VecDeque<u32>,
    hits: u64,
    misses: u64,
}

impl Pager {
    /// 打开数据文件并建立缓冲池。
    ///
    /// # 参数
    /// - `path`: 数据文件路径
    /// - `page_size`: 页大小
    /// - `pool_bytes`: 缓冲池字节数
    pub fn open(path: &Path, page_size: u32, pool_bytes: usize) -> Result<Self> {
        if pool_bytes == 0 {
            return Err(WalError::Size("pool_bytes 必须为正".to_string()));
        }
        let file = OpenOptions::new().read(true).write(true).open(path)?;
        let crc_path = path.with_extension("crc");
        let mut crc_options = OpenOptions::new();
        crc_options.read(true);
        crc_options.write(true);
        crc_options.create(true);
        crc_options.truncate(false);
        let crc = crc_options.open(crc_path)?;
        Ok(Self {
            file,
            crc,
            page_size: page_size as usize,
            max_pages: (pool_bytes / page_size as usize).max(64),
            pool: HashMap::new(),
            order: VecDeque::new(),
            hits: 0,
            misses: 0,
        })
    }

    /// 读一页; 命中缓冲池直接返回副本。
    ///
    /// # 错误
    /// 页超出数据文件长度时返回 [`WalError::Corrupt`]。
    pub fn read(&mut self, log: &mut WalLog, pgno: u32) -> Result<Vec<u8>> {
        if let Some(frame) = self.pool.get(&pgno) {
            let data = frame.data.clone();
            self.touch(pgno);
            self.hits += 1;
            return Ok(data);
        }
        self.misses += 1;
        let data = self.read_disk(pgno)?;
        self.pool.insert(
            pgno,
            Frame {
                data: data.clone(),
                page_lsn: 0,
                dirty: false,
            },
        );
        self.order.push_back(pgno);
        self.evict(log)?;
        Ok(data)
    }

    /// 把一页放进缓冲池并标脏。
    pub fn write(&mut self, log: &mut WalLog, pgno: u32, data: &[u8], page_lsn: u64) -> Result<()> {
        if data.len() != self.page_size {
            return Err(WalError::Size(format!(
                "页 {pgno} 长度 {} 不等于 {}",
                data.len(),
                self.page_size
            )));
        }
        match self.pool.get_mut(&pgno) {
            Some(frame) => {
                frame.data.copy_from_slice(data);
                frame.page_lsn = page_lsn;
                frame.dirty = true;
            }
            None => {
                self.pool.insert(
                    pgno,
                    Frame {
                        data: data.to_vec(),
                        page_lsn,
                        dirty: true,
                    },
                );
            }
        }
        self.touch(pgno);
        self.evict(log)
    }

    /// 恢复专用: 直接整页覆盖数据文件, 不进缓冲池。
    pub fn replay_write(&mut self, pgno: u32, data: &[u8]) -> Result<()> {
        if data.len() != self.page_size {
            return Err(WalError::Size(format!(
                "页 {pgno} 长度 {} 不等于 {}",
                data.len(),
                self.page_size
            )));
        }
        self.pool.remove(&pgno);
        self.order.retain(|item| *item != pgno);
        let offset = u64::from(pgno) * self.page_size as u64;
        self.file.seek(SeekFrom::Start(offset))?;
        self.file.write_all(data)?;
        self.write_crc(pgno, data)?;
        Ok(())
    }

    /// 为已有页补齐缺失的校验值, 并把校验表截到 `page_count` 项。
    ///
    /// # 错误
    /// 数据文件读失败或校验表写失败时返回 [`WalError::Io`]。
    pub fn ensure_crcs(&mut self, page_count: u32) -> Result<()> {
        let data_pages = (self.file.metadata()?.len() / self.page_size as u64) as u32;
        let limit = page_count.min(data_pages);
        for pgno in 0..limit {
            if self.read_crc(pgno)?.is_none() {
                let mut page = vec![0u8; self.page_size];
                let offset = u64::from(pgno) * self.page_size as u64;
                self.file.seek(SeekFrom::Start(offset))?;
                self.file.read_exact(&mut page)?;
                self.write_crc(pgno, &page)?;
            }
        }
        if self.crc.metadata()?.len() > u64::from(page_count) * 4 {
            self.crc.set_len(u64::from(page_count) * 4)?;
        }
        self.crc.flush()?;
        Ok(())
    }

    fn read_crc(&mut self, pgno: u32) -> Result<Option<u32>> {
        self.crc.seek(SeekFrom::Start(u64::from(pgno) * 4))?;
        let mut raw = [0u8; 4];
        match self.crc.read_exact(&mut raw) {
            Ok(()) => Ok(Some(u32::from_le_bytes(raw))),
            Err(error) if error.kind() == std::io::ErrorKind::UnexpectedEof => Ok(None),
            Err(error) => Err(error.into()),
        }
    }

    fn write_crc(&mut self, pgno: u32, data: &[u8]) -> Result<()> {
        self.crc.seek(SeekFrom::Start(u64::from(pgno) * 4))?;
        self.crc.write_all(&fmt::crc32c(data, 0).to_le_bytes())?;
        Ok(())
    }

    /// 恢复专用: 在现有页镜像上覆盖一段字节, 不进缓冲池。
    pub fn replay_patch(&mut self, pgno: u32, offset: u32, chunk: &[u8]) -> Result<()> {
        let mut data = vec![0u8; self.page_size];
        let start = u64::from(pgno) * self.page_size as u64;
        let size = self.file.metadata()?.len();
        if start < size {
            let take = ((size - start) as usize).min(self.page_size);
            self.file.seek(SeekFrom::Start(start))?;
            self.file.read_exact(&mut data[..take])?;
        }
        let begin = offset as usize;
        data[begin..begin + chunk.len()].copy_from_slice(chunk);
        self.pool.remove(&pgno);
        self.order.retain(|item| *item != pgno);
        self.file.seek(SeekFrom::Start(start))?;
        self.file.write_all(&data)?;
        self.write_crc(pgno, &data)?;
        Ok(())
    }

    /// 把脏页按页号顺序写回, 连续页合并成一次写。
    ///
    /// # 返回
    /// 写回的页数。
    pub fn flush(&mut self, log: &mut WalLog, sync: bool) -> Result<usize> {
        let mut dirty: Vec<u32> = Vec::new();
        for (pgno, frame) in &self.pool {
            if frame.dirty {
                dirty.push(*pgno);
            }
        }
        dirty.sort_unstable();
        if dirty.is_empty() {
            if sync {
                self.file.sync_all()?;
                self.crc.sync_all()?;
            }
            return Ok(0);
        }
        for run in self.runs(&dirty) {
            self.persist_run(log, &run)?;
        }
        self.crc.flush()?;
        if sync {
            self.file.sync_all()?;
            self.crc.sync_all()?;
        }
        Ok(dirty.len())
    }

    /// 取脏页快照并清脏标记; 之后对同一页的修改会重新标脏。
    pub fn snapshot_dirty(&mut self) -> Vec<(u32, Vec<u8>)> {
        let mut pages: Vec<(u32, Vec<u8>)> = self
            .pool
            .iter()
            .filter(|(_, frame)| frame.dirty)
            .map(|(pgno, frame)| (*pgno, frame.data.clone()))
            .collect();
        for (pgno, _) in &pages {
            if let Some(frame) = self.pool.get_mut(pgno) {
                frame.dirty = false;
            }
        }
        pages.sort_unstable_by_key(|(pgno, _)| *pgno);
        pages
    }

    /// 把数据文件截到指定页数。
    pub fn truncate_pages(&mut self, page_count: u32) -> Result<()> {
        let length = u64::from(page_count) * self.page_size as u64;
        self.file.set_len(length)?;
        self.crc.set_len(u64::from(page_count) * 4)?;
        Ok(())
    }

    /// 缓冲池中的页数。
    #[must_use]
    pub fn cached_pages(&self) -> usize {
        self.pool.len()
    }

    /// 缓冲池中尚未写回的页数。
    #[must_use]
    pub fn dirty_pages(&self) -> usize {
        self.pool.values().filter(|frame| frame.dirty).count()
    }

    /// 缓冲池命中次数。
    #[must_use]
    pub fn hits(&self) -> u64 {
        self.hits
    }

    /// 缓冲池未命中次数。
    #[must_use]
    pub fn misses(&self) -> u64 {
        self.misses
    }

    fn touch(&mut self, pgno: u32) {
        self.order.retain(|item| *item != pgno);
        self.order.push_back(pgno);
    }

    fn read_disk(&mut self, pgno: u32) -> Result<Vec<u8>> {
        let offset = u64::from(pgno) * self.page_size as u64;
        let size = self.file.metadata()?.len();
        if offset + self.page_size as u64 > size {
            return Err(WalError::Corrupt(format!("页 {pgno} 超出数据文件长度")));
        }
        let mut data = vec![0u8; self.page_size];
        self.file.seek(SeekFrom::Start(offset))?;
        self.file.read_exact(&mut data)?;
        let expected = self
            .read_crc(pgno)?
            .ok_or_else(|| WalError::Corrupt(format!("页 {pgno} 缺少校验值")))?;
        if fmt::crc32c(&data, 0) != expected {
            return Err(WalError::Corrupt(format!("页 {pgno} CRC 不符")));
        }
        Ok(data)
    }

    fn runs(&self, dirty: &[u32]) -> Vec<Vec<u32>> {
        let mut runs: Vec<Vec<u32>> = Vec::new();
        let mut current: Vec<u32> = Vec::new();
        for pgno in dirty {
            let split = !current.is_empty()
                && (*pgno != current[current.len() - 1] + 1
                    || current.len() * self.page_size + self.page_size > fmt::IO_BATCH_BYTES);
            if split {
                runs.push(std::mem::take(&mut current));
            }
            current.push(*pgno);
        }
        if !current.is_empty() {
            runs.push(current);
        }
        runs
    }

    fn persist_run(&mut self, log: &mut WalLog, run: &[u32]) -> Result<()> {
        let mut max_lsn = 0u64;
        let mut blob = Vec::with_capacity(run.len() * self.page_size);
        for pgno in run {
            if let Some(frame) = self.pool.get(pgno) {
                max_lsn = max_lsn.max(frame.page_lsn);
                blob.extend_from_slice(&frame.data);
            }
        }
        if log.durable_lsn() < max_lsn {
            log.sync()?;
        }
        self.file
            .seek(SeekFrom::Start(u64::from(run[0]) * self.page_size as u64))?;
        self.file.write_all(&blob)?;
        for pgno in run {
            if let Some(frame) = self.pool.get(pgno) {
                let data = frame.data.clone();
                self.write_crc(*pgno, &data)?;
            }
            if let Some(frame) = self.pool.get_mut(pgno) {
                frame.dirty = false;
            }
        }
        Ok(())
    }

    fn evict(&mut self, log: &mut WalLog) -> Result<()> {
        while self.pool.len() > self.max_pages {
            let pgno = *self.order.front().expect("池非空");
            if self.pool.get(&pgno).is_some_and(|frame| frame.dirty) {
                self.persist_run(log, &[pgno])?;
            }
            self.pool.remove(&pgno);
            self.order.pop_front();
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::path::PathBuf;

    const STORE_ID: [u8; 16] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];
    const PAGE: usize = 512;

    fn workspace(name: &str) -> PathBuf {
        let base = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let root = base.parent().expect("仓库根").join("temp/wal").join(name);
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(&root).expect("建目录");
        root
    }

    fn data_file(root: &std::path::Path, pages: u8) -> PathBuf {
        let path = root.join("store.data");
        let mut bytes = Vec::new();
        for index in 0..pages {
            bytes.extend(std::iter::repeat_n(index, PAGE));
        }
        fs::write(&path, bytes).unwrap();
        path
    }

    fn open(name: &str) -> (PathBuf, WalLog, Pager) {
        let root = workspace(name);
        let path = data_file(&root, 4);
        let log = WalLog::open(&root.join("wal"), 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        pager.ensure_crcs(4).unwrap();
        (root, log, pager)
    }

    #[test]
    fn errors_and_reads() {
        let root = workspace("rust-pager-errors");
        let empty = root.join("store.data");
        fs::write(&empty, vec![0u8; PAGE]).unwrap();
        assert!(matches!(
            Pager::open(&empty, 512, 0),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            Pager::open(&root.join("missing.data"), 512, 1024),
            Err(WalError::Io(_))
        ));

        let (_root, mut log, mut pager) = open("rust-pager-read");
        assert_eq!(pager.read(&mut log, 1).unwrap()[0], 1);
        assert_eq!(pager.misses(), 1);
        assert_eq!(pager.read(&mut log, 1).unwrap()[0], 1);
        assert_eq!(pager.hits(), 1);
        assert!(matches!(
            pager.read(&mut log, 99),
            Err(WalError::Corrupt(_))
        ));
    }

    #[test]
    fn write_and_length_errors() {
        let (_root, mut log, mut pager) = open("rust-pager-write");
        assert!(matches!(
            pager.write(&mut log, 1, &[0u8; 10], 0),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            pager.replay_write(1, &[0u8; 10]),
            Err(WalError::Size(_))
        ));

        pager.write(&mut log, 1, &[0xAAu8; PAGE], 0).unwrap();
        assert_eq!(pager.dirty_pages(), 1);
        assert_eq!(pager.flush(&mut log, false).unwrap(), 1);
        assert_eq!(pager.dirty_pages(), 0);
        assert_eq!(pager.flush(&mut log, true).unwrap(), 0);
        assert_eq!(pager.flush(&mut log, false).unwrap(), 0);
    }

    #[test]
    fn clean_pages_are_evicted() {
        let root = workspace("rust-pager-clean-evict");
        let path = data_file(&root, 70);
        let mut log = WalLog::open(&root.join("wal"), 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        pager.ensure_crcs(70).unwrap();
        for pgno in 0..70u32 {
            pager.read(&mut log, pgno).unwrap();
        }
        assert!(pager.cached_pages() <= pager.max_pages);
    }

    #[test]
    fn runs_and_write_ahead() {
        let (_root, mut log, mut pager) = open("rust-pager-runs");
        assert!(pager.runs(&[]).is_empty());
        assert_eq!(
            pager.runs(&[1, 2, 3, 7, 8]),
            vec![vec![1, 2, 3], vec![7, 8]]
        );
        pager.persist_run(&mut log, &[99]).unwrap();

        log.append(fmt::KIND_PAGE, 0, 0, &vec![0u8; 512]).unwrap();
        let page_lsn = log.next_lsn();
        let before = log.durable_lsn();
        pager.write(&mut log, 2, &[0xBBu8; PAGE], page_lsn).unwrap();
        assert!(pager.flush(&mut log, false).unwrap() >= 1);
        assert!(log.durable_lsn() > before);
    }

    #[test]
    fn crc_repairs_and_detects_corruption() {
        let root = workspace("rust-pager-crc");
        let path = data_file(&root, 4);
        let mut log = WalLog::open(&root.join("wal"), 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        assert!(matches!(pager.read(&mut log, 0), Err(WalError::Corrupt(_))));

        pager.ensure_crcs(4).unwrap();
        assert_eq!(pager.read(&mut log, 1).unwrap()[0], 1);
        assert_eq!(fs::metadata(root.join("store.crc")).unwrap().len(), 16);

        pager.ensure_crcs(2).unwrap();
        assert_eq!(fs::metadata(root.join("store.crc")).unwrap().len(), 8);

        pager.truncate_pages(2).unwrap();
        assert_eq!(
            fs::metadata(root.join("store.data")).unwrap().len(),
            2 * PAGE as u64
        );

        let mut bytes = fs::read(&path).unwrap();
        bytes[PAGE] ^= 0xFF;
        fs::write(&path, &bytes).unwrap();
        drop(pager);

        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        assert!(matches!(pager.read(&mut log, 1), Err(WalError::Corrupt(_))));
    }

    #[test]
    fn crc_read_and_patch_edges() {
        let root = workspace("rust-pager-crc-edge");
        let path = data_file(&root, 2);
        let mut log = WalLog::open(&root.join("wal"), 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        pager.ensure_crcs(2).unwrap();
        pager.read(&mut log, 0).unwrap();
        pager.replay_patch(0, 1, &[0xAA]).unwrap();
        let mut write_only = OpenOptions::new()
            .write(true)
            .open(root.join("store.crc"))
            .unwrap();
        std::mem::swap(&mut pager.crc, &mut write_only);
        assert!(pager.read(&mut log, 0).is_err());

        let mut pager = Pager::open(&path, 512, 64 * 512).unwrap();
        pager.replay_patch(5, 3, &[0xAA]).unwrap();
        assert_eq!(pager.read(&mut log, 5).unwrap()[3], 0xAA);
    }

    #[test]
    fn eviction_persists_dirty_page() {
        let (root, mut log, mut pager) = open("rust-pager-evict");
        for pgno in 4..70u32 {
            let lsn = log.next_lsn();
            pager
                .write(&mut log, pgno, &[pgno as u8; PAGE], lsn)
                .unwrap();
        }
        assert!(pager.cached_pages() <= pager.max_pages);
        let bytes = fs::read(root.join("store.data")).unwrap();
        assert_eq!(bytes[4 * PAGE], 4);

        pager.replay_write(0, &[0x7Fu8; PAGE]).unwrap();
        pager.flush(&mut log, true).unwrap();
        let bytes = fs::read(root.join("store.data")).unwrap();
        assert_eq!(bytes[0], 0x7F);
        pager.truncate_pages(3).unwrap();
        assert_eq!(
            fs::metadata(root.join("store.data")).unwrap().len(),
            3 * PAGE as u64
        );
    }
}
