# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/sources.py 的用例."""

from __future__ import annotations

import gzip
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.profile import sources
from panshi.tool.profile.errors import ProfileError
from panshi.tool.profile.folded import Stack


class SourcesTest(unittest.TestCase):
    """格式探测与文件读取."""

    def test_detect(self):
        """**用例**: 按内容识别 pprof / etw / folded / perf / jfr"""
        self.assertEqual(sources.detect_format(gzip.compress(b"x")), "pprof")
        self.assertEqual(sources.detect_format(b"FLR\x00\x00\x02"), "jfr")
        self.assertEqual(sources.detect_format(b'{"recording":{"events":[{"type":"jdk.ExecutionSample"}]}}'), "jfr")
        self.assertEqual(sources.detect_format(b"SampledProfile, 1, a ( 1), 2"), "etw")
        self.assertEqual(sources.detect_format(b"a;b;c 12\n"), "folded")
        self.assertEqual(sources.detect_format(b"main 12\n"), "folded")
        self.assertEqual(sources.detect_format(b"a 1 [000] 0.1: 1 cycles:\n"), "perf")

    def test_load_jfr_uses_reader(self):
        """**用例**: 二进制 JFR 交给 java.read_jfr 解析"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "app.jfr"
            path.write_bytes(b"FLR\x00\x00\x02")
            with mock.patch.object(sources.java, "read_jfr", return_value=[Stack(("A.b",), 1)]) as reader:
                stacks = sources.load(path)
            self.assertEqual(stacks, [Stack(("A.b",), 1)])
            reader.assert_called_once_with(path)

    def test_load_folded(self):
        """**用例**: 从文件读取 folded 栈"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "x.folded"
            path.write_text("a;b 2\n", encoding="utf-8", newline="\n")
            stacks = sources.load(path)
        self.assertEqual(len(stacks), 1)
        self.assertEqual(stacks[0].frames, ("a", "b"))

    def test_empty_rejected(self):
        """**用例**: 空文件报错"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "empty.folded"
            path.write_text("", encoding="utf-8", newline="\n")
            with self.assertRaises(ProfileError):
                sources.load(path)

    def test_pprof_text_rejected(self):
        """**用例**: 文本不能按 pprof 解析"""
        with self.assertRaises(ProfileError):
            sources.parse_text("a;b 1\n", fmt="pprof")


if __name__ == "__main__":
    unittest.main()
