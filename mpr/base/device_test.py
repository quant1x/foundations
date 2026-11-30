# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`os_page_size` 的用例: 取值合法、两条平台分支与失败口径。

运行: python -m mpr.base.device_test
"""

import ctypes
import os
import sys
import types

from mpr.base.device import cpu_num, max_procs, os_page_size

_failures = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def fresh() -> int:
    """清掉缓存后取一次页大小, 让每个分支都真正执行

    :return: 页大小
    """
    os_page_size.cache_clear()
    try:
        return os_page_size()
    finally:
        os_page_size.cache_clear()


def expect_error(name: str, func) -> None:
    """断言调用抛 RuntimeError

    :param name: 用例名
    :param func: 被调用的函数
    """
    try:
        func()
    except RuntimeError:
        check(name, True)
    except Exception as exc:  # noqa: BLE001 - 用例需要报告实际类型
        check(name, False, f"实际抛 {type(exc).__name__}: {exc}")
    else:
        check(name, False, "未抛 RuntimeError")


size = fresh()
check("正整数", size > 0, f"size={size}")
check("2 的幂", size & (size - 1) == 0, f"size={size}")
check("CPU 核数", cpu_num() > 0)
check("最大进程数", max_procs() == cpu_num() // 2)

# POSIX 分支: 用假的 sysconf 在任何平台上都走一遍
saved_platform = sys.platform
saved_sysconf = getattr(os, "sysconf", None)
try:
    sys.platform = "linux"
    os.sysconf = lambda name: 8192  # pyright: ignore[reportAttributeAccessIssue]
    check("POSIX 分支", fresh() == 8192)
    os.sysconf = lambda name: 3  # pyright: ignore[reportAttributeAccessIssue]
    expect_error("POSIX 非法值", fresh)
    os.sysconf = lambda name: (_ for _ in ()).throw(  # pyright: ignore[reportAttributeAccessIssue]
        OSError("boom")
    )
    expect_error("POSIX 取不到值", fresh)
finally:
    sys.platform = saved_platform
    if saved_sysconf is None:
        del os.sysconf  # pyright: ignore[reportAttributeAccessIssue]
    else:
        os.sysconf = saved_sysconf  # pyright: ignore[reportAttributeAccessIssue]

# Windows 分支: 用假的 GetSystemInfo 在任何平台上都走一遍
saved_windll = getattr(ctypes, "windll", None)


def make_windll(value: int):
    """造一个只填 dwPageSize 的 kernel32

    :param value: 要写入的页大小
    :return: 可挂到 ctypes.windll 的假对象
    """

    class Kernel32:
        @staticmethod
        def GetSystemInfo(buffer) -> None:
            ctypes.c_uint32.from_buffer(buffer, 4).value = value

    return types.SimpleNamespace(kernel32=Kernel32())


try:
    sys.platform = "win32"
    ctypes.windll = make_windll(16384)
    check("Windows 分支", fresh() == 16384)
    ctypes.windll = make_windll(3)
    expect_error("Windows 非法值", fresh)
finally:
    sys.platform = saved_platform
    if saved_windll is None:
        del ctypes.windll
    else:
        ctypes.windll = saved_windll

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
