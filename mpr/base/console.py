# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""标准流 (console) 工具模块.

职责范围: 把当前进程的标准输入、标准输出与标准错误固定为 UTF-8, 让输出与运行环境的
代码页解耦. CLI 入口在 `main()` 起始处调用一次 `utf8_stdio()`.

边界约定:
- 只管本进程的三条标准流: 不改控制台代码页 (`SetConsoleOutputCP` 会改到与父进程共享的
  控制台状态), 也不改子进程编码 —— 需要时由调用方在 `subprocess` 的 `env` 里显式给
  `PYTHONIOENCODING`;
- 不做输出格式与分级, 那是 `logger` 与各工具自己的事.
"""

import sys
from typing import Any

# 目标编码: 各平台的流可能报 `utf-8` / `utf8` / `UTF-8`, 比较前先归一
_TARGET_ENCODING = "utf-8"


def _normalized(encoding: str) -> str:
    """归一编码名: 去掉分隔符并转小写, 便于比较 `utf-8` / `utf8` / `UTF-8`

    :param encoding: 流上报告的编码名
    :return: 归一后的编码名; 入参为空串时同样返回空串
    """
    return encoding.replace("-", "").replace("_", "").lower()


def _switch(stream: Any) -> None:
    """把单条文本流切到 UTF-8; 已达标或不支持切换时原样保留

    :param stream: 文本流; `None` (pythonw 下没有标准流) 与非文本流一律跳过
    """
    if stream is None:
        return
    if _normalized(getattr(stream, "encoding", "") or "") == _normalized(_TARGET_ENCODING):
        return
    reconfigure = getattr(stream, "reconfigure", None)
    if not callable(reconfigure):
        return
    try:
        reconfigure(encoding=_TARGET_ENCODING)
    except (ValueError, OSError):
        # 流已读过或有未落盘的缓冲时不允许改编码: 保留原状, 不因切编码打断业务
        pass


def utf8_stdio() -> None:
    """把标准输入 / 标准输出 / 标准错误固定为 UTF-8

    Windows 下标准流默认跟随 ANSI 代码页 (简体中文为 cp936, 中欧为 cp1250): 输出被管道
    或文件重定向时按该代码页编码, 中文于是变成上游按 UTF-8 解不开的字节; 代码页又随
    `chcp` 与终端变化, 同一条命令在不同环境下产物不一致.

    幂等: 已是 UTF-8 的流不再切换, 重复调用无副作用; 切不动的流保持原编码.
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        _switch(stream)
