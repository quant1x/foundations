# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.audit — 第三方依赖许可证审计与归档生成工具.

本工具是 panshi.tool 的子包 (panshi.tool.license.audit), 从仓库根执行::

    python -m panshi.tool.license.audit python      # 仅 Python (pyproject 声明 + site-packages 归档)
    python -m panshi.tool.license.audit cpp         # 仅 C++ (Conan 2 依赖图扫描 + 归档)
    python -m panshi.tool.license.audit rust        # 仅 Rust (cargo 闭包扫描 + 归档)
    python -m panshi.tool.license.audit go          # 仅 Go (模块缓存扫描 + 归档)
    python -m panshi.tool.license.audit java        # 仅 Java (pom.xml 声明 + m2 jar 归档)
    python -m panshi.tool.license.audit             # 缺省: 依次运行 python/cpp/rust/go/java 全部

源码树 (未安装) 内从仓库根等价 ``python -m panshi.tool.license.audit``。

定位与边界: 本工具扫描三方依赖, 自动刷新仓库根 THIRD-PARTY-NOTICES.md 的机器区段
(带围栏注释的组件表格与 Rust 依赖闭包; 表格「版权 / 主页」列、闭包履行注文等人工
内容按旧文件继承, 围栏外一律保持人工维护), 并把各组件许可证全文归档到
``third_party/licenses/<lang>/`` (仓库级合规物, 随发行产物附带)。扫描中所有机器
无法自动确定的事项 (缺许可证文本 / 版权主页缺失 / 许可类型未标注等) 汇总到仓库
根 THIRD-PARTY-TODO.md 待办清单, 无待办时不落盘。

同一第三方库在依赖图里可能有多个版本 (cargo 闭包常见): 工具只保留版本最高的一条,
声明表、闭包表、待办与归档目录都只针对该版本; 刷新收尾删除被淘汰版本的归档目录,
再按语言校验归档与声明一致 (目录缺失 / 同库多版本并存 / 版本不符 -> 待办) ——
third_party/licenses/ 与声明表始终一一对应。

数据来源优先取本机缓存 (site-packages / conan 缓存 / cargo registry / go 模块缓存 /
m2 仓库), Go 侧缓存缺口时从 pkg.go.dev 补取, 其余全程离线。C++ 发布前刷新见
BUILDING.md 2.8、Rust 见 3.2、Go 见 5.3,
总则见 6。

架构 (统一 CLI 调度, 各语言单独实现):
- cli:      总入口, 按语言名分派到 handlers, 刷新 md 机器区段并落待办, 汇总退出码;
- report:   扫描结果容器 (Component/Report): 组件记录 (同库只留最新版本)、待办、各语言成功状态;
- archive:  ``third_party/licenses/<lang>/`` 归档收敛与校验: 删淘汰版本、报不一致项;
- notices:  THIRD-PARTY-NOTICES.md 机器区段刷新器 (人工列继承, 不确定项进待办);
- todo:     仓库根 THIRD-PARTY-TODO.md 待办清单落盘 (无待办自动删除);
- handlers: 各语言单独实现 (python/cpp/rust/go/java), 每模块暴露统一
  ``run(root, report=None) -> int``。

ROOT 取 cwd（即仓库根, 与 header 同一约定）, 不由脚本级 ``__file__`` 推断。
"""

from .cli import main

__all__ = ["main"]
