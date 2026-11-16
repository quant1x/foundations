// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 按最近使用顺序淘汰的映射 —— 只负责"容量 + 顺序", 不关心值与过期。
//!
//! Python 侧用 `OrderedDict` 的 `move_to_end` / `popitem(last=False)` 直接表达 LRU;
//! Rust 标准库没有等价的"有序哈希表", 故这里用"每条记录带一个访问序号"实现:
//!
//! - [`LeastRecentlyUsed::get_mut`] 与 [`LeastRecentlyUsed::insert`] 都会刷新该键的序号;
//! - 条目数超过容量时, 删除序号最小的那条;
//! - 容量 `None` 表示不淘汰。
//!
//! 淘汰是 O(n) 线性查找(`HashMap` 不维护顺序): 容量缺省 128 时足够, 放大后再换 O(1) 结构。

use std::collections::HashMap;
use std::hash::Hash;

/// 有容量上限的映射, 超出时淘汰最久未使用的条目。
pub(crate) struct LeastRecentlyUsed<K, V> {
    capacity: Option<usize>,
    entries: HashMap<K, Slot<V>>,
    tick: u64,
}

struct Slot<V> {
    value: V,
    used: u64,
}

impl<K, V> LeastRecentlyUsed<K, V>
where
    K: Eq + Hash + Clone,
{
    /// `capacity` 为 `None` 时不淘汰; `Some(0)` 表示插入即淘汰(容器恒空)。
    pub(crate) fn new(capacity: Option<usize>) -> Self {
        Self {
            capacity,
            entries: HashMap::new(),
            tick: 0,
        }
    }

    /// 取可变引用; 命中即刷新为"最近使用"。
    pub(crate) fn get_mut(&mut self, key: &K) -> Option<&mut V> {
        self.tick += 1;
        let tick = self.tick;
        let slot = self.entries.get_mut(key)?;
        slot.used = tick;
        Some(&mut slot.value)
    }

    /// 写入并刷新为"最近使用"; 超过容量时淘汰最久未使用的条目。
    pub(crate) fn insert(&mut self, key: K, value: V) {
        self.tick += 1;
        let tick = self.tick;
        self.entries.insert(key, Slot { value, used: tick });

        let Some(capacity) = self.capacity else {
            return;
        };
        while self.entries.len() > capacity {
            let Some(victim) = self
                .entries
                .iter()
                .min_by_key(|(_, slot)| slot.used)
                .map(|(key, _)| key.clone())
            else {
                break;
            };
            self.entries.remove(&victim);
        }
    }

    /// 按条件保留条目; 不改变剩余条目的使用序号。
    pub(crate) fn retain(&mut self, mut keep: impl FnMut(&K, &mut V) -> bool) {
        self.entries.retain(|key, slot| keep(key, &mut slot.value));
    }

    /// 清空条目与访问序号。
    pub(crate) fn clear(&mut self) {
        self.entries.clear();
        self.tick = 0;
    }

    /// 当前条目数。
    #[allow(clippy::len_without_is_empty)]
    pub(crate) fn len(&self) -> usize {
        self.entries.len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn evicts_least_recently_used() {
        let mut lru: LeastRecentlyUsed<&str, u32> = LeastRecentlyUsed::new(Some(2));
        lru.insert("a", 1);
        lru.insert("b", 2);
        assert_eq!(lru.get_mut(&"a").copied(), Some(1));
        lru.insert("c", 3);
        assert_eq!(lru.len(), 2);
        assert_eq!(lru.get_mut(&"a").copied(), Some(1));
        assert!(lru.get_mut(&"b").is_none());
        assert_eq!(lru.get_mut(&"c").copied(), Some(3));
    }

    #[test]
    fn unbounded_capacity_keeps_everything() {
        let mut lru: LeastRecentlyUsed<u32, u32> = LeastRecentlyUsed::new(None);
        for value in 0..10 {
            lru.insert(value, value);
        }
        assert_eq!(lru.len(), 10);
    }

    #[test]
    fn retain_and_clear() {
        let mut lru: LeastRecentlyUsed<u32, u32> = LeastRecentlyUsed::new(None);
        lru.insert(1, 10);
        lru.insert(2, 20);
        lru.retain(|_, value| *value > 10);
        assert_eq!(lru.len(), 1);
        lru.clear();
        assert_eq!(lru.len(), 0);
    }
}
