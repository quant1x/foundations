# #121 特性[panshi]:license-header 支持 Zig 源码

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-23T01:05:38+01:00 |
| 关闭 | 2026-11-23T01:39:49+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/121 |

## 正文

## 背景（为什么要有它）

`labs-license-header` 的处理器注册表里没有 Zig：`SUPPORTED_EXTENSIONS` 只覆盖 Python / C++ /
Rust / Go / Java / JavaScript / TypeScript / HTML / CSS / Vue。实测加 Zig 源码前后 `--check`
统计的文件数都是 1123，说明 `.zig` 整类文件既不被写头也不被检查，仓库里的 Zig 头部只能靠手工
补齐，`--check` 对它形同虚设。

## 需求（要什么）

让 `labs-license-header` 把 `.zig` 纳入写头与 `--check`：

- 新增 Zig 处理器，注释符 `//`，头部为两行行注释（版权行 + SPDX 行），与 Rust / Go 同构；
- Zig 的 `//!` 容器级文档注释、`const` 声明不是需前置的特殊行，头部照常置顶，旧头部仍按
  「紧邻连续注释段 + 空行分段」识别替换；
- 遍历时跳过 Zig 构建缓存与产物目录（`.zig-cache`、`zig-out`），否则会把生成的
  `dependencies.zig` 当源码写头；
- 文档同批更新：`panshi/tool/license/header/README.md`、`handlers/README.md` 的语言表与目录结构。

## 不在本次范围

- 不改动现有 Zig 源文件的头部内容（只补缺失的，不改既有的）；
- 不做 `license.audit` 的 Zig 依赖识别（那是另一套按包管理器读清单的逻辑）；
- 不改 `.gitignore`。

## 验收（怎么算做完）

- `labs-license-header --check` 覆盖的文件数比改动前多出仓库内全部 `.zig` 文件数，且全部通过；
- 新增用例：Zig 文件写头后头部位于 `//!` 文档注释与 `const` 声明之上，重复执行幂等；
- `.zig-cache` / `zig-out` 下的 `.zig` 不进入遍历结果；
- `python -m panshi.tool.license.header --check` 全仓通过。

## 评论（1）

### 1. 2026-11-23T01:39:45+01:00 · wangfeng

已随 bd9e585 落地：新增 ZigHandler（`.zig`，注释符 `//`），扩展名表注册；遍历剪枝增加 `.zig-cache` / `zig-out`；文档与用例同批。验证：`python -m panshi.tool.license.header --check` 由 294 增至 314 个文件全部通过，`header_test` 17 项通过，`zig build test` 通过。
