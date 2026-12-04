# #51 feat[python]:工单令牌按仓库域名推导并默认读项目 .env

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T04:18:45+01:00 |
| 关闭 | 2026-11-08T15:18:00+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/51 |

## 正文

labs-git-issue 的令牌键名原先在三个 provider 里各写一份硬编码清单, `.env` 定位按模块文件往上找(装到 site-packages 后找不到当前项目), `--host` 缺省写死 codeberg。

## 约定

- 令牌默认取**当前项目根 `.env`**(同名环境变量可覆盖), 从当前工作目录往上找第一个带 `.git` / `pyproject.toml` 的目录;
- 键名 = 仓库地址域名第一段大写 + `_TOKEN`: `codeberg.org` → `CODEBERG_TOKEN`, `github.com` → `GITHUB_TOKEN`, `gitee.com` → `GITEE_TOKEN`; `x.y` / `x.y.z` 只取 `x`;
- host 的来源: 未给 `--host` 时取 `git remote get-url origin` 域名的第一段; 不在支持列表内退回 codeberg, 也可由 `--host` / `LABS_GIT_HOST` 显式指定。

## 实现

- `_base.py`: 新增 `host_of()` (https / ssh:// / scp 风格地址都能取域名首段)、`token_env()`、`origin_host()`; `project_root()` 改为按 cwd 定位;
- 三个 provider 各自从站点域名推出规范键名, `GH_TOKEN` / `LABS_GIT_TOKEN` 保留为低优先级别名;
- `__main__.py`: `--host` 缺省按 origin 推导;
- 用例: `issue_test.py` 新增 TokenConfigTest (域名解析、键名、.env 读取、项目根定位、CLI 默认 host);
- 文档: issue/README.md 的支持矩阵与 §七 鉴权同步。

## 验收

- `python -m ruff check .`、`python -m pyright` 全过; `issue_test` 27 项、`sync_test` 23 项通过;
- 本仓实测: origin → codeberg, 三个规范键名均能从项目 `.env` 读到; `create --dry-run` 默认 host 为 codeberg。

## 评论（2）

### 1. 2026-11-08T04:48:52+01:00 · wangfeng

按约定收口: 不保留别名。

- gitee / github 去掉 `GH_TOKEN` 与 `LABS_GIT_TOKEN`, `TOKEN_ENVS` 收为单一 `TOKEN_ENV`(与 codeberg 一致);
- 只设别名时按「缺少访问令牌」报错, 用例已覆盖;
- 文档不再提别名。

### 2. 2026-11-08T09:50:06+01:00 · wangfeng

仓库键一并收口, `LABS_` 前缀不再出现在工具里(通用工具不该带产品前缀)。

- gitee / github 收为单一 `REPO_ENV`(`GITEE_REPO` / `GITHUB_REPO`), codeberg 也显式定义 `REPO_ENV`;
- codeberg 去掉 `_host()` / `HOSTS` / `DEFAULT_HOST` 与 `LABS_GIT_HOST`, API 根改常量(模块只服务 codeberg);
- `__main__` 的 `--host` 只按参数或 origin 远端推导, 不再写 `os.environ` 旁路。
