# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os
import sys


def project_path(package: str = "quant1x", filename: str = '') -> str:
    """从文件路径里截出工程根: 取 `package` 首次出现位置的上一级目录

    :param package: 顶层包名
    :param filename: 文件路径; 空串即报错
    :return: 工程根的绝对路径
    :raises Exception: `filename` 为空串
    """
    filename = filename.strip()
    if len(filename) == 0:
        # filename = __file__
        raise Exception('filename is empty')
    pos = filename.rfind(package)
    project_path = filename[:pos - 1]
    root_path = os.path.abspath(project_path)
    return root_path


def redirect(package: str = "quant1x", filename: str = ''):
    """把工程根插到 `sys.path` 最前, 让包内模块按源码形态可导入

    :param package: 顶层包名
    :param filename: 文件路径, 用于定位工程根
    """
    root_path = project_path(package, filename)
    sys.path.insert(0, root_path)


if __name__ == '__main__':
    sys.exit(redirect())
