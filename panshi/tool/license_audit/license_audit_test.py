# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""license_audit 的离线用例: 组件去重、待办落盘、markdown 表格解析."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import notices, todo
from .handlers import python as py_scanner
from .report import Component, Report


def _component(lang: str, name: str, version: str) -> Component:
    return Component(lang, name, version)


class ReportTest(unittest.TestCase):
    def test_component_dedupe_keeps_distinct_versions(self):
        session = Report()
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.1"))
        self.assertEqual(len(session.components), 2)

    def test_components_by_language(self):
        session = Report()
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("go", "golang.org/x/text", "0.3.0"))
        self.assertEqual([c.name for c in session.components_by("go")],
                         ["golang.org/x/text"])

    def test_issue_dedupe(self):
        session = Report()
        session.add_issue("补录 foo 的许可证文本")
        session.add_issue("补录 foo 的许可证文本")
        self.assertEqual(session.issues, ["补录 foo 的许可证文本"])


class TodoTest(unittest.TestCase):
    def test_dump_writes_then_removes_when_empty(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            path = todo.dump(root, ["补录 foo 的许可证文本"])
            self.assertIsNotNone(path)
            assert path is not None  # unittest 断言不收窄 Optional, 这行给类型检查用
            self.assertIn("- [ ] 补录 foo 的许可证文本",
                          path.read_text(encoding="utf-8"))

            self.assertIsNone(todo.dump(root, []))
            self.assertFalse((root / todo.TODO_FILENAME).exists())


class ScanDirsTest(unittest.TestCase):
    """python 扫描器的目录推导: 按目标仓库自己的包配置, 不绑定某个固定布局."""

    def test_packages_find_include(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools.packages.find]\ninclude = ["alpha", "alpha.*", "beta"]\n',
                encoding="utf-8",
            )
            for name in ("alpha", "beta", "docs"):
                (root / name).mkdir()
            self.assertEqual(py_scanner._scan_dirs(root), ("alpha", "beta"))

    def test_package_dir_prefix(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools]\npackage-dir = {"" = "src"}\npackages = ["pkg"]\n',
                encoding="utf-8",
            )
            (root / "src" / "pkg").mkdir(parents=True)
            self.assertEqual(py_scanner._scan_dirs(root), ("src/pkg",))

    def test_fallback_to_packages_on_disk(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name in ("pkg", "docs", "build"):
                (root / name).mkdir()
            (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
            (root / "docs" / "__init__.py").write_text("", encoding="utf-8")
            (root / "build" / "__init__.py").write_text("", encoding="utf-8")
            # 无 pyproject 时按顶层 __init__.py 兜底, 构建目录不算
            self.assertEqual(py_scanner._scan_dirs(root), ("docs", "pkg"))

    def test_internal_top_names_covers_unshipped_package(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools.packages.find]\ninclude = ["shipped"]\n', encoding="utf-8"
            )
            for name in ("shipped", "lab"):
                (root / name).mkdir()
                (root / name / "__init__.py").write_text("", encoding="utf-8")
            names = py_scanner._internal_top_names(root)
            self.assertIn("shipped", names)
            self.assertIn("lab", names)


class NoticesTemplateTest(unittest.TestCase):
    """声明文件缺失时按模板自动生成骨架, 且生成后可被刷新流程直接使用."""

    def test_template_covers_all_sections(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            created = notices.write_template(root)
            self.assertIsNotNone(created)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            for start, end, _, _ in notices._SECTIONS:
                self.assertEqual(text.count(start), 1, start)
                self.assertEqual(text.count(end), 1, end)
            raw = (root / notices.NOTICES_FILENAME).read_bytes()
            self.assertNotIn(b"\r", raw)  # 仓库约定 LF
            self.assertTrue(raw.endswith(b"\n"))

    def test_template_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            md = root / notices.NOTICES_FILENAME
            md.write_text("# 人工正文\n", encoding="utf-8", newline="\n")
            self.assertIsNone(notices.write_template(root))
            self.assertEqual(md.read_text(encoding="utf-8"), "# 人工正文\n")

    def test_refresh_generates_template_and_reports_todo(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            notices.refresh(root, report)
            self.assertTrue((root / notices.NOTICES_FILENAME).is_file())
            self.assertTrue(any("已按模板生成骨架" in issue for issue in report.issues))

    def test_refresh_renders_into_generated_template(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            report.add_component(Component("python", "requests", "2.34.2", "Apache-2.0"))
            report.mark_ok("python", True)
            notices.refresh(root, report)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("| requests | 2.34.2 | Apache-2.0 |  |", text)
            self.assertIn("python", report.rendered_sections)


class NoticesTest(unittest.TestCase):
    def test_split_cells_trims_edges(self):
        self.assertEqual(notices._split_cells("| a | b |"), ["a", "b"])

    def test_separator_row_detection(self):
        self.assertTrue(notices._is_sep_row("| --- | :---: |"))
        self.assertFalse(notices._is_sep_row("| name | license |"))

    def test_strip_dev_note(self):
        self.assertEqual(notices._strip_dev_note("criterion（dev 依赖，仅测试）"),
                         "criterion")
        self.assertEqual(notices._strip_dev_note("serde"), "serde")

    def test_cargo_purl(self):
        self.assertEqual(notices._purl_cargo("serde", "1.0.0"),
                         "pkg:cargo/serde@1.0.0")


if __name__ == "__main__":
    unittest.main()
