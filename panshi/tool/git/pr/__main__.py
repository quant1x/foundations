# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `labs-git-pr create`。

托管方由 `--host` 选(缺省取 origin 远端域名的第一段, 再退回 codeberg); 三家已实现,
其余 host 在分发前显式抛"未实现"。`--head` 缺省取当前分支, `--base`
缺省读本地 `refs/remotes/origin/HEAD`, 都在本地推导, 不联网。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mpr.base import console
from panshi import __version__

from . import codeberg as _codeberg
from . import gitee as _gitee
from . import github as _github
from .._libs import GitHostError, current_branch, origin_head, origin_host

HOSTS = ("codeberg", "gitee", "github")
DEFAULT_HOST = "codeberg"
IMPLEMENTED = {"codeberg": _codeberg, "gitee": _gitee, "github": _github}
API = _codeberg


def _body_of(args: argparse.Namespace) -> str:
    """正文来源: `--body-file` 优先(便于写长文与多行), 其次 `--body`。

    :param args: 已解析的命令行参数
    :return: 正文文本; 两处都没给时为空串
    """
    if getattr(args, "body_file", ""):
        return Path(args.body_file).read_text(encoding="utf-8")
    return getattr(args, "body", "") or ""


def _provider_of(host: str):
    """按 host 取 provider; 未落地的托管方显式报错, 不静默降级。

    :param host: 托管方名
    :return: 该托管方的实现模块
    :raises NotImplementedError: 该托管方尚未实现
    """
    if host not in IMPLEMENTED:
        raise NotImplementedError(f"pr 的 {host} 适配器未实现; 已实现 codeberg / gitee / github")
    return IMPLEMENTED[host]


def _cmd_create(args: argparse.Namespace) -> int:
    """`create` 子命令: 校验分支与标题, 打印干跑报文或真发请求

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    :raises GitHostError: 标题为空、分支为空, 或两端相同
    """
    head = (args.head or current_branch()).strip()
    base = (args.base or origin_head()).strip()
    title = (args.title or "").strip()
    body = _body_of(args)
    if not title:
        raise GitHostError("PR 标题不能为空")
    if not head or not base:
        raise GitHostError("源分支与目标分支都不能为空")
    if head == base:
        raise GitHostError(f"源分支与目标分支相同: {head}")

    slug = API.repo_name(args.repo)
    payload = API.pull_payload(head, base, title, body, draft=args.draft)
    if args.dry_run:
        print(json.dumps({"host": args.host, "repo": slug, "payload": payload},
                         ensure_ascii=False, indent=2))
        return 0

    result = API.create_pr(head, base, title, body, draft=args.draft, repo=slug)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("提示: 建 PR 前请确认源分支已推送到远端", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """构建命令行解析器

    :return: 载有 `create` 子命令的解析器
    """
    parser = argparse.ArgumentParser(prog="labs-git-pr",
                                     description="在 git 托管平台新建 Pull Request")
    parser.add_argument("-V", "--version", action="version",
                        version=f"%(prog)s {__version__}")
    parser.add_argument("--repo", default="", help="owner/name, 缺省取 .env/环境变量或当前仓库 origin")
    parser.add_argument("--host", default="", choices=("", *HOSTS),
                        help="托管方, 缺省取 origin 远端域名的第一段")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="新建 PR")
    create.add_argument("--title", required=True, help="PR 标题")
    create.add_argument("--head", default="", help="源分支, 缺省取当前分支")
    create.add_argument("--base", default="", help="目标分支, 缺省取远端默认分支")
    create.add_argument("--body", default="", help="正文")
    create.add_argument("--body-file", default="", help="从 UTF-8 文件读正文, 优先于 --body")
    create.add_argument("--draft", action="store_true", help="草稿 PR(仅 GitHub 支持)")
    create.add_argument("--dry-run", action="store_true", help="只打印报文, 不发请求")
    create.set_defaults(func=_cmd_create)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 入口: 定托管方后分派子命令

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码; 托管方不受支持或调用失败为 1
    """
    global API
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    host = args.host or origin_host() or DEFAULT_HOST
    if host not in HOSTS:
        print(f"失败: 不支持的 host: {host}", file=sys.stderr)
        return 1
    args.host = host
    try:
        API = _provider_of(host)
        return args.func(args)
    except (GitHostError, NotImplementedError) as exc:
        print(f"失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
