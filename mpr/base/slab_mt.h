/*
 * Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
 * SPDX-License-Identifier: MIT
 *
 * 每线程堆 slab 内存池的 C11 接口。
 *
 * 语义与 `slab_mt.zig` 相同: 每个线程从池里领一个堆, 分配/释放只碰自己的页内自由链;
 * 跨线程释放压到目标页的远程链, 由属主收编; 大对象按阶缓存在线程堆里; 空页在无空闲页时
 * 回收进 buddy。错误码与 Zig 侧 `codeOf` 一一对应, 统计结构布局与 `Stats` 一致。
 *
 * C 侧是独立实现, 与 Zig 动态库导出同名符号; 同一个二进制里只能链接其中一份。
 */

#ifndef FOUNDATIONS_MPR_BASE_SLAB_MT_H
#define FOUNDATIONS_MPR_BASE_SLAB_MT_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SLAB_MT_MAX_CLASSES 48u
#define SLAB_MT_MAX_ORDERS 33u

/// 建池与分配的错误码
enum {
    SLAB_MT_OK = 0,
    SLAB_MT_INVALID_SIZE = 1,
    SLAB_MT_INVALID_POINTER = 2,
    SLAB_MT_ALREADY_FREED = 3,
    SLAB_MT_OUT_OF_MEMORY = 4,
    SLAB_MT_INVALID_HANDLE = 5,
    SLAB_MT_NO_HEAP = 6,
    SLAB_MT_STALE_HEAP = 7
};

/// 池与线程堆都是不透明句柄
typedef struct slab_mt_pool slab_mt_pool;
typedef struct slab_mt_heap slab_mt_heap;

/// 整池统计; 字段布局与 Zig `Stats` 一致
typedef struct slab_mt_stats {
    uint64_t capacity;
    uint64_t page_size;
    uint32_t pages_total;
    uint32_t pages_free;
    uint64_t bytes_used;
    uint64_t bytes_free;
    uint32_t nclasses;
    uint32_t heaps_used;
    uint32_t heaps_total;
    uint32_t reserved;
    uint64_t class_size[SLAB_MT_MAX_CLASSES];
    uint64_t class_total[SLAB_MT_MAX_CLASSES];
    uint64_t class_used[SLAB_MT_MAX_CLASSES];
} slab_mt_stats_t;

/// 建池; 失败返回 NULL 并把错误码写入 `out_code`
slab_mt_pool *slab_mt_new(uint64_t capacity, uint64_t page_size, uint32_t min_shift, uint32_t max_heaps,
                          int *out_code);

/// 销毁池; 调用前必须没有未释放的分配, 且没有并发调用
void slab_mt_destroy(slab_mt_pool *pool);

/// 领一个线程堆; 用完返回 NULL 并把 `SLAB_MT_NO_HEAP` 写入 `out_code`
slab_mt_heap *slab_mt_heap_new(slab_mt_pool *pool, int *out_code);

/// 归还线程堆并释放句柄; 必须在 `slab_mt_destroy` 之前调用
void slab_mt_heap_destroy(slab_mt_heap *heap);

/// 从线程堆分配, 返回池内字节偏移
int slab_mt_heap_alloc(slab_mt_heap *heap, uint64_t size, uint64_t *out_offset);

/// 从线程堆分配并清零
int slab_mt_heap_alloc_zeroed(slab_mt_heap *heap, uint64_t size, uint64_t *out_offset);

/// 释放偏移; 可在任意线程调用
int slab_mt_heap_free(slab_mt_heap *heap, uint64_t offset);

/// 释放全池; 调用期间不能有并发的分配或释放
int slab_mt_reset(slab_mt_pool *pool);

/// 池内字节读写
int slab_mt_write(slab_mt_pool *pool, uint64_t offset, const void *src, uint64_t len);
int slab_mt_read(slab_mt_pool *pool, uint64_t offset, void *dst, uint64_t len);

/// 统计快照; 调用期间必须没有并发的分配或释放
int slab_mt_stats(slab_mt_pool *pool, slab_mt_stats_t *out);

#ifdef __cplusplus
}
#endif

#endif /* FOUNDATIONS_MPR_BASE_SLAB_MT_H */
