// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 按 cron 表达式过期的缓存, 语义与 Python spec(`panshi/cache/_api.py`)逐项对齐。
//!
//! `functools.lru_cache` 只认容量, 平时不过期; 本模块把失效条件换成 cron 触发点:
//! **缓存在写入时刻之后的下一个触发点失效**, 之后第一次读取即重新计算。
//!
//! Rust 没有装饰器, 故以显式对象形态落地: `CronCache::get_or_insert_with(key, compute)`。
//! 行为对齐点(与 Python 一致):
//!
//! - 5 段语法(分 时 日 月 周): `*` / `a` / `a-b` / `*/n` / `a-b/n` / `a/n` / 逗号列表;
//! - 周字段 `0` 与 `7` 都是周日; 日与周同时受限时取"或"(Vixie cron);
//! - 非法与永不成立的表达式在 `parse` 时返回 `CronError`, 不静默降级;
//! - `maxsize` 为 `None` 不限、`0` 只透传、正整数按 LRU 淘汰;
//! - 命中计数 / 未命中计数 / 当前条目数与 `lru_cache` 同口径。
//!
//! 与 Python 的差异(均为语言特性导致, 已写进 `cache.md`):
//!
//! - 返回值需 `Clone`(或自行包 `Arc`), 因为 `Mutex` 内不能借出;
//! - 时区用 `chrono_tz::Tz`, DST 缺口(`LocalResult::None`)跳过, 比 Python 更严格;
//! - 键需 `Hash + Eq + Clone`, 不像 Python 那样接受任意可哈希参数元组。

use std::collections::{HashMap, HashSet};
use std::error::Error;
use std::fmt;
use std::hash::Hash;
use std::sync::{Mutex, MutexGuard};

use chrono::{DateTime, Datelike, Duration, LocalResult, NaiveDate, TimeZone, Timelike, Utc};
use chrono_tz::Tz;

/// 可触发性校验与 `next_after` 的搜索窗口: 10 年足够覆盖任何一个 5 段表达式的最小间隔
const SEARCH_DAYS: i64 = 3660;

/// 时区名或表达式解析失败的原因。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CronError {
    /// 段数不是 5
    FieldCount(usize),
    /// 该段出现非数字
    NonNumeric(&'static str, String),
    /// 取值越界(字段, 值, 下界, 上界)
    OutOfRange(&'static str, u32, u32, u32),
    /// 区间首尾颠倒
    ReversedRange(&'static str, String),
    /// 步长为零或非数字
    BadStep(&'static str, String),
    /// 逗号列表里有空项
    EmptyItem(&'static str),
    /// 表达式永不成立(如 `0 0 30 2 *`)
    NeverFires(String),
}

impl fmt::Display for CronError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::FieldCount(found) => {
                write!(f, "cron 表达式需要 5 段(分 时 日 月 周), 实际 {found} 段")
            }
            Self::NonNumeric(field, token) => {
                write!(f, "cron 表达式{field}段出现非数字: {token:?}")
            }
            Self::OutOfRange(field, value, low, high) => {
                write!(f, "cron 表达式{field}段越界: {value} 不在 {low}..{high}")
            }
            Self::ReversedRange(field, token) => {
                write!(f, "cron 表达式{field}段区间反了: {token:?}")
            }
            Self::BadStep(field, token) => {
                write!(f, "cron 表达式{field}段步长非法: {token:?}")
            }
            Self::EmptyItem(field) => write!(f, "cron 表达式{field}段含空项"),
            Self::NeverFires(expr) => {
                write!(f, "cron 表达式在 {SEARCH_DAYS} 天内没有触发点: {expr:?}")
            }
        }
    }
}

impl Error for CronError {}

fn parse_number(text: &str, field: &'static str, low: u32, high: u32) -> Result<u32, CronError> {
    let value: u32 = text
        .parse()
        .map_err(|_| CronError::NonNumeric(field, text.to_string()))?;
    if !(low..=high).contains(&value) {
        return Err(CronError::OutOfRange(field, value, low, high));
    }
    Ok(value)
}

fn parse_field(
    text: &str,
    field: &'static str,
    low: u32,
    high: u32,
) -> Result<HashSet<u32>, CronError> {
    let mut values = HashSet::new();
    for chunk in text.split(',') {
        let chunk = chunk.trim();
        if chunk.is_empty() {
            return Err(CronError::EmptyItem(field));
        }
        let (body, step) = match chunk.split_once('/') {
            Some((body, step_text)) => {
                let step: u32 = step_text
                    .parse()
                    .map_err(|_| CronError::BadStep(field, chunk.to_string()))?;
                if step == 0 {
                    return Err(CronError::BadStep(field, chunk.to_string()));
                }
                (body, Some(step))
            }
            None => (chunk, None),
        };
        let (start, end) = if body == "*" {
            (low, high)
        } else if let Some((left, right)) = body.split_once('-') {
            let start = parse_number(left, field, low, high)?;
            let end = parse_number(right, field, low, high)?;
            if start > end {
                return Err(CronError::ReversedRange(field, chunk.to_string()));
            }
            (start, end)
        } else {
            let value = parse_number(body, field, low, high)?;
            (value, if step.is_some() { high } else { value })
        };
        let step = step.unwrap_or(1);
        let mut value = start;
        while value <= end {
            values.insert(value);
            value += step;
        }
    }
    Ok(values)
}

/// 一条 5 段 cron 表达式, 只回答"下一次触发在什么时候"。
#[derive(Debug, Clone)]
pub struct CronSchedule {
    expr: String,
    tz: Tz,
    minutes: HashSet<u32>,
    hours: HashSet<u32>,
    days: HashSet<u32>,
    months: HashSet<u32>,
    weekdays: HashSet<u32>,
    dom_restricted: bool,
    dow_restricted: bool,
    times: Vec<(u32, u32)>,
}

impl CronSchedule {
    /// 按指定时区解析; 构造时完成全部校验, 包括"是否永远不会触发"。
    pub fn parse(expr: &str, tz: Tz) -> Result<Self, CronError> {
        let parts: Vec<&str> = expr.split_whitespace().collect();
        if parts.len() != 5 {
            return Err(CronError::FieldCount(parts.len()));
        }
        let minutes = parse_field(parts[0], "分钟", 0, 59)?;
        let hours = parse_field(parts[1], "小时", 0, 23)?;
        let days = parse_field(parts[2], "日", 1, 31)?;
        let months = parse_field(parts[3], "月", 1, 12)?;
        let dow_raw = parse_field(parts[4], "周", 0, 7)?;
        // 周字段 0 与 7 都是周日; chrono 的 weekday 用周一为 0, 这里统一成 cron 口径(周日 0)
        let weekdays: HashSet<u32> = dow_raw
            .into_iter()
            .map(|value| if value == 7 { 0 } else { value })
            .collect();

        let dom_restricted = days.len() != 31;
        let dow_restricted = weekdays.len() != 7;
        let mut times = Vec::with_capacity(hours.len() * minutes.len());
        for hour in &hours {
            for minute in &minutes {
                times.push((*hour, *minute));
            }
        }
        times.sort_unstable();

        let schedule = Self {
            expr: expr.to_string(),
            tz,
            minutes,
            hours,
            days,
            months,
            weekdays,
            dom_restricted,
            dow_restricted,
            times,
        };
        let probe =
            DateTime::<Utc>::from_timestamp(946_684_800, 0).expect("2000-01-01 是合法时间戳");
        schedule
            .next_after_utc(probe)
            .map_err(|_| CronError::NeverFires(expr.to_string()))?;
        Ok(schedule)
    }

    /// 按 UTC 解析。
    pub fn parse_utc(expr: &str) -> Result<Self, CronError> {
        Self::parse(expr, Tz::UTC)
    }

    /// 原始表达式。
    pub fn expression(&self) -> &str {
        &self.expr
    }

    /// 表达式解释所用的时区。
    pub fn timezone(&self) -> Tz {
        self.tz
    }

    fn day_matches(&self, day: NaiveDate) -> bool {
        if !self.months.contains(&day.month()) {
            return false;
        }
        let day_ok = self.days.contains(&day.day());
        // chrono: 周一 0 ... 周日 6; cron: 周日 0 ... 周六 6
        let weekday_ok = self
            .weekdays
            .contains(&((day.weekday().num_days_from_monday() + 1) % 7));
        if self.dom_restricted && self.dow_restricted {
            return day_ok || weekday_ok;
        }
        if self.dom_restricted {
            return day_ok;
        }
        if self.dow_restricted {
            return weekday_ok;
        }
        true
    }

    /// `moment` 所在的那一分钟是否命中本条表达式。
    pub fn matches(&self, moment: DateTime<Tz>) -> bool {
        let moment = moment.with_timezone(&self.tz);
        moment.second() == 0
            && moment.nanosecond() == 0
            && self.minutes.contains(&moment.minute())
            && self.hours.contains(&moment.hour())
            && self.day_matches(moment.date_naive())
    }

    /// 严格晚于 `moment` 的下一个触发时刻(按表达式所在时区, 秒与纳秒为 0)。
    pub fn next_after(&self, moment: DateTime<Tz>) -> Result<DateTime<Tz>, CronError> {
        let moment = moment.with_timezone(&self.tz);
        let start = moment
            .with_second(0)
            .and_then(|value| value.with_nanosecond(0))
            .unwrap_or(moment)
            + Duration::minutes(1);
        let mut day = start.date_naive();
        let limit = day + Duration::days(SEARCH_DAYS);
        while day <= limit {
            if self.day_matches(day) {
                for &(hour, minute) in &self.times {
                    let candidate = match self.tz.with_ymd_and_hms(
                        day.year(),
                        day.month(),
                        day.day(),
                        hour,
                        minute,
                        0,
                    ) {
                        LocalResult::Single(value) => value,
                        LocalResult::Ambiguous(earliest, _) => earliest,
                        // DST 缺口: 该墙钟时刻在这次跳变中不存在, 顺延到下一个候选
                        LocalResult::None => continue,
                    };
                    if candidate >= start {
                        return Ok(candidate);
                    }
                }
            }
            day += Duration::days(1);
        }
        Err(CronError::NeverFires(self.expr.clone()))
    }

    /// 严格晚于 `moment` 的下一个触发时刻, 输入输出都按 UTC。
    pub fn next_after_utc(&self, moment: DateTime<Utc>) -> Result<DateTime<Utc>, CronError> {
        Ok(self
            .next_after(moment.with_timezone(&self.tz))?
            .with_timezone(&Utc))
    }
}

/// 命中 / 未命中 / 容量 / 当前条目数, 字段与 `lru_cache.cache_info()` 一致。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CacheInfo {
    pub hits: u64,
    pub misses: u64,
    pub maxsize: Option<usize>,
    pub currsize: usize,
}

/// 调试 / 自检用的时钟: 返回 UTC 当前时刻。生产路径不注入, 直接用 `Utc::now`。
pub type Clock = Box<dyn Fn() -> DateTime<Utc> + Send + Sync>;

struct Entry<V> {
    value: V,
    expires_at: DateTime<Utc>,
    used: u64,
}

struct Inner<K, V> {
    entries: HashMap<K, Entry<V>>,
    hits: u64,
    misses: u64,
    tick: u64,
}

/// 按 cron 触发点过期的缓存。
///
/// ```ignore
/// let cache = CronCache::new(CronSchedule::parse("0 9 * * 1-5", Tz::Asia__Shanghai)?, Some(128));
/// let quotes = cache.get_or_insert_with("SSE", || fetch_open_quotes("SSE"))?;
/// ```
pub struct CronCache<K, V> {
    schedule: CronSchedule,
    maxsize: Option<usize>,
    clock: Clock,
    inner: Mutex<Inner<K, V>>,
}

impl<K, V> CronCache<K, V>
where
    K: Eq + Hash + Clone,
    V: Clone,
{
    /// 用系统时钟构造缓存; `maxsize` 为 `None` 不限、`0` 只透传。
    pub fn new(schedule: CronSchedule, maxsize: Option<usize>) -> Self {
        Self::with_clock(schedule, maxsize, Box::new(Utc::now))
    }

    /// 注入时钟, 仅供调试与用例(对应 Python 侧的 `debug_clock`)。
    pub fn with_clock(schedule: CronSchedule, maxsize: Option<usize>, clock: Clock) -> Self {
        Self {
            schedule,
            maxsize,
            clock,
            inner: Mutex::new(Inner {
                entries: HashMap::new(),
                hits: 0,
                misses: 0,
                tick: 0,
            }),
        }
    }

    fn lock(&self) -> MutexGuard<'_, Inner<K, V>> {
        // 计算期间不持锁; 中毒说明计算侧 panic, 缓存本身仍然可用, 取回内部值继续
        self.inner
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    /// 未命中或已过触发点时调用 `compute` 并写入; 命中时返回缓存值的克隆。
    pub fn get_or_insert_with<F>(&self, key: K, compute: F) -> V
    where
        F: FnOnce() -> V,
    {
        let now = (self.clock)();
        {
            let mut guard = self.lock();
            let inner = &mut *guard;
            inner.tick += 1;
            let tick = inner.tick;
            let hit = inner
                .entries
                .get_mut(&key)
                .filter(|entry| now < entry.expires_at)
                .map(|entry| {
                    entry.used = tick;
                    entry.value.clone()
                });
            if let Some(value) = hit {
                inner.hits += 1;
                return value;
            }
            inner.misses += 1;
        }

        let value = compute();

        if self.maxsize == Some(0) {
            return value;
        }
        // 解析期已校验可触发, 这里只做防御: 万一算不出下一次触发点, 本次不写缓存
        let Ok(expires_at) = self.schedule.next_after_utc(now) else {
            return value;
        };

        let mut inner = self.lock();
        inner.tick += 1;
        let tick = inner.tick;
        inner.entries.insert(
            key,
            Entry {
                value: value.clone(),
                expires_at,
                used: tick,
            },
        );
        if let Some(maxsize) = self.maxsize {
            // 条目数受 maxsize 约束(缺省 128), 线性找最久未使用的即可
            while inner.entries.len() > maxsize {
                let Some(victim) = inner
                    .entries
                    .iter()
                    .min_by_key(|(_, entry)| entry.used)
                    .map(|(key, _)| key.clone())
                else {
                    break;
                };
                inner.entries.remove(&victim);
            }
        }
        value
    }

    /// 命中 / 未命中 / 容量 / 当前条目数。
    pub fn stats(&self) -> CacheInfo {
        let inner = self.lock();
        CacheInfo {
            hits: inner.hits,
            misses: inner.misses,
            maxsize: self.maxsize,
            currsize: inner.entries.len(),
        }
    }

    /// 清空条目与计数。
    pub fn clear(&self) {
        let mut inner = self.lock();
        inner.entries.clear();
        inner.hits = 0;
        inner.misses = 0;
    }

    /// 构造缓存时使用的表达式与时区。
    pub fn schedule(&self) -> &CronSchedule {
        &self.schedule
    }

    /// 条目上限。
    pub fn maxsize(&self) -> Option<usize> {
        self.maxsize
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;

    fn utc(year: i32, month: u32, day: u32, hour: u32, minute: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(year, month, day, hour, minute, 0)
            .single()
            .expect("用例时刻必须存在")
    }

    fn clock_at(moment: DateTime<Utc>) -> (Clock, Arc<Mutex<DateTime<Utc>>>) {
        let shared = Arc::new(Mutex::new(moment));
        let handle = Arc::clone(&shared);
        (Box::new(move || *handle.lock().expect("时钟锁")), shared)
    }

    #[test]
    fn next_after_cases() {
        let cases: &[(&str, DateTime<Utc>, DateTime<Utc>)] = &[
            (
                "* * * * *",
                utc(2026, 10, 31, 9, 0),
                utc(2026, 10, 31, 9, 1),
            ),
            (
                "*/15 * * * *",
                utc(2026, 10, 31, 9, 7),
                utc(2026, 10, 31, 9, 15),
            ),
            ("0 9 * * *", utc(2026, 10, 31, 9, 0), utc(2026, 11, 1, 9, 0)),
            (
                "30 9 * * 1-5",
                utc(2026, 10, 30, 9, 30),
                utc(2026, 11, 2, 9, 30),
            ),
            (
                "0 0 15 * 1",
                utc(2026, 11, 10, 0, 0),
                utc(2026, 11, 15, 0, 0),
            ),
            (
                "0 0 15 * 1",
                utc(2026, 11, 16, 0, 0),
                utc(2026, 11, 23, 0, 0),
            ),
            ("0 0 29 2 *", utc(2026, 3, 1, 0, 0), utc(2028, 2, 29, 0, 0)),
            ("0 0 31 * *", utc(2026, 4, 1, 0, 0), utc(2026, 5, 31, 0, 0)),
            (
                "0 0 * * 0",
                utc(2026, 10, 31, 12, 0),
                utc(2026, 11, 1, 0, 0),
            ),
            (
                "0 0 * * 7",
                utc(2026, 10, 31, 12, 0),
                utc(2026, 11, 1, 0, 0),
            ),
            (
                "0 6,12,18 1-7 * *",
                utc(2026, 10, 31, 20, 0),
                utc(2026, 11, 1, 6, 0),
            ),
        ];
        for (expr, start, expected) in cases {
            let got = CronSchedule::parse_utc(expr)
                .expect("表达式应可解析")
                .next_after_utc(*start)
                .expect("表达式应可触发");
            assert_eq!(got, *expected, "{expr} 从 {start} 出发");
        }
    }

    #[test]
    fn timezone_is_honoured() {
        let schedule =
            CronSchedule::parse("0 9 * * *", Tz::Asia__Shanghai).expect("表达式应可解析");
        let got = schedule
            .next_after_utc(utc(2026, 10, 31, 0, 0))
            .expect("表达式应可触发");
        assert_eq!(got, utc(2026, 10, 31, 1, 0));
    }

    #[test]
    fn matches_minute() {
        let schedule = CronSchedule::parse_utc("0 9 * * 1-5").expect("表达式应可解析");
        let moment = utc(2026, 11, 2, 9, 0).with_timezone(&Tz::UTC);
        assert!(schedule.matches(moment));
        assert!(!schedule.matches(moment + Duration::seconds(1)));
        assert!(!schedule.matches(utc(2026, 10, 31, 9, 0).with_timezone(&Tz::UTC)));
    }

    #[test]
    fn invalid_expressions_are_rejected() {
        for expr in [
            "0 0 * *",
            "60 * * * *",
            "0 0 5-1 * *",
            "*/0 * * * *",
            "0 0 * * 1,,2",
            "0 0 30 2 *",
        ] {
            assert!(CronSchedule::parse_utc(expr).is_err(), "{expr} 应被拒绝");
        }
    }

    #[test]
    fn cache_expires_at_cron_boundary() {
        let (clock, handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<&str, u32> = CronCache::with_clock(
            CronSchedule::parse_utc("0 * * * *").expect("表达式应可解析"),
            Some(128),
            clock,
        );

        assert_eq!(cache.get_or_insert_with("k", || 1), 1);
        assert_eq!(cache.get_or_insert_with("k", || 2), 1);
        assert_eq!(
            cache.stats(),
            CacheInfo {
                hits: 1,
                misses: 1,
                maxsize: Some(128),
                currsize: 1
            }
        );

        *handle.lock().expect("时钟锁") = utc(2026, 10, 31, 9, 59);
        assert_eq!(cache.get_or_insert_with("k", || 3), 1);

        *handle.lock().expect("时钟锁") = utc(2026, 10, 31, 10, 0);
        assert_eq!(cache.get_or_insert_with("k", || 4), 4);
        assert_eq!(cache.stats().misses, 2);
    }

    #[test]
    fn lru_evicts_least_recently_used() {
        let (clock, _handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<u32, u32> = CronCache::with_clock(
            CronSchedule::parse_utc("0 * * * *").expect("表达式应可解析"),
            Some(1),
            clock,
        );
        cache.get_or_insert_with(1, || 1);
        cache.get_or_insert_with(2, || 2);
        cache.get_or_insert_with(1, || 11);
        assert_eq!(cache.stats().currsize, 1);
        assert_eq!(cache.stats().misses, 3);
    }

    #[test]
    fn zero_capacity_only_passes_through() {
        let (clock, _handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<u32, u32> = CronCache::with_clock(
            CronSchedule::parse_utc("0 * * * *").expect("表达式应可解析"),
            Some(0),
            clock,
        );
        assert_eq!(cache.get_or_insert_with(1, || 1), 1);
        assert_eq!(cache.get_or_insert_with(1, || 2), 2);
        assert_eq!(
            cache.stats(),
            CacheInfo {
                hits: 0,
                misses: 2,
                maxsize: Some(0),
                currsize: 0
            }
        );
    }

    #[test]
    fn clear_resets_entries_and_counters() {
        let (clock, _handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<u32, u32> = CronCache::with_clock(
            CronSchedule::parse_utc("0 * * * *").expect("表达式应可解析"),
            None,
            clock,
        );
        cache.get_or_insert_with(1, || 1);
        cache.clear();
        assert_eq!(
            cache.stats(),
            CacheInfo {
                hits: 0,
                misses: 0,
                maxsize: None,
                currsize: 0
            }
        );
    }
}
