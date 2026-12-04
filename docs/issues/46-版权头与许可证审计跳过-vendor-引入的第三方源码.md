# #46 fix[python]:版权头与许可证审计跳过 vendor 引入的第三方源码

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T01:00:10+01:00 |
| 关闭 | 2026-11-08T15:17:37+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/46 |

## 正文

以 vendor 方式引入的第三方源码（submodule、整仓 clone、`third_party/`、`vendor/` 这类目录）版权归上游，本仓不应改写其头部；`license_audit` 也不应把它们的 import 当成本仓未声明的依赖。

## 现状

- `license_header` 遍历仓库时只按目录名剪枝构建产物与虚拟环境，vendor 目录照常处理：写头会把上游版权行替换成 `Copyright (C) <year> <holder>` + 本方 SPDX，`--check` 也会把它们列为缺失头部。
- `license_audit` 的 python / java 源码扫描用 `rglob`，vendor 目录里的 import 会被算进「未声明第三方依赖」。

## 目标

- 两条零配置的约定同时作用于两个工具：
  1. 目录名为 `third_party` / `3rdparty` / `vendor` / `vendored` / `external` / `extern`（连字符、下划线、大小写变体都算）；
  2. 目录内含 `.git`（submodule 的指针文件或整仓 clone）。
- 命中即整枝跳过：不写头、不参与 `--check`、不做 import 交叉核对；显式点名的文件仍照常处理。

## 验收

- `python -m panshi.tool.vendored_test` 通过（目录判定 + 两处遍历剪枝）。
- 在含 `third_party/` 的工程里 `labs-license-header --dry-run` 只列出本仓源码。
- `license_header` / `license_audit` / `tool` 的 README 与实现一致。

## 评论（1）

### 1. 2026-11-08T01:06:30+01:00 · wangfeng

追加两项遍历排除 (35d9d28):

- docs: 不论在哪一级目录都不写头、不参与 --check —— 里面常是外部原文与资料;
- temp: 同上 —— 仓库垃圾站, 内容不入库;
- 强制: 显式点名的文件或目录照常处理, 排除只作用于自动遍历。

本仓 --check 由 129 项降到 11 项, 余下为本仓真缺头的源码。
