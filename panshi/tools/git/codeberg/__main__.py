# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `python -m panshi.tools.git.codeberg <create|edit|show|list|comment|label|milestone>`。

令牌与仓库从环境变量或仓库根 `.env` 取(`CODEBERG_TOKEN` / `CODEBERG_REPO`), 避免敏感串
留在 shell 历史里; `--repo` 只用于临时指向别的仓库。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from ._api import (DEFAULT_REPO, CodebergError, Issue, add_comment, create_issue,
                   create_label, create_milestone, get_issue, list_issues, list_labels,
                   list_milestones, update_issue, update_label)


def _body_of(args: argparse.Namespace) -> str:
    """正文来源: `--body-file` 优先(便于写长文与多行), 其次 `--body`。"""
    if getattr(args, "body_file", ""):
        return Path(args.body_file).read_text(encoding="utf-8")
    return getattr(args, "body", "") or ""


def _print_issue(issue: Issue, detail: bool = False) -> None:
    """一行摘要; `detail=True` 时把属性与时间摊开, 便于逐单核对。"""
    labels = ",".join(issue.labels) or "-"
    print(f"#{issue.number}\t{issue.state}\t{labels}\t{issue.title}")
    if not detail:
        print(issue.url)
        return
    print(f"    里程碑: {issue.milestone or '-'}    截止: {(issue.due_date or '-')[:10]}")
    print(f"    指派: {','.join(issue.assignees) or '-'}")
    print(f"    创建: {issue.created_at or '-'}    关闭: {issue.closed_at or '-'}")
    print(f"    {issue.url}")


def _cmd_create(args: argparse.Namespace) -> int:
    body = _body_of(args)
    if args.dry_run:
        print(json.dumps({"repo": args.repo or DEFAULT_REPO, "title": args.title, "body": body,
                          "labels": args.label, "assignees": args.assignee,
                          "due_date": args.due, "milestone": args.milestone, "closed": args.close},
                         ensure_ascii=False, indent=2))
        return 0
    issue = create_issue(args.title, body, args.label, args.assignee, args.due,
                         args.milestone, repo=args.repo, closed=args.close)
    print(f"已建单 #{issue.number}")
    _print_issue(issue, detail=True)
    return 0


def _cmd_edit(args: argparse.Namespace) -> int:
    body = _body_of(args) if (args.body or args.body_file) else None
    issue = update_issue(args.index, title=args.title, body=body,
                         labels=args.label or None, assignees=args.assignee or None,
                         due_date=args.due, milestone=args.milestone, state=args.state,
                         repo=args.repo)
    print(f"已更新 #{issue.number}")
    _print_issue(issue, detail=True)
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    _print_issue(get_issue(args.index, repo=args.repo), detail=True)
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    issues = list_issues(state=args.state, limit=args.limit, query=args.query, repo=args.repo)
    if not issues:
        print("(没有符合条件的工单)")
        return 0
    for issue in issues:
        _print_issue(issue)
    return 0


def _cmd_comment(args: argparse.Namespace) -> int:
    url = add_comment(args.index, _body_of(args), repo=args.repo)
    print(url or f"#{args.index} 已追加评论")
    return 0


def _cmd_label(args: argparse.Namespace) -> int:
    if args.action == "list":
        labels = list_labels(repo=args.repo)
        for label in labels:
            mark = "互斥" if label.exclusive else "  "
            print(f"{label.id}	{mark}	#{label.color}	{label.name}	{label.description}")
        if not labels:
            print("(仓库还没有标签)")
        return 0
    if args.action == "edit":
        label = update_label(args.id, name=args.name, color=args.color,
                             description=args.description, exclusive=args.exclusive,
                             repo=args.repo)
        print(f"已改标签 {label.name}(#{label.color}) exclusive={label.exclusive}")
        return 0
    label = create_label(args.name, args.color, args.description, repo=args.repo,
                         exclusive=args.exclusive)
    print(f"已建标签 {label.name}(#{label.color}) exclusive={label.exclusive}")
    return 0


def _cmd_milestone(args: argparse.Namespace) -> int:
    if args.action == "list":
        for item in list_milestones(args.state, repo=args.repo):
            print(f"{item.id}\t{item.state}\t{(item.due_on or '-')[:10]}\t{item.title}\t"
                  f"({item.closed_issues}/{item.open_issues + item.closed_issues})")
        return 0
    item = create_milestone(args.title, args.due, args.description, repo=args.repo)
    print(f"已建里程碑 {item.title} id={item.id} 截止={item.due_on or '-'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="labs-git-issue",
                                     description="把需求写进 Codeberg 工单并维护属性")
    parser.add_argument("--repo", default="", help="owner/name, 缺省取 CODEBERG_REPO 或本仓库")
    parser.add_argument("--host", default="", help="托管方, 目前仅 codeberg(缺省)")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_body_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--body", default="", help="正文")
        p.add_argument("--body-file", default="", help="从文件读正文(UTF-8), 优先于 --body")

    create = sub.add_parser("create", help="新建工单")
    create.add_argument("--title", required=True, help="标题(一句话说清要做什么)")
    add_body_args(create)
    create.add_argument("--label", action="append", default=[], help="标签名, 可重复")
    create.add_argument("--assignee", action="append", default=[], help="指派用户名, 可重复")
    create.add_argument("--due", default="", help="截止日期 YYYY-MM-DD")
    create.add_argument("--milestone", default="", help="里程碑标题或 ID")
    create.add_argument("--close", action="store_true", help="建成即关闭(补录历史需求)")
    create.add_argument("--dry-run", action="store_true", help="只打印报文, 不发请求")
    create.set_defaults(func=_cmd_create)

    edit = sub.add_parser("edit", help="改工单(只改传入的字段)")
    edit.add_argument("--index", type=int, required=True, help="工单号(不带 #)")
    edit.add_argument("--title", default=None, help="新标题")
    add_body_args(edit)
    edit.add_argument("--label", action="append", default=[], help="标签名(整组替换)")
    edit.add_argument("--assignee", action="append", default=[], help="指派用户名(整组替换)")
    edit.add_argument("--due", default=None, help="截止日期 YYYY-MM-DD; 传空串表示清除")
    edit.add_argument("--milestone", default=None, help="里程碑标题或 ID")
    edit.add_argument("--state", default=None, choices=("open", "closed"), help="状态")
    edit.set_defaults(func=_cmd_edit)

    show = sub.add_parser("show", help="看单张工单的全部字段")
    show.add_argument("--index", type=int, required=True)
    show.set_defaults(func=_cmd_show)

    listing = sub.add_parser("list", help="列工单")
    listing.add_argument("--state", default="open", choices=("open", "closed", "all"))
    listing.add_argument("--limit", type=int, default=30, help="最多几条(上限 50)")
    listing.add_argument("--query", default="", help="按关键词搜索")
    listing.set_defaults(func=_cmd_list)

    comment = sub.add_parser("comment", help="给工单追加评论")
    comment.add_argument("--index", type=int, required=True)
    add_body_args(comment)
    comment.set_defaults(func=_cmd_comment)

    label = sub.add_parser("label", help="仓库标签")
    label_sub = label.add_subparsers(dest="action", required=True)
    label_sub.add_parser("list", help="列标签")
    label_create = label_sub.add_parser("create", help="建标签")
    label_create.add_argument("--name", required=True, help="带 scope 前缀, 如 status/已完成")
    label_create.add_argument("--color", default="#ededed", help="六位十六进制, 如 #1f6feb")
    label_create.add_argument("--description", default="")
    label_create.add_argument("--exclusive", action="store_true",
                              help="作用域内互斥(仅结案类使用, 名字须含 /)")
    label_edit = label_sub.add_parser("edit", help="改标签(改名不影响已打的单)")
    label_edit.add_argument("--id", type=int, required=True)
    label_edit.add_argument("--name", default=None)
    label_edit.add_argument("--color", default=None)
    label_edit.add_argument("--description", default=None)
    label_edit.add_argument("--exclusive", dest="exclusive", action="store_true", default=None)
    label_edit.add_argument("--no-exclusive", dest="exclusive", action="store_false")
    label.set_defaults(func=_cmd_label)

    milestone = sub.add_parser("milestone", help="里程碑")
    ms_sub = milestone.add_subparsers(dest="action", required=True)
    ms_list = ms_sub.add_parser("list", help="列里程碑")
    ms_list.add_argument("--state", default="all", choices=("open", "closed", "all"))
    ms_create = ms_sub.add_parser("create", help="建里程碑")
    ms_create.add_argument("--title", required=True)
    ms_create.add_argument("--due", default="", help="截止日期 YYYY-MM-DD")
    ms_create.add_argument("--description", default="")
    milestone.set_defaults(func=_cmd_milestone)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.host:
        # 交给 _api 的 host 解析统一校验; 用环境变量传递, 免得每个函数都带一个 host 参数
        os.environ["LABS_GIT_HOST"] = args.host
    try:
        return args.func(args)
    except CodebergError as exc:
        print(f"失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
