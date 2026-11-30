# bench：slab_mt 与 mimalloc 的自计时基准

同一个池（`mpr/base/slab_mt.zig`）与 mimalloc 1.9.5 的分配/释放开销对比。两边**各用自己的原生
工具链构建、各测各的**：Zig 侧直接 import `slab_mt`，mimalloc 侧用 mimalloc 自带的 CMake 工程编
静态库、由 MSVC 编译 C++ harness；没有跨语言绑定，也没有把 mimalloc 包进 Zig。

比较三份实现：Zig 版 `slab_mt.zig`、C11 版 `slab_mt.c`、mimalloc 1.9.5。Rust 单线程池
`mpr/base/slab.rs` 不在本基准范围。三份实现各用原生工具链构建、各测各的，没有跨语言绑定。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64 |
| Zig | 0.17.1，`-O ReleaseFast` |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`） |
| mimalloc | 1.9.5，静态库，`MI_OVERRIDE=OFF`（不覆盖 CRT 的 `malloc`） |

## 负载

三个 harness 使用同一组常量，计时单位是**一次分配 + 一次释放**（`ns_per_pair`）：

| 项 | 值 |
| --- | --- |
| `churn` 尺寸 | 16 / 64 / 256 / 1024 / 8192 字节 |
| `churn` 次数 | 2,000,000 / 2,000,000 / 1,000,000 / 1,000,000 / 200,000 |
| `batch` | 4096 块 × 256 字节，分配完再整批释放，200 轮 |
| `threads` | 1 / 2 / 4 / 8 线程，每线程 500,000 次（64 字节） |
| 采样 | 每个场景重复 5 次取中位数；下表取 5 轮轮转（每个 harness 各跑一次算一轮）的最小值 |

不访问分配到的内存内容，只挡住编译器消除（Zig `doNotOptimizeAway`、C++ `volatile` 指针）。
多线程的 `ns_per_pair` 是**整机聚合值**（wall time ÷ 所有线程的总对数），越低吞吐越高。
三个 harness 都附带 CRT `malloc` 作为量级锚点。

`slab_mt` 使用模块默认配置：64 KiB 页、8 字节最小槽。

## 运行

```bash
# slab_mt（Zig 原生）
zig build slab-mt-bench -Doptimize=ReleaseFast

# slab_mt（C11 原生，MSVC /GL /LTCG）
cmake -S labs/bench/pool/slab_c -B build/labs-bench-pool-slab-c -G "Visual Studio 17 2022" -A x64 \
      -DMIMALLOC_DIR=<mimalloc 源码目录>
cmake --build build/labs-bench-pool-slab-c --config Release
ctest --test-dir build/labs-bench-pool-slab-c -C Release
build/labs-bench-pool-slab-c/Release/slab-mt-c-bench.exe

# mimalloc（自带 CMake 工程，MSVC 原生）
cmake -S labs/bench/pool/mimalloc -B build/labs-bench-pool-mimalloc -G "Visual Studio 17 2022" -A x64 \
      -DMIMALLOC_DIR=<mimalloc 源码目录>
cmake --build build/labs-bench-pool-mimalloc --config Release
build/labs-bench-pool-mimalloc/Release/mimalloc-bench.exe
```

两者都向终端打印 `allocator=... scenario=... size=... threads=... ns_per_pair=...`，可直接对表。

## 结果

### 三份实现横向对比（ns / 分配+释放对）

| 场景 | slab_mt（Zig） | slab_mt（C11） | mimalloc |
| --- | --- | --- | --- |
| churn 16 B | 5.69 | 7.00 | 5.98 |
| churn 64 B | 5.51 | 7.12 | 5.86 |
| churn 256 B | 5.71 | 7.09 | 7.24 |
| churn 1 KiB | 5.74 | 7.10 | 7.75 |
| churn 8 KiB | 5.42 | 7.01 | 12.18 |
| batch 256 B | 6.52 | 7.68 | 5.57 |
| threads 1 | 5.88 | 6.81 | 6.48 |
| threads 2 | 3.17 | 3.43 | 3.42 |
| threads 4 | 1.84 | 1.90 | 1.92 |
| threads 8 | 1.16 | 1.29 | 1.49 |

Zig 列来自 Zig 原生 harness（直接 import，编译期可内联）；C 列来自 C harness（C API + 函数指针
分发 + MSVC /GL /LTCG）；mimalloc 列来自其原生 harness。三者结构相同（每线程堆、页内自由链、
远程释放、64 KiB 页、约 1.25 倍密集分档）。Zig 版在 256 B / 1 KiB / 8 KiB churn 上快于 mimalloc，
16 / 64 B 与 batch 与之同档或略慢；C11 版慢于 Zig 版约 1.2–1.3 倍，与 mimalloc 同档。

多线程行是**聚合值**：`ns_per_pair = wall / (threads × ops)`，随线程数下降是吞吐摊薄，不是单次变快。
换算成每线程延迟：Zig 版 5.9 → 9.3 ns（8 线程），C 版 6.8 → 10.3 ns，mimalloc 6.5 → 11.9 ns；
三者每线程都在 6–12 ns，聚合吞吐接近线性。

三个 harness 的 CRT `malloc` 基线：churn 24–35 ns、batch 99–144 ns、threads 5–37 ns（聚合）。

batch 的差异在多次运行间波动（slab 7.4–10.5、mimalloc 7.1–8.1 ns），拆分计时显示两边的分配段与
释放段各自持平，不再作为结构差距。

## 内存开销（槽宽 vs mimalloc usable_size）

尺寸类按 8 字节一档到 64 字节，之后每个 2 的幂区间再分 4 档（步长为区间的 1/4），与 mimalloc
的分档同形。64 字节以上相邻档位最大 1.25 倍，因此单个块的内部碎片上限从 2 的幂分档的 100%
降到 25%：

| 请求字节 | slab_mt 槽宽 | mimalloc usable | 多占 |
| --- | --- | --- | --- |
| 9 | 16 | 16 | 0% |
| 17 | 24 | 32 | 省 25% |
| 33 | 40 | 48 | 省 17% |
| 65 | 80 | 80 | 0% |
| 129 | 160 | 160 | 0% |
| 257 | 320 | 320 | 0% |
| 1025 | 1280 | 1280 | 0% |
| 4097 | 5120 | 5120 | 0% |
| 8193 | 10240 | 10240 | 0% |

表由 harness 的 `memoryReport` 直接打印（`mi_usable_size` 对照 `stats.class_size`），可复跑。

**代价**：非 2 的幂槽宽不能用 `in_page & (size - 1)` 做对齐校验。实现里给每个尺寸类存一个
`ceil(2^32 / 槽宽)` 的整除因子，`free` 时用「乘高位 + 回乘」校验槽号；2 的幂的类仍走掩码，
因此基准里用到的 16 / 64 / 256 / 1 KiB / 8 KiB 五档不多付代价。尺寸类总数从 13 增到 44
（64 KiB 页），统计结构随之变化，Zig 与 C11 两版同步。

尺寸类选择在分配路径上查一张 `(size - 1) >> min_shift` 的表（64 KiB 页时 4 KiB），
省掉按区间算下标的算术分支。

## 诊断：8 KiB 与 batch 为什么慢

这两个问题在 2026-11-30 的版本上单独查过，结论如下。

### 8 KiB churn：全局 buddy 的锁总线 RMW

旧版本对 `size > page_size / 2` 的对象每次都走全局 buddy：`popPage` 的 `cmpxchg`、释放时的
`popExact` + `pushPage`。这是 `labs/atomic`（工单 #136）里 T2 的情形——原子变量被所有线程共享，
即使单线程也每次都要执行锁总线的读改写；64 位原子在 x86 上是锁自由的，不是 #136 的 T1
「非锁自由退化」，但 `lock cmpxchg` 的延迟与缓存行独占仍然每对操作付 3–4 次。

修复：给每个线程堆加**按阶的大对象缓存**（`large_head[order]`），分配先取本地块，释放回本地块；
只有本地缓存空/满时才碰全局 buddy。8 KiB（4 KiB 页时是 2 页）从 39.1 ns 降到 14.6 ns；改用
64 KiB 页后 8 KiB 变成槽位类，进一步到约 5.8 ns。

### 基准自身的缓存行陷阱（已修）

初版 C++ harness 用 `volatile void* g_sink` 挡优化，所有线程每次分配都写这同一个全局指针；
它落在一条缓存行上，8 线程时变成 #136 T2/T3 的缓存行颠簸，mimalloc 的线程数因此完全不改善
（7.4 → 8.4 聚合）。改成 `thread_local volatile void*` 后 mimalloc 恢复伸缩（6.4 → 1.23），
与 slab_mt 的 6.7 → 1.12 同档。Zig harness 用的是 `doNotOptimizeAway`，不产生共享写，没有这个问题。

### C11 版：运行时除法（已修）

C 版最初的 churn 是 10–12 ns，比 Zig 慢近一倍。逐个排查后不是原子操作：`heap_free` 里
`offset / pool->page_size` 的除数来自运行时字段，MSVC 生成硬件 `div`，每次释放付 20–40 个周期。
`page_size` 本来就是 2 的幂，改成缓存 `page_shift` 后用 `offset >> page_shift`、`in_page &
(page_size - 1)`，C 版降到 6.0–6.3 ns；Zig 侧做同样替换后从 5.8 降到 5.2–5.7 ns。这一项与
#136 的原子陷阱无关，纯粹是编译器不知道除数是 2 的幂。

### batch：页大小

旧版本 4 KiB 页，4096 块 × 256 字节要绑定 256 页，每轮在 256 个页之间切换；页元数据、页链与
块本身的工作集都比 64 KiB 页大一个量级。用同一份代码把 `page_size` 改成 65536 做对照，batch 从
70.2 ns 降到 15.7 ns，确认主因是页粒度；再把 64 KiB 定为模块默认页并让批量在预热后复用同一组
16 页，steady-state 到约 6.4 ns。mimalloc 的页也是 64 KiB。

剩余差距（batch 6.4 vs 5.2，约 1.2×）主要在每块都要写一次自由链指针与页内链切换；这是下一步的事，
不再是结构性问题。

## Python 绑定：ctypes 与 CPython 扩展

引擎之外还有一层绑定开销。同一台机器、64 字节分配+释放，单线程循环 20 万次取最小：

| 绑定 | `free` | 分配+释放 | 相对 |
| --- | --- | --- | --- |
| `ctypes`（`slab_mt.py`，引擎为 Zig 动态库） | 478.6 ns | 1316.7 ns | 1.0× |
| CPython 扩展（`_slab_mt.c`，引擎为 `slab_mt.c`） | 49.9 ns | 57.4 ns | 22.9× |

测量方式是 `time.perf_counter_ns` 包住「同一段循环」，5 轮取最小；两种绑定各建一个
64 MiB 的池、跑同样的 `alloc(64)` + `free(offset)`。引擎本身只占几纳秒，`ctypes` 的差距来自
libffi 编组与每次的 `byref` 包装；扩展里是普通 C 调用，每线程堆存在 `Py_tss_t` 里，
也不再走 `threading.local()` 的属性查找。

## 口径与边界

- 只做同机、同次运行的相对比较；绝对值受 CPU 频率、后台负载影响，单点波动约 ±20%。
- slab_mt 返回池内偏移，mimalloc 返回指针；两边都只计一次分配调用 + 一次释放调用，不含内容访问。
- mimalloc 静态库以 `MI_OVERRIDE=OFF` 构建，基准里的 `malloc` 是真正的 CRT 基线，不是 mimalloc 的转发。
- `slab_mt` 的线程堆上限默认 64（基准里调到 512，避免多轮重复建线程耗尽）；页回收、线程堆语义见
  [../../../mpr/base/slab_mt.md](../../../mpr/base/slab_mt.md) §2。本基准只度量时间，不度量常驻内存。
