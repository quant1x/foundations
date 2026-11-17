# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""许可证审计待办清单 (仓库根 ``THIRD-PARTY-TODO.md``) 落盘.

每次审计 (``python -m panshi.tool.license.audit``) 中, 所有「机器无法自动确定」的事项
(许可证文本未归档、许可证类型未标注、新增组件的版权/主页信息缺失、源码 import
未声明等) 由各 handler / notices 渲染器登记到 :class:`report.Report`; cli 收尾
调用 :func:`dump` 把快照写入仓库根 ``THIRD-PARTY-TODO.md``:

  - 有待办: 写入清单 (逐项可勾选), 审计退出码为 1 —— 发布前必须清零;
  - 无待办: 若已存在清单文件则删除 (不残留过期文件)。

本文件不随版本控制 (见仓库根 .gitignore)。处理方式均为「人工补录/确认」后重跑
audit: 归档目录存在许可证文本、md 表格补上版权/主页列、清单文件补上声明等,
对应条目即从清单消失。
"""

from __future__ import annotations

from pathlib import Path
from typing import List

TODO_FILENAME = "THIRD-PARTY-TODO.md"


def dump(root: Path, issues: List[str]) -> Path | None:
    """把待办写入仓库根; 无待办时删除已存在清单。返回清单路径或 None。

    :param root: 仓库根目录
    :param issues: 待人工处理的事项
    :return: 清单路径; 无待办(或已删除旧清单)时返回 `None`
    """
    todo = root / TODO_FILENAME
    if not issues:
        if todo.is_file():
            todo.unlink()
        return None

    lines = [
        "# 许可证审计待办（panshi.tool.license.audit 自动生成，请勿手工编辑）",
        "",
        "本文件由 `python -m panshi.tool.license.audit` 在检测到「机器无法自动确定」的事项时"
        "刷新到仓库根；全部处理完成（无待办）后自动删除，不随版本控制。",
        "每条均为机器无法自动完成、需人工处理的动作；处理后重跑 audit，对应条目消失。",
        "",
    ]
    for issue in issues:
        lines.append(f"- [ ] {issue}")
    lines.append("")
    todo.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
    return todo


__all__ = ["TODO_FILENAME", "dump"]
