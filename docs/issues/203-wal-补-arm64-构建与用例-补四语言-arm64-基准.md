# #203 修复[multi]:WAL 补 arm64 构建与用例，补四语言 arm64 基准

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T08:31:00+01:00 |
| 关闭 | 2026-12-08T08:59:17+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/203 |

## 正文
## 背景（为什么要有它）

`panshi/wal` 在 macOS / arm64 上编不过：`wal.zig` 的 `fsyncDir` 调 `std.posix.fsync`，Zig 0.17 在
Darwin 没有导出这个函数，`zig build test` 的 `panshi_wal` 与 `panshi_wal_process` 两个目标直接失败，
WAL 的 arm64 用例与基准都跑不了。C++ 侧 `store.h` 里 `PageTx` 引用了后置声明的 `PageStore`，clang
同样编不过；`labs/bench/wal` 也只有 Windows x86 的数据。

## 需求（要什么）

- `fsyncDir` 在非 Windows 上改走 `std.c.fsync`（Darwin / Linux 都可用），语义不变。
- `store.h` 在 `PageTx` 前补 `class PageStore;` 前向声明。
- arm64 跑通三侧用例：`zig build test`、`cargo test -p panshi wal`、`go test ./panshi/wal/`；
  C++ 用例受 rapidjson 1.1.0 在 clang 21 下的编译问题阻挡，记录现状，不强行改第三方。
- 四语言 `wal-bench` 在 arm64 上跑一遍，结果写进 `labs/bench/wal/README.md`；`panshi/wal/wal.md`
  记录平台差异与 arm64 用例状态。

## 不在本次范围

- 不改 WAL 的格式、语义、API 与恢复逻辑；
- 不统一 Rust / Go 与 Zig / C++ 的 `fsync` 调用面（本次只记录 sync=1 的差异）；
- 不修 rapidjson 1.1.0 的第三方兼容问题，不补 Windows 的新数据。

## 验收（怎么算做完）

- `zig build test` 在 arm64 全过（28 项 WAL）；`cargo test -p panshi wal`（70）与
  `go test ./panshi/wal/` 通过。
- 四语言 `zig build wal-bench`、`cargo bench -p labs --bench wal_bench`、
  `go test -run=NONE -bench=. ./labs/bench/wal/`、C++ `panshi_wal_bench` 均跑通。
- `labs/bench/wal/README.md` 有 arm64 的提交 / checkpoint 数字与口径说明；
  `panshi/wal/wal.md` §4.1 记录 arm64 状态与两处构建修复。

## 评论（2）

### 1. 2026-12-08T08:31:20+01:00 · wangfeng

已落地（工作区）：`fsyncDir` 改走 `std.c.fsync`（Darwin 没有 `std.posix.fsync`），`store.h` 在
`PageTx` 前补 `class PageStore;`。

- arm64 用例：`zig build test`（WAL 28 项）、`cargo test -p panshi wal`（70）、`go test ./panshi/wal/`
  通过；C++ 用例仍被 rapidjson 1.1.0 在 clang 21 下的 `document.h` 挡住（测试依赖，第三方），
  C++ 基准可跑。
- 四语言 `wal-bench` 在 arm64 跑通，提交 / checkpoint 数据写进 `labs/bench/wal/README.md`；
  `panshi/wal/wal.md` §4.1 记录平台差异与两处构建修复。
- 注意：Rust / Go 的 `sync=1` 比 Zig / C++ 慢 25–30×，`fsync` 调用面可能不同，本次只记录不统一，
  已在 README 标明。
- 建单时 Codeberg API 超时重试，产生了重复单 #204 / #205；评论已补，等 API 恢复后关闭。

### 2. 2026-12-08T08:58:20+01:00 · wangfeng

基准文档按架构拆分：`labs/bench/wal/README.md` 改为索引与共同口径，Windows 表移入 `amd64.md`、
Apple M5 Pro 表独立为 `arm64.md`；`panshi/wal/wal.md` §4.5 补 arm64 的提交 / checkpoint 数字与
分册链接。代码与数值没有改动。
