# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""jsonc —— JSONC (带注释的 JSON) 读取: 分层源可以照写注释.

VS Code 的 settings.json / tasks.json / launch.json 按 **JSONC** 读取: 允许 ``//``
行注释、``/* */`` 块注释与尾逗号。标准库 :mod:`json` 只认严格 JSON, 分层源里一旦
写了注释就 ``JSONDecodeError`` —— 本模块把注释与尾逗号**替换为等量空白**后再交回
``json.loads``, 空白等长保留了换行与列位, 故报错的行列号仍指向分层源原文。

行为契约 (口径取自 VS Code 的 JSONC, 而非更宽松的 JSON5):

- 只处理**字符串字面量之外**的注释: ``"http://x"`` 这类 URL 不受影响, 转义引号
  ``\\"`` 内的 ``//`` 同样不动;
- 尾逗号一律容忍: ``[1, 2,]`` / ``{"a": 1,}``;
- 块注释未闭合抛 ``ValueError``（由 :func:`panshi.tool.vscode_sync.layers.sync`
  转成 ``[FAIL]`` 并带上分层源路径）;
- **不放宽到 JSON5**: 裸键 ``{a: 1}``、单引号 ``'x'``、``NaN`` / ``Infinity`` 等
  VS Code 同样不认的写法仍然报错 —— 校验口径与编辑器一致, 不放过"工具通过、
  VS Code 报错"的配置。

依赖边界 (为什么不引第三方 json5): json5 是 JSONC 的**超集**, 会放过上面这批
VS Code 不认的写法, 把错误从同步阶段推到编辑器里; 且本工具刻意保持零第三方依赖
(见 README「依赖边界」), 引入它要连带 pyproject 声明与 license_audit 归档。真正
需要的只是"去注释 + 容忍尾逗号", 标准库足够。

用法::

    from panshi.tool.vscode_sync import jsonc

    document = jsonc.loads(text)      # 注释 / 尾逗号均已处理
"""

from __future__ import annotations

import json
from typing import Any, List


def _copy_string(text: str, index: int, out: List[str]) -> int:
    """把字符串字面量 (含引号与转义) 原样拷入 ``out``, 返回其后一位的下标.

    字面量内部不识别任何注释起始符: ``"http://x"`` 与 ``"say \\"hi\\" // x"`` 里的
    ``//`` 都不是注释。

    :param text: 全文
    :param index: 开引号所在下标
    :param out: 输出片段列表, 本函数向其追加
    :return: 闭引号之后一位的下标
    """
    size = len(text)
    out.append(text[index])  # 开引号
    index += 1
    while index < size:
        char = text[index]
        out.append(char)
        index += 1
        if char == "\\":  # 转义: 连同被转义字符一并拷走, 免得把 \" 当成闭引号
            if index < size:
                out.append(text[index])
                index += 1
            continue
        if char == '"':
            break
    return index


def strip_comments(text: str) -> str:
    """把 JSONC 文本里的注释替换为等量空白 (换行保留, 行列号不变).

    :param text: 分层源原文
    :return: 注释已空白化的文本; 未闭合的块注释抛 ``ValueError``
    """
    chars: List[str] = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char == '"':
            index = _copy_string(text, index, chars)
            continue
        if char == "/" and index + 1 < size:
            following = text[index + 1]
            if following == "/":  # 行注释: 空到行尾, 换行留给下面的主循环照常输出
                while index < size and text[index] != "\n":
                    chars.append(" ")
                    index += 1
                continue
            if following == "*":  # 块注释: 整段抹平, 其中的换行按换行保留
                end = text.find("*/", index + 2)
                if end < 0:
                    raise ValueError("块注释未闭合 (缺少 */)")
                end += 2
                while index < end:
                    chars.append("\n" if text[index] == "\n" else " ")
                    index += 1
                continue
        chars.append(char)
        index += 1
    return "".join(chars)


def strip_trailing_commas(text: str) -> str:
    """把数组 / 对象末尾的尾逗号替换为空格 (字符串字面量内不受影响).

    :param text: 已去注释的文本
    :return: 尾逗号已空白化的文本
    """
    chars = list(text)
    pending: int | None = None  # 最近一个「字面量之外」的逗号位置
    index = 0
    size = len(chars)
    while index < size:
        char = chars[index]
        if char == '"':
            # 字面量整体跳过: 其中的逗号不是分隔符
            index += 1
            while index < size:
                if chars[index] == "\\":
                    index += 2
                    continue
                if chars[index] == '"':
                    index += 1
                    break
                index += 1
            pending = None
            continue
        if char.isspace():
            index += 1
            continue
        if char == ",":
            pending = index
        elif char in "}]":
            if pending is not None:
                chars[pending] = " "  # 等长替换, 列号不变
            pending = None
        else:
            pending = None
        index += 1
    return "".join(chars)


def _reject_constant(name: str) -> Any:
    """拒收 ``NaN`` / ``Infinity``: 标准库 ``json`` 默认接受, JSON 与 VS Code 都不认.

    :param name: 被拒的字面量原文
    :raises ValueError: 恒抛出
    """
    raise ValueError(f"非法字面量 {name}: JSON 与 VS Code 都不接受, 请改用字符串或 null")


def loads(text: str) -> Any:
    """按 JSONC 解析文本: 去注释 + 容忍尾逗号后交回 :func:`json.loads`.

    :param text: 分层源原文 (可为严格 JSON, 亦可带注释与尾逗号)
    :return: 与 :func:`json.loads` 一致的对象
    :raises ValueError: 语法错误 (含未闭合的块注释与 ``NaN`` / ``Infinity``),
        行列号指向原文
    """
    stripped = strip_trailing_commas(strip_comments(text))
    return json.loads(stripped, parse_constant=_reject_constant)
