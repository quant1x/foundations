# bench：slab_mt 与 mimalloc 的自计时基准

同一个池（`mpr/base/slab_mt.zig`）与 mimalloc 1.9.5 的分配/释放开销对比。两边**各用自己的原生
工具链构建、各测各的**：Zig 侧直接 import `slab_mt`，mimalloc 侧用 mimalloc 自带的 CMake 工程编
静态库、由 MSVC 编译 C++ harness；没有跨语言绑定，也没有把 mimalloc 包进 Zig。

只比较 `slab_mt`（Zig 版）。Rust 单线程池 `mpr/base/slab.rs` 不在本基准范围。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64 |
| Zig | 0.17.1，`-O ReleaseFast` |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`） |
| mimalloc | 1.9.5，静态库，`MI_OVERRIDE=OFF`（不覆盖 CRT 的 `malloc`） |

## 负载

两个 harness 使用同一组常量，计时单位是**一次分配 + 一次释放**（`ns_per_pair`）：

| 项 | 值 |
| --- | --- |
| `churn` 尺寸 | 16 / 64 / 256 / 1024 / 8192 字节 |
| `churn` 次数 | 2,000,000 / 2,000,000 / 1,000,000 / 1,000,000 / 200,000 |
| `batch` | 4096 块 × 256 字节，分配完再整批释放，200 轮 |
| `threads` | 1 / 2 / 4 / 8 线程，每线程 500,000 次（64 字节） |
| 采样 | 每个场景重复 5 次取中位数；下表取连续 3 次运行的最小值 |

不访问分配到的内存内容，只挡住编译器消除（Zig `doNotOptimizeAway`、C++ `volatile` 指针）。
多线程的 `ns_per_pair` 是**整机聚合值**（wall time ÷ 所有线程的总对数），越低吞吐越高。
两个 harness 都附带 CRT `malloc` 作为量级锚点。

## 运行

```bash
# slab_mt（Zig 原生）
zig build slab-mt-bench -Doptimize=ReleaseFast

# mimalloc（自带 CMake 工程，MSVC 原生）
cmake -S labs/bench/mimalloc -B build/labs-bench-mimalloc -G "Visual Studio 17 2022" -A x64 \
      -DMIMALLOC_DIR=<mimalloc 源码目录>
cmake --build build/labs-bench-mimalloc --config Release
build/labs-bench-mimalloc/Release/mimalloc-bench.exe
```

两者都向终端打印 `allocator=... scenario=... size=... threads=... ns_per_pair=...`，可直接对表。

## 结果

### churn（单线程，ns / 分配+释放对）

| 请求字节 | slab_mt | mimalloc | 相对 |
| --- | --- | --- | --- |
| 16 | 7.55 | 7.64 | 快 1% |
| 64 | 7.20 | 8.05 | 快 11% |
| 256 | 6.40 | 8.98 | 快 29% |
| 1024 | 6.41 | 9.78 | 快 34% |
| 8192 | 39.06 | 15.17 | 慢 2.6× |

小对象（≤1 KiB）已经与 mimalloc 同档或更快：快路径只碰本线程的页内自由链，没有原子操作、没有位图。
8 KiB 走的是全局 buddy（原子 CAS + 拆分/合并），仍明显落后。

### batch 与多线程（ns / 分配+释放对）

| 场景 | slab_mt | mimalloc |
| --- | --- | --- |
| batch（256 字节，4096 块 × 200 轮） | 46.8 | 5.9 |
| threads 1（64 字节） | 7.07 | 7.68 |
| threads 2 | 3.61 | 7.57 |
| threads 4 | 1.93 | 7.97 |
| threads 8 | 1.46 | 9.29 |

- **多线程**：slab_mt 的聚合开销随线程数下降（7.07 → 1.46，约 4.8× 吞吐提升），每个线程基本保持
  7–12 ns；这是每线程堆 + 页内自由链的直接结果。旧实现（全局自由链）在同一负载下是 30 → 227 ns，
  线程越多越慢。
- **batch**：slab_mt 明显慢于 mimalloc。批量分配会绑定 256 个页、跨页工作集超过 L2；mimalloc 的
  线程本地页队列与更大的页（64 KiB）把元数据和数据局部性都压得更好。这一项还没有对齐。
- 两个 harness 的 CRT `malloc` 基线：churn 26–31 ns、batch 96–113 ns、threads 5.7–36 ns（聚合）。

## 结论

- 重写后的小对象快路径达到了设计目标：**单线程与 mimalloc 同档，多线程聚合吞吐随核数增长**，
  不再有旧实现「所有线程 CAS 同一个全局头」的瓶颈。
- 剩余差距在**大对象与批量页管理**：8 KiB 与 batch 仍走全局 buddy / 页绑定，下一步应把大对象与
  空闲页也做进线程堆（mimalloc 的 large page 与 page queue 做法），再复测。

## 口径与边界

- 只做同机、同次运行的相对比较；绝对值受 CPU 频率、后台负载影响，单点波动约 ±20%。
- slab_mt 返回池内偏移，mimalloc 返回指针；两边都只计一次分配调用 + 一次释放调用，不含内容访问。
- mimalloc 静态库以 `MI_OVERRIDE=OFF` 构建，基准里的 `malloc` 是真正的 CRT 基线，不是 mimalloc 的转发。
- `slab_mt` 的线程堆上限默认 64（基准里调到 512，避免多轮重复建线程耗尽）；页回收、线程堆语义见
  [../../mpr/base/slab_mt.md](../../mpr/base/slab_mt.md) §2。本基准只度量时间，不度量常驻内存。
