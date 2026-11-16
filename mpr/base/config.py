# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os
from typing import Any

import yaml
from icecream import ic


class DictToClass:
    """
    将字典准换为 class 类型
    """

    @classmethod
    def to_object(cls, _obj: dict[str, Any]) -> Any:
        """把嵌套字典递归转成对象, 之后用属性访问取值(不支持下标)

        :param _obj: 待转换的字典
        :return: 可属性访问的对象
        """
        _obj_ = type('new', (object,), _obj)
        [setattr(_obj_, key, cls.to_object(value)) if isinstance(value, dict) else setattr(_obj_, key, value) for
         key, value in _obj.items()]
        return _obj_


class ReadConfigFiles:
    def __init__(self):
        """
        获取当前工作路径
        """
        self.works_path = os.path.dirname(os.path.realpath(__file__))

    @classmethod
    def open_file(cls):
        """读取本模块目录下的 `cfg.yaml`, 解析为字典

        :return: 配置字典
        :raises FileNotFoundError: 目录下没有 `cfg.yaml`
        :raises yaml.YAMLError: YAML 语法错误
        """
        return yaml.load(
            open(os.path.join(cls().works_path, r'cfg.yaml'), 'r', encoding='utf-8').read(), Loader=yaml.FullLoader
        )

    @classmethod
    def cfg(cls, item=None):
        """取配置: `item` 为空时返回全部, 否则返回该键下的对象

        :param item: 顶层配置键; 缺省取全部配置
        :return: 配置对象(属性访问)
        """
        return DictToClass.to_object(cls.open_file().get(item) if item else cls.open_file())


if __name__ == '__main__':
    cfg = ReadConfigFiles.cfg()
    # 测试输出
    ic(cfg.host.group)
