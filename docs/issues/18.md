# #18 任务[tool]:panshi 下 tools 目录改名为 tool

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-30T08:26:09+01:00 |
| 关闭 | 2026-10-30T08:27:32+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/18 |

## 正文

## 背景

`panshi/tools` 是**领域层**（工程工具），里面既有模块（`git`）也有直接的功能（`publish`）。包名用复数
既不合 Python 的命名习惯，也让 CLI 的段位对不上：命令 `labs-tool-publish` 的中间段 `tool` 在包路径里
找不到对应的层。

## 需求

- 目录 `panshi/tools` 改为 `panshi/tool`，模块路径 `panshi.tools.*` 随之改为 `panshi.tool.*`；
- `pyproject.toml` 的两个 `console_scripts` 入口、依赖注释、ruff/pyright 的路径一并更新；
- `CONTRIBUTING.md` 与两个工具的 README 同步。

## 不在本次范围

- 不改命令名（`labs-git-issue` / `labs-tool-publish` 保持）；
- 不调整 `tool` 内部的模块划分。

## 验收

- `python -m panshi.tool.publish --dry-run` 与 `python -m panshi.tool.git.issue label map` 正常；
- 两个 console_scripts 重装后可用；
- ruff 与 pyright 通过；仓库内除 CHANGELOG 历史条目外无 `panshi.tools` 残留引用。

## 评论（1）

### 1. 2026-10-30T08:27:31+01:00 · wangfeng

已随 cfe19ee 落地：panshi/tools 改为 panshi/tool，模块路径与两个 console_scripts 入口同步；重装后两个命令均可用。
