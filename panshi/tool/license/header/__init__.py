# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header — 仓库源码版权/许可证头部 (MIT) 统一写头工具.

本工具是 panshi.tool 的子包 (panshi.tool.license.header), 从仓库根执行::

    python -m panshi.tool.license.header                # 处理全部源码 (默认根 = 当前目录)
    python -m panshi.tool.license.header <path>...      # 只处理指定文件或目录
    python -m panshi.tool.license.header --dry-run      # 只打印将要发生的改动, 不落盘
    python -m panshi.tool.license.header --check        # 检查模式: 存在缺失头部时退出码为 1
    python -m panshi.tool.license.header info           # 输出版权头必要信息 (纯文本无警告)
    python -m panshi.tool.license.header --year 2026    # 覆盖版权行年份 (默认 2026)

随 panshi 一起安装 (pip install -e . / pip install .) 后, 亦可使用命令
labs-license-header (等价于 python -m panshi.tool.license.header)::

    labs-license-header                          # 默认根 = 当前目录
    labs-license-header <path>... [--dry-run|--check|--year N]

架构 (抽象处理流程, 各语言各自实现, 总入口统一处理):
- cli:      总入口, 统一处理命令行参数、文件遍历调度、结果汇总与退出码;
- core:     语言无关框架 (标准项目配置解析、EOL/BOM 保留、旧头部识别与删除、文本变换与落盘);
- handlers: 各语言各自实现 (python/c++/rust/go/zig/java/javascript/typescript/html/vue
            的写头语义差异), 以注释符、须置顶行、注释段边界、幂等判定与头部行构建
            表达差异。

必要信息 (版权持有人 + SPDX, 即 copyright 模板 "<prefix> <year> <holder>" 的
必填变量) 按序取自仓库根标准项目配置 (pyproject.toml → Cargo.toml → pom.xml),
取第一处能提供 SPDX 表达式的文件 (多语言单仓: 三者并存, pyproject 以
PEP 639 表达式 MIT 提供, 位于检索链首位即生效来源); 版权持有人取该
文件作者/开发者字段 —— 同为必要信息, 缺失即报错要求补全 (无内置默认可回退,
也不按组织猜默认)。子命令 info 可直接查看解析结果与来源文件。

存在标准配置但均无 SPDX、或作者字段缺失时报错退出 (退出码 2); 三类标准配置全不存在
(纯 go / 纯 c++ 等) 时, 元数据必须由仓库根 license-header.toml 的 [copyright] /
[license] 段提供 (holder 与 spdx 均不可缺省)::

    [copyright]
    holder = "Quant1X <wangfengxy@sina.cn>"
    [license]
    spdx = "MIT"

该文件的 [ignore] 段与上面两段互不依赖: 忽略清单始终生效, 因此这个文件在有标准配置的
仓库里常常只写 [ignore] (vendor 进来的第三方源码不改版权)。[copyright] 段可另提供
prefix 等字段 (缺省用内置常量)。

后续如需将本工具平铺为各语言独立实现 (license_header.go / license_header.rs /
license_header.cpp 等), 以 handlers 中对应处理器为语义基准, 保持同参数语义
与输出格式一致 (幂等 / --dry-run / --check / --year)。
"""

from .cli import main

__all__ = ["main"]
