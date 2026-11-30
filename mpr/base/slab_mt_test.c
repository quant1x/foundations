/*
 * Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
 * SPDX-License-Identifier: MIT
 *
 * C11 版 slab_mt 的用例: 参数校验、尺寸类与对齐、页内复用、空页回收、大对象、
 * 跨线程释放、读写与统计。失败返回非零。
 */

#include <stdio.h>
#include <string.h>

#include "slab_mt.h"

static int failures = 0;

#define CHECK(condition)                                                       \
    do {                                                                       \
        if (!(condition)) {                                                    \
            fprintf(stderr, "%s:%d: check failed: %s\n", __FILE__, __LINE__, #condition); \
            failures += 1;                                                     \
        }                                                                      \
    } while (0)

static void test_reject_invalid_arguments(void) {
    int code = 0;
    CHECK(slab_mt_new(0, 65536, 3, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(4097, 65536, 3, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 1000, 3, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 256, 3, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 131072, 3, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 65536, 2, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 65536, 16, 8, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
    CHECK(slab_mt_new(65536, 65536, 3, 0, &code) == NULL && code == SLAB_MT_INVALID_SIZE);
}

static void test_default_page_and_alignment(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(1024 * 1024, 65536, 3, 8, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *heap = slab_mt_heap_new(pool, &code);
    CHECK(heap != NULL);
    uint64_t offset = 0;
    CHECK(slab_mt_heap_alloc(heap, 8, &offset) == SLAB_MT_OK && offset == 0);
    CHECK(slab_mt_heap_alloc(heap, 16, &offset) == SLAB_MT_OK && offset == 65536);

    slab_mt_stats_t stats;
    CHECK(slab_mt_stats(pool, &stats) == SLAB_MT_OK);
    CHECK(stats.capacity == 1024 * 1024 && stats.page_size == 65536);
    CHECK(stats.class_used[0] == 1 && stats.class_used[1] == 1);
    slab_mt_destroy(pool);
}

static void test_heap_reuse_and_stale(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(1024 * 1024, 65536, 3, 2, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *first = slab_mt_heap_new(pool, &code);
    slab_mt_heap *second = slab_mt_heap_new(pool, &code);
    CHECK(first != NULL && second != NULL);
    CHECK(slab_mt_heap_new(pool, &code) == NULL && code == SLAB_MT_NO_HEAP);

    // 归还后可以再领, 复用同一个堆槽
    slab_mt_heap_destroy(first);
    slab_mt_heap *reused = slab_mt_heap_new(pool, &code);
    CHECK(reused != NULL);

    // reset 之后旧句柄过期, 需要重新领
    CHECK(slab_mt_reset(pool) == SLAB_MT_OK);
    uint64_t offset = 0;
    CHECK(slab_mt_heap_alloc(second, 64, &offset) == SLAB_MT_STALE_HEAP);
    CHECK(slab_mt_heap_alloc(reused, 64, &offset) == SLAB_MT_STALE_HEAP);
    slab_mt_heap_destroy(second);
    slab_mt_heap_destroy(reused);

    slab_mt_heap *fresh = slab_mt_heap_new(pool, &code);
    CHECK(fresh != NULL);
    CHECK(slab_mt_heap_alloc(fresh, 64, &offset) == SLAB_MT_OK);
    slab_mt_heap_destroy(fresh);
    slab_mt_destroy(pool);
}

static void test_dense_classes(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(4u * 1024 * 1024, 65536, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *heap = slab_mt_heap_new(pool, &code);
    slab_mt_stats_t stats;
    CHECK(slab_mt_stats(pool, &stats) == SLAB_MT_OK);
    CHECK(stats.nclasses >= 40);
    CHECK(stats.class_size[stats.nclasses - 1] == 32768);

    uint64_t previous = 0;
    for (uint32_t slot = 0; slot < stats.nclasses; slot += 1) {
        const uint64_t size = stats.class_size[slot];
        CHECK(size > previous);
        // 64 字节以上相邻档位不超过 1.25 倍
        if (size > 64) {
            CHECK(size * 4 <= (previous + 1) * 5);
        }
        previous = size;

        // 请求恰好等于槽宽时落到该尺寸类
        uint64_t offset = 0;
        CHECK(slab_mt_heap_alloc(heap, size, &offset) == SLAB_MT_OK);
        slab_mt_stats_t now;
        CHECK(slab_mt_stats(pool, &now) == SLAB_MT_OK);
        CHECK(now.class_used[slot] == 1);
    }
    slab_mt_destroy(pool);
}

static void test_class_exhaustion_and_reuse(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(512, 512, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *heap = slab_mt_heap_new(pool, &code);
    uint64_t offset = 0;
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_mt_heap_alloc(heap, 1, &offset) == SLAB_MT_OK && offset == index * 8);
    }
    CHECK(slab_mt_heap_alloc(heap, 8, &offset) == SLAB_MT_OUT_OF_MEMORY);
    CHECK(slab_mt_heap_free(heap, 40) == SLAB_MT_OK);
    CHECK(slab_mt_heap_alloc(heap, 8, &offset) == SLAB_MT_OK && offset == 40);
    CHECK(slab_mt_heap_free(heap, 0) == SLAB_MT_OK);
    CHECK(slab_mt_heap_alloc(heap, 8, &offset) == SLAB_MT_OK && offset == 0);
    slab_mt_destroy(pool);
}

static void test_empty_page_is_reclaimed(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(512, 512, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *heap = slab_mt_heap_new(pool, &code);
    uint64_t offsets[64];
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_mt_heap_alloc(heap, 8, &offsets[index]) == SLAB_MT_OK);
    }
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_mt_heap_free(heap, offsets[index]) == SLAB_MT_OK);
    }
    uint64_t offset = 0;
    CHECK(slab_mt_heap_alloc(heap, 16, &offset) == SLAB_MT_OK && offset == 0);
    slab_mt_destroy(pool);
}

static void test_large_and_remote_free(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(1024 * 1024, 65536, 3, 8, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *owner = slab_mt_heap_new(pool, &code);
    slab_mt_heap *other = slab_mt_heap_new(pool, &code);
    (void)other;
    uint64_t offset = 0;
    CHECK(slab_mt_heap_alloc(owner, 100000, &offset) == SLAB_MT_OK);
    CHECK(offset % 65536 == 0);
    CHECK(slab_mt_heap_free(owner, offset + 1) == SLAB_MT_INVALID_POINTER);
    CHECK(slab_mt_heap_free(owner, offset) == SLAB_MT_OK);

    const uint64_t page_size = 4096;
    slab_mt_pool *small = slab_mt_new(65536, page_size, 3, 8, &code);
    CHECK(small != NULL);
    if (small == NULL) {
        slab_mt_destroy(pool);
        return;
    }
    slab_mt_heap *writer = slab_mt_heap_new(small, &code);
    slab_mt_heap *releaser = slab_mt_heap_new(small, &code);
    uint64_t blocks[512];
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_mt_heap_alloc(writer, 8, &blocks[index]) == SLAB_MT_OK);
    }
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_mt_heap_free(releaser, blocks[index]) == SLAB_MT_OK);
    }
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_mt_heap_alloc(writer, 8, &offset) == SLAB_MT_OK && offset < 4096);
    }
    slab_mt_destroy(small);
    slab_mt_destroy(pool);
}

static void test_write_read_and_reset(void) {
    int code = 0;
    slab_mt_pool *pool = slab_mt_new(65536, 65536, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_mt_heap *heap = slab_mt_heap_new(pool, &code);
    uint64_t offset = 0;
    CHECK(slab_mt_heap_alloc(heap, 100, &offset) == SLAB_MT_OK);
    CHECK(slab_mt_write(pool, offset, "abc", 3) == SLAB_MT_OK);
    char buffer[4] = {0};
    CHECK(slab_mt_read(pool, offset, buffer, 3) == SLAB_MT_OK);
    CHECK(strcmp(buffer, "abc") == 0);
    CHECK(slab_mt_read(pool, 65530, buffer, 8) == SLAB_MT_INVALID_POINTER);

    CHECK(slab_mt_reset(pool) == SLAB_MT_OK);
    slab_mt_stats_t stats;
    CHECK(slab_mt_stats(pool, &stats) == SLAB_MT_OK);
    CHECK(stats.bytes_used == 0 && stats.pages_free == 1);
    slab_mt_destroy(pool);
}

int main(void) {
    test_reject_invalid_arguments();
    test_default_page_and_alignment();
    test_heap_reuse_and_stale();
    test_dense_classes();
    test_class_exhaustion_and_reuse();
    test_empty_page_is_reclaimed();
    test_large_and_remote_free();
    test_write_read_and_reset();
    if (failures != 0) {
        fprintf(stderr, "%d check(s) failed\n", failures);
        return 1;
    }
    printf("slab_mt c11 tests passed\n");
    return 0;
}
