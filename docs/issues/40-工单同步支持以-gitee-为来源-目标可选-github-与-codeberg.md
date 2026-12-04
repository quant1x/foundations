# #40 特性[panshi]:工单同步支持以 Gitee 为来源、目标可选 GitHub 与 Codeberg

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-02T10:49:36+01:00 |
| 关闭 | 2026-11-02T10:55:06+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/40 |

## 正文

## 背景

`labs-git-issue sync` 现在只能把 **Codeberg** 对齐到 **GitHub**：来源被 `_cmd_sync` 写死成 codeberg，
目标写死成 github，幂等标记也固定成 `codeberg-issue:`。而历史需求大量沉淀在 Gitee 上（`quant1x/su-zhen-erp`），
需要把这些单搬到 GitHub 与 Codeberg 两处。

## 需求

- 来源可选 `codeberg` / `gitee`（即 `--host`），目标可选 `github` / `codeberg`（`--target-host`）；
- 幂等语义不变：重复运行只更新变更字段、只追加未同步评论，不重复建单；
- 已有 Codeberg → GitHub 的镜像必须继续被识别（旧的 `codeberg-issue:` / `codeberg-comment:` 标记不能作废）。

## 实现要点

- Gitee 单号是字符串（`IKIBXQ`），内部 `id` 才是数字：标记与去重要按字符串处理，排序按内部 ID；
- `gitee.py` 缺 `list_issues` 的分页、`list_comments` 整个没有、`list_milestones` 没有分页、
  `_issue_of` 没填 `issue_id`，同步按页调用会直接 TypeError；
- `codeberg.create_issue` 缺 `require_type`，写"历史上没有类别标签的单"时会失败；
- 标签与状态按"来源表 → 本体 → 目标表"翻译；Gitee 靠工作项状态关单、可能没有结案标签，
  目标端需要补上推导出的状态标签，否则违反"关闭必须说明状态"的自校验；
- 跨平台指派用户名通常不存在，提供 `--skip-assignees`；另给 `--limit N` 供试跑。

## 不在本次范围

- 不下载/转存正文里的图片与附件，只保留原链接；
- 不做一次同步到两个目标（跑两遍即可），不做反向删除/关闭传播。

## 验收

- `python -m panshi.tool.git.issue.sync_test`、`python -m panshi.tool.git.issue.issue_test` 全绿；
- `--host gitee sync --target-host codeberg --limit 3` 能建出 3 张单，正文/状态/标签/评论正确；
  重跑一次 `created=0`、`unchanged=3`；
- 旧 `codeberg-issue:` 标记仍被识别为已同步。

## 评论（0）
