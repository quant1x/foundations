# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""固定容量的 slab 内存池.

池按 ``page_size`` 切成整页, 页只有两种用途:

- **槽位页**: 一页切成等长的 2 的幂槽, 从 ``2**min_shift`` 起直到 ``page_size / 2``.
  页内位图记录占用, 分配取最小空闲槽号, 释放清位; 一页只服务一个尺寸类, 空页立即还回页段;
- **大对象页段**: 超过 ``page_size / 2`` 的请求取连续整页, 头页记录页数, 后续页为续页.

空闲页段按起始页号升序串成链: 分配取首个容量足够的段并从段首切出, 释放与左右相邻空段合并.

偏移以字节计 (``0 <= offset < capacity``), 不是语言指针: 同一串操作在任意实现里得到同一组偏移,
跨语言可以逐值对拍. 池不持有锁, 单线程语义; 需要并发时由调用方在外层加锁.

``free`` 只接受分配时返回的偏移: 槽位必须按该类槽宽对齐, 大对象必须落在页首, 续页与已释放的
槽位一律报错. ``reset`` 一次性释放全池, 可重复调用.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["PoolStats", "SlabPool", "SlotStats"]

# 空闲页段链的哨兵
_NIL = -1
# 页的四种状态
_FREE = 0
_SMALL = 1
_LARGE = 2
_CONT = 3
# 64 位全 1: 位图里未启用的高位按已占用处理
_MASK = (1 << 64) - 1

_MIN_PAGE_SIZE = 512
_MAX_PAGE_SIZE = 65536
_MIN_SHIFT = 3


@dataclass(frozen=True, slots=True)
class SlotStats:
    """单个尺寸类的统计.

    :ivar slot_size: 该类的槽宽 (字节)
    :ivar slots_total: 当前服务该类的页一共提供多少槽
    :ivar slots_used: 已占用的槽数
    :ivar reqs: 累计请求次数 (含失败)
    :ivar fails: 因池耗尽失败的次数
    """

    slot_size: int
    slots_total: int
    slots_used: int
    reqs: int
    fails: int


@dataclass(frozen=True, slots=True)
class PoolStats:
    """整池的统计快照.

    :ivar capacity: 池容量 (字节)
    :ivar page_size: 页大小 (字节)
    :ivar pages_total: 页总数
    :ivar pages_free: 当前空闲页数 (在页段里)
    :ivar bytes_used: 已分配字节数, 槽位按槽宽计、大对象按整页计
    :ivar bytes_free: ``capacity - bytes_used``; 含碎片, 不保证都能满足一次分配
    :ivar slots: 各尺寸类的统计, 按槽宽升序
    """

    capacity: int
    page_size: int
    pages_total: int
    pages_free: int
    bytes_used: int
    bytes_free: int
    slots: tuple[SlotStats, ...]


class _Page:
    """一页的元数据."""

    __slots__ = ("kind", "slot", "used", "run", "prev", "next", "words")

    def __init__(self) -> None:
        self.kind = _FREE
        self.slot = 0
        self.used = 0
        self.run = 0
        self.prev = _NIL
        self.next = _NIL
        self.words: list[int] = []


class SlabPool:
    """固定容量的 slab 内存池.

    :param capacity: 池容量 (字节), 必须是 ``page_size`` 的正整数倍
    :param page_size: 页大小 (字节), 512..65536 的 2 的幂
    :param min_shift: 最小槽的位移, 3..``page_shift - 1``; 默认 3, 即最小槽 8 字节
    :raises ValueError: 任一参数不满足上述约束
    """

    def __init__(self, capacity: int, *, page_size: int = 4096, min_shift: int = _MIN_SHIFT) -> None:
        if page_size < _MIN_PAGE_SIZE or page_size > _MAX_PAGE_SIZE or page_size & (page_size - 1):
            raise ValueError(f"页大小必须是 {_MIN_PAGE_SIZE}..{_MAX_PAGE_SIZE} 的 2 的幂: {page_size}")
        page_shift = page_size.bit_length() - 1
        if min_shift < _MIN_SHIFT or min_shift > page_shift - 1:
            raise ValueError(f"最小槽的位移必须在 {_MIN_SHIFT}..{page_shift - 1}: {min_shift}")
        if capacity <= 0 or capacity % page_size:
            raise ValueError(f"容量必须是页大小的正整数倍: {capacity}")

        self._capacity = capacity
        self._page_size = page_size
        self._page_shift = page_shift
        self._min_shift = min_shift
        self._page_count = capacity // page_size
        self._arena = bytearray(capacity)
        self._pages = [_Page() for _ in range(self._page_count)]
        nslots = page_shift - min_shift
        self._heads = [_NIL] * nslots
        self._reqs = [0] * nslots
        self._fails = [0] * nslots
        self._free_head = 0
        self.reset()

    @property
    def capacity(self) -> int:
        """池容量 (字节)."""
        return self._capacity

    @property
    def page_size(self) -> int:
        """页大小 (字节)."""
        return self._page_size

    @property
    def min_shift(self) -> int:
        """最小槽的位移."""
        return self._min_shift

    def alloc(self, size: int) -> int:
        """分配 ``size`` 字节.

        :param size: 请求字节数, 必须为正
        :return: 池内字节偏移, 满足分配时的对齐
        :raises ValueError: ``size`` 不是正数
        :raises MemoryError: 池内没有足够的连续空间
        """
        if size <= 0:
            raise ValueError(f"分配大小必须为正: {size}")

        if size > self._page_size >> 1:
            count = (size + self._page_size - 1) // self._page_size
            start = self._take_pages(count)
            if start == _NIL:
                raise MemoryError(f"slab 内存池已耗尽: 请求 {size} 字节")
            return start * self._page_size

        slot = max(self._min_shift, (size - 1).bit_length()) - self._min_shift
        self._reqs[slot] += 1
        head = self._heads[slot]
        if head == _NIL:
            head = self._take_pages(1)
            if head == _NIL:
                self._fails[slot] += 1
                raise MemoryError(f"slab 内存池已耗尽: 请求 {size} 字节")
            page = self._pages[head]
            page.kind = _SMALL
            page.slot = slot
            page.used = 0
            page.run = 0
            page.words = self._new_bitmap(slot)
            page.prev = _NIL
            page.next = _NIL
            self._heads[slot] = head

        page = self._pages[head]
        index = self._first_free(page)
        page.words[index >> 6] |= 1 << (index & 63)
        page.used += 1
        if page.used == self._slots_per_page(slot):
            self._unlink_slot(slot, head)
        return head * self._page_size + index * self._slot_size(slot)

    def alloc_zeroed(self, size: int) -> int:
        """分配 ``size`` 字节并把该区段清零.

        :param size: 请求字节数, 必须为正
        :return: 池内字节偏移
        :raises ValueError: ``size`` 不是正数
        :raises MemoryError: 池内没有足够的连续空间
        """
        offset = self.alloc(size)
        self._arena[offset:offset + size] = bytes(size)
        return offset

    def free(self, offset: int) -> None:
        """释放 ``alloc`` / ``alloc_zeroed`` 返回的偏移.

        :param offset: 分配时返回的池内偏移
        :raises ValueError: 偏移越界、未按槽宽对齐、落在续页、指向空闲页或槽位已释放
        """
        if offset < 0 or offset >= self._capacity:
            raise ValueError(f"偏移越界: {offset}")

        page_no = offset // self._page_size
        page = self._pages[page_no]
        if page.kind == _FREE:
            raise ValueError(f"页已空闲: {offset}")
        if page.kind == _CONT:
            raise ValueError(f"偏移指向大对象的续页: {offset}")
        if page.kind == _LARGE:
            if offset != page_no * self._page_size:
                raise ValueError(f"大对象必须按页首释放: {offset}")
            count = page.run
            for no in range(page_no, page_no + count):
                self._pages[no].kind = _FREE
            self._free_pages(page_no, count)
            return

        size = self._slot_size(page.slot)
        in_page = offset - page_no * self._page_size
        if in_page % size:
            raise ValueError(f"偏移未按槽对齐: {offset}")
        index = in_page // size
        word = index >> 6
        bit = 1 << (index & 63)
        if not page.words[word] & bit:
            raise ValueError(f"槽位已空闲: {offset}")
        page.words[word] &= ~bit
        page.used -= 1
        if page.used == self._slots_per_page(page.slot) - 1:
            self._link_slot(page.slot, page_no)
        if page.used == 0:
            self._unlink_slot(page.slot, page_no)
            page.kind = _FREE
            page.words = []
            self._free_pages(page_no, 1)

    def reset(self) -> None:
        """释放全池, 统计归零; 幂等, 不擦除池内已有的字节."""
        for page in self._pages:
            page.kind = _FREE
            page.slot = 0
            page.used = 0
            page.run = 0
            page.prev = _NIL
            page.next = _NIL
            page.words = []
        self._pages[0].run = self._page_count
        self._free_head = 0
        for slot in range(len(self._heads)):
            self._heads[slot] = _NIL
            self._reqs[slot] = 0
            self._fails[slot] = 0

    def write(self, offset: int, data: bytes) -> None:
        """把 ``data`` 写到池内 ``offset`` 处.

        :param offset: 池内偏移
        :param data: 写入的字节
        :raises ValueError: ``offset`` 或区段末端越界
        """
        self._check_range(offset, len(data))
        self._arena[offset:offset + len(data)] = data

    def read(self, offset: int, size: int) -> bytes:
        """从池内 ``offset`` 处读 ``size`` 字节.

        :param offset: 池内偏移
        :param size: 读取字节数
        :return: 读到的字节
        :raises ValueError: ``size`` 为负, 或 ``offset`` 或区段末端越界
        """
        self._check_range(offset, size)
        return bytes(self._arena[offset:offset + size])

    def stats(self) -> PoolStats:
        """取当前统计快照.

        :return: 整池与各尺寸类的统计
        """
        nslots = len(self._heads)
        total = [0] * nslots
        used = [0] * nslots
        bytes_used = 0
        pages_free = 0
        for page in self._pages:
            if page.kind == _SMALL:
                total[page.slot] += self._slots_per_page(page.slot)
                used[page.slot] += page.used
                bytes_used += page.used * self._slot_size(page.slot)
            elif page.kind == _LARGE:
                bytes_used += page.run * self._page_size
            elif page.kind == _FREE:
                pages_free += 1
        slots = tuple(
            SlotStats(self._slot_size(slot), total[slot], used[slot], self._reqs[slot], self._fails[slot])
            for slot in range(nslots)
        )
        return PoolStats(
            capacity=self._capacity,
            page_size=self._page_size,
            pages_total=self._page_count,
            pages_free=pages_free,
            bytes_used=bytes_used,
            bytes_free=self._capacity - bytes_used,
            slots=slots,
        )

    def _slot_size(self, slot: int) -> int:
        """第 ``slot`` 类的槽宽."""
        return 1 << (self._min_shift + slot)

    def _slots_per_page(self, slot: int) -> int:
        """第 ``slot`` 类一页能切出多少槽."""
        return self._page_size >> (self._min_shift + slot)

    def _new_bitmap(self, slot: int) -> list[int]:
        """第 ``slot`` 类新页的位图: 全部空闲, 末尾不足一字的位按占用处理."""
        per_page = self._slots_per_page(slot)
        words = [0] * ((per_page + 63) >> 6)
        tail = per_page & 63
        if tail:
            words[-1] = _MASK ^ ((1 << tail) - 1)
        return words

    @staticmethod
    def _first_free(page: _Page) -> int:
        """页内最小空闲槽号."""
        for word, bits in enumerate(page.words):
            idle = ~bits & _MASK
            if idle:
                return (word << 6) + (idle & -idle).bit_length() - 1
        raise RuntimeError("槽位页已满, 不应出现在候选链里")

    def _link_slot(self, slot: int, page_no: int) -> None:
        """把该页挂回尺寸类的候选链 (头插)."""
        page = self._pages[page_no]
        page.prev = _NIL
        page.next = self._heads[slot]
        if page.next != _NIL:
            self._pages[page.next].prev = page_no
        self._heads[slot] = page_no

    def _unlink_slot(self, slot: int, page_no: int) -> None:
        """把该页从尺寸类的候选链摘除."""
        page = self._pages[page_no]
        if page.prev == _NIL:
            self._heads[slot] = page.next
        else:
            self._pages[page.prev].next = page.next
        if page.next != _NIL:
            self._pages[page.next].prev = page.prev
        page.prev = _NIL
        page.next = _NIL

    def _take_pages(self, count: int) -> int:
        """从空闲页段里取 ``count`` 个连续页并标为大对象段.

        :param count: 需要的连续页数
        :return: 段首页号; 没有足够大的段时为 ``_NIL``
        """
        prev = _NIL
        current = self._free_head
        while current != _NIL and self._pages[current].run < count:
            prev = current
            current = self._pages[current].next
        if current == _NIL:
            return _NIL

        pages = self._pages
        page = pages[current]
        if page.run == count:
            self._unlink_free(prev, current)
        else:
            rest = current + count
            tail = pages[rest]
            tail.kind = _FREE
            tail.run = page.run - count
            tail.prev = prev
            tail.next = page.next
            if prev == _NIL:
                self._free_head = rest
            else:
                pages[prev].next = rest
            if page.next != _NIL:
                pages[page.next].prev = rest

        page.kind = _LARGE
        page.slot = 0
        page.used = 0
        page.run = count
        page.prev = _NIL
        page.next = _NIL
        page.words = []
        for no in range(current + 1, current + count):
            pages[no].kind = _CONT
            pages[no].run = 0
            pages[no].prev = _NIL
            pages[no].next = _NIL
            pages[no].words = []
        return current

    def _free_pages(self, page_no: int, count: int) -> None:
        """把 ``count`` 个连续页还回页段, 与左右相邻空段合并.

        :param page_no: 段首页号
        :param count: 页数
        """
        pages = self._pages
        prev = _NIL
        current = self._free_head
        while current != _NIL and current < page_no:
            prev = current
            current = pages[current].next

        if prev != _NIL and prev + pages[prev].run == page_no:
            pages[prev].run += count
            for no in range(page_no, page_no + count):
                pages[no].kind = _FREE
                pages[no].run = 0
            if current != _NIL and prev + pages[prev].run == current:
                pages[prev].run += pages[current].run
                pages[current].run = 0
                self._unlink_free(prev, current)
            return

        page = pages[page_no]
        page.kind = _FREE
        page.run = count
        page.prev = prev
        page.next = current
        for no in range(page_no + 1, page_no + count):
            pages[no].kind = _FREE
            pages[no].run = 0
        if prev == _NIL:
            self._free_head = page_no
        else:
            pages[prev].next = page_no
        if current != _NIL:
            pages[current].prev = page_no
        if current != _NIL and page_no + count == current:
            page.run += pages[current].run
            pages[current].run = 0
            self._unlink_free(page_no, current)

    def _unlink_free(self, prev: int, current: int) -> None:
        """把空闲段 ``current`` 从升序链上摘除."""
        page = self._pages[current]
        if prev == _NIL:
            self._free_head = page.next
        else:
            self._pages[prev].next = page.next
        if page.next != _NIL:
            self._pages[page.next].prev = prev
        page.prev = _NIL
        page.next = _NIL

    def _check_range(self, offset: int, size: int) -> None:
        """校验 ``[offset, offset + size)`` 落在池内."""
        if size < 0 or offset < 0 or offset + size > self._capacity:
            raise ValueError(f"区段越界: offset={offset}, size={size}")
