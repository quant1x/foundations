# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""地区码 → 时区默认映射的用例: 已登记、未登记与空值。

运行: python -m panshi.data.region_test

这是**业务口径**的用例, 与 tzdb 无关; 未登记返回 `UTC` 是有意的默认值。
"""

from panshi.data import region

_failures = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情。

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def main() -> int:
    """跑全部用例。

    :return: 全过为 0, 有失败为 1
    """
    check("CN", region.timezone_of("CN") == "Asia/Shanghai")
    check("未登记退 UTC", region.timezone_of("DE") == "UTC")
    check("None 退 UTC", region.timezone_of(None) == "UTC")
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} 项 -> {', '.join(_failures)}")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
