# git：托管平台工具

与 git 托管平台打交道的工具，按功能分子目录。

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `issue/` | 工单：新建、维护属性、跨平台同步（Codeberg / Gitee / GitHub） | `labs-git-issue` |

命令行在 `issue/__main__.py`，托管方差异收在各自的 provider 模块里；用法与鉴权见
[issue/README.md](issue/README.md)。
