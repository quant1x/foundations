# #1 任务[tools]:Codeberg 工单工具(tools/git/codeberg)

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | wangfeng |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-29T09:47:36+01:00 |
| 关闭 | 2026-10-29T10:10:16+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/1 |

## 正文

## 背景

任务散在对话、提交信息与脑子里，事后查不到"当时为什么要做、做到哪一步"。仓库托管在 Codeberg，
Issue 是它自带的任务台账：有编号、可检索、能追评论，还能与提交信息互链。

## 目标

`tools/git/codeberg/` 提供一个只用 Gitea REST 接口的小工具，覆盖三件事：

- 建单：`python -m tools.git.codeberg create --title ... --body-file ...`
- 列单：`python -m tools.git.codeberg list --state open`
- 评论：`python -m tools.git.codeberg comment --index N --body ...`

## 验收

- 令牌从环境变量或仓库根 `.env` 读取（后者已在 `.gitignore` 中），不进命令行参数、不进日志；
- 标签传名字，内部换成 ID；仓库里没有该标签时报错并列出已有标签，不自动建标签；
- 失败统一抛 `CodebergError`（带状态码与响应片段），不重试、不批量；
- `CONTRIBUTING.md` §8 记入"先建单，再动手"的流程。

## 备注

本单即由该工具自身创建，作为写路径的实测记录。

## 评论（1）

### 1. 2026-10-29T09:47:43+01:00 · wangfeng

写路径已通：本单由工具自身创建，CLI 与 .env 读取一并验证。
