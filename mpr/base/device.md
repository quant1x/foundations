# device：操作系统页大小

取操作系统内存页大小（页缓存的读改写粒度），供业务侧决定 I/O 粒度。**它只是提示，不进入任何
持久化格式**：库与文件的页大小由调用方显式配置，否则同一份数据在不同主机上无法互相打开。

## 1. 路线图

**当前位置与下一步**：五种语言的 `os_page_size` 与用例均已落地；本机 CPU 核数（`cpu_num`）与
最大进程数（`max_procs`）仍是 Python 独占，见 §5。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/base/device.py` | 已落地 | 语义、返回值与失败口径以它为准 |
| 生产实现 | Rust（生产） | `mpr/base/device.rs`（`mpr::base::device`） | 已落地 | `os_page_size() -> io::Result<usize>` |
| 扩展 | C++（存量依赖） | `mpr/base/device.h` / `device.cpp` | 已落地 | 根 CMake 目标 `mpr_device` |
| 扩展 | Go（工具链 / 对等） | `mpr/base/device.go`（`package base`） | 已落地 | `OSPageSize() (int, error)` |
| 扩展 | Zig（技术储备） | `mpr/base/device.zig` | 已落地 | `osPageSize() !usize` |

## 2. 功能清单

**统一口径**：

- **返回值**：操作系统内存页大小，单位字节，恒为 2 的幂且不小于 512。
- **用途**：只用于决定一次读写覆盖几个缓存页（合并刷盘、整页写）。**不得写进库文件、
  WAL 段或任何持久化格式**；页大小是文件属性，由业务侧配置。
- **来源**：Windows `GetSystemInfo().dwPageSize`；POSIX `getpagesize()` / `sysconf(_SC_PAGESIZE)`；
  Go `os.Getpagesize()`；Zig `std.heap.pageSize()`。
- **失败口径**：Python 抛 `RuntimeError`；Rust 返回 `io::Error`；C++ 抛 `std::runtime_error`；
  Go 返回 `error`；Zig 返回 `error.InvalidPageSize`。不支持或取值非法时都不返回假值。
- **不涉及**：文件系统块大小、磁盘扇区大小、`mmap` 的分配粒度；它们与页缓存粒度不是一回事。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 操作系统页大小 | `os_page_size` | `os_page_size` | `os_page_size` | `OSPageSize` | `osPageSize` | 已落地 |
| CPU 核数 | `cpu_num` | — | — | — | — | 部分落地（缺 rust / c++ / go / zig） |
| 最大进程数 | `max_procs` | — | — | — | — | 部分落地（缺 rust / c++ / go / zig） |

## 3. 依赖

**出向依赖（本模块依赖的东西）**：本模块无三方运行时依赖 —— 各语言只用标准库与系统 API
（Windows 的 `kernel32` 随系统，POSIX 的 `getpagesize` / `sysconf` 随 libc）。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `panshi.wal` 的业务侧（Python） | 本机调优时给 `StoreConfig.page_size` 取值 | 默认仍为 4096，不依赖本函数 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/base/device_test.py` | 9 | `python -m mpr.base.device_test` |
| Rust | `mpr/base/device.rs` 内联 `mod tests` | 2 | `cargo test -p quant1x-mpr --lib device` |
| C++ | `mpr/base/device_test.cpp` | 1 | `ctest --test-dir build/release-dynamic -C Release -R mpr_device` |
| Go | `mpr/base/device_test.go` | 2 | `go test ./mpr/base/ -run TestOSPageSize` |
| Zig | `mpr/base/device_test.zig` | 1 | `zig test mpr/base/device_test.zig` |

各语言断言同一口径：返回值为正、是 2 的幂、不小于 512；Python 与 Zig 另断言重复调用取值一致。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行） | `python -m coverage run --source=mpr.base.device -m mpr.base.device_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 100%（行） | `cargo llvm-cov -p quant1x-mpr --lib --summary-only`（`device.rs` 的 Missed Lines 为 0） |
| C++ | `lcov` / `gcovr` | 未设门槛 | 本仓未接入 |
| Go | `go test -cover` | 100%（语句） | `go test ./mpr/base/ -cover` |
| Zig | 待定 | 未设门槛 | 本仓未接入 |

### 4.3 重复度

本模块不涉及：本仓尚未引入 jscpd 门禁；五种语言各有一份实现是 spec→生产的刻意重复。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/base/device*.py` ＋ `python -m pyright mpr/base/device*.py` | 规则集见根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy` | `cargo fmt --check` ＋ `cargo clippy -p quant1x-mpr -- -D warnings` | |
| C++ | `clang-tidy` ＋ `clang-format` | 针对 `mpr/base/device.*` | 本仓验证环境为 MSVC v143 + CMake；clang 工具链未纳入矩阵 |
| Go | `gofmt -l` ＋ `go vet` | `gofmt -l mpr/base/` ＋ `go vet ./mpr/base/` | |
| Zig | `zig fmt --check` | `zig fmt --check mpr/base/device.zig mpr/base/device_test.zig` | |

### 4.5 基准测试

本模块不涉及：只做一次系统查询，没有吞吐或延迟契约。

### 4.6 契约 / 一致性测试

本模块不涉及：返回值是主机属性，不是需要跨语言逐字节对齐的序列化产物；各语言用例只断言取值范围。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| `cpu_num` / `max_procs` 跨语言 | Rust / C++ / Go / Zig 未实现 | 无技术阻塞，按需补齐 | §1 / §2 | #146 | 低 |
