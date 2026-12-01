# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi/tool/profile/pprof.py 的用例: 在测试内构造最小 Profile protobuf."""

from __future__ import annotations

import gzip
import unittest

from panshi.tool.profile.folded import Stack
from panshi.tool.profile.pprof import read_pprof_bytes


def _varint(value: int) -> bytes:
    """编码无符号 varint."""
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _key(number: int, wire: int) -> bytes:
    """编码字段 key."""
    return _varint((number << 3) | wire)


def _varint_field(number: int, value: int) -> bytes:
    """编码 varint 字段."""
    return _key(number, 0) + _varint(value)


def _bytes_field(number: int, payload: bytes) -> bytes:
    """编码 length-delimited 字段."""
    return _key(number, 2) + _varint(len(payload)) + payload


def _packed(number: int, values: list[int]) -> bytes:
    """编码 packed repeated varint 字段."""
    return _bytes_field(number, b"".join(_varint(value) for value in values))


def _value_type(type_index: int, unit_index: int) -> bytes:
    """编码 ValueType."""
    return _varint_field(1, type_index) + _varint_field(2, unit_index)


def _function(identifier: int, name_index: int) -> bytes:
    """编码 Function."""
    return _varint_field(1, identifier) + _varint_field(2, name_index)


def _location(identifier: int, function_id: int | None) -> bytes:
    """编码 Location, 可选第一条 Line."""
    payload = _varint_field(1, identifier)
    if function_id is not None:
        payload += _bytes_field(4, _varint_field(1, function_id))
    return payload


def _sample(locations: list[int], values: list[int]) -> bytes:
    """编码 Sample."""
    return _packed(1, locations) + _packed(2, values)


def _profile() -> bytes:
    """构造含两个函数、一个样本的 CPU profile."""
    strings = ["", "samples", "count", "cpu", "nanoseconds", "main", "work"]
    payload = b""
    payload += _bytes_field(1, _value_type(1, 2))
    payload += _bytes_field(1, _value_type(3, 4))
    payload += _bytes_field(2, _sample([1, 2], [1, 1000]))
    payload += _bytes_field(4, _location(1, 2))
    payload += _bytes_field(4, _location(2, 1))
    payload += _bytes_field(5, _function(1, 5))
    payload += _bytes_field(5, _function(2, 6))
    for text in strings:
        payload += _bytes_field(6, text.encode("utf-8"))
    return payload


class PprofTest(unittest.TestCase):
    """pprof 解码."""

    def test_reads_count_and_reverses_locations(self):
        """**用例**: 优先取 samples/count 列, location 链反转成根→叶"""
        self.assertEqual(
            read_pprof_bytes(_profile()),
            [Stack(("main", "work"), 1)],
        )

    def test_cpu_only_falls_back_to_nanoseconds(self):
        """**用例**: 没有 count 列时退回 cpu/nanoseconds"""
        strings = ["", "cpu", "nanoseconds", "main"]
        payload = b""
        payload += _bytes_field(1, _value_type(1, 2))
        payload += _bytes_field(2, _sample([1], [1000]))
        payload += _bytes_field(4, _location(1, 1))
        payload += _bytes_field(5, _function(1, 3))
        for text in strings:
            payload += _bytes_field(6, text.encode("utf-8"))
        self.assertEqual(read_pprof_bytes(payload), [Stack(("main",), 1000)])

    def test_gzip(self):
        """**用例**: gzip 压缩的 profile 自动解压"""
        self.assertEqual(read_pprof_bytes(gzip.compress(_profile())), [Stack(("main", "work"), 1)])

    def test_missing_function_is_unknown(self):
        """**用例**: location 没有 Line 时记 `[unknown]`"""
        strings = ["", "samples", "count", "[unknown]"]
        payload = b""
        payload += _bytes_field(1, _value_type(1, 2))
        payload += _bytes_field(2, _sample([7], [5]))
        payload += _bytes_field(4, _location(7, None))
        for text in strings:
            payload += _bytes_field(6, text.encode("utf-8"))
        self.assertEqual(read_pprof_bytes(payload), [Stack(("[unknown]",), 5)])

    def test_zero_value_skipped(self):
        """**用例**: 取值为零的样本不贡献火焰图"""
        strings = ["", "samples", "count"]
        payload = b""
        payload += _bytes_field(1, _value_type(1, 2))
        payload += _bytes_field(2, _sample([1], [0]))
        payload += _bytes_field(4, _location(1, None))
        for text in strings:
            payload += _bytes_field(6, text.encode("utf-8"))
        self.assertEqual(read_pprof_bytes(payload), [])


if __name__ == "__main__":
    unittest.main()
