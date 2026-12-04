# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `labs-git-issue <create|edit|show|list|comment|label|milestone>`。

托管方由 `--host` 选(缺省取 origin 远端域名的第一段; 没有 origin 才退回 codeberg,
域名不认识时要求显式指定, 不静默换一家), 差异收在各自的 provider 模块; 这里只做参数解析、
分发与打印。仓库标识缺省也按 origin 地址里的 `owner/name` 推导, 与 `--host` 同一口径。
令牌默认取项目根与用户主目录的 `.env`(项目根覆盖同名键), 都没有时才读同名环境变量;
键名按仓库地址域名第一段大写 + `_TOKEN` 推出, 不落在命令行里。完整的默认值链见 `--help`。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mpr.base import console
from panshi import __version__

from . import gitee as _gitee
from . import github as _github
from . import labels as _labels
from . import export as _export
from . import sync as _sync
from ._base import GitHostError, Issue, origin_host, setting
from . import codeberg as _codeberg

HOSTS = {"codeberg": _codeberg, "gitee": _gitee, "github": _github}
DEFAULT_HOST = "codeberg"
# 状态取值随平台不同: 平台状态模型不同(Gitee 多 progressing / rejected), 不强行统一
STATES = {
    "codeberg": ("open", "closed", "all"),
    "gitee": ("open", "progressing", "closed", "rejected", "all"),
    "github": ("open", "closed", "all"),
}
# 平台能力差异: 干跑时也要按同样的口径拦, 否则打印出一份真发出去必然失败的报文
SUPPORTS_DUE = {"codeberg": True, "gitee": False, "github": False}
API = _codeberg  # 由 main() 按 --host 替换


def _body_of(args: argparse.Namespace) -> str:
    """正文来源: `--body-file` 优先(便于写长文与多行), 其次 `--body`。

    :param args: 已解析的命令行参数
    :return: 正文文本; 两处都没给时为空串
    """
    if getattr(args, "body_file", ""):
        return Path(args.body_file).read_text(encoding="utf-8")
    return getattr(args, "body", "") or ""


def _print_issue(issue: Issue, detail: bool = False, repo: str = "") -> None:
    """一行摘要; `detail=True` 时把属性与时间摊开, 便于逐单核对。

    标签按**本体名**显示(英文槽位), 平台私有标签(月份、模块)原样跟在后面 —— 一张单在两个
    平台上说的是同一件事, 不必再看平台名。正文与评论不在这里打印: 单张的完整内容由
    `export.render` 出, 与归档文件逐字节一致。

    :param issue: 待打印的工单
    :param detail: 是否摊开属性与时间
    :param repo: 仓库标识, 用于标签映射
    """
    known, extra = _labels.canonical(_host_name(), issue.labels, repo)
    labels = ",".join(known + extra) or "-"
    state = f"{issue.state}({issue.state_detail})" if issue.state_detail else issue.state
    print(f"#{issue.number}	{state}	{labels}	{issue.title}")
    if not detail:
        print(issue.url)
        return
    print(f"    里程碑: {issue.milestone or '-'}    截止: {(issue.due_date or '-')[:10]}")
    print(f"    指派: {','.join(issue.assignees) or '-'}")
    print(f"    平台标签: {','.join(issue.labels) or '-'}")
    print(f"    创建: {issue.created_at or '-'}    关闭: {issue.closed_at or '-'}")
    print(f"    {issue.url}")


def _warn_dropped(host: str, names: list[str], repo: str = "") -> None:
    """本体里有、该平台没有对应的标签: 提示已忽略, 不静默丢弃。

    :param host: 托管方名
    :param names: 本体标签名
    :param repo: 仓库标识
    """
    _, dropped = _labels.wire(host, names, repo)
    if dropped:
        print(f"注意: {host} 没有 {' / '.join(dropped)} 的对应标签, 本次忽略",
              file=sys.stderr)


def _cmd_create(args: argparse.Namespace) -> int:
    """`create` 子命令: 校验标签与状态, 打印干跑报文或真发请求

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    :raises GitHostError: 平台不支持截止日、标签或状态不自洽, 或接口失败
    """
    body = _body_of(args)
    host = _host_name()
    slug = API.repo_name(args.repo)
    if args.dry_run:
        if args.due and not SUPPORTS_DUE[host]:
            raise GitHostError(f"{host} 的 issue 没有截止日期字段; 请去掉 --due")
        wire_labels, dropped = _labels.wire(host, args.label, slug)
        # 干跑与真发同一口径: 标签自洽与状态也在这一步拦
        state = _labels.check(host, args.label, "closed" if args.close else "", repo=slug)
        print(json.dumps({"host": host, "repo": slug, "title": args.title,
                          "body": body, "labels": args.label, "wire_labels": wire_labels,
                          "dropped": dropped, "state": state, "assignees": args.assignee,
                          "due_date": args.due, "milestone": args.milestone,
                          "closed": args.close},
                         ensure_ascii=False, indent=2))
        return 0
    _warn_dropped(host, args.label, slug)
    issue = API.create_issue(args.title, body, args.label, args.assignee, args.due,
                             args.milestone, repo=args.repo, closed=args.close)
    print(f"已建单 #{issue.number}")
    _print_issue(issue, detail=True, repo=slug)
    return 0


def _cmd_edit(args: argparse.Namespace) -> int:
    """`edit` 子命令: 只改传入的字段

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    :raises GitHostError: 状态非法、标签与状态不自洽, 或接口失败
    """
    body = _body_of(args) if (args.body or args.body_file) else None
    slug = API.repo_name(args.repo)
    if args.label:
        _warn_dropped(_host_name(), args.label, slug)
    assignees = None
    if args.assignee is not None:
        assignees = [name for name in args.assignee if name]
    issue = API.update_issue(args.index, title=args.title, body=body,
                             labels=args.label or None, assignees=assignees,
                             due_date=args.due, milestone=args.milestone, state=args.state,
                             repo=args.repo)
    print(f"已更新 #{issue.number}")
    _print_issue(issue, detail=True, repo=slug)
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    """`show` 子命令: 打印单张工单的完整内容

    输出就是归档文件的内容(渲染只有 `export.render` 一份), 便于直接对照
    `docs/issues/<编号>-<简要标题>.md`。

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    """
    issue = API.get_issue(args.index, repo=args.repo)
    text = _export.render(issue, _export.comments_of(API, args.index, repo=args.repo))
    # 直接写 UTF-8 字节: 文本模式会把 \n 翻成平台换行, 重定向出来的文件与归档文件对不上
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        print(text, end="")
    else:
        buffer.write(text.encode("utf-8"))
        buffer.flush()
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    """`list` 子命令: 逐个打印摘要行

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    """
    issues = API.list_issues(state=args.state, limit=args.limit, query=args.query,
                             repo=args.repo)
    if not issues:
        print("(没有符合条件的工单)")
        return 0
    slug = API.repo_name(args.repo)
    for issue in issues:
        _print_issue(issue, repo=slug)
    return 0


def _cmd_comment(args: argparse.Namespace) -> int:
    """`comment` 子命令: 追加评论并打印地址

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    """
    url = API.add_comment(args.index, _body_of(args), repo=args.repo)
    print(url or f"#{args.index} 已追加评论")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    """`export` 子命令: 把工单正文与评论写成 Markdown 文件

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    """
    out = Path(args.out)
    if args.index:
        issue = API.get_issue(args.index, repo=args.repo)
        path = _export.write_issue(API, issue, out, repo=args.repo)
        # 单张导出只改自己那一行: 全量刷新要再翻一遍所有工单, 平白多出十几次请求
        _export.update_index_entry(out, issue)
        print(f"已导出 {path}")
        return 0
    paths = _export.export_all(API, out, repo=args.repo)
    print(f"已导出 {len(paths)} 张工单到 {out}")
    return 0


def _cmd_label(args: argparse.Namespace) -> int:
    """`label` 子命令: `map` 打映射表, `list` 列标签, `create` 建标签, `edit` 改标签

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    :raises GitHostError: 该托管方不支持改标签, 或接口失败
    """
    if args.action == "map":
        host = _host_name()
        slug = API.repo_name(args.repo)
        print(f"# {host} {slug}")
        print("本体\t平台标签\t备注")
        for canon, wire, note in _labels.table(host, slug):
            print(f"{canon}\t{wire}\t{note}")
        return 0
    if args.action == "list":
        labels = API.list_labels(repo=args.repo)
        for label in labels:
            mark = "互斥" if label.exclusive else "  "
            print(f"{label.id}\t{mark}\t#{label.color}\t{label.name}\t{label.description}")
        if not labels:
            print("(仓库还没有标签)")
        return 0
    if args.action == "edit":
        update_label = getattr(API, "update_label", None)
        if update_label is None:
            raise GitHostError(f"{_host_name()} 暂不支持改标签")
        label = update_label(args.id, name=args.name, color=args.color,
                             description=args.description, exclusive=args.exclusive,
                             repo=args.repo)
        print(f"已改标签 {label.name}(#{label.color}) exclusive={label.exclusive}")
        return 0
    label = API.create_label(args.name, args.color, args.description, repo=args.repo,
                             exclusive=args.exclusive)
    print(f"已建标签 {label.name}(#{label.color}) exclusive={label.exclusive}")
    return 0


def _cmd_milestone(args: argparse.Namespace) -> int:
    """`milestone` 子命令: `list` 列里程碑, `create` 建里程碑

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    :raises GitHostError: 该托管方不支持建里程碑, 或接口失败
    """
    if args.action == "list":
        for item in API.list_milestones(args.state, repo=args.repo):
            print(f"{item.id}\t{item.state}\t{(item.due_on or '-')[:10]}\t{item.title}\t"
                  f"({item.closed_issues}/{item.open_issues + item.closed_issues})")
        return 0
    create_milestone = getattr(API, "create_milestone", None)
    if create_milestone is None:
        raise GitHostError(f"{_host_name()} 暂不支持建里程碑")
    item = create_milestone(args.title, args.due, args.description, repo=args.repo)
    print(f"已建里程碑 {item.title} id={item.id} 截止={item.due_on or '-'}")
    return 0


def _cmd_sync(args: argparse.Namespace) -> int:
    """`sync` 子命令: 把来源工单幂等对齐到目标托管方, 列出目标端独有的单

    :param args: 已解析的命令行参数
    :return: 退出码, 成功为 0
    """
    source_host = _host_name()
    source_repo = _sync.provider_of(source_host).repo_name(args.source_repo or None)
    target_api = _sync.provider_of(args.target_host)
    target_repo = target_api.repo_name(args.target_repo or None)
    repo_env = getattr(target_api, "REPO_ENV", "")
    if not args.target_repo and repo_env and not setting(repo_env) and origin_host() != args.target_host:
        print(f"注意: 未配置 {repo_env}, 目标仓库取自 origin: {target_repo}; "
              "不对请传 --target-repo", file=sys.stderr)
    result = _sync.sync_issues(source_host, source_repo, args.target_host, target_repo,
                               skip_assignees=args.skip_assignees, limit=args.limit)
    if result.target_only:
        print(f"目标端独有 Issue（保留未删除）: {len(result.target_only)}")
        for issue in result.target_only:
            print(f"  #{issue.number}\t{issue.title}\t{issue.url}")
    return 0


def _host_name() -> str:
    """反查当前适配器对应的托管方名

    :return: 托管方名; 反查不到时返回缺省托管方
    """
    for name, module in HOSTS.items():
        if module is API:
            return name
    return DEFAULT_HOST


def build_parser() -> argparse.ArgumentParser:
    """构建命令行解析器(含 create / edit / show / list / comment / label / milestone / sync 子命令)

    :return: 解析器
    """
    parser = argparse.ArgumentParser(
        prog="labs-git-issue",
        description="把需求写进工单平台并维护属性",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "默认值（通常不用传 --host / --repo）:\n"
            "  host   origin 远端域名第一段: codeberg.org→codeberg, gitee.com→gitee, github.com→github;\n"
            "         没有 origin 时用 codeberg; 域名不认识时报错, 需显式 --host\n"
            "  repo   <HOST>_REPO (CODEBERG_REPO / GITEE_REPO / GITHUB_REPO) → origin 的 owner/name\n"
            "         → Codeberg/Gitee 的 quant1x/foundations; GitHub 没有内置默认, 必须给 --repo 或 GITHUB_REPO\n"
            "  token  项目根 .env 或 ~/.env 里的 <HOST>_TOKEN (CODEBERG_TOKEN / GITEE_TOKEN / GITHUB_TOKEN),\n"
            "         项目根覆盖 ~/.env 的同名键; 两处都没有时用同名环境变量; 不接受命令行参数\n"
            "\n"
            "全局参数 --host / --repo 必须写在子命令之前:\n"
            "  labs-git-issue list\n"
            "  labs-git-issue --host github --repo owner/name list\n"
        ),
    )
    parser.add_argument("-V", "--version", action="version",
                        version=f"%(prog)s {__version__}")
    parser.add_argument("--repo", default="", metavar="OWNER/NAME",
                        help="仓库标识; 缺省取 <HOST>_REPO → origin → Codeberg/Gitee 默认库; "
                             "全局参数, 写在子命令前")
    parser.add_argument("--host", default="", choices=tuple(HOSTS),
                        help="托管方; 缺省从 origin 域名推导, 无 origin 时 codeberg; "
                             "全局参数, 写在子命令前")
    sub = parser.add_subparsers(dest="command", required=True)
    sub_epilog = "全局 --host / --repo 必须写在子命令之前; 三者的默认值见 `labs-git-issue --help`。"

    def add_sub(name: str, help_text: str) -> argparse.ArgumentParser:
        """创建子命令, 并让子命令帮助也提示全局参数的位置

        :param name: 子命令名
        :param help_text: 一行说明
        :return: 子解析器
        """
        return sub.add_parser(
            name,
            help=help_text,
            epilog=sub_epilog,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )

    def add_body_args(p: argparse.ArgumentParser) -> None:
        """给子命令挂 `--body` 与 `--body-file`

        :param p: 目标子解析器
        """
        p.add_argument("--body", default="", help="正文")
        p.add_argument("--body-file", default="", help="从文件读正文(UTF-8), 优先于 --body")

    create = add_sub("create", "新建工单")
    create.add_argument("--title", required=True, help="标题(一句话说清要做什么)")
    add_body_args(create)
    create.add_argument("--label", action="append", default=[],
                        help="标签, 可重复; 用本体名(type/feature, status/done, area/data), "
                             "平台私有标签按原样传")
    create.add_argument("--assignee", action="append", default=[], help="指派用户名, 可重复")
    create.add_argument("--due", default="", help="截止日期 YYYY-MM-DD(Gitee 无此字段)")
    create.add_argument("--milestone", default="", help="里程碑标题或 ID")
    create.add_argument("--close", action="store_true", help="建成即关闭(补录历史需求)")
    create.add_argument("--dry-run", action="store_true", help="只打印报文, 不发请求")
    create.set_defaults(func=_cmd_create)

    edit = add_sub("edit", "改工单(只改传入的字段)")
    edit.add_argument("--index", required=True, help="工单号(不带 #)")
    edit.add_argument("--title", default=None, help="新标题")
    add_body_args(edit)
    edit.add_argument("--label", action="append", default=[],
                      help="标签(整组替换), 可重复传; 本体名或平台标签名均可")
    edit.add_argument("--assignee", action="append", default=None,
                      help="指派用户名(整组替换); 传空串 `--assignee \"\"` 清空")
    edit.add_argument("--due", default=None, help="截止日期 YYYY-MM-DD; 传空串表示清除")
    edit.add_argument("--milestone", default=None,
                      help="里程碑标题或 ID; Codeberg 上传空串表示清除")
    edit.add_argument("--state", default=None,
                      help="原生状态; 可省, 缺省由 --label status/... 推出(单给 status/done 即关单)")
    edit.set_defaults(func=_cmd_edit)

    exporter = add_sub("export", "把工单导出成 docs/issues 下的 Markdown")
    exporter.add_argument("--out", default="docs/issues", help="输出目录")
    exporter.add_argument("--index", default="", help="只导出这一张; 省略即全部")
    exporter.set_defaults(func=_cmd_export)

    show = add_sub("show", "看单张工单的全部字段")
    show.add_argument("--index", required=True)
    show.set_defaults(func=_cmd_show)

    listing = add_sub("list", "列工单")
    listing.add_argument("--state", default="open",
                         help="状态; codeberg/github 用 open/closed/all, gitee 另有 progressing/rejected")
    listing.add_argument("--limit", type=int, default=30, help="最多几条(上限 50)")
    listing.add_argument("--query", default="", help="按关键词搜索")
    listing.set_defaults(func=_cmd_list)

    comment = add_sub("comment", "给工单追加评论")
    comment.add_argument("--index", required=True)
    add_body_args(comment)
    comment.set_defaults(func=_cmd_comment)

    label = add_sub("label", "仓库标签")
    label_sub = label.add_subparsers(dest="action", required=True)
    label_sub.add_parser("map", help="打印本体名与当前托管方标签的映射表")
    label_sub.add_parser("list", help="列标签")
    label_create = label_sub.add_parser("create", help="建标签")
    label_create.add_argument("--name", required=True, help="带 scope 前缀, 如 status/已完成")
    label_create.add_argument("--color", default="#ededed", help="六位十六进制, 如 #1f6feb")
    label_create.add_argument("--description", default="")
    label_create.add_argument("--exclusive", action="store_true",
                              help="作用域内互斥(仅 codeberg 支持, 名字须含 /)")
    label_edit = label_sub.add_parser("edit", help="改标签(仅 codeberg)")
    label_edit.add_argument("--id", type=int, required=True)
    label_edit.add_argument("--name", default=None)
    label_edit.add_argument("--color", default=None)
    label_edit.add_argument("--description", default=None)
    label_edit.add_argument("--exclusive", dest="exclusive", action="store_true", default=None)
    label_edit.add_argument("--no-exclusive", dest="exclusive", action="store_false")
    label.set_defaults(func=_cmd_label)

    milestone = add_sub("milestone", "里程碑")
    ms_sub = milestone.add_subparsers(dest="action", required=True)
    ms_list = ms_sub.add_parser("list", help="列里程碑")
    ms_list.add_argument("--state", default="all", choices=("open", "closed", "all"))
    ms_create = ms_sub.add_parser("create", help="建里程碑(仅 codeberg)")
    ms_create.add_argument("--title", required=True)
    ms_create.add_argument("--due", default="", help="截止日期 YYYY-MM-DD")
    ms_create.add_argument("--description", default="")
    milestone.set_defaults(func=_cmd_milestone)

    sync = add_sub("sync", "把来源 Issues 幂等对齐到目标托管方")
    sync.add_argument("--source-repo", default="",
                      help="来源 owner/name, 缺省取该托管方的仓库配置")
    sync.add_argument("--target-host", default="github", choices=_sync.TARGET_HOSTS,
                      help="目标托管方, 缺省 github")
    sync.add_argument("--target-repo", default="",
                      help="目标 owner/name, 缺省取该托管方的仓库配置")
    sync.add_argument("--skip-assignees", action="store_true",
                      help="跨平台迁移时不带指派(用户名一般不通用)")
    sync.add_argument("--limit", type=int, default=0,
                      help="只处理内部 ID 最小的前 N 条(试跑), 缺省 0 表示全部")
    sync.set_defaults(func=_cmd_sync)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 入口: 定托管方与状态取值后分派子命令

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 参数或调用失败
    """
    global API
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    host = args.host
    if not host:
        # 未指定托管方时按 origin 远端域名的第一段认; 没有 origin 才退回缺省,
        # 域名不认识时必须报错 —— 静默换成 codeberg 会把写操作发到另一台服务器
        derived = origin_host()
        if derived and derived not in HOSTS:
            print(f"失败: origin 指向 {derived}, 不在支持的托管方里; "
                  f"请用 --host 指定 {' / '.join(sorted(HOSTS))}", file=sys.stderr)
            return 1
        host = derived or DEFAULT_HOST
    if host not in HOSTS:
        print(f"失败: 暂不支持 host={host!r}; 目前支持: {', '.join(sorted(HOSTS))}",
              file=sys.stderr)
        return 1
    API = HOSTS[host]
    allowed = STATES[host]
    state = getattr(args, "state", None)
    if state is not None and state not in allowed:
        print(f"失败: {host} 的 state 只能是 {' / '.join(allowed)}, 收到 {state!r}",
              file=sys.stderr)
        return 1
    try:
        return args.func(args)
    except GitHostError as exc:
        print(f"失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
