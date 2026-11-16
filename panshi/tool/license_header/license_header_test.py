# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""license_header 遍历范围的用例: docs / temp 目录不论在哪一级都不写头, 点名即强制."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .core import iter_source_files


def _write(path: Path, text: str = "") -> Path:
    """在临时目录里建文件(含父目录), 返回该路径

    :param path: 目标文件路径
    :param text: 写入内容
    :return: 写入后的路径
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TraversalScopeTest(unittest.TestCase):
    def test_docs_and_temp_skipped_at_any_level(self):
        """**用例**: `docs` / `temp` 目录不论嵌在哪一级都不进遍历结果
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "panshi" / "own.py")
            _write(root / "docs" / "x.py")
            _write(root / "panshi" / "docs" / "deeper" / "y.py")
            _write(root / "docs" / "Docs" / "z.py")
            _write(root / "temp" / "probe.py")
            _write(root / "panshi" / "data" / "temp" / "nested.py")

            self.assertEqual(iter_source_files([root], (".py",)), [own])

    def test_same_named_file_is_not_a_dir(self):
        """**用例**: 与排除目录同名的**文件**(`docs.py` / `temp.py`)照常处理
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "temp.py")
            docs = _write(root / "docs.py")

            self.assertEqual(iter_source_files([root], (".py",)), [docs, own])

    def test_named_paths_force_processing(self):
        """**用例**: 显式点名的文件或其所在目录仍照常处理, 排除只作用于遍历
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            doc_src = _write(root / "docs" / "x.py")
            temp_src = _write(root / "temp" / "probe.py")

            self.assertEqual(iter_source_files([root / "docs"], (".py",)), [doc_src])
            self.assertEqual(iter_source_files([temp_src], (".py",)), [temp_src])


if __name__ == "__main__":
    unittest.main()
