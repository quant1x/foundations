# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`os_page_size` 的用例: 取值合法且可缓存。

运行: python -m mpr.base.device_test
"""

from mpr.base.device import os_page_size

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


size = os_page_size()
check("正整数", size > 0, f"size={size}")
check("2 的幂", size & (size - 1) == 0, f"size={size}")
check("缓存后取值一致", os_page_size() == size)

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
