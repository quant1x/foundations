# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单工具的公共部件: 数据模型、配置读取、请求发送。

各托管方的差异收在各自的 `_api.py` 里(路径、字段名、鉴权方式、状态枚举), 这里只放**与平台无关**
的部分, 免得每接一家就抄一遍。

鉴权形态：Gitea 使用 token 请求头，GitHub 使用授权请求头，Gitee 使用 access_token 查询/表单参数。
令牌默认取 `.env`（从工作目录向上找最近一份，`.env` 优先，其次同名环境变量），键名由仓库地址
域名第一段推出：`codeberg.org` → `CODEBERG_TOKEN`、`github.com` → `GITHUB_TOKEN`、
`gitee.com` → `GITEE_TOKEN`。取值顺序与解析由 `panshi.mpr.base.dotenv` 统一提供, 这里不再自备
一套 `.env` 解析。
之所以 `.env` 优先: 环境变量会被子进程继承, 并出现在崩溃报告、`ps e` 与 CI 日志里, 令牌放进去
等于扩散; `.env` 只在当前项目内可读且已入 `.gitignore`, 环境变量只留作临时覆盖的兜底。
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from panshi.mpr.base.dotenv import env as _env

TIMEOUT = 30


class GitHostError(RuntimeError):
    """接口调用失败: 带状态码与响应片段, 让调用方知道是鉴权、参数还是路径问题。"""

    def __init__(self, message: str, status: int | None = None, detail: str = ""):
        self.status = status
        self.detail = detail
        super().__init__(message if not detail else f"{message}: {detail}")


# 兼容旧名(Codeberg 时代的调用方与文档)
CodebergError = GitHostError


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


def project_root() -> Path:
    """当前项目根: 从工作目录往上找第一个带 .git 或 pyproject.toml 的目录。

    以工作目录为准, 而不是按模块文件位置推 —— 装到 site-packages 后模块位置与
    要操作的项目无关, 令牌会静默读不到。找不到标记时退回工作目录本身。
    """
    cwd = Path.cwd()
    for parent in (cwd, *cwd.parents):
        if (parent / ".git").exists() or (parent / "pyproject.toml").exists():
            return parent
    return cwd


def setting(name: str) -> str:
    """取配置项: `.env` 优先, 其次同名环境变量 —— 顺序由 `panshi.mpr.base.dotenv` 定义。"""
    return _env(name)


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


def host_of(url: str) -> str:
    """取仓库地址域名的第一段: `x.y` / `x.y.z` 都归到 `x`。

    认三种写法: `https://host/owner/repo.git`、`ssh://git@host/owner/repo.git`、
    `git@host:owner/repo.git`; 带端口或 `git@` 前缀一并剥掉。返回小写的第一段,
    取不到返回空串。
    """
    text = (url or "").strip()
    if not text:
        return ""
    if "://" in text:
        text = text.split("://", 1)[1].split("@")[-1].split("/", 1)[0]
    elif "@" in text and ":" in text:
        text = text.split("@", 1)[1]
    text = text.split("/", 1)[0].split(":", 1)[0]
    return text.split(".", 1)[0].strip().lower()


def token_env(host: str) -> str:
    """令牌配置键: 域名第一段大写 + `_TOKEN`。

    `codeberg.org` → `CODEBERG_TOKEN`, `github.com` → `GITHUB_TOKEN`,
    `gitee.com` → `GITEE_TOKEN`; 多段域名只取第一段, 连字符换成下划线。
    """
    first = host_of(host).upper().replace('-', '_')
    if not first:
        raise GitHostError('无法从仓库地址取域名第一段, 请显式指定 host')
    return f"{first}_TOKEN"


def origin_url() -> str:
    """当前仓库 origin 远端地址; 非 git 仓库 / 无 origin / 无 git 时返回空串。"""
    try:
        return subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            cwd=project_root(), stderr=subprocess.DEVNULL, text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def origin_host() -> str:
    """当前仓库 origin 远端域名第一段; 无 origin 时返回空串。"""
    return host_of(origin_url())


def origin_repo() -> str:
    """当前仓库 origin 远端地址里的 `owner/name`; 取不到返回空串。

    认三种写法: `https://host/owner/repo.git`、`ssh://git@host/owner/repo.git`、
    `git@host:owner/repo.git`; 端口与 `.git` 后缀一并剥掉。
    """
    url = origin_url()
    if not url:
        return ""
    if "://" in url:
        path = url.split("://", 1)[1].split("/", 1)[-1]
    elif "@" in url and ":" in url:
        path = url.split(":", 1)[1]
    else:
        return ""
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or not all(parts):
        return ""
    return f"{parts[0]}/{parts[1]}"


def split_repo(value: str | None, *env_names: str, default: str = "") -> tuple[str, str]:
    """把 `owner/name` 拆成两段; 参数 → `.env`/环境变量 → 默认值。"""
    text = (value or first_setting(*env_names) or default).strip()
    if text.count("/") != 1 or not all(text.split("/")):
        raise GitHostError(f"仓库标识不合法: {text!r}, 应形如 owner/name")
    owner, repo = text.split("/")
    return owner, repo


def request(method: str, url: str, *, token: str = "", auth: str = "header",
            params: dict | None = None, data: dict | None = None,
            json_body: dict | None = None) -> Any:
    """发一次请求; 4xx/5xx 一律抛 `GitHostError`, 不返回半成品。

    `auth="header"`: Gitea 的 `Authorization: token <TOKEN>`;
    `auth="bearer"`: GitHub authorization-header authentication;
    `auth="query"` : Gitee 的 `access_token` 参数(查询串或表单, 按请求体形态自动选)。
    """
    headers = {"Accept": "application/json"}
    if auth == "bearer":
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    query = dict(params or {})
    form = dict(data or {})
    if token:
        if auth == "header":
            headers["Authorization"] = f"token {token}"
        elif auth == "bearer":
            headers["Authorization"] = " ".join(("Bearer", token))
        elif json_body is not None:
            json_body = {**json_body, "access_token": token}
        elif form:
            form["access_token"] = token
        else:
            query["access_token"] = token
    response = requests.request(method, url, headers=headers, params=query or None,
                                data=form or None, json=json_body, timeout=TIMEOUT)
    if response.status_code >= 400:
        raise GitHostError(f"{method} {url} 失败(HTTP {response.status_code})",
                           status=response.status_code, detail=response.text.strip()[:300])
    if not response.content:
        return None
    return response.json()
