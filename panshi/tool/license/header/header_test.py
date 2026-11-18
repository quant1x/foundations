# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""header 遍历范围的用例: docs / temp 目录不论在哪一级都不写头, 点名即强制."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .core import configure, iter_source_files, process_file, transform
from .handlers.python import PythonHandler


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


class EmptyFileTest(unittest.TestCase):
    """空文件同样写头, 写模式与检查模式口径一致."""

    def setUp(self):
        """配好头部要素 (transform / process_file 依赖全局生效值)"""
        configure(prefix="Copyright (C)", holder="Quant1X <wangfengxy@sina.cn>", spdx_id="MIT")

    def test_empty_text_gets_header(self):
        """**用例**: 空文本按纯新增写头: 编码声明 + 版权行 + SPDX 行, 且以换行收尾
        """
        result = transform("", PythonHandler(), 2026)
        assert result is not None
        text, action = result
        self.assertEqual(action, "add")
        self.assertTrue(text.startswith("# -*- coding: UTF-8 -*-\n"))
        self.assertTrue(text.endswith("\n"))
        self.assertTrue(PythonHandler().has_target_header(text, 2026))

    def test_empty_file_written_then_passes_check(self):
        """**用例**: 0 字节文件落盘写头后, 检查模式认它已合规
        """
        with tempfile.TemporaryDirectory() as home:
            path = _write(Path(home) / "empty.py")
            self.assertEqual(path.stat().st_size, 0)

            result = process_file(path, PythonHandler(), 2026)
            self.assertEqual(result.status, "add")
            text = path.read_text(encoding="utf-8")
            self.assertTrue(PythonHandler().has_target_header(text, 2026))


if __name__ == "__main__":
    unittest.main()
