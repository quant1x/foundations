# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""C++（Conan 2）第三方依赖的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``), 等价旧脚本
python/gen_third_party_cpp.py (仓库根执行):

    python -m panshi.tool.license.audit cpp         # 从仓库根执行

行为:
  1. 运行 `conan graph info . --format=json` 解析依赖图(基于 conanfile.py,
     含 tool_requires 等闭包节点);
  2. 对每个 host 上下文的外部依赖, 经 `conan cache path <ref>` 定位缓存目录,
     从其源码/导出目录提取 LICENSE/COPYING/NOTICE 文件, 复制到
     third_party/licenses/cpp/<name>-<version>/;
  3. 从缓存配方 conanfile.py 读取 license / homepage 字段; 缓存缺许可证文本时
     按 license 字段取 SPDX 官方文本补齐, 版权行取许可证正文, 一并打印
     Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用)。

前置: 本机已配置 conan2, 且相关依赖已解析/缓存; 许可证文本优先取自本地缓存,
缺文本时才访问 SPDX 官方文本 (GitHub 来源走代理)。
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..license_text import copyright_notice, fetch_spdx_text, read_texts
from ..report import Component, Report, latest_index

LICENSE_NAME = re.compile(
    r"^(license|licence|copying|notice)([-_.].*)?$", re.IGNORECASE
)
REF_RE = re.compile(r"^([^/@#]+)/([^/@#]+)")
LICENSE_ATTR_RE = re.compile(
    r"""license\s*=\s*(?:"([^"]+)"|'([^']+)')"""
)
HOMEPAGE_ATTR_RE = re.compile(
    r"""homepage\s*=\s*(?:"([^"]+)"|'([^']+)')"""
)


def _run(cmd: list, cwd: Path | None = None, capture=True) -> subprocess.CompletedProcess:
    """跑一条外部命令, 统一 UTF-8 解码

    :param cmd: 命令与参数
    :param cwd: 工作目录
    :param capture: 是否捕获输出
    :return: 完成的进程(含返回码与输出)
    """
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def graph_info(root: Path) -> dict:
    """取 conan 依赖图(`conan graph info . --format=json`)

    :param root: 仓库根目录, 需有 conanfile.py
    :return: 依赖图 JSON
    :raises RuntimeError: conan 执行失败
    """
    result = _run(["conan", "graph", "info", ".", "--format=json"], cwd=root)
    if result.returncode != 0:
        raise RuntimeError(f"conan graph info 失败: {result.stderr}")
    return json.loads(result.stdout)


def parse_ref(ref: str):
    """把 `name/version[@user/channel]` 拆成名字与版本

    :param ref: conan 引用
    :return: `(名字, 版本)`; 形态不识别时为 `None`
    """
    match = REF_RE.match(ref)
    if not match:
        return None
    return match.group(1), match.group(2)


def recipe_license(base: Path) -> str:
    """从缓存配方 conanfile.py 读取 license 字段(尽力而为)。

    :param base: 缓存的组件目录
    :return: license 字段原文; 读不到时为空串
    """
    for folder in ("e", "es"):
        recipe = base / folder / "conanfile.py"
        if not recipe.is_file():
            continue
        try:
            text = recipe.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = LICENSE_ATTR_RE.search(text)
        if m:
            return (m.group(1) or m.group(2)).strip()
    return ""


def recipe_homepage(base: Path) -> str:
    """从缓存配方 conanfile.py 读取 homepage 字段(尽力而为)。

    :param base: 缓存的组件目录
    :return: homepage 原文; 读不到时为空串
    """
    for folder in ("e", "es"):
        recipe = base / folder / "conanfile.py"
        if not recipe.is_file():
            continue
        try:
            text = recipe.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = HOMEPAGE_ATTR_RE.search(text)
        if m:
            return (m.group(1) or m.group(2)).strip()
    return ""


def cache_license_files(base: Path):
    """在 conan 缓存中找到组件的许可证文件列表(源码/导出/二进制包目录)。

    :param base: 缓存的组件目录
    :return: 许可证文件列表(去重排序); 无则空列表
    """
    found = []
    for sub in ("s/src", "es", "e"):
        root = base / sub
        if not root.is_dir():
            continue
        for f in root.rglob("*"):
            if f.is_file() and LICENSE_NAME.match(f.name):
                found.append(f)
    # 二进制包目录: p/<binary-id>/ 及其 licenses/ 子目录
    pkg_root = base / "p"
    if pkg_root.is_dir():
        for f in pkg_root.rglob("*"):
            if f.is_file() and f.name.lower() == "licenses":
                continue
            if f.is_file() and LICENSE_NAME.match(f.name):
                found.append(f)
    # 去重并排序
    seen, out = set(), []
    for f in sorted(found, key=lambda x: x.as_posix()):
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def external_deps(graph: dict) -> list:
    """host 上下文的第三方依赖 (按 name/version 排序).

    根节点是本仓自身的 conan 包 (``graph.root`` 的 id → ref), 也可能带
    ``recipe: Consumer`` 标记, 两者都算项目自身而非第三方, 一律剔除;
    硬编码包名会在换仓库后失效, 故只认图结构。

    :param graph: `conan graph info` 的 `graph` 段
    :return: `{name, version, ref}` 列表
    """
    own_ids = {str(i) for i in (graph.get("root") or {})}
    deps = []
    for node_id, node in (graph.get("nodes") or {}).items():
        if node.get("context") != "host":
            continue
        if str(node_id) in own_ids or str(node.get("recipe") or "").lower() == "consumer":
            continue
        parsed = parse_ref(node.get("ref") or "")
        if not parsed:
            continue
        name, version = parsed
        deps.append({"name": name, "version": version, "ref": node.get("ref") or ""})
    deps.sort(key=lambda d: (d["name"].lower(), d["version"]))
    return deps


def run(root: Path, report=None) -> int:
    """扫描 C++ 依赖: 解析 conan 依赖图并把许可证文本归档到 third_party/licenses/cpp/

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    """
    if Report is not None and report is None:
        report = Report()

    def rec(name: str, version: str, license: str, archived: bool,
            texts=(), homepage: str = "") -> None:
        """登记一条组件; 未提供收集器时静默跳过

        :param name: 组件名
        :param version: 版本
        :param license: 许可证类型原文
        :param archived: 许可证文本是否已归档
        :param texts: 许可证全文列表 (取版权行)
        :param homepage: 组件主页
        """
        if report is not None:
            report.add_component(Component(
                "cpp", name, version, license, archived=archived,
                copyright=copyright_notice(list(texts)),
                homepage=homepage,
            ))

    def issue(text: str) -> None:
        """登记一条待办; 未提供收集器时静默跳过

        :param text: 待办整句
        """
        if report is not None:
            report.add_issue(text)

    deps = external_deps(graph_info(root).get("graph", {}))
    if not deps:
        print("[warn] 依赖图里未发现 host 上下文的外部依赖。")
    # 同一包名的多个版本只留最新: 清单、归档与待办按同一份依赖收敛
    newest = latest_index((d["name"], d["version"]) for d in deps)
    deps = [d for d in deps if newest.get(d["name"]) == d["version"]]
    deps.sort(key=lambda d: (d["name"].lower(), d["version"]))
    # 声明面: 依赖图里的包名 (归档收敛按它判定依赖是否还在)
    if report is not None:
        report.declare("cpp", [d["name"] for d in deps])

    print("### C++（Conan）组件清单\n")
    missing = []
    archived = 0
    manual = 0
    for dep in deps:
        ref = f"{dep['name']}/{dep['version']}"
        cache = _run(["conan", "cache", "path", ref])
        export_dir = Path(cache.stdout.strip())
        base = export_dir.parent if export_dir.name == "e" else export_dir
        license_attr = recipe_license(base) if base.is_dir() else ""
        homepage = recipe_homepage(base) if base.is_dir() else ""
        files = cache_license_files(base) if base.is_dir() else []
        target = root / "third_party" / "licenses" / "cpp" / f"{dep['name']}-{dep['version']}"
        if not files:
            # 本地缓存没有许可证文件, 但归档目录已存在(人工补录)时放行,
            # 与 rust.py 对人工补录组件的处理保持一致。
            existing = sorted(p for p in target.glob("*") if p.is_file()) if target.is_dir() else []
            if existing:
                archived += len(existing)
                manual += 1
                rec(dep["name"], dep["version"], license_attr, True,
                    read_texts(existing), homepage)
                print(
                    f"- {ref} — {license_attr or 'license 未获取'} — "
                    f"人工补录 {len(existing)} 个文件到 {target.name}/"
                )
                continue
            spdx, text = fetch_spdx_text(license_attr)
            if text:
                target.mkdir(parents=True, exist_ok=True)
                (target / f"SPDX-{spdx}.txt").write_text(
                    text, encoding="utf-8", newline="\n"
                )
                archived += 1
                rec(dep["name"], dep["version"], license_attr, True, [text], homepage)
                print(
                    f"- {ref} — {license_attr or 'license 未获取'} — "
                    f"[按 SPDX 官方 {spdx} 文本补取]"
                )
                continue
            rec(dep["name"], dep["version"], license_attr, False, (), homepage)
            missing.append(f"{ref}（{license_attr or '未知'}）")
            issue(
                f"cpp 组件 {ref}（license 声明：{license_attr or '未标注'}）：本机 conan 缓存、"
                f"归档目录与 SPDX 官方文本均未取到许可证，请从上游官方获取全文后补录到 "
                f"third_party/licenses/cpp/{dep['name']}-{dep['version']}/ 后重跑"
            )
            print(f"- {ref} — {license_attr or 'license 未获取'} — [缺许可证文件]")
            continue
        target.mkdir(parents=True, exist_ok=True)
        for f in files:
            dst = target / f.name
            if dst.exists():
                continue
            shutil.copy2(f, dst)
            if dst.exists():
                archived += 1
            else:
                missing.append(f"{ref}: 复制失败 {f.name}")
                issue(f"cpp 组件 {ref}: 复制许可证文件失败 {f.name}")
        rec(dep["name"], dep["version"], license_attr, True,
            read_texts(files), homepage)
        print(
            f"- {ref} — {license_attr or 'license 未获取'} — "
            f"归档 {len(files)} 个文件到 third_party/licenses/cpp/{dep['name']}-{dep['version']}/"
        )

    print(f"\n已归档 {archived} 个许可证文件。")
    if manual:
        print(f"其中 {manual} 个组件为人工补录（本地缓存无许可证源文件）。")
    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
        print("\n[注意] 许可证文件均取自本机 conan 缓存; 未命中者请先执行构建/缓存下载。")
    # 缺失项只进待办: 已确定组件照常入表, 不能因个别组件缺文本就把整段表格作废
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/cpp.py
    sys.exit(run(Path.cwd()))
