# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""CSV 读写 —— 只依赖标准库的 **行级** 实现

读入 CSV 文本得到 ``list[list[str]]``: 每行一个记录, 每个字段都是原样的字符串, 不做类型推断;
首行不特殊对待, 表头由调用方自己解释。写出时按最小必要加引号, 字段内的分隔符 / 引号 / 换行都能
往返。规则口径 (引号、空行、行尾、失败约定) 见同目录 ``csv.md``。

读取遵循 RFC 4180 的核心规则: 逗号分列、双引号包裹、``""`` 表示字段内的一个引号、引号内允许
换行并原样保留; 接受 LF / CRLF / CR 三种记录行尾。非法输入抛 :class:`CsvError`, 不静默截断或
容错。
"""

from __future__ import annotations

import math
import re
from collections.abc import Buffer
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, TypeVar

__all__ = ["CsvError", "dump", "dumps", "load", "load_into", "loads", "loads_into"]

T = TypeVar("T")

_CR = 13
_LF = 10


class CsvError(ValueError):
    """CSV 解析失败 —— 带 **行号** 的错误

    :param message: 失败原因
    :param line: 1 起算的行号; 无法定位时为 `None`
    """

    def __init__(self, message: str, line: int | None = None) -> None:
        self.message = message
        self.line = line
        super().__init__(message if line is None else f"第 {line} 行: {message}")


def loads(text: str, *, delimiter: str = ",", quotechar: str = '"') -> list[list[str]]:
    """**解析 CSV 文本**: 每行一个记录, 字段一律是字符串

    :param text: CSV 全文; 接受 LF / CRLF / CR 行尾与开头的 UTF-8 BOM
    :param delimiter: 字段分隔符, 单个非 CR / LF 字符
    :param quotechar: 引号字符, 单个非 CR / LF 字符, 不能与 `delimiter` 相同
    :return: 记录表; 空文本与完全空行不产生记录
    :raises CsvError: 引号未闭合、引号闭合后有多余字符、未加引号的字段里出现引号
    :raises ValueError: `delimiter` / `quotechar` 不合法
    """
    _check_dialect(delimiter, quotechar)
    if text.startswith("\ufeff"):
        text = text[1:]
    unquoted, quoted = _field_patterns(delimiter, quotechar)
    doubled = quotechar + quotechar
    rows: list[list[str]] = []
    index = 0
    length = len(text)
    line = 1
    while index < length:
        if text[index] in "\r\n":
            index = _consume_newline(text, index)
            line += 1
            continue
        row: list[str] = []
        while True:
            field, index, line = _parse_field(
                text, index, line, delimiter, quotechar, doubled, unquoted, quoted)
            row.append(field)
            if index >= length:
                break
            if text[index] == delimiter:
                index += 1
                continue
            index = _consume_newline(text, index)
            line += 1
            break
        rows.append(row)
    return rows


def load(path: str | Path, *, delimiter: str = ",", quotechar: str = '"',
         encoding: str = "utf-8-sig") -> list[list[str]]:
    """**读取 CSV 文件**: 按指定编码解码后解析

    :param path: 文件路径
    :param delimiter: 字段分隔符, 单个非 CR / LF 字符
    :param quotechar: 引号字符, 单个非 CR / LF 字符, 不能与 `delimiter` 相同
    :param encoding: 文件编码; 默认 `utf-8-sig`, 同时去掉开头的 BOM
    :return: 记录表
    :raises OSError: 文件不存在或不可读
    :raises UnicodeDecodeError: 文件内容不符合 `encoding`
    :raises CsvError: 解析失败, 消息带文件路径与行号
    :raises ValueError: `delimiter` / `quotechar` 不合法
    """
    target = Path(path)
    text = target.read_text(encoding=encoding)
    try:
        return loads(text, delimiter=delimiter, quotechar=quotechar)
    except CsvError as exc:
        raise CsvError(f"{target}: {exc.message}", exc.line) from None


def loads_into(data: Buffer, factory: Callable[..., T], *,
               delimiter: str = ",", quotechar: str = '"',
               header: bool = False) -> list[T]:
    """**零拷贝解析**: 字段以 `memoryview` 交给 `factory`, 直接构造行对象

    输入按字节解析, 不做解码; 无转义字段是输入 buffer 上的连续区间, 不复制。含 `""` 的字段其
    逻辑值不是连续区间, 只在该字段上复制一次, 仍以 `memoryview` 交付。`factory` 按 CSV 列顺序
    接收字段, 可以是类或函数。字段视图引用输入 buffer, 行对象存活期间输入不能释放; 输入是
    `bytearray` 时也不能修改。

    :param data: CSV 字节流; 任何支持缓冲区协议的对象 (如 `bytes` / `bytearray` / `memoryview`)
    :param factory: 行工厂, 按列顺序接收 `memoryview`, 返回行对象
    :param delimiter: 单字节 ASCII 分隔符
    :param quotechar: 单字节 ASCII 引号字符, 不能与 `delimiter` 相同
    :param header: 是否跳过第一条记录
    :return: 行对象表
    :raises CsvError: 解析失败或 `factory` 抛 `TypeError`, 消息带行号
    :raises ValueError: `delimiter` / `quotechar` 不是单字节 ASCII 或两者相同
    :raises TypeError: `data` 不支持缓冲区协议
    """
    delimiter_byte, quote_byte = _check_byte_dialect(delimiter, quotechar)
    view = memoryview(data)
    if view.ndim != 1 or view.format != "B":
        view = view.cast("B")
    view = _strip_bom(view)
    rows: list[T] = []
    skipped = not header
    for line, fields in _iter_byte_rows(view, delimiter_byte, quote_byte):
        if not skipped:
            skipped = True
            continue
        try:
            rows.append(factory(*fields))
        except TypeError as exc:
            name = getattr(factory, "__name__", "行对象")
            raise CsvError(f"构造 {name} 失败: {exc}", line) from exc
    return rows


def load_into(path: str | Path, factory: Callable[..., T], *, delimiter: str = ",",
              quotechar: str = '"', header: bool = False) -> list[T]:
    """**零拷贝读取文件**: 按字节读入后交给 :func:`loads_into`

    :param path: 文件路径
    :param factory: 行工厂, 按列顺序接收 `memoryview`, 返回行对象
    :param delimiter: 单字节 ASCII 分隔符
    :param quotechar: 单字节 ASCII 引号字符, 不能与 `delimiter` 相同
    :param header: 是否跳过第一条记录
    :return: 行对象表
    :raises OSError: 文件不存在或不可读
    :raises CsvError: 解析失败或 `factory` 抛 `TypeError`, 消息带文件路径与行号
    :raises ValueError: `delimiter` / `quotechar` 不是单字节 ASCII 或两者相同
    """
    target = Path(path)
    data = target.read_bytes()
    try:
        return loads_into(data, factory, delimiter=delimiter, quotechar=quotechar,
                         header=header)
    except CsvError as exc:
        raise CsvError(f"{target}: {exc.message}", exc.line) from None


def dumps(rows: Iterable[Iterable[Any]], *, delimiter: str = ",",
          quotechar: str = '"', lineterminator: str = "\n") -> str:
    """**格式化 CSV 文本**: 每条记录一行, 字段按最小必要加引号

    :param rows: 记录表; 每个记录是非空的可迭代对象, 元素取 `str` / `int` / `float` / `bool` / `None`
    :param delimiter: 字段分隔符, 单个非 CR / LF 字符
    :param quotechar: 引号字符, 单个非 CR / LF 字符, 不能与 `delimiter` 相同
    :param lineterminator: 记录行尾, 取 `\\n` / `\\r\\n` / `\\r`
    :return: CSV 文本; 空记录表返回空串
    :raises TypeError: 记录是字符串 / 字节串, 或单元格类型不支持
    :raises ValueError: 记录为空、`delimiter` / `quotechar` / `lineterminator` 不合法
    """
    _check_dialect(delimiter, quotechar)
    if lineterminator not in ("\n", "\r\n", "\r"):
        raise ValueError("lineterminator 只能是 \\n / \\r\\n / \\r")
    special = _special_pattern(delimiter, quotechar)
    doubled = quotechar + quotechar
    lines: list[str] = []
    for row in rows:
        if isinstance(row, (str, bytes)):
            raise TypeError("记录不能是字符串或字节串")
        cells = list(row)
        if not cells:
            raise ValueError("空记录无法表示; 请至少给一个字段")
        single = len(cells) == 1
        lines.append(delimiter.join(
            [_format_cell(cell, special, quotechar, doubled, single) for cell in cells]
        ) + lineterminator)
    return "".join(lines)


def dump(rows: Iterable[Iterable[Any]], path: str | Path, *, delimiter: str = ",",
         quotechar: str = '"', lineterminator: str = "\n",
         encoding: str = "utf-8") -> None:
    """**写出 CSV 文件**: 指定编码, 行尾完全由 `lineterminator` 决定

    :param rows: 记录表
    :param path: 目标路径; 父目录必须已存在
    :param delimiter: 字段分隔符, 单个非 CR / LF 字符
    :param quotechar: 引号字符, 单个非 CR / LF 字符, 不能与 `delimiter` 相同
    :param lineterminator: 记录行尾, 取 `\\n` / `\\r\\n` / `\\r`
    :param encoding: 文件编码; 默认 `utf-8`, 不写 BOM
    :raises OSError: 目录不存在或不可写
    :raises TypeError: 记录是字符串 / 字节串, 或单元格类型不支持
    :raises ValueError: 记录为空、`delimiter` / `quotechar` / `lineterminator` 不合法
    """
    text = dumps(rows, delimiter=delimiter, quotechar=quotechar,
                 lineterminator=lineterminator)
    with open(path, "w", encoding=encoding, newline="") as stream:
        stream.write(text)


def _check_dialect(delimiter: str, quotechar: str) -> None:
    """校验分隔符与引号字符

    :param delimiter: 字段分隔符
    :param quotechar: 引号字符
    :raises ValueError: 不是单个字符, 是 CR / LF, 或两者相同
    """
    for name, value in (("delimiter", delimiter), ("quotechar", quotechar)):
        if not isinstance(value, str) or len(value) != 1:
            raise ValueError(f"{name} 必须是单个字符")
        if value in "\r\n":
            raise ValueError(f"{name} 不能是 CR 或 LF")
    if delimiter == quotechar:
        raise ValueError("delimiter 与 quotechar 不能相同")


def _check_byte_dialect(delimiter: str, quotechar: str) -> tuple[int, int]:
    """校验零拷贝入口的分隔符与引号字符

    :param delimiter: 字段分隔符
    :param quotechar: 引号字符
    :return: (分隔符字节, 引号字节)
    :raises ValueError: 不是单个字符 / 单字节 ASCII, 或两者相同
    """
    _check_dialect(delimiter, quotechar)
    for name, value in (("delimiter", delimiter), ("quotechar", quotechar)):
        if ord(value) > 0x7F:
            raise ValueError(f"{name} 必须是单字节 ASCII 字符")
    return ord(delimiter), ord(quotechar)


def _strip_bom(view: memoryview) -> memoryview:
    """去掉开头的 UTF-8 BOM

    :param view: 输入字节视图
    :return: 去掉 BOM 后的视图; 没有 BOM 时返回原视图
    """
    if len(view) >= 3 and view[0] == 0xEF and view[1] == 0xBB and view[2] == 0xBF:
        return view[3:]
    return view


def _consume_byte_newline(view: memoryview, index: int) -> int:
    """跨过当前位置的记录行尾

    :param view: 输入字节视图
    :param index: 指向 CR 或 LF 的下标
    :return: 行尾之后的下标; CRLF 作为一个行尾
    """
    if view[index] == _CR and index + 1 < len(view) and view[index + 1] == _LF:
        return index + 2
    return index + 1


def _parse_byte_field(view: memoryview, index: int, line: int,
                      delimiter: int, quotechar: int) -> tuple[memoryview, int, int]:
    """从 `index` 起解析一个字段, 返回输入 buffer 上的视图

    :param view: 输入字节视图
    :param index: 字段起始下标
    :param line: `index` 所在行号, 1 起算
    :param delimiter: 分隔符字节
    :param quotechar: 引号字节
    :return: (字段视图, 字段之后的下标, 字段之后的当前行号)
    :raises CsvError: 引号未闭合、引号闭合后有多余字符、未加引号的字段里出现引号
    """
    length = len(view)
    if index >= length or view[index] != quotechar:
        start = index
        while index < length and view[index] != delimiter and view[index] not in (_CR, _LF):
            if view[index] == quotechar:
                raise CsvError("未加引号的字段里出现引号", line)
            index += 1
        return view[start:index], index, line

    index += 1
    start = index
    segment = start
    parts: bytearray | None = None
    while True:
        if index >= length:
            raise CsvError("引号未闭合", line)
        current = view[index]
        if current == quotechar:
            if index + 1 < length and view[index + 1] == quotechar:
                if parts is None:
                    parts = bytearray()
                parts.extend(view[segment:index])
                parts.append(quotechar)
                index += 2
                segment = index
                continue
            index += 1
            break
        if current == _CR:
            if index + 1 < length and view[index + 1] == _LF:
                index += 2
            else:
                index += 1
            line += 1
            continue
        if current == _LF:
            index += 1
            line += 1
            continue
        index += 1
    if index < length and view[index] != delimiter and view[index] not in (_CR, _LF):
        raise CsvError("引号闭合后有多余字符", line)
    end = index - 1
    if parts is None:
        return view[start:end], index, line
    parts.extend(view[segment:end])
    return memoryview(bytes(parts)), index, line


def _iter_byte_rows(view: memoryview, delimiter: int,
                    quotechar: int) -> Iterator[tuple[int, list[memoryview]]]:
    """逐条产出记录

    :param view: 输入字节视图
    :param delimiter: 分隔符字节
    :param quotechar: 引号字节
    :return: (记录起始行号, 字段视图表)
    :raises CsvError: 字段解析失败
    """
    length = len(view)
    index = 0
    line = 1
    while index < length:
        if view[index] in (_CR, _LF):
            index = _consume_byte_newline(view, index)
            line += 1
            continue
        row_line = line
        row: list[memoryview] = []
        while True:
            field, index, line = _parse_byte_field(view, index, line, delimiter, quotechar)
            row.append(field)
            if index >= length:
                break
            if view[index] == delimiter:
                index += 1
                continue
            index = _consume_byte_newline(view, index)
            line += 1
            break
        yield row_line, row


def _consume_newline(text: str, index: int) -> int:
    """跨过当前位置的记录行尾

    :param text: CSV 全文
    :param index: 指向 CR 或 LF 的下标
    :return: 行尾之后的下标; CRLF 作为一个行尾
    """
    if text[index] == "\r" and index + 1 < len(text) and text[index + 1] == "\n":
        return index + 2
    return index + 1


def _field_patterns(delimiter: str, quotechar: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """按方言编译字段正则, 供 :func:`loads` 复用

    :param delimiter: 字段分隔符
    :param quotechar: 引号字符
    :return: (无引号字段, 有引号字段); 后者第 1 个分组是字段内容
    """
    delimiter_text = re.escape(delimiter)
    quote_text = re.escape(quotechar)
    unquoted = re.compile(f"[^{delimiter_text}{quote_text}\r\n]*")
    quoted = re.compile(f"{quote_text}((?:[^{quote_text}]|{quote_text}{quote_text})*){quote_text}")
    return unquoted, quoted


def _special_pattern(delimiter: str, quotechar: str) -> re.Pattern[str]:
    """构造"字段需要加引号"的正则: 分隔符、引号与 CR / LF 之一

    :param delimiter: 字段分隔符
    :param quotechar: 引号字符
    :return: 匹配任一特殊字符的正则; 同一方言由 `re` 模块缓存
    """
    return re.compile(f"[{re.escape(delimiter)}{re.escape(quotechar)}\r\n]")


def _count_newlines(text: str, start: int, end: int) -> int:
    """数 `[start, end)` 内的记录行尾数, CRLF 只算一次

    :param text: CSV 全文
    :param start: 起始下标, 含
    :param end: 结束下标, 不含
    :return: 行尾个数
    """
    return (text.count("\r", start, end) + text.count("\n", start, end)
            - text.count("\r\n", start, end))


def _parse_field(text: str, index: int, line: int, delimiter: str, quotechar: str,
                 doubled: str, unquoted: re.Pattern[str],
                 quoted: re.Pattern[str]) -> tuple[str, int, int]:
    """从 `index` 起解析一个字段

    :param text: CSV 全文
    :param index: 字段起始下标; 可以等于 `len(text)`, 表示行尾的最后一个空字段
    :param line: `index` 所在行号, 1 起算
    :param delimiter: 字段分隔符
    :param quotechar: 引号字符
    :param doubled: 两个引号字符, 字段内的一个引号
    :param unquoted: 无引号字段的正则
    :param quoted: 有引号字段的正则, 第 1 个分组是字段内容
    :return: (字段文本, 字段之后的下标, 字段之后的当前行号)
    :raises CsvError: 引号未闭合、引号闭合后有多余字符、未加引号的字段里出现引号
    """
    length = len(text)
    if index < length and text[index] == quotechar:
        matched = quoted.match(text, index)
        if matched is None:
            raise CsvError("引号未闭合", line + _count_newlines(text, index + 1, length))
        field = matched[1]
        if doubled in field:
            field = field.replace(doubled, quotechar)
        line += _count_newlines(field, 0, len(field))
        index = matched.end()
        if index < length and text[index] != delimiter and text[index] not in "\r\n":
            raise CsvError("引号闭合后有多余字符", line)
        return field, index, line
    # `*` 量词保证无引号字段总有匹配, 只有类型检查器看不到这一点。
    matched = unquoted.match(text, index)
    field = matched[0]  # pyright: ignore[reportOptionalSubscript]
    index = matched.end()  # pyright: ignore[reportOptionalMemberAccess]
    if index < length and text[index] == quotechar:
        raise CsvError("未加引号的字段里出现引号", line)
    return field, index, line


def _format_cell(value: Any, special: re.Pattern[str], quotechar: str,
                 doubled: str, single: bool) -> str:
    """把一个单元格格式化成 CSV 字段

    :param value: 单元格值
    :param special: 匹配分隔符 / 引号 / CR / LF 的正则
    :param quotechar: 引号字符
    :param doubled: 两个引号字符
    :param single: 该记录是否只有一个字段; 单字段空值要写成 `""` 以区别于空行
    :return: 字段文本, 必要时已加引号并转义
    :raises TypeError: 单元格类型不支持
    """
    text = value if value.__class__ is str else _cell_text(value)
    if text == "" and single:
        return doubled
    if special.search(text) is None:
        return text
    return quotechar + text.replace(quotechar, doubled) + quotechar


def _cell_text(value: Any) -> str:
    """把单元格值转成文本

    :param value: `str` / `int` / `float` / `bool` / `None`
    :return: 文本形式; `None` 是空串, 布尔是 `true` / `false`
    :raises TypeError: 其它类型
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "-inf" if value < 0 else "inf"
        return repr(value)
    if isinstance(value, str):
        return value
    raise TypeError(f"无法写成 CSV 的单元格类型: {type(value).__name__}")
