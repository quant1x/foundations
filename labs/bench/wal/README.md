# wal：WAL 提交与 checkpoint 的基准

四份 harness 各用原生工具链构建、各测各的：Rust 走 `cargo bench`，C++ 走根目录 CMake 的
`panshi_wal_bench`，Go 走 `go test -bench`，Zig 走 `zig build wal-bench`；没有跨语言绑定，
也不把 WAL 包进别的语言。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64，NTFS |
| Rust | 1.100.1，`cargo bench`（`harness = false`） |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`） |
| Go | 1.27.3，`go test -bench` |
| Zig | 0.17.1，`-O ReleaseFast` |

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

## 结果

下表来自一次会话（四侧同机轮转，与 [wal.md](../../../panshi/wal/wal.md) §4.5 同一次测量），
只用于同机同日比较；`sync=1` 的吞吐由磁盘 `fsync` 主导，换磁盘会整体平移。

### 提交吞吐（commits/s）

| 页大小 | `sync` | Rust | C++ | Go | Zig |
| --- | --- | --- | --- | --- | --- |
| 512 | 1 | 776 | 806 | 790 | 711 |
| 4096 | 1 | 882 | 646 | 742 | 639 |
| 16384 | 1 | 817 | 600 | 653 | 564 |
| 512 | 0 | 19695 | 19454 | 16466 | 12315 |
| 4096 | 0 | 12202 | 18277 | 9449 | 7245 |
| 16384 | 0 | 5708 | 4258 | 3050 | 4500 |
| 4096，组提交 4 线程 | 1 | 1555 | 1480 | 1624 | 1122 |

### checkpoint（256 页，1 MiB 段，`sync=true`）

| 语言 | 4096 页 | 16384 页 |
| --- | --- | --- |
| Rust | 11.4 ms / 88.1 MiB/s | 24.5 ms / 163.7 MiB/s |
| C++ | 11.6 ms / 86.9 MiB/s | 22.6 ms / 178.1 MiB/s |
| Go | 9.4 ms / 106.6 MiB/s | 14.8 ms / 272.0 MiB/s |
| Zig | 16.8 ms / 59.7 MiB/s | 38.0 ms / 105.6 MiB/s |

## arm64 复测（Apple M5 Pro / macOS 27.2.1）

本机四侧都能跑通；与上面的 Windows 表不可比，只用于同机相对比较。

| 项 | 值 |
| --- | --- |
| CPU | Apple M5 Pro，15 逻辑核 |
| 系统 | macOS 27.2.1，APFS |
| Rust | 1.100.1；C++ Apple clang 21.0.0 `-O2`；Go 1.27.4；Zig 0.17.1 `-O ReleaseFast` |

### 提交吞吐（commits/s）

| 页大小 | `sync` | Rust | C++ | Go | Zig |
| --- | --- | --- | --- | --- | --- |
| 512 | 1 | 325 | 7364 | 304 | 7298 |
| 4096 | 1 | 322 | 9130 | 258 | 9415 |
| 16384 | 1 | 259 | 7317 | 250 | 6446 |
| 512 | 0 | 18912 | 30244 | 71478 | 35362 |
| 4096 | 0 | 8688 | 25809 | 40229 | 22124 |
| 16384 | 0 | 4433 | 11931 | 16495 | 11361 |
| 4096，组提交 4 线程 | 1 | 623 | 12293 | 633 | 14384 |

### checkpoint（256 页，1 MiB 段，`sync=true`）

| 语言 | 4096 页 | 16384 页 |
| --- | --- | --- |
| Rust | 15.3 ms / 65.5 MiB/s | 30.0 ms / 134.1 MiB/s |
| C++ | 2.9 ms / 348.9 MiB/s | 8.9 ms / 453.4 MiB/s |
| Go | 12.3 ms / 81.4 MiB/s | 15.4 ms / 260.4 MiB/s |
| Zig | 2.9 ms / 347.6 MiB/s | 9.1 ms / 440.7 MiB/s |

**读数前先看**：Rust / Go 的 `sync=1` 比 Zig / C++ 慢约 25–30×，三者的 `fsync` 调用面可能不同
（文件 + 目录、或 `sync_all` 对元数据），本次没有统一；这一行只看同语言 `sync=1` 对 `sync=0`
的代价，不跨语言判优劣。其余场景的差异受 APFS 写缓存影响，同样只看同机比例。

## 口径与边界

- 只做同机、同次运行的相对比较；绝对值受磁盘、页缓存与后台负载影响，不设 CI 门槛。
- 每个场景新建临时库，库落在系统临时目录，场景结束即删。
- Go 的提交次数由 `-bench` 自适应，其余三侧固定 64 次，`commits/s` 按实际次数折算。
- 数值变化时同步更新本文件与 [../../../panshi/wal/wal.md](../../../panshi/wal/wal.md) §4.5。
