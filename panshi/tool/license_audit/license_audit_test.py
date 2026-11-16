# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""license_audit 的离线用例: 组件去重、待办落盘、markdown 表格解析."""

from __future__ import annotations

import tempfile
import unittest
from importlib.metadata import Distribution
from pathlib import Path
from typing import cast

from . import notices, todo
from .handlers import cpp as cpp_scanner
from .handlers import python as py_scanner
from .report import DIRECT, Component, Report


def _component(lang: str, name: str, version: str) -> Component:
    """造一条只填语言、名字与版本的组件记录

    :param lang: 语言键
    :param name: 组件名
    :param version: 版本
    :return: 组件记录
    """
    return Component(lang, name, version)


class ReportTest(unittest.TestCase):
    def test_component_dedupe_keeps_distinct_versions(self):
        """**用例**: 同语言同名同版本去重, 不同版本各留一条
        """
        session = Report()
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.1"))
        self.assertEqual(len(session.components), 2)

    def test_components_by_language(self):
        """**用例**: 按语言取组件, 不串语言
        """
        session = Report()
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("go", "golang.org/x/text", "0.3.0"))
        self.assertEqual([c.name for c in session.components_by("go")],
                         ["golang.org/x/text"])

    def test_issue_dedupe(self):
        """**用例**: 同一句待办重复登记只留一条
        """
        session = Report()
        session.add_issue("补录 foo 的许可证文本")
        session.add_issue("补录 foo 的许可证文本")
        self.assertEqual(session.issues, ["补录 foo 的许可证文本"])


class TodoTest(unittest.TestCase):
    def test_dump_writes_then_removes_when_empty(self):
        """**用例**: 有待办时落盘, 待办清空后删除已存在的清单
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            path = todo.dump(root, ["补录 foo 的许可证文本"])
            self.assertIsNotNone(path)
            assert path is not None  # unittest 断言不收窄 Optional, 这行给类型检查用
            self.assertIn("- [ ] 补录 foo 的许可证文本",
                          path.read_text(encoding="utf-8"))

            self.assertIsNone(todo.dump(root, []))
            self.assertFalse((root / todo.TODO_FILENAME).exists())


class ScanDirsTest(unittest.TestCase):
    """python 扫描器的目录推导: 按目标仓库自己的包配置, 不绑定某个固定布局."""

    def test_packages_find_include(self):
        """**用例**: 按 `packages.find.include` 前缀推出扫描目录, 无关目录不进
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools.packages.find]\ninclude = ["alpha", "alpha.*", "beta"]\n',
                encoding="utf-8",
            )
            for name in ("alpha", "beta", "docs"):
                (root / name).mkdir()
            self.assertEqual(py_scanner._scan_dirs(root), ("alpha", "beta"))

    def test_package_dir_prefix(self):
        """**用例**: `package-dir` 的 src 布局前缀并入扫描目录
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools]\npackage-dir = {"" = "src"}\npackages = ["pkg"]\n',
                encoding="utf-8",
            )
            (root / "src" / "pkg").mkdir(parents=True)
            self.assertEqual(py_scanner._scan_dirs(root), ("src/pkg",))

    def test_fallback_to_packages_on_disk(self):
        """**用例**: 无 pyproject 时按顶层 `__init__.py` 兜底, 构建目录不算
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name in ("pkg", "docs", "build"):
                (root / name).mkdir()
            (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
            (root / "docs" / "__init__.py").write_text("", encoding="utf-8")
            (root / "build" / "__init__.py").write_text("", encoding="utf-8")
            # 无 pyproject 时按顶层 __init__.py 兜底, 构建目录不算
            self.assertEqual(py_scanner._scan_dirs(root), ("docs", "pkg"))

    def test_internal_top_names_covers_unshipped_package(self):
        """**用例**: 未随包分发的项目内目录也算内部顶层名, 不误报第三方
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[tool.setuptools.packages.find]\ninclude = ["shipped"]\n', encoding="utf-8"
            )
            for name in ("shipped", "lab"):
                (root / name).mkdir()
                (root / name / "__init__.py").write_text("", encoding="utf-8")
            names = py_scanner._internal_top_names(root)
            self.assertIn("shipped", names)
            self.assertIn("lab", names)

    def test_internal_top_names_covers_root_package(self):
        """仓库根自身即包 (package-dir 把包名映射到 ".") 时, [project].name 也算内部名."""
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo-pkg"\n[tool.setuptools]\n'
                'packages = ["demo_pkg"]\npackage-dir = {"demo_pkg" = "."}\n',
                encoding="utf-8",
            )
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "__init__.py").write_text("", encoding="utf-8")
            (root / "sub" / "mod.py").write_text(
                "from demo_pkg import other\n", encoding="utf-8"
            )
            self.assertIn("demo_pkg", py_scanner._internal_top_names(root))
            self.assertEqual(py_scanner.scan_third_party_imports(root, set()), set())


class _FakeMetadata:
    """metadata 的最小替身: 只要 get / get_all."""

    def __init__(self, **fields):
        """**建替身**: 以关键字形式记元数据字段

        :param fields: 元数据键值(如 `License-Expression`)
        """
        self._fields = fields

    def get(self, key, default=None):
        """取一个元数据字段

        :param key: 字段名
        :param default: 缺省值
        :return: 字段取值
        """
        return self._fields.get(key, default)

    def get_all(self, key):
        """取一个可多值元数据字段

        :param key: 字段名
        :return: 取值列表; 未提供时为空列表
        """
        return self._fields.get(key) or []


class _FakeDist:
    def __init__(self, **fields):
        """**建替身**: 只挂 metadata

        :param fields: 元数据键值
        """
        self.metadata = _FakeMetadata(**fields)


class MetadataLicenseTest(unittest.TestCase):
    """许可证类型取证: 短标识优先, 整段全文时退回 OSI 分类器."""

    def _license_of(self, **fields) -> str:
        """按给定元数据字段跑一次许可证取证

        :param fields: 元数据键值
        :return: 取证结果; 未标注时为空串
        """
        dist = cast(Distribution, _FakeDist(**fields))
        return py_scanner._metadata_license(dist)

    def test_expression_wins(self):
        """**用例**: `License-Expression` 优先于 `License` 头
        """
        fields = {"License-Expression": "BSD-3-Clause", "License": "MIT"}
        self.assertEqual(self._license_of(**fields), "BSD-3-Clause")

    def test_short_header_kept(self):
        """**用例**: `License` 头里的短标识原样采用
        """
        self.assertEqual(self._license_of(License="Apache-2.0"), "Apache-2.0")

    def test_full_text_falls_back_to_classifier(self):
        """**用例**: 头里是整段全文时退回 OSI 分类器取证
        """
        text = (
            "Copyright (c) 2005-2025, NumPy Developers.\nAll rights reserved.\n\n"
            "Redistribution and use in source and binary forms, with or without modification, are permitted."
        )
        self.assertEqual(
            self._license_of(License=text, Classifier=["License :: OSI Approved :: BSD License"]),
            "BSD License",
        )

    def test_unlabelled_returns_empty(self):
        """**用例**: 元数据未标注许可证时返回空串
        """
        self.assertEqual(self._license_of(), "")


class HandlerReturnCodeTest(unittest.TestCase):
    """缺依赖只进待办, 不能把返回码置 1 —— 否则整段表格会被丢弃."""

    def test_uninstalled_dependency_keeps_exit_code_zero(self):
        """**用例**: 依赖未安装只进待办, 返回码仍为 0
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\ndependencies = ["definitely-not-installed-xyz"]\n',
                encoding="utf-8",
            )
            report = Report()
            code = py_scanner.run(root, report)
            self.assertEqual(code, 0)
            self.assertTrue(any("未安装" in issue for issue in report.issues))


class ConanDepsTest(unittest.TestCase):
    """conan 依赖图过滤: 根节点是本仓自身, 不能算第三方组件."""

    def test_root_consumer_and_build_context_are_skipped(self):
        """**用例**: 根节点与 build 上下文的依赖都被剔除, 只留 host 第三方
        """
        graph = {
            "root": {"0": "foundations/0.0.0"},
            "nodes": {
                "0": {"ref": "foundations/0.0.0", "context": "host", "recipe": "Consumer"},
                "1": {"ref": "spdlog/1.12.0#abc", "context": "host", "recipe": "Cache"},
                "2": {"ref": "gtest/1.14.0#def", "context": "build", "recipe": "Cache"},
                "3": {"ref": "", "context": "host", "recipe": "Cache"},
            },
        }
        deps = cpp_scanner.external_deps(graph)
        self.assertEqual([(d["name"], d["version"]) for d in deps], [("spdlog", "1.12.0")])


class ClosureNoteTest(unittest.TestCase):
    """闭包分组缺履行注文时必须一直报待办, 不能因文件里已有空组而静默."""

    def _report(self):
        """造一份只含一个 Rust 直接依赖的会话

        :return: 已登记的会话
        """
        report = Report()
        report.add_component(Component("rust", "chrono", "0.4.45", "MIT", role=DIRECT))
        report.mark_ok("rust", True)
        return report

    def test_rust_direct_table_needs_no_copyright_column(self):
        """**用例**: 三列的 Rust 直接依赖表不产生「版权 / 主页」待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = self._report()
            notices.refresh(root, report)
            # 骨架的 Rust 直接依赖表为三列, 不产生「版权 / 主页」待办
            self.assertFalse(any("chrono" in i and "版权" in i for i in report.issues))

    def test_missing_note_reported_every_run(self):
        """**用例**: 履行注文为空时每轮都要报待办, 不因组已存在而静默
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            first = self._report()
            notices.refresh(root, first)
            self.assertTrue(any("履行注文" in issue for issue in first.issues))

            # 第二次: 文件里已有该组但注文仍为空, 待办必须继续出现
            second = self._report()
            notices.refresh(root, second)
            self.assertTrue(any("履行注文" in issue for issue in second.issues))


class NoticesTemplateTest(unittest.TestCase):
    """声明文件缺失时按模板自动生成骨架, 且生成后可被刷新流程直接使用."""

    def test_template_covers_all_sections(self):
        """**用例**: 生成的骨架覆盖全部区段, 围栏各只出现一次, LF 收尾
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            created = notices.write_template(root)
            self.assertIsNotNone(created)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            # 只数独立成行的围栏: 「文档结构与维护边界」的表格会内联引用同样的围栏名
            lines = text.splitlines()
            for start, end, _, _ in notices._SECTIONS:
                self.assertEqual(lines.count(start), 1, start)
                self.assertEqual(lines.count(end), 1, end)
            raw = (root / notices.NOTICES_FILENAME).read_bytes()
            self.assertNotIn(b"\r", raw)  # 仓库约定 LF
            self.assertTrue(raw.endswith(b"\n"))

    def test_template_file_is_shipped(self):
        """骨架是随包发行的独立 md: 存在、LF 收尾、每个围栏独立一行."""
        self.assertTrue(notices._TEMPLATE_FILE.is_file())
        raw = notices._TEMPLATE_FILE.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        lines = raw.decode("utf-8").splitlines()
        for start, end, _, _ in notices._SECTIONS:
            self.assertEqual(lines.count(start), 1, start)
            self.assertEqual(lines.count(end), 1, end)

    def test_template_does_not_overwrite(self):
        """**用例**: 声明文件已存在时不覆盖人工正文
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            md = root / notices.NOTICES_FILENAME
            md.write_text("# 人工正文\n", encoding="utf-8", newline="\n")
            self.assertIsNone(notices.write_template(root))
            self.assertEqual(md.read_text(encoding="utf-8"), "# 人工正文\n")

    def test_refresh_generates_template_and_reports_todo(self):
        """**用例**: 缺声明文件时刷新自动生成骨架并登记待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            notices.refresh(root, report)
            self.assertTrue((root / notices.NOTICES_FILENAME).is_file())
            self.assertTrue(any("已按模板生成骨架" in issue for issue in report.issues))

    def test_refresh_renders_into_generated_template(self):
        """**用例**: 生成骨架后同一轮即把组件表格渲染进去
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            report.add_component(Component("python", "requests", "2.34.2", "Apache-2.0"))
            report.mark_ok("python", True)
            notices.refresh(root, report)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("| requests | 2.34.2 | Apache-2.0 |  |", text)
            self.assertIn("python", report.rendered_sections)


class NoticesTest(unittest.TestCase):
    def test_split_cells_trims_edges(self):
        """**用例**: 表格行拆单元格时去掉首尾竖线与空白
        """
        self.assertEqual(notices._split_cells("| a | b |"), ["a", "b"])

    def test_separator_row_detection(self):
        """**用例**: 分隔行与数据行能区分
        """
        self.assertTrue(notices._is_sep_row("| --- | :---: |"))
        self.assertFalse(notices._is_sep_row("| name | license |"))

    def test_strip_dev_note(self):
        """**用例**: 组件名后括号里的 dev 注被剥掉, 无注原样返回
        """
        self.assertEqual(notices._strip_dev_note("criterion（dev 依赖，仅测试）"),
                         "criterion")
        self.assertEqual(notices._strip_dev_note("serde"), "serde")

    def test_cargo_purl(self):
        """**用例**: cargo crate 的 purl 按 `pkg:cargo/<name>@<version>` 生成
        """
        self.assertEqual(notices._purl_cargo("serde", "1.0.0"),
                         "pkg:cargo/serde@1.0.0")


if __name__ == "__main__":
    unittest.main()
