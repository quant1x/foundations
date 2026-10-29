# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Codeberg 工单工具的门脸: 建单、维护属性、标签与里程碑。实现见 `_api.py`。"""

from ._api import (CodebergError, Issue, Label, Milestone, add_comment, create_issue,
                   create_label, create_milestone, get_issue, label_ids, list_issues,
                   list_labels, list_milestones, update_issue, update_label)

__all__ = [
    'CodebergError',
    'Issue',
    'Label',
    'Milestone',
    'add_comment',
    'create_issue',
    'create_label',
    'create_milestone',
    'get_issue',
    'label_ids',
    'list_issues',
    'list_labels',
    'list_milestones',
    'update_issue',
    'update_label',
]
