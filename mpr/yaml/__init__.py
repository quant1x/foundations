# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""YAML 读取与保注释格式化 —— 包门脸, 实现与规则见 `yaml.py` / `yaml.md`。"""

from .yaml import (
    Document,
    Mapping,
    MappingEntry,
    Scalar,
    Sequence,
    SequenceItem,
    YamlError,
    YamlUnsupportedError,
    dump,
    dumps,
    dumps_all,
    load,
    load_all,
    loads,
    loads_all,
)

__all__ = [
    "Document",
    "Mapping",
    "MappingEntry",
    "Scalar",
    "Sequence",
    "SequenceItem",
    "YamlError",
    "YamlUnsupportedError",
    "dump",
    "dumps",
    "dumps_all",
    "load",
    "load_all",
    "loads",
    "loads_all",
]
