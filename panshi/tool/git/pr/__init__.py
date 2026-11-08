# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""git 托管平台的 Pull Request / 合并请求功能。

Codeberg(Gitea) / Gitee / GitHub 三家的 `labs-git-pr create` 均已落地。公共能力在
`panshi.tool.git._libs`, 托管方差异收在各自的 provider 模块; CLI 在 `__main__.py`。
"""
