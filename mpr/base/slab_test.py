# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""slab 内存池的用例: 分级、对齐、页段合并与失败口径."""

from __future__ import annotations

import unittest

from .slab import SlabPool


class SlabPoolTest(unittest.TestCase):
    """固定容量的 slab 内存池."""

    def test_reject_invalid_arguments(self):
        """**用例**: 容量非整页、页大小非 2 的幂、最小槽越界都拒绝
        """
        with self.assertRaises(ValueError):
            SlabPool(0)
        with self.assertRaises(ValueError):
            SlabPool(4097)
        with self.assertRaises(ValueError):
            SlabPool(4096, page_size=1000)
        with self.assertRaises(ValueError):
            SlabPool(4096, page_size=256)
        with self.assertRaises(ValueError):
            SlabPool(131072, page_size=131072)
        with self.assertRaises(ValueError):
            SlabPool(4096, min_shift=2)
        with self.assertRaises(ValueError):
            SlabPool(4096, min_shift=12)
        with self.assertRaises(ValueError):
            SlabPool(4096).alloc(0)

    def test_slot_alignment_and_class(self):
        """**用例**: 槽宽取不小于请求的 2 的幂, 同类的相邻请求共页
        """
        pool = SlabPool(65536)
        offsets = [pool.alloc(8), pool.alloc(9), pool.alloc(16), pool.alloc(17), pool.alloc(1024), pool.alloc(2048)]
        self.assertEqual(offsets, [0, 4096, 4112, 8192, 12288, 16384])

        classes = {item.slot_size: (item.slots_total, item.slots_used) for item in pool.stats().slots}
        self.assertEqual(classes[8], (512, 1))
        self.assertEqual(classes[16], (256, 2))
        self.assertEqual(classes[32], (128, 1))
        self.assertEqual(classes[1024], (4, 1))
        self.assertEqual(classes[2048], (2, 1))

    def test_page_fill_and_slot_reuse(self):
        """**用例**: 一页槽位用尽后分配失败, 释放后按最小空槽号复用
        """
        pool = SlabPool(512, page_size=512)
        offsets = [pool.alloc(1) for _ in range(64)]
        self.assertEqual(offsets, list(range(0, 512, 8)))
        with self.assertRaises(MemoryError):
            pool.alloc(8)
        self.assertEqual(pool.stats().slots[0].fails, 1)

        pool.free(40)
        self.assertEqual(pool.alloc(8), 40)
        pool.free(0)
        self.assertEqual(pool.alloc(8), 0)

    def test_large_span_and_mixing(self):
        """**用例**: 大对象按页取整, 与小对象混排时互不影响
        """
        pool = SlabPool(16384)
        large = pool.alloc(5000)
        small = pool.alloc(8)
        single = pool.alloc(4096)
        self.assertEqual((large, small, single), (0, 8192, 12288))
        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 8192 + 8 + 4096)
        self.assertEqual(stats.pages_free, 0)

        pool.free(single)
        pool.free(large)
        pool.free(small)
        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 0)
        self.assertEqual(stats.pages_free, 4)

    def test_run_coalescing(self):
        """**用例**: 释放时与左右相邻空段合并, 合并后仍按整段分配
        """
        pool = SlabPool(32768)
        first, middle, last = pool.alloc(4096), pool.alloc(4096), pool.alloc(4096)
        self.assertEqual((first, middle, last), (0, 4096, 8192))

        pool.free(middle)
        self.assertEqual(pool.stats().pages_free, 6)
        pool.free(first)
        self.assertEqual(pool.stats().pages_free, 7)
        pool.free(last)
        self.assertEqual(pool.stats().pages_free, 8)

        self.assertEqual(pool.alloc(4096 * 3), 0)
        pool.free(0)
        self.assertEqual(pool.stats().pages_free, 8)

    def test_invalid_free(self):
        """**用例**: 续页、段内偏移、双重释放、越界与错对齐都报错
        """
        pool = SlabPool(16384)
        large = pool.alloc(6000)
        self.assertEqual(large, 0)
        with self.assertRaises(ValueError):
            pool.free(4096)
        with self.assertRaises(ValueError):
            pool.free(3000)
        pool.free(large)
        with self.assertRaises(ValueError):
            pool.free(large)

        with self.assertRaises(ValueError):
            pool.free(16384)
        with self.assertRaises(ValueError):
            pool.free(-8)

        small = pool.alloc(16)
        with self.assertRaises(ValueError):
            pool.free(small + 8)
        with self.assertRaises(ValueError):
            pool.free(small + 16)
        pool.free(small)
        with self.assertRaises(ValueError):
            pool.free(small)

    def test_exhaustion(self):
        """**用例**: 空间不足时抛 MemoryError, 失败计入该类统计
        """
        pool = SlabPool(512, page_size=512)
        for _ in range(64):
            pool.alloc(8)
        with self.assertRaises(MemoryError):
            pool.alloc(8)
        self.assertEqual(pool.stats().slots[0].fails, 1)

        big = SlabPool(4096)
        with self.assertRaises(MemoryError):
            big.alloc(4097)
        self.assertEqual(big.stats().bytes_used, 0)

    def test_zeroed_read_write(self):
        """**用例**: alloc_zeroed 清零, write / read 往返, 越界读写报错
        """
        pool = SlabPool(4096)
        offset = pool.alloc(100)
        pool.write(offset, b"abc")
        self.assertEqual(pool.read(offset, 3), b"abc")

        zeroed = pool.alloc_zeroed(100)
        self.assertEqual(pool.read(zeroed, 100), bytes(100))

        with self.assertRaises(ValueError):
            pool.read(4090, 8)
        with self.assertRaises(ValueError):
            pool.read(0, -1)
        with self.assertRaises(ValueError):
            pool.write(4090, b"abcdefgh")

    def test_reset(self):
        """**用例**: reset 一次释放全池、统计归零, 且可重复调用
        """
        pool = SlabPool(8192)
        pool.alloc(8)
        pool.alloc(3000)
        pool.alloc(8)
        pool.reset()

        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 0)
        self.assertEqual(stats.pages_free, 2)
        for item in stats.slots:
            self.assertEqual((item.slots_total, item.slots_used, item.reqs, item.fails), (0, 0, 0, 0))
        self.assertEqual(pool.alloc(8), 0)

        pool.reset()
        pool.reset()
        self.assertEqual(pool.stats().bytes_used, 0)

    def test_snapshot(self):
        """**用例**: 固定操作序列的偏移序列, 与 Rust 侧逐值相同
        """
        pool = SlabPool(65536)
        offsets = [
            pool.alloc(8),
            pool.alloc(8),
            pool.alloc(16),
            pool.alloc(24),
            pool.alloc(2048),
            pool.alloc(2049),
            pool.alloc(6000),
        ]
        self.assertEqual(offsets, [0, 8, 4096, 8192, 12288, 16384, 20480])

        pool.free(offsets[0])
        pool.free(offsets[1])
        self.assertEqual(pool.alloc(8), 0)
        self.assertEqual(pool.alloc(5000), 28672)

        stats = pool.stats()
        self.assertEqual(stats.pages_free, 7)
        self.assertEqual(stats.bytes_used, 8 + 16 + 32 + 2048 + 4096 + 8192 + 8192)


if __name__ == "__main__":
    unittest.main()
