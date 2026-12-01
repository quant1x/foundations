# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/pgo.py 的用例."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.profile import pgo
from panshi.tool.profile.errors import MissingToolError, ProfileError, UnsupportedError


class PgoPlanTest(unittest.TestCase):
    """四语言参数表."""

    def test_rust_generate_and_use(self):
        """**用例**: Rust generate/use 分别给出 profile-generate 与 profile-use"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            generate = pgo.plan("rust", "generate", root / "pgo")
            self.assertIn("-Cprofile-generate=", generate.env["RUSTFLAGS"])
            profile = root / "merged.profdata"
            profile.write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("rust", "use", profile)
        self.assertIn("-Cprofile-use=", use.env["RUSTFLAGS"])
        self.assertIn("-Cllvm-args=-pgo-warn-missing-function", use.env["RUSTFLAGS"])

    def test_cpp_clang(self):
        """**用例**: C++ clang 的 generate/use 参数与 CMake 提示"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            generate = pgo.plan("cpp", "generate", root / "pgo")
            self.assertEqual(generate.env["CFLAGS"], generate.env["CXXFLAGS"])
            self.assertEqual(generate.env["CFLAGS"], generate.env["LDFLAGS"])
            self.assertTrue(generate.env["CFLAGS"].startswith("-fprofile-generate="))
            profile = root / "merged.profdata"
            profile.write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("cpp", "use", profile)
        self.assertIn("-fprofile-use=", use.env["CXXFLAGS"])
        self.assertNotIn("LDFLAGS", use.env)

    def test_use_profile_missing_or_empty(self):
        """**用例**: use 阶段缺 profile 或 profile 为空时抛 ProfileError"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(ProfileError):
                pgo.plan("rust", "use", root / "missing.profdata")
            empty = root / "empty.profdata"
            empty.write_text("", encoding="utf-8", newline="\n")
            with self.assertRaises(ProfileError):
                pgo.plan("cpp", "use", empty)

    def test_cpp_gcc(self):
        """**用例**: GCC 用 -fprofile-generate/-fprofile-use 与 -fprofile-correction"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            generate = pgo.plan("cpp", "generate", root / "pgo", toolchain="gcc")
            self.assertEqual(generate.toolchain, "gcc")
            self.assertTrue(generate.env["CFLAGS"].startswith("-fprofile-generate="))
            self.assertEqual(generate.env["CFLAGS"], generate.env["LDFLAGS"])
            profile = root / "pgo"
            profile.mkdir()
            (profile / "app.gcda").write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("cpp", "use", profile, toolchain="gcc")
        self.assertIn("-fprofile-use=", use.env["CXXFLAGS"])
        self.assertIn("-fprofile-correction", use.env["CXXFLAGS"])
        self.assertNotIn("LDFLAGS", use.env)

    def test_cpp_msvc(self):
        """**用例**: MSVC 用 /GL + /LTCG:PGI 生成、/LTCG:PGO + /PGD 使用"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = root / "app.pgd"
            generate = pgo.plan("cpp", "generate", profile, toolchain="msvc")
            self.assertEqual(generate.toolchain, "msvc")
            self.assertEqual(generate.cflags, ("/GL",))
            self.assertIn("/LTCG:PGI", generate.ldflags)
            self.assertIn(f"/PGD:{profile}", generate.ldflags)
            profile.write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("cpp", "use", profile, toolchain="msvc")
        self.assertIn("/LTCG:PGO", use.ldflags)
        self.assertIn(f"/PGD:{profile}", use.ldflags)

    def test_cpp_rejects_unknown_toolchain(self):
        """**用例**: 未支持的 C++ 工具链显式报错"""
        with tempfile.TemporaryDirectory() as temp:
            for toolchain in ("icc", "clang-cl"):
                with self.subTest(toolchain=toolchain), self.assertRaises(UnsupportedError):
                    pgo.plan("cpp", "generate", Path(temp) / "pgo", toolchain=toolchain)

    def test_go(self):
        """**用例**: Go generate 给 go test 命令, use 给 -pgo"""
        with tempfile.TemporaryDirectory() as temp:
            profile = Path(temp) / "default.pgo"
            generate = pgo.plan("go", "generate", profile)
            self.assertEqual(generate.commands[0][:4], ("go", "test", "-run=NONE", "-bench=."))
            self.assertTrue(generate.commands[0][4].startswith("-cpuprofile="))
            profile.write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("go", "use", profile)
        self.assertTrue(use.env["GOFLAGS"].startswith("-pgo="))

    def test_zig_unsupported(self):
        """**用例**: Zig 任何阶段都抛 UnsupportedError"""
        for stage in pgo.STAGES:
            with self.subTest(stage=stage), self.assertRaises(UnsupportedError):
                pgo.plan("zig", stage, "temp/pgo")

    def test_invalid_language_or_stage(self):
        """**用例**: 未知语言与阶段抛 ProfileError"""
        with self.assertRaises(ProfileError):
            pgo.plan("kotlin", "generate", "temp/pgo")
        with self.assertRaises(ProfileError):
            pgo.plan("rust", "build", "temp/pgo")

    def test_plan_auto_from_binary(self):
        """**用例**: --toolchain auto 从二进制判断 GCC"""
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "app"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64 + b"\x00GCC: (GNU) 15.2.0\x00")
            plan_value = pgo.plan("cpp", "generate", Path(temp) / "pgo", toolchain="auto", binary=binary)
        self.assertEqual(plan_value.toolchain, "gcc")
        self.assertTrue(plan_value.env["CFLAGS"].startswith("-fprofile-generate="))

    def test_plan_auto_requires_binary(self):
        """**用例**: auto 既没有二进制也没有命令时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            pgo.plan("cpp", "generate", "temp/pgo", toolchain="auto")

    def test_plan_auto_rejects_non_cpp_binary(self):
        """**用例**: 二进制被判为 Rust 时不能当 C++ 工具链"""
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "app"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64 + b"\x00rust_eh_personality\x00")
            with self.assertRaises(UnsupportedError):
                pgo.plan("cpp", "generate", Path(temp) / "pgo", toolchain="auto", binary=binary)

    def test_build_auto_from_command(self):
        """**用例**: build 从命令第一个词判断 g++ / cl"""
        gcc = pgo.build("cpp", "generate", "temp/pgo", ["g++", "-O2"], toolchain="auto", dry_run=True)
        self.assertEqual(gcc.toolchain, "gcc")
        msvc = pgo.build("cpp", "generate", "tmp.pgd", ["cl", "/O2"], toolchain="auto", dry_run=True)
        self.assertEqual(msvc.toolchain, "msvc")

    def test_merge_auto_infers_gcc_and_msvc(self):
        """**用例**: merge --toolchain auto 按输入后缀判断工具链"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            gcc_dir = root / "gcc"
            gcc_dir.mkdir()
            (gcc_dir / "a.gcda").write_text("x", encoding="utf-8", newline="\n")
            gcc_dir2 = root / "gcc2"
            gcc_dir2.mkdir()
            (gcc_dir2 / "a.gcda").write_text("x", encoding="utf-8", newline="\n")
            with mock.patch.object(pgo.process, "require_tool", return_value="gcov-tool"):
                argv = pgo.merge("cpp", [gcc_dir, gcc_dir2], root / "out", toolchain="auto", dry_run=True)
            self.assertEqual(argv[0], "gcov-tool")
            msvc_dir = root / "msvc"
            msvc_dir.mkdir()
            (msvc_dir / "a.pgc").write_text("x", encoding="utf-8", newline="\n")
            with mock.patch.object(pgo.process, "require_tool", return_value="pgomgr"):
                argv = pgo.merge("cpp", [msvc_dir], root / "out.pgd", toolchain="auto", dry_run=True)
            self.assertEqual(argv[0], "pgomgr")
        """**用例**: Java 生成 --pgo-instrument, 使用 --pgo=<file>; 非 GraalVM 不支持"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            generate = pgo.plan("java", "generate", root / "default.iprof")
            self.assertIn("--pgo-instrument", generate.cflags)
            profile = root / "default.iprof"
            profile.write_text("data", encoding="utf-8", newline="\n")
            use = pgo.plan("java", "use", profile)
            self.assertTrue(use.cflags[0].startswith("--pgo="))
            with self.assertRaises(UnsupportedError):
                pgo.plan("java", "generate", root / "x.iprof", toolchain="jdk")
            with self.assertRaises(UnsupportedError):
                pgo.merge("java", [root], root / "out")

    def test_format_json_and_flags(self):
        """**用例**: json 可解析, flags 拼接 cflags 与 ldflags"""
        with tempfile.TemporaryDirectory() as temp:
            plan_value = pgo.plan("cpp", "generate", Path(temp) / "pgo")
        payload = json.loads(pgo.format_plan(plan_value, "json"))
        self.assertEqual(payload["language"], "cpp")
        self.assertIn("-fprofile-generate=", pgo.format_plan(plan_value, "flags"))
        self.assertIn("CFLAGS=", pgo.format_plan(plan_value, "env"))


class PgoToolTest(unittest.TestCase):
    """llvm-profdata 定位、profile 收集、合并与构建."""

    def test_resolve_override(self):
        """**用例**: 显式路径优先"""
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "llvm-profdata"
            tool.write_text("", encoding="utf-8", newline="\n")
            self.assertEqual(pgo.resolve_llvm_profdata("cpp", str(tool)), str(tool.resolve()))

    def test_resolve_missing_override(self):
        """**用例**: 显式路径不存在时抛 MissingToolError"""
        with self.assertRaises(MissingToolError):
            pgo.resolve_llvm_profdata("cpp", "not-a-real-tool-xyz")

    def test_rust_sysroot_preferred(self):
        """**用例**: Rust 优先取 sysroot 下的 llvm-profdata"""
        with tempfile.TemporaryDirectory() as temp:
            sysroot = Path(temp)
            binary = sysroot / "lib" / "rustlib" / "host-triple" / "bin" / "llvm-profdata"
            binary.parent.mkdir(parents=True)
            binary.write_text("", encoding="utf-8", newline="\n")

            def fake_capture(argv, **_kwargs):
                if "--print" in argv:
                    return str(sysroot)
                return "host: host-triple\n"

            with (
                mock.patch.object(pgo.process, "require_tool", return_value="rustc"),
                mock.patch.object(pgo.process, "capture_text", side_effect=fake_capture),
            ):
                found = pgo.resolve_llvm_profdata("rust")
            self.assertEqual(found, str(binary))

    def test_collect_sorted(self):
        """**用例**: 目录里的 profraw 递归收集并排序"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "b.profraw").write_text("x", encoding="utf-8", newline="\n")
            (root / "a.profraw").write_text("x", encoding="utf-8", newline="\n")
            files = pgo.collect_profiles("rust", [root])
            self.assertEqual([path.name for path in files], ["a.profraw", "b.profraw"])

    def test_merge_dry_run(self):
        """**用例**: dry-run 只返回命令, 不执行"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.profraw").write_text("x", encoding="utf-8", newline="\n")
            tool = root / "llvm-profdata"
            tool.write_text("", encoding="utf-8", newline="\n")
            argv = pgo.merge("rust", [root], root / "out.profdata", llvm_profdata=str(tool), dry_run=True)
        self.assertEqual(argv[0], str(tool.resolve()))
        self.assertEqual(argv[1:3], ["merge", "-o"])

    def test_merge_writes_output(self):
        """**用例**: merge 成功后会检查输出文件存在且非空"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.profraw").write_text("x", encoding="utf-8", newline="\n")
            tool = root / "llvm-profdata"
            tool.write_text("", encoding="utf-8", newline="\n")
            output = root / "out.profdata"

            def fake_run(argv, **_kwargs):
                Path(argv[3]).write_text("data", encoding="utf-8", newline="\n")
                return subprocess.CompletedProcess(argv, 0, "", "")

            with mock.patch.object(pgo.process, "run", side_effect=fake_run):
                pgo.merge("rust", [root], output, llvm_profdata=str(tool))
            self.assertEqual(output.read_text(encoding="utf-8"), "data")

    def test_merge_gcc_uses_gcov_tool(self):
        """**用例**: GCC 合并走 gcov-tool，输入是两个目录"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "prof1"
            second = root / "prof2"
            for profile in (first, second):
                profile.mkdir()
                (profile / "app.gcda").write_text("x", encoding="utf-8", newline="\n")
            with mock.patch.object(pgo.process, "require_tool", return_value="gcov-tool"):
                argv = pgo.merge("cpp", [first, second], root / "merged", toolchain="gcc", dry_run=True)
        self.assertEqual(argv[:3], ["gcov-tool", "merge", "-o"])
        self.assertEqual(argv[3], str((root / "merged").resolve()))

    def test_merge_gcc_single_dir_rejected(self):
        """**用例**: GCC 单个目录不需要合并，提示直接用于 use"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = root / "prof"
            profile.mkdir()
            (profile / "app.gcda").write_text("x", encoding="utf-8", newline="\n")
            with self.assertRaises(ProfileError) as ctx:
                pgo.merge("cpp", [profile], root / "merged", toolchain="gcc", dry_run=True)
        self.assertIn("无需合并", str(ctx.exception))

    def test_merge_msvc_uses_pgomgr(self):
        """**用例**: MSVC 合并走 pgomgr /merge，输入是 .pgc"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = root / "prof"
            profile.mkdir()
            (profile / "app.pgc").write_text("x", encoding="utf-8", newline="\n")
            with mock.patch.object(pgo.process, "require_tool", return_value="pgomgr"):
                argv = pgo.merge("cpp", [profile], root / "app.pgd", toolchain="msvc", dry_run=True)
        self.assertEqual(argv[:2], ["pgomgr", "/merge"])
        self.assertEqual(argv[2], str((root / "app.pgd").resolve()))

    def test_build_dry_run_does_not_execute(self):
        """**用例**: build --dry-run 不调用子进程"""
        with mock.patch.object(pgo.process, "run") as run:
            plan_value = pgo.build("rust", "generate", "temp/pgo", ["cargo", "build"], dry_run=True)
        self.assertIn("-Cprofile-generate=", plan_value.env["RUSTFLAGS"])
        run.assert_not_called()

    def test_build_appends_env(self):
        """**用例**: 构建时把 PGO 参数追加到已有环境变量后"""
        completed = subprocess.CompletedProcess(["cargo", "build"], 0, "", "")
        with (
            mock.patch.dict(os.environ, {"RUSTFLAGS": "-Copt-level=3"}, clear=False),
            mock.patch.object(pgo.process, "run", return_value=completed) as run,
        ):
            pgo.build("rust", "generate", "temp/pgo", ["cargo", "build"])
        extra = run.call_args.kwargs["extra_env"]
        self.assertTrue(extra["RUSTFLAGS"].startswith("-Copt-level=3 -Cprofile-generate="))

    def test_build_go_generate_rejected(self):
        """**用例**: Go 的 generate 阶段没有可注入的构建参数"""
        with self.assertRaises(UnsupportedError):
            pgo.build("go", "generate", "temp/default.pgo", ["go", "build"])

    def test_build_java_injects(self):
        """**用例**: Java 没有 env 入口, build 自动把参数插进 native-image 命令"""
        completed = subprocess.CompletedProcess(["native-image"], 0, "", "")
        with mock.patch.object(pgo.process, "run", return_value=completed) as run:
            pgo.build("java", "generate", "temp/default.iprof", ["native-image", "-o", "app"])
        self.assertEqual(run.call_args.args[0], ["native-image", "--pgo-instrument", "-o", "app"])

    def test_merge_zig_rejected(self):
        """**用例**: Zig 的 merge 在展开文件前就报不支持"""
        with self.assertRaises(UnsupportedError):
            pgo.merge("zig", ["temp/does-not-exist"], "temp/out")

    def test_injected_cpp_flags(self):
        """**用例**: C++ 参数插到编译器命令两端, 非 C++ 拒绝"""
        plan_value = pgo.plan("cpp", "generate", "temp/pgo")
        command = pgo.injected(plan_value, ["clang++", "main.cpp", "-o", "app"])
        self.assertEqual(command[0], "clang++")
        self.assertTrue(command[1].startswith("-fprofile-generate="))
        self.assertEqual(command[2:-1], ["main.cpp", "-o", "app"])
        self.assertTrue(command[-1].startswith("-fprofile-generate="))
        with self.assertRaises(ProfileError):
            pgo.injected(pgo.plan("rust", "generate", "temp/pgo"), ["cargo", "build"])

    def test_injected_msvc_adds_link(self):
        """**用例**: MSVC 的链接参数前自动补 /link"""
        plan_value = pgo.plan("cpp", "generate", "app.pgd", toolchain="msvc")
        command = pgo.injected(plan_value, ["cl", "/O2", "main.cpp", "/Fe:app.exe"])
        self.assertEqual(command[0], "cl")
        self.assertIn("/GL", command)
        self.assertIn("/link", command)
        self.assertIn("/LTCG:PGI", command)
        self.assertTrue(any(arg.startswith("/PGD:") for arg in command))


if __name__ == "__main__":
    unittest.main()
