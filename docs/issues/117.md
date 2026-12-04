# #117 构建[zig]:补 build.zig.zon 骨架

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T10:41:22+01:00 |
| 关闭 | 2026-11-19T10:41:38+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/117 |

## 正文

## 背景

Zig 侧已有 `mpr/**` 与 `panshi/data/**` 的源文件，但没有包清单：`zig fetch`、依赖引用与包哈希
都无从谈起。先补 `build.zig.zon` 骨架，把包身份与纳入哈希的路径定下来。

## 需求

- 根目录新增 `build.zig.zon`：`name = .foundations`、固定 `fingerprint`、`version = "0.0.0"`、
  `minimum_zig_version = "0.17.1"`，`dependencies` 为空。
- `paths` 覆盖 `build.zig.zon`、`mpr`、`panshi/data` 与 `LICENSE`；`build.zig` 尚未落地，不列入。
- `.editorconfig` 的 C++ 与源码扩展名去掉 `.hpp`，`.zon` 归入 Zig 的 4 空格规则；
  `.gitattributes` 为 `*.zon` 加 `text eol=lf`。

## 不在本次范围

- `build.zig` 与可构建目标（Zig 侧目前以 `zig test` 直接跑用例）。
- 版本号与发布流程的联动。

## 验收

1. `zig ast-check build.zig.zon` 通过；`zig fmt --check build.zig.zon` 通过。
2. 仓库内不再有 `.hpp` 配置规则；`*.zon` 行尾归一化生效。
3. 包名与已生成的 fingerprint 对齐 `.foundations`。

## 评论（0）
