# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/run_module 的用例: 模块路径换算与"仓库内代码优先"."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool import run_module


def _write(path: Path, text: str) -> Path:
    """在临时目录里建文件(含父目录), 返回该路径

    :param path: 目标文件路径
    :param text: 写入内容
    :return: 写入后的路径
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class ChildEnvTest(unittest.TestCase):
    """子进程环境的 PYTHONPATH 构造."""

    def test_module_root_goes_first(self):
        """**用例**: 模块基准目录插到 PYTHONPATH 首位, 其余条目顺序不变"""
        with tempfile.TemporaryDirectory() as home:
            root = os.path.join(home, "checkout")
            env = run_module._child_env(root)
            self.assertEqual(env["PYTHONPATH"].split(os.pathsep)[0], root)

    def test_existing_entry_is_not_duplicated(self):
        """**用例**: 模块基准目录已在 PYTHONPATH 里时不重复插入"""
        with tempfile.TemporaryDirectory() as home:
            root = os.path.join(home, "checkout")
            other = os.path.join(home, "other")
            with mock.patch.dict(os.environ, {"PYTHONPATH": os.pathsep.join([other, root])}):
                entries = run_module._child_env(root)["PYTHONPATH"].split(os.pathsep)
            self.assertEqual(entries.count(root), 1)
            self.assertEqual(entries[0], other)


class RunModuleTest(unittest.TestCase):
    """文件路径换算与仓库内 / 仓库外两种解析结果."""

    def test_checkout_file_maps_to_checkout_root(self):
        """**用例**: 仓库内的文件按 pyproject.toml 定位项目根并换算到包内模块路径"""
        with tempfile.TemporaryDirectory() as home:
            repo = Path(home) / "checkout"
            _write(repo / "pyproject.toml", '[project]\nname = "demo"\n')
            target = _write(repo / "demo" / "mod.py", "")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                module_path, module_root = run_module._resolve_run_target(str(target))
            self.assertEqual(module_path, "demo.mod")
            self.assertEqual(module_root, str(repo))

    def test_installed_file_maps_to_installed_tree(self):
        """**用例**: 仓库外的文件(安装副本)以所在包目录为基准, 不往上层找项目根"""
        with tempfile.TemporaryDirectory() as home:
            installed = Path(home) / "site" / "demo"
            target = _write(installed / "mod.py", "")
            with contextlib.redirect_stdout(io.StringIO()):
                module_path, module_root = run_module._resolve_run_target(str(target))
            self.assertEqual(module_path, "demo.mod")
            self.assertEqual(module_root, str(installed.parent))

    def test_checkout_code_wins_over_installed_copy(self):
        """**用例**: 目标是仓库内文件时, 子进程导入的是仓库代码而不是同名安装副本

        环境里带 ``PYTHONSAFEPATH=1``: cwd 不进 ``sys.path``, 只能靠本工具注入的
        ``PYTHONPATH`` 把仓库目录排到安装副本之前。
        """
        with tempfile.TemporaryDirectory() as home:
            repo = Path(home) / "checkout"
            _write(repo / "pyproject.toml", '[project]\nname = "demo"\n')
            _write(repo / "demo" / "__init__.py", 'VERSION = "checkout"\n')
            target = _write(repo / "demo" / "mod.py", "import demo\nprint(demo.VERSION)\n")
            installed = Path(home) / "site"
            _write(installed / "demo" / "__init__.py", 'VERSION = "installed"\n')

            env = dict(os.environ)
            env["PYTHONPATH"] = str(installed)
            env["PYTHONSAFEPATH"] = "1"
            result = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "panshi.tool.run_module", str(target)],
                cwd=home,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("checkout", result.stdout.splitlines())
            self.assertNotIn("installed", result.stdout)


if __name__ == "__main__":
    unittest.main()
