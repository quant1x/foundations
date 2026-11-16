# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`.env` 与系统环境变量的**唯一读取口**（`env` / `read_dotenv`）。

**为什么单独成模块**: `base/filesystem.homedir()` 也要认 `.env`（数据根目录由它推出来），
而 `environment` 本来就依赖 `filesystem` —— 两边都往 `environment` 里塞会成环。这里只依赖
标准库，谁都能安全引用；`environment` 再把它们重新导出，既有调用方不必改。

**优先级**（与 spec 一致，别在别处另起一套）：

1. `.env` 文件；
2. 系统环境变量；
3. 调用方给的默认值。

`.env` 按**路径最短优先**查找: 当前工作目录向上逐级找，其次入口脚本所在目录、本模块所在目录
各向上找一次，都没有再退到用户主目录的 `~/.env`。找到的那份即最终依据，里面没有该键就交给
系统环境变量，不再往更远处找。值按字面量取，`${NAME}` / `$NAME` 不展开。只读，不写
`os.environ`，也不缓存 —— 长驻进程改了 `.env` 下一次调用即生效。
"""

import os
import sys
from pathlib import Path


def get_os_env(key: str) -> str:
    """取系统变量: 读系统环境变量并去首尾空白

    :param key: 变量名
    :return: 变量值; 未设置时为空串
    """
    return os.getenv(key, '').strip()


def _value(raw: str) -> str:
    """洗值: 取 `KEY=` 右边的内容

    先剥成对引号再 trim; 未加引号时截到空白后的 `#` 注释处。

    :param raw: 等号右边的原始文本
    :return: 去引号、去注释、去首尾空白后的取值
    """
    raw = raw.strip()
    if raw[:1] in ("'", '"') and raw[0] in raw[1:]:
        return raw[1:raw.index(raw[0], 1)].strip()
    for index, char in enumerate(raw):
        if char == '#' and (index == 0 or raw[index - 1].isspace()):
            return raw[:index].rstrip()
    return raw


def _parse(path: Path) -> dict[str, str]:
    """解析 `.env`: 把整份文件读成键值对

    只做最简解析: `KEY=VALUE`、`#` 注释、成对引号, 容忍 BOM 与 `export ` 前缀。值取字面量 —— 写成 `${NAME}` / `$NAME` 也不会换成别的变量, 键名同样不做替换, 需要拼接就把值写全。

    :param path: `.env` 文件路径
    :return: 键值对; 文件读不到时为空字典
    """
    try:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except OSError:
        return {}
    values = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, raw = line.partition('=')
        values[key.strip().removeprefix('export ').strip()] = _value(raw)
    return values


def _find(start: Path) -> Path | None:
    """向上查找: 从 `start` 起逐级向上找 `.env`

    :param start: 查找起点目录
    :return: 命中的 `.env` 路径; 直到文件系统根都没找到时为 `None`
    """
    for directory in (start, *start.parents):
        candidate = directory / '.env'
        if candidate.is_file():
            return candidate
    return None


def _starts() -> list[Path]:
    """给查找起点: 按优先级去重后给出各起点目录

    顺序为工作目录、入口脚本所在目录、本模块所在目录。

    :return: 起点目录列表
    """
    starts = [Path.cwd()]
    entry = Path(sys.argv[0]).resolve() if sys.argv[0] else None
    if entry is None or not entry.is_file():
        entry = Path(__file__).resolve()
    for start in (entry.parent, Path(__file__).resolve().parent):
        if start not in starts:
            starts.append(start)
    return starts


def _nearest() -> Path | None:
    """就近取 `.env`: 路径最短优先, 逐起点向上取最近的一份

    各起点都没有时退到用户主目录的 `~/.env`。

    :return: `.env` 路径; 一处都没有时为 `None`
    """
    for start in _starts():
        found = _find(start)
        if found:
            return found
    home = Path.home() / '.env'
    return home if home.is_file() else None


def read_dotenv(key: str) -> str:
    """只读 `.env`: 从项目附近最近的那份 `.env` 取指定键

    取到的那份即最终依据: 里面没有该键就返回空串, 不再往上或往别处找 (就近者优先, 免得远处的旧值悄悄顶替); 换系统环境变量兜底是 `env` 的事。不写入 `os.environ`。

    :param key: 环境变量名, 前后空白会被去掉
    :return: 取值; 找不到、键为空或解析失败时为空串
    """
    key = key.strip()
    if not key:
        return ''
    found = _nearest()
    return _parse(found).get(key, '') if found else ''


def env(key: str, default: str = '') -> str:
    """取环境变量: 按 `.env` > 系统环境变量 > 默认值的优先级取一个值

    :param key: 环境变量名, 前后空白会被去掉
    :param default: 前两级都取不到时的兜底值
    :return: 命中的那一级取值
    """
    key = key.strip()
    return read_dotenv(key) or get_os_env(key) or default
