# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Idempotent one-way synchronization from Codeberg Issues to GitHub."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import codeberg, github, labels as vocab
from ._base import GitHostError, Issue, Label, Milestone

PAGE_SIZE = 50


@dataclass(frozen=True)
class SyncResult:
    created: int
    updated: int
    unchanged: int
    comments_added: int
    github_only: tuple[Issue, ...]


def _all_issues(provider, repo: str) -> list[Issue]:
    result: list[Issue] = []
    page = 1
    while True:
        batch = provider.list_issues(state="all", limit=PAGE_SIZE, repo=repo, page=page)
        result.extend(batch)
        if len(batch) < PAGE_SIZE:
            return result
        page += 1


def _all_comments(provider, issue: Issue, repo: str) -> list[dict]:
    result: list[dict] = []
    page = 1
    while True:
        batch = provider.list_comments(issue.number, limit=PAGE_SIZE, page=page, repo=repo)
        result.extend(batch)
        if len(batch) < PAGE_SIZE:
            return result
        page += 1


def _all_milestones(provider, repo: str) -> list[Milestone]:
    result: list[Milestone] = []
    page = 1
    while True:
        batch = provider.list_milestones(
            "all", repo=repo, limit=PAGE_SIZE, page=page
        )
        result.extend(batch)
        if len(batch) < PAGE_SIZE:
            return result
        page += 1


def _issue_marker(repo: str, number: int | str) -> str:
    return f"<!-- codeberg-issue:{repo}#{number} -->"


def _comment_marker(repo: str, issue_number: int | str, comment_id: int | str) -> str:
    return f"<!-- codeberg-comment:{repo}#{issue_number}:{comment_id} -->"


def _body_with_marker(body: str, marker: str) -> str:
    content = re.sub(
        r"(?m)^<!-- codeberg-issue:[^#\s]+/[^#\s]+#\d+ -->$",
        "",
        body or "",
    )
    if not content:
        return marker
    separator = "" if content.endswith("\n\n") else "\n" if content.endswith("\n") else "\n\n"
    return f"{content}{separator}{marker}"


def _marker_number(body: str, repo: str) -> int | None:
    pattern = re.compile(rf"^<!-- codeberg-issue:{re.escape(repo)}#(\d+) -->$", re.MULTILINE)
    match = pattern.search(body or "")
    return int(match.group(1)) if match else None


def _source_labels(issue: Issue, repo: str) -> list[str]:
    canonical, extra = vocab.canonical("codeberg", issue.labels, repo)
    translated, _ = vocab.wire("github", (*canonical, *extra), repo)
    return translated


def _source_label_metadata(repo: str) -> dict[str, Label]:
    result: dict[str, Label] = {}
    for label in codeberg.list_labels(repo=repo):
        canonical, extra = vocab.canonical("codeberg", (label.name,), repo)
        translated, _ = vocab.wire("github", (*canonical, *extra), repo)
        for name in translated:
            result[name] = label
    return result


def _github_state(issue: Issue, repo: str) -> str:
    status = vocab.status_of("codeberg", issue.labels, issue.state, repo)
    state = vocab.native_state("github", status) or issue.state
    vocab.check("github", issue.labels, state, require_type=False, repo=repo)
    return state


def _milestone_for_issue(title: str, source: dict[str, Milestone],
                         target: dict[str, Milestone], repo: str) -> int | None:
    if not title:
        return None
    if title not in source:
        raise GitHostError(f"Codeberg issue 引用了未列出的里程碑: {title}")
    milestone = target.get(title)
    if milestone is None:
        source_milestone = source[title]
        milestone = github.create_milestone(
            source_milestone.title,
            source_milestone.due_on,
            source_milestone.description,
            repo=repo,
        )
        target[title] = milestone
        print(f"已创建 GitHub 里程碑: {milestone.title}")
    return milestone.id


def _sync_comments(source_issue: Issue, target_issue: Issue,
                   source_repo: str, target_repo: str) -> int:
    source_comments = _all_comments(codeberg, source_issue, source_repo)
    if not source_comments:
        return 0
    target_comments = _all_comments(github, target_issue, target_repo)
    existing = {marker for comment in target_comments
                if (marker := _comment_marker_from(comment.get("body") or ""))}
    added = 0
    for comment in source_comments:
        comment_id = comment.get("id")
        if comment_id is None:
            raise GitHostError(
                f"Codeberg issue #{source_issue.number} 有缺少 ID 的评论, 无法安全去重"
            )
        marker = _comment_marker(source_repo, source_issue.number, comment_id)
        if marker in existing:
            continue
        body = comment.get("body") or ""
        github.add_comment(target_issue.number, f"{body}\n\n{marker}" if body else marker,
                           repo=target_repo)
        existing.add(marker)
        added += 1
    return added


def _comment_marker_from(body: str) -> str:
    match = re.search(
        r"<!-- codeberg-comment:[^#\s]+/[^#\s]+#\d+:\d+ -->",
        body or "",
    )
    return match.group(0) if match else ""


def _source_issue_id(issue: Issue) -> int:
    try:
        return int(issue.issue_id)
    except (TypeError, ValueError):
        raise GitHostError(
            f"Codeberg issue #{issue.number} 缺少有效的内部 ID，无法按 ID 排序"
        ) from None


def sync_issues(source_repo: str, target_repo: str) -> SyncResult:
    """Make GitHub Issues match Codeberg and append comments not yet mirrored."""
    source_slug = codeberg.repo_name(source_repo)
    target_slug = github.repo_name(target_repo)
    print(f"开始同步: Codeberg {source_slug} -> GitHub {target_slug}")
    source_issues = _all_issues(codeberg, source_slug)
    source_issues.sort(key=_source_issue_id)
    print(f"已读取 Codeberg Issues: {len(source_issues)} 条，按内部 ID 升序处理")
    target_issues = _all_issues(github, target_slug)
    print(f"已读取 GitHub Issues: {len(target_issues)} 条")

    targets_by_source: dict[int, Issue] = {}
    source_numbers = {int(issue.number) for issue in source_issues}
    github_only: list[Issue] = []
    for target in target_issues:
        number = _marker_number(target.body, source_slug)
        if number is None or number not in source_numbers:
            github_only.append(target)
            continue
        if number in targets_by_source:
            raise GitHostError(
                f"GitHub 有多个 Issue 标记为 Codeberg #{number}; 请先手动处理重复项"
            )
        targets_by_source[number] = target
    print(
        f"已识别 GitHub 镜像: {len(targets_by_source)} 条，"
        f"GitHub 独有或源端已删除: {len(github_only)} 条"
    )

    source_milestones = {
        item.title: item for item in _all_milestones(codeberg, source_slug)
    }
    target_milestones = {
        item.title: item for item in _all_milestones(github, target_slug)
    }
    print(
        f"已读取里程碑: Codeberg {len(source_milestones)} 个，"
        f"GitHub {len(target_milestones)} 个"
    )

    source_data = [
        (issue, _source_labels(issue, source_slug), _github_state(issue, source_slug))
        for issue in source_issues
    ]
    for issue, _, _ in source_data:
        if issue.milestone and issue.milestone not in source_milestones:
            raise GitHostError(
                f"Codeberg issue #{issue.number} 引用了未列出的里程碑: {issue.milestone}"
            )

    required_labels = {label for _, labels, _ in source_data for label in labels}
    available_labels = {label.name for label in github.list_labels(repo=target_slug)}
    missing_labels = sorted(required_labels - available_labels)
    metadata = _source_label_metadata(source_slug)
    if missing_labels:
        print(f"GitHub 缺少 {len(missing_labels)} 个标签，开始创建")
    for name in missing_labels:
        source_label = metadata.get(name)
        github.create_label(
            name,
            color=source_label.color or "#ededed" if source_label else "#ededed",
            description=source_label.description if source_label else "",
            repo=target_slug,
        )
        print(f"已创建 GitHub 标签: {name}")

    created = updated = unchanged = comments_added = 0
    for position, (source, issue_labels, state) in enumerate(source_data, 1):
        source_number = int(source.number)
        source_id = _source_issue_id(source)
        print(
            f"[{position}/{len(source_data)}] "
            f"处理 Codeberg #{source_number} (ID {source_id}): {source.title}"
        )
        marker = _issue_marker(source_slug, source.number)
        body = _body_with_marker(source.body, marker)
        milestone_number = _milestone_for_issue(
            source.milestone, source_milestones, target_milestones, target_slug
        )
        target = targets_by_source.get(source_number)

        if target is None:
            target = github.create_issue(
                source.title,
                body,
                issue_labels,
                source.assignees,
                milestone=milestone_number or "",
                repo=target_slug,
                closed=state == "closed",
                require_type=False,
            )
            created += 1
            action = f"已创建 GitHub #{target.number}"
        else:
            needs_update = (
                source.title != target.title
                or body != target.body
                or set(issue_labels) != set(target.labels)
                or set(source.assignees) != set(target.assignees)
                or source.milestone != target.milestone
                or state != target.state
            )
            if needs_update:
                target = github.update_issue(
                    target.number,
                    title=source.title,
                    body=body,
                    labels=issue_labels,
                    assignees=source.assignees,
                    milestone=milestone_number if milestone_number is not None
                    else ("" if target.milestone else None),
                    state=state,
                    repo=target_slug,
                )
                updated += 1
                action = f"已更新 GitHub #{target.number}"
            else:
                unchanged += 1
                action = f"GitHub #{target.number} 无需更新"

        issue_comments_added = _sync_comments(source, target, source_slug, target_slug)
        comments_added += issue_comments_added
        print(f"  {action}；新增评论 {issue_comments_added} 条")

    result = SyncResult(created, updated, unchanged, comments_added, tuple(github_only))
    print(
        f"同步完成: 新建 {result.created}, 更新 {result.updated}, "
        f"未变更 {result.unchanged}, 新增评论 {result.comments_added}, "
        f"GitHub 独有 {len(result.github_only)}"
    )
    return result
