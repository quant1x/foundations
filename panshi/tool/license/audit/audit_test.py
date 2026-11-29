# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""audit 的离线用例: 组件去重与版本收敛、归档清理、待办落盘、markdown 表格解析."""

from __future__ import annotations

import contextlib
import hashlib
import io
import subprocess
import tarfile
import tempfile
import unittest
from importlib.metadata import Distribution
from pathlib import Path
from typing import cast
from unittest import mock

from . import archive, license_text, notices, todo
from .handlers import cpp as cpp_scanner
from .handlers import go as go_scanner
from .handlers import java as java_scanner
from .handlers import python as py_scanner
from .handlers import rust as rust_scanner
from .report import (
    DIRECT,
    Component,
    Report,
    latest_components,
    latest_index,
    version_key,
)


def _component(lang: str, name: str, version: str) -> Component:
    """造一条只填语言、名字与版本的组件记录

    :param lang: 语言键
    :param name: 组件名
    :param version: 版本
    :return: 组件记录
    """
    return Component(lang, name, version)


class ReportTest(unittest.TestCase):
    def test_component_dedupe_keeps_latest_version(self):
        """**用例**: 同语言同名只留最高版本, 重复登记不叠加
        """
        session = Report()
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.0"))
        session.add_component(_component("rust", "serde", "1.0.1"))
        self.assertEqual([c.version for c in session.components], ["1.0.1"])

    def test_component_dedupe_compares_numerically(self):
        """**用例**: 版本比较按数值段, `1.10.0` 高于 `1.9.0` 而不是按字典序
        """
        session = Report()
        session.add_component(_component("rust", "syn", "1.10.0"))
        session.add_component(_component("rust", "syn", "1.9.0"))
        self.assertEqual([c.version for c in session.components], ["1.10.0"])

    def test_component_keeps_distinct_languages(self):
        """**用例**: 同名组件分属不同语言时各自保留
        """
        session = Report()
        session.add_component(_component("rust", "regex", "1.0.0"))
        session.add_component(_component("go", "regex", "2.0.0"))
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

    def test_declare_keeps_names_without_components(self):
        """**用例**: 声明面登记与组件表分离, 未安装的依赖名也留在声明面
        """
        session = Report()
        session.declare("python", ["requests", "pandas"])
        self.assertEqual(session.declared_by("python"), {"requests", "pandas"})
        self.assertEqual(session.components, [])


class VersionKeyTest(unittest.TestCase):
    """版本号排序: 数字段按数值比, 预发布低于同号正式版."""

    def test_numeric_segments(self):
        """**用例**: `1.10.0` 高于 `1.9.0` (按数值而不是字典序)
        """
        self.assertGreater(version_key("1.10.0"), version_key("1.9.0"))

    def test_release_beats_prerelease(self):
        """**用例**: 同号正式版高于预发布 (`1.0.0` > `1.0.0rc1`)
        """
        self.assertGreater(version_key("1.0.0"), version_key("1.0.0rc1"))

    def test_go_pseudo_version(self):
        """**用例**: go 伪版本(`v0.0.0-<时间>-<哈希>`)高于其基版本
        """
        self.assertGreater(
            version_key("v0.0.0-20240101120000-abcdef"), version_key("v0.0.0")
        )

    def test_empty_is_lowest(self):
        """**用例**: 空版本号视为最旧
        """
        self.assertLess(version_key(""), version_key("0.0.1"))


class LatestTest(unittest.TestCase):
    """同一库的多个版本只留最高版本."""

    def test_latest_index_by_name(self):
        """**用例**: 每个名字取最高版本
        """
        index = latest_index([("serde", "1.0.0"), ("serde", "1.0.10"), ("regex", "1.5.0")])
        self.assertEqual(index, {"serde": "1.0.10", "regex": "1.5.0"})

    def test_latest_components_keeps_first_seen_order(self):
        """**用例**: 去重后按首次出现保序, 版本取最高
        """
        comps = [
            _component("rust", "serde", "1.0.0"),
            _component("rust", "regex", "1.5.0"),
            _component("rust", "serde", "1.0.10"),
        ]
        self.assertEqual([c.version for c in latest_components(comps)], ["1.0.10", "1.5.0"])


def _make_archive(root: Path, lang: str, *names: str) -> None:
    """在临时仓库里造若干 `<name>-<version>` 归档目录

    :param root: 临时仓库根
    :param lang: 语言键
    :param names: 归档目录名
    """
    for name in names:
        target = root / "third_party" / "licenses" / lang / name
        target.mkdir(parents=True, exist_ok=True)
        (target / "LICENSE").write_text("text\n", encoding="utf-8")


def _archive_names(root: Path, lang: str):
    """归档目录下的子目录名(升序)

    :param root: 临时仓库根
    :param lang: 语言键
    :return: 子目录名列表
    """
    base = root / "third_party" / "licenses" / lang
    return sorted(p.name for p in base.iterdir())


class ArchivePruneTest(unittest.TestCase):
    """归档目录: 同一库只留最新版本, 归属不明的目录不动."""

    def test_old_version_dir_removed(self):
        """**用例**: 低于保留版本的归档目录被删除, 保留版本与其余库不动
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "serde-1.0.0", "serde-1.0.10", "regex-1.5.0")
            removed = archive.prune_stale(root, "rust", [Component("rust", "serde", "1.0.10")])
            self.assertEqual([p.name for p in removed], ["serde-1.0.0"])
            self.assertEqual(_archive_names(root, "rust"), ["regex-1.5.0", "serde-1.0.10"])

    def test_name_with_hyphen_matched_by_longest_name(self):
        """**用例**: 库名自带连字符时按最长匹配拆名与版本
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "java", "protobuf-java-3.1.0", "protobuf-java-3.2.0")
            removed = archive.prune_stale(root, "java", [Component("java", "protobuf-java", "3.2.0")])
            self.assertEqual([p.name for p in removed], ["protobuf-java-3.1.0"])

    def test_unknown_dir_kept(self):
        """**用例**: 匹配不上任何组件名的目录(来源不明)原样保留
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "manual-notes-9.9.9")
            removed = archive.prune_stale(root, "rust", [Component("rust", "serde", "1.0.10")])
            self.assertEqual(removed, [])
            self.assertEqual(_archive_names(root, "rust"), ["manual-notes-9.9.9"])

    def test_split_dir_name_versions(self):
        """**用例**: 目录名拆分: 已知名最长匹配优先, 否则取右起版本样分段
        """
        self.assertEqual(
            archive.split_dir_name("protobuf-java-3.1.0", ["protobuf-java"]),
            ("protobuf-java", "3.1.0"),
        )
        self.assertEqual(archive.split_dir_name("syn-3.0.10"), ("syn", "3.0.10"))
        self.assertEqual(archive.split_dir_name("windows-core-0.62.2"), ("windows-core", "0.62.2"))
        self.assertIsNone(archive.split_dir_name("NOTICE"))


class ArchiveCheckTest(unittest.TestCase):
    """审计校验: 归档目录与声明版本一一对应 (同一语言同一库只留一个版本)."""

    def test_aligned_archive_passes(self):
        """**用例**: 目录与声明版本一致时不报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "serde-1.0.10")
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10")]
            )
            self.assertEqual(issues, [])

    def test_missing_dir_reported(self):
        """**用例**: 声明为已归档却缺目录时报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "third_party" / "licenses" / "rust").mkdir(parents=True)
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10")]
            )
            self.assertEqual(len(issues), 1)
            self.assertIn("serde-1.0.10", issues[0])

    def test_missing_dir_of_unarchived_component_silent(self):
        """**用例**: 未归档组件(缺文本已另有待办)不再重复报目录缺失
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "third_party" / "licenses" / "rust").mkdir(parents=True)
            comp = Component("rust", "serde", "1.0.10", archived=False)
            self.assertEqual(archive.check_archives(root, "rust", [comp]), [])

    def test_multiple_versions_reported(self):
        """**用例**: 同一库存在两个版本目录时报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "serde-1.0.0", "serde-1.0.10")
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10")]
            )
            self.assertEqual(len(issues), 1)
            self.assertIn("多个版本", issues[0])

    def test_multiple_versions_higher_than_declared_reported(self):
        """**用例**: 归档版本高于声明时提示扫描环境较旧, 先重跑而不是直接删目录
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "matplotlib-3.10.9", "matplotlib-3.11.2")
            issues = archive.check_archives(
                root, "python", [Component("python", "matplotlib", "3.10.9")]
            )
            self.assertEqual(len(issues), 1)
            self.assertIn("3.11.2 高于", issues[0])
            self.assertIn("环境比归档时旧", issues[0])

    def test_multiple_versions_undeclared_reported(self):
        """**用例**: 库已不在声明里时提示删除全部目录, 不提「与声明一致的一个版本」
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "python-dotenv-1.1.1", "python-dotenv-1.2.3")
            issues = archive.check_archives(root, "python", [])
            self.assertEqual(len(issues), 1)
            self.assertIn("已不在本次", issues[0])
            self.assertNotIn("未声明", issues[0])

    def test_version_mismatch_reported(self):
        """**用例**: 目录版本高于声明版本(未被清理)时提示扫描环境较旧
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "serde-2.0.0")
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10")]
            )
            self.assertEqual(len(issues), 1)
            self.assertIn("高于本次声明的 1.0.10", issues[0])

    def test_lower_single_dir_reported_as_mismatch(self):
        """**用例**: 目录版本低于声明(未被清理)时仍按版本不一致报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "serde-0.9.0")
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10")]
            )
            self.assertEqual(len(issues), 1)
            self.assertIn("不一致", issues[0])

    def test_unknown_library_single_dir_silent(self):
        """**用例**: 归属不明且只有一个版本的目录不打扰(已移除依赖等人工确认)
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "rust", "manual-notes-9.9.9")
            issues = archive.check_archives(
                root, "rust", [Component("rust", "serde", "1.0.10", archived=False)]
            )
            self.assertEqual(issues, [])


class ArchivePruneUndeclaredTest(unittest.TestCase):
    """声明面外的归档目录: 依赖移除或改名后自动删除."""

    def test_removed_dependency_dir_deleted(self):
        """**用例**: 名字不在声明面的目录被删, 声明内的保留
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "apscheduler-3.11.3", "pandas-2.3.3")

            removed = archive.prune_undeclared(root, "python", ["pandas"], ["pandas", "apscheduler", "python-dotenv"])
            self.assertEqual([p.name for p in removed], ["apscheduler-3.11.3"])
            self.assertEqual(_archive_names(root, "python"), ["pandas-2.3.3"])

    def test_all_versions_of_removed_library_deleted(self):
        """**用例**: 未声明的库有多个版本时一并删除
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "python-dotenv-1.1.1",
                          "python-dotenv-1.2.3", "python-dotenv-1.2.4")

            removed = archive.prune_undeclared(root, "python", ["pandas"], ["pandas", "apscheduler", "python-dotenv"])
            self.assertEqual(len(removed), 3)
            self.assertEqual(_archive_names(root, "python"), [])

    def test_name_normalization_keeps_declared(self):
        """**用例**: 大小写与分隔符差异不误删 (PyYAML/pyyaml、python-dotenv/python_dotenv)
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "PyYAML-6.0.2", "python-dotenv-1.2.4")

            removed = archive.prune_undeclared(root, "python", ["pyyaml", "python_dotenv"], ["pyyaml", "python_dotenv"])
            self.assertEqual(removed, [])
            self.assertEqual(_archive_names(root, "python"), ["PyYAML-6.0.2", "python-dotenv-1.2.4"])

    def test_empty_declared_keeps_everything(self):
        """**用例**: 声明面为空(清单读不到)时一个目录都不动
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "pandas-2.3.3")

            self.assertEqual(archive.prune_undeclared(root, "python", [], ["pandas"]), [])
            self.assertEqual(_archive_names(root, "python"), ["pandas-2.3.3"])

    def test_unparsable_dir_kept(self):
        """**用例**: 拆不出 `<name>-<version>` 的目录不动 (人工补录/来源不明)
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "NOTICE")

            self.assertEqual(archive.prune_undeclared(root, "python", ["pandas"], ["pandas", "apscheduler", "python-dotenv"]), [])
            self.assertEqual(_archive_names(root, "python"), ["NOTICE"])

    def test_vendored_dir_outside_managed_kept(self):
        """**用例**: 机器区段没声明过的 vendored 归档, 即使不在依赖图里也保留
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "cpp", "pandas-1.0.0",
                          "moodycamel-concurrentqueue-36c5755")

            removed = archive.prune_undeclared(
                root, "cpp", ["pandas"], ["pandas"]
            )
            self.assertEqual(removed, [])
            self.assertEqual(_archive_names(root, "cpp"),
                             ["moodycamel-concurrentqueue-36c5755", "pandas-1.0.0"])

    def test_empty_managed_keeps_everything(self):
        """**用例**: 旧文件没有机器区段时安全默认是不删任何目录
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "cpp", "pandas-1.0.0")

            self.assertEqual(archive.prune_undeclared(root, "cpp", ["pandas"], []), [])
            self.assertEqual(_archive_names(root, "cpp"), ["pandas-1.0.0"])

    def test_machine_names_limit_cleanup_scope(self):
        """**用例**: 清理范围取旧机器区段, vendored 目录不在依赖图也保留
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            report.add_component(Component("cpp", "pandas", "1.0.0", "MIT"))
            report.mark_ok("cpp", True)
            notices.refresh(root, report)
            _make_archive(root, "cpp", "pandas-1.0.0", "vendored-lib-deadbeef")

            managed = notices.component_names(root, "cpp")
            removed = archive.prune_undeclared(root, "cpp", ["pandas"], managed)
            self.assertEqual(removed, [])
            self.assertEqual(_archive_names(root, "cpp"),
                             ["pandas-1.0.0", "vendored-lib-deadbeef"])

    def test_full_reconcile_leaves_no_issue(self):
        """**用例**: 先删未声明、再删低版本, 收尾校验不再报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            _make_archive(root, "python", "apscheduler-3.11.3", "pandas-2.3.1", "pandas-2.3.3")
            comps = [Component("python", "pandas", "2.3.3")]

            archive.prune_undeclared(root, "python", ["pandas"], ["pandas", "apscheduler", "python-dotenv"])
            archive.prune_stale(root, "python", comps)
            self.assertEqual(archive.check_archives(root, "python", comps), [])
            self.assertEqual(_archive_names(root, "python"), ["pandas-2.3.3"])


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

    def _report(self, license: str = "MIT"):
        """造一份只含一个 Rust 直接依赖的会话

        :param license: 组件的许可证表达式
        :return: 已登记的会话
        """
        report = Report()
        report.add_component(Component("rust", "chrono", "0.4.45", license, role=DIRECT))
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

    def test_permissive_note_generated_automatically(self):
        """**用例**: 宽松 / AND 表达式自动生成履行注文, 不再报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = self._report()
            notices.refresh(root, report)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("### MIT（单一许可，按 MIT 履行）", text)
            self.assertFalse(any("履行注文" in issue for issue in report.issues))

    def test_missing_note_reported_every_run(self):
        """**用例**: 只有 copyleft 选项的 OR 组仍需人工判断, 每轮都报待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            first = self._report("GPL-3.0 OR LGPL-3.0")
            notices.refresh(root, first)
            self.assertTrue(any("履行注文" in issue for issue in first.issues))

            # 第二次: 文件里已有该组但注文仍为空, 待办必须继续出现
            second = self._report("GPL-3.0 OR LGPL-3.0")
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

    def test_template_fills_project_info(self):
        """**用例**: 骨架的项目名 / 持有人 / 许可按目标仓库的 pyproject 填充
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo-pkg"\nlicense = "Apache-2.0"\n'
                'authors = [{ name = "Demo Org", email = "dev@example.com" }]\n',
                encoding="utf-8",
                newline="\n",
            )
            notices.write_template(root)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("demo-pkg 本体版权与许可见根", text)
            self.assertIn("（版权持有人 Demo Org <dev@example.com>，许可 Apache-2.0）", text)
            self.assertNotIn("panshi 本体", text)
            self.assertNotIn("{{", text)

    def test_template_falls_back_without_config(self):
        """**用例**: 无标准项目配置时占位符退化为中性表述, 不带生成方的项目信息
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            notices.write_template(root)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("本项目 本体版权与许可见根 `LICENSE`。", text)
            self.assertNotIn("panshi 本体", text)
            self.assertNotIn("{{", text)

    def test_template_drops_attribution_without_holder(self):
        """**用例**: 解析到许可但缺持有人时整段括注去掉, 不留残句
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo-pkg"\nlicense = "MIT"\n',
                encoding="utf-8",
                newline="\n",
            )
            notices.write_template(root)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn("demo-pkg 本体版权与许可见根 `LICENSE`。", text)
            self.assertNotIn("版权持有人", text)
            self.assertNotIn("{{", text)

    def test_refresh_generates_template_and_reports_todo(self):
        """**用例**: 缺声明文件且取不到项目元数据时生成骨架并登记缺项待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            notices.refresh(root, report)
            self.assertTrue((root / notices.NOTICES_FILENAME).is_file())
            self.assertTrue(
                any("已按模板生成骨架" in issue and "PROJECT" in issue for issue in report.issues)
            )

    def test_refresh_with_meta_reports_no_todo(self):
        """**用例**: 头部元数据齐备时生成骨架不登记待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo-pkg"\nlicense = "MIT"\n'
                'authors = [{ name = "Demo Org", email = "dev@example.com" }]\n',
                encoding="utf-8",
                newline="\n",
            )
            report = Report()
            notices.refresh(root, report)
            self.assertTrue((root / notices.NOTICES_FILENAME).is_file())
            self.assertEqual(report.issues, [])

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


class PythonAutomationTest(unittest.TestCase):
    """Python 侧的自动归集: 构建期依赖、import 名映射、主页与 SPDX 文本."""

    def test_build_requirements_names(self):
        """**用例**: build-system.requires 取发行名, 忽略版本与 extras
        """
        data = {"build-system": {"requires": [
            "setuptools>=61", "setuptools_scm[toml]>=8",
        ]}}
        self.assertEqual(py_scanner._build_requirements(data),
                         ["setuptools", "setuptools_scm"])

    def test_import_name_maps_to_declared_distribution(self):
        """**用例**: sklearn 归到已声明的 scikit-learn; 构建依赖 import 不算未声明
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            pkg = root / "demo"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8", newline="\n")
            (pkg / "a.py").write_text(
                "import sklearn\nimport setuptools_scm\n",
                encoding="utf-8", newline="\n",
            )
            with mock.patch.object(
                py_scanner.importlib.metadata, "packages_distributions",
                return_value={"sklearn": ["scikit-learn"]},
            ):
                self.assertEqual(
                    py_scanner.scan_third_party_imports(
                        root, {"scikit-learn"}, {"setuptools_scm"}
                    ),
                    set(),
                )
                self.assertEqual(
                    py_scanner.scan_third_party_imports(root, set(), set()),
                    {"sklearn", "setuptools_scm"},
                )

    def test_metadata_homepage_prefers_repository(self):
        """**用例**: 主页从 Project-URL 取, 优先 homepage/repository 而不是文档页
        """
        class _Meta:
            data = {"Project-URL": [
                "documentation, https://docs.example",
                "repository, https://repo.example",
            ]}

            def get_all(self, key):
                return self.data.get(key, [])

            def get(self, key, default=None):
                return self.data.get(key, default)

        class _Dist:
            metadata = _Meta()

        self.assertEqual(py_scanner._metadata_homepage(cast(Distribution, _Dist())),
                         "https://repo.example")

    def test_fetch_spdx_text_uses_proxy(self):
        """**用例**: 缺许可证文本时按 SPDX 标识取官方文本, GitHub 来源走代理
        """
        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"Apache License\n"

        with mock.patch.object(license_text.urllib.request, "urlopen",
                               return_value=_Resp()) as urlopen:
            spdx, text = license_text.fetch_spdx_text("Apache-2.0")
        self.assertEqual((spdx, text), ("Apache-2.0", "Apache License\n"))
        self.assertIn("v4.gh-proxy.org", urlopen.call_args[0][0].full_url)


class RustMetadataTest(unittest.TestCase):
    """闭包解析严格落在仓库现有的 Cargo.lock 上."""

    def test_cargo_metadata_is_locked(self):
        """**用例**: 解析闭包固定带 `--locked`, 不改写目标项目的 Cargo.lock
        """
        done = subprocess.CompletedProcess([], 0, stdout='{"packages": []}', stderr="")
        with mock.patch.object(rust_scanner.subprocess, "run", return_value=done) as run:
            rust_scanner.cargo_metadata(Path("."))
        cmd = run.call_args[0][0]
        self.assertIn("metadata", cmd)
        self.assertIn("--locked", cmd)

    def test_locked_failure_asks_to_sync(self):
        """**用例**: 锁与清单不同步时提示先同步, 且抛 RuntimeError 以便 cli 继续其余语言
        """
        error = subprocess.CalledProcessError(
            101, ["cargo"], stderr="the lock file needs to be updated but --locked was passed")
        with mock.patch.object(rust_scanner.subprocess, "run", side_effect=error):
            with self.assertRaises(RuntimeError) as raised:
                rust_scanner.cargo_metadata(Path("."))
        message = str(raised.exception)
        self.assertIn("Cargo.lock", message)
        self.assertIn("--locked", message)


class HandlerFailureTest(unittest.TestCase):
    """工具链失败抛 RuntimeError: cli 的 except Exception 兜得住, 其余语言继续."""

    def test_go_list_failure_raises_runtime_error(self):
        """**用例**: `go list` 失败抛 RuntimeError 并提示 go mod tidy
        """
        failed = subprocess.CompletedProcess(["go"], 1, "", "missing go.sum entry")
        with mock.patch.object(go_scanner, "_run", return_value=failed):
            with self.assertRaises(RuntimeError) as raised:
                go_scanner.go_modules(Path("."))
        self.assertIn("go mod tidy", str(raised.exception))

    def test_conan_failure_raises_runtime_error(self):
        """**用例**: conan 调用失败抛 RuntimeError, 不中断整轮审计
        """
        failed = subprocess.CompletedProcess(["conan"], 1, "", "conan: not found")
        with mock.patch.object(cpp_scanner, "_run", return_value=failed):
            with self.assertRaises(RuntimeError):
                cpp_scanner.graph_info(Path("."))


class RustFetchTest(unittest.TestCase):
    """本地缓存缺 crate 时的 crates.io 下载与 SPDX 文本回退."""

    def _crate(self) -> bytes:
        """造一个含根许可证与源码文件的 .crate 字节串

        :return: tar.gz 字节
        """
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for name, body in (
                ("demo-1.0.0/LICENSE", b"MIT\n"),
                ("demo-1.0.0/src/lib.rs", b"//\n"),
            ):
                info = tarfile.TarInfo(name)
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
        return buf.getvalue()

    def test_crate_license_extracted_with_checksum(self):
        """**用例**: 下载 .crate 后按 checksum 校验并取出根目录许可证
        """
        data = self._crate()

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return data

        with mock.patch.object(rust_scanner.urllib.request, "urlopen",
                               return_value=_Resp()):
            files = rust_scanner._download_crate_licenses(
                {"name": "demo", "version": "1.0.0"},
                hashlib.sha256(data).hexdigest(),
            )
        self.assertEqual(files, [("LICENSE", "MIT\n")])

    def test_crate_checksum_mismatch_rejected(self):
        """**用例**: 下载内容与 Cargo.lock sha256 不符时不采用
        """
        data = self._crate()

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return data

        with mock.patch.object(rust_scanner.urllib.request, "urlopen",
                               return_value=_Resp()):
            files = rust_scanner._download_crate_licenses(
                {"name": "demo", "version": "1.0.0"}, "0" * 64
            )
        self.assertEqual(files, [])

    def test_spdx_files_for_expression(self):
        """**用例**: .crate 也没有文本时按表达式里的 SPDX 标识逐个取官方文本
        """
        with mock.patch.object(
            rust_scanner, "fetch_spdx_text",
            side_effect=lambda token: (token, f"{token} text\n"),
        ):
            files = rust_scanner._spdx_license_files("MIT OR Apache-2.0")
        self.assertEqual(files, [
            ("SPDX-Apache-2.0.txt", "Apache-2.0 text\n"),
            ("SPDX-MIT.txt", "MIT text\n"),
        ])


class JavaLayoutTest(unittest.TestCase):
    """Java 扫描目录与内部包按仓库实际布局推导 (不依赖固定 Maven 目录名)."""

    def test_scan_layout_and_internal_packages(self):
        """**用例**: quant1x 式根目录布局推导出主代码/测试目录与内部包前缀
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            src = root / "quant1x" / "id"
            src.mkdir(parents=True)
            (src / "Id.java").write_text(
                "package quant1x.id;\n", encoding="utf-8", newline="\n"
            )
            tests = root / "tests"
            tests.mkdir()
            (tests / "T.java").write_text(
                "package tests;\n", encoding="utf-8", newline="\n"
            )
            main, test = java_scanner._scan_layout(root)
            self.assertEqual((main, test), (("quant1x",), ("tests",)))
            internal = java_scanner._internal_packages(root, main + test)
            self.assertIn("quant1x.id.", internal)
            self.assertIn("tests.", internal)


class NoticesTest(unittest.TestCase):
    def test_component_names_only_from_machine_sections(self):
        """**用例**: 清理白名单只取机器区段, 不含人工表/其它语言
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            report.add_component(Component("python", "requests", "2.34.2", "Apache-2.0"))
            report.mark_ok("python", True)
            notices.refresh(root, report)
            self.assertEqual(notices.component_names(root, "python"), {"requests"})
            self.assertEqual(notices.component_names(root, "cpp"), set())

    def test_parse_closure_accepts_legacy_bold_titles(self):
        """**用例**: 旧文件里加粗的组标题仍能被解析, 升级后平移为真标题
        """
        groups = notices._parse_closure([
            "**MIT（按 MIT 履行）**",
            "",
            "| 组件 | 版本 | purl | sha256 |",
            "| --- | --- | --- | --- |",
            "| serde | 1.0.0 | pkg:cargo/serde@1.0.0 | abc |",
        ])
        self.assertEqual(groups[0]["expr"], "MIT")
        self.assertEqual(groups[0]["note"], "按 MIT 履行")
        self.assertEqual(groups[0]["items"], [("serde", "1.0.0")])

    def test_fulfillment_note_rules(self):
        """**用例**: 履行注文自动生成: 单一/OR 选宽松/AND 同时履行/copyleft 待人工
        """
        self.assertEqual(notices._fulfillment_note("MIT"),
                         "单一许可，按 MIT 履行")
        self.assertEqual(notices._fulfillment_note("Apache-2.0 OR MIT"),
                         "按 MIT 履行")
        self.assertEqual(notices._fulfillment_note("MIT/Apache-2.0"),
                         "按 MIT 履行")
        self.assertEqual(notices._fulfillment_note("Apache-2.0 AND ISC"),
                         "各许可同时适用，同时履行")
        self.assertEqual(notices._fulfillment_note("LGPL-3.0 OR GPL-3.0"), "")

    def test_auto_attribution_fills_empty_cell(self):
        """**用例**: 组件自带版权与主页时自动填第四列, 不再登记待办
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            report.add_component(Component(
                "go", "github.com/x/y", "v1.0.0", "MIT",
                copyright="Copyright (c) 2020 X",
                homepage="https://pkg.go.dev/github.com/x/y",
            ))
            report.mark_ok("go", True)
            notices.refresh(root, report)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn(
                "| github.com/x/y | v1.0.0 | MIT | "
                "（Copyright (c) 2020 X） · <https://pkg.go.dev/github.com/x/y> |",
                text,
            )
            self.assertFalse(
                any("版权/主页信息无法自动确定" in issue for issue in report.issues)
            )

    def test_stale_auto_cell_is_refreshed(self):
        """**用例**: 上次自动填的版权/主页列随本次扫描结果刷新
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            homepage = "https://github.com/x/y"
            for copyright in ("Copyright (c) 2019 Old", "Copyright (c) 2020 New"):
                report = Report()
                report.add_component(Component(
                    "go", "github.com/x/y", "v1.0.0", "MIT",
                    copyright=copyright, homepage=homepage,
                ))
                report.mark_ok("go", True)
                notices.refresh(root, report)
            text = (root / notices.NOTICES_FILENAME).read_text(encoding="utf-8")
            self.assertIn(f"（Copyright (c) 2020 New） · <{homepage}>", text)
            self.assertNotIn("Copyright (c) 2019 Old", text)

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


class GoLicenseTypeTest(unittest.TestCase):
    """Go 模块根许可证正文的类型识别 (口径与 pkg.go.dev 的 licenses 页一致)."""

    MIT = (
        "MIT License\n\nPermission is hereby granted, free of charge, to any person "
        "obtaining a copy of this software...\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", "
        "WITHOUT WARRANTY OF ANY KIND.\n"
    )
    APACHE = "Apache License\nVersion 2.0, January 2004\nhttp://www.apache.org/licenses/\n"
    BSD3 = (
        "Redistribution and use in source and binary forms, with or without "
        "modification, are permitted.\nNeither the name of the copyright holder nor "
        "the names of its contributors may be used to endorse.\n"
    )
    BSD2 = (
        "Redistribution and use in source and binary forms, with or without "
        "modification, are permitted.\n"
    )
    ISC = (
        "Permission to use, copy, modify, and/or distribute this software for any "
        "purpose with or without fee is hereby granted.\n"
    )
    MPL = (
        "Mozilla Public License Version 2.0\n\nThis Source Code Form is subject to "
        "the terms of the Mozilla Public License. If a copy of the MPL was not "
        "distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.\n"
    )
    GPL3 = (
        "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n\nEveryone is permitted "
        "to copy and distribute verbatim copies of this license document.\n"
    )

    def test_single_license_texts(self):
        """**用例**: 常见单许可正文各自识别为对应 SPDX 标识
        """
        self.assertEqual(go_scanner.license_types(self.MIT), ["MIT"])
        self.assertEqual(go_scanner.license_types(self.APACHE), ["Apache-2.0"])
        self.assertEqual(go_scanner.license_types(self.BSD3), ["BSD-3-Clause"])
        self.assertEqual(go_scanner.license_types(self.BSD2), ["BSD-2-Clause"])
        self.assertEqual(go_scanner.license_types(self.ISC), ["ISC"])
        self.assertEqual(go_scanner.license_types(self.MPL), ["MPL-2.0"])
        self.assertEqual(go_scanner.license_types(self.GPL3), ["GPL-3.0"])

    def test_multiple_licenses_in_one_file(self):
        """**用例**: 一份 LICENSE 同时含 Apache 与 MIT 正文时两个都识别, 按字母序
        """
        self.assertEqual(
            go_scanner.license_types(self.APACHE + "\n" + self.MIT),
            ["Apache-2.0", "MIT"],
        )

    def test_mpl_text_does_not_report_gpl(self):
        """**用例**: MPL 正文里引用 GPL 不构成双许可 (缺 GPL 前言时不报 GPL)
        """
        text = self.MPL + "\nThis is compatible with the GNU General Public License.\n"
        self.assertEqual(go_scanner.license_types(text), ["MPL-2.0"])

    def test_unknown_text_is_empty(self):
        """**用例**: 无法识别的正文返回空列表, 由调用方登记待办
        """
        self.assertEqual(go_scanner.license_types("All rights reserved.\n"), [])

    def test_bsd3_with_contributor_clause(self):
        """**用例**: 第三条款写作「contributors may not be used」的 BSD-3 也识别
        """
        text = (
            "Redistribution and use in source and binary forms, with or without "
            "modification, are permitted.\nThe names of its contributors may not be "
            "used to endorse or promote products derived from this software.\n"
        )
        self.assertEqual(go_scanner.license_types(text), ["BSD-3-Clause"])

    def test_copyright_notice_extraction(self):
        """**用例**: 从许可证正文提取版权行, 去重并跳过模板占位
        """
        text = (
            "Copyright (c) 2013, Patrick Mezard\nAll rights reserved.\n"
            "Copyright (c) 2013, Patrick Mezard\n"
        )
        self.assertEqual(license_text.copyright_notice([text]),
                         "Copyright (c) 2013, Patrick Mezard")
        self.assertEqual(
            license_text.copyright_notice(
                ["Copyright (c) 2012-2016 Dave Collins <dave@davec.name>\n"]
            ),
            "Copyright (c) 2012-2016 Dave Collins",
        )
        self.assertEqual(
            license_text.copyright_notice(
                ["Copyright (c) Yasuhiro MATSUMOTO <mattn.jp@gmail.com>\n"]
            ),
            "Copyright (c) Yasuhiro MATSUMOTO",
        )
        self.assertEqual(
            license_text.copyright_notice(
                ["Copyright (c) <year> <copyright holders>\n"]
            ),
            "",
        )
        self.assertEqual(
            license_text.copyright_notice(
                ["Copyright [yyyy] [name of copyright owner]\n"]
            ),
            "",
        )

    def test_copyright_notice_skips_wrapped_lines(self):
        """**用例**: 折行后的 copyright notice / COPYRIGHT HOLDERS 行不当作版权
        """
        text = (
            "copyright notice and this permission notice appear in all copies.\n"
            "COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY.\n"
            "Copyright (c) 2013 Fatih Arslan\n"
        )
        self.assertEqual(license_text.copyright_notice([text]),
                         "Copyright (c) 2013 Fatih Arslan")


class GoModulesTest(unittest.TestCase):
    """go list 输出解析、主模块与本地替换过滤、只读参数."""

    def test_json_stream_parses_consecutive_objects(self):
        """**用例**: `go list -json` 的连续对象流按顺序解析
        """
        objects = go_scanner._json_objects('{"Path":"a"}\n{"Path":"b"}\n')
        self.assertEqual([o["Path"] for o in objects], ["a", "b"])

    def test_go_list_is_read_only(self):
        """**用例**: 取依赖包固定带 `-mod=readonly`, 覆盖目标项目的 -mod=mod
        """
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with mock.patch.object(go_scanner, "_run", return_value=done) as run:
            go_scanner.go_modules(Path("."))
        cmd = run.call_args[0][0]
        self.assertIn("-mod=readonly", cmd)
        self.assertIn("-deps", cmd)
        self.assertIn("-test", cmd)

    def test_filter_main_local_replace_and_std(self):
        """**用例**: 按包所属模块归集, 跳过主模块/标准库/本地替换, 同模块去重
        """
        raw = [
            {"ImportPath": "example.com/main",
             "Module": {"Path": "example.com/main", "Main": True, "Dir": "/tmp/main"}},
            {"ImportPath": "fmt"},
            {"ImportPath": "github.com/a/pkg",
             "Module": {"Path": "github.com/a", "Version": "v1.0.0", "Dir": "/cache/a"}},
            {"ImportPath": "github.com/a/pkg2",
             "Module": {"Path": "github.com/a", "Version": "v1.0.0", "Dir": "/cache/a"}},
            {"ImportPath": "github.com/local/pkg",
             "Module": {"Path": "github.com/local", "Version": "",
                        "Replace": {"Path": "../local", "Dir": "/tmp/local"}}},
            {"ImportPath": "github.com/forked/pkg",
             "Module": {"Path": "github.com/forked", "Version": "v1.0.0",
                        "Replace": {"Path": "github.com/fork", "Version": "v1.2.0",
                                    "Dir": "/cache/fork"}}},
            {"ImportPath": "github.com/pending/pkg",
             "Module": {"Path": "github.com/pending", "Version": "v2.0.0"}},
        ]
        with mock.patch.object(go_scanner, "go_modules", return_value=raw):
            modules = go_scanner.third_party_modules(Path("."))
        self.assertEqual(modules, [
            ("github.com/a", "v1.0.0", Path("/cache/a")),
            ("github.com/forked", "v1.2.0", Path("/cache/fork")),
            ("github.com/pending", "v2.0.0", None),
        ])


class GoArchiveTest(unittest.TestCase):
    """模块缓存许可证文件的复制与陈旧归档清理."""

    def test_copy_license_files_only(self):
        """**用例**: 只复制模块根下的许可证文件, 归档文件去掉只读位
        """
        with tempfile.TemporaryDirectory() as home:
            src = Path(home) / "cache" / "github.com" / "x" / "y"
            src.mkdir(parents=True)
            (src / "LICENSE").write_text("MIT\n", encoding="utf-8", newline="\n")
            (src / "COPYING").write_text("MIT\n", encoding="utf-8", newline="\n")
            (src / "README.md").write_text("no\n", encoding="utf-8", newline="\n")
            target = Path(home) / "third_party" / "licenses" / "go" / "github.com" / "x" / "y"
            files = go_scanner.license_files(src)
            self.assertEqual([f.name for f in files], ["COPYING", "LICENSE"])
            self.assertEqual(go_scanner.copy_licenses(files, target), 2)
            self.assertFalse((target / "README.md").exists())
            self.assertTrue((target / "LICENSE").is_file())

    def test_prune_removes_undeclared_keeps_declared(self):
        """**用例**: 本次不在构建列表的模块归档被删, 声明面目录 (含人工补录) 保留
        """
        with tempfile.TemporaryDirectory() as home:
            base = Path(home) / "third_party" / "licenses" / "go"
            keep = base / "github.com" / "kept" / "mod"
            keep.mkdir(parents=True)
            (keep / "LICENSE").write_text("MIT\n", encoding="utf-8", newline="\n")
            stale = base / "github.com" / "gone" / "mod"
            stale.mkdir(parents=True)
            (stale / "LICENSE").write_text("MIT\n", encoding="utf-8", newline="\n")
            go_scanner.prune_archives(base, [keep])
            self.assertTrue((keep / "LICENSE").is_file())
            self.assertFalse(stale.exists())
            self.assertFalse((base / "github.com" / "gone").exists())

    def test_empty_build_list_clears_archives(self):
        """**用例**: go.mod 已无第三方依赖时, 旧归档目录随本次扫描清掉
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            stale = root / "third_party" / "licenses" / "go" / "github.com" / "gone"
            stale.mkdir(parents=True)
            (stale / "LICENSE").write_text("MIT\n", encoding="utf-8", newline="\n")
            with mock.patch.object(go_scanner, "third_party_modules", return_value=[]):
                self.assertEqual(go_scanner.run(root, Report()), 0)
            self.assertFalse(stale.exists())

    def test_run_archives_and_registers_components(self):
        """**用例**: 扫描写入归档并把模块与识别出的许可类型登记到报告
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            src = root / "cache" / "github.com" / "x" / "y"
            src.mkdir(parents=True)
            (src / "LICENSE").write_text(
                GoLicenseTypeTest.MIT, encoding="utf-8", newline="\n"
            )
            report = Report()
            modules = [("github.com/x/y", "v1.0.0", src)]
            with mock.patch.object(go_scanner, "third_party_modules",
                                   return_value=modules):
                self.assertEqual(go_scanner.run(root, report), 0)
            archived = root / "third_party" / "licenses" / "go" / "github.com" / "x" / "y"
            self.assertTrue((archived / "LICENSE").is_file())
            comp = report.components_by("go")[0]
            self.assertEqual(comp.license, "MIT")
            self.assertEqual(comp.homepage, "https://pkg.go.dev/github.com/x/y")


class GoPkgDevTest(unittest.TestCase):
    """pkg.go.dev licenses 页解析与缓存缺源码时的远程补取."""

    PAGE = (
        '<section class="License" id="lic-0">'
        '<h2 class="go-textTitle"><div id="#lic-0">Apache-2.0, MIT</div></h2>'
        '<pre class="License-contents">\nMIT &amp; Apache\n</pre>'
        "</section>\n"
        '<div class="License-source go-textSubtle">'
        "Source: github.com/x/y@v1.0.0/LICENSE</div>"
    )

    def test_parse_single_file(self):
        """**用例**: 页面的许可类型与全文按 Source 文件名解析出来
        """
        parsed = go_scanner.parse_pkg_licenses(self.PAGE)
        assert parsed is not None
        types, files = parsed
        self.assertEqual(types, ["Apache-2.0", "MIT"])
        self.assertEqual(files, [("LICENSE", "MIT & Apache\n")])

    def test_parse_no_license_page(self):
        """**用例**: 页面没有许可证正文时返回 None, 由调用方保留待办
        """
        self.assertIsNone(go_scanner.parse_pkg_licenses("<p>No license</p>"))

    def test_url_candidates_with_dash(self):
        """**用例**: 仓库名带横线时补「横线后的包名」候选, 模块页与包页各两档
        """
        urls = go_scanner.pkg_license_urls("github.com/pmezard/go-difflib", "v1.0.0")
        self.assertEqual(urls, [
            "https://pkg.go.dev/github.com/pmezard/go-difflib@v1.0.0?tab=licenses",
            "https://pkg.go.dev/github.com/pmezard/go-difflib/difflib@v1.0.0?tab=licenses",
            "https://pkg.go.dev/github.com/pmezard/go-difflib?tab=licenses",
            "https://pkg.go.dev/github.com/pmezard/go-difflib/difflib?tab=licenses",
        ])

    def test_url_candidates_without_dash(self):
        """**用例**: 仓库名无横线时不拼包名, 只有模块页两档
        """
        urls = go_scanner.pkg_license_urls("gitee.com/quant1x/pandas", "v0.0.0")
        self.assertEqual(urls, [
            "https://pkg.go.dev/gitee.com/quant1x/pandas@v0.0.0?tab=licenses",
            "https://pkg.go.dev/gitee.com/quant1x/pandas?tab=licenses",
        ])

    def test_fetch_falls_back_to_next_candidate(self):
        """**用例**: 模块页没有许可证时自动试包页候选
        """
        class _Page:
            def __init__(self, body):
                self._body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._body.encode("utf-8")

        pages = [_Page("<p>not found</p>"), _Page(self.PAGE)]
        with mock.patch.object(go_scanner.urllib.request, "urlopen",
                               side_effect=pages) as urlopen:
            parsed = go_scanner.fetch_pkg_licenses(
                "github.com/pmezard/go-difflib", "v1.0.0"
            )
        assert parsed is not None
        self.assertEqual(parsed[0], ["Apache-2.0", "MIT"])
        self.assertIn("/difflib@v1.0.0?", urlopen.call_args[0][0].full_url)

    def test_cache_miss_fetches_pkg_dev(self):
        """**用例**: 缓存缺源码时从 pkg.go.dev 取类型与全文并归档
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            report = Report()
            modules = [("github.com/x/y", "v1.0.0", None)]
            fetched = (["MIT"], [("LICENSE", "MIT text\n")])
            with mock.patch.object(go_scanner, "third_party_modules",
                                   return_value=modules), \
                    mock.patch.object(go_scanner, "fetch_pkg_licenses",
                                      return_value=fetched):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(go_scanner.run(root, report), 0)
            archived = root / "third_party" / "licenses" / "go" / "github.com" / "x" / "y"
            self.assertEqual((archived / "LICENSE").read_text(encoding="utf-8"),
                             "MIT text\n")
            self.assertEqual([c.license for c in report.components_by("go")], ["MIT"])
            self.assertEqual(report.issues, [])

    def test_cache_hit_does_not_fetch(self):
        """**用例**: 本地缓存有许可证文件时不访问 pkg.go.dev
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            src = root / "cache" / "y"
            src.mkdir(parents=True)
            (src / "LICENSE").write_text(GoLicenseTypeTest.MIT,
                                         encoding="utf-8", newline="\n")
            with mock.patch.object(go_scanner, "third_party_modules",
                                   return_value=[("github.com/x/y", "v1.0.0", src)]), \
                    mock.patch.object(go_scanner, "fetch_pkg_licenses") as fetch:
                go_scanner.run(root, Report())
            fetch.assert_not_called()

    def test_fetch_failure_keeps_todo(self):
        """**用例**: 缓存与 pkg.go.dev 都取不到时保留待办, 不静默通过
        """
        with tempfile.TemporaryDirectory() as home:
            report = Report()
            with mock.patch.object(go_scanner, "third_party_modules",
                                   return_value=[("github.com/x/y", "v1.0.0", None)]), \
                    mock.patch.object(go_scanner, "fetch_pkg_licenses",
                                      return_value=None):
                go_scanner.run(Path(home), report)
            self.assertTrue(any("pkg.go.dev 也未取到" in i for i in report.issues))


if __name__ == "__main__":
    unittest.main()
