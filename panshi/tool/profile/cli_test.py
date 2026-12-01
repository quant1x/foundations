# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/cli.py 的用例."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.profile import capture, cli


class CliTest(unittest.TestCase):
    """命令行子命令与退出码."""

    def _run(self, *args: str) -> tuple[int, str, str]:
        """跑一次 CLI, 返回退出码与标准输出/错误.

        :param args: 命令行参数
        :return: `(退出码, stdout, stderr)`
        """
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_flame_folded_to_svg(self):
        """**用例**: folded 输入渲染出 SVG, 缺省输出与输入同名"""
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "x.folded"
            source.write_text("main;work 3\nmain;idle 1\n", encoding="utf-8", newline="\n")
            code, out, _ = self._run("flame", "--input", str(source))
            self.assertEqual(code, 0)
            self.assertTrue((Path(temp) / "x.svg").is_file())
            self.assertIn("total=4", out)

    def test_capture_writes_artifacts(self):
        """**用例**: capture 解析结果并写出 folded.txt 与 flame.svg"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = capture.CaptureResult(
                "perf",
                "app 1 [000] 0.1: 1 cycles:\n  f (x)\n",
                root / "perf.data",
                root / "profile.txt",
            )
            with mock.patch.object(capture, "run_capture", return_value=result):
                code, out, err = self._run("capture", "--output", str(root), "--", "app")
            self.assertEqual(code, 0, err)
            self.assertIn("backend=perf", out)
            self.assertTrue((root / "folded.txt").is_file())
            self.assertTrue((root / "flame.svg").is_file())

    def test_flame_stdin_requires_output(self):
        """**用例**: 从标准输入读取时缺 --output 退出 2"""
        code, _, err = self._run("flame", "--input", "-")
        self.assertEqual(code, 2)
        self.assertIn("--output", err)

    def test_flame_invalid_input(self):
        """**用例**: 无法识别的输入退出 1"""
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "x.txt"
            source.write_text("not a profile\n", encoding="utf-8", newline="\n")
            code, _, err = self._run("flame", "--input", str(source))
        self.assertEqual(code, 1)
        self.assertIn("没有采样数据", err)

    def test_flame_all_unknown_rejected(self):
        """**用例**: 叶子全无符号时退出 1 并提示带符号构建"""
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "unknown.folded"
            source.write_text("main;[unknown] 10\n", encoding="utf-8", newline="\n")
            code, _, err = self._run("flame", "--input", str(source))
        self.assertEqual(code, 1)
        self.assertIn("没有符号", err)

    def test_flame_partial_unknown_warns(self):
        """**用例**: 部分无符号时照常出图并给出警告"""
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "partial.folded"
            source.write_text("main;work 8\nmain;[unknown] 2\n", encoding="utf-8", newline="\n")
            code, _, err = self._run("flame", "--input", str(source))
            self.assertEqual(code, 0)
            self.assertIn("[WARN]", err)
            self.assertTrue((Path(temp) / "partial.svg").is_file())

    def test_capture_unsupported_platform(self):
        """**用例**: 当前平台没有原生后端时退出 2"""
        with mock.patch.object(capture.sys, "platform", "darwin"):
            code, _, err = self._run("capture", "--output", "unused", "--", "true")
        self.assertEqual(code, 2)
        self.assertIn("没有原生采样后端", err)

    def test_capture_pid_requires_duration(self):
        """**用例**: --pid 缺 --duration 退出 2"""
        code, _, err = self._run("capture", "--output", "unused", "--pid", "42")
        self.assertEqual(code, 2)
        self.assertIn("--duration", err)

    def test_capture_pid_with_command_rejected(self):
        """**用例**: --pid 与命令同时给时退出 2"""
        code, _, err = self._run("capture", "--output", "unused", "--pid", "42", "--duration", "1", "--", "true")
        self.assertEqual(code, 2)
        self.assertIn("不能同时使用", err)

    def test_capture_pid_passes_options(self):
        """**用例**: --pid/--duration/--event 传给采集层并出图"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = capture.CaptureResult(
                "perf",
                "app 1 [000] 0.1: 1 cycles:\n  main\n",
                root / "perf.data",
                root / "profile.txt",
            )
            with mock.patch.object(capture, "run_capture", return_value=result) as run:
                code, _, err = self._run(
                    "capture",
                    "--output",
                    str(root),
                    "--pid",
                    "42",
                    "--duration",
                    "1",
                    "--event",
                    "sched:sched_switch",
                )
            self.assertEqual(code, 0, err)
            self.assertEqual(run.call_args.kwargs["pid"], 42)
            self.assertEqual(run.call_args.kwargs["duration"], 1.0)
            self.assertEqual(run.call_args.kwargs["event"], "sched:sched_switch")
            self.assertTrue((root / "flame.svg").is_file())

    def test_capture_jfr_writes_artifacts(self):
        """**用例**: JFR 后端解析 ExecutionSample 并出图"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            samples = (
                '{"events":[{"type":"jdk.ExecutionSample","values":{"stackTrace":{"frames":'
                '[{"method":{"type":{"name":"App","package":null},"name":"work"}}]}}}]}'
            )
            result = capture.CaptureResult("jfr", samples, root / "recording.jfr", root / "profile.txt")
            with mock.patch.object(capture, "run_capture", return_value=result):
                code, _, err = self._run(
                    "capture", "--backend", "jfr", "--pid", "42", "--duration", "1", "--output", str(root)
                )
            self.assertEqual(code, 0, err)
            self.assertTrue((root / "flame.svg").is_file())
            self.assertTrue((root / "folded.txt").is_file())

    def test_pgo_plan_json(self):
        """**用例**: pgo plan --format json 输出可解析的 JSON"""
        code, out, _ = self._run(
            "pgo",
            "plan",
            "--lang",
            "rust",
            "--stage",
            "generate",
            "--profile",
            "temp/pgo",
            "--format",
            "json",
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["language"], "rust")
        self.assertIn("RUSTFLAGS", payload["env"])

    def test_pgo_zig_unsupported(self):
        """**用例**: Zig 的 PGO 退出 2 并报不支持"""
        code, _, err = self._run(
            "pgo",
            "plan",
            "--lang",
            "zig",
            "--stage",
            "generate",
            "--profile",
            "temp/pgo",
        )
        self.assertEqual(code, 2)
        self.assertIn("不支持", err)

    def test_pgo_merge_dry_run(self):
        """**用例**: merge --dry-run 只打印命令"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.profraw").write_text("x", encoding="utf-8", newline="\n")
            tool = root / "llvm-profdata"
            tool.write_text("", encoding="utf-8", newline="\n")
            code, out, _ = self._run(
                "pgo",
                "merge",
                "--lang",
                "rust",
                "--input",
                str(root),
                "--output",
                str(root / "out.profdata"),
                "--llvm-profdata",
                str(tool),
                "--dry-run",
            )
        self.assertEqual(code, 0)
        self.assertIn(" merge -o ", out)

    def test_pgo_build_java_dry_run(self):
        """**用例**: Java build --dry-run 自动把 --pgo-instrument 插进 native-image"""
        code, out, _ = self._run(
            "pgo",
            "build",
            "--lang",
            "java",
            "--stage",
            "generate",
            "--profile",
            "temp/default.iprof",
            "--dry-run",
            "--",
            "native-image",
            "-o",
            "app",
        )
        self.assertEqual(code, 0)
        self.assertIn("--pgo-instrument", out)

    def test_pgo_detect(self):
        """**用例**: pgo detect 输出二进制判断结果"""
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "app"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64 + b"\x00GCC: (GNU) 15.2.0\x00")
            code, out, _ = self._run("pgo", "detect", "--binary", str(binary), "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["family"], "gcc")
        self.assertEqual(payload["format"], "elf")

    def test_pgo_plan_auto_binary(self):
        """**用例**: plan --toolchain auto 用二进制判断工具链"""
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "app"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64 + b"\x00GCC: (GNU) 15.2.0\x00")
            code, out, _ = self._run(
                "pgo",
                "plan",
                "--lang",
                "cpp",
                "--stage",
                "generate",
                "--profile",
                str(Path(temp) / "pgo"),
                "--toolchain",
                "auto",
                "--binary",
                str(binary),
                "--format",
                "json",
            )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["toolchain"], "gcc")

    def test_missing_required_argument(self):
        """**用例**: 缺必需参数由 argparse 退出 2"""
        with self.assertRaises(SystemExit) as ctx:
            with contextlib.redirect_stderr(io.StringIO()):
                cli.main(["flame"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
