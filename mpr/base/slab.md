# `slab`：线程安全的无锁 slab 内存池

固定容量的池，可被多线程同时 `alloc` / `free`：每个线程从池里领一个堆，分配/释放只碰自己的页内
自由链，快路径没有原子操作、没有全局结构；跨线程释放压到目标页的远程链，由属主线程收编；空页在
没有空闲页时回收，可再绑定到任意尺寸类。大对象按阶缓存在线程堆里，缓存空/满时才碰全局 buddy。

实现体是 Zig（`mpr/base/slab.zig`），C11 版 `mpr/base/slab.c` 是同一套设计的两语言实现。
Python 有两个绑定：`mpr/base/slab_python.c` 的 CPython 扩展（把 C11 版引擎静态链入，可用时优先），
以及 `mpr/base/slab.py` 里的 `ctypes` 实现（扩展不可用时退回，需要 Zig 编出的动态库）。
偏移以字节计。

## 1. 路线图

**语言角色**：本模块以 **C11（`slab.c`）为规范实现**，Zig（`slab.zig`）是与之逐函数对齐的对等实现，
Python 是绑定层。按用户决定不走仓库默认的「Python spec → Rust 生产」路线
（[CONTRIBUTING.md](../CONTRIBUTING.md) §2.2），Rust 列不参与判定。

**对齐方式**：两套引擎的公开行为由 `slab_test.py` 的差分用例约束——同一串随机操作（分配 / 释放 /
`reset`）必须给出相同的偏移序列与统计快照。改语义先改 C11，再把 Zig 对齐过来；对不齐时以 C11 为准。

**当前位置与下一步**：无锁线程安全（每线程一个堆，含归还与复用）、页内自由链、远程释放、空页回收、密集尺寸类、C ABI、
CPython 扩展与 ctypes 两条绑定均已落地，基准见
[`labs/bench/pool/`](../../labs/bench/pool/README.md)（1 KiB 以上、批量与多线程吞吐快于 mimalloc v3.7.1，
小对象单次分配仍慢 1.2–1.8 倍）；下一步是按平台出 wheel（见 §5 TODO）。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| 规范实现 | C11（本模块规范） | `mpr/base/slab.c` / `.h` | 已落地 | 池、页协议与 C ABI 的规范；语义变更先改这里 |
| 对等实现 | Zig（对齐 C11） | `mpr/base/slab.zig`（`mpr_slab`） | 已落地 | 逐函数对齐 C11（含热/慢路径拆分、页指针链头、`small_limit`），行为由差分用例约束 |
| 绑定 | Python（扩展优先） | `mpr/base/slab_python.c` | 已落地 | 引擎静态链入, 不依赖外部动态库; 每线程堆走 `Py_tss_t`; 单次调用比 ctypes 快 10–23 倍 |
| 绑定 | Python（ctypes 退回） | `mpr/base/slab.py` | 已落地 | 参数编组与错误映射；调用期间释放 GIL；扩展未构建时使用 |
| — | Rust（仓库默认生产） | — | 未参与 | 本模块按上述例外不以 Rust 实现 |
| 扩展 | C++（存量依赖） | — | 未落地 | 见 §5 TODO |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 见 §5 TODO |

## 2. 功能清单

**统一口径**：

- **单位**：容量、页大小、偏移、统计一律以字节计；偏移按 `u64` 语义穿过 C ABI。
- **对齐**：`size <= 8` 的块按 8 字节对齐（指针宽度）；`size >= 16` 一律 16 字节对齐，满足
  `max_align_t`——因此尺寸类在 16..64 之间按 16 的倍数分档。
- **尺寸类**：`size <= page_size / 2` 走槽位。槽宽 8 / 16 / 32 / 48 / 64，之后每个
  2 的幂区间再分 4 档（步长为区间的 1/4），相邻档位最大 1.25 倍，最末一档是 `page_size / 2`；
  默认配置（8 字节最小槽、64 KiB 页）共 44 类，覆盖 8 字节到 32 KiB。`size > page_size / 2`
  走 buddy，页数 `ceil(size / page_size)` **向上取整到 2 的幂**。
- **尺寸类选择**：分配路径按 `(size - 1) >> min_shift` 查表（64 KiB 页时 4 KiB），不做区间算术。
- **线程堆**：每个线程首次分配时从池里领一个 `Heap`，上限 `max_heaps`（默认 64）；全部在用且发号到顶
  时返回 `error.NoHeap` / `RuntimeError`。堆句柄用 `slab_heap_destroy` 归还，归还后下次领取会复用
  同一个堆槽，页链与大对象缓存一并复用——线程反复创建不会耗尽堆，也不会每线程绑一页。
- **堆代际**：池对象记一个代际，`reset` 时 +1 并收回所有堆；旧句柄上的 `alloc` / `free` 返回
  `SLAB_STALE_HEAP`（7），由绑定重新领堆后重试。
- **页归属**：页从 buddy 取整页后绑定到「堆 + 尺寸类」，页内空闲块用块首 4 字节串成链；
  同一尺寸类的页在堆内串成链，分配从链头取，热页移到链头。槽宽、槽数、对齐校验参数随页保存，
  释放路径只读当前页，不再二次索引尺寸类表。
- **远程释放**：非属主线程释放时把块压到目标页的 `remote_free`（`u64` 打包块号 + 版本），
  属主在该页本地链为空时一次性收编；跨线程释放不阻塞、不等待。
- **大对象缓存**：大于半页的块按阶缓存在线程堆里（`large_head`），分配/释放只动本地链；本地缓存空/满
  时才走全局 buddy 的原子栈。
- **空页回收**：页内空闲块数等于槽数（整页全空）时，只有在本堆没有空闲页可拿的情况下才还回 buddy，
  换取「不因单次分配/释放抖动反复搬运页」；回收后可绑定到任意尺寸类。
- **快路径**：本地分配/释放只读写本线程页上的自由链与空闲计数，**没有原子操作、没有位图、没有锁**；
  只有跨线程释放与页获取/回收走到原子链与 buddy。
- **重复释放**：不做检测；非法偏移按页状态与对齐报错。对齐校验对 2 的幂槽宽用掩码，对其余槽宽用
  `ceil(2^32 / 槽宽)` 的整除因子回乘，误传块内偏移会被拒绝。调用方仍须保证每个偏移只释放一次。
- **失败口径**：Zig 返回 `error{InvalidSize, InvalidPointer, AlreadyFreed, OutOfMemory, NoHeap}`；
  Python 映射为 `ValueError`（前两类）、`MemoryError`（池耗尽）、`RuntimeError`（句柄为空 / 线程堆用完）。
- **统计**：`bytes_used` 槽位按槽宽计、大对象按整块页数计；`pages_free` 是 buddy 里的空闲页；
  另给 `heaps_used` / `heaps_total`。统计要求静默，且会遍历远程链，非静默下不保证精确。
- **线程模型**：`alloc` / `alloc_zeroed` / `free` / `read` / `write` 可并发；`free` 可在任意线程调用；
  `reset` / `stats` 要求静默。
- **容量上限**：块号是 `u32`，`capacity >> min_shift` 必须小于 `2**32 - 1`。
- **Python 绑定选择**：导入 `mpr.base.slab` 时若存在 `mpr/base/slab_python.pyd`，`SharedSlabPool`
  指向扩展类型；否则退回 `ctypes` 实现。两种绑定的公开接口、异常与统计类型一致，`binding()`
  返回当前生效的那一个。
- **线程退出**：Python 两条绑定在堆句柄上挂了线程局部哨兵，线程结束时自动归还；线程被强杀或进程直接
  退出时不会归还，此时按「重置整个池」处理。
- **不涉及**：跨进程共享内存、并发下的精确统计。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 建池与参数校验 | `SharedSlabPool` | — | — | — | `Pool.init` | 已落地 |
| 领线程堆 | 首次分配自动领 | — | — | — | `acquireHeap` | 已落地 |
| 槽位 / 大对象分配 | `alloc` | — | — | — | `Heap.alloc` | 已落地 |
| 清零分配 | `alloc_zeroed` | — | — | — | `Heap.allocZeroed` | 已落地 |
| 释放（含跨线程） | `free` | — | — | — | `Heap.free` | 已落地 |
| 整池释放 | `reset` | — | — | — | `Pool.reset` | 已落地 |
| 池内字节读写 | `write` / `read` | — | — | — | `Pool.write` / `Pool.read` | 已落地 |
| 统计快照 | `stats` | — | — | — | `Pool.stats` | 已落地 |
| C ABI | — | — | — | — | `slab_heap_*` / `slab_*` | 已落地 |

> §2 的「已落地」按 §1 的例外判定：Zig 实现与 Python 绑定均有实现与用例；`rust` 列不参与本模块判定。
> C11 实现不在模板的五语言列内，单独列在 §1，接口与 Zig 的 C ABI 同名，用作 labs 的横向对照。

### 2.1 结构

四层：**池 → 线程堆 → 页 → 块**。池是全局的，线程堆与页只被属主线程写，跨线程只碰页上的远程链。

| 层 | 有什么 | 关键字段 | 约束 |
| --- | --- | --- | --- |
| 池 | 一整块 arena、页表、buddy 空闲链、尺寸类表、选类查表、线程堆数组、堆释放链、代际 | `arena` / `pages` / `orders` / `classes` / `slot_of` / `heaps` / `free_heaps` / `generation` | 建池后容量固定；`reset` 要求静默 |
| 线程堆 | 每个线程一个，按尺寸类持有可用页链、按阶缓存大对象块 | `class_head[44]`（存页指针）/ `large_head[33]` / `generation` | 同一时刻只属于一个线程；可归还复用 |
| 页 | 64 字节描述符 + 一页内存，只服务一个尺寸类 | `kind` / `owner` / `free_count` / `local_free` / `bump` / `remote_free` / `heap_next` / `class_prev` / `block_size` / `block_slots` / `block_mask` / `block_magic` | 定长 64 字节并按 64 字节对齐（编译期断言） |
| 块 | 页内一段定长内存；空闲时前 4 字节存下一块的块号 | — | 槽宽 ≥ 8 字节，因此链指针一定放得下；新鲜页按 `bump` 顺序发，释放过才进链 |

四条路径：

- **分配**：`size - 1 >= small_limit` 一次比较把非法尺寸、大对象与越界尺寸交给慢路径；小对象
  `(size-1) >> min_shift` 查表得尺寸类 → 取该类页链头，本地链有块就直接弹一块（一条依赖链、一次栈帧）。
  链头页本地链空了，才进慢路径：先把该页的远程链整体收编，还没有就按页内 `bump` 发一个新鲜槽；
  整条链都没有可用块，才向 buddy 要一页、绑定到该类后从头再走。**新鲜页不预建自由链**，绑页是 O(1)。
  慢路径（大对象、越界、页内无块、新页）全部 `noinline`，不把它们的栈帧摊进每次调用。
- **释放**：偏移右移定位页 → 读页状态与属主。属主是本堆就压本地链（纯本地，无原子）；否则压目标页的
  远程链（`u64` 打包「块号 + 版本」防 ABA）。
- **回收**：分配不到页时才触发——扫本堆各类页链，把「空闲数 = 槽数」的页摘下来还回 buddy，
  可再绑定到任意尺寸类。
- **大对象**：`size > page_size/2` 走 buddy，页数向上取整到 2 的幂；块按阶缓存在线程堆里，
  本地空/满时才碰全局 buddy。

### 2.2 取舍与踩过的坑

每条都是「现象 → 定位 → 处理」，数字来自 [`labs/bench/pool`](../../labs/bench/pool/README.md)。

| # | 现象 | 定位 | 处理 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 线程越多越慢：8 线程 227 ns/对 | 每个尺寸类一条全局自由链 + 页内位图，所有线程 CAS 同一个头 | 改成每线程堆 + 页内自由链 + 页级远程释放；快路径零原子 | 8 线程聚合 1.46 |
| 2 | 多线程仍比单线程慢一档 | 页描述符约 50 字节，相邻线程的页落在同一条缓存行 | `Page` 定长 64 字节、按 64 字节对齐，并加编译期断言 | 同会话再降约 20% |
| 3 | 8 KiB churn 39.1 ns，mimalloc 15 ns | 大对象每次走全局 buddy，一对操作 3–4 次 `lock cmpxchg` | 线程堆按阶缓存大对象块，本地空/满才碰 buddy | 39.1 → 14.6；换 64 KiB 页后 5.8 |
| 4 | 批量分配 8.8 ns，mimalloc 4.9 | 4 KiB 页时一批要绑 256 页，每轮在 256 个页之间切换 | 默认页 4 KiB → 64 KiB | 6.4 |
| 5 | C11 版 9.4–11.6 ns，比 Zig 慢一倍 | 热路径 `offset / page_size` 的除数是运行时值，生成硬件 `div` | 缓存 `page_shift`，改移位与掩码；选类里的除法一并改 | 6.0–6.3 |
| 6 | 请求 65 字节给 128 字节，mimalloc 给 80 | 2 的幂分档在边界上方浪费最多 2× | 密集分档（1.25×），类数 13 → 44 | 65 → 80，时间不变 |
| 7 | 密集分档后 `free` 慢了 8–12% | 每类元数据在池级数组，释放多一次访存；选类走区间算术 | 元数据挪进页的填充区；选类改查表 | 恢复原速 |
| 8 | 非 2 的幂槽宽无法用掩码校验错对齐 | 槽宽不是 2 的幂 | 每类存 `ceil(2^32/槽宽)`，释放时乘高位回乘；2 的幂类仍走掩码 | 保留错对齐检测 |
| 9 | 64 个短命线程后 `线程堆已用完`；每线程占 64 KiB | 堆只发不收，`reset` 也不清发号器 | 无锁释放链 + 归还复用 + 代际；`reset` 收回全部堆 | 4096 线程不耗尽，常驻页 64 → 4 |
| 10 | 统计要遍历远程链，O(N) | 远程块数没有计数 | **不改**：加计数器等于在跨线程释放路径上多一次原子读改写，拿热路径换冷路径 | 文档写明 `stats` 要求静默 |
| 11 | `init` 返回的池里，堆的 `pool` 指针指向栈上临时对象 | 池按值返回，`reset` 里记下的 `self` 是栈地址 | 堆的 `pool` / `id` 只在领用时绑定，不在 `reset` 里写 | — |
| 12 | 线程结束的归还回调建不起来 | `object()` 不支持弱引用 | 哨兵用一个带 `__weakref__` 槽的空类 | — |
| 13 | 全新池第一次 `alloc` 要 16–50 µs | `bind_page` 把整页空闲块预先串成自由链，8 字节槽要写 8192 个指针 | 页内加 `bump` 顺序发，块释放时才进链；绑页 O(1) | 200–300 ns |
| 14 | 小对象 churn 6.6 ns，是 mimalloc v3.7.1 的 2.3 倍 | 先怀疑逐次校验（代际 / 对齐 / 属主），逐层关掉只找得到 15–18%；反汇编 `heap_alloc` 才看到真开销 | 大对象路径与 `drain_remote` 被内联进 `heap_alloc`：每次调用 8 个 push + 8 个 pop，还无条件加载 `slots_per_page`。热路径只留「链头页弹一块」，其余落 `noinline` 慢路径，`small_limit` 一次比较筛掉非法尺寸与大对象 | 16 B 6.6 → 4.5；batch 7.1 → 5.3；8 线程 1.30 → 0.87 |
| 15 | `class_head` 存页号，取页还要再算一次 `pages + page_no` | 反汇编：`class_head[slot]` → `pages[]` 是连着的两条依赖加载 | 直接存 `page_t *`；`heap_next` / `class_prev` 仍是页号，只有冷路径做换算 | 各档再降 3–5% |
| 16 | 选类改区间算术，没变快 | 16 B 略快，256 B 慢 0.5 ns、1 KiB 慢 0.8 ns：分支链在非整档尺寸上判罚 | 保留查表，不做算术化 | 撤回 |
| 17 | 对着 mimalloc v3.7.1 仍慢 1.2–1.8 倍，怀疑有没学到的技巧 | 逐行读它的 `alloc.c` / `free.c` / `page.c`：分配同样是 4 次依赖加载的同构链，释放还多一层 `call`；它比我们多的反而是 `local_free` + `thread_free` 两条链、retire 到期、QSBR、空闲链指针编码 | 照抄它唯一的结构差异「进出双链」（`local_free` 只收、`free` 只发，收集时整体换头） | 3.66 对 3.53，**更慢**——churn 每两次分配就要收集一次。撤回 |
| 18 | 同一份源码换成 clang 前端（`zig cc`，MSVC ABI） | 怀疑是 MSVC 代码生成差 | 用同一份 `slab.c` 分别用 MSVC 与 zig cc 编，同一 harness 交替跑 | 4.39 对 3.59，**zig cc 更慢**；MSVC 不是短板 |
| 19 | 把 `free` 的冷分支（大对象路由、跨线程 CAS、非 2 幂对齐校验）挪出热函数 | 它的 `mi_free` 只判归属，压链在另一层 | 冷分支落 `noinline`，对齐校验改为 `offset & block_mask` 一步 | 3.41 对 3.61，快 0.2 ns；但代价是把 48/80/96/112 这些非 2 的幂档推去慢路径，每次释放多一次 `call`。真实负载会亏回去，不采用 |

三条边界：

- **不做重复释放检测**：每块只释放一次是调用方义务（与 mimalloc 默认口径一致）；页级校验只拦错对齐、
  续页与已回收的页。
- **不给 `stats` 加计数器**（见上表 #10）：统计要求静默，遍历远程链是它的固有代价。
- **堆不随线程永久占用**：线程结束即归还；`reset` 之后旧句柄一律判过期，必须重新领。

试过又撤回的一条：按尺寸类维护「整页空闲」页栈，想把回收做成 O(1)。8 线程随机压力下它会把仍有
活块的页还回 buddy（表现为 `InvalidPointer` 与 `free_count` 下溢），根因没定位到；而绑页改惰性之后
回收本身只有 0.4–0.5 µs，收益也不成立。两套实现都已不含这套机制，回收统一扫尺寸类的页链。

## 3. 依赖

**出向依赖（本模块依赖的东西）**：

| 依赖项 | 版本 / 来源 | 用途 | 适用语言 | 约束与备注 |
| --- | --- | --- | --- | --- |
| libc | 系统 | Zig 侧用 `std.heap.c_allocator` 分配 arena 与元数据 | Zig | 动态库构建带 `link_libc`；Windows 为 msvcrt / ucrt |
| `ctypes` | Python 标准库 | 加载动态库、编组参数 | Python | 扩展不可用时的绑定；调用期间自动释放 GIL |
| CPython 头文件 | 3.13 的 `Python.h` ＋ `python313.lib` | 构建扩展 | C | 按解释器版本构建；从 sdist 安装时现场编译 |
| C11 引擎 | `mpr/base/slab.c` / `.h` | 扩展把引擎直接编进来 | C | MSVC 需要 `/std:c11` ＋ `/experimental:c11atomics` |

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `mpr.base` 的按需加载表 | 导出 `SharedSlabPool`（`_api.py`） | 只做再导出 |
| `build.zig` | `mpr_slab` 模块、`mpr_slab` 离线用例、`slab-lib`、`slab-bench` | 动态库与基准产物在 `zig-out/` |
| `labs/bench/pool` | 与 mimalloc 的同负载对比 | 各用原生工具链，不做跨语言绑定 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（绑定） | `mpr/base/slab_test.py` | 17 | `python -m mpr.base.slab_test`（有扩展时走扩展；退回 `ctypes` 时先 `zig build slab-lib`） |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | `mpr/base/slab_test.zig` | 13 | `zig build test`，或 `zig test mpr/base/slab_test.zig -lc` |
| C（C11） | `mpr/base/slab_test.c` | 8 组（63 条断言） | `ctest --test-dir build/labs-bench-pool-slab-c -C Release` |

Zig 侧覆盖参数校验、默认页、尺寸类与对齐、密集分档的碎片上限（64 字节以上每档不超过 1.25 倍、
44 个类逐一落位）、堆槽归还与复用、`reset` 收回堆、页内槽复用、空页回收、非法偏移、buddy 拆分与
栈顶合并、跨线程释放收编、`reset`、4 线程偏移唯一性、8 线程 × 3000 次随机分配释放。Python 侧覆盖同名单线程
语义、跨线程释放、跨线程释放压力（互相释放对方的块并触发空页回收）、线程堆上限、4 线程唯一性与压力；
另有一组对拍用例：扩展（`slab.c`）与 ctypes（`slab.zig`）跑同一序列，偏移与统计必须逐值相同。动态库未构建时 Python 用例整体跳过，并输出构建命令。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛 | `python -m coverage run --source=mpr.base.slab -m mpr.base.slab_test && python -m coverage report` |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 本仓未接入 |

### 4.3 重复度

本模块不涉及：本仓尚未引入 jscpd 门禁；Zig 实现与 Python 绑定职责不同，不属于重复实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/base/slab*.py` ＋ `python -m pyright mpr/base/slab*.py` | 规则集见根 `pyproject.toml` |
| C（扩展） | MSVC `/W4` ＋ `Development.Module` | 开发用 `cmake -S labs/ext/slab -B build/labs-ext-slab -G "Visual Studio 17 2022" -A x64` 后 `cmake --build build/labs-ext-slab --config Release` | 无告警；产物落在 `mpr/base/slab_python.pyd` |
| 打包 | setuptools ＋ `setup.py` 的 `ext_modules` | `python -m build --sdist --wheel` | wheel 带 `slab_python.cp313-win_amd64.pyd`；sdist 带 C 源码，安装时现场编译 |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | `zig fmt --check` | `zig fmt --check build.zig mpr/base/slab.zig mpr/base/slab_test.zig` | |
| C（C11） | MSVC `/O2 /GL /LTCG` ＋ `/W4` | `cmake --build build/labs-bench-pool-slab-c --config Release` | 无告警；C11 原子需 `/experimental:c11atomics` |

### 4.5 基准测试

基准在 [`labs/bench/pool/`](../../labs/bench/pool/README.md)：C11、Zig 与 mimalloc v3.7.1 各用原生工具链
构建、跑同一组负载。小对象单线程 churn 上 mimalloc v3 仍快 1.2–1.8 倍（2.7–3.4 对 4.2–4.7 ns），1 KiB 以上、
8 KiB、batch 与多线程聚合全面反超（1 KiB 0.63、8 KiB 0.28、batch 0.70、8 线程 1.38）；Zig 侧单线程 churn
比 C11 快 0.3–0.5 ns，batch 与多线程反过来慢一档。
单块内部碎片上限 25%，与 mimalloc 的分档同形。

Python 绑定本身的开销（同一台机器，64 字节分配+释放一对）：`ctypes` 约 1300 ns，扩展约 57 ns；
单次 `free` 从约 480 ns 降到约 50 ns。引擎只占其中几纳秒，差距全在绑定层。

### 4.6 契约 / 一致性测试

单线程固定样本：`capacity = 65536`、`page_size = 4096`、`min_shift = 3`。两侧断言同一组值：

| 操作 | 期望偏移 |
| --- | --- |
| `alloc(8)` | 0 |
| `alloc(8)` | 8 |
| `alloc(16)` | 4096 |
| `alloc(24)` | 8192 |
| `alloc(2048)` | 12288 |
| `alloc(2049)` | 16384 |
| `alloc(6000)` | 24576 |

（样本显式使用 `page_size = 4096`。）末态统计：`pages_free = 9`、`bytes_used = 14392`（24 字节的请求落在 24 字节的类）。多线程下分配顺序由线程堆与调度决定，**偏移序列不属于
契约**；契约只有：偏移唯一、按尺寸类对齐、不越界、内容互不覆盖、释放后统计归零。

两套绑定（扩展与 ctypes）必须给出同一组值：`mpr/base/slab_test.py` 的 `BindingParityTest`
跑同一段分配 / 释放 / 读写 / `reset` 序列，逐值比较偏移序列与整份统计快照。两个引擎一旦跑偏，
这条用例先红。

### 4.7 打包与发布

引擎和绑定都在 wheel 里，发布不需要额外步骤：`python -m build` 会调用根目录 `setup.py` 的
`ext_modules` 把 C 扩展编进去。

| 步骤 | 命令 | 产物 |
| --- | --- | --- |
| 构建 | `python -m build --sdist --wheel` | `dist/panshi-<版本>.tar.gz`、`dist/panshi-<版本>-cp313-cp313-win_amd64.whl` |
| 上传 | `twine upload dist/*`（或 `labs-tool-publish --root .`，它调的就是上一条） | PyPI 上的这两个文件 |

前置：Python ≥ 3.12、已装 `build` 与 `twine`；构建机要有 C 编译器——Windows 用 MSVC，mac / Linux 用
gcc / clang。MSVC 需要的 `/std:c11` 与 `/experimental:c11atomics`、POSIX 的 `-std=c11` 都写在
`setup.py` 里，不用手工传参。

**两个产物里各有什么**

- wheel：`mpr/base/slab_python.cp313-win_amd64.pyd`，引擎已静态链入。装完即用，不需要 zig，
  也不需要额外放 `slab.dll`。
- sdist：`setup.py` ＋ `mpr/base/slab_python.c`、`slab.c`、`slab.h`；从 sdist 安装时现场编译。

wheel 的标签带平台与解释器（`cp313-win_amd64`），一个 wheel 只覆盖构建机那一档；其他平台 /
解释器由 pip 退回 sdist 编译。要让 mac / Linux / 3.12 也免编译，需要按平台出 wheel，见 §5。

**发完怎么验**

```bash
python -m pip install --no-deps --target <临时目录> dist/panshi-*cp313*.whl
cd <临时目录> && python -c "import mpr.base.slab as s; print(s.binding())"
```

输出应为 `extension`。若输出 `ctypes`，说明 wheel 里没有扩展，检查 `python -m build` 是否报过编译错误。

版本号来自 git tag（setuptools_scm 生成 `panshi/_version.py`），不要在提交里手改版本号或手工打 tag。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 回收仍是扫页链 | `reclaim_empty` 复杂度是 O(页数)，实测 0.4–0.5 µs；要做「空闲页主动归还」得先把它改成按类索引 | 需要一次结构设计，且要解决「页还有活块时被误归还」的风险 | §2.2 / §4.5 | #154 | 低 |
| 发行物只覆盖构建机平台 | wheel 的标签是 `cp313-win_amd64` 这类，其他平台与解释器只能从 sdist 编译 | 要免编译安装就得按平台出 wheel（CI 矩阵），目前没做 | §1 / §4.1 | #155 | 中 |
| 动态库随发行物 | `ctypes` 退回路径仍需要 `zig build slab-lib` 的产物，发行物里没有 | 扩展覆盖了主路径，退回路径只在源码树里用 | §1 / §4.1 | #154 | 低 |
| C++ / Go 对等实现 | 两种语言均无实现 | 无技术阻塞，待排期 | §1 / §2 | #154 | 低 |
