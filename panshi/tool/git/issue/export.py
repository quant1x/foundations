# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把工单导出成 `docs/issues/<编号>-<简要标题>.md`：正文、属性与全部评论。

工单的交互仍在托管方（建单、评论、关单），仓库里的文件是**可比对、可追溯的记录**：
每次建单或改动后重跑一次导出，把文件与代码一起提交。导出是幂等的 —— 同一批工单
连续导两次，字节一致。

用法：`python -m panshi.tool.git.issue export --out docs/issues [--index N]`。
"""

from __future__ import annotations

import inspect
import re
import time
from pathlib import Path

from ._base import GitHostError, Issue

INDEX_BEGIN = "<!--ISSUES_START-->"
INDEX_END = "<!--ISSUES_END-->"
# 一页的条数: 各托管方的单页上限普遍是 50
PAGE_SIZE = 50
# 分页上限: 50 页 × 50 条 = 2500; 到顶还没取完说明接口行为异常, 报错而不是静默截断
MAX_PAGES = 50


def author_of(record: dict) -> str:
    """评论作者：各托管方的字段名不同，取不到就留空

    :param record: 评论的原始记录
    :return: 作者登录名
    """
    user = record.get("user") or {}
    return str(user.get("login") or user.get("name") or "")


def _slug(title: str) -> str:
    """把标题压成文件名里的简要标题

    标题一般是「类型[范围]:主体」, 只取冒号后的主体; 汉字与字母数字保留, 其余字符(方括号、标点、
    空白)压成单个连字符, 全小写。

    :param title: 工单标题
    :return: kebab 形式的简要标题; 标题里没有可用字符时为空串
    """
    _, sep, tail = title.partition(":")
    if not sep:
        _, sep, tail = title.partition("：")
    subject = tail if sep else title
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "-", subject.lower()).strip("-")


def _filename(issue: Issue, out_dir: Path | None = None) -> str:
    """工单号加简要标题成文件名：`<编号>-<简要标题>.md`，编号不补零

    编号是托管方给的不透明字符串，位数由对方决定；补零等于假设一个上限，过了就撞名。
    排序由 README 的索引负责，不靠文件名。

    沿用已有文件，导出保持幂等：`out_dir` 里已有 `<编号>-*.md` 就用它，其次 `<编号>.md`；
    标题改了也不另起文件。两种都没有才按标题生成。

    :param issue: 工单
    :param out_dir: 输出目录; 省略时总是按标题生成
    :return: 文件名
    """
    if out_dir is not None:
        tagged = sorted(out_dir.glob(f"{issue.number}-*.md"))
        if tagged:
            return tagged[0].name
        legacy = out_dir / f"{issue.number}.md"
        if legacy.is_file():
            return legacy.name
    return f"{issue.number}-{_slug(issue.title) or 'issue'}.md"


def _cell(text: str) -> str:
    """表格单元格转义: 竖线与换行会把一行拆坏

    :param text: 原始文本
    :return: 可放进 Markdown 表格的文本
    """
    return text.replace("|", r"\|").replace("\n", " ").strip()


def _row(issue: Issue, out_dir: Path) -> str:
    """索引里的一行

    :param issue: 工单
    :param out_dir: 输出目录, 用于沿用已有的带标题文件名
    :return: 表格行
    """
    labels = " / ".join(issue.labels) or "—"
    return (f"| [#{issue.number}]({_filename(issue, out_dir)}) | {_cell(issue.title)} | "
            f"{issue.state} | {_cell(labels)} |")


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


def _supports_since(API) -> bool:
    """provider 的 `list_comments` 是否支持 `since` 时间游标

    :param API: 当前托管方的适配模块
    :return: 形参表里有 `since` 为 True; 取不到签名时为 False
    """
    try:
        return "since" in inspect.signature(API.list_comments).parameters
    except (TypeError, ValueError):
        return False


def comments_of(API, index: int | str, repo: str | None = None) -> list[dict]:
    """取一张工单的全部评论

    先取一页, 再按托管方的能力续取: 认 `since` 的用时间游标（Codeberg 这类实例忽略
    `limit` 与 `page`, 一次最多给 50 条）, 其余用页码。取完对 `comment_total` 校验,
    少了直接报错 —— 只写了一半评论的归档比没有更糟。

    :param API: 当前托管方的适配模块
    :param index: 工单号
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 评论原始记录
    :raises GitHostError: 托管方给出的总数大于取到的条数
    """
    comments: list[dict] = []
    seen: set = set()

    def take(batch: list[dict]) -> int:
        """收下一批里没见过的记录

        :param batch: 接口返回的一批记录
        :return: 本批新增条数
        """
        fresh = [record for record in batch if record.get("id") not in seen]
        for record in fresh:
            seen.add(record.get("id"))
            comments.append(record)
        return len(fresh)

    batch = _retry(API.list_comments, index, limit=PAGE_SIZE, page=1, repo=repo) or []
    take(batch)
    # 只有满页才可能还有下一页, 也只有此时才需要向托管方核对总数
    saturated = len(batch) >= PAGE_SIZE
    if _supports_since(API):
        while saturated and comments:
            cursor = str(comments[-1].get("created_at") or "")
            if not cursor:
                break
            batch = _retry(API.list_comments, index, limit=PAGE_SIZE, repo=repo,
                           since=cursor) or []
            if not take(batch):
                break
            saturated = len(batch) >= PAGE_SIZE
    else:
        page = 2
        while saturated:
            batch = _retry(API.list_comments, index, limit=PAGE_SIZE, page=page, repo=repo) or []
            if not take(batch):
                break
            page += 1
            saturated = len(batch) >= PAGE_SIZE

    total_of = getattr(API, "comment_total", None)
    if saturated and callable(total_of):
        expected = total_of(index, repo=repo)
        if isinstance(expected, int) and expected > len(comments):
            raise GitHostError(
                f"#{index} 的评论只取到 {len(comments)}/{expected} 条: 托管方忽略了分页参数, "
                f"归档会残缺, 不写半份记录")
    return comments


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
    path = out_dir / _filename(issue, out_dir)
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

    每页 50 条; 某一页没有新号码说明托管方忽略了 `page`, 直接报错, 不把重复页当成取完。

    :param API: 当前托管方的适配模块
    :param repo: 仓库标识; 缺省按 provider 的规则从 origin 推导
    :return: 工单列表
    :raises GitHostError: 分页不前进或超过 `MAX_PAGES` 仍未取完
    """
    issues: list[Issue] = []
    seen: set[str] = set()
    page = 1
    while page <= MAX_PAGES:
        batch = _retry(API.list_issues, state="all", limit=PAGE_SIZE, page=page, repo=repo)
        if not batch:
            break
        fresh = [item for item in batch if str(item.number) not in seen]
        if not fresh:
            raise GitHostError(f"第 {page} 页没有新工单: 托管方可能忽略了 page 参数; 已取 {len(issues)} 条")
        seen.update(str(item.number) for item in fresh)
        issues.extend(fresh)
        if len(batch) < PAGE_SIZE:
            break
        page += 1
    else:
        raise GitHostError(f"工单超过 {MAX_PAGES * PAGE_SIZE} 条仍未取完, 拒绝静默截断")
    return sorted(issues, key=lambda item: int(str(item.number)) if str(item.number).isdigit() else 0)


def _index_rows(text: str) -> tuple[str, list[str], str] | None:
    """把 README 切成「索引区之前 / 索引行 / 索引区之后」三段

    :param text: README 全文
    :return: `(前段, 索引行, 后段)`; 没有索引标记时返回 `None`
    """
    if INDEX_BEGIN not in text or INDEX_END not in text:
        return None
    head, _, rest = text.partition(INDEX_BEGIN)
    block, _, tail = rest.partition(INDEX_END)
    rows = [line for line in block.splitlines() if line.startswith("| [#")]
    return head, rows, tail


def _write_index(readme: Path, head: str, rows: list[str], tail: str) -> None:
    """按固定表头写回索引区

    :param readme: README 路径
    :param head: 索引区之前的文本
    :param rows: 数据行
    :param tail: 索引区之后的文本
    """
    header = "| 工单 | 标题 | 状态 | 标签 |\n| --- | --- | --- | --- |"
    body = "\n".join([header, *rows])
    readme.write_text(head + INDEX_BEGIN + "\n" + body + "\n" + INDEX_END + tail,
                      encoding="utf-8", newline="\n")


def _number_key(row: str) -> tuple[int, str]:
    """索引行的排序键: 数字编号按数值升序, 字母编号排在后面

    :param row: 表格行
    :return: 排序键
    """
    number = str(row.split("](", 1)[0]).rsplit("#", 1)[-1]
    return (int(number), "") if number.isdigit() else (1 << 62, number)


def update_index(out_dir: Path, issues: list[Issue]) -> None:
    """刷新 `README.md` 里机器生成的索引区

    :param out_dir: 输出目录
    :param issues: 全部工单
    """
    readme = out_dir / "README.md"
    parts = _index_rows(readme.read_text(encoding="utf-8"))
    if parts is None:
        return
    head, _, tail = parts
    rows = [_row(issue, out_dir) for issue in issues]
    rows.sort(key=_number_key)
    _write_index(readme, head, rows, tail)


def update_index_entry(out_dir: Path, issue: Issue) -> None:
    """只更新索引里的一张工单, 不重新拉取其余工单

    已有该单的行就整行替换, 没有就按编号插到对应位置; 其余行原样保留。

    :param out_dir: 输出目录
    :param issue: 工单
    """
    readme = out_dir / "README.md"
    if not readme.is_file():
        return
    parts = _index_rows(readme.read_text(encoding="utf-8"))
    if parts is None:
        return
    head, rows, tail = parts
    prefix = f"| [#{issue.number}]("
    kept = [row for row in rows if not row.startswith(prefix)]
    kept.append(_row(issue, out_dir))
    kept.sort(key=_number_key)
    _write_index(readme, head, kept, tail)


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
