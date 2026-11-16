# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""git 仓库状态与托管地址推导: 项目根、远端、域名、仓库标识、当前分支与默认分支。

只读取本地 git 状态, 不联网; 除 `origin_url()` 外全部可由 `subprocess` 打桩复现。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .config import first_setting
from .http import GitHostError


def project_root() -> Path:
    """当前项目根: 从工作目录往上找第一个带 .git 或 pyproject.toml 的目录。

    以工作目录为准, 而不是按模块文件位置推 —— 装到 site-packages 后模块位置与
    要操作的项目无关, 令牌会静默读不到。找不到标记时退回工作目录本身。

    :return: 项目根目录
    """
    cwd = Path.cwd()
    for parent in (cwd, *cwd.parents):
        if (parent / ".git").exists() or (parent / "pyproject.toml").exists():
            return parent
    return cwd


def host_of(url: str) -> str:
    """取仓库地址域名的第一段: `x.y` / `x.y.z` 都归到 `x`。

    认三种写法: `https://host/owner/repo.git`、`ssh://git@host/owner/repo.git`、
    `git@host:owner/repo.git`; 带端口或 `git@` 前缀一并剥掉。返回小写的第一段,
    取不到返回空串。

    :param url: 仓库地址
    :return: 域名第一段(小写); 取不到时为空串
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

    :param host: 域名或仓库地址
    :return: 令牌的配置键
    :raises GitHostError: 取不到域名第一段
    """
    first = host_of(host).upper().replace('-', '_')
    if not first:
        raise GitHostError('无法从仓库地址取域名第一段, 请显式指定 host')
    return f"{first}_TOKEN"


def split_repo(value: str | None, *env_names: str, default: str = "") -> tuple[str, str]:
    """把 `owner/name` 拆成两段; 参数 → `.env`/环境变量 → 默认值。

    :param value: 显式给出的仓库标识
    :param env_names: 候选配置项名, 按优先级排列
    :param default: 全部为空时的默认值
    :return: `(owner, name)`
    :raises GitHostError: 标识不是 `owner/name` 形态
    """
    text = (value or first_setting(*env_names) or default).strip()
    if text.count("/") != 1 or not all(text.split("/")):
        raise GitHostError(f"仓库标识不合法: {text!r}, 应形如 owner/name")
    owner, repo = text.split("/")
    return owner, repo


def _git(*args: str) -> str:
    """在项目根跑一条只读 git 命令, 失败返回空串。

    :param args: git 子命令与参数
    :return: 命令输出(去首尾空白); 失败时为空串
    """
    try:
        return subprocess.check_output(
            ["git", *args], cwd=project_root(), stderr=subprocess.DEVNULL, text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def origin_url() -> str:
    """当前仓库 origin 远端地址; 非 git 仓库 / 无 origin / 无 git 时返回空串。

    :return: 远端地址
    """
    return _git("remote", "get-url", "origin")


def origin_host() -> str:
    """当前仓库 origin 远端域名第一段; 无 origin 时返回空串。

    :return: 域名第一段(小写)
    """
    return host_of(origin_url())


def origin_repo() -> str:
    """当前仓库 origin 远端地址里的 `owner/name`; 取不到返回空串。

    认三种写法: `https://host/owner/repo.git`、`ssh://git@host/owner/repo.git`、
    `git@host:owner/repo.git`; 端口与 `.git` 后缀一并剥掉。

    :return: `owner/name`; 取不到时为空串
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


def current_branch() -> str:
    """当前检出分支名; detached HEAD 时抛错, 由调用方要求显式给 `--head`。

    :return: 分支名
    :raises GitHostError: 处于 detached HEAD
    """
    branch = _git("symbolic-ref", "--short", "HEAD")
    if not branch:
        raise GitHostError("当前处于 detached HEAD, 无法推导源分支; 请用 --head 指定")
    return branch


def origin_head() -> str:
    """远端默认分支名(读本地 `refs/remotes/origin/HEAD`), 不联网。

    本地没有该符号引用时抛错, 由调用方要求显式给 `--base`。

    :return: 默认分支名
    :raises GitHostError: 本地没有 `refs/remotes/origin/HEAD`
    """
    ref = _git("symbolic-ref", "refs/remotes/origin/HEAD")
    prefix = "refs/remotes/origin/"
    if not ref.startswith(prefix) or not ref[len(prefix):]:
        raise GitHostError("本地没有 refs/remotes/origin/HEAD, 无法推导目标分支; 请用 --base 指定")
    return ref[len(prefix):]
