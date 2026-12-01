# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/perf.py 的用例."""

from __future__ import annotations

import unittest
from unittest import mock

from panshi.tool.profile import perf
from panshi.tool.profile.errors import ProfileError, UnsupportedError
from panshi.tool.profile.folded import Stack

SCRIPT = """\
python  1234 [001] 1.000000:  100000 cycles:
        ffffffff81000100 work+0x0 (/tmp/app)
        ffffffff81000000 main+0x10 (/tmp/app)

python  1234 [001] 1.100000:  100000 cycles:
        ffffffff81000200 [unknown] ([unknown])
        ffffffff81000000 main+0x10 (/tmp/app)

my bench 99 [002] 2.000000:  10 cycles:
        ffffffff81000300 helper (/tmp/app)
"""


class PerfTest(unittest.TestCase):
    """perf script 解析与采集参数."""

    def test_parse_blocks(self):
        """**用例**: 每个采样块计一次, 栈帧反转成根→叶"""
        stacks = perf.parse_perf_script(SCRIPT)
        self.assertEqual(
            stacks,
            [
                Stack(("python", "main", "work"), 1),
                Stack(("python", "main", "[unknown]"), 1),
                Stack(("my bench", "helper"), 1),
            ],
        )

    def test_address_and_offset_removed(self):
        """**用例**: 地址、`+0x..` 偏移与尾部 dso 都从符号里去掉"""
        stacks = perf.parse_perf_script("a 1 [000] 0.1: 1 cycles:\n        0x1234 foo+0x2f (/lib/x.so)\n")
        self.assertEqual(stacks, [Stack(("a", "foo"), 1)])

    def test_short_hex_symbol_is_not_address(self):
        """**用例**: 单字符十六进制符号 `f` 不被当成地址"""
        stacks = perf.parse_perf_script("a 1 [000] 0.1: 1 cycles:\n        0x1234 f\n")
        self.assertEqual(stacks, [Stack(("a", "f"), 1)])

    def test_capture_rejects_non_linux(self):
        """**用例**: 非 Linux 平台直接抛 UnsupportedError"""
        with mock.patch.object(perf.sys, "platform", "win32"):
            with self.assertRaises(UnsupportedError):
                perf.capture(["true"], "unused")

    def test_capture_commands(self):
        """**用例**: 采集依次调用 perf record 与 perf script, 产物名固定"""
        with (
            mock.patch.object(perf.process, "require_tool", return_value="perf"),
            mock.patch.object(perf.process, "run") as run,
            mock.patch.object(
                perf.process, "capture_text", return_value="a 1 [000] 0.1: 1 cycles:\n  f (x)\n"
            ) as capture_text,
            mock.patch.object(perf.sys, "platform", "linux"),
        ):
            text, data = perf.capture(["app", "--bench"], "temp/out", frequency=99)
        self.assertIn("f", text)
        self.assertEqual(data.name, "perf.data")
        record = run.call_args.args[0]
        self.assertEqual(record[:3], ["perf", "record", "-F"])
        self.assertEqual(record[record.index("--") + 1 :], ["app", "--bench"])
        self.assertEqual(capture_text.call_args.args[0][:3], ["perf", "script", "-i"])

    def test_capture_pid_and_event(self):
        """**用例**: --pid 模式采固定时长并附加 --event"""
        with (
            mock.patch.object(perf.process, "require_tool", return_value="perf"),
            mock.patch.object(perf.process, "run") as run,
            mock.patch.object(perf.process, "capture_text", return_value="a 1 [000] 0.1: 1 cycles:\n  f (x)\n"),
            mock.patch.object(perf.sys, "platform", "linux"),
        ):
            perf.capture(None, "temp/out", frequency=199, pid=11229, duration=30, event="sched:sched_switch")
        record = run.call_args.args[0]
        self.assertEqual(record[record.index("-p") + 1], "11229")
        self.assertEqual(record[record.index("-e") + 1], "sched:sched_switch")
        self.assertEqual(record[record.index("--") + 1 :], ["sleep", "30"])

    def test_capture_pid_requires_duration(self):
        """**用例**: --pid 模式缺 --duration 时抛 ProfileError"""
        with mock.patch.object(perf.sys, "platform", "linux"):
            with self.assertRaises(ProfileError):
                perf.capture(None, "temp/out", pid=1)


if __name__ == "__main__":
    unittest.main()
