# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""配置项读取: `.env` 优先于系统环境变量, 顺序由 `mpr.base.dotenv` 定义。"""

from __future__ import annotations

from mpr.base.dotenv import env

from .http import GitHostError


def setting(name: str) -> str:
    """取配置项: `.env` 优先, 其次同名环境变量。

    :param name: 配置项名(即环境变量名)
    :return: 配置值; 未设置时为空串
    """
    return env(name)


def first_setting(*names: str) -> str:
    """按顺序取第一个非空配置项 —— 用于"新名字优先、旧名字兼容"。

    :param names: 候选配置项名, 按优先级排列
    :return: 第一个非空值; 全部为空时为空串
    """
    for name in names:
        value = setting(name)
        if value:
            return value
    return ""


def require_token(*names: str) -> str:
    """取访问令牌; 缺失即报错并提示去哪生成, 不静默降级成匿名。

    :param names: 候选配置项名, 按优先级排列
    :return: 令牌文本
    :raises GitHostError: 全部候选都为空
    """
    value = first_setting(*names)
    if not value:
        keys = " 或 ".join(names)
        raise GitHostError(
            f"缺少访问令牌: 在项目根 .env 或 ~/.env 写 {keys}=<token>; "
            f"也可用同名环境变量临时覆盖 (项目根 .env 优先)"
        )
    return value
