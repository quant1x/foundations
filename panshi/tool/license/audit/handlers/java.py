# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Java（pom.xml 声明依赖）第三方依赖的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``):

    python -m panshi.tool.license.audit java      # 从仓库根执行

行为:
  1. 解析仓库根 pom.xml 的 <dependencies>, 展开 Maven property 引用
     (``${...}`` 从 <properties> 取值), 得到声明依赖
     (groupId/artifactId/version/scope);
  2. 依赖角色按源码引用证据推定 (Java 顶层包与 maven artifactId 无一一对应,
     无法像 python/rust 那样直接比对声明, 故以 import 证据为准):
     - scope 为 test/provided, 或仅被测试/基准目录引用 → dev 依赖
       (仅测试/基准使用, 不随 jar 分发的运行时);
     - 其余被主代码引用 → 运行时 (direct) 依赖, 随 jar 分发须声明;
     - 主代码 / 测试代码目录按根目录里实际含 .java 的目录推导,
       项目内包前缀按源码 package 声明推导, 换布局不必改常量;
  3. 对每个声明依赖 (含 dev), 从本机 m2 仓库 (~/.m2/repository) 定位该
     artifact 的 jar, 提取其中的 LICENSE/COPYING/NOTICE 条目到
     third_party/licenses/java/<artifactId>-<version>/, 一并打印组件行
     (供 THIRD-PARTY-NOTICES.md 引用); jar 内无许可证文本时按 POM
     <licenses> 取 SPDX 官方文本补齐, 版权行取正文、主页取 POM <url>;
  4. 扫描 Java 源码的 import 语句, 剔除 JDK 内置包与项目内包: 主代码引用的
     第三方包若未声明须补 pom.xml <dependencies>, 测试代码引用的若未声明须补
     测试依赖; vendor 引入的第三方源码整枝跳过。

说明: Java 主代码 (distributed/id/) 仅 import JDK 内置包, 主发行物 jar
运行时零第三方依赖; junit-jupiter 与 disruptor 仅被 benchmark/micro/ 的
ringbuffer_LMAXDisruptorBenchmark 基准代码引用, 按 dev 依赖归档声明, 不随 jar 分发。
"""

import os
import re
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple
from xml.etree import ElementTree as ET

from ....vendored import is_vendored
from ..license_text import copyright_notice, fetch_spdx_text
from ..report import Component, DEV, DIRECT, Report, latest_index

LICENSE_NAME = re.compile(
    r"^(license|licence|copying|notice)([-_.].*)?$", re.IGNORECASE
)

# JDK 内置/附带包前缀: import 命中这些视为标准库, 不算第三方
_JDK_PREFIXES = (
    "java.",
    "javax.",
    "jdk.",
    "sun.",
    "com.sun.",
    "org.w3c.",
    "org.omg.",
    "org.jcp.",
    "org.ietf.",
    "netscape.",
    "apple.",
)
# 项目内包前缀: import 命中这些视为内部模块, 不算第三方
_INTERNAL_PREFIXES = ("panshi.", "base.", "runtime.", "distributed.", "tests.")
# 随发行物分发的主代码目录 (扫描运行时第三方 import 的范围)
_SCAN_DIRS = ("base", "runtime", "distributed")
# Java 测试/基准代码目录: 根目录 benchmark/ (基准套件, 如 micro/) 与 tests/
_TEST_DIRS = ("benchmark", "tests")
# 由根目录推导扫描范围时跳过的构建/依赖目录
_SKIP_ROOT_DIRS = {
    "build", "target", "temp", "node_modules", "third_party", "conan",
    "build-msvc", "build-meson", "dist",
}
# pom.xml 的 Maven 命名空间 (仅解析需要)
_NS = "http://maven.apache.org/POM/4.0.0"

# Maven POM <licenses> 常见长名 -> SPDX 简写 (md 表格许可证列);
# 未命中的保留原文, 由待办提示人工确认
_SPDX_ALIAS = {
    "Apache License, Version 2.0": "Apache-2.0",
    "The Apache Software License, Version 2.0": "Apache-2.0",
    "Eclipse Public License v2.0": "EPL-2.0",
    "MIT License": "MIT",
    "BSD 2-Clause License": "BSD-2-Clause",
    "BSD 3-Clause License": "BSD-3-Clause",
    "Mozilla Public License, Version 2.0": "MPL-2.0",
}


def _iter_java_files(root: Path, dirs: Tuple[str, ...]):
    """遍历扫描目录下的 .java 文件; vendor 引入的第三方源码整枝剪掉.

    :param root: 仓库根目录
    :param dirs: 相对仓库根的扫描目录
    :return: 源码文件路径的迭代器
    """
    for name in dirs:
        base = root / name
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not is_vendored(Path(dirpath) / d))
            for fname in sorted(filenames):
                if fname.endswith(".java"):
                    yield Path(dirpath) / fname


def _scan_layout(root: Path) -> tuple:
    """按根目录里实际含 .java 的目录推导主代码与测试代码范围

    ``tests`` / ``test`` / ``benchmark`` 归测试代码, 其余含 .java 的顶层目录归
    主代码; 一个也没有时退回 ``_SCAN_DIRS`` / ``_TEST_DIRS``。

    :param root: 仓库根目录
    :return: `(主代码目录元组, 测试代码目录元组)`
    """
    main: List[str] = []
    test: List[str] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if child.name.lower() in _SKIP_ROOT_DIRS:
            continue
        if next(child.rglob("*.java"), None) is None:
            continue
        target = test if child.name.lower() in ("tests", "test", "benchmark") else main
        target.append(child.name)
    if not main and not test:
        return _SCAN_DIRS, _TEST_DIRS
    return tuple(main), tuple(test)


def _pom_properties(pom_root: ET.Element) -> Dict[str, str]:
    """读取 pom <properties> 为 {name: value} (供 ${...} 展开)。

    :param pom_root: 已解析的 pom 根元素
    :return: 属性名到取值的映射; 无该节时为空字典
    """
    props: Dict[str, str] = {}
    node = pom_root.find(f"{{{_NS}}}properties")
    if node is None:
        return props
    for child in node:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag in ("project", "parent"):  # 安全护栏: 属性不能引用自身命名空间
            continue
        value = (child.text or "").strip()
        if value:
            props[tag] = value
    return props


def _expand_properties(text: str, props: Dict[str, str]) -> str:
    """把 ${name} 从 properties 展开; 未命中的保留原样 (待后续定位失败提示)。

    :param text: 待展开的文本
    :param props: 属性表
    :return: 展开后的文本
    """

    def repl(match: "re.Match[str]") -> str:
        """单个 ${name} 的替换回调

        :param match: 正则命中的 `${name}`
        :return: 展开值; 未命中属性时返回原文
        """
        name = match.group(1)
        return props.get(name, match.group(0))

    return re.sub(r"\$\{([^}]+)\}", repl, text)


def declared_dependencies(root: Path) -> list:
    """从 pom.xml 提取声明依赖 (含 scope, 版本 property 已展开).

    返回 [(groupId, artifactId, version, scope)] 列表, 去重保序; scope 缺省
    视为 compile。

    :param root: 仓库根目录
    :return: 声明依赖列表; 无 pom 或解析失败时为空列表
    """
    pom = root / "pom.xml"
    if not pom.is_file():
        return []
    try:
        tree = ET.parse(pom)
    except (ET.ParseError, OSError):
        return []
    pom_root = tree.getroot()
    props = _pom_properties(pom_root)
    deps_el = pom_root.find(f"{{{_NS}}}dependencies")
    if deps_el is None:
        return []

    def text(dep: ET.Element, tag: str) -> str:
        """取依赖项某个子元素去空白后的文本

        :param dep: `<dependency>` 元素
        :param tag: 子元素名
        :return: 元素文本; 元素缺失时为空串
        """
        node = dep.find(f"{{{_NS}}}{tag}")
        return (node.text or "").strip() if node is not None else ""

    seen, out = set(), []
    for dep in deps_el.findall(f"{{{_NS}}}dependency"):
        scope = _expand_properties(text(dep, "scope") or "compile", props)
        if scope not in ("compile", "runtime", "test", "provided", "system", "import"):
            continue
        group = _expand_properties(text(dep, "groupId"), props)
        artifact = _expand_properties(text(dep, "artifactId"), props)
        version = _expand_properties(text(dep, "version"), props)
        if not (group and artifact and version):
            continue
        key = (group, artifact, version, scope)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _m2_base() -> Path:
    """本机 maven 仓库根: 环境变量 MAVEN_REPO 优先, 否则 ~/.m2/repository.

    :return: maven 仓库根目录
    """
    env = os.environ.get("MAVEN_REPO")
    if env:
        return Path(env)
    return Path.home() / ".m2" / "repository"


def _artifact_dir(m2: Path, group: str, artifact: str, version: str) -> Path:
    """某 artifact 在 m2 仓库里的目录(groupId 按点拆成多级)

    :param m2: maven 仓库根
    :param group: groupId
    :param artifact: artifactId
    :param version: 版本
    :return: artifact 目录
    """
    return m2.joinpath(*group.split("."), artifact, version)


def _artifact_spdx(m2: Path, group: str, artifact: str, version: str) -> str:
    """从 m2 构件 pom 的 <licenses> 取许可证 (长名 -> SPDX 简写); 取不到返回空。

    :param m2: maven 仓库根
    :param group: groupId
    :param artifact: artifactId
    :param version: 版本
    :return: 许可证标识; 取不到时为空串
    """
    pom_file = _artifact_dir(m2, group, artifact, version) / f"{artifact}-{version}.pom"
    if not pom_file.is_file():
        return ""
    try:
        pom_root = ET.parse(pom_file).getroot()
    except (ET.ParseError, OSError):
        return ""
    names: List[str] = []
    for lic in pom_root.findall(f"{{{_NS}}}licenses/{{{_NS}}}license"):
        name = (lic.findtext(f"{{{_NS}}}name") or "").strip()
        if name:
            names.append(name)
    if not names:
        return ""
    first = names[0]
    return _SPDX_ALIAS.get(first, first)


def _artifact_homepage(m2: Path, group: str, artifact: str, version: str) -> str:
    """从 m2 构件 pom 取项目主页 (project <url> 优先, 其次 license <url>)

    :param m2: maven 仓库根
    :param group: groupId
    :param artifact: artifactId
    :param version: 版本
    :return: 主页 URL; 取不到时为空串
    """
    pom_file = _artifact_dir(m2, group, artifact, version) / f"{artifact}-{version}.pom"
    if not pom_file.is_file():
        return ""
    try:
        pom_root = ET.parse(pom_file).getroot()
    except (ET.ParseError, OSError):
        return ""
    url = (pom_root.findtext(f"{{{_NS}}}url") or "").strip()
    if url:
        return url
    for lic in pom_root.findall(f"{{{_NS}}}licenses/{{{_NS}}}license"):
        url = (lic.findtext(f"{{{_NS}}}url") or "").strip()
        if url:
            return url
    return ""


def _candidate_tops(group: str) -> set:
    """依赖 (groupId) 可能对应的 import 顶层包候选集.

    import 语句的完整包路径以 groupId 前缀开头即视为命中该依赖, 故候选 = groupId
    本身及其逐级截断 (至少保留两段, 如 org.junit.jupiter -> {org.junit.jupiter,
    org.junit}, com.lmax -> {com.lmax})。

    :param group: groupId
    :return: 候选前缀集合
    """
    parts = group.split(".")
    return {".".join(parts[: i + 1]) for i in range(len(parts) - 1, 0, -1)}


_PACKAGE_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)


def _internal_packages(root: Path, dirs: Tuple[str, ...]) -> Tuple[str, ...]:
    """从源码 package 声明推导项目内包前缀 (换仓库不必改常量)

    :param root: 仓库根目录
    :param dirs: 相对仓库根的扫描目录
    :return: 以 ``.`` 结尾的包前缀元组
    """
    names = set()
    for path in _iter_java_files(root, dirs):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = _PACKAGE_RE.search(text)
        if m:
            names.add(m.group(1) + ".")
    return tuple(sorted(names))


def _collect_import_bodies(root: Path, dirs: Tuple[str, ...],
                           internal: Tuple[str, ...] = ()) -> List[str]:
    """收集 Java 源码 import 的第三方包路径 (剔 JDK 内置与项目内), 返回完整包体。

    :param root: 仓库根目录
    :param dirs: 相对仓库根的扫描目录
    :param internal: 由源码 package 声明推导的项目内前缀
    :return: 第三方 import 的完整包路径列表
    """
    prefixes = _INTERNAL_PREFIXES + tuple(internal)
    bodies: List[str] = []
    for path in _iter_java_files(root, dirs):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("import "):
                continue
            body = line[len("import "):].rstrip(";").strip()
            if body.startswith("static "):  # import static x.y.z
                body = body[len("static "):].strip()
            if not body or any(body.startswith(p) for p in _JDK_PREFIXES):
                continue
            if any(body.startswith(p) for p in prefixes):
                continue
            bodies.append(body)
    return bodies


def _short_top(body: str) -> str:
    """import 包体的可读顶层 (取前两段, 单段原样)。

    :param body: 完整包路径
    :return: 前两段组成的短名
    """
    parts = body.split(".")
    return ".".join(parts[:2])


def _locate_license_files(m2: Path, group: str, artifact: str, version: str):
    """从 m2 仓库定位该 artifact 的 jar 并返回其内许可证条目内容.

    返回 [(显示名, bytes)]; 找不到 (未下载 / jar 内无许可证文件) 返回 []。

    :param m2: maven 仓库根
    :param group: groupId
    :param artifact: artifactId
    :param version: 版本
    :return: `(显示名, 内容)` 列表; 找不到时为空列表
    """
    base = _artifact_dir(m2, group, artifact, version)
    if not base.is_dir():
        return []
    # 先看目录内是否有明文 LICENSE 文件 (极少数手工放置)
    plain = []
    for f in sorted(base.iterdir()):
        if f.is_file() and LICENSE_NAME.match(f.name) and f.suffix.lower() != ".jar":
            try:
                plain.append((f.name, f.read_bytes()))
            except OSError:
                pass
    if plain:
        return plain

    jars = sorted(
        base.glob(f"{artifact}-{version}.jar"),
        key=lambda p: p.name.lower(),
    )
    if not jars:
        return []
    found, seen = [], set()
    with zipfile.ZipFile(jars[0]) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            leaf = name.rsplit("/", 1)[-1]
            if not LICENSE_NAME.match(leaf) or leaf in seen:
                continue
            try:
                data = zf.read(name)
            except (KeyError, zipfile.BadZipFile, OSError):
                continue
            seen.add(leaf)
            found.append((leaf, data))
    return found


def run(root: Path, report=None) -> int:
    """扫描 Java 依赖: 判定依赖角色, 并把 jar 内许可证文本归档到 third_party/licenses/java/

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
    # 声明面: pom 声明的 artifactId (归档收敛按它判定依赖是否还在)
    if report is not None:
        report.declare("java", [a for _, a, _, _ in declared])
    m2 = _m2_base()
    main_dirs, test_dirs = _scan_layout(root)
    internal = _internal_packages(root, main_dirs + test_dirs)
    main_bodies = _collect_import_bodies(root, main_dirs, internal)
    test_bodies = _collect_import_bodies(root, test_dirs, internal)

    # 每个声明依赖的候选顶层包前缀 (用于 import 命中判定)
    cands_by_dep = [(g, a, v, s, _candidate_tops(g)) for g, a, v, s in declared]
    # 同一 artifactId 的多个声明只留最新版本: 清单、归档与待办按同一份依赖收敛
    newest = latest_index((a, v) for _, a, v, _, _ in cands_by_dep)
    cands_by_dep = [d for d in cands_by_dep if newest.get(d[1]) == d[2]]

    def hits(bodies: List[str], cands: set) -> bool:
        """import 包体是否命中候选前缀

        :param bodies: import 包路径
        :param cands: 候选前缀集合
        :return: 任一命中为真
        """
        return any(b.startswith(c) for b in bodies for c in cands)

    direct = []
    dev = []
    for g, a, v, s, cands in cands_by_dep:
        if s in ("test", "provided", "system", "import"):
            dev.append((g, a, v, s, cands))
        elif hits(main_bodies, cands):
            direct.append((g, a, v, s, cands))
        else:
            dev.append((g, a, v, s, cands))

    print("### Java（pom.xml 声明依赖）组件清单\n")
    if not declared:
        print("- 无声明第三方依赖（主代码仅 import JDK 内置包，无需归档）。\n")

    def print_group(title: str, group: list) -> None:
        """打印一组依赖及其许可证标识

        :param title: 分组标题
        :param group: 该组的依赖条目
        """
        print(f"**{title}**\n")
        if not group:
            print("- 无\n")
            return
        for g, a, v, s, _ in group:
            lic = _artifact_spdx(m2, g, a, v)
            suffix = f"（{lic}）" if lic else ""
            print(f"- {g}:{a}:{v}{suffix}")
        print()

    print_group("direct（运行时，随发行物分发）", direct)
    print_group("dev/test（仅测试/基准使用，不随 jar 分发）", dev)

    missing = []
    archived = 0
    manual = 0
    print("### 归档情况（third_party/licenses/java/）\n")
    for g, a, v, s, cands in cands_by_dep:
        name = f"{a}-{v}"
        target = root / "third_party" / "licenses" / "java" / name
        lic = _artifact_spdx(m2, g, a, v)
        homepage = _artifact_homepage(m2, g, a, v)
        role = DIRECT if (g, a, v, s, cands) in direct else DEV
        files = _locate_license_files(m2, g, a, v)
        texts: List[str] = []
        archived_flag = False
        if files:
            target.mkdir(parents=True, exist_ok=True)
            for leaf, data in files:
                texts.append(data.decode("utf-8", errors="replace"))
                dst = target / leaf
                if dst.exists():
                    continue
                try:
                    dst.write_bytes(data)
                    archived += 1
                except OSError:
                    missing.append(f"{name}: 复制失败 {leaf}")
            archived_flag = True
            print(f"- {name} — 归档 {len(files)} 个文件到 third_party/licenses/java/{name}/")
        else:
            # 本地 jar 无许可证文本, 但归档目录已有文件 (人工补录/占位) -> 放行
            existing = sorted(p for p in target.glob("*") if p.is_file()) if target.is_dir() else []
            if existing:
                archived += len(existing)
                manual += 1
                texts = [p.read_text(encoding="utf-8", errors="replace") for p in existing]
                archived_flag = True
            else:
                spdx, text = fetch_spdx_text(lic)
                if text:
                    target.mkdir(parents=True, exist_ok=True)
                    (target / f"SPDX-{spdx}.txt").write_text(
                        text, encoding="utf-8", newline="\n"
                    )
                    texts = [text]
                    archived += 1
                    archived_flag = True
                    print(f"- {name} — [按 SPDX 官方 {spdx} 文本补取]")
                else:
                    missing.append(
                        f"{name}（m2 仓库无该 artifact 或 jar 内无 LICENSE/COPYING/NOTICE）"
                    )
                    print(f"- {name} — [m2 缺许可证文件]")
        if report is not None:
            report.add_component(Component(
                "java", a, v, lic, role, archived=archived_flag,
                copyright=copyright_notice(texts),
                homepage=homepage,
            ))
    if manual:
        print(f"（其中 {manual} 个组件为人工补录，本地 jar 内无许可证文本）")
    print(f"\n已归档 {archived} 个许可证文件。")

    # import 核对: 主代码引用未声明 / 测试代码引用未声明
    main_suspects = sorted(
        {b for b in main_bodies
         if not any(b.startswith(c) for _, _, _, _, cands in cands_by_dep for c in cands)}
    )
    test_suspects = sorted(
        {b for b in test_bodies
         if not any(b.startswith(c) for _, _, _, _, cands in cands_by_dep for c in cands)}
    )
    if main_suspects:
        print("\n### 疑似第三方 import（主代码引用，未在 pom.xml <dependencies> 声明）\n")
        for b in main_suspects:
            print(f"- {_short_top(b)}（import {b}; 若为运行时依赖须声明于 pom.xml）")
        issue(
            "java 主代码疑似第三方 import 未声明："
            + "、".join(_short_top(b) for b in main_suspects)
            + "（请核对 pom.xml <dependencies>）"
        )
    if test_suspects:
        print("\n### 疑似第三方 import（测试/基准代码引用，未声明测试依赖）\n")
        for b in test_suspects:
            print(f"- {_short_top(b)}（import {b}; 若为 dev/test 依赖须声明于 pom.xml）")
        issue(
            "java 测试/基准代码疑似第三方 import 未声明："
            + "、".join(_short_top(b) for b in test_suspects)
            + "（请核对 pom.xml <dependencies>）"
        )

    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
            issue(f"java：{item}")
        print("\n[注意] 许可证文件均取自本机 m2 仓库 (~/.m2/repository); 未命中者请先执行 "
              "`mvn dependency:resolve` 下载依赖后重跑; jar 内确无许可证文本者请参照"
              "上游官方文本补录到 third_party/licenses/java/<artifactId>-<version>/ 后重跑。")
    # 缺失项只进待办: 已确定组件照常入表, 不能因个别组件缺文本就把整段表格作废
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/java.py
    sys.exit(run(Path.cwd()))
