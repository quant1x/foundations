# #120 特性[git]:labs-git-issue show 打印工单正文

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-23T00:12:59+01:00 |
| 关闭 | 2026-11-23T00:15:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/120 |

## 正文

## 背景（为什么要有它）

`labs-git-issue show` 的定位是「看单张工单的全部字段」，但实际输出只到标题、标签、里程碑、指派、创建/关闭时间与 URL。各 provider 早已把正文解析进 `Issue.body`，CLI 的 `_print_issue()` 却没有打印它的分支。

后果是私有仓库（如 quant1x/mopr、quant1x/foundations）的工单正文无法用工具读取，每次都得绕道平台 API 手拼 host/repo/token；工具现成的 origin 推导与 `.env` 令牌读取反而用不上。

## 需求（要什么）

- `show` 在属性行之后打印工单正文；正文为空时不打印，不留空段。
- `create` / `edit` 的回显保持现状（只回显属性），不因本项改动多刷一遍正文。
- 正文原样输出（不做 Markdown 渲染、不折行）。

## 不在本次范围

- `list` 不动，摘要行仍只有编号、状态、标签与标题。
- 评论的读取不在此项（只有写方向）。

## 验收（怎么算做完）

- `labs-git-issue show --index <N>` 能直接看到正文，无需再传 `--host` / `--repo`，也不需要手工带令牌。
- `python -m panshi.tool.git.issue.issue_test` 全绿，含新增的「show 打印正文」用例。

## 评论（1）

### 1. 2026-11-23T00:15:55+01:00 · wangfeng

已随 f26ea06 落地。

- `_print_issue()` 增 `body` 参数：`show` 在属性行之后原样打印正文，空正文不留空段；`create` / `edit` 的回显仍只打属性
- `panshi/tool/git/issue/README.md` 维护段注释改为「单张的全部字段与正文」，与实现一致
- 用例：`CliShowTest.test_show_prints_body_after_metadata`、`CliShowTest.test_show_skips_empty_body`

验证：`python -m panshi.tool.git.issue.issue_test` 33 条通过；`ruff check` 两个文件通过；`pip install -e .`（panshi 0.2.68.dev1）后 `labs-git-issue show --index N` 直接输出正文，全程未传 `--host` / `--repo`，也未手工带令牌。
