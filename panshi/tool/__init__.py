# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工具领域: 与仓库基础设施打交道的工程任务.

目录名单数 `tool`, 因为它是一个**领域层**而不是"一堆工具"的集合名: 领域下按模块/功能分层
(`git/issue`、`publish`), 以及 `license`(其下 `header` 写头与 `audit` 审计)、`vscode_sync`、
`profile`(火焰图与 PGO)、`md2pdf`(文档转 PDF) 四个工具子包与单文件工具 `run_module.py`。复数既不合 Python 的包命名
习惯, 也会让 CLI 的段位对不上 ——
命令 `labs-tool-publish` 里的 `tool` 段, 在路径里应当能找到对应的这一层。

放 `panshi` 下而非顶层: 顶层包名过于通用, 随 wheel 装到 site-packages 会与其它发行版撞名;
挂在 `panshi` 下既有归属, 又不必为工具单独占一个顶层包。

`iter_tool_names()` 列出的是本层全部子包(含 `git`、`publish`), 它们不一定都带 `__main__.py`。
"""

from __future__ import annotations

from ._index import iter_tool_names

__all__ = ["iter_tool_names"]
