# pool：内存池的分配开销基准

比较三份实现：Zig 版 `slab.zig`、C11 版 `slab.c`、mimalloc 1.15.5。三者**各用自己的原生
工具链构建、各测各的**——Zig 侧直接 import 模块，C11 侧用 MSVC 编静态库，mimalloc 用它自带的
CMake 工程，没有跨语言绑定，也没有把 mimalloc 包进 Zig。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64 |
| Zig | 0.17.1，`-O ReleaseFast` |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`） |
| mimalloc | 1.15.5（`MI_MALLOC_VERSION 11505`），静态库，`MI_OVERRIDE=OFF`（不覆盖 CRT 的 `malloc`） |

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

`slab` 使用模块默认配置：64 KiB 页、8 字节最小槽。

## 运行

```bash
# slab（Zig 原生）
zig build slab-bench -Doptimize=ReleaseFast

# slab（C11 原生，MSVC /GL /LTCG）
cmake -S labs/bench/pool/slab_c -B build/labs-bench-pool-slab-c -G "Visual Studio 17 2022" -A x64 \
      -DMIMALLOC_DIR=<mimalloc 源码目录>
cmake --build build/labs-bench-pool-slab-c --config Release
ctest --test-dir build/labs-bench-pool-slab-c -C Release
build/labs-bench-pool-slab-c/Release/slab-c-bench.exe

# mimalloc（自带 CMake 工程，MSVC 原生）
cmake -S labs/bench/pool/mimalloc -B build/labs-bench-pool-mimalloc -G "Visual Studio 17 2022" -A x64 \
      -DMIMALLOC_DIR=<mimalloc 源码目录>
cmake --build build/labs-bench-pool-mimalloc --config Release
build/labs-bench-pool-mimalloc/Release/mimalloc-bench.exe
```

两者都向终端打印 `allocator=... scenario=... size=... threads=... ns_per_pair=...`，可直接对表。

## 结果

### 三份实现横向对比（ns / 分配+释放对）

下表来自一次会话，数值随机器状态浮动（见「测量方法上的坑」）；看相对关系，不看绝对值。
mimalloc 由 1.9.5 升到 1.15.5 后重测过一次，**不要拿这张表和上一版跨会话比**。

三列现在走**同一条调用边界**：三个 harness 都是模板下发、直接调用被测实现，Zig 侧也改成经导出的
C ABI（`slab_heap_alloc` / `slab_heap_free`），不再靠模块内联占便宜。

| 场景 | slab（Zig） | slab（C11） | mimalloc 1.15.5 |
| --- | --- | --- | --- |
| churn 16 B | 6.49 | 6.43 | 5.58 |
| churn 64 B | 6.04 | 6.37 | 5.49 |
| churn 256 B | 5.87 | 6.33 | 6.54 |
| churn 1 KiB | 5.84 | 6.22 | 6.88 |
| churn 8 KiB | 5.77 | 6.22 | 11.18 |
| batch 256 B | 6.72 | 6.63 | 5.88 |
| threads 1 | 5.86 | 6.29 | 5.54 |
| threads 2 | 3.05 | 3.33 | 2.95 |
| threads 4 | 1.80 | 1.80 | 1.72 |
| threads 8 | 1.10 | 1.12 | 1.31 |

Zig 列来自 Zig harness（经导出的 C ABI 调用）；C 列来自 C harness（同一 ABI，MSVC /GL /LTCG）；
mimalloc 列来自其原生 harness。三者结构相近（每线程堆、页内自由链、远程释放、64 KiB 页、
约 1.25 倍密集分档），调用边界一致，差值只剩实现本身。

同一边界下 Zig 与 C11 基本同速（churn 5.8–6.5 对 6.2–6.4），差的是编译器的代码生成，不是算法。
两者在 256 B / 1 KiB / 8 KiB churn 上都快于 mimalloc（6.5 / 6.9 / 11.2），16 / 64 B 与 batch
上 mimalloc 略快 0.5–1 ns。

多线程行是**聚合值**：`ns_per_pair = wall / (threads × ops)`，随线程数下降是吞吐摊薄，不是单次变快。
换算成每线程延迟：Zig 版 5.9 → 8.8 ns（8 线程），C 版 6.3 → 9.0 ns，mimalloc 5.5 → 10.5 ns；
三者每线程都在 6–11 ns，聚合吞吐接近线性。

三个 harness 的 CRT `malloc` 基线：churn 24–25 ns、batch 88–99 ns、threads 4.2–25 ns（聚合）。

batch 的差异在多次运行间波动（slab 7.4–10.5、mimalloc 7.1–8.1 ns），拆分计时显示两边的分配段与
释放段各自持平，不再作为结构差距。

## 内存开销（槽宽 vs mimalloc usable_size）

尺寸类按 8 字节一档到 64 字节，之后每个 2 的幂区间再分 4 档（步长为区间的 1/4），与 mimalloc
的分档同形。64 字节以上相邻档位最大 1.25 倍，因此单个块的内部碎片上限从 2 的幂分档的 100%
降到 25%：

| 请求字节 | slab 槽宽 | mimalloc usable | 多占 |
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

## 优化过程

按发现顺序记录：现象 → 定位 → 改动 → 数字。**同一节内的前后数字来自同一次会话**；跨会话的绝对值
会漂（见「测量方法上的坑」），只比较同一会话内的相对差。

### 1. 初版：全局自由链 + 位图 —— 无锁，但不伸缩

- **现象**：小对象 churn 26–31 ns/对；8 线程聚合 227 ns/对，线程越多越慢。
- **定位**：每个尺寸类只有一条全局 Treiber 自由链，所有线程 CAS 同一个头；页内用位图记占用，
  分配要读改写位图。锁自由（x86 上 64 位原子不会退化成锁）≠ 可伸缩——共享的原子头把每次操作
  都变成缓存行独占，正是 `labs/atomic`（#136）的 T2/T3。
- **改动**：重写为**每线程堆 + 页内自由链 + 页级远程释放链 + 空页回收**，快路径不碰全局结构。
- **数字**：churn 16 / 256 / 1024 B 由 29.3 / 27.4 / 26.4 降到 7.55 / 6.40 / 6.41；
  8 线程聚合由 227 降到 1.46。

### 2. 页元数据：相邻线程的页挤在同一条缓存行

- **现象**：每线程堆上线后，多线程仍比单线程慢一档。
- **定位**：`Page` 原本约 50 字节、按 8 字节对齐，一个线程的页和相邻线程的页落在同一条 64 字节
  缓存行，属主读写互相打断。
- **改动**：`Page` 定长 64 字节、按 64 字节对齐，并加编译期断言 `@sizeOf(Page) == 64`。
- **数字**：8 线程聚合同会话内再降约 20%。

### 3. 8 KiB：全局 buddy 上的锁总线读改写

- **现象**：8 KiB churn 39.1 ns，mimalloc 15 ns，差一倍多。
- **定位**：`size > page_size / 2` 每次都走全局 buddy——分配 `popPage` 的 CAS、释放 `popExact` +
  `pushPage`，一对操作 3–4 次 `lock cmpxchg`，全打在同一个 `orders[]` 头上。
- **改动**：线程堆里按阶缓存大对象块（`large_head[order]`），只有本地缓存空/满时才碰全局 buddy。
- **数字**：8 KiB（4 KiB 页时是 2 页）39.1 → 14.6；换 64 KiB 页后 8 KiB 变成槽位类，再到约 5.8。

### 4. batch：页大小

- **现象**：4096 块 × 256 字节的批处理，slab 8.8 ns 对 mimalloc 4.9。
- **定位**：4 KiB 页时这批要绑 256 页，每轮在 256 个页之间切换；页元数据、页链与块本身的工作集
  都比 64 KiB 页大一个量级。
- **对照实验**：同一份代码只把 `page_size` 改成 65536，batch 70.2 → 15.7。
- **改动**：默认页 4 KiB → 64 KiB（Zig、C11、Python 绑定三处一致）。
- **数字**：steady-state 6.4 ns；剩余差距来自每块写一次自由链指针与页内链切换。

### 5. C11 版：热路径上的硬件除法

- **现象**：C 版 churn 9.4–11.6 ns，比 Zig 慢近一倍。
- **定位**：不是原子操作。`heap_free` 里 `offset / pool->page_size` 的除数来自运行时字段，
  MSVC 生成 `div`，每次释放 20–40 个周期。
- **改动**：缓存 `page_shift`，改 `offset >> page_shift`、`offset & (page_size - 1)`；大对象路径的
  `%` 同样改掩码；Zig 侧一起改。
- **数字**：C 9.4–11.6 → 6.0–6.3；Zig 5.8 → 5.2–5.7。
- **同一个坑第二次**：密集分档时 `class_of` 里写了 `(size + step - 1) / step`，`step` 同样是运行时值，
  明明可以移位，C 版又掉了一截，改动后恢复。

### 6. 密集尺寸类：内存从 2× 到 1.25×

- **现象**：时间追平后对照 `mi_usable_size`：请求 65 字节时我们给 128，mimalloc 给 80。
- **定位**：2 的幂分档在刚过 2 的幂时浪费最多 2×。
- **改动**：8 字节一档排到 64 字节，之后每个 2 的幂区间再分 4 档（1.25×），类数 13 → 44。
- **过程中的三个坑**：
  1. 非 2 的幂槽宽不能用 `in_page & (size - 1)` 做对齐校验 → 每类存 `ceil(2^32 / 槽宽)`，
     释放时「乘高位再回乘」校验；2 的幂的类仍走掩码，基准里那五档不多付代价。
  2. 每类元数据（槽宽 / 槽数 / 掩码 / 整除因子）先放在池级数组，`free` 要多一次访存 → 挪进
     `Page` 的填充区（仍保证 64 字节），释放只读当前页。
  3. 选类先用区间算术（分支 + 前导零），churn 反而慢 8–12% → 改成 `(size - 1) >> min_shift`
     查表（64 KiB 页时 4 KiB），恢复原速。
- **数字**：65 → 80 字节（与 mimalloc 同档），时间 5.4–5.7。

### 7. Python 绑定：ctypes → CPython 扩展

见后面「Python 绑定」一节：引擎 6 ns/对，ctypes 下 `alloc` + `free` 要 1316 ns，扩展降到 57 ns。

### 8. 线程堆：从「永不回收」到「归还复用」

- **现象**：64 个短命线程后报 `线程堆已用完`；每个线程绑一页 64 KiB，64 线程占 4 MiB，而存活数据只有 4 KiB。
- **定位**：堆只发不收，`reset` 也不清发号器。
- **改动**：池里加无锁释放链，`slab_heap_destroy` 归还、领用时优先复用（页链与大对象缓存一并复用）；
  `reset` 收回全部堆并把代际 +1；堆句柄带代际，过期返回 `SLAB_STALE_HEAP`，绑定自动重领。
  线程结束的归还在两条绑定上都用 `threading.local` 哨兵 + `weakref.finalize` 触发。
- **数字**：64 堆的池连续创建 4096 个短命线程不再耗尽，常驻页 64 → 4，结束后 `heaps_used` 归零。
- **代价**：令牌多一跳指针 + 每次调用一次代际比较。7 轮轮转 A/B：`free` +3.8%，分配+释放 +1.8%；
  复跑 +3.9% / +6.6%。取 2–4 ns/对。

## 测量方法上的坑

### 调用边界曾经不一致（已统一）

早先三列并不在同一条边界上：Zig harness 直接 `import` 模块、调 `Heap.alloc`，能被编译期内联；
C harness 走导出符号，还要过一层 `Allocator` 结构里的函数指针；mimalloc 的 harness 也是函数指针。
实测这两层加起来约 0.5–0.7 ns/对（同一份 C 引擎，256 B 批量）：

| 调用方式 | ns/对 |
| --- | --- |
| 直接调 `slab_heap_alloc` | 5.87–6.28 |
| 经函数指针分发 | 6.34–6.81 |
| 直接调，去掉逐次代际检查（9 轮交替取最小） | 6.16（含检查 6.35，差 0.2） |

现在的做法：两个 C harness 都改成模板下发、直接调用（`SlabAllocator` / `MimallocAllocator` /
`CrtAllocator` 三个薄封装各自的 `take` / `give`）；Zig harness 也改成调导出的 C ABI，不再走模块内部 API。
为此把 `slab.zig` 里的 C ABI 从 `export fn` 改成 `pub export fn`——只影响可见性，不改符号与语义。

统一之后 C11 列从 7.5–8.8 ns 回落到 6.2–6.4，与 Zig 列持平；之前那张表里「C11 慢 30%」有相当部分是
这两个边界造成的，不是引擎差异。

还剩一处不一致：mimalloc 在自己的 harness 里测出 batch 5.9 ns，在 slab_c harness 里测得 4.6 ns，
差约 20%——同一个进程里先跑过 slab 再跑 mimalloc，分配器状态与代码布局不同。所以表里用 mimalloc
自己的 harness 那一列，跨 harness 的数字不要混用。

### 基准自己写共享变量

初版 C++ harness 用 `volatile void* g_sink` 挡优化，所有线程每次分配都写这同一个全局指针，它落在
一条缓存行上，8 线程时变成 #136 的 T2/T3——mimalloc 的线程数因此完全不改善（7.4 → 8.4 聚合）。
改成 `thread_local volatile void*` 后恢复伸缩（6.4 → 1.23），与 slab 的 6.7 → 1.12 同档。
Zig harness 用 `doNotOptimizeAway`，不产生共享写，没有这个问题。

### 热漂移：绝对值不能跨会话比较

同一份二进制，机器热起来后整体慢 30–40%：一次会话里 mimalloc 自己从 5.98 漂到 8.47；另一次未受
任何改动的 Zig 基准从 5.5 漂到 8.3。由此有两条纪律：

- 只做**同一次会话内**的相对比较，跨会话只谈量级；
- 跨版本对比必须把两个二进制**轮转**跑（每轮各跑一次，取各自最小值），否则会把机器升温算进改动。

曾经因此误判：扩展绑定测出 57 → 80 ns，一度归因于新增的代际检查；同会话复测旧二进制同样是 56.5 ns，
真正的原因是机器状态——轮转 A/B 之后，代际检查的真实代价是 2–4 ns/对。

### 最小值的取法

每个场景内部重复 5 次取中位数，一次运行跑 3–5 轮，最终取最小值。最小值最接近「没有干扰时的真实
开销」；中位数在长时间的批量场景里会被偶发调度打断拉高。

### 计时循环里只放被测操作

`stats()`、日志、字符串格式化都会污染测量，计时区间里只留「分配 + 挡优化 + 释放」。

## Python 绑定：ctypes 与 CPython 扩展

引擎之外还有一层绑定开销。同一台机器、64 字节分配+释放，单线程循环 20 万次取最小：

| 绑定 | `free` | 分配+释放 | 相对 |
| --- | --- | --- | --- |
| `ctypes`（`slab.py`，引擎为 Zig 动态库） | 478.6 ns | 1316.7 ns | 1.0× |
| CPython 扩展（`slab_python.c`，引擎为 `slab.c`） | 49.9 ns | 57.4 ns | 22.9× |

测量方式是 `time.perf_counter_ns` 包住「同一段循环」，5 轮取最小；两种绑定各建一个
64 MiB 的池、跑同样的 `alloc(64)` + `free(offset)`。引擎本身只占几纳秒，`ctypes` 的差距来自
libffi 编组与每次的 `byref` 包装；扩展里是普通 C 调用，每线程堆存在 `Py_tss_t` 里，
也不再走 `threading.local()` 的属性查找。

## TODO

- **每个分配器一个进程**：现在三个实现是在各自进程里依次跑多个场景，前一个场景会改变池/分配器状态；
  mimalloc 在两个 harness 里的 batch 差 20% 就是证据。把「一个分配器一个进程」做进采集脚本，能再
  去掉这一层干扰。
- **batch 的引擎差异**：同边界下 C11 的 256 B 批量 6.63 ns，mimalloc 5.88 ns，差约 0.7 ns/对。
  差异在每块写一次自由链指针与页内链切换，以及我们每页要维护 `free_count` 与页链头。

## 口径与边界

- 只做同机、同次运行的相对比较；绝对值受 CPU 频率、后台负载影响，单点波动约 ±20%。
- slab 返回池内偏移，mimalloc 返回指针；两边都只计一次分配调用 + 一次释放调用，不含内容访问。
- mimalloc 静态库以 `MI_OVERRIDE=OFF` 构建，基准里的 `malloc` 是真正的 CRT 基线，不是 mimalloc 的转发。
- `slab` 的线程堆上限默认 64（基准里调到 512，避免多轮重复建线程耗尽）；页回收、线程堆语义见
  [../../../mpr/base/slab.md](../../../mpr/base/slab.md) §2。本基准只度量时间，不度量常驻内存。
