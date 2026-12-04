# #43 任务[panshi]:在 panshi/tool 下补充四个工程工具

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-04T00:25:20+01:00 |
| 关闭 | 2026-11-04T01:51:04+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/43 |

## 正文

## 背景

`panshi/tool` 目前只有工单与发布两个工具，日常维护还缺四件工程工具：

- 源码版权/许可证头部统一写入（Python / C++ / Rust / Go / Java / JS / TS / HTML / CSS / Vue）；
- 第三方依赖许可证审计与归档（按语言扫描，刷新 THIRD-PARTY-NOTICES 与待办清单）；
- VS Code 工作区配置按操作系统分层同步（`.vscode-default/` + `.vscode-<platform>/` → `.vscode/`）；
- 把 python 文件路径换算成模块路径并以 `python -m` 运行（编辑器运行按钮用）。

## 需求

在 `panshi/tool/` 下补齐这四个工具：

- 子包：`license_header/`、`license_audit/`、`vscode_sync/`；单文件：`run_module.py`；
- 不引外部运行时依赖：前三个只用标准库；`run_module` 只借本仓的项目布局推演；
- 项目布局推演所需的 `environment` / `filesystem` / `dotenv` 落在 `panshi/mpr/base/`，
  `base/__init__.py` 按需加载，取子模块时不连带 loguru / numpy；
- console script 按本仓前缀注册：`labs-license-header` / `labs-run-module` / `labs-vscode-sync`；
- 许可证统一 MIT，与 `pyproject.toml` 的 `license = "MIT"` 一致。

## 打包

`panshi/tool` 随 wheel 分发，因此 `panshi.mpr.base` 需要一起进包：把排除范围收窄为
`panshi.mpr.core` 与 `panshi.mpr.scoring`，`MANIFEST.in` 同步。

## 验收

- `python -m compileall panshi/tool panshi/mpr/base`、`ruff check` 通过；
- `python -m panshi.tool` 列出子包；各工具 `--help` 正常；`run_module --version` 输出版本号；
- `vscode_sync` 两个离线测试通过；
- wheel 与 sdist 含 `panshi/mpr/base`，不含 `panshi/mpr/core` 与 `panshi/mpr/scoring`。

## 评论（2）

### 1. 2026-11-04T00:38:23+01:00 · wangfeng

mopr下的工具其它项目也需要，统一收敛到foundations下

### 2. 2026-11-04T01:52:15+01:00 · wangfeng

已由 5994c6b 落地: license_header / license_audit / vscode_sync 三个子包与 run_module.py, 三个 labs-* 入口; panshi.mpr.base 按需加载。入口注释与包入口收口见 2629662、bf5249e。
