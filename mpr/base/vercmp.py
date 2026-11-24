# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""多版本体系解析与排序.

覆盖七种版本体系, 各自按本体系的优先级比较; 跨体系不比较:

- ``semver``  —— SemVer 2.0.0, 可选 ``v`` 前缀, build 元数据不参与优先级;
- ``pep440``  —— Python 包版本, 含 epoch / pre / post / dev / local;
- ``go``      —— Go 工具链版本, 如 ``go1.27rc3``、``go1.21-custom``;
- ``debian``  —— dpkg 版本, 含 ``~`` 与 revision;
- ``rpm``     —— rpm 版本, 含 ``~`` / ``^`` 与 release;
- ``maven``   —— Maven ComparableVersion, 含限定符与子列表;
- ``numeric`` —— 一到多段纯数字, 覆盖 .NET / Windows / NuGet legacy 四段式.

用法::

    from mpr.base.vercmp import compare_versions, sort_versions

    sort_versions(["1.0", "1.0rc1", "1.0.dev1"], "pep440")
    compare_versions("go1.21", "go1.21.0", "go")
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from enum import StrEnum
from functools import total_ordering
from typing import Any

__all__ = [
    "Scheme",
    "Version",
    "VersionError",
    "compare_versions",
    "parse_version",
    "sort_versions",
]


class VersionError(ValueError):
    """版本号不符合目标体系的语法."""


class Scheme(StrEnum):
    """支持的版本体系."""

    SEMVER = "semver"
    PEP440 = "pep440"
    GO = "go"
    DEBIAN = "debian"
    RPM = "rpm"
    MAVEN = "maven"
    NUMERIC = "numeric"


# 常用别名 -> 规范体系名
_ALIASES: dict[str, Scheme] = {
    "python": Scheme.PEP440,
    "pypi": Scheme.PEP440,
    "dpkg": Scheme.DEBIAN,
}


def _fail(scheme: Scheme, text: str, reason: str) -> VersionError:
    """构造带体系与原文的解析错误.

    :param scheme: 版本体系
    :param text: 原始输入
    :param reason: 失败原因
    :return: 可直接抛出的异常
    """
    return VersionError(f"{scheme.value}: 无法解析 {text!r}: {reason}")


def _coerce_scheme(scheme: Scheme | str) -> Scheme:
    """把体系名或别名归一为 `Scheme`.

    :param scheme: 体系枚举、规范名或别名
    :return: 规范体系
    :raises VersionError: 名字未知
    """
    if isinstance(scheme, Scheme):
        return scheme
    name = str(scheme).strip().lower()
    alias = _ALIASES.get(name)
    if alias is not None:
        return alias
    try:
        return Scheme(name)
    except ValueError:
        raise VersionError(f"未知版本体系: {scheme!r}") from None


def _is_digit(char: str) -> bool:
    """判断是否为 ASCII 十进制数字.

    :param char: 单个字符
    :return: 是 `0`–`9` 时为真
    """
    return "0" <= char <= "9"


def _is_alpha(char: str) -> bool:
    """判断是否为 ASCII 字母.

    :param char: 单个字符
    :return: 是 `A`–`Z` 或 `a`–`z` 时为真
    """
    return "A" <= char <= "Z" or "a" <= char <= "z"


def _digits_key(text: str) -> tuple[int, str]:
    """十进制串的比较键: 去前导零后按 (长度, 字典序) 比较.

    :param text: 仅含 ASCII 数字的串, 可为空
    :return: 可直接比较的键; 全零串与空串相等
    """
    stripped = text.lstrip("0")
    return len(stripped), stripped


def _go_num_key(text: str) -> tuple[int, str]:
    """Go 版本数字段的比较键: 与前导零无关, 空串小于 `0`.

    :param text: 已校验无多余前导零的数字串, 可为空
    :return: 可直接比较的键
    """
    return len(text), text


# ---------------------------------------------------------------------------
# SemVer 2.0.0
# ---------------------------------------------------------------------------

_SEMVER_RE = re.compile(
    r"v?(?P<major>0|[1-9][0-9]*)\."
    r"(?P<minor>0|[1-9][0-9]*)\."
    r"(?P<patch>0|[1-9][0-9]*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?",
    re.ASCII,
)


def _parse_semver(text: str) -> tuple[Any, str]:
    """解析 SemVer 2.0.0.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: 语法不合法或数字段有前导零
    """
    match = _SEMVER_RE.fullmatch(text)
    if match is None:
        raise _fail(Scheme.SEMVER, text, "应为 MAJOR.MINOR.PATCH[-pre][+build]")

    pre = match.group("pre")
    identifiers: tuple[Any, ...] = ()
    if pre is not None:
        parts = []
        for ident in pre.split("."):
            if ident.isascii() and ident.isdigit():
                if len(ident) > 1 and ident[0] == "0":
                    raise _fail(Scheme.SEMVER, text, f"预发布数字段 {ident!r} 不能有前导零")
                parts.append((0, _digits_key(ident)))
            else:
                parts.append((1, ident))
        identifiers = tuple(parts)

    release = (
        _digits_key(match.group("major")),
        _digits_key(match.group("minor")),
        _digits_key(match.group("patch")),
    )
    pre_key: tuple[Any, ...] = (1,) if pre is None else (0, identifiers)
    key = release + (pre_key,)

    canonical = f"{match.group('major')}.{match.group('minor')}.{match.group('patch')}"
    if pre is not None:
        canonical += f"-{pre}"
    build = match.group("build")
    if build is not None:
        canonical += f"+{build}"
    return key, canonical


# ---------------------------------------------------------------------------
# PEP 440
# ---------------------------------------------------------------------------

_PEP440_RE = re.compile(
    r"v?"
    r"(?:(?P<epoch>[0-9]+)!)?"
    r"(?P<release>[0-9]+(?:\.[0-9]+)*)"
    r"(?P<pre>[-_.]?(?P<pre_l>alpha|a|beta|b|preview|pre|rc|c)[-_.]?(?P<pre_n>[0-9]+)?)?"
    r"(?P<post>(?:-(?P<post_n1>[0-9]+))|(?:[-_.]?(?P<post_l>post|rev|r)[-_.]?(?P<post_n2>[0-9]+)?))?"
    r"(?P<dev>[-_.]?(?P<dev_l>dev)[-_.]?(?P<dev_n>[0-9]+)?)?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?",
    re.IGNORECASE | re.ASCII,
)

_PEP440_PRE = {"alpha": "a", "a": "a", "beta": "b", "b": "b", "preview": "rc", "pre": "rc", "rc": "rc", "c": "rc"}
_PEP440_PRE_RANK = {"a": 0, "b": 1, "rc": 2}


def _pep440_number(text: str | None) -> str:
    """把可选数字段补成十进制串.

    :param text: 捕获到的数字段, 未给出时为 None
    :return: 去掉前导零的十进制串, 缺省为 `0`
    """
    if text is None:
        return "0"
    return text.lstrip("0") or "0"


def _parse_pep440(text: str) -> tuple[Any, str]:
    """解析 PEP 440 版本.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: 语法不合法
    """
    match = _PEP440_RE.fullmatch(text)
    if match is None:
        raise _fail(Scheme.PEP440, text, "不符合 PEP 440 语法")

    epoch = _pep440_number(match.group("epoch"))
    release_parts = [part.lstrip("0") or "0" for part in match.group("release").split(".")]

    pre_l = match.group("pre_l")
    pre = _PEP440_PRE[pre_l.lower()] if pre_l is not None else None
    pre_n = _pep440_number(match.group("pre_n"))

    post_n1 = match.group("post_n1")
    post_l = match.group("post_l")
    post = None
    if post_n1 is not None:
        post = post_n1.lstrip("0") or "0"
    elif post_l is not None:
        post = _pep440_number(match.group("post_n2"))

    dev_l = match.group("dev_l")
    dev = _pep440_number(match.group("dev_n")) if dev_l is not None else None

    local = match.group("local")
    local_parts = re.split(r"[-_.]", local.lower()) if local is not None else None

    release_key = [_digits_key(part) for part in release_parts]
    while len(release_key) > 1 and release_key[-1] == (0, ""):
        release_key.pop()

    if pre is not None:
        pre_key: tuple[Any, ...] = (1, _PEP440_PRE_RANK[pre], _digits_key(pre_n))
    elif post is None and dev is not None:
        pre_key = (0,)
    else:
        pre_key = (2,)

    post_key: tuple[Any, ...] = (0,) if post is None else (1, _digits_key(post))
    dev_key: tuple[Any, ...] = (2,) if dev is None else (1, _digits_key(dev))

    if local_parts is None:
        local_key: tuple[Any, ...] = (0,)
    else:
        segments = []
        for part in local_parts:
            if part.isascii() and part.isdigit():
                segments.append((1, _digits_key(part)))
            else:
                segments.append((0, part))
        local_key = (1, tuple(segments))

    key = (_digits_key(epoch), tuple(release_key), pre_key, post_key, dev_key, local_key)

    canonical = ""
    if epoch != "0":
        canonical += f"{epoch}!"
    canonical += ".".join(release_parts)
    if pre is not None:
        canonical += f"{pre}{pre_n}"
    if post is not None:
        canonical += f".post{post}"
    if dev is not None:
        canonical += f".dev{dev}"
    if local_parts is not None:
        canonical += "+" + ".".join(local_parts)
    return key, canonical


# ---------------------------------------------------------------------------
# Go 工具链
# ---------------------------------------------------------------------------


def _parse_go(text: str) -> tuple[Any, str]:
    """解析 Go 工具链版本, 语义与 `go/version` 一致.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: 语法不合法或数字段有前导零
    """
    core = text[2:] if text.startswith("go") else text
    core = core.split("-", 1)[0]

    def cut_int(source: str, start: int) -> tuple[str, int]:
        end = start
        while end < len(source) and _is_digit(source[end]):
            end += 1
        if end == start:
            raise _fail(Scheme.GO, text, "缺少数字段")
        digits = source[start:end]
        if len(digits) > 1 and digits[0] == "0":
            raise _fail(Scheme.GO, text, f"数字段 {digits!r} 不能有前导零")
        return digits, end

    major, index = cut_int(core, 0)
    kind = ""
    pre = ""
    if index == len(core):
        minor, patch = "0", "0"
    else:
        if core[index] != ".":
            raise _fail(Scheme.GO, text, "主版本后应为 '.'")
        minor, index = cut_int(core, index + 1)
        if index == len(core):
            patch = "0" if _digits_key(minor) < _digits_key("21") else ""
        elif core[index] == ".":
            patch, index = cut_int(core, index + 1)
            if index != len(core):
                raise _fail(Scheme.GO, text, "补丁段之后不能再有预发布标记")
        else:
            patch = ""
            end = index
            while end < len(core) and "a" <= core[end] <= "z":
                end += 1
            if end == index:
                raise _fail(Scheme.GO, text, "预发布标记只能是小写字母")
            kind = core[index:end]
            index = end
            if index < len(core):
                pre, index = cut_int(core, index)
                if index != len(core):
                    raise _fail(Scheme.GO, text, "预发布序号之后还有多余字符")

    patch_key: tuple[Any, ...] = (0,) if patch == "" else (1, _go_num_key(patch))
    key = (_go_num_key(major), _go_num_key(minor), patch_key, kind, _go_num_key(pre))
    return key, "go" + core


# ---------------------------------------------------------------------------
# 纯数字多段
# ---------------------------------------------------------------------------

_NUMERIC_RE = re.compile(r"[0-9]+(?:\.[0-9]+)*", re.ASCII)


def _parse_numeric(text: str) -> tuple[Any, str]:
    """解析纯数字多段版本 (.NET / Windows / NuGet legacy).

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: 含非数字段
    """
    if _NUMERIC_RE.fullmatch(text) is None:
        raise _fail(Scheme.NUMERIC, text, "应为点分隔的非负整数段")

    parts = [part.lstrip("0") or "0" for part in text.split(".")]
    keys = [_digits_key(part) for part in parts]
    while len(keys) > 1 and keys[-1] == (0, ""):
        keys.pop()
    return tuple(keys), ".".join(parts)


# ---------------------------------------------------------------------------
# Debian
# ---------------------------------------------------------------------------

_DEB_UPSTREAM_RE = re.compile(r"[A-Za-z0-9.+~-]+", re.ASCII)
_DEB_REVISION_RE = re.compile(r"[A-Za-z0-9.+~]+", re.ASCII)


def _deb_nondigit_key(run: str) -> tuple[int, ...]:
    """Debian 非数字游程的字符权重.

    :param run: 不含数字的连续字符
    :return: 字符权重序列加串尾哨兵; `~` 最小, 串尾次之, 字母按字节, 其它字符再大 256
    """
    weights: list[int] = []
    for char in run:
        if char == "~":
            weights.append(-1)
        elif _is_alpha(char):
            weights.append(ord(char))
        else:
            weights.append(ord(char) + 256)
    weights.append(0)
    return tuple(weights)


def _deb_runs(text: str) -> tuple[Any, ...]:
    """把 Debian 版本段切成 (非数字游程, 数字游程) 成对的序列.

    :param text: upstream 或 revision
    :return: 可直接比较的游程序列
    """
    runs: list[Any] = []
    index = 0
    length = len(text)
    while True:
        end = index
        while end < length and not _is_digit(text[end]):
            end += 1
        runs.append((0, _deb_nondigit_key(text[index:end])))
        index = end
        end = index
        while end < length and _is_digit(text[end]):
            end += 1
        runs.append((1, _digits_key(text[index:end])))
        index = end
        if index >= length:
            break
    # 末尾补一个空非数字游程: 让 "1.0" 与 "1.0~rc1" 在同一相位比较,
    # 而不是让短的键因为元组长度更短而直接判小.
    runs.append((0, _deb_nondigit_key("")))
    return tuple(runs)


def _parse_debian(text: str) -> tuple[Any, str]:
    """解析 Debian 版本.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: epoch / upstream / revision 不合法
    """
    if ":" in text:
        epoch, rest = text.split(":", 1)
    else:
        epoch, rest = "0", text
    if not epoch or not all(_is_digit(char) for char in epoch):
        raise _fail(Scheme.DEBIAN, text, "epoch 必须是十进制数字")

    if "-" in rest:
        upstream, revision = rest.rsplit("-", 1)
        if not revision:
            raise _fail(Scheme.DEBIAN, text, "revision 不能为空")
    else:
        upstream, revision = rest, ""

    if not upstream:
        raise _fail(Scheme.DEBIAN, text, "upstream 不能为空")
    if not _is_digit(upstream[0]):
        raise _fail(Scheme.DEBIAN, text, "upstream 必须以数字开头")
    if _DEB_UPSTREAM_RE.fullmatch(upstream) is None:
        raise _fail(Scheme.DEBIAN, text, "upstream 含非法字符")
    if revision and _DEB_REVISION_RE.fullmatch(revision) is None:
        raise _fail(Scheme.DEBIAN, text, "revision 含非法字符")

    key = (_digits_key(epoch), _deb_runs(upstream), _deb_runs(revision))
    return key, text


# ---------------------------------------------------------------------------
# RPM
# ---------------------------------------------------------------------------

_RPM_VERSION_RE = re.compile(r"[A-Za-z0-9._+~^-]+", re.ASCII)
_RPM_RELEASE_RE = re.compile(r"[A-Za-z0-9._+~^]+", re.ASCII)


def _rpm_tokens(text: str) -> tuple[Any, ...]:
    """把 RPM 版本段切成带序号的 token 序列.

    :param text: version 或 release
    :return: 末尾带 END 哨兵的 token 序列
    """
    tokens: list[Any] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "~":
            tokens.append((0, ()))
            index += 1
        elif char == "^":
            tokens.append((2, ()))
            index += 1
        elif _is_digit(char):
            end = index
            while end < len(text) and _is_digit(text[end]):
                end += 1
            tokens.append((4, _digits_key(text[index:end])))
            index = end
        elif _is_alpha(char):
            end = index
            while end < len(text) and _is_alpha(text[end]):
                end += 1
            tokens.append((3, (text[index:end].lower(),)))
            index = end
        else:
            index += 1
    tokens.append((1, ()))
    return tuple(tokens)


def _parse_rpm(text: str) -> tuple[Any, str]:
    """解析 RPM 版本.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: epoch / version / release 不合法
    """
    if ":" in text:
        epoch, rest = text.split(":", 1)
    else:
        epoch, rest = "0", text
    if not epoch or not all(_is_digit(char) for char in epoch):
        raise _fail(Scheme.RPM, text, "epoch 必须是十进制数字")

    if "-" in rest:
        version, release = rest.rsplit("-", 1)
        if not release:
            raise _fail(Scheme.RPM, text, "release 不能为空")
    else:
        version, release = rest, ""

    if not version:
        raise _fail(Scheme.RPM, text, "version 不能为空")
    if _RPM_VERSION_RE.fullmatch(version) is None:
        raise _fail(Scheme.RPM, text, "version 含非法字符")
    if release and _RPM_RELEASE_RE.fullmatch(release) is None:
        raise _fail(Scheme.RPM, text, "release 含非法字符")

    key = (_digits_key(epoch), _rpm_tokens(version), _rpm_tokens(release))
    return key, text


# ---------------------------------------------------------------------------
# Maven ComparableVersion
# ---------------------------------------------------------------------------

_MAVEN_QUALIFIERS = ("alpha", "beta", "milestone", "rc", "snapshot", "", "sp")
_MAVEN_ALIASES = {"ga": "", "final": "", "release": "", "cr": "rc"}


def _maven_string_item(value: str) -> tuple[str, int, str]:
    """构造 Maven 限定符项.

    :param value: 限定符原文
    :return: (类型标记, 限定符序, 原文); 未知限定符序为 7
    """
    qualifier = _MAVEN_ALIASES.get(value.lower(), value.lower())
    try:
        return "s", _MAVEN_QUALIFIERS.index(qualifier), qualifier
    except ValueError:
        return "s", len(_MAVEN_QUALIFIERS), qualifier


def _maven_int_item(value: str) -> tuple[str, str]:
    """构造 Maven 整数项.

    :param value: 数字串
    :return: (类型标记, 去前导零的数字串)
    """
    return "i", value.lstrip("0") or "0"


def _maven_null(item: Any) -> bool:
    """判断 Maven 项是否等价于缺项.

    :param item: 整数项 / 限定符项 / 列表项
    :return: 整数 0、release 限定符或空列表时为真
    """
    if item[0] == "i":
        return item[1] == "0"
    if item[0] == "s":
        return item[1] == 5
    return len(item[1]) == 0


def _maven_normalize(items: list[Any]) -> tuple[Any, ...]:
    """去掉列表尾部的中性项.

    :param items: 解析出的项列表
    :return: 规整后的元组
    """
    normalized: list[Any] = []
    for item in items:
        if item[0] == "l":
            normalized.append(("l", _maven_normalize(list(item[1]))))
        else:
            normalized.append(item)
    # 与 ComparableVersion.normalize 一致: 从尾部向前删除中性项,
    # 遇到子列表不停, 因为子列表之前的 0 也属于尾部中性项.
    index = len(normalized) - 1
    while index >= 0:
        item = normalized[index]
        if _maven_null(item):
            del normalized[index]
        elif item[0] != "l":
            break
        index -= 1
    return tuple(normalized)


def _maven_parse(text: str) -> tuple[Any, ...]:
    """按 ComparableVersion 的规则切分 Maven 版本.

    :param text: 版本原文, 已去首尾空白
    :return: 规整后的项序列
    """
    lowered = text.lower()
    root: list[Any] = []
    current = root
    digit = False
    start = 0

    def flush(end: int) -> None:
        nonlocal start
        if end <= start:
            return
        chunk = lowered[start:end]
        current.append(_maven_int_item(chunk) if digit else _maven_string_item(chunk))
        start = end

    for index, char in enumerate(lowered):
        if char == ".":
            flush(index)
            start = index + 1
        elif char == "-":
            flush(index)
            start = index + 1
            nested: list[Any] = []
            current.append(("l", nested))
            current = nested
        elif _is_digit(char):
            if not digit and index > start:
                flush(index)
                start = index
                nested = []
                current.append(("l", nested))
                current = nested
            digit = True
        else:
            if digit and index > start:
                flush(index)
                start = index
                nested = []
                current.append(("l", nested))
                current = nested
            digit = False
    flush(len(lowered))
    return _maven_normalize(root)


def _maven_cmp_null(item: Any) -> int:
    """比较一个 Maven 项与缺项.

    :param item: 整数项 / 限定符项 / 列表项
    :return: -1 / 0 / 1
    """
    if item[0] == "i":
        return _cmp(_digits_key(item[1]), _digits_key("0"))
    if item[0] == "s":
        return _cmp(item[1], 5)
    items = item[1]
    if not items:
        return 0
    return _maven_cmp_item(items[0], None)


def _maven_cmp_item(left: Any, right: Any) -> int:
    """比较两个 Maven 项, None 表示缺项.

    :param left: 左项或 None
    :param right: 右项或 None
    :return: -1 / 0 / 1
    """
    if left is None and right is None:
        return 0
    if left is None:
        return -_maven_cmp_null(right)
    if right is None:
        return _maven_cmp_null(left)

    kind_rank = {"i": 3, "l": 2, "s": 1}
    if left[0] != right[0]:
        return _cmp(kind_rank[left[0]], kind_rank[right[0]])
    if left[0] == "i":
        return _cmp(_digits_key(left[1]), _digits_key(right[1]))
    if left[0] == "s":
        return _cmp((left[1], left[2]), (right[1], right[2]))
    return _maven_cmp_seq(left[1], right[1])


def _maven_cmp_seq(left: tuple[Any, ...], right: tuple[Any, ...]) -> int:
    """逐项比较两个 Maven 项序列, 短的一方按缺项补齐.

    :param left: 左序列
    :param right: 右序列
    :return: -1 / 0 / 1
    """
    length = max(len(left), len(right))
    for index in range(length):
        left_item = left[index] if index < len(left) else None
        right_item = right[index] if index < len(right) else None
        result = _maven_cmp_item(left_item, right_item)
        if result:
            return result
    return 0


def _parse_maven(text: str) -> tuple[Any, str]:
    """解析 Maven 版本.

    :param text: 版本原文, 已去首尾空白
    :return: (比较键, 规范形式)
    :raises VersionError: 含非 ASCII 字母或数字之外的字符
    """
    if not all(_is_digit(char) or _is_alpha(char) or char in ".-_" for char in text):
        raise _fail(Scheme.MAVEN, text, "只支持字母、数字与 . - _ 分隔符")
    return _maven_parse(text), text


# ---------------------------------------------------------------------------
# 比较与调度
# ---------------------------------------------------------------------------


def _cmp(left: Any, right: Any) -> int:
    """把三向比较收敛成 -1 / 0 / 1.

    :param left: 可比较的左值
    :param right: 可比较的右值
    :return: 左小于 / 等于 / 大于右
    """
    if left < right:
        return -1
    if left > right:
        return 1
    return 0


_PARSERS: dict[Scheme, Callable[[str], tuple[Any, str]]] = {
    Scheme.SEMVER: _parse_semver,
    Scheme.PEP440: _parse_pep440,
    Scheme.GO: _parse_go,
    Scheme.DEBIAN: _parse_debian,
    Scheme.RPM: _parse_rpm,
    Scheme.MAVEN: _parse_maven,
    Scheme.NUMERIC: _parse_numeric,
}


def _key_compare(scheme: Scheme, left: Any, right: Any) -> int:
    """按体系比较两个解析键.

    :param scheme: 版本体系
    :param left: 左键
    :param right: 右键
    :return: -1 / 0 / 1
    """
    if scheme is Scheme.MAVEN:
        return _maven_cmp_seq(left, right)
    return _cmp(left, right)


@total_ordering
class Version:
    """已解析的版本号, 可按同体系优先级比较与排序.

    :param scheme: 版本体系
    :param text: 去首尾空白的原文
    :param key: 解析出的比较键
    :param canonical: 规范形式
    """

    __slots__ = ("scheme", "text", "_key", "_canonical")

    def __init__(self, scheme: Scheme, text: str, key: Any, canonical: str) -> None:
        self.scheme = scheme
        self.text = text
        self._key = key
        self._canonical = canonical

    @classmethod
    def parse(cls, text: str, scheme: Scheme | str) -> Version:
        """解析版本号.

        :param text: 版本原文
        :param scheme: 版本体系或别名
        :return: 解析后的版本对象
        :raises TypeError: `text` 不是字符串
        :raises VersionError: 体系未知或语法不合法
        """
        if not isinstance(text, str):
            raise TypeError(f"版本号必须是字符串, 收到 {type(text).__name__}")
        resolved = _coerce_scheme(scheme)
        raw = text.strip()
        if not raw:
            raise _fail(resolved, text, "版本号不能为空")
        key, canonical = _PARSERS[resolved](raw)
        return cls(resolved, raw, key, canonical)

    def compare(self, other: Version) -> int:
        """与同体系的另一个版本比较.

        :param other: 另一个已解析版本
        :return: -1 / 0 / 1
        :raises TypeError: 对方不是 `Version` 或体系不同
        """
        if not isinstance(other, Version):
            raise TypeError(f"只能与 Version 比较, 收到 {type(other).__name__}")
        if self.scheme is not other.scheme:
            raise TypeError(f"不同版本体系不可比较: {self.scheme.value} / {other.scheme.value}")
        return _key_compare(self.scheme, self._key, other._key)

    def __str__(self) -> str:
        return self._canonical

    def __repr__(self) -> str:
        return f"Version({self.text!r}, {self.scheme.value!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self.scheme is other.scheme and _key_compare(self.scheme, self._key, other._key) == 0

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self.compare(other) < 0

    def __hash__(self) -> int:
        return hash((self.scheme, self._key))


def parse_version(text: str, scheme: Scheme | str) -> Version:
    """解析版本号, 见 `Version.parse`.

    :param text: 版本原文
    :param scheme: 版本体系或别名
    :return: 解析后的版本对象
    :raises TypeError: `text` 不是字符串
    :raises VersionError: 体系未知或语法不合法
    """
    return Version.parse(text, scheme)


def compare_versions(left: str, right: str, scheme: Scheme | str) -> int:
    """比较两个同体系版本号.

    :param left: 左版本原文
    :param right: 右版本原文
    :param scheme: 版本体系或别名
    :return: 左小于 / 等于 / 大于右时为 -1 / 0 / 1
    :raises TypeError: 输入不是字符串
    :raises VersionError: 体系未知或任一侧语法不合法
    """
    return Version.parse(left, scheme).compare(Version.parse(right, scheme))


def sort_versions(texts: Iterable[str], scheme: Scheme | str) -> list[str]:
    """按指定体系升序排序版本号, 相等时保持输入顺序.

    :param texts: 版本原文序列
    :param scheme: 版本体系或别名
    :return: 排序后的原文列表
    :raises TypeError: 存在非字符串输入
    :raises VersionError: 体系未知或任一版本语法不合法
    """
    resolved = _coerce_scheme(scheme)
    parsed = [(text, Version.parse(text, resolved)) for text in texts]
    parsed.sort(key=lambda pair: pair[1])
    return [text for text, _ in parsed]
