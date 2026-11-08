# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单工具: 把需求写进托管平台并维护属性。

目录按"功能 + provider"组织: 本层是功能(`issue`), 各平台模块是托管方实现,
公共部件在 `_base.py`, 标签的本体与平台映射在 `labels.py`, 命令行在 `__main__.py`。
provider 复杂度不足以成包, 用单文件模块;

Codeberg、Gitee 与 GitHub 的 API 差异分别由同层 provider 模块处理。
令牌默认取当前项目根 `.env`, 键名由仓库地址域名第一段大写 + `_TOKEN` 推出。
"""
