# #146 特性[mpr]:device 提供五语言操作系统页大小

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T11:16:39+01:00 |
| 关闭 | 2026-11-29T11:54:19+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/146 |

## 正文

## 背景

`panshi/wal` 的 `page_size` 由业务侧显式配置，默认 4096。想把页大小设成本机 I/O 粒度时，需要一个
跨语言的"操作系统页大小"查询。Python 侧已加 `mpr.base.device.os_page_size()`，其余语言缺少对等实现。

## 需求

- Rust：`mpr/base/device.rs`，`mpr::base::device::os_page_size() -> io::Result<usize>`；
- C++：`mpr/base/device.{h,cpp}`，`mpr::base::device::os_page_size()`，失败抛 `std::runtime_error`；
- Go：`mpr/base/device.go`，`base.OSPageSize() (int, error)`；
- Zig：`mpr/base/device.zig`，`device.osPageSize() !usize`；
- 统一口径：返回字节数、恒为 2 的幂；只作 I/O 粒度，**不进入任何持久化格式**；
- 各语言带用例，并接入根 `CMakeLists.txt` / `build.zig` / `go test`。

## 不在本次范围

- `cpu_num` / `max_procs` 的跨语言对等实现（仍为 Python 独占）；
- 把页大小写进任何库/段文件格式。

## 验收

- `python -m mpr.base.device_test`、`cargo test -p quant1x-mpr device`、`go test ./mpr/base/`、
  `zig build test`、`ctest -R mpr_device` 全部通过；
- `mpr/base/device.md` 五节齐全，五门语言列齐，状态与实际一致。

## 评论（1）

### 1. 2026-11-29T11:54:01+01:00 · wangfeng

device 的五语言实现已随 b50acdd 落地：Python 9 项、Rust 2 项、C++ `mpr_device`、Go 2 项、Zig 1 项用例全部通过；`go test ./mpr/base` 语句覆盖 100%，`mpr/base/device.rs` 行覆盖 100%。关闭本单。
