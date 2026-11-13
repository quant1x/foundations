# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Python（pyproject）第三方依赖的许可证扫描与归档.

由 panshi.tool.license_audit 统一调度 (``run(root)``):

    python -m panshi.tool.license_audit python      # 安装为 panshi 包后
    python -m tools.license_audit python           # 源码树 (未安装)

行为:
  1. 解析仓库根 pyproject.toml 的 [project].dependencies / optional-dependencies,
     得到声明的运行时第三方依赖 (须随发行物归档的组件);
  2. AST 扫描仓库内随包分发的 Python 源码 (见 ``_SCAN_DIRS``, 与 pyproject.toml
     的 package-dir 子包目录一致) 的顶层 import, 剔除标准库与项目内包, 交叉核对
     是否已在上一步声明 (防止漏声明: 源码引入了第三方模块却未写入 dependencies
     会报缺失); vendor 引入的第三方源码整枝跳过, 它们的 import 属上游依赖;
  3. 对每个声明依赖, 从当前解释器 site-packages 的 dist-info 定位并复制
     LICENSE/COPYING/NOTICE 文件到 third_party/licenses/python/<name>-<version>/, 一并打印
     Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用)。

运行时第三方依赖须声明于 pyproject.toml [project].dependencies (build-system.requires
仅构建期使用、不随产物分发, 不归档); 当前声明为 loguru (log/core.py 引入), 许可证
文本自 site-packages dist-info 归档到 third_party/licenses/python/loguru-<version>/。
声明与源码 import 交叉核对: 源码引入第三方模块却未写入 dependencies 报漏声明;
声明但当前解释器未安装、或 dist-info 缺许可证文件均报缺失 (待人工处理)。
"""

import ast
import importlib.metadata
import os
import re
import shutil
import sys
from pathlib import Path

from ...vendored import is_vendored
from ..report import Component, Report

LICENSE_NAME = re.compile(
    r"^(license|licence|copying|notice)([-_.].*)?$", re.IGNORECASE
)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")

# 项目内顶层包: import 命中这些名字视为内部模块, 不算第三方
_INTERNAL_TOP = {"panshi", "labs", "base", "runtime", "distributed", "machine", "tools", "log",
                 "storage", "encoding"}
# 仓库内 Python 源码目录 (随发行物分发或新增模块, 扫描第三方 import 的范围):
# 与 pyproject.toml package-dir 注册的子包目录保持一致, 漏掉目录会导致该子包的
# 第三方 import 不被核对 (漏一个目录, 该子包的第三方依赖就会长期未声明而无告警)。
_SCAN_DIRS = ("python", "base", "runtime", "distributed", "machine", "tools", "log",
              "storage", "encoding")


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except ValueError:
                pass


def _iter_py_files(root: Path):
    """遍历扫描目录下的 .py 文件; vendor 引入的第三方源码整枝剪掉."""
    for name in _SCAN_DIRS:
        base = root / name
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not is_vendored(Path(dirpath) / d))
            for fname in sorted(filenames):
                if fname.endswith(".py"):
                    yield Path(dirpath) / fname


def _internal_top_names(root: Path) -> set:
    """内部顶层名集合 (小写): `_INTERNAL_TOP` + 扫描目录内的模块文件名.

    源码树以**脚本形态顶层运行**时, 同目录模块按顶层名导入 (如某包内
    ``from <兄弟模块> import ...`` 的回退分支), 这些兄弟模块属项目内, 不算第三方;
    用文件名而非硬编码清单, 新增模块无需改本文件。
    """
    names = {n.lower() for n in _INTERNAL_TOP}
    names.update(p.stem.lower() for p in _iter_py_files(root) if p.stem != "__init__")
    return names


def declared_dependencies(root: Path) -> list:
    """从 pyproject.toml 提取声明的运行时第三方依赖名 (去重保序)."""
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    import tomllib

    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)
    project = data.get("project", {})
    reqs: list[str] = []
    reqs.extend(project.get("dependencies", []) or [])
    for extra in (project.get("optional-dependencies", {}) or {}).values():
        reqs.extend(extra)
    seen, out = set(), []
    for req in reqs:
        if not isinstance(req, str) or not req.strip():
            continue
        m = NAME_RE.match(req.strip())
        name = m.group(0) if m else ""
        if not name:
            continue
        key = name.lower()
        if key not in seen:
            seen.add(key)
            out.append(name)
    return out


def _declared_import_keys(declared) -> set:
    """把声明的发行名展开为可匹配源码 import 的顶层名集合 (小写).

    发行名与顶层模块名可能不一致 (如 python-dotenv 提供 dotenv 模块):
    经 dist-info 的 top_level.txt 取每个发行包实际提供的顶层模块, 与发行名一起作为匹配键。
    """
    keys = {d.lower() for d in declared}
    for name in declared:
        try:
            dist = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            continue
        info = Path(str(getattr(dist, "_path", None) or dist.locate_file("")))
        top = info / "top_level.txt"
        if top.is_file():
            keys.update(
                t.lower() for t in top.read_text(encoding="utf-8", errors="replace").split() if t
            )
    return keys


def scan_third_party_imports(root: Path, declared: set) -> set:
    """AST 扫描源码, 返回未被声明的第三方顶层模块名 (标准库/项目内/已声明剔除)."""
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    internal = _internal_top_names(root)
    third = set()
    for path in _iter_py_files(root):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # 相对导入 (import .x / from ..y) 为内部模块
                    continue
                names = [node.module] if node.module else []
            else:
                continue
            for dotted in names:
                top = dotted.split(".", 1)[0]
                if top in stdlib or top.lower() in internal:
                    continue
                third.add(top)
    return {n for n in third if n.lower() not in _declared_import_keys(declared)}


def _locate_license_files(dist: importlib.metadata.Distribution):
    """从 dist-info 定位许可证文件: 优先 licenses/ 目录, 其次 dist-info 根目录。"""
    # locate_file("") 相对 site-packages 根解析, 并非 dist-info 目录; _path 才是
    info = getattr(dist, "_path", None) or dist.locate_file("")
    info = Path(str(info))
    if not info.is_dir():
        return []
    found = []
    for base in (Path(info) / "licenses", Path(info)):
        if not base.is_dir():
            continue
        for f in base.iterdir():
            if f.is_file() and LICENSE_NAME.match(f.name):
                found.append(f)
    # 去重并排序 (优先 dist-info/licenses 下的副本)
    seen, out = set(), []
    for f in sorted(found, key=lambda x: (x.name.lower(), x.as_posix())):
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def _metadata_license(dist: importlib.metadata.Distribution) -> str:
    """从 dist-info 元数据取许可证类型 (尽力而为, 空串表示未标注)。

    优先 PEP 639 的 ``License-Expression`` (SPDX 短标识, 机器可读); 其次是 License 头
    (取首行短标识: pandas 等的 License 头为整段模板全文, 多行塞入 md 表格列会破坏表格
    结构); 最后才是 ``License :: OSI Approved :: X`` 分类器。
    """
    expression = (dist.metadata.get("License-Expression") or "").strip()
    if expression:
        return expression
    text = (dist.metadata.get("License") or "").strip()
    if text and text.lower() != "unknown":
        return text.splitlines()[0].strip()
    for classifier in dist.metadata.get_all("Classifier") or []:
        if classifier.startswith("License :: OSI Approved ::"):
            return classifier.rsplit("::", 1)[-1].strip()
    return ""


def run(root: Path, report=None) -> int:
    _ensure_utf8()
    if Report is not None and report is None:
        report = Report()

    def issue(text: str) -> None:
        if report is not None:
            report.add_issue(text)

    declared = declared_dependencies(root)

    print("### Python（pyproject 声明依赖）组件清单\n")
    if not declared:
        print("- 无声明第三方运行时依赖（源码仅 import 标准库，无需归档）。\n")

    missing = []
    archived = 0
    manual = 0
    for name in declared:
        try:
            dist = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            missing.append(f"{name}（当前解释器未安装，无法取许可证文本）")
            print(f"- {name} — [当前解释器未安装]")
            continue
        version = dist.version or "?"
        target = root / "third_party" / "licenses" / "python" / f"{name}-{version}"
        files = _locate_license_files(dist)
        if not files:
            # dist-info 无许可证文件 (上游分发物未随附): 归档目录已有按上游官方
            # 文本人工补录 -> 放行; 否则视为缺失待补录
            existing = sorted(target.glob("*")) if target.is_dir() else []
            if not existing:
                missing.append(f"{name} {version}（dist-info 无 LICENSE/COPYING/NOTICE 文件）")
                print(f"- {name} {version} — [dist-info 缺许可证文件]")
                continue
            manual += 1
            print(f"- {name} {version} — [归档目录已有人工补录文本放行]")
        if report is not None and Component is not None:
            report.add_component(
                Component("python", name, version, _metadata_license(dist), archived=True)
            )
        if not files:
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
                missing.append(f"{name} {version}: 复制失败 {f.name}")
        print(f"- {name} {version} — 归档 {len(files)} 个文件到 third_party/licenses/python/{name}-{version}/")

    if manual:
        print(f"（其中 {manual} 个组件为人工补录：上游分发物未随附许可证文本，按官方文本补录于归档目录）")
    print(f"\n已归档 {archived} 个许可证文件。")

    # 源码出现第三方 import 但未在 pyproject 声明 -> 漏声明, 视为缺失
    undeclared = scan_third_party_imports(root, set(declared))
    if undeclared:
        print("\n### 未声明第三方 import（源码引入但 pyproject.toml 未声明）\n")
        for name in sorted(undeclared):
            print(f"- {name}")
            missing.append(f"{name}（源码 import 但未声明于 pyproject.toml dependencies）")
        print("\n[注意] 请在 pyproject.toml [project].dependencies 声明后重跑本模块。")

    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
            issue(f"python：{item}")
        print("\n[注意] 许可证文件均取自当前解释器 site-packages; 未命中者请先安装依赖。")
        return 1
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license_audit/handlers/python.py
    sys.exit(run(Path.cwd()))
