# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""由命令定义生成 bash / zsh / fish 的补全脚本。

候选词只看「已敲定的子命令链」: 选项名、子命令名、位置参数的 `choices`;
不区分「正在写取值」的语境, 也不补文件路径。
"""

from collections.abc import Iterator

from .parser import Parser

SHELLS = ("bash", "zsh", "fish")


def complete(parser: Parser, shell: str, prog: str | None = None) -> str:
    """生成 `shell` 的补全脚本; `prog` 缺省取 `parser.prog`。"""
    if shell not in SHELLS:
        raise ValueError(f"不支持的 shell: {shell!r}")
    name = prog or parser.prog
    nodes = list(_walk(parser))
    if shell == "bash":
        return _bash(name, nodes)
    if shell == "zsh":
        return _zsh(name, nodes)
    return _fish(name, nodes)


def _walk(parser: Parser, chain: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Parser]]:
    """按前序给出 (子命令链, 命令); 链为空的是顶层命令。"""
    yield chain, parser
    subs = parser.subparsers
    if subs is None:
        return
    for command, _, child in subs.commands():
        yield from _walk(child, (*chain, command))


def _words(parser: Parser) -> list[str]:
    """一个命令的候选词: 选项名、子命令名、位置参数的 `choices`, 按登记顺序去重。"""
    collected: list[str] = []
    for argument in (*parser.arguments, *parser.global_arguments()):
        if not argument.hide:
            collected.extend(argument.names)
    subs = parser.subparsers
    if subs is not None:
        collected.extend(command for command, _, _ in subs.commands())
    for positional in parser.positionals:
        values = positional.choice_values()
        if values:
            collected.extend(str(value) for value in values)
    words = [word for word in collected if word and not any(char.isspace() for char in word)]
    return list(dict.fromkeys(words))


def _function(name: str) -> str:
    """脚本里的函数名: 非标识符字符一律换成下划线。"""
    return f"_argparser_{''.join(char if char.isalnum() or char == '_' else '_' for char in name)}"


def _transitions(nodes: list[tuple[tuple[str, ...], Parser]]) -> list[tuple[str, str]]:
    """状态机里每条边: (键, 命中后的命令链文本)。键形如 `|alpha`、`alpha|beta`。"""
    return [
        (f"{' '.join(chain[:-1])}|{chain[-1]}", " ".join(chain)) for chain, _ in nodes if chain
    ]


def _bash(name: str, nodes: list[tuple[tuple[str, ...], Parser]]) -> str:
    function = _function(name)
    lines = [f"{function}() {{", "    local cur cmd word", '    cur="${COMP_WORDS[COMP_CWORD]}"', '    cmd=""']
    edges = _transitions(nodes)
    if edges:
        lines.append('    for word in "${COMP_WORDS[@]:1:COMP_CWORD-1}"; do')
        lines.append('        case "$cmd|$word" in')
        lines.extend(f'            "{key}") cmd="{chain}" ;;' for key, chain in edges)
        lines.append("        esac")
        lines.append("    done")
    lines.append('    case "$cmd" in')
    for chain, parser in nodes:
        words = " ".join(_words(parser))
        lines.append(f'        "{" ".join(chain)}") COMPREPLY=( $(compgen -W "{words}" -- "$cur") ) ;;')
    lines.append("    esac")
    lines.append("}")
    lines.append(f"complete -F {function} {name}")
    return "\n".join(lines) + "\n"


def _zsh(name: str, nodes: list[tuple[tuple[str, ...], Parser]]) -> str:
    function = _function(name)
    lines = [f"#compdef {name}", "", f"{function}() {{", "    local -a candidates", '    local cmd="" word']
    edges = _transitions(nodes)
    if edges:
        lines.append("    for word in ${words[2,CURRENT-1]}; do")
        lines.append('        case "$cmd|$word" in')
        lines.extend(f'            "{key}") cmd="{chain}" ;;' for key, chain in edges)
        lines.append("        esac")
        lines.append("    done")
    lines.append('    case "$cmd" in')
    for chain, parser in nodes:
        words = " ".join(_words(parser))
        lines.append(f'        "{" ".join(chain)}") candidates=({words}) ;;')
    lines.append("    esac")
    lines.append('    compadd -- "${candidates[@]}"')
    lines.append("}")
    lines.append("")
    lines.append(f'{function} "$@"')
    return "\n".join(lines) + "\n"


def _fish(name: str, nodes: list[tuple[tuple[str, ...], Parser]]) -> str:
    lines: list[str] = []
    for chain, parser in nodes:
        condition = f" -n '__fish_seen_subcommand_from {chain[-1]}'" if chain else ""
        for argument in parser.arguments:
            if argument.hide or argument.is_positional():
                continue
            spelled = [word for flag in argument.names if (word := _fish_flag(flag)) is not None]
            if not spelled:
                continue
            detail = f" -d '{_quote(argument.help)}'" if argument.help else ""
            lines.append(f"complete -c {name}{condition} {' '.join(spelled)}{detail}")
        subs = parser.subparsers
        if subs is not None:
            for command, _, child in subs.commands():
                detail = f" -d '{_quote(child.about)}'" if child.about else ""
                lines.append(f"complete -c {name}{condition} -f -a {command}{detail}")
        for positional in parser.positionals:
            values = positional.choice_values()
            if values:
                spelled = " ".join(str(value) for value in values if not any(c.isspace() for c in str(value)))
                if spelled:
                    lines.append(f"complete -c {name}{condition} -f -a '{spelled}'")
    return "\n".join(lines) + "\n"


def _fish_flag(flag: str) -> str | None:
    """fish 的单选项拼法: `-h` → `-s h`, `--help` → `-l help`; 其余形态不补。"""
    if flag.startswith("--") and len(flag) > 2:
        return f"-l {flag[2:]}"
    if len(flag) == 2 and flag.startswith("-"):
        return f"-s {flag[1]}"
    return None


def _quote(text: str) -> str:
    """把说明文字放进单引号: 反斜杠与单引号各转义一层。"""
    return text.replace("\\", "\\\\").replace("'", "\\'")
