# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.vendored — 以 vendor 方式引入的第三方源码目录的判定.

两条约定, 不需要任何配置:

1. 目录名是社区通行的第三方源码落点名 —— ``third_party`` / ``3rdparty`` /
   ``vendor`` / ``vendored`` / ``external`` / ``extern``, 连字符与下划线的写法
   变体、大小写都算 (``third-party``、``_vendor``、``3RD_PARTY``);
2. 目录内含 ``.git`` (目录, 或 submodule 的指针文件), 即嵌套仓库 —— 以 submodule
   或整仓 clone 引入的源码。

这类目录里的源码版权归上游: 头部不由本仓维护, 写头与检查都要整枝跳过; 其 import
也属上游自己的依赖, 不能与本仓依赖声明交叉核对。判定结果由 ``license_header``
的目录剪枝与 ``license_audit`` 的源码扫描共同使用, 保证两个工具的边界一致。
"""

from __future__ import annotations

from pathlib import Path

# 归一化 (小写, 去掉连字符与下划线) 后的第三方源码目录名
VENDORED_DIR_NAMES = frozenset(
    {"thirdparty", "3rdparty", "vendor", "vendored", "external", "extern"}
)


def _normalized(name: str) -> str:
    """目录名的归一化形式: 小写, 去掉连字符与下划线

    :param name: 目录名
    :return: 归一化后的名字
    """
    return name.lower().replace("-", "").replace("_", "")


def is_vendored(d: Path) -> bool:
    """目录 d 是否为 vendor 方式引入的第三方源码 (名字约定或嵌套仓库).

    :param d: 待判定的目录
    :return: 命中名字约定或含 `.git` 时为真
    """
    return _normalized(d.name) in VENDORED_DIR_NAMES or (d / ".git").exists()


__all__ = ["VENDORED_DIR_NAMES", "is_vendored"]
