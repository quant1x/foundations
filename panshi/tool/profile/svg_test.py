# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/svg.py 的用例."""

from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from panshi.tool.profile.errors import ProfileError
from panshi.tool.profile.folded import Stack
from panshi.tool.profile.svg import build_tree, render_svg, write_if_changed

SVG_NS = "{http://www.w3.org/2000/svg}"


class SvgTest(unittest.TestCase):
    """火焰图树与 SVG 渲染."""

    def test_tree_totals(self):
        """**用例**: 子节点总数累加, 叶节点记录自身样本"""
        root = build_tree([Stack(("a", "b"), 2), Stack(("a", "c"), 1)])
        self.assertEqual(root.total, 3)
        self.assertEqual(root.children["a"].total, 3)
        self.assertEqual(root.children["a"].children["b"].self_count, 2)

    def test_render_is_deterministic(self):
        """**用例**: 相同输入两次渲染字节一致"""
        stacks = [Stack(("a", "b"), 2), Stack(("a", "c"), 1)]
        self.assertEqual(render_svg(stacks), render_svg(list(reversed(stacks))))

    def test_svg_is_parseable_and_has_tooltip(self):
        """**用例**: SVG 可被 XML 解析, 帧带 self/total/百分比提示"""
        svg = render_svg([Stack(("main", "work"), 3)], title="t")
        root = ET.fromstring(svg)
        self.assertEqual(root.tag, f"{SVG_NS}svg")
        titles = [node.text or "" for node in root.iter(f"{SVG_NS}title")]
        self.assertTrue(any("work" in text and "self 3" in text and "100.0%" in text for text in titles))

    def test_label_escaping(self):
        """**用例**: 帧名里的 XML 特殊字符被转义"""
        svg = render_svg([Stack(("<script>",), 1)])
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)
        ET.fromstring(svg)

    def test_empty_rejected(self):
        """**用例**: 没有正样本时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            render_svg([])

    def test_width_lower_bound(self):
        """**用例**: 宽度小于 400 时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            render_svg([Stack(("a",), 1)], width=399)

    def test_write_if_changed(self):
        """**用例**: 内容相同不重写, 内容变化才落盘"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "flame.svg"
            self.assertTrue(write_if_changed(path, "<svg/>\n"))
            self.assertFalse(write_if_changed(path, "<svg/>\n"))
            self.assertTrue(write_if_changed(path, "<svg>2</svg>\n"))
            self.assertEqual(path.read_text(encoding="utf-8"), "<svg>2</svg>\n")


if __name__ == "__main__":
    unittest.main()
