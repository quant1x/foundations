# #161 任务[tools]:完善 labs-git-issue 帮助中的默认值说明

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-01T08:06:45+01:00 |
| 关闭 | 2026-12-01T08:29:06+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/161 |

## 正文

## 背景（为什么要有它）

`labs-git-issue --help` 只写“缺省取 origin”，没有说明令牌从哪里读、`--host` / `--repo` 的完整默认链；agent 在多个项目里使用时反复找 token、纠结 `--host` / `--repo` 怎么传，实际上三者都有默认解析方式。

## 需求（要什么）

- 顶层 `--help` 末尾列出 host / repo / token 的默认值链，并明确“通常不用传 --host / --repo”。
- `--repo` / `--host` 的帮助写清默认来源；`--host` / `--repo` 标注为全局参数，必须写在子命令之前。
- 每个子命令的帮助也提示全局参数位置。
- README 增加“默认值一览”，修正 `.env` 查找描述（项目根 `.env` 与 `~/.env` 合并，项目根覆盖同名键，之后才读环境变量）。
- 令牌缺失报错写清 `.env` 位置与键名。
- 同步修正 `labs-git-pr` 的同类帮助与 README 中的 `.env` 描述。

## 不在本次范围

- 不新增 `--token` 参数；令牌仍只从 `.env` / 环境变量读取。
- 不改配置优先级与 provider 解析逻辑。

## 验收（怎么算做完）

- `labs-git-issue --help` 含 `CODEBERG_TOKEN` / `GITEE_TOKEN` / `GITHUB_TOKEN`、`CODEBERG_REPO` / `GITEE_REPO` / `GITHUB_REPO`、`~/.env` 与“全局参数”。
- `labs-git-issue list --help` 提示 `--host` / `--repo` 写在子命令之前。
- `issue_test` / `pr_test` 通过；新增帮助内容与“全局参数位置”的用例。

## 评论（1）

### 1. 2026-12-01T08:28:54+01:00 · wangfeng

已随 0911142 落地：`labs-git-issue --help` 与各子命令帮助列出 host/repo/token 默认链，README 增加默认值一览并修正 .env 查找顺序，`labs-git-pr` 同类说明同步修正。`issue_test` / `pr_test` / `version_test` 通过。
