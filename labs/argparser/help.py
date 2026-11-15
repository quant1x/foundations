# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""帮助与错误的版式: usage 行、分节帮助、错误块与 ANSI 着色。

版式固定, 不随内容猜测: 章节顺序是 `Usage` → `Commands` → `Arguments` → `Options` → 自定义分组
→ `epilog`; 左列超过半幅时说明文字换到下一行并对齐缩进。颜色只加在标题与选项字面量上,
`[default: ...]` / `[env: ...]` / `[possible values: ...]` 一律保留原样, 便于用例按文本断言。
"""

from __future__ import annotations

import os
import sys
import textwrap
from typing import TYPE_CHECKING, Any, Sequence

from .error import format_items
from .spec import MISSING, Action, Argument

if TYPE_CHECKING:
    from .error import UsageError
    from .parser import Parser

__all__ = ["Style", "render_error", "render_help", "render_usage"]

_RESET = "\x1b[0m"
_BOLD = "\x1b[1m"
_ITALIC_UNDERLINE = "\x1b[1m\x1b[4m"
_GREEN = "\x1b[32m"
_YELLOW = "\x1b[33m"
_RED = "\x1b[31m"


class Style:
    """ANSI 着色开关; 关闭时所有方法原样返回文本, 因此版式与宽度计算只看可见字符。"""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"{code}{text}{_RESET}" if self.enabled and text else text

    def heading(self, text: str) -> str:
        """章节标题与 `Usage:` / `error:` 前缀。"""
        return self._wrap(_ITALIC_UNDERLINE, text)

    def bold(self, text: str) -> str:
        return self._wrap(_BOLD, text)

    def literal(self, text: str) -> str:
        """选项与命令字面量。"""
        return self._wrap(_GREEN, text)

    def error(self, text: str) -> str:
        return self._wrap(_RED, text)

    def warning(self, text: str) -> str:
        """`tip:` 前缀。"""
        return self._wrap(_YELLOW, text)


def _auto_color(stream: Any) -> bool:
    """按目标流是否为终端决定着色; `NO_COLOR` 一律关闭。"""
    if os.environ.get("NO_COLOR"):
        return False
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def _wrap_paragraphs(text: str, width: int, indent: str = "", first_indent: str | None = None) -> list[str]:
    """按段落换行; `width` 是**含缩进在内**的整行宽度, 段间保留一个空行位。"""
    head = indent if first_indent is None else first_indent
    lines: list[str] = []
    for index, paragraph in enumerate(text.split("\n")):
        wrapper = textwrap.TextWrapper(
            width=max(width, 20),
            initial_indent=head if index == 0 else indent,
            subsequent_indent=indent,
            break_long_words=False,
            break_on_hyphens=False,
        )
        wrapped = wrapper.wrap(paragraph)
        lines.extend(wrapped if wrapped else [""])
    return lines


def _format_value(value: Any) -> str:
    """默认值在帮助里的写法: 布尔用 `true` / `false`, 其余 `str`。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ", ".join(_format_value(item) for item in value)
    return str(value)


def _argument_text(arg: Argument, long: bool) -> str:
    """一行说明文字: 帮助正文 + 默认值 / 环境变量 / 可选值。"""
    text = (arg.long_help if long and arg.long_help else arg.help) or ""
    extras: list[str] = []
    shows_default = arg.action in (Action.STORE, Action.APPEND, Action.EXTEND)
    if shows_default and arg.default is not MISSING and arg.default is not None and not arg.hide_default:
        extras.append(f"[default: {_format_value(arg.default)}]")
    if arg.env:
        extras.append(f"[env: {arg.env}]")
    choices = arg.choice_values()
    if choices is not None:
        extras.append(f"[possible values: {format_items(choices)}]")
    if extras:
        text = f"{text} {' '.join(extras)}".strip()
    described = [(value, arg.choice_help(value)) for value in choices or [] if arg.choice_help(value)]
    if long and described:
        notes = "\n".join(f"- {value}: {note}" for value, note in described)
        text = f"{text}\n{notes}" if text else notes
    return text


def _visible_options(parser: Parser) -> list[Argument]:
    """本命令的选项 + 祖先命令下沉的 `global_` 参数; 帮助 / 版本排最后 (与 clap 一致)。"""
    options = [arg for arg in parser.arguments if not arg.is_positional() and not arg.hide]
    options.extend(arg for arg in parser.global_arguments() if not arg.hide)
    tail = [arg for arg in options if arg.action in (Action.HELP, Action.VERSION)]
    return [arg for arg in options if arg.action not in (Action.HELP, Action.VERSION)] + tail


def _table(
    title: str,
    rows: Sequence[tuple[str, str]],
    width: int,
    style: Style,
    description: str | None = None,
) -> str:
    """`标题 + 两列表格`: 左列对齐, 右列折行并与右列首字符对齐。"""
    if not rows:
        return ""
    left_width = min(max(len(left) for left, _ in rows), max(16, width // 3))
    gutter = 2
    base = 2 + left_width + gutter
    lines = [title]
    if description:
        lines.extend(_wrap_paragraphs(description, width, "  ", "  "))
        lines.append("")
    for left, text in rows:
        head = style.literal("  " + left)
        if not text:
            lines.append(head)
            continue
        if len(left) > left_width:
            lines.append(head)
            lines.extend(_wrap_paragraphs(text, width, " " * 4))
            continue
        indent = " " * base
        chunks = _wrap_paragraphs(text, width, indent, indent)
        lines.append(head + " " * (base - 2 - len(left)) + chunks[0].lstrip())
        lines.extend(chunks[1:])
    return "\n".join(lines)


def _command_rows(parser: Parser) -> list[tuple[str, str]]:
    """子命令章节的行: 名字 + 展示别名; 自动生成的 `help` 排在最后。"""
    subparsers = parser.subparsers
    if subparsers is None:
        return []
    rows: list[tuple[str, str]] = []
    for name, aliases, command in subparsers.commands():
        head = f"{name}, {', '.join(aliases)}" if aliases else name
        rows.append((head, command.about or ""))
    if not subparsers.has_command("help"):
        rows.append(("help", "Print this message or the help of the given subcommand(s)"))
    return rows


def render_usage(parser: Parser) -> str:
    """单行用法文本。"""
    style = Style(parser._color_enabled())
    return f"{style.heading('Usage:')} {parser.usage_spec()}"


def render_help(parser: Parser, long: bool = False) -> str:
    """整段帮助文本, 段间空一行。"""
    style = Style(parser._color_enabled())
    width = parser.max_width
    blocks: list[str] = []
    about = (parser.long_about if long else None) or parser.about
    if about:
        blocks.append("\n".join(_wrap_paragraphs(about, width)))
    blocks.append(render_usage(parser))
    if parser.subparsers is not None:
        commands = _table(style.heading(f"{parser.subparsers.title}:"), _command_rows(parser), width, style)
        if commands:
            blocks.append(commands)
    positionals = [arg for arg in parser.positionals if not arg.hide]
    if positionals:
        rows = [(arg.help_names(), _argument_text(arg, long)) for arg in positionals]
        blocks.append(_table(style.heading("Arguments:"), rows, width, style))
    options = _visible_options(parser)
    # 祖先命令下沉的全局参数带着父命令的分组标题, 本层没有该分组时退回默认的 Options 节
    default_options = [arg for arg in options if arg.group is None or arg.group not in parser.groups]
    if default_options:
        rows = [(arg.help_names(), _argument_text(arg, long)) for arg in default_options]
        blocks.append(_table(style.heading("Options:"), rows, width, style))
    for title, description in parser.groups.items():
        grouped = [arg for arg in options if arg.group == title]
        if not grouped:
            continue
        rows = [(arg.help_names(), _argument_text(arg, long)) for arg in grouped]
        blocks.append(_table(style.heading(f"{title}:"), rows, width, style, description))
    if parser.epilog:
        blocks.append("\n".join(_wrap_paragraphs(parser.epilog, width)))
    return "\n\n".join(blocks)


def render_error(error: UsageError, color: bool | None = None) -> str:
    """错误块: 首行 `error:` + 缩进的细节 / 建议 + usage + 帮助提示。"""
    enabled = _auto_color(sys.stderr) if color is None else color
    style = Style(enabled)
    head = f"{style.error('error:')} {error.message}"
    if error.reason:
        head = f"{head}: {error.reason}"
    lines = [head]
    lines.extend(f"  {line}" for line in error.lines)
    if error.tips:
        lines.append("")
        lines.extend(f"  {style.warning('tip:')} {tip}" for tip in error.tips)
    if error.usage:
        lines.append("")
        lines.append(f"{style.heading('Usage:')} {error.usage}")
    if error.hint:
        lines.append("")
        lines.append(error.hint)
    return "\n".join(lines)
