# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os


def env(key: str) -> str:
    """取环境变量并去掉首尾空白

    :param key: 环境变量名
    :return: 变量值; 未设置时为空串
    """
    value = os.getenv(key, '')
    return value.strip()


def mkdirs(path: str):
    """建目录(含中间层级); 已存在则什么也不做

    :param path: 目录路径
    """
    if not os.path.exists(path):
        os.makedirs(path)


def touch(filename: str):
    """建一个空文件, 父目录不存在时一并建出来

    :param filename: 文件路径
    """
    directory = os.path.dirname(filename)
    mkdirs(directory)
    with open(filename, 'w'):
        pass


def homedir() -> str:
    """取宿主目录: 依次看 `QUANT1X_HOME`、`GOX_HOME`, 都没有才用 `~`

    :return: 宿主目录路径
    """
    user_home = env('QUANT1X_HOME')
    if len(user_home) == 0:
        user_home = env("GOX_HOME")
    if len(user_home) == 0:
        user_home = os.path.expanduser('~')
    return user_home
