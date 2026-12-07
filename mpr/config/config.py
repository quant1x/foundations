# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi 的用户配置

配置文件按 `~/runtime/etc/quant1x.yaml` → `~/.quant1x/quant1x.yaml` 的顺序定位，解析走
`mpr.yaml`，不引入第三方 YAML 依赖。数据目录由配置里的 `basedir` 派生，缺省落在
`~/.quant1x/data`；元数据目录固定为 `~/.quant1x/meta`。

本模块只依赖 `mpr.base.filesystem`（主目录）与 `mpr.yaml`（解析），不反向依赖 `mpr.base`
其余部件。规则口径见同目录 `README.md`。
"""

import os

from mpr.base import filesystem
from mpr.yaml import YamlError, load


def get_quant1x_config_filename() -> str:
    """配置文件的查找路径: `~/runtime/etc/quant1x.yaml` 优先, 不存在则用 `~/.quant1x/quant1x.yaml`

    :return: 配置文件路径
    """
    # 默认配置文件名
    default_config_filename = 'quant1x.yaml'
    yaml_filename = os.path.join('~', 'runtime', 'etc', default_config_filename)
    yaml_filename = os.path.expanduser(yaml_filename)
    user_home = filesystem.homedir()
    if not os.path.isfile(yaml_filename):
        quant1x_root = os.path.join(user_home, '.quant1x')
        yaml_filename = os.path.join(quant1x_root, default_config_filename)
        yaml_filename = os.path.expanduser(yaml_filename)
    yaml_filename = os.path.expanduser(yaml_filename)
    return yaml_filename


def load_config(file_path: str) -> dict:
    """安全加载 YAML 配置: 任何读取或语法问题都转成 `ValueError`

    :param file_path: 配置文件路径
    :return: 配置字典; 空文件时为空字典
    :raises ValueError: 文件不存在、YAML 语法错误或读取失败
    """
    try:
        return load(file_path).value or {}
    except FileNotFoundError:
        raise ValueError(f"配置文件 {file_path} 不存在") from None
    except YamlError as e:
        raise ValueError(f"YAML格式错误: {e!s}") from None
    except OSError as e:
        raise ValueError(f"加载配置失败: {e!s}") from None


class Quant1XConfig:
    """进程级配置单例: 首次取用时读配置并派生数据目录

    :ivar meta_path: 元数据路径
    :ivar data_path: 数据目录
    :ivar kline_path: K 线路径
    """

    _instance = None

    def __new__(cls):
        """取单例: 首次创建时初始化配置, 之后一律返回同一个实例

        :return: 全局唯一的配置实例
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        """初始化配置"""
        self.__home_path = filesystem.homedir()
        self.__config_filename = get_quant1x_config_filename()
        self.__config = load_config(self.__config_filename)

        # 初始化路径
        self.__default_main_path = os.path.join(self.__home_path, '.quant1x')

        self.meta_path = os.path.join(self.__default_main_path, 'meta')
        """str: 元数据路径"""

        self.data_path = self.__config.get('basedir', '').strip()
        """str: 数据目录 """

        if not self.data_path:
            self.data_path = os.path.join(self.__default_main_path, 'data')
        self.data_path = os.path.expanduser(self.data_path)
        # 数据路径
        self.kline_path = os.path.join(self.data_path, 'day')
        """str: K线路径 """


# 创建配置单例
config = Quant1XConfig()
