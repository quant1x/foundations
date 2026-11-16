# `_libs`：git 托管平台工具的共用层

`issue/` 与 `pr/` 都要用的能力收在这里：HTTP 与鉴权、配置读取、git 仓库与远端推导。
私有包，不是公开 API。

## 依赖方向

`issue/* → _libs/*`、`pr/* → _libs/*`，**单向**。本包不 import `issue` / `pr`
（也不 import 其它功能包），只依赖标准库、`requests` 与 `mpr.base.dotenv`；
功能包之间不互相引用私有模块，避免循环引用。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 只做曝光，re-export 各子模块的公共名字并写 `__all__` |
| `http.py` | `TIMEOUT`、`GitHostError`（含 `CodebergError` 旧名）、`request()`；三种鉴权形态 `header` / `bearer` / `query`，HTTP ≥400 抛错并带响应片段 |
| `config.py` | `setting` / `first_setting` / `require_token`；取值走 `mpr.base.dotenv.env`，`.env` 优先、系统环境变量兜底 |
| `git.py` | `project_root`、`host_of`、`token_env`、`split_repo`、`origin_url` / `origin_host` / `origin_repo`、`current_branch` / `origin_head` |

## 边界

- 只读本地 git 状态（当前分支、远端地址、远端默认分支），不联网；`--dry-run` 不因此退化。
- 不写 `os.environ`；`.env` 的读取与进程内缓存归 `mpr.base.dotenv`；`request()` 不在日志里输出令牌。
- 工单语义的数据模型（`Issue` / `Label` / `Milestone`）留在 `issue/`，不在本包。
