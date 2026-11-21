# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`python -m panshi.tool` 入口: 本层只做索引, 真正的 CLI 在各自的子包/单文件工具里."""

from __future__ import annotations

from mpr.base import console

from . import iter_tool_names


def main() -> int:
    """打印本层可用的子包与调用方式, 只做索引不做实际功能

    :return: 进程退出码, 恒为 0
    """
    console.utf8_stdio()
    names = iter_tool_names()
    if names:
        print("panshi.tool 已注册子包:")
        for name in names:
            print(f"  python -m panshi.tool.{name}")
    else:
        print("panshi.tool 下没有子包。")
    print("调用方式: python -m panshi.tool.<name>  (如 python -m panshi.tool.license.audit)")
    print("单文件工具: python -m panshi.tool.run_module <python文件>")
    print("新增工具的结构约定见 panshi/tool/README.md。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
