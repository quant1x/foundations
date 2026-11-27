# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Go 第三方模块的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``):

    python -m panshi.tool.license.audit go          # 从仓库根执行

行为:
  1. 以 ``go list -mod=readonly -m -json all`` 取 go.mod 构建列表 (含 replace
     解析结果), 过滤掉本地主模块与本地目录替换项; 该命令只读, 不改写目标项目的
     go.mod / go.sum;
  2. 对每个第三方模块, 在模块缓存源码目录的根下收集 LICENSE / LICENCE /
     COPYING / UNLICENSE 文件, 按正文识别 SPDX 类型 (同一文件含多份许可时全部
     识别), 与 pkg.go.dev 的 licenses 页口径一致;
  3. 把许可证全文复制到 third_party/licenses/go/<模块路径>/, 并清理本次已不在
     构建列表中的旧归档目录;
  4. 打印 Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用)。

依赖信息不全 (缺 go.sum 条目 / go.mod 需要更新) 时 ``go list`` 直接失败并提示先自行
``go mod tidy``; 本模块不代写目标项目的模块文件。
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..archive import rmtree_force
from ..report import Component, Report

# 模块根目录下的许可证文件: LICENSE / LICENCE / COPYING / UNLICENSE, 允许
# 后缀区分 (LICENSE-MIT / COPYING.LESSER); NOTICE 是声明文件, 不是许可证全文
LICENSE_NAME = re.compile(r"^(licen[cs]e|copying|unlicense)([-_.].*)?$", re.IGNORECASE)

# 许可类型指纹: SPDX 标识与正文中必须同时出现的片段 (小写比较)。
# GPL 系要求出现 "Everyone is permitted to copy and distribute verbatim copies"
# (各版本前言独有), 避免把 MPL-2.0 正文里引用的 GPL 误判为双许可。
_LICENSE_RULES = (
    ("Apache-2.0", ("apache license", "version 2.0")),
    ("MIT", ("permission is hereby granted, free of charge",
             "the software is provided")),
    ("ISC", ("permission to use, copy, modify, and/or distribute this software",)),
    ("MPL-2.0", ("mozilla public license", "version 2.0")),
    ("Unlicense", ("this is free and unencumbered software released into the public domain",)),
    ("CC0-1.0", ("cc0 1.0 universal",)),
)
_GPL_PREAMBLE = "everyone is permitted to copy and distribute verbatim copies"


def _run(cmd: list, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """跑一条外部命令, 统一 UTF-8 解码

    :param cmd: 命令与参数
    :param cwd: 工作目录
    :return: 完成的进程(含返回码与输出)
    """
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _json_objects(stream: str) -> list:
    """解析 `go list -json` 的连续 JSON 对象流

    :param stream: 命令标准输出
    :return: 依次解析出的对象列表
    """
    decoder = json.JSONDecoder()
    objects = []
    index = 0
    while True:
        while index < len(stream) and stream[index].isspace():
            index += 1
        if index >= len(stream):
            break
        obj, index = decoder.raw_decode(stream, index)
        objects.append(obj)
    return objects


def go_modules(root: Path) -> list:
    """取 go.mod 构建列表 (`go list -mod=readonly -m -json all`)

    ``-mod=readonly`` 显式覆盖目标项目可能设置的 ``-mod=mod``: 依赖信息不全时命令
    失败而不是改写 go.mod / go.sum。

    :param root: 仓库根目录
    :return: `go list` 输出的模块对象列表
    :raises SystemExit: 命令失败 (缺 go.sum 条目或 go.mod 需要更新等)
    """
    result = _run(
        ["go", "list", "-mod=readonly", "-m", "-json", "all"], cwd=root
    )
    if result.returncode != 0:
        raise SystemExit(
            "go list -mod=readonly -m all 失败 (审计不修改 go.mod/go.sum, "
            f"请先在项目内执行 go mod tidy): {result.stderr.strip()}"
        )
    return _json_objects(result.stdout)


def third_party_modules(root: Path) -> list:
    """构建列表中的第三方模块: `[(模块路径, 版本, 源码目录或 None)]`

    过滤本地主模块、无版本的本地目录替换项; replace 到其它模块时按替换目标的
    版本与源码目录审计。源码目录为 `None` 表示模块未下载到本机缓存。

    :param root: 仓库根目录
    :return: 三元组列表, 按模块路径排序 (短路径在前, 避免归档同名父目录互相覆盖)
    :raises SystemExit: `go list` 失败
    """
    modules = []
    for mod in go_modules(root):
        if mod.get("Main"):
            continue
        target = mod.get("Replace") or mod
        version = target.get("Version") or ""
        name = mod.get("Path") or ""
        if not name or not version:
            continue  # 本地目录替换不是第三方发布模块
        src = target.get("Dir") or ""
        modules.append((name, version, Path(src) if src else None))
    modules.sort(key=lambda m: (m[0].count("/"), m[0]))
    return modules


def license_types(text: str) -> list:
    """按正文识别 SPDX 许可类型 (可识别一份文件里的多份许可)

    :param text: 许可证文件全文
    :return: 去重并按字母序排列的 SPDX 标识; 无法识别时为空列表
    """
    low = text.lower()
    found = [spdx for spdx, needles in _LICENSE_RULES
             if all(n in low for n in needles)]
    if "redistribution and use in source and binary forms" in low:
        if "all advertising materials" in low:
            found.append("BSD-4-Clause")
        elif "neither the name of" in low:
            found.append("BSD-3-Clause")
        else:
            found.append("BSD-2-Clause")
    if _GPL_PREAMBLE in low:
        if "gnu affero general public license" in low:
            found.append("AGPL-3.0")
        elif "gnu lesser general public license" in low:
            found.append("LGPL-3.0" if "version 3" in low else "LGPL-2.1")
        elif "gnu general public license" in low:
            found.append("GPL-3.0" if "version 3" in low else "GPL-2.0")
    return sorted(set(found))


def license_files(src: Path) -> list:
    """模块源码目录根下的许可证文件 (文件名升序)

    :param src: 模块缓存中的源码目录
    :return: 许可证文件路径列表; 目录不存在或没有匹配文件时为空
    """
    if not src.is_dir():
        return []
    return sorted(
        f for f in src.iterdir() if f.is_file() and LICENSE_NAME.match(f.name)
    )


def copy_licenses(files: list, target: Path) -> int:
    """把许可证文件复制到归档目录 (先清空目标, 去掉缓存带来的只读位)

    :param files: 待复制的许可证文件
    :param target: 归档目录
    :return: 复制的文件数
    """
    rmtree_force(target)
    target.mkdir(parents=True, exist_ok=True)
    for src in files:
        dst = target / src.name
        shutil.copy2(src, dst)
        try:
            dst.chmod(0o644)
        except OSError:
            pass
    return len(files)


def prune_archives(base: Path, keep: list) -> None:
    """删除 third_party/licenses/go/ 下本次不再使用的模块归档目录

    保留目录及其全部上级路径, 其余目录整体删除 (依赖移除后不残留旧模块的
    许可证目录); 逐层由深到浅处理, 空壳父目录一并清掉。

    :param base: `third_party/licenses/go`
    :param keep: 本次写入的归档目录
    """
    if not base.is_dir():
        return
    expected = set()
    for target in keep:
        expected.add(target)
        expected.update(p for p in target.parents if p.is_relative_to(base))
    for entry in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if entry.is_dir() and entry not in expected:
            rmtree_force(entry)


def run(root: Path, report=None) -> int:
    """扫描 Go 依赖: 读构建列表, 识别并归档各模块根目录的许可证全文

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    :raises SystemExit: go 工具链缺失或 `go list` 失败
    """
    if Report is not None and report is None:
        report = Report()
    modules = third_party_modules(root)
    base = root / "third_party" / "licenses" / "go"
    print("### Go（模块缓存）组件清单\n")
    if not modules:
        prune_archives(base, [])
        print("go.mod 无第三方模块依赖, 无需审计。")
        return 0

    if report is not None:
        report.declare("go", [name for name, _, _ in modules])

    keep = []
    archived = 0
    missing = []
    for name, version, src in modules:
        files = license_files(src) if src is not None else []
        types = []
        for f in files:
            types.extend(license_types(f.read_text(encoding="utf-8", errors="replace")))
        license_type = ", ".join(sorted(set(types)))
        comp = Component("go", name, version, license_type, archived=False)
        target = base / name
        # 声明面内的归档目录一律保留: 本次缓存缺源码时不能删掉人工补录的文本
        keep.append(target)
        existing = (
            sorted(p for p in target.iterdir() if p.is_file())
            if target.is_dir()
            else []
        )
        if files:
            archived += copy_licenses(files, target)
            comp.archived = True
        elif existing:
            # 缓存没有源文件但归档已有文本 (人工补录): 沿用, 不算缺失
            archived += len(existing)
            comp.archived = True
        elif src is None:
            missing.append(f"{name} {version}（模块缓存无源码目录）")
            if report is not None:
                report.add_issue(
                    f"go 模块 {name} {version}：本机模块缓存没有源码目录，先执行 "
                    f"go mod download {name} 后重扫"
                )
        else:
            missing.append(f"{name} {version}（无许可证文件）")
            if report is not None:
                report.add_issue(
                    f"go 模块 {name} {version}：缓存目录根下没有许可证文件，"
                    f"请从上游补录到 third_party/licenses/go/{name}/ 后重跑"
                )
        if report is not None:
            report.add_component(comp)
        print(f"- {name},{version},{license_type or '未识别'}")

    prune_archives(base, keep)
    print(f"\n已归档 {archived} 个许可证文件到 third_party/licenses/go/。")
    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
        print("\n[注意] 以上模块缺许可证全文, 发布二进制前请补齐。")
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/go.py
    sys.exit(run(Path.cwd()))
