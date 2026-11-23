# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""header 遍历范围的用例: docs / temp 目录不论在哪一级都不写头, 点名即强制."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .cli import check as cli_check
from .cli import run as cli_run
from .core import (
    configure,
    filter_ignored,
    iter_source_files,
    load_config,
    load_ignore,
    match_ignore,
    process_file,
    transform,
)
from .handlers.python import PythonHandler
from .handlers.zig import ZigHandler


def _write(path: Path, text: str = "") -> Path:
    """在临时目录里建文件(含父目录), 返回该路径

    :param path: 目标文件路径
    :param text: 写入内容
    :return: 写入后的路径
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TraversalScopeTest(unittest.TestCase):
    def test_docs_and_temp_skipped_at_any_level(self):
        """**用例**: `docs` / `temp` 目录不论嵌在哪一级都不进遍历结果
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "panshi" / "own.py")
            _write(root / "docs" / "x.py")
            _write(root / "panshi" / "docs" / "deeper" / "y.py")
            _write(root / "docs" / "Docs" / "z.py")
            _write(root / "temp" / "probe.py")
            _write(root / "panshi" / "data" / "temp" / "nested.py")

            self.assertEqual(iter_source_files([root], (".py",)), [own])

    def test_zig_build_dirs_skipped(self):
        """**用例**: `.zig-cache` 与 `zig-out` 下是构建产物, 其中的 `.zig` 不进遍历结果
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "src" / "main.zig")
            _write(root / ".zig-cache" / "o" / "dependencies.zig")
            _write(root / "zig-out" / "lib" / "gen.zig")

            self.assertEqual(iter_source_files([root], (".zig",)), [own])

    def test_same_named_file_is_not_a_dir(self):
        """**用例**: 与排除目录同名的**文件**(`docs.py` / `temp.py`)照常处理
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            own = _write(root / "temp.py")
            docs = _write(root / "docs.py")

            self.assertEqual(iter_source_files([root], (".py",)), [docs, own])

    def test_named_paths_force_processing(self):
        """**用例**: 显式点名的文件或其所在目录仍照常处理, 排除只作用于遍历
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            doc_src = _write(root / "docs" / "x.py")
            temp_src = _write(root / "temp" / "probe.py")

            self.assertEqual(iter_source_files([root / "docs"], (".py",)), [doc_src])
            self.assertEqual(iter_source_files([temp_src], (".py",)), [temp_src])


class EmptyFileTest(unittest.TestCase):
    """空文件同样写头, 写模式与检查模式口径一致."""

    def setUp(self):
        """配好头部要素 (transform / process_file 依赖全局生效值)"""
        configure(prefix="Copyright (C)", holder="Quant1X <wangfengxy@sina.cn>", spdx_id="MIT")

    def test_empty_text_gets_header(self):
        """**用例**: 空文本按纯新增写头: 编码声明 + 版权行 + SPDX 行, 且以换行收尾
        """
        result = transform("", PythonHandler(), 2026)
        assert result is not None
        text, action = result
        self.assertEqual(action, "add")
        self.assertTrue(text.startswith("# -*- coding: UTF-8 -*-\n"))
        self.assertTrue(text.endswith("\n"))
        self.assertTrue(PythonHandler().has_target_header(text, 2026))

    def test_empty_file_written_then_passes_check(self):
        """**用例**: 0 字节文件落盘写头后, 检查模式认它已合规
        """
        with tempfile.TemporaryDirectory() as home:
            path = _write(Path(home) / "empty.py")
            self.assertEqual(path.stat().st_size, 0)

            result = process_file(path, PythonHandler(), 2026)
            self.assertEqual(result.status, "add")
            text = path.read_text(encoding="utf-8")
            self.assertTrue(PythonHandler().has_target_header(text, 2026))


class IgnoreTest(unittest.TestCase):
    """忽略清单: 命中即整文件不碰, 写头与 --check 同一份判定."""

    def setUp(self):
        """配好头部要素 (写头判定依赖全局生效值)"""
        configure(prefix="Copyright (C)", holder="Quant1X <wangfengxy@sina.cn>", spdx_id="MIT")

    def _config(self, root: Path, *patterns: str) -> None:
        """在仓库根写 license-header.toml 的 [ignore].paths

        :param root: 仓库根
        :param patterns: 忽略模式
        """
        body = "[ignore]\npaths = [" + "".join(f'"{p}", ' for p in patterns) + "]\n"
        _write(root / "license-header.toml", body)

    def test_pattern_matching(self):
        """**用例**: 忽略清单按锚定 globstar 匹配 (完整语义表见 mpr.base.globmatch_test)
        """
        self.assertTrue(match_ignore("mpr/3rd/stb.h", ["mpr/3rd/**"]))
        self.assertTrue(match_ignore("stb.h", ["**/*.h"]))
        self.assertFalse(match_ignore("x/mpr/3rd/a.h", ["mpr/3rd/**"]))
        self.assertFalse(match_ignore("libs/sub/stb.h", ["libs/*.h"]))

    def test_load_ignore_normalizes_patterns(self):
        """**用例**: 反斜杠转 `/`，前导 `./` 与前导 `/` 去掉（模式本来就锚定仓库根）
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _write(
                root / "license-header.toml",
                '[ignore]\npaths = ["./libs/**", "/mpr/3rd/**", "a\\\\b\\\\c.h"]\n',
            )
            self.assertEqual(load_ignore(root), ("libs/**", "mpr/3rd/**", "a/b/c.h"))

    def test_load_ignore_without_config(self):
        """**用例**: 没有 license-header.toml 时忽略清单为空
        """
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(load_ignore(Path(home)), ())

    def test_load_ignore_reads_with_standard_config_present(self):
        """**用例**: 标准项目配置存在时 [ignore] 段照读 (不是仅兜底)
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _write(root / "pyproject.toml", '[project]\nname = "x"\n')
            self._config(root, "mpr/3rd/**")
            self.assertEqual(load_ignore(root), ("mpr/3rd/**",))

    def test_write_leaves_ignored_file_untouched(self):
        """**用例**: 写模式跳过命中文件, 第三方版权原样保留, 其余照常写头
        """
        third_party = "# Copyright (c) 2007 John Doe\n// stb style\n"
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            self._config(root, "third_party/**")
            vendor = _write(root / "third_party" / "stb_image.h", third_party)
            own = _write(root / "pkg" / "mod.py", "x = 1\n")

            self.assertEqual(cli_run([root], False, 2026, root), 0)
            self.assertEqual(vendor.read_text(encoding="utf-8"), third_party)
            self.assertIn("# SPDX-License-Identifier: MIT", own.read_text(encoding="utf-8"))

    def test_check_passes_with_ignored_file(self):
        """**用例**: --check 不把命中文件判成缺失, 退出码 0
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            self._config(root, "third_party/**")
            _write(root / "third_party" / "stb_image.h", "// upstream\n")

            self.assertEqual(cli_check([root], 2026, root), 0)

    def test_ignore_only_config_is_valid(self):
        """**用例**: 只含 [ignore] 的配置文件正常解析 (元数据段缺省由标准配置提供)
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            self._config(root, "libs/**")

            self.assertEqual(load_config(root / "license-header.toml"), {})
            self.assertEqual(load_ignore(root), ("libs/**",))

    def test_filter_keeps_original_order(self):
        """**用例**: 过滤后两组都保持原顺序
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            a = _write(root / "a.py")
            b = _write(root / "vendor" / "b.py")
            c = _write(root / "c.py")
            files = [a, b, c]

            kept, ignored = filter_ignored(files, ["vendor/**"], root)
            self.assertEqual(kept, [a, c])
            self.assertEqual(ignored, [b])


class ZigHandlerTest(unittest.TestCase):
    """zig: 头部置顶, `//!` 文档注释与声明不被误删, 重复执行幂等."""

    SOURCE = (
        "//! 模块说明。\n"
        "\n"
        "const std = @import(\"std\");\n"
    )

    def setUp(self):
        """配好头部要素 (transform 依赖全局生效值)"""
        configure(prefix="Copyright (C)", holder="Quant1X <wangfengxy@sina.cn>", spdx_id="MIT")

    def test_header_precedes_doc_comment(self):
        """**用例**: 无头部的 zig 文件写入版权行与 SPDX 行, 且位于 `//!` 之上
        """
        result = transform(self.SOURCE, ZigHandler(), 2026)
        assert result is not None
        text, action = result
        self.assertEqual(action, "add")
        self.assertTrue(text.startswith("// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>\n"))
        self.assertIn("//! 模块说明。", text)
        self.assertLess(text.index("SPDX-License-Identifier"), text.index("//! 模块说明。"))

    def test_second_pass_is_noop(self):
        """**用例**: 已含目标头部的 zig 文本再跑一次返回 None (不叠加)
        """
        first = transform(self.SOURCE, ZigHandler(), 2026)
        assert first is not None
        self.assertIsNone(transform(first[0], ZigHandler(), 2026))

    def test_old_header_replaced(self):
        """**用例**: 旧版权头部整段替换, 不保留旧行也不重复
        """
        old = (
            "// Copyright (C) 2025 Someone Else\n"
            "// SPDX-License-Identifier: Apache-2.0\n"
            "\n"
            "//! 模块说明。\n"
        )
        result = transform(old, ZigHandler(), 2026)
        assert result is not None
        text, action = result
        self.assertEqual(action, "update")
        self.assertNotIn("Someone Else", text)
        self.assertNotIn("Apache-2.0", text)
        self.assertEqual(text.count("SPDX-License-Identifier"), 1)


if __name__ == "__main__":
    unittest.main()
