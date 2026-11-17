# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""许可证合规工具域: 源码写头(header)与第三方依赖审计归档(audit).

两个子工具同属「许可证合规」这件事, 故同处 `license` 这一层, 不再各自占一个
带 `license_` 前缀的顶层目录:

- `panshi.tool.license.header`: 仓库源码版权/许可证头部统一写头, 按语言分
  handler, 入口 ``python -m panshi.tool.license.header`` / ``labs-license-header``;
- `panshi.tool.license.audit`: 第三方依赖许可证审计与归档, 按语言扫描并刷新
  仓库根 THIRD-PARTY-NOTICES.md 的机器区段, 入口
  ``python -m panshi.tool.license.audit`` / ``labs-license-audit``。

两者共用的 vendor 目录判定在上一层 `panshi.tool.vendored`, 本层只做归属聚合,
不再包一层调度器 —— 各自的 CLI 由 console script 直接指向。
"""

from __future__ import annotations

__all__: list[str] = []
