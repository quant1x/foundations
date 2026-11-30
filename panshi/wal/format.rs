// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 段与页存储的磁盘格式。
//!
//! 与 Python 侧 `panshi/wal/format.py` 逐字段相同: 小端、记录按 8 字节对齐、CRC-32C。
//! 段头 64 字节、记录头 32 字节、页 0 头 64 字节, 布局见模块文档 `wal.md`。

use crate::wal::errors::{Result, WalError};

/// 格式版本; 任何不兼容改动都要递增。
pub const FORMAT_VERSION: u16 = 3;
/// 段头 magic(`"WAL1"`)。
pub const SEGMENT_MAGIC: u32 = 0x5741_4C31;
/// 页 0 头 magic(`"PSG1"`)。
pub const PAGE0_MAGIC: u32 = 0x5053_4731;

pub const SEGMENT_HEADER_SIZE: usize = 64;
pub const RECORD_HEADER_SIZE: usize = 32;
pub const PAGE0_HEADER_SIZE: usize = 64;
pub const CHECKPOINT_PAYLOAD_SIZE: usize = 12;
pub const ALIGNMENT: usize = 8;
pub const STORE_ID_SIZE: usize = 16;

pub const KIND_COMMIT: u8 = 1;
pub const KIND_PAGE: u8 = 2;
pub const KIND_CHECKPOINT: u8 = 3;
pub const KIND_PAGE_DELTA: u8 = 4;

pub const DEFAULT_PAGE_SIZE: u32 = 4096;
pub const MIN_PAGE_SIZE: u32 = 512;
pub const MAX_PAGE_SIZE: u32 = 65536;
pub const DEFAULT_SEGMENT_SIZE: u64 = 16 * 1024 * 1024;
pub const MIN_SEGMENT_SIZE: u64 = 1024 * 1024;
pub const MAX_SEGMENT_SIZE: u64 = 1024 * 1024 * 1024;
pub const DEFAULT_POOL_BYTES: usize = 64 * 1024 * 1024;
pub const DEFAULT_AUTO_CHECKPOINT_BYTES: u64 = 64 * 1024 * 1024;
pub const IO_BATCH_BYTES: usize = 1024 * 1024;

const SEGMENT_SUFFIX: &str = ".wal";

const fn make_crc32c_table() -> [u32; 256] {
    let mut table = [0u32; 256];
    let mut index = 0;
    while index < 256 {
        let mut crc = index as u32;
        let mut bit = 0;
        while bit < 8 {
            crc = if crc & 1 != 0 {
                (crc >> 1) ^ 0x82F6_3B78
            } else {
                crc >> 1
            };
            bit += 1;
        }
        table[index] = crc;
        index += 1;
    }
    table
}

static CRC32C_TABLE: [u32; 256] = make_crc32c_table();

/// CRC-32C(Castagnoli), 支持分段累加。
///
/// # 参数
/// - `data`: 待校验字节
/// - `seed`: 上一段的返回值; 首段传 0
#[must_use]
pub fn crc32c(data: &[u8], seed: u32) -> u32 {
    let mut crc = seed ^ 0xFFFF_FFFF;
    for byte in data {
        crc = CRC32C_TABLE[((crc ^ u32::from(*byte)) & 0xFF) as usize] ^ (crc >> 8);
    }
    crc ^ 0xFFFF_FFFF
}

/// 向上对齐到 `alignment` 的整数倍。
#[must_use]
pub fn align(value: usize, alignment: usize) -> usize {
    value.div_ceil(alignment) * alignment
}

/// LSN 落在哪个段。
#[must_use]
pub fn segment_of(lsn: u64, segment_size: u64) -> u64 {
    lsn / segment_size
}

/// 段的起始 LSN。
#[must_use]
pub fn segment_base(segno: u64, segment_size: u64) -> u64 {
    segno * segment_size
}

/// 段文件名: 16 位小写十六进制段号加 `.wal`。
#[must_use]
pub fn segment_filename(segno: u64) -> String {
    format!("{segno:016x}{SEGMENT_SUFFIX}")
}

/// 解析段文件名; 不是段文件返回 `None`。
#[must_use]
pub fn parse_segment_filename(name: &str) -> Option<u64> {
    let bytes = name.as_bytes();
    if bytes.len() != 20 || !name.ends_with(SEGMENT_SUFFIX) {
        return None;
    }
    let stem = &name[..16];
    if !stem
        .bytes()
        .all(|ch| ch.is_ascii_digit() || (b'a'..=b'f').contains(&ch))
    {
        return None;
    }
    u64::from_str_radix(stem, 16).ok()
}

/// 一条整页记录对齐后的字节数。
#[must_use]
pub fn record_size(page_size: usize) -> usize {
    align(RECORD_HEADER_SIZE + 8 + page_size, ALIGNMENT)
}

/// 单条记录允许的最大字节数。
#[must_use]
pub fn max_record_size(page_size: usize) -> usize {
    record_size(page_size)
}

/// 校验页大小: 512..65536 之间的 2 的幂。
pub fn validate_page_size(page_size: u32) -> Result<()> {
    if !page_size.is_power_of_two() || !(MIN_PAGE_SIZE..=MAX_PAGE_SIZE).contains(&page_size) {
        return Err(WalError::Size(format!(
            "page_size 必须是 {MIN_PAGE_SIZE}..{MAX_PAGE_SIZE} 之间的 2 的幂, 收到 {page_size}"
        )));
    }
    Ok(())
}

/// 校验段大小: 2 的幂、1 MiB..1 GiB、是页大小的整数倍且放得下 4 条整页记录。
pub fn validate_segment_size(segment_size: u64, page_size: u32) -> Result<()> {
    if !segment_size.is_power_of_two()
        || !(MIN_SEGMENT_SIZE..=MAX_SEGMENT_SIZE).contains(&segment_size)
    {
        return Err(WalError::Size(format!(
            "segment_size 必须是 {MIN_SEGMENT_SIZE}..{MAX_SEGMENT_SIZE} 之间的 2 的幂, \
             收到 {segment_size}"
        )));
    }
    if !segment_size.is_multiple_of(u64::from(page_size)) {
        return Err(WalError::Size(format!(
            "segment_size {segment_size} 不是 page_size {page_size} 的整数倍"
        )));
    }
    Ok(())
}

fn read_u16(data: &[u8], offset: usize) -> u16 {
    u16::from_le_bytes([data[offset], data[offset + 1]])
}

fn read_u32(data: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes([
        data[offset],
        data[offset + 1],
        data[offset + 2],
        data[offset + 3],
    ])
}

fn read_u64(data: &[u8], offset: usize) -> u64 {
    let mut buf = [0u8; 8];
    buf.copy_from_slice(&data[offset..offset + 8]);
    u64::from_le_bytes(buf)
}

/// WAL 段头字段。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SegmentHeader {
    pub segno: u64,
    pub generation: u64,
    pub base_lsn: u64,
    pub segment_size: u64,
    pub page_size: u32,
    pub store_id: [u8; STORE_ID_SIZE],
}

/// 编码段头。
///
/// # 参数
/// - `header`: 段头字段
///
/// # 错误
/// 页大小、段大小或 `store_id` 非法时返回 [`WalError::Size`]。
pub fn encode_segment_header(header: &SegmentHeader) -> Result<[u8; SEGMENT_HEADER_SIZE]> {
    validate_page_size(header.page_size)?;
    validate_segment_size(header.segment_size, header.page_size)?;
    let mut buf = [0u8; SEGMENT_HEADER_SIZE];
    buf[0..4].copy_from_slice(&SEGMENT_MAGIC.to_le_bytes());
    buf[4..6].copy_from_slice(&FORMAT_VERSION.to_le_bytes());
    buf[6..8].copy_from_slice(&(SEGMENT_HEADER_SIZE as u16).to_le_bytes());
    buf[8..16].copy_from_slice(&header.segno.to_le_bytes());
    buf[16..24].copy_from_slice(&header.generation.to_le_bytes());
    buf[24..32].copy_from_slice(&header.base_lsn.to_le_bytes());
    buf[32..36].copy_from_slice(&(header.segment_size as u32).to_le_bytes());
    buf[36..40].copy_from_slice(&header.page_size.to_le_bytes());
    buf[40..56].copy_from_slice(&header.store_id);
    let crc = crc32c(&buf[..56], 0);
    buf[56..60].copy_from_slice(&crc.to_le_bytes());
    Ok(buf)
}

/// 解码并校验段头。
///
/// # 错误
/// 长度不足、magic/版本/段长/页大小/CRC 不符时返回 [`WalError::Format`]。
pub fn decode_segment_header(data: &[u8]) -> Result<SegmentHeader> {
    if data.len() < SEGMENT_HEADER_SIZE {
        return Err(WalError::Format(format!("段头长度不足: {}", data.len())));
    }
    let magic = read_u32(data, 0);
    let version = read_u16(data, 4);
    let header_size = read_u16(data, 6);
    let segno = read_u64(data, 8);
    let generation = read_u64(data, 16);
    let base_lsn = read_u64(data, 24);
    let segment_size = u64::from(read_u32(data, 32));
    let page_size = read_u32(data, 36);
    if magic != SEGMENT_MAGIC {
        return Err(WalError::Format(format!("段头 magic 不符: 0x{magic:08X}")));
    }
    if version != FORMAT_VERSION {
        return Err(WalError::Format(format!(
            "段格式版本不支持: {version}, 当前 {FORMAT_VERSION}"
        )));
    }
    if usize::from(header_size) != SEGMENT_HEADER_SIZE {
        return Err(WalError::Format(format!("段头长度字段不符: {header_size}")));
    }
    if base_lsn != segment_base(segno, segment_size) {
        return Err(WalError::Format(format!(
            "段头 base_lsn {base_lsn} 与段号 {segno} / 段长 {segment_size} 不符"
        )));
    }
    let crc = read_u32(data, 56);
    if crc != crc32c(&data[..56], 0) {
        return Err(WalError::Format("段头 CRC 不符".to_string()));
    }
    validate_page_size(page_size)?;
    validate_segment_size(segment_size, page_size)?;
    let mut store_id = [0u8; STORE_ID_SIZE];
    store_id.copy_from_slice(&data[40..56]);
    Ok(SegmentHeader {
        segno,
        generation,
        base_lsn,
        segment_size,
        page_size,
        store_id,
    })
}

/// 记录头字段。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct RecordHeader {
    pub total_len: u32,
    pub crc: u32,
    pub prev_lsn: u64,
    pub batch_start_lsn: u64,
    pub kind: u8,
    pub payload_len: u32,
}

/// 编码一条记录并按 8 字节补齐。
///
/// # 参数
/// - `kind`: 记录类型
/// - `prev_lsn`: 上一条记录的起始 LSN
/// - `batch_start_lsn`: 所属批次首条记录的 LSN
/// - `payload`: 载荷
pub fn encode_record(kind: u8, prev_lsn: u64, batch_start_lsn: u64, payload: &[u8]) -> Vec<u8> {
    let total_len = RECORD_HEADER_SIZE + payload.len();
    let mut buf = vec![0u8; align(total_len, ALIGNMENT)];
    buf[0..4].copy_from_slice(&(total_len as u32).to_le_bytes());
    buf[8..16].copy_from_slice(&prev_lsn.to_le_bytes());
    buf[16..24].copy_from_slice(&batch_start_lsn.to_le_bytes());
    buf[24] = kind;
    buf[28..32].copy_from_slice(&(payload.len() as u32).to_le_bytes());
    buf[RECORD_HEADER_SIZE..total_len].copy_from_slice(payload);
    let crc = crc32c(&buf[..total_len], 0);
    buf[4..8].copy_from_slice(&crc.to_le_bytes());
    buf
}

/// 解码并校验一条记录。
///
/// # 错误
/// 长度越界或 CRC 不符时返回 [`WalError::Format`]。
pub fn decode_record(data: &[u8]) -> Result<(RecordHeader, Vec<u8>)> {
    if data.len() < RECORD_HEADER_SIZE {
        return Err(WalError::Format(format!("记录头长度不足: {}", data.len())));
    }
    let total_len = read_u32(data, 0);
    let crc = read_u32(data, 4);
    let prev_lsn = read_u64(data, 8);
    let batch_start_lsn = read_u64(data, 16);
    let kind = data[24];
    let payload_len = read_u32(data, 28);
    if total_len < RECORD_HEADER_SIZE as u32 || total_len as usize > data.len() {
        return Err(WalError::Format(format!(
            "记录长度越界: total_len={total_len}, 可用 {}",
            data.len()
        )));
    }
    if payload_len != total_len - RECORD_HEADER_SIZE as u32 {
        return Err(WalError::Format(format!(
            "载荷长度不符: payload_len={payload_len}, total_len={total_len}"
        )));
    }
    let mut body = data[..total_len as usize].to_vec();
    body[4..8].copy_from_slice(&0u32.to_le_bytes());
    if crc != crc32c(&body, 0) {
        return Err(WalError::Format("记录 CRC 不符".to_string()));
    }
    let payload = data[RECORD_HEADER_SIZE..total_len as usize].to_vec();
    Ok((
        RecordHeader {
            total_len,
            crc,
            prev_lsn,
            batch_start_lsn,
            kind,
            payload_len,
        },
        payload,
    ))
}

/// 数据文件第 0 页的元数据字段。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Page0Header {
    pub page_size: u32,
    pub page_count: u32,
    pub free_head: u32,
    pub free_pages: u32,
    pub generation: u64,
    pub segment_size: u64,
    pub store_id: [u8; STORE_ID_SIZE],
}

/// 编码页 0 头。
/// 编码增量页载荷: 页号 + 起始偏移 + 长度 + 字节区间。
pub fn encode_delta_payload(pgno: u32, offset: u32, chunk: &[u8]) -> Result<Vec<u8>> {
    if chunk.is_empty() || offset as usize + chunk.len() > MAX_PAGE_SIZE as usize {
        return Err(WalError::Size(format!(
            "增量区间非法: offset={offset}, len={}",
            chunk.len()
        )));
    }
    let mut payload = Vec::with_capacity(12 + chunk.len());
    payload.extend_from_slice(&pgno.to_le_bytes());
    payload.extend_from_slice(&offset.to_le_bytes());
    payload.extend_from_slice(&(chunk.len() as u32).to_le_bytes());
    payload.extend_from_slice(chunk);
    Ok(payload)
}

/// 解码并校验增量页载荷。
pub fn decode_delta(payload: &[u8], page_size: u32) -> Result<(u32, u32, Vec<u8>)> {
    if payload.len() < 12 {
        return Err(WalError::Format(format!(
            "增量载荷长度不足: {}",
            payload.len()
        )));
    }
    let pgno = read_u32(payload, 0);
    let offset = read_u32(payload, 4);
    let length = read_u32(payload, 8);
    if length == 0 || payload.len() != 12 + length as usize {
        return Err(WalError::Format(format!(
            "增量长度不符: length={length}, payload={}",
            payload.len()
        )));
    }
    if offset + length > page_size {
        return Err(WalError::Format(format!(
            "增量区间越界: offset={offset}, length={length}"
        )));
    }
    if 12 + length as usize >= 8 + page_size as usize {
        return Err(WalError::Format("增量载荷不小于整页载荷".to_string()));
    }
    Ok((pgno, offset, payload[12..].to_vec()))
}

/// 编码 checkpoint 载荷: `redo_lsn` 后跟 `page_count`。
pub fn encode_checkpoint_payload(redo_lsn: u64, page_count: u32) -> [u8; CHECKPOINT_PAYLOAD_SIZE] {
    let mut buf = [0u8; CHECKPOINT_PAYLOAD_SIZE];
    buf[0..8].copy_from_slice(&redo_lsn.to_le_bytes());
    buf[8..12].copy_from_slice(&page_count.to_le_bytes());
    buf
}

/// 解码 checkpoint 载荷。
///
/// # 错误
/// 载荷长度不等于 12 字节。
pub fn decode_checkpoint_payload(payload: &[u8]) -> Result<(u64, u32)> {
    if payload.len() != CHECKPOINT_PAYLOAD_SIZE {
        return Err(WalError::Format(format!(
            "checkpoint 载荷长度 {} 不等于 {CHECKPOINT_PAYLOAD_SIZE}",
            payload.len()
        )));
    }
    let redo_lsn = u64::from_le_bytes(payload[0..8].try_into().expect("长度已校验"));
    let page_count = u32::from_le_bytes(payload[8..12].try_into().expect("长度已校验"));
    Ok((redo_lsn, page_count))
}

pub fn encode_page0(header: &Page0Header) -> Result<[u8; PAGE0_HEADER_SIZE]> {
    validate_page_size(header.page_size)?;
    validate_segment_size(header.segment_size, header.page_size)?;
    let mut buf = [0u8; PAGE0_HEADER_SIZE];
    buf[0..4].copy_from_slice(&PAGE0_MAGIC.to_le_bytes());
    buf[4..6].copy_from_slice(&FORMAT_VERSION.to_le_bytes());
    buf[8..12].copy_from_slice(&header.page_size.to_le_bytes());
    buf[12..16].copy_from_slice(&header.page_count.to_le_bytes());
    buf[16..20].copy_from_slice(&header.free_head.to_le_bytes());
    buf[20..24].copy_from_slice(&header.free_pages.to_le_bytes());
    buf[24..32].copy_from_slice(&header.generation.to_le_bytes());
    buf[32..40].copy_from_slice(&header.segment_size.to_le_bytes());
    buf[40..56].copy_from_slice(&header.store_id);
    let crc = crc32c(&buf[..56], 0);
    buf[56..60].copy_from_slice(&crc.to_le_bytes());
    Ok(buf)
}

/// 解码并校验数据文件第 0 页。
///
/// # 错误
/// magic/版本/CRC 不符时返回 [`WalError::Format`]。
pub fn decode_page0(page: &[u8]) -> Result<Page0Header> {
    if page.len() < PAGE0_HEADER_SIZE {
        return Err(WalError::Format(format!("页 0 长度不足: {}", page.len())));
    }
    let magic = read_u32(page, 0);
    let version = read_u16(page, 4);
    if magic != PAGE0_MAGIC {
        return Err(WalError::Format(format!("页 0 magic 不符: 0x{magic:08X}")));
    }
    if version != FORMAT_VERSION {
        return Err(WalError::Format(format!(
            "库格式版本不支持: {version}, 当前 {FORMAT_VERSION}"
        )));
    }
    let crc = read_u32(page, 56);
    if crc != crc32c(&page[..56], 0) {
        return Err(WalError::Format("页 0 CRC 不符".to_string()));
    }
    let page_size = read_u32(page, 8);
    let segment_size = read_u64(page, 32);
    validate_page_size(page_size)?;
    validate_segment_size(segment_size, page_size)?;
    let mut store_id = [0u8; STORE_ID_SIZE];
    store_id.copy_from_slice(&page[40..56]);
    Ok(Page0Header {
        page_size,
        page_count: read_u32(page, 12),
        free_head: read_u32(page, 16),
        free_pages: read_u32(page, 20),
        generation: read_u64(page, 24),
        segment_size,
        store_id,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const STORE_ID: [u8; 16] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];

    #[test]
    fn crc_vectors() {
        assert_eq!(crc32c(b"", 0), 0);
        assert_eq!(crc32c(b"123456789", 0), 0xE306_9283);
        assert_eq!(
            crc32c(b"56789", crc32c(b"1234", 0)),
            crc32c(b"123456789", 0)
        );
    }

    #[test]
    fn checkpoint_payload_roundtrip() {
        let payload = encode_checkpoint_payload(1234, 7);
        assert_eq!(decode_checkpoint_payload(&payload).unwrap(), (1234, 7));
        assert!(matches!(
            decode_checkpoint_payload(&payload[..4]),
            Err(WalError::Format(_))
        ));
    }

    #[test]
    fn alignment_and_names() {
        assert_eq!(align(1, 8), 8);
        assert_eq!(align(9, 8), 16);
        assert_eq!(segment_filename(1), "0000000000000001.wal");
        assert_eq!(parse_segment_filename("0000000000000001.wal"), Some(1));
        assert_eq!(parse_segment_filename("store.data"), None);
        assert_eq!(parse_segment_filename("000000000000000A.wal"), None);
    }

    #[test]
    fn runtime_table_and_sizes() {
        assert_eq!(make_crc32c_table().len(), 256);
        assert_eq!(max_record_size(4096), record_size(4096));
        assert!(matches!(validate_page_size(1000), Err(WalError::Size(_))));
        assert!(matches!(
            validate_segment_size(3 << 20, 4096),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            validate_segment_size(512 * 1024, 4096),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            validate_segment_size(1024 * 1024, 3000),
            Err(WalError::Size(_))
        ));
    }

    fn reseal_segment(buf: &mut [u8; SEGMENT_HEADER_SIZE]) {
        let crc = crc32c(&buf[..56], 0);
        buf[56..60].copy_from_slice(&crc.to_le_bytes());
    }

    fn reseal_record(buf: &mut [u8], total: usize) {
        buf[4..8].fill(0);
        let crc = crc32c(&buf[..total], 0);
        buf[4..8].copy_from_slice(&crc.to_le_bytes());
    }

    #[test]
    fn decode_error_branches() {
        assert!(matches!(
            decode_segment_header(&[0u8; 10]),
            Err(WalError::Format(_))
        ));

        let header = SegmentHeader {
            segno: 0,
            generation: 1,
            base_lsn: 0,
            segment_size: 1024 * 1024,
            page_size: 4096,
            store_id: STORE_ID,
        };
        let valid = encode_segment_header(&header).unwrap();

        let mut bad = valid;
        bad[0] ^= 0xFF;
        assert!(matches!(
            decode_segment_header(&bad),
            Err(WalError::Format(_))
        ));

        let mut bad = valid;
        bad[4..6].copy_from_slice(&(FORMAT_VERSION + 1).to_le_bytes());
        assert!(matches!(
            decode_segment_header(&bad),
            Err(WalError::Format(_))
        ));

        let mut bad = valid;
        bad[6..8].copy_from_slice(&33u16.to_le_bytes());
        assert!(matches!(
            decode_segment_header(&bad),
            Err(WalError::Format(_))
        ));

        let mut bad = valid;
        bad[24..32].copy_from_slice(&1u64.to_le_bytes());
        reseal_segment(&mut bad);
        assert!(matches!(
            decode_segment_header(&bad),
            Err(WalError::Format(_))
        ));

        assert!(matches!(
            decode_record(&[0u8; 16]),
            Err(WalError::Format(_))
        ));
        let record = encode_record(KIND_PAGE, 0, 0, b"\x01\x02\x03");
        assert!(matches!(
            decode_record(&record[..RECORD_HEADER_SIZE]),
            Err(WalError::Format(_))
        ));
        let mut bad = record;
        bad[28..32].copy_from_slice(&0u32.to_le_bytes());
        reseal_record(&mut bad, RECORD_HEADER_SIZE + 3);
        assert!(matches!(decode_record(&bad), Err(WalError::Format(_))));

        assert!(matches!(decode_page0(&[0u8; 10]), Err(WalError::Format(_))));
        let page = Page0Header {
            page_size: 4096,
            page_count: 1,
            free_head: 0,
            free_pages: 0,
            generation: 1,
            segment_size: 16 * 1024 * 1024,
            store_id: STORE_ID,
        };
        let valid = encode_page0(&page).unwrap();
        let mut bad = valid;
        bad[0] ^= 0xFF;
        reseal_segment(&mut bad);
        assert!(matches!(decode_page0(&bad), Err(WalError::Format(_))));

        let mut bad = valid;
        bad[4..6].copy_from_slice(&(FORMAT_VERSION + 1).to_le_bytes());
        reseal_segment(&mut bad);
        assert!(matches!(decode_page0(&bad), Err(WalError::Format(_))));
    }

    #[test]
    fn segment_header_roundtrip() {
        let header = SegmentHeader {
            segno: 3,
            generation: 1,
            base_lsn: 3 * 1024 * 1024,
            segment_size: 1024 * 1024,
            page_size: 4096,
            store_id: STORE_ID,
        };
        let blob = encode_segment_header(&header).unwrap();
        assert_eq!(decode_segment_header(&blob).unwrap(), header);
        let mut corrupt = blob;
        corrupt[20] ^= 0xFF;
        assert!(matches!(
            decode_segment_header(&corrupt),
            Err(WalError::Format(_))
        ));
    }

    #[test]
    fn record_roundtrip() {
        let record = encode_record(KIND_PAGE, 4096, 4096, b"\x01\x02\x03");
        assert_eq!(record.len() % 8, 0);
        let (header, payload) = decode_record(&record).unwrap();
        assert_eq!(payload, b"\x01\x02\x03");
        assert_eq!(header.kind, KIND_PAGE);
        assert_eq!(header.prev_lsn, 4096);
        let mut corrupt = record;
        corrupt[RECORD_HEADER_SIZE] ^= 0xFF;
        assert!(matches!(decode_record(&corrupt), Err(WalError::Format(_))));
    }

    #[test]
    fn delta_payload_roundtrip_and_errors() {
        let payload = encode_delta_payload(3, 10, b"abcd").unwrap();
        let (pgno, offset, chunk) = decode_delta(&payload, 512).unwrap();
        assert_eq!(pgno, 3);
        assert_eq!(offset, 10);
        assert_eq!(chunk, b"abcd");
        assert!(matches!(
            decode_delta(b"short", 512),
            Err(WalError::Format(_))
        ));
        let mut bad = payload.clone();
        bad[8..12].copy_from_slice(&3u32.to_le_bytes());
        assert!(matches!(decode_delta(&bad, 512), Err(WalError::Format(_))));
        let mut bad = payload.clone();
        bad[4..8].copy_from_slice(&510u32.to_le_bytes());
        assert!(matches!(decode_delta(&bad, 512), Err(WalError::Format(_))));
        let big = encode_delta_payload(1, 0, &vec![0u8; 510]).unwrap();
        assert!(matches!(decode_delta(&big, 512), Err(WalError::Format(_))));
        assert!(matches!(
            encode_delta_payload(1, 0, b""),
            Err(WalError::Size(_))
        ));
        assert!(matches!(
            encode_delta_payload(1, MAX_PAGE_SIZE, b"x"),
            Err(WalError::Size(_))
        ));
    }

    #[test]
    fn page0_roundtrip() {
        let header = Page0Header {
            page_size: 4096,
            page_count: 7,
            free_head: 3,
            free_pages: 2,
            generation: 1,
            segment_size: 16 * 1024 * 1024,
            store_id: STORE_ID,
        };
        let blob = encode_page0(&header).unwrap();
        assert_eq!(decode_page0(&blob).unwrap(), header);
        let mut corrupt = blob;
        corrupt[12] ^= 1;
        assert!(matches!(decode_page0(&corrupt), Err(WalError::Format(_))));
    }
}
