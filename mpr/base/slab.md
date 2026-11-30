# `slab`：固定容量的分级内存池

按页切分固定容量的池：小对象按 2 的幂分级切槽，大对象取连续整页，整池可一次性释放。
偏移以字节计（`0 <= offset < capacity`），同一串操作在 Python spec 与 Rust 实现里得到同一组偏移，
可跨语言逐值对拍。池不持有锁，单线程语义。

## 1. 路线图

**当前位置与下一步**：Python spec 与 Rust 生产实现均已落地，跑同一批用例（含固定偏移快照）；
C++ / Go / Zig 未落地，Python 侧已导出 `mpr.base.SlabPool`。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/base/slab.py` | 已落地 | 语义、API 与失败口径以它为准 |
| 生产实现 | Rust（生产） | `mpr/base/slab.rs`（`mpr::base::slab`） | 已落地 | `SlabPool::new` 返回 `Result`，错误为 `PoolError` |
| 扩展 | C++（存量依赖） | — | 未落地 | 见 §5 TODO |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 见 §5 TODO |
| 扩展 | Zig（技术储备） | — | 未落地 | 见 §5 TODO |

## 2. 功能清单

**统一口径**：

- **单位**：容量、页大小、偏移、统计一律以字节计；偏移按 `u64` 语义穿过语言边界。
- **尺寸类**：`size <= page_size / 2` 走槽位，槽宽为不小于请求的 2 的幂（`8`、`16`、…、`page_size / 2`）；
  `size > page_size / 2` 走整页，页数为 `ceil(size / page_size)`。
- **对齐**：槽位偏移按槽宽对齐，大对象按页对齐；`free` 只接受分配时返回的偏移。
- **失败口径**：Python 抛 `ValueError`（参数非法、偏移越界 / 错对齐 / 指向续页或空闲槽）与
  `MemoryError`（池耗尽）；Rust 返回 `PoolError::InvalidSize` / `InvalidPointer` / `OutOfMemory`，
  一一对应。不支持或非法时都不返回假值、不静默忽略。
- **统计**：`bytes_used` 槽位按槽宽计、大对象按整页计；`bytes_free = capacity - bytes_used`，含碎片，
  不保证能同时满足一次分配；`slots` 按槽宽升序，`reqs` 含失败请求，`fails` 只记池耗尽。
- **线程模型**：单线程语义，池内不加锁；Rust 以 `&mut self` 约束独占，Python 由调用方加锁。
- **不涉及**：跨进程共享内存、`mmap` 后备存储、内存清零以外的数据保持承诺。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 建池与参数校验 | `SlabPool` | `SlabPool::new` | — | — | — | 已落地 |
| 槽位 / 大对象分配 | `alloc` | `alloc` | — | — | — | 已落地 |
| 清零分配 | `alloc_zeroed` | `alloc_zeroed` | — | — | — | 已落地 |
| 释放 | `free` | `free` | — | — | — | 已落地 |
| 整池释放 | `reset` | `reset` | — | — | — | 已落地 |
| 池内字节读写 | `write` / `read` | `write` / `read` | — | — | — | 已落地 |
| 统计快照 | `stats` | `stats` | — | — | — | 已落地 |
| 容量 / 页大小 / 最小槽 | `capacity` / `page_size` / `min_shift` | `capacity()` / `page_size()` / `min_shift()` | — | — | — | 已落地 |

## 3. 依赖

**出向依赖（本模块依赖的东西）**：本模块无三方运行时依赖 —— Python 只用标准库（`dataclasses`），
Rust 只用标准库。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `mpr.base` 的按需加载表 | 导出 `SlabPool`（`_api.py`） | 只做再导出，不改变语义 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/base/slab_test.py` | 10 | `python -m mpr.base.slab_test` |
| Rust | `mpr/base/slab.rs` 内联 `mod tests` | 10 | `cargo test -p quant1x-mpr --lib slab` |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

两边用例同名同断言：参数校验、尺寸类与对齐、页内槽位复用、大对象跨页与混排、页段左右合并、
非法释放、池耗尽、清零与读写往返、`reset` 幂等、固定偏移快照。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛 | `python -m coverage run --source=mpr.base.slab -m mpr.base.slab_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 未设门槛 | `cargo llvm-cov -p quant1x-mpr --lib --summary-only` |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.3 重复度

本模块不涉及：本仓尚未引入 jscpd 门禁；Python 与 Rust 各一份实现是 spec → 生产的刻意重复。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/base/slab*.py` ＋ `python -m pyright mpr/base/slab*.py` | 规则集见根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy` | `cargo fmt --check` ＋ `cargo clippy -p quant1x-mpr --all-targets -- -D warnings` | |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.5 基准测试

本模块不涉及：本仓尚无 benchmark 基础设施；本模块先钉偏移布局与失败口径，吞吐不作为契约，补齐见 §5 TODO。

### 4.6 契约 / 一致性测试

固定样本：`capacity = 65536`、`page_size = 4096`、`min_shift = 3`（16 页，槽宽 8..2048）。
期望偏移只由 Python spec 得出，Rust 用例断言同一组值：

| 操作 | 期望偏移 |
| --- | --- |
| `alloc(8)` | 0 |
| `alloc(8)` | 8 |
| `alloc(16)` | 4096 |
| `alloc(24)` | 8192 |
| `alloc(2048)` | 12288 |
| `alloc(2049)` | 16384 |
| `alloc(6000)` | 20480 |
| `free(0)`、`free(8)` | — |
| `alloc(8)` | 0 |
| `alloc(5000)` | 28672 |

末态统计：`pages_free = 7`、`bytes_used = 22584`。用例位于 `slab_test.py` 的 `test_snapshot` 与
`slab.rs` 的同名用例。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| C++ / Go / Zig 对等实现 | 三种语言均无实现与用例 | 无技术阻塞，待排期 | §1 / §2 / §4.1 | #153 | 低 |
| Rust 基准 | 无 `benchmark/` 基础设施与基线 | 无技术阻塞，待排期 | §4.5 | #153 | 低 |
