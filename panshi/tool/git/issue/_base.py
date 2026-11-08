# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单工具的数据模型与共用件曝光面。

三个工单数据模型留在本功能内; HTTP 与鉴权、配置读取、git 仓库与远端推导由
`panshi.tool.git._libs` 提供, 这里重新导出, provider 与 CLI 的 import 保持稳定。

各托管方的差异收在各自的 provider 模块里(路径、字段名、鉴权方式、状态枚举)。
"""

from __future__ import annotations

from dataclasses import dataclass

from .._libs import (CodebergError, GitHostError, TIMEOUT, current_branch, first_setting,
                     host_of, origin_head, origin_host, origin_repo, origin_url,
                     project_root, request, require_token, setting, split_repo, token_env)

__all__ = [
    "CodebergError",
    "GitHostError",
    "Issue",
    "Label",
    "Milestone",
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


@dataclass(frozen=True)
class Issue:
    """一张工单的可读摘要: 内容之外, 把属性与时间一并带出来。"""

    number: int | str  # Gitee 的工单编号是字符串(IKRKC9), Gitea 是整数
    title: str
    state: str
    url: str
    state_detail: str = ""  # Gitee 的工作项状态名(待办的/进行中/已完成/已拒绝)
    body: str = ""
    labels: tuple[str, ...] = ()
    assignees: tuple[str, ...] = ()
    milestone: str = ""
    due_date: str = ""
    created_at: str = ""
    closed_at: str = ""
    issue_id: int | str | None = None


@dataclass(frozen=True)
class Label:
    """仓库标签: 建单时按名字引用, 这里给出 ID 与配色。"""

    id: int
    name: str
    color: str = ""
    description: str = ""
    exclusive: bool = False


@dataclass(frozen=True)
class Milestone:
    """里程碑: 一批工单的共同截止点。"""

    id: int
    title: str
    state: str = ""
    due_on: str = ""
    open_issues: int = 0
    closed_issues: int = 0
    description: str = ""
