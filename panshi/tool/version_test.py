# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool 各入口的 `-V` / `--version` 用例."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from typing import Callable
from unittest import mock

from panshi import __version__
from panshi.tool import run_module
from panshi.tool.git.issue.__main__ import main as issue_main
from panshi.tool.git.pr.__main__ import main as pr_main
from panshi.tool.license.audit.cli import main as audit_main
from panshi.tool.license.audit.fetch import main as fetch_main
from panshi.tool.license.header.cli import main as header_main
from panshi.tool.profile.cli import main as profile_main
from panshi.tool.publish.__main__ import main as publish_main
from panshi.tool.vscode_sync.cli import main as vscode_sync_main

# (版本行里的命令名, 入口); run_module 读 sys.argv, 单独测
_ENTRIES: tuple[tuple[str, Callable[[list[str] | None], object]], ...] = (
    ("labs-git-issue", issue_main),
    ("labs-git-pr", pr_main),
    ("labs-tool-publish", publish_main),
    ("labs-license-header", header_main),
    ("labs-license-audit", audit_main),
    ("python -m panshi.tool.license.audit.fetch", fetch_main),
    ("labs-vscode-sync", vscode_sync_main),
    ("labs-profile", profile_main),
)


class ToolVersionTest(unittest.TestCase):
    """版本号来源与各入口的 `-V` 输出."""

    def _run(self, entry: Callable[..., object], *args: str) -> str:
        """跑一次入口, 断言以 0 退出, 返回标准输出

        :param entry: 入口函数
        :param args: 传给入口的命令行参数
        :return: 去掉首尾空白的标准输出
        """
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            entry(list(args))
        self.assertEqual(ctx.exception.code, 0)
        return out.getvalue().strip()

    def test_package_version_is_set(self):
        """**用例**: `panshi.__version__` 非空 (构建/安装时由 setuptools_scm 写入)"""
        self.assertTrue(__version__)

    def test_entries_print_version(self):
        """**用例**: 各入口 `-V` 输出「命令名 版本号」"""
        for prog, entry in _ENTRIES:
            with self.subTest(prog=prog):
                self.assertEqual(self._run(entry, "-V"), f"{prog} {__version__}")

    def test_long_flag_matches_short(self):
        """**用例**: `--version` 与 `-V` 输出相同"""
        self.assertEqual(self._run(audit_main, "-V"), self._run(audit_main, "--version"))

    def test_run_module_prints_version(self):
        """**用例**: `labs-run-module -V` 输出版本号并退出 0"""
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["labs-run-module", "-V"]), \
                contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            run_module.main()
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"labs-run-module {__version__}")


if __name__ == "__main__":
    unittest.main()
