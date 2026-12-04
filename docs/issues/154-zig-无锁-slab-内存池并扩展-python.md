# #154 特性[mpr/base]:Zig 无锁 slab 内存池并扩展 Python

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-30T13:54:09+01:00 |
| 关闭 | 2026-12-01T01:10:22+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/154 |

## 正文

## 一、背景

`mpr/base/slab` 是单线程池，`alloc` / `free` 不加锁，多线程共用必须由调用方串行。需要一个可被多线程
同时使用的 slab 池，并且要按 mimalloc 的核心思路做：**每线程堆 + 页内自由链 + 页级远程释放**，而不是
「全局自由链套一层 CAS」。

## 二、需求

1. `mpr/base/slab_mt.zig` 新增 `Pool` 与 `Heap`：每线程从池里领一个堆，`Heap.alloc` / `Heap.free`
   快路径只碰本线程的页内自由链，没有原子操作、位图或锁。
2. 非属主线程释放压到目标页的 `remote_free` 原子链，属主在本地链为空时收编。
3. 空页（空闲块数等于槽数）在没有空闲页时回收进 buddy，可再绑定到任意尺寸类。
4. 大对象走 buddy，页数向上取整到 2 的幂，释放时与同阶栈顶的伙伴合并。
5. 导出 C ABI：`slab_mt_new` / `_destroy` / `_heap_new` / `_heap_alloc` / `_heap_alloc_zeroed` /
   `_heap_free` / `_reset` / `_read` / `_write` / `_stats`；错误码与 Zig `error` 一一对应。
6. `mpr/base/slab_mt.py` 用 `ctypes` 绑定为 `SharedSlabPool`，线程堆由 `threading.local()` 隐藏；
   `free` 可在任意线程调用；`zig build slab-mt-lib` 产出动态库。
7. `labs/bench` 增加基准：`slab_mt`（Zig 原生）、C11 版与 mimalloc（自带 CMake 工程、MSVC 原生）
   **各测各的**，同一组负载、同机对表，不做跨语言绑定。
8. 尺寸类改为密集分档：8 字节一档到 64 字节，之后每个 2 的幂区间再分 4 档（约 1.25 倍），单块内部碎片
   上限从 2 的幂分档的 100% 降到 25%；`free` 的对齐校验对非 2 的幂槽宽用 `ceil(2^32/槽宽)` 回乘，
   不放弃错对齐检测。`mpr/base/slab_mt.c` / `.h` 同步。

## 三、不在本次范围

- Rust / C++ / Go 对等实现。
- 线程堆的遗弃与接管（线程退出后堆保留到 `reset`）。
- CPython C 扩展与 wheel 打包动态库。

## 四、验收

- `zig build test` 全绿（12 项），含跨线程释放收编、空页回收、密集分档碎片上限、8 线程压力与偏移唯一性。
- `zig build slab-mt-lib` 产出动态库；`python -m mpr.base.slab_mt_test` 全绿（12 项）。
- `zig build slab-mt-bench -Doptimize=ReleaseFast` 可跑；mimalloc 基准由其 CMake 工程构建；
  `labs/bench/README.md` 给出负载、命令、同机结果与结论。
- 小对象单线程与 mimalloc 同档或更快；多线程聚合吞吐随核数增长（不再出现线程越多越慢）。
- `zig fmt --check`、`ruff`、`pyright` 干净；既有 `python -m mpr.base.slab_test` 不回退。
- `slab_mt.md` 写明线程堆、页回收、重复释放不检测、`reset` / `stats` 需静默等口径，以及
  「Zig 为实现源、Python 为绑定」的角色例外。

## 评论（0）
