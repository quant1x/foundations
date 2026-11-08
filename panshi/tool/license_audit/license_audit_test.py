# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""license_audit 的离线用例: 组件去重、待办落盘、markdown 表格解析."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import notices, todo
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
