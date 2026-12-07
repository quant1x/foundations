# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""YAML 读取与保注释格式化 —— 只依赖标准库的 **注释感知** 子集实现

读入 YAML 文本得到 :class:`Document`: 数据是普通 Python 值 (映射 / 序列 / 标量), 注释与空行
按「文件首、条目之间、条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回
原来的条目, 因此「读 → 写 → 再读」数据不变、重复格式化逐字节一致。

只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
字面与折叠块标量, 以及 `null` / 布尔 / 整数 / 浮点数。**不**实现锚点与别名、标签、多文档、
复杂键 —— 命中这些写法抛 :class:`YamlUnsupportedError` (它同时是 :class:`NotImplementedError`),
不用空值或截断糊过去; 多行引号标量按语法错误拒绝。规则口径 (类型解析表、版式、失败约定) 见
同目录 `yaml.md`; 本模块只解析数据, 不校验业务字段。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "Document", "Mapping", "MappingEntry", "Scalar", "Sequence", "SequenceItem",
    "YamlError", "YamlUnsupportedError", "dump", "dumps", "load", "loads",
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
    """写法合法但本轮 **未实现** —— 锚点 / 别名、标签、多文档、复杂键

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


def loads(text: str) -> Document:
    """**解析 YAML 文本**: 保留注释与空行位置

    :param text: YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
    :return: 文档对象, 数据见 :attr:`Document.value`, 版式见 :func:`dumps`
    :raises YamlError: 语法错误
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    return _Parser(text).parse()


def load(path: str | Path) -> Document:
    """**读取 YAML 文件**: 按 UTF-8 解码后解析

    :param path: 文件路径
    :return: 文档对象
    :raises OSError: 文件不存在或不可读
    :raises YamlError: 语法错误
    :raises YamlUnsupportedError: 命中未实现的写法
    """
    target = Path(path)
    try:
        return loads(target.read_text(encoding="utf-8"))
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
    if value is None or isinstance(value, (bool, int, float, str)):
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


def _resolve_plain(text: str) -> Any:
    """按类型表解析裸标量

    :param text: 去空白后的裸标量文本
    :return: `None` / `bool` / `int` / `float` / `str`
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


def _scalar(text: str, line: int) -> Scalar:
    """解析一个已经独立的标量文本

    :param text: 裸标量或带引号的标量
    :param line: 行号, 用于报错
    :return: 标量节点
    :raises YamlError: 引号未闭合、转义不认识
    :raises YamlUnsupportedError: 值以锚点 / 别名 / 标签开头
    """
    text = text.strip()
    if text[:1] in ("&", "*", "!"):
        raise YamlUnsupportedError(f"{text[:1]} 开头的锚点 / 别名 / 标签未实现", line)
    if text[:1] == "'":
        return Scalar(_unquote_single(text, line))
    if text[:1] == '"':
        return Scalar(_unquote_double(text, line))
    return Scalar(_resolve_plain(text))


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
        if text.startswith("\ufeff"):
            text = text[1:]
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        self.lines: list[str] = text.split("\n") if text else []
        if self.lines and self.lines[-1] == "":
            self.lines.pop()
        self.pos = 0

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
        if content in ("---", "...") or content.startswith("--- "):
            raise YamlUnsupportedError("多文档未实现", index + 1)
        if content.startswith("%"):
            raise YamlUnsupportedError("指令未实现", index + 1)
        if content.startswith("? "):
            raise YamlUnsupportedError("复杂键未实现", index + 1)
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
        node = self._parse_plain(content, indent, index)
        node.trailing = trailing
        return node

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
        :raises YamlError: 键重复、缩进不一致
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        mapping = Mapping()
        seen: set[str] = set()
        if first is not None:
            raw_key, rest, first_index, first_trailing = first
            entry = self._parse_entry(raw_key, rest, indent, first_index, first_trailing)
            mapping.entries.append(entry)
            seen.add(entry.key)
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
            parts = _split_key(content)
            if parts is None:
                raise YamlError("此处应为映射键", index + 1)
            head = self._take_pending(index)
            entry = self._parse_entry(parts[0], parts[1], indent, index, inline_comment)
            if entry.key in seen:
                raise YamlError(f"键重复: {entry.key}", index + 1)
            seen.add(entry.key)
            entry.head = head
            mapping.entries.append(entry)
        return mapping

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
        if key == "<<":
            raise YamlUnsupportedError("合并键 `<<` 未实现", index + 1)
        self.pos = index + 1
        value = self._parse_value(rest, indent, index)
        return MappingEntry(key, value, [], trailing)

    def _parse_key(self, text: str, line: int) -> str:
        """解析映射键, 只接受标量

        :param text: 键文本 (裸键或带引号)
        :param line: 行号
        :return: 字符串键
        :raises YamlError: 键为空或带引号不合法
        """
        if text == "":
            raise YamlError("键不能为空", line)
        if text[:1] in ("'", '"'):
            return str(_scalar(text, line).value)
        if text[:1] in "&*![{":
            raise YamlUnsupportedError("非标量键未实现", line)
        return text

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
        if rest == "":
            following = self._peek()
            if following is not None:
                column = _leading_spaces(following[1], following[0] + 1)
                if column > indent:
                    return self._parse_node(column, following[0])
                if column == indent and _is_sequence_line(following[1].strip()):
                    return self._parse_sequence(indent)
            return Scalar(None)
        if rest[:1] in "|>":
            return self._parse_block_scalar(rest, indent, index)
        if rest[:1] in "[{":
            node = self._parse_flow_at(rest, index)
            self._reject_continuation(indent, line)
            return node
        node = self._parse_plain(rest, indent, index)
        return node

    def _parse_plain(self, text: str, parent: int, index: int) -> Scalar:
        """解析裸标量, 并折叠更深缩进的后续行

        YAML 的裸标量可以跨行: 单行换行折成空格, 空行折成换行, 末尾空行不属于标量。
        带引号的标量不跨行, 引号未闭合由 :func:`_scalar` 报错。

        :param text: 首行标量文本 (已去注释)
        :param parent: 标量所在条目的缩进; 只有更深的行才是续行
        :param index: 首行下标 (0 起算)
        :return: 标量节点
        :raises YamlError: 引号未闭合等语法错误
        :raises YamlUnsupportedError: 值以锚点 / 别名 / 标签开头
        """
        if text[:1] in "'\"":
            self.pos = index + 1
            return _scalar(text, index + 1)
        if text[:1] in "&*!":
            raise YamlUnsupportedError(f"{text[:1]} 开头的锚点 / 别名 / 标签未实现", index + 1)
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
            return _scalar(text, index + 1)
        self.pos = cursor
        return Scalar(_fold(pieces).strip("\n"))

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
        if content == "":
            self.pos = index + 1
            following = self._peek()
            if following is not None and _leading_spaces(following[1], following[0] + 1) > indent:
                column = _leading_spaces(following[1], following[0] + 1)
                node = self._parse_node(column, following[0])
                return SequenceItem(node, [], comment)
            return SequenceItem(Scalar(None), [], comment)
        if _is_sequence_line(content):
            self.pos = index
            nested = self._parse_sequence(child, (content[1:].lstrip(), index, comment))
            return SequenceItem(nested)
        parts = _split_key(content)
        if parts is not None:
            self.pos = index
            compact = self._parse_mapping(child, (parts[0], parts[1], index, comment))
            return SequenceItem(compact)
        if content[:1] in "|>":
            return SequenceItem(self._parse_block_scalar(content, indent, index), [], comment)
        if content[:1] in "[{":
            node = self._parse_flow_at(content, index)
            self._reject_continuation(indent, index + 1)
            return SequenceItem(node, [], comment)
        node = self._parse_plain(content, indent, index)
        return SequenceItem(node, [], comment)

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
        parser = _FlowParser(chunk, index + 1)
        node = parser.parse()
        if parser.pos != len(chunk):
            raise YamlError("流式集合之后还有多余内容", index + 1)
        self.pos = cursor + 1
        return node

    def _parse_block_scalar(self, header: str, parent: int, index: int) -> Scalar:
        """解析字面 / 折叠块标量

        :param header: `|` / `>` 及其后的指示符
        :param parent: 头部所在条目的缩进; 内容必须更深
        :param index: 头部所在行的下标 (0 起算)
        :return: 标量节点
        :raises YamlError: 指示符不合法
        """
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

    def __init__(self, text: str, line: int) -> None:
        self.text = text
        self.line = line
        self.pos = 0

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

    def _value(self, key: bool = False) -> Node:
        """解析一个流式值

        :param key: 为真时按映射键读取 (裸标量在 `:` 处结束)
        :return: 节点
        :raises YamlError: 语法错误
        :raises YamlUnsupportedError: 命中未实现的写法
        """
        self._skip()
        if self.pos >= len(self.text):
            raise YamlError("流式集合意外结束", self.line)  # pragma: no cover - 括号配平后不可达
        char = self.text[self.pos]
        if char == "[":
            return self._sequence()
        if char == "{":
            return self._mapping()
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
            return Scalar(_scalar(self.text[start:self.pos], self.line).value)
        start = self.pos
        while self.pos < len(self.text):  # pragma: no branch - 配平后必然由 break 退出
            current = self.text[self.pos]
            if current in ",]}" or (key and current == ":"):
                break
            self.pos += 1
        raw = self.text[start:self.pos].strip()
        if raw == "":
            raise YamlError("流式集合里的标量为空", self.line)
        return _scalar(raw, self.line)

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
        :raises YamlError: 语法错误或键重复
        """
        self.pos += 1
        mapping = Mapping()
        seen: set[str] = set()
        while True:
            self._skip()
            if self.pos >= len(self.text):
                raise YamlError("流式映射未闭合", self.line)  # pragma: no cover - 括号配平后不可达
            if self.text[self.pos] == "}":
                self.pos += 1
                return mapping
            key_node = self._value(key=True)
            if isinstance(key_node, (Mapping, Sequence)):
                raise YamlUnsupportedError("非标量键未实现", self.line)
            key = str(key_node.value).lower() if isinstance(key_node.value, bool) else str(key_node.value)
            if key_node.value is None:
                key = "null"
            if key in seen:
                raise YamlError(f"键重复: {key}", self.line)
            seen.add(key)
            self._skip()
            if self.pos >= len(self.text) or self.text[self.pos] != ":":
                raise YamlError("流式映射缺 `:`", self.line)
            self.pos += 1
            mapping.entries.append(MappingEntry(key, self._value()))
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
    if type(_resolve_plain(text)) is not str:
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
