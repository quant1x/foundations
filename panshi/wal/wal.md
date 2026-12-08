# wal：用整页镜像 WAL 保证崩溃安全的定长页存储

写事务在私有页副本上修改，提交时把变化页的整页镜像按页号升序写进 WAL，`fsync` 成功后才发布
到缓冲池；脏页按写前规则刷回数据文件，每页 CRC 存在旁路表，checkpoint 推进 redo 点并回收整段。
Python 定语义，Rust 是生产实现，Go、C++ 与 Zig 是对等实现，五处同名同义、产物逐字节一致。

边界：止于页——页内结构（槽位页、B 树）、SQL 与 MVCC、多进程共享索引、复制协议都不在本模块。

## 1. 路线图

**当前位置与下一步**：五门语言全部落地 —— Python spec、Rust 生产实现，以及 Go、C++、Zig 对等实现，
覆盖格式、段管理、缓冲池、事务、增量页记录、页级 CRC、checkpoint、组提交与打开恢复。后台刷脏与
只读视图五语言齐全，读者可增量跟随、读取水位并校验数据文件页 CRC；Rust / C++ / Go / Zig 的提交
基准、组合金样本与并发压力用例均已落地；#149 的并发改造到此收口。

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
- **后台维护**：`auto_checkpoint_bytes` 或 `flush_interval_ms` 任一开启即启动后台线程（间隔取
  `flush_interval_ms`，缺省 100ms）。提交路径只追加 WAL；达到阈值后由后台 checkpoint，单次最多
  回收 4 段，积压由后续周期继续回收。
- **两阶段 checkpoint**：锁内取脏页快照并记下当时的 WAL 末尾，锁外把快照写进数据文件与校验表并
  `fsync`，再锁内追加 checkpoint 记录；记录持久后才清 images 与回收。刷盘期间存储锁是释放的，
  提交只受缓冲池与数据文件的 I/O 互斥影响。手动 `checkpoint()` 与后台 checkpoint 共用一把
  checkpoint 互斥，避免同时推进 redo。
- **性能观测**：Rust / C++ / Go / Zig 的提交与 checkpoint 基准在 `labs/bench/wal/`，固定每批 8 页、段
  16 MiB，覆盖页大小与 `sync` 开关；数值见 §4.5，只用于同机同日比较，不设 CI 门槛。
- **页大小与 OS 页无关**：模块自身不查询 OS 页大小，`page_size` 是文件格式属性；业务侧需要按
  本机粒度调优时，可把 `mpr.base.device.os_page_size()` 的值显式传给 `page_size`。
- **返回值与单位**：`commit` 返回提交记录的 LSN，空事务返回当前 WAL 末尾；`get` 返回整页字节；
  页号从 1 起（页 0 为元数据），LSN 是逻辑日志的字节偏移。
- **可见性**：只有带 `COMMIT` 的批次对读者可见；无提交的尾部记录在恢复时丢弃，后续提交不会让
  它复活。逻辑提交点是 `COMMIT` 记录追加完成；`commit()` 返回时该 LSN 已经落盘。
- **写前规则**：一页只有在 `durable_lsn >= page_lsn` 之后才允许写进数据文件；刷脏时先补齐 WAL
  的 `fsync`。
- **页校验**：每页的 CRC-32C 存在旁路表 `store.crc`（每页 4 字节，第 `pgno` 项），读页时校验；
  数据文件 `fsync` 之后才 `fsync` 校验表，checkpoint 只在两者都持久后推进 redo。校验表缺失时按
  数据文件重建；读页不符报 `WalCorruptError`。校验表是旁路文件，不改变段与页 0 的字节布局，
  `format_version` 为 3。
- **checkpoint 载荷**：12 字节, `redo_lsn`(u64) 后跟 `page_count`(u32)。重放从 `redo_lsn` 起，
  而不是从 checkpoint 记录之后起——记录可以写在并发提交之后，被它跨过的批次仍会重放。
- **提交顺序**：变化页按页号升序写记录，只写字节有差异的页；访问顺序不影响 WAL 字节。
- **组提交**：追加完成后页面进入缓冲池、事务位立即释放；`commit()` 只等自己的提交 LSN 落盘。
  等待期间另一线程可以开始并追加下一批，首个发现持久点不足的提交者在锁外 `fsync` 当前段，
  同一次落盘覆盖其间追加的多批。`fsync` 失败后本库拒绝后续提交；后台刷脏或后台 checkpoint
  失败同样会记录错误，后续提交一并拒绝，避免在不可信的数据文件上继续写。
- **崩溃语义**：`commit()` 在 WAL `fsync` 成功后返回；`checkpoint()` 先刷数据文件并 `fsync`，
  再写 checkpoint 记录与推进 redo 点；恢复从最后一个 checkpoint 的 `redo_lsn` 整页覆盖重放。
- **跨主机**：同一份配置与操作序列，在任一受支持主机上产出逐字节相同的 WAL 段与数据文件
  （见 §4.6）。
- **文件锁**：`store.lock` 是整文件劝告锁，POSIX 统一 `flock`、Windows 统一 `LockFileEx`
  （范围 `0xFFFFFFFF` 字节）；四种模式（共享 / 排它 × 阻塞 / 非阻塞）由各语言的 `lock` 模块提供，
  同进程内重复加锁一并拒绝。
- **读者可见性**：`StoreReader` 打开时按最后一个 checkpoint 建立快照；`refresh()` 从自己的
  `end_lsn()` 继续扫描并重放新提交批次，`wait_for_lsn()` 轮询到指定提交 LSN。WAL 段被 checkpoint
  回收时，读者从数据文件与最新 checkpoint 重建快照。重放只写内存，不抢写者锁。
- **读者页校验**：`StoreReader.get` 对未重放的数据文件页也校验 `store.crc`；缺表、缺项或 CRC
  不符都报 `WalCorruptError`。
- **平台差异**：段文件创建后 POSIX 上额外 `fsync` 目录；Windows 没有等价的目录 `fsync`，依赖 NTFS
  元数据日志。C++ 在 Windows 上以 `_SH_DENYNO` 共享方式打开段文件，扫描器可与写者同时持有句柄。
  字节序、页大小与文件布局不随平台变化。
- **失败口径**：参数越界 `WalSizeError`；格式不兼容 `WalFormatError`；CRC/链/页号异常
  `WalCorruptError`；LSN 早于最旧段 `WalPurgedError`；调用顺序错误 `WalStateError`；测试注入的
  崩溃点 `CrashInjected`。Rust 统一为 `WalError` 枚举的同名变体；C++ 是 `WalError` 下的同名异常类，
  Go 与 Zig 是错误值（`errors.Is` / 名字比较）。
- **读者边界错误对表**（`StoreReader`）：

  | 场景 | Python | Rust | C++ | Go | Zig |
  | --- | --- | --- | --- | --- | --- |
  | 数据文件缺失 | `OSError` / `FileNotFoundError` | `WalError::Io` | `std::system_error` | `*os.PathError` | `error.FileNotFound` |
  | 页 0 头不足 64 字节 | `WalFormatError` | `WalError::Format` | `WalFormatError` | `ErrFormat` | `error.Format` |
  | 页 0 头完整但不足一页 | `WalCorruptError` | `WalError::Corrupt` | `WalCorruptError` | `ErrCorrupt` | `error.Corrupt` |
  | 数据文件截断页 | `WalCorruptError` | `WalError::Corrupt` | `WalCorruptError` | `ErrCorrupt` | `error.Corrupt` |
  | 缺 `store.crc` / 缺项 / CRC 不符 | `WalCorruptError` | `WalError::Corrupt` | `WalCorruptError` | `ErrCorrupt` | `error.Corrupt` |
  | 页号越界 | `WalCorruptError` | `WalError::Corrupt` | `WalCorruptError` | `ErrCorrupt` | `error.Corrupt` |
  | 段身份不符（页/段大小、库标识） | `WalFormatError` | `WalError::Format` | `WalFormatError` | `ErrFormat` | `error.Format` |
  | 段号不连续 / 记录链断裂 | `WalCorruptError` | `WalError::Corrupt` | `WalCorruptError` | `ErrCorrupt` | `error.Corrupt` |

- **语言差异**：Python 的 `PageTx.get` 返回可变的 `Page`，Rust 返回 `&mut [u8]`，C++ 返回
  `std::span<std::uint8_t>`，Go 返回 `[]byte`，Zig 返回 `[]u8`；C++ 的 `begin()` 返回
  `std::unique_ptr<PageTx>`、Zig 返回 `*PageTx`（调用方负责 `deinit`），Go 的 `Begin` 返回
  `*PageTx` 与 `error`，Rust 的 `begin` 返回 `Result<PageTx>`（事务位是运行期状态，不再由
  `&mut self` 静态保证）；Python 显式 `rollback()`，Rust 的 `PageTx` 未 `commit` 即 `Drop` 回滚。
  五侧都提供测试崩溃注入点：Python 构造参数 `debug_crash_at`、Rust `CrashStage`、C++ 构造参数、
  Go `OpenWithCrash`、Zig `openWithCrash`；各侧的五个阶段矩阵见 §4.1。
  Zig 把日志层的"复位写指针"命名为 `WalLog.rewind` —— `resume` 是语言关键字；语义与其余四侧的
  `resume` 相同。Zig 的 `WalScan` 自带 arena，用完要 `deinit`。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 建库 / 打开恢复 | `PageStore(...)` | `PageStore::open` | `PageStore(...)` | `Open` | `PageStore.open` | 已落地 |
| 写事务与页副本 | `store.begin()` / `PageTx.get` | `PageStore::begin` / `PageTx::get` | `PageStore::begin` / `PageTx::get` | `PageStore.Begin` / `PageTx.Get` | `PageStore.begin` / `PageTx.get` | 已落地 |
| 页分配与空闲链表 | `PageTx.allocate` / `free` | `PageTx::allocate` / `free` | `PageTx::allocate` / `free` | `PageTx.Allocate` / `Free` | `PageTx.allocate` / `free` | 已落地 |
| 提交与回滚 | `PageTx.commit` / `rollback` | `PageTx::commit` / `Drop` | `PageTx::commit` / `rollback` | `PageTx.Commit` / `Rollback` | `PageTx.commit` / `rollback` | 已落地 |
| 组提交（并发提交共享 `fsync`） | `PageStore.begin` / `PageTx.commit` | 同名（`begin` 返回 `Result`） | 同名 | 同名 | 同名 | 已落地 |
| 缓冲池与写前规则 | `Pager` | `Pager` | `Pager` | `pager`（包内） | `Pager` | 已落地 |
| 页级 CRC（旁路表） | `Pager` 自动校验 | `Pager` | `Pager` | `pager`（包内） | `Pager` | 已落地 |
| 增量页记录 | 批次内首改整页、后续写字节区间 | 同名 | 同名 | 同名 | 同名 | 已落地 |
| 崩溃注入点（五个阶段） | `PageStore(..., debug_crash_at=...)` | `open_with_crash` / `CrashStage` | `PageStore(..., debug_crash_at)` | `OpenWithCrash` | `openWithCrash` | 已落地 |
| 后台刷脏线程 | `StoreConfig.flush_interval_ms` | `StoreConfig.flush_interval_ms` | `StoreConfig::flush_interval_ms` | `StoreConfig.FlushIntervalMS` | `StoreConfig.flush_interval_ms` | 已落地 |
| 跨进程写者互斥 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | `store.lock` 排它锁 | 已落地 |
| 文件锁原语（共享 / 排它、阻塞 / 非阻塞） | `lock.acquire` | `lock::acquire` | `acquire_lock` | `AcquireLock` | `LockFile.acquire` | 已落地 |
| 脏页写回与合并 | `Pager.flush` | `Pager::flush` | `Pager::flush` | `pager.flush`（包内） | `Pager.flush` | 已落地 |
| checkpoint 与段回收 | `PageStore.checkpoint` | `PageStore::checkpoint` | `PageStore::checkpoint` | `PageStore.Checkpoint` | `PageStore.checkpoint` | 已落地 |
| 后台自动 checkpoint 与回收限速 | `StoreConfig.auto_checkpoint_bytes` | 同名 | 同名 | `StoreConfig.AutoCheckpointBytes` | 同名 | 已落地 |
| 只读扫描与撕裂定位 | `WalReader.scan` | `WalReader::scan` | `WalReader::scan` | `WalReader.Scan` | `WalReader.scan` | 已落地 |
| 多进程只读视图 | `StoreReader`（`refresh` / `end_lsn` / `wait_for_lsn`） | 同名 | 同名 | `OpenReader`（`Refresh` / `EndLSN` / `WaitForLSN`） | 同名 | 已落地 |
| 读者页校验 | `StoreReader.get` 校验 `store.crc` | 同名 | 同名 | 同名 | 同名 | 已落地 |
| 配置与身份校验 | `StoreConfig` / `PageStore` | `StoreConfig` / `PageStore` | `StoreConfig` / `PageStore` | `StoreConfig` / `Open` | `StoreConfig` / `PageStore.open` | 已落地 |
| 跨语言金样本 | `golden_test.py` | `store.rs` 内联用例 | `wal_test.cpp` | `wal_test.go` | `wal_test.zig` | 已落地 |

### 2.1 两层 API 对照

业务层负责写，诊断层只读；两层共用同一份落盘格式。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 业务层 | 事务、分配、checkpoint | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` | `PageStore` / `PageTx` |
| 诊断层 | 扫描 WAL、定位撕裂、统计 | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` | `WalReader` / `WalScan` |
| 只读层 | 另进程按页看已提交状态，可增量跟随 | `StoreReader`（`refresh` / `end_lsn` / `wait_for_lsn`） | 同名 | 同名 | `OpenReader` | 同名 |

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
| Python（spec） | `panshi/wal/{format,log,reader,pager,store,golden,lock}_test.py` | 323 | `python -m panshi.wal.format_test`、`python -m panshi.wal.log_test`、`python -m panshi.wal.reader_test`、`python -m panshi.wal.pager_test`、`python -m panshi.wal.store_test`、`python -m panshi.wal.golden_test`、`python -m panshi.wal.lock_test` |
| Rust | `panshi/wal/*.rs` 内联 `mod tests` | 70 | `cargo test -p panshi wal` |
| Go | `panshi/wal/*_test.go` | 172 | `go test ./panshi/wal/` |
| C++ | `panshi/wal/wal_test.cpp` | 272 | `ctest --test-dir build/release-dynamic -C Release -R panshi_wal` |
| Zig | `panshi/wal/wal_test.zig`、`panshi/wal/wal_process_test.zig` | 28 | `zig build test`；单文件 `zig test panshi/wal/wal_test.zig` 只跑其中 27 项 |

macOS / arm64 上三侧用例已跑通：`zig build test`（28 项）、`cargo test -p panshi wal`（70 项）、
`go test ./panshi/wal/`；C++ 用例在 clang 21 上被 rapidjson 1.1.0 的 `document.h` 挡住（测试依赖，
第三方），C++ 基准可跑。为让 Zig 在 Darwin 构建，`fsyncDir` 从 `std.posix.fsync` 改走
`std.c.fsync`（0.17 的 Darwin 未导出前者）；`store.h` 补了 `PageStore` 前向声明（clang 才会暴露）。

覆盖的边界：段轮转补零、跨段记录、撕裂尾部（截断/坏 CRC/链断）、未提交尾部、空闲页复用、
只写变化页、写前规则、连续脏页合并、checkpoint 回收、恢复幂等、五个崩溃注入点（五语言）、组提交并发、
`fsync` 失败后拒绝提交、后台刷脏或 checkpoint 失败后拒绝提交、同步期间 checkpoint/close 等待、读者增量跟随与水位、WAL 回收后重建、
读者页 CRC、撕裂尾部逐字节穷举、多线程提交 + 后台刷脏 + 读者并发压力（五语言读者均为独立进程）、两阶段后台 checkpoint
与单次回收 4 段的限速、页面大小/段大小/库标识不匹配、缺数据文件但 WAL 段存在。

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
| Zig | `zig fmt` | `zig fmt --check panshi/wal/*.zig build.zig` | |

### 4.5 基准测试

Python 不设性能基线（spec 只保证语义）。固定负载：每批 8 页、64 次提交（Go 用 `-bench` 自适应
次数）、段 16 MiB、缓冲池 64 MiB、`auto_checkpoint=None`；页大小 512 / 4096 / 16384 各测
`sync=1` 与 `sync=0`，另测 4096 页、4 线程、每线程 64 次提交的组提交。每个场景新建临时库，
数值只用于同机同日比较，不设 CI 门槛。

| 语言 | 基准路径 | 指标 | 基线（含环境与 commit） | 运行命令 |
| --- | --- | --- | --- | --- |
| Rust | `labs/bench/wal/wal_bench.rs` | 提交吞吐（commits/s）、平均提交延迟（ms） | 页 512/4096/16384：sync=1 776/882/817，sync=0 19695/12202/5708；4 线程组 1555 @ i7-12700T / Windows 11（NTFS），03038cc + 工作区 | `cargo bench -p labs --bench wal_bench` |
| C++ | `labs/bench/wal/wal_bench.cpp` | 同上 | sync=1 806/646/600，sync=0 19454/18277/4258；4 线程组 1480 @ 同上 | `cmake --build build/release-dynamic --config Release --target panshi_wal_bench`，再运行 `build/release-dynamic/Release/panshi_wal_bench.exe` |
| Go | `labs/bench/wal/wal_bench_test.go` | 提交吞吐（commits/s）、`ms/commit` | sync=1 790/742/653，sync=0 16466/9449/3050；4 线程组 1624 @ 同上 | `go test -run=NONE -bench=. ./labs/bench/wal/` |
| Zig | `labs/bench/wal/wal_bench.zig` | 同上 | sync=1 711/639/564，sync=0 12315/7245/4500；4 线程组 1122 @ 同上 | `zig build wal-bench -Doptimize=ReleaseFast` |

checkpoint 专项：256 页、1 MiB 段、`sync=true`，测一次刷盘 + checkpoint 记录 + 回收：

| 语言 | 4096 页 | 16384 页 |
| --- | --- | --- |
| Rust | 11.4 ms / 88.1 MiB/s | 24.5 ms / 163.7 MiB/s |
| C++ | 11.6 ms / 86.9 MiB/s | 22.6 ms / 178.1 MiB/s |
| Go | 9.4 ms / 106.6 MiB/s | 14.8 ms / 272.0 MiB/s |
| Zig | 16.8 ms / 59.7 MiB/s | 38.0 ms / 105.6 MiB/s |

数值同上表环境；`PageStore.stats()` 可现场看页数、脏页、命中率与 WAL 字节。

arm64（Apple M5 Pro / macOS 27.2.1，APFS）另测一轮：提交 4096 页 `sync=1` 为 Rust 322 / C++
9130 / Go 258 / Zig 9415 commits/s，`sync=0` 为 8688 / 25809 / 40229 / 22124；checkpoint 4096 页
为 Rust 65.5 / C++ 348.9 / Go 81.4 / Zig 347.6 MiB/s。Rust / Go 的 `sync=1` 比 Zig / C++ 慢
25–30×，`fsync` 调用面本次未统一，只做同语言内的对照。负载、构建命令与完整结果见
[labs/bench/wal/README.md](../../labs/bench/wal/README.md)（索引）与
[amd64.md](../../labs/bench/wal/amd64.md) / [arm64.md](../../labs/bench/wal/arm64.md)。

### 4.6 契约 / 一致性测试

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| 同一操作序列产出一致 | `panshi/wal/fixtures/golden.json`，由 `golden_test.py`、`store.rs`、`wal_test.go`、`wal_test.cpp` 与 `wal_test.zig` 消费 | 数据文件与每个 WAL 段的 sha256、段头与首条记录的前 120 字节逐字节相同 | `python -m panshi.wal.golden_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/ -run TestGolden` ＋ `ctest -R panshi_wal` ＋ `zig test panshi/wal/wal_test.zig` |
| 增量 + checkpoint + 段轮转 + 撕裂尾部 | `panshi/wal/fixtures/golden_matrix.json`，由同一组用例消费 | 数据文件与每段 sha256 一致；截断末段 5 字节后恢复页数、首页前缀与数据文件 sha 一致 | 同上（Go 追加 `-run 'TestGolden|TestGoldenMatrix'`） |
| 跨进程读者仅见已提交状态 | `store_test.py` 的子进程、`wal_reader_process_test.go`、`wal_test.cpp` 的 `--reader-helper`、`store.rs` 的 `reader_process_helper`、`wal_process_test.zig` 与 `reader_child.zig` | 独立进程持续刷新并读页，不出现未提交值，水位单调且推进到写入后的提交末尾 | `python -m panshi.wal.store_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/` ＋ `ctest -R panshi_wal` ＋ `zig build test` |
| 撕裂尾部逐字节穷举 | `store_test.py`、`store.rs`、`wal_tear_test.go`、`wal_test.cpp`、`wal_test.zig` | 最后一段的每个截断点要么恢复出前缀且页可读，要么报格式 / 损坏错误；页数不回退，完整段恢复 3 页 | `python -m panshi.wal.store_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/` ＋ `ctest -R panshi_wal` ＋ `zig build test` |
| checkpoint 跨并发提交 | `store_test.py` 的异步 checkpoint 用例 | checkpoint 记录写在并发提交之后，`redo_lsn` 仍指向取快照时的 WAL 末尾；重开后两个提交都可见，且 checkpoint 期间提交不被阻塞 | `python -m panshi.wal.store_test` |
| 身份不匹配的拒绝 | `reader_test.py` / `reader.rs` / `wal_branch_test.go` / `wal_test.cpp` / `wal_test.zig` | 页大小、段大小、库标识各报格式错误 | `python -m panshi.wal.reader_test` ＋ `cargo test -p panshi wal` ＋ `go test ./panshi/wal/` ＋ `ctest -R panshi_wal` ＋ `zig test panshi/wal/wal_test.zig` |

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 无 | 当前审计项均已落地 | — | — | #150 | — |
