# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os
import time
import tempfile
from pathlib import Path

from .dotenv import env as _env

def homedir() -> str:
    """取主目录: 取当前用户的主目录

    优先级: `PANSHI_HOME` > `HOME` > `USERPROFILE`(仅 Windows) > 系统临时目录。
    取值一律走 `dotenv.env`(**`.env` > 系统环境变量**): 测试在项目根写一行 `PANSHI_HOME=<临时目录>` 就能把数据根挪走, 不必再逐个 patch `config.META_PATH`。

    :return: 主目录路径
    """
    home = _env("PANSHI_HOME")
    if home:
        return home

    home = _env("HOME")
    if home:
        return home

    if os.name == 'nt':
        home = _env("USERPROFILE")
        if home:
            return home

    return tempfile.gettempdir()

def expand_user(path: str) -> str:
    """展开主目录: 把 `~` 前缀换成当前用户主目录

    只认 `~` 本身与 `~` 后接一个路径分隔符 (`/` 或反斜杠) 的两种写法; 其它以 `~` 开头的路径原样返回。

    :param path: 待展开的路径, 空串原样返回
    :return: 展开后的路径
    """
    if not path:
        return path
        
    path = path.strip()
    if not path.startswith('~'):
        return path
        
    home = homedir()
    if len(path) == 1:
        return home
        
    if path[1] == '/' or path[1] == '\\':
        return os.path.join(home, path[2:])
        
    return path

def mkdirs(path: str):
    """
    创建目录(含必要的父目录)

    :param path: 目录路径; 空串视为"无父目录", 直接返回
    :return: 无返回值(目录已存在时不做任何操作; 创建失败抛 OSError)

    空串判定不可省: os.path.exists('') 为 False, os.makedirs('') 在 Windows / Linux
    上均抛 FileNotFoundError; 而 touch() 对无目录部分的纯文件名(如 "flag.done")
    取到的 dirname 正是 '', 不做此判定会让创建空文件静默失败。
    """
    if not path:
        return
    if not os.path.exists(path):
        os.makedirs(path)


def touch(path: str):
    """
    创建一个空文件: 不存在则创建(并创建父目录), 已存在则保留内容

    :param path: 文件路径
    :return: 无返回值(文件已存在时保留内容; 创建失败抛 OSError)

    用追加模式 'a' 而非写入模式 'w': 'w' 会截断已有文件, 与 touch 语义(存在则不动
    内容)相反, 且在与 os.path.exists 的竞态窗口内可能清空他人刚写入的内容。
    """
    directory = os.path.dirname(path)
    mkdirs(directory)
    with open(path, 'a'):
        pass

# 毫秒与纳秒的换算基数: 1 毫秒 = 1_000_000 纳秒
NANOSECONDS_PER_MILLISECOND = 1_000_000


def get_file_mtime(path: str) -> int:
    """获取文件最后修改时间(mtime)

    :param path: 文件路径(相对 / 绝对 / 目录均可; 跟随符号链接取目标的 mtime)
    :return: Unix 时间戳, 单位毫秒, UTC 基准, int(整型, 不是浮点);
        文件不存在或 stat 失败(权限不足 / 路径不可访问等)返回哨兵 0, 不抛异常

    整型毫秒而非 float 秒:
        1. 浮点不可靠 —— 0.1 这类十进制值在二进制浮点里无法精确表示, 跨语言比较与
           序列化会引入误差; float64 在 1e9 量级的分辨率也只剩约 0.4 微秒, 谈不上精确;
        2. 亚秒(微秒 / 纳秒)跨语言与跨平台无法统一 —— 读侧能拿到纳秒, 写侧却写不回去
           (Unix utimes 只有微秒、Windows FILETIME 是 100 纳秒、部分文件系统只到秒),
           往返不变式必然破裂; 毫秒是四语言与主流文件系统都能精确往返的公共子集。

    不做 os.path.exists 预检, 直接 os.stat:
        1. 预检与 stat 之间存在 TOCTOU 窗口(两次系统调用之间文件可能被删除);
        2. os.path.exists 跟随符号链接而 os.lstat 不跟随, 混用会退化成"断链返回 0,
           正常链接却返回链接自身的 mtime"这种不自洽的语义。
        统一用 os.stat 取目标文件的 mtime(与 update_file_mtime 的 os.utime 同为
        跟随符号链接), 失败由 OSError 兜底。
    """
    try:
        # st_mtime_ns 是整型的纳秒, 全程整数运算, 不经过 float。
        # 换算为 floor 除法: 1970 年前(负值)亦与 C++ / Rust / Go 三侧一致。
        return os.stat(path).st_mtime_ns // NANOSECONDS_PER_MILLISECOND
    except OSError:
        # 文件不存在 / 权限不足 / 竞争条件(文件被删除)等
        return 0


def update_file_mtime(path: str, timestamp: int | None = None) -> bool:
    """改 mtime: 把文件的修改时间设为指定毫秒时间戳, 文件不存在时先建空文件

    口径:
        - 只改 mtime, atime 保持设置前的原值;
        - 毫秒 -> 纳秒为整数乘法, 无浮点无舍入, 设置值 t 回读必为 t;
        - `timestamp` 传 0 表示设为 epoch 0, 取当前时间的哨兵由 `None` 承担;
        - 只吞 `OSError`, 参数类型错误照常抛出。

    :param path: 需要更新时间的目标文件路径
    :param timestamp: Unix 时间戳, 单位毫秒, UTC 基准, 与 `get_file_mtime` 同口径; `None` 表示取当前时间
    :return: 设置成功为 `True`; 父目录不可创建 / 权限不足 / 路径是目录等 `OSError` 返回 `False`
    """
    mtime_ns = (
        time.time_ns() if timestamp is None else timestamp * NANOSECONDS_PER_MILLISECOND
    )
    try:
        try:
            atime_ns = os.stat(path).st_atime_ns
        except FileNotFoundError:
            touch(path)
            atime_ns = os.stat(path).st_atime_ns
        # ns= 用整型纳秒设置: Linux / Windows / macOS 均支持, 且不经浮点换算
        os.utime(path, ns=(atime_ns, mtime_ns))
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# marker: 「这份数据最近一次更新完成」的标记
# ---------------------------------------------------------------------------

MARKER_SUFFIX = ".updated"
"""marker 的扩展名: 资源文件**原路径** + 它 = 该份资源**更新状态**的影子标记

判"这份资源要不要更新"若直接看**资源文件自己的 mtime**, 两头都不准:

- **动得太勤**: 任何一次写入都改写它(导出 / 重排 / 手工修档都算) —— "刚导出过"被误当成
  "刚更新过";
- **动得太少**: 静态 / 低频资源(如一年才更新一次的档)的时间戳基本**固定**, 按它判陈就恒为
  "该更新" —— 于是每次检查都重取一遍。

故另立一份**空文件**作影子(marker): 只记"上次**什么时候更新过、且没问题**", 判陈看它;
打点只改 marker 的 mtime, **不动资源文件本身**(改资源文件的 mtime 就是伪造数据的时间)。
不存内容: 内容以资源文件为准, 再存一份就是同一件事的第二处事实。
"""


def write_text_atomic(path: str, text: str) -> None:
    """原子写文本: 先写同目录临时文件, `fsync` 后 `os.replace` 覆盖目标

    崩溃/异常时目标文件保持原样(要么旧的完整, 要么新的完整), 不会留下半截文件 —— 这是"写盘必须幂等"的底座: 半截 CSV 会让下一次读盘把脏数据当事实。失败路径上临时文件会被删掉, 不留给下一次运行。

    :param path: 目标文件路径, 父目录不存在时逐级创建
    :param text: 要写入的文本, 以 UTF-8 编码与 `newline=""` 原样落盘
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp",
                                         dir=str(target.parent))
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def marker_path(path: str) -> str:
    """拼 marker 路径: 给出源数据文件对应的 marker 路径

    :param path: 源数据文件路径
    :return: 源路径后接 `.updated` 的 marker 路径
    """
    return f"{path}{MARKER_SUFFIX}"


def touch_marker(path: str) -> bool:
    """打点: 标记"这份数据刚更新完成"

    marker 不存在则建, 存在则把 mtime 推到当下; 只改 marker 的时间, 不动资源文件本身。

    :param path: 源数据文件路径
    :return: 打点成功为 `True`, 口径同 `update_file_mtime()`
    """
    return update_file_mtime(marker_path(path))


def marker_mtime(path: str) -> int:
    """取 marker 时间: 取 marker 的 mtime

    没有 marker 表示这份数据从未更新过, 返回哨兵 0(早于任何翻篇点)。

    :param path: 源数据文件路径
    :return: mtime, 单位毫秒, UTC 基准, 与 `get_file_mtime` 同口径
    """
    return get_file_mtime(marker_path(path))
