# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""``third_party/licenses/<lang>/`` 归档与声明版本的一致性.

声明 (THIRD-PARTY-NOTICES.md 机器区段) 对同一第三方库只登记最高版本, 归档也必须
跟着只剩那一个版本 —— 同一语言同一库存在第二个版本目录即属不一致:

- :func:`prune_stale` 在刷新时直接删掉低于声明版本的归档目录, 使同一批输入重跑
  产物相同;
- :func:`prune_undeclared` 删掉「旧机器区段声明过、本次声明面已不存在」的目录
  (依赖移除或改名), 判定用归一化名 (小写、`-` / `_` / `.` 折叠); 机器区段外的
  vendored / 人工目录永不在清理范围内, 声明面或管理面为空时不动手;
- :func:`check_archives` 是审计侧的校验: 声明为已归档的组件必须有对应目录, 同一
  库不得有多个版本目录, 已有目录的版本必须与声明一致; 不符的三类返回待办句, 由
  cli 收集进仓库根 THIRD-PARTY-TODO.md (人工确认后清理, 机器不擅自删除来源不明
  或高于声明版本的目录)。待办句按成因给动作: 高出版本说明本次扫描的环境比归档时
  旧, 先提示在发布所用环境重跑; 已不在声明里的库提示确认后删除全部目录。

目录名归属按「已知组件名 + ``-`` + 版本」优先匹配 (库名本身可能含 ``-``, 如
``protobuf-java``), 匹配不上再退回右起第一个「版本样」分段; 都拆不出的目录(人工
补录、来源不明)一律不动。
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from .report import Component, version_key

# 目录名右起分段的「版本样」判据: 数字开头, 允许 v 前缀
_VERSION_TAIL = re.compile(r"^v?\d")

# 组件名的分隔符差异: PyYAML / pyyaml、python-dotenv / python_dotenv
_NAME_SEP = re.compile(r"[-_.]+")


def name_key(name: str) -> str:
    """组件名归一化键: 小写 + `-` / `_` / `.` 折叠为 `-`

    清单与归档对同一库的写法可能不同, 归档归属按下标比较而不是字面。

    :param name: 组件名
    :return: 归一化键
    """
    return _NAME_SEP.sub("-", name.strip().lower())


def rmtree_force(target: Path) -> None:
    """递归删除目录; 先清只读位再删 (只读文件在 Windows 上删不掉)

    :param target: 待删除的目录; 不存在时直接返回
    """
    if not target.exists():
        return
    for p in target.rglob("*"):
        try:
            p.chmod(0o755 if p.is_dir() else 0o644)
        except OSError:
            pass
    shutil.rmtree(target)


def split_dir_name(dirname: str, names: Iterable[str] = ()) -> tuple[str, str] | None:
    """把归档目录名拆成 (组件名, 版本)

    先按已知组件名做最长前缀匹配, 匹配不上再退回右起第一个「版本样」分段。

    :param dirname: 归档子目录名 (`<name>-<version>`)
    :param names: 已知组件名, 用于最长前缀匹配 (可省略)
    :return: `(组件名, 版本)`; 拆不出时为 `None`
    """
    best = ""
    for name in names:
        if dirname.startswith(name + "-") and len(name) > len(best):
            best = name
    if best and dirname[len(best) + 1 :]:
        return best, dirname[len(best) + 1 :]
    head, _, tail = dirname.rpartition("-")
    if head and _VERSION_TAIL.match(tail):
        return head, tail
    return None


def prune_stale(root: Path, lang: str, components: Sequence[Component]) -> List[Path]:
    """删除 ``third_party/licenses/<lang>/`` 下被最新版本淘汰的归档目录

    只处理能归属到本次组件的目录, 且只删版本号低于保留版本的; 与保留版本同名、
    版本更高或归属不明的目录一律留下 (由 :func:`check_archives` 报待办)。删除结果
    按目录名排序打印。

    :param root: 仓库根目录
    :param lang: 语言键 (`third_party/licenses/<lang>/`)
    :param components: 本次保留的组件 (同语言, 每个库一条)
    :return: 已删除的目录列表(升序); 没有可删的为空列表
    """
    base = root / "third_party" / "licenses" / lang
    if not base.is_dir():
        return []
    latest: Dict[str, str] = {c.name: c.version for c in components}
    if not latest:
        return []
    removed: List[Path] = []
    for entry in sorted(base.iterdir()):
        if not entry.is_dir():
            continue
        parsed = split_dir_name(entry.name, latest)
        if parsed is None:
            continue
        name, version = parsed
        if name not in latest or not version:
            continue
        if version_key(version) >= version_key(latest[name]):
            continue
        rmtree_force(entry)
        removed.append(entry)
    if removed:
        print(
            f"\n已清理 {len(removed)} 个旧版本归档目录（同一库只留最新版本）: "
            + "、".join(p.name for p in removed)
        )
    return removed


def prune_undeclared(root: Path, lang: str, declared: Iterable[str],
                     managed: Iterable[str]) -> List[Path]:
    """删除归档里已不在声明面的组件目录 (依赖移除 / 改名)

    只清理**本工具声明过**的组件: ``managed`` 是旧声明文件机器区段里的组件名,
    目录名必须命中它才可能被删; vendored / 人工维护的归档不在机器区段里, 因此
    永远不会被清理。名字按 :func:`name_key` 比较 (不同语言对同一库的大小写 /
    分隔符写法不一致)。声明面或管理面为空 (清单读不到、本语言无依赖、旧文件
    缺失) 时一个目录都不动。删除结果按目录名排序打印。

    :param root: 仓库根目录
    :param lang: 语言键 (`third_party/licenses/<lang>/`)
    :param declared: 本次声明面的组件名 (含未安装、未取到元数据的)
    :param managed: 旧声明文件机器区段里的组件名 (本工具的清理范围)
    :return: 已删除的目录列表(升序); 没有可删的为空列表
    """
    base = root / "third_party" / "licenses" / lang
    names = sorted({n for n in declared if n})
    managed_keys = {name_key(n) for n in managed if n}
    if not base.is_dir() or not names or not managed_keys:
        return []
    keys = {name_key(n) for n in names}
    removed: List[Path] = []
    for entry in sorted(base.iterdir()):
        if not entry.is_dir():
            continue
        parsed = split_dir_name(entry.name, names)
        if parsed is None:
            continue
        name, _version = parsed
        if name_key(name) not in managed_keys:
            continue  # vendored / 人工归档: 本工具未声明过, 不清理
        if name_key(name) in keys:
            continue
        rmtree_force(entry)
        removed.append(entry)
    if removed:
        print(
            f"\n已清理 {len(removed)} 个不在声明中的归档目录（依赖已移除或改名）: "
            + "、".join(p.name for p in removed)
        )
    return removed


def check_archives(root: Path, lang: str, components: Sequence[Component]) -> List[str]:
    """校验归档目录与声明版本一一对应, 返回待办句

    三项检查: 声明为已归档的组件必须有 ``<name>-<version>/``; 同一库不得存在多个
    版本目录; 已存在目录的版本必须与声明版本一致。

    :param root: 仓库根目录
    :param lang: 语言键 (`third_party/licenses/<lang>/`)
    :param components: 本次保留的组件 (同语言, 每个库一条)
    :return: 待办句列表; 全部一致时为空列表
    """
    base = root / "third_party" / "licenses" / lang
    latest: Dict[str, str] = {c.name: c.version for c in components}
    groups: Dict[str, List[str]] = {}
    if base.is_dir():
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            parsed = split_dir_name(entry.name, latest)
            if parsed is None:
                continue
            name, version = parsed
            groups.setdefault(name, []).append(version)
    issues: List[str] = []
    for comp in components:
        # 目录在但版本不符的情形由下面的版本检查报告, 这里只报「一个目录都没有」
        if comp.archived and comp.name not in groups:
            issues.append(
                f"{lang} 归档 {comp.name}-{comp.version}/ 缺失：声明已按该版本入表，"
                f"third_party/licenses/{lang}/ 下没有对应目录（补回许可证文本后重跑）"
            )
    for name, versions in groups.items():
        declared = latest.get(name)
        listed = "、".join(versions)
        if len(versions) == 1:
            version = versions[0]
            # 归属不明(已移除依赖等)或与声明一致: 不打扰
            if declared is None or version == declared:
                continue
            if version_key(version) > version_key(declared):
                issues.append(
                    f"{lang} 归档 {name}-{version}/ 高于本次声明的 {declared}：说明本次扫描所用"
                    f"的环境比归档时旧，先在发布所用环境重跑；确认要按 {declared} 归档后再删除"
                    f"该目录或改名对齐"
                )
            else:
                issues.append(
                    f"{lang} 归档 {name}-{version}/ 与声明版本 {declared} 不一致："
                    f"请删除该目录后重跑，或人工确认后改名对齐"
                )
            continue
        if declared is None:
            issues.append(
                f"{lang} 归档 {name} 存在 {len(versions)} 个版本目录（{listed}）：该库已不在本次"
                f"声明的组件中，确认不再随产物分发后删除全部目录（归档只保留随产物分发的组件）"
            )
            continue
        higher = [v for v in versions if version_key(v) > version_key(declared)]
        if higher:
            issues.append(
                f"{lang} 归档 {name} 存在多个版本目录（{listed}）：其中 {'、'.join(higher)} 高于"
                f"本次声明的 {declared}，说明本次扫描所用的环境比归档时旧；先在发布所用环境重跑"
                f"（低于声明的目录会自动清理），确认要按 {declared} 归档后再删除高版本目录并重跑"
            )
            continue
        issues.append(
            f"{lang} 归档 {name} 存在多个版本目录（{listed}）：同一语言同一库只能保留与声明一致"
            f"的一个版本（当前声明 {declared}），请删除多余目录后重跑"
        )
    return issues


__all__ = ["check_archives", "name_key", "prune_stale", "prune_undeclared", "rmtree_force", "split_dir_name"]
