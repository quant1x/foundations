# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""发布工具上传步与 sdist 内容校验的用例."""

from __future__ import annotations

import io
import stat
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.publish.__main__ import (
    PublishError,
    check_sdist,
    clear_readonly,
    foreign_files,
    project_languages,
    upload,
)


class PublishUploadTest(unittest.TestCase):
    """上传步交给 twine 的发行物路径必须能在工作目录下解析."""

    def test_upload_passes_dist_relative_paths(self):
        """**用例**: 交给 twine 的是相对项目根的路径, 与 cwd 拼起来就是 dist/ 里那两个文件"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dist = root / "dist"
            dist.mkdir()
            sdist = dist / "demo-1.0.0.tar.gz"
            wheel = dist / "demo-1.0.0-py3-none-any.whl"
            sdist.write_bytes(b"")
            wheel.write_bytes(b"")

            with mock.patch("panshi.tool.publish.__main__._run", return_value=0) as run:
                upload(mock.MagicMock(), sys.executable, root, (sdist, wheel), no_rich=True)

            report, argv, cwd, extra = run.call_args.args
            self.assertEqual(cwd, root)
            self.assertEqual(argv[2:4], ["twine", "upload"])
            self.assertEqual(argv[4:], ["dist/demo-1.0.0.tar.gz", "dist/demo-1.0.0-py3-none-any.whl"])
            for name in argv[4:]:
                self.assertTrue((cwd / name).is_file(), name)
            self.assertEqual(extra, {"TWINE_DISABLE_PROGRESS_BAR": "1"})


class ClearReadonlyTest(unittest.TestCase):
    """清理只读位时不能跟随符号链接"""

    def test_dangling_symlink_is_ignored(self):
        """**用例**: 悬空符号链接不抛异常, 清理继续"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            try:
                (root / "dangling").symlink_to(root / "missing")
            except OSError as exc:
                self.skipTest(f"当前环境不能创建符号链接: {exc}")
            clear_readonly(root)

    def test_stat_error_is_ignored(self):
        """**用例**: 单个路径 stat 失败不影响其余清理"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "x").write_text("x", encoding="utf-8")
            with mock.patch.object(Path, "is_file", side_effect=OSError(1920, "bad link")):
                clear_readonly(root)

    def test_readonly_bit_is_cleared(self):
        """**用例**: 普通文件的只读位被摘掉"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "license.txt"
            path.write_text("x", encoding="utf-8")
            path.chmod(stat.S_IREAD)
            clear_readonly(Path(folder))
            self.assertTrue(path.stat().st_mode & stat.S_IWRITE)


class PublishSdistContentTest(unittest.TestCase):
    """sdist 里只允许 Python 源码与包数据."""

    @staticmethod
    def _sdist(root: Path, files: list[str]) -> Path:
        """造一个只含指定成员的 sdist

        :param root: 落盘目录
        :param files: 相对 sdist 根的文件路径
        :return: sdist 路径
        """
        path = root / "demo-1.0.0.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name in files:
                data = b"x"
                info = tarfile.TarInfo(f"demo-1.0.0/{name}")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        return path

    def test_reports_other_language_files(self):
        """**用例**: 其它语言的源码与构建清单被列出, Python 源码、文档与包数据不误报"""
        with tempfile.TemporaryDirectory() as tmp:
            sdist = self._sdist(Path(tmp), [
                "demo/__init__.py", "demo/README.md", "demo/data.json",
                "demo/lib.rs", "Cargo.toml", "conanfile.py", "cmake/CMakeLists.txt",
            ])
            self.assertEqual(
                foreign_files(sdist),
                ["Cargo.toml", "cmake/CMakeLists.txt", "conanfile.py", "demo/lib.rs"],
            )

    def test_python_only_sdist_passes(self):
        """**用例**: 纯 Python 的 sdist 不产生命中"""
        with tempfile.TemporaryDirectory() as tmp:
            sdist = self._sdist(Path(tmp), [
                "demo/__init__.py", "demo/py.typed", "demo/data.json", "README.md",
            ])
            self.assertEqual(foreign_files(sdist), [])

    def test_declared_language_is_let_through(self):
        """**用例**: 声明 rust 后该语言整组放行, 其它语言照样命中"""
        with tempfile.TemporaryDirectory() as tmp:
            sdist = self._sdist(Path(tmp), [
                "demo/__init__.py", "src/lib.rs", "Cargo.toml", "go.mod",
            ])
            self.assertEqual(foreign_files(sdist, ("rust",)), ["go.mod"])

    def test_declared_cpp_lets_c_sources_through(self):
        """**用例**: C 与 C++ 同组, 声明 c++ 后 C 源码与头文件整组放行"""
        with tempfile.TemporaryDirectory() as tmp:
            sdist = self._sdist(Path(tmp), [
                "demo/__init__.py", "demo/_speed.c", "demo/_speed.h", "demo/_speed.cpp",
            ])
            self.assertEqual(foreign_files(sdist, ("c++",)), [])

    def test_setuptools_extension_project_gets_hint(self):
        """**用例**: setup.py 声明 ext_modules 时, 失败信息提示去声明 c++"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\n',
                encoding="utf-8",
                newline="\n",
            )
            (root / "setup.py").write_text(
                "from setuptools import Extension, setup\n"
                'setup(ext_modules=[Extension("demo._speed", sources=["demo/_speed.c"])])\n',
                encoding="utf-8",
                newline="\n",
            )
            sdist = self._sdist(root, ["demo/__init__.py", "demo/_speed.c"])
            with self.assertRaises(PublishError) as raised:
                check_sdist(sdist, root, ())
            message = str(raised.exception)
            self.assertIn("[tool.labs-publish] languages", message)
            self.assertIn("c++", message)

    def test_pyproject_extension_project_gets_hint(self):
        """**用例**: ext-modules 写在 pyproject.toml 时同样提示声明 c++"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\n\n'
                '[tool.setuptools]\next-modules = [{ name = "demo._speed", sources = ["demo/_speed.c"] }]\n',
                encoding="utf-8",
                newline="\n",
            )
            sdist = self._sdist(root, ["demo/__init__.py", "demo/_speed.c"])
            with self.assertRaises(PublishError) as raised:
                check_sdist(sdist, root, ())
            self.assertIn("c++", str(raised.exception))

    def test_project_languages_normalizes_and_rejects_unknown(self):
        """**用例**: 声明大小写归一; 未知语言名报错并列出可选值"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[tool.labs-publish]\nlanguages = ["Rust", "rust"]\n',
                encoding="utf-8",
                newline="\n",
            )
            self.assertEqual(project_languages(root), ("rust",))

            (root / "pyproject.toml").write_text(
                '[tool.labs-publish]\nlanguages = ["cobol"]\n',
                encoding="utf-8",
                newline="\n",
            )
            with self.assertRaises(PublishError) as raised:
                project_languages(root)
            self.assertIn("cobol", str(raised.exception))
            self.assertIn("rust", str(raised.exception))

    def test_undeclared_extension_project_gets_hint(self):
        """**用例**: 未声明但 build-system 用 maturin 时, 失败信息提示去声明 rust"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[build-system]\nrequires = ["maturin>=1.7"]\n',
                encoding="utf-8",
                newline="\n",
            )
            sdist = self._sdist(root, ["src/lib.rs", "Cargo.toml"])
            with self.assertRaises(PublishError) as raised:
                check_sdist(sdist, root, ())
            message = str(raised.exception)
            self.assertIn("[tool.labs-publish] languages", message)
            self.assertIn("rust", message)


if __name__ == "__main__":
    unittest.main()
