# #17 任务[scripts]:把 PyPI 发布脚本收进 scripts/ 并去掉单仓库假设

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-30T08:15:03+01:00 |
| 关闭 | 2026-10-30T08:16:10+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/17 |

## 正文

## 背景

PyPI 发布脚本现在只存在于 `mopr/publish.ps1`，每开一个新 Python 仓库就要复制一份、再按仓库情况
改路径与清理逻辑。它本身已经能做到"装依赖 → 构建 → 传 twine"，通用的部分远多于个例。

## 需求

把脚本收进本仓 `scripts/publish.ps1`，并去掉对单一仓库的假设：

- 仓库根不再假定为脚本所在目录：脚本放在 `<repo>/scripts/` 下时取父目录，支持 `-Root` 显式指定；
- 项目名从该根的 `pyproject.toml` 读，读不到再退回目录名；
- 构建残留（`dist/`、`*.egg-info`、`build/` 下 setuptools 自己的子目录）按需清理，不碰别的工具
  的构建目录（如 CMake 的 `build/`）；
- 缺 `build` / `twine` 时自动用运行脚本的解释器装，pip 先自升级；上传走 `python -m twine`；
- 版本已存在 PyPI 时默认拒绝，`-AllowExisting` 放行。

## 不在本次范围

- 不引入 GitHub Actions / Codeberg CI 的发布流水线；
- 不改 `mopr/publish.ps1`（那边继续用自己的副本）；
- 不做多包/多项目批量发布。

## 验收

- `scripts/publish.ps1 -Help` 正常输出、退出码 0；
- 语法解析无错误（`[System.Management.Automation.Language.Parser]::ParseFile`）；
- 在本仓根下能把项目名解析为 `panshi`（`pyproject.toml` 的 `[project] name`）；
- 脚本内不含 `mopr` / `CMake` 之类单仓库字样。

## 实现补充

同一套逻辑已收成 panshi 的工具 `labs-tools-publish`（`panshi/tools/publish`）：一处实现、
两个平台共用，也能被别的 Python 代码 import。`scripts/publish.ps1` / `publish.sh` 保留给
没装 panshi 的环境，行为与之对齐（`--root` / `--skip-clean` / `--no-rich` / `--allow-existing`）。
工具额外提供 `--dry-run`（只解析项目根与项目名）与标准退出码：0 成功、1 失败、2 版本已存在。

## 评论（1）

### 1. 2026-10-30T08:16:08+01:00 · wangfeng

已随 7001ebd 落地：新增 labs-tools-publish（panshi/tools/publish），scripts/publish.ps1 / publish.sh 一并通用化并保留给未装 panshi 的环境。
