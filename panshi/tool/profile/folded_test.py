# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/folded.py 的用例."""

from __future__ import annotations

import unittest

from panshi.tool.profile.errors import ProfileError
from panshi.tool.profile.folded import Stack, aggregate, format_folded, parse_folded


class FoldedTest(unittest.TestCase):
    """folded 解析、聚合与格式化."""

    def test_parse_basic(self):
        """**用例**: 解析根→叶栈与计数, 并跳过空行和注释"""
        text = "# 注释\n\nload;main;work 3\nload;main;idle 1\n"
        self.assertEqual(
            parse_folded(text),
            [Stack(("load", "main", "work"), 3), Stack(("load", "main", "idle"), 1)],
        )

    def test_parse_frames_with_spaces(self):
        """**用例**: 帧名可含空格, 计数取最后一个空白后的整数"""
        self.assertEqual(
            parse_folded("python;my function 7\n"),
            [Stack(("python", "my function"), 7)],
        )

    def test_parse_crlf(self):
        """**用例**: CRLF 输入与 LF 等价"""
        self.assertEqual(parse_folded("a;b 2\r\n"), [Stack(("a", "b"), 2)])

    def test_aggregate_merges_and_sorts(self):
        """**用例**: 相同栈合并计数, 按计数降序、栈字典序升序"""
        stacks = [
            Stack(("b",), 1),
            Stack(("a",), 2),
            Stack(("b",), 3),
        ]
        self.assertEqual(aggregate(stacks), [Stack(("b",), 4), Stack(("a",), 2)])

    def test_format_roundtrip(self):
        """**用例**: 格式化后再解析得到同一组栈"""
        stacks = [Stack(("a", "b"), 2), Stack(("a", "c"), 1)]
        self.assertEqual(parse_folded(format_folded(stacks)), aggregate(stacks))

    def test_invalid_count(self):
        """**用例**: 缺计数、非整数、非正数都报错并带行号"""
        for text in ("a;b\n", "a;b x\n", "a;b 0\n", "a;b -1\n"):
            with self.subTest(text=text), self.assertRaises(ProfileError):
                parse_folded(text)

    def test_empty(self):
        """**用例**: 空文本得到空列表, 格式化也得到空串"""
        self.assertEqual(parse_folded(""), [])
        self.assertEqual(format_folded([]), "")


if __name__ == "__main__":
    unittest.main()
