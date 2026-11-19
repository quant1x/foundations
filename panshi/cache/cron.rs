// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 5 段 cron 表达式: 解析、校验, 只回答"下一次触发在什么时候"。
//!
//! 口径与 Python 侧 `panshi/cache/cron.py` 一致:
//!
//! - `*` / `a` / `a-b` / `*/n` / `a-b/n` / `a/n` / 逗号列表, 没有秒级字段与 `@daily` 别名;
//! - 周字段 `0` 与 `7` 都是周日; 日与周同时受限时取"或"(Vixie cron);
//! - 非法与永不成立的表达式在 [`CronSchedule::parse`] 时返回 [`CronError`], 不静默降级;
//! - DST 缺口里的墙钟时刻跳过, 顺延到下一个候选。

use std::collections::HashSet;
use std::error::Error;
use std::fmt;

use jiff::civil::{Date, DateTime};
use jiff::tz::{AmbiguousOffset, TimeZone};
use jiff::{Timestamp, ToSpan};

/// 可触发性校验与 `next_after` 的搜索窗口: 10 年足够覆盖任何一个 5 段表达式的最小间隔
const SEARCH_DAYS: i64 = 3660;

/// cron 表达式解析失败的原因。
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
    /// 时区名无法解析
    UnknownTimezone(String),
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
            Self::UnknownTimezone(name) => write!(f, "无法解析时区名: {name:?}"),
        }
    }
}

impl Error for CronError {}

/// 把 `"Asia/Shanghai"` 这类时区名解析成 [`TimeZone`], 供过程宏与调用方使用。
///
/// 走 `panshi::data::zone::load`, 与其余模块共用同一份 tzdb; 固定偏移不触盘。
pub fn parse_tz(name: &str) -> Result<TimeZone, CronError> {
    crate::data::zone::load(name).map_err(|_| CronError::UnknownTimezone(name.to_string()))
}

/// 解析单个数字并校验落在区间内。
fn parse_number(text: &str, field: &'static str, low: u32, high: u32) -> Result<u32, CronError> {
    let value: u32 = text
        .parse()
        .map_err(|_| CronError::NonNumeric(field, text.to_string()))?;
    if !(low..=high).contains(&value) {
        return Err(CronError::OutOfRange(field, value, low, high));
    }
    Ok(value)
}

/// 解析一个字段: 逗号分隔的项, 每项可带 `/步长`, 支持 `*` 与 `a-b` 区间。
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
    tz: TimeZone,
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
    pub fn parse(expr: &str, tz: TimeZone) -> Result<Self, CronError> {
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
        let probe = Timestamp::from_second(946_684_800).expect("2000-01-01 是合法时间戳");
        schedule
            .next_after(probe)
            .map_err(|_| CronError::NeverFires(expr.to_string()))?;
        Ok(schedule)
    }

    /// 按 UTC 解析。
    pub fn parse_utc(expr: &str) -> Result<Self, CronError> {
        Self::parse(expr, TimeZone::UTC)
    }

    /// 原始表达式。
    pub fn expression(&self) -> &str {
        &self.expr
    }

    /// 表达式解释所用的时区。
    pub fn timezone(&self) -> TimeZone {
        self.tz.clone()
    }

    /// 日期是否命中: 月须命中; 日与星期都受限时任一命中即可, 只限其一时按它判。
    fn day_matches(&self, day: Date) -> bool {
        if !self.months.contains(&(day.month() as u32)) {
            return false;
        }
        let day_ok = self.days.contains(&(day.day() as u32));
        // jiff: Weekday 提供"周日为 0"的偏移, 正是 cron 的口径
        let weekday_ok = self
            .weekdays
            .contains(&(day.weekday().to_sunday_zero_offset() as u32));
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
    pub fn matches(&self, moment: Timestamp) -> bool {
        let local = moment.to_zoned_datetime(self.tz.clone());
        let civil = local.datetime();
        civil.second() == 0
            && civil.subsec_nanosecond() == 0
            && self.minutes.contains(&(civil.minute() as u32))
            && self.hours.contains(&(civil.hour() as u32))
            && self.day_matches(civil.date())
    }

    /// 严格晚于 `moment` 的下一个触发时刻, 输入输出都是 Unix 时间戳。
    ///
    /// 候选墙钟落在 DST 缺口里时跳过, 顺延到下一个候选。
    pub fn next_after(&self, moment: Timestamp) -> Result<Timestamp, CronError> {
        let local = moment.to_zoned_datetime(self.tz.clone());
        let civil = local.datetime();
        let start_civil = civil
            .date()
            .at(civil.hour(), civil.minute(), 0, 0)
            .checked_add(1.minute())
            .map_err(|_| CronError::NeverFires(self.expr.clone()))?;
        let start = resolve_before(&self.tz, start_civil)?;
        let mut day = start_civil.date();
        let limit = day
            .checked_add(SEARCH_DAYS.days())
            .map_err(|_| CronError::NeverFires(self.expr.clone()))?;
        while day <= limit {
            if self.day_matches(day) {
                for &(hour, minute) in &self.times {
                    let candidate = day.at(hour as i8, minute as i8, 0, 0);
                    // DST 缺口: 该墙钟时刻在这次跳变中不存在, 顺延到下一个候选
                    let Some(timestamp) = candidate_timestamp(&self.tz, candidate) else {
                        continue;
                    };
                    if timestamp >= start {
                        return Ok(timestamp);
                    }
                }
            }
            day = day
                .tomorrow()
                .map_err(|_| CronError::NeverFires(self.expr.clone()))?;
        }
        Err(CronError::NeverFires(self.expr.clone()))
    }
}

/// 墙钟 → 时间戳, 歧义取跳前偏移(Python 的 `fold=0` 口径)。
fn resolve_before(tz: &TimeZone, civil: DateTime) -> Result<Timestamp, CronError> {
    let offset = match tz.to_ambiguous_zoned_datetime(civil).offset() {
        AmbiguousOffset::Unambiguous { offset } => offset,
        AmbiguousOffset::Gap { before, .. } | AmbiguousOffset::Fold { before, .. } => before,
    };
    offset
        .to_timestamp(civil)
        .map_err(|_| CronError::NeverFires(civil.to_string()))
}

/// 墙钟 → 时间戳; 落在缺口里返回 `None`, 由调用方顺延。
fn candidate_timestamp(tz: &TimeZone, civil: DateTime) -> Option<Timestamp> {
    match tz.to_ambiguous_zoned_datetime(civil).offset() {
        AmbiguousOffset::Unambiguous { offset } => offset.to_timestamp(civil).ok(),
        AmbiguousOffset::Gap { .. } => None,
        AmbiguousOffset::Fold { before, .. } => before.to_timestamp(civil).ok(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use jiff::ToSpan;
    use jiff::civil::date;

    fn utc(year: i16, month: i8, day: i8, hour: i8, minute: i8) -> Timestamp {
        date(year, month, day)
            .at(hour, minute, 0, 0)
            .to_zoned_datetime(TimeZone::UTC)
            .expect("用例时刻必须存在")
            .timestamp()
    }

    #[test]
    fn next_after_cases() {
        let cases: &[(&str, Timestamp, Timestamp)] = &[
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
                .next_after(*start)
                .expect("表达式应可触发");
            assert_eq!(got, *expected, "{expr} 从 {start} 出发");
        }
    }

    #[test]
    fn timezone_is_honoured() {
        let schedule = CronSchedule::parse("0 9 * * *", parse_tz("Etc/GMT-8").expect("固定偏移"))
            .expect("表达式应可解析");
        let got = schedule
            .next_after(utc(2026, 10, 31, 0, 0))
            .expect("表达式应可触发");
        assert_eq!(got, utc(2026, 10, 31, 1, 0));
    }

    #[test]
    fn matches_minute() {
        let schedule = CronSchedule::parse_utc("0 9 * * 1-5").expect("表达式应可解析");
        let moment = utc(2026, 11, 2, 9, 0);
        assert!(schedule.matches(moment));
        assert!(!schedule.matches(moment.checked_add(1.second()).expect("时刻可加")));
        assert!(!schedule.matches(utc(2026, 10, 31, 9, 0)));
    }

    #[test]
    fn parse_tz_accepts_known_names() {
        assert!(parse_tz("Etc/GMT-8").is_ok());
        assert!(parse_tz("UTC").is_ok());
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
}
