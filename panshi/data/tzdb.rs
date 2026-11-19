// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! tzdb 引导: 缓存目录、每日探测、下载、校验与原子替换。
//!
//! 与 Python `panshi/data/tzdb.py` 同一份契约, 数据锚点是 PyPI 的 `tzdata` wheel:
//!
//! 1. **定位**: `PANSHI_TZDB_DIR`, 未设则 `<home>/.quant1x/meta/tzdb`;
//! 2. **探测**: 每天最多一次, 读 PyPI 索引取最新版本, 与 `current` 比对;
//! 3. **下载**: 只取 `none-any` 的 wheel, 按同一次响应给出的 sha256 校验;
//! 4. **落盘**: 解到 `<版本>.part`, 写完 `version` 哨兵后整体改名, 再切换 `current`;
//! 5. **失败**: 已有版本时沿用旧数据; 冷启动失败返回错误, 不退回系统 tzdb。
//!
//! 显式设置了 `PANSHI_TZDB_DIR` 即**托管模式**: 只读, 不探测、不下载、不建目录。
//!
//! 与 Python 的差异(语言环境导致, 见 `zone.md`): 本模块读进程环境变量, 不解析 `.env`;
//! 刷新失败时静默沿用旧数据 —— Rust 侧没有日志依赖。

use std::env;
use std::fmt;
use std::fs;
use std::io::{Cursor, Read};
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime};

use jiff::Timestamp;
use jiff::tz::TimeZone;
use serde_json::Value;
use sha2::{Digest, Sha256};
use zip::ZipArchive;

/// PyPI 的 JSON 索引: 每天读几 KB, 用来判断有没有新版本。
const INDEX_URL: &str = "https://pypi.org/pypi/tzdata/json";
/// 单次 HTTP 的超时; 超时与 5xx 一样按"这次没成功"处理, 第二天再试。
const TIMEOUT_SECONDS: u64 = 20;
/// 等锁的上限。超过就报错。
const LOCK_TIMEOUT_SECONDS: u64 = 30;
/// 锁文件的存活上限: 进程崩溃留下的锁超过这个时间就被清理。
const LOCK_STALE_SECONDS: u64 = 600;
/// wheel 里时区树的根; 其余条目(`__init__.py`、`*.tab`)不取。
const ZONEINFO_PREFIX: &str = "tzdata/zoneinfo/";
/// wheel 里的时区名清单(未排序), 作为 `zone::zones` 的权威来源。
const ZONES_FILE: &str = "tzdata/zones";
/// 落到 `<版本>/zones` 的清单文件名。
const ZONES_LIST: &str = "zones";
const CURRENT_FILE: &str = "current";
const VERSION_FILE: &str = "version";
const CHECKED_FILE: &str = "checked";
/// IANA 版本号(如 `2026f`): 取自 wheel 内 `tzdata.zi` 的首行。
const IANA_FILE: &str = "iana";
const USER_AGENT: &str = "panshi (+https://codeberg.org/quant1x/foundations)";

/// tzdb 无法就绪: 冷启动下载失败、摘要不符、wheel 结构异常或等锁超时。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TzdbError(String);

impl TzdbError {
    fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl fmt::Display for TzdbError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for TzdbError {}

/// 缓存根: `PANSHI_TZDB_DIR` 优先, 否则 `<home>/.quant1x/meta/tzdb`。
pub(crate) fn root() -> PathBuf {
    match non_empty_var("PANSHI_TZDB_DIR") {
        Some(value) => PathBuf::from(value),
        None => home_dir().join(".quant1x").join("meta").join("tzdb"),
    }
}

/// 是否运维托管: 显式设置了 `PANSHI_TZDB_DIR` 即为是。
pub(crate) fn managed() -> bool {
    non_empty_var("PANSHI_TZDB_DIR").is_some()
}

/// 保证有一份可用数据, 返回版本目录。
pub(crate) fn ensure() -> Result<PathBuf, TzdbError> {
    let base = root();
    if managed() {
        return match current(&base)? {
            Some(version) => Ok(base.join(version)),
            None => Err(TzdbError::new(format!(
                "{} 是运维托管的目录, 但没有可用版本: 需要 {CURRENT_FILE} 与 <版本>/{VERSION_FILE}",
                base.display()
            ))),
        };
    }

    fs::create_dir_all(&base).map_err(|error| {
        TzdbError::new(format!("创建缓存目录 {} 失败: {error}", base.display()))
    })?;

    // 冷启动不看 `checked`: 本机没有数据时每次调用都尝试下载。
    if current(&base)?.is_none() {
        if let Err(error) = refresh(&base) {
            if let Some(version) = current(&base)? {
                return Ok(base.join(version));
            }
            return Err(TzdbError::new(format!(
                "tzdb 尚未初始化, 且下载失败: {error}; 离线环境可把解压好的 zoneinfo 放到 {}",
                base.display()
            )));
        }
        return version_dir(&base);
    }

    if !checked_today(&base) {
        // 已有数据: 刷新失败只沿用旧数据
        let _ = refresh(&base);
    }
    version_dir(&base)
}

/// TZif 目录: `<根>/<版本>/tzdata/zoneinfo`。
pub(crate) fn zoneinfo_dir() -> Result<PathBuf, TzdbError> {
    Ok(ensure()?.join("tzdata").join("zoneinfo"))
}

/// 当前版本的 IANA 版本号(如 `2026f`); 未记录或尚未就绪时为空。
pub(crate) fn iana_version() -> Option<String> {
    let base = root();
    let version = current(&base).ok().flatten()?;
    let text = fs::read_to_string(base.join(version).join(IANA_FILE)).ok()?;
    let text = text.trim().to_string();
    (!text.is_empty()).then_some(text)
}

fn non_empty_var(key: &str) -> Option<String> {
    env::var(key)
        .ok()
        .map(|value| value.trim().to_string())
        .filter(|value| !value.is_empty())
}

fn home_dir() -> PathBuf {
    for key in ["PANSHI_HOME", "HOME", "USERPROFILE"] {
        if let Some(value) = non_empty_var(key) {
            return PathBuf::from(value);
        }
    }
    env::temp_dir()
}

fn version_dir(base: &Path) -> Result<PathBuf, TzdbError> {
    match current(base)? {
        Some(version) => Ok(base.join(version)),
        None => Err(TzdbError::new(format!("tzdb 尚未就绪: {}", base.display()))),
    }
}

/// `current` 指向的版本; 目录不完整(缺 `version` 哨兵)时视为没有。
///
/// 切换 `current` 在 Windows 上不是原子替换, 读写之间有一个极短的空窗; 读不到时
/// 重试几次, 避免把"正在切换"误判成"没有数据"。
fn current(base: &Path) -> Result<Option<String>, TzdbError> {
    for attempt in 0..3 {
        let text = match fs::read_to_string(base.join(CURRENT_FILE)) {
            Ok(text) => text,
            Err(_) if attempt < 2 => {
                std::thread::sleep(Duration::from_millis(20));
                continue;
            }
            Err(_) => return Ok(None),
        };
        let version = text.lines().next().unwrap_or("").trim().to_string();
        if version.is_empty()
            || version.contains('/')
            || version.contains('\\')
            || version == "."
            || version == ".."
        {
            return Ok(None);
        }
        let sentinel =
            fs::read_to_string(base.join(&version).join(VERSION_FILE)).unwrap_or_default();
        return Ok((sentinel.trim() == version).then_some(version));
    }
    Ok(None)
}

fn today() -> String {
    Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .date()
        .to_string()
}

fn checked_today(base: &Path) -> bool {
    fs::read_to_string(base.join(CHECKED_FILE))
        .map(|text| text.trim() == today())
        .unwrap_or(false)
}

fn mark_checked(base: &Path) {
    let _ = write_atomic(&base.join(CHECKED_FILE), &(today() + "\n"));
}

fn refresh(base: &Path) -> Result<(), TzdbError> {
    let _lock = Lock::acquire(base)?;
    let current_version = current(base)?;
    if current_version.is_some() && checked_today(base) {
        return Ok(());
    }
    let index = fetch_index()?;
    let version = index["info"]["version"]
        .as_str()
        .unwrap_or("")
        .trim()
        .to_string();
    if version.is_empty() {
        return Err(TzdbError::new("PyPI 索引里没有版本号"));
    }
    if current_version.as_deref() == Some(version.as_str()) {
        mark_checked(base);
        return Ok(());
    }
    let (url, expected) = pick_wheel(&index)?;
    let blob = download(&url)?;
    let actual = hex(&Sha256::digest(&blob));
    if actual != expected {
        return Err(TzdbError::new(format!(
            "wheel 摘要不符: 期望 {expected}, 实际 {actual}"
        )));
    }
    install(base, &version, &blob)?;
    mark_checked(base);
    Ok(())
}

struct Lock {
    path: PathBuf,
}

impl Lock {
    fn acquire(base: &Path) -> Result<Self, TzdbError> {
        let path = base.join(".lock");
        let deadline = Instant::now() + Duration::from_secs(LOCK_TIMEOUT_SECONDS);
        loop {
            match fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&path)
            {
                Ok(_) => return Ok(Self { path }),
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => {
                    if is_stale(&path) {
                        let _ = fs::remove_file(&path);
                        continue;
                    }
                    if Instant::now() >= deadline {
                        return Err(TzdbError::new(format!(
                            "等待 tzdb 锁超时: {}",
                            path.display()
                        )));
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
                Err(error) => {
                    return Err(TzdbError::new(format!(
                        "创建锁 {} 失败: {error}",
                        path.display()
                    )));
                }
            }
        }
    }
}

impl Drop for Lock {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.path);
    }
}

fn is_stale(path: &Path) -> bool {
    fs::metadata(path)
        .and_then(|meta| meta.modified())
        .ok()
        .and_then(|modified| SystemTime::now().duration_since(modified).ok())
        .map(|age| age > Duration::from_secs(LOCK_STALE_SECONDS))
        .unwrap_or(false)
}

fn fetch_index() -> Result<Value, TzdbError> {
    let raw = download(INDEX_URL)?;
    let index: Value = serde_json::from_slice(&raw)
        .map_err(|error| TzdbError::new(format!("索引不是合法 JSON: {error}")))?;
    if index.get("info").is_none() || index.get("urls").is_none() {
        return Err(TzdbError::new("索引缺少 info / urls"));
    }
    Ok(index)
}

fn pick_wheel(index: &Value) -> Result<(String, String), TzdbError> {
    let items = index
        .get("urls")
        .and_then(Value::as_array)
        .map(Vec::as_slice)
        .unwrap_or(&[]);
    for item in items {
        let filename = item.get("filename").and_then(Value::as_str).unwrap_or("");
        let yanked = item.get("yanked").and_then(Value::as_bool).unwrap_or(false);
        if !filename.ends_with("-none-any.whl") || yanked {
            continue;
        }
        let url = item.get("url").and_then(Value::as_str).unwrap_or("");
        let digest = item
            .get("digests")
            .and_then(|value| value.get("sha256"))
            .and_then(Value::as_str)
            .unwrap_or("");
        if !url.is_empty() && !digest.is_empty() {
            return Ok((url.to_string(), digest.to_ascii_lowercase()));
        }
    }
    Err(TzdbError::new("索引里没有可用的 tzdata wheel"))
}

fn download(url: &str) -> Result<Vec<u8>, TzdbError> {
    let mut response = ureq::get(url)
        .header("User-Agent", USER_AGENT)
        .config()
        .timeout_global(Some(Duration::from_secs(TIMEOUT_SECONDS)))
        .build()
        .call()
        .map_err(|error| TzdbError::new(format!("下载失败 {url}: {error}")))?;
    response
        .body_mut()
        .read_to_vec()
        .map_err(|error| TzdbError::new(format!("读取响应失败 {url}: {error}")))
}

fn install(base: &Path, version: &str, blob: &[u8]) -> Result<(), TzdbError> {
    let final_dir = base.join(version);
    if final_dir.join(VERSION_FILE).is_file() {
        write_atomic(&base.join(CURRENT_FILE), &(version.to_string() + "\n"))?;
        return Ok(());
    }

    let part = base.join(format!("{version}.part"));
    let _ = fs::remove_dir_all(&part);
    match unpack(&part, version, blob) {
        Ok(()) => {}
        Err(error) => {
            let _ = fs::remove_dir_all(&part);
            return Err(error);
        }
    }
    fs::rename(&part, &final_dir)
        .map_err(|error| TzdbError::new(format!("改名 {} 失败: {error}", final_dir.display())))?;
    write_atomic(&base.join(CURRENT_FILE), &(version.to_string() + "\n"))
}

fn unpack(part: &Path, version: &str, blob: &[u8]) -> Result<(), TzdbError> {
    let zoneinfo = part.join("tzdata").join("zoneinfo");
    fs::create_dir_all(&zoneinfo)
        .map_err(|error| TzdbError::new(format!("创建 {} 失败: {error}", zoneinfo.display())))?;

    let mut archive = ZipArchive::new(Cursor::new(blob))
        .map_err(|error| TzdbError::new(format!("wheel 不是合法 zip: {error}")))?;
    let mut iana = String::new();
    let mut listed: Vec<String> = Vec::new();
    for index in 0..archive.len() {
        let mut entry = archive
            .by_index(index)
            .map_err(|error| TzdbError::new(format!("读取 zip 条目失败: {error}")))?;
        if entry.is_dir() {
            continue;
        }
        let name = entry
            .name()
            .map_err(|error| TzdbError::new(format!("zip 条目名无法解码: {error}")))?
            .to_string();
        if name == ZONES_FILE {
            let mut data = Vec::new();
            entry
                .read_to_end(&mut data)
                .map_err(|error| TzdbError::new(format!("解压 {ZONES_FILE} 失败: {error}")))?;
            listed = zones_of(&data);
            continue;
        }
        let Some(relative) = name.strip_prefix(ZONEINFO_PREFIX) else {
            continue;
        };
        guard(relative)?;
        let mut data = Vec::new();
        entry
            .read_to_end(&mut data)
            .map_err(|error| TzdbError::new(format!("解压 {relative} 失败: {error}")))?;
        if relative == "tzdata.zi" {
            iana = iana_of(&data);
            continue;
        }
        // 只落 TZif: 树里还混着 `__init__.py`、`*.tab` 与 `leapseconds` 等辅助文件
        if !data.starts_with(b"TZif") {
            continue;
        }
        let target = relative
            .split('/')
            .fold(zoneinfo.clone(), |path, segment| path.join(segment));
        if let Some(parent) = target.parent() {
            fs::create_dir_all(parent).map_err(|error| {
                TzdbError::new(format!("创建 {} 失败: {error}", parent.display()))
            })?;
        }
        fs::write(&target, &data)
            .map_err(|error| TzdbError::new(format!("写入 {} 失败: {error}", target.display())))?;
    }
    if !iana.is_empty() {
        write_atomic(&part.join(IANA_FILE), &(iana + "\n"))?;
    }
    if !listed.is_empty() {
        write_atomic(&part.join(ZONES_LIST), &(listed.join("\n") + "\n"))?;
    }
    write_atomic(&part.join(VERSION_FILE), &(version.to_string() + "\n"))
}

fn iana_of(source: &[u8]) -> String {
    let text = String::from_utf8_lossy(source);
    for line in text.lines() {
        if let Some(version) = line.strip_prefix("# version ") {
            return version.trim().to_string();
        }
    }
    String::new()
}

/// 从 wheel 的 `tzdata/zones` 清单取时区名: 去空行与注释, 去重后排序。
fn zones_of(source: &[u8]) -> Vec<String> {
    let text = String::from_utf8_lossy(source);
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

fn guard(relative: &str) -> Result<(), TzdbError> {
    if relative.is_empty()
        || relative.starts_with('/')
        || relative.contains('\\')
        || relative.contains(':')
        || relative
            .split('/')
            .any(|segment| segment.is_empty() || segment == "." || segment == "..")
    {
        return Err(TzdbError::new(format!("wheel 条目越界: {relative:?}")));
    }
    Ok(())
}

fn write_atomic(path: &Path, text: &str) -> Result<(), TzdbError> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)
            .map_err(|error| TzdbError::new(format!("创建 {} 失败: {error}", parent.display())))?;
    }
    let temporary = path.with_extension("tmp");
    fs::write(&temporary, text)
        .map_err(|error| TzdbError::new(format!("写入 {} 失败: {error}", temporary.display())))?;
    match fs::rename(&temporary, path) {
        Ok(()) => Ok(()),
        // Windows 不允许 rename 覆盖已存在的文件: 先删再改名, 空窗由 `current` 的重试兜住
        Err(_) => {
            let _ = fs::remove_file(path);
            fs::rename(&temporary, path)
                .map_err(|error| TzdbError::new(format!("改名 {} 失败: {error}", path.display())))
        }
    }
}

fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write as _;
    let mut text = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        let _ = write!(text, "{byte:02x}");
    }
    text
}
