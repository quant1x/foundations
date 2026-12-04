# #124 重构[mpr]:将 file.py 并入 filesystem.py

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-25T00:16:08+01:00 |
| 关闭 | 2026-11-25T00:35:13+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/124 |

## 正文

## 背景

`mpr/base/file.py` 与 `mpr/base/filesystem.py` 职责重叠：`mkdirs` / `touch` 两份实现里，`filesystem` 版处理了空路径、且 `touch` 用追加模式保留已有内容；`file.env` 走 `os.getenv`，绕开了 `.env` 优先的读取口；`file.homedir` 认 `QUANT1X_HOME` / `GOX_HOME`，与仓库其余位置（`environment.getuser`、`panshi/data/tzdb`）使用的 `filesystem.homedir`（`PANSHI_HOME` / `HOME` / `USERPROFILE` / 临时目录）不一致。`file.py` 只有 `homedir` 仍被 `app.py` / `base.py` / `logger.py` 使用。

## 需求

- 删除 `mpr/base/file.py`，三个调用方改用 `mpr.base.filesystem.homedir()`。
- `mpr/base/_api.py` 的 `mkdirs` / `touch` / `homedir` 导出改指向 `filesystem`，子模块名同步。
- `mpr/base/README.md` 的文件表与示例去掉 `file.py`。
- 不保留 `file.py` 兼容 shim。

## 不在本次范围

- 不改 `filesystem.homedir()` 的优先级；`QUANT1X_HOME` / `GOX_HOME` 不再被识别（仓库其它入口已统一走 `filesystem.homedir()`）。
- 不合并 `app.getuser` 与 `environment.getuser` 这处重复。
- 不改 `base.py` 的配置单例逻辑。

## 验收

- 全仓无 `mpr.base.file` / `from mpr.base import file` 引用。
- `python -m mpr.base.dotenv_test`、`python -m mpr.base.hotreload_test` 通过。
- 改动文件 ruff 与 pyright 无报错；README 与 `_api.py` 不再出现 `file.py`。

## 评论（0）
