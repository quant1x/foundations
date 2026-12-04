# #153 特性[mpr/base]:新增 slab 内存池

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-30T13:35:00+01:00 |
| 关闭 | 2026-12-01T01:10:15+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/153 |

## 正文

## 一、背景

`mpr/base` 目前没有通用的内存分配设施，`panshi/wal` 等模块各自手工切分页缓存。需要一个与业务域无关的 slab 内存池：固定容量、按页切分、按 2 的幂分级切槽、大对象跨页、整池可一次性释放，并能在 Python spec 与 Rust 生产实现之间逐值对齐偏移。

## 二、需求

1. `mpr/base/slab.py` 新增 `SlabPool`：`alloc` / `alloc_zeroed` / `free` / `reset` / `write` / `read` / `stats`，偏移以字节计，容量与页大小由构造参数决定。
2. 槽位页按 2 的幂分级，一页只服务一个尺寸类；大对象按整页连续分配，释放时与相邻空段合并。
3. 失败口径：Python 抛 `ValueError` / `MemoryError`，Rust 返回 `PoolError`，不静默降级；单线程语义，跨线程由调用方加锁。
4. `mpr/base/slab.rs` 与 spec 同名同义，跑同一批用例；`slab.md` 按五节结构落地，C++ / Go / Zig 留列留行。
5. Python 侧导出 `mpr.base.SlabPool`。

## 三、不在本次范围

- C++ / Go / Zig 对等实现（按 §2.2 可选，文档留 `—` 与 TODO）。
- 线程安全、跨进程共享内存、`mmap` 后备存储。
- 性能基准与 benchmark 基础设施。

## 四、验收

- `python -m mpr.base.slab_test` 全绿；`cargo test -p quant1x-mpr --lib slab` 全绿，两语言对拍同一组偏移快照。
- `ruff` / `pyright` / `cargo fmt --check` / `cargo clippy -D warnings` 干净。
- `slab.md` 的路线图、功能表、用例数与实际一致；文件 UTF-8 无 BOM、LF、末尾换行。

## 评论（1）

### 1. 2026-12-01T01:10:13+01:00 · wangfeng

slab 内存池的工作已全部落地并推送（0.2.x @ 32ecb93）。

关键结论：
- 交付：#153 的单线程池被 #154 的每线程堆版本取代；#157 进一步删除了单线程实现与 `slab_mt` 命名，现在 `mpr.base.slab` 只有一套语义。
- 验收：Zig 13 项、C11 8 组 63 条断言、Python 两条绑定各 17 / 16+1 项；`zig build test` 23/23；wheel 装到独立目录后 `binding()` 为 extension。
- 基准与过程记录见 `labs/bench/pool/README.md`，结构与取舍见 `mpr/base/slab.md` §2.1 / §2.2。
