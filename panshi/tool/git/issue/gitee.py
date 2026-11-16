# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Gitee 工单接口(Open API v5)。

与 Codeberg(Gitea)的差异都收在这一层:

| 项 | Codeberg | Gitee |
| --- | --- | --- |
| 鉴权 | `Authorization: token` 请求头 | `access_token` 参数(查询串或表单) |
| 建单 | `POST /repos/{owner}/{repo}/issues` | `POST /repos/{owner}/issues`, **repo 在表单里** |
| 建单即关闭 | 有 `closed` 字段 | **没有**, 建完再 PATCH 状态 |
| 状态 | `open` / `closed` | `open` / `progressing` / `closed` / `rejected` |
| 标签 | 传 ID 数组 | 传**逗号分隔的名字** |
| 截止日期 | `due_date` | **没有该字段**, 传了就报错 |
| 里程碑 | 传 ID | 传 ID |

结案语义在 Gitee 上是**原生状态**, 不靠标签: `status/已完成` ↔ `closed`、`status/已拒绝` ↔
`rejected`、`status/已搁置` ↔ `progressing`(Gitee 没有"搁置", 只能借用"进行中", README 已注明)。
"""

from __future__ import annotations

from typing import Any, Sequence

from . import labels as vocab
from ._base import (GitHostError, Issue, Label, Milestone, origin_repo, request,
                     require_token, split_repo, token_env)

HOST = "gitee"
SITE = "https://gitee.com"
BASE = f"{SITE}/api/v5"
DEFAULT_REPO = "quant1x/foundations"
TOKEN_ENV = token_env(SITE)
REPO_ENV = "GITEE_REPO"

# 本体状态 -> 原生状态(含 rejected 的写法差异)见 labels.STATUS_STATE; 这里只留接口细节。
# Gitee 的真实状态是"工作项状态"(issue_state / issue_state_detail.id), 比 state 的
# open/progressing/closed 更细:
#   id=1 待办的   → state=open
#   id=2 进行中   → state=progressing
#   id=3 已完成   → state=closed
#   id=4 已拒绝   → **没有对应的 state 值**, 只能用 issue_state_id 写(接口未文档化)
# 注意: 每个仓库按"工作项类型"限定可用状态; 任务类型通常只有 1/2/3, 写 4 会返回
# 403 "状态不属于该任务的工作项类型" —— 原样抛出, 让调用方看到真实原因而不是被抹成 closed。
STATE_IDS = {"open": 1, "progressing": 2, "closed": 3, "rejected": 4}


def _token(token: str | None = None) -> str:
    """取访问令牌: 参数优先, 其次按域名推出的 `GITEE_TOKEN`。

    :param token: 显式给出的令牌
    :return: 令牌文本
    :raises GitHostError: 未给参数且配置项为空
    """
    return token or require_token(TOKEN_ENV)


def _split(repo: str | None = None) -> tuple[str, str]:
    """仓库拆成 (owner, repo): 参数 → `GITEE_REPO` → 当前仓库 origin → 内置默认值。

    :param repo: 显式给出的仓库标识
    :return: `(owner, repo)`
    :raises GitHostError: 标识不是 `owner/name` 形态
    """
    return split_repo(repo, REPO_ENV, default=origin_repo() or DEFAULT_REPO)


def repo_name(repo: str | None = None) -> str:
    """当前仓库标识 `owner/name`, 供显示与仓库级标签映射使用。

    :param repo: 显式给出的仓库标识
    :return: 规范化的 `owner/name`
    """
    owner, name = _split(repo)
    return f"{owner}/{name}"


def _call(method: str, path: str, *, token: str | None = None,
          params: dict | None = None, data: dict | None = None) -> Any:
    """Gitee 走 `access_token` 参数鉴权。

    :param method: HTTP 方法
    :param path: 相对 `BASE` 的路径
    :param token: 访问令牌
    :param params: 查询参数
    :param data: 表单字段
    :return: 响应 JSON; 响应体为空时返回 `None`
    :raises GitHostError: 状态码 >= 400
    """
    return request(method, f"{BASE}{path}", token=_token(token), auth="query",
                   params=params, data=data)


def _labels_of(record: dict) -> tuple[str, ...]:
    """把响应里的标签对象数组收成标签名元组

    :param record: 接口返回的工单原始字典
    :return: 标签名元组
    """
    return tuple(item.get("name") or "" for item in record.get("labels") or ())


def _issue_of(record: dict) -> Issue:
    """把接口返回的工单对象转成 `Issue`

    :param record: 接口返回的工单原始字典
    :return: 工单对象
    """
    assignee = record.get("assignee") or {}
    milestone = record.get("milestone") or {}
    return Issue(
        number=record.get("number") or 0,
        title=record.get("title") or "",
        state=record.get("state") or "",
        url=record.get("html_url") or record.get("url") or "",
        state_detail=record.get("issue_state") or "",
        body=record.get("body") or "",
        labels=_labels_of(record),
        assignees=(assignee.get("login") or "",) if assignee else (),
        milestone=milestone.get("title") or "",
        due_date="",  # Gitee 无该字段
        created_at=record.get("created_at") or "",
        closed_at=record.get("finished_at") or "",
        issue_id=record.get("id"),  # 单号(number)是 IKRKC9 这类字符串, 同步排序只能用内部 ID
    )


def create_issue(title: str, body: str = "", labels: Sequence[str] = (),
                 assignees: Sequence[str] = (), due_date: str = "", milestone: str | int = "",
                 repo: str | None = None, token: str | None = None,
                 closed: bool = False, state: str = "") -> Issue:
    """建一张工单。Gitee 的建单路径把 repo 放在表单里, 且没有 `closed` 字段, 建完再补状态。

    :param title: 标题
    :param body: 正文(Markdown)
    :param labels: 标签名
    :param assignees: 指派的用户名; Gitee 只支持单个
    :param due_date: 截止日; Gitee 无该字段, 传了即报错
    :param milestone: 里程碑 ID 或标题
    :param repo: 仓库标识
    :param token: 访问令牌
    :param closed: 是否建成即关闭
    :param state: 显式给出的原生状态; 空串表示由标签推出
    :return: 新建的工单(回读一次)
    :raises GitHostError: 标题为空、传了截止日、标签或状态不自洽, 或接口失败
    """
    if not title.strip():
        raise GitHostError("标题不能为空")
    if due_date:
        raise GitHostError("Gitee 的 issue 没有截止日期字段; 请去掉 --due, 或改用 --milestone 表达期限")
    owner, name = _split(repo)
    slug = f"{owner}/{name}"
    native = vocab.check(HOST, labels, state or ("closed" if closed else ""), repo=slug)
    wire_labels, _ = vocab.wire(HOST, labels, repo=slug)
    data: dict = {"repo": name, "title": title.strip(), "body": body}
    if assignees:
        data["assignee"] = list(assignees)[0]  # Gitee 只支持单个指派
    if wire_labels:
        data["labels"] = ",".join(wire_labels)
    if milestone not in ("", None):
        data["milestone"] = int(milestone) if str(milestone).isdigit() else milestone
    record = _call("POST", f"/repos/{owner}/issues", token=token, data=data) or {}
    number = record.get("number") or ""
    if native and native != "open":
        update_issue(number, state=native, repo=repo, token=token)
    # 建单响应里没有 labels 等字段, 回读一次才是完整视图
    return get_issue(number, repo=repo, token=token)


def list_issues(state: str = "open", limit: int = 30, query: str = "",
                repo: str | None = None, token: str | None = None,
                page: int = 1) -> list[Issue]:
    """列工单。`state` 支持 `open` / `progressing` / `closed` / `rejected` / `all`。

    :param state: 状态筛选
    :param limit: 每页条数, 上限 50
    :param query: 关键词
    :param repo: 仓库标识
    :param token: 访问令牌
    :param page: 页码, 从 1 起
    :return: 工单列表
    """
    owner, name = _split(repo)
    params: dict = {"state": state, "per_page": max(1, min(limit, 50)),
                    "page": max(1, page)}
    if query:
        params["q"] = query
    records = _call("GET", f"/repos/{owner}/{name}/issues", token=token, params=params) or []
    return [_issue_of(record) for record in records]


def get_issue(index: int | str, repo: str | None = None, token: str | None = None) -> Issue:
    """取单张工单

    :param index: 工单号(可为字母数字串)
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 工单对象
    :raises GitHostError: 接口失败
    """
    owner, name = _split(repo)
    return _issue_of(_call("GET", f"/repos/{owner}/{name}/issues/{index}", token=token) or {})


def list_comments(index: int | str, limit: int = 50, page: int = 1,
                  repo: str | None = None, token: str | None = None) -> list[dict]:
    """列评论; 返回平台原始记录, 同步只用到 `id` 与 `body`。

    :param index: 工单号
    :param limit: 每页条数, 上限 50
    :param page: 页码, 从 1 起
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 评论原始字典列表
    """
    owner, name = _split(repo)
    return _call("GET", f"/repos/{owner}/{name}/issues/{index}/comments", token=token,
                 params={"per_page": max(1, min(limit, 50)),
                         "page": max(1, page)}) or []


def update_issue(index: int | str, *, title: str | None = None, body: str | None = None,
                 labels: Sequence[str] | None = None, assignees: Sequence[str] | None = None,
                 due_date: str | None = None, milestone: str | int | None = None,
                 state: str | None = None, repo: str | None = None,
                 token: str | None = None) -> Issue:
    """改工单; `state` 用 Gitee 的原生值(open/progressing/closed/rejected)。

    :param index: 工单号
    :param title: 新标题
    :param body: 新正文
    :param labels: 新标签(整组替换)
    :param assignees: 新指派(整组替换, 只取第一个)
    :param due_date: 传非 None 即报错(Gitee 无该字段)
    :param milestone: 新里程碑
    :param state: 新原生状态
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 更新后的工单
    :raises GitHostError: 传了截止日、没有要改的字段、状态非法, 或接口失败
    """
    if due_date is not None:
        raise GitHostError("Gitee 的 issue 没有截止日期字段, 不能设置 --due")
    owner, name = _split(repo)
    # 与建单同一约定: repo 走表单, 路径只带 owner(Gitee 的仓库级 issue 路径对 PATCH 不认)
    data: dict = {"repo": name}
    if title:
        data["title"] = title
    if body is not None:
        data["body"] = body
    if labels is not None:
        wire_labels, _ = vocab.wire(HOST, labels, repo=f"{owner}/{name}")
        data["labels"] = ",".join(wire_labels)
        state = vocab.check(HOST, labels, state or "", require_type=False,
                            repo=f"{owner}/{name}") or state
    if assignees is not None:
        data["assignee"] = list(assignees)[0] if assignees else ""
    if milestone is not None:
        data["milestone"] = int(milestone) if str(milestone).isdigit() else milestone
    if state:
        if state not in STATE_IDS:
            raise GitHostError(f"Gitee 的 state 只能是 {' / '.join(STATE_IDS)}, 收到 {state!r}")
        if state == "rejected":
            # 没有 state=rejected 这个值, 只能靠工作项状态 id; 该仓库类型不支持时由服务端拒绝
            data["issue_state_id"] = STATE_IDS[state]
        else:
            data["state"] = state
    if len(data) == 1:  # 只剩 repo, 说明没传任何要改的字段
        raise GitHostError("没有要修改的字段")
    return _issue_of(_call("PATCH", f"/repos/{owner}/issues/{index}",
                           token=token, data=data) or {})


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
    owner, name = _split(repo)
    record = _call("POST", f"/repos/{owner}/{name}/issues/{index}/comments",
                   token=token, data={"body": body}) or {}
    return record.get("html_url") or record.get("url") or ""


def list_labels(repo: str | None = None, token: str | None = None) -> list[Label]:
    """仓库的全部标签

    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 标签列表
    :raises GitHostError: 接口失败
    """
    owner, name = _split(repo)
    records = _call("GET", f"/repos/{owner}/{name}/labels", token=token) or []
    return [Label(id=r.get("id") or 0, name=r.get("name") or "",
                  color=r.get("color") or "", description=r.get("description") or "")
            for r in records]


def create_label(name: str, color: str = "#ededed", description: str = "",
                 repo: str | None = None, token: str | None = None,
                 exclusive: bool = False) -> Label:
    """建标签。Gitee 只收 name 与 color, 没有描述与互斥概念(传了就报错)。

    :param name: 标签名
    :param color: 六位十六进制颜色, 可带 `#`
    :param description: 标签说明; Gitee 无该字段, 传了即报错
    :param repo: 仓库标识
    :param token: 访问令牌
    :param exclusive: 互斥标记; Gitee 无该概念, 传了即报错
    :return: 新建的标签
    :raises GitHostError: 名字为空、传了描述或互斥标记, 或接口失败
    """
    if not name.strip():
        raise GitHostError("标签名不能为空")
    if description:
        raise GitHostError("Gitee 的标签没有描述字段")
    if exclusive:
        raise GitHostError("Gitee 的标签没有互斥(作用域)概念")
    owner, name_ = _split(repo)
    record = _call("POST", f"/repos/{owner}/{name_}/labels", token=token,
                   data={"name": name.strip(), "color": color.lstrip("#")}) or {}
    return Label(id=record.get("id") or 0, name=record.get("name") or "",
                 color=record.get("color") or "")


def list_milestones(state: str = "open", repo: str | None = None,
                    token: str | None = None, limit: int = 50,
                    page: int = 1) -> list[Milestone]:
    """仓库的里程碑

    :param state: 状态筛选(open / closed / all)
    :param repo: 仓库标识
    :param token: 访问令牌
    :param limit: 每页条数, 上限 50
    :param page: 页码, 从 1 起
    :return: 里程碑列表
    :raises GitHostError: 接口失败
    """
    owner, name = _split(repo)
    records = _call("GET", f"/repos/{owner}/{name}/milestones", token=token,
                    params={"state": state, "per_page": max(1, min(limit, 50)),
                            "page": max(1, page)}) or []
    return [Milestone(id=r.get("id") or 0, title=r.get("title") or "",
                      state=r.get("state") or "", due_on=r.get("due_on") or "",
                      description=r.get("description") or "")
            for r in records]
