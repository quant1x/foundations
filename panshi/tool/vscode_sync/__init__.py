# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.vscode_sync —— VS Code 工作区配置按操作系统分层同步工具.

本工具是 panshi.tool 的子包 (panshi.tool.vscode_sync), 从仓库根执行::

    python -m panshi.tool.vscode_sync              # 按当前平台生成 .vscode/
    python -m panshi.tool.vscode_sync --os macos   # 强制平台层（跨平台预览 / CI 校验）
    python -m panshi.tool.vscode_sync --check      # 只校验是否已同步, 不写盘
    python -m panshi.tool.vscode_sync --root DIR   # 对指定工作区根目录执行
    labs-vscode-sync                              # console script 等价入口

源码树 (未安装) 内从仓库根等价 ``python -m tools.vscode_sync``。根目录缺省由项目
布局推演: 项目根标记 (``pyproject.toml`` → ``LICENSE`` → ``.git``, 且该目录下确有
共享层) 优先, 其次取共享层本身所在的那一层, 都不命中时退回当前工作目录并报
"未找到任何配置层"。

依赖边界: 向上查找若在工具内直接 ``from panshi.mpr.base import environment`` 一步到位,
会经 ``base/__init__.py`` 连带 ``base/time.py`` 的顶层 ``import pandas`` —— 一个只做
JSON 合并的工具因此背上 pandas 依赖与约 0.4s 导入开销, 故本工具**不依赖 panshi.mpr.base**
(仅标准库), 标记表与层数上限按 base/environment 的同名常量对齐并在注释登记。

定位与边界: 只搬运"同一份工作区配置的跨平台差分层", 不解释 VS Code 各字段语义,
也不碰分层源之外的任何文件; 产物目录 ``.vscode/`` 为生成物, 已被 .gitignore 忽略
（入库的是分层源）。幂等: 内容未变不写盘, 避免触发 VS Code 的文件监听。

分层源按 **JSONC** 解析（对齐 VS Code 自身的读取口径）: 允许 ``//`` 与 ``/* */``
注释及尾逗号, 由 ``jsonc.py`` 换成等量空白后交回标准库 ``json``（报错行列仍指向
原文）; 产物输出严格 JSON。口径止于 JSONC、不放宽到 JSON5, 故不引第三方
``json5`` —— 详见模块 README「分层源按 JSONC 解析（注释照写）」。

架构:
- cli:    命令行总入口 (参数解析 + 根目录定位 + 平台判定), ``main(argv=None) -> int``;
          显式 ``--os`` 指向的平台层缺失时打 ``[WARN]``, 免得"只生成了共享层"被误
          当作平台层已生效;
- layers: 分层合并引擎 (共享层 → 平台层深合并 + 幂等写盘), 不写死 VS Code, 以
  层名参数 (``default_layer`` / ``output_layer`` / ``prefix``) 抽象, 换一套前缀即可
  服务于别的目标; 亦可直接按库函数调用。

入口: ``python -m panshi.tool.vscode_sync`` 与 console script ``labs-vscode-sync``;
仓库位置由 ``--root`` 或向上查找定位, 不绑定脚本自身路径; 合并内核与 CLI 分两层。
"""

from .cli import main
from .layers import (
    DEFAULT_LAYER,
    MAX_UP_LEVELS,
    NAMED_LISTS,
    OUTPUT_LAYER,
    PLATFORMS,
    PLATFORM_LAYER_PREFIX,
    PROJECT_MARKERS,
    build_output,
    detect_platform,
    find_upward,
    layer_dirs,
    merge_document,
    merge_named_list,
    merge_value,
    resolve_root,
    sync,
)

__all__ = [
    "main",
    "sync",
    "build_output",
    "merge_value",
    "merge_named_list",
    "merge_document",
    "find_upward",
    "layer_dirs",
    "resolve_root",
    "detect_platform",
    "PLATFORMS",
    "NAMED_LISTS",
    "PROJECT_MARKERS",
    "MAX_UP_LEVELS",
    "DEFAULT_LAYER",
    "OUTPUT_LAYER",
    "PLATFORM_LAYER_PREFIX",
]
