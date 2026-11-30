# wal：用整页镜像 WAL 保证崩溃安全的定长页存储

写事务在私有页副本上修改，提交时把变化页的整页镜像按页号升序写进 WAL，`fsync` 成功后才发布
到缓冲池；脏页按写前规则刷回数据文件，每页 CRC 存在旁路表，checkpoint 推进 redo 点并回收整段。
Python 定语义，Rust 是生产实现，Go、C++ 与 Zig 是对等实现，五处同名同义、产物逐字节一致。

边界：止于页——页内结构（槽位页、B 树）、SQL 与 MVCC、多进程共享索引、复制协议都不在本模块。

## 1. 路线图

**当前位置与下一步**：五门语言全部落地 —— Python spec、Rust 生产实现，以及 Go、C++、Zig 对等实现，
覆盖格式、段管理、缓冲池、事务、增量页记录、页级 CRC、checkpoint 与打开恢复。后台刷脏五语言
齐全，只读视图五语言也已落地；#149 的并发改造到此收口。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `panshi/wal/*.py` | 已落地 | 格式、API、默认值与失败口径的准绳 |
| 生产实现 | Rust（生产） | `panshi/wal/*.rs` | 已落地 | 与 spec 同义，金样本逐字节一致 |
| 扩展 | C++（存量依赖） | `panshi/wal/*.{h,cpp}` | 已落地 | 以 Python 为 spec，金样本逐字节一致；实现只用标准库 |
| 扩展 | Go（工具链 / 对等） | `panshi/wal/*.go` | 已落地 | 以 Python 为 spec，金样本逐字节一致；`go test -cover` 100% |
| 扩展 | Zig（技术储备） | `panshi/wal/*.zig` | 已落地 | 以 Python 为 spec，金样本逐字节一致；实现只用 `std` |

## 2. 功能清单

**统一口径**：

- **磁盘格式**：全部整数小端、记录按 8 字节对齐、CRC-32C（标准校验值 `0xE3069283`）；
  段头 64 字节、记录头 32 字节、页 0 头 64 字节，逐字段布局见 `format.py` 的模块文档与
  `format.rs` 的常量段。
- **库身份**：`format_version`、`page_size`、`segment_size`、`store_id` 是库的属性，不是主机的
  属性；打开时四项不匹配一律拒绝，不做隐式转换。
- **配置**：由调用方显式传入。`page_size=4096`（512..65536 的 2 的幂）、`segment_size=16 MiB`
  （1 MiB..1 GiB 的 2 的幂、页大小的整数倍）、`pool_bytes=64 MiB`、`auto_checkpoint_bytes=64 MiB`
  （可用 `None` 关闭）、`sync=true`；`store_id` 只在建库时生效。
- **页大小与 OS 页无关**：模块自身不查询 OS 页大小，`page_size` 是文件格式属性；业务侧需要按
  本机粒度调优时，可把 `mpr.base.device.os_page_size()` 的值显式传给 `page_size`。
- **返回值与单位**：`commit` 返回提交记录的 LSN，空事务返回当前 WAL 末尾；`get` 返回整页字节；
  页号从 1 起（页 0 为元数据），LSN 是逻辑日志的字节偏移。
- **可见性**：只有带 `COMMIT` 的批次对读者可见；无提交的尾部记录在恢复时丢弃，后续提交不会让
  它复活。
- **写前规则**：一页只有在 `durable_lsn >= page_lsn` 之后才允许写进数据文件；刷脏时先补齐 WAL
  的 `fsync`。
- **页校验**：每页的 CRC-32C 存在旁路表 `store.crc`（每页 4 字节，第 `pgno` 项），读页时校验；
  数据文件 `fsync` 之后才 `fsync` 校验表，checkpoint 只在两者都持久后推进 redo。校验表缺失时按
  数据文件重建；读页不符报 `WalCorruptError`。校验表是旁路文件，不改变段与页 0 的字节布局，
  `format_version` 已升到 2。
- **提交顺序**：变化页按页号升序写记录，只写字节有差异的页；访问顺序不影响 WAL 字节。
- **崩溃语义**：`commit()` 在 WAL `fsync` 成功后返回；`checkpoint()` 先刷数据文件并 `fsync`，
  再写 checkpoint 记录与推进 redo 点；恢复从最后一个 checkpoint 整页覆盖重放。
- **跨主机**：同一份配置与操作序列，在任一受支持主机上产出逐字节相同的 WAL 段与数据文件
  （见 §4.6）。
- **文件锁**：`store.lock` 是整文件劝告锁，POSIX 统一 `flock`、Windows 统一 `LockFileEx`
  （范围 `0xFFFFFFFF` 字节）；四种模式（共享 / 排它 × 阻塞 / 非阻塞）由各语言的 `lock` 模块提供，
  同进程内重复加锁一并拒绝。
- **读者可见性**：只读视图直接读页 0 与 WAL，把最后一个 checkpoint 之后的已提交批次重放到内存，
  不写盘、不抢写者锁——数据文件只有脏页会被刷脏覆盖，而有 WAL 记录的页又会被重放盖住，所以读者
  看到的始终是已提交状态。
- **平台差异**：段文件创建后 POSIX 上额外 `fsync` 目录；Windows 没有等价的目录 `fsync`，依赖 NTFS
  元数据日志。C++ 在 Windows 上以 `_SH_DENYNO` 共享方式打开段文件，扫描器可与写者同时持有句柄。
  字节序、页大小与文件布局不随平台变化。
- **失败口径**：参数越界 `WalSizeError`；格式不兼容 `WalFormatError`；CRC/链/页号异常
  `WalCorruptError`；LSN 早于最旧段 `WalPurgedError`；调用顺序错误 `WalStateError`。Rust 统一为
  `WalError` 枚举的同名变体；C++ 是 `WalError` 下的同名异常类，Go 与 Zig 是错误值（`errors.Is` / 名字比较）。
- **语言差异**：Python 的 `PageTx.get` 返回可变的 `Page`，Rust 返回 `&mut [u8]`，C++ 返回
  `std::span<std::uint8_t>`，Go 返回 `[]byte`，Zig 返回 `[]u8`；C++ 的 `begin()` 返回
  `std::unique_ptr<PageTx>`、Zig 返回 `*PageTx`（调用方负责 `deinit`），Go 的 `Begin` 返回
  `*PageTx` 与 `error`；Python 显式 `rollback()`，Rust 的 `PageTx` 未 `commit` 即 `Drop` 回滚。
  C++、Go 与 Zig 没有崩溃注入点，Python 的 `debug_crash_at` 与 Rust 的 `CrashStage` 只用于各自用例。
  Zig 把日志层的"复位写指针"命名为 `WalLog.rewind` —— `resume` 是语言关键字；语义与其余四侧的
  `resume` 相同。Zig 的 `WalScan` 自带 arena，用完要 `deinit`。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 建库 / 打开恢复 | `PageStore(...)` | `PageStore::open` | `PageStore(...)` | `Open` | `PageStore.open` | 已落地 |
| 写事务与页副本 | `store.begin()` / `PageTx.get` | `PageStore::begin` / `PageTx::get` | `PageStore::begin` / `PageTx::get` | `PageStore.Begin` / `PageTx.Get` | `PageStore.begin` / `PageTx.get` | 已落地 |
| 页分配与空闲链表 | `PageTx.allocate` / `free` | `PageTx::allocate` / `free` | `PageTx::allocate` / `free` | `PageTx.Allocate` / `Free` | `PageTx.allocate` / `free` | 已落地 |
| 提交与回滚 | `PageTx.commit` / `rollback` | `PageTx::commit` / `Drop` | `PageTx::commit` / `rollback` | `PageTx.Commit` / `Rollback` | `PageTx.commit` / `rollback` | 已落地 |
| 缓冲池与写前规则 | `Pager` | `Pager` | `Pager` | `pager`（包内） | `Pager` | 已落地 |
| 页级 CRC（旁路表） | `Pager` 自动校验 | `Pager` | `Pager` | `pager`（包内） | `Pager` | 已落地 |
| 增量页记录 | 批次内首改整页、后续写字节区间 | 同名 | 同名 | 同名 | 同名 | 已落地 |
| 后台刷脏线程 | `StoreConfig.flush_interval_ms` | `StoreConfig.flush_interval_ms` | `StoreConfig::flush_interval_ms` | `StoreConfig.FlushIntervalMS` | `StoreConfig.flush_interval_ms` | 已落地 |
| 跨进程写者互斥 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | 已落地 |
| 文件锁原语（共享 / 排它、阻塞 / 非阻塞） | `lock.acquire` | `lock::acquire` | `acquire_lock` | `AcquireLock` | `LockFile.acquire` | 已落地 |
| 脏页写回与合并 | `Pager.flush` | `Pager::flush` | `Pager::flush` | `pager.flush`（包内） | `Pager.flush` | 已落地 |
| checkpoint 与段回收 | `PageStore.checkpoint` | `PageStore::checkpoint` | `PageStore::checkpoint` | `PageStore.Checkpoint` | `PageStore.checkpoint` | 已落地 |
| 自动 checkpoint | `StoreConfig.auto_checkpoint_bytes` | `StoreConfig.auto_checkpoint_bytes` | `StoreConfig::auto_checkpoint_bytes` | `StoreConfig.AutoCheckpointBytes` | `StoreConfig.auto_checkpoint_bytes` | 已落地 |
| 只读扫描与撕裂定位 | `WalReader.scan` | `WalReader::scan` | `WalReader::scan` | `WalReader.Scan` | `WalReader.scan` | 已落地 |
| 多进程只读视图 | `StoreReader` | `StoreReader` | `StoreReader` | `OpenReader` | `StoreReader.open` | 已落地 |
| 配置与身份校验 | `StoreConfig` / `PageStore` | `StoreConfig` / `PageStore` | `StoreConfig` / `PageStore` | `StoreConfig` / `Open` | `StoreConfig` / `PageStore.open` | 已落地 |
| 跨语言金样本 | `golden_test.py` | `store.rs` 内联用例 | `wal_test.cpp` | `wal_test.go` | `wal_test.zig` | 已落地 |

### 2.1 两层 API 对照

业务层负责写，诊断层只读；两层共用同一份落盘格式。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 业务层 | 事务、分配、checkpoint | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` |
| 诊断层 | 扫描 WAL、定位撕裂、统计 | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` |
| 只读层 | 另进程按页看已提交状态 | `StoreReader` | `StoreReader` | `StoreReader` | `OpenReader` | `StoreReader` |

## 3. 依赖

**出向依赖（本模块依赖的东西）**：本模块无三方运行时依赖 —— Python 只用标准库
（`os` / `struct` / `pathlib` / `threading` 等），Rust、C++、Go 与 Zig 只用标准库；CRC-32C
各侧按同一张查找表实现。C++ 的用例额外用 `rapidjson` 读金样本，那是测试依赖，不进库。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| 五语言单元用例 | 格式、事务、恢复、checkpoint 的回归与跨语言对拍 | 单元测试即调用方；首个生产调用方接入后在此追加 |

## 4. 测试

### 4.1 单元测试

Python 的七组用例、Rust 的内联用例与 Go、C++、Zig 的用例断言同一语义，只是命令与样本形态不同。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `panshi/wal/{format,log,reader,pager,store,golden,lock}_test.py` | 268 | `python -m panshi.wal.format_test`、`python -m panshi.wal.log_test`、`python -m panshi.wal.reader_test`、`python -m panshi.wal.pager_test`、`python -m panshi.wal.store_test`、`python -m panshi.wal.golden_test`、`python -m panshi.wal.lock_test` |
| Rust | `panshi/wal/*.rs` 内联 `mod tests` | 57 | `cargo test -p panshi wal` |
| Go | `panshi/wal/*_test.go` | 148 | `go test ./panshi/wal/` |
| C++ | `panshi/wal/wal_test.cpp` | 163 | `ctest --test-dir build/release-dynamic -C Release -R panshi_wal` |
| Zig | `panshi/wal/wal_test.zig` | 20 | `zig build test` 或 `zig test panshi/wal/wal_test.zig` |

覆盖的边界：段轮转补零、跨段记录、撕裂尾部（截断/坏 CRC/链断）、未提交尾部、空闲页复用、
只写变化页、写前规则、连续脏页合并、checkpoint 回收、恢复幂等、五个崩溃注入点、
页大小/段大小/库标识不匹配、缺数据文件但 WAL 段存在。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行） | `python -m coverage erase`；七个用例逐个 `python -m coverage run -a --source=panshi.wal --omit="*/panshi/wal/*_test.py" -m panshi.wal.<name>_test`；`python -m coverage report` |
| Rust | `cargo-llvm-cov` | 100%（行） | `cargo llvm-cov -p panshi --lib --summary-only`（`wal/*.rs` 行的 Missed Lines 均为 0） |
| Go | `go test -cover` | 100%（语句） | `go test ./panshi/wal/ -cover` |
| C++ | `gcov` / `gcovr` | 未设门槛 | 本仓未接入；`cmake --build` 后可用 `gcovr` 汇总 |
| Zig | `zig test` | 未设门槛 | 本仓未接入覆盖率工具 |

### 4.3 重复度

本模块不涉及（本仓未引入重复度门禁）。跨语言同名实现是 spec→生产的刻意重复，不计克隆。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check panshi/wal` ＋ `python -m pyright panshi/wal` | 规则以根 `pyproject.toml` 为准 |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --check` ＋ `cargo clippy -p panshi -- -D warnings` | |
| C++ | `clang-format` ＋ MSVC `/W4` | `clang-format --dry-run --Werror panshi/wal/*.h panshi/wal/*.cpp` | 构建无警告 |
| Go | `gofmt` ＋ `go vet` | `gofmt -l panshi/wal/` ＋ `go vet ./panshi/wal/` | |
| Zig | `zig fmt` | `zig fmt --check panshi/wal/wal.zig panshi/wal/lock.zig panshi/wal/log.zig panshi/wal/reader.zig panshi/wal/pager.zig panshi/wal/store.zig panshi/wal/wal_test.zig` | |

### 4.5 基准测试

本模块不涉及（无性能契约；本仓尚未引入基准设施）。写放大与命中率可现场用 `PageStore.stats()`
观测（页数、脏页、命中、WAL 字节），未设吞吐 / 延迟基线。

### 4.6 契约 / 一致性测试

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| 同一操作序列产出一致 | `panshi/wal/fixtures/golden.json`，由 `golden_test.py`、`store.rs`、`wal_test.go`、`wal_test.cpp` 与 `wal_test.zig` 消费 | 数据文件与每个 WAL 段的 sha256、段头与首条记录的前 120 字节逐字节相同 | `python -m panshi.wal.golden_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/ -run TestGolden` ＋ `ctest -R panshi_wal` ＋ `zig test panshi/wal/wal_test.zig` |
| 身份不匹配的拒绝 | `reader_test.py` / `reader.rs` / `wal_branch_test.go` / `wal_test.cpp` / `wal_test.zig` | 页大小、段大小、库标识各报格式错误 | `python -m panshi.wal.reader_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/` ＋ `ctest -R panshi_wal` ＋ `zig test panshi/wal/wal_test.zig` |

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 无 | 文件锁、后台刷脏与只读视图五语言均已落地 | — | — | #149 | — |
