# #118 构建[zig]:补 build.zig

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T10:45:21+01:00 |
| 关闭 | 2026-11-19T10:45:35+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/118 |

## 正文

## 背景

`build.zig.zon` 已落地，但没有 `build.zig`：`zig build` 直接失败，Zig 用例只能逐个
`zig test <file>` 跑，模块也无法被消费者按名字引用。

## 需求

- 根目录新增 `build.zig`：
  - 暴露模块 `panshi_data`（root `panshi/data/zone.zig`）、`mpr_flag`、`mpr_argparser`、
    `mpr_globmatch`；
  - `zig build test` 跑全部离线用例（mpr 的 5 个 + `panshi/data/zone_test.zig`）；
  - `zig build test-live` 单独跑真实下载用例，默认不执行。
- `build.zig.zon` 的 `paths` 纳入 `build.zig`。
- `AGENTS.md` 的 Zig 用例命令改为 `zig build test`。

## 不在本次范围

- 安装 / 发布产物（`installArtifact`）。
- 把 `region` / `tzif` / `tzdb` 拆成独立对外模块（当前由 `panshi_data` 的根文件带出）。

## 验收

1. `zig build test` 全部通过；`zig build test-live` 通过（需要网络）。
2. `zig fmt --check build.zig` 通过；`zig ast-check build.zig.zon` 通过。
3. `AGENTS.md` 与 `build.zig` 一致。

## 评论（0）
