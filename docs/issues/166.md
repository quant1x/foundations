# #166 文档[repo]:工单记录落 docs/issues 并新增 export 子命令

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T04:02:47+01:00 |
| 关闭 | 2026-12-04T04:10:07+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/166 |

## 正文

## 背景

工单只存在于 Codeberg：正文与评论无法离线查阅，也不随代码一起评审；仓库里只有提交信息里的
工单号。另一方面，`temp/` 的定位是垃圾站，测试脚本、一次性复现与非工程产出物都在那里 ——
工单是工程记录，不该和它们混在一处。

## 需求

- 工单记录进 `docs/issues/`：一张单一个 Markdown 文件，包含属性、正文与**全部评论**。
- 新增 `labs-git-issue export` 子命令：`--index` 导单张，省略即全量，并刷新
  `docs/issues/README.md` 的索引；导出幂等。
- 从 #1 起全量补齐历史工单，内容完整（正文 + 评论）。
- 规范同步：CONTRIBUTING §8.1 要求收尾导出并同批提交，§3.5 划清 `temp/` 与 `docs/issues/` 的
  边界；AGENTS 的命令表与自检项同步。

## 不在本次范围

- 不修改托管方上的工单内容，也不做双向同步；文件是导出物，改了会被下次导出覆盖。
- 不迁移评论作者、时间之外的元数据（表情、编辑历史）。
- 不引入新的托管方适配层。

## 验收

- `docs/issues/` 下 #1–#165 全部有文件，`README.md` 索引齐全。
- 连续跑两次全量导出，文件字节一致。
- `python -m panshi.tool.git.issue.export_test` 通过；`python -m panshi.tool.git.issue export
  --index N` 能单独刷新一张并更新索引。
- CONTRIBUTING / AGENTS / docs/README 的表述与新流程一致。

## 评论（1）

### 1. 2026-12-04T04:10:04+01:00 · wangfeng

已随 3ff68be 落地：#1–#166 全量导出到 docs/issues（含正文与评论），新增 export 子命令与幂等索引刷新；export_test 7 条通过，全量导出连跑两次字节一致。
