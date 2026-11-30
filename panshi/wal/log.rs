// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 段文件管理: 追加记录、轮转段、`fsync`、整段回收、崩溃后复位写指针。
//!
//! 与 Python 侧 `panshi/wal/log.py` 同义; 单写者, 不做跨进程锁。

use std::fs::{self, File, OpenOptions};
use std::io::{Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};

use crate::wal::errors::{Result, WalError};
use crate::wal::format as fmt;

/// 单个目录下的 WAL 段集合。
pub struct WalLog {
    root: PathBuf,
    page_size: u32,
    segment_size: u64,
    store_id: [u8; fmt::STORE_ID_SIZE],
    generation: u64,
    file: File,
    segno: u64,
    offset: u64,
    next_lsn: u64,
    durable_lsn: u64,
    oldest_segno: u64,
}

impl WalLog {
    /// 打开或创建 WAL 段目录。
    ///
    /// # 参数
    /// - `root`: 段目录
    /// - `page_size`: 页大小
    /// - `segment_size`: 段大小
    /// - `store_id`: 库标识
    /// - `generation`: 库代数
    ///
    /// # 错误
    /// 尺寸非法、现存段缺少段头时返回对应错误。
    pub fn open(
        root: &Path,
        page_size: u32,
        segment_size: u64,
        store_id: [u8; fmt::STORE_ID_SIZE],
        generation: u64,
    ) -> Result<Self> {
        fmt::validate_page_size(page_size)?;
        fmt::validate_segment_size(segment_size, page_size)?;
        fs::create_dir_all(root)?;
        let segments = list_segments(root)?;
        let (segno, file, oldest_segno, offset) = if segments.is_empty() {
            create_segment(root, 0, page_size, segment_size, store_id, generation)?;
            let path = root.join(fmt::segment_filename(0));
            (
                0,
                OpenOptions::new().read(true).write(true).open(path)?,
                0,
                64,
            )
        } else {
            let segno = *segments.last().expect("已判非空");
            let path = root.join(fmt::segment_filename(segno));
            let size = fs::metadata(&path)?.len();
            if size < fmt::SEGMENT_HEADER_SIZE as u64 {
                return Err(WalError::Corrupt(format!(
                    "段文件 {} 缺少段头",
                    path.display()
                )));
            }
            (
                segno,
                OpenOptions::new().read(true).write(true).open(path)?,
                segments[0],
                size,
            )
        };
        let next_lsn = fmt::segment_base(segno, segment_size) + offset;
        Ok(Self {
            root: root.to_path_buf(),
            page_size,
            segment_size,
            store_id,
            generation,
            file,
            segno,
            offset,
            next_lsn,
            durable_lsn: next_lsn,
            oldest_segno,
        })
    }

    /// 下一条记录的起始 LSN。
    #[must_use]
    pub fn next_lsn(&self) -> u64 {
        self.next_lsn
    }

    /// 已 `fsync` 落盘的末尾 LSN。
    #[must_use]
    pub fn durable_lsn(&self) -> u64 {
        self.durable_lsn
    }

    /// 现存最旧段的起始 LSN。
    #[must_use]
    pub fn oldest_lsn(&self) -> u64 {
        fmt::segment_base(self.oldest_segno, self.segment_size)
    }

    /// 现存段文件数量。
    #[must_use]
    pub fn segment_count(&self) -> usize {
        list_segments(&self.root).map_or(0, |items| items.len())
    }

    /// 现存段文件总字节数。
    #[must_use]
    pub fn size_bytes(&self) -> u64 {
        list_segments(&self.root)
            .unwrap_or_default()
            .into_iter()
            .filter_map(|segno| fs::metadata(self.root.join(fmt::segment_filename(segno))).ok())
            .map(|meta| meta.len())
            .sum()
    }

    /// 追加一条记录(只写进文件, 未 `fsync`)。
    ///
    /// # 参数
    /// - `kind`: 记录类型
    /// - `prev_lsn`: 上一条记录的起始 LSN
    /// - `batch_start_lsn`: 所属批次的起始 LSN
    /// - `payload`: 载荷
    ///
    /// # 返回
    /// 本条记录的起始 LSN。
    ///
    /// # 错误
    /// 单条记录放不进一个段时返回 [`WalError::Size`]。
    pub fn append(
        &mut self,
        kind: u8,
        prev_lsn: u64,
        batch_start_lsn: u64,
        payload: &[u8],
    ) -> Result<u64> {
        let record = fmt::encode_record(kind, prev_lsn, batch_start_lsn, payload);
        if record.len() as u64 > self.segment_size - fmt::SEGMENT_HEADER_SIZE as u64 {
            return Err(WalError::Size(format!(
                "记录 {} 字节放不进段 {}, 上限 {}",
                record.len(),
                self.segment_size,
                self.segment_size - fmt::SEGMENT_HEADER_SIZE as u64
            )));
        }
        if self.offset + record.len() as u64 > self.segment_size {
            self.pad_to_segment_end()?;
            self.rotate()?;
        }
        let lsn = fmt::segment_base(self.segno, self.segment_size) + self.offset;
        self.file.seek(SeekFrom::Start(self.offset))?;
        self.file.write_all(&record)?;
        self.offset += record.len() as u64;
        self.next_lsn = fmt::segment_base(self.segno, self.segment_size) + self.offset;
        Ok(lsn)
    }

    /// 兼容 Python 侧的 `flush`: 无缓冲写, 本身不做事。
    pub fn flush(&self) {}

    /// 克隆当前段句柄, 供并发提交在锁外 `fsync`。
    ///
    /// # 错误
    /// 操作系统不支持复制句柄或句柄已关闭。
    pub fn try_clone(&self) -> Result<File> {
        self.file.try_clone().map_err(WalError::from)
    }

    /// `fsync` 当前段, 并把 `durable_lsn` 推进到调用时的 `next_lsn`。
    ///
    /// `fsync` 期间可能有并发追加, 因此先记下目标 LSN, 成功后再推进; 不能直接按
    /// 调用返回时的 `next_lsn` 记账, 否则会把尚未落盘的尾部算成已持久。
    pub fn sync(&mut self) -> Result<()> {
        let target = self.next_lsn;
        self.file.sync_all()?;
        self.mark_durable(target);
        Ok(())
    }

    /// 把持久点推进到 `lsn`, 不倒退。
    pub fn mark_durable(&mut self, lsn: u64) {
        if lsn > self.durable_lsn {
            self.durable_lsn = lsn;
        }
    }

    /// 用例专用: 强制轮转到下一段。
    #[cfg(test)]
    pub(crate) fn rotate_for_test(&mut self) -> Result<()> {
        self.rotate()
    }

    /// 删除段号小于 `keep_segno` 的整段。
    ///
    /// # 返回
    /// 删除的段数。
    ///
    /// # 错误
    /// `keep_segno` 越过当前写入段时返回 [`WalError::State`]。
    pub fn recycle(&mut self, keep_segno: u64) -> Result<u64> {
        self.recycle_limited(keep_segno, None)
    }

    /// 删除段号小于 `keep_segno` 的整段, 单次最多删除 `limit` 段。
    pub fn recycle_limited(&mut self, keep_segno: u64, limit: Option<usize>) -> Result<u64> {
        if keep_segno > self.segno {
            return Err(WalError::State(format!(
                "keep_segno {keep_segno} 超过当前段 {}",
                self.segno
            )));
        }
        let mut removed = 0u64;
        for segno in list_segments(&self.root)? {
            if segno >= keep_segno || limit.is_some_and(|max| removed as usize >= max) {
                break;
            }
            fs::remove_file(self.root.join(fmt::segment_filename(segno)))?;
            removed += 1;
        }
        let segments = list_segments(&self.root)?;
        self.oldest_segno = segments.first().copied().unwrap_or(self.segno);
        Ok(removed)
    }

    /// 把写指针复位到 `end_lsn`, 截掉撕裂尾部并删除其后的多余段。
    ///
    /// # 参数
    /// - `end_lsn`: 最后一条有效记录的末尾 LSN; 0 表示空日志
    pub fn resume(&mut self, end_lsn: u64) -> Result<()> {
        let mut end_lsn = if end_lsn == 0 {
            fmt::SEGMENT_HEADER_SIZE as u64
        } else {
            end_lsn
        };
        let segno = fmt::segment_of(end_lsn, self.segment_size);
        let mut offset = end_lsn % self.segment_size;
        if offset < fmt::SEGMENT_HEADER_SIZE as u64 {
            offset = fmt::SEGMENT_HEADER_SIZE as u64;
            end_lsn = fmt::segment_base(segno, self.segment_size) + offset;
        }
        for extra in list_segments(&self.root)? {
            if extra > segno {
                fs::remove_file(self.root.join(fmt::segment_filename(extra)))?;
            }
        }
        let path = self.root.join(fmt::segment_filename(segno));
        if !path.exists() {
            create_segment(
                &self.root,
                segno,
                self.page_size,
                self.segment_size,
                self.store_id,
                self.generation,
            )?;
        }
        self.file = OpenOptions::new().read(true).write(true).open(path)?;
        self.segno = segno;
        self.file.set_len(offset)?;
        self.file.seek(SeekFrom::Start(offset))?;
        self.offset = offset;
        self.next_lsn = end_lsn;
        self.durable_lsn = end_lsn;
        let segments = list_segments(&self.root)?;
        self.oldest_segno = segments.first().copied().unwrap_or(segno);
        Ok(())
    }

    fn pad_to_segment_end(&mut self) -> Result<()> {
        let remaining = self.segment_size - self.offset;
        if remaining == 0 {
            return Ok(());
        }
        let zeros = vec![0u8; fmt::IO_BATCH_BYTES];
        let mut left = remaining as usize;
        self.file.seek(SeekFrom::Start(self.offset))?;
        while left > 0 {
            let chunk = left.min(zeros.len());
            self.file.write_all(&zeros[..chunk])?;
            left -= chunk;
        }
        self.offset = self.segment_size;
        Ok(())
    }

    fn rotate(&mut self) -> Result<()> {
        // 切段前先把本段落盘: 跨段的提交只对当前段做 sync, 旧段不能等下一次。
        self.file.sync_all()?;
        let next_segno = self.segno + 1;
        create_segment(
            &self.root,
            next_segno,
            self.page_size,
            self.segment_size,
            self.store_id,
            self.generation,
        )?;
        self.file = OpenOptions::new()
            .read(true)
            .write(true)
            .open(self.root.join(fmt::segment_filename(next_segno)))?;
        self.segno = next_segno;
        self.offset = fmt::SEGMENT_HEADER_SIZE as u64;
        self.next_lsn = fmt::segment_base(next_segno, self.segment_size) + self.offset;
        Ok(())
    }
}

fn list_segments(root: &Path) -> Result<Vec<u64>> {
    let mut segments = Vec::new();
    if !root.exists() {
        return Ok(segments);
    }
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        if !entry.file_type()?.is_file() {
            continue;
        }
        let name = entry.file_name();
        let segno = name.to_str().and_then(fmt::parse_segment_filename);
        if let Some(segno) = segno {
            segments.push(segno);
        }
    }
    segments.sort_unstable();
    Ok(segments)
}

fn create_segment(
    root: &Path,
    segno: u64,
    page_size: u32,
    segment_size: u64,
    store_id: [u8; fmt::STORE_ID_SIZE],
    generation: u64,
) -> Result<()> {
    let header = fmt::encode_segment_header(&fmt::SegmentHeader {
        segno,
        generation,
        base_lsn: fmt::segment_base(segno, segment_size),
        segment_size,
        page_size,
        store_id,
    })?;
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(root.join(fmt::segment_filename(segno)))?;
    file.write_all(&header)?;
    file.sync_all()?;
    fsync_dir(root)?;
    Ok(())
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

    const STORE_ID: [u8; 16] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];

    fn workspace(name: &str) -> PathBuf {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("仓库根")
            .join("temp")
            .join("wal")
            .join(name);
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(&root).expect("建目录");
        root
    }

    fn open_log(root: &Path) -> WalLog {
        WalLog::open(root, 512, 1024 * 1024, STORE_ID, 1).expect("打开日志")
    }

    fn payload(page: u32) -> Vec<u8> {
        let mut payload = page.to_le_bytes().to_vec();
        payload.extend_from_slice(&[0u8; 4]);
        payload.extend(std::iter::repeat_n(0xABu8, 512));
        payload
    }

    #[test]
    fn append_sync_and_reopen() {
        let root = workspace("rust-log-basic");
        let mut log = open_log(&root);
        assert_eq!(log.segment_count(), 1);
        assert_eq!(log.next_lsn(), 64);

        let first = log.append(fmt::KIND_PAGE, 0, 0, &payload(1)).unwrap();
        let second = log
            .append(fmt::KIND_PAGE, first, first, &payload(2))
            .unwrap();
        assert!(second > first);
        assert_eq!(log.durable_lsn(), 64);
        log.sync().unwrap();
        assert_eq!(log.durable_lsn(), log.next_lsn());
        drop(log);

        let mut log = open_log(&root);
        assert_eq!(log.next_lsn(), second + fmt::record_size(512) as u64);
        log.sync().unwrap();
    }

    #[test]
    fn rotate_and_recycle() {
        let root = workspace("rust-log-rotate");
        let mut log = open_log(&root);
        let mut prev = 0;
        let mut count = 0u32;
        while log.segment_count() < 2 {
            prev = log
                .append(fmt::KIND_PAGE, prev, prev, &payload(count))
                .unwrap();
            count += 1;
        }
        assert_eq!(
            fs::metadata(root.join(fmt::segment_filename(0)))
                .unwrap()
                .len(),
            1024 * 1024
        );
        log.sync().unwrap();
        assert_eq!(log.recycle(1).unwrap(), 1);
        assert_eq!(log.oldest_lsn(), 1024 * 1024);
        assert!(matches!(log.recycle(9), Err(WalError::State(_))));
    }

    #[test]
    fn resume_truncates_torn_tail() {
        let root = workspace("rust-log-resume");
        let mut log = open_log(&root);
        let first = log.append(fmt::KIND_PAGE, 0, 0, &payload(1)).unwrap();
        let end = log.next_lsn();
        log.sync().unwrap();
        drop(log);

        let path = root.join(fmt::segment_filename(0));
        let mut handle = OpenOptions::new().append(true).open(&path).unwrap();
        handle.write_all(&[0xAAu8; 100]).unwrap();
        drop(handle);

        let mut log = open_log(&root);
        assert_eq!(log.next_lsn(), end + 100);
        log.resume(end).unwrap();
        assert_eq!(fs::metadata(&path).unwrap().len(), end);
        assert_eq!(
            log.append(fmt::KIND_PAGE, first, first, &payload(2))
                .unwrap(),
            end
        );
        log.flush();
        assert!(log.size_bytes() >= 64);
        assert!(log.segment_count() >= 1);
    }

    #[test]
    fn corrupt_segment_header_is_rejected() {
        let root = workspace("rust-log-corrupt");
        fs::write(root.join(fmt::segment_filename(0)), [0u8; 10]).unwrap();
        assert!(matches!(
            WalLog::open(&root, 512, 1024 * 1024, STORE_ID, 1),
            Err(WalError::Corrupt(_))
        ));
    }

    #[test]
    fn oversized_record_is_rejected() {
        let root = workspace("rust-log-oversized");
        let mut log = open_log(&root);
        let payload = vec![0u8; 1024 * 1024];
        assert!(matches!(
            log.append(fmt::KIND_PAGE, 0, 0, &payload),
            Err(WalError::Size(_))
        ));
    }

    #[test]
    fn resume_to_boundary_and_create_segment() {
        let root = workspace("rust-log-resume-boundary");
        let mut log = open_log(&root);
        log.append(fmt::KIND_PAGE, 0, 0, &payload(1)).unwrap();
        log.resume(1024 * 1024).unwrap();
        assert_eq!(log.next_lsn(), 1024 * 1024 + 64);
        assert!(root.join(fmt::segment_filename(1)).exists());
        assert_eq!(log.oldest_lsn(), 0);
    }

    #[test]
    fn exact_fill_and_resume_cleanup() {
        let root = workspace("rust-log-exact-fill");
        let mut log = open_log(&root);
        let filler = vec![0u8; 1024 * 1024 - 64 - 32];
        let filled = log.append(fmt::KIND_PAGE, 0, 0, &filler).unwrap();
        assert_eq!(log.next_lsn(), 1024 * 1024);
        log.append(fmt::KIND_PAGE, filled, filled, b"\x01").unwrap();
        assert_eq!(log.segment_count(), 2);

        fs::create_dir(root.join("nested")).unwrap();
        fs::write(root.join("notes.txt"), b"x").unwrap();
        assert_eq!(log.segment_count(), 2);
        assert!(list_segments(&root.join("missing")).unwrap().is_empty());

        log.resume(64).unwrap();
        assert_eq!(log.segment_count(), 1);
        assert!(!root.join(fmt::segment_filename(1)).exists());
    }
}
