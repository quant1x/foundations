# #56 feat[python]:为 git pr 适配 Gitee 建 PR

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-09T00:20:47+01:00 |
| 关闭 | 2026-11-09T00:26:32+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/56 |

## 正文

`labs-git-pr` 已落 Codeberg 与 GitHub，`--host gitee` 仍在分发前抛 `NotImplementedError`。接着把 Gitee 补上，三家就齐了。

## 目标

- 新增 `panshi/tool/git/pr/gitee.py`：`POST https://gitee.com/api/v5/repos/{owner}/{repo}/pulls`，`auth="query"`（`access_token` 走表单，由 `_libs.http.request` 注入），令牌键 `GITEE_TOKEN`。
- Gitee 无草稿 PR 字段，传 `--draft` 时显式报错；`head` 跨 fork 的 `owner:branch` 写法原样透传。
- `IMPLEMENTED` 加入 gitee；README 支持矩阵与 TODO、索引表、`pyproject.toml` 注释同步为三家已实现。

## 验收

- `pr_test.py` 新增 Gitee 契约用例：请求路径 / `auth="query"` / 表单报文含 `access_token` 且不含 `draft` / 响应回显 / 令牌来自配置 / 参数校验 / HTTP 错误映射；CLI 覆盖 gitee 干跑与 `--draft` 报错。
- `issue_test` 31 项、`sync_test` 23 项零回归；ruff 与 pyright 全过；`--host gitee create --dry-run` 冒烟。

## 评论（0）
