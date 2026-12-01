// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 线程安全的无锁 slab 内存池: 每线程一个堆 + 页内自由链 + 页级远程释放链。
//! 语义以 C11 的 `slab.c` 为准, 本文件与之逐函数对齐; 两边的行为由 `slab_test.py` 的差分用例约束。
//!
//! 结构:
//!
//! - **每线程堆** (`Heap`): 每个线程从池里领一个堆, 快路径只碰自己的页与自由链, 不做原子操作;
//! - **页内自由链**: 一页只服务一个尺寸类, 空闲块用块首 4 字节串成链, 分配弹头、释放压头;
//! - **远程释放**: 非属主线程释放时, 把块压到目标页的原子链 (`remote_free`), 属主下次扫到该页时
//!   一次性收编到本地链;
//! - **空页回收**: 空闲块数等于槽数、且没有空闲页时才还回 buddy, 可再绑定到任意尺寸类;
//! - **大对象**: buddy, 页数向上取整到 2 的幂, 释放时与同阶栈顶的伙伴合并。
//!
//! 快路径没有全局自由链、没有位图、没有互斥锁。重复释放不做检测,
//! 非法偏移会按页状态与对齐报错。`reset` / `stats` 要求静默。
//!
//! 并发前提是「每个块只释放一次」。由此可推出: 只要还有块没回到页里 (既不在本地链也不在远程链),
//! `free_count` 就必然小于槽数; 所以「`free_count` 等于槽数」时页上没有在途的远程释放,
//! 回收不会与别的线程的 `pushRemote` 重叠。

const std = @import("std");

/// 页大小的允许范围
pub const min_page_size: usize = 512;
pub const max_page_size: usize = 65536;
/// 最小槽的位移下限
pub const min_shift_floor: u6 = 3;
/// 尺寸类上限 (页大小 65536、最小槽 8 时共 44 类)
pub const max_classes: usize = 48;
/// 默认线程堆上限
pub const default_max_heaps: u32 = 64;
/// buddy 阶上限 (64 位页号最多 32 阶)
pub const max_orders: usize = 33;

comptime {
    // 64 KiB 页 + 8 字节最小槽时阶梯共 44 档, 表必须容得下
    if (max_classes < 44) @compileError("max_classes 不足以容纳最大页的密集分档");
}

/// 建池参数
pub const Options = struct {
    page_size: usize = 65536,
    min_shift: u6 = min_shift_floor,
    max_heaps: u32 = default_max_heaps,
};

/// 请求大小在尺寸类表里的下标 (建表用)
fn classOfSize(sizes: []const Class, size: usize) usize {
    var slot: usize = 0;
    while (slot < sizes.len and sizes[slot].size < size) : (slot += 1) {}
    return @min(slot, sizes.len - 1);
}

/// 建尺寸类表, 返回类数
///
/// `1 << min_shift` 到 64 字节按最小槽等距分档, 64 字节以上每个 2 的幂区间再分 4 档
/// (步长为区间的 1/4), 相邻档位最大约 1.25 倍, 最末一档是 `page_size / 2`。
fn buildClasses(page_size: usize, page_shift: u6, min_shift: u6, out: *[max_classes]u32) usize {
    const half = page_size / 2;
    var count: usize = 0;
    if (min_shift >= 6) {
        var shift = min_shift;
        while (shift < page_shift) : (shift += 1) {
            out[count] = @as(u32, 1) << @intCast(shift);
            count += 1;
        }
        return count;
    }

    const step: u32 = @as(u32, 1) << @intCast(min_shift);
    var size: u32 = step;
    while (size < 64) : (size += step) {
        out[count] = size;
        count += 1;
    }
    var base: u32 = 64;
    while (base <= half) {
        const inc = base / 4;
        var index: u32 = 0;
        while (index < 4) : (index += 1) {
            const candidate = base + index * inc;
            if (candidate > half) {
                break;
            }
            out[count] = candidate;
            count += 1;
        }
        base *= 2;
    }
    return count;
}

/// 池的错误
pub const Error = error{
    /// 参数非法
    InvalidSize,
    /// 偏移越界、错对齐, 或指向续页 / 已回收的页
    InvalidPointer,
    /// 该块所在页已回收
    AlreadyFreed,
    /// 没有足够的连续空间
    OutOfMemory,
    /// 线程堆已用完
    NoHeap,
};

/// 自由链、页链的哨兵
const NIL: u32 = std.math.maxInt(u32);

/// 页的状态
const PageKind = enum(u8) {
    /// 在 buddy 里 (空闲)
    free = 0,
    /// 已绑定线程堆的槽位页
    small = 1,
    /// 大对象块的头页
    large = 2,
    /// 大对象块的续页
    cont = 3,
    /// 线程堆内缓存的大对象块 (不在 buddy 里)
    cached = 4,
};

const Page = extern struct {
    kind: PageKind = .free,
    /// buddy 阶 (free / large 有效)
    order: u8 = 0,
    /// 尺寸类 (small 有效)
    slot: u8 = 0,
    /// 是否已在整页空闲栈上 (防止重复入栈成环)
    in_empty: u8 = 0,
    /// 属主线程堆 + 1; 0 表示未绑定
    owner: std.atomic.Value(u32) = std.atomic.Value(u32).init(0),
    /// 页内空闲块数 (仅属主读写; small 有效)
    free_count: u32 = 0,
    /// 页内自由链头 (仅属主读写)
    local_free: u32 = NIL,
    /// 远程释放链头 (打包 `(块号, 版本)`)
    remote_free: std.atomic.Value(u64) = std.atomic.Value(u64).init(packHead(NIL, 0)),
    /// 同尺寸类的堆内页链 (仅属主读写)
    heap_next: u32 = NIL,
    /// buddy / 全局页链的下一块
    next: std.atomic.Value(u32) = std.atomic.Value(u32).init(NIL),
    /// 大对象块是否在账 (large 有效)
    large_live: std.atomic.Value(u8) = std.atomic.Value(u8).init(0),
    /// 本页槽宽 (small 有效)
    block_size: u32 = 0,
    /// 本页的槽数 (small 有效)
    block_slots: u32 = 0,
    /// 槽宽是 2 的幂时为 `block_size - 1`, 否则为 0
    block_mask: u32 = 0,
    /// 槽宽不是 2 的幂时用于还原槽号
    block_magic: u32 = 0,
    /// 同尺寸类页链的前一项; NIL 表示链头
    class_prev: u32 = NIL,
    /// 整页空闲栈的下一项
    empty_next: u32 = NIL,
    /// 页内还没发过的第一个槽号; 新鲜页按顺序发, 不必预先建满自由链
    bump: u32 = 0,
};

comptime {
    if (@sizeOf(Page) != 64) @compileError("Page 必须是 64 字节, 避免相邻线程的页共享缓存行");
}

/// 整池的统计快照; 字段布局供 C ABI 直接复用
pub const Stats = extern struct {
    capacity: u64,
    page_size: u64,
    pages_total: u32,
    pages_free: u32,
    bytes_used: u64,
    bytes_free: u64,
    nclasses: u32,
    heaps_used: u32,
    heaps_total: u32,
    reserved: u32,
    class_size: [max_classes]u64,
    class_total: [max_classes]u64,
    class_used: [max_classes]u64,
};

/// 尺寸类的元数据, 16 字节, 同一页的分配/释放只读这一条
const Class = extern struct {
    /// 槽宽 (字节)
    size: u32,
    /// 一页的槽数
    slots: u32,
    /// 槽宽是 2 的幂时为 `size - 1`, 否则为 0
    mask: u32,
    /// 槽宽不是 2 的幂时用于还原槽号: `ceil(2^32 / size)`
    magic: u32,
};

/// 线程堆: 每个线程领一个, 快路径只碰这里与自己的页
pub const Heap = struct {
    pool: *Pool,
    id: u32,
    /// 领到时的池代际; 池 `reset` 后旧句柄据此判为过期
    generation: u32,
    /// 归还后在释放链上的下一项
    free_next: u32,
    /// 各尺寸类当前可用的页链头 (仅属主读写)
    class_head: [max_classes]u32,
    /// 各尺寸类的「整页空闲」栈, 回收时 O(1) 弹出
    empty_head: [max_classes]u32,
    /// 各阶大对象块的本地缓存链头 (仅属主读写)
    large_head: [max_orders]u32,

    /// 分配 `size` 字节, 返回池内字节偏移
    pub fn alloc(self: *Heap, size: usize) Error!u64 {
        const pool = self.pool;
        if (size == 0 or size > pool.capacity) {
            return error.InvalidSize;
        }
        if (size > (@as(usize, 1) << (pool.page_shift - 1))) {
            return self.allocLarge(size);
        }

        const slot = pool.classOf(size);
        const per = pool.slotsPerPage(slot);
        while (true) {
            var current = self.class_head[slot];
            while (current != NIL) {
                const page = &pool.pages[current];
                if (page.local_free == NIL and @as(u64, page.free_count) < per) {
                    pool.drainRemote(page);
                }
                var index: u32 = NIL;
                if (page.local_free != NIL) {
                    index = page.local_free;
                    page.local_free = pool.blockPtr(index).load(.monotonic);
                } else if (page.bump < page.block_slots) {
                    // 新鲜槽: 顺序发, 不需要预先建链
                    index = pool.blockIndexOf(current, page.bump, slot);
                    page.bump += 1;
                }
                if (index != NIL) {
                    page.free_count -= 1;
                    // 用过的页移到链头: 双向链, O(1)
                    if (page.class_prev != NIL) {
                        self.unlinkClassPage(slot, current);
                        self.linkClassHead(slot, current);
                    }
                    return @as(u64, index) << pool.min_shift;
                }
                current = page.heap_next;
            }

            const page_no = pool.allocPages(1) catch |err| {
                if (err == error.OutOfMemory) {
                    if (self.flushLarge()) continue;
                    if (self.reclaimEmpty()) continue;
                }
                return err;
            };
            pool.bindPage(page_no, slot, self.id);
            self.linkClassHead(slot, page_no);
        }
    }

    /// 把页挂到尺寸类链头 (仅属主调用)
    fn linkClassHead(self: *Heap, slot: usize, page_no: u32) void {
        const pool = self.pool;
        const page = &pool.pages[page_no];
        page.class_prev = NIL;
        page.heap_next = self.class_head[slot];
        if (self.class_head[slot] != NIL) {
            pool.pages[self.class_head[slot]].class_prev = page_no;
        }
        self.class_head[slot] = page_no;
    }

    /// 把页从尺寸类链上摘下来 (仅属主调用; 双向链, O(1))
    fn unlinkClassPage(self: *Heap, slot: usize, page_no: u32) void {
        const pool = self.pool;
        const page = &pool.pages[page_no];
        if (page.class_prev == NIL) {
            self.class_head[slot] = page.heap_next;
        } else {
            pool.pages[page.class_prev].heap_next = page.heap_next;
        }
        if (page.heap_next != NIL) {
            pool.pages[page.heap_next].class_prev = page.class_prev;
        }
        page.class_prev = NIL;
        page.heap_next = NIL;
    }

    /// 把刚变空的页压入整页空闲栈; 重复入栈会成环, 用 `in_empty` 挡掉
    fn pushEmptyPage(self: *Heap, slot: usize, page_no: u32) void {
        const page = &self.pool.pages[page_no];
        if (page.in_empty != 0) {
            return;
        }
        page.in_empty = 1;
        page.empty_next = self.empty_head[slot];
        self.empty_head[slot] = page_no;
    }

    /// 从整页空闲栈取一页仍为空闲的页 (回收用); 空栈或都已过期返回 null
    fn popEmptyPage(self: *Heap, slot: usize) ?u32 {
        const pool = self.pool;
        const per = pool.slotsPerPage(slot);
        while (self.empty_head[slot] != NIL) {
            const page_no = self.empty_head[slot];
            const page = &pool.pages[page_no];
            self.empty_head[slot] = page.empty_next;
            page.empty_next = NIL;
            page.in_empty = 0;
            if (page.kind == .small and page.slot == slot and
                page.owner.load(.monotonic) == self.id + 1 and @as(u64, page.free_count) == per)
            {
                return page_no;
            }
        }
        return null;
    }

    /// 分配 `size` 字节并把该区段清零
    pub fn allocZeroed(self: *Heap, size: usize) Error!u64 {
        const offset = try self.alloc(size);
        const start: usize = @intCast(offset);
        @memset(self.pool.arena[start..][0..size], 0);
        return offset;
    }

    /// 释放分配返回的偏移; 非属主线程的释放走目标页的远程链
    pub fn free(self: *Heap, offset: u64) Error!void {
        const pool = self.pool;
        if (offset >= pool.capacity) {
            return error.InvalidPointer;
        }
        const page_no: u32 = @intCast(offset >> pool.page_shift);
        const page = &pool.pages[page_no];
        switch (page.kind) {
            .cont => return error.InvalidPointer,
            .large => {
                self.freeLarge(offset, page_no) catch |err| return err;
                return;
            },
            .free, .cached => return error.AlreadyFreed,
            .small => {},
        }

        const owner = page.owner.load(.acquire);
        if (owner == 0) {
            return error.AlreadyFreed;
        }
        const in_page = offset & (pool.page_size - 1);
        if (page.block_mask != 0 and (in_page & page.block_mask) != 0) {
            std.debug.print("BADFREE page={d} kind={any} slot={d} size={d} free={d} bump={d} key={d} off={d}\n", .{ page_no, page.kind, page.slot, page.block_size, page.free_count, page.bump, owner, offset });
        }
        if (page.block_mask != 0) {
            if (in_page & page.block_mask != 0) {
                return error.InvalidPointer;
            }
        } else {
            const cell = (in_page * page.block_magic) >> 32;
            if (cell * page.block_size != in_page or cell >= page.block_slots) {
                return error.InvalidPointer;
            }
        }
        const index: u32 = @intCast(offset >> pool.min_shift);

        if (owner == self.id + 1) {
            const link = pool.blockPtr(index);
            link.store(page.local_free, .monotonic);
            page.local_free = index;
            page.free_count += 1;
            // 整页变空: 只在「整页空闲」栈上记个号, 页仍留在类链里可以继续发;
            // 回收时按这个号 O(1) 找到它并摘链
            if (@as(u64, page.free_count) == page.block_slots and false) {
                self.pushEmptyPage(page.slot, page_no);
            }
        } else {
            pool.pushRemote(page, index);
        }
    }

    /// 分配大于半页的对象: 先取本堆的同阶缓存, 缓存空时才从全局 buddy 取一块
    fn allocLarge(self: *Heap, size: usize) Error!u64 {
        const pool = self.pool;
        const pages_needed = (@as(u64, size) + pool.page_size - 1) >> pool.page_shift;
        const order: u8 = @intCast(std.math.log2_int_ceil(u64, pages_needed));
        if (self.large_head[order] != NIL) {
            const page_no = self.large_head[order];
            const page = &pool.pages[page_no];
            self.large_head[order] = page.heap_next;
            page.heap_next = NIL;
            pool.markLarge(page_no, order);
            page.large_live.store(1, .monotonic);
            return @as(u64, page_no) * pool.page_size;
        }
        const page_no = pool.allocBlock(order) catch |err| {
            if (err == error.OutOfMemory and self.flushLarge()) {
                const retry = pool.allocBlock(order) catch return error.OutOfMemory;
                return self.adoptLarge(retry, order);
            }
            return err;
        };
        return self.adoptLarge(page_no, order);
    }

    /// 把从全局取到的大对象块登记到本堆
    fn adoptLarge(self: *Heap, page_no: u32, order: u8) u64 {
        self.pool.markLarge(page_no, order);
        const page = &self.pool.pages[page_no];
        page.owner.store(self.id + 1, .release);
        page.large_live.store(1, .monotonic);
        page.heap_next = NIL;
        return @as(u64, page_no) * self.pool.page_size;
    }

    /// 释放大对象: 属主进本地缓存, 非属主还回全局 buddy
    fn freeLarge(self: *Heap, offset: u64, page_no: u32) Error!void {
        const pool = self.pool;
        if ((offset & (pool.page_size - 1)) != 0) {
            return error.InvalidPointer;
        }
        const page = &pool.pages[page_no];
        const order = page.order;
        const block_pages = @as(u32, 1) << @intCast(order);
        if ((page_no & (block_pages - 1)) != 0) {
            return error.InvalidPointer;
        }
        if (page.large_live.swap(0, .acq_rel) == 0) {
            return error.AlreadyFreed;
        }
        pool.markCached(page_no, order);
        if (page.owner.load(.acquire) != self.id + 1) {
            page.owner.store(0, .release);
            pool.freePages(page_no, order);
            return;
        }

        var current = page_no;
        var level = order;
        while (level < pool.max_order) {
            const buddy = current ^ (@as(u32, 1) << @intCast(level));
            if (self.large_head[level] != buddy) {
                break;
            }
            self.large_head[level] = pool.pages[buddy].heap_next;
            current = @min(current, buddy);
            level += 1;
            pool.pages[current].kind = .cached;
            pool.pages[current].order = @intCast(level);
        }
        pool.pages[current].kind = .cached;
        pool.pages[current].order = @intCast(level);
        pool.pages[current].heap_next = self.large_head[level];
        self.large_head[level] = current;
    }

    /// 把本堆缓存的大对象块全部还回全局 buddy; 返回是否有块被还回
    fn flushLarge(self: *Heap) bool {
        var flushed = false;
        for (0..max_orders) |level| {
            while (self.large_head[level] != NIL) {
                const page_no = self.large_head[level];
                self.large_head[level] = self.pool.pages[page_no].heap_next;
                self.pool.pages[page_no].heap_next = NIL;
                self.pool.pages[page_no].owner.store(0, .monotonic);
                self.pool.freePages(page_no, @intCast(level));
                flushed = true;
            }
        }
        return flushed;
    }

    /// 从本堆任一尺寸类回收一页没有活块的页; 仅在没有空闲页时调用
    fn reclaimEmpty(self: *Heap) bool {
        // 快路径: 整页空闲栈上直接弹一页, 与页链长度无关
        for (0..self.pool.nclasses) |slot| {
            if (self.popEmptyPage(slot)) |page_no| {
                self.pool.releasePage(page_no);
                return true;
            }
        }

        // 兜底: 有些页是收编远程链时才变空的, 没有进过空闲栈
        for (0..self.pool.nclasses) |slot| {
            var prev: u32 = NIL;
            var current = self.class_head[slot];
            while (current != NIL) {
                const page = &self.pool.pages[current];
                const per = self.pool.slotsPerPage(slot);
                self.pool.drainRemote(page);
                // 槽数等于空闲数 => 该页没有在分配方手里的块, 也就没有在途的远程释放
                if (page.free_count == per) {
                    self.unlinkClassPage(slot, current);
                    self.pool.releasePage(current);
                    return true;
                }
                prev = current;
                current = page.heap_next;
            }
        }
        return false;
    }
};

/// 无锁并发 slab 内存池
pub const Pool = struct {
    allocator: std.mem.Allocator,
    capacity: usize,
    page_size: usize,
    page_count: u32,
    page_shift: u6,
    min_shift: u6,
    nclasses: usize,
    max_order: u8,
    /// 各尺寸类的元数据
    classes: [max_classes]Class,
    /// 按 `(size - 1) >> min_shift` 查尺寸类, 省掉分配路径上的算术分支
    slot_of: []u8,
    arena: []align(max_page_size) u8,
    pages: []align(64) Page,
    orders: []std.atomic.Value(u64),
    heaps: []Heap,
    /// 从未发过号的堆数; 堆号只增不减
    next_heap: std.atomic.Value(u32),
    /// 已归还的堆号组成的无锁链 (打包 `(堆号, 版本)`)
    free_heaps: std.atomic.Value(u64),
    /// 池代际, `reset` 时 +1; 旧堆句柄据此判为过期
    generation: std.atomic.Value(u32),
    /// 当前发出去、尚未归还的堆数 (统计用)
    heaps_live: std.atomic.Value(u32),

    /// 建池
    ///
    /// `capacity` 必须是 `page_size` 的正整数倍; `page_size` 为 512..65536 的 2 的幂;
    /// `min_shift` 为 3..`page_size` 的对数减一; `max_heaps` 是本池能领出的线程堆上限。
    pub fn init(allocator: std.mem.Allocator, capacity: usize, options: Options) Error!Pool {
        const page_size = options.page_size;
        const min_shift = options.min_shift;
        if (page_size < min_page_size or page_size > max_page_size or !std.math.isPowerOfTwo(page_size)) {
            return error.InvalidSize;
        }
        const page_shift: u6 = @intCast(std.math.log2_int(usize, page_size));
        if (min_shift < min_shift_floor or min_shift >= page_shift) {
            return error.InvalidSize;
        }
        if (capacity == 0 or capacity % page_size != 0) {
            return error.InvalidSize;
        }
        if (options.max_heaps == 0) {
            return error.InvalidSize;
        }
        const page_count_usize = capacity / page_size;
        if (page_count_usize > std.math.maxInt(u32)) {
            return error.InvalidSize;
        }
        if ((capacity >> min_shift) >= std.math.maxInt(u32)) {
            return error.InvalidSize;
        }
        var sizes: [max_classes]u32 = undefined;
        const nclasses = buildClasses(page_size, page_shift, min_shift, &sizes);
        if (nclasses == 0) {
            return error.InvalidSize;
        }
        var classes: [max_classes]Class = undefined;
        for (0..nclasses) |index| {
            const size: u32 = sizes[index];
            classes[index] = .{
                .size = size,
                .slots = @intCast(page_size / size),
                .mask = if (std.math.isPowerOfTwo(size)) size - 1 else 0,
                .magic = @intCast(((@as(u64, 1) << 32) + size - 1) / size),
            };
        }
        const page_count: u32 = @intCast(page_count_usize);
        const max_order: u8 = @intCast(std.math.log2_int(u32, page_count));

        const arena = try allocator.alignedAlloc(u8, std.mem.Alignment.fromByteUnits(max_page_size), capacity);
        errdefer allocator.free(arena);
        const pages = try allocator.alignedAlloc(Page, std.mem.Alignment.fromByteUnits(64), page_count_usize);
        errdefer allocator.free(pages);
        const orders = try allocator.alloc(std.atomic.Value(u64), @as(usize, max_order) + 1);
        errdefer allocator.free(orders);
        const heaps = try allocator.alloc(Heap, options.max_heaps);
        errdefer allocator.free(heaps);
        const slot_of = try allocator.alloc(u8, (page_size / 2) >> min_shift);
        errdefer allocator.free(slot_of);

        var pool: Pool = .{
            .allocator = allocator,
            .capacity = capacity,
            .page_size = page_size,
            .page_count = page_count,
            .page_shift = page_shift,
            .min_shift = min_shift,
            .nclasses = nclasses,
            .max_order = max_order,
            .classes = classes,
            .slot_of = slot_of,
            .arena = arena,
            .pages = pages,
            .orders = orders,
            .heaps = heaps,
            .next_heap = std.atomic.Value(u32).init(0),
            .free_heaps = std.atomic.Value(u64).init(packHead(NIL, 0)),
            .generation = std.atomic.Value(u32).init(1),
            .heaps_live = std.atomic.Value(u32).init(0),
        };
        for (slot_of, 0..) |*slot, bucket| {
            const size = (bucket + 1) << min_shift;
            slot.* = @intCast(classOfSize(classes[0..nclasses], size));
        }
        pool.reset();
        return pool;
    }

    /// 销毁池; 调用前必须没有未释放的分配, 且没有并发调用
    pub fn deinit(self: *Pool) void {
        self.allocator.free(self.arena);
        self.allocator.free(self.pages);
        self.allocator.free(self.orders);
        self.allocator.free(self.heaps);
        self.allocator.free(self.slot_of);
    }

    /// 领一个线程堆; 优先复用已归还的, 全部在用且发号到顶时返回 `error.NoHeap`
    pub fn acquireHeap(self: *Pool) Error!*Heap {
        const generation = self.generation.load(.acquire);
        while (true) {
            const value = self.free_heaps.load(.acquire);
            const head = unpackHead(value);
            if (head.index == NIL) {
                break;
            }
            const heap = &self.heaps[head.index];
            if (self.free_heaps.cmpxchgWeak(value, packHead(heap.free_next, head.tag +% 1), .acq_rel, .acquire) == null) {
                // 复用: 页链与大对象缓存都留着, 新属主直接接着用
                heap.pool = self;
                heap.id = head.index;
                heap.generation = generation;
                _ = self.heaps_live.fetchAdd(1, .monotonic);
                return heap;
            }
        }

        const id = self.next_heap.fetchAdd(1, .monotonic);
        if (id >= self.heaps.len) {
            return error.NoHeap;
        }
        const heap = &self.heaps[id];
        heap.pool = self;
        heap.id = id;
        heap.generation = generation;
        heap.free_next = NIL;
        for (&heap.class_head) |*head| {
            head.* = NIL;
        }
        for (&heap.empty_head) |*head| {
            head.* = NIL;
        }
        for (&heap.large_head) |*head| {
            head.* = NIL;
        }
        _ = self.heaps_live.fetchAdd(1, .monotonic);
        return heap;
    }

    /// 归还线程堆; 下次 `acquireHeap` 会优先复用它, 页链一并复用
    pub fn releaseHeap(self: *Pool, heap: *Heap) void {
        const index = heap.id;
        while (true) {
            const value = self.free_heaps.load(.acquire);
            const head = unpackHead(value);
            heap.free_next = head.index;
            if (self.free_heaps.cmpxchgWeak(value, packHead(index, head.tag +% 1), .release, .acquire) == null) {
                _ = self.heaps_live.fetchSub(1, .monotonic);
                return;
            }
        }
    }

    /// 释放全池并重建 buddy; 调用期间不能有并发的分配或释放, 可重复调用
    pub fn reset(self: *Pool) void {
        for (self.pages) |*page| {
            page.kind = .free;
            page.order = 0;
            page.slot = 0;
            page.owner.store(0, .monotonic);
            page.free_count = 0;
            page.large_live.store(0, .monotonic);
            page.block_size = 0;
            page.block_slots = 0;
            page.block_mask = 0;
            page.block_magic = 0;
            page.local_free = NIL;
            page.remote_free.store(packHead(NIL, 0), .monotonic);
            page.heap_next = NIL;
            page.next.store(NIL, .monotonic);
        }
        for (self.heaps) |*heap| {
            // 代际清零: 旧句柄据此判为过期, 领用时再写回当前代际
            heap.generation = 0;
            for (&heap.class_head) |*head| {
                head.* = NIL;
            }
            for (&heap.empty_head) |*head| {
                head.* = NIL;
            }
            for (&heap.large_head) |*head| {
                head.* = NIL;
            }
        }
        for (self.orders) |*head| {
            head.store(packHead(NIL, 0), .monotonic);
        }
        // 所有堆回到释放链; 代际 +1 让旧的堆句柄失效, 由调用方重新领
        _ = self.generation.fetchAdd(1, .acq_rel);
        var head_index: u32 = NIL;
        var index = self.heaps.len;
        while (index > 0) {
            index -= 1;
            self.heaps[index].free_next = head_index;
            head_index = @intCast(index);
        }
        self.free_heaps.store(packHead(head_index, 0), .release);
        self.next_heap.store(@intCast(self.heaps.len), .monotonic);
        self.heaps_live.store(0, .monotonic);
        self.buildBuddy();
    }

    /// 把 `data` 写到池内 `offset` 处
    pub fn write(self: *Pool, offset: u64, data: []const u8) Error!void {
        try self.checkRange(offset, data.len);
        const start: usize = @intCast(offset);
        @memcpy(self.arena[start..][0..data.len], data);
    }

    /// 从池内 `offset` 处读 `out.len` 字节
    pub fn read(self: *const Pool, offset: u64, out: []u8) Error!void {
        try self.checkRange(offset, out.len);
        const start: usize = @intCast(offset);
        @memcpy(out, self.arena[start..][0..out.len]);
    }

    /// 取统计快照; 调用期间必须没有并发的分配或释放
    pub fn stats(self: *const Pool) Stats {
        var out = std.mem.zeroes(Stats);
        out.capacity = self.capacity;
        out.page_size = self.page_size;
        out.pages_total = self.page_count;

        var assigned_pages: u64 = 0;
        var bytes_used: u64 = 0;
        for (self.pages) |page| {
            switch (page.kind) {
                .small => {
                    const slot: usize = page.slot;
                    const per = self.slotsPerPage(slot);
                    const free = @as(u64, page.free_count) + self.remoteLen(&page);
                    const used = per - free;
                    out.class_used[slot] += used;
                    out.class_total[slot] += per;
                    bytes_used += used * self.slotSize(slot);
                    assigned_pages += 1;
                },
                .large => {
                    const block_pages = @as(u64, 1) << @intCast(page.order);
                    bytes_used += block_pages * self.page_size;
                    assigned_pages += block_pages;
                },
                else => {},
            }
        }
        out.nclasses = @intCast(self.nclasses);
        for (0..self.nclasses) |slot| {
            out.class_size[slot] = self.slotSize(slot);
        }
        out.pages_free = @intCast(@as(u64, self.page_count) - assigned_pages);
        out.bytes_used = bytes_used;
        out.bytes_free = self.capacity - bytes_used;
        out.heaps_used = self.heaps_live.load(.monotonic);
        out.heaps_total = @intCast(self.heaps.len);
        return out;
    }

    /// 第 `slot` 类的槽宽
    fn slotSize(self: *const Pool, slot: usize) u64 {
        return self.classes[slot].size;
    }

    /// 第 `slot` 类一页的槽数
    fn slotsPerPage(self: *const Pool, slot: usize) u64 {
        return self.classes[slot].slots;
    }

    /// 请求大小所属的尺寸类
    fn classOf(self: *const Pool, size: usize) usize {
        return self.slot_of[(size - 1) >> self.min_shift];
    }

    /// 页内第 `index` 个槽的全局块号
    fn blockIndexOf(self: *const Pool, page_no: u32, index: u64, slot: usize) u32 {
        const offset = @as(u64, page_no) * self.page_size + index * self.slotSize(slot);
        return @intCast(offset >> self.min_shift);
    }

    /// 块号对应的自由链节点
    fn blockPtr(self: *Pool, index: u32) *std.atomic.Value(u32) {
        const offset = @as(usize, index) << self.min_shift;
        return @ptrCast(@alignCast(self.arena.ptr + offset));
    }

    /// 把一页绑定到线程堆的尺寸类: 建满页的本地自由链, 最后发布属主
    fn bindPage(self: *Pool, page_no: u32, slot: usize, heap_id: u32) void {
        const page = &self.pages[page_no];
        const class = self.classes[slot];
        page.kind = .small;
        page.order = 0;
        page.slot = @intCast(slot);
        page.remote_free.store(packHead(NIL, 0), .monotonic);
        page.heap_next = NIL;
        page.class_prev = NIL;
        page.empty_next = NIL;
        page.in_empty = 0;
        page.large_live.store(0, .monotonic);
        page.block_size = class.size;
        page.block_slots = class.slots;
        page.block_mask = class.mask;
        page.block_magic = class.magic;

        // 新鲜页整页都是空的: 用 bump 顺序发, 绑页因此是 O(1)
        page.free_count = class.slots;
        page.local_free = NIL;
        page.bump = 0;
        page.owner.store(heap_id + 1, .release);
    }

    /// 把空页还回 buddy
    fn releasePage(self: *Pool, page_no: u32) void {
        const page = &self.pages[page_no];
        page.owner.store(0, .release);
        page.kind = .free;
        page.order = 0;
        page.slot = 0;
        page.free_count = 0;
        page.large_live.store(0, .monotonic);
        page.local_free = NIL;
        page.heap_next = NIL;
        page.class_prev = NIL;
        page.empty_next = NIL;
        page.in_empty = 0;
        page.bump = 0;
        page.remote_free.store(packHead(NIL, 0), .monotonic);
        self.pushPage(page_no, 0);
    }

    /// 远程链上的块数; 仅静默时调用 (统计用)
    fn remoteLen(self: *const Pool, page: *const Page) u64 {
        var count: u64 = 0;
        var index = unpackHead(page.remote_free.load(.monotonic)).index;
        while (index != NIL) {
            count += 1;
            const offset = @as(usize, index) << self.min_shift;
            const link: *const std.atomic.Value(u32) = @ptrCast(@alignCast(self.arena.ptr + offset));
            index = link.load(.monotonic);
        }
        return count;
    }

    /// 把远程链整体收编到本地链 (仅属主调用)
    ///
    /// 交换用 `acq_rel`: 它与每次 `pushRemote` 的 release CAS 构成同步关系 (RMW 的释放序列覆盖
    /// 之前的压栈), 所以下面遍历时用 `monotonic` 读链指针就够了。
    fn drainRemote(self: *Pool, page: *Page) void {
        const old = page.remote_free.swap(
            packHead(NIL, unpackHead(page.remote_free.load(.monotonic)).tag +% 1),
            .acq_rel,
        );
        var index = unpackHead(old).index;
        while (index != NIL) {
            const link = self.blockPtr(index);
            const next = link.load(.monotonic);
            link.store(page.local_free, .monotonic);
            page.local_free = index;
            page.free_count += 1;
            index = next;
        }
    }

    /// 把块压入目标页的远程链
    fn pushRemote(self: *Pool, page: *Page, index: u32) void {
        const link = self.blockPtr(index);
        while (true) {
            const value = page.remote_free.load(.acquire);
            const current = unpackHead(value);
            link.store(current.index, .release);
            if (page.remote_free.cmpxchgWeak(value, packHead(index, current.tag +% 1), .release, .acquire) == null) {
                return;
            }
        }
    }

    /// 从 buddy 取 `pages_needed` 个连续页, 返回块首页号
    fn allocPages(self: *Pool, pages_needed: u64) Error!u32 {
        const need_order: u8 = @intCast(std.math.log2_int_ceil(u64, pages_needed));
        return self.allocBlock(need_order);
    }

    /// 从 buddy 取一个 `need_order` 阶的块, 必要时从高阶拆分
    fn allocBlock(self: *Pool, need_order: u8) Error!u32 {
        var order: u8 = need_order;
        while (order <= self.max_order) : (order += 1) {
            const page_no = self.popPage(order) orelse continue;
            var level = order;
            while (level > need_order) {
                level -= 1;
                const buddy = page_no + (@as(u32, 1) << @intCast(level));
                self.pages[buddy].kind = .free;
                self.pages[buddy].order = level;
                self.pages[buddy].owner.store(0, .monotonic);
                self.pages[buddy].large_live.store(0, .monotonic);
                self.pages[buddy].free_count = 0;
                self.pushPage(buddy, level);
            }
            const count = @as(u32, 1) << @intCast(need_order);
            self.pages[page_no].kind = .large;
            self.pages[page_no].order = need_order;
            self.pages[page_no].large_live.store(1, .monotonic);
            self.pages[page_no].free_count = 0;
            var index: u32 = 1;
            while (index < count) : (index += 1) {
                self.pages[page_no + index].kind = .cont;
                self.pages[page_no + index].large_live.store(0, .monotonic);
            }
            return page_no;
        }
        return error.OutOfMemory;
    }

    /// 标记一个已分配的大对象块 (头页 large, 续页 cont)
    fn markLarge(self: *Pool, page_no: u32, order: u8) void {
        const count = @as(u32, 1) << @intCast(order);
        self.pages[page_no].kind = .large;
        self.pages[page_no].order = order;
        var index: u32 = 1;
        while (index < count) : (index += 1) {
            self.pages[page_no + index].kind = .cont;
        }
    }

    /// 标记一个空闲的大对象块 (整块 cached)
    fn markCached(self: *Pool, page_no: u32, order: u8) void {
        const count = @as(u32, 1) << @intCast(order);
        var index: u32 = 0;
        while (index < count) : (index += 1) {
            self.pages[page_no + index].kind = .cached;
        }
    }

    /// 把块还回 buddy, 与位于同阶栈顶的伙伴逐层合并
    fn freePages(self: *Pool, page_no: u32, order: u8) void {
        var current = page_no;
        var level = order;
        while (level < self.max_order) {
            const buddy = current ^ (@as(u32, 1) << @intCast(level));
            if (!self.popExact(level, buddy)) {
                break;
            }
            current = @min(current, buddy);
            level += 1;
            self.pages[current].kind = .free;
            self.pages[current].order = level;
        }
        self.pages[current].kind = .free;
        self.pages[current].order = level;
        self.pushPage(current, level);
    }

    /// 弹出指定阶的链头
    fn popPage(self: *Pool, order: u8) ?u32 {
        const head = &self.orders[order];
        while (true) {
            const value = head.load(.acquire);
            const current = unpackHead(value);
            if (current.index == NIL) {
                return null;
            }
            const next = self.pages[current.index].next.load(.acquire);
            if (head.cmpxchgWeak(value, packHead(next, current.tag +% 1), .acq_rel, .acquire)) |_| {
                continue;
            }
            return current.index;
        }
    }

    /// 把页压入指定阶
    fn pushPage(self: *Pool, page_no: u32, order: u8) void {
        const head = &self.orders[order];
        const page = &self.pages[page_no];
        while (true) {
            const value = head.load(.acquire);
            const current = unpackHead(value);
            page.next.store(current.index, .release);
            if (head.cmpxchgWeak(value, packHead(page_no, current.tag +% 1), .release, .acquire)) |_| {
                continue;
            }
            return;
        }
    }

    /// 仅当 `page_no` 位于该阶链头时弹出
    fn popExact(self: *Pool, order: u8, page_no: u32) bool {
        const head = &self.orders[order];
        const value = head.load(.acquire);
        const current = unpackHead(value);
        if (current.index != page_no) {
            return false;
        }
        const next = self.pages[page_no].next.load(.acquire);
        return head.cmpxchgWeak(value, packHead(next, current.tag +% 1), .acq_rel, .acquire) == null;
    }

    /// 把页数拆成若干个对齐的 2 的幂块压入各阶
    fn buildBuddy(self: *Pool) void {
        const total: u64 = self.page_count;
        var index: u64 = 0;
        while (index < total) {
            var size: u64 = 1;
            while (index + size * 2 <= total and index % (size * 2) == 0) {
                size *= 2;
            }
            const order: u8 = @intCast(std.math.log2_int(u64, size));
            const page_no: u32 = @intCast(index);
            self.pages[page_no].kind = .free;
            self.pages[page_no].order = order;
            self.pushPage(page_no, order);
            index += size;
        }
    }

    /// 校验 `[offset, offset + len)` 落在池内
    fn checkRange(self: *const Pool, offset: u64, len: usize) Error!void {
        if (offset > self.capacity) {
            return error.InvalidPointer;
        }
        const start: usize = @intCast(offset);
        if (len > self.capacity - start) {
            return error.InvalidPointer;
        }
    }
};

/// 自由链头的打包/拆包: 低 32 位块号, 高 32 位版本
fn packHead(index: u32, tag: u32) u64 {
    return (@as(u64, tag) << 32) | @as(u64, index);
}

const Head = struct { index: u32, tag: u32 };

fn unpackHead(value: u64) Head {
    return .{ .index = @truncate(value), .tag = @truncate(value >> 32) };
}

// ---- C ABI: 供 Python ctypes 调用 ----

/// 句柄, 不透明
pub const Handle = struct { pool: Pool };

/// 堆句柄: 领到时记下池代际, 池 `reset` 之后旧句柄据此判为过期
pub const HeapHandle = struct { heap: *Heap, generation: u32 };

/// 错误码: 0 成功, 1 参数非法, 2 偏移非法, 3 已释放, 4 池耗尽, 5 句柄或指针为空,
/// 6 线程堆用完, 7 堆句柄已过期 (池已 reset, 需要重新领)
fn codeOf(err: Error) c_int {
    return switch (err) {
        error.InvalidSize => 1,
        error.InvalidPointer => 2,
        error.AlreadyFreed => 3,
        error.OutOfMemory => 4,
        error.NoHeap => 6,
    };
}

pub export fn slab_new(
    capacity: u64,
    page_size: u64,
    min_shift: u32,
    max_heaps: u32,
    out_code: *c_int,
) ?*Handle {
    out_code.* = 0;
    if (capacity > std.math.maxInt(usize) or page_size > std.math.maxInt(usize) or min_shift > 31) {
        out_code.* = 1;
        return null;
    }
    const allocator = std.heap.c_allocator;
    const handle = allocator.create(Handle) catch {
        out_code.* = 4;
        return null;
    };
    handle.* = .{ .pool = Pool.init(allocator, @intCast(capacity), .{
        .page_size = @intCast(page_size),
        .min_shift = @intCast(min_shift),
        .max_heaps = max_heaps,
    }) catch |err| {
        allocator.destroy(handle);
        out_code.* = codeOf(err);
        return null;
    } };
    return handle;
}

pub export fn slab_destroy(handle: ?*Handle) void {
    const self = handle orelse return;
    const allocator = self.pool.allocator;
    self.pool.deinit();
    allocator.destroy(self);
}

pub export fn slab_heap_new(handle: ?*Handle, out_code: *c_int) ?*HeapHandle {
    const self = handle orelse {
        out_code.* = 5;
        return null;
    };
    const heap = self.pool.acquireHeap() catch |err| {
        out_code.* = codeOf(err);
        return null;
    };
    const token = std.heap.c_allocator.create(HeapHandle) catch {
        self.pool.releaseHeap(heap);
        out_code.* = 4;
        return null;
    };
    token.* = .{ .heap = heap, .generation = heap.generation };
    out_code.* = 0;
    return token;
}

pub export fn slab_heap_destroy(token: ?*HeapHandle) void {
    const self = token orelse return;
    // 代际一致的才归还; 过期句柄对应的堆已经由 `reset` 收回
    if (self.generation == self.heap.generation) {
        self.heap.pool.releaseHeap(self.heap);
    }
    std.heap.c_allocator.destroy(self);
}

pub export fn slab_heap_alloc(handle: ?*HeapHandle, size: u64, out_offset: *u64) c_int {
    const token = handle orelse return 5;
    if (token.generation != token.heap.generation) return 7;
    const self = token.heap;
    if (size > std.math.maxInt(usize)) {
        return 1;
    }
    const offset = self.alloc(@intCast(size)) catch |err| return codeOf(err);
    out_offset.* = offset;
    return 0;
}

pub export fn slab_heap_alloc_zeroed(handle: ?*HeapHandle, size: u64, out_offset: *u64) c_int {
    const token = handle orelse return 5;
    if (token.generation != token.heap.generation) return 7;
    const self = token.heap;
    if (size > std.math.maxInt(usize)) {
        return 1;
    }
    const offset = self.allocZeroed(@intCast(size)) catch |err| return codeOf(err);
    out_offset.* = offset;
    return 0;
}

pub export fn slab_heap_free(handle: ?*HeapHandle, offset: u64) c_int {
    const token = handle orelse return 5;
    if (token.generation != token.heap.generation) return 7;
    const self = token.heap;
    self.free(offset) catch |err| return codeOf(err);
    return 0;
}

pub export fn slab_reset(handle: ?*Handle) c_int {
    const self = handle orelse return 5;
    self.pool.reset();
    return 0;
}

pub export fn slab_write(handle: ?*Handle, offset: u64, src: ?[*]const u8, len: u64) c_int {
    const self = handle orelse return 5;
    if (len > std.math.maxInt(usize)) {
        return 2;
    }
    const length: usize = @intCast(len);
    const pointer = src orelse return if (length == 0) 0 else 5;
    self.pool.write(offset, pointer[0..length]) catch |err| return codeOf(err);
    return 0;
}

pub export fn slab_read(handle: ?*Handle, offset: u64, dst: ?[*]u8, len: u64) c_int {
    const self = handle orelse return 5;
    if (len > std.math.maxInt(usize)) {
        return 2;
    }
    const length: usize = @intCast(len);
    const pointer = dst orelse return if (length == 0) 0 else 5;
    self.pool.read(offset, pointer[0..length]) catch |err| return codeOf(err);
    return 0;
}

pub export fn slab_stats(handle: ?*Handle, out: *Stats) c_int {
    const self = handle orelse return 5;
    out.* = self.pool.stats();
    return 0;
}
