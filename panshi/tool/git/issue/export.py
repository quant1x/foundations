# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把工单导出成 `docs/issues/<编号>.md`：正文、属性与全部评论。

工单的交互仍在托管方（建单、评论、关单），仓库里的文件是**可比对、可追溯的记录**：
每次建单或改动后重跑一次导出，把文件与代码一起提交。导出是幂等的 —— 同一批工单
连续导两次，字节一致。

用法：`python -m panshi.tool.git.issue export --out docs/issues [--index N]`。
"""

from __future__ import annotations

import time
from pathlib import Path

from ._base import GitHostError, Issue

INDEX_BEGIN = "<!--ISSUES_START-->"
INDEX_END = "<!--ISSUES_END-->"


def author_of(record: dict) -> str:
    """评论作者：各托管方的字段名不同，取不到就留空

    :param record: 评论的原始记录
    :return: 作者登录名
    """
    user = record.get("user") or {}
    return str(user.get("login") or user.get("name") or "")


def _filename(number: int | str) -> str:
    """工单号转文件名：原样拼 `.md`，不补零

    编号是托管方给的不透明字符串，位数由对方决定；补零等于假设一个上限，过了就撞名。
    排序由 README 的索引负责，不靠文件名。

    :param number: 工单号
    :return: 文件名
    """
    return f"{number}.md"


def _clean(text: str) -> str:
    """去掉正文里的 BOM 与首尾空白，换行统一成 LF

    托管方存下的正文可能带 BOM 或 CRLF，原样写进仓库会触发 pre-commit 的编码校验与行尾归一。

    :param text: 原始文本
    :return: 清理后的文本
    """
    return text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n").strip()


def render(issue: Issue, comments: list[dict]) -> str:
    """把一张工单渲染成 Markdown

    :param issue: 工单
    :param comments: 评论原始记录，按时间排序后输出
    :return: 文件全文，末尾一个换行
    """
    out = [f"# #{issue.number} {issue.title}", ""]
    out.append("| 属性 | 值 |")
    out.append("| --- | --- |")
    out.append(f"| 状态 | {issue.state or '—'} |")
    out.append(f"| 标签 | {' / '.join(issue.labels) or '—'} |")
    out.append(f"| 指派 | {', '.join(issue.assignees) or '—'} |")
    out.append(f"| 截止 | {(issue.due_date or '')[:10] or '—'} |")
    out.append(f"| 里程碑 | {issue.milestone or '—'} |")
    out.append(f"| 创建 | {issue.created_at or '—'} |")
    out.append(f"| 关闭 | {issue.closed_at or '—'} |")
    out.append(f"| 链接 | {issue.url or '—'} |")
    out.extend(["", "## 正文", "", _clean(issue.body) or "（空）"])

    out.extend(["", f"## 评论（{len(comments)}）"])
    ordered = sorted(comments, key=lambda item: (str(item.get("created_at") or ""), str(item.get("id") or "")))
    for index, comment in enumerate(ordered, start=1):
        author = author_of(comment) or "—"
        created = str(comment.get("created_at") or "—")
        out.extend(["", f"### {index}. {created} · {author}", "", _clean(str(comment.get("body") or "")) or "（空）"])
    return "\n".join(out) + "\n"


def _retry(call, *args, **kwargs):
    """遇到限流（HTTP 429）时退避重试

    托管方对读接口也有配额；其它错误原样抛出。

    :param call: 要调用的接口函数
    :param args: 位置参数
    :param kwargs: 关键字参数
    :return: 接口返回值
    """
    delay = 2.0
    for attempt in range(6):
        try:
            return call(*args, **kwargs)
        except GitHostError as exc:
            if "429" not in str(exc) or attempt == 5:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 30.0)


def comments_of(API, index: int | str, repo: str | None = None) -> list[dict]:
    """取一张工单的全部评论

    :param API: 当前托管方的适配模块
    :param index: 工单号
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 评论原始记录
    """
    comments: list[dict] = []
    seen: set = set()
    page = 1
    # 三种收尾: 空页、"不满一页"、以及本页全是被去重掉的旧记录 —— 托管方对越界页码会返回最后一页,
    # 只按"不满一页"判断时, 评论数恰为 limit 的整数倍的工单会永远取到同一批而死循环
    while True:
        batch = _retry(API.list_comments, index, limit=50, page=page, repo=repo)
        if not batch:
            return comments
        fresh = [record for record in batch if record.get("id") not in seen]
        if not fresh:
            return comments
        for record in fresh:
            seen.add(record.get("id"))
            comments.append(record)
        if len(batch) < 50:
            return comments
        page += 1


def write_issue(API, issue: Issue, out_dir: Path, repo: str | None = None) -> Path:
    """导出一张工单到目录

    :param API: 当前托管方的适配模块
    :param issue: 工单（列表接口已带正文，不再单取一次）
    :param out_dir: 输出目录
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 写出的文件路径
    """
    comments = comments_of(API, issue.number, repo=repo)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / _filename(issue.number)
    path.write_text(render(issue, comments), encoding="utf-8", newline="\n")
    return path


def export_one(API, index: int | str, out_dir: Path, repo: str | None = None) -> Path:
    """导出一张指定的工单

    :param API: 当前托管方的适配模块
    :param index: 工单号
    :param out_dir: 输出目录
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 写出的文件路径
    """
    return write_issue(API, API.get_issue(index, repo=repo), out_dir, repo=repo)


def list_all(API, repo: str | None = None) -> list[Issue]:
    """取全部工单（open 与 closed），按号码升序

    :param API: 当前托管方的适配模块
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 工单列表
    """
    issues: list[Issue] = []
    page = 1
    while page <= 50:
        batch = _retry(API.list_issues, state="all", limit=50, page=page, repo=repo)
        if not batch:
            break
        issues.extend(batch)
        page += 1
    return sorted(issues, key=lambda item: int(str(item.number)) if str(item.number).isdigit() else 0)


def update_index(out_dir: Path, issues: list[Issue]) -> None:
    """刷新 `README.md` 里机器生成的索引区

    :param out_dir: 输出目录
    :param issues: 全部工单
    """
    readme = out_dir / "README.md"
    text = readme.read_text(encoding="utf-8")
    if INDEX_BEGIN not in text or INDEX_END not in text:
        return
    rows = ["| 工单 | 标题 | 状态 | 标签 |", "| --- | --- | --- | --- |"]
    for issue in issues:
        labels = " / ".join(issue.labels) or "—"
        rows.append(f"| [#{issue.number}]({_filename(issue.number)}) | {issue.title} | {issue.state} | {labels} |")
    head, _, rest = text.partition(INDEX_BEGIN)
    _, _, tail = rest.partition(INDEX_END)
    readme.write_text(head + INDEX_BEGIN + "\n" + "\n".join(rows) + "\n" + INDEX_END + tail,
                      encoding="utf-8", newline="\n")


def export_all(API, out_dir: Path, repo: str | None = None) -> list[Path]:
    """导出全部工单并刷新索引

    :param API: 当前托管方的适配模块
    :param out_dir: 输出目录
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 写出的文件路径
    """
    issues = list_all(API, repo=repo)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for issue in issues:
        paths.append(write_issue(API, issue, out_dir, repo=repo))
    update_index(out_dir, issues)
    return paths
