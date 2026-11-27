# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""扫描结果容器（panshi.tool.license.audit 内部数据结构）.

各语言 handler 扫描时把「组件记录」与「待人工处理项」登记到 :class:`Report`;
cli 收尾时:
  1. 把组件记录交给 notices.py 刷新 THIRD-PARTY-NOTICES.md 的机器区段;
  2. 把全部待办项交给 todo.py 落到仓库根 THIRD-PARTY-TODO.md (有待办则退出码 1)。

组件记录 (Component) 承载扫描可确定的字段 (语言/组件名/版本/许可证表达式/依赖
角色); Go 侧还带上从许可证正文提取的版权行与 pkg.go.dev 模块页地址。notices.py
渲染时优先继承旧文件的人工值, 旧值缺失 (或上次就是本工具自动填的) 时使用扫描值,
仍无法确定的才产生待办, 绝不编造。

同一第三方库 (同语言同名) 在依赖图里可能同时存在多个版本, 声明与归档只需覆盖
最新版本: 登记时按 :func:`version_key` 取最高版本, 旧版本记录就地淘汰;
:func:`latest_components` / :func:`latest_index` 供 handler 在归档前做同一取舍。
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Tuple

# 版本号的数字段与字母段切分
_VERSION_TOKEN = re.compile(r"\d+|[A-Za-z]+")

# 组件在依赖图中的角色 (仅 rust 区分; 其余语言 None)
DIRECT = "direct"        # 直接依赖 (Cargo.toml [dependencies])
DEV = "dev"              # dev 依赖 (仅测试/构建期, 随 crate 打包可不含)
TRANSITIVE = ""          # 传递依赖 (默认)


def version_key(version: str) -> Tuple[Tuple[int, ...], int, Tuple[str, ...]]:
    """版本号排序键: 数字段按数值比, 带字母后缀的视为预发布

    切分规则: 去掉前导 ``v`` 后按数字段 / 字母段交替切分, 开头的连续数字段为主
    版本(``1.10.0`` 的 10 大于 ``1.9.0`` 的 9), 其后各段为后缀; 有后缀的排在
    同号无后缀之前(``1.0.0rc1`` 低于 ``1.0.0``)。空版本号排在最前, 即视为最旧。

    :param version: 版本号原文
    :return: 可直接比较的排序键
    """
    text = (version or "").strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    numbers: List[int] = []
    suffix: List[str] = []
    for token in _VERSION_TOKEN.findall(text):
        if not suffix and token.isdigit():
            numbers.append(int(token))
        else:
            suffix.append(token.lower())
    return tuple(numbers), 0 if suffix else 1, tuple(suffix)


def latest_index(names_versions: Iterable[Tuple[str, str]]) -> Dict[str, str]:
    """一组 (名字, 版本) 里每个名字的最高版本

    :param names_versions: (名字, 版本) 序列
    :return: 名字到最高版本的映射, 按名字首次出现保序
    """
    best: Dict[str, str] = {}
    for name, version in names_versions:
        if name not in best or version_key(version) > version_key(best[name]):
            best[name] = version
    return best


class Component:
    """一条第三方组件记录 (扫描元数据可确定字段).

    字段:
      lang:     语言键 (handlers.SUPPORTED_LANGUAGES 之一);
      name:     组件名 (cpp=conan 包名, rust=crate 名, go=模块路径,
                python=发行名, java=artifactId);
      version:  版本字符串;
      license:  许可证表达式/类型原文 (来自工具链元数据, 可为空串表示
                「元数据未标注」——将由渲染/待办逻辑处理, 不静默);
      role:     依赖角色 (DIRECT / DEV / TRANSITIVE), 仅 rust 有意义;
      archived: 许可证文本已归档 (本机缓存导出或既有人工补录目录放行);
      checksum: 组件完整性哈希原文 (rust 取自 Cargo.lock checksum, 即
                crates.io 发布的 sha256; 其他语言无则为空串);
      copyright: 从许可证正文提取的版权行 (模板占位与折行噪声已剔除);
      homepage:  组件主页 (go 取 pkg.go.dev 模块页, python 取 Project-URL,
                cpp/java 取配方或 POM 的 url)。
    """

    __slots__ = (
        "lang", "name", "version", "license", "role", "archived", "checksum",
        "copyright", "homepage",
    )

    def __init__(
        self,
        lang: str,
        name: str,
        version: str,
        license: str = "",
        role: str = TRANSITIVE,
        archived: bool = True,
        checksum: str = "",
        copyright: str = "",
        homepage: str = "",
    ) -> None:
        """**记一条组件**: 扫描元数据里能确定的字段

        :param lang: 语言键(handlers.SUPPORTED_LANGUAGES 之一)
        :param name: 组件名
        :param version: 版本字符串
        :param license: 许可证表达式原文; 空串表示元数据未标注
        :param role: 依赖角色(DIRECT / DEV / TRANSITIVE), 仅 rust 有意义
        :param archived: 许可证文本是否已归档
        :param checksum: 组件完整性哈希原文; 无则为空串
        :param copyright: 从许可证正文提取的版权行; 无则为空串
        :param homepage: 组件主页; 无则为空串
        """
        self.lang = lang
        self.name = name
        self.version = version
        self.license = license
        self.role = role
        self.archived = archived
        self.checksum = checksum
        self.copyright = copyright
        self.homepage = homepage

    @property
    def key(self) -> str:
        """组件唯一键 (同语言同名视为同一个库, 只保留最新版本)。

        :return: 去重用的键
        """
        return f"{self.lang}\x00{self.name}"

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        """调试用的可读形式

        :return: `Component(...)` 文本
        """
        return (
            f"Component({self.lang}, {self.name}, {self.version}, "
            f"license={self.license!r}, role={self.role!r}, archived={self.archived})"
        )


def latest_components(components: Iterable[Component]) -> List[Component]:
    """同一语言同一库只留版本最高的一条 (保序)

    :param components: 扫描得到的组件序列
    :return: 去重后的组件列表, 按首次出现保序
    """
    kept: Dict[str, Component] = {}
    order: List[str] = []
    for comp in components:
        current = kept.get(comp.key)
        if current is None:
            kept[comp.key] = comp
            order.append(comp.key)
        elif version_key(comp.version) > version_key(current.version):
            kept[comp.key] = comp
    return [kept[key] for key in order]


class Report:
    """一次审计会话的扫描结果汇总."""

    def __init__(self) -> None:
        """**建会话**: 空的组件表、声明名表、待办表与状态位
        """
        self.components: List[Component] = []
        self.issues: List[str] = []          # 待办项: 中文整句, 描述动作
        self._latest: Dict[str, Component] = {}  # 组件键 -> 本次保留的最新版本记录
        self._issue_seen: set = set()        # 待办去重
        self._declared: Dict[str, set] = {}  # 语言 -> 声明面组件名 (含未取到元数据的)
        self.ok: dict = {}                   # 语言 -> 本次扫描是否成功 (用于渲染)
        self.rendered_sections: set = set()  # 已刷新的 md 区段 (供提示)

    # ---- 组件 ----

    def add_component(self, comp: Component) -> None:
        """登记一条组件; 同语言同名只保留版本号最高的一条

        依赖图里同一库的多个版本只留最新: 首次登记的记录占位, 后续出现更高
        版本时就地替换, 更低版本直接丢弃。

        :param comp: 组件记录
        """
        current = self._latest.get(comp.key)
        if current is None:
            self._latest[comp.key] = comp
            self.components.append(comp)
            return
        if version_key(comp.version) > version_key(current.version):
            self._latest[comp.key] = comp
            self.components[self.components.index(current)] = comp

    def components_by(self, lang: str) -> List[Component]:
        """某语言的组件列表

        :param lang: 语言键
        :return: 该语言的组件列表(按登记顺序)
        """
        return [c for c in self.components if c.lang == lang]

    # ---- 声明面 ----

    def declare(self, lang: str, names: Iterable[str]) -> None:
        """登记本次**声明面**的组件名 (清单里写了什么, 与是否扫到元数据无关)

        归档收敛按声明面判定「依赖是否还在」: 声明的库即使本机未安装、取不到版本,
        它的归档也不该被当成残留删除。

        :param lang: 语言键
        :param names: 组件名
        """
        self._declared.setdefault(lang, set()).update(n for n in names if n)

    def declared_by(self, lang: str) -> set:
        """某语言本次的声明面组件名集合

        :param lang: 语言键
        :return: 声明名集合; 未登记时为空集
        """
        return set(self._declared.get(lang, ()))

    # ---- 待办 ----

    def add_issue(self, text: str) -> None:
        """登记一条待人工处理项; 同文重复登记只留第一条

        :param text: 待办整句(中文, 描述要做什么)
        """
        if text in self._issue_seen:
            return
        self._issue_seen.add(text)
        self.issues.append(text)

    # ---- 语言成功状态 ----

    def mark_ok(self, lang: str, ok: bool) -> None:
        """记录某语言本次是否扫描成功; 失败语言的 md 区段保持原样不刷新。

        :param lang: 语言键
        :param ok: 本次是否成功
        """
        self.ok[lang] = ok


__all__ = [
    "Component",
    "Report",
    "DIRECT",
    "DEV",
    "TRANSITIVE",
    "latest_components",
    "latest_index",
    "version_key",
]
