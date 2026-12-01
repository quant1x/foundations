# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/compiler.py 的用例."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from panshi.tool.profile import compiler
from panshi.tool.profile.errors import ProfileError


def _elf(*markers: bytes) -> bytes:
    """造一段带 ELF 魔数与可读字符串的最小字节."""
    return b"\x7fELF" + b"\x00" * 64 + b"".join(b"\x00" + marker + b"\x00" for marker in markers)


def _pe(*markers: bytes, rich: bool = False) -> bytes:
    """造一段带 PE 魔数与可读字符串的最小字节."""
    data = bytearray(b"MZ" + b"\x00" * 126)
    data[0x3C:0x40] = (0x80).to_bytes(4, "little")
    data += b"PE\x00\x00" + b"\x00" * 64
    if rich:
        data[0x40:0x44] = b"Rich"
    return bytes(data) + b"".join(b"\x00" + marker + b"\x00" for marker in markers)


class CompilerTest(unittest.TestCase):
    """二进制格式与编译器家族识别."""

    def test_format(self):
        """**用例**: 按魔数识别 ELF / PE / Mach-O / 未知"""
        self.assertEqual(compiler.detect_format(_elf()), "elf")
        self.assertEqual(compiler.detect_format(_pe()), "pe")
        self.assertEqual(compiler.detect_format(b"\xcf\xfa\xed\xfe" + b"\x00" * 8), "macho")
        self.assertEqual(compiler.detect_format(b"plain"), "unknown")

    def test_gcc_elf(self):
        """**用例**: ELF 里的 `GCC: (` 判为 GCC"""
        report = compiler.detect_bytes(_elf(b"GCC: (GNU) 15.2.0"))
        self.assertEqual(report.format, "elf")
        self.assertEqual(report.family, "gcc")
        self.assertEqual(report.confidence, "high")
        self.assertTrue(any("GCC: (GNU)" in item for item in report.evidence))

    def test_clang_elf(self):
        """**用例**: ELF 里的 `clang version` 判为 clang"""
        report = compiler.detect_bytes(_elf(b"clang version 23.1.6"))
        self.assertEqual(report.family, "clang")
        self.assertEqual(report.confidence, "high")

    def test_msvc_pe_with_pdb_path(self):
        """**用例**: PE 的 `VC\\Tools\\MSVC` 判为 MSVC"""
        report = compiler.detect_bytes(_pe(b"VC\\Tools\\MSVC\\14.44.35207\\bin\\Hostx64\\x64"))
        self.assertEqual(report.format, "pe")
        self.assertEqual(report.family, "msvc")
        self.assertEqual(report.confidence, "high")

    def test_msvc_rich_only(self):
        """**用例**: 只有 Rich 头时判为 MSVC 但降为 medium"""
        report = compiler.detect_bytes(_pe(rich=True))
        self.assertEqual(report.family, "msvc")
        self.assertEqual(report.confidence, "medium")
        self.assertIn("PE Rich header", report.evidence)

    def test_rust_wins_over_msvc_linker(self):
        """**用例**: Rust 用 MSVC 链接器时仍判为 Rust，而不是 MSVC"""
        report = compiler.detect_bytes(_pe(b"/rustc/hash/library/std/src/lib.rs", rich=True))
        self.assertEqual(report.family, "rust")

    def test_go_pe(self):
        """**用例**: PE 里的 Go build ID 判为 Go"""
        report = compiler.detect_bytes(_pe(b'Go build ID: "abc"'))
        self.assertEqual(report.family, "go")

    def test_clang_and_gcc_prefers_clang(self):
        """**用例**: 同时出现 clang 与 GCC 字符串时优先 clang 并降级"""
        report = compiler.detect_bytes(_elf(b"clang version 23.1.6", b"GCC: (GNU) 15.2.0"))
        self.assertEqual(report.family, "clang")
        self.assertEqual(report.confidence, "medium")

    def test_unknown(self):
        """**用例**: 没有标记时返回 unknown"""
        report = compiler.detect_bytes(_elf())
        self.assertEqual(report.family, "unknown")
        self.assertEqual(report.confidence, "none")
        self.assertEqual(report.evidence, ())

    def test_detect_file(self):
        """**用例**: detect 读取文件并返回同样结果"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "app"
            path.write_bytes(_elf(b"GCC: (GNU) 15.2.0"))
            self.assertEqual(compiler.detect(path).family, "gcc")

    def test_detect_missing(self):
        """**用例**: 文件不存在时抛 ProfileError"""
        with self.assertRaises(ProfileError):
            compiler.detect("not-a-real-binary")


if __name__ == "__main__":
    unittest.main()
