# wal：WAL 提交与 checkpoint 的基准

四份 harness 各用原生工具链构建、各测各的：Rust 走 `cargo bench`，C++ 走根目录 CMake 的
`panshi_wal_bench`，Go 走 `go test -bench`，Zig 走 `zig build wal-bench`；没有跨语言绑定，
也不把 WAL 包进别的语言。

机器与结果按架构分册：固定负载、运行命令与边界留在本文件，机器与数字各写一份。两份分册的
章节与表头对齐 —— 换机器时照同一骨架加一份，不要把两台的数字混进一份。

| 架构 | 机器 | 系统 | 分册 |
| --- | --- | --- | --- |
| amd64 | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 | Windows 11 x86_64，NTFS | [amd64.md](amd64.md) |
| arm64 | Apple M5 Pro，15 逻辑核 | macOS 27.2.1，APFS | [arm64.md](arm64.md) |

## 负载

提交路径，四侧同一组常量：

| 项 | 值 |
| --- | --- |
| 每批页数 | 8 |
| 每场景提交次数 | 64（Go 由 `-bench` 自适应） |
| 段大小 | 16 MiB |
| 缓冲池 | 64 MiB |
| `auto_checkpoint` | 关闭（`None` / `nil`） |
| 页大小 | 512 / 4096 / 16384，各测 `sync=1` 与 `sync=0` |
| 组提交 | 4096 页、4 线程、每线程 64 次 |

checkpoint 专项：256 页、1 MiB 段、`sync=true`，量一次刷盘 + checkpoint 记录 + 段回收。
每个场景新建临时库，测完即删。

## 运行

```bash
# Zig
zig build wal-bench -Doptimize=ReleaseFast

# Rust
cargo bench -p labs --bench wal_bench

# Go
go test -run=NONE -bench=. ./labs/bench/wal/

# C++：先构建 panshi_wal 与目标，再运行
cmake --build build/release-dynamic --config Release --target panshi_wal_bench
build/release-dynamic/Release/panshi_wal_bench.exe
```

四侧都向终端打印 `... commits_per_sec=... avg_commit_ms=...`，checkpoint 打印
`... mib_per_sec=...`，可直接对表。

## 口径与边界

- 只做同机、同次运行的相对比较；绝对值受磁盘、页缓存与后台负载影响，不设 CI 门槛。
- 每个场景新建临时库，库落在系统临时目录，场景结束即删。
- Go 的提交次数由 `-bench` 自适应，其余三侧固定 64 次，`commits/s` 按实际次数折算。
- 两个架构的绝对值不可比；`sync=1` 的吞吐由磁盘 `fsync` 主导，换盘会整体平移。
- 数字变化时同步更新对应分册与 [../../../panshi/wal/wal.md](../../../panshi/wal/wal.md) §4.5。
