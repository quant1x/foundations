# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

from functools import cache
from multiprocessing import cpu_count
import os
import sys


def cpu_num() -> int:
    """
    获得CPU核数
    :return:
    """
    return cpu_count()


def max_procs() -> int:
    """
    最大可使用CPU核数
    默认使用一半的CPU资源
    :return:
    """
    num = cpu_num()
    return int(num / 2)


@cache
def os_page_size() -> int:
    """操作系统的内存页大小, 即页缓存的读改写粒度。

    POSIX 取 `sysconf(_SC_PAGE_SIZE)`, Windows 取 `GetSystemInfo().dwPageSize`。
    该值只用于决定一次读写覆盖几个缓存页, **不进任何持久化格式**: 库的页大小由调用方
    显式配置 (`panshi.wal.StoreConfig.page_size`), 否则同一份数据在不同主机上无法互相打开。

    :return: 页大小(字节), 恒为 2 的幂
    :raises RuntimeError: 取不到系统页大小, 或取到的不是 2 的幂
    """
    if sys.platform == "win32":
        import ctypes

        # SYSTEM_INFO 的前 8 字节是 wProcessorArchitecture / wReserved / dwPageSize
        info = ctypes.create_string_buffer(64)
        ctypes.windll.kernel32.GetSystemInfo(info)
        size = int(ctypes.c_uint32.from_buffer(info, 4).value)
    else:
        try:
            size = int(os.sysconf("SC_PAGE_SIZE"))
        except (AttributeError, ValueError, OSError) as exc:
            raise RuntimeError(f"无法获取系统页大小: {exc}") from exc

    if size <= 0 or size & (size - 1):
        raise RuntimeError(f"系统页大小异常: {size}")
    return size


if __name__ == '__main__':
    print(cpu_num())
    print(max_procs())
    print(os_page_size())
