# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.project_meta — 从标准项目配置提取项目名/版权/许可证信息.

header 不内置默认许可证: 许可证必须能从项目配置里真实读到, 想当然按某个
协议写头会把头写错, SPDX 必须真实可溯。对多语言单仓
(monolib), 各语言的标准项目配置携带各自的 license 元数据, 按固定顺序检索
仓库根 (git 根) 的标准配置, 取第一处能提供 SPDX 表达式的文件:

1. ``pyproject.toml`` (python): ``[project].license`` 的 PEP 639 SPDX 表达式
   (字符串或 ``{ expression = ... }``); 持有人取 ``[project].authors[0]``;
   项目名取 ``[project].name``;
2. ``Cargo.toml`` (rust): ``[package].license`` / ``[workspace.package].license``
   (SPDX 表达式字符串); 持有人取 ``[package].authors[0]``; 项目名取
   ``[package].name``;
3. ``pom.xml`` (java): ``<licenses><license>`` 名称映射为 SPDX id; 持有人取
   ``<developers><developer>[0]``; 项目名取 ``<artifactId>``。

``{ file = ... }`` / ``{ text = ... }`` 等 PEP 621 旧写法无法给出 SPDX 表达式,
视为该配置未提供必要信息, 交由顺序中的下一文件继续; 全部标准配置均无 SPDX
时由 :mod:`core` 报错退出。三类标准配置全不存在 (纯 c++ / 纯 go 项目) 时,
元数据才必须由仓库根 ``license-header.toml`` 的 ``[copyright]`` / ``[license]`` 段提供
(该文件的 ``[ignore]`` 段与此无关, 始终生效, 故文件常只含忽略清单)。

各函数返回 :class:`MetaSource`: 携带提取结果与缺失原因, 供 core 组装提示语。
"""

from __future__ import annotations

import re
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

# 标准项目配置的检索顺序: python → rust → java; 每项为 (文件名, 解析函数)
STANDARD_CONFIGS = (
    ("pyproject.toml", "pyproject_meta"),
    ("Cargo.toml", "cargo_meta"),
    ("pom.xml", "pom_meta"),
)

# 仓库根配置文件: 两段互不依赖的用途 —— [ignore].paths 始终生效 (忽略清单);
# [copyright] / [license] 仅在三类标准配置都提供不了 SPDX 时兜底, 故该文件常常只写 [ignore]
CONFIG_FILENAME = "license-header.toml"

# 各配置缺失必要信息时的"怎么配置"示例 (供 core 报错提示; 字段为配置文件名)
CONFIG_HINTS: Dict[str, str] = {
    "pyproject.toml": (
        "pyproject.toml 补全示例 ([project] 内):\n"
        '    license = "MIT"    # SPDX 表达式 (PEP 639)\n'
        '    license-files = ["LICENSE"]  # 收录许可证文本文件\n'
        '    authors = [{ name = "Quant1X", email = "name@example.com" }]\n'
        "            # 版权持有人 (copyright 模板必填)\n"
    ),
    "Cargo.toml": (
        "Cargo.toml 补全示例 ([package] 内; 整仓共用时写 [workspace.package]):\n"
        '    license = "MIT"          # SPDX 表达式\n'
        '    authors = ["Quant1X <name@example.com>"]\n'
    ),
    "pom.xml": (
        "pom.xml 补全示例 (<project> 内):\n"
        "    <licenses><license><name>MIT</name></license></licenses>\n"
        "    <developers><developer>\n"
        "      <name>Quant1X</name><email>name@example.com</email>\n"
        "    </developer></developers>\n"
    ),
    CONFIG_FILENAME: (
        f"{CONFIG_FILENAME} 示例 (仓库根新建该文件):\n"
        "    [copyright]\n"
        '    holder = "Quant1X <name@example.com>"  # 版权持有人 (标准配置全无时必填)\n'
        "    # prefix = \"Copyright (C)\"             # 可选, 默认即此\n"
        "    [license]\n"
        '    spdx = "MIT"                 # SPDX 表达式 (同上)\n'
        "    # [ignore] 段与上面两段无关, 可单独存在:\n"
        '    # [ignore]\n'
        "    # paths = [\"mpr/3rd/**\"]\n"
    ),
}

# pom <licenses><name>: 常见许可证名 → SPDX id (Maven Central 惯用全名)
POM_LICENSE_NAMES = {
    # MIT
    "MIT": "MIT",
    "MIT License": "MIT",
    "The MIT License": "MIT",
    # Apache 2.0
    "Apache-2.0": "Apache-2.0",
    "Apache License 2.0": "Apache-2.0",
    "Apache License, Version 2.0": "Apache-2.0",
    "Apache Software License, Version 2.0": "Apache-2.0",
    "The Apache Software License, Version 2.0": "Apache-2.0",
    # BSD
    "BSD-2-Clause": "BSD-2-Clause",
    "BSD 2-Clause License": "BSD-2-Clause",
    "The BSD 2-Clause License": "BSD-2-Clause",
    "BSD-3-Clause": "BSD-3-Clause",
    "BSD 3-Clause License": "BSD-3-Clause",
    "The BSD 3-Clause License": "BSD-3-Clause",
    # GPL / AGPL / LGPL
    "GPL-2.0-only": "GPL-2.0-only",
    "GNU General Public License v2.0": "GPL-2.0-only",
    "GPL-3.0-only": "GPL-3.0-only",
    "GNU General Public License v3.0": "GPL-3.0-only",
    "GNU General Public License, version 3": "GPL-3.0-only",
    "AGPL-3.0-only": "AGPL-3.0-only",
    "GNU Affero General Public License v3.0": "AGPL-3.0-only",
    "LGPL-3.0-only": "LGPL-3.0-only",
    "GNU Lesser General Public License v3.0": "LGPL-3.0-only",
    # MPL / EPL / 公共领域
    "MPL-2.0": "MPL-2.0",
    "Mozilla Public License 2.0": "MPL-2.0",
    "Mozilla Public License Version 2.0": "MPL-2.0",
    "EPL-2.0": "EPL-2.0",
    "Eclipse Public License 2.0": "EPL-2.0",
    "Eclipse Public License - v 2.0": "EPL-2.0",
    "Unlicense": "Unlicense",
    "The Unlicense": "Unlicense",
    "0BSD": "0BSD",
    "CC0-1.0": "CC0-1.0",
    "CC0 1.0 Universal": "CC0-1.0",
}

# 名称形似 SPDX id (无空格) 但其实是许可证全名/自然语言的关键词: 命中即不直用
_POM_FULLNAME_WORDS = re.compile(
    r"(?i)license|version|the\b|software|general|public|creative|commons"
    r"|attribution|mozilla|eclipse|unlicense"
)

# 无空格且非全名 → 视为 SPDX id 直用
_POM_SPDX_LIKE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+\-]*$")


@dataclass(frozen=True)
class MetaSource:
    """标准配置文件的一次解析结果.

    ``spdx`` 提取到 SPDX 表达式时非 None (此后不再检索后续文件); 否则
    ``note`` 说明为何未提供 (缺字段 / file 式 license / 名称无法映射等),
    供 core 在报错提示中逐文件列出。

    :param path: 配置文件路径
    :param spdx: SPDX 表达式; 未提供时为 `None`
    :param holder: 版权持有人 `Name <email>`; 未提供时为 `None`
    :param note: 未提供 SPDX 的原因说明
    :param name: 项目名; 未提供时为 `None`
    """

    path: Path
    spdx: str | None
    holder: str | None
    note: str = ""
    name: str | None = None

    @property
    def filename(self) -> str:
        """配置文件名(不含目录), 用于报错提示

        :return: 文件名
        """
        return self.path.name


def _read_toml(path: Path):
    """读 TOML 并做防御性结构检查; 失败返回 None (原因并入调用方 note).

    :param path: TOML 文件路径
    :return: 顶层表; 读不了或顶层不是表时返回 `None`
    """
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return data if isinstance(data, dict) else None


def ignore_paths(path: Path) -> Tuple[str, ...]:
    """读取配置里的忽略清单 (``[ignore].paths``); 文件缺失或未声明时为空.

    与 ``[copyright]`` / ``[license]`` 的兜底角色无关: 只要配置文件存在就读, 用于把
    vendor 进来的第三方源码排除在写头与 ``--check`` 之外。路径统一成正斜杠并去掉前导
    ``./`` / ``/`` (模式本来就锚定仓库根), 保持配置顺序。

    :param path: ``license-header.toml`` 路径
    :return: 忽略模式元组
    """
    data = _read_toml(path) or {}
    section = data.get("ignore") or {}
    items = section.get("paths") or []
    patterns: List[str] = []
    for item in items if isinstance(items, list) else []:
        text = str(item).strip().replace("\\", "/")
        while text.startswith("./"):
            text = text[2:]
        text = text.lstrip("/")
        if text:
            patterns.append(text)
    return tuple(patterns)


def _field_text(value) -> str | None:
    """取配置里的字符串字段值; 非字符串或全空白时为 None.

    :param value: TOML / XML 里读到的字段值
    :return: 去空白后的文本; 取不到时为 `None`
    """
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _holder_from(entries: list | None) -> str | None:
    """从作者/开发者条目列表 (dict 或 str) 取最完整的持有人 'Name <email>'.

    优先取首个带 email 的条目 (email 是必要信息, 与 README 目标头示例
    ``Quant1X <wangfengxy@sina.cn>`` 一致); 全部无 email 时才回退首个 name-only。
    PEP 621 打包常把 name-only 与 name+email 分两条声明 (分别映射 Author 与
    Author-email, 见仓库 pyproject.toml), 故不能机械取 authors[0]。

    :param entries: 作者/开发者条目列表
    :return: `Name <email>` 或 `Name`; 取不到时为 `None`
    """
    fallback: str | None = None
    for ent in entries or []:
        if isinstance(ent, str):
            if ent.strip():
                fallback = fallback or ent.strip()
        elif isinstance(ent, dict):
            name = ent.get("name")
            if not (isinstance(name, str) and name.strip()):
                continue
            email = ent.get("email")
            if isinstance(email, str) and email.strip():
                return f"{name.strip()} <{email.strip()}>"
            fallback = fallback or name.strip()
    return fallback


def pyproject_meta(path: Path) -> MetaSource:
    """python: [project].license (PEP 639 表达式) / [project].authors[0].

    :param path: pyproject.toml 路径
    :return: 解析结果
    """
    data = _read_toml(path)
    if data is None:
        return MetaSource(path, None, None, "TOML 解析失败或顶层非表")
    proj = data.get("project")
    if not isinstance(proj, dict):
        return MetaSource(path, None, None, "缺少 [project] 表")

    spdx: str | None = None
    note = "缺少 [project].license 字段"
    lic = proj.get("license")
    if isinstance(lic, str):  # PEP 639: 字符串即 SPDX 表达式
        if lic.strip():
            spdx = lic.strip()
        else:
            note = "license 字段为空"
    elif isinstance(lic, dict):
        expr = lic.get("expression")
        if isinstance(expr, str) and expr.strip():
            spdx = expr.strip()
        else:
            note = "license 为 {file=...}/{text=...} 形式, 不含 SPDX 表达式"
    return MetaSource(path, spdx, _holder_from(proj.get("authors")), note, _field_text(proj.get("name")))


def cargo_meta(path: Path) -> MetaSource:
    """rust: [package].license 或 [workspace.package].license; authors[0].

    :param path: Cargo.toml 路径
    :return: 解析结果
    """
    data = _read_toml(path)
    if data is None:
        return MetaSource(path, None, None, "TOML 解析失败或顶层非表")
    pkg = data.get("package")
    if not isinstance(pkg, dict):
        return MetaSource(path, None, None, "缺少 [package] 表")

    spdx: str | None = None
    note = "缺少 [package].license 字段"
    lic = pkg.get("license")
    if isinstance(lic, str):
        spdx = lic.strip() or None
        if spdx is None:
            note = "license 字段为空"
    elif isinstance(lic, dict) and lic.get("workspace") is True:
        ws = data.get("workspace")
        ws_pkg = ws.get("package") if isinstance(ws, dict) else None
        ws_lic = ws_pkg.get("license") if isinstance(ws_pkg, dict) else None
        if isinstance(ws_lic, str) and ws_lic.strip():
            spdx = ws_lic.strip()
        else:
            note = "license.workspace=true 但 [workspace.package] 未提供 license"
    else:
        note = "license 字段缺失或非 SPDX 表达式字符串"

    holder: str | None = None
    authors = pkg.get("authors")
    if isinstance(authors, list):
        holder = _holder_from(authors)
    elif isinstance(authors, dict) and authors.get("workspace") is True:
        # Cargo workspace 继承: [package].authors.workspace = true
        ws = data.get("workspace")
        ws_pkg = ws.get("package") if isinstance(ws, dict) else None
        if isinstance(ws_pkg, dict):
            holder = _holder_from(ws_pkg.get("authors"))
    return MetaSource(path, spdx, holder, note, _field_text(pkg.get("name")))


def _pom_name_to_spdx(name: str) -> str | None:
    """pom <name>: 先查常见名映射表, 再接受形似 SPDX id 且非全名的直写.

    :param name: `<licenses><license><name>` 的文本
    :return: 对应的 SPDX id; 无法映射时为 `None`
    """
    if not name:
        return None
    if name in POM_LICENSE_NAMES:
        return POM_LICENSE_NAMES[name]
    if _POM_SPDX_LIKE.match(name) and not _POM_FULLNAME_WORDS.search(name):
        return name
    return None


def _pom_children(path: Path, root_el) -> MetaSource:
    """按根元素命名空间解析 pom 子元素; 无命名空间的文档同样兼容.

    :param path: pom.xml 路径
    :param root_el: 已解析的根元素
    :return: 解析结果
    """
    # Maven POM 默认命名空间: http://maven.apache.org/POM/4.0.0
    ns = root_el.tag[: root_el.tag.find("}") + 1] if root_el.tag.startswith("{") else ""

    def qname(tag: str) -> str:
        """按根元素命名空间拼接标签名; 文档无命名空间时原样返回

        :param tag: 标签名
        :return: 带命名空间前缀的标签名
        """
        return f"{ns}{tag}" if ns else tag

    spdx: str | None = None
    note = "缺少 <licenses><license> 声明"
    lic_tags = root_el.findall(f"./{qname('licenses')}/{qname('license')}")
    for lic in lic_tags:
        sid = _pom_name_to_spdx((lic.findtext(qname("name")) or "").strip())
        if sid:
            spdx = sid
            break
    if spdx is None and lic_tags:
        note = "<licenses><license><name> 无法映射为 SPDX id"

    holder: str | None = None
    for dev in root_el.findall(f"./{qname('developers')}/{qname('developer')}"):
        name = (dev.findtext(qname("name")) or "").strip()
        email = (dev.findtext(qname("email")) or "").strip()
        if name:
            holder = f"{name} <{email}>" if email else name
            break
    return MetaSource(path, spdx, holder, note, _field_text(root_el.findtext(qname("artifactId"))))


def pom_meta(path: Path) -> MetaSource:
    """java: <licenses><license><name> 映射 SPDX; <developers><developer>[0].

    :param path: pom.xml 路径
    :return: 解析结果
    """
    try:
        root_el = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return MetaSource(path, None, None, "XML 解析失败")
    return _pom_children(path, root_el)
