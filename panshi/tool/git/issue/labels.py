# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单标签的**本体**与托管方映射。

本体用英文槽位给一张单定性, 与平台无关; 落到具体平台时换成该平台**已有**的标签名 ——
平台侧标签是治理动作, 由人在网页上建好, 这里只对号, 不新建也不改名。

| 维度 | 前缀 | 张数 | 取值 |
| --- | --- | --- | --- |
| 类别 | `type/` | 一个 | `feature` `bug` `task` `docs` |
| 状态 | `status/` | 一个 | `todo` `in_progress` `done` `reserved` `deferred` `obsolete` |
| 领域 | `area/` | 可多个 | `data` `accounting` `tooling` |

三处约定:

- **映射表值是平台标签名, `None` 表示该平台没有这一格**。缺格不自动新建(与 README §八 一致),
  由调用方提示"已忽略", 不静默丢弃;
- **表里没有的名字原样透传**, 留给平台私有标签 —— Gitee 的月份 `2026-09`、模块 `U9适配`
  这类不在本体里, 但读回 300 多张既有单不能丢;
- **平台名可当入参**(如 `kind/特性`), 自动归一到本体名, 免得既有脚本与肌肉记忆断裂。
"""

from __future__ import annotations

from typing import Iterable

from ._base import GitHostError

# ---------------------------------------------------------------- 本体

TYPE_LABELS = ("type/feature", "type/bug", "type/task", "type/docs")
STATUS_LABELS = ("status/todo", "status/in_progress", "status/done",
                 "status/reserved", "status/deferred", "status/obsolete")
AREA_LABELS = ("area/data", "area/accounting", "area/tooling")
ALL_LABELS = TYPE_LABELS + STATUS_LABELS + AREA_LABELS

# 哪些状态在**该平台**上意味着关单。Codeberg 没有第三态, 搁置只能关单; Gitee / GitHub 可保持打开。
CLOSING_STATUS: dict[str, tuple[str, ...]] = {
    "codeberg": ("status/done", "status/deferred", "status/obsolete"),
    "gitee": ("status/done", "status/obsolete"),
    "github": ("status/done", "status/obsolete"),
}

# ---------------------------------------------------------------- 映射

# 本体名 -> 平台标签名。左侧是契约, 右侧是各平台**现状**, 改动一侧不影响另一侧
HOST_LABELS: dict[str, dict[str, str | None]] = {
    "codeberg": {
        "type/feature": "kind/特性",
        "type/bug": "kind/缺陷",
        "type/task": "kind/任务",
        "type/docs": "kind/文档",
        "status/todo": None,          # 开着的单没有结案标签, open 本身即待办
        "status/in_progress": None,   # 同上
        "status/done": "status/已完成",
        "status/reserved": None,      # 已搁置 是结案原因(仅关闭时加), 预留是开着的单, 对不上
        "status/deferred": "status/已搁置",
        "status/obsolete": "status/已拒绝",
        "area/data": "area/数据",
        "area/accounting": "area/会计",
        "area/tooling": "area/工具",
    },
    "gitee": {
        "type/feature": "feature",
        "type/bug": "bug",
        "type/task": None,            # Gitee 现有标签里没有任务/文档的对应
        "type/docs": None,
        "status/todo": "待办",
        "status/in_progress": "进行中",
        "status/done": "已完成",
        "status/reserved": "预留",
        "status/deferred": "搁置",
        "status/obsolete": None,      # Gitee 无此标签, 靠原生状态 rejected 表达
        "area/data": None,            # Gitee 的领域是项目模块(REA/CGS/U9适配), 本体不收录
        "area/accounting": None,
        "area/tooling": None,
    },
    "github": {name: name for name in ALL_LABELS},
}

# 本体状态 -> 原生状态。同一个本体态在不同平台落到不同原生态:
# 搁置在 Gitee / GitHub 保持 open, 在 Codeberg 只能关闭(平台没有第三态)
STATUS_STATE: dict[str, dict[str, str]] = {
    "codeberg": {
        "status/done": "closed",
        "status/deferred": "closed",
        "status/obsolete": "closed",
    },
    "gitee": {
        "status/todo": "open",
        "status/in_progress": "progressing",
        "status/done": "closed",
        "status/reserved": "open",
        "status/deferred": "progressing",
        "status/obsolete": "rejected",
    },
    "github": {
        "status/todo": "open",
        "status/in_progress": "open",
        "status/done": "closed",
        "status/reserved": "open",
        "status/deferred": "open",
        "status/obsolete": "closed",
    },
}

# 原生状态 -> 本体状态(兜底): 标签优先, 没有状态标签时才看原生状态
STATE_LABEL: dict[str, dict[str, str]] = {
    "codeberg": {"open": "status/todo", "closed": "status/done"},
    "gitee": {"open": "status/todo", "progressing": "status/in_progress",
              "closed": "status/done", "rejected": "status/obsolete"},
    "github": {"open": "status/todo", "closed": "status/done"},
}

# 各平台"已关闭"的原生状态名
CLOSED_STATE = {"codeberg": ("closed",), "gitee": ("closed", "rejected"),
                "github": ("closed",)}

# 平台默认表之上的一层"仓库例外": 新建仓库直接用本体英文名(Codeberg 为主之后的常态),
# 老仓库(quant1x/foundations)继续走上面的中文表, 等它哪天改名, 删掉这层即可
ENGLISH: dict[str, str | None] = {name: name for name in ALL_LABELS}
REPO_LABELS: dict[tuple[str, str], dict[str, str | None]] = {
    ("codeberg", "NextAccounting/su-zhen-erp"): ENGLISH,
}

_REVERSE: dict[tuple[str, str], dict[str, str]] = {}


def host_labels(host: str, repo: str = "") -> dict[str, str | None]:
    """取某托管方(可到仓库级)的映射表; 不认识的托管方直接报错, 不静默给空表。

    :param host: 托管方名
    :param repo: 仓库标识; 命中有例外的仓库时用仓库级映射
    :return: 本体名到平台标签名的映射(值 `None` 表示该平台无对应)
    :raises GitHostError: 托管方未知
    """
    if host not in HOST_LABELS:
        raise GitHostError(f"未知托管方: {host!r}; 现有映射: {', '.join(HOST_LABELS)}")
    return REPO_LABELS.get((host, repo), HOST_LABELS[host])


def _reverse(host: str, repo: str = "") -> dict[str, str]:
    """平台标签名 -> 本体名 的反向表(按托管方与仓库缓存)

    :param host: 托管方名
    :param repo: 仓库标识
    :return: 平台名到本体名的映射
    """
    key = (host, repo)
    if key not in _REVERSE:
        _REVERSE[key] = {wire: canon for canon, wire in host_labels(host, repo).items() if wire}
    return _REVERSE[key]


# ---------------------------------------------------------------- 正反翻译


def _canonical_one(host: str, name: str, repo: str = "") -> str:
    """单个名字归一到本体: 本体名原样返回, 平台名换成本体名, 平台私有标签返回空串。

    :param host: 托管方名
    :param name: 标签名
    :param repo: 仓库标识
    :return: 本体名; 认不出时为空串
    """
    if name in host_labels(host, repo):
        return name
    return _reverse(host, repo).get(name, "")


def wire(host: str, labels: Iterable[str], repo: str = "") -> tuple[list[str], list[str]]:
    """本体名 -> 平台标签名。

    返回 `(平台名, 被丢弃的本体名)`; 第二组是"该平台没有这一格"的, 调用方负责提示。
    平台私有的名字(月份、模块)原样透传, 否则读回既有单会丢信息。

    :param host: 托管方名
    :param labels: 本体名
    :param repo: 仓库标识
    :return: `(平台标签名列表, 被丢弃的本体名列表)`
    """
    table = host_labels(host, repo)
    names: list[str] = []
    dropped: list[str] = []
    for name in labels:
        key = _canonical_one(host, name, repo)
        target = table[key] if key else name
        if target is None:
            if key not in dropped:
                dropped.append(key)
        elif target not in names:
            names.append(target)
    return names, dropped


def canonical(host: str, labels: Iterable[str],
              repo: str = "") -> tuple[tuple[str, ...], tuple[str, ...]]:
    """平台标签名 -> 本体名; 认不出的留在第二组, 供展示时原样带出。

    :param host: 托管方名
    :param labels: 平台标签名
    :param repo: 仓库标识
    :return: `(本体名元组, 认不出的标签元组)`
    """
    table = host_labels(host, repo)
    known: list[str] = []
    extra: list[str] = []
    for name in labels:
        key = _canonical_one(host, name, repo)
        if key:
            if key not in known:
                known.append(key)
        elif name not in extra and name not in table.values():
            extra.append(name)
    return tuple(known), tuple(extra)


def native_state(host: str, status: str) -> str:
    """本体状态 -> 原生状态; 该平台没有这个状态时返回空串。

    :param host: 托管方名
    :param status: 本体状态名
    :return: 原生状态名; 无对应时为空串
    """
    return STATUS_STATE.get(host, {}).get(status, "")


def status_of(host: str, labels: Iterable[str], state: str = "", repo: str = "") -> str:
    """反解一张单的本体状态: 状态标签优先, 没有标签才用原生状态兜底。

    :param host: 托管方名
    :param labels: 该单的标签
    :param state: 原生状态
    :param repo: 仓库标识
    :return: 本体状态名; 反解不出时为空串
    """
    known, _ = canonical(host, labels, repo)
    for name in known:
        if name.startswith("status/"):
            return name
    return STATE_LABEL.get(host, {}).get(state, "")


# ---------------------------------------------------------------- 校验


def check(host: str, labels: Iterable[str], state: str = "",
          require_type: bool = True, repo: str = "") -> str:
    """校验本体自洽并给出原生状态。

    规则(平台无关的那部分):
    - 状态标签至多一个, 类别标签在**建单**时必须有(`require_type` 关掉则放行, 用于改既有单);
    - 原生状态缺省由状态标签推出; 两者矛盾时报错, 不替调用方猜;
    - 关单必须说明理由: 关闭态的单必须带结案状态, 结案状态也不能挂在开着的单上。

    :param host: 托管方名
    :param labels: 该单的标签
    :param state: 显式给出的原生状态; 空串表示由标签推出
    :param require_type: 是否要求类别标签
    :param repo: 仓库标识
    :return: 该单的原生状态
    :raises GitHostError: 状态标签重复、缺类别、状态与原生状态矛盾, 或关闭却没说明状态
    """
    known, _ = canonical(host, labels, repo)
    statuses = [name for name in known if name.startswith("status/")]
    types = [name for name in known if name.startswith("type/")]
    if len(statuses) > 1:
        raise GitHostError(f"状态标签只能有一个, 收到: {', '.join(statuses)}")
    if require_type and not types:
        raise GitHostError(f"缺少类别标签, 从 {' / '.join(TYPE_LABELS)} 里选一个")
    status = statuses[0] if statuses else ""
    native = state or native_state(host, status)
    closing = status in CLOSING_STATUS[host]
    if status and native:
        if closing and native not in CLOSED_STATE[host]:
            raise GitHostError(f"{status} 表示关单, 但 state={native} 不是关闭态; "
                               f"关单去掉 --state 或改为 {' / '.join(CLOSED_STATE[host])}")
        if not closing and native in CLOSED_STATE[host]:
            raise GitHostError(f"state={native} 已关单, 但 {status} 不是结案状态: "
                               + " / ".join(CLOSING_STATUS[host]))
    if not status and native in CLOSED_STATE[host]:
        raise GitHostError("关闭的工单必须说明状态: " + " / ".join(CLOSING_STATUS[host]))
    return native


def table(host: str, repo: str = "") -> list[tuple[str, str, str]]:
    """打印用的映射表: (本体名, 平台名, 备注), 缺格标 `—` 并说明会丢什么。

    :param host: 托管方名
    :param repo: 仓库标识
    :return: 三元组行列表
    """
    rows: list[tuple[str, str, str]] = []
    current = host_labels(host, repo)
    for name in ALL_LABELS:
        target = current[name]
        if target:
            rows.append((name, target, ""))
        else:
            rows.append((name, "—", "该平台无对应, 建单时忽略"))
    return rows
