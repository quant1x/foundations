# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单导出的离线用例：渲染内容、评论排序、幂等与索引刷新。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import export
from ._base import Issue


def _issue(**values) -> Issue:
    """造一张工单

    :param values: 覆盖默认字段的取值
    :return: 工单
    """
    data = {
        "number": 7,
        "title": "特性[simd]:示例",
        "state": "open",
        "url": "https://codeberg.org/quant1x/foundations/issues/7",
        "body": "## 背景\n\n正文",
        "labels": ("type/feature",),
        "milestone": "",
        "created_at": "2026-01-01T00:00:00Z",
        "closed_at": "",
    }
    data.update(values)
    return Issue(**data)


class ExportTest(unittest.TestCase):
    """导出文本的契约"""

    def test_render_includes_attributes_and_body(self):
        """**用例**: 标题、属性表与正文都在"""
        text = export.render(_issue(), [])
        self.assertIn("# #7 特性[simd]:示例", text)
        self.assertIn("| 状态 | open |", text)
        self.assertIn("| 标签 | type/feature |", text)
        self.assertIn("| 链接 | https://codeberg.org/quant1x/foundations/issues/7 |", text)
        self.assertIn("## 正文", text)
        self.assertIn("正文", text)
        self.assertIn("## 评论（0）", text)

    def test_render_sorts_comments_by_time(self):
        """**用例**: 评论按时间排序，作者与正文都带上"""
        comments = [
            {"id": 2, "created_at": "2026-01-02T00:00:00Z", "body": "后", "user": {"login": "b"}},
            {"id": 1, "created_at": "2026-01-01T00:00:00Z", "body": "先", "user": {"login": "a"}},
        ]
        text = export.render(_issue(), comments)
        self.assertIn("## 评论（2）", text)
        self.assertLess(text.index("先"), text.index("后"))
        self.assertIn("### 1. 2026-01-01T00:00:00Z · a", text)

    def test_render_is_idempotent(self):
        """**用例**: 同一份输入渲染两次字节一致"""
        comments = [{"id": 1, "created_at": "2026-01-01T00:00:00Z", "body": "x"}]
        self.assertEqual(export.render(_issue(), comments), export.render(_issue(), comments))

    def test_empty_body_and_comment_are_marked(self):
        """**用例**: 空正文与空评论不留空白段"""
        text = export.render(_issue(body=""), [{"id": 1, "body": ""}])
        self.assertIn("（空）", text)

    def test_render_strips_bom(self):
        """**用例**: 正文与评论里的 BOM 会被去掉"""
        text = export.render(_issue(body="\ufeff正文"), [{"id": 1, "body": "\ufeff评论"}])
        self.assertNotIn("\ufeff", text)

    def test_filename_keeps_number(self):
        """**用例**: 编号原样，不补零，位数不设上限"""
        self.assertEqual(export._filename(7), "7.md")
        self.assertEqual(export._filename(165), "165.md")
        self.assertEqual(export._filename(10000), "10000.md")
        self.assertEqual(export._filename("IKRKC9"), "IKRKC9.md")

    def test_update_index_replaces_machine_section(self):
        """**用例**: 索引区被整体替换，标记外的内容不动"""
        with tempfile.TemporaryDirectory() as folder:
            readme = Path(folder) / "README.md"
            readme.write_text("# 说明\n\n" + export.INDEX_BEGIN + "\n旧\n" + export.INDEX_END + "\n\n尾部\n",
                              encoding="utf-8", newline="\n")
            export.update_index(Path(folder), [_issue(), _issue(number=8, title="第二张", state="closed")])
            text = readme.read_text(encoding="utf-8")
            self.assertNotIn("旧", text)
            self.assertIn("| [#7](7.md) | 特性[simd]:示例 | open | type/feature |", text)
            self.assertIn("| [#8](8.md) | 第二张 | closed | type/feature |", text)
            self.assertTrue(text.startswith("# 说明"))
            self.assertTrue(text.endswith("尾部\n"))


if __name__ == "__main__":
    unittest.main()
