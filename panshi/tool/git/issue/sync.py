# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把一张工单从**来源**托管方幂等对齐到**目标**托管方(目前 codeberg / gitee -> github / codeberg)。

两个方向共用一套逻辑: 标签按"来源表 -> 本体 -> 目标表"翻译, 状态按各自的原生枚举换算;
幂等键是正文里的 HTML 注释, 前缀带来源托管方名, 因此同一个目标仓库可以同时镜像多家来源。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import ModuleType

from . import codeberg, gitee, github, labels as vocab
from ._base import GitHostError, Issue, Label, Milestone

PAGE_SIZE = 50
# 与导出侧同一口径: 50 页 × 50 条 = 2500; 到顶或某页没有新工单都报错, 不静默截断
MAX_PAGES = 50
# 只有这两家能当来源: 它们的工单有稳定的内部 ID, 且读取接口已按页打通
SOURCE_HOSTS = ("codeberg", "gitee")
TARGET_HOSTS = ("codeberg", "github")
DISPLAY = {"codeberg": "Codeberg", "gitee": "Gitee", "github": "GitHub"}
PROVIDERS = {"codeberg": codeberg, "gitee": gitee, "github": github}


@dataclass(frozen=True)
class SyncResult:
    """一次同步的结果计数与目标端独有的工单

    :param created: 新建的工单数
    :param updated: 更新的工单数
    :param unchanged: 无需变更的工单数
    :param comments_added: 新增的评论数
    :param target_only: 目标端独有或源端已删除的工单
    """
    created: int
    updated: int
    unchanged: int
    comments_added: int
    target_only: tuple[Issue, ...]


def provider_of(host: str) -> ModuleType:
    """按托管方取适配器 (provider 本身是模块, 核心函数见 README); 不认识的托管方直接报错, 不静默换一家跑错仓库.

    :param host: 托管方名
    :return: 该托管方的适配器模块
    :raises GitHostError: 托管方未知
    """
    provider = PROVIDERS.get(host)
    if provider is None:
        raise GitHostError(f"未知托管方: {host!r}; 现有: {', '.join(sorted(PROVIDERS))}")
    return provider


def _all_issues(provider, repo: str) -> list[Issue]:
    """按页读全部工单(含已关闭)

    某页没有新号码说明托管方忽略了 `page`, 直接报错, 不把重复页当成取完。

    :param provider: 托管方适配器
    :param repo: 仓库标识
    :return: 工单列表
    :raises GitHostError: 分页不前进或超过 `MAX_PAGES` 仍未取完
    """
    result: list[Issue] = []
    seen: set[str] = set()
    page = 1
    while page <= MAX_PAGES:
        batch = provider.list_issues(state="all", limit=PAGE_SIZE, repo=repo, page=page)
        if not batch:
            return result
        fresh = [item for item in batch if str(item.number) not in seen]
        if not fresh:
            raise GitHostError(f"第 {page} 页没有新工单: 托管方可能忽略了 page 参数; 已取 {len(result)} 条")
        seen.update(str(item.number) for item in fresh)
        result.extend(fresh)
        if len(batch) < PAGE_SIZE:
            return result
        page += 1
    raise GitHostError(f"工单超过 {MAX_PAGES * PAGE_SIZE} 条仍未取完, 拒绝静默截断")


def _all_comments(provider, issue: Issue, repo: str) -> list[dict]:
    """按页读一张工单的全部评论

    :param provider: 托管方适配器
    :param issue: 目标工单
    :param repo: 仓库标识
    :return: 评论列表(原始字典)
    """
    result: list[dict] = []
    page = 1
    while True:
        batch = provider.list_comments(issue.number, limit=PAGE_SIZE, page=page, repo=repo)
        result.extend(batch)
        if len(batch) < PAGE_SIZE:
            return result
        page += 1


def _all_milestones(provider, repo: str) -> list[Milestone]:
    """按页读里程碑; 本页没有新 ID 就停 —— 有的平台忽略 page 参数, 只靠"页不满"会死循环。

    :param provider: 托管方适配器
    :param repo: 仓库标识
    :return: 里程碑列表
    """
    result: list[Milestone] = []
    seen: set[int] = set()
    page = 1
    while True:
        batch = provider.list_milestones(
            "all", repo=repo, limit=PAGE_SIZE, page=page
        )
        fresh = [item for item in batch if item.id not in seen]
        result.extend(fresh)
        seen.update(item.id for item in fresh)
        if len(batch) < PAGE_SIZE or not fresh:
            return result
        page += 1


def _issue_marker(host: str, repo: str, number: int | str) -> str:
    """工单的幂等标记(正文里的 HTML 注释)

    :param host: 来源托管方
    :param repo: 来源仓库标识
    :param number: 来源单号
    :return: 标记文本
    """
    return f"<!-- {host}-issue:{repo}#{number} -->"


def _comment_marker(host: str, repo: str, issue_number: int | str,
                    comment_id: int | str) -> str:
    """评论的幂等标记(挂在镜像评论正文末尾)

    :param host: 来源托管方
    :param repo: 来源仓库标识
    :param issue_number: 来源单号
    :param comment_id: 来源评论 ID
    :return: 标记文本
    """
    return f"<!-- {host}-comment:{repo}#{issue_number}:{comment_id} -->"


def _body_with_marker(body: str, marker: str, host: str) -> str:
    """换掉**同一来源**的旧标记再追加新标记; 别的来源的标记原样留着, 免得互相覆盖。

    :param body: 镜像工单当前正文
    :param marker: 本次要写的标记
    :param host: 来源托管方
    :return: 更新后的正文
    """
    pattern = re.compile(rf"(?m)^<!-- {host}-issue:[^#\s]+/[^#\s]+#[A-Za-z0-9_-]+ -->$")
    content = pattern.sub("", body or "")
    if not content:
        return marker
    separator = "" if content.endswith("\n\n") else "\n" if content.endswith("\n") else "\n\n"
    return f"{content}{separator}{marker}"


def _marker_number(body: str, host: str, repo: str) -> str | None:
    """读回本来源的幂等标记; Gitee 的单号是 `IKRKC9` 这类字符串, 不能只认数字。

    :param body: 目标工单正文
    :param host: 来源托管方
    :param repo: 来源仓库标识
    :return: 来源单号; 没有标记时为 `None`
    """
    pattern = re.compile(
        rf"^<!-- {host}-issue:{re.escape(repo)}#([A-Za-z0-9_-]+) -->$", re.MULTILINE
    )
    match = pattern.search(body or "")
    return match.group(1) if match else None


def _target_issue(issue: Issue, source_host: str, source_repo: str,
                  target_host: str, target_repo: str) -> tuple[list[str], str]:
    """算出这张单在目标端应有的**标签**与**原生状态**。

    Gitee 靠工作项状态关单, 结案标签常常没挂; 这时把推出来的状态标签补上,
    否则目标端 `vocab.check` 会以"关闭的工单必须说明状态"拒收。

    :param issue: 来源工单
    :param source_host: 来源托管方
    :param source_repo: 来源仓库标识
    :param target_host: 目标托管方
    :param target_repo: 目标仓库标识
    :return: `(目标端标签列表, 目标端原生状态)`
    :raises GitHostError: 标签与状态不自洽
    """
    canonical, extra = vocab.canonical(source_host, issue.labels, source_repo)
    status = vocab.status_of(source_host, issue.labels, issue.state, source_repo)
    if status and status not in canonical:
        canonical = [status, *canonical]
    translated, _ = vocab.wire(target_host, (*canonical, *extra), target_repo)
    state = vocab.native_state(target_host, status)
    if not state:
        state = "closed" if issue.state in vocab.CLOSED_STATE[source_host] else "open"
    vocab.check(target_host, translated, state, require_type=False, repo=target_repo)
    return translated, state


def _source_label_metadata(source_host: str, source_repo: str,
                           target_host: str, target_repo: str) -> dict[str, Label]:
    """目标端缺标签时按来源的配色与描述建, 名字用目标端的叫法。

    :param source_host: 来源托管方
    :param source_repo: 来源仓库标识
    :param target_host: 目标托管方
    :param target_repo: 目标仓库标识
    :return: 目标端标签名到来源标签的映射
    """
    result: dict[str, Label] = {}
    for label in provider_of(source_host).list_labels(repo=source_repo):
        canonical, extra = vocab.canonical(source_host, (label.name,), source_repo)
        translated, _ = vocab.wire(target_host, (*canonical, *extra), target_repo)
        for name in translated:
            result[name] = label
    return result


def _milestone_for_issue(title: str, source: dict[str, Milestone],
                         target: dict[str, Milestone], target_host: str,
                         target_repo: str) -> int | None:
    """取目标端的里程碑 ID; 缺则在目标端按来源建一个

    :param title: 来源工单引用的里程碑标题
    :param source: 来源里程碑(标题 -> 里程碑)
    :param target: 目标里程碑(标题 -> 里程碑), 新建后写回
    :param target_host: 目标托管方
    :param target_repo: 目标仓库标识
    :return: 目标端里程碑 ID; 工单无里程碑时为 `None`
    :raises GitHostError: 引用了来源未列出的里程碑
    """
    if not title:
        return None
    if title not in source:
        raise GitHostError(f"来源工单引用了未列出的里程碑: {title}")
    milestone = target.get(title)
    if milestone is None:
        source_milestone = source[title]
        milestone = provider_of(target_host).create_milestone(
            source_milestone.title,
            source_milestone.due_on,
            source_milestone.description,
            repo=target_repo,
        )
        target[title] = milestone
        print(f"已创建 {DISPLAY[target_host]} 里程碑: {milestone.title}")
    return milestone.id


def _comment_marker_from(body: str, host: str) -> str:
    """从评论正文里取出来源标记

    :param body: 评论正文
    :param host: 来源托管方
    :return: 标记文本; 没有时为空串
    """
    match = re.search(
        rf"<!-- {host}-comment:[^#\s]+/[^#\s]+#[A-Za-z0-9_-]+:\d+ -->",
        body or "",
    )
    return match.group(0) if match else ""


def _sync_comments(source_host: str, target_host: str, source_issue: Issue,
                   target_issue: Issue, source_repo: str, target_repo: str) -> int:
    """把来源端未镜像过的评论补到目标工单(按来源评论 ID 去重)

    :param source_host: 来源托管方
    :param target_host: 目标托管方
    :param source_issue: 来源工单
    :param target_issue: 目标工单
    :param source_repo: 来源仓库标识
    :param target_repo: 目标仓库标识
    :return: 本次新增的评论数
    :raises GitHostError: 来源评论缺少 ID, 无法安全去重
    """
    source_comments = _all_comments(provider_of(source_host), source_issue, source_repo)
    if not source_comments:
        return 0
    target_comments = _all_comments(provider_of(target_host), target_issue, target_repo)
    existing = {marker for comment in target_comments
                if (marker := _comment_marker_from(comment.get("body") or "", source_host))}
    added = 0
    for comment in source_comments:
        comment_id = comment.get("id")
        if comment_id is None:
            raise GitHostError(
                f"{DISPLAY[source_host]} issue #{source_issue.number} 有缺少 ID 的评论, "
                f"无法安全去重"
            )
        marker = _comment_marker(source_host, source_repo, source_issue.number, comment_id)
        if marker in existing:
            continue
        body = comment.get("body") or ""
        provider_of(target_host).add_comment(
            target_issue.number, f"{body}\n\n{marker}" if body else marker, repo=target_repo
        )
        existing.add(marker)
        added += 1
    return added


def _source_issue_id(issue: Issue, host: str) -> int:
    """取工单的内部 ID(排序与去重的依据)

    :param issue: 工单
    :param host: 该工单所属托管方
    :return: 内部 ID
    :raises GitHostError: 缺少或无法解析内部 ID
    """
    raw = issue.issue_id
    try:
        if raw is None:  # 缺 ID 与非法 ID 同样处理: 都无法安全去重
            raise ValueError
        return int(raw)
    except (TypeError, ValueError):
        raise GitHostError(
            f"{DISPLAY[host]} issue #{issue.number} 缺少有效的内部 ID，无法按 ID 排序"
        ) from None


def sync_issues(source_host: str, source_repo: str, target_host: str,
                target_repo: str, *, skip_assignees: bool = False,
                limit: int = 0) -> SyncResult:
    """让目标端的工单与来源端对齐, 并把还没镜像过去的评论补上。

    只读来源、只写目标: 目标端独有或来源端已删除的单不删不改, 只在结果里列出来。
    `limit>0` 时只处理按内部 ID 排序后的前 N 条(试跑用), 但幂等标记仍按**全量**来源识别,
    免得把还没处理到的镜像误报成"目标端独有"。

    :param source_host: 来源托管方
    :param source_repo: 来源仓库标识
    :param target_host: 目标托管方
    :param target_repo: 目标仓库标识
    :param skip_assignees: 是否跳过指派(跨平台用户名一般不通用)
    :param limit: 只处理前 N 条; 0 表示不限
    :return: 同步结果
    :raises GitHostError: 方向不合法、工单标记重复, 或引用了未列出的里程碑
    """
    if source_host not in SOURCE_HOSTS:
        raise GitHostError(f"sync 的来源只能是 {' / '.join(SOURCE_HOSTS)}, 收到 {source_host!r}")
    if target_host not in TARGET_HOSTS:
        raise GitHostError(f"sync 的目标只能是 {' / '.join(TARGET_HOSTS)}, 收到 {target_host!r}")
    if source_host == target_host:
        raise GitHostError("来源与目标不能是同一家托管方")
    source_api = provider_of(source_host)
    target_api = provider_of(target_host)
    source_slug = source_api.repo_name(source_repo)
    target_slug = target_api.repo_name(target_repo)
    print(f"开始同步: {DISPLAY[source_host]} {source_slug} -> "
          f"{DISPLAY[target_host]} {target_slug}")
    if skip_assignees:
        print("已跳过指派: 跨平台用户名一般不通用")

    source_issues = _all_issues(source_api, source_slug)
    source_issues.sort(key=lambda issue: _source_issue_id(issue, source_host))
    print(f"已读取 {DISPLAY[source_host]} Issues: {len(source_issues)} 条，按内部 ID 升序处理")
    target_issues = _all_issues(target_api, target_slug)
    print(f"已读取 {DISPLAY[target_host]} Issues: {len(target_issues)} 条")

    source_numbers = {str(issue.number) for issue in source_issues}
    targets_by_source: dict[str, Issue] = {}
    target_only: list[Issue] = []
    for target in target_issues:
        number = _marker_number(target.body, source_host, source_slug)
        if number is None or number not in source_numbers:
            target_only.append(target)
            continue
        if number in targets_by_source:
            raise GitHostError(
                f"{DISPLAY[target_host]} 有多个 Issue 标记为 {DISPLAY[source_host]} #{number}; "
                f"请先手动处理重复项"
            )
        targets_by_source[number] = target
    print(
        f"已识别 {DISPLAY[target_host]} 镜像: {len(targets_by_source)} 条，"
        f"目标端独有或源端已删除: {len(target_only)} 条"
    )

    if limit > 0:
        source_issues = source_issues[:limit]
        print(f"试跑模式: 本次只处理前 {len(source_issues)} 条")

    source_milestones = {
        item.title: item for item in _all_milestones(source_api, source_slug)
    }
    target_milestones = {
        item.title: item for item in _all_milestones(target_api, target_slug)
    }
    print(
        f"已读取里程碑: {DISPLAY[source_host]} {len(source_milestones)} 个，"
        f"{DISPLAY[target_host]} {len(target_milestones)} 个"
    )

    source_data = [
        (issue, *_target_issue(issue, source_host, source_slug, target_host, target_slug))
        for issue in source_issues
    ]
    for issue, _, _ in source_data:
        if issue.milestone and issue.milestone not in source_milestones:
            raise GitHostError(
                f"{DISPLAY[source_host]} issue #{issue.number} 引用了未列出的里程碑: "
                f"{issue.milestone}"
            )

    required_labels = {label for _, labels, _ in source_data for label in labels}
    available_labels = {label.name for label in target_api.list_labels(repo=target_slug)}
    missing_labels = sorted(required_labels - available_labels)
    metadata = _source_label_metadata(source_host, source_slug, target_host, target_slug)
    if missing_labels:
        print(f"{DISPLAY[target_host]} 缺少 {len(missing_labels)} 个标签，开始创建")
    for name in missing_labels:
        source_label = metadata.get(name)
        target_api.create_label(
            name,
            color=source_label.color or "#ededed" if source_label else "#ededed",
            description=source_label.description if source_label else "",
            repo=target_slug,
        )
        print(f"已创建 {DISPLAY[target_host]} 标签: {name}")

    created = updated = unchanged = comments_added = 0
    for position, (source, issue_labels, state) in enumerate(source_data, 1):
        source_number = source.number
        source_id = _source_issue_id(source, source_host)
        print(
            f"[{position}/{len(source_data)}] "
            f"处理 {DISPLAY[source_host]} #{source_number} (ID {source_id}): {source.title}"
        )
        marker = _issue_marker(source_host, source_slug, source_number)
        body = _body_with_marker(source.body, marker, source_host)
        milestone_number = _milestone_for_issue(
            source.milestone, source_milestones, target_milestones, target_host, target_slug
        )
        assignees = () if skip_assignees else source.assignees
        target = targets_by_source.get(str(source_number))

        if target is None:
            target = target_api.create_issue(
                source.title,
                body,
                issue_labels,
                assignees,
                milestone=milestone_number or "",
                repo=target_slug,
                closed=state == "closed",
                require_type=False,
            )
            created += 1
            action = f"已创建 {DISPLAY[target_host]} #{target.number}"
        else:
            needs_update = (
                source.title != target.title
                or body != target.body
                or set(issue_labels) != set(target.labels)
                or set(assignees) != set(target.assignees)
                or source.milestone != target.milestone
                or state != target.state
            )
            if needs_update:
                target = target_api.update_issue(
                    target.number,
                    title=source.title,
                    body=body,
                    labels=issue_labels,
                    assignees=assignees,
                    milestone=milestone_number if milestone_number is not None
                    else ("" if target.milestone else None),
                    state=state,
                    repo=target_slug,
                )
                updated += 1
                action = f"已更新 {DISPLAY[target_host]} #{target.number}"
            else:
                unchanged += 1
                action = f"{DISPLAY[target_host]} #{target.number} 无需更新"

        issue_comments_added = _sync_comments(
            source_host, target_host, source, target, source_slug, target_slug
        )
        comments_added += issue_comments_added
        print(f"  {action}；新增评论 {issue_comments_added} 条")

    result = SyncResult(created, updated, unchanged, comments_added, tuple(target_only))
    print(
        f"同步完成: 新建 {result.created}, 更新 {result.updated}, "
        f"未变更 {result.unchanged}, 新增评论 {result.comments_added}, "
        f"目标端独有 {len(result.target_only)}"
    )
    return result
