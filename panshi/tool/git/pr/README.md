# Git PR 工具

在 git 托管平台新建 Pull Request / 合并请求，命令行 `labs-git-pr`。只做 `create`，
不引第三方 SDK，直接调平台原生 REST。

**支持状态**：部分落地（缺 gitee 适配器）。`--host` 列出三家，`codeberg` / `github` 可用，
`gitee` 在分发前抛 `NotImplementedError`，不静默降级。

| host | 状态 | 令牌键 | 端点与差异 |
| --- | --- | --- | --- |
| `codeberg` | 已实现 | `CODEBERG_TOKEN` | `POST /api/v1/repos/{owner}/{repo}/pulls`；`Authorization: token`，无草稿字段 |
| `github` | 已实现 | `GITHUB_TOKEN` | `POST https://api.github.com/repos/{owner}/{repo}/pulls`；`Bearer`，支持 `draft`，`head` 可写 `owner:branch` |
| `gitee` | 未落地 | `GITEE_TOKEN` | v5 API，`access_token` 表单参数 |

## 目录

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 功能说明 |
| `__main__.py` | 参数解析、`--host` 分发、打印 |
| `codeberg.py` | Codeberg provider |
| `github.py` | GitHub provider |
| `_common.py` | 两个 provider 共用的参数校验与响应回显 |
| `pr_test.py` | 离线契约用例 |
| `README.md` | 本文件 |

HTTP / 鉴权、配置读取、git 仓库与远端推导都在 [`panshi.tool.git._libs`](../_libs/README.md)；
本包不另写一份，也不引用 `issue/` 的私有模块。

## 调用

```bash
labs-git-pr create --title "把 0.2.x 合回 master"
labs-git-pr create --title "..." --head 0.2.x --base master --body-file body.md
labs-git-pr --host github create --title "..." --draft
labs-git-pr create --title "..." --dry-run
```

源码树内等价写法：`python -m panshi.tool.git.pr`。

| 参数 | 说明 |
| --- | --- |
| `--title` | 必填，PR 标题，不能是空白 |
| `--head` | 源分支；缺省取 `git symbolic-ref --short HEAD`（当前分支）。GitHub 跨 fork 可写 `owner:branch`，原样透传 |
| `--base` | 目标分支；缺省读本地 `refs/remotes/origin/HEAD` |
| `--body` / `--body-file` | 正文；`--body-file` 优先，按 UTF-8 读 |
| `--draft` | 草稿 PR，仅 GitHub 支持；Codeberg 传该参数会显式报错 |
| `--repo` | `owner/name`；缺省依次取参数、`<HOST>_REPO`、当前仓库 origin、内置默认值 |
| `--host` | `codeberg` / `github` / `gitee`；缺省取 origin 远端域名第一段，再退回 codeberg |
| `--dry-run` | 只打印报文，不发请求，也不需要令牌 |

`--head` / `--base` 都在本地推导，不联网；detached HEAD、本地没有 `refs/remotes/origin/HEAD`、
源分支与目标分支相同、标题为空，一律显式报错。

## 鉴权

令牌键按站点域名第一段推出：`codeberg.org` → `CODEBERG_TOKEN`、`github.com` → `GITHUB_TOKEN`。
取值顺序由 `panshi.mpr.base.dotenv` 定义：`.env` 优先、同名环境变量只作临时覆盖。`.env`
从工作目录向上按路径最短优先查找，值取字面量，`${NAME}` / `$NAME` 不展开。生成与吊销步骤见
[issue/README.md](../issue/README.md) §七。

## 边界

- **不自动 `git push`**：建 PR 前请自行确认源分支已推送到远端，工具只打印提示。
- **不做 `list` / `show` / 合并 / 关闭**：只有 `create`。
- **不重试、不批量**：一次一个请求，失败把状态码与响应片段原样抛出 `GitHostError`。
- **令牌不进日志**：只在请求头里拼，输出只回显编号、链接、状态、两端分支（GitHub 另有草稿标记）。

## TODO

- gitee 适配器：缺 `create_pr` 实现（v5 API 用 `access_token` 表单参数，字段与另外两家不同）。
  落地条件：确认建 PR 报文与鉴权形态，补 provider 与用例。

## 相关

- [`_libs`](../_libs/README.md)：共用层与依赖方向约定
- [`issue`](../issue/README.md)：工单工具，标签与鉴权口径同源
- [CONTRIBUTING.md §8](../../../../CONTRIBUTING.md)：先建单再动手
