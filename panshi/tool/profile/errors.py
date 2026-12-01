# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.profile 的异常类型.

CLI 按类型区分退出码: `UnsupportedError` / `MissingToolError` 退出 2, 其余 `ProfileError`
退出 1. 调用方只需捕获 `ProfileError`, 需要区分时再判子类.
"""

from __future__ import annotations


class ProfileError(RuntimeError):
    """profile 工具的通用错误: 输入非法、外部命令失败、产物为空."""


class UnsupportedError(ProfileError):
    """当前平台、工具链或语言没有可用实现; CLI 以退出码 2 结束."""


class MissingToolError(ProfileError):
    """需要的外部工具不在 PATH 上; CLI 以退出码 2 结束."""
