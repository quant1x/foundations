# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.audit.cli — 总入口: 统一调度各语言第三方依赖扫描与归档.

三方组件 (Python 的 pip 依赖、C++ 的 conan 依赖、Rust 的 cargo 依赖、Go 的 go
模块依赖、Java 的 maven 依赖) 的许可证声明由各语言独立工具链 (conan / cargo /
go 模块缓存 / site-packages dist-info / m2 仓库) 解析。本 CLI 按语言
统一调度 handlers 包内对应实现 (python/cpp/rust/go/java, 顺序即缺省运行顺序),
每个实现暴露 ``run(root, report)`` 并返回退出码 int。

同一第三方库的多个版本只保留最高版本: 表格、闭包、待办与归档目录都只按该版本生成,
被淘汰版本的归档目录在刷新时删除。

一次审计收尾时:
  1. 归档目录与声明版本对齐 (archive.prune_undeclared / prune_stale / check_archives):
     先删旧机器区段声明过、本次声明面已不存在的目录 (依赖移除或改名; vendored /
     人工目录不在清理范围), 再删被淘汰版本的目录, 最后校验
     「声明为已归档却缺目录 / 同一库多版本并存 / 目录版本与声明不符」并登记待办 ——
     同一语言同一库的归档只能留一个版本, 且必须与声明表中的版本一致 (扫描失败的语言
     本次不动其归档); 声明面取各 handler 登记的声明名, 与「本次扫到元数据的组件」
     不是一回事: 声明了但本机没装的库不会被当成残留删掉;
  2. 声明文件缺失时先按模板生成骨架 (notices.write_template), 再把扫描到的组件记录
     交给 notices.refresh() 刷新其机器区段 (表格/闭包列表; 人工列继承旧文件,
     新增且无法自动确定的部分登记为待办);
  3. 把全部待办 (机器无法自动确定的事项) 写入仓库根 THIRD-PARTY-TODO.md (无待办
     自动删除), 有待办则退出码为 1 —— 发布前必须清零。

默认根取当前工作目录 (仓库根执行, 与 header 一致): 安装为 panshi 包后以
``labs-license-audit <lang>...`` (console script) 或 ``python -m
panshi.tool.license.audit <lang>...`` 从仓库根执行, 两者等价。
缺省 (不带语言) 时依次运行全部已支持语言。

退出码: 0 全部指定语言成功且无待办 (机器可确定部分已全部刷新到声明文件);
1 存在待人工处理项 (缺许可证文本 / 依赖未安装 / 人工列待补) 或某语言工具链失败。

语言扫描失败 (工具链不可用 / 清单无法解析) 时其 md 区段保持原样; 只是个别组件缺
文本时区段照常刷新, 缺的行不进表、只进待办。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from mpr.base import console
from panshi import __version__

from . import archive, notices, todo
from .handlers import SUPPORTED_LANGUAGES, run_language
from .report import Report

# 归档目录按 `<name>-<version>/` 分目录的语言; go 侧以模块路径落盘 (无版本段),
# 每次扫描按包依赖重建目录并清理已移除的模块, 不参与版本收敛
_VERSIONED_ARCHIVES = ("python", "cpp", "rust", "java")

prog = "labs-license-audit"


def _title(lang: str) -> str:
    """语言区段的标题行, 右补 `=` 到固定宽度

    :param lang: 语言名
    :return: 补齐后的标题文本
    """
    return f"== {lang} ==".ljust(48, "=")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 依次跑各语言的第三方依赖扫描, 收尾刷新声明文件并落盘待办

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 全部成功且无待办, 1 有待人工处理项或某语言失败
    """
    argv_list = list(sys.argv[1:]) if argv is None else list(argv)
    console.utf8_stdio()
    parser = argparse.ArgumentParser(
        prog=prog,
        description="按语言扫描/刷新第三方依赖声明与许可证归档：自动刷新 "
        "THIRD-PARTY-NOTICES.md 机器区段，机器无法自动确定的事项写入根 "
        "THIRD-PARTY-TODO.md。缺省语言 = 全部支持语言。",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "languages",
        nargs="*",
        choices=SUPPORTED_LANGUAGES,
        help=f"要运行的语言 ({', '.join(SUPPORTED_LANGUAGES)}); 缺省为全部",
    )
    args = parser.parse_args(argv_list)

    langs = args.languages or list(SUPPORTED_LANGUAGES)
    root = Path.cwd()
    report = Report()
    failed = False
    for lang in langs:
        print(_title(lang))
        try:
            code = run_language(lang, root, report)
        except Exception as exc:  # 工具链缺失/解析失败等: 记录并继续其余语言
            print(f"[error] {lang} 运行失败: {exc}")
            code = 1
        print(f"{lang} 退出码 {code}\n")
        failed = failed or code != 0
        # 语言扫描失败时其 md 区段保持原样, 不参与本次刷新
        report.mark_ok(lang, code == 0)

    # 收尾 1: 归档目录与声明版本对齐 —— 同一语言同一库只留一个版本: 先删被淘汰
    # 版本的目录, 再校验三项 (目录缺失 / 多版本并存 / 版本不符) 并登记待办;
    # 扫描失败的语言其归档本次不动
    for lang in langs:
        if lang not in _VERSIONED_ARCHIVES or not report.ok.get(lang):
            continue
        comps = report.components_by(lang)
        archive.prune_undeclared(
            root, lang, report.declared_by(lang), notices.component_names(root, lang)
        )
        archive.prune_stale(root, lang, comps)
        for text in archive.check_archives(root, lang, comps):
            print(f"[archive] {text}")
            report.add_issue(text)

    # 收尾 2: 声明文件缺失时生成骨架, 再刷新机器区段 (人工列继承, 不确定项进待办)
    if notices.write_template(root) is not None:
        print(f"[notices] 已生成 {notices.NOTICES_FILENAME} 骨架")
        note = notices.meta_todo(root)
        if note:
            report.add_issue(note)
    notices.refresh(root, report)
    for section in sorted(report.rendered_sections):
        print(f"[notices] 已刷新 THIRD-PARTY-NOTICES.md 机器区段 {section}")

    # 收尾 3: 待办清单落盘
    todo.dump(root, report.issues)
    if report.issues:
        print(f"[todo] {len(report.issues)} 项待人工处理, 清单见仓库根 {todo.TODO_FILENAME}")
    return 1 if (failed or report.issues) else 0


if __name__ == "__main__":
    sys.exit(main())
