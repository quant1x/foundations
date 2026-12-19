# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""render 用例: 命令组装、成功判定与失败约定（外部 archify 进程用 mock 替代）."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import render
from .render import ArchifyRenderError, build_command, render_diagram

LAUNCHER = ("node.exe", "archify.mjs")


class BuildCommandTest(unittest.TestCase):
    """**用例**: argv 组装与质量档校验."""

    def test_architecture_command_with_defaults(self):
        """**用例**: 固定 architecture 类型、位置参数与质量档."""
        command = build_command(LAUNCHER, Path("in.json"), Path("out.html"))
        self.assertEqual(
            command,
            [
                "node.exe",
                "archify.mjs",
                "render",
                "architecture",
                "in.json",
                "out.html",
                "--quality",
                "showcase",
            ],
        )

    def test_optional_quality_and_repo_root(self):
        """**用例**: `--repo-root` 仅显式给出时追加."""
        command = build_command(
            LAUNCHER,
            Path("in.json"),
            Path("out.html"),
            quality="standard",
            repo_root=Path("repo"),
        )
        self.assertEqual(command[-4:], ["--quality", "standard", "--repo-root", "repo"])

    def test_unknown_quality_rejected(self):
        """**用例**: 未知质量档抛 ValueError, 不发子进程."""
        with self.assertRaises(ValueError):
            build_command(LAUNCHER, Path("in.json"), Path("out.html"), quality="draft")


class RenderDiagramTest(unittest.TestCase):
    """**用例**: 子进程返回码与产物落盘的判定."""

    def test_success_returns_output_path(self):
        """**用例**: 退出码 0 且产物存在时返回 HTML 路径."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.json"
            dst = Path(tmp) / "out.html"
            src.write_text("{}", encoding="utf-8")
            dst.write_text("<html></html>", encoding="utf-8")
            completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            with mock.patch.object(render.subprocess, "run", return_value=completed) as run:
                result = render_diagram(src, dst, launcher=LAUNCHER, repo_root=tmp)
            self.assertEqual(result, dst)
            requested = run.call_args.args[0]
            self.assertEqual(requested[:4], [*LAUNCHER, "render", "architecture"])
            self.assertEqual(requested[-2:], ["--repo-root", tmp])

    def test_nonzero_exit_uses_stderr(self):
        """**用例**: 非零退出时带退出码与 stderr 尾部报错."""
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.CompletedProcess(args=[], returncode=3, stdout="", stderr="schema error")
            with mock.patch.object(render.subprocess, "run", return_value=completed):
                with self.assertRaises(ArchifyRenderError) as caught:
                    render_diagram(Path(tmp) / "in.json", Path(tmp) / "out.html", launcher=LAUNCHER)
        message = str(caught.exception)
        self.assertIn("退出码 3", message)
        self.assertIn("schema error", message)

    def test_nonzero_exit_falls_back_to_stdout(self):
        """**用例**: stderr 为空时用 stdout 作为失败细节."""
        completed = subprocess.CompletedProcess(args=[], returncode=1, stdout="stdout detail", stderr="")
        with mock.patch.object(render.subprocess, "run", return_value=completed):
            with self.assertRaises(ArchifyRenderError) as caught:
                render_diagram("in.json", "out.html", launcher=LAUNCHER)
        self.assertIn("stdout detail", str(caught.exception))

    def test_nonzero_exit_without_output(self):
        """**用例**: stdout 与 stderr 均为空时不拼空细节."""
        completed = subprocess.CompletedProcess(args=[], returncode=1, stdout="  ", stderr="")
        with mock.patch.object(render.subprocess, "run", return_value=completed):
            with self.assertRaises(ArchifyRenderError) as caught:
                render_diagram("in.json", "out.html", launcher=LAUNCHER)
        self.assertEqual(str(caught.exception), "archify 渲染失败（退出码 1）")

    def test_zero_exit_without_artifact_fails(self):
        """**用例**: 退出码 0 但目标 HTML 未生成时不算成功."""
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "out.html"
            with mock.patch.object(render.subprocess, "run", return_value=completed):
                with self.assertRaises(ArchifyRenderError) as caught:
                    render_diagram(Path(tmp) / "in.json", dst, launcher=LAUNCHER)
        self.assertIn("未生成 HTML", str(caught.exception))

    def test_launch_oserror_wrapped(self):
        """**用例**: 进程无法启动时转成渲染错误."""
        with mock.patch.object(render.subprocess, "run", side_effect=OSError("not found")):
            with self.assertRaises(ArchifyRenderError) as caught:
                render_diagram("in.json", "out.html", launcher=LAUNCHER)
        self.assertIn("无法启动", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
