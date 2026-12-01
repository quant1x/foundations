/*
 * Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
 * SPDX-License-Identifier: MIT
 *
 * C11 版 slab 的用例: 参数校验、尺寸类与对齐、页内复用、空页回收、大对象、
 * 跨线程释放、读写与统计。失败返回非零。
 */

#include <stdio.h>
#include <string.h>

#include "slab.h"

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
    CHECK(slab_new(0, 65536, 3, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(4097, 65536, 3, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 1000, 3, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 256, 3, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 131072, 3, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 65536, 2, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 65536, 16, 8, &code) == NULL && code == SLAB_INVALID_SIZE);
    CHECK(slab_new(65536, 65536, 3, 0, &code) == NULL && code == SLAB_INVALID_SIZE);
}

static void test_default_page_and_alignment(void) {
    int code = 0;
    slab_pool *pool = slab_new(1024 * 1024, 65536, 3, 8, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    CHECK(heap != NULL);
    uint64_t offset = 0;
    CHECK(slab_heap_alloc(heap, 8, &offset) == SLAB_OK && offset == 0);
    CHECK(slab_heap_alloc(heap, 16, &offset) == SLAB_OK && offset == 65536);

    // 尺寸边界: 0 与超过容量的请求都必须被拦住, 半页仍走槽位
    CHECK(slab_heap_alloc(heap, 0, &offset) == SLAB_INVALID_SIZE);
    CHECK(slab_heap_alloc(heap, 2 * 1024 * 1024, &offset) == SLAB_INVALID_SIZE);
    CHECK(slab_heap_alloc(heap, 32768, &offset) == SLAB_OK);

    slab_stats_t stats;
    CHECK(slab_stats(pool, &stats) == SLAB_OK);
    CHECK(stats.capacity == 1024 * 1024 && stats.page_size == 65536);
    CHECK(stats.class_used[0] == 1 && stats.class_used[1] == 1);
    slab_destroy(pool);
}

static void test_heap_reuse_and_stale(void) {
    int code = 0;
    slab_pool *pool = slab_new(1024 * 1024, 65536, 3, 2, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *first = slab_heap_new(pool, &code);
    slab_heap *second = slab_heap_new(pool, &code);
    CHECK(first != NULL && second != NULL);
    CHECK(slab_heap_new(pool, &code) == NULL && code == SLAB_NO_HEAP);

    // 归还后可以再领, 复用同一个堆槽
    slab_heap_destroy(first);
    slab_heap *reused = slab_heap_new(pool, &code);
    CHECK(reused != NULL);

    // reset 之后旧句柄过期, 需要重新领
    CHECK(slab_reset(pool) == SLAB_OK);
    uint64_t offset = 0;
    CHECK(slab_heap_alloc(second, 64, &offset) == SLAB_STALE_HEAP);
    CHECK(slab_heap_alloc(reused, 64, &offset) == SLAB_STALE_HEAP);
    slab_heap_destroy(second);
    slab_heap_destroy(reused);

    slab_heap *fresh = slab_heap_new(pool, &code);
    CHECK(fresh != NULL);
    CHECK(slab_heap_alloc(fresh, 64, &offset) == SLAB_OK);
    slab_heap_destroy(fresh);
    slab_destroy(pool);
}

static void test_block_alignment(void) {
    int code = 0;
    slab_pool *pool = slab_new(65536, 4096, 3, 8, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    for (uint64_t size = 1; size <= 2048; size += 1) {
        uint64_t offset = 0;
        CHECK(slab_heap_alloc(heap, size, &offset) == SLAB_OK);
        const uint64_t want = size <= 8 ? 8 : 16;
        CHECK(offset % want == 0);
        CHECK(slab_heap_free(heap, offset) == SLAB_OK);
    }
    slab_heap_destroy(heap);
    slab_destroy(pool);
}

static void test_dense_classes(void) {
    int code = 0;
    slab_pool *pool = slab_new(4u * 1024 * 1024, 65536, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    slab_stats_t stats;
    CHECK(slab_stats(pool, &stats) == SLAB_OK);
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
        CHECK(slab_heap_alloc(heap, size, &offset) == SLAB_OK);
        slab_stats_t now;
        CHECK(slab_stats(pool, &now) == SLAB_OK);
        CHECK(now.class_used[slot] == 1);
    }
    slab_destroy(pool);
}

static void test_class_exhaustion_and_reuse(void) {
    int code = 0;
    slab_pool *pool = slab_new(512, 512, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    uint64_t offset = 0;
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_heap_alloc(heap, 1, &offset) == SLAB_OK && offset == index * 8);
    }
    CHECK(slab_heap_alloc(heap, 8, &offset) == SLAB_OUT_OF_MEMORY);
    CHECK(slab_heap_free(heap, 40) == SLAB_OK);
    CHECK(slab_heap_alloc(heap, 8, &offset) == SLAB_OK && offset == 40);
    CHECK(slab_heap_free(heap, 0) == SLAB_OK);
    CHECK(slab_heap_alloc(heap, 8, &offset) == SLAB_OK && offset == 0);
    slab_destroy(pool);
}

static void test_empty_page_is_reclaimed(void) {
    int code = 0;
    slab_pool *pool = slab_new(512, 512, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    uint64_t offsets[64];
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_heap_alloc(heap, 8, &offsets[index]) == SLAB_OK);
    }
    for (uint64_t index = 0; index < 64; index += 1) {
        CHECK(slab_heap_free(heap, offsets[index]) == SLAB_OK);
    }
    uint64_t offset = 0;
    CHECK(slab_heap_alloc(heap, 16, &offset) == SLAB_OK && offset == 0);
    slab_destroy(pool);
}

static void test_large_and_remote_free(void) {
    int code = 0;
    slab_pool *pool = slab_new(1024 * 1024, 65536, 3, 8, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *owner = slab_heap_new(pool, &code);
    slab_heap *other = slab_heap_new(pool, &code);
    (void)other;
    uint64_t offset = 0;
    CHECK(slab_heap_alloc(owner, 100000, &offset) == SLAB_OK);
    CHECK(offset % 65536 == 0);
    CHECK(slab_heap_free(owner, offset + 1) == SLAB_INVALID_POINTER);
    CHECK(slab_heap_free(owner, offset) == SLAB_OK);

    const uint64_t page_size = 4096;
    slab_pool *small = slab_new(65536, page_size, 3, 8, &code);
    CHECK(small != NULL);
    if (small == NULL) {
        slab_destroy(pool);
        return;
    }
    slab_heap *writer = slab_heap_new(small, &code);
    slab_heap *releaser = slab_heap_new(small, &code);
    uint64_t blocks[512];
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_heap_alloc(writer, 8, &blocks[index]) == SLAB_OK);
    }
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_heap_free(releaser, blocks[index]) == SLAB_OK);
    }
    for (uint64_t index = 0; index < 512; index += 1) {
        CHECK(slab_heap_alloc(writer, 8, &offset) == SLAB_OK && offset < 4096);
    }
    slab_destroy(small);
    slab_destroy(pool);
}

static void test_write_read_and_reset(void) {
    int code = 0;
    slab_pool *pool = slab_new(65536, 65536, 3, 4, &code);
    CHECK(pool != NULL);
    if (pool == NULL) {
        return;
    }
    slab_heap *heap = slab_heap_new(pool, &code);
    uint64_t offset = 0;
    CHECK(slab_heap_alloc(heap, 100, &offset) == SLAB_OK);
    CHECK(slab_write(pool, offset, "abc", 3) == SLAB_OK);
    char buffer[4] = {0};
    CHECK(slab_read(pool, offset, buffer, 3) == SLAB_OK);
    CHECK(strcmp(buffer, "abc") == 0);
    CHECK(slab_read(pool, 65530, buffer, 8) == SLAB_INVALID_POINTER);

    CHECK(slab_reset(pool) == SLAB_OK);
    slab_stats_t stats;
    CHECK(slab_stats(pool, &stats) == SLAB_OK);
    CHECK(stats.bytes_used == 0 && stats.pages_free == 1);
    slab_destroy(pool);
}

int main(void) {
    test_reject_invalid_arguments();
    test_default_page_and_alignment();
    test_block_alignment();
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
    printf("slab c11 tests passed\n");
    return 0;
}
