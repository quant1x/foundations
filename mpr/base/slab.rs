// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 固定容量的 slab 内存池, 语义以 `mpr/base/slab.py` 为准。
//!
//! 池按 `page_size` 切成整页, 页只有两种用途:
//!
//! - **槽位页**: 一页切成等长的 2 的幂槽, 从 `1 << min_shift` 起直到 `page_size / 2`。
//!   页内位图记录占用, 分配取最小空闲槽号, 释放清位; 一页只服务一个尺寸类, 空页立即还回页段;
//! - **大对象页段**: 超过 `page_size / 2` 的请求取连续整页, 头页记录页数, 后续页为续页。
//!
//! 空闲页段按起始页号升序串成链: 分配取首个容量足够的段并从段首切出, 释放与左右相邻空段合并。
//!
//! 偏移以字节计 (`0 <= offset < capacity`), 不是指针: 同一串操作在 Python spec 与本实现里得到
//! 同一组偏移。池不持有锁, 单线程语义; 需要并发时由调用方在外层加锁。

use std::fmt;

/// 空闲页段链与页链的哨兵
const NIL: u32 = u32::MAX;
/// 页的四种状态
const FREE: u8 = 0;
const SMALL: u8 = 1;
const LARGE: u8 = 2;
const CONT: u8 = 3;
/// 页大小的上下界
const MIN_PAGE_SIZE: u64 = 512;
const MAX_PAGE_SIZE: u64 = 65536;
/// 最小槽的位移
const MIN_SHIFT: u32 = 3;

/// slab 内存池的错误。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PoolError {
    /// 参数非法, 值是出错的那个参数。
    InvalidSize(u64),
    /// 偏移越界、错对齐、指向续页 / 空闲页, 或该槽已释放。
    InvalidPointer(u64),
    /// 没有足够的连续空间。
    OutOfMemory,
}

impl fmt::Display for PoolError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidSize(value) => write!(f, "slab 参数非法: {value}"),
            Self::InvalidPointer(offset) => write!(f, "slab 偏移非法: {offset}"),
            Self::OutOfMemory => f.write_str("slab 内存池已耗尽"),
        }
    }
}

impl std::error::Error for PoolError {}

/// 单个尺寸类的统计。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SlotStats {
    /// 该类的槽宽 (字节)。
    pub slot_size: u64,
    /// 当前服务该类的页一共提供多少槽。
    pub slots_total: u64,
    /// 已占用的槽数。
    pub slots_used: u64,
    /// 累计请求次数 (含失败)。
    pub reqs: u64,
    /// 因池耗尽失败的次数。
    pub fails: u64,
}

/// 整池的统计快照。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PoolStats {
    /// 池容量 (字节)。
    pub capacity: u64,
    /// 页大小 (字节)。
    pub page_size: u64,
    /// 页总数。
    pub pages_total: u64,
    /// 当前空闲页数 (在页段里)。
    pub pages_free: u64,
    /// 已分配字节数, 槽位按槽宽计、大对象按整页计。
    pub bytes_used: u64,
    /// `capacity - bytes_used`; 含碎片, 不保证都能满足一次分配。
    pub bytes_free: u64,
    /// 各尺寸类的统计, 按槽宽升序。
    pub slots: Vec<SlotStats>,
}

/// 一页的元数据。
#[derive(Debug, Clone)]
struct Page {
    kind: u8,
    slot: u8,
    used: u32,
    run: u32,
    prev: u32,
    next: u32,
    words: Vec<u64>,
}

impl Page {
    fn new() -> Self {
        Self {
            kind: FREE,
            slot: 0,
            used: 0,
            run: 0,
            prev: NIL,
            next: NIL,
            words: Vec::new(),
        }
    }

    fn reset(&mut self) {
        self.kind = FREE;
        self.slot = 0;
        self.used = 0;
        self.run = 0;
        self.prev = NIL;
        self.next = NIL;
        self.words.clear();
    }
}

/// 固定容量的 slab 内存池。
#[derive(Debug)]
pub struct SlabPool {
    capacity: u64,
    page_size: u64,
    min_shift: u32,
    page_count: u32,
    arena: Vec<u8>,
    pages: Vec<Page>,
    heads: Vec<u32>,
    reqs: Vec<u64>,
    fails: Vec<u64>,
    free_head: u32,
}

impl SlabPool {
    /// 建池。
    ///
    /// # Arguments
    ///
    /// * `capacity` - 池容量 (字节), 必须是 `page_size` 的正整数倍
    /// * `page_size` - 页大小 (字节), 512..65536 的 2 的幂
    /// * `min_shift` - 最小槽的位移, 3..`page_shift - 1`
    ///
    /// # Errors
    ///
    /// 任一参数不满足上述约束时返回 [`PoolError::InvalidSize`]。
    pub fn new(capacity: u64, page_size: u64, min_shift: u32) -> Result<Self, PoolError> {
        if !(MIN_PAGE_SIZE..=MAX_PAGE_SIZE).contains(&page_size) || page_size & (page_size - 1) != 0
        {
            return Err(PoolError::InvalidSize(page_size));
        }
        let page_shift = page_size.trailing_zeros();
        if min_shift < MIN_SHIFT || min_shift + 1 > page_shift {
            return Err(PoolError::InvalidSize(u64::from(min_shift)));
        }
        if capacity == 0 || !capacity.is_multiple_of(page_size) {
            return Err(PoolError::InvalidSize(capacity));
        }
        let length = usize::try_from(capacity).map_err(|_| PoolError::InvalidSize(capacity))?;
        let page_count =
            u32::try_from(capacity / page_size).map_err(|_| PoolError::InvalidSize(capacity))?;
        let nslots = (page_shift - min_shift) as usize;

        let mut pool = Self {
            capacity,
            page_size,
            min_shift,
            page_count,
            arena: vec![0; length],
            pages: vec![Page::new(); page_count as usize],
            heads: vec![NIL; nslots],
            reqs: vec![0; nslots],
            fails: vec![0; nslots],
            free_head: 0,
        };
        pool.reset();
        Ok(pool)
    }

    /// 池容量 (字节)。
    #[must_use]
    pub fn capacity(&self) -> u64 {
        self.capacity
    }

    /// 页大小 (字节)。
    #[must_use]
    pub fn page_size(&self) -> u64 {
        self.page_size
    }

    /// 最小槽的位移。
    #[must_use]
    pub fn min_shift(&self) -> u32 {
        self.min_shift
    }

    /// 分配 `size` 字节。
    ///
    /// # Arguments
    ///
    /// * `size` - 请求字节数, 必须为正
    ///
    /// # Returns
    ///
    /// 池内字节偏移, 满足分配时的对齐。
    ///
    /// # Errors
    ///
    /// `size` 为 0 返回 [`PoolError::InvalidSize`]; 没有足够的连续空间返回
    /// [`PoolError::OutOfMemory`]。
    pub fn alloc(&mut self, size: u64) -> Result<u64, PoolError> {
        if size == 0 {
            return Err(PoolError::InvalidSize(size));
        }

        if size > self.page_size >> 1 {
            let count = size.div_ceil(self.page_size);
            let count = u32::try_from(count).map_err(|_| PoolError::InvalidSize(size))?;
            let start = self.take_pages(count).ok_or(PoolError::OutOfMemory)?;
            return Ok(u64::from(start) * self.page_size);
        }

        let shift = size
            .next_power_of_two()
            .trailing_zeros()
            .max(self.min_shift);
        let slot = (shift - self.min_shift) as usize;
        self.reqs[slot] += 1;

        let mut head = self.heads[slot];
        if head == NIL {
            let Some(page_no) = self.take_pages(1) else {
                self.fails[slot] += 1;
                return Err(PoolError::OutOfMemory);
            };
            head = page_no;
            let words = self.new_bitmap(slot);
            let page = &mut self.pages[head as usize];
            page.kind = SMALL;
            page.slot = slot as u8;
            page.used = 0;
            page.run = 0;
            page.words = words;
            page.prev = NIL;
            page.next = NIL;
            self.heads[slot] = head;
        }

        let per_page = self.slots_per_page(slot);
        let slot_size = self.slot_size(slot);
        let page = &mut self.pages[head as usize];
        let index = Self::first_free(page).expect("槽位页已满, 不应出现在候选链里");
        page.words[index >> 6] |= 1u64 << (index & 63);
        page.used += 1;
        if page.used == per_page {
            self.unlink_slot(slot, head);
        }
        Ok(u64::from(head) * self.page_size + index as u64 * slot_size)
    }

    /// 分配 `size` 字节并把该区段清零。
    ///
    /// # Arguments
    ///
    /// * `size` - 请求字节数, 必须为正
    ///
    /// # Returns
    ///
    /// 池内字节偏移。
    ///
    /// # Errors
    ///
    /// 与 [`SlabPool::alloc`] 相同。
    pub fn alloc_zeroed(&mut self, size: u64) -> Result<u64, PoolError> {
        let offset = self.alloc(size)?;
        let start = offset as usize;
        self.arena[start..start + size as usize].fill(0);
        Ok(offset)
    }

    /// 释放 [`SlabPool::alloc`] / [`SlabPool::alloc_zeroed`] 返回的偏移。
    ///
    /// # Arguments
    ///
    /// * `offset` - 分配时返回的池内偏移
    ///
    /// # Errors
    ///
    /// 偏移越界、未按槽宽对齐、落在续页、指向空闲页或槽位已释放时返回
    /// [`PoolError::InvalidPointer`]。
    pub fn free(&mut self, offset: u64) -> Result<(), PoolError> {
        if offset >= self.capacity {
            return Err(PoolError::InvalidPointer(offset));
        }

        let page_size = self.page_size;
        let page_no = (offset / page_size) as usize;
        match self.pages[page_no].kind {
            FREE => Err(PoolError::InvalidPointer(offset)),
            CONT => Err(PoolError::InvalidPointer(offset)),
            LARGE => {
                if offset != page_no as u64 * page_size {
                    return Err(PoolError::InvalidPointer(offset));
                }
                let count = self.pages[page_no].run;
                self.free_pages(page_no, count);
                Ok(())
            }
            _ => {
                let slot = self.pages[page_no].slot as usize;
                let slot_size = self.slot_size(slot);
                let in_page = offset - page_no as u64 * page_size;
                if !in_page.is_multiple_of(slot_size) {
                    return Err(PoolError::InvalidPointer(offset));
                }
                let index = (in_page / slot_size) as usize;
                let word = index >> 6;
                let bit = 1u64 << (index & 63);
                let per_page = self.slots_per_page(slot);
                let page = &mut self.pages[page_no];
                if page.words[word] & bit == 0 {
                    return Err(PoolError::InvalidPointer(offset));
                }
                page.words[word] &= !bit;
                page.used -= 1;
                let used = page.used;
                if used == per_page - 1 {
                    self.link_slot(slot, page_no as u32);
                }
                if used == 0 {
                    self.unlink_slot(slot, page_no as u32);
                    self.pages[page_no].kind = FREE;
                    self.pages[page_no].words.clear();
                    self.free_pages(page_no, 1);
                }
                Ok(())
            }
        }
    }

    /// 释放全池, 统计归零; 幂等, 不擦除池内已有的字节。
    pub fn reset(&mut self) {
        for page in &mut self.pages {
            page.reset();
        }
        self.pages[0].run = self.page_count;
        self.free_head = 0;
        self.heads.fill(NIL);
        self.reqs.fill(0);
        self.fails.fill(0);
    }

    /// 把 `data` 写到池内 `offset` 处。
    ///
    /// # Arguments
    ///
    /// * `offset` - 池内偏移
    /// * `data` - 写入的字节
    ///
    /// # Errors
    ///
    /// `offset` 或区段末端越界时返回 [`PoolError::InvalidPointer`]。
    pub fn write(&mut self, offset: u64, data: &[u8]) -> Result<(), PoolError> {
        let size = data.len() as u64;
        self.check_range(offset, size)?;
        let start = offset as usize;
        self.arena[start..start + data.len()].copy_from_slice(data);
        Ok(())
    }

    /// 从池内 `offset` 处读 `size` 字节。
    ///
    /// # Arguments
    ///
    /// * `offset` - 池内偏移
    /// * `size` - 读取字节数
    ///
    /// # Returns
    ///
    /// 读到的字节。
    ///
    /// # Errors
    ///
    /// `offset` 或区段末端越界时返回 [`PoolError::InvalidPointer`]。
    pub fn read(&self, offset: u64, size: u64) -> Result<&[u8], PoolError> {
        self.check_range(offset, size)?;
        let start = offset as usize;
        Ok(&self.arena[start..start + size as usize])
    }

    /// 取当前统计快照。
    ///
    /// # Returns
    ///
    /// 整池与各尺寸类的统计。
    #[must_use]
    pub fn stats(&self) -> PoolStats {
        let mut total = vec![0u64; self.heads.len()];
        let mut used = vec![0u64; self.heads.len()];
        let mut bytes_used = 0u64;
        let mut pages_free = 0u64;
        for page in &self.pages {
            match page.kind {
                SMALL => {
                    let slot = page.slot as usize;
                    total[slot] += u64::from(self.slots_per_page(slot));
                    used[slot] += u64::from(page.used);
                    bytes_used += u64::from(page.used) * self.slot_size(slot);
                }
                LARGE => bytes_used += u64::from(page.run) * self.page_size,
                FREE => pages_free += 1,
                _ => {}
            }
        }
        let slots = (0..self.heads.len())
            .map(|slot| SlotStats {
                slot_size: self.slot_size(slot),
                slots_total: total[slot],
                slots_used: used[slot],
                reqs: self.reqs[slot],
                fails: self.fails[slot],
            })
            .collect();
        PoolStats {
            capacity: self.capacity,
            page_size: self.page_size,
            pages_total: u64::from(self.page_count),
            pages_free,
            bytes_used,
            bytes_free: self.capacity - bytes_used,
            slots,
        }
    }

    /// 第 `slot` 类的槽宽。
    fn slot_size(&self, slot: usize) -> u64 {
        1u64 << (self.min_shift + slot as u32)
    }

    /// 第 `slot` 类一页能切出多少槽。
    fn slots_per_page(&self, slot: usize) -> u32 {
        (self.page_size >> (self.min_shift + slot as u32)) as u32
    }

    /// 第 `slot` 类新页的位图: 全部空闲, 末尾不足一字的位按占用处理。
    fn new_bitmap(&self, slot: usize) -> Vec<u64> {
        let per_page = self.slots_per_page(slot) as usize;
        let mut words = vec![0u64; per_page.div_ceil(64)];
        let tail = per_page & 63;
        if tail != 0 {
            let last = words.len() - 1;
            words[last] = !((1u64 << tail) - 1);
        }
        words
    }

    /// 页内最小空闲槽号。
    fn first_free(page: &Page) -> Option<usize> {
        for (word, bits) in page.words.iter().enumerate() {
            let idle = !bits;
            if idle != 0 {
                return Some((word << 6) + idle.trailing_zeros() as usize);
            }
        }
        None
    }

    /// 把该页挂回尺寸类的候选链 (头插)。
    fn link_slot(&mut self, slot: usize, page_no: u32) {
        let head = self.heads[slot];
        let page = &mut self.pages[page_no as usize];
        page.prev = NIL;
        page.next = head;
        if head != NIL {
            self.pages[head as usize].prev = page_no;
        }
        self.heads[slot] = page_no;
    }

    /// 把该页从尺寸类的候选链摘除。
    fn unlink_slot(&mut self, slot: usize, page_no: u32) {
        let (prev, next) = {
            let page = &self.pages[page_no as usize];
            (page.prev, page.next)
        };
        if prev == NIL {
            self.heads[slot] = next;
        } else {
            self.pages[prev as usize].next = next;
        }
        if next != NIL {
            self.pages[next as usize].prev = prev;
        }
        let page = &mut self.pages[page_no as usize];
        page.prev = NIL;
        page.next = NIL;
    }

    /// 从空闲页段里取 `count` 个连续页并标为大对象段。
    fn take_pages(&mut self, count: u32) -> Option<u32> {
        let mut prev = NIL;
        let mut current = self.free_head;
        while current != NIL && self.pages[current as usize].run < count {
            prev = current;
            current = self.pages[current as usize].next;
        }
        if current == NIL {
            return None;
        }

        let run = self.pages[current as usize].run;
        if run == count {
            self.unlink_free(prev, current);
        } else {
            let rest = current + count;
            let next = self.pages[current as usize].next;
            let tail = &mut self.pages[rest as usize];
            tail.kind = FREE;
            tail.run = run - count;
            tail.prev = prev;
            tail.next = next;
            if prev == NIL {
                self.free_head = rest;
            } else {
                self.pages[prev as usize].next = rest;
            }
            if next != NIL {
                self.pages[next as usize].prev = rest;
            }
        }

        let page = &mut self.pages[current as usize];
        page.kind = LARGE;
        page.slot = 0;
        page.used = 0;
        page.run = count;
        page.prev = NIL;
        page.next = NIL;
        page.words.clear();
        for page in &mut self.pages[current as usize + 1..current as usize + count as usize] {
            page.kind = CONT;
            page.run = 0;
            page.prev = NIL;
            page.next = NIL;
            page.words.clear();
        }
        Some(current)
    }

    /// 把 `count` 个连续页还回页段, 与左右相邻空段合并。
    fn free_pages(&mut self, page_no: usize, count: u32) {
        let mut prev = NIL;
        let mut current = self.free_head;
        while current != NIL && (current as usize) < page_no {
            prev = current;
            current = self.pages[current as usize].next;
        }

        if prev != NIL && prev as usize + self.pages[prev as usize].run as usize == page_no {
            self.pages[prev as usize].run += count;
            for page in &mut self.pages[page_no..page_no + count as usize] {
                page.kind = FREE;
                page.run = 0;
            }
            let end = prev as usize + self.pages[prev as usize].run as usize;
            if current != NIL && end == current as usize {
                self.pages[prev as usize].run += self.pages[current as usize].run;
                self.pages[current as usize].run = 0;
                self.unlink_free(prev, current);
            }
            return;
        }

        for page in &mut self.pages[page_no..page_no + count as usize] {
            page.kind = FREE;
            page.run = 0;
        }
        let page = &mut self.pages[page_no];
        page.kind = FREE;
        page.run = count;
        page.prev = prev;
        page.next = current;
        if prev == NIL {
            self.free_head = page_no as u32;
        } else {
            self.pages[prev as usize].next = page_no as u32;
        }
        if current != NIL {
            self.pages[current as usize].prev = page_no as u32;
        }
        if current != NIL && page_no + count as usize == current as usize {
            self.pages[page_no].run += self.pages[current as usize].run;
            self.pages[current as usize].run = 0;
            self.unlink_free(page_no as u32, current);
        }
    }

    /// 把空闲段 `current` 从升序链上摘除。
    fn unlink_free(&mut self, prev: u32, current: u32) {
        let next = self.pages[current as usize].next;
        if prev == NIL {
            self.free_head = next;
        } else {
            self.pages[prev as usize].next = next;
        }
        if next != NIL {
            self.pages[next as usize].prev = prev;
        }
        let page = &mut self.pages[current as usize];
        page.prev = NIL;
        page.next = NIL;
    }

    /// 校验 `[offset, offset + size)` 落在池内。
    fn check_range(&self, offset: u64, size: u64) -> Result<(), PoolError> {
        if size > self.capacity || offset > self.capacity - size {
            return Err(PoolError::InvalidPointer(offset));
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_pool(capacity: u64, page_size: u64) -> SlabPool {
        SlabPool::new(capacity, page_size, 3).expect("建池")
    }

    #[test]
    fn test_reject_invalid_arguments() {
        assert_eq!(
            SlabPool::new(0, 4096, 3).err(),
            Some(PoolError::InvalidSize(0))
        );
        assert_eq!(
            SlabPool::new(4097, 4096, 3).err(),
            Some(PoolError::InvalidSize(4097))
        );
        assert_eq!(
            SlabPool::new(4096, 1000, 3).err(),
            Some(PoolError::InvalidSize(1000))
        );
        assert_eq!(
            SlabPool::new(4096, 256, 3).err(),
            Some(PoolError::InvalidSize(256))
        );
        assert_eq!(
            SlabPool::new(131072, 131072, 3).err(),
            Some(PoolError::InvalidSize(131072))
        );
        assert_eq!(
            SlabPool::new(4096, 4096, 2).err(),
            Some(PoolError::InvalidSize(2))
        );
        assert_eq!(
            SlabPool::new(4096, 4096, 12).err(),
            Some(PoolError::InvalidSize(12))
        );
        assert_eq!(
            make_pool(4096, 4096).alloc(0),
            Err(PoolError::InvalidSize(0))
        );
    }

    #[test]
    fn test_slot_alignment_and_class() {
        let mut pool = make_pool(65536, 4096);
        let offsets = [
            pool.alloc(8).expect("分配 8"),
            pool.alloc(9).expect("分配 9"),
            pool.alloc(16).expect("分配 16"),
            pool.alloc(17).expect("分配 17"),
            pool.alloc(1024).expect("分配 1024"),
            pool.alloc(2048).expect("分配 2048"),
        ];
        assert_eq!(offsets, [0, 4096, 4112, 8192, 12288, 16384]);

        let stats = pool.stats();
        let classes: Vec<(u64, u64, u64)> = stats
            .slots
            .iter()
            .map(|item| (item.slot_size, item.slots_total, item.slots_used))
            .collect();
        assert!(classes.contains(&(8, 512, 1)));
        assert!(classes.contains(&(16, 256, 2)));
        assert!(classes.contains(&(32, 128, 1)));
        assert!(classes.contains(&(1024, 4, 1)));
        assert!(classes.contains(&(2048, 2, 1)));
    }

    #[test]
    fn test_page_fill_and_slot_reuse() {
        let mut pool = make_pool(512, 512);
        let offsets: Vec<u64> = (0..64).map(|_| pool.alloc(1).expect("分配")).collect();
        assert_eq!(offsets, (0..64).map(|index| index * 8).collect::<Vec<_>>());
        assert_eq!(pool.alloc(8), Err(PoolError::OutOfMemory));
        assert_eq!(pool.stats().slots[0].fails, 1);

        pool.free(40).expect("释放 40");
        assert_eq!(pool.alloc(8), Ok(40));
        pool.free(0).expect("释放 0");
        assert_eq!(pool.alloc(8), Ok(0));
    }

    #[test]
    fn test_large_span_and_mixing() {
        let mut pool = make_pool(16384, 4096);
        let large = pool.alloc(5000).expect("分配大对象");
        let small = pool.alloc(8).expect("分配小对象");
        let single = pool.alloc(4096).expect("分配整页");
        assert_eq!((large, small, single), (0, 8192, 12288));
        let stats = pool.stats();
        assert_eq!(stats.bytes_used, 8192 + 8 + 4096);
        assert_eq!(stats.pages_free, 0);

        pool.free(single).expect("释放整页");
        pool.free(large).expect("释放大对象");
        pool.free(small).expect("释放小对象");
        let stats = pool.stats();
        assert_eq!(stats.bytes_used, 0);
        assert_eq!(stats.pages_free, 4);
    }

    #[test]
    fn test_run_coalescing() {
        let mut pool = make_pool(32768, 4096);
        let first = pool.alloc(4096).expect("分配 1");
        let middle = pool.alloc(4096).expect("分配 2");
        let last = pool.alloc(4096).expect("分配 3");
        assert_eq!((first, middle, last), (0, 4096, 8192));

        pool.free(middle).expect("释放中段");
        assert_eq!(pool.stats().pages_free, 6);
        pool.free(first).expect("释放前段");
        assert_eq!(pool.stats().pages_free, 7);
        pool.free(last).expect("释放后段");
        assert_eq!(pool.stats().pages_free, 8);

        assert_eq!(pool.alloc(4096 * 3), Ok(0));
        pool.free(0).expect("释放三段");
        assert_eq!(pool.stats().pages_free, 8);
    }

    #[test]
    fn test_invalid_free() {
        let mut pool = make_pool(16384, 4096);
        let large = pool.alloc(6000).expect("分配大对象");
        assert_eq!(large, 0);
        assert_eq!(pool.free(4096), Err(PoolError::InvalidPointer(4096)));
        assert_eq!(pool.free(3000), Err(PoolError::InvalidPointer(3000)));
        pool.free(large).expect("释放大对象");
        assert_eq!(pool.free(large), Err(PoolError::InvalidPointer(0)));

        assert_eq!(pool.free(16384), Err(PoolError::InvalidPointer(16384)));

        let small = pool.alloc(16).expect("分配小对象");
        assert_eq!(
            pool.free(small + 8),
            Err(PoolError::InvalidPointer(small + 8))
        );
        assert_eq!(
            pool.free(small + 16),
            Err(PoolError::InvalidPointer(small + 16))
        );
        pool.free(small).expect("释放小对象");
        assert_eq!(pool.free(small), Err(PoolError::InvalidPointer(small)));
    }

    #[test]
    fn test_exhaustion() {
        let mut pool = make_pool(512, 512);
        for _ in 0..64 {
            pool.alloc(8).expect("分配");
        }
        assert_eq!(pool.alloc(8), Err(PoolError::OutOfMemory));
        assert_eq!(pool.stats().slots[0].fails, 1);

        let mut big = make_pool(4096, 4096);
        assert_eq!(big.alloc(4097), Err(PoolError::OutOfMemory));
        assert_eq!(big.stats().bytes_used, 0);
    }

    #[test]
    fn test_zeroed_read_write() {
        let mut pool = make_pool(4096, 4096);
        let offset = pool.alloc(100).expect("分配");
        pool.write(offset, b"abc").expect("写入");
        assert_eq!(pool.read(offset, 3).expect("读取"), b"abc".as_slice());

        let zeroed = pool.alloc_zeroed(100).expect("清零分配");
        assert_eq!(pool.read(zeroed, 100).expect("读取"), &[0u8; 100][..]);

        assert_eq!(pool.read(4090, 8), Err(PoolError::InvalidPointer(4090)));
        assert_eq!(
            pool.write(4090, b"abcdefgh"),
            Err(PoolError::InvalidPointer(4090))
        );
    }

    #[test]
    fn test_reset() {
        let mut pool = make_pool(16384, 8192);
        pool.alloc(8).expect("分配");
        pool.alloc(3000).expect("分配");
        pool.alloc(8).expect("分配");
        pool.reset();

        let stats = pool.stats();
        assert_eq!(stats.bytes_used, 0);
        assert_eq!(stats.pages_free, 2);
        for item in &stats.slots {
            assert_eq!(
                (item.slots_total, item.slots_used, item.reqs, item.fails),
                (0, 0, 0, 0)
            );
        }
        assert_eq!(pool.alloc(8), Ok(0));

        pool.reset();
        pool.reset();
        assert_eq!(pool.stats().bytes_used, 0);
    }

    #[test]
    fn test_snapshot() {
        let mut pool = make_pool(65536, 4096);
        let offsets = [
            pool.alloc(8).expect("分配"),
            pool.alloc(8).expect("分配"),
            pool.alloc(16).expect("分配"),
            pool.alloc(24).expect("分配"),
            pool.alloc(2048).expect("分配"),
            pool.alloc(2049).expect("分配"),
            pool.alloc(6000).expect("分配"),
        ];
        assert_eq!(offsets, [0, 8, 4096, 8192, 12288, 16384, 20480]);

        pool.free(offsets[0]).expect("释放");
        pool.free(offsets[1]).expect("释放");
        assert_eq!(pool.alloc(8), Ok(0));
        assert_eq!(pool.alloc(5000), Ok(28672));

        let stats = pool.stats();
        assert_eq!(stats.pages_free, 7);
        assert_eq!(stats.bytes_used, 8 + 16 + 32 + 2048 + 4096 + 8192 + 8192);
    }
}
