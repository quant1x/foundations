# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""每线程堆 slab 内存池的 Python 绑定 (ctypes).

引擎在 `mpr/base/slab_mt.zig`: 每个线程从池里领一个堆, 分配/释放只碰自己的页内自由链;
跨线程释放压到目标页的远程链, 由属主线程收编。

两条绑定指向同一套语义: 存在 `mpr/base/_slab_mt.pyd`(C 扩展, 引擎静态链入)时优先用它,
否则退回本模块的 `ctypes` 实现——后者需要 `zig build slab-mt-lib` 产出的动态库,
也可用环境变量 `SLAB_MT_LIB` 指定路径。

线程堆按 `threading.local()` 每个线程领一个, 上限由构造参数 `max_heaps` 决定 (默认 64);
`free` 可以在任意线程调用, 由页归属决定走本地链还是远程链。
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import weakref
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

__all__ = ["PoolStats", "SharedSlabPool", "SlotStats"]

MAX_CLASSES = 48
DEFAULT_MAX_HEAPS = 64
DEFAULT_PAGE_SIZE = 65536
_LIB_ENV = "SLAB_MT_LIB"

# 错误码与 Zig 侧 `codeOf` 一一对应
_CODE_INVALID_SIZE = 1
_CODE_INVALID_POINTER = 2
_CODE_ALREADY_FREED = 3
_CODE_OUT_OF_MEMORY = 4
_CODE_INVALID_HANDLE = 5
_CODE_NO_HEAP = 6
_CODE_STALE_HEAP = 7


class _CStats(ctypes.Structure):
    """与 Zig `Stats` 的 extern struct 逐字段对齐."""

    _fields_ = [
        ("capacity", ctypes.c_uint64),
        ("page_size", ctypes.c_uint64),
        ("pages_total", ctypes.c_uint32),
        ("pages_free", ctypes.c_uint32),
        ("bytes_used", ctypes.c_uint64),
        ("bytes_free", ctypes.c_uint64),
        ("nclasses", ctypes.c_uint32),
        ("heaps_used", ctypes.c_uint32),
        ("heaps_total", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("class_size", ctypes.c_uint64 * MAX_CLASSES),
        ("class_total", ctypes.c_uint64 * MAX_CLASSES),
        ("class_used", ctypes.c_uint64 * MAX_CLASSES),
    ]


@dataclass(frozen=True, slots=True)
class SlotStats:
    """单个尺寸类的统计.

    :ivar slot_size: 该类的槽宽 (字节)
    :ivar slots_total: 当前服务该类的页一共提供多少槽
    :ivar slots_used: 已占用的槽数
    """

    slot_size: int
    slots_total: int
    slots_used: int


@dataclass(frozen=True, slots=True)
class PoolStats:
    """整池的统计快照.

    :ivar capacity: 池容量 (字节)
    :ivar page_size: 页大小 (字节)
    :ivar pages_total: 页总数
    :ivar pages_free: 当前空闲页数 (buddy 里)
    :ivar bytes_used: 已分配字节数, 槽位按槽宽计、大对象按整块页数计
    :ivar bytes_free: ``capacity - bytes_used``; 含碎片, 不保证都能满足一次分配
    :ivar heaps_used: 已领出的线程堆数
    :ivar heaps_total: 线程堆上限
    :ivar slots: 各尺寸类的统计, 按槽宽升序
    """

    capacity: int
    page_size: int
    pages_total: int
    pages_free: int
    bytes_used: int
    bytes_free: int
    heaps_used: int
    heaps_total: int
    slots: tuple[SlotStats, ...]


class _Lease:
    """线程私有的哨兵: 被回收时把堆还给池.

    普通 ``object()`` 不支持弱引用, 这里留一个 ``__weakref__`` 槽。
    """

    __slots__ = ("__weakref__",)


def _candidates() -> tuple[Path, ...]:
    """源码树内的动态库候选路径."""
    root = Path(__file__).resolve().parents[2]
    if sys.platform == "win32":
        return (root / "zig-out" / "bin" / "slab_mt.dll",)
    if sys.platform == "darwin":
        return (root / "zig-out" / "lib" / "libslab_mt.dylib",)
    return (root / "zig-out" / "lib" / "libslab_mt.so",)


def _bind(lib: ctypes.CDLL) -> None:
    """声明 C ABI 的入参与返回类型."""
    lib.slab_mt_new.argtypes = [
        ctypes.c_uint64,
        ctypes.c_uint64,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_int),
    ]
    lib.slab_mt_new.restype = ctypes.c_void_p
    lib.slab_mt_destroy.argtypes = [ctypes.c_void_p]
    lib.slab_mt_destroy.restype = None
    lib.slab_mt_heap_new.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    lib.slab_mt_heap_new.restype = ctypes.c_void_p
    lib.slab_mt_heap_destroy.argtypes = [ctypes.c_void_p]
    lib.slab_mt_heap_destroy.restype = None
    lib.slab_mt_heap_alloc.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
    lib.slab_mt_heap_alloc.restype = ctypes.c_int
    lib.slab_mt_heap_alloc_zeroed.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
    lib.slab_mt_heap_alloc_zeroed.restype = ctypes.c_int
    lib.slab_mt_heap_free.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.slab_mt_heap_free.restype = ctypes.c_int
    lib.slab_mt_reset.argtypes = [ctypes.c_void_p]
    lib.slab_mt_reset.restype = ctypes.c_int
    lib.slab_mt_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p, ctypes.c_uint64]
    lib.slab_mt_write.restype = ctypes.c_int
    lib.slab_mt_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_uint64]
    lib.slab_mt_read.restype = ctypes.c_int
    lib.slab_mt_stats.argtypes = [ctypes.c_void_p, ctypes.POINTER(_CStats)]
    lib.slab_mt_stats.restype = ctypes.c_int


def _library_path() -> Path | None:
    """动态库路径: `SLAB_MT_LIB` 优先, 否则取源码树内的候选.

    :return: 存在的库文件路径; 都找不到时为 ``None``
    """
    explicit = os.environ.get(_LIB_ENV)
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    for path in _candidates():
        if path.is_file():
            return path
    return None


@cache
def _library() -> ctypes.CDLL:
    """加载并缓存动态库.

    :return: 已声明类型的 CDLL
    :raises RuntimeError: 库不存在或无法加载
    """
    path = _library_path()
    if path is None:
        raise RuntimeError("找不到 slab_mt 动态库: 先运行 `zig build slab-mt-lib`, 或设置 SLAB_MT_LIB")
    lib = ctypes.CDLL(str(path))
    _bind(lib)
    return lib


def _raise(code: int) -> None:
    """把 C 错误码映射为 Python 异常.

    :param code: Zig 侧返回的错误码
    :raises ValueError: 参数非法、偏移非法或该块所在页已回收
    :raises MemoryError: 池耗尽
    :raises RuntimeError: 句柄为空、线程堆用完, 或未知错误码
    """
    if code == _CODE_INVALID_SIZE:
        raise ValueError("slab_mt: 参数非法")
    if code == _CODE_INVALID_POINTER:
        raise ValueError("slab_mt: 偏移非法")
    if code == _CODE_ALREADY_FREED:
        raise ValueError("slab_mt: 该块所在页已回收")
    if code == _CODE_OUT_OF_MEMORY:
        raise MemoryError("slab_mt: 内存池已耗尽")
    if code == _CODE_INVALID_HANDLE:
        raise RuntimeError("slab_mt: 句柄或指针为空")
    if code == _CODE_NO_HEAP:
        raise RuntimeError("slab_mt: 线程堆已用完, 调大 max_heaps")
    if code == _CODE_STALE_HEAP:
        raise RuntimeError("slab_mt: 堆句柄已过期, 池被 reset 过")
    raise RuntimeError(f"slab_mt: 未知错误码 {code}")


class _CtypesPool:
    """每线程堆的 slab 内存池 (ctypes 绑定).

    :param capacity: 池容量 (字节), 必须是 ``page_size`` 的正整数倍
    :param page_size: 页大小 (字节), 512..65536 的 2 的幂, 默认 65536
    :param min_shift: 最小槽的位移, 3..``page_shift - 1``
    :param max_heaps: 线程堆上限, 默认 64
    :raises RuntimeError: 动态库不存在
    :raises ValueError: 参数非法
    """

    def __init__(
        self,
        capacity: int,
        *,
        page_size: int = 65536,
        min_shift: int = 3,
        max_heaps: int = DEFAULT_MAX_HEAPS,
    ) -> None:
        lib = _library()
        self._lib = lib
        self._handle: int | None = None
        self._local = threading.local()
        code = ctypes.c_int(0)
        handle = lib.slab_mt_new(capacity, page_size, min_shift, max_heaps, ctypes.byref(code))
        if not handle:
            _raise(code.value)
        self._handle = handle
        self._capacity = capacity
        self._page_size = page_size
        self._min_shift = min_shift
        self._max_heaps = max_heaps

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

    @property
    def max_heaps(self) -> int:
        """线程堆上限."""
        return self._max_heaps

    def _require(self) -> int:
        """取池句柄, 已关闭时报错."""
        if self._handle is None:
            raise RuntimeError("SharedSlabPool 已关闭")
        return self._handle

    def _heap(self) -> int:
        """取当前线程的堆, 首次使用时领一个; 线程结束时自动归还."""
        handle = self._require()
        heap = getattr(self._local, "heap", None)
        if heap is not None:
            return heap
        code = ctypes.c_int(0)
        heap = self._lib.slab_mt_heap_new(handle, ctypes.byref(code))
        if not heap:
            _raise(code.value)
        self._local.heap = heap
        # 线程局部里放一个哨兵: 线程结束时它被回收, 顺带把堆还给池
        sentinel = _Lease()
        self._local.lease = weakref.finalize(sentinel, self._release_heap, heap)
        self._local.sentinel = sentinel
        return heap

    def _drop_heap(self) -> None:
        """丢弃当前线程缓存的堆句柄 (池被 reset 后句柄会过期)."""
        heap = getattr(self._local, "heap", None)
        if heap is None:
            return
        self._local.heap = None
        lease = getattr(self._local, "lease", None)
        if lease is not None:
            lease.detach()
            self._local.lease = None
            self._local.sentinel = None
        self._release_heap(heap)

    def _release_heap(self, heap: int) -> None:
        """把堆还给池; 池已关闭时只丢弃句柄."""
        if heap and self._handle is not None:
            self._lib.slab_mt_heap_destroy(heap)

    def alloc(self, size: int) -> int:
        """从当前线程的堆分配 ``size`` 字节.

        :param size: 请求字节数, 必须为正
        :return: 池内字节偏移
        :raises ValueError: ``size`` 不是正数
        :raises MemoryError: 池内没有足够的连续空间
        :raises RuntimeError: 线程堆已用完
        """
        out = ctypes.c_uint64(0)
        code = self._lib.slab_mt_heap_alloc(self._heap(), size, ctypes.byref(out))
        if code == _CODE_STALE_HEAP:
            self._drop_heap()
            code = self._lib.slab_mt_heap_alloc(self._heap(), size, ctypes.byref(out))
        if code:
            _raise(code)
        return out.value

    def alloc_zeroed(self, size: int) -> int:
        """分配 ``size`` 字节并把该区段清零.

        :param size: 请求字节数, 必须为正
        :return: 池内字节偏移
        :raises ValueError: ``size`` 不是正数
        :raises MemoryError: 池内没有足够的连续空间
        :raises RuntimeError: 线程堆已用完
        """
        out = ctypes.c_uint64(0)
        code = self._lib.slab_mt_heap_alloc_zeroed(self._heap(), size, ctypes.byref(out))
        if code == _CODE_STALE_HEAP:
            self._drop_heap()
            code = self._lib.slab_mt_heap_alloc_zeroed(self._heap(), size, ctypes.byref(out))
        if code:
            _raise(code)
        return out.value

    def free(self, offset: int) -> None:
        """释放分配返回的偏移; 可在任意线程调用.

        :param offset: 分配时返回的池内偏移
        :raises ValueError: 偏移越界、错对齐, 或该块所在页已回收
        :raises RuntimeError: 线程堆已用完
        """
        code = self._lib.slab_mt_heap_free(self._heap(), offset)
        if code == _CODE_STALE_HEAP:
            self._drop_heap()
            code = self._lib.slab_mt_heap_free(self._heap(), offset)
        if code:
            _raise(code)

    def reset(self) -> None:
        """释放全池并重建页池; 调用期间不能有并发的分配或释放."""
        code = self._lib.slab_mt_reset(self._require())
        if code:
            _raise(code)

    def write(self, offset: int, data: bytes) -> None:
        """把 ``data`` 写到池内 ``offset`` 处.

        :param offset: 池内偏移
        :param data: 写入的字节
        :raises ValueError: 区段越界
        """
        payload = bytes(data)
        code = self._lib.slab_mt_write(self._require(), offset, payload, len(payload))
        if code:
            _raise(code)

    def read(self, offset: int, size: int) -> bytes:
        """从池内 ``offset`` 处读 ``size`` 字节.

        :param offset: 池内偏移
        :param size: 读取字节数
        :return: 读到的字节
        :raises ValueError: ``size`` 为负, 或区段越界
        """
        if size < 0:
            raise ValueError(f"读取长度必须非负: {size}")
        buffer = ctypes.create_string_buffer(size) if size else None
        code = self._lib.slab_mt_read(self._require(), offset, buffer, size)
        if code:
            _raise(code)
        return b"" if buffer is None else buffer.raw[:size]

    def stats(self) -> PoolStats:
        """取统计快照; 调用期间必须没有并发的分配或释放.

        :return: 整池与各尺寸类的统计
        """
        raw = _CStats()
        code = self._lib.slab_mt_stats(self._require(), ctypes.byref(raw))
        if code:
            _raise(code)
        slots = tuple(
            SlotStats(
                slot_size=raw.class_size[index],
                slots_total=raw.class_total[index],
                slots_used=raw.class_used[index],
            )
            for index in range(raw.nclasses)
        )
        return PoolStats(
            capacity=raw.capacity,
            page_size=raw.page_size,
            pages_total=raw.pages_total,
            pages_free=raw.pages_free,
            bytes_used=raw.bytes_used,
            bytes_free=raw.bytes_free,
            heaps_used=raw.heaps_used,
            heaps_total=raw.heaps_total,
            slots=slots,
        )

    def close(self) -> None:
        """释放池; 幂等, 关闭后再调用分配方法报 ``RuntimeError``."""
        handle = self._handle
        self._handle = None
        if handle:
            self._lib.slab_mt_destroy(handle)

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # noqa: BLE001 - 析构阶段不再抛错
            pass


def _load_extension() -> Any:
    """加载 C 扩展绑定.

    :return: 扩展里的池类型; 扩展未构建时为 ``None``
    """
    try:
        from . import _slab_mt as native  # type: ignore[import-not-found]
    except ImportError:
        return None
    return native.SharedSlabPool


_EXTENSION = _load_extension()
# 扩展在就用扩展: 引擎静态链入, 每次调用都是普通 C 调用; 否则退回 ctypes 绑定
SharedSlabPool: Any = _CtypesPool if _EXTENSION is None else _EXTENSION


def binding() -> str:
    """当前生效的绑定.

    :return: ``"extension"`` 或 ``"ctypes"``
    """
    return "ctypes" if _EXTENSION is None else "extension"
