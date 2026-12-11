# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""md2pdf 用例: 列宽估算、列表缩进规整、整页 HTML 与参数解析.

只跑纯文本与参数层: 真正打印 PDF 要启动无头 Chromium, 不进用例（§7.1 不依赖外部
运行时）, 端到端验证按 `python -m panshi.tool.md2pdf <src.md>` 手工执行.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from .cli import load_col_weights, main
from .pdf import MARGIN_PRESETS, parse_margin
from .render import (
    _require_markdown,
    auto_weight,
    build_html,
    mark_tables,
    normalize_list_indent,
    strip_tags,
)

try:
    import markdown  # noqa: F401

    HAS_MARKDOWN = True
except ImportError:  # pragma: no cover - 开发机装了 markdown 就走不到这里
    HAS_MARKDOWN = False

COLGROUP_WIDTH_RE = re.compile(r"width:([\d.]+)%")


class StripTagsTest(unittest.TestCase):
    """**用例**: 量列宽前把单元格转成纯文本."""

    def test_tags_removed_and_entities_unescaped(self):
        """**用例**: 标签去掉、实体反转义、首尾空白去掉."""
        self.assertEqual(strip_tags(" <b>a&amp;b</b> "), "a&b")

    def test_plain_text_kept(self):
        """**用例**: 不含标签的文本原样返回."""
        self.assertEqual(strip_tags("模块"), "模块")


class AutoWeightTest(unittest.TestCase):
    """**用例**: 列宽权重的下限与内容采样上限."""

    def test_short_header_hits_floor(self):
        """**用例**: 短表头且无内容时取下限 4.0, 不会算出零宽列."""
        self.assertEqual(auto_weight("模块", []), 4.0)

    def test_sample_length_capped(self):
        """**用例**: 内容采样封顶 60 字符, 超长单元格不会独占整页宽."""
        self.assertAlmostEqual(auto_weight("x", ["y" * 200]), 34.4)


class NormalizeListIndentTest(unittest.TestCase):
    """**用例**: 2 空格缩进的列表翻倍成 4 空格, 围栏代码块内不动."""

    def test_nested_item_doubled(self):
        """**用例**: 缩进 2 空格的子项变成 4 空格, 顶层项不变."""
        self.assertEqual(normalize_list_indent("- a\n  - b"), "- a\n    - b")

    def test_ordered_and_blockquote(self):
        """**用例**: 有序列表与引用块里的列表同样翻倍, 引用符保留."""
        self.assertEqual(normalize_list_indent("> - a\n>   - b"), "> - a\n>     - b")
        self.assertEqual(normalize_list_indent("  1. x"), "    1. x")

    def test_fenced_code_untouched(self):
        """**用例**: 围栏代码块里的缩进属于代码本身, 一字不改."""
        text = "```\n  - x\n```\n  - y"
        self.assertEqual(normalize_list_indent(text), "```\n  - x\n```\n    - y")

    def test_top_level_item_untouched(self):
        """**用例**: 顶格列表项没有缩进可翻倍, 原样保留."""
        self.assertEqual(normalize_list_indent("* a"), "* a")


class MarkTablesTest(unittest.TestCase):
    """**用例**: 表格补 colgroup 与列宽占比."""

    def test_colgroup_inserted(self):
        """**用例**: 每列一个 `<col>`, 列宽合计 100%."""
        html = (
            "<table><thead><tr><th>模块</th><th>状态</th></tr></thead>"
            "<tbody><tr><td>A</td><td>可用</td></tr></tbody></table>"
        )
        out = mark_tables(html, {})
        self.assertIn("<colgroup>", out)
        widths = [float(w) for w in COLGROUP_WIDTH_RE.findall(out)]
        self.assertEqual(len(widths), 2)
        self.assertAlmostEqual(sum(widths), 100.0, places=1)

    def test_custom_weight_widens_column(self):
        """**用例**: 命中 `weights` 的表头按给定权重加宽."""
        html = (
            "<table><thead><tr><th>模块</th><th>状态</th></tr></thead>"
            "<tbody><tr><td>A</td><td>可用</td></tr></tbody></table>"
        )
        widths = [float(w) for w in COLGROUP_WIDTH_RE.findall(mark_tables(html, {"模块": 30}))]
        self.assertGreater(widths[0], widths[1])

    def test_table_without_header_kept(self):
        """**用例**: 没有表头行的表格算不出列宽, 原样保留."""
        html = "<table><tr><td>x</td></tr></table>"
        self.assertEqual(mark_tables(html, {}), html)


class ParseMarginTest(unittest.TestCase):
    """**用例**: CSS 简写页边距拆成四边值."""

    def test_single_value(self):
        """**用例**: 一个值四边相同."""
        self.assertEqual(
            parse_margin("25mm"),
            {"top": "25mm", "right": "25mm", "bottom": "25mm", "left": "25mm"},
        )

    def test_two_values(self):
        """**用例**: 两个值先上下、后左右."""
        self.assertEqual(
            parse_margin("12mm 10mm"),
            {"top": "12mm", "right": "10mm", "bottom": "12mm", "left": "10mm"},
        )

    def test_four_values(self):
        """**用例**: 四个值依次为上、右、下、左."""
        self.assertEqual(
            parse_margin(MARGIN_PRESETS["gb"]),
            {"top": "37mm", "right": "26mm", "bottom": "35mm", "left": "28mm"},
        )

    def test_three_values_rejected(self):
        """**用例**: 三个值不符合 CSS 简写口径, 直接报错."""
        with self.assertRaisesRegex(ValueError, "1 / 2 / 4"):
            parse_margin("1mm 2mm 3mm")


class LoadColWeightsTest(unittest.TestCase):
    """**用例**: 列宽配置的读取与非法输入."""

    def test_reads_mapping(self):
        """**用例**: 数字与字符串数字都转成浮点权重."""
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "w.json"
            path.write_text(json.dumps({"模块": 30, "状态": "10"}), encoding="utf-8")
            self.assertEqual(load_col_weights(str(path)), {"模块": 30.0, "状态": 10.0})

    def test_missing_file(self):
        """**用例**: 文件不存在时报 ValueError（由 CLI 转成退出码 2）."""
        with self.assertRaisesRegex(ValueError, "读取列宽配置失败"):
            load_col_weights("没有这个文件.json")

    def test_non_object(self):
        """**用例**: 顶层不是对象时报错, 不静默当成空配置."""
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "w.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "JSON 对象"):
                load_col_weights(str(path))

    def test_non_numeric_weight(self):
        """**用例**: 权重不是数字时报错."""
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "w.json"
            path.write_text(json.dumps({"模块": "宽"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "必须是数字"):
                load_col_weights(str(path))


@unittest.skipUnless(HAS_MARKDOWN, "未安装 markdown, 跳过 HTML 渲染用例")
class BuildHtmlTest(unittest.TestCase):
    """**用例**: 整页 HTML 的表格、删除线、目录与纸张."""

    def test_table_and_strikethrough(self):
        """**用例**: 表格补上列宽, `~~文字~~` 转成 `<del>`."""
        html = build_html("| 列 | 值 |\n| --- | --- |\n| a | b |\n\n~~删掉~~\n", weights={})
        self.assertIn("<colgroup>", html)
        self.assertIn("<del>删掉</del>", html)

    def test_page_size_landscape(self):
        """**用例**: 横向时 `@page` 的 size 带上 landscape."""
        html = build_html("# 标题\n", weights={}, page_size="A3", landscape=True)
        self.assertIn("@page { size: A3 landscape; }", html)

    def test_toc_after_first_heading(self):
        """**用例**: 目录放在首个一级标题之后, 只列二级及以下."""
        html = build_html("# 标题\n\n## 小节\n\n正文\n", weights={}, toc=True)
        self.assertLess(html.index("</h1>"), html.index('class="toc"'))
        self.assertIn("小节", html)

    def test_toc_depth_one_lists_headings(self):
        """**用例**: `toc_depth` 小于 2 时目录只列一级标题."""
        html = build_html("# 标题\n\n## 小节\n", weights={}, toc=True, toc_depth=1)
        self.assertIn('class="toc"', html)
        self.assertIn("标题", html)

    def test_no_toc_when_disabled(self):
        """**用例**: 未开 `--toc` 时不出目录块."""
        self.assertNotIn('class="toc"', build_html("# 标题\n", weights={}))


class MissingDependencyTest(unittest.TestCase):
    """**用例**: 缺可选依赖时报出安装命令, 不静默降级."""

    def test_markdown_missing(self):
        """**用例**: 缺 `markdown` 时报错并给出 `panshi[pdf]`."""
        with mock.patch.dict(sys.modules, {"markdown": None}):
            with self.assertRaisesRegex(RuntimeError, r"panshi\[pdf\]"):
                _require_markdown()

    def test_playwright_missing(self):
        """**用例**: 缺 `playwright` 时报错并提示装 Chromium."""
        with mock.patch.dict(sys.modules, {"playwright": None}):
            from .pdf import _require_playwright

            with self.assertRaisesRegex(RuntimeError, "playwright install chromium"):
                _require_playwright()


class CliTest(unittest.TestCase):
    """**用例**: 与文件系统打交道的入口分支（不启动浏览器）."""

    def test_missing_source_exit_code(self):
        """**用例**: 源文件不存在时退出码为 2, 报错信息带路径."""
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            main(["没有这个文件.md"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("源文件不存在", err.getvalue())

    def test_bad_margin_exit_code(self):
        """**用例**: 页边距段数不对时退出码为 2."""
        with tempfile.TemporaryDirectory() as home:
            src = Path(home) / "a.md"
            src.write_text("# 标题\n", encoding="utf-8", newline="\n")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                main([str(src), "--margin", "1mm 2mm 3mm"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
