# #54 feat[python]:新增 git pr 功能, 先落 Codeberg 建 PR

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T23:50:08+01:00 |
| 关闭 | 2026-11-09T00:01:38+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/54 |

## 正文

`git push` 后 Codeberg 会提示可为 `0.2.x → master` 创建 PR，但本仓没有建 PR 的实现，只能上网页操作。

## 目标

在 `panshi/tool/git/` 下新增 `pr` 功能，与 `issue` 并列；CLI 名 `labs-git-pr`，沿用 domain(labs)-module(git)-feature 分层。本期只交付 Codeberg，GitHub / Gitee 随后接。

## 实现

- 新建 `panshi/tool/git/_libs/`：把 `issue` 与 `pr` 都用的通用能力（HTTP/鉴权、配置读取、git 仓库与远端推导、当前分支与默认分支）收进中立的私有包，依赖方向单向为 `issue/* → _libs/*`、`pr/* → _libs/*`，`_libs` 不反向引用功能包，避免循环引用。`issue/_base.py` 改为门面再导出，保留三个工单数据模型，现有 import 不动。
- 新建 `panshi/tool/git/pr/`：只做 `create` 子命令。`POST /repos/{owner}/{repo}/pulls`；`--head` 缺省取当前分支，`--base` 缺省读本地 `refs/remotes/origin/HEAD`（不联网），`--repo` 缺省从 origin 推导；`--title` 必填，`--body` / `--body-file`，`--dry-run` 打印报文不发请求。
- github / gitee 在 `--host` 中保留，但调用时显式抛 `NotImplementedError`，README 与 TODO 记「部分落地（缺 github/gitee 适配器）」。
- 边界：不自动 `git push`、不做 list/show、不重试不批量、令牌不进日志。

## 验收

- `python -m panshi.tool.git.pr.pr_test` 离线契约用例全过（请求路径/payload/鉴权、dry-run 零请求、head/base 推导与失败分支、未实现 host 抛错、HTTP 错误映射）；
- `issue_test` 31 项、`sync_test` 23 项零回归；ruff 与 pyright 全过；
- `labs-git-pr --help`、`create --dry-run` 冒烟通过。

## 评论（0）
