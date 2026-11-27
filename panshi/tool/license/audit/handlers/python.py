# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Python（pyproject）第三方依赖的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``):

    python -m panshi.tool.license.audit python      # 从仓库根执行

行为:
  1. 解析仓库根 pyproject.toml 的 [project].dependencies / optional-dependencies,
     得到声明的运行时第三方依赖 (须随发行物归档的组件);
  2. AST 扫描仓库内随包分发的 Python 源码 (目录按目标仓库 pyproject.toml 的 setuptools
     包配置推导, 见 ``_scan_dirs``) 的顶层 import, 剔除标准库与项目内包, 交叉核对
     是否已在上一步声明 (防止漏声明: 源码引入了第三方模块却未写入 dependencies
     会报缺失); vendor 引入的第三方源码整枝跳过, 它们的 import 属上游依赖;
  3. 对每个声明依赖, 从当前解释器 site-packages 的 dist-info 定位并复制
     LICENSE/COPYING/NOTICE 文件到 third_party/licenses/python/<name>-<version>/, 一并打印
     Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用); dist-info 没带文本时按
     元数据的 SPDX 类型取官方文本补录;
  4. 组件表的「版权 / 主页」列自动取许可证正文的版权行与元数据的 Project-URL。

运行时第三方依赖须声明于 pyproject.toml [project].dependencies (build-system.requires
仅构建期使用、不随产物分发, 不归档, 但源码 import 到它们不算未声明), 许可证文本自
site-packages dist-info 归档到 third_party/licenses/python/<name>-<version>/。
声明与源码 import 交叉核对: 源码引入第三方模块却未写入 dependencies 报漏声明
(import 名经 packages_distributions 映射到发行名); 声明但当前解释器未安装、
dist-info 与 SPDX 官方文本都取不到才报缺失 (待人工处理)。
"""

import ast
import importlib.metadata
import os
import re
import shutil
import sys
from pathlib import Path

from ....vendored import is_vendored
from ..license_text import copyright_notice, fetch_spdx_text, read_texts
from ..report import Component, Report

LICENSE_NAME = re.compile(
    r"^(license|licence|copying|notice)([-_.].*)?$", re.IGNORECASE
)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")

# 兜底推导扫描目录时跳过的目录: 构建产物与依赖缓存, 与项目源码无关
_SKIP_DIRS = {"build", "dist", "target", "temp", "node_modules", "__pycache__", "__pypackages__"}


def _read_pyproject(root: Path) -> dict:
    """读仓库根 pyproject.toml; 缺失或非法返回空字典.

    :param root: 仓库根目录
    :return: 解析出的配置; 读不了时为空字典
    """
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    import tomllib

    try:
        with pyproject.open("rb") as fh:
            return tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _declared_top_names(data: dict):
    """从 pyproject 的 setuptools 配置取顶层包名清单与 package-dir 前缀.

    认 ``[tool.setuptools] packages``（显式清单）与 ``[tool.setuptools.packages.find]``
    的 ``include``（前缀 / 通配写法, 取首段）; ``package-dir`` 用于 src 布局。

    :param data: pyproject 的解析结果
    :return: `(顶层包名列表, package-dir 前缀)`; 未声明时为空列表与空串
    """
    tool = (data.get("tool") or {}).get("setuptools") or {}
    prefix = ""
    for value in (tool.get("package-dir") or {}).values():
        if value:
            prefix = str(value)
            break
    packages = tool.get("packages") or []
    names = packages.get("find", {}).get("include", []) if isinstance(packages, dict) else packages
    tops: list = []
    for item in names or []:
        top = str(item).split(".", 1)[0].rstrip("*").strip()
        if top and top not in tops:
            tops.append(top)
    return tops, prefix


def _scan_dirs(root: Path) -> tuple:
    """随包分发的 Python 源码目录 (扫描第三方 import 的范围).

    按目标仓库自己声明的包布局推导: pyproject 的 setuptools 包清单 / ``packages.find``
    前缀 + ``package-dir``; 推导不出 (无 pyproject、无包配置) 时兜底取仓库根下含
    ``__init__.py`` 的目录。漏一个目录, 该目录的第三方 import 就不会被核对, 其第三方
    依赖会长期未声明而无告警。

    :param root: 仓库根目录
    :return: 相对仓库根的扫描目录元组
    """
    tops, prefix = _declared_top_names(_read_pyproject(root))
    dirs = []
    for top in tops:
        rel = f"{prefix}/{top}" if prefix else top
        if (root / rel).is_dir():
            dirs.append(rel)
    if dirs:
        return tuple(dirs)
    return tuple(
        p.name
        for p in sorted(root.iterdir())
        if p.is_dir() and p.name.lower() not in _SKIP_DIRS and (p / "__init__.py").is_file()
    )


def _iter_py_files(root: Path):
    """遍历扫描目录下的 .py 文件; vendor 引入的第三方源码整枝剪掉.

    :param root: 仓库根目录
    :return: 源码文件路径的迭代器
    """
    for name in _scan_dirs(root):
        base = root / name
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not is_vendored(Path(dirpath) / d))
            for fname in sorted(filenames):
                if fname.endswith(".py"):
                    yield Path(dirpath) / fname


def _project_name(data: dict) -> str:
    """``[project].name`` 转成 import 形态 (小写, ``-`` / ``.`` 归一为 ``_``); 未声明返回空串.

    :param data: pyproject 的解析结果
    :return: 归一后的发行名; 未声明时为空串
    """
    raw = str((data.get("project") or {}).get("name") or "").strip()
    return re.sub(r"[-_.]+", "_", raw).lower() if raw else ""


def _internal_top_names(root: Path) -> set:
    """内部顶层名集合 (小写): 项目内顶层包目录名 + 扫描目录末段名 + 扫描到的模块文件名
    + 项目自身发行名.

    源码树以**脚本形态顶层运行**时, 同目录模块按顶层名导入 (如某包内
    ``from <兄弟模块> import ...`` 的回退分支), 这些兄弟模块属项目内, 不算第三方;
    仓库根自身即包的布局(``package-dir`` 把包名映射到 ``"."``)根目录不在「含
    ``__init__.py`` 的子目录」之列, 故把 ``[project].name`` 归一后一并计入。
    全部按目标仓库的实际目录、文件名与 pyproject 推导, 新增包或模块无需改本文件。

    :param root: 仓库根目录
    :return: 内部顶层名集合
    """
    names = {
        p.name.lower()
        for p in root.iterdir()
        if p.is_dir() and p.name.lower() not in _SKIP_DIRS and (p / "__init__.py").is_file()
    }
    project = _project_name(_read_pyproject(root))
    if project:
        names.add(project)
    for rel in _scan_dirs(root):
        names.add(Path(rel).name.lower())
    names.update(p.stem.lower() for p in _iter_py_files(root) if p.stem != "__init__")
    return names


def declared_dependencies(root: Path) -> list:
    """从 pyproject.toml 提取声明的运行时第三方依赖名 (去重保序).

    :param root: 仓库根目录
    :return: 依赖的发行名列表; 无声明时为空列表
    """
    data = _read_pyproject(root)
    if not data:
        return []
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


def _build_requirements(data: dict) -> list:
    """从 pyproject 的 ``build-system.requires`` 取构建期依赖名

    构建期依赖不随产物分发, 不归档; 但源码 import 到它们时不算「未声明」。

    :param data: pyproject 的解析结果
    :return: 构建期依赖的发行名列表
    """
    names: list = []
    for req in (data.get("build-system") or {}).get("requires") or []:
        if not isinstance(req, str):
            continue
        m = NAME_RE.match(req.strip())
        if m and m.group(0).lower() not in {n.lower() for n in names}:
            names.append(m.group(0))
    return names


def _declared_import_keys(declared) -> set:
    """把声明的发行名展开为可匹配源码 import 的顶层名集合 (小写).

    发行名与顶层模块名可能不一致 (如 python-dotenv 提供 dotenv 模块):
    经 dist-info 的 top_level.txt 取每个发行包实际提供的顶层模块, 与发行名一起作为匹配键。

    :param declared: 声明的发行名
    :return: 可用于匹配 import 的顶层名集合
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


def _dist_key(name: str) -> str:
    """发行名归一化键: 小写并把 ``_`` / ``.`` 折叠为 ``-``

    :param name: 发行名或 import 名
    :return: 比较用的键
    """
    return name.strip().lower().replace("_", "-").replace(".", "-")


def scan_third_party_imports(root: Path, declared: set, extra: set | None = None) -> set:
    """AST 扫描源码, 返回未被声明的第三方顶层模块名 (标准库/项目内/已声明剔除).

    import 名与发行名不一致时 (如 ``sklearn`` -> ``scikit-learn``) 经
    ``importlib.metadata.packages_distributions()`` 映射后再判定; ``extra``
    收构建期依赖名 (build-system.requires), 避免把它们误报为未声明。

    :param root: 仓库根目录
    :param declared: 已在 pyproject 声明的运行时发行名
    :param extra: 额外视为已声明的发行名 (构建期依赖)
    :return: 源码引入但未声明的顶层模块名
    """
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    internal = _internal_top_names(root)
    known = {_dist_key(n) for n in _declared_import_keys(declared)}
    known |= {_dist_key(n) for n in (extra or set())}
    provided = importlib.metadata.packages_distributions()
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
    return {
        n for n in third
        if _dist_key(n) not in known
        and not any(_dist_key(d) in known for d in provided.get(n, ()))
    }


def _locate_license_files(dist: importlib.metadata.Distribution):
    """从 dist-info 定位许可证文件: 优先 licenses/ 目录, 其次 dist-info 根目录。

    :param dist: 已安装的发行包
    :return: 许可证文件列表(去重排序); 无则空列表
    """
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


# License 头单行视为「许可证类型」的最大长度; 超出的多是整段许可全文
_LICENSE_MAX_LEN = 40

# License 头里属于版权/权利声明样板的行, 不是许可证类型
_LICENSE_SKIP_PREFIXES = (
    "copyright",
    "all rights reserved",
    "redistribution",
    "permission is hereby",
)


def _metadata_license(dist: importlib.metadata.Distribution) -> str:
    """从 dist-info 元数据取许可证类型 (尽力而为, 空串表示未标注)。

    取证顺序:
      1. PEP 639 的 ``License-Expression`` (SPDX 短标识, 机器可读);
      2. License 头里的短标识 (跳过 Copyright 行, 且长于 ``_LICENSE_MAX_LEN`` 视为
         整段全文不采用: numpy / matplotlib 的头就是以 Copyright 行起头的许可全文);
      3. ``License :: OSI Approved :: X`` 分类器 (短标识, 覆盖头里只有全文的情况)。

    :param dist: 已安装的发行包
    :return: 许可证类型原文; 未标注时为空串
    """
    expression = (dist.metadata.get("License-Expression") or "").strip()
    if expression:
        return expression
    text = (dist.metadata.get("License") or "").strip()
    if text and text.lower() != "unknown":
        for line in text.splitlines():
            line = line.strip()
            if not line or line.lower().startswith(_LICENSE_SKIP_PREFIXES):
                continue
            if len(line) <= _LICENSE_MAX_LEN:
                return line
            break
    for classifier in dist.metadata.get_all("Classifier") or []:
        if classifier.startswith("License :: OSI Approved ::"):
            return classifier.rsplit("::", 1)[-1].strip()
    return ""


def _metadata_homepage(dist: importlib.metadata.Distribution) -> str:
    """从 dist-info 元数据取项目主页 (Project-URL 优先, 兼容 Home-page)

    :param dist: 已安装的发行包
    :return: 主页 URL; 元数据未标注时为空串
    """
    urls = {}
    for item in dist.metadata.get_all("Project-URL") or []:
        label, sep, url = item.partition(",")
        if sep:
            urls[label.strip().lower()] = url.strip()
    for key in ("homepage", "repository", "source", "documentation"):
        if urls.get(key):
            return urls[key]
    return (dist.metadata.get("Home-page") or "").strip()


def run(root: Path, report=None) -> int:
    """扫描 Python 依赖: 核对声明与源码 import, 并把许可证文本归档到 third_party/licenses/python/

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    """
    if Report is not None and report is None:
        report = Report()

    def issue(text: str) -> None:
        """登记一条待办; 未提供收集器时静默跳过

        :param text: 待办整句
        """
        if report is not None:
            report.add_issue(text)

    declared = declared_dependencies(root)
    build_requires = _build_requirements(_read_pyproject(root))
    # 声明面: 本机没装、取不到元数据的依赖也要算进来, 归档收敛按它判定「依赖是否还在」
    if report is not None:
        report.declare("python", declared)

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
        license_type = _metadata_license(dist)
        target = root / "third_party" / "licenses" / "python" / f"{name}-{version}"
        files = _locate_license_files(dist)
        texts: list = []
        if files:
            texts = read_texts(files)
        else:
            # dist-info 无许可证文件 (上游分发物未随附): 归档目录已有文本就沿用;
            # 否则按元数据声明的 SPDX 类型取官方文本补录
            existing = sorted(p for p in target.glob("*") if p.is_file()) if target.is_dir() else []
            if existing:
                texts = read_texts(existing)
                manual += 1
                print(f"- {name} {version} — [归档目录已有人工补录文本放行]")
            else:
                spdx, text = fetch_spdx_text(license_type)
                if not text:
                    missing.append(f"{name} {version}（dist-info 无 LICENSE/COPYING/NOTICE 文件）")
                    print(f"- {name} {version} — [dist-info 缺许可证文件]")
                    continue
                target.mkdir(parents=True, exist_ok=True)
                (target / f"SPDX-{spdx}.txt").write_text(
                    text, encoding="utf-8", newline="\n"
                )
                texts = [text]
                archived += 1
                print(f"- {name} {version} — [按 SPDX 官方 {spdx} 文本补取]")
        if report is not None and Component is not None:
            report.add_component(Component(
                "python", name, version, license_type,
                archived=True,
                copyright=copyright_notice(texts),
                homepage=_metadata_homepage(dist),
            ))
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
    undeclared = scan_third_party_imports(root, set(declared), set(build_requires))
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
    # 缺失项只进待办: 已确定组件照常入表, 不能因个别组件缺文本就把整段表格作废
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/python.py
    sys.exit(run(Path.cwd()))
