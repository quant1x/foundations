# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/quality.py 的用例."""

from __future__ import annotations

import unittest

from panshi.tool.profile.errors import ProfileError
from panshi.tool.profile.folded import Stack
from panshi.tool.profile.quality import assess, ensure_symbols, is_unknown, warning


class QualityTest(unittest.TestCase):
    """符号覆盖统计与拒绝阈值."""

    def test_is_unknown(self):
        """**用例**: 识别常见无符号帧, 不误判正常符号"""
        for frame in ("[unknown]", "unknown", "??", "0x1234", "app.exe!0x401000", ""):
            with self.subTest(frame=frame):
                self.assertTrue(is_unknown(frame))
        for frame in ("main", "runtime.main", "[kernel.kallsyms]", "libc!malloc", "std::vector<int>::push_back"):
            with self.subTest(frame=frame):
                self.assertFalse(is_unknown(frame))

    def test_assess_weighted(self):
        """**用例**: 按样本权重统计叶子与帧的无符号占比"""
        report = assess(
            [
                Stack(("main", "work"), 3),
                Stack(("main", "[unknown]"), 1),
            ]
        )
        self.assertEqual(report.total, 4)
        self.assertEqual(report.leaf_unknown, 1)
        self.assertAlmostEqual(report.leaf_ratio, 0.25)
        self.assertAlmostEqual(report.frame_ratio, 1 / 8)

    def test_unknown_in_middle_counts_frame(self):
        """**用例**: 叶子有符号但中间帧无符号时只影响 frame_ratio"""
        report = assess([Stack(("main", "[unknown]", "work"), 2)])
        self.assertEqual(report.leaf_unknown, 0)
        self.assertAlmostEqual(report.frame_ratio, 1 / 3)

    def test_all_unknown_rejected(self):
        """**用例**: 全部叶子无符号时拒绝生成"""
        with self.assertRaises(ProfileError) as ctx:
            ensure_symbols([Stack(("[unknown]",), 10)], "x.folded")
        self.assertIn("没有符号", str(ctx.exception))

    def test_mostly_unknown_rejected(self):
        """**用例**: 超过 90% 叶子无符号时拒绝"""
        stacks = [Stack(("app.exe!0x1",), 95), Stack(("main",), 5)]
        with self.assertRaises(ProfileError):
            ensure_symbols(stacks, "trace.txt")

    def test_partial_unknown_warns(self):
        """**用例**: 部分无符号时通过检查并给出警告"""
        stacks = [Stack(("main", "work"), 8), Stack(("main", "[unknown]"), 2)]
        report = ensure_symbols(stacks, "trace.txt")
        self.assertIsNotNone(warning(report, "trace.txt"))
        self.assertIn("20%", warning(report, "trace.txt") or "")

    def test_clean_profile_no_warning(self):
        """**用例**: 全符号时不产生警告"""
        report = ensure_symbols([Stack(("main", "work"), 1)], "x.folded")
        self.assertIsNone(warning(report, "x.folded"))

    def test_empty_rejected(self):
        """**用例**: 没有样本时拒绝"""
        with self.assertRaises(ProfileError):
            ensure_symbols([], "empty.folded")


if __name__ == "__main__":
    unittest.main()
