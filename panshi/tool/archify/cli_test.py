# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""cli 用例: 参数解析、默认输出路径与退出码映射（archify 调用用 mock 替代）."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from panshi import __version__

from . import cli
from .cli import default_output, main
from .locate import ArchifyNotFoundError
from .render import ArchifyRenderError


class DefaultOutputTest(unittest.TestCase):
    """**用例**: 默认输出路径推导."""

    def test_json_suffix_replaced(self):
        """**用例**: `.json` 换成 `.html`."""
        self.assertEqual(default_output(Path("docs/app.json")), Path("docs/app.html"))

    def test_suffixless_appends_html(self):
        """**用例**: 没有后缀时追加 `.html`."""
        self.assertEqual(default_output(Path("docs/app")), Path("docs/app.html"))


class MainTest(unittest.TestCase):
    """**用例**: CLI 退出码与输出."""

    def test_success_prints_output(self):
        """**用例**: 正常路径传参并打印 `[OK] <dst>`."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "app.json"
            src.write_text("{}", encoding="utf-8")
            dst = Path(tmp) / "app.html"
            out = io.StringIO()
            with (
                mock.patch.object(cli, "find_archify", return_value=["node", "archify.mjs"]) as find,
                mock.patch.object(cli, "render_diagram", return_value=dst) as render,
                redirect_stdout(out),
            ):
                code = main([
                    str(src),
                    str(dst),
                    "--quality",
                    "standard",
                    "--repo-root",
                    tmp,
                    "--archify",
                    "custom.mjs",
                ])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), f"[OK] {dst}")
        find.assert_called_once_with("custom.mjs")
        render.assert_called_once_with(
            src,
            dst,
            launcher=["node", "archify.mjs"],
            quality="standard",
            repo_root=Path(tmp),
        )

    def test_default_destination_next_to_input(self):
        """**用例**: 省略输出时落到输入同目录的 `.html`."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "app.json"
            src.write_text("{}", encoding="utf-8")
            with (
                mock.patch.object(cli, "find_archify", return_value=["archify"]) as find,
                mock.patch.object(cli, "render_diagram") as render,
                redirect_stdout(io.StringIO()),
            ):
                code = main([str(src)])
        self.assertEqual(code, 0)
        find.assert_called_once_with(None)
        self.assertEqual(render.call_args.args[:2], (src, src.with_suffix(".html")))
        self.assertEqual(render.call_args.kwargs["quality"], "showcase")
        self.assertIsNone(render.call_args.kwargs["repo_root"])

    def test_missing_input_exits_2(self):
        """**用例**: 输入 JSON 不存在按参数错误退出 2."""
        with tempfile.TemporaryDirectory() as tmp:
            stderr = io.StringIO()
            with redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
                main([str(Path(tmp) / "absent.json")])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("输入 JSON 不存在", stderr.getvalue())

    def test_locate_failure_returns_1(self):
        """**用例**: 找不到 archify 时输出 `[FAIL]` 并退出 1."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "app.json"
            src.write_text("{}", encoding="utf-8")
            stderr = io.StringIO()
            with (
                mock.patch.object(cli, "find_archify", side_effect=ArchifyNotFoundError("missing")),
                redirect_stderr(stderr),
            ):
                code = main([str(src)])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] missing", stderr.getvalue())

    def test_render_failure_returns_1(self):
        """**用例**: archify 渲染失败时输出 `[FAIL]` 并退出 1."""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "app.json"
            src.write_text("{}", encoding="utf-8")
            stderr = io.StringIO()
            with (
                mock.patch.object(cli, "find_archify", return_value=["archify"]),
                mock.patch.object(cli, "render_diagram", side_effect=ArchifyRenderError("bad schema")),
                redirect_stderr(stderr),
            ):
                code = main([str(src)])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] bad schema", stderr.getvalue())

    def test_version_flag(self):
        """**用例**: `-V` 输出版本号后退出 0."""
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as caught:
            main(["-V"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn(f"labs-archify {__version__}", out.getvalue())


if __name__ == "__main__":
    unittest.main()
