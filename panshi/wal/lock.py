# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""跨进程文件锁: 整文件、共享 / 排它、阻塞 / 非阻塞。

POSIX 走 `fcntl` 整文件锁并在 `EINTR` 时重试; Windows 走 `LockFileEx`,
锁范围与 APR 一致(LengthLow / LengthHigh 各 `0xFFFFFFFF`)。同进程内按路径
登记持有者, 冲突直接失败——POSIX 的 `fcntl` 锁归进程所有, 不登记就会自己
把自己当成"已加锁"放行。锁冲突一律表现为 `BlockingIOError`。
"""

import ctypes
from ctypes import wintypes
import errno
import os
from pathlib import Path
from threading import Lock
from typing import BinaryIO

__all__ = ["FileLock", "acquire"]

_WRITERS: set[str] = set()
_READERS: dict[str, int] = {}
_GUARD = Lock()


def _drop(key: str, shared: bool) -> None:
    """撤销同进程登记。

    :param key: 锁文件的绝对路径
    :param shared: 是否为共享锁
    """
    with _GUARD:
        if shared:
            count = _READERS.get(key, 0) - 1
            if count > 0:
                _READERS[key] = count
            else:
                _READERS.pop(key, None)
        else:
            _WRITERS.discard(key)


class FileLock:
    """持有一把文件锁的句柄。

    :ivar path: 锁文件路径
    :ivar shared: 是否为共享锁
    :ivar handle: 打开的文件句柄
    """

    __slots__ = ("path", "shared", "handle")

    def __init__(self, path: Path, shared: bool, handle: BinaryIO | None) -> None:
        self.path = path
        self.shared = shared
        self.handle = handle

    def release(self) -> None:
        """释放锁并关闭句柄; 重复调用无副作用。"""
        if self.handle is None:
            return
        if os.name == "nt":
            _unlock_windows(self.handle)
        else:  # pragma: no cover - 平台分支
            _unlock_posix(self.handle)
        self.handle.close()
        self.handle = None
        _drop(str(self.path.resolve()), self.shared)

    def __enter__(self) -> "FileLock":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


if os.name == "nt":
    class _Overlapped(ctypes.Structure):
        """Windows OVERLAPPED 结构。"""

        _fields_ = [
            ("internal", ctypes.c_size_t),
            ("internal_high", ctypes.c_size_t),
            ("offset", wintypes.DWORD),
            ("offset_high", wintypes.DWORD),
            ("event", wintypes.HANDLE),
        ]

    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _LOCKFILE_FAIL_IMMEDIATELY = 0x0000_0001
    _LOCKFILE_EXCLUSIVE_LOCK = 0x0000_0002

    def _lock_windows(handle: BinaryIO, shared: bool, blocking: bool) -> None:  # pragma: no cover - 平台分支
        flags = _LOCKFILE_EXCLUSIVE_LOCK if not shared else 0
        if not blocking:
            flags |= _LOCKFILE_FAIL_IMMEDIATELY
        overlapped = _Overlapped()
        descriptor = handle.fileno()
        if (
            _KERNEL32.LockFileEx(
                wintypes.HANDLE(msvcrt_get_osfhandle(descriptor)),
                flags,
                0,
                0xFFFFFFFF,
                0xFFFFFFFF,
                ctypes.byref(overlapped),
            )
            == 0
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def _unlock_windows(handle: BinaryIO) -> None:  # pragma: no cover - 平台分支
        overlapped = _Overlapped()
        descriptor = handle.fileno()
        if (
            _KERNEL32.UnlockFileEx(
                wintypes.HANDLE(msvcrt_get_osfhandle(descriptor)),
                0,
                0xFFFFFFFF,
                0xFFFFFFFF,
                ctypes.byref(overlapped),
            )
            == 0
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def msvcrt_get_osfhandle(descriptor: int) -> int:  # pragma: no cover - 平台分支
        """把文件描述符换成 Win32 句柄。

        :param descriptor: `fileno()` 返回的描述符
        :return: 原生句柄
        """
        import msvcrt

        return msvcrt.get_osfhandle(descriptor)

else:  # pragma: no cover - 平台分支

    def _lock_windows(handle: BinaryIO, shared: bool, blocking: bool) -> None:
        raise NotImplementedError

    def _unlock_windows(handle: BinaryIO) -> None:
        raise NotImplementedError


def _lock_posix(handle: BinaryIO, shared: bool, blocking: bool) -> None:  # pragma: no cover - 平台分支
    import fcntl

    operation = fcntl.LOCK_SH if shared else fcntl.LOCK_EX  # type: ignore[attr-defined]
    if not blocking:
        operation |= fcntl.LOCK_NB  # type: ignore[attr-defined]
    while True:
        try:
            fcntl.lockf(handle.fileno(), operation, 0, 0, os.SEEK_SET)  # type: ignore[attr-defined]
            return
        except InterruptedError:
            continue


def _unlock_posix(handle: BinaryIO) -> None:  # pragma: no cover - 平台分支
    import fcntl

    fcntl.lockf(handle.fileno(), fcntl.LOCK_UN, 0, 0, os.SEEK_SET)  # type: ignore[attr-defined]


def acquire(path: Path | str, *, shared: bool = False, blocking: bool = True) -> FileLock:
    """取整文件锁。

    :param path: 锁文件路径
    :param shared: 共享锁(读者); 否则排它锁(写者)
    :param blocking: 是否等待; 仅约束跨进程锁, 同进程冲突直接失败
    :return: 锁句柄
    :raises BlockingIOError: 非阻塞且锁已被占用, 或同进程内冲突
    """
    path = Path(path)
    key = str(path.resolve())
    with _GUARD:
        if shared:
            if key in _WRITERS:
                raise BlockingIOError(0, "库正在被写入")
            _READERS[key] = _READERS.get(key, 0) + 1
        else:
            if key in _WRITERS or key in _READERS:
                raise BlockingIOError(0, "库已被其他写者占用")
            _WRITERS.add(key)

    def drop() -> None:
        _drop(key, shared)

    handle: BinaryIO | None = None
    try:
        handle = open(path, "a+b")
        if os.name == "nt":
            _lock_windows(handle, shared, blocking)
        else:  # pragma: no cover - 平台分支
            _lock_posix(handle, shared, blocking)
    except BaseException as exc:
        if handle is not None:
            handle.close()
        drop()
        if isinstance(exc, OSError) and _locked_by_peer(exc):
            reason = "库正在被写入" if shared else "库已被其他写者占用"
            raise BlockingIOError(exc.errno or 0, reason) from exc
        raise
    return FileLock(path, shared, handle)


def _locked_by_peer(exc: OSError) -> bool:
    """判断打开或加锁失败是否因为对面持有冲突的锁。

    :param exc: 打开或加锁时的异常
    :return: 是锁冲突返回 `True`
    """
    if os.name == "nt":
        return getattr(exc, "winerror", None) == 33
    return exc.errno in (errno.EACCES, errno.EAGAIN)  # pragma: no cover - 平台分支
