# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import threading


class Singleton:
    """
    线程安全的单例模式
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        """**取单例**: 首次创建时加锁建实例, 之后一律返回同一个

        :param args: 透传给父类构造的位置参数(仅首次生效)
        :param kwargs: 透传给父类构造的关键字参数(仅首次生效)
        :return: 该类唯一的实例
        """
        with cls._lock:
            if not cls._instance:
                # cls._instance = super().__new__(cls, *args, **kwargs)
                cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """占位: 实例化由 `__new__` 完成, 这里不做初始化
        """
        pass
