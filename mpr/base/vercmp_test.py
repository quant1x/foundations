# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.base.vercmp` 各版本体系的解析、比较与排序用例."""

from __future__ import annotations

import unittest

from mpr.base.vercmp import Scheme, Version, VersionError, compare_versions, parse_version, sort_versions


class _VersionTest(unittest.TestCase):
    """公共断言: 阶梯、等价、非法输入."""

    def assert_ladder(self, scheme: str, values: list[str]) -> None:
        """断言一串版本严格升序, 且排序结果与给定顺序一致.

        :param scheme: 版本体系
        :param values: 从低到高的版本原文
        """
        parsed = [Version.parse(value, scheme) for value in values]
        for index in range(len(parsed) - 1):
            with self.subTest(scheme=scheme, low=values[index], high=values[index + 1]):
                self.assertLess(parsed[index], parsed[index + 1])
                self.assertGreater(parsed[index + 1], parsed[index])
                self.assertLessEqual(parsed[index], parsed[index + 1])
                self.assertGreaterEqual(parsed[index + 1], parsed[index])
        self.assertEqual([str(version) for version in sorted(parsed)], [str(version) for version in parsed])

    def assert_equal(self, scheme: str, left: str, right: str) -> None:
        """断言两个版本相等且哈希一致.

        :param scheme: 版本体系
        :param left: 左版本原文
        :param right: 右版本原文
        """
        first = Version.parse(left, scheme)
        second = Version.parse(right, scheme)
        self.assertEqual(first, second)
        self.assertEqual(second, first)
        self.assertEqual(hash(first), hash(second))
        self.assertEqual(first.compare(second), 0)
        self.assertFalse(first < second)
        self.assertFalse(second < first)

    def assert_invalid(self, scheme: str, text: str) -> None:
        """断言解析失败.

        :param scheme: 版本体系
        :param text: 非法版本原文
        """
        with self.assertRaises(VersionError, msg=f"{scheme}: {text!r}"):
            Version.parse(text, scheme)

    def assert_round_trip(self, scheme: str, values: list[str]) -> None:
        """断言规范形式可再次解析且与原对象等价.

        :param scheme: 版本体系
        :param values: 版本原文
        """
        for value in values:
            with self.subTest(scheme=scheme, value=value):
                version = Version.parse(value, scheme)
                self.assertEqual(Version.parse(str(version), scheme), version)


class SemVerTest(_VersionTest):
    """SemVer 2.0.0."""

    def test_precedence_ladder(self):
        """**用例**: 官方优先级阶梯升序"""
        self.assert_ladder("semver", [
            "1.0.0-alpha",
            "1.0.0-alpha.1",
            "1.0.0-alpha.beta",
            "1.0.0-beta",
            "1.0.0-beta.2",
            "1.0.0-beta.11",
            "1.0.0-rc.1",
            "1.0.0",
        ])

    def test_numeric_prerelease_before_alpha(self):
        """**用例**: 纯数字预发布标识符小于字母标识符"""
        self.assert_ladder("semver", ["1.0.0-1", "1.0.0-alpha"])

    def test_build_metadata_ignored(self):
        """**用例**: build 元数据不参与优先级与相等判断"""
        self.assert_equal("semver", "1.0.0+build.1", "1.0.0+build.2")
        self.assert_equal("semver", "1.0.0", "1.0.0+exp.sha.5114f85")

    def test_v_prefix(self):
        """**用例**: 可选 `v` 前缀被接受且不进入规范形式"""
        self.assertEqual(str(parse_version("v1.2.3", "semver")), "1.2.3")
        self.assert_equal("semver", "v1.2.3", "1.2.3")

    def test_multi_digit_segments(self):
        """**用例**: 多位数段按数值比较"""
        self.assert_ladder("semver", ["1.9.0", "1.10.0", "1.10.1", "2.0.0"])

    def test_round_trip(self):
        """**用例**: 规范形式可再次解析"""
        self.assert_round_trip("semver", ["v1.2.3-rc.1+build.5", "0.0.1", "10.20.30"])

    def test_invalid(self):
        """**用例**: 缺段、前导零、空标识符全部拒绝"""
        for text in ("1.0", "1.0.0.0", "01.0.0", "1.00.0", "1.0.0-01", "1.0.0-", "1.0.0+", ""):
            with self.subTest(text=text):
                self.assert_invalid("semver", text)


class Pep440Test(_VersionTest):
    """PEP 440."""

    def test_precedence_ladder(self):
        """**用例**: dev < a < b < rc < 正式版 < post < 更高 release"""
        self.assert_ladder("pep440", [
            "1.0.dev1",
            "1.0a1",
            "1.0a2",
            "1.0b1",
            "1.0rc1",
            "1.0",
            "1.0.post1",
            "1.0.1",
        ])

    def test_dev_before_pre(self):
        """**用例**: 只有 dev 的版本低于同号预发布"""
        self.assert_ladder("pep440", ["1.0.dev1", "1.0a1.dev1", "1.0a1", "1.0"])

    def test_release_trailing_zero(self):
        """**用例**: release 去尾零后相等"""
        self.assert_equal("pep440", "1.0", "1.0.0")
        self.assert_equal("pep440", "1", "1.0.0.0")

    def test_epoch(self):
        """**用例**: epoch 支配 release 段, 前导零归一"""
        self.assert_ladder("pep440", ["2.0", "1!0.1"])
        self.assert_equal("pep440", "0!1.0", "1.0")
        self.assertEqual(str(parse_version("01!1.0", "pep440")), "1!1.0")

    def test_local_version(self):
        """**用例**: local 数字段大于字母段, 段数多者更大"""
        self.assert_ladder("pep440", ["1.0+abc", "1.0+abc.1", "1.0+1"])
        self.assert_equal("pep440", "1.0+ABC", "1.0+abc")

    def test_legacy_aliases(self):
        """**用例**: alpha/beta/c/pre/rev/r 与 `-N` 归一"""
        self.assertEqual(str(parse_version("1.0alpha", "pep440")), "1.0a0")
        self.assertEqual(str(parse_version("1.0beta2", "pep440")), "1.0b2")
        self.assertEqual(str(parse_version("1.0c1", "pep440")), "1.0rc1")
        self.assertEqual(str(parse_version("1.0-1", "pep440")), "1.0.post1")
        self.assertEqual(str(parse_version("1.0rev", "pep440")), "1.0.post0")
        self.assertEqual(str(parse_version("1.0.dev", "pep440")), "1.0.dev0")

    def test_post_dev_combination(self):
        """**用例**: post 后再挂 dev 仍低于同一 post"""
        self.assert_ladder("pep440", ["1.0.post1.dev1", "1.0.post1"])

    def test_round_trip(self):
        """**用例**: 规范形式可再次解析"""
        self.assert_round_trip("pep440", ["1!2.0-1", "1.0+ubuntu.1", "1.0a1.post2.dev3"])

    def test_invalid(self):
        """**用例**: 非法后缀与空段拒绝"""
        for text in ("1.0-", "1.0+", "1..0", "1.0a1b2", "1.0+abc..1", ""):
            with self.subTest(text=text):
                self.assert_invalid("pep440", text)


class GoToolchainTest(_VersionTest):
    """Go 工具链."""

    def test_precedence_ladder(self):
        """**用例**: 1.21 < beta < rc < 1.21.0 < 1.21.1"""
        self.assert_ladder("go", [
            "go1.21",
            "go1.21beta1",
            "go1.21rc1",
            "go1.21rc2",
            "go1.21.0",
            "go1.21.1",
        ])

    def test_old_minor_missing_patch(self):
        """**用例**: Go 1.21 之前缺 patch 等价于 .0"""
        self.assert_equal("go", "go1.20", "go1.20.0")
        self.assert_equal("go", "go1", "go1.0.0")

    def test_new_minor_missing_patch_is_language_version(self):
        """**用例**: Go 1.21 起缺 patch 是语言版本, 小于 .0"""
        self.assert_ladder("go", ["go1.21", "go1.21.0"])

    def test_custom_suffix_dropped(self):
        """**用例**: 连字符后缀整段丢弃"""
        self.assert_equal("go", "go1.21", "go1.21-custom")
        self.assert_equal("go", "go1.21.3", "go1.21.3-rc1")

    def test_unknown_kind_sorts_lexically(self):
        """**用例**: 任意小写 kind 按字符串序插入"""
        self.assert_ladder("go", ["go1.21beta9", "go1.21foo1", "go1.21rc1"])

    def test_bare_version(self):
        """**用例**: 不带 go 前缀也接受"""
        self.assert_equal("go", "1.21.0", "go1.21.0")

    def test_round_trip(self):
        """**用例**: 规范形式可再次解析"""
        self.assert_round_trip("go", ["go1.27rc3", "go1.20", "go1.21.0-custom"])

    def test_invalid(self):
        """**用例**: patch 后预发布、前导零、多余段拒绝"""
        for text in ("go1.21.0rc1", "go1.21rc01", "go1.21.0.1", "go1.21.", "go", "go1.21RC1"):
            with self.subTest(text=text):
                self.assert_invalid("go", text)


class DebianTest(_VersionTest):
    """Debian / dpkg."""

    def test_precedence_ladder(self):
        """**用例**: `~` < 正式版 < 字母补丁 < 下一个数字段"""
        self.assert_ladder("debian", ["1.0~rc1", "1.0", "1.0a", "1.0.1"])

    def test_missing_revision_equals_zero(self):
        """**用例**: 无 revision 等价于 revision 0"""
        self.assert_equal("debian", "1.0", "1.0-0")
        self.assert_equal("debian", "1.0", "1.0-00")

    def test_epoch(self):
        """**用例**: epoch 支配 upstream"""
        self.assert_ladder("debian", ["2.0", "1:0.1"])
        self.assert_equal("debian", "0:1.0", "1.0")

    def test_revision_order(self):
        """**用例**: revision 按 dpkg 规则比较"""
        self.assert_ladder("debian", ["1.0-1", "1.0-1+b1", "1.0-2"])
        self.assert_ladder("debian", ["1.0-1~bpo1", "1.0-1"])

    def test_tilde(self):
        """**用例**: 多个 `~` 依次更小"""
        self.assert_ladder("debian", ["1.0~~", "1.0~", "1.0"])

    def test_invalid(self):
        """**用例**: upstream 非数字开头、revision 非法字符拒绝"""
        for text in ("a1.0", "1.0-1:2", "1.0-", ":1.0", ""):
            with self.subTest(text=text):
                self.assert_invalid("debian", text)


class RpmTest(_VersionTest):
    """RPM."""

    def test_precedence_ladder(self):
        """**用例**: `~` < 正式版 < `^` < 下一个数字段"""
        self.assert_ladder("rpm", ["1.0~rc1", "1.0", "1.0^git1", "1.0.1"])

    def test_alpha_before_numeric(self):
        """**用例**: 字母段小于数字段"""
        self.assert_ladder("rpm", ["1.0a", "1.0.1"])

    def test_release_order(self):
        """**用例**: release 递增且预发布低于同 release"""
        self.assert_ladder("rpm", ["1.0-1~rc1", "1.0-1", "1.0-2"])

    def test_epoch(self):
        """**用例**: epoch 支配 version"""
        self.assert_ladder("rpm", ["2.0", "1:0.1"])

    def test_invalid(self):
        """**用例**: 空 release 与非法 epoch 拒绝"""
        for text in ("1.0-", ":1.0", "a:1.0", ""):
            with self.subTest(text=text):
                self.assert_invalid("rpm", text)


class MavenTest(_VersionTest):
    """Maven ComparableVersion."""

    def test_qualifier_ladder(self):
        """**用例**: alpha < beta < milestone < rc < snapshot < 正式版 < sp"""
        self.assert_ladder("maven", [
            "1.0-alpha",
            "1.0-beta",
            "1.0-milestone",
            "1.0-rc",
            "1.0-snapshot",
            "1.0",
            "1.0-sp",
        ])

    def test_trailing_zero(self):
        """**用例**: 尾部 0 等价于缺失"""
        self.assert_equal("maven", "1.0", "1.0.0")
        self.assert_equal("maven", "1", "1.0.0.0")

    def test_trailing_zero_before_sublist(self):
        """**用例**: 子列表之前的尾部 0 同样归一"""
        self.assert_equal("maven", "1.0-alpha", "1.0.0-alpha")
        self.assert_equal("maven", "1-1", "1.0-1")

    def test_qualifier_aliases(self):
        """**用例**: ga/final/release 等价于正式版, cr 等价于 rc"""
        self.assert_equal("maven", "1.0", "1.0-ga")
        self.assert_equal("maven", "1.0", "1.0-final")
        self.assert_equal("maven", "1.0", "1.0-release")
        self.assert_equal("maven", "1.0-rc1", "1.0-cr1")

    def test_rc_number(self):
        """**用例**: 限定符后的数字进入子列表"""
        self.assert_ladder("maven", ["1.0-rc1", "1.0"])

    def test_unknown_qualifier_after_release(self):
        """**用例**: 未知限定符排在 sp 之后"""
        self.assert_ladder("maven", ["1.0-sp", "1.0-xyz"])

    def test_invalid(self):
        """**用例**: 非 ASCII 字母数字与分隔符拒绝"""
        for text in ("1.0+build", "1.0中文", ""):
            with self.subTest(text=text):
                self.assert_invalid("maven", text)


class NumericTest(_VersionTest):
    """纯数字多段."""

    def test_precedence_ladder(self):
        """**用例**: 逐段数值比较"""
        self.assert_ladder("numeric", ["1.9", "1.10", "1.10.0.1", "2.0"])

    def test_trailing_zero(self):
        """**用例**: 尾部零段等价于缺失"""
        self.assert_equal("numeric", "1.2.3", "1.2.3.0")
        self.assert_equal("numeric", "1.02.3", "1.2.3")

    def test_invalid(self):
        """**用例**: 非数字段拒绝"""
        for text in ("1.2.a", "1..2", "1.", "v1.2.3", ""):
            with self.subTest(text=text):
                self.assert_invalid("numeric", text)


class DispatchTest(_VersionTest):
    """统一入口、体系别名与跨体系行为."""

    def test_scheme_aliases(self):
        """**用例**: python/pypi 归一到 pep440, dpkg 归一到 debian"""
        self.assertIs(parse_version("1.0", "python").scheme, Scheme.PEP440)
        self.assertIs(parse_version("1.0", "pypi").scheme, Scheme.PEP440)
        self.assertIs(parse_version("1.0-1", "dpkg").scheme, Scheme.DEBIAN)

    def test_unknown_scheme(self):
        """**用例**: 未知体系抛 VersionError"""
        with self.assertRaises(VersionError):
            parse_version("1.0", "unknown")

    def test_non_string(self):
        """**用例**: 非字符串输入抛 TypeError"""
        with self.assertRaises(TypeError):
            parse_version(1.0, "semver")  # type: ignore[arg-type]

    def test_empty(self):
        """**用例**: 空串与纯空白抛 VersionError"""
        for text in ("", "   "):
            with self.subTest(text=text):
                self.assert_invalid("semver", text)

    def test_cross_scheme(self):
        """**用例**: 跨体系相等为假, 排序抛 TypeError"""
        left = parse_version("1.0.0", "semver")
        right = parse_version("1.0.0", "pep440")
        self.assertNotEqual(left, right)
        with self.assertRaises(TypeError):
            _ = left < right
        with self.assertRaises(TypeError):
            left.compare(right)

    def test_compare_versions(self):
        """**用例**: compare_versions 返回 -1/0/1"""
        self.assertEqual(compare_versions("1.0rc1", "1.0", "pep440"), -1)
        self.assertEqual(compare_versions("1.0", "1.0.0", "pep440"), 0)
        self.assertEqual(compare_versions("1.0.1", "1.0", "pep440"), 1)

    def test_sort_versions(self):
        """**用例**: 排序返回原文且稳定"""
        self.assertEqual(
            sort_versions(["1.0", "1.0rc1", "1.0.post1", "1.0.dev1"], "pep440"),
            ["1.0.dev1", "1.0rc1", "1.0", "1.0.post1"],
        )
        self.assertEqual(sort_versions(["1.0.0+b", "1.0.0+a"], "semver"), ["1.0.0+b", "1.0.0+a"])
        self.assertEqual(sort_versions(["v1.0.1", "v1.0.0"], "semver"), ["v1.0.0", "v1.0.1"])
        self.assertEqual(sort_versions([], "semver"), [])

    def test_hash_equality(self):
        """**用例**: 相等的版本可去重"""
        self.assertEqual(len({parse_version("1.0", "pep440"), parse_version("1.0.0", "pep440")}), 1)
        self.assertEqual(len({parse_version("1.0-1", "debian"), parse_version("1.0", "debian")}), 2)

    def test_order_consistency(self):
        """**用例**: 反对称与传递性"""
        versions = [parse_version(value, "pep440") for value in (
            "1.0.dev1", "1.0a1", "1.0a2", "1.0b1", "1.0rc1", "1.0", "1.0.post1", "1.0.1", "1.1"
        )]
        for left in versions:
            for right in versions:
                self.assertLessEqual(int(left < right) + int(left == right) + int(left > right), 1)
                self.assertEqual(left < right, right > left, msg=f"{left} / {right}")
        for first in versions:
            for second in versions:
                if not first < second:
                    continue
                for third in versions:
                    if second < third:
                        self.assertLess(first, third, msg=f"{first} < {second} < {third}")

    def test_round_trip_all(self):
        """**用例**: 各体系规范形式均可再次解析"""
        self.assert_round_trip("semver", ["1.0.0-rc.1+build.2"])
        self.assert_round_trip("pep440", ["1!2.0rc1.post2.dev3+ubuntu.1"])
        self.assert_round_trip("go", ["go1.21rc2"])
        self.assert_round_trip("debian", ["1:1.0-1~bpo1"])
        self.assert_round_trip("rpm", ["1:1.0-1^git1"])
        self.assert_round_trip("maven", ["1.0-rc1"])
        self.assert_round_trip("numeric", ["1.2.3.0"])


if __name__ == "__main__":
    unittest.main()
