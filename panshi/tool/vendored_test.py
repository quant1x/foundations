# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""vendored 的用例: 目录判定, 以及它在两个工具遍历中的剪枝效果."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .license_audit.handlers.python import scan_third_party_imports
from .license_header.core import iter_source_files
from .vendored import is_vendored


def _write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _mkdir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


class IsVendoredTest(unittest.TestCase):
    def test_conventional_names(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name in ("third_party", "third-party", "3rdparty", "3RD_PARTY",
                         "vendor", "_vendor", "Vendored", "external", "extern"):
                self.assertTrue(is_vendored(_mkdir(root / name)), name)

    def test_project_dirs_are_not_vendored(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name in ("panshi", "labs", "docs", "thirdparty_docs", "vendors"):
                self.assertFalse(is_vendored(_mkdir(root / name)), name)

    def test_nested_repository_is_vendored(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            workdir = _mkdir(root / "libfoo")
            _write(workdir / ".git", "gitdir: ../.git/modules/libfoo\n")
            self.assertTrue(is_vendored(workdir))


class TraversalTest(unittest.TestCase):
    def test_header_collection_skips_vendored_dirs(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "pkg" / "own.py")
            _write(root / "third_party" / "lib" / "upstream.py")
            _write(root / "vendor" / "lib" / "upstream.py")
            _write(root / "external" / "lib" / "upstream.py")
            clone = _mkdir(root / "libbar")
            _write(clone / ".git")
            _write(clone / "upstream.py")

            self.assertEqual(iter_source_files([root], (".py",)), [own])
            # 显式点名的文件仍照常处理: 排除只作用于遍历
            named = root / "third_party" / "lib" / "upstream.py"
            self.assertEqual(iter_source_files([named], (".py",)), [named])

    def test_audit_import_scan_skips_vendored_dirs(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _write(root / "python" / "main.py", "import requests\n")
            _write(root / "python" / "vendor" / "lib.py", "import numpy\n")

            self.assertEqual(scan_third_party_imports(root, set()), {"requests"})


if __name__ == "__main__":
    unittest.main()
