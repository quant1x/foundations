# wal：以 WAL 为核心的崩溃安全页存储

固定页的数据文件 + 追加式 WAL：写事务在私有页副本上修改，提交时把变化页的整页镜像写进 WAL，
追加完成后发布到缓冲池并释放事务位，`commit` 等本批落盘后返回；并发提交共享同一次 `fsync`。
脏页按写前规则刷回数据文件，每页 CRC 存在旁路表，后台线程按阈值 checkpoint 并分批回收整段。只读视图
可从自己的水位增量跟随，读到数据文件页时校验 CRC。
Python 是 spec，Rust 是生产实现，Go、C++ 与 Zig 是对等实现；语义对照、配置与测试见 [wal.md](wal.md)。

**收什么**：页缓冲、页分配、脏页刷盘、checkpoint 写回、崩溃恢复、WAL 段管理、并发提交、读者增量跟随。
**不收什么**：页内结构（槽位页、B 树）、SQL 与 MVCC、多进程共享索引、复制协议。
消息同步若走"逻辑同步"（同步消息本身），各 broker 的页大小可以不同；若走"物理同步"
（搬运数据文件或 WAL 段），页大小、段大小、格式版本与 `store_id` 必须一致。

```python
from panshi.wal import PageStore, StoreConfig

config = StoreConfig(page_size=4096, segment_size=16 << 20, pool_bytes=64 << 20)
store = PageStore("data/ledger", config)

tx = store.begin()
page = tx.allocate()
tx.get(page).data[:8] = b"record-1"
tx.commit()                      # 返回提交 LSN

print(store.get(page)[:8])       # b"record-1"
store.checkpoint()               # 刷盘 + 推进 redo + 回收整段
```

```rust
use panshi::wal::store::{PageStore, StoreConfig};

let config = StoreConfig {
    page_size: 4096,
    segment_size: 16 << 20,
    pool_bytes: 64 << 20,
    ..StoreConfig::default()
};
let store = PageStore::open("data/ledger", config, None)?;

let mut tx = store.begin()?;
let page = tx.allocate()?;
tx.get(page)?[..8].copy_from_slice(b"record-1");
tx.commit()?;

assert_eq!(&store.get(page)?[..8], b"record-1");
store.checkpoint()?;
```

```zig
const std = @import("std");
const wal = @import("panshi_wal");

// io 与 allocator 由调用方提供
const config = wal.StoreConfig{ .page_size = 4096, .segment_size = 16 << 20, .pool_bytes = 64 << 20 };
var store = try wal.PageStore.open(io, allocator, "data/ledger", config, null);
defer store.deinit();

const tx = try store.begin();
defer tx.deinit();
const page = try tx.allocate();
@memset(try tx.get(page), 0x31);
_ = try tx.commit();
_ = try store.checkpoint();
```

```cpp
#include "panshi/wal/store.h"

panshi::wal::StoreConfig config;
config.page_size = 4096;
panshi::wal::PageStore store("data/ledger", config);

auto tx   = store.begin();
auto page = tx->allocate();
auto view = tx->get(page);
std::fill(view.begin(), view.begin() + 8, std::uint8_t{0x31});
tx->commit();

store.checkpoint();
```

配置由业务侧传入，默认值只是可移植基线（`page_size=4096`）；Python 侧单机自用可显式传
`mpr.base.device.os_page_size()` 换取本机 I/O 粒度，代价是该库不再跨平台通用；Rust / Go / C++ 侧按
显式值配置。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 包标记与模块说明 |
| [errors.py](errors.py) | 异常体系：格式、损坏、已回收、尺寸、状态 |
| [format.py](format.py) | 段头、记录头、页 0 头的编解码，LSN 换算，CRC-32C |
| [log.py](log.py) | 段追加、轮转、`fsync`、整段回收、崩溃后复位 |
| [reader.py](reader.py) | 只读扫描、批次聚合、撕裂定位 |
| [pager.py](pager.py) | 数据文件、缓冲池、脏页写回与写前规则 |
| [store.py](store.py) | `PageStore` / `PageTx`：事务、分配、提交、checkpoint、恢复；`StoreReader`：只读视图与增量跟随 |
| [lock.py](lock.py) | 整文件锁：共享 / 排它、阻塞 / 非阻塞 |
| [format_test.py](format_test.py) … [store_test.py](store_test.py) | Python 用例（共 323 项） |
| [lock_test.py](lock_test.py) | 文件锁用例：同进程冲突、跨进程互斥、异常清理 |
| [golden_test.py](golden_test.py) | 跨语言金样本校验 |
| [fixtures/golden.json](fixtures/golden.json) | 固定配置与操作序列的字节摘要 |
| [fixtures/golden_matrix.json](fixtures/golden_matrix.json) | 增量 + checkpoint + 段轮转 + 撕裂尾部的组合摘要 |
| [mod.rs](mod.rs) | Rust 模块声明 |
| [errors.rs](errors.rs) / [format.rs](format.rs) / [log.rs](log.rs) | Rust 对等实现 |
| [reader.rs](reader.rs) / [pager.rs](pager.rs) / [store.rs](store.rs) | Rust 对等实现与内联用例 |
| [lock.rs](lock.rs) | Rust 的整文件锁：共享 / 排它、阻塞 / 非阻塞 |
| [wal.go](wal.go) / [log.go](log.go) / [reader.go](reader.go) / [pager.go](pager.go) / [store.go](store.go) / [io.go](io.go) | Go 实现（`package wal`），语义以 Python 为 spec；`StoreReader` 在 `store.go` |
| [lock.go](lock.go) / [lock_unix.go](lock_unix.go) / [lock_windows.go](lock_windows.go) | Go 的整文件锁：共享 / 排它、阻塞 / 非阻塞 |
| [wal_test.go](wal_test.go) … [wal_store_reader_edge_test.go](wal_store_reader_edge_test.go) | Go 用例（172 项，语句覆盖 100%） |
| [wal_group_test.go](wal_group_test.go) | Go 组提交用例：并发提交、`fsync` 失败、checkpoint/close 等待 |
| [wal_crash_test.go](wal_crash_test.go) | Go 崩溃矩阵：提交三阶段与 checkpoint 两阶段 |
| [wal_reader_process_test.go](wal_reader_process_test.go) | Go 跨进程读者压力：子进程读者跟随写者 |
| [wal_tear_test.go](wal_tear_test.go) | Go 撕裂尾部穷举：最后一段逐字节截断后重开 |
| [wal.h](wal.h) / [wal.cpp](wal.cpp) | C++ 的常量、异常、编解码、LSN 换算与 CRC-32C |
| [file.h](file.h) / [file.cpp](file.cpp) | C++ 的按偏移读写、截断、`fsync` |
| [log.h](log.h) / [log.cpp](log.cpp) | C++ 的段追加、轮转、整段回收、崩溃后复位 |
| [reader.h](reader.h) / [reader.cpp](reader.cpp) | C++ 的只读扫描、批次聚合、撕裂定位 |
| [pager.h](pager.h) / [pager.cpp](pager.cpp) | C++ 的缓冲池、脏页合并写回与写前规则 |
| [store.h](store.h) / [store.cpp](store.cpp) | C++ 的 `PageStore` / `PageTx`；`StoreReader`：只读视图 |
| [lock.h](lock.h) / [lock.cpp](lock.cpp) | C++ 的整文件锁：共享 / 排它、阻塞 / 非阻塞 |
| [wal_test.cpp](wal_test.cpp) | C++ 用例（272 项，含金样本逐字节对拍、跨进程锁与跨进程读者） |
| [wal.zig](wal.zig) | Zig 的常量、错误集、编解码、LSN 换算与 CRC-32C |
| [log.zig](log.zig) | Zig 的段追加、轮转、整段回收、崩溃后复位 |
| [reader.zig](reader.zig) | Zig 的只读扫描、批次聚合、撕裂定位 |
| [pager.zig](pager.zig) | Zig 的缓冲池、脏页合并写回与写前规则 |
| [store.zig](store.zig) | Zig 的 `PageStore` / `PageTx`；`StoreReader`：只读视图 |
| [lock.zig](lock.zig) | Zig 的整文件锁：共享 / 排它、阻塞 / 非阻塞 |
| [wal_test.zig](wal_test.zig) | Zig 用例（27 项，含金样本逐字节对拍） |
| [reader_child.zig](reader_child.zig) | Zig 跨进程读者的子进程入口 |
| [wal_process_test.zig](wal_process_test.zig) | Zig 跨进程读者压力（随 `zig build test` 运行） |
| [../../labs/bench/wal/wal_bench.rs](../../labs/bench/wal/wal_bench.rs) / [../../labs/bench/wal/wal_bench.cpp](../../labs/bench/wal/wal_bench.cpp) | Rust / C++ 提交与 checkpoint 基准 |
| [../../labs/bench/wal/wal_bench_test.go](../../labs/bench/wal/wal_bench_test.go) / [../../labs/bench/wal/wal_bench.zig](../../labs/bench/wal/wal_bench.zig) | Go / Zig 提交与 checkpoint 基准 |
| [wal.md](wal.md) | 模块文档：路线图、功能清单、依赖、测试、TODO |

**公开路径**：Python 门脸只导出 `panshi.wal` 的 `PageStore` / `StoreReader` / `StoreConfig` / 错误类型与只读扫描
类型，其余走子模块（`panshi.wal.store` / `panshi.wal.reader`）；Rust 不做再导出，路径为
`panshi::wal::store::PageStore`、`panshi::wal::store::StoreReader`、`panshi::wal::reader::WalReader`；
C++ 路径为 `panshi::wal::PageStore`、`panshi::wal::StoreReader`、`panshi::wal::WalReader`，库目标是
`panshi_wal`；Zig 的模块名是
`panshi_wal`（根文件 `panshi/wal/store.zig`），`@import("panshi_wal")` 后按
`PageStore` / `PageTx` / `StoreReader` / `WalReader` 使用。

## 上下游

- **上游**：无三方运行时依赖；Python 侧可按需引用 `mpr` 的通用能力（如 `mpr.base.device.os_page_size`，
  只作本机调优提示）。C++ 的用例用 `rapidjson` 读金样本，是测试依赖。
- **下游**：暂无模块依赖 `panshi.wal`，首个调用方接入后在此登记。

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。改动格式的任一字
段都要同步升 `FORMAT_VERSION` 并更新 [wal.md](wal.md) §2 与金样本；临时脚本放仓库根 `temp/`，
层级复刻源码结构（§3.5）。
