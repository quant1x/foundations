# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""locate 用例: 显式入口、PATH 与技能安装目录的探测顺序及缺 node 的失败约定."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import locate
from .locate import ArchifyNotFoundError, find_archify

NODE = "C:/runtime/node/node.exe"


class FindArchifyExplicitTest(unittest.TestCase):
    """**用例**: `--archify` 显式入口的启动方式与错误."""

    def test_mjs_entry_uses_node(self):
        """**用例**: `.mjs` 入口经 `node` 启动."""
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "archify.mjs"
            script.write_text("// probe\n", encoding="utf-8")
            with mock.patch.object(locate.shutil, "which", return_value=NODE) as which:
                launcher = find_archify(script)
            which.assert_called_once_with("node")
            self.assertEqual(launcher, [NODE, str(script)])

    def test_mjs_entry_without_node_fails(self):
        """**用例**: 找不到 `node` 时报入口不可用."""
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "archify.mjs"
            script.write_text("// probe\n", encoding="utf-8")
            with mock.patch.object(locate.shutil, "which", return_value=None):
                with self.assertRaises(ArchifyNotFoundError) as caught:
                    find_archify(script)
        self.assertIn("node", str(caught.exception))

    def test_executable_entry_runs_directly(self):
        """**用例**: 非 Node 脚本的可执行入口直接作为 argv[0]."""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "archify.exe"
            exe.write_bytes(b"")
            with mock.patch.object(locate.shutil, "which") as which:
                launcher = find_archify(exe)
            which.assert_not_called()
            self.assertEqual(launcher, [str(exe)])

    def test_missing_explicit_path_fails(self):
        """**用例**: 显式路径不存在时报错."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ArchifyNotFoundError):
                find_archify(Path(tmp) / "absent.mjs")

    def test_directory_explicit_path_fails(self):
        """**用例**: 显式路径是目录不算入口."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ArchifyNotFoundError):
                find_archify(tmp)


class FindArchifyAutoTest(unittest.TestCase):
    """**用例**: 自动探测按 PATH → 技能目录的顺序进行."""

    def test_path_executable_wins(self):
        """**用例**: PATH 上的 `archify` 可执行文件优先于技能目录."""
        exe = Path("C:/tools/archify.exe")

        def which(name: str) -> str | None:
            return str(exe) if name == "archify" else None

        with mock.patch.object(locate.shutil, "which", side_effect=which):
            self.assertEqual(find_archify(), [str(exe)])

    def test_path_node_script_uses_node(self):
        """**用例**: PATH 命中 `.mjs` 时经 `node` 启动."""
        script = Path("C:/tools/archify.mjs")

        def which(name: str) -> str | None:
            return {"archify": str(script), "node": NODE}.get(name)

        with mock.patch.object(locate.shutil, "which", side_effect=which):
            self.assertEqual(find_archify(), [NODE, str(script)])

    def test_skill_root_discovered_after_missing_root(self):
        """**用例**: `.codebuddy` 未装时继续探测后续技能根, 命中即停."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            script = home / ".claude" / "skills" / "archify" / "bin" / "archify.mjs"
            script.parent.mkdir(parents=True)
            script.write_text("// probe\n", encoding="utf-8")

            def which(name: str) -> str | None:
                return NODE if name == "node" else None

            with (
                mock.patch.object(locate.shutil, "which", side_effect=which),
                mock.patch.object(locate.Path, "home", return_value=home),
            ):
                self.assertEqual(find_archify(), [NODE, str(script)])

    def test_not_found_lists_candidates(self):
        """**用例**: 全部未命中时列出探测路径并提示 `--archify`."""
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(locate.shutil, "which", return_value=None),
                mock.patch.object(locate.Path, "home", return_value=Path(tmp)),
            ):
                with self.assertRaises(ArchifyNotFoundError) as caught:
                    find_archify()
        message = str(caught.exception)
        self.assertIn("--archify", message)
        self.assertIn("archify.mjs", message)


if __name__ == "__main__":
    unittest.main()
