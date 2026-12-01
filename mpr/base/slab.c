/*
 * Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
 * SPDX-License-Identifier: MIT
 *
 * 线程安全的无锁 slab 内存池的 C11 实现: 每线程一个堆。
 *
 * 本文件是规范实现, `slab.zig` 与之逐函数对齐。结构: 每线程堆、页内自由链、页级远程释放链、按阶大对象缓存、
 * 空页回收。快路径只读写本线程的页, 跨线程释放走目标页的原子链。
 *
 * 重复释放不做检测; 非法偏移按页状态与对齐报错。`slab_reset` / `slab_stats`
 * 要求静默。
 *
 * 并发前提是「每个块只释放一次」。由此可推出: 只要还有块没回到页里 (既不在本地链也不在远程链),
 * `free_count` 就必然小于槽数; 所以「`free_count` 等于槽数」时页上没有在途的远程释放,
 * 回收不会与别的线程的 `push_remote` 重叠。
 */

#include "slab.h"

#include <stdatomic.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#if defined(_MSC_VER)
#include <intrin.h>
#include <malloc.h>
#endif

#define SLAB_NIL 0xFFFFFFFFu
/// 槽号还原的除数基数: `magic = ceil(SLAB_MAGIC_BASE / 槽宽)`, 见 `class_info_t`
#define SLAB_MAGIC_BASE (1ull << 32)

enum page_kind {
    PAGE_FREE = 0,
    PAGE_SMALL = 1,
    PAGE_LARGE = 2,
    PAGE_CONT = 3,
    PAGE_CACHED = 4
};

typedef struct page {
    uint8_t kind;
    uint8_t order;
    uint8_t slot;
    uint8_t pad0;
    atomic_uint owner;
    uint32_t free_count;
    uint32_t local_free;
    uint32_t heap_next;
    atomic_uint next;
    atomic_uint_least64_t remote_free;
    atomic_uchar large_live;
    uint32_t block_size;
    uint32_t block_slots;
    uint32_t block_mask;
    uint32_t block_magic;
    /// 同尺寸类页链的前一项; NIL 表示链头
    uint32_t class_prev;
    /// 页内还没发过的第一个槽号; 新鲜页按顺序发, 不必预先建满自由链
    uint32_t bump;
} page_t;

_Static_assert(sizeof(page_t) == 64, "page must be 64 bytes");
_Static_assert(sizeof(slab_stats_t) == 1208, "stats layout must match the Zig Stats");

typedef struct class_info {
    uint32_t size;
    uint32_t slots;
    uint32_t mask;
    uint32_t magic;
} class_info_t;

/// 堆槽: 池内的实际堆, 页链与缓存都在这里
struct heap_slot {
    struct slab_pool *pool;
    uint32_t id;
    uint32_t generation;
    uint32_t free_next;
    page_t *class_head[SLAB_MAX_CLASSES];
    uint32_t large_head[SLAB_MAX_ORDERS];
};

/// 对外的堆句柄: 领到时记下池代际, 池 `reset` 之后旧句柄据此判为过期
struct slab_heap {
    struct heap_slot *slot;
    uint32_t generation;
};

struct slab_pool {
    uint8_t *arena;
    size_t capacity;
    size_t page_size;
    /// `page_size / 2`: 不超过它就是小对象, 超过落大对象路径
    uint64_t small_limit;
    uint32_t page_count;
    uint8_t page_shift;
    uint8_t min_shift;
    uint32_t nclasses;
    uint8_t max_order;
    class_info_t classes[SLAB_MAX_CLASSES];
    uint8_t *slot_of;
    page_t *pages;
    atomic_uint_least64_t *orders;
    struct heap_slot *heaps;
    uint32_t max_heaps;
    /// 从未发过号的堆数; 堆号只增不减
    atomic_uint next_heap;
    /// 已归还的堆号组成的无锁链 (打包 `(堆号, 版本)`)
    atomic_uint_least64_t free_heaps;
    /// 池代际, `reset` 时 +1; 旧堆句柄据此判为过期
    atomic_uint generation;
    /// 当前发出去、尚未归还的堆数 (统计用)
    atomic_uint heaps_live;
};

#if defined(_MSC_VER)
#define SLAB_NOINLINE __declspec(noinline)
#elif defined(__GNUC__)
#define SLAB_NOINLINE __attribute__((noinline))
#else
#define SLAB_NOINLINE
#endif

static bool flush_large(struct heap_slot *heap);

static void *aligned_alloc_or_null(size_t alignment, size_t size) {
#if defined(_MSC_VER)
    return _aligned_malloc(size, alignment);
#else
    void *pointer = NULL;
    if (posix_memalign(&pointer, alignment, size) != 0) {
        return NULL;
    }
    return pointer;
#endif
}

static void aligned_free_or_null(void *pointer) {
#if defined(_MSC_VER)
    _aligned_free(pointer);
#else
    free(pointer);
#endif
}

static uint64_t pack_head(uint32_t index, uint32_t tag) {
    return ((uint64_t)tag << 32) | (uint64_t)index;
}

static uint32_t head_index(uint64_t value) {
    return (uint32_t)(value & 0xFFFFFFFFu);
}

static uint32_t head_tag(uint64_t value) {
    return (uint32_t)(value >> 32);
}

static unsigned ilog2_floor(uint64_t value) {
    if (value == 0) {
        return 0;
    }
#if defined(_MSC_VER)
    unsigned long index = 0;
    _BitScanReverse64(&index, value);
    return (unsigned)index;
#else
    return 63u - (unsigned)__builtin_clzll(value);
#endif
}

static unsigned ilog2_ceil(uint64_t value) {
    if (value <= 1) {
        return 0;
    }
    return ilog2_floor(value - 1) + 1;
}

static uint64_t slot_size(const struct slab_pool *pool, uint32_t slot) {
    return pool->classes[slot].size;
}

static uint64_t slots_per_page(const struct slab_pool *pool, uint32_t slot) {
    return pool->classes[slot].slots;
}

/// 请求大小所属的尺寸类
///
/// 调用方保证 `1 <= size <= page_size / 2`, 查表的桶号因此落在 `[0, page_size / 2 >> min_shift)`。
static uint32_t class_of(const struct slab_pool *pool, uint64_t size) {
    return pool->slot_of[(size - 1) >> pool->min_shift];
}

/// 建表用: 不小于 `size` 的最小的类
static uint32_t class_of_size(const class_info_t *classes, uint32_t nclasses, uint64_t size) {
    uint32_t slot = 0;
    while (slot < nclasses && classes[slot].size < size) {
        slot += 1;
    }
    return slot < nclasses ? slot : nclasses - 1;
}

static uint32_t build_classes(uint64_t page_size, unsigned page_shift, unsigned min_shift,
                              uint32_t *out) {
    uint64_t half = page_size / 2;
    uint32_t count = 0;
    if (min_shift >= 6) {
        for (unsigned shift = min_shift; shift < page_shift; shift += 1) {
            out[count] = (uint32_t)1 << shift;
            count += 1;
        }
        return count;
    }
    // 8 字节只能满足指针宽度; 16 字节以上必须按 16 的倍数分档, 否则块指针不满足
    // max_align_t(16), 放不下 long double / SSE 类型。64 以上每档本就是 16 的倍数。
    uint32_t step = (uint32_t)1 << min_shift;
    const uint32_t aligned = step < 16 ? 16 : step;
    if (aligned > step) {
        out[count] = step;
        count += 1;
    }
    for (uint32_t size = aligned; size < 64; size += 16) {
        out[count] = size;
        count += 1;
    }
    uint64_t base = 64;
    while (base <= half) {
        uint64_t inc = base / 4;
        for (unsigned index = 0; index < 4; index += 1) {
            uint64_t candidate = base + index * inc;
            if (candidate > half) {
                break;
            }
            out[count] = (uint32_t)candidate;
            count += 1;
        }
        base *= 2;
    }
    return count;
}

static atomic_uint *block_link(struct slab_pool *pool, uint32_t index) {
    return (atomic_uint *)(void *)(pool->arena + ((size_t)index << pool->min_shift));
}

static uint32_t block_index_of(const struct slab_pool *pool, uint32_t page_no, uint64_t index, uint32_t slot) {
    uint64_t offset = (uint64_t)page_no * pool->page_size + index * slot_size(pool, slot);
    return (uint32_t)(offset >> pool->min_shift);
}

static void mark_large(struct slab_pool *pool, uint32_t page_no, uint8_t order) {
    uint32_t count = (uint32_t)1 << order;
    pool->pages[page_no].kind = PAGE_LARGE;
    pool->pages[page_no].order = order;
    for (uint32_t index = 1; index < count; index += 1) {
        pool->pages[page_no + index].kind = PAGE_CONT;
    }
}

static void mark_cached(struct slab_pool *pool, uint32_t page_no, uint8_t order) {
    uint32_t count = (uint32_t)1 << order;
    for (uint32_t index = 0; index < count; index += 1) {
        pool->pages[page_no + index].kind = PAGE_CACHED;
    }
}

static void push_page(struct slab_pool *pool, uint32_t page_no, uint8_t order) {
    atomic_uint_least64_t *head = &pool->orders[order];
    page_t *page = &pool->pages[page_no];
    for (;;) {
        uint64_t value = atomic_load_explicit(head, memory_order_acquire);
        atomic_store_explicit(&page->next, (unsigned)head_index(value), memory_order_release);
        uint64_t desired = pack_head(page_no, head_tag(value) + 1u);
        if (atomic_compare_exchange_weak_explicit(head, &value, desired, memory_order_release,
                                                  memory_order_acquire)) {
            return;
        }
    }
}

static bool pop_page(struct slab_pool *pool, uint8_t order, uint32_t *out_page) {
    atomic_uint_least64_t *head = &pool->orders[order];
    for (;;) {
        uint64_t value = atomic_load_explicit(head, memory_order_acquire);
        uint32_t index = head_index(value);
        if (index == SLAB_NIL) {
            return false;
        }
        uint32_t next = atomic_load_explicit(&pool->pages[index].next, memory_order_acquire);
        uint64_t desired = pack_head(next, head_tag(value) + 1u);
        if (atomic_compare_exchange_weak_explicit(head, &value, desired, memory_order_acq_rel,
                                                  memory_order_acquire)) {
            *out_page = index;
            return true;
        }
    }
}

static bool pop_exact(struct slab_pool *pool, uint8_t order, uint32_t page_no) {
    atomic_uint_least64_t *head = &pool->orders[order];
    uint64_t value = atomic_load_explicit(head, memory_order_acquire);
    if (head_index(value) != page_no) {
        return false;
    }
    uint32_t next = atomic_load_explicit(&pool->pages[page_no].next, memory_order_acquire);
    uint64_t desired = pack_head(next, head_tag(value) + 1u);
    return atomic_compare_exchange_weak_explicit(head, &value, desired, memory_order_acq_rel,
                                                 memory_order_acquire);
}

static void free_pages(struct slab_pool *pool, uint32_t page_no, uint8_t order) {
    uint32_t current = page_no;
    uint8_t level = order;
    while (level < pool->max_order) {
        uint32_t buddy = current ^ ((uint32_t)1 << level);
        if (!pop_exact(pool, level, buddy)) {
            break;
        }
        current = current < buddy ? current : buddy;
        level += 1;
        pool->pages[current].kind = PAGE_FREE;
        pool->pages[current].order = level;
    }
    pool->pages[current].kind = PAGE_FREE;
    pool->pages[current].order = level;
    push_page(pool, current, level);
}

static int alloc_block(struct slab_pool *pool, uint8_t need_order, uint32_t *out_page) {
    for (uint8_t order = need_order; order <= pool->max_order; order += 1) {
        uint32_t page_no;
        if (!pop_page(pool, order, &page_no)) {
            continue;
        }
        uint8_t level = order;
        while (level > need_order) {
            level -= 1;
            uint32_t buddy = page_no + ((uint32_t)1 << level);
            pool->pages[buddy].kind = PAGE_FREE;
            pool->pages[buddy].order = level;
            atomic_store_explicit(&pool->pages[buddy].owner, 0, memory_order_relaxed);
            atomic_store_explicit(&pool->pages[buddy].large_live, 0, memory_order_relaxed);
            pool->pages[buddy].free_count = 0;
            push_page(pool, buddy, level);
        }
        uint32_t count = (uint32_t)1 << need_order;
        pool->pages[page_no].kind = PAGE_LARGE;
        pool->pages[page_no].order = need_order;
        atomic_store_explicit(&pool->pages[page_no].owner, 0, memory_order_relaxed);
        atomic_store_explicit(&pool->pages[page_no].large_live, 1, memory_order_relaxed);
        pool->pages[page_no].free_count = 0;
        for (uint32_t index = 1; index < count; index += 1) {
            pool->pages[page_no + index].kind = PAGE_CONT;
            atomic_store_explicit(&pool->pages[page_no + index].large_live, 0, memory_order_relaxed);
        }
        *out_page = page_no;
        return 0;
    }
    return SLAB_OUT_OF_MEMORY;
}

static void build_buddy(struct slab_pool *pool) {
    uint64_t total = pool->page_count;
    uint64_t index = 0;
    while (index < total) {
        uint64_t size = 1;
        while (index + size * 2 <= total && index % (size * 2) == 0) {
            size *= 2;
        }
        uint8_t order = (uint8_t)ilog2_floor(size);
        uint32_t page_no = (uint32_t)index;
        pool->pages[page_no].kind = PAGE_FREE;
        pool->pages[page_no].order = order;
        atomic_store_explicit(&pool->pages[page_no].owner, 0, memory_order_relaxed);
        push_page(pool, page_no, order);
        index += size;
    }
}

/// 把远程链整体收编到本地链 (仅属主调用)
///
/// 交换用的是 `acq_rel`: 它与每次 `push_remote` 的 release CAS 构成同步关系 (RMW 的释放序列
/// 覆盖之前所有压栈), 所以下方遍历时用 `relaxed` 读链指针就够了。
static void drain_remote(struct slab_pool *pool, page_t *page) {
    uint64_t old = atomic_exchange_explicit(&page->remote_free, pack_head(SLAB_NIL, 0),
                                            memory_order_acq_rel);
    uint32_t index = head_index(old);
    while (index != SLAB_NIL) {
        atomic_uint *link = block_link(pool, index);
        uint32_t next = atomic_load_explicit(link, memory_order_relaxed);
        atomic_store_explicit(link, page->local_free, memory_order_relaxed);
        page->local_free = index;
        page->free_count += 1;
        index = next;
    }
}

static void push_remote(struct slab_pool *pool, page_t *page, uint32_t index) {
    atomic_uint *link = block_link(pool, index);
    for (;;) {
        uint64_t value = atomic_load_explicit(&page->remote_free, memory_order_acquire);
        atomic_store_explicit(link, head_index(value), memory_order_release);
        uint64_t desired = pack_head(index, head_tag(value) + 1u);
        if (atomic_compare_exchange_weak_explicit(&page->remote_free, &value, desired,
                                                  memory_order_release, memory_order_acquire)) {
            return;
        }
    }
}

static uint64_t remote_len(struct slab_pool *pool, const page_t *page) {
    uint64_t count = 0;
    uint32_t index = head_index(atomic_load_explicit(&page->remote_free, memory_order_relaxed));
    while (index != SLAB_NIL) {
        count += 1;
        const atomic_uint *link =
            (const atomic_uint *)(const void *)(pool->arena + ((size_t)index << pool->min_shift));
        index = atomic_load_explicit(link, memory_order_relaxed);
    }
    return count;
}

/// 把页挂到尺寸类链头 (仅属主调用)
static void link_class_head(struct heap_slot *heap, uint32_t slot, uint32_t page_no) {
    page_t *page = &heap->pool->pages[page_no];
    page_t *head = heap->class_head[slot];
    page->class_prev = SLAB_NIL;
    page->heap_next = head == NULL ? SLAB_NIL : (uint32_t)(head - heap->pool->pages);
    if (head != NULL) {
        head->class_prev = page_no;
    }
    heap->class_head[slot] = page;
}

/// 把页从尺寸类链上摘下来 (仅属主调用; 双向链, O(1))
static void unlink_class_page(struct heap_slot *heap, uint32_t slot, uint32_t page_no) {
    page_t *page = &heap->pool->pages[page_no];
    if (page->class_prev == SLAB_NIL) {
        heap->class_head[slot] =
            page->heap_next == SLAB_NIL ? NULL : &heap->pool->pages[page->heap_next];
    } else {
        heap->pool->pages[page->class_prev].heap_next = page->heap_next;
    }
    if (page->heap_next != SLAB_NIL) {
        heap->pool->pages[page->heap_next].class_prev = page->class_prev;
    }
    page->class_prev = SLAB_NIL;
    page->heap_next = SLAB_NIL;
}

static void bind_page(struct slab_pool *pool, uint32_t page_no, uint32_t slot, uint32_t heap_id) {
    page_t *page = &pool->pages[page_no];
    class_info_t info = pool->classes[slot];
    page->kind = PAGE_SMALL;
    page->order = 0;
    page->slot = (uint8_t)slot;
    page->free_count = info.slots;
    page->heap_next = SLAB_NIL;
    page->class_prev = SLAB_NIL;
    atomic_store_explicit(&page->remote_free, pack_head(SLAB_NIL, 0), memory_order_relaxed);
    atomic_store_explicit(&page->large_live, 0, memory_order_relaxed);
    page->block_size = info.size;
    page->block_slots = info.slots;
    page->block_mask = info.mask;
    page->block_magic = info.magic;

    // 新鲜页整页都是空的: 用 bump 顺序发, 不发一个不写一块, 绑页因此是 O(1)
    page->local_free = SLAB_NIL;
    page->bump = 0;
    atomic_store_explicit(&page->owner, heap_id + 1u, memory_order_release);
}

static void release_page(struct slab_pool *pool, uint32_t page_no) {
    page_t *page = &pool->pages[page_no];
    atomic_store_explicit(&page->owner, 0, memory_order_release);
    page->kind = PAGE_FREE;
    page->order = 0;
    page->slot = 0;
    page->free_count = 0;
    page->local_free = SLAB_NIL;
    page->heap_next = SLAB_NIL;
    page->class_prev = SLAB_NIL;
    page->bump = 0;
    page->block_size = 0;
    page->block_slots = 0;
    page->block_mask = 0;
    page->block_magic = 0;
    atomic_store_explicit(&page->remote_free, pack_head(SLAB_NIL, 0), memory_order_relaxed);
    atomic_store_explicit(&page->large_live, 0, memory_order_relaxed);
    push_page(pool, page_no, 0);
}

static uint64_t adopt_large(struct heap_slot *heap, uint32_t page_no, uint8_t order) {
    struct slab_pool *pool = heap->pool;
    mark_large(pool, page_no, order);
    page_t *page = &pool->pages[page_no];
    atomic_store_explicit(&page->owner, heap->id + 1u, memory_order_release);
    atomic_store_explicit(&page->large_live, 1, memory_order_relaxed);
    page->heap_next = SLAB_NIL;
    return (uint64_t)page_no * pool->page_size;
}

static int heap_alloc_large(struct heap_slot *heap, uint64_t size, uint64_t *out_offset) {
    struct slab_pool *pool = heap->pool;
    uint64_t pages_needed = (size + pool->page_size - 1) >> pool->page_shift;
    uint8_t order = (uint8_t)ilog2_ceil(pages_needed);
    if (heap->large_head[order] != SLAB_NIL) {
        uint32_t page_no = heap->large_head[order];
        page_t *page = &pool->pages[page_no];
        heap->large_head[order] = page->heap_next;
        page->heap_next = SLAB_NIL;
        mark_large(pool, page_no, order);
        atomic_store_explicit(&page->large_live, 1, memory_order_relaxed);
        *out_offset = (uint64_t)page_no * pool->page_size;
        return SLAB_OK;
    }
    uint32_t page_no;
    int status = alloc_block(pool, order, &page_no);
    if (status != 0) {
        if (!flush_large(heap)) {
            return status;
        }
        status = alloc_block(pool, order, &page_no);
        if (status != 0) {
            return status;
        }
    }
    *out_offset = adopt_large(heap, page_no, order);
    return SLAB_OK;
}

static bool flush_large(struct heap_slot *heap) {
    struct slab_pool *pool = heap->pool;
    bool flushed = false;
    for (uint32_t level = 0; level < SLAB_MAX_ORDERS; level += 1) {
        while (heap->large_head[level] != SLAB_NIL) {
            uint32_t page_no = heap->large_head[level];
            heap->large_head[level] = pool->pages[page_no].heap_next;
            pool->pages[page_no].heap_next = SLAB_NIL;
            atomic_store_explicit(&pool->pages[page_no].owner, 0, memory_order_relaxed);
            free_pages(pool, page_no, (uint8_t)level);
            flushed = true;
        }
    }
    return flushed;
}

static int heap_free_large(struct heap_slot *heap, uint64_t offset, uint32_t page_no) {
    struct slab_pool *pool = heap->pool;
    if ((offset & (pool->page_size - 1)) != 0) {
        return SLAB_INVALID_POINTER;
    }
    page_t *page = &pool->pages[page_no];
    uint8_t order = page->order;
    uint32_t block_pages = (uint32_t)1 << order;
    if ((page_no & (block_pages - 1)) != 0) {
        return SLAB_INVALID_POINTER;
    }
    if (atomic_exchange_explicit(&page->large_live, 0, memory_order_acq_rel) == 0) {
        return SLAB_ALREADY_FREED;
    }
    mark_cached(pool, page_no, order);
    if (atomic_load_explicit(&page->owner, memory_order_acquire) != heap->id + 1u) {
        atomic_store_explicit(&page->owner, 0, memory_order_release);
        free_pages(pool, page_no, order);
        return SLAB_OK;
    }

    uint32_t current = page_no;
    uint8_t level = order;
    while (level < pool->max_order) {
        uint32_t buddy = current ^ ((uint32_t)1 << level);
        if (heap->large_head[level] != buddy) {
            break;
        }
        heap->large_head[level] = pool->pages[buddy].heap_next;
        current = current < buddy ? current : buddy;
        level += 1;
        pool->pages[current].kind = PAGE_CACHED;
        pool->pages[current].order = level;
    }
    pool->pages[current].kind = PAGE_CACHED;
    pool->pages[current].order = level;
    pool->pages[current].heap_next = heap->large_head[level];
    heap->large_head[level] = current;
    return SLAB_OK;
}

static bool reclaim_empty(struct heap_slot *heap) {
    struct slab_pool *pool = heap->pool;
    // 兜底: 有些页是收编远程链时才变空的, 没有进过空闲栈
    for (uint32_t slot = 0; slot < pool->nclasses; slot += 1) {
        page_t *page = heap->class_head[slot];
        uint64_t per = slots_per_page(pool, slot);
        while (page != NULL) {
            drain_remote(pool, page);
            // 槽数等于空闲数 => 该页没有在分配方手里的块, 也就没有在途的远程释放:
            // 块还在别人手上时, free_count 必然小于槽数 (见文件头的并发前提)。
            if ((uint64_t)page->free_count == per) {
                const uint32_t current = (uint32_t)(page - pool->pages);
                unlink_class_page(heap, slot, current);
                release_page(pool, current);
                return true;
            }
            page = page->heap_next == SLAB_NIL ? NULL : &pool->pages[page->heap_next];
        }
    }
    return false;
}

/// 分配慢路径: 页内没有现成块、要收编远程链、要发新鲜槽, 或者要新页
static SLAB_NOINLINE int heap_alloc_slow(struct heap_slot *heap, uint32_t slot,
                                         uint64_t *out_offset) {
    struct slab_pool *pool = heap->pool;
    uint64_t per = slots_per_page(pool, slot);
    for (;;) {
        page_t *page = heap->class_head[slot];
        while (page != NULL) {
            if (page->local_free == SLAB_NIL && (uint64_t)page->free_count < per) {
                drain_remote(pool, page);
            }
            uint32_t index = SLAB_NIL;
            if (page->local_free != SLAB_NIL) {
                index = page->local_free;
                page->local_free = atomic_load_explicit(block_link(pool, index), memory_order_relaxed);
            } else if (page->bump < page->block_slots) {
                // 新鲜槽: 顺序发, 不需要预先建链
                index = block_index_of(pool, (uint32_t)(page - pool->pages), page->bump, slot);
                page->bump += 1;
            }
            if (index != SLAB_NIL) {
                page->free_count -= 1;
                // 用过的页移到链头: 双向链, O(1)
                if (page->class_prev != SLAB_NIL) {
                    const uint32_t current = (uint32_t)(page - pool->pages);
                    unlink_class_page(heap, slot, current);
                    link_class_head(heap, slot, current);
                }
                *out_offset = (uint64_t)index << pool->min_shift;
                return SLAB_OK;
            }
            page = page->heap_next == SLAB_NIL ? NULL : &pool->pages[page->heap_next];
        }

        uint32_t page_no;
        int status = alloc_block(pool, 0, &page_no);
        if (status != 0) {
            if (flush_large(heap) || reclaim_empty(heap)) {
                continue;
            }
            return status;
        }
        bind_page(pool, page_no, slot, heap->id);
        link_class_head(heap, slot, page_no);
    }
}

/// 尺寸越界与大对象: 都落在慢路径, 不进热路径的栈帧
static SLAB_NOINLINE int heap_alloc_wide(struct heap_slot *heap, uint64_t size,
                                         uint64_t *out_offset) {
    struct slab_pool *pool = heap->pool;
    if (size == 0 || size > pool->capacity) {
        return SLAB_INVALID_SIZE;
    }
    return heap_alloc_large(heap, size, out_offset);
}

/// 把刚用过的页挪到尺寸类链头 (双向链, O(1)); 只有链头之外的页才需要
static SLAB_NOINLINE void move_page_to_head(struct heap_slot *heap, uint32_t slot, page_t *page) {
    const uint32_t page_no = (uint32_t)(page - heap->pool->pages);
    unlink_class_page(heap, slot, page_no);
    link_class_head(heap, slot, page_no);
}

static int heap_alloc(struct heap_slot *heap, uint64_t size, uint64_t *out_offset) {
    struct slab_pool *pool = heap->pool;
    // `size - 1` 让 size == 0 自动落进慢路径, 热路径只剩一次比较
    if (size - 1 >= pool->small_limit) {
        return heap_alloc_wide(heap, size, out_offset);
    }
    uint32_t slot = class_of(pool, size);
    page_t *page = heap->class_head[slot];
    if (page != NULL) {
        uint32_t index = page->local_free;
        if (index != SLAB_NIL) {
            const uint64_t offset = (uint64_t)index << pool->min_shift;
            page->local_free = atomic_load_explicit(block_link(pool, index), memory_order_relaxed);
            page->free_count -= 1;
            if (page->class_prev != SLAB_NIL) {
                move_page_to_head(heap, slot, page);
            }
            *out_offset = offset;
            return SLAB_OK;
        }
    }
    return heap_alloc_slow(heap, slot, out_offset);
}

slab_pool *slab_new(uint64_t capacity, uint64_t page_size, uint32_t min_shift, uint32_t max_heaps,
                          int *out_code) {
    if (out_code != NULL) {
        *out_code = SLAB_OK;
    }
    if (page_size < 512 || page_size > 65536 || (page_size & (page_size - 1)) != 0) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_SIZE;
        }
        return NULL;
    }
    unsigned page_shift = ilog2_floor(page_size);
    if (min_shift < 3 || min_shift >= page_shift) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_SIZE;
        }
        return NULL;
    }
    if (capacity == 0 || capacity % page_size != 0 || max_heaps == 0) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_SIZE;
        }
        return NULL;
    }
    uint64_t page_count = capacity / page_size;
    if (page_count > UINT32_MAX || (capacity >> min_shift) >= UINT32_MAX) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_SIZE;
        }
        return NULL;
    }
    uint32_t sizes[SLAB_MAX_CLASSES];
    class_info_t classes[SLAB_MAX_CLASSES];
    uint32_t nclasses = build_classes(page_size, page_shift, min_shift, sizes);
    if (nclasses == 0) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_SIZE;
        }
        return NULL;
    }
    for (uint32_t slot = 0; slot < nclasses; slot += 1) {
        uint64_t size = sizes[slot];
        classes[slot].size = (uint32_t)size;
        classes[slot].slots = (uint32_t)(page_size / size);
        classes[slot].mask = (size & (size - 1)) == 0 ? (uint32_t)(size - 1) : 0;
        classes[slot].magic = (uint32_t)((SLAB_MAGIC_BASE + size - 1) / size);
    }

    struct slab_pool *pool = (struct slab_pool *)calloc(1, sizeof(*pool));
    if (pool == NULL) {
        if (out_code != NULL) {
            *out_code = SLAB_OUT_OF_MEMORY;
        }
        return NULL;
    }
    pool->capacity = (size_t)capacity;
    pool->page_size = (size_t)page_size;
    pool->page_count = (uint32_t)page_count;
    pool->page_shift = (uint8_t)page_shift;
    pool->small_limit = (uint64_t)1 << (page_shift - 1);
    pool->min_shift = (uint8_t)min_shift;
    pool->nclasses = nclasses;
    pool->max_order = (uint8_t)ilog2_floor(page_count);
    for (uint32_t slot = 0; slot < nclasses; slot += 1) {
        pool->classes[slot] = classes[slot];
    }
    pool->max_heaps = max_heaps;
    atomic_init(&pool->next_heap, 0);
    atomic_init(&pool->free_heaps, pack_head(SLAB_NIL, 0));
    atomic_init(&pool->generation, 1);
    atomic_init(&pool->heaps_live, 0);

    pool->arena = (uint8_t *)aligned_alloc_or_null(65536, (size_t)capacity);
    pool->pages = (page_t *)aligned_alloc_or_null(64, (size_t)page_count * sizeof(page_t));
    pool->orders =
        (atomic_uint_least64_t *)calloc((size_t)pool->max_order + 1, sizeof(atomic_uint_least64_t));
    pool->heaps = (struct heap_slot *)calloc(max_heaps, sizeof(struct heap_slot));
    size_t buckets = (size_t)(page_size / 2) >> min_shift;
    pool->slot_of = (uint8_t *)calloc(buckets, sizeof(uint8_t));
    if (pool->arena == NULL || pool->pages == NULL || pool->orders == NULL || pool->heaps == NULL ||
        pool->slot_of == NULL) {
        slab_destroy(pool);
        if (out_code != NULL) {
            *out_code = SLAB_OUT_OF_MEMORY;
        }
        return NULL;
    }
    for (uint32_t index = 0; index <= pool->max_order; index += 1) {
        atomic_init(&pool->orders[index], pack_head(SLAB_NIL, 0));
    }
    for (size_t bucket = 0; bucket < buckets; bucket += 1) {
        pool->slot_of[bucket] = (uint8_t)class_of_size(pool->classes, nclasses, (bucket + 1) << min_shift);
    }
    for (uint32_t index = 0; index < pool->page_count; index += 1) {
        atomic_init(&pool->pages[index].owner, 0);
        atomic_init(&pool->pages[index].next, SLAB_NIL);
        atomic_init(&pool->pages[index].remote_free, pack_head(SLAB_NIL, 0));
        atomic_init(&pool->pages[index].large_live, 0);
    }
    slab_reset(pool);
    return pool;
}

void slab_destroy(slab_pool *pool) {
    if (pool == NULL) {
        return;
    }
    aligned_free_or_null(pool->arena);
    aligned_free_or_null(pool->pages);
    free((void *)pool->orders);
    free(pool->heaps);
    free(pool->slot_of);
    free(pool);
}

/// 归还堆槽: 下次领用时优先复用, 页链一并复用
static void release_heap(struct slab_pool *pool, struct heap_slot *slot) {
    const uint32_t index = slot->id;
    for (;;) {
        uint64_t value = atomic_load_explicit(&pool->free_heaps, memory_order_acquire);
        slot->free_next = head_index(value);
        uint64_t desired = pack_head(index, head_tag(value) + 1u);
        if (atomic_compare_exchange_weak_explicit(&pool->free_heaps, &value, desired, memory_order_release,
                                                  memory_order_acquire)) {
            atomic_fetch_sub_explicit(&pool->heaps_live, 1, memory_order_relaxed);
            return;
        }
    }
}

/// 领一个堆槽: 先弹释放链, 空了再发新号
static struct heap_slot *acquire_heap(struct slab_pool *pool) {
    const uint32_t generation = atomic_load_explicit(&pool->generation, memory_order_acquire);
    for (;;) {
        uint64_t value = atomic_load_explicit(&pool->free_heaps, memory_order_acquire);
        uint32_t index = head_index(value);
        if (index == SLAB_NIL) {
            break;
        }
        struct heap_slot *slot = &pool->heaps[index];
        uint64_t desired = pack_head(slot->free_next, head_tag(value) + 1u);
        if (atomic_compare_exchange_weak_explicit(&pool->free_heaps, &value, desired, memory_order_acq_rel,
                                                  memory_order_acquire)) {
            slot->pool = pool;
            slot->id = index;
            slot->generation = generation;
            atomic_fetch_add_explicit(&pool->heaps_live, 1, memory_order_relaxed);
            return slot;
        }
    }

    uint32_t id = atomic_fetch_add_explicit(&pool->next_heap, 1, memory_order_relaxed);
    if (id >= pool->max_heaps) {
        return NULL;
    }
    struct heap_slot *slot = &pool->heaps[id];
    slot->pool = pool;
    slot->id = id;
    slot->generation = generation;
    slot->free_next = SLAB_NIL;
    for (uint32_t class = 0; class < SLAB_MAX_CLASSES; class += 1) {
        slot->class_head[class] = NULL;
    }
    for (uint32_t level = 0; level < SLAB_MAX_ORDERS; level += 1) {
        slot->large_head[level] = SLAB_NIL;
    }
    atomic_fetch_add_explicit(&pool->heaps_live, 1, memory_order_relaxed);
    return slot;
}

slab_heap *slab_heap_new(slab_pool *pool, int *out_code) {
    if (out_code != NULL) {
        *out_code = SLAB_OK;
    }
    if (pool == NULL) {
        if (out_code != NULL) {
            *out_code = SLAB_INVALID_HANDLE;
        }
        return NULL;
    }
    struct heap_slot *slot = acquire_heap(pool);
    if (slot == NULL) {
        if (out_code != NULL) {
            *out_code = SLAB_NO_HEAP;
        }
        return NULL;
    }
    slab_heap *handle = (slab_heap *)calloc(1, sizeof(slab_heap));
    if (handle == NULL) {
        release_heap(pool, slot);
        if (out_code != NULL) {
            *out_code = SLAB_OUT_OF_MEMORY;
        }
        return NULL;
    }
    handle->slot = slot;
    handle->generation = slot->generation;
    return handle;
}

void slab_heap_destroy(slab_heap *handle) {
    if (handle == NULL) {
        return;
    }
    struct heap_slot *slot = handle->slot;
    if (slot != NULL && handle->generation == slot->generation) {
        release_heap(slot->pool, slot);
    }
    free(handle);
}

int slab_heap_alloc(slab_heap *handle, uint64_t size, uint64_t *out_offset) {
    if (handle == NULL || out_offset == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    if (handle->generation != handle->slot->generation) {
        return SLAB_STALE_HEAP;
    }
    return heap_alloc(handle->slot, size, out_offset);
}

int slab_heap_alloc_zeroed(slab_heap *handle, uint64_t size, uint64_t *out_offset) {
    if (handle == NULL || out_offset == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    if (handle->generation != handle->slot->generation) {
        return SLAB_STALE_HEAP;
    }
    int status = heap_alloc(handle->slot, size, out_offset);
    if (status != SLAB_OK) {
        return status;
    }
    memset(handle->slot->pool->arena + (size_t)*out_offset, 0, (size_t)size);
    return SLAB_OK;
}

int slab_heap_free(slab_heap *handle, uint64_t offset) {
    if (handle == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    if (handle->generation != handle->slot->generation) {
        return SLAB_STALE_HEAP;
    }
    struct heap_slot *heap = handle->slot;
    struct slab_pool *pool = heap->pool;
    if (offset >= pool->capacity) {
        return SLAB_INVALID_POINTER;
    }
    uint32_t page_no = (uint32_t)(offset >> pool->page_shift);
    page_t *page = &pool->pages[page_no];
    if (page->kind == PAGE_CONT) {
        return SLAB_INVALID_POINTER;
    }
    if (page->kind == PAGE_LARGE) {
        return heap_free_large(heap, offset, page_no);
    }
    if (page->kind == PAGE_FREE || page->kind == PAGE_CACHED) {
        return SLAB_ALREADY_FREED;
    }
    uint32_t owner = atomic_load_explicit(&page->owner, memory_order_acquire);
    if (owner == 0) {
        return SLAB_ALREADY_FREED;
    }
    uint64_t in_page = offset & (pool->page_size - 1);
    if (page->block_mask != 0) {
        if ((in_page & page->block_mask) != 0) {
            return SLAB_INVALID_POINTER;
        }
    } else {
        uint64_t cell = (in_page * page->block_magic) >> 32;
        if (cell * page->block_size != in_page || cell >= page->block_slots) {
            return SLAB_INVALID_POINTER;
        }
    }
    uint32_t index = (uint32_t)(offset >> pool->min_shift);
    if (owner != heap->id + 1u) {
        push_remote(pool, page, index);
        return SLAB_OK;
    }
    atomic_uint *link = block_link(pool, index);
    atomic_store_explicit(link, page->local_free, memory_order_relaxed);
    page->local_free = index;
    page->free_count += 1;
    return SLAB_OK;
}

int slab_reset(slab_pool *pool) {
    if (pool == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    for (uint32_t index = 0; index < pool->page_count; index += 1) {
        page_t *page = &pool->pages[index];
        page->kind = PAGE_FREE;
        page->order = 0;
        page->slot = 0;
        page->free_count = 0;
        page->local_free = SLAB_NIL;
        page->heap_next = SLAB_NIL;
        page->block_size = 0;
        page->block_slots = 0;
        page->block_mask = 0;
        page->block_magic = 0;
        atomic_store_explicit(&page->owner, 0, memory_order_relaxed);
        atomic_store_explicit(&page->next, SLAB_NIL, memory_order_relaxed);
        atomic_store_explicit(&page->remote_free, pack_head(SLAB_NIL, 0), memory_order_relaxed);
        atomic_store_explicit(&page->large_live, 0, memory_order_relaxed);
    }
    for (uint32_t id = 0; id < pool->max_heaps; id += 1) {
        // 代际清零: 旧句柄据此判为过期, 领用时再写回当前代际
        pool->heaps[id].generation = 0;
        for (uint32_t slot = 0; slot < SLAB_MAX_CLASSES; slot += 1) {
            pool->heaps[id].class_head[slot] = NULL;
        }
        for (uint32_t level = 0; level < SLAB_MAX_ORDERS; level += 1) {
            pool->heaps[id].large_head[level] = SLAB_NIL;
        }
    }
    for (uint32_t index = 0; index <= pool->max_order; index += 1) {
        atomic_store_explicit(&pool->orders[index], pack_head(SLAB_NIL, 0), memory_order_relaxed);
    }
    // 所有堆回到释放链; 代际 +1 让旧的堆句柄失效, 由调用方重新领
    atomic_fetch_add_explicit(&pool->generation, 1, memory_order_acq_rel);
    uint32_t head = SLAB_NIL;
    for (uint32_t index = pool->max_heaps; index > 0; index -= 1) {
        pool->heaps[index - 1].free_next = head;
        head = index - 1;
    }
    atomic_store_explicit(&pool->free_heaps, pack_head(head, 0), memory_order_release);
    atomic_store_explicit(&pool->next_heap, pool->max_heaps, memory_order_relaxed);
    atomic_store_explicit(&pool->heaps_live, 0, memory_order_relaxed);
    build_buddy(pool);
    return SLAB_OK;
}

static int check_range(const struct slab_pool *pool, uint64_t offset, uint64_t len) {
    if (offset > pool->capacity || len > pool->capacity - (size_t)offset) {
        return SLAB_INVALID_POINTER;
    }
    return SLAB_OK;
}

int slab_write(slab_pool *pool, uint64_t offset, const void *src, uint64_t len) {
    if (pool == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    int status = check_range(pool, offset, len);
    if (status != SLAB_OK) {
        return status;
    }
    if (len != 0) {
        memcpy(pool->arena + (size_t)offset, src, (size_t)len);
    }
    return SLAB_OK;
}

int slab_read(slab_pool *pool, uint64_t offset, void *dst, uint64_t len) {
    if (pool == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    int status = check_range(pool, offset, len);
    if (status != SLAB_OK) {
        return status;
    }
    if (len != 0) {
        memcpy(dst, pool->arena + (size_t)offset, (size_t)len);
    }
    return SLAB_OK;
}

int slab_stats(slab_pool *pool, slab_stats_t *out) {
    if (pool == NULL || out == NULL) {
        return SLAB_INVALID_HANDLE;
    }
    memset(out, 0, sizeof(*out));
    out->capacity = pool->capacity;
    out->page_size = pool->page_size;
    out->pages_total = pool->page_count;

    uint64_t assigned_pages = 0;
    uint64_t bytes_used = 0;
    for (uint32_t index = 0; index < pool->page_count; index += 1) {
        page_t *page = &pool->pages[index];
        if (page->kind == PAGE_SMALL) {
            uint32_t slot = page->slot;
            uint64_t per = slots_per_page(pool, slot);
            uint64_t free_blocks = (uint64_t)page->free_count + remote_len(pool, page);
            uint64_t used = per - free_blocks;
            out->class_used[slot] += used;
            out->class_total[slot] += per;
            bytes_used += used * slot_size(pool, slot);
            assigned_pages += 1;
        } else if (page->kind == PAGE_LARGE) {
            uint64_t block_pages = (uint64_t)1 << page->order;
            bytes_used += block_pages * pool->page_size;
            assigned_pages += block_pages;
        }
    }
    out->nclasses = pool->nclasses;
    for (uint32_t slot = 0; slot < pool->nclasses; slot += 1) {
        out->class_size[slot] = slot_size(pool, slot);
    }
    out->pages_free = (uint32_t)((uint64_t)pool->page_count - assigned_pages);
    out->bytes_used = bytes_used;
    out->bytes_free = pool->capacity - bytes_used;
    out->heaps_used = atomic_load_explicit(&pool->heaps_live, memory_order_relaxed);
    out->heaps_total = pool->max_heaps;
    return SLAB_OK;
}
