# #95 特性[panshi]:panshi/tool 各命令行统一支持 -V/--version

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T00:12:22+01:00 |
| 关闭 | 2026-11-19T00:44:22+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/95 |

## 正文

## 背景（为什么要有它）

`panshi/tool` 下七个 console script 里只有 `labs-run-module` 支持 `-V` / `--version`，其余六个都没有；
`labs-run-module` 那套取版本逻辑（发行版元数据 → 仓库根 `_version.py` → `git describe`）还是私有副本。

后果：查版本只能 `pip show panshi`，离线拷贝或源码树内跑时连这一步也没有；用户在 issue 里贴日志也无法据此
判断用的是哪版工具。

## 需求（要什么）

1. `[tool.setuptools_scm]` 的 `write_to` 从仓库根 `_version.py` 改为 `panshi/_version.py`，让 setuptools_scm
   生成的文件落在包内 —— 构建后随 wheel / sdist 一起分发，安装前后都能直接 `from ._version import __version__`，
   不必再靠 `importlib.metadata` 与 `git describe` 兜底；
2. `panshi/__init__.py` 导出 `__version__`：直接读 `._version`，文件不存在（未构建过的源码树）时按 `unknown`
   处理，不影响导入；
3. 七个 console script 的**根解析器**都加 `-V` / `--version`（`argparse` 的 `action="version"`），输出
   `<prog> <版本号>` 后以退出码 0 结束；`run_module` 删掉 `_get_version` / `_repo_root`，改用 `__version__`；
4. `python -m panshi.tool.license.audit.fetch`（人工补录下载器）同样加 `-V` / `--version`；
5. 只用标准库，不新增依赖、不引 GitPython。

## 不在本次范围

- 不改各工具的业务参数、子命令结构与既有退出码；
- 子命令不单独认 `--version`（与 `--repo` / `--host` 同级，只有根解析器认）；
- 不给 `python -m panshi.tool`（只打印子包索引、没有参数解析器）加 `--version`；
- 不对等实现 Rust / Go / C++ / Zig 侧的版本输出（本仓命令行为 Python 独占）；
- 不改 `mpr/base/version.py`（那是打包期从 git tag 取版本用的，与运行时 `__version__` 无关）。

## 验收（怎么算做完）

- `panshi/_version.py` 由构建生成且在 wheel 内（`pip wheel` 后检查 wheel 条目）；
- 新增 `panshi/tool/version_test.py` 并 `python -m panshi.tool.version_test` 通过：覆盖七个入口 +
  `audit.fetch` 的 `-V` 输出（命令名 + 版本号，退出码 0）与 `--version` 等值；
- 八个入口实跑 `-V` 逐条核对输出；
- `ruff check` / `pyright` 零报错，既有用例（audit / header / vscode_sync / vendored）通过；
- `panshi/tool/README.md` 的「调用」一节写明所有 `labs-*` 入口都支持 `-V` / `--version`。

## 评论（1）

### 1. 2026-11-19T00:44:12+01:00 · wangfeng

已随 6d2672f 落地：setuptools_scm write_to 改为 panshi/_version.py，panshi 包导出 __version__；七个 console script 与 audit.fetch 均支持 -V/--version，run_module 删除私有取版本逻辑。验证：version_test 4 项通过，wheel 内含 panshi/_version.py，ruff/pyright 零报错。
