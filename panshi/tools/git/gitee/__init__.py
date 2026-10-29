# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Gitee 工单适配层: 与 Codeberg 同一套函数面, 差异见 `_api.py` 头部表格。"""

from ._api import (add_comment, create_issue, create_label, get_issue, list_issues,
                   list_labels, list_milestones, update_issue)

__all__ = [
    'add_comment',
    'create_issue',
    'create_label',
    'get_issue',
    'list_issues',
    'list_labels',
    'list_milestones',
    'update_issue',
]
