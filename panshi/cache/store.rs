// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 按 cron 触发点过期的按键缓存。
//!
//! 语义与 Python 侧 `panshi/cache/store.py` 一致: 缓存在**写入时刻之后的下一个触发点**失效,
//! 之后第一次读取即重新计算。Rust 没有装饰器, 故以显式对象落地:
//! [`CronCache::get_or_insert_with`]。
//!
//! 与 Python 的差异(语言特性导致, 见 `cache.md`):
//!
//! - 返回值为克隆, `V` 需 `Clone`(或调用方自行包 `Arc`);
//! - 键需 `Hash + Eq + Clone`;
//! - 没有异常语义: 计算失败由调用方编码进 `V`, panic 时只保证不写缓存。

use std::collections::HashMap;
use std::hash::Hash;
use std::sync::{Mutex, MutexGuard};

use chrono::{DateTime, Utc};

use super::cron::CronSchedule;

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
/// let schedule = CronSchedule::parse("0 9 * * 1-5", Tz::Asia__Shanghai)?;
/// let cache = CronCache::new(schedule, Some(128));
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

    /// 清掉所有已过触发点的条目, 返回删除条数。
    ///
    /// 语义上不必调 —— 过期条目在下一次读取时必然重算; 这个方法只为"值大、键会膨胀"
    /// 的调用方退还内存, 不在读写路径上自动执行(避免每次写都扫一遍)。
    pub fn purge_expired(&self) -> usize {
        let now = (self.clock)();
        let mut inner = self.lock();
        let before = inner.entries.len();
        inner.entries.retain(|_, entry| now < entry.expires_at);
        before - inner.entries.len()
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

    use chrono::TimeZone;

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

    fn hourly() -> CronSchedule {
        CronSchedule::parse_utc("0 * * * *").expect("表达式应可解析")
    }

    #[test]
    fn cache_expires_at_cron_boundary() {
        let (clock, handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<&str, u32> = CronCache::with_clock(hourly(), Some(128), clock);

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
        let cache: CronCache<u32, u32> = CronCache::with_clock(hourly(), Some(1), clock);
        cache.get_or_insert_with(1, || 1);
        cache.get_or_insert_with(2, || 2);
        cache.get_or_insert_with(1, || 11);
        assert_eq!(cache.stats().currsize, 1);
        assert_eq!(cache.stats().misses, 3);
    }

    #[test]
    fn zero_capacity_only_passes_through() {
        let (clock, _handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<u32, u32> = CronCache::with_clock(hourly(), Some(0), clock);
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
    fn purge_expired_drops_only_stale_entries() {
        let (clock, handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<&str, u32> = CronCache::with_clock(hourly(), Some(8), clock);
        cache.get_or_insert_with("a", || 1); // 09:00 写入, 10:00 到期
        *handle.lock().expect("时钟锁") = utc(2026, 10, 31, 10, 0);
        cache.get_or_insert_with("b", || 2); // 10:00 写入, 11:00 到期

        assert_eq!(cache.purge_expired(), 1);
        assert_eq!(cache.stats().currsize, 1);
        assert_eq!(cache.stats().misses, 2);
        assert_eq!(cache.purge_expired(), 0);
    }

    #[test]
    fn clear_resets_entries_and_counters() {
        let (clock, _handle) = clock_at(utc(2026, 10, 31, 9, 0));
        let cache: CronCache<u32, u32> = CronCache::with_clock(hourly(), None, clock);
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

#[cfg(test)]
mod macro_tests {
    use std::sync::atomic::{AtomicUsize, Ordering};

    use chrono::{DateTime, TimeZone, Utc};
    use panshi_macros::cron_cache;

    fn fixed_clock() -> DateTime<Utc> {
        Utc.with_ymd_and_hms(2026, 10, 31, 9, 0, 0)
            .single()
            .expect("用例时刻必须存在")
    }

    static COUNTED: AtomicUsize = AtomicUsize::new(0);

    #[cron_cache("* * * * *", maxsize = 4, debug_clock = fixed_clock)]
    fn counted(value: u32) -> u32 {
        COUNTED.fetch_add(1, Ordering::SeqCst);
        value + 1
    }

    static BY_KEY: AtomicUsize = AtomicUsize::new(0);

    #[cron_cache("* * * * *", debug_clock = fixed_clock)]
    fn by_key(value: u32) -> u32 {
        BY_KEY.fetch_add(1, Ordering::SeqCst);
        value * 10
    }

    #[cron_cache("0 9 * * 1-5", tz = "Asia/Shanghai", debug_clock = fixed_clock)]
    fn daily() -> &'static str {
        "ok"
    }

    #[test]
    fn macro_hits_only_compute_once() {
        assert_eq!(counted(1), 2);
        assert_eq!(counted(1), 2);
        assert_eq!(COUNTED.load(Ordering::SeqCst), 1);
    }

    #[test]
    fn macro_partitions_by_arguments() {
        assert_eq!(by_key(2), 20);
        assert_eq!(by_key(2), 20);
        assert_eq!(by_key(3), 30);
        assert_eq!(BY_KEY.load(Ordering::SeqCst), 2);
    }

    #[test]
    fn macro_accepts_timezone_and_clock() {
        assert_eq!(daily(), "ok");
    }
}
