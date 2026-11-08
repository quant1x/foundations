# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""git 托管平台工具的共用层: HTTP / 配置 / git 状态推导。

私有包, 只依赖标准库、`requests` 与 `panshi.mpr.base.dotenv`; 不引用 `issue` / `pr`
等功能包, 依赖方向单向为 `<功能包>/* → _libs/*`。
"""

from __future__ import annotations

from .config import first_setting, require_token, setting
from .git import (current_branch, host_of, origin_head, origin_host, origin_repo,
                  origin_url, project_root, split_repo, token_env)
from .http import CodebergError, GitHostError, TIMEOUT, request

__all__ = [
    "CodebergError",
    "GitHostError",
    "TIMEOUT",
    "current_branch",
    "first_setting",
    "host_of",
    "origin_head",
    "origin_host",
    "origin_repo",
    "origin_url",
    "project_root",
    "request",
    "require_token",
    "setting",
    "split_repo",
    "token_env",
]
