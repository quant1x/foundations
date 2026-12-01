# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/etw.py 的用例."""

from __future__ import annotations

import unittest
from unittest import mock

from panshi.tool.profile import etw
from panshi.tool.profile.errors import UnsupportedError
from panshi.tool.profile.folded import Stack

DUMPER = """\
SampledProfile, TimeStamp, Process Name ( PID), ThreadID, PrgrmCtr, CPU, ThreadStart, Image, Count, Type
Stack, TimeStamp, ThreadID, No., Address, Image!Function
SampledProfile, 100, app.exe ( 42), 7, 0x1, 0, app.exe!0x1, app.exe!main, 1, Unbatched
Stack, 100, 7, 1, 0x1, app.exe!work
Stack, 100, 7, 2, 0x2, app.exe!main
SampledProfile, 200, Idle ( 0), 0, 0x0, 0, Idle!0x0, Idle!0x0, 2, Unbatched
SampledProfile, 300, other.exe ( 9), 3, 0x3, 0, other.exe!0x3, other.exe!run, 1, Unbatched
Stack, 300, 3, 1, 0x3, other.exe!run
"""


class EtwTest(unittest.TestCase):
    """ETW dumper 解析与采集限制."""

    def test_associates_sample_and_stack(self):
        """**用例**: 按 (时间戳, 线程) 关联样本与栈, 反转栈帧并补进程根"""
        stacks = etw.parse_dumper(DUMPER)
        self.assertIn(Stack(("app.exe(42)(7)", "app.exe!main", "app.exe!work"), 1), stacks)
        self.assertIn(Stack(("other.exe(9)(3)", "other.exe!run"), 1), stacks)
        self.assertEqual(len(stacks), 2)

    def test_idle_skipped(self):
        """**用例**: Idle 进程的采样被跳过"""
        self.assertFalse(any(stack.frames[0].startswith("Idle") for stack in etw.parse_dumper(DUMPER)))

    def test_process_filter(self):
        """**用例**: `process_name` 只保留指定进程"""
        stacks = etw.parse_dumper(DUMPER, process_name="app.exe")
        self.assertEqual(stacks, [Stack(("app.exe(42)(7)", "app.exe!main", "app.exe!work"), 1)])

    def test_process_id_filter(self):
        """**用例**: `process_id` 只保留指定 PID"""
        stacks = etw.parse_dumper(DUMPER, process_id=42)
        self.assertEqual(stacks, [Stack(("app.exe(42)(7)", "app.exe!main", "app.exe!work"), 1)])

    def test_missing_stack_skipped(self):
        """**用例**: 没有对应 Stack 的采样不产生空栈"""
        text = "SampledProfile, 100, app.exe ( 42), 7, 0x1, 0, a, b, 1, Unbatched\n"
        self.assertEqual(etw.parse_dumper(text), [])

    def test_quoted_symbol_with_comma(self):
        """**用例**: 符号里的逗号由 CSV 引号保护"""
        text = 'SampledProfile, 1, app.exe ( 1), 2, 0x1, 0, a, b, 1, X\nStack, 1, 2, 1, 0x1, "app.exe!foo,bar"\n'
        self.assertEqual(etw.parse_dumper(text), [Stack(("app.exe(1)(2)", "app.exe!foo,bar"), 1)])

    def test_second_stack_block_ignored(self):
        """**用例**: 同一 (时间戳, 线程) 的第二段 Stack 不拼进采样栈"""
        text = (
            "SampledProfile, 1, app.exe ( 1), 2, 0x1, 0, a, b, 1, X\n"
            "Stack, 1, 2, 1, 0x1, app.exe!work\n"
            "Stack, 1, 2, 2, 0x2, app.exe!main\n"
            "SampledProfile, 9, other.exe ( 9), 9, 0x9, 0, a, b, 1, X\n"
            "Stack, 1, 2, 1, 0x3, app.exe!noise\n"
        )
        self.assertEqual(
            etw.parse_dumper(text),
            [Stack(("app.exe(1)(2)", "app.exe!main", "app.exe!work"), 1)],
        )

    def test_capture_rejects_non_windows(self):
        """**用例**: 非 Windows 平台抛 UnsupportedError"""
        with mock.patch.object(etw.sys, "platform", "linux"):
            with self.assertRaises(UnsupportedError):
                etw.capture(["true"], "unused")

    def test_capture_rejects_non_admin(self):
        """**用例**: Windows 上没有管理员权限时抛 UnsupportedError"""
        with mock.patch.object(etw.sys, "platform", "win32"), mock.patch.object(etw, "is_admin", return_value=False):
            with self.assertRaises(UnsupportedError):
                etw.capture(["true"], "unused")


if __name__ == "__main__":
    unittest.main()
