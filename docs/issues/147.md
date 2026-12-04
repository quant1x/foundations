# #147 特性[multi]:WAL 补齐 C++/Go/Zig 实现（以 Python 为 spec）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T11:54:10+01:00 |
| 关闭 | 2026-11-29T22:53:00+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/147 |

## 正文

## 背景

`panshi/wal` 的 Python spec 与 Rust 生产实现已随 ce58185、b50acdd 落地（#145）。按 monolibrary 的
语言角色，C++ / Go / Zig 也要有可运行的实现：不是各自发挥的"对等实现"，而是**以 Python 为 spec**
逐字段、逐行为对齐，同一操作序列产出同一份 WAL 段与数据文件。

## 需求

- C++：`panshi/wal/wal.h` / `wal.cpp`，根 CMake 目标与 `ctest` 用例；
- Go：`package wal`（`codeberg.org/quant1x/foundations/panshi/wal`），`go test` 用例；
- Zig：`panshi/wal/wal.zig`，挂到 `zig build test`；
- 三者的段头、记录头、页 0 头、CRC-32C、LSN 换算、提交批次、checkpoint、恢复语义与 Python 相同；
- 三者都必须通过金样本：同一配置与操作序列的 WAL 段与数据文件与 Python 逐字节一致；
- Go 的行/语句覆盖 100%（与 Python / Rust 同口径）。

## 不在本次范围

- 增量页记录、页级 CRC、多进程共享索引；
- 新的磁盘格式字段；任何与 Python spec 不一致的"本地优化"。

## 验收

- `go test ./panshi/wal/` 通过且覆盖率 100%；
- `ctest -R panshi_wal` 通过；
- `zig build test` 通过；
- 三种语言各自的金样本用例与 `fixtures/golden.json` 的场景一致；
- `wal.md` 的五语言状态与文件清单同步更新。

## 评论（1）

### 1. 2026-11-29T22:52:59+01:00 · wangfeng

已随 1261b89 落地：C++ 与 Zig 两侧实现与用例。

- C++：`panshi/wal/*.{h,cpp}` 与 `wal_test.cpp`，CMake 目标 `panshi_wal` / `panshi_wal_test`；`ctest -R panshi_wal` 132 项断言通过，`cmake --build` 无警告。
- Zig：`panshi/wal/*.zig` 与 `wal_test.zig`，`build.zig` 的新模块 `panshi_wal` 与离线用例；`zig test` 15 项通过（无内存泄漏），`zig build test` 全绿。
- 金样本：两侧的数据文件与 WAL 段 sha256 与 `fixtures/golden.json` 一致；Zig 产物另与 Python 逐字节对比相同，C++ 与 Zig 的段头 120 字节样本一致。
- 口径：格式、LSN 与段号换算、批次可见性、写前规则、checkpoint 与恢复均以 Python spec 为准；Zig 因 `resume` 是关键字，日志复位方法命名为 `WalLog.rewind`。
- 文档：`panshi/wal/wal.md` 与 `README.md` 的五语言表、用例数、静态检查与 TODO 已同步。
