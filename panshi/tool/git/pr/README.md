# Git PR 工具

在 git 托管平台新建 Pull Request / 合并请求，命令行 `labs-git-pr`。本期只做 Codeberg（Gitea）
的 `create`，不引第三方 SDK，直接调平台原生 REST。

**支持状态**：部分落地（缺 github / gitee 适配器）。`--host` 列出三家，但只有 `codeberg` 可用，
其余两家在分发前抛 `NotImplementedError`，不静默降级。

## 目录

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 功能说明 |
| `__main__.py` | 参数解析、`--host` 分发、打印 |
| `codeberg.py` | Codeberg provider：`POST /repos/{owner}/{repo}/pulls` |
| `pr_test.py` | 离线契约用例 |
| `README.md` | 本文件 |

HTTP / 鉴权、配置读取、git 仓库与远端推导都在 [`panshi.tool.git._libs`](../_libs/README.md)；
本包不另写一份，也不引用 `issue/` 的私有模块。

## 调用

```bash
labs-git-pr create --title "把 0.2.x 合回 master"
labs-git-pr create --title "..." --head 0.2.x --base master --body-file body.md
labs-git-pr create --title "..." --dry-run
```

源码树内等价写法：`python -m panshi.tool.git.pr`。

| 参数 | 说明 |
| --- | --- |
| `--title` | 必填，PR 标题，不能是空白 |
| `--head` | 源分支；缺省取 `git symbolic-ref --short HEAD`（当前分支） |
| `--base` | 目标分支；缺省读本地 `refs/remotes/origin/HEAD` |
| `--body` / `--body-file` | 正文；`--body-file` 优先，按 UTF-8 读 |
| `--repo` | `owner/name`；缺省依次取参数、`<HOST>_REPO`、当前仓库 origin、内置默认值 |
| `--host` | `codeberg` / `gitee` / `github`；缺省取 origin 远端域名第一段，再退回 codeberg |
| `--dry-run` | 只打印报文，不发请求，也不需要令牌 |

`--head` / `--base` 都在本地推导，不联网；detached HEAD、本地没有 `refs/remotes/origin/HEAD`、
源分支与目标分支相同、标题为空，一律显式报错。

## 鉴权

令牌键按仓库地址域名第一段推出：`codeberg.org` → `CODEBERG_TOKEN`。取值顺序由
`panshi.mpr.base.dotenv` 定义：`.env` 优先、同名环境变量只作临时覆盖。`.env` 从工作目录
向上按路径最短优先查找，值取字面量，`${NAME}` / `$NAME` 不展开。生成与吊销步骤见
[issue/README.md](../issue/README.md) §七。

## 边界

- **不自动 `git push`**：建 PR 前请自行确认源分支已推送到远端，工具只打印提示。
- **不做 `list` / `show` / 合并 / 关闭**：本期只有 `create`。
- **不重试、不批量**：一次一个请求，失败把状态码与响应片段原样抛出 `GitHostError`。
- **令牌不进日志**：只在请求头里拼，输出只回显编号、链接、状态与两端分支。

## TODO

- github / gitee 适配器：缺各自的 `create_pr` 实现与字段差异（GitHub 有 `draft`，Gitee 用
  `access_token` 表单参数）。落地条件：确认两家的建 PR 报文与鉴权形态，补 provider 与用例。
- `--draft`：等接 GitHub 时一并定字段口径。

## 相关

- [`_libs`](../_libs/README.md)：共用层与依赖方向约定
- [`issue`](../issue/README.md)：工单工具，标签与鉴权口径同源
- [CONTRIBUTING.md §8](../../../../CONTRIBUTING.md)：先建单再动手
