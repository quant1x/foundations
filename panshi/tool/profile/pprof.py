# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""pprof protobuf 读取.

只解火焰图需要的字段: 字符串表、函数名、位置、样本的 location 链与 CPU 值. 用最小
wire 解码器实现, 不依赖 protobuf 运行时; 保留 `Mapping` / `Label` 等字段的跳过逻辑.
"""

from __future__ import annotations

import gzip
from pathlib import Path
from typing import Iterator

from .errors import ProfileError
from .folded import Stack

_MASK64 = (1 << 64) - 1
_SIGN64 = 1 << 63


def _varint(data: bytes, position: int) -> tuple[int, int]:
    """读一个 varint.

    :param data: 字节串
    :param position: 起始偏移
    :return: `(值, 新偏移)`
    :raises ProfileError: 数据截断或 varint 过长
    """
    result = 0
    shift = 0
    while position < len(data):
        byte = data[position]
        position += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, position
        shift += 7
        if shift > 63:
            raise ProfileError("pprof: varint 超过 64 位")
    raise ProfileError("pprof: varint 被截断")


def _fields(data: bytes) -> Iterator[tuple[int, int, int | bytes]]:
    """遍历 protobuf 字段.

    :param data: 消息字节
    :return: `(field_number, wire_type, value)`; wire 0 返回 int, 其余返回 bytes
    :raises ProfileError: wire type 未知或长度越界
    """
    position = 0
    while position < len(data):
        key, position = _varint(data, position)
        number = key >> 3
        wire = key & 0x07
        if wire == 0:
            value, position = _varint(data, position)
            yield number, wire, value
        elif wire == 1:
            end = position + 8
            if end > len(data):
                raise ProfileError("pprof: fixed64 被截断")
            yield number, wire, data[position:end]
            position = end
        elif wire == 2:
            length, position = _varint(data, position)
            end = position + length
            if end > len(data):
                raise ProfileError("pprof: length-delimited 字段被截断")
            yield number, wire, data[position:end]
            position = end
        elif wire == 5:
            end = position + 4
            if end > len(data):
                raise ProfileError("pprof: fixed32 被截断")
            yield number, wire, data[position:end]
            position = end
        else:
            raise ProfileError(f"pprof: 未知 wire type {wire}")


def _signed(value: int) -> int:
    """把 64 位无符号 varint 还原成有符号 int64.

    :param value: varint 解出的无符号值
    :return: 有符号值
    """
    return value - (1 << 64) if value >= _SIGN64 else value


def _ints(wire: int, value: int | bytes) -> list[int]:
    """读取 repeated int 字段, 兼容 packed 与逐条编码.

    :param wire: wire type
    :param value: 字段值
    :return: 整数列表
    """
    if wire == 0:
        return [_signed(int(value))]
    if wire != 2:
        return []
    payload = bytes(value)
    values: list[int] = []
    position = 0
    while position < len(payload):
        item, position = _varint(payload, position)
        values.append(_signed(item))
    return values


def _string(strings: list[str], index: int) -> str:
    """按索引取字符串表中的值.

    :param strings: 字符串表
    :param index: 索引
    :return: 字符串; 越界时返回空串
    """
    return strings[index] if 0 <= index < len(strings) else ""


def _value_type(data: bytes) -> tuple[int, int]:
    """解析 ValueType 的 type/unit 字符串索引.

    :param data: ValueType 消息
    :return: `(type_index, unit_index)`
    """
    type_index = 0
    unit_index = 0
    for number, wire, value in _fields(data):
        if wire != 0:
            continue
        if number == 1:
            type_index = int(value)
        elif number == 2:
            unit_index = int(value)
    return type_index, unit_index


def _sample(data: bytes) -> tuple[list[int], list[int]]:
    """解析 Sample 的 location 链与 value 列表.

    :param data: Sample 消息
    :return: `(location_ids, values)`
    """
    locations: list[int] = []
    values: list[int] = []
    for number, wire, value in _fields(data):
        if number == 1:
            locations.extend(_ints(wire, value))
        elif number == 2:
            values.extend(_ints(wire, value))
    return locations, values


def _function(data: bytes) -> tuple[int, int, int]:
    """解析 Function 的 id/name/system_name.

    :param data: Function 消息
    :return: `(id, name_index, system_name_index)`
    """
    identifier = 0
    name_index = 0
    system_index = 0
    for number, wire, value in _fields(data):
        if wire != 0:
            continue
        if number == 1:
            identifier = int(value)
        elif number == 2:
            name_index = int(value)
        elif number == 3:
            system_index = int(value)
    return identifier, name_index, system_index


def _location(data: bytes) -> tuple[int, int | None]:
    """解析 Location 的 id 与第一条 Line 的 function_id.

    :param data: Location 消息
    :return: `(location_id, function_id)`
    """
    identifier = 0
    function_id: int | None = None
    for number, wire, value in _fields(data):
        if number == 1 and wire == 0:
            identifier = int(value)
        elif number == 4 and wire == 2:
            for line_number, line_wire, line_value in _fields(bytes(value)):
                if line_number == 1 and line_wire == 0 and function_id is None:
                    function_id = int(line_value)
    return identifier, function_id


def _default_index(default_sample_type: int, sample_types: list[tuple[int, int]], strings: list[str]) -> int:
    """选择取值的 sample_type 列.

    优先取 `samples/count` (宽度按采样次数), 没有时退回 `cpu/nanoseconds`.

    :param default_sample_type: Profile.default_sample_type, 0 表示未指定
    :param sample_types: ValueType 的 `(type_index, unit_index)` 列表
    :param strings: 字符串表
    :return: 取值列下标
    """
    if 0 < default_sample_type < len(sample_types):
        return default_sample_type
    for index, (type_index, unit_index) in enumerate(sample_types):
        kind = _string(strings, type_index).lower()
        unit = _string(strings, unit_index).lower()
        if "sample" in kind and "count" in unit:
            return index
    for index, (type_index, unit_index) in enumerate(sample_types):
        kind = _string(strings, type_index).lower()
        unit = _string(strings, unit_index).lower()
        if "cpu" in kind or "nanosecond" in unit:
            return index
    return 0


def _parse_profile(data: bytes) -> list[Stack]:
    """解析 Profile 消息.

    :param data: 已解压的 Profile 字节
    :return: 根→叶的栈
    """
    strings: list[str] = []
    sample_types: list[tuple[int, int]] = []
    samples: list[tuple[list[int], list[int]]] = []
    locations: list[tuple[int, int | None]] = []
    functions: list[tuple[int, int, int]] = []
    default_sample_type = 0
    for number, wire, value in _fields(data):
        if number == 1 and wire == 2:
            sample_types.append(_value_type(bytes(value)))
        elif number == 2 and wire == 2:
            samples.append(_sample(bytes(value)))
        elif number == 4 and wire == 2:
            locations.append(_location(bytes(value)))
        elif number == 5 and wire == 2:
            functions.append(_function(bytes(value)))
        elif number == 6 and wire == 2:
            strings.append(bytes(value).decode("utf-8", errors="replace"))
        elif number == 14 and wire == 0:
            default_sample_type = int(value)

    functions_by_id: dict[int, str] = {}
    for identifier, name_index, system_index in functions:
        name = _string(strings, name_index) or _string(strings, system_index)
        functions_by_id[identifier] = name or "[unknown]"
    locations_by_id = {identifier: function_id for identifier, function_id in locations}
    value_index = _default_index(default_sample_type, sample_types, strings)

    stacks: list[Stack] = []
    for location_ids, values in samples:
        value = values[value_index] if value_index < len(values) else (values[0] if values else 1)
        if value <= 0:
            continue
        frames: list[str] = []
        for location_id in location_ids:
            function_id = locations_by_id.get(location_id)
            name = functions_by_id.get(function_id or -1, "[unknown]")
            frames.append(name or "[unknown]")
        if not frames:
            frames = ["[unknown]"]
        stacks.append(Stack(tuple(reversed(frames)), value))
    return stacks


def read_pprof_bytes(data: bytes) -> list[Stack]:
    """读取 pprof Profile 字节 (gzip 自动解压).

    :param data: `.pprof` / `.pb.gz` 文件的原始字节
    :return: 根→叶的栈
    :raises ProfileError: gzip 损坏或 protobuf 非法
    """
    if data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError) as error:
            raise ProfileError(f"pprof: gzip 解压失败: {error}") from error
    return _parse_profile(data)


def read_pprof(path: str | Path) -> list[Stack]:
    """读取 pprof 文件.

    :param path: 文件路径
    :return: 根→叶的栈
    """
    return read_pprof_bytes(Path(path).read_bytes())
