# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Gitee 的 Pull Request 接口: 新建。

`POST https://gitee.com/api/v5/repos/{owner}/{repo}/pulls`, `access_token` 与其它字段
一起走表单(`auth="query"`)。`head` 同仓库传分支名, 跨仓库传 `namespace:branch`, 原样透传。
Gitee 没有草稿 PR 字段, 传 `--draft` 时显式报错。
"""

from __future__ import annotations

from typing import Any

from .._libs import (GitHostError, origin_repo, request, require_token, split_repo,
                     token_env)
from ._common import pull_summary, validate_pull

HOST = "gitee"
SITE = "https://gitee.com"
BASE = f"{SITE}/api/v5"
DEFAULT_REPO = "quant1x/foundations"
TOKEN_ENV = token_env(SITE)
REPO_ENV = "GITEE_REPO"


def _token(token: str | None = None) -> str:
    """取访问令牌: 参数优先, 其次按域名推出的 `GITEE_TOKEN`。"""
    return token or require_token(TOKEN_ENV)


def repo_name(repo: str | None = None) -> str:
    """仓库标识 `owner/name`: 参数 → `GITEE_REPO` → 当前仓库 origin → 内置默认值。"""
    owner, name = split_repo(repo, REPO_ENV, default=origin_repo() or DEFAULT_REPO)
    return f"{owner}/{name}"


def pull_payload(head: str, base: str, title: str, body: str = "",
                 *, draft: bool = False) -> dict[str, str]:
    """建 PR 的表单字段; 干跑与真发共用这一份。"""
    if draft:
        raise GitHostError("Gitee 的建 PR 接口不支持草稿 PR; 草稿 PR 请用 --host github")
    return {"head": head, "base": base, "title": title, "body": body}


def _request(method: str, path: str, *, token: str | None = None,
             payload: dict | None = None) -> Any:
    return request(method, f"{BASE}{path}", token=token or "",
                   auth="query", data=payload)


def create_pr(head: str, base: str, title: str, body: str = "",
              *, draft: bool = False, repo: str | None = None,
              token: str | None = None) -> dict[str, Any]:
    """新建 PR, 回显编号、链接、状态与两端分支。"""
    validate_pull(head, base, title)
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/pulls", token=_token(token),
                      payload=pull_payload(head, base, title, body, draft=draft)) or {}
    return pull_summary(record, head, base)
