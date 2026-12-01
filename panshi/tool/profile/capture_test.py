# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/capture.py 的用例."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.profile import capture
from panshi.tool.profile.errors import ProfileError, UnsupportedError


class CaptureTest(unittest.TestCase):
    """后端选择与产物落盘."""

    def test_auto_linux(self):
        """**用例**: Linux 的 auto 选 perf"""
        with mock.patch.object(capture.sys, "platform", "linux"):
            self.assertEqual(capture.resolve_backend("auto"), "perf")

    def test_auto_windows(self):
        """**用例**: Windows 的 auto 选 etw"""
        with mock.patch.object(capture.sys, "platform", "win32"):
            self.assertEqual(capture.resolve_backend("auto"), "etw")

    def test_auto_other_rejected(self):
        """**用例**: 其他平台没有原生后端"""
        with mock.patch.object(capture.sys, "platform", "darwin"):
            with self.assertRaises(UnsupportedError):
                capture.resolve_backend("auto")

    def test_run_perf_writes_text(self):
        """**用例**: perf 后端的文本写到 profile.txt"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(
                capture.perf, "capture", return_value=("a 1 [000] 0.1: 1 cycles:\n  f (x)\n", root / "perf.data")
            ):
                result = capture.run_capture("perf", ["app"], root)
            self.assertEqual(result.backend, "perf")
            self.assertEqual(result.text_path, root / "profile.txt")
            self.assertEqual(result.text_path.read_text(encoding="utf-8"), result.text)

    def test_run_etw_writes_text(self):
        """**用例**: etw 后端的文本写到 profile.txt"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(capture.etw, "capture", return_value=("trace text", root / "trace.etl")):
                result = capture.run_capture("etw", ["app"], root, process_name="app.exe")
            self.assertEqual(result.backend, "etw")
            self.assertEqual(result.text_path.read_text(encoding="utf-8"), "trace text")

    def test_empty_command(self):
        """**用例**: 缺被测命令时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            capture.run_capture("perf", [], "unused")

    def test_pid_requires_duration(self):
        """**用例**: --pid 模式缺 --duration 时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            capture.run_capture("perf", [], "unused", pid=42)

    def test_pid_with_command_rejected(self):
        """**用例**: --pid 与命令互斥"""
        with self.assertRaises(ProfileError):
            capture.run_capture("perf", ["app"], "unused", pid=42, duration=1)

    def test_etw_rejects_event(self):
        """**用例**: ETW 后端拒绝 --event"""
        with self.assertRaises(UnsupportedError):
            capture.run_capture("etw", ["app"], "unused", event="sched:sched_switch")

    def test_pid_passes_to_perf(self):
        """**用例**: --pid/--duration/--event 传给 perf 后端"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(capture.perf, "capture", return_value=("text", root / "perf.data")) as backend:
                capture.run_capture("perf", [], root, pid=42, duration=2, event="sched:sched_switch")
            backend.assert_called_once()
            self.assertIsNone(backend.call_args.args[0])
            self.assertEqual(backend.call_args.kwargs["pid"], 42)
            self.assertEqual(backend.call_args.kwargs["duration"], 2)
            self.assertEqual(backend.call_args.kwargs["event"], "sched:sched_switch")

    def test_pid_passes_to_etw(self):
        """**用例**: --pid/--duration 传给 ETW 后端"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(capture.etw, "capture", return_value=("text", root / "trace.etl")) as backend:
                capture.run_capture("etw", [], root, pid=42, duration=2)
            self.assertEqual(backend.call_args.kwargs["pid"], 42)
            self.assertEqual(backend.call_args.kwargs["duration"], 2)

    def test_jfr_requires_pid(self):
        """**用例**: JFR 后端必须给 --pid"""
        with self.assertRaises(ProfileError):
            capture.run_capture("jfr", ["app"], "unused")

    def test_jfr_rejects_event(self):
        """**用例**: JFR 后端拒绝 --event"""
        with self.assertRaises(UnsupportedError):
            capture.run_capture("jfr", [], "unused", pid=42, duration=1, event="cpu")

    def test_jfr_passes_pid(self):
        """**用例**: --pid/--duration 传给 JFR 后端"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(capture.java, "capture", return_value=("{}", root / "recording.jfr")) as backend:
                capture.run_capture("jfr", [], root, pid=42, duration=2)
            self.assertEqual(backend.call_args.args[0], 42)
            self.assertEqual(backend.call_args.args[2], 2)

    def test_invalid_frequency(self):
        """**用例**: 采样频率非正时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            capture.run_capture("perf", ["app"], "unused", frequency=0)


if __name__ == "__main__":
    unittest.main()
