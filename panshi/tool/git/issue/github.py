# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""GitHub Issues REST API adapter."""

from __future__ import annotations

from typing import Sequence
from urllib.parse import quote

from . import labels as vocab
from ._base import (GitHostError, Issue, Label, Milestone, origin_repo, request,
                    require_token, setting, split_repo, token_env)

HOST = "github"
SITE = "https://github.com"        # 站点域名; REST API 另在 api.github.com
BASE = "https://api.github.com"
TOKEN_ENV = token_env(SITE)
REPO_ENV = "GITHUB_REPO"


def _token(token: str | None = None) -> str:
    return token or require_token(TOKEN_ENV)


def _optional_token(token: str | None = None) -> str:
    return token or setting(TOKEN_ENV)


def _split(repo: str | None = None) -> tuple[str, str]:
    value = repo or setting(REPO_ENV) or origin_repo()
    if not value:
        raise GitHostError("GitHub 仓库未指定; 请传 --repo owner/name、设置 GITHUB_REPO, "
                           "或在当前 git 仓库配置 origin")
    return split_repo(value)


def repo_name(repo: str | None = None) -> str:
    owner, name = _split(repo)
    return f"{owner}/{name}"


def _request(method: str, path: str, *, token: str | None = None,
             params: dict | None = None, payload: dict | None = None):
    return request(method, f"{BASE}{path}", token=token or "", auth="bearer",
                   params=params, json_body=payload)


def _issue_of(record: dict) -> Issue:
    milestone = record.get("milestone") or {}
    return Issue(
        number=record.get("number") or 0,
        title=record.get("title") or "",
        state=record.get("state") or "",
        url=record.get("html_url") or "",
        body=record.get("body") or "",
        labels=tuple(label.get("name") or "" for label in record.get("labels") or ()),
        assignees=tuple(user.get("login") or "" for user in record.get("assignees") or ()),
        milestone=milestone.get("title") or "",
        created_at=record.get("created_at") or "",
        closed_at=record.get("closed_at") or "",
    )


def _milestone_of(record: dict) -> Milestone:
    return Milestone(
        id=record.get("number") or 0,
        title=record.get("title") or "",
        state=record.get("state") or "",
        due_on=record.get("due_on") or "",
        open_issues=record.get("open_issues") or 0,
        closed_issues=record.get("closed_issues") or 0,
        description=record.get("description") or "",
    )


def _milestone_number(milestone: str | int, repo: str | None,
                      token: str | None) -> int | None:
    if milestone in ("", None):
        return None
    if str(milestone).isdigit():
        number = int(milestone)
        if number > 0:
            return number
    else:
        for item in list_milestones("all", repo, token):
            if item.title == milestone:
                return item.id
    raise GitHostError(f"GitHub milestone 必须是正整数编号或已有标题: {milestone!r}")


def _date_of(value: str) -> str:
    text = (value or "").strip()
    return text if not text or "T" in text else f"{text}T00:00:00Z"


def create_issue(title: str, body: str = "", labels: Sequence[str] = (),
                 assignees: Sequence[str] = (), due_date: str = "",
                 milestone: str | int = "", repo: str | None = None,
                 token: str | None = None, closed: bool = False,
                 state: str = "", require_type: bool = True) -> Issue:
    if not title.strip():
        raise GitHostError("标题不能为空")
    if due_date:
        raise GitHostError("GitHub issue 没有截止日期字段; 请去掉 --due")
    if state and state not in ("open", "closed"):
        raise GitHostError(f"GitHub state 只能是 open / closed, 收到 {state!r}")
    slug = repo_name(repo)
    native = vocab.check(HOST, labels, state or ("closed" if closed else ""),
                         require_type=require_type, repo=slug)
    wire_labels, _ = vocab.wire(HOST, labels, repo=slug)
    payload: dict = {"title": title.strip(), "body": body, "labels": wire_labels}
    if assignees:
        payload["assignees"] = list(assignees)
    number = _milestone_number(milestone, repo, token)
    if number is not None:
        payload["milestone"] = number
    record = _request("POST", f"/repos/{slug}/issues", token=_token(token),
                      payload=payload) or {}
    issue = _issue_of(record)
    if native == "closed":
        return update_issue(issue.number, labels=labels, state=native,
                            repo=slug, token=token)
    return issue


def list_issues(state: str = "open", limit: int = 30, query: str = "",
                repo: str | None = None, token: str | None = None,
                page: int = 1) -> list[Issue]:
    if state not in ("open", "closed", "all"):
        raise GitHostError(f"GitHub state 只能是 open / closed / all, 收到 {state!r}")
    slug = repo_name(repo)
    per_page = max(1, min(limit, 50))
    if query:
        search = f"repo:{slug} is:issue {query}"
        if state != "all":
            search += f" state:{state}"
        response = _request("GET", "/search/issues", token=_optional_token(token),
                            params={"q": search, "per_page": per_page,
                                    "page": max(1, page)}) or {}
        records = response.get("items") or []
    else:
        params = {"state": state, "per_page": per_page, "page": max(1, page)}
        records = _request("GET", f"/repos/{slug}/issues",
                           token=_optional_token(token), params=params) or []
    return [_issue_of(record) for record in records if "pull_request" not in record]


def list_comments(index: int | str, limit: int = 50, page: int = 1,
                  repo: str | None = None,
                  token: str | None = None) -> list[dict]:
    slug = repo_name(repo)
    return _request(
        "GET", f"/repos/{slug}/issues/{index}/comments",
        token=_optional_token(token),
        params={"per_page": max(1, min(limit, 100)), "page": max(1, page)},
    ) or []


def get_issue(index: int | str, repo: str | None = None,
              token: str | None = None) -> Issue:
    slug = repo_name(repo)
    record = _request("GET", f"/repos/{slug}/issues/{index}",
                      token=_optional_token(token)) or {}
    return _issue_of(record)


def update_issue(index: int | str, *, title: str | None = None,
                 body: str | None = None, labels: Sequence[str] | None = None,
                 assignees: Sequence[str] | None = None,
                 due_date: str | None = None, milestone: str | int | None = None,
                 state: str | None = None, repo: str | None = None,
                 token: str | None = None) -> Issue:
    if due_date is not None:
        raise GitHostError("GitHub issue 没有截止日期字段, 不能设置 --due")
    slug = repo_name(repo)
    current: Issue | None = None
    if labels is None or state is None:
        current = get_issue(index, repo, token)
        known_labels = list(labels) if labels is not None else list(current.labels)
        known_state = state if state is not None else current.state
        if state is None and labels is not None and vocab.status_of(HOST, known_labels, repo=slug):
            known_state = ""
    else:
        known_labels = list(labels)
        known_state = state
    native = vocab.check(HOST, known_labels, known_state, require_type=False, repo=slug)
    if state is None and current is not None and native != current.state:
        state = native

    payload: dict = {}
    if title:
        payload["title"] = title
    if body is not None:
        payload["body"] = body
    if labels is not None:
        payload["labels"], _ = vocab.wire(HOST, labels, repo=slug)
    if assignees is not None:
        payload["assignees"] = list(assignees)
    if milestone is not None:
        number = _milestone_number(milestone, repo, token)
        payload["milestone"] = number
    if state is not None:
        if state not in ("open", "closed"):
            raise GitHostError(f"GitHub state 只能是 open / closed, 收到 {state!r}")
        payload["state"] = state
    if not payload:
        raise GitHostError("没有要修改的字段")
    record = _request("PATCH", f"/repos/{slug}/issues/{index}", token=_token(token),
                      payload=payload) or {}
    return _issue_of(record)


def add_comment(index: int | str, body: str, repo: str | None = None,
                token: str | None = None) -> str:
    if not body.strip():
        raise GitHostError("评论内容不能为空")
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/issues/{index}/comments",
                      token=_token(token), payload={"body": body}) or {}
    return record.get("html_url") or ""


def list_labels(repo: str | None = None, token: str | None = None) -> list[Label]:
    slug = repo_name(repo)
    records = _request("GET", f"/repos/{slug}/labels", token=_optional_token(token),
                       params={"per_page": 100}) or []
    return [Label(id=record.get("id") or 0, name=record.get("name") or "",
                  color=record.get("color") or "",
                  description=record.get("description") or "") for record in records]


def create_label(name: str, color: str = "#ededed", description: str = "",
                 repo: str | None = None, token: str | None = None,
                 exclusive: bool = False) -> Label:
    if not name.strip():
        raise GitHostError("标签名不能为空")
    if exclusive:
        raise GitHostError("GitHub 不支持互斥标签")
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/labels", token=_token(token),
                      payload={"name": name.strip(), "color": color.lstrip("#"),
                               "description": description}) or {}
    return Label(id=record.get("id") or 0, name=record.get("name") or "",
                 color=record.get("color") or "",
                 description=record.get("description") or "")


def update_label(label_id: int, *, name: str | None = None,
                 color: str | None = None, description: str | None = None,
                 exclusive: bool | None = None, repo: str | None = None,
                 token: str | None = None) -> Label:
    if exclusive is not None:
        raise GitHostError("GitHub 不支持互斥标签")
    payload: dict = {}
    if name is not None:
        payload["new_name"] = name
    if color is not None:
        payload["color"] = color.lstrip("#")
    if description is not None:
        payload["description"] = description
    if not payload:
        raise GitHostError("没有要修改的字段")
    label = next((item for item in list_labels(repo, token) if item.id == label_id), None)
    if label is None:
        raise GitHostError(f"GitHub 标签 ID 不存在: {label_id}")
    slug = repo_name(repo)
    record = _request("PATCH", f"/repos/{slug}/labels/{quote(label.name, safe='')}",
                      token=_token(token), payload=payload) or {}
    return Label(id=record.get("id") or label.id,
                 name=record.get("name") or name or label.name,
                 color=record.get("color") or color or label.color,
                 description=record.get("description") or description or label.description)


def list_milestones(state: str = "open", repo: str | None = None,
                    token: str | None = None, limit: int = 50,
                    page: int = 1) -> list[Milestone]:
    if state not in ("open", "closed", "all"):
        raise GitHostError(f"GitHub milestone state 只能是 open / closed / all, 收到 {state!r}")
    slug = repo_name(repo)
    records = _request("GET", f"/repos/{slug}/milestones", token=_optional_token(token),
                       params={"state": state, "per_page": max(1, min(limit, 100)),
                               "page": max(1, page)}) or []
    return [_milestone_of(record) for record in records]


def create_milestone(title: str, due_on: str = "", description: str = "",
                     repo: str | None = None,
                     token: str | None = None) -> Milestone:
    if not title.strip():
        raise GitHostError("里程碑标题不能为空")
    payload: dict = {"title": title.strip(), "description": description}
    if due_on:
        payload["due_on"] = _date_of(due_on)
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/milestones", token=_token(token),
                      payload=payload) or {}
    return _milestone_of(record)
