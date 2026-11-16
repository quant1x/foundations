# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`.env` 与系统环境变量的**唯一读取口**（`env` / `read_dotenv`）。

**为什么单独成模块**: `base/filesystem.homedir()` 也要认 `.env`（数据根目录由它推出来），
而 `environment` 本来就依赖 `filesystem` —— 两边都往 `environment` 里塞会成环。这里只依赖
标准库，谁都能安全引用；`environment` 再把它们重新导出，既有调用方不必改。

**优先级**（与 spec 一致，别在别处另起一套）：

1. 项目根的 `.env`；
2. 用户主目录的 `.env`；
3. 系统环境变量；
4. 调用方给的默认值。

`.env` 只存在于两处 —— 用户主目录 `~/.env` 与项目根 `.env`（项目根按 `environment` 的标记定位）。
两份都读、逐键合并：同一个键两处都有时取项目根，只有主目录那份有时就用主目录的值，不存在
"先找到哪份就停"。合并结果在进程内缓存成一张键值表，首次取值读盘并完成展开，之后只查表 ——
不做热加载，长驻进程改了 `.env` 要重启才生效。只读，不写 `os.environ`。

**变量展开**：值里的 `$NAME` 与 `${NAME}` 取同一张合并表（另一份 `.env` 里的键同样可用），
表里没有的退到系统环境变量，都没有就原样保留；引用可以套引用，循环引用处同样原样保留。
`$$` 是字面 `$`。
"""

import os
import re
import sys
from pathlib import Path

# 进程内键值表: 主目录与项目根两份 `.env` 合并并展开后的结果, 首次取值时填充
_cache: dict[str, str] | None = None

# 展开目标: `$$`(转义) / `${NAME}` / `$NAME`
_REFERENCE = re.compile(r'\$(\$)|\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)')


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

    只做最简解析: `KEY=VALUE`、`#` 注释、成对引号, 容忍 BOM 与 `export ` 前缀。键名不做替换, 值的展开在合并之后由 `_expand` 统一做。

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


def _expand(text: str, values: dict[str, str], seen: frozenset[str] = frozenset()) -> str:
    """展开值: 把文本里的 `$NAME` / `${NAME}` 换成对应取值

    取值顺序为合并表 -> 系统环境变量; 都没有、或引用成环时该处原样保留(留痕好过静默吃成空串)。
    被引用的值本身也带引用时继续展开。

    :param text: 待展开的文本
    :param values: 两份 `.env` 合并后的原始键值表
    :param seen: 当前展开链上已引用过的键, 用于断环
    :return: 展开后的文本
    """
    def replace(match: re.Match) -> str:
        if match.group(1):
            return '$'
        name = match.group(2) or match.group(3)
        if name in seen:
            return match.group(0)
        if name in values:
            referenced = values[name]
        elif name in os.environ:
            referenced = get_os_env(name)
        else:
            return match.group(0)
        return _expand(referenced, values, seen | {name})

    return _REFERENCE.sub(replace, text)


def _starts() -> list[Path]:
    """给查找起点: 按优先级去重后给出定位项目根的各个起点目录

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


def _project_root() -> Path | None:
    """定位项目根: 按 `environment` 的项目根标记向上查找

    依次用各起点去找, 第一个能定位到项目根的起点即有效。`environment` 依赖本模块, 顶层导入会
    成环, 故在此延迟导入。

    :return: 项目根目录; 一处都定位不到时为 `None`
    """
    from . import environment

    for start in _starts():
        root = environment.find_project_root(str(start))
        if root:
            return Path(root)
    return None


def _paths() -> list[Path]:
    """列出 `.env` 候选: 用户主目录在前、项目根在后, 后者覆盖前者

    主目录一律用 `Path.home()`, 不走 `filesystem.homedir()` —— 后者本身靠 `.env` 定值, 会绕回来。

    :return: 候选 `.env` 路径列表
    """
    home = Path.home()
    paths = [home / '.env']
    root = _project_root()
    if root is not None and root != home:
        paths.append(root / '.env')
    return paths


def _load() -> dict[str, str]:
    """取键值表: 首次调用读盘、合并、展开并缓存, 之后直接用缓存

    各候选 `.env` 依次覆盖前一份, 故项目根的同名键盖住主目录的、缺的键由主目录那份补上。
    展开在合并之后做, 值里的引用因此能取到另一份 `.env` 的键。

    :return: 合并并展开后的键值表
    """
    global _cache
    if _cache is None:
        values: dict[str, str] = {}
        for path in _paths():
            values.update(_parse(path))
        _cache = {key: _expand(raw, values) for key, raw in values.items()}
    return _cache


def read_dotenv(key: str) -> str:
    """只读 `.env`: 从主目录与项目根两份 `.env` 的合并结果里取指定键

    两处都没有该键时返回空串; 换系统环境变量兜底是 `env` 的事。不写入 `os.environ`。

    :param key: 环境变量名, 前后空白会被去掉
    :return: 取值; 找不到、键为空或解析失败时为空串
    """
    key = key.strip()
    if not key:
        return ''
    return _load().get(key, '')


def env(key: str, default: str = '') -> str:
    """取环境变量: 按 `.env` > 系统环境变量 > 默认值的优先级取一个值

    :param key: 环境变量名, 前后空白会被去掉
    :param default: 前两级都取不到时的兜底值
    :return: 命中的那一级取值
    """
    key = key.strip()
    return read_dotenv(key) or get_os_env(key) or default
