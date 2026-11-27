# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.audit.handlers — 各语言第三方依赖扫描实现.

子模块划分: python.py / cpp.py / rust.py / go.py / java.py 为各语言单独实现,
均暴露统一的 ``run(root, report=None) -> int`` (扫描依赖、打印 Markdown 组件清单素材
并归档许可证全文到 ``third_party/licenses/<lang>/``, 同时把结构化组件记录与
「机器无法自动确定」事项登记到 report); 本 __init__.py 仅承担
注册与统一调度 (语言名 -> 实现, 顺序即缺省运行顺序: python → c++ → rust →
go → java), 供 cli 分派。

同一库的多个版本由各实现先收敛 (report.latest_index / report.latest_components) 再归档与
登记, 因此登记到 report 的组件、归档目录与待办都指向同一个最高版本。

返回码只表示扫描能否完成: 0 = 清单已解析、组件已登记; 1 = 工具链缺失或清单解析失败。
缺许可证文本、依赖未安装、人工列待补等「机器无法自动确定」事项一律只登记待办,
不影响返回码 —— 否则个别组件缺文本会把已确定组件的整段表格一起作废。

数据来源优先取本机缓存, Go 侧缓存缺源码或许可证文件时从 pkg.go.dev 补取, 其余全程离线:
- python: 当前解释器 site-packages (依赖需已 pip install);
- cpp:    conan 缓存 (依赖需已解析 / 缓存);
- rust:   cargo registry 源码缓存 (先 cargo build / cargo fetch 即有);
- go:     本机模块缓存 (依赖需已 go mod download), 缺口时用 pkg.go.dev licenses 页;
- java:   本机 maven 仓库 ~/.m2/repository (依赖需已 mvn dependency:resolve)。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, Tuple

from ..report import Report
from . import cpp, go, java, python, rust

# 语言名 -> 实现模块 (run(root, report) -> int); 顺序即缺省运行顺序
_LANGS: Dict[str, Callable[[Path, Report | None], int]] = {
    "python": python.run,
    "cpp": cpp.run,
    "rust": rust.run,
    "go": go.run,
    "java": java.run,
}

SUPPORTED_LANGUAGES: Tuple[str, ...] = tuple(_LANGS)


def run_language(lang: str, root: Path, report: Report | None = None) -> int:
    """按语言名调用对应实现 (lang 须在 SUPPORTED_LANGUAGES 内).

    :param lang: 语言名
    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 该语言的扫描返回码(0 已完成, 1 工具链缺失或清单解析失败)
    :raises KeyError: 语言名不受支持
    """
    return _LANGS[lang](root, report)


__all__ = [
    "python",
    "cpp",
    "rust",
    "go",
    "java",
    "SUPPORTED_LANGUAGES",
    "run_language",
]
