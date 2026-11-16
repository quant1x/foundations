# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""layers (vscode_sync 合并引擎) 单元测试: 锁定分层覆盖与按名配对语义.

把「共享层 -> 平台层」的深合并规则钉死，行为不得漂移:

- 对象递归合并、标量由高层覆盖、数组整体替换;
- named_lists 指定的列表 (tasks / configurations / compounds) 先按名字配对再递归
  合并, 新名字追加到末尾, 缺名字的条目退化为「追加」;
- 非 JSON 文件由高层整体覆盖同名文件;
- 非对象根 JSON 与非法 JSON 报错并带上分层源路径;
- 幂等: 内容未变不写盘 (第二次 sync 全 SKIP); --check 下差异只报 DIFF 不写盘;
- 根目录定位: 项目根标记优先 (pyproject.toml → LICENSE → .git), 项目根下无共享层时
  退到共享层持有者, 全不命中退回起点。

用例一律用独立临时目录, 不触碰仓库真实的 .vscode* 分层源, 也不依赖当前平台。
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from .layers import build_output, detect_platform, layer_dirs, resolve_root, sync

DEFAULT_LAYER = ".vscode-default"


def _write(root: Path, layer: str, name: str, text: str) -> None:
    """往某层写一个文本文件(含父目录)

    :param root: 工作区根目录
    :param layer: 层目录名
    :param name: 文件名
    :param text: 文件内容
    """
    path = root / layer / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(root: Path, layer: str, name: str, payload) -> None:
    """往某层写一个 JSON 文件(四空格缩进)

    :param root: 工作区根目录
    :param layer: 层目录名
    :param name: 文件名
    :param payload: 待序列化的对象
    """
    _write(root, layer, name, json.dumps(payload, ensure_ascii=False, indent=4) + "\n")


class MergeSemanticsTest(unittest.TestCase):
    """对象递归 / 数组替换 / 按名配对 / 非 JSON 覆盖."""

    def setUp(self):
        """**建夹具**: 每个用例一份独立临时工作区
        """
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_scalar_and_object_and_array(self):
        """**用例**: 标量由高层覆盖、对象递归合并、数组整体替换
        """
        _write_json(self.root, DEFAULT_LAYER, "settings.json", {
            "cmake.generator": "Ninja",
            "files": {"exclude": {"a": True, "b": False}},
            "list": [1, 2],
            "only.base": True,
        })
        _write_json(self.root, ".vscode-windows", "settings.json", {
            "cmake.generator": "Visual Studio 17 2022",
            "files": {"exclude": {"b": True}},
            "list": [9],
            "only.win": True,
        })
        merged = json.loads(build_output(self.root, "windows")["settings.json"])
        self.assertEqual(merged["cmake.generator"], "Visual Studio 17 2022")
        self.assertEqual(merged["files"], {"exclude": {"a": True, "b": True}})
        self.assertEqual(merged["list"], [9])  # 数组整体替换, 不逐元素合并
        self.assertTrue(merged["only.base"] and merged["only.win"])

    def test_named_list_merge_and_append(self):
        """**用例**: 按名字配对的列表: 同名条目递归合并, 新名字追加到末尾
        """
        _write_json(self.root, DEFAULT_LAYER, "tasks.json", {
            "version": "2.0.0",
            "tasks": [
                {"label": "build", "type": "shell", "command": "bash build-unix.sh"},
                {"label": "unix.only", "command": "true"},
            ],
        })
        _write_json(self.root, ".vscode-windows", "tasks.json", {
            "tasks": [
                {"label": "build", "command": "cmake --build build/debug-dynamic"},
                {"label": "win.only", "command": "echo hi"},
            ],
        })
        tasks = json.loads(build_output(self.root, "windows")["tasks.json"])["tasks"]
        self.assertEqual([t["label"] for t in tasks], ["build", "unix.only", "win.only"])
        # 同名条目递归合并: 未覆盖的字段保留共享层取值
        self.assertEqual(tasks[0]["type"], "shell")
        self.assertEqual(tasks[0]["command"], "cmake --build build/debug-dynamic")

    def test_named_list_without_key_appends(self):
        """**用例**: 缺配对键的条目退化为追加
        """
        _write_json(self.root, DEFAULT_LAYER, "tasks.json", {"tasks": [{"label": "a"}]})
        _write_json(self.root, ".vscode-linux", "tasks.json", {"tasks": [{"command": "orphan"}]})
        tasks = json.loads(build_output(self.root, "linux")["tasks.json"])["tasks"]
        self.assertEqual(tasks, [{"label": "a"}, {"command": "orphan"}])

    def test_launch_compounds_paired_by_name(self):
        """**用例**: `configurations` 与 `compounds` 都按 name 配对合并
        """
        _write_json(self.root, DEFAULT_LAYER, "launch.json", {
            "configurations": [{"name": "gdb", "request": "launch", "MIMode": "gdb"}],
            "compounds": [{"name": "all", "configurations": ["gdb"]}],
        })
        _write_json(self.root, ".vscode-macos", "launch.json", {
            "configurations": [{"name": "gdb", "MIMode": "lldb"}],
            "compounds": [{"name": "all", "stopAll": True}],
        })
        merged = json.loads(build_output(self.root, "macos")["launch.json"])
        self.assertEqual(merged["configurations"][0]["MIMode"], "lldb")
        self.assertEqual(merged["configurations"][0]["request"], "launch")
        self.assertEqual(
            merged["compounds"][0],
            {"name": "all", "configurations": ["gdb"], "stopAll": True},
        )

    def test_named_lists_override_takes_effect(self):
        """换 named_lists 即可换配对规则: 未登记时同名条目退化为整体替换."""
        _write_json(self.root, DEFAULT_LAYER, "tasks.json", {"tasks": [{"label": "a", "keep": 1}]})
        _write_json(self.root, ".vscode-linux", "tasks.json", {"tasks": [{"label": "a", "other": 2}]})
        merged = json.loads(build_output(self.root, "linux", named_lists={})["tasks.json"])
        self.assertEqual(merged["tasks"], [{"label": "a", "other": 2}])

    def test_non_json_file_replaced_wholesale(self):
        """**用例**: 非 JSON 文件由高层整体覆盖同名文件
        """
        _write(self.root, DEFAULT_LAYER, "README.md", "shared\n")
        _write(self.root, ".vscode-linux", "README.md", "linux overlay\n")
        self.assertEqual(build_output(self.root, "linux")["README.md"], "linux overlay\n")

    def test_jsonc_comments_and_trailing_commas(self):
        """分层源按 VS Code 的 JSONC 解析: 注释与尾逗号可用, 产物仍是严格 JSON."""
        _write(self.root, DEFAULT_LAYER, "settings.json", """{
    // 共享层: 构建目录
    "cmake.buildDirectory": "build/debug-dynamic",  // 行尾注释
    /* 块注释
       跨行 */
    "list": [1, 2,],
}""")
        _write(self.root, ".vscode-linux", "settings.json", """{
    // 平台层只需写差异字段
    "cmake.buildDirectory": "build/linux-dynamic",
}""")
        text = build_output(self.root, "linux")["settings.json"]
        merged = json.loads(text)
        self.assertEqual(merged["cmake.buildDirectory"], "build/linux-dynamic")
        self.assertEqual(merged["list"], [1, 2])
        self.assertNotIn("//", text)  # 生成物不带注释, 便于 VS Code 与 diff 直读

    def test_unterminated_block_comment_reports_source_path(self):
        """**用例**: 块注释未闭合时报错信息带分层源文件名
        """
        _write(self.root, DEFAULT_LAYER, "settings.json", '{ /* 忘了闭合\n "a": 1 }')
        with self.assertRaises(ValueError) as ctx:
            build_output(self.root, None)
        self.assertIn("settings.json", str(ctx.exception))

    def test_json_must_be_object(self):
        """**用例**: 根不是对象的 JSON 报错
        """
        _write(self.root, DEFAULT_LAYER, "settings.json", "[]")
        with self.assertRaises(ValueError) as ctx:
            build_output(self.root, None)
        self.assertIn("JSON 配置必须是对象", str(ctx.exception))

    def test_malformed_json_reports_source_path(self):
        """**用例**: 非法 JSON 的报错信息带分层源文件名
        """
        _write(self.root, DEFAULT_LAYER, "settings.json", "{oops")
        with self.assertRaises(ValueError) as ctx:
            build_output(self.root, None)
        self.assertIn("settings.json", str(ctx.exception))


class RootAndLayerTest(unittest.TestCase):
    """根目录定位（两级判定）与层目录优先级."""

    def test_resolve_root_prefers_project_root(self):
        """项目根标记 (pyproject.toml/LICENSE/.git) 优先于"含层的最近祖先"."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
            (root / DEFAULT_LAYER).mkdir()
            nested = root / "src" / "deep"
            nested.mkdir(parents=True)
            self.assertEqual(resolve_root(nested), root.resolve())

    def test_resolve_root_project_root_without_layers_falls_to_layer_holder(self):
        """项目根下没有共享层时退到共享层持有者这一级."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
            inner = root / "inner"
            inner.mkdir()
            (inner / DEFAULT_LAYER).mkdir()
            self.assertEqual(resolve_root(inner), inner.resolve())

    def test_resolve_root_git_marker_counts_as_project_root(self):
        """**用例**: `.git` 也算项目根标记
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / ".git").mkdir()
            (root / DEFAULT_LAYER).mkdir()
            nested = root / "pkg"
            nested.mkdir()
            self.assertEqual(resolve_root(nested), root.resolve())

    def test_resolve_root_walks_up_to_layer_holder(self):
        """**用例**: 无项目根标记时向上找到共享层持有者
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / DEFAULT_LAYER).mkdir()
            nested = root / "src" / "deep"
            nested.mkdir(parents=True)
            self.assertEqual(resolve_root(nested), root.resolve())

    def test_resolve_root_falls_back_to_start(self):
        """**用例**: 全不命中时退回起点目录
        """
        with tempfile.TemporaryDirectory() as tmp:
            start = Path(tmp).resolve()
            self.assertEqual(resolve_root(start), start.resolve())

    def test_layer_dirs_order_and_missing_platform_layer(self):
        """**用例**: 层目录顺序为共享层在前; 平台层缺失时只返回共享层
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / DEFAULT_LAYER).mkdir()
            (root / ".vscode-macos").mkdir()
            self.assertEqual(
                [p.name for p in layer_dirs(root, "macos")],
                [DEFAULT_LAYER, ".vscode-macos"],
            )
            self.assertEqual([p.name for p in layer_dirs(root, "windows")], [DEFAULT_LAYER])
            self.assertEqual([p.name for p in layer_dirs(root, None)], [DEFAULT_LAYER])

    def test_custom_layer_prefix_serves_other_targets(self):
        """换前缀/层名即服务于别的目标: 内核不绑定 VS Code 成品名."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            _write_json(root, "conf-default", "app.json", {"a": 1})
            _write_json(root, "conf-linux", "app.json", {"b": 2})
            merged = build_output(
                root,
                "linux",
                default_layer="conf-default",
                prefix="conf-",
                named_lists={},
            )
            self.assertEqual(json.loads(merged["app.json"]), {"a": 1, "b": 2})

    def test_detect_platform(self):
        """**用例**: 平台键映射到层后缀; 未收录的系统返回 `None`
        """
        self.assertEqual(detect_platform("darwin"), "macos")
        self.assertEqual(detect_platform("win32"), "windows")
        self.assertEqual(detect_platform("msys"), "windows")
        self.assertEqual(detect_platform("linux"), "linux")
        self.assertIsNone(detect_platform("plan9"))


class SyncTest(unittest.TestCase):
    """写盘、幂等与 --check 退出码."""

    def setUp(self):
        """**建夹具**: 两层各写一份 settings.json, 供写盘用例共用
        """
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        _write_json(self.root, DEFAULT_LAYER, "settings.json", {"a": 1})
        _write_json(self.root, ".vscode-linux", "settings.json", {"b": 2})

    def _call(self, check: bool):
        """跑一次 `sync` 并截获标准输出

        :param check: 是否走 `--check`
        :return: `(退出码, 标准输出文本)`
        """
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = sync(self.root, "linux", check)
        return code, buffer.getvalue()

    def test_sync_writes_then_idempotent(self):
        """**用例**: 首次写盘, 再次运行全部 SKIP(幂等)
        """
        code, log = self._call(False)
        self.assertEqual(code, 0, log)
        self.assertIn("[WRITE] .vscode/settings.json", log)
        dest = self.root / ".vscode" / "settings.json"
        self.assertEqual(json.loads(dest.read_text(encoding="utf-8")), {"a": 1, "b": 2})

        code, log = self._call(False)
        self.assertEqual(code, 0, log)
        self.assertIn("[SKIP]", log)
        self.assertNotIn("[WRITE]", log)

    def test_check_reports_diff_without_writing(self):
        """**用例**: `--check` 有差异时报 DIFF、退出码 1, 且不写盘
        """
        code, log = self._call(True)
        self.assertEqual(code, 1, log)
        self.assertIn("[DIFF] .vscode/settings.json", log)
        self.assertFalse((self.root / ".vscode" / "settings.json").exists())

    def test_check_passes_after_sync(self):
        """**用例**: 写盘之后 `--check` 返回 0 并报无变化
        """
        self.assertEqual(self._call(False)[0], 0)
        code, log = self._call(True)
        self.assertEqual(code, 0, log)
        self.assertIn("[OK] 无变化", log)

    def test_missing_layers_returns_one(self):
        """**用例**: 没有任何配置层时退出码 1, 错误行走 stderr
        """
        with tempfile.TemporaryDirectory() as tmp:
            # 缺失与解析失败的错误行走 stderr, stdout 只记进度
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = sync(Path(tmp).resolve(), "linux", False)
            self.assertEqual(code, 1)
            self.assertIn("未找到任何配置层", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
