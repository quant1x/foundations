# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""扫描结果容器（panshi.tool.license_audit 内部数据结构）.

各语言 handler 扫描时把「组件记录」与「待人工处理项」登记到 :class:`Report`;
cli 收尾时:
  1. 把组件记录交给 notices.py 刷新 THIRD-PARTY-NOTICES.md 的机器区段;
  2. 把全部待办项交给 todo.py 落到仓库根 THIRD-PARTY-TODO.md (有待办则退出码 1)。

组件记录 (Component) 只承载扫描元数据可确定的字段 (语言/组件名/版本/许可证
表达式/直接依赖标记); 「版权/主页」等人工信息不在扫描结果内, 由 notices.py
渲染时从既有 THIRD-PARTY-NOTICES.md 继承, 无法继承的新增项才会产生待办,
绝不由本模块编造。
"""

from __future__ import annotations

from typing import List

# 组件在依赖图中的角色 (仅 rust 区分; 其余语言 None)
DIRECT = "direct"        # 直接依赖 (Cargo.toml [dependencies])
DEV = "dev"              # dev 依赖 (仅测试/构建期, 随 crate 打包可不含)
TRANSITIVE = ""          # 传递依赖 (默认)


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
                crates.io 发布的 sha256; 其他语言无则为空串)。
    """

    __slots__ = ("lang", "name", "version", "license", "role", "archived", "checksum")

    def __init__(
        self,
        lang: str,
        name: str,
        version: str,
        license: str = "",
        role: str = TRANSITIVE,
        archived: bool = True,
        checksum: str = "",
    ) -> None:
        """**记一条组件**: 扫描元数据里能确定的字段

        :param lang: 语言键(handlers.SUPPORTED_LANGUAGES 之一)
        :param name: 组件名
        :param version: 版本字符串
        :param license: 许可证表达式原文; 空串表示元数据未标注
        :param role: 依赖角色(DIRECT / DEV / TRANSITIVE), 仅 rust 有意义
        :param archived: 许可证文本是否已归档
        :param checksum: 组件完整性哈希原文; 无则为空串
        """
        self.lang = lang
        self.name = name
        self.version = version
        self.license = license
        self.role = role
        self.archived = archived
        self.checksum = checksum

    @property
    def key(self) -> str:
        """组件唯一键 (同语言内 name+version; 同名多版本 crate 同时存在)。

        :return: 去重用的键
        """
        return f"{self.lang}\x00{self.name}\x00{self.version}"

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        """调试用的可读形式

        :return: `Component(...)` 文本
        """
        return (
            f"Component({self.lang}, {self.name}, {self.version}, "
            f"license={self.license!r}, role={self.role!r}, archived={self.archived})"
        )


class Report:
    """一次审计会话的扫描结果汇总."""

    def __init__(self) -> None:
        """**建会话**: 空的组件表、待办表与状态位
        """
        self.components: List[Component] = []
        self.issues: List[str] = []          # 待办项: 中文整句, 描述动作
        self._seen: set = set()              # 组件去重
        self._issue_seen: set = set()        # 待办去重
        self.ok: dict = {}                   # 语言 -> 本次扫描是否成功 (用于渲染)
        self.rendered_sections: set = set()  # 已刷新的 md 区段 (供提示)

    # ---- 组件 ----

    def add_component(self, comp: Component) -> None:
        """登记一条组件; 同键(同语言同名同版本)重复登记只留第一条

        :param comp: 组件记录
        """
        if comp.key in self._seen:
            return
        self._seen.add(comp.key)
        self.components.append(comp)

    def components_by(self, lang: str) -> List[Component]:
        """某语言的组件列表

        :param lang: 语言键
        :return: 该语言的组件列表(按登记顺序)
        """
        return [c for c in self.components if c.lang == lang]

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


__all__ = ["Component", "Report", "DIRECT", "DEV", "TRANSITIVE"]
