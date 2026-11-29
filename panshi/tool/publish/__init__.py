# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""发布工具: 把当前仓库的 Python 发行版发到 PyPI。

把一个仓库的发布动作拆成九步, 每一步都能单独复现: 找项目根 → 读项目名 → 备依赖(build/twine)
→ 清理旧残留 → 构建 sdist + wheel → 校验 sdist 内容 → 查版本是否已存在 → twine 上传 → 收尾清理。

目录:
- `__main__.py` 命令行入口(`labs-tool-publish`)与上面九步的实现;
- `README.md` 用法与边界。

为什么不复用 scripts/publish.ps1 / publish.sh: 那两个脚本各自带着一份相同逻辑, 且只能靠 PowerShell
/bash 跑; 收成 panshi 的一个工具后, 一处实现、两个平台共用, 也能被别的 Python 代码直接调用。
"""
