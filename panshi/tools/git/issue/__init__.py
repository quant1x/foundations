# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单工具: 把需求写进托管平台并维护属性。

目录按"功能 + provider"组织: 本层是功能(`issue`), `codeberg.py` / `gitee.py` 是托管方实现,
公共部件在 `_base.py`, 标签的本体与平台映射在 `labels.py`, 命令行在 `__main__.py`。
provider 复杂度不足以成包, 用单文件模块;

以后新增托管方(GitHub 等)在同一层加一个 `github.py` 即可, 不必再套一层子包。
"""
