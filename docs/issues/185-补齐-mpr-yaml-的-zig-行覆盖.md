# #185 特性[mpr]:补齐 mpr.yaml 的 Zig 行覆盖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T08:44:16+01:00 |
| 关闭 | 2026-12-07T08:44:26+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/185 |

## 正文

# 背景

`mpr.yaml` 的 Python / Rust / C++ / Go 行覆盖都已到 100%，Zig 侧此前只跑 `zig build test`，
`yaml.md` 里写的是「Zig 无可用插桩，不做覆盖统计」。实测 kcov 走 DWARF、不需要插桩，在 WSL /
Linux 上可以直接测 Zig；首次测得 `yaml.zig` 860 / 933 行（92.18%），缺口集中在错误路径、
转义表与少量格式化分支。

# 需求

- 用 kcov 在 Linux 目标上建立 Zig 行覆盖基线，命令写入 `yaml.md` §4.2。
- 补 Zig 用例覆盖 CRLF / CR / BOM、流式与键的单双引号、转义全表、空集合写出、序列项注释、
  多行裸标量、块标量空行、浮点格式与分配失败等路径。
- 清理 `unquoteSingle` / `unquoteDouble` / `scalarFromText` 的 `?*Parser` 空回退：所有调用点
  都传非空 `*Parser`，`parserAllocator` 的 page_allocator 分支不可达。

# 不在本次范围

- 不改任何语言的解析 / 格式化语义；仓内 201 个 YAML 的格式化文本保持逐字节一致。
- 不要求 Windows 原生 kcov；覆盖率在 WSL / Linux 目标上采集，Windows 仍跑 `zig build test`。
- 不引入 `zig-cov` 等外部依赖。

# 验收

- `kcov --include-pattern=mpr/yaml/yaml.zig`：行覆盖 922 / 922（100%）。
- `zig build test`、`zig fmt --check mpr/yaml/yaml.zig mpr/yaml/yaml_test.zig` 通过。
- `yaml.md` §1 / §4.1 / §4.2 与 `README.md` 的 Zig 用例数、覆盖率、命令一致。

## 评论（2）

### 1. 2026-12-07T08:44:23+01:00 · wangfeng

已落地：Zig 用例 13 → 18 组，kcov 行覆盖 922 / 922（100）。新增 CRLF / CR / BOM、流式与键的单双引号、转义全表、空集合写出、序列项注释、多行裸标量、块标量空行、浮点格式与分配失败等用例；把 unquoteSingle / unquoteDouble / scalarFromText 收紧为非空 *Parser，删除 parserAllocator 的空回退。zig build test、zig fmt --check 通过；覆盖率在 WSL / Linux 目标上用 kcov 采集。

### 2. 2026-12-07T08:44:40+01:00 · wangfeng

补充：kcov 行覆盖 922 / 922 = 100%，18 组用例；`zig build test`、`zig fmt --check` 通过。
