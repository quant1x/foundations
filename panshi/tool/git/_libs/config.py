# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""配置项读取: `.env` 优先于系统环境变量, 顺序由 `panshi.mpr.base.dotenv` 定义。"""

from __future__ import annotations

from panshi.mpr.base.dotenv import env

from .http import GitHostError


def setting(name: str) -> str:
    """取配置项: `.env` 优先, 其次同名环境变量。"""
    return env(name)


def first_setting(*names: str) -> str:
    """按顺序取第一个非空配置项 —— 用于"新名字优先、旧名字兼容"。"""
    for name in names:
        value = setting(name)
        if value:
            return value
    return ""


def require_token(*names: str) -> str:
    """取访问令牌; 缺失即报错并提示去哪生成, 不静默降级成匿名。"""
    value = first_setting(*names)
    if not value:
        raise GitHostError(f"缺少访问令牌: 写进当前项目根 .env, 或用环境变量 {' 或 '.join(names)} 临时覆盖")
    return value
