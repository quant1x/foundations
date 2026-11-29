# wal：以 WAL 为核心的崩溃安全页存储

固定页的数据文件 + 追加式 WAL：写事务在私有页副本上修改，提交时把变化页的整页镜像写进 WAL，
`fsync` 成功后才发布到缓冲池；脏页按写前规则刷回数据文件，checkpoint 推进 redo 点并回收整段。
Python 是 spec，Rust 是生产实现；语义对照、配置与测试见 [wal.md](wal.md)。

**收什么**：页缓冲、页分配、脏页刷盘、checkpoint 写回、崩溃恢复、WAL 段管理。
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
let mut store = PageStore::open("data/ledger", config, None)?;

let mut tx = store.begin();
let page = tx.allocate()?;
tx.get(page)?[..8].copy_from_slice(b"record-1");
tx.commit()?;

assert_eq!(&store.get(page)?[..8], b"record-1");
store.checkpoint()?;
```

配置由业务侧传入，默认值只是可移植基线（`page_size=4096`）；Python 侧单机自用可显式传
`mpr.base.device.os_page_size()` 换取本机 I/O 粒度，代价是该库不再跨平台通用；Rust 侧按显式值配置。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 包标记与模块说明 |
| [errors.py](errors.py) | 异常体系：格式、损坏、已回收、尺寸、状态 |
| [format.py](format.py) | 段头、记录头、页 0 头的编解码，LSN 换算，CRC-32C |
| [log.py](log.py) | 段追加、轮转、`fsync`、整段回收、崩溃后复位 |
| [reader.py](reader.py) | 只读扫描、批次聚合、撕裂定位 |
| [pager.py](pager.py) | 数据文件、缓冲池、脏页写回与写前规则 |
| [store.py](store.py) | `PageStore` / `PageTx`：事务、分配、提交、checkpoint、恢复 |
| [format_test.py](format_test.py) … [store_test.py](store_test.py) | Python 用例（共 215 项） |
| [golden_test.py](golden_test.py) | 跨语言金样本校验 |
| [fixtures/golden.json](fixtures/golden.json) | 固定配置与操作序列的字节摘要 |
| [mod.rs](mod.rs) | Rust 模块声明 |
| [errors.rs](errors.rs) / [format.rs](format.rs) / [log.rs](log.rs) | Rust 对等实现 |
| [reader.rs](reader.rs) / [pager.rs](pager.rs) / [store.rs](store.rs) | Rust 对等实现与内联用例 |
| [wal.go](wal.go) / [log.go](log.go) / [reader.go](reader.go) / [pager.go](pager.go) / [store.go](store.go) / [io.go](io.go) | Go 实现（`package wal`），语义以 Python 为 spec |
| [wal_test.go](wal_test.go) … [wal_matrix_test.go](wal_matrix_test.go) | Go 用例（105 项，语句覆盖 100%） |
| [wal.md](wal.md) | 模块文档：路线图、功能清单、依赖、测试、TODO |

**公开路径**：Python 门脸只导出 `panshi.wal` 的 `PageStore` / `StoreConfig` / 错误类型与只读扫描
类型，其余走子模块（`panshi.wal.store` / `panshi.wal.reader`）；Rust 不做再导出，路径为
`panshi::wal::store::PageStore`、`panshi::wal::reader::WalReader`。

## 上下游

- **上游**：无三方运行时依赖；Python 侧可按需引用 `mpr` 的通用能力（如 `mpr.base.device.os_page_size`，
  只作本机调优提示）。
- **下游**：暂无模块依赖 `panshi.wal`，首个调用方接入后在此登记。

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。改动格式的任一字
段都要同步升 `FORMAT_VERSION` 并更新 [wal.md](wal.md) §2 与金样本；临时脚本放仓库根 `temp/`，
层级复刻源码结构（§3.5）。
