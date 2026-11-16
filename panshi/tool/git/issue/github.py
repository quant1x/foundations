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
    """取访问令牌(写操作必需): 参数优先, 其次 `GITHUB_TOKEN`。

    :param token: 显式给出的令牌
    :return: 令牌文本
    :raises GitHostError: 未给参数且配置项为空
    """
    return token or require_token(TOKEN_ENV)


def _optional_token(token: str | None = None) -> str:
    """读操作的令牌: 缺失时用空串走匿名请求(公开仓库可匿名读)。

    :param token: 显式给出的令牌
    :return: 令牌文本; 未配置时为空串
    """
    return token or setting(TOKEN_ENV)


def _split(repo: str | None = None) -> tuple[str, str]:
    """仓库拆成 (owner, repo): 参数 → `GITHUB_REPO` → 当前仓库 origin。

    :param repo: 显式给出的仓库标识
    :return: `(owner, name)`
    :raises GitHostError: 三处都取不到, 或标识不是 `owner/name` 形态
    """
    value = repo or setting(REPO_ENV) or origin_repo()
    if not value:
        raise GitHostError("GitHub 仓库未指定; 请传 --repo owner/name、设置 GITHUB_REPO, "
                           "或在当前 git 仓库配置 origin")
    return split_repo(value)


def repo_name(repo: str | None = None) -> str:
    """当前仓库标识 `owner/name`, 供显示与仓库级标签映射使用。

    :param repo: 显式给出的仓库标识
    :return: 规范化的 `owner/name`
    """
    owner, name = _split(repo)
    return f"{owner}/{name}"


def _request(method: str, path: str, *, token: str | None = None,
             params: dict | None = None, payload: dict | None = None):
    """GitHub 走 Bearer 鉴权; `token` 为空时匿名请求。

    :param method: HTTP 方法
    :param path: 相对 `BASE` 的路径
    :param token: 访问令牌
    :param params: 查询参数
    :param payload: JSON 请求体
    :return: 响应 JSON; 响应体为空时返回 `None`
    :raises GitHostError: 状态码 >= 400
    """
    return request(method, f"{BASE}{path}", token=token or "", auth="bearer",
                   params=params, json_body=payload)


def _issue_of(record: dict) -> Issue:
    """把接口返回的工单对象转成 `Issue`

    :param record: 接口返回的工单原始字典
    :return: 工单对象
    """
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
    """把接口返回的里程碑对象转成 `Milestone`

    :param record: 接口返回的里程碑原始字典
    :return: 里程碑对象
    """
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
    """里程碑传正整数就是编号, 传标题就查一次换编号。

    :param milestone: 里程碑编号或标题; 空值表示不设里程碑
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 里程碑编号; 不设时为 `None`
    :raises GitHostError: 编号非正, 或标题在仓库里不存在
    """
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
    """把 `YYYY-MM-DD` 补成 RFC3339(`T00:00:00Z`); 已带时刻的原样返回。

    :param value: 日期或时刻文本
    :return: RFC3339 文本; 入参为空时为空串
    """
    text = (value or "").strip()
    return text if not text or "T" in text else f"{text}T00:00:00Z"


def create_issue(title: str, body: str = "", labels: Sequence[str] = (),
                 assignees: Sequence[str] = (), due_date: str = "",
                 milestone: str | int = "", repo: str | None = None,
                 token: str | None = None, closed: bool = False,
                 state: str = "", require_type: bool = True) -> Issue:
    """建一张工单。`closed=True` 或结案标签会让它建成后立即关闭。

    :param title: 标题
    :param body: 正文(Markdown)
    :param labels: 标签名(本体名或平台名)
    :param assignees: 指派的用户名
    :param due_date: 截止日; GitHub 无该字段, 传了即报错
    :param milestone: 里程碑编号或标题
    :param repo: 仓库标识
    :param token: 访问令牌
    :param closed: 是否建成即关闭
    :param state: 显式给出的原生状态; 空串表示由标签推出
    :param require_type: 是否要求类别标签
    :return: 新建的工单
    :raises GitHostError: 标题为空、传了截止日、状态非法、标签或状态不自洽, 或接口失败
    """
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
    """列工单; 带关键词时走搜索接口。已排除 PR(PR 也出现在 issues 里)。

    :param state: 状态筛选(open / closed / all)
    :param limit: 每页条数, 上限 50
    :param query: 关键词
    :param repo: 仓库标识
    :param token: 访问令牌
    :param page: 页码, 从 1 起
    :return: 工单列表
    :raises GitHostError: 状态取值非法, 或接口失败
    """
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
    """列评论的一页原始 API 记录。

    :param index: 工单号
    :param limit: 每页条数, 上限 100
    :param page: 页码, 从 1 起
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 评论原始字典列表
    """
    slug = repo_name(repo)
    return _request(
        "GET", f"/repos/{slug}/issues/{index}/comments",
        token=_optional_token(token),
        params={"per_page": max(1, min(limit, 100)), "page": max(1, page)},
    ) or []


def get_issue(index: int | str, repo: str | None = None,
              token: str | None = None) -> Issue:
    """取单张工单

    :param index: 工单号
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 工单对象
    :raises GitHostError: 接口失败
    """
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
    """改工单: 只传要改的字段, 没传的保持原样。

    只改标签时先读回当前状态, 免得状态标签与原生状态脱节。

    :param index: 工单号
    :param title: 新标题
    :param body: 新正文
    :param labels: 新标签(整组替换)
    :param assignees: 新指派(整组替换)
    :param due_date: 传非 None 即报错(GitHub 无该字段)
    :param milestone: 新里程碑
    :param state: 新原生状态
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 更新后的工单
    :raises GitHostError: 传了截止日、没有要改的字段、状态非法, 或标签与状态不自洽
    """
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
    """给某张工单追加评论, 返回评论的网页地址。

    :param index: 工单号
    :param body: 评论正文
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 评论地址; 接口未返回时为空串
    :raises GitHostError: 评论内容为空, 或接口失败
    """
    if not body.strip():
        raise GitHostError("评论内容不能为空")
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/issues/{index}/comments",
                      token=_token(token), payload={"body": body}) or {}
    return record.get("html_url") or ""


def list_labels(repo: str | None = None, token: str | None = None) -> list[Label]:
    """仓库的全部标签。

    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 标签列表
    :raises GitHostError: 接口失败
    """
    slug = repo_name(repo)
    records = _request("GET", f"/repos/{slug}/labels", token=_optional_token(token),
                       params={"per_page": 100}) or []
    return [Label(id=record.get("id") or 0, name=record.get("name") or "",
                  color=record.get("color") or "",
                  description=record.get("description") or "") for record in records]


def create_label(name: str, color: str = "#ededed", description: str = "",
                 repo: str | None = None, token: str | None = None,
                 exclusive: bool = False) -> Label:
    """建一个仓库标签。GitHub 没有互斥(作用域)概念。

    :param name: 标签名
    :param color: 六位十六进制颜色, 可带 `#`
    :param description: 标签说明
    :param repo: 仓库标识
    :param token: 访问令牌
    :param exclusive: 互斥标记; GitHub 无该概念, 传了即报错
    :return: 新建的标签
    :raises GitHostError: 名字为空、传了互斥标记, 或接口失败
    """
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
    """改标签: 只传要改的字段。GitHub 的改名与改色走同一接口, 按旧名字定位。

    :param label_id: 标签 ID
    :param name: 新名字
    :param color: 新颜色
    :param description: 新说明
    :param exclusive: 互斥标记; GitHub 无该概念, 传非 None 即报错
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 更新后的标签
    :raises GitHostError: 传了互斥标记、没有要改的字段, 或标签 ID 不存在
    """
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
    """仓库的里程碑

    :param state: 状态筛选(open / closed / all)
    :param repo: 仓库标识
    :param token: 访问令牌
    :param limit: 每页条数, 上限 100
    :param page: 页码, 从 1 起
    :return: 里程碑列表
    :raises GitHostError: 状态取值非法, 或接口失败
    """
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
    """建一个里程碑。`due_on` 传 `YYYY-MM-DD`。

    :param title: 里程碑标题
    :param due_on: 截止日
    :param description: 说明
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 新建的里程碑
    :raises GitHostError: 标题为空, 或接口失败
    """
    if not title.strip():
        raise GitHostError("里程碑标题不能为空")
    payload: dict = {"title": title.strip(), "description": description}
    if due_on:
        payload["due_on"] = _date_of(due_on)
    slug = repo_name(repo)
    record = _request("POST", f"/repos/{slug}/milestones", token=_token(token),
                      payload=payload) or {}
    return _milestone_of(record)
