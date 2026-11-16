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
    """取访问令牌: 参数优先, 其次按域名推出的 `GITEE_TOKEN`。

    :param token: 显式给出的令牌
    :return: 令牌文本
    :raises GitHostError: 未给参数且配置项为空
    """
    return token or require_token(TOKEN_ENV)


def repo_name(repo: str | None = None) -> str:
    """仓库标识 `owner/name`: 参数 → `GITEE_REPO` → 当前仓库 origin → 内置默认值。

    :param repo: 显式给出的仓库标识
    :return: 规范化的 `owner/name`
    :raises GitHostError: 标识不是 `owner/name` 形态
    """
    owner, name = split_repo(repo, REPO_ENV, default=origin_repo() or DEFAULT_REPO)
    return f"{owner}/{name}"


def pull_payload(head: str, base: str, title: str, body: str = "",
                 *, draft: bool = False) -> dict[str, str]:
    """建 PR 的表单字段; 干跑与真发共用这一份。

    :param head: 源分支; 跨仓库时写 `namespace:branch`
    :param base: 目标分支
    :param title: 标题
    :param body: 正文
    :param draft: 是否为草稿 PR
    :return: 表单字段
    :raises GitHostError: 传了 `draft=True`(平台不支持草稿 PR)
    """
    if draft:
        raise GitHostError("Gitee 的建 PR 接口不支持草稿 PR; 草稿 PR 请用 --host github")
    return {"head": head, "base": base, "title": title, "body": body}


def _request(method: str, path: str, *, token: str | None = None,
             payload: dict | None = None) -> Any:
    """发一次 Gitee 接口请求(令牌走表单)

    :param method: HTTP 方法
    :param path: 相对 `BASE` 的路径
    :param token: 访问令牌
    :param payload: 表单字段
    :return: 响应 JSON; 响应体为空时返回 `None`
    :raises GitHostError: 状态码 >= 400
    """
    return request(method, f"{BASE}{path}", token=token or "",
                   auth="query", data=payload)


def create_pr(head: str, base: str, title: str, body: str = "",
              *, draft: bool = False, repo: str | None = None,
              token: str | None = None) -> dict[str, Any]:
    """新建 PR, 回显编号、链接、状态与两端分支。

    :param head: 源分支
    :param base: 目标分支
    :param title: 标题
    :param body: 正文
    :param draft: 是否为草稿 PR
    :param repo: 仓库标识; 缺省按 `repo_name()` 推导
    :param token: 访问令牌; 缺省读配置项
    :return: 摘要字典
    :raises GitHostError: 参数非法、缺令牌或接口失败
    """
    validate_pull(head, base, title)
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/pulls", token=_token(token),
                      payload=pull_payload(head, base, title, body, draft=draft)) or {}
    return pull_summary(record, head, base)
