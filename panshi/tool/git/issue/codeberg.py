# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Codeberg(Gitea)工单接口: 建单、维护、查标签与里程碑。

接口取自 Codeberg 自带的 `swagger.v1.json`, 不引第三方 SDK。一张工单的字段分三类,
免得每次翻文档:

**内容**(写进正文, 人读的)

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `title` | str | 必填。一句话说清要做什么, 不用版本号代替 |
| `body` | str(Markdown) | 背景 / 需求 / 不在范围 / 验收, 见 `.gitea/ISSUE_TEMPLATE/proposal.md` |

**属性**(平台字段, 不进正文)

| 字段 | 接口字段 | 传什么 | 说明 |
| --- | --- | --- | --- |
| 标签 | `labels` | **名字** | 接口只认 ID, 这里按名字查 `/labels` 换成 ID |
| 指派 | `assignees` | **用户名** | 可多人; 用户名不存在时由服务端拒绝 |
| 截止 | `due_date` | `YYYY-MM-DD` | 只取日期, 时刻被忽略; 传空串表示清除 |
| 里程碑 | `milestone` | **标题或 ID** | 按标题查 `/milestones` 换成 ID |
| 状态 | `state` | `open` / `closed` | 补录历史时可直接建成 closed |

**时间**: 起止时间是 Issue 自带字段(`created_at` / `closed_at`), 由平台记录, **不写进正文**;
接口不允许回填, 所以补录的单平台时间恒为补录时刻 —— 平台限制, 不是可以编的数据。

鉴权用访问令牌, 放在请求头 `Authorization: token <TOKEN>`。Codeberg 的网页令牌是**全权令牌**,
等同账号权限, 没有 scope 细分: `CODEBERG_TOKEN`(域名第一段 + `_TOKEN`)写当前项目根 `.env`
(已在 `.gitignore` 中), 不进命令行参数、不进日志, 用完在网页上 Delete 吊销; 环境变量只作
临时覆盖的兜底(会被子进程与崩溃报告带出, 不宜常驻)。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable, Sequence


# Codeberg(Gitea) 站点与 API 根。其它托管方由各自的 provider 模块处理。
SITE = "https://codeberg.org"
API_BASE = f"{SITE}/api/v1"
DEFAULT_REPO = "quant1x/foundations"
TIMEOUT = 30

# 标签名归 labels.py 管(本体 + 各平台映射), 这里只关心"平台标签长什么样"。
# 名字带 `scope/` 前缀: 互斥只在同一 scope 内生效(Forgejo 的作用域标签), 且 scope 由最后一个
# `/` 决定 —— 不带 `/` 的标签即使标 exclusive 也不成作用域。故只有结案类设互斥, 类别与领域放宽。
HOST = "codeberg"


# 数据模型与配置读取由 .._base 统一提供; 这里只留 Codeberg(Gitea) 的路径、鉴权与字段映射
from . import labels as vocab
from ._base import (CodebergError, GitHostError, Issue, Label, Milestone,  # noqa: F401
                     origin_repo, request as _base_request, require_token, setting,
                     split_repo, token_env)

# ---------------------------------------------------------------- 配置与请求

API_BASE_HEADER = "Authorization: token <TOKEN>"
_setting = setting
TOKEN_ENV = token_env(SITE)
REPO_ENV = "CODEBERG_REPO"


def _token(token: str | None = None) -> str:
    """取访问令牌: 参数优先, 其次按域名推出的 `CODEBERG_TOKEN`。

    :param token: 显式给出的令牌
    :return: 令牌文本
    :raises GitHostError: 未给参数且配置项为空
    """
    return token or require_token(TOKEN_ENV)


def _repo(repo: str | None = None) -> str:
    """仓库标识 `owner/name`: 参数 → `CODEBERG_REPO` → 当前仓库 origin → 内置默认值。

    :param repo: 显式给出的仓库标识
    :return: 规范化的 `owner/name`
    :raises GitHostError: 标识不是 `owner/name` 形态
    """
    owner, name = split_repo(repo, REPO_ENV, default=origin_repo() or DEFAULT_REPO)
    return f"{owner}/{name}"


def repo_name(repo: str | None = None) -> str:
    """当前仓库标识 `owner/name`, 供显示与仓库级标签映射使用。

    :param repo: 显式给出的仓库标识
    :return: 规范化的 `owner/name`
    """
    return _repo(repo)


def _request(method: str, path: str, *, token: str | None = None,
             params: dict | None = None, payload: dict | None = None,
             meta: dict | None = None):
    """Gitea 用 `Authorization: token` 请求头鉴权。

    :param method: HTTP 方法
    :param path: 相对 `API_BASE` 的路径
    :param token: 访问令牌
    :param params: 查询参数
    :param payload: JSON 请求体
    :param meta: 传字典时把响应头写进去
    :return: 响应 JSON; 响应体为空时返回 `None`
    :raises GitHostError: 状态码 >= 400
    """
    return _base_request(method, f"{API_BASE}{path}", token=token or "",
                         auth="header", params=params, json_body=payload, meta=meta)


def _date_of(value: str) -> str:
    """把 `YYYY-MM-DD` 补成接口要的 RFC3339; 已带时刻的原样返回。

    :param value: 日期或时刻文本
    :return: RFC3339 文本; 入参为空时为空串
    """
    text = (value or "").strip()
    if not text:
        return ""
    return text if "T" in text else f"{text}T00:00:00Z"


def _issue_of(record: dict) -> Issue:
    """把接口返回的工单对象转成 `Issue`

    :param record: 接口返回的工单原始字典
    :return: 工单对象
    """
    milestone = record.get("milestone") or {}
    return Issue(
        number=record.get("number") or 0,
        issue_id=record.get("id"),
        title=record.get("title") or "",
        state=record.get("state") or "",
        url=record.get("html_url") or "",
        body=record.get("body") or "",
        labels=tuple(label.get("name") or "" for label in record.get("labels") or ()),
        assignees=tuple(user.get("login") or "" for user in record.get("assignees") or ()),
        milestone=milestone.get("title") or "",
        due_date=record.get("due_date") or "",
        created_at=record.get("created_at") or "",
        closed_at=record.get("closed_at") or "",
    )


# ---------------------------------------------------------------- 标签与里程碑


def list_labels(repo: str | None = None, token: str | None = None) -> list[Label]:
    """仓库的全部标签。

    :param repo: 仓库标识; 缺省按 `_repo()` 推导
    :param token: 访问令牌; 缺省读配置项
    :return: 标签列表
    :raises GitHostError: 接口失败
    """
    records = _request("GET", f"/repos/{_repo(repo)}/labels",
                       token=token or _setting(TOKEN_ENV)) or []
    return [Label(id=r.get("id") or 0, name=r.get("name") or "", color=r.get("color") or "",
                  description=r.get("description") or "", exclusive=bool(r.get("exclusive")))
            for r in records]


def label_ids(names: Iterable[str], repo: str | None = None,
              token: str | None = None) -> list[int]:
    """把标签名换成 ID; 有任何一个名字不存在就整单失败, 并列出仓库现有标签。

    :param names: 标签名
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 对应 ID 列表; 入参为空时为空列表
    :raises CodebergError: 有名字在仓库里不存在
    """
    wanted = [name for name in names if name]
    if not wanted:
        return []
    by_name = {label.name: label.id for label in list_labels(repo, token)}
    missing = [name for name in wanted if name not in by_name]
    if missing:
        available = ", ".join(sorted(by_name)) or "(仓库还没有标签)"
        raise CodebergError(f"标签不存在: {', '.join(missing)}; 现有标签: {available}; "
                            f"可先用 `label create` 建标签")
    return [by_name[name] for name in wanted]


def create_label(name: str, color: str = "#ededed", description: str = "",
                 repo: str | None = None, token: str | None = None,
                 exclusive: bool = False) -> Label:
    """建一个仓库标签。颜色是六位十六进制, 带不带 `#` 都行。

    `exclusive=True` 只对**作用域标签**有意义: 同一 scope(名字最后一个 `/` 之前)内至多一个,
    因此名字必须含 `/`; 用它来保证"结案状态只能选一个"。

    :param name: 标签名
    :param color: 六位十六进制颜色, 可带 `#`
    :param description: 标签说明
    :param repo: 仓库标识
    :param token: 访问令牌
    :param exclusive: 是否设为作用域互斥标签
    :return: 新建的标签
    :raises CodebergError: 名字为空、互斥标签缺 scope 前缀, 或接口失败
    """
    if not name.strip():
        raise CodebergError("标签名不能为空")
    if exclusive and "/" not in name.strip("/"):
        raise CodebergError(f"互斥标签必须带 scope 前缀, 如 status/{name.strip()}")
    record = _request("POST", f"/repos/{_repo(repo)}/labels", token=_token(token),
                      payload={"name": name.strip(), "color": color.lstrip("#"),
                               "description": description, "exclusive": exclusive}) or {}
    return Label(id=record.get("id") or 0, name=record.get("name") or "",
                 color=record.get("color") or "", description=record.get("description") or "")


def update_label(label_id: int, *, name: str | None = None, color: str | None = None,
                 description: str | None = None, exclusive: bool | None = None,
                 repo: str | None = None, token: str | None = None) -> Label:
    """改标签: 只传要改的字段。改名字不影响已经打了这枚标签的工单(按 ID 关联)。

    :param label_id: 标签 ID
    :param name: 新名字
    :param color: 新颜色
    :param description: 新说明
    :param exclusive: 是否互斥
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 更新后的标签
    :raises CodebergError: 没有要改的字段, 或接口失败
    """
    payload: dict = {}
    if name is not None:
        payload["name"] = name
    if color is not None:
        payload["color"] = color.lstrip("#")
    if description is not None:
        payload["description"] = description
    if exclusive is not None:
        payload["exclusive"] = exclusive
    if not payload:
        raise CodebergError("没有要修改的字段")
    record = _request("PATCH", f"/repos/{_repo(repo)}/labels/{label_id}", token=_token(token),
                      payload=payload) or {}
    return Label(id=record.get("id") or 0, name=record.get("name") or "",
                 color=record.get("color") or "", description=record.get("description") or "")


def list_milestones(state: str = "open", repo: str | None = None,
                    token: str | None = None, limit: int = 50,
                    page: int = 1) -> list[Milestone]:
    """仓库的里程碑。

    :param state: 状态筛选(open / closed / all)
    :param repo: 仓库标识
    :param token: 访问令牌
    :param limit: 每页条数, 上限 50
    :param page: 页码, 从 1 起
    :return: 里程碑列表
    :raises GitHostError: 接口失败
    """
    records = _request("GET", f"/repos/{_repo(repo)}/milestones",
                       token=token or _setting(TOKEN_ENV),
                       params={"state": state, "limit": max(1, min(limit, 50)),
                               "page": max(1, page)}) or []
    return [Milestone(id=r.get("id") or 0, title=r.get("title") or "", state=r.get("state") or "",
                      due_on=r.get("due_on") or "", open_issues=r.get("open_issues") or 0,
                      closed_issues=r.get("closed_issues") or 0,
                      description=r.get("description") or "") for r in records]


def create_milestone(title: str, due_on: str = "", description: str = "",
                     repo: str | None = None, token: str | None = None) -> Milestone:
    """建一个里程碑。`due_on` 传 `YYYY-MM-DD`。

    :param title: 里程碑标题
    :param due_on: 截止日
    :param description: 说明
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 新建的里程碑
    :raises CodebergError: 标题为空, 或接口失败
    """
    if not title.strip():
        raise CodebergError("里程碑标题不能为空")
    payload: dict = {"title": title.strip(), "description": description}
    if due_on:
        payload["due_on"] = _date_of(due_on)
    record = _request("POST", f"/repos/{_repo(repo)}/milestones", token=_token(token),
                      payload=payload) or {}
    return Milestone(id=record.get("id") or 0, title=record.get("title") or "",
                     state=record.get("state") or "", due_on=record.get("due_on") or "")


def _milestone_id(milestone: str | int, repo: str | None, token: str | None) -> int | None:
    """里程碑传 ID 就原样用, 传标题就查一次换 ID。

    :param milestone: 里程碑 ID 或标题; 空值表示不设里程碑
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 里程碑 ID; 不设时为 `None`
    :raises CodebergError: 标题在仓库里不存在
    """
    if milestone in ("", None):
        return None
    if isinstance(milestone, int):
        return milestone
    if str(milestone).isdigit():
        return int(milestone)
    for item in list_milestones("all", repo, token):
        if item.title == milestone:
            return item.id
    raise CodebergError(f"里程碑不存在: {milestone}; 可先用 `milestone create` 建里程碑")


# ---------------------------------------------------------------- 工单


def create_issue(title: str, body: str = "", labels: Sequence[str] = (),
                 assignees: Sequence[str] = (), due_date: str = "", milestone: str | int = "",
                 repo: str | None = None, token: str | None = None,
                 closed: bool = False, state: str = "",
                 require_type: bool = True) -> Issue:
    """建一张工单。`labels` 传本体名(见 labels.py), 平台名也认; 截止传 `YYYY-MM-DD`。

    :param title: 标题
    :param body: 正文(Markdown)
    :param labels: 标签名
    :param assignees: 指派的用户名
    :param due_date: 截止日
    :param milestone: 里程碑 ID 或标题
    :param repo: 仓库标识
    :param token: 访问令牌
    :param closed: 是否直接建成已关闭
    :param state: 显式给出的原生状态; 空串表示由标签推出
    :param require_type: 是否要求类别标签
    :return: 新建的工单
    :raises CodebergError: 标题为空、标签或状态不自洽、标签不存在, 或接口失败
    """
    if not title.strip():
        raise CodebergError("标题不能为空")
    slug = _repo(repo)
    native = vocab.check(HOST, labels, state or ("closed" if closed else ""),
                         require_type=require_type, repo=slug)
    wire_labels, _ = vocab.wire(HOST, labels, repo=slug)
    payload: dict = {"title": title.strip(), "body": body}
    ids = label_ids(wire_labels, slug, token)
    if ids:
        payload["labels"] = ids
    if assignees:
        payload["assignees"] = list(assignees)
    if due_date:
        payload["due_date"] = _date_of(due_date)
    mid = _milestone_id(milestone, slug, token)
    if mid is not None:
        payload["milestone"] = mid
    if native == "closed":
        payload["closed"] = True
    return _issue_of(_request("POST", f"/repos/{slug}/issues", token=_token(token),
                              payload=payload) or {})


def set_labels(index: int | str, names: Sequence[str], repo: str | None = None,
               token: str | None = None) -> tuple[str, ...]:
    """整组替换工单标签。

    `PATCH /issues/{index}` 的入参里**没有** labels 字段(EditIssueOption 只有
    assignee/assignees/body/due_date/milestone/ref/state/title), 标签要单独打这个接口。

    :param index: 工单号
    :param names: 新的标签名(整组替换)
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 替换后工单上的标签名
    :raises CodebergError: 标签不存在, 或接口失败
    """
    slug = _repo(repo)
    wire_labels, _ = vocab.wire(HOST, names, repo=slug)
    ids = label_ids(wire_labels, slug, token)
    records = _request("PUT", f"/repos/{slug}/issues/{index}/labels", token=_token(token),
                       payload={"labels": ids}) or []
    return tuple(record.get("name") or "" for record in records)


def get_issue(index: int | str, repo: str | None = None, token: str | None = None) -> Issue:
    """取单张工单。

    :param index: 工单号
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 工单对象
    :raises GitHostError: 接口失败
    """
    return _issue_of(_request("GET", f"/repos/{_repo(repo)}/issues/{index}",
                              token=token or _setting(TOKEN_ENV)) or {})


def list_issues(state: str = "open", limit: int = 30, query: str = "",
                repo: str | None = None, token: str | None = None,
                page: int = 1) -> list[Issue]:
    """列工单。公开仓库可匿名读。

    :param state: 状态筛选(open / closed / all)
    :param limit: 每页条数, 上限 50
    :param query: 关键词
    :param repo: 仓库标识
    :param token: 访问令牌
    :param page: 页码, 从 1 起
    :return: 工单列表(已排除 PR)
    """
    params: dict = {"state": state, "limit": max(1, min(limit, 50)),
                    "page": max(1, page)}
    if query:
        params["q"] = query
    records = _request("GET", f"/repos/{_repo(repo)}/issues",
                       token=token or _setting(TOKEN_ENV), params=params) or []
    return [_issue_of(record) for record in records if not record.get("pull_request")]


def list_comments(index: int | str, limit: int = 50, page: int = 1,
                  repo: str | None = None, token: str | None = None,
                  since: str = "") -> list[dict]:
    """列出工单评论的一页原始 API 记录。

    本实例忽略 `limit` 与 `page`（一次最多给 50 条），超过一页时要靠 `since` 时间游标续取。

    :param index: 工单号
    :param limit: 每页条数, 上限 50
    :param page: 页码, 从 1 起
    :param repo: 仓库标识
    :param token: 访问令牌
    :param since: 只取该时刻及之后发布的评论; 空串表示不限制
    :return: 评论原始字典列表
    """
    params: dict = {"limit": max(1, min(limit, 50)), "page": max(1, page)}
    if since:
        params["since"] = since
    records = _request(
        "GET", f"/repos/{_repo(repo)}/issues/{index}/comments",
        token=token or _setting(TOKEN_ENV), params=params,
    ) or []
    return records


def comment_total(index: int | str, repo: str | None = None,
                  token: str | None = None) -> int | None:
    """工单评论总数: 取响应头 `X-Total-Count`

    :param index: 工单号
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 评论总数; 响应头缺失或不是整数时返回 `None`
    """
    meta: dict = {}
    _request("GET", f"/repos/{_repo(repo)}/issues/{index}/comments",
             token=token or _setting(TOKEN_ENV), params={"limit": 1, "page": 1}, meta=meta)
    raw = str(meta.get("X-Total-Count") or meta.get("x-total-count") or "").strip()
    return int(raw) if raw.isdigit() else None


def update_issue(index: int | str, *, title: str | None = None, body: str | None = None,
                 labels: Sequence[str] | None = None, assignees: Sequence[str] | None = None,
                 due_date: str | None = None, milestone: str | int | None = None,
                 state: str | None = None, repo: str | None = None,
                 token: str | None = None) -> Issue:
    """改工单: 只传要改的字段, 没传的保持原样。

    `due_date=""` 表示清除截止日; `state` 只能取 `open` / `closed`, 缺省由状态标签推出。

    :param index: 工单号
    :param title: 新标题
    :param body: 新正文
    :param labels: 新标签(整组替换)
    :param assignees: 新指派(整组替换)
    :param due_date: 新截止日; 空串表示清除
    :param milestone: 新里程碑
    :param state: 新原生状态
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 更新后的工单
    :raises CodebergError: 没有要改的字段、状态非法或标签与状态不自洽
    """
    # 只有改标签或状态时才取当前值做自洽校验: 没传的字段要保持原样, 但标签与状态必须一起判,
    # 否则会漏掉"把结案标签摘掉却没重开"这类不自洽。只改标题/正文/截止等字段时不判 ——
    # 早年关掉、没有结案标签的单本来就过不了"关闭必须说明状态", 不该因此改不了别的字段。
    current: Issue | None = None
    if labels is not None or state is not None:
        current = get_issue(index, repo, token)
        known_labels = list(labels) if labels is not None else list(current.labels)
        if state is not None:
            known_state = state
        elif labels is not None and vocab.status_of(HOST, known_labels, repo=_repo(repo)):
            # 传了状态标签就让它自己说明关单与否: 拿当前 open 去顶, status/done 永远撞"不是关闭态"
            known_state = ""
        else:
            known_state = current.state
        native = vocab.check(HOST, known_labels, known_state, require_type=False, repo=_repo(repo))
        # 只给状态标签时(如 --label status/done)把推出的原生状态真正写进报文, 否则标签挂上了、单子没关
        if state is None and native != current.state:
            state = native

    payload: dict = {}
    if title:
        payload["title"] = title
    if body is not None:
        payload["body"] = body
    if assignees is not None:
        payload["assignees"] = list(assignees)
    if due_date is not None:
        payload["due_date"] = _date_of(due_date)
        if not due_date:
            payload["unset_due_date"] = True
    if milestone is not None:
        mid = _milestone_id(milestone, repo, token)
        if mid is not None:
            payload["milestone"] = mid
        elif str(milestone) == "":
            # Gitea 用 0 表示摘掉里程碑; `_milestone_id("")` 返回 None 只能表达"不改"
            payload["milestone"] = 0
    if state is not None:
        if state not in ("open", "closed"):
            raise CodebergError(f"state 只能是 open / closed, 收到 {state!r}")
        payload["state"] = state
    if not payload and labels is None:
        raise CodebergError("没有要修改的字段")
    slug = _repo(repo)
    issue = _issue_of(_request("PATCH", f"/repos/{slug}/issues/{index}", token=_token(token),
                               payload=payload) or {}) if payload else get_issue(index, slug, token)
    if labels is not None:
        issue = replace(issue, labels=set_labels(index, labels, slug, token))
    return issue


def add_comment(index: int | str, body: str, repo: str | None = None,
                token: str | None = None) -> str:
    """给某张工单追加评论, 返回评论的网页地址。

    :param index: 工单号
    :param body: 评论正文
    :param repo: 仓库标识
    :param token: 访问令牌
    :return: 评论地址; 接口未返回时为空串
    :raises CodebergError: 评论内容为空, 或接口失败
    """
    if not body.strip():
        raise CodebergError("评论内容不能为空")
    slug = _repo(repo)
    record = _request("POST", f"/repos/{slug}/issues/{index}/comments", token=_token(token),
                      payload={"body": body}) or {}
    return record.get("html_url") or ""
