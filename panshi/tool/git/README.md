# git：托管平台工具

与 git 托管平台打交道的工具，按功能分子目录。

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `issue/` | 工单：新建、维护属性、跨平台同步（Codeberg / Gitee / GitHub） | `labs-git-issue` |
| `pr/` | Pull Request：新建（Codeberg / GitHub；Gitee 未落地） | `labs-git-pr` |
| `_libs/` | 共用层：HTTP 与鉴权、配置读取、git 仓库与远端推导 | —（内部包） |

功能包的命令行在各自的 `__main__.py`，托管方差异收在各自的 provider 模块里；用法与鉴权见
[issue/README.md](issue/README.md)、[pr/README.md](pr/README.md)，共用层的依赖方向见
[_libs/README.md](_libs/README.md)。
