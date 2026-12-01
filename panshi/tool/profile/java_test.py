# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/java.py 的用例."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.profile import java
from panshi.tool.profile.errors import ProfileError
from panshi.tool.profile.folded import Stack

SAMPLES = """\
{
  "recording": {
    "events": [
      {
        "type": "jdk.ExecutionSample",
        "values": {
          "stackTrace": {
            "frames": [
              {"method": {"type": {"name": "Busy", "package": null}, "name": "work"}},
              {"method": {"type": {"name": "Busy", "package": null}, "name": "main"}}
            ]
          }
        }
      },
      {"type": "jdk.ThreadStart", "values": {}}
    ]
  }
}
"""


class JavaTest(unittest.TestCase):
    """JFR JSON 解析与采集命令."""

    def test_parse_reverses_frames(self):
        """**用例**: JFR frames 是叶→根, 解析后反转成根→叶"""
        self.assertEqual(java.parse_json(SAMPLES), [Stack(("Busy.main", "Busy.work"), 1)])

    def test_package_prefix(self):
        """**用例**: 类名带包时输出 `包.类.方法`"""
        text = """\
{"events":[{"type":"jdk.ExecutionSample","values":{"stackTrace":{"frames":[
{"method":{"type":{"name":"Thread","package":{"name":"java/lang"}},"name":"run"}}
]}}}]}
"""
        self.assertEqual(java.parse_json(text), [Stack(("java.lang.Thread.run",), 1)])

    def test_missing_stack_is_unknown(self):
        """**用例**: 没有栈帧的样本记 `[unknown]`"""
        text = '{"events":[{"type":"jdk.ExecutionSample","values":{}}]}'
        self.assertEqual(java.parse_json(text), [Stack(("[unknown]",), 1)])

    def test_invalid_json(self):
        """**用例**: 非法 JSON 抛 ProfileError"""
        with self.assertRaises(ProfileError):
            java.parse_json("not json")

    def test_read_jfr_uses_jfr_tool(self):
        """**用例**: read_jfr 调 jfr print --json 并解析"""
        with (
            mock.patch.object(java.process, "require_tool", return_value="jfr"),
            mock.patch.object(java.process, "capture_text", return_value=SAMPLES) as capture_text,
        ):
            stacks = java.read_jfr("app.jfr")
        self.assertEqual(stacks, [Stack(("Busy.main", "Busy.work"), 1)])
        self.assertEqual(capture_text.call_args.args[0][:3], ["jfr", "print", "--json"])

    def test_capture_starts_and_stops_recording(self):
        """**用例**: capture 用 jcmd 起停 JFR, 并读取生成的 recording"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def fake_run(argv, **_kwargs):
                if "JFR.start" in argv:
                    filename = next(arg for arg in argv if arg.startswith("filename="))
                    Path(filename.split("=", 1)[1]).write_text("jfr", encoding="utf-8", newline="\n")
                return subprocess.CompletedProcess(argv, 0, "", "")

            with (
                mock.patch.object(java.process, "require_tool", side_effect=lambda name, *_args: name),
                mock.patch.object(java.process, "run", side_effect=fake_run) as run,
                mock.patch.object(java.process, "capture_text", return_value=SAMPLES),
                mock.patch.object(java.time, "sleep"),
            ):
                text, recording = java.capture(42, root, duration=1.5)
            self.assertIn("jdk.ExecutionSample", text)
            self.assertEqual(recording, root / "recording.jfr")
            self.assertTrue(recording.is_file())
            started = run.call_args_list[0].args[0]
            self.assertIn("JFR.start", started)
            self.assertIn("duration=1500ms", started)
            self.assertIn("dumponexit=true", started)
            self.assertIn("JFR.stop", run.call_args_list[1].args[0])

    def test_capture_rejects_bad_duration(self):
        """**用例**: 非正 duration 抛 ProfileError"""
        with self.assertRaises(ProfileError):
            java.capture(42, "unused", duration=0)


if __name__ == "__main__":
    unittest.main()
