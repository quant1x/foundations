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
等同账号权限, 没有 scope 细分: 只放环境变量 `CODEBERG_TOKEN` 或仓库根 `.env`(已在 `.gitignore`
中), 不进命令行参数、不进日志, 用完在网页上 Delete 吊销。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Sequence

import requests

# 托管方 -> API 根。目前只实现 Codeberg(Gitea); GitHub / Gitee 的字段差异见 #13 的评估,
# 未实现前 `--host` 直接报错, 不静默落到 codeberg 上跑错仓库。
HOSTS = {
    "codeberg": "https://codeberg.org/api/v1",
}
DEFAULT_HOST = "codeberg"
DEFAULT_REPO = "quant1x/foundations"
TIMEOUT = 30

# 标签分两个维度: 类别(每单一个)与结案(仅关闭时给一个), 领域可多选。
# 平台只有 open/closed 两个状态, 答不了"为什么不做"; 结案标签补上这一格。
# 名字带 `scope/` 前缀: 互斥只在同一 scope 内生效(Forgejo 的作用域标签), 且 scope 由最后一个
# `/` 决定 —— 不带 `/` 的标签即使标 exclusive 也不成作用域。故只有结案类设互斥, 类别与领域放宽。
KIND_LABELS = ("kind/特性", "kind/缺陷", "kind/任务", "kind/文档")
RESOLUTION_LABELS = ("status/已完成", "status/已拒绝", "status/已搁置")
DOMAIN_LABELS = ("area/数据", "area/会计", "area/工具")


def _check_labels(labels: Iterable[str], closed: bool) -> None:
    """校验标签与状态是否自洽 —— 关掉的单必须说清为什么关。

    - 结案标签至多一个;
    - 关闭的单必须带一个结案标签(`已完成` / `已拒绝` / `已搁置`);
    - 未关闭的单不应带结案标签(重开时要把结案标签摘掉)。
    """
    names = list(labels)
    kinds = [name for name in names if name in KIND_LABELS]
    resolutions = [name for name in names if name in RESOLUTION_LABELS]
    if len(resolutions) > 1:
        raise CodebergError(f"结案标签只能有一个, 收到: {', '.join(resolutions)}")
    if closed and not resolutions:
        raise CodebergError("关闭工单必须带结案标签: " + " / ".join(RESOLUTION_LABELS))
    if not closed and resolutions:
        raise CodebergError(f"未关闭的工单不应带结案标签({resolutions[0]}); "
                            f"重开时请摘掉")
    if not kinds:
        raise CodebergError("缺少类别标签: " + " / ".join(KIND_LABELS))


class CodebergError(RuntimeError):
    """接口调用失败: 带状态码与响应片段, 让调用方知道是鉴权、参数还是路径问题。"""

    def __init__(self, message: str, status: int | None = None, detail: str = ""):
        self.status = status
        self.detail = detail
        super().__init__(message if not detail else f"{message}: {detail}")


@dataclass(frozen=True)
class Issue:
    """一张工单的可读摘要: 内容之外, 把属性与时间一并带出来。"""

    number: int
    title: str
    state: str
    url: str
    body: str = ""
    labels: tuple[str, ...] = ()
    assignees: tuple[str, ...] = ()
    milestone: str = ""
    due_date: str = ""
    created_at: str = ""
    closed_at: str = ""


@dataclass(frozen=True)
class Label:
    """仓库标签: 建单时按名字引用, 这里给出 ID 与配色。"""

    id: int
    name: str
    color: str = ""
    description: str = ""
    exclusive: bool = False


@dataclass(frozen=True)
class Milestone:
    """里程碑: 一批工单的共同截止点。"""

    id: int
    title: str
    state: str = ""
    due_on: str = ""
    open_issues: int = 0
    closed_issues: int = 0
    description: str = ""


# ---------------------------------------------------------------- 配置与请求


def _project_root() -> Path:
    """仓库根: 从本文件往上找第一个带 pyproject.toml 或 .git 的目录。

    不写死层级 —— 模块从 tools/ 迁到 panshi/tools/ 之后 parents[N] 就指错了, 令牌会静默读不到。
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists() or (parent / ".git").exists():
            return parent
    return Path(__file__).resolve().parents[-1]


@lru_cache(maxsize=1)
def _dotenv() -> dict[str, str]:
    """仓库根 `.env` 的键值对(该文件已在 `.gitignore` 中)。

    只做最简解析: `KEY=VALUE`、`#` 注释、成对引号; 不处理 `export` 前缀与变量展开 ——
    这里要的是"本机放一枚令牌", 不是通用 dotenv 实现。
    """
    path = _project_root() / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    values = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        values[key.strip()] = raw.strip().strip('"').strip("'")
    return values


def _setting(name: str) -> str:
    """取配置项: 环境变量优先, 其次仓库根 `.env`。"""
    return os.environ.get(name, "") or _dotenv().get(name, "")


def _host(host: str | None = None) -> str:
    """取托管方: 参数 → `LABS_GIT_HOST` → 缺省 codeberg; 不认识的直接报错。"""
    name = (host or _setting("LABS_GIT_HOST") or DEFAULT_HOST).strip().lower()
    if name not in HOSTS:
        raise CodebergError(f"暂不支持 host={name!r}; 目前支持: {', '.join(sorted(HOSTS))}")
    return name


def _api_base(host: str | None = None) -> str:
    """当前托管方的 API 根。"""
    return HOSTS[_host(host)]


def _token(token: str | None = None) -> str:
    """取访问令牌: 参数优先, 其次 `CODEBERG_TOKEN`。缺失即报错, 不静默降级成匿名。"""
    value = token or _setting("CODEBERG_TOKEN")
    if not value:
        raise CodebergError(
            "缺少访问令牌: 设环境变量 CODEBERG_TOKEN(Codeberg → 设置 → 应用 → 生成新令牌)")
    return value


def _repo(repo: str | None = None) -> str:
    """取仓库标识 `owner/name`: 参数 → `CODEBERG_REPO` → 本仓库默认值。"""
    value = repo or _setting("CODEBERG_REPO") or DEFAULT_REPO
    if value.count("/") != 1 or not all(value.split("/")):
        raise CodebergError(f"仓库标识不合法: {value!r}, 应形如 owner/name")
    return value


def _request(method: str, path: str, *, token: str | None = None,
             params: dict | None = None, payload: dict | None = None) -> Any:
    """发一次请求; 4xx/5xx 一律抛 `CodebergError`, 不返回半成品。"""
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"token {token}"
    response = requests.request(method, f"{_api_base()}{path}", headers=headers,
                                params=params, json=payload, timeout=TIMEOUT)
    if response.status_code >= 400:
        raise CodebergError(f"{method} {path} 失败(HTTP {response.status_code})",
                            status=response.status_code, detail=response.text.strip()[:300])
    if not response.content:
        return None
    return response.json()


def _date_of(value: str) -> str:
    """把 `YYYY-MM-DD` 补成接口要的 RFC3339; 已带时刻的原样返回。"""
    text = (value or "").strip()
    if not text:
        return ""
    return text if "T" in text else f"{text}T00:00:00Z"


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
        due_date=record.get("due_date") or "",
        created_at=record.get("created_at") or "",
        closed_at=record.get("closed_at") or "",
    )


# ---------------------------------------------------------------- 标签与里程碑


def list_labels(repo: str | None = None, token: str | None = None) -> list[Label]:
    """仓库的全部标签。"""
    records = _request("GET", f"/repos/{_repo(repo)}/labels",
                       token=token or _setting("CODEBERG_TOKEN")) or []
    return [Label(id=r.get("id") or 0, name=r.get("name") or "", color=r.get("color") or "",
                  description=r.get("description") or "", exclusive=bool(r.get("exclusive")))
            for r in records]


def label_ids(names: Iterable[str], repo: str | None = None,
              token: str | None = None) -> list[int]:
    """把标签名换成 ID; 有任何一个名字不存在就整单失败, 并列出仓库现有标签。"""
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
    """改标签: 只传要改的字段。改名字不影响已经打了这枚标签的工单(按 ID 关联)。"""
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
                    token: str | None = None) -> list[Milestone]:
    """仓库的里程碑。"""
    records = _request("GET", f"/repos/{_repo(repo)}/milestones",
                       token=token or _setting("CODEBERG_TOKEN"), params={"state": state}) or []
    return [Milestone(id=r.get("id") or 0, title=r.get("title") or "", state=r.get("state") or "",
                      due_on=r.get("due_on") or "", open_issues=r.get("open_issues") or 0,
                      closed_issues=r.get("closed_issues") or 0,
                      description=r.get("description") or "") for r in records]


def create_milestone(title: str, due_on: str = "", description: str = "",
                     repo: str | None = None, token: str | None = None) -> Milestone:
    """建一个里程碑。`due_on` 传 `YYYY-MM-DD`。"""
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
    """里程碑传 ID 就原样用, 传标题就查一次换 ID。"""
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
                 closed: bool = False) -> Issue:
    """建一张工单。标签传名字、指派传用户名、截止传 `YYYY-MM-DD`。"""
    if not title.strip():
        raise CodebergError("标题不能为空")
    _check_labels(labels, closed)
    slug = _repo(repo)
    payload: dict = {"title": title.strip(), "body": body}
    ids = label_ids(labels, slug, token)
    if ids:
        payload["labels"] = ids
    if assignees:
        payload["assignees"] = list(assignees)
    if due_date:
        payload["due_date"] = _date_of(due_date)
    mid = _milestone_id(milestone, slug, token)
    if mid is not None:
        payload["milestone"] = mid
    if closed:
        payload["closed"] = True
    return _issue_of(_request("POST", f"/repos/{slug}/issues", token=_token(token),
                              payload=payload) or {})


def set_labels(index: int, names: Sequence[str], repo: str | None = None,
               token: str | None = None) -> tuple[str, ...]:
    """整组替换工单标签。

    `PATCH /issues/{index}` 的入参里**没有** labels 字段(EditIssueOption 只有
    assignee/assignees/body/due_date/milestone/ref/state/title), 标签要单独打这个接口。
    """
    slug = _repo(repo)
    ids = label_ids(names, slug, token)
    records = _request("PUT", f"/repos/{slug}/issues/{index}/labels", token=_token(token),
                       payload={"labels": ids}) or []
    return tuple(record.get("name") or "" for record in records)


def get_issue(index: int, repo: str | None = None, token: str | None = None) -> Issue:
    """取单张工单。"""
    return _issue_of(_request("GET", f"/repos/{_repo(repo)}/issues/{index}",
                              token=token or _setting("CODEBERG_TOKEN")) or {})


def list_issues(state: str = "open", limit: int = 30, query: str = "",
                repo: str | None = None, token: str | None = None) -> list[Issue]:
    """列工单。公开仓库可匿名读。"""
    params: dict = {"state": state, "limit": max(1, min(limit, 50))}
    if query:
        params["q"] = query
    records = _request("GET", f"/repos/{_repo(repo)}/issues",
                       token=token or _setting("CODEBERG_TOKEN"), params=params) or []
    return [_issue_of(record) for record in records]


def update_issue(index: int, *, title: str | None = None, body: str | None = None,
                 labels: Sequence[str] | None = None, assignees: Sequence[str] | None = None,
                 due_date: str | None = None, milestone: str | int | None = None,
                 state: str | None = None, repo: str | None = None,
                 token: str | None = None) -> Issue:
    """改工单: 只传要改的字段, 没传的保持原样。

    `due_date=""` 表示清除截止日; `state` 只能取 `open` / `closed`。
    """
    # 缺哪个就去取当前值补上: 没传的字段要保持原样, 但标签与状态必须一起判, 否则会漏掉
    # "把结案标签摘掉却没重开"这类不自洽
    if labels is None or state is None:
        current = get_issue(index, repo, token)
        known_labels = list(labels) if labels is not None else list(current.labels)
        known_state = state if state is not None else current.state
    else:
        known_labels = list(labels)
        known_state = state
    _check_labels(known_labels, known_state == "closed")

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


def add_comment(index: int, body: str, repo: str | None = None,
                token: str | None = None) -> str:
    """给某张工单追加评论, 返回评论的网页地址。"""
    if not body.strip():
        raise CodebergError("评论内容不能为空")
    slug = _repo(repo)
    record = _request("POST", f"/repos/{slug}/issues/{index}/comments", token=_token(token),
                      payload={"body": body}) or {}
    return record.get("html_url") or ""
