# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""YAML 读取与保注释格式化 —— 只依赖标准库的 **注释感知** 子集实现

读入 YAML 文本得到 :class:`Document`: 数据是普通 Python 值 (映射 / 序列 / 标量), 注释与空行
按「文件首、条目之间、条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回
原来的条目, 因此「读 → 写 → 再读」数据不变、重复格式化逐字节一致。

只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
字面与折叠块标量、锚点与别名、core 标签 (`!!str` / `!!int` / `!!float` / `!!bool` / `!!null` /
`!!map` / `!!seq`)、多文档流, 以及 `null` / 布尔 / 整数 / 浮点数。**不**实现 `%` 指令、
行内 `--- content` —— 命中这些写法抛 :class:`YamlUnsupportedError`
(它同时是 :class:`NotImplementedError`), 不用空值或截断糊过去; 多行引号标量按语法错误拒绝。
规则口径 (类型解析表、版式、失败约定) 见同目录 `yaml.md`; 本模块只解析数据, 不校验业务字段。
"""

from __future__ import annotations

import datetime
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "Document", "Mapping", "MappingEntry", "Scalar", "Sequence", "SequenceItem",
    "YamlError", "YamlUnsupportedError", "dump", "dumps", "dumps_all",
    "load", "load_all", "loads", "loads_all",
]


class YamlError(ValueError):
    """YAML 解析或格式化失败 —— 带 **行号** 的错误

    :param message: 失败原因
    :param line: 1 起算的行号; 无法定位时为 `None`
    """

    def __init__(self, message: str, line: int | None = None) -> None:
        self.message = message
        self.line = line
        super().__init__(message if line is None else f"第 {line} 行: {message}")


class YamlUnsupportedError(YamlError, NotImplementedError):
    """写法合法但本轮 **未实现** —— `%` 指令、行内文档标记、未知标签、非标量键

    :param message: 缺哪项能力
    :param line: 1 起算的行号
    """


@dataclass(slots=True)
class Scalar:
    """标量节点 —— 一个已解析的 Python 值

    :param value: `None` / `bool` / `int` / `float` / `str`
    :param trailing: 根节点首行的行尾注释 (含 `#`); 条目内的行尾注释由条目持有
    """

    value: Any = None
    trailing: str | None = None


@dataclass(slots=True)
class MappingEntry:
    """映射条目 —— 一个键、它的值, 以及与它绑定的注释

    :param key: 键 (一律转成 `str`)
    :param value: 值节点
    :param head: 条目之前的独立注释与空行 (`""` 表示空行)
    :param trailing: 该条目首行的行尾注释 (含 `#`)
    """

    key: str
    value: Scalar | Mapping | Sequence
    head: list[str] = field(default_factory=list)
    trailing: str | None = None


@dataclass(slots=True)
class Mapping:
    """映射节点 —— 按插入顺序保存的条目表

    :param entries: 条目表; 键不重复
    :param trailing: 根节点首行的行尾注释 (含 `#`)
    """

    entries: list[MappingEntry] = field(default_factory=list)
    trailing: str | None = None


@dataclass(slots=True)
class SequenceItem:
    """序列项 —— 一个值, 以及与之绑定的注释

    :param value: 值节点
    :param head: 该项之前的独立注释与空行 (`""` 表示空行)
    :param trailing: 该项首行的行尾注释 (含 `#`)
    """

    value: Scalar | Mapping | Sequence
    head: list[str] = field(default_factory=list)
    trailing: str | None = None


@dataclass(slots=True)
class Sequence:
    """序列节点 —— 有序项表

    :param items: 项表
    :param trailing: 根节点首行的行尾注释 (含 `#`)
    """

    items: list[SequenceItem] = field(default_factory=list)
    trailing: str | None = None


Node = Scalar | Mapping | Sequence


@dataclass(slots=True)
class _Segment:
    """一段单文档文本及其在原文中的起始行偏移

    :param lines: 该段的行 (不含 `---` / `...` 标记行)
    :param base: 段首行之前的原文行数, 用于把段内行号还原成绝对行号
    :param marker: 该段的 `---` / `...` 标记所在的 1 起算行号; 无标记时为 `None`
    """

    lines: list[str]
    base: int
    marker: int | None = None


@dataclass(slots=True)
class Document:
    """一份 YAML 文档 —— 根节点加上文件首尾的注释

    :param root: 根节点; 空文档为 `None`
    :param head: 根节点之前的注释与空行 (`""` 表示空行)
    :param tail: 根节点之后的注释与空行
    """

    root: Node | None = None
    head: list[str] = field(default_factory=list)
    tail: list[str] = field(default_factory=list)

    @property
    def value(self) -> Any:
        """**取普通 Python 值**: 映射转 `dict`、序列转 `list`、标量原样

        :return: 与 YAML 数据对应的 Python 值; 空文档为 `None`
        """
        return None if self.root is None else _to_value(self.root)


_INLINE_START = "-?:,[]{}#&*!|>'\"%@`"
_NULLS = frozenset({"", "~", "null", "Null", "NULL"})
_TRUES = frozenset({"true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON"})
_FALSES = frozenset({"false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF"})
_DIGITS = r"[0-9](?:_?[0-9])*"
_INT_RE = re.compile(
    r"^(?P<sign>[-+]?)(?:0[bB](?P<bin>[01](?:_?[01])*)|0[oO](?P<oct>[0-7](?:_?[0-7])*)"
    r"|0[xX](?P<hex>[0-9a-fA-F](?:_?[0-9a-fA-F])*)|(?P<dec>0|[1-9](?:_?[0-9])*))$"
)
_FLOAT_RE = re.compile(
    rf"^[-+]?(?:{_DIGITS}\.(?:{_DIGITS})?|\.{_DIGITS}|{_DIGITS}[eE][-+]?{_DIGITS})$"
)
_SPECIAL_FLOATS = frozenset({".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF",
                             "-.inf", "-.Inf", "-.INF", ".nan", ".NaN", ".NAN"})
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_CORE_TAGS = frozenset({"!!str", "!!int", "!!float", "!!bool", "!!null", "!!map", "!!seq"})
_ANCHOR_RE = re.compile(r"&[^\s\[\]{},:]+")
_TAG_RE = re.compile(r"![^\s\[\]{},]+")
_ALIAS_RE = re.compile(r"\*[^\s\[\]{},:]+")


def _normalize(text: str) -> list[str]:
    """去掉 BOM、统一行尾并切成行

    :param text: YAML 全文
    :return: 行表; 末尾的空行已去掉
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n") if text else []
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _marker(line: str) -> tuple[str, str] | None:
    """识别第 0 列的文档标记

    :param line: 原文行
    :return: `("start", 余下文本)` / `("end", 余下文本)`; 不是标记时为 `None`
    """
    if line.startswith("---") and (len(line) == 3 or line[3] in " \t"):
        return "start", line[3:].strip()
    if line.startswith("...") and (len(line) == 3 or line[3] in " \t"):
        return "end", line[3:].strip()
    return None


def _split_stream(lines: list[str]) -> list[_Segment]:
    """按第 0 列 `---` / `...` 把原文切成单文档段

    :param lines: 已规范化的行
    :return: 文档段表
    :raises YamlError: 结束标记后出现内容
    :raises YamlUnsupportedError: 指令或行内文档内容
    """
    segments: list[_Segment] = []
    buffer: list[str] = []
    buffer_start = 0
    doc_open = False
    ended = False
    index = 0
    while index < len(lines):
        line = lines[index]
        marker = _marker(line)
        if marker is not None:
            kind, rest = marker
            if rest and not rest.startswith("#"):
                raise YamlUnsupportedError("文档标记后请换行", index + 1)
            if kind == "start":
                if doc_open:
                    segments.append(_Segment(buffer, buffer_start, index + 1))
                    buffer = []
                    buffer_start = index + 1
                elif not buffer:
                    buffer_start = index + 1
                doc_open = True
                ended = False
                if rest:
                    buffer.append(rest)
            else:
                if rest:
                    buffer.append(rest)
                if doc_open or buffer:
                    segments.append(_Segment(buffer, buffer_start, index + 1))
                else:
                    segments.append(_Segment([], index + 1, index + 1))
                buffer = []
                buffer_start = index + 1
                doc_open = False
                ended = True
            index += 1
            continue
        if line.startswith("%"):
            raise YamlUnsupportedError("指令未实现", index + 1)
        if ended and not (_is_blank(line) or _is_comment(line)):
            raise YamlError("文档结束标记之后出现内容", index + 1)
        buffer.append(line)
        if not (_is_blank(line) or _is_comment(line)):
            doc_open = True
        index += 1
    if doc_open or buffer or not segments:
        segments.append(_Segment(buffer, buffer_start, None))
    return segments


def _parse_stream(text: str) -> tuple[list[Document], list[_Segment]]:
    """解析整段文本为多份文档

    :param text: YAML 全文
    :return: `(文档表, 段表)`
    :raises YamlError: 语法错误
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    segments = _split_stream(_normalize(text))
    documents: list[Document] = []
    for segment in segments:
        parser = _Parser("\n".join(segment.lines))
        try:
            documents.append(parser.parse())
        except YamlError as exc:
            line = None if exc.line is None else exc.line + segment.base
            raise type(exc)(exc.message, line) from None
    return documents, segments


def loads_all(text: str) -> list[Document]:
    """**解析 YAML 文本流**: 支持 `---` / `...` 分隔的多份文档

    :param text: YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
    :return: 文档表; 空文本返回一个空文档
    :raises YamlError: 语法错误
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    return _parse_stream(text)[0]


def loads(text: str) -> Document:
    """**解析单份 YAML 文档**: 保留注释与空行位置

    :param text: YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
    :return: 文档对象, 数据见 :attr:`Document.value`, 版式见 :func:`dumps`
    :raises YamlError: 语法错误, 或文本含多份文档
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    documents, segments = _parse_stream(text)
    if len(documents) != 1:
        line = segments[1].marker if len(segments) > 1 and segments[1].marker is not None else 1
        raise YamlError("存在多份文档, 请用 loads_all", line)
    return documents[0]


def load(path: str | Path) -> Document:
    """**读取单份 YAML 文件**: 按 UTF-8 解码后解析

    :param path: 文件路径
    :return: 文档对象
    :raises OSError: 文件不存在或不可读
    :raises YamlError: 语法错误, 或文本含多份文档
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    target = Path(path)
    try:
        return loads(target.read_text(encoding="utf-8"))
    except YamlError as exc:
        raise YamlError(f"{target}: {exc.message}", exc.line) from None


def load_all(path: str | Path) -> list[Document]:
    """**读取多份 YAML 文档**: 按 UTF-8 解码后解析

    :param path: 文件路径
    :return: 文档表
    :raises OSError: 文件不存在或不可读
    :raises YamlError: 语法错误
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    target = Path(path)
    try:
        return loads_all(target.read_text(encoding="utf-8"))
    except YamlError as exc:
        raise YamlError(f"{target}: {exc.message}", exc.line) from None


def dumps(document: Document | Any) -> str:
    """**格式化输出**: 文档按保注释版式写出, 普通值按同一版式生成

    :param document: :class:`Document` 或普通 Python 值 (映射 / 序列 / 标量)
    :return: UTF-8 文本, LF 行尾, 非空时末尾恰好一个换行
    :raises YamlError: 文档树里有无法写出的值
    :raises TypeError: 普通值含非 YAML 标量类型
    """
    if isinstance(document, Document):
        root, head, tail = document.root, list(document.head), list(document.tail)
    else:
        root, head, tail = _value_node(document), [], []
    lines: list[str] = list(head)
    if root is not None:
        _emit_root(root, lines)
    lines.extend(tail)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n" if lines else ""


def dumps_all(documents: list[Document]) -> str:
    """**格式化多份文档**: 每份文档前写 `---`

    :param documents: 文档表
    :return: UTF-8 文本; 空表返回空串
    :raises TypeError: 元素不是 :class:`Document`
    """
    parts: list[str] = []
    for document in documents:
        if not isinstance(document, Document):
            raise TypeError("dumps_all 只接受 Document")
        parts.append("---\n" + dumps(document))
    return "".join(parts)


def dump(document: Document | Any, path: str | Path) -> None:
    """**写出 YAML 文件**: UTF-8、LF、末尾一个换行

    :param document: :class:`Document` 或普通 Python 值
    :param path: 目标路径; 父目录必须已存在
    :raises OSError: 目录不存在或不可写
    :raises YamlError: 文档树里有无法写出的值
    :raises TypeError: 普通值含非 YAML 标量类型
    """
    text = dumps(document)
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def _to_value(node: Node) -> Any:
    """把节点树转成普通 Python 值

    :param node: 任意节点
    :return: `dict` / `list` / 标量
    """
    if isinstance(node, Scalar):
        return node.value
    if isinstance(node, Mapping):
        return {entry.key: _to_value(entry.value) for entry in node.entries}
    return [_to_value(item.value) for item in node.items]


def _value_node(value: Any) -> Node:
    """把普通 Python 值转成节点树 (注释为空)

    :param value: 映射 / 序列 / 标量
    :return: 节点树
    :raises TypeError: 值不是可写出的类型或映射键不是字符串
    """
    if isinstance(value, (Mapping, Sequence, Scalar)):
        return value
    if value is None or isinstance(value, (bool, int, float, str, datetime.date)):
        return Scalar(value)
    if isinstance(value, dict):
        entries: list[MappingEntry] = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"映射键必须是字符串: {key!r}")
            entries.append(MappingEntry(key, _value_node(item)))
        return Mapping(entries)
    if isinstance(value, (list, tuple)):
        return Sequence([SequenceItem(_value_node(item)) for item in value])
    raise TypeError(f"无法写出的类型: {type(value).__name__}")


def _resolve_plain(text: str, line: int | None = None) -> Any:
    """按类型表解析裸标量

    :param text: 去空白后的裸标量文本
    :param line: 行号, 用于报错
    :return: `None` / `bool` / `int` / `float` / `date` / `str`
    :raises YamlError: 形如 `YYYY-MM-DD` 但日期不存在
    """
    if text in _NULLS:
        return None
    if text in _TRUES:
        return True
    if text in _FALSES:
        return False
    if text in _SPECIAL_FLOATS:
        lowered = text.lower()
        return float("-inf") if lowered.startswith("-") else (
            float("nan") if lowered.endswith("nan") else float("inf")
        )
    matched = _INT_RE.match(text)
    if matched is not None:
        base = 10
        digits = matched.group("dec")
        if matched.group("bin") is not None:
            base, digits = 2, matched.group("bin")
        elif matched.group("oct") is not None:
            base, digits = 8, matched.group("oct")
        elif matched.group("hex") is not None:
            base, digits = 16, matched.group("hex")
        number = int(digits.replace("_", ""), base)
        return -number if matched.group("sign") == "-" else number
    if _FLOAT_RE.match(text) is not None:
        return float(text.replace("_", ""))
    if _DATE_RE.fullmatch(text) is not None:
        try:
            return datetime.date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
        except ValueError:
            raise YamlError(f"日期 {text} 不合法", line) from None
    return text


def _unquote_single(text: str, line: int) -> str:
    """解析单引号标量

    :param text: 含首尾引号的文本
    :param line: 行号, 用于报错
    :return: 去引号后的字符串
    :raises YamlError: 引号未闭合
    """
    if len(text) < 2 or not text.endswith("'"):
        raise YamlError("单引号未闭合", line)
    return text[1:-1].replace("''", "'")


_DOUBLE_ESCAPES = {
    "0": "\0", "a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f",
    "r": "\r", "e": "\x1b", '"': '"', "\\": "\\", "/": "/", " ": " ", "N": "\x85",
    "_": "\xa0", "L": "\u2028", "P": "\u2029",
}


def _unquote_double(text: str, line: int) -> str:
    """解析双引号标量 (含 YAML 转义)

    :param text: 含首尾引号的文本
    :param line: 行号, 用于报错
    :return: 去引号并解转义后的字符串
    :raises YamlError: 引号未闭合或转义不认识
    """
    if len(text) < 2 or not text.endswith('"'):
        raise YamlError("双引号未闭合", line)
    body, out, i = text[1:-1], [], 0
    while i < len(body):
        char = body[i]
        if char != "\\":
            out.append(char)
            i += 1
            continue
        i += 1
        if i >= len(body):
            raise YamlError("双引号转义不完整", line)
        marker = body[i]
        if marker in _DOUBLE_ESCAPES:
            out.append(_DOUBLE_ESCAPES[marker])
            i += 1
        elif marker in "xuU":
            width = {"x": 2, "u": 4, "U": 8}[marker]
            digits = body[i + 1:i + 1 + width]
            if len(digits) != width or not re.fullmatch(r"[0-9a-fA-F]+", digits):
                raise YamlError(f"双引号转义 \\{marker} 缺十六进制位", line)
            try:
                out.append(chr(int(digits, 16)))
            except ValueError:
                raise YamlError(f"双引号转义 \\{marker} 码点非法", line) from None
            i += 1 + width
        else:
            raise YamlError(f"双引号转义 \\{marker} 不认识", line)
    return "".join(out)


def _coerce_text(tag: str, text: str, line: int) -> Any:
    """按 core 标签解释标量文本

    :param tag: `!!str` / `!!int` / `!!float` / `!!bool` / `!!null`
    :param text: 已去引号的标量文本
    :param line: 行号, 用于报错
    :return: 标签要求的值
    :raises YamlError: 标签与文本不匹配
    """
    if tag == "!!str":
        return text
    if tag == "!!null":
        if text in _NULLS:
            return None
        raise YamlError(f"标签 {tag} 与标量 `{text}` 不匹配", line)
    if tag == "!!bool":
        if text in _TRUES:
            return True
        if text in _FALSES:
            return False
        raise YamlError(f"标签 {tag} 与标量 `{text}` 不匹配", line)
    if tag == "!!int":
        matched = _INT_RE.match(text)
        if matched is None:
            raise YamlError(f"标签 {tag} 与标量 `{text}` 不匹配", line)
        base, digits = 10, matched.group("dec")
        if matched.group("bin") is not None:
            base, digits = 2, matched.group("bin")
        elif matched.group("oct") is not None:
            base, digits = 8, matched.group("oct")
        elif matched.group("hex") is not None:
            base, digits = 16, matched.group("hex")
        number = int(digits.replace("_", ""), base)
        return -number if matched.group("sign") == "-" else number
    if tag == "!!float":
        if text in _SPECIAL_FLOATS:
            lowered = text.lower()
            return float("-inf") if lowered.startswith("-") else (
                float("nan") if lowered.endswith("nan") else float("inf")
            )
        if _FLOAT_RE.match(text) is not None:
            return float(text.replace("_", ""))
        matched = _INT_RE.match(text)
        if matched is not None:
            return float(_coerce_text("!!int", text, line))
        raise YamlError(f"标签 {tag} 与标量 `{text}` 不匹配", line)
    raise YamlError(f"标签 {tag} 不能用于标量", line)


def _read_properties(text: str, line: int) -> tuple[str | None, str | None, str]:
    """读取节点前的 `&anchor` / `!tag` 属性

    :param text: 已去注释的节点文本
    :param line: 行号, 用于报错
    :return: `(锚点, 标签, 余下文本)`
    :raises YamlError: 锚点/标签为空或重复
    :raises YamlUnsupportedError: 非 core 标签
    """
    anchor: str | None = None
    tag: str | None = None
    rest = text.lstrip()
    while rest[:1] in ("&", "!"):
        if rest[0] == "&":
            matched = _ANCHOR_RE.match(rest)
            if matched is None:
                raise YamlError("锚点名不能为空", line)
            if anchor is not None:
                raise YamlError("重复的锚点", line)
            anchor = matched.group()[1:]
        else:
            matched = _TAG_RE.match(rest)
            if matched is None:
                raise YamlError("标签不能为空", line)
            if tag is not None:
                raise YamlError("重复的标签", line)
            token = matched.group()
            if token not in _CORE_TAGS:
                raise YamlUnsupportedError(f"标签 {token} 未实现", line)
            tag = token
        rest = rest[matched.end():].lstrip()
    return anchor, tag, rest


def _key_text(value: Any) -> str:
    """把标量值转成映射键文本

    :param value: 标量值
    :return: 键文本; `None` 为 `"null"`, 布尔按小写
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return str(value).lower()
    return str(value)


def _merge_sources(node: Node, line: int) -> list[Mapping]:
    """把合并键的值拆成若干映射

    :param node: 合并键的值节点
    :param line: 行号, 用于报错
    :return: 映射表, 按声明顺序
    :raises YamlError: 值既不是映射也不是映射序列
    """
    if isinstance(node, Mapping):
        return [node]
    if isinstance(node, Sequence):
        sources: list[Mapping] = []
        for item in node.items:
            if not isinstance(item.value, Mapping):
                raise YamlError("合并键的值必须是映射或映射序列", line)
            sources.append(item.value)
        return sources
    raise YamlError("合并键的值必须是映射或映射序列", line)


def _merge_into(mapping: Mapping, sources: list[Mapping], explicit: set[str],
                merged: dict[str, int]) -> None:
    """把若干映射的条目并进目标映射, 先到的优先

    :param mapping: 目标映射
    :param sources: 合并来源
    :param explicit: 已出现的显式键
    :param merged: 已并入的键到条目下标的映射
    :return: 无
    """
    for source in sources:
        for item in source.entries:
            if item.key in explicit or item.key in merged:
                continue
            merged[item.key] = len(mapping.entries)
            mapping.entries.append(MappingEntry(item.key, item.value))


def _place_entry(mapping: Mapping, entry: MappingEntry, explicit: set[str],
                 merged: dict[str, int], line: int) -> None:
    """放一个显式条目: 同名时覆盖已合并的值并保留位置

    :param mapping: 目标映射
    :param entry: 条目
    :param explicit: 已出现的显式键
    :param merged: 已并入的键到条目下标的映射
    :param line: 行号, 用于报错
    :return: 无
    :raises YamlError: 显式键重复
    """
    if entry.key in explicit:
        raise YamlError(f"键重复: {entry.key}", line)
    explicit.add(entry.key)
    if entry.key in merged:
        mapping.entries[merged[entry.key]] = entry
        return
    mapping.entries.append(entry)


def _scalar(text: str, line: int, tag: str | None = None) -> Scalar:
    """解析一个已经独立的标量文本

    :param text: 裸标量或带引号的标量
    :param line: 行号, 用于报错
    :param tag: 可选的 core 标签
    :return: 标量节点
    :raises YamlError: 引号未闭合、转义不认识、标签不匹配
    """
    text = text.strip()
    quoted = text[:1] in ("'", '"')
    if text[:1] == "'":
        raw = _unquote_single(text, line)
    elif text[:1] == '"':
        raw = _unquote_double(text, line)
    else:
        raw = text
    if tag is not None:
        return Scalar(_coerce_text(tag, raw, line))
    return Scalar(raw if quoted else _resolve_plain(raw, line))


def _split_comment(text: str) -> tuple[str, str | None]:
    """把一行切成正文与行尾注释

    行尾注释的判据是 YAML 的空格前缀: `#` 位于行首或紧跟在空白之后, 且不在引号内。

    :param text: 去掉行首缩进的一行
    :return: `(正文, 注释)`; 无注释时第二项为 `None`
    """
    quote = ""
    i = 0
    while i < len(text):
        char = text[i]
        if quote == "'":
            if char == "'":
                if text[i + 1:i + 2] == "'":
                    i += 2
                    continue
                quote = ""
        elif quote == '"':
            if char == "\\":
                i += 2
                continue
            if char == '"':
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip(), text[i:].rstrip()
        i += 1
    return text.rstrip(), None


def _split_key(text: str) -> tuple[str, str] | None:
    """从映射行里切出键与余下部分

    :param text: 去掉行首缩进、已去掉注释的一行
    :return: `(键, 余下部分)`; 不是映射行时为 `None`
    """
    quote = ""
    depth = 0
    i = 0
    while i < len(text):
        char = text[i]
        if quote == "'":
            if char == "'":
                if text[i + 1:i + 2] == "'":
                    i += 2
                    continue
                quote = ""
        elif quote == '"':
            if char == "\\":
                i += 2
                continue
            if char == '"':
                quote = ""
        elif char in "'\"":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == ":" and depth == 0 and (i + 1 == len(text) or text[i + 1] in " \t"):
            return text[:i].rstrip(), text[i + 1:].strip()
        i += 1
    return None


def _is_sequence_line(text: str) -> bool:
    """一行是否为块序列项 (`-` 或 `- ` 起头)

    :param text: 去掉行首缩进的一行
    :return: 是序列项为真
    """
    return text == "-" or text.startswith("- ")


def _is_explicit_key(text: str) -> bool:
    """一行是否为复杂键的 `?` 指示符

    :param text: 去掉行首缩进的一行
    :return: 是 `?` 或 `? ` 起头为真
    """
    return text == "?" or text.startswith("? ")


def _is_value_indicator(text: str) -> bool:
    """一行是否为复杂键的值指示符 `:`

    :param text: 去掉行首缩进的一行
    :return: 是 `:` 或 `: ` 起头为真
    """
    return text == ":" or text.startswith(": ")


def _leading_spaces(text: str, line: int) -> int:
    """计算行首空格数, 并拒绝 Tab 缩进

    :param text: 原始行
    :param line: 行号, 用于报错
    :return: 行首空格数
    :raises YamlError: 行首缩进里出现 Tab
    """
    count = 0
    while count < len(text) and text[count] == " ":
        count += 1
    if count < len(text) and text[count] == "\t":
        raise YamlError("缩进不能用 Tab", line)
    return count


def _is_blank(text: str) -> bool:
    """一行是否只有空白

    :param text: 原始行
    :return: 空白行为真
    """
    return text.strip() == ""


def _is_comment(text: str) -> bool:
    """一行是否为独立注释行

    :param text: 原始行
    :return: 注释行为真
    """
    return text.lstrip(" ").startswith("#")


class _Parser:
    """行式递归下降解析器 —— 内部使用

    `pos` 指向下一条待处理行; 缩进与行号在读取时计算。注释与空行由 `_take_pending` 收集,
    在确认下一行仍属于当前块之后才挂到条目上, 从而把块尾的注释留给外层。
    """

    def __init__(self, text: str) -> None:
        self.lines = _normalize(text)
        self.pos = 0
        self.anchors: dict[str, Node] = {}

    def parse(self) -> Document:
        """解析整份文本

        :return: 文档对象
        :raises YamlError: 语法错误
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        first = self._peek()
        if first is None:
            return Document(None, self._take_pending(len(self.lines)), [])
        index, text = first
        indent = _leading_spaces(text, index + 1)
        head = self._take_pending(index)
        root = self._parse_node(indent, index)
        tail: list[str] = []
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if _is_blank(line):
                tail.append("")
            elif _is_comment(line):
                tail.append(line.lstrip(" ").rstrip())
            else:
                raise YamlError("文档内容之后还有多余的行", self.pos + 1)
            self.pos += 1
        return Document(root, head, tail)

    def _peek(self) -> tuple[int, str] | None:
        """看下一条内容行 (跳过空行与独立注释, 不移动 `pos`)

        :return: `(行下标, 原始行)`; 没有内容行时为 `None`
        """
        index = self.pos
        while index < len(self.lines):
            line = self.lines[index]
            if not _is_blank(line) and not _is_comment(line):
                return index, line
            index += 1
        return None

    def _take_pending(self, index: int) -> list[str]:
        """收走 `pos` 到 `index` 之间的空行与注释

        :param index: 下一条内容行的下标
        :return: 注释与空行文本 (`""` 表示空行)
        """
        pending: list[str] = []
        while self.pos < index:
            line = self.lines[self.pos]
            pending.append("" if _is_blank(line) else line.lstrip(" ").rstrip())
            self.pos += 1
        return pending

    def _resolve_alias(self, text: str, line: int) -> Node:
        """解析 `*alias` 并取回先前登记的锚点节点

        :param text: 以 `*` 开头的别名文本
        :param line: 行号, 用于报错
        :return: 锚点节点
        :raises YamlError: 别名为空、后面还有内容或未知别名
        """
        matched = _ALIAS_RE.fullmatch(text.strip())
        if matched is None:
            raise YamlError("别名之后还有内容", line)
        name = matched.group()[1:]
        if name not in self.anchors:
            raise YamlError(f"未知别名: {name}", line)
        return self.anchors[name]

    def _finish(self, node: Node, anchor: str | None, tag: str | None, line: int) -> Node:
        """校验容器标签并登记锚点

        :param node: 刚解析完的节点
        :param anchor: 可选的锚点名
        :param tag: 可选的标签
        :param line: 行号, 用于报错
        :return: 原节点
        :raises YamlError: 标签与节点形状不符
        """
        if tag is not None:
            if isinstance(node, Mapping):
                if tag != "!!map":
                    raise YamlError(f"标签 {tag} 与节点形状不符", line)
            elif isinstance(node, Sequence):
                if tag != "!!seq":
                    raise YamlError(f"标签 {tag} 与节点形状不符", line)
            elif tag in ("!!map", "!!seq"):
                raise YamlError(f"标签 {tag} 不能用于标量", line)
        if anchor is not None:
            self.anchors[anchor] = node
        return node

    def _parse_node(self, indent: int, index: int) -> Node:
        """解析一个块节点, 从 `index` 行起

        :param indent: 节点内容起始列
        :param index: 节点首行下标
        :return: 节点
        :raises YamlError: 语法错误
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        text = self.lines[index].strip()
        content, trailing = _split_comment(text)
        if content.startswith("%"):
            raise YamlUnsupportedError("指令未实现", index + 1)
        if _is_explicit_key(content):
            return self._parse_mapping(indent)
        if _is_sequence_line(content):
            return self._parse_sequence(indent)
        if content[:1] in "[{":
            node = self._parse_flow_at(content, index)
            node.trailing = trailing
            return node
        if content[:1] in "|>":
            return self._parse_block_scalar(content, indent, index)
        if _split_key(content) is not None:
            return self._parse_mapping(indent)
        anchor, tag, rest = _read_properties(content, index + 1)
        line = index + 1
        if rest == "":
            self.pos = index + 1
            following = self._peek()
            if following is not None:
                column = _leading_spaces(following[1], following[0] + 1)
                if column > indent:
                    node = self._parse_node(column, following[0])
                else:
                    node = Scalar(None)
            else:
                node = Scalar(None)
            if trailing:
                node.trailing = trailing
            return self._finish(node, anchor, tag, line)
        if rest.startswith("*"):
            if tag is not None:
                raise YamlError("别名不能带标签", line)
            self.pos = index + 1
            return self._finish(self._resolve_alias(rest, line), anchor, tag, line)
        if rest[:1] in "[{":
            node = self._parse_flow_at(rest, index)
            node.trailing = trailing
            return self._finish(node, anchor, tag, line)
        if rest[:1] in "|>":
            node = self._parse_block_scalar(rest, indent, index, tag)
            return self._finish(node, anchor, tag, line)
        if _is_sequence_line(rest) or _split_key(rest) is not None:
            raise YamlUnsupportedError("锚点 / 标签后的块集合请换行", line)
        node = self._parse_plain(rest, indent, index, tag)
        node.trailing = trailing
        return self._finish(node, anchor, tag, line)

    def _reject_continuation(self, indent: int, line: int) -> None:
        """拒绝比当前行更深的后续内容 (值之后的更深行不属于标量)

        :param indent: 当前键 / 项的缩进
        :param line: 当前行号
        :raises YamlError: 后续行缩进更深
        """
        following = self._peek()
        if following is not None and _leading_spaces(following[1], following[0] + 1) > indent:
            raise YamlError("值之后出现更深缩进的行", line)

    def _parse_mapping(self, indent: int,
                       first: tuple[str, str, int, str | None] | None = None) -> Mapping:
        """解析块映射

        :param indent: 键所在列
        :param first: 紧凑写法里已取出的首条目 `(键, 余下部分, 行下标, 行尾注释)`
        :return: 映射节点
        :raises YamlError: 键重复、缩进不一致、合并值不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        mapping = Mapping()
        explicit: set[str] = set()
        merged: dict[str, int] = {}
        if first is not None:
            raw_key, rest, first_index, first_trailing = first
            self._add_entry(mapping, raw_key, rest, indent, first_index, first_trailing,
                            [], explicit, merged)
        while True:
            following = self._peek()
            if following is None:
                break
            index, line = following
            column = _leading_spaces(line, index + 1)
            if column < indent:
                break
            if column > indent:
                raise YamlError("缩进不一致", index + 1)
            text = line.strip()
            if _is_sequence_line(text):
                raise YamlError("此处应为映射键, 却读到序列项", index + 1)
            content, inline_comment = _split_comment(text)
            if _is_explicit_key(content):
                head = self._take_pending(index)
                self._add_explicit(mapping, content, indent, index, inline_comment,
                                   head, explicit, merged)
                continue
            parts = _split_key(content)
            if parts is None:
                raise YamlError("此处应为映射键", index + 1)
            head = self._take_pending(index)
            self._add_entry(mapping, parts[0], parts[1], indent, index, inline_comment,
                            head, explicit, merged)
        return mapping

    def _add_explicit(self, mapping: Mapping, content: str, indent: int, index: int,
                      trailing: str | None, head: list[str],
                      explicit: set[str], merged: dict[str, int]) -> None:
        """把一个复杂键条目 (`? key` 加可选的 `: value`) 并进映射

        :param mapping: 目标映射
        :param content: `?` 开头的正文 (已去注释)
        :param indent: 键所在列
        :param index: `?` 所在行的下标 (0 起算)
        :param trailing: `?` 行的行尾注释
        :param head: 条目之前的独立注释
        :param explicit: 已出现的显式键
        :param merged: 已并入的键到条目下标的映射
        :return: 无
        :raises YamlError: 键重复
        :raises YamlUnsupportedError: 键不是标量或行内带值
        """
        rest = content[1:].strip()
        if rest == "" or rest[:1] in "[{":
            raise YamlUnsupportedError("非标量键未实现", index + 1)
        if _split_key(rest) is not None:
            raise YamlUnsupportedError("复杂键的值请另起一行", index + 1)
        key = self._parse_key(rest, index + 1)
        self.pos = index + 1
        value, comment = self._parse_explicit_value(indent)
        entry = MappingEntry(key, value, head, trailing if trailing is not None else comment)
        _place_entry(mapping, entry, explicit, merged, index + 1)

    def _parse_explicit_value(self, indent: int) -> tuple[Node, str | None]:
        """解析复杂键后面的 `: value` 行; 没有该行时值为空

        :param indent: 键所在列, 值指示符必须与之对齐
        :return: `(值节点, 该行的行尾注释)`
        :raises YamlError: 值不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        following = self._peek()
        if following is None:
            return Scalar(None), None
        next_index, next_line = following
        if _leading_spaces(next_line, next_index + 1) != indent:
            return Scalar(None), None
        content, inline_comment = _split_comment(next_line.strip())
        if not _is_value_indicator(content):
            return Scalar(None), None
        self.pos = next_index + 1
        return self._parse_value(content[1:].strip(), indent, next_index), inline_comment

    def _add_entry(self, mapping: Mapping, raw_key: str, rest: str, indent: int, index: int,
                   trailing: str | None, head: list[str],
                   explicit: set[str], merged: dict[str, int]) -> None:
        """把一个条目并进映射, 处理合并键与重复键

        :param mapping: 目标映射
        :param raw_key: 键文本 (裸键或带引号)
        :param rest: `:` 之后的文本
        :param indent: 键所在列
        :param index: 行下标 (0 起算)
        :param trailing: 已经取出的行尾注释
        :param head: 条目之前的独立注释
        :param explicit: 已出现的显式键
        :param merged: 已并入的键到条目下标的映射
        :return: 无
        :raises YamlError: 键重复或合并值不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        if raw_key == "<<":
            self.pos = index + 1
            value = self._parse_value(rest, indent, index)
            _merge_into(mapping, _merge_sources(value, index + 1), explicit, merged)
            return
        entry = self._parse_entry(raw_key, rest, indent, index, trailing)
        entry.head = head
        _place_entry(mapping, entry, explicit, merged, index + 1)

    def _parse_entry(self, raw_key: str, rest: str, indent: int, index: int,
                     trailing: str | None) -> MappingEntry:
        """解析一个映射条目及其值

        :param raw_key: 键文本 (裸键或带引号)
        :param rest: `:` 之后的文本
        :param indent: 键所在列
        :param index: 行下标 (0 起算)
        :param trailing: 已经取出的行尾注释
        :return: 条目
        :raises YamlError: 键或值不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        key = self._parse_key(raw_key, index + 1)
        self.pos = index + 1
        value = self._parse_value(rest, indent, index)
        return MappingEntry(key, value, [], trailing)

    def _parse_key(self, text: str, line: int) -> str:
        """解析映射键, 只接受标量

        :param text: 键文本 (裸键或带引号)
        :param line: 行号
        :return: 字符串键
        :raises YamlError: 键为空或带引号不合法
        :raises YamlUnsupportedError: 非标量键或非 core 标签
        """
        if text == "":
            raise YamlError("键不能为空", line)
        if text[:1] in ("'", '"'):
            return str(_scalar(text, line).value)
        if text[:1] == "*":
            node = self._resolve_alias(text, line)
            if not isinstance(node, Scalar):
                raise YamlUnsupportedError("非标量键未实现", line)
            return _key_text(node.value)
        anchor, tag, rest = _read_properties(text, line)
        if rest == "":
            raise YamlError("键不能为空", line)
        if rest[:1] in "[{":
            raise YamlUnsupportedError("非标量键未实现", line)
        if anchor is None and tag is None:
            return rest
        node = _scalar(rest, line, tag)
        if anchor is not None:
            self.anchors[anchor] = node
        return _key_text(node.value)

    def _parse_value(self, rest: str, indent: int, index: int) -> Node:
        """解析映射条目的值

        :param rest: `:` 之后的文本
        :param indent: 键所在列
        :param index: 条目所在行的下标 (0 起算)
        :return: 值节点
        :raises YamlError: 值不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        line = index + 1
        anchor, tag, body = _read_properties(rest, line)
        if anchor is None and tag is None:
            body = rest
        if body == "":
            following = self._peek()
            if following is not None:
                column = _leading_spaces(following[1], following[0] + 1)
                if column > indent:
                    node = self._parse_node(column, following[0])
                    return self._finish(node, anchor, tag, line)
                if column == indent and _is_sequence_line(following[1].strip()):
                    node = self._parse_sequence(indent)
                    return self._finish(node, anchor, tag, line)
            return self._finish(Scalar(None), anchor, tag, line)
        if body.startswith("*"):
            if tag is not None:
                raise YamlError("别名不能带标签", line)
            return self._finish(self._resolve_alias(body, line), anchor, tag, line)
        if body[:1] in "|>":
            node = self._parse_block_scalar(body, indent, index, tag)
            return self._finish(node, anchor, tag, line)
        if body[:1] in "[{":
            node = self._parse_flow_at(body, index)
            self._reject_continuation(indent, line)
            return self._finish(node, anchor, tag, line)
        if (anchor is not None or tag is not None) and (
            _is_sequence_line(body) or _split_key(body) is not None
        ):
            raise YamlUnsupportedError("锚点 / 标签后的块集合请换行", line)
        node = self._parse_plain(body, indent, index, tag)
        return self._finish(node, anchor, tag, line)

    def _parse_plain(self, text: str, parent: int, index: int,
                     tag: str | None = None) -> Node:
        """解析裸标量, 并折叠更深缩进的后续行

        YAML 的裸标量可以跨行: 单行换行折成空格, 空行折成换行, 末尾空行不属于标量。
        带引号的标量不跨行, 引号未闭合由 :func:`_scalar` 报错。

        :param text: 首行标量文本 (已去注释)
        :param parent: 标量所在条目的缩进; 只有更深的行才是续行
        :param index: 首行下标 (0 起算)
        :param tag: 可选的 core 标签
        :return: 标量或别名节点
        :raises YamlError: 引号未闭合、别名未知等语法错误
        """
        if text[:1] in "'\"":
            self.pos = index + 1
            return _scalar(text, index + 1, tag)
        pieces = [text]
        cursor = index + 1
        while cursor < len(self.lines):
            line = self.lines[cursor]
            if _is_comment(line):
                break
            if _is_blank(line):
                look = cursor
                while look < len(self.lines) and _is_blank(self.lines[look]):
                    look += 1
                if look >= len(self.lines) or _is_comment(self.lines[look]):
                    break
                if _leading_spaces(self.lines[look], look + 1) <= parent:
                    break
                pieces.extend([""] * (look - cursor))
                cursor = look
                continue
            if _leading_spaces(line, cursor + 1) <= parent:
                break
            content, _ = _split_comment(line.strip())
            if _split_key(content) is not None:
                raise YamlError("标量续行不能含 `: `", cursor + 1)
            if _is_sequence_line(content):
                raise YamlError("标量续行不能以 `- ` 开头", cursor + 1)
            pieces.append(content.strip())
            cursor += 1
        if len(pieces) == 1:
            self.pos = index + 1
            return _scalar(text, index + 1, tag)
        self.pos = cursor
        folded = _fold(pieces).strip("\n")
        if tag is not None:
            return Scalar(_coerce_text(tag, folded, index + 1))
        return Scalar(folded)

    def _parse_sequence(self, indent: int,
                        first: tuple[str, int, str | None] | None = None) -> Sequence:
        """解析块序列

        :param indent: `-` 所在列
        :param first: 紧凑写法里已取出的首项 `(文本, 行下标, 行尾注释)`
        :return: 序列节点
        :raises YamlError: 缩进不一致
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        sequence = Sequence()
        if first is not None:
            sequence.items.append(self._parse_item(first[0], indent, first[1], first[2]))
        while True:
            following = self._peek()
            if following is None:
                break
            index, line = following
            column = _leading_spaces(line, index + 1)
            if column < indent:
                break
            if column > indent:
                raise YamlError("缩进不一致", index + 1)
            text = line.strip()
            if not _is_sequence_line(text):
                break
            head = self._take_pending(index)
            body = text[1:]
            child = indent + 1 + len(body) - len(body.lstrip(" "))
            item = self._parse_item(body.lstrip(" "), indent, index, None, child)
            item.head = head
            sequence.items.append(item)
        return sequence

    def _parse_item(self, text: str, indent: int, index: int,
                    trailing: str | None = None, child: int | None = None) -> SequenceItem:
        """解析一个序列项

        :param text: `-` 之后的文本
        :param indent: `-` 所在列
        :param index: 行下标 (0 起算)
        :param trailing: 已经取出的行尾注释
        :param child: `-` 之后内容的起始列; 缺省取 `indent + 2`
        :return: 序列项
        :raises YamlError: 项不合法
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        child = indent + 2 if child is None else child
        content, inline_comment = _split_comment(text)
        comment = trailing or inline_comment
        line = index + 1
        anchor, tag, body = _read_properties(content, line)
        if anchor is None and tag is None:
            body = content
        if body == "":
            self.pos = index + 1
            following = self._peek()
            if following is not None and _leading_spaces(following[1], following[0] + 1) > indent:
                column = _leading_spaces(following[1], following[0] + 1)
                node = self._parse_node(column, following[0])
                return SequenceItem(self._finish(node, anchor, tag, line), [], comment)
            return SequenceItem(self._finish(Scalar(None), anchor, tag, line), [], comment)
        if body.startswith("*"):
            if tag is not None:
                raise YamlError("别名不能带标签", line)
            self.pos = index + 1
            return SequenceItem(self._finish(self._resolve_alias(body, line), anchor, tag, line), [], comment)
        if _is_explicit_key(body):
            raise YamlUnsupportedError("序列项里的复杂键请换行", line)
        if _is_sequence_line(body):
            self.pos = index
            nested = self._parse_sequence(child, (body[1:].lstrip(), index, comment))
            return SequenceItem(self._finish(nested, anchor, tag, line))
        parts = _split_key(body)
        if parts is not None:
            self.pos = index
            compact = self._parse_mapping(child, (parts[0], parts[1], index, comment))
            return SequenceItem(self._finish(compact, anchor, tag, line))
        if body[:1] in "|>":
            node = self._parse_block_scalar(body, indent, index, tag)
            return SequenceItem(self._finish(node, anchor, tag, line), [], comment)
        if body[:1] in "[{":
            node = self._parse_flow_at(body, index)
            self._reject_continuation(indent, line)
            return SequenceItem(self._finish(node, anchor, tag, line), [], comment)
        node = self._parse_plain(body, indent, index, tag)
        return SequenceItem(self._finish(node, anchor, tag, line), [], comment)

    def _parse_flow_at(self, text: str, index: int) -> Node:
        """解析流式集合, 需要时续读后续行直到括号配平

        :param text: 以 `[` 或 `{` 开头的首行文本 (已去注释)
        :param index: 首行下标 (0 起算)
        :return: 映射或序列节点
        :raises YamlError: 流式集合不合法或未闭合
        """
        chunk = text
        cursor = index
        while not _flow_balanced(chunk):
            cursor += 1
            if cursor >= len(self.lines):
                raise YamlError("流式集合未闭合", index + 1)
            part, _ = _split_comment(self.lines[cursor].strip())
            chunk += " " + part
        parser = _FlowParser(chunk, index + 1, self.anchors)
        node = parser.parse()
        if parser.pos != len(chunk):
            raise YamlError("流式集合之后还有多余内容", index + 1)
        self.pos = cursor + 1
        return node

    def _parse_block_scalar(self, header: str, parent: int, index: int,
                            tag: str | None = None) -> Scalar:
        """解析字面 / 折叠块标量

        :param header: `|` / `>` 及其后的指示符
        :param parent: 头部所在条目的缩进; 内容必须更深
        :param index: 头部所在行的下标 (0 起算)
        :param tag: 可选的标签; 只接受 `!!str`
        :return: 标量节点
        :raises YamlError: 指示符不合法或标签不匹配
        """
        if tag not in (None, "!!str"):
            raise YamlError(f"标签 {tag} 不能用于块标量", index + 1)
        style = header[:1]
        suffix = header[1:].strip()
        chomp = ""
        explicit = 0
        for char in suffix:
            if char in "+-":
                if chomp:
                    raise YamlError("块标量只能有一个截断指示符", index + 1)
                chomp = char
            elif char.isdigit() and char != "0":
                explicit = int(char)
            else:
                raise YamlError(f"块标量指示符 `{suffix}` 不合法", index + 1)
        cursor = index + 1
        collected: list[str] = []
        while cursor < len(self.lines):
            current = self.lines[cursor]
            if _is_blank(current):
                collected.append("")
                cursor += 1
                continue
            column = len(current) - len(current.lstrip(" "))
            if column <= parent:
                break
            collected.append(current)
            cursor += 1
        if chomp != "+":
            trimmed = 0
            while collected and collected[-1] == "":
                collected.pop()
                trimmed += 1
            cursor -= trimmed
        non_blank = [item for item in collected if item.strip()]
        if not non_blank:
            self.pos = index + 1
            return Scalar("")
        content_indent = parent + explicit if explicit else min(
            len(item) - len(item.lstrip(" ")) for item in non_blank
        )
        body = ["" if item == "" else item[content_indent:] for item in collected]
        text = _fold(body) if style == ">" else "\n".join(body)
        self.pos = cursor
        return Scalar(_chomp(text, chomp))


def _flow_balanced(text: str) -> bool:
    """流式集合的括号与引号是否已经配平

    :param text: 拼接后的流式文本
    :return: 括号深度为零且没有未闭合引号时为真
    """
    depth = 0
    quote = ""
    i = 0
    while i < len(text):
        char = text[i]
        if quote == "'":
            if char == "'" and text[i + 1:i + 2] != "'":
                quote = ""
            elif char == "'":
                i += 1
        elif quote == '"':
            if char == "\\":
                i += 1
            elif char == '"':
                quote = ""
        elif char in "'\"":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
            if depth < 0:
                return True
        i += 1
    return depth == 0 and quote == ""


def _fold(lines: list[str]) -> str:
    """把折叠块标量的内容行按 YAML 规则折回文本

    :param lines: 已去掉内容缩进的行
    :return: 折叠后的文本 (未做截断)
    """
    parts: list[str] = []
    previous = ""
    for item in lines:
        if item == "":
            parts.append("\n")
        elif previous == "":
            parts.append(item)
        else:
            parts.append(" " + item)
        previous = item
    return "".join(parts)


def _chomp(text: str, chomp: str) -> str:
    """按截断指示符处理块标量末尾换行

    :param text: 未截断的正文
    :param chomp: 指示符 (`-` / `+` / 空)
    :return: 最终字符串
    """
    body = text.rstrip("\n")
    if chomp == "-":
        return body
    if chomp == "+":
        return text + "\n" if text else ""
    return body + "\n" if body else ""


class _FlowParser:
    """流式集合解析器 —— 内部使用

    只处理 `[...]` / `{...}` 及其中的标量; 跨行的集合由调用方先拼成一行再交给它。
    空白与逗号的处理按 YAML 流式语法: 逗号分隔项, `:` 分隔键值, 允许尾逗号。
    """

    def __init__(self, text: str, line: int, anchors: dict[str, Node]) -> None:
        self.text = text
        self.line = line
        self.pos = 0
        self.anchors = anchors

    def parse(self) -> Node:
        """解析整个流式集合

        :return: 映射或序列节点
        :raises YamlError: 语法错误
        """
        node = self._value()
        return node

    def _skip(self) -> None:
        """跳过空白

        :return: 无
        """
        while self.pos < len(self.text) and self.text[self.pos] in " \t":
            self.pos += 1

    def _read_properties_flow(self) -> tuple[str | None, str | None]:
        """读取流式值前的 `&anchor` / `!tag`

        :return: `(锚点, 标签)`
        :raises YamlError: 锚点/标签为空或重复
        :raises YamlUnsupportedError: 非 core 标签
        """
        anchor: str | None = None
        tag: str | None = None
        self._skip()
        while self.pos < len(self.text) and self.text[self.pos] in "&!":
            if self.text[self.pos] == "&":
                matched = _ANCHOR_RE.match(self.text, self.pos)
                if matched is None:
                    raise YamlError("锚点名不能为空", self.line)
                if anchor is not None:
                    raise YamlError("重复的锚点", self.line)
                anchor = matched.group()[1:]
            else:
                matched = _TAG_RE.match(self.text, self.pos)
                if matched is None:
                    raise YamlError("标签不能为空", self.line)
                if tag is not None:
                    raise YamlError("重复的标签", self.line)
                token = matched.group()
                if token not in _CORE_TAGS:
                    raise YamlUnsupportedError(f"标签 {token} 未实现", self.line)
                tag = token
            self.pos = matched.end()
            self._skip()
        return anchor, tag

    def _finish_flow(self, node: Node, anchor: str | None, tag: str | None) -> Node:
        """校验流式容器标签并登记锚点

        :param node: 容器节点
        :param anchor: 可选的锚点
        :param tag: 可选的标签
        :return: 原节点
        :raises YamlError: 标签与节点形状不符
        """
        if tag is not None:
            if isinstance(node, Mapping) and tag != "!!map":
                raise YamlError(f"标签 {tag} 与节点形状不符", self.line)
            if isinstance(node, Sequence) and tag != "!!seq":
                raise YamlError(f"标签 {tag} 与节点形状不符", self.line)
        if anchor is not None:
            self.anchors[anchor] = node
        return node

    def _value(self, key: bool = False) -> Node:
        """解析一个流式值

        :param key: 为真时按映射键读取 (裸标量在 `:` 处结束)
        :return: 节点
        :raises YamlError: 语法错误
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        self._skip()
        anchor, tag = self._read_properties_flow()
        self._skip()
        if self.pos >= len(self.text):
            raise YamlError("流式集合意外结束", self.line)  # pragma: no cover - 括号配平后不可达
        char = self.text[self.pos]
        if (char in ",]}" or (key and char == ":")) and (anchor is not None or tag is not None):
            node = Scalar(None)
            if anchor is not None:
                self.anchors[anchor] = node
            return node
        if char == "*":
            matched = _ALIAS_RE.match(self.text, self.pos)
            if matched is None:
                raise YamlError("别名之后还有内容", self.line)
            if tag is not None:
                raise YamlError("别名不能带标签", self.line)
            self.pos = matched.end()
            name = matched.group()[1:]
            if name not in self.anchors:
                raise YamlError(f"未知别名: {name}", self.line)
            node = self.anchors[name]
            if anchor is not None:
                self.anchors[anchor] = node
            return node
        if char == "[":
            return self._finish_flow(self._sequence(), anchor, tag)
        if char == "{":
            return self._finish_flow(self._mapping(), anchor, tag)
        if char in "'\"":
            start = self.pos
            self.pos += 1
            while self.pos < len(self.text):  # pragma: no branch - 配平后必然由 break 退出
                current = self.text[self.pos]
                if char == "'" and current == "'":
                    if self.text[self.pos + 1:self.pos + 2] == "'":
                        self.pos += 2
                        continue
                    self.pos += 1
                    break
                if char == '"' and current == "\\":
                    self.pos += 2
                    continue
                if char == '"' and current == '"':
                    self.pos += 1
                    break
                self.pos += 1
            node = _scalar(self.text[start:self.pos], self.line, tag)
            if anchor is not None:
                self.anchors[anchor] = node
            return node
        start = self.pos
        while self.pos < len(self.text):  # pragma: no branch - 配平后必然由 break 退出
            current = self.text[self.pos]
            if current in ",]}" or (key and current == ":"):
                break
            self.pos += 1
        raw = self.text[start:self.pos].strip()
        if raw == "":
            raise YamlError("流式集合里的标量为空", self.line)
        node = _scalar(raw, self.line, tag)
        if anchor is not None:
            self.anchors[anchor] = node
        return node

    def _sequence(self) -> Sequence:
        """解析流式序列

        :return: 序列节点
        :raises YamlError: 语法错误
        """
        self.pos += 1
        sequence = Sequence()
        while True:
            self._skip()
            if self.pos >= len(self.text):
                raise YamlError("流式序列未闭合", self.line)  # pragma: no cover - 括号配平后不可达
            if self.text[self.pos] == "]":
                self.pos += 1
                return sequence
            sequence.items.append(SequenceItem(self._value()))
            self._skip()
            if self.pos < len(self.text) and self.text[self.pos] == ",":
                self.pos += 1
                self._skip()
                if self.pos < len(self.text) and self.text[self.pos] == "]":
                    self.pos += 1
                    return sequence
            elif self.pos < len(self.text) and self.text[self.pos] == "]":
                self.pos += 1
                return sequence
            else:
                raise YamlError("流式序列缺 `,` 或 `]`", self.line)

    def _mapping(self) -> Mapping:
        """解析流式映射

        :return: 映射节点
        :raises YamlError: 语法错误、键重复或合并值不合法
        """
        self.pos += 1
        mapping = Mapping()
        explicit: set[str] = set()
        merged: dict[str, int] = {}
        while True:
            self._skip()
            if self.pos >= len(self.text):
                raise YamlError("流式映射未闭合", self.line)  # pragma: no cover - 括号配平后不可达
            if self.text[self.pos] == "}":
                self.pos += 1
                return mapping
            quoted = self.pos < len(self.text) and self.text[self.pos] in "'\""
            key_node = self._value(key=True)
            if isinstance(key_node, (Mapping, Sequence)):
                raise YamlUnsupportedError("非标量键未实现", self.line)
            key = _key_text(key_node.value)
            if not quoted and _is_explicit_key(key):
                raise YamlUnsupportedError("流式复杂键未实现", self.line)
            self._skip()
            if self.pos >= len(self.text) or self.text[self.pos] != ":":
                raise YamlError("流式映射缺 `:`", self.line)
            self.pos += 1
            value = self._value()
            if key == "<<" and not quoted:
                _merge_into(mapping, _merge_sources(value, self.line), explicit, merged)
            else:
                _place_entry(mapping, MappingEntry(key, value), explicit, merged, self.line)
            self._skip()
            if self.pos < len(self.text) and self.text[self.pos] == ",":
                self.pos += 1
                self._skip()
                if self.pos < len(self.text) and self.text[self.pos] == "}":
                    self.pos += 1
                    return mapping
            elif self.pos < len(self.text) and self.text[self.pos] == "}":
                self.pos += 1
                return mapping
            else:
                raise YamlError("流式映射缺 `,` 或 `}`", self.line)


def _emit_root(root: Node, lines: list[str]) -> None:
    """输出根节点

    :param root: 根节点
    :param lines: 输出行缓冲
    :return: 无
    """
    if isinstance(root, Mapping):
        if not root.entries:
            lines.append("{}" + _trailing(root.trailing))
            return
        _emit_mapping(root, 0, lines, first_trailing=root.trailing)
        return
    if isinstance(root, Sequence):
        if not root.items:
            lines.append("[]" + _trailing(root.trailing))
            return
        _emit_sequence(root, 0, lines, first_trailing=root.trailing)
        return
    if _is_block_scalar(root.value):
        _emit_block_scalar(root.value, "", _trailing(root.trailing), lines, 2)
        return
    lines.append(_inline(root.value) + _trailing(root.trailing))


def _emit_mapping(node: Mapping, indent: int, lines: list[str],
                  first_prefix: str | None = None, head_indent: int | None = None,
                  first_trailing: str | None = None) -> None:
    """输出块映射

    :param node: 映射节点
    :param indent: 键所在列
    :param lines: 输出行缓冲
    :param first_prefix: 首条目使用的行首前缀 (紧凑序列项 `- `)
    :param head_indent: 首条目独立注释的缩进 (缺省与键同列)
    :param first_trailing: 根节点首行的行尾注释 (仅用于首条目)
    :return: 无
    """
    for position, entry in enumerate(node.entries):
        compact = position == 0 and first_prefix is not None
        base = first_prefix if compact else " " * indent
        _emit_comments(entry.head, head_indent if compact and head_indent is not None else indent, lines)
        key = _format_key(entry.key)
        comment = entry.trailing or (first_trailing if position == 0 else None)
        suffix = _trailing(comment)
        if isinstance(entry.value, Scalar) and _is_block_scalar(entry.value.value):
            _emit_block_scalar(entry.value.value, f"{base}{key}: ", suffix, lines, indent + 2)
        elif isinstance(entry.value, Mapping) and entry.value.entries:
            lines.append(f"{base}{key}:{suffix}")
            _emit_mapping(entry.value, indent + 2, lines)
        elif isinstance(entry.value, Sequence) and entry.value.items:
            lines.append(f"{base}{key}:{suffix}")
            _emit_sequence(entry.value, indent + 2, lines)
        else:
            lines.append(f"{base}{key}: {_inline_value(entry.value)}{suffix}")


def _emit_sequence(node: Sequence, indent: int, lines: list[str],
                   first_trailing: str | None = None) -> None:
    """输出块序列

    :param node: 序列节点
    :param indent: `-` 所在列
    :param lines: 输出行缓冲
    :param first_trailing: 根节点首行的行尾注释 (仅用于首项)
    :return: 无
    """
    for position, item in enumerate(node.items):
        _emit_comments(item.head, indent, lines)
        prefix = " " * indent
        value = item.value
        comment = item.trailing or (first_trailing if position == 0 else None)
        suffix = _trailing(comment)
        if isinstance(value, Mapping) and value.entries and comment is None:
            _emit_mapping(value, indent + 2, lines, prefix + "- ", indent)
            continue
        if isinstance(value, Mapping):
            lines.append(prefix + "-" + suffix)
            if value.entries:
                _emit_mapping(value, indent + 2, lines)
            else:
                lines.append(" " * (indent + 2) + "{}")
            continue
        if isinstance(value, Sequence) and value.items:
            lines.append(prefix + "-" + suffix)
            _emit_sequence(value, indent + 2, lines)
            continue
        if isinstance(value, Scalar) and _is_block_scalar(value.value):
            _emit_block_scalar(value.value, prefix + "- ", suffix, lines, indent + 2)
            continue
        lines.append(prefix + "- " + _inline_value(value) + suffix)


def _emit_comments(comments: list[str], indent: int, lines: list[str]) -> None:
    """输出独立注释与空行

    :param comments: 注释文本 (`""` 为空行)
    :param indent: 注释缩进
    :param lines: 输出行缓冲
    :return: 无
    """
    for comment in comments:
        lines.append(" " * indent + comment if comment else "")


def _trailing(comment: str | None) -> str:
    """把行尾注释拼成后缀

    :param comment: 注释 (含 `#`) 或 `None`
    :return: 两个空格加注释; 无注释时为空串
    """
    return f"  {comment}" if comment else ""


def _is_block_scalar(value: Any) -> bool:
    """字符串是否写成字面块标量

    只有以零或一个换行结尾、且含非换行内容的字符串才走块标量; 纯换行或以多个换行结尾的
    字符串写成双引号, 否则末尾空行会被文档收尾规整吃掉, 读回的值就变了。

    :param value: 标量值
    :return: 可安全写成字面块时为真
    """
    if not isinstance(value, str) or "\n" not in value:
        return False
    if value.endswith("\n\n") or value.strip("\n") == "":
        return False
    return all(char == "\n" or char == "\t" or " " <= char for char in value)


def _emit_block_scalar(value: str, prefix: str, suffix: str, lines: list[str],
                       indent: int | None = None) -> None:
    """输出字面块标量

    :param value: 字符串值
    :param prefix: 头行前缀 (`- ` 或空)
    :param suffix: 头行尾注释后缀
    :param lines: 输出行缓冲
    :param indent: 内容缩进; 缺省取前缀长度 + 2
    :return: 无
    """
    content_indent = len(prefix) + 2 if indent is None else indent
    body = value.rstrip("\n")
    trailing_breaks = len(value) - len(body)
    indicator = "|" if trailing_breaks == 1 else "|-"
    lines.append(f"{prefix}{indicator}{suffix}")
    for text in body.split("\n"):
        lines.append(" " * content_indent + text if text else "")


def _inline_value(node: Node) -> str:
    """输出一个行内值

    :param node: 标量或空映射 / 空序列
    :return: 行内文本
    :raises YamlError: 节点需要另起一块 (调用方判断有误)
    """
    if isinstance(node, Mapping):
        return "{}"
    if isinstance(node, Sequence):
        return "[]"
    return _inline(node.value)


def _inline(value: Any) -> str:
    """输出一个标量

    :param value: `None` / `bool` / `int` / `float` / `str`
    :return: 行内文本
    :raises YamlError: 字符串含换行 (应走块标量)
    """
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return ".nan"
        if math.isinf(value):
            return "-.inf" if value < 0 else ".inf"
        return repr(value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, str):
        return _format_string(value)
    raise TypeError(f"无法写出的类型: {type(value).__name__}")


def _format_key(key: str) -> str:
    """输出映射键

    :param key: 键
    :return: 可解析的键文本
    """
    return _format_string(key, key=True)


def _format_string(text: str, key: bool = False) -> str:
    """输出字符串: 能裸写就裸写, 否则加双引号并转义

    :param text: 字符串
    :param key: 是否作为映射键
    :return: 可解析的标量文本
    """
    if _plain_safe(text, key):
        return text
    markers = {"\0": "\\0", "\a": "\\a", "\b": "\\b", "\t": "\\t", "\n": "\\n",
               "\v": "\\v", "\f": "\\f", "\r": "\\r", "\x1b": "\\e"}
    out: list[str] = []
    for char in text:
        if char == "\\":
            out.append("\\\\")
        elif char == '"':
            out.append('\\"')
        elif char in markers:
            out.append(markers[char])
        elif ord(char) < 0x20:
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def _plain_safe(text: str, key: bool = False) -> bool:
    """判断字符串能否不加引号写出

    :param text: 字符串
    :param key: 是否作为映射键
    :return: 可裸写为真
    """
    if text == "" or text != text.strip():
        return False
    if any(ord(char) < 0x20 or ord(char) == 0x7f for char in text):
        return False
    try:
        if type(_resolve_plain(text)) is not str:
            return False
    except YamlError:
        return False
    if text[0] in _INLINE_START:
        return False
    if text[-1] in ":,[]{}#&*!|>'\"%@`":
        return False
    if ": " in text or " #" in text:
        return False
    if key and ":" in text:
        return False
    return True
