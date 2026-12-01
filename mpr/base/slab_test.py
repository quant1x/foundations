# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每线程堆 slab 内存池的 Python 绑定用例: 语义、页回收、跨线程释放与压力.

同一套用例对当前生效的绑定跑一遍; 另有一组对拍用例, 要求扩展绑定与 ctypes 绑定
(引擎分别是 `slab.c` 与 `slab.zig`) 在同一操作序列下给出相同结果。
缺少扩展或动态库时, 相应的用例跳过并给出构建命令。
"""

from __future__ import annotations

import random
import threading
import unittest

from .slab import _CtypesPool, _EXTENSION, SharedSlabPool, _library, binding


class SharedSlabPoolTest(unittest.TestCase):
    """每线程堆的 slab 内存池."""

    @classmethod
    def setUpClass(cls) -> None:
        if binding() == "extension":
            return
        try:
            _library()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def test_reject_invalid_arguments(self):
        """**用例**: 容量非整页、页大小非 2 的幂、最小槽或线程堆越界都拒绝
        """
        with self.assertRaises(ValueError):
            SharedSlabPool(0)
        with self.assertRaises(ValueError):
            SharedSlabPool(4097)
        with self.assertRaises(ValueError):
            SharedSlabPool(4096, page_size=1000)
        with self.assertRaises(ValueError):
            SharedSlabPool(4096, page_size=256)
        with self.assertRaises(ValueError):
            SharedSlabPool(65536, min_shift=2)
        with self.assertRaises(ValueError):
            SharedSlabPool(65536, min_shift=16)
        with self.assertRaises(ValueError):
            SharedSlabPool(4096, max_heaps=0)
        pool = SharedSlabPool(65536)
        self.addCleanup(pool.close)
        with self.assertRaises(ValueError):
            pool.alloc(0)

    def test_default_page_size(self):
        """**用例**: 默认页是 64 KiB, 尺寸类按页绑定
        """
        pool = SharedSlabPool(1024 * 1024)
        self.addCleanup(pool.close)
        self.assertEqual(pool.page_size, 65536)
        self.assertEqual(pool.alloc(8), 0)
        self.assertEqual(pool.alloc(16), 65536)

    def test_small_classes_and_alignment(self):
        """**用例**: 槽宽取不小于请求的 2 的幂, 大对象按页取整
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        offsets = [
            pool.alloc(8),
            pool.alloc(8),
            pool.alloc(16),
            pool.alloc(24),
            pool.alloc(2048),
            pool.alloc(2049),
            pool.alloc(6000),
        ]
        self.assertEqual(offsets, [0, 8, 4096, 8192, 12288, 16384, 24576])

        stats = pool.stats()
        self.assertEqual(stats.pages_free, 9)
        self.assertEqual(stats.bytes_used, 14400)
        self.assertEqual((stats.heaps_used, stats.heaps_total), (1, 64))
        classes = {item.slot_size: item for item in stats.slots}
        self.assertEqual((classes[8].slots_total, classes[8].slots_used), (512, 2))
        self.assertEqual((classes[2048].slots_total, classes[2048].slots_used), (2, 1))

    def test_block_alignment(self):
        """**用例**: 8 字节以上按 16 字节对齐, 满足 max_align_t
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        for size in range(1, 2049):
            offset = pool.alloc(size)
            want = 8 if size <= 8 else 16
            self.assertEqual(offset % want, 0, f"size={size} offset={offset}")
            pool.free(offset)

    def test_class_exhaustion_and_slot_reuse(self):
        """**用例**: 一页槽位用尽后分配失败, 释放后按自由链复用
        """
        pool = SharedSlabPool(512, page_size=512)
        self.addCleanup(pool.close)
        self.assertEqual([pool.alloc(1) for _ in range(64)], list(range(0, 512, 8)))
        with self.assertRaises(MemoryError):
            pool.alloc(8)

        pool.free(40)
        self.assertEqual(pool.alloc(8), 40)
        pool.free(0)
        self.assertEqual(pool.alloc(8), 0)

    def test_empty_page_is_reclaimed(self):
        """**用例**: 页内块全部释放后整页还回 buddy, 可再绑定到别的尺寸类
        """
        pool = SharedSlabPool(512, page_size=512)
        self.addCleanup(pool.close)
        offsets = [pool.alloc(8) for _ in range(64)]
        for offset in offsets:
            pool.free(offset)
        self.assertEqual(pool.stats().pages_free, 0)
        # 没有空闲页时, 空页被回收再绑定到另一个尺寸类
        self.assertEqual(pool.alloc(16), 0)
        self.assertEqual(pool.stats().pages_free, 0)

    def test_invalid_pointers(self):
        """**用例**: 越界、错对齐与续页都报错
        """
        pool = SharedSlabPool(16384, page_size=4096)
        self.addCleanup(pool.close)

        small = pool.alloc(16)
        with self.assertRaises(ValueError):
            pool.free(small + 8)
        with self.assertRaises(ValueError):
            pool.free(16384)

        span = pool.alloc(6000)
        with self.assertRaises(ValueError):
            pool.free(span + 4096)
        with self.assertRaises(ValueError):
            pool.free(span + 100)
        pool.free(span)

    def test_buddy_merge(self):
        """**用例**: 释放时与同阶栈顶的伙伴合并, 合并后能整段分配
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        first = pool.alloc(5000)
        second = pool.alloc(5000)
        self.assertEqual((first, second), (0, 8192))

        pool.free(first)
        pool.free(second)
        self.assertEqual(pool.stats().pages_free, 16)

        merged = pool.alloc(16000)
        self.assertEqual(merged, 0)
        pool.free(merged)

    def test_cross_thread_free(self):
        """**用例**: 一个线程分配、另一个线程释放, 属主再分配时从远程链收编
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        offsets = [pool.alloc(8) for _ in range(512)]
        self.assertEqual(pool.stats().bytes_used, 4096)

        errors: list[BaseException] = []

        def releaser() -> None:
            try:
                for offset in offsets:
                    pool.free(offset)
            except BaseException as exc:  # noqa: BLE001 - 线程内异常汇总后统一断言
                errors.append(exc)

        worker = threading.Thread(target=releaser)
        worker.start()
        worker.join()
        self.assertFalse(errors, errors)

        reused = sorted(pool.alloc(8) for _ in range(512))
        self.assertEqual(reused, list(range(0, 4096, 8)))
        for offset in reused:
            pool.free(offset)
        self.assertEqual(pool.stats().bytes_used, 0)

    def test_cross_thread_free_stress(self):
        """**用例**: 多线程互相释放对方的块, 同时各自继续分配, 触发远程释放与空页回收
        """
        pool = SharedSlabPool(1024 * 1024, page_size=65536, max_heaps=8)
        self.addCleanup(pool.close)
        workers = 4
        per_thread = 500
        barrier = threading.Barrier(workers)
        blocks: list[list[int]] = [[] for _ in range(workers)]
        errors: list[BaseException] = []

        def worker(index: int) -> None:
            try:
                blocks[index] = [pool.alloc(64) for _ in range(per_thread)]
                barrier.wait()
                # 释放下一个线程分配的那批: 这些释放全部走目标页的远程链
                for offset in blocks[(index + 1) % workers]:
                    pool.free(offset)
                # 再各自分配与释放, 让被清空的页回收后重新绑定
                for _ in range(per_thread):
                    pool.free(pool.alloc(64))
            except BaseException as exc:  # noqa: BLE001 - 线程内异常汇总后统一断言
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(index,)) for index in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertFalse(errors, errors)
        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 0)
        for item in stats.slots:
            self.assertEqual(item.slots_used, 0)

    def test_reset(self):
        """**用例**: reset 一次释放全池、统计归零, 且可重复调用
        """
        pool = SharedSlabPool(16384, page_size=8192)
        self.addCleanup(pool.close)
        pool.alloc(8)
        pool.alloc(3000)
        pool.alloc(8)
        pool.reset()

        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 0)
        self.assertEqual(stats.pages_free, 2)
        for item in stats.slots:
            self.assertEqual((item.slots_total, item.slots_used), (0, 0))
        self.assertEqual(pool.alloc(8), 0)

        pool.reset()
        pool.reset()
        self.assertEqual(pool.stats().bytes_used, 0)

    def test_zeroed_read_write(self):
        """**用例**: alloc_zeroed 清零, write / read 往返, 越界读写报错
        """
        pool = SharedSlabPool(4096, page_size=4096)
        self.addCleanup(pool.close)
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

    def test_threads_unique(self):
        """**用例**: 多线程各自领堆, 偏移互不重复且不重叠
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        results: list[int] = []
        errors: list[BaseException] = []

        def worker() -> None:
            try:
                local = [pool.alloc(64) for _ in range(100)]
                results.extend(local)
            except BaseException as exc:  # noqa: BLE001 - 线程内异常汇总后统一断言
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertFalse(errors, errors)
        ordered = sorted(results)
        self.assertEqual(len(ordered), 400)
        self.assertEqual(len(set(ordered)), 400)
        for offset in ordered:
            self.assertEqual(offset % 64, 0)
            self.assertLessEqual(offset + 64, pool.capacity)
        for offset in ordered:
            pool.free(offset)
        self.assertEqual(pool.stats().bytes_used, 0)

    def test_threads_stress(self):
        """**用例**: 多线程随机分配释放, 内容不被相邻分配覆盖
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        errors: list[BaseException] = []

        def worker(seed: int) -> None:
            rng = random.Random(seed)
            pattern = bytes((seed + index) & 0xFF for index in range(4096))
            live: dict[int, bytes] = {}
            try:
                for _ in range(500):
                    if live and (len(live) > 24 or rng.random() < 0.4):
                        offset = rng.choice(list(live))
                        payload = live.pop(offset)
                        assert pool.read(offset, len(payload)) == payload
                        pool.free(offset)
                        continue
                    size = rng.randint(1, 4096)
                    payload = pattern[:size]
                    try:
                        offset = pool.alloc(size)
                    except MemoryError:
                        if not live:
                            continue
                        offset = rng.choice(list(live))
                        payload = live.pop(offset)
                        assert pool.read(offset, len(payload)) == payload
                        pool.free(offset)
                        continue
                    pool.write(offset, payload)
                    live[offset] = payload
                for offset, payload in live.items():
                    assert pool.read(offset, len(payload)) == payload
                    pool.free(offset)
            except BaseException as exc:  # noqa: BLE001 - 线程内异常汇总后统一断言
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(index + 1,)) for index in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertFalse(errors, errors)
        stats = pool.stats()
        self.assertEqual(stats.bytes_used, 0)
        for item in stats.slots:
            self.assertEqual(item.slots_used, 0)

    def test_thread_heaps_are_reused(self):
        """**用例**: 线程反复创建不再耗尽堆, 线程结束后堆归还
        """
        pool = SharedSlabPool(4 * 1024 * 1024, max_heaps=2)
        self.addCleanup(pool.close)
        for _ in range(20):
            thread = threading.Thread(target=pool.alloc, args=(64,))
            thread.start()
            thread.join()
        self.assertLessEqual(pool.stats().heaps_used, 2)

    def test_reset_releases_cached_heap(self):
        """**用例**: reset 之后线程缓存的堆句柄过期, 绑定自动重领
        """
        pool = SharedSlabPool(65536, page_size=4096)
        self.addCleanup(pool.close)
        pool.free(pool.alloc(64))
        pool.reset()
        pool.free(pool.alloc(64))
        self.assertEqual(pool.stats().bytes_used, 0)

    def test_heap_limit(self):
        """**用例**: 线程堆用完时报 RuntimeError, 不静默复用别人的堆
        """
        pool = SharedSlabPool(65536, page_size=4096, max_heaps=1)
        self.addCleanup(pool.close)
        pool.alloc(8)  # 主线程领掉唯一一个堆

        errors: list[BaseException] = []

        def worker() -> None:
            try:
                pool.alloc(8)
            except BaseException as exc:  # noqa: BLE001 - 线程内异常汇总后统一断言
                errors.append(exc)

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RuntimeError)


def _run_sequence(pool) -> tuple:
    """在给定池上跑固定序列, 返回可比较的结果.

    :param pool: `SharedSlabPool` 或 `_CtypesPool` 实例
    :return: ``(偏移序列, 释放后再分配的偏移, 统计快照, 读写往返)``
    """
    offsets = [
        pool.alloc(8),
        pool.alloc(8),
        pool.alloc(16),
        pool.alloc(24),
        pool.alloc(2048),
        pool.alloc(2049),
        pool.alloc(6000),
    ]
    pool.free(offsets[0])
    pool.free(offsets[1])
    reused = pool.alloc(8)
    pool.write(offsets[2], b"parity")
    payload = pool.read(offsets[2], 6)
    stats = pool.stats()
    snapshot = (
        stats.capacity,
        stats.page_size,
        stats.pages_total,
        stats.pages_free,
        stats.bytes_used,
        stats.bytes_free,
        stats.heaps_used,
        stats.heaps_total,
        tuple((item.slot_size, item.slots_total, item.slots_used) for item in stats.slots),
    )
    pool.reset()
    after_reset = pool.stats()
    return offsets, reused, snapshot, payload, (after_reset.bytes_used, after_reset.pages_free)


def _run_random(seed: int, pool) -> list[tuple]:
    """在给定池上跑随机序列, 返回可比较的记录.

    :param seed: 随机种子, 两个引擎用同一个种子跑同一串操作
    :param pool: 池实例
    :return: 每步的记录: 分配的 ``("alloc", size, offset)``、``("free", offset)``、``("reset",)``,
        以及定期插入的统计快照
    """
    rng = random.Random(seed)
    sizes = (8, 16, 24, 64, 100, 256, 1000, 3000, 5000)
    live: list[int] = []
    records: list[tuple] = []
    for step in range(300):
        if live and (len(live) > 40 or rng.random() < 0.45):
            offset = live.pop(rng.randrange(len(live)))
            pool.free(offset)
            records.append(("free", offset))
        else:
            size = rng.choice(sizes)
            try:
                offset = pool.alloc(size)
            except MemoryError:
                records.append(("oom", size))
            else:
                live.append(offset)
                records.append(("alloc", size, offset))
        if step % 50 == 49:
            stats = pool.stats()
            records.append(
                (
                    "stats",
                    stats.pages_free,
                    stats.bytes_used,
                    tuple((item.slot_size, item.slots_total, item.slots_used) for item in stats.slots),
                )
            )
    for offset in live:
        pool.free(offset)
        records.append(("free", offset))
    stats = pool.stats()
    records.append(("stats", stats.pages_free, stats.bytes_used, ()))
    return records


class BindingParityTest(unittest.TestCase):
    """扩展绑定与 ctypes 绑定对拍: 同一序列必须给出同样的偏移与统计."""

    @classmethod
    def setUpClass(cls) -> None:
        if _EXTENSION is None:
            raise unittest.SkipTest("未构建 C 扩展: 先按 labs/ext/slab 的说明构建")
        try:
            _library()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def test_random_sequences_match(self) -> None:
        """**用例**: 两套引擎跑同一串随机分配/释放/reset, 每一步的偏移与统计都相同
        """
        for seed in range(5):
            native = _EXTENSION(65536, page_size=4096)
            self.addCleanup(native.close)
            ctypes_pool = _CtypesPool(65536, page_size=4096)
            self.addCleanup(ctypes_pool.close)

            self.assertEqual(_run_random(seed, native), _run_random(seed, ctypes_pool), f"seed={seed}")

    def test_same_sequence_same_result(self) -> None:
        """**用例**: 两个引擎跑同一组分配/释放/读写/reset, 结果逐值相同
        """
        native = _EXTENSION(65536, page_size=4096)
        self.addCleanup(native.close)
        ctypes_pool = _CtypesPool(65536, page_size=4096)
        self.addCleanup(ctypes_pool.close)

        self.assertEqual(_run_sequence(native), _run_sequence(ctypes_pool))


if __name__ == "__main__":
    unittest.main()
