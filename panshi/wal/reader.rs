// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 只读扫描 WAL 段: 校验段头与记录、聚合成已提交批次、定位撕裂尾部。
//!
//! 与 Python 侧 `panshi/wal/reader.py` 同义。

use std::fs::{self, File};
use std::io::{Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};

use crate::wal::errors::{Result, WalError};
use crate::wal::format as fmt;

/// 一条通过校验的 WAL 记录。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WalRecord {
    pub lsn: u64,
    pub kind: u8,
    pub payload: Vec<u8>,
    pub prev_lsn: u64,
    pub batch_start_lsn: u64,
    pub end_lsn: u64,
}

/// 一个已提交批次。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WalBatch {
    pub start_lsn: u64,
    pub commit_lsn: u64,
    pub page_count: u32,
    pub records: Vec<WalRecord>,
    pub end_lsn: u64,
}

/// 一次完整扫描的结果。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WalScan {
    pub batches: Vec<WalBatch>,
    pub checkpoints: Vec<WalRecord>,
    pub records: Vec<WalRecord>,
    pub end_lsn: u64,
    pub torn_at: Option<u64>,
    pub reason: String,
    pub oldest_lsn: u64,
}

impl WalScan {
    /// 最后一条 checkpoint 记录。
    #[must_use]
    pub fn last_checkpoint(&self) -> Option<&WalRecord> {
        self.checkpoints.last()
    }

    /// 最后一条有效记录的起始 LSN; 空日志为 0。
    #[must_use]
    pub fn last_record_lsn(&self) -> u64 {
        self.records.last().map_or(0, |record| record.lsn)
    }
}

/// 扫描一个 WAL 目录下的所有段。
pub struct WalReader {
    root: PathBuf,
    page_size: u32,
    segment_size: u64,
    store_id: [u8; fmt::STORE_ID_SIZE],
}

impl WalReader {
    /// 创建扫描器。
    ///
    /// # 错误
    /// 页大小、段大小或 `store_id` 非法时返回 [`WalError::Size`]。
    pub fn new(
        root: &Path,
        page_size: u32,
        segment_size: u64,
        store_id: [u8; fmt::STORE_ID_SIZE],
    ) -> Result<Self> {
        fmt::validate_page_size(page_size)?;
        fmt::validate_segment_size(segment_size, page_size)?;
        Ok(Self {
            root: root.to_path_buf(),
            page_size,
            segment_size,
            store_id,
        })
    }

    /// 从最旧段开始扫描。
    ///
    /// # 参数
    /// - `from_lsn`: 只保留起始 LSN 不小于该值的批次与记录; 0 表示全部
    ///
    /// # 错误
    /// `from_lsn` 早于最旧段、段身份与配置不符、段号不连续或提交记录缺数据记录。
    pub fn scan(&self, from_lsn: u64) -> Result<WalScan> {
        let segments = list_segments(&self.root)?;
        if segments.is_empty() {
            return Ok(WalScan {
                batches: Vec::new(),
                checkpoints: Vec::new(),
                records: Vec::new(),
                end_lsn: 0,
                torn_at: None,
                reason: String::new(),
                oldest_lsn: 0,
            });
        }
        let oldest_lsn = fmt::segment_base(segments[0], self.segment_size);
        if from_lsn != 0 && from_lsn < oldest_lsn {
            return Err(WalError::Purged(format!(
                "LSN {from_lsn} 早于最旧段起点 {oldest_lsn}"
            )));
        }
        for pair in segments.windows(2) {
            if pair[1] != pair[0] + 1 {
                return Err(WalError::Corrupt(format!(
                    "WAL 段号不连续: {} 之后是 {}",
                    pair[0], pair[1]
                )));
            }
        }

        let mut records: Vec<WalRecord> = Vec::new();
        let mut expected_prev: Option<u64> = None;
        let mut last_end = oldest_lsn + fmt::SEGMENT_HEADER_SIZE as u64;
        let mut torn_at: Option<u64> = None;
        let mut reason = String::new();

        for (index, segno) in segments.iter().copied().enumerate() {
            let seg_base = fmt::segment_base(segno, self.segment_size);
            let path = self.root.join(fmt::segment_filename(segno));
            let size = fs::metadata(&path)?.len();
            if size < fmt::SEGMENT_HEADER_SIZE as u64 {
                torn_at = Some(seg_base);
                reason = "段头不完整".to_string();
                break;
            }
            let mut file = File::open(&path)?;
            let mut head = vec![0u8; fmt::SEGMENT_HEADER_SIZE];
            file.read_exact(&mut head)?;
            self.check_identity(&head, segno)?;
            let count_before = records.len();
            let mut offset = fmt::SEGMENT_HEADER_SIZE as u64;
            while offset + fmt::RECORD_HEADER_SIZE as u64 <= size {
                file.seek(SeekFrom::Start(offset))?;
                let mut raw = [0u8; fmt::RECORD_HEADER_SIZE];
                file.read_exact(&mut raw)?;
                let total_len = u32::from_le_bytes([raw[0], raw[1], raw[2], raw[3]]) as u64;
                if total_len == 0 {
                    break;
                }
                let limit = (fmt::RECORD_HEADER_SIZE + 8) as u64 + u64::from(self.page_size);
                if total_len < fmt::RECORD_HEADER_SIZE as u64 || total_len > limit {
                    torn_at = Some(seg_base + offset);
                    reason = format!("记录长度越界: {total_len}");
                    break;
                }
                if offset + total_len > self.segment_size {
                    torn_at = Some(seg_base + offset);
                    reason = "记录跨段".to_string();
                    break;
                }
                if offset + total_len > size {
                    torn_at = Some(seg_base + offset);
                    reason = "记录未写完整".to_string();
                    break;
                }
                let mut body = vec![0u8; (total_len - fmt::RECORD_HEADER_SIZE as u64) as usize];
                file.read_exact(&mut body)?;
                let mut full = raw.to_vec();
                full.extend_from_slice(&body);
                let (header, payload) = match fmt::decode_record(&full) {
                    Ok(value) => value,
                    Err(error) => {
                        torn_at = Some(seg_base + offset);
                        reason = error.to_string();
                        break;
                    }
                };
                if !self.kind_ok(&header) {
                    torn_at = Some(seg_base + offset);
                    reason = format!("记录类型 {} 与载荷长度不符", header.kind);
                    break;
                }
                let lsn = seg_base + offset;
                if header.batch_start_lsn > lsn {
                    torn_at = Some(lsn);
                    reason = "批次起点晚于记录".to_string();
                    break;
                }
                if header.kind == fmt::KIND_CHECKPOINT && header.batch_start_lsn != 0 {
                    torn_at = Some(lsn);
                    reason = "checkpoint 不是独立记录".to_string();
                    break;
                }
                if let Some(expected) = expected_prev
                    && header.prev_lsn != expected
                {
                    torn_at = Some(lsn);
                    reason = format!("记录链断裂: prev_lsn={}, 期望 {expected}", header.prev_lsn);
                    break;
                }
                let end_lsn = lsn + fmt::align(header.total_len as usize, fmt::ALIGNMENT) as u64;
                records.push(WalRecord {
                    lsn,
                    kind: header.kind,
                    payload,
                    prev_lsn: header.prev_lsn,
                    batch_start_lsn: header.batch_start_lsn,
                    end_lsn,
                });
                expected_prev = Some(lsn);
                last_end = end_lsn;
                offset = end_lsn - seg_base;
            }
            if torn_at.is_some() {
                break;
            }
            if records.len() == count_before && index != segments.len() - 1 {
                torn_at = Some(seg_base);
                reason = "空段之后还有段".to_string();
                break;
            }
        }
        if torn_at.is_none()
            && let Some(last) = records.last()
        {
            last_end = last.end_lsn;
        }

        let (mut batches, mut checkpoints) = aggregate(&records)?;
        if from_lsn != 0 {
            batches.retain(|batch| batch.start_lsn >= from_lsn);
            checkpoints.retain(|item| item.lsn >= from_lsn);
            records.retain(|item| item.lsn >= from_lsn);
        }
        Ok(WalScan {
            batches,
            checkpoints,
            records,
            end_lsn: last_end,
            torn_at,
            reason,
            oldest_lsn,
        })
    }

    fn check_identity(&self, head: &[u8], segno: u64) -> Result<()> {
        let magic = u32::from_le_bytes([head[0], head[1], head[2], head[3]]);
        let version = u16::from_le_bytes([head[4], head[5]]);
        if magic != fmt::SEGMENT_MAGIC {
            return Err(WalError::Format(format!(
                "段 {segno} 的 magic 不符: 0x{magic:08X}"
            )));
        }
        if version != fmt::FORMAT_VERSION {
            return Err(WalError::Format(format!(
                "段 {segno} 的格式版本 {version} 不支持, 当前 {}",
                fmt::FORMAT_VERSION
            )));
        }
        let mut segno_bytes = [0u8; 8];
        segno_bytes.copy_from_slice(&head[8..16]);
        let header_segno = u64::from_le_bytes(segno_bytes);
        if header_segno != segno {
            return Err(WalError::Corrupt(format!(
                "段文件名 {segno} 与段头段号 {header_segno} 不符"
            )));
        }
        let mut seg_size_bytes = [0u8; 4];
        seg_size_bytes.copy_from_slice(&head[32..36]);
        let segment_size = u64::from(u32::from_le_bytes(seg_size_bytes));
        let mut page_size_bytes = [0u8; 4];
        page_size_bytes.copy_from_slice(&head[36..40]);
        let page_size = u32::from_le_bytes(page_size_bytes);
        if page_size != self.page_size {
            return Err(WalError::Format(format!(
                "page_size 不一致: 段 {segno} 是 {page_size}, 当前配置 {}",
                self.page_size
            )));
        }
        if segment_size != self.segment_size {
            return Err(WalError::Format(format!(
                "segment_size 不一致: 段 {segno} 是 {segment_size}, 当前配置 {}",
                self.segment_size
            )));
        }
        if head[40..56] != self.store_id[..] {
            return Err(WalError::Format(format!(
                "store_id 不一致: 段 {segno} 不属于当前库"
            )));
        }
        fmt::decode_segment_header(head)?;
        Ok(())
    }

    fn kind_ok(&self, header: &fmt::RecordHeader) -> bool {
        match header.kind {
            fmt::KIND_PAGE => header.payload_len as usize == 8 + self.page_size as usize,
            fmt::KIND_COMMIT => header.payload_len == 4,
            fmt::KIND_CHECKPOINT => header.payload_len == 4,
            _ => false,
        }
    }
}

fn aggregate(records: &[WalRecord]) -> Result<(Vec<WalBatch>, Vec<WalRecord>)> {
    let mut batches = Vec::new();
    let mut checkpoints = Vec::new();
    let mut pending_start: Option<u64> = None;
    let mut pending: Vec<WalRecord> = Vec::new();
    for record in records {
        match record.kind {
            fmt::KIND_CHECKPOINT => {
                pending_start = None;
                pending.clear();
                checkpoints.push(record.clone());
            }
            fmt::KIND_PAGE => {
                if pending_start != Some(record.batch_start_lsn) {
                    pending_start = Some(record.batch_start_lsn);
                    pending.clear();
                }
                pending.push(record.clone());
            }
            _ => {
                if pending_start != Some(record.batch_start_lsn) {
                    return Err(WalError::Corrupt(format!(
                        "提交记录 LSN {} 找不到对应的数据记录(批次起点 {})",
                        record.lsn, record.batch_start_lsn
                    )));
                }
                let page_count = u32::from_le_bytes([
                    record.payload[0],
                    record.payload[1],
                    record.payload[2],
                    record.payload[3],
                ]);
                batches.push(WalBatch {
                    start_lsn: pending_start.expect("已判相等"),
                    commit_lsn: record.lsn,
                    page_count,
                    records: std::mem::take(&mut pending),
                    end_lsn: record.end_lsn,
                });
                pending_start = None;
            }
        }
    }
    Ok((batches, checkpoints))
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
        if let Some(name) = entry.file_name().to_str()
            && let Some(segno) = fmt::parse_segment_filename(name)
        {
            segments.push(segno);
        }
    }
    segments.sort_unstable();
    Ok(segments)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wal::log::WalLog;
    use std::fs::OpenOptions;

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

    fn reader(root: &Path) -> WalReader {
        WalReader::new(root, 512, 1024 * 1024, STORE_ID).expect("扫描器")
    }

    fn payload(pgno: u32, fill: u8) -> Vec<u8> {
        let mut payload = pgno.to_le_bytes().to_vec();
        payload.extend_from_slice(&[0u8; 4]);
        payload.extend(std::iter::repeat_n(fill, 512));
        payload
    }

    fn write_batch(log: &mut WalLog, pages: &[(u32, u8)], page_count: u32) -> (u64, u64) {
        let start = log.next_lsn();
        let mut prev = 0;
        for (pgno, fill) in pages {
            prev = log
                .append(fmt::KIND_PAGE, prev, start, &payload(*pgno, *fill))
                .unwrap();
        }
        let commit = log
            .append(fmt::KIND_COMMIT, prev, start, &page_count.to_le_bytes())
            .unwrap();
        (start, commit)
    }

    #[test]
    fn empty_and_batch() {
        let root = workspace("rust-reader-empty");
        let scan = reader(&root).scan(0).unwrap();
        assert_eq!(scan.end_lsn, 0);
        assert!(scan.batches.is_empty());

        let mut log = WalLog::open(&root, 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let (start, commit) = write_batch(&mut log, &[(1, 0x11), (2, 0x22)], 3);
        log.sync().unwrap();
        let scan = reader(&root).scan(0).unwrap();
        assert_eq!(scan.batches.len(), 1);
        let batch = &scan.batches[0];
        assert_eq!(batch.start_lsn, start);
        assert_eq!(batch.commit_lsn, commit);
        assert_eq!(batch.page_count, 3);
        assert_eq!(scan.records.len(), 3);
        assert_eq!(scan.end_lsn, batch.end_lsn);
    }

    #[test]
    fn uncommitted_tail_is_invisible() {
        let root = workspace("rust-reader-uncommitted");
        let mut log = WalLog::open(&root, 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let lsn = log.next_lsn();
        log.append(fmt::KIND_PAGE, 0, lsn, &payload(1, 0x33))
            .unwrap();
        log.sync().unwrap();
        let scan = reader(&root).scan(0).unwrap();
        assert!(scan.batches.is_empty());
        assert_eq!(scan.records.len(), 1);
    }

    #[test]
    fn torn_tail_stops_scan() {
        let root = workspace("rust-reader-torn");
        let mut log = WalLog::open(&root, 512, 1024 * 1024, STORE_ID, 1).unwrap();
        let (_start, commit) = write_batch(&mut log, &[(1, 0x11)], 2);
        log.sync().unwrap();
        drop(log);

        let path = root.join(fmt::segment_filename(0));
        let size = fs::metadata(&path).unwrap().len();
        OpenOptions::new()
            .write(true)
            .open(&path)
            .unwrap()
            .set_len(size - 5)
            .unwrap();
        let scan = reader(&root).scan(0).unwrap();
        assert_eq!(scan.torn_at, Some(commit));
        assert!(scan.batches.is_empty());
    }

    #[test]
    fn identity_mismatch_and_gap() {
        let root = workspace("rust-reader-identity");
        let mut log = WalLog::open(&root, 512, 1024 * 1024, STORE_ID, 1).unwrap();
        write_batch(&mut log, &[(1, 0x11)], 2);
        log.sync().unwrap();
        drop(log);
        assert!(matches!(
            WalReader::new(&root, 1024, 1024 * 1024, STORE_ID)
                .unwrap()
                .scan(0),
            Err(WalError::Format(_))
        ));

        let gap = workspace("rust-reader-gap");
        for segno in 0..3 {
            let header = fmt::encode_segment_header(&fmt::SegmentHeader {
                segno,
                generation: 1,
                base_lsn: fmt::segment_base(segno, 1024 * 1024),
                segment_size: 1024 * 1024,
                page_size: 512,
                store_id: STORE_ID,
            })
            .unwrap();
            fs::write(gap.join(fmt::segment_filename(segno)), header).unwrap();
        }
        fs::remove_file(gap.join(fmt::segment_filename(1))).unwrap();
        assert!(matches!(reader(&gap).scan(0), Err(WalError::Corrupt(_))));
    }
}
