# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""各 provider 共用的参数校验与响应回显。"""

from __future__ import annotations

from typing import Any

from .._libs import GitHostError


def validate_pull(head: str, base: str, title: str) -> None:
    """发请求前校验; 空值、`head == base` 一律显式报错。"""
    if not title.strip():
        raise GitHostError("PR 标题不能为空")
    if not head.strip() or not base.strip():
        raise GitHostError("源分支与目标分支都不能为空")
    if head == base:
        raise GitHostError(f"源分支与目标分支相同: {head}")


def _branch_ref(value: Any, fallback: str) -> str:
    """响应里的 head / base 可能是 `{ref: ...}` 对象, 也可能直接是分支名。"""
    if isinstance(value, dict):
        return value.get("ref") or fallback
    return str(value) if value else fallback


def pull_summary(record: dict, head: str, base: str, *,
                 include_draft: bool = False) -> dict[str, Any]:
    """把平台响应收成编号、链接、状态与两端分支。"""
    result: dict[str, Any] = {
        "number": record.get("number") or 0,
        "url": record.get("html_url") or record.get("url") or "",
        "state": record.get("state") or "",
        "head": _branch_ref(record.get("head"), head),
        "base": _branch_ref(record.get("base"), base),
    }
    if include_draft:
        result["draft"] = bool(record.get("draft", False))
    return result
