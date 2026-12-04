# #167 缺陷[tools]:show 不打印工单评论

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T04:19:04+01:00 |
| 关闭 | 2026-12-04T04:20:32+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/167 |

## 正文

## 背景

`labs-git-issue show` 的帮助写的是「看单张工单的全部字段」，但实际只打印属性与正文，**评论一条都不带**：
导出的 `docs/issues/<编号>.md` 里有评论，同一条工单在 `show` 里却看不到，排障时得开网页。

## 需求

- `show` 在正文之后打印全部评论：序号、创建时间、作者、正文。
- 格式化与导出文件保持一致（`## 评论（N）` 之后按时间排序，逐条带时间与作者）。
- 没有评论时不留空段。

## 不在本次范围

- 不改评论的抓取与分页策略（复用 `export.comments_of`，已带 id 去重与 429 退避）。
- `list` 不打印评论。

## 验收

- `show` 对带评论的单（如 #166）能完整看到评论内容。
- `issue_test` 新增用例覆盖「有评论」「无评论」两种情况。
- `python -m panshi.tool.git.issue.issue_test` 与 `export_test` 全绿。

## 评论（1）

### 1. 2026-12-04T04:20:30+01:00 · wangfeng

已随 1045557 落地：show 在正文后打印 评论（N），逐条带时间/作者/正文；export 的 comments_of/author_of 公开复用；issue_test 37 条、export_test 7 条通过。
