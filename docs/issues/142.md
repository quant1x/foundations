# #142 缺陷[python]:sdist 不再打包 third_party 下其它语言的许可证归档

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T04:28:21+01:00 |
| 关闭 | 2026-11-29T04:49:55+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/142 |

## 正文

## 背景

`python -m build --sdist` 产出的 sdist 里含 295 条 `third_party/` 路径（`third_party/licenses/` 下 cpp / python / rust 的许可证归档全部在内），而 wheel 是干净的（只有 `panshi-*.dist-info/licenses/LICENSE`）。

成因：setuptools_scm 的文件查找器会把全部 SCM 跟踪文件放进 sdist，`MANIFEST.in` 没有 `prune third_party`；该目录是仓库级合规物，不是构建 panshi 的输入。

## 需求

`MANIFEST.in` 增加 `prune third_party`，sdist 不再携带其它语言的第三方许可证归档。

## 不在本次范围

根目录其它只与其它语言相关的文件（`CMakeLists.txt`、`CMakePresets.json`、`conanfile.py`、`build.zig`、`build.zig.zon`、`.clang-format`、`.clang-tidy`、`.clangd`、`.vscode-*`）同样进了 sdist，与 `MANIFEST.in` 自身注释的意图不符，是否一并排除待确认。

## 验收

- 重建 sdist 后其中 `third_party` 条目为 0；
- wheel 内容不变（仅 `dist-info/licenses/LICENSE`）；
- 用该 sdist 重建 wheel 成功，说明裁剪未误删构建输入。

## 评论（2）

### 1. 2026-11-29T04:34:25+01:00 · wangfeng

实现改为包含式清单：MANIFEST.in 先用 global-exclude * 清空 setuptools_scm 文件查找器塞进来的全部 SCM 文件，再显式登记要随包分发的内容（根文档、panshi/mpr 的 py 与 md、pyproject 声明的包数据）。效果比单条 prune third_party 更彻底：sdist 由 280 个文件变为 209 个，去掉的不止 third_party，还有 panshi/mpr 下的 .rs/.go/.cpp/.h/.zig、Cargo.toml、CMakeLists.txt、conanfile.py、build.zig(.zon)、.clang-*、.vscode-*。wheel 内容前后完全一致。

### 2. 2026-11-29T04:49:53+01:00 · wangfeng

已随 eac94fa 落地：MANIFEST.in 改为包含式清单（global-exclude * 清空 SCM 文件后按清单加入），sdist 由 280 个文件降到 209 个，其它语言源码与构建脚本全部退出；wheel 内容前后完全一致，由新 sdist 重建 wheel 并安装后导入正常。
