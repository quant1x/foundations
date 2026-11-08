# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Codeberg(Gitea) 的 Pull Request 接口: 新建。

`POST /repos/{owner}/{repo}/pulls`, 用 `Authorization: token <TOKEN>` 请求头鉴权。
"""

from __future__ import annotations

from typing import Any

from .._libs import (GitHostError, origin_repo, request, require_token, split_repo,
                     token_env)

HOST = "codeberg"
SITE = "https://codeberg.org"
API_BASE = f"{SITE}/api/v1"
DEFAULT_REPO = "quant1x/foundations"
TOKEN_ENV = token_env(SITE)
REPO_ENV = "CODEBERG_REPO"


def _token(token: str | None = None) -> str:
    """取访问令牌: 参数优先, 其次按域名推出的 `CODEBERG_TOKEN`。"""
    return token or require_token(TOKEN_ENV)


def repo_name(repo: str | None = None) -> str:
    """仓库标识 `owner/name`: 参数 → `CODEBERG_REPO` → 当前仓库 origin → 内置默认值。"""
    owner, name = split_repo(repo, REPO_ENV, default=origin_repo() or DEFAULT_REPO)
    return f"{owner}/{name}"


def pull_payload(head: str, base: str, title: str, body: str = "") -> dict[str, str]:
    """建 PR 的报文; 干跑与真发共用这一份, 免得两处字段走样。"""
    return {"head": head, "base": base, "title": title, "body": body}


def _request(method: str, path: str, *, token: str | None = None,
             payload: dict | None = None) -> Any:
    return request(method, f"{API_BASE}{path}", token=token or "",
                   auth="header", json_body=payload)


def create_pr(head: str, base: str, title: str, body: str = "",
              *, repo: str | None = None, token: str | None = None) -> dict[str, Any]:
    """新建 PR, 回显编号、链接、状态与两端分支。

    标题与两端分支在发请求前校验; 空值、`head == base` 一律显式报错。
    """
    if not title.strip():
        raise GitHostError("PR 标题不能为空")
    if not head.strip() or not base.strip():
        raise GitHostError("源分支与目标分支都不能为空")
    if head == base:
        raise GitHostError(f"源分支与目标分支相同: {head}")
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/pulls", token=_token(token),
                      payload=pull_payload(head, base, title, body)) or {}
    return {
        "number": record.get("number") or 0,
        "url": record.get("html_url") or "",
        "state": record.get("state") or "",
        "head": (record.get("head") or {}).get("ref") or head,
        "base": (record.get("base") or {}).get("ref") or base,
    }
