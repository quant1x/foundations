// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 时区契约: 全量 tzdb 的访问与墙钟换算。
//!
//! 语义与 Python `panshi/data/zone.py` 一致:
//!
//! - **数据**: 时区规则一律从 `panshi::data::tzdb` 管的 TZif 树读, 不读系统
//!   `/usr/share/zoneinfo`, 也不用内置副本 —— 否则同一台机器上的 Python 与 Rust
//!   会拿到不同的规则;
//! - **全量入口**: 任何 tzdb 里的名字都能 [`load`], 能 [`contains`] 判断, 能 [`zones`]
//!   枚举。**哪个地区用哪个时区是业务口径**, 不在本模块 —— 见 `panshi::data::region`;
//! - **歧义**: [`classify_local`] 只回答类型, [`to_timestamp`] 取跳前偏移(与 Python
//!   的 PEP 495 `fold=0` 一致); 是否跳过缺口由调用方决定。
//!
//! 与 Python 的差异(语言环境导致, 见 `zone.md`): 本模块不做事先缓存, 每次 `load`
//! 读一次 TZif; 时区名规范化与 Python 相同(折叠空段与 `.`, 拒绝 `..`、绝对路径)。

use std::error::Error;
use std::fmt;
use std::fs;
use std::io::Read;
use std::path::Path;

use jiff::Timestamp;
use jiff::civil::DateTime;
use jiff::tz::{AmbiguousOffset, Offset, TimeZone};

use super::tzdb;

/// 把 POSIX TZ 字符串解析成 [`TimeZone`], 不读盘、不碰 tzdb。
///
/// 结果没有转移表, 全部时刻按规则推算; 只有标准时间时不带夏令时。
pub fn load_posix(spec: &str) -> Result<TimeZone, ZoneError> {
    TimeZone::posix(spec).map_err(|_| ZoneError::InvalidPosix(spec.to_string()))
}

/// 区间 `[start, end)` 内该时区规则发生变化的时刻, 升序。
///
/// 规则变化指偏移、缩写或 DST 标志有任一项不同。转移表覆盖不到的时刻由 TZif 尾部的
/// POSIX 规则推算; 固定偏移与没有转移的时区返回空列表。
pub fn transitions(name: &str, start: i64, end: i64) -> Result<Vec<i64>, ZoneError> {
    if end <= start {
        return Ok(Vec::new());
    }
    let zone = load(name)?;
    let begin =
        Timestamp::from_second(start - 1).map_err(|error| ZoneError::Time(error.to_string()))?;
    let mut times = Vec::new();
    let mut previous = None;
    for transition in zone.following(begin) {
        let at = transition.timestamp().as_second();
        // 没有尾部规则的 TZif 上, jiff 会一直重复最后一条转移; 出现回退或重复即结束
        if previous.is_some_and(|value| at <= value) {
            break;
        }
        previous = Some(at);
        if at >= end {
            break;
        }
        if at < start {
            continue;
        }
        let moment =
            Timestamp::from_second(at - 1).map_err(|error| ZoneError::Time(error.to_string()))?;
        let before = zone.to_offset_info(moment);
        let after = zone.to_offset_info(transition.timestamp());
        if before.offset() != after.offset()
            || before.abbreviation() != after.abbreviation()
            || before.dst() != after.dst()
        {
            times.push(at);
        }
    }
    Ok(times)
}

/// 墙钟时刻在该时区的类型。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LocalKind {
    /// 唯一对应。
    Ok,
    /// 夏令时前跳跳过的钟点, 现实中不存在。
    Gap,
    /// 回拨后重复出现的钟点, 有两个对应时刻。
    Fold,
}

/// 某时刻在该时区的偏移、缩写与 DST 标志。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OffsetInfo {
    /// UTC 偏移, 单位秒。
    pub offset: i32,
    /// 时区缩写, 如 `CST` / `EDT`。
    pub abbreviation: String,
    /// 该时刻是否处于夏令时。
    pub isdst: bool,
}

/// 时区解析或换算失败的原因。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ZoneError {
    /// 名字为空、绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    InvalidName(String),
    /// 名字合法但 tzdb 里没有
    UnknownZone(String),
    /// POSIX TZ 字符串不完整或带多余内容
    InvalidPosix(String),
    /// tzdb 无法就绪
    Tzdb(String),
    /// 时刻越界或 TZif 解析失败
    Time(String),
}

impl fmt::Display for ZoneError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidName(name) => write!(f, "非法时区名: {name:?}"),
            Self::UnknownZone(name) => write!(f, "tzdb 里没有这个时区: {name:?}"),
            Self::InvalidPosix(spec) => write!(f, "POSIX TZ 非法: {spec:?}"),
            Self::Tzdb(message) => write!(f, "tzdb 不可用: {message}"),
            Self::Time(message) => write!(f, "时刻换算失败: {message}"),
        }
    }
}

impl Error for ZoneError {}

/// 当前 tzdb 的全部时区名, 去重后排序。
///
/// 来源是 wheel 自带的 `tzdata/zones` 清单(安装时落到 `<版本>/zones`); 老缓存没有这份
/// 清单时, 退化为遍历 `tzdata/zoneinfo/`。
pub fn zones() -> Result<Vec<String>, ZoneError> {
    let version_dir = tzdb::ensure().map_err(|error| ZoneError::Tzdb(error.to_string()))?;
    let listing = read_listing(&version_dir);
    if !listing.is_empty() {
        return Ok(listing);
    }
    let root = version_dir.join("tzdata").join("zoneinfo");
    let mut names = Vec::new();
    collect_zone_names(&root, &root, &mut names)
        .map_err(|error| ZoneError::Tzdb(error.to_string()))?;
    names.sort();
    Ok(names)
}

/// 某个时区名是否可用。
///
/// 固定偏移(`UTC` / `Etc/UTC` / `Etc/GMT±n`)直接为真, 不触盘; 其余名字查全量清单。
pub fn contains(name: &str) -> Result<bool, ZoneError> {
    let key = canonical(name)?;
    if fixed_offset(&key).is_some() {
        return Ok(true);
    }
    Ok(zones()?.iter().any(|zone| zone == &key))
}

fn read_listing(version_dir: &Path) -> Vec<String> {
    let Ok(text) = fs::read_to_string(version_dir.join("zones")) else {
        return Vec::new();
    };
    let mut names: Vec<String> = text
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty() && !line.starts_with('#'))
        .map(str::to_string)
        .collect();
    names.sort();
    names.dedup();
    names
}

fn collect_zone_names(
    root: &Path,
    directory: &Path,
    names: &mut Vec<String>,
) -> std::io::Result<()> {
    for entry in fs::read_dir(directory)? {
        let path = entry?.path();
        if path.is_dir() {
            collect_zone_names(root, &path, names)?;
            continue;
        }
        let mut magic = [0u8; 4];
        let mut file = fs::File::open(&path)?;
        if file.read_exact(&mut magic).is_err() || &magic != b"TZif" {
            continue;
        }
        if let Ok(relative) = path.strip_prefix(root) {
            names.push(relative.to_string_lossy().replace('\\', "/"));
        }
    }
    Ok(())
}

/// 按时区名取 [`TimeZone`], 数据来自 tzdb 缓存。
///
/// 固定偏移(`UTC` / `Etc/UTC` / `Etc/GMT±n`)直接构造, 不触发下载。
pub fn load(name: &str) -> Result<TimeZone, ZoneError> {
    let key = canonical(name)?;
    if let Some(fixed) = fixed_offset(&key) {
        return Ok(fixed);
    }
    let directory = tzdb::zoneinfo_dir().map_err(|error| ZoneError::Tzdb(error.to_string()))?;
    let path = key
        .split('/')
        .fold(directory, |path, segment| path.join(segment));
    let data = fs::read(&path).map_err(|_| ZoneError::UnknownZone(key.clone()))?;
    super::tzif::parse(&key, &data).map_err(|error| ZoneError::Time(error.to_string()))
}

/// 某时刻在该时区的 UTC 偏移, 单位秒(东八区为 `28800`)。
pub fn offset_at(name: &str, timestamp: i64) -> Result<i32, ZoneError> {
    Ok(offset_info(name, timestamp)?.offset)
}

/// 某时刻在该时区的偏移、缩写与 DST 标志。
///
/// 缩写来自 TZif 的类型记录或尾部的 POSIX TZ 字符串; 固定偏移(`UTC` / `Etc/GMT±n`)
/// 不读盘, 缩写与 tzdata 一致(`UTC` 与 `-08` / `+08`)。
pub fn offset_info(name: &str, timestamp: i64) -> Result<OffsetInfo, ZoneError> {
    let key = canonical(name)?;
    if let Some(offset) = fixed_seconds(&key) {
        return Ok(OffsetInfo {
            offset,
            abbreviation: fixed_abbreviation(&key),
            isdst: false,
        });
    }
    let zone = load(&key)?;
    let moment =
        Timestamp::from_second(timestamp).map_err(|error| ZoneError::Time(error.to_string()))?;
    let info = zone.to_offset_info(moment);
    Ok(OffsetInfo {
        offset: info.offset().seconds(),
        abbreviation: info.abbreviation().to_string(),
        isdst: info.dst().is_dst(),
    })
}

/// 墙钟时刻在该时区的类型。
pub fn classify_local(name: &str, civil: DateTime) -> Result<LocalKind, ZoneError> {
    let zone = load(name)?;
    Ok(classify_in(&zone, civil))
}

/// 把墙钟时刻换算成 Unix 时间戳, 单位秒。
///
/// 歧义按跳前偏移解释: 缺口取跳前偏移, 折叠取较早的那一次 —— 与 Python 的
/// `fold=0` 一致。需要跳过缺口的调用方先用 [`classify_local`] 判断。
pub fn to_timestamp(name: &str, civil: DateTime) -> Result<i64, ZoneError> {
    let zone = load(name)?;
    to_timestamp_in(&zone, civil)
}

/// 当前版本的 IANA 版本号(如 `2026f`); 未就绪或未记录时为空。
///
/// 与 wheel 版本(`2026.6`)不是一回事: 前者是数据集自身的版本, 后者是 PyPI 包版本。
pub fn iana_version() -> Option<String> {
    tzdb::iana_version()
}

fn classify_in(zone: &TimeZone, civil: DateTime) -> LocalKind {
    match zone.to_ambiguous_zoned_datetime(civil).offset() {
        AmbiguousOffset::Unambiguous { .. } => LocalKind::Ok,
        AmbiguousOffset::Gap { .. } => LocalKind::Gap,
        AmbiguousOffset::Fold { .. } => LocalKind::Fold,
    }
}

fn to_timestamp_in(zone: &TimeZone, civil: DateTime) -> Result<i64, ZoneError> {
    let offset = match zone.to_ambiguous_zoned_datetime(civil).offset() {
        AmbiguousOffset::Unambiguous { offset } => offset,
        AmbiguousOffset::Gap { before, .. } | AmbiguousOffset::Fold { before, .. } => before,
    };
    offset
        .to_timestamp(civil)
        .map(|timestamp| timestamp.as_second())
        .map_err(|error| ZoneError::Time(error.to_string()))
}

fn fixed_offset(name: &str) -> Option<TimeZone> {
    let seconds = fixed_seconds(name)?;
    if name == "UTC" || name == "Etc/UTC" {
        return Some(TimeZone::UTC);
    }
    Offset::from_seconds(seconds).ok().map(TimeZone::fixed)
}

/// 固定偏移的秒数; `Etc/GMT+8` 按 POSIX 写法是 UTC-8。
fn fixed_seconds(name: &str) -> Option<i32> {
    if name == "UTC" || name == "Etc/UTC" {
        return Some(0);
    }
    let rest = name.strip_prefix("Etc/GMT")?;
    let (sign, digits) = if let Some(digits) = rest.strip_prefix('+') {
        ('+', digits)
    } else {
        ('-', rest.strip_prefix('-')?)
    };
    if digits.is_empty() || digits.len() > 2 {
        return None;
    }
    let hours: i32 = digits.parse().ok()?;
    if hours > 14 {
        return None;
    }
    Some(if sign == '+' { -hours } else { hours } * 3600)
}

/// 固定偏移的缩写: `UTC`, 或与 tzdata 一致的 `-08` / `+08`。
fn fixed_abbreviation(name: &str) -> String {
    let Some(rest) = name.strip_prefix("Etc/GMT") else {
        return "UTC".to_string();
    };
    let (sign, digits) = rest.split_at(1);
    let flipped = if sign == "+" { '-' } else { '+' };
    let hours: u8 = digits.parse().unwrap_or(0);
    format!("{flipped}{hours:02}")
}

fn canonical(name: &str) -> Result<String, ZoneError> {
    let text = name.trim();
    if text.is_empty() || text.starts_with('/') || text.contains('\\') || text.contains(':') {
        return Err(ZoneError::InvalidName(name.to_string()));
    }
    let mut segments = Vec::new();
    for segment in text.split('/') {
        match segment {
            "" | "." => continue,
            ".." => return Err(ZoneError::InvalidName(name.to_string())),
            other => segments.push(other),
        }
    }
    if segments.is_empty() {
        return Err(ZoneError::InvalidName(name.to_string()));
    }
    Ok(segments.join("/"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use jiff::civil::date;
    use std::sync::Mutex;

    /// 改环境变量的用例串行执行: 变量是进程级的。
    static ENV_LOCK: Mutex<()> = Mutex::new(());

    /// 2024-03-10T07:00Z 前拨(-5 -> -4), 2024-11-03T06:00Z 回拨(-4 -> -5)
    const SPRING: i32 = 1_710_054_000;
    const AUTUMN: i32 = 1_730_613_600;

    /// 拼一个 TZif v1(RFC 8536): 头 + 转移时刻 + 类型索引 + 类型记录 + 缩写。
    fn tzif(transitions: &[(i32, u8)], types: &[(i32, bool, &str)]) -> Vec<u8> {
        let mut designations = Vec::new();
        let mut indices = Vec::new();
        for (_, _, name) in types {
            indices.push(designations.len() as u8);
            designations.extend_from_slice(name.as_bytes());
            designations.push(0);
        }
        let mut out = Vec::new();
        out.extend_from_slice(b"TZif\0");
        out.extend_from_slice(&[0u8; 15]);
        for count in [
            0u32,
            0,
            0,
            transitions.len() as u32,
            types.len() as u32,
            designations.len() as u32,
        ] {
            out.extend_from_slice(&count.to_be_bytes());
        }
        for (moment, _) in transitions {
            out.extend_from_slice(&moment.to_be_bytes());
        }
        for (_, kind) in transitions {
            out.push(*kind);
        }
        for (index, (offset, is_dst, _)) in types.iter().enumerate() {
            out.extend_from_slice(&offset.to_be_bytes());
            out.push(if *is_dst { 1 } else { 0 });
            out.push(indices[index]);
        }
        out.extend_from_slice(&designations);
        out
    }

    /// 拼一个只带 POSIX 尾部的 TZif v2: 两份头与数据块, 尾部一行规则。
    fn tzif_v2(types: &[(i32, bool, &str)], footer: &str) -> Vec<u8> {
        let mut designations = Vec::new();
        let mut indices = Vec::new();
        for (_, _, name) in types {
            indices.push(designations.len() as u8);
            designations.extend_from_slice(name.as_bytes());
            designations.push(0);
        }
        let mut out = Vec::new();
        for _ in 0..2 {
            out.extend_from_slice(b"TZif2");
            out.extend_from_slice(&[0u8; 15]);
            for count in [0u32, 0, 0, 0, types.len() as u32, designations.len() as u32] {
                out.extend_from_slice(&count.to_be_bytes());
            }
            for (index, (offset, is_dst, _)) in types.iter().enumerate() {
                out.extend_from_slice(&offset.to_be_bytes());
                out.push(if *is_dst { 1 } else { 0 });
                out.push(indices[index]);
            }
            out.extend_from_slice(&designations);
        }
        out.push(b'\n');
        out.extend_from_slice(footer.as_bytes());
        out.push(b'\n');
        out
    }

    fn dst_zone() -> TimeZone {
        TimeZone::tzif(
            "Test/Dst",
            &tzif(
                &[(SPRING, 1), (AUTUMN, 0)],
                &[(-5 * 3600, false, "EST"), (-4 * 3600, true, "EDT")],
            ),
        )
        .expect("合成的 TZif 应可解析")
    }

    #[test]
    fn zones_and_contains() {
        let _guard = ENV_LOCK
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        let base = std::env::temp_dir().join(format!("panshi-zones-{}", std::process::id()));
        let zoneinfo = base
            .join("2026.6")
            .join("tzdata")
            .join("zoneinfo")
            .join("Test");
        std::fs::create_dir_all(&zoneinfo).expect("建临时目录");
        std::fs::write(
            zoneinfo.join("Fixed"),
            tzif(&[], &[(8 * 3600, false, "CST")]),
        )
        .expect("写 TZif");
        std::fs::write(base.join("2026.6").join("version"), "2026.6\n").expect("写版本");
        std::fs::write(base.join("current"), "2026.6\n").expect("写 current");
        std::fs::write(base.join("2026.6").join("zones"), "Test/Fixed\nTest/Dst\n")
            .expect("写清单");

        // SAFETY: 由 ENV_LOCK 串行; 其余用例不读该变量
        unsafe { std::env::set_var("PANSHI_TZDB_DIR", &base) };
        let listing = zones();
        let known = contains("Test/Fixed");
        let unknown = contains("Mars/Olympus");
        let fixed = contains("UTC").unwrap() && contains("Etc/GMT+8").unwrap();
        std::fs::remove_file(base.join("2026.6").join("zones")).expect("删清单");
        let fallback = zones();
        unsafe { std::env::remove_var("PANSHI_TZDB_DIR") };
        let _ = std::fs::remove_dir_all(&base);

        assert_eq!(
            listing.unwrap(),
            vec!["Test/Dst".to_string(), "Test/Fixed".to_string()]
        );
        assert!(known.unwrap());
        assert!(!unknown.unwrap());
        assert!(fixed);
        assert_eq!(fallback.unwrap(), vec!["Test/Fixed".to_string()]);
    }

    #[test]
    fn fixed_offsets_need_no_data() {
        assert_eq!(offset_at("UTC", 0).unwrap(), 0);
        assert_eq!(offset_at("Etc/GMT+8", 0).unwrap(), -8 * 3600);
        assert_eq!(offset_at("Etc/GMT-8", 0).unwrap(), 8 * 3600);
        assert!(fixed_offset("Etc/GMT+8").is_some());
        assert!(fixed_offset("Etc/GMT-15").is_none());
        assert_eq!(offset_info("Etc/GMT+8", 0).unwrap().abbreviation, "-08");
        assert_eq!(offset_info("Etc/GMT-8", 0).unwrap().abbreviation, "+08");
        assert_eq!(offset_info("UTC", 0).unwrap().abbreviation, "UTC");
    }

    #[test]
    fn posix_specs_are_validated() {
        let moment = Timestamp::from_second(0).expect("timestamp");
        assert_eq!(
            load_posix("CST-8").expect("POSIX").to_offset_info(moment).offset().seconds(),
            8 * 3600
        );
        for bad in ["", "EST", "EST5EDT", "CST-8x"] {
            assert!(
                matches!(load_posix(bad), Err(ZoneError::InvalidPosix(_))),
                "{bad:?} 应被拒绝"
            );
        }
    }

    #[test]
    fn invalid_names_are_rejected() {
        for name in [
            "../etc/passwd",
            "/abs/path",
            "Asia\\Shanghai",
            "",
            "Asia/../Shanghai",
        ] {
            assert!(
                matches!(load(name), Err(ZoneError::InvalidName(_))),
                "{name:?} 应被拒绝"
            );
        }
        assert_eq!(canonical("Asia//Shanghai").unwrap(), "Asia/Shanghai");
    }

    #[test]
    fn classifies_gap_fold_and_plain() {
        let zone = dst_zone();
        assert_eq!(
            classify_in(&zone, date(2024, 3, 10).at(2, 30, 0, 0)),
            LocalKind::Gap
        );
        assert_eq!(
            classify_in(&zone, date(2024, 11, 3).at(1, 30, 0, 0)),
            LocalKind::Fold
        );
        assert_eq!(
            classify_in(&zone, date(2024, 7, 1).at(12, 0, 0, 0)),
            LocalKind::Ok
        );
    }

    #[test]
    fn gap_uses_offset_before_transition() {
        let zone = dst_zone();
        let gap = to_timestamp_in(&zone, date(2024, 3, 10).at(2, 30, 0, 0)).unwrap();
        assert_eq!(gap, i64::from(SPRING) + 1800);
        let fold = to_timestamp_in(&zone, date(2024, 11, 3).at(1, 30, 0, 0)).unwrap();
        assert_eq!(fold, i64::from(AUTUMN) - 1800);
    }

    #[test]
    fn load_reads_managed_directory() {
        // 托管模式: 显式设置 PANSHI_TZDB_DIR 后只读, 不探测、不下载
        let _guard = ENV_LOCK
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());

        let base = std::env::temp_dir().join(format!("panshi-zone-{}", std::process::id()));
        let zoneinfo = base.join("2026.6").join("tzdata").join("zoneinfo");
        let zone_dir = zoneinfo.join("Test");
        std::fs::create_dir_all(&zone_dir).expect("建临时目录");
        std::fs::write(
            zone_dir.join("Fixed"),
            tzif(&[], &[(8 * 3600, false, "CST")]),
        )
        .expect("写 TZif");
        std::fs::write(base.join("2026.6").join("version"), "2026.6\n").expect("写版本");
        std::fs::write(base.join("current"), "2026.6\n").expect("写 current");
        std::fs::write(base.join("2026.6").join("iana"), "2026f\n").expect("写 IANA 版本");

        // SAFETY: 进程内只有本用例设置该变量, 且用 ENV_LOCK 串行; 其余用例不读它
        unsafe { std::env::set_var("PANSHI_TZDB_DIR", &base) };
        let offset = offset_at("Test/Fixed", 0);
        let iana = iana_version();
        unsafe { std::env::remove_var("PANSHI_TZDB_DIR") };
        let _ = std::fs::remove_dir_all(&base);

        assert_eq!(offset.unwrap(), 8 * 3600);
        assert_eq!(iana.as_deref(), Some("2026f"));
    }

    /// 真实的探测 + 下载 + 解压 + 换目录, 需要网络; 默认忽略, 手动跑:
    /// `cargo test -p panshi --lib data::zone -- --ignored`
    #[test]
    #[ignore = "需要网络: 会从 PyPI 下载 tzdata"]
    fn live_download_from_pypi() {
        let _guard = ENV_LOCK
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        // 设了托管目录就与"下载"无关了, 不参与本用例
        if std::env::var_os("PANSHI_TZDB_DIR").is_some() {
            return;
        }

        let home = std::env::temp_dir().join(format!("panshi-tzdb-live-{}", std::process::id()));
        std::fs::create_dir_all(&home).expect("建临时主目录");
        // SAFETY: 由 ENV_LOCK 串行; 其余用例要么不读该变量, 要么同样持锁
        unsafe { std::env::set_var("PANSHI_HOME", &home) };
        let offset = offset_at("Asia/Shanghai", 0);
        let iana = iana_version();
        let listing = zones();
        let shanghai = contains("Asia/Shanghai");
        unsafe { std::env::remove_var("PANSHI_HOME") };
        let _ = std::fs::remove_dir_all(&home);

        assert_eq!(offset.expect("下载后应能取到上海时区"), 8 * 3600);
        assert!(iana.is_some(), "下载后应记录 IANA 版本");
        assert!(
            listing.expect("下载后应能枚举").len() > 500,
            "全量清单应含数百个时区"
        );
        assert!(shanghai.expect("名字判断不应失败"));
    }

    #[test]
    fn matches_python_samples() {
        use sha2::{Digest, Sha256};

        let _guard = ENV_LOCK
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        let base = std::env::temp_dir().join(format!("panshi-samples-{}", std::process::id()));
        let zoneinfo = base
            .join("2026.6")
            .join("tzdata")
            .join("zoneinfo")
            .join("Test");
        std::fs::create_dir_all(&zoneinfo).expect("建临时目录");
        let fixed_bytes = tzif(&[], &[(8 * 3600, false, "CST")]);
        let dst_bytes = tzif(
            &[(SPRING, 1), (AUTUMN, 0)],
            &[(-5 * 3600, false, "EST"), (-4 * 3600, true, "EDT")],
        );
        let posix_bytes = tzif_v2(
            &[(-5 * 3600, false, "EST"), (-4 * 3600, true, "EDT")],
            "EST5EDT,M3.2.0,M11.1.0",
        );
        std::fs::write(zoneinfo.join("Fixed"), &fixed_bytes).expect("写 TZif");
        std::fs::write(zoneinfo.join("Dst"), &dst_bytes).expect("写 TZif");
        std::fs::write(zoneinfo.join("Posix"), &posix_bytes).expect("写 TZif");
        std::fs::write(base.join("2026.6").join("version"), "2026.6\n").expect("写版本");
        std::fs::write(base.join("current"), "2026.6\n").expect("写 current");
        std::fs::write(
            base.join("2026.6").join("zones"),
            "Test/Dst\nTest/Fixed\nTest/Posix\n",
        )
        .expect("写清单");

        // SAFETY: 由 ENV_LOCK 串行; 其余用例不读该变量
        unsafe { std::env::set_var("PANSHI_TZDB_DIR", &base) };

        let raw = std::fs::read_to_string(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/data/zone_samples.json"
        ))
        .expect("读取对拍样本");
        let samples: serde_json::Value = serde_json::from_str(&raw).expect("解析对拍样本");

        let mut hashes_ok = true;
        for (name, bytes) in [
            ("Test/Fixed", &fixed_bytes),
            ("Test/Dst", &dst_bytes),
            ("Test/Posix", &posix_bytes),
        ] {
            let digest: String = Sha256::digest(bytes)
                .iter()
                .map(|byte| format!("{byte:02x}"))
                .collect();
            hashes_ok &= samples["sha256"][name].as_str() == Some(digest.as_str());
        }
        let names = zones().expect("清单");
        let expected: Vec<&str> = samples["zones"]
            .as_array()
            .expect("zones")
            .iter()
            .map(|value| value.as_str().expect("zone name"))
            .collect();
        let names_ok = names == expected;

        let mut offsets = Vec::new();
        for case in samples["offsets"].as_array().expect("offsets") {
            let name = case["zone"].as_str().expect("zone");
            let timestamp = case["timestamp"].as_i64().expect("timestamp");
            let expected_offset = case["offset"].as_i64().expect("offset") as i32;
            offsets.push((
                offset_at(name, timestamp).expect("offset_at"),
                expected_offset,
            ));
        }

        let mut civils = Vec::new();
        for case in samples["civils"].as_array().expect("civils") {
            let name = case["zone"].as_str().expect("zone");
            let parts = case["civil"].as_array().expect("civil");
            let civil = date(
                parts[0].as_i64().expect("year") as i16,
                parts[1].as_i64().expect("month") as i8,
                parts[2].as_i64().expect("day") as i8,
            )
            .at(
                parts[3].as_i64().expect("hour") as i8,
                parts[4].as_i64().expect("minute") as i8,
                parts[5].as_i64().expect("second") as i8,
                0,
            );
            let zone = load(name).expect("load");
            let kind = match classify_in(&zone, civil) {
                LocalKind::Ok => "ok",
                LocalKind::Gap => "gap",
                LocalKind::Fold => "fold",
            };
            civils.push((
                kind.to_string(),
                case["kind"].as_str().expect("kind").to_string(),
                to_timestamp_in(&zone, civil).expect("to_timestamp"),
                case["timestamp"].as_i64().expect("timestamp"),
            ));
        }

        let mut posix = Vec::new();
        for case in samples["posix"].as_array().expect("posix") {
            let spec = case["spec"].as_str().expect("spec");
            let timestamp = case["timestamp"].as_i64().expect("timestamp");
            let moment = Timestamp::from_second(timestamp).expect("timestamp");
            let zone = load_posix(spec).expect("load_posix");
            let info = zone.to_offset_info(moment);
            posix.push((
                info.offset().seconds(),
                case["offset"].as_i64().expect("offset") as i32,
                info.abbreviation().to_string(),
                case["abbreviation"].as_str().expect("abbreviation").to_string(),
                info.dst().is_dst(),
                case["isdst"].as_bool().expect("isdst"),
            ));
        }

        let mut shifts = Vec::new();
        for case in samples["transitions"].as_array().expect("transitions") {
            let expected: Vec<i64> = case["times"]
                .as_array()
                .expect("times")
                .iter()
                .map(|value| value.as_i64().expect("time"))
                .collect();
            let actual = transitions(
                case["zone"].as_str().expect("zone"),
                case["start"].as_i64().expect("start"),
                case["end"].as_i64().expect("end"),
            )
            .expect("transitions");
            shifts.push((actual, expected));
        }

        let mut infos = Vec::new();
        for case in samples["infos"].as_array().expect("infos") {
            let name = case["zone"].as_str().expect("zone");
            let timestamp = case["timestamp"].as_i64().expect("timestamp");
            infos.push((
                offset_info(name, timestamp).expect("offset_info"),
                case["offset"].as_i64().expect("offset") as i32,
                case["abbreviation"]
                    .as_str()
                    .expect("abbreviation")
                    .to_string(),
                case["isdst"].as_bool().expect("isdst"),
            ));
        }

        unsafe { std::env::remove_var("PANSHI_TZDB_DIR") };
        let _ = std::fs::remove_dir_all(&base);

        assert!(hashes_ok, "TZif 字节应与 Python 样本一致");
        assert!(names_ok, "时区清单应与样本一致");
        for (actual, expected) in offsets {
            assert_eq!(actual, expected);
        }
        for (actual_offset, expected_offset, actual_abbreviation, expected_abbreviation, actual_isdst, expected_isdst) in posix {
            assert_eq!(actual_offset, expected_offset);
            assert_eq!(actual_abbreviation, expected_abbreviation);
            assert_eq!(actual_isdst, expected_isdst);
        }
        for (actual, expected) in shifts {
            assert_eq!(actual, expected);
        }
        for (actual, expected_offset, expected_abbreviation, expected_isdst) in infos {
            assert_eq!(actual.offset, expected_offset);
            assert_eq!(actual.abbreviation, expected_abbreviation);
            assert_eq!(actual.isdst, expected_isdst);
        }
        for (actual_kind, expected_kind, actual_ts, expected_ts) in civils {
            assert_eq!(actual_kind, expected_kind);
            assert_eq!(actual_ts, expected_ts);
        }
    }
}
