# #170 任务[tools]:show 与 export 共用一套渲染，属性表补指派与截止

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T07:39:00+01:00 |
| 关闭 | 2026-12-04T07:49:58+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/170 |

## 正文

## 背景

`show` 与 `export` 对同一张单用了两套排版：

- `show` 走 `__main__._print_issue`（缩进属性行、状态带 `state_detail` 如 `closed(已完成)`、标签映射成本体名、评论写 `[1] 时间 作者`）；
- `export` 走 `export.render`（Markdown 属性表、平台标签原样、评论写 `### 1. 时间 · 作者`）。

两者取数已经是同一套（`get_issue` + `comments_of`），渲染却各写一份：字段一改要改两处，谁也不保证同步，
同一张单在终端与归档文件里会呈现两个样子。另外 `_print_issue` 被 `show` / `create` / `edit` / `list`
四个命令共用，靠 `detail` / `body` / `comments` 三个开关切换职责，`show` 只是它的一个组合。

`export` 的属性表还缺 `指派` 与 `截止` 两行，而这两项在 `show` 里是有的 —— 归档记录该有的信息它没有。

## 需求

一句话：渲染只留 `export.render` 一份，`show` 打印的就是归档文件的内容。

- `export.render` 的属性表补 `指派` 与 `截止` 两行（无值写 `—`），行序：状态 / 标签 / 指派 / 截止 / 里程碑 / 创建 / 关闭 / 链接。
- `show` 改为「取工单 + 取全部评论 → 打印 `render` 的结果」，不再走 `_print_issue`。
- `_print_issue` 收回成终端摘要视图（摘要行 + 属性行），删掉 `body` / `comments` 两个参数。

## 不在本次范围

- 不改 `create` / `edit` / `list` 的输出。
- 不改文件名、索引排版与取数路径（`--repo` 透传与评论分页已在前两张单修完）。
- 不做跨托管方的标签映射改造：`render` 里仍写平台标签原值，本体名映射只留在终端摘要行。

## 验收

- `python -m panshi.tool.git.issue.export_test` 通过，新增用例断言属性表含 `指派` 与 `截止` 两行。
- `labs-git-issue show --index <编号>` 的输出与 `docs/issues/<编号>.md` 的内容逐字节一致。
- 两个仓（`quant1x/foundations`、`NextAccounting/source-traceable-accounting`）的 `docs/issues` 全量重导后，
  索引行数与工单数一致，用例与 `ruff` 全过。

## 评论（1）

### 1. 2026-12-04T07:49:56+01:00 · wangfeng

已随 d3d8632、0ef1079 落地：show 直接打印 export.render 的结果并按 UTF-8 字节写出，重定向出的文件与归档文件逐字节一致；属性表补「指派」「截止」，行序为状态/标签/指派/截止/里程碑/创建/关闭/链接；_print_issue 收回终端摘要视图，删掉 body 与 comments 两个参数；_clean 顺带把正文与评论里的 CRLF 归一成 LF。export_test 15 条通过、ruff 通过；docs/issues 170 份记录按新格式重导。
