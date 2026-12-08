# #177 任务[python]:发行物取消 slab 的 C 扩展模块

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T13:38:40+01:00 |
| 关闭 | 2026-12-08T09:04:55+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/177 |

## 正文

## 背景

`panshi` 的 wheel 目前会编译并带上 `mpr.base.slab_python` 这个 CPython 扩展，sdist 也携带
`slab.c` / `slab.h` / `slab_python.c` 现场编译。这让发行物变成平台相关（`cp313-win_amd64`），
给发版与跨平台安装增加负担。

## 需求

- 发行物（sdist + wheel）只带纯 Python 代码，不再声明或编译 `slab_python` 扩展。
- 保留 C 源码与 `labs/ext/slab` 的本地构建链：源码树里仍可自行编译扩展做基准或开发。
- 发布工具的扩展识别与 `[tool.labs-publish] languages` 能力保留，只取消本仓的声明。

## 不在本次范围

- 删除 `mpr/base/slab_python.c` / `slab.c` / `slab.h` 或 `labs/ext/slab`。
- 给 `slab.py` 补纯 Python 实现；发行物里没有扩展时仍走原来的 ctypes 路径。
- 修改 slab 的 C ABI 与语义。

## 验收

- `python -m build --sdist --wheel` 产出的 wheel 是 `py3-none-any`，不含 `.c` / `.h` / `.pyd`。
- sdist 不含 `setup.py` 与 C 源文件；发布工具第 6 步在无 `languages` 声明时通过。
- 源码树内 `labs/ext/slab` 的本地构建命令仍可用。
- `ruff`、`pyright` 不受影响。

## 评论（1）

### 1. 2026-12-08T09:05:32+01:00 · wangfeng

已验证并关单：`python -m build --wheel --sdist` 产出 `panshi-0.5.3.dev31-py3-none-any.whl`；
wheel 无 `.c` / `.h` / `.pyd` / `.so`，sdist 无 `setup.py` 与 C 源文件；源码树的
`mpr/base/slab_python.c` 与 `labs/ext/slab` 保留，本地编译链不受影响。本次只去掉发行声明。
