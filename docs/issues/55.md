# #55 feat[python]:为 git pr 适配 GitHub 建 PR

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-09T00:06:03+01:00 |
| 关闭 | 2026-11-09T00:12:29+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/55 |

## 正文

`labs-git-pr` 本期只落了 Codeberg，`--host github` / `gitee` 会在分发前抛 `NotImplementedError`。GitHub 的 REST 建 PR 接口成熟稳定，接着把它补上。

## 目标

- 新增 `panshi/tool/git/pr/github.py`：`POST https://api.github.com/repos/{owner}/{repo}/pulls`，`auth="bearer"`（由 `_libs.http.request` 统一提供 GitHub 请求头），令牌键 `GITHUB_TOKEN`。
- 支持 `draft` 字段（`--draft`），Codeberg 传该参数时显式报错而非静默忽略。
- 支持跨 fork 的 `head` 写法 `owner:branch`（按 GitHub 约定原样透传，不做改写）。
- `IMPLEMENTED` 加入 github；`gitee` 继续显式抛未实现，README 与 TODO 更新为「部分落地（缺 gitee 适配器）」。

## 验收

- `pr_test.py` 新增 GitHub 契约用例：请求路径 / `auth="bearer"` / payload 含 `draft` / 响应回显 / 令牌来自配置 / 参数校验 / HTTP 错误映射；CLI 覆盖 `--draft` 在 github 与 codeberg 的行为差异。
- `issue_test` 31 项、`sync_test` 23 项零回归；ruff 与 pyright 全过；`--host github create --dry-run` 冒烟。

## 评论（0）
