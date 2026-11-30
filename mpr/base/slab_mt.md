# `slab_mt`：每线程堆的并发 slab 内存池

固定容量的池，可被多线程同时 `alloc` / `free`：每个线程从池里领一个堆，分配/释放只碰自己的页内
自由链，快路径没有原子操作、没有全局结构；跨线程释放压到目标页的远程链，由属主线程收编；空页在
没有空闲页时回收，可再绑定到任意尺寸类。大对象按阶缓存在线程堆里，缓存空/满时才碰全局 buddy。

实现体是 Zig（`mpr/base/slab_mt.zig`），C11 版 `mpr/base/slab_mt.c` 是同一套设计的两语言实现。
Python 有两个绑定：`mpr/base/_slab_mt.c` 的 CPython 扩展（把 C11 版引擎静态链入，可用时优先），
以及 `mpr/base/slab_mt.py` 里的 `ctypes` 实现（扩展不可用时退回，需要 Zig 编出的动态库）。
偏移以字节计，与单线程池 `mpr.base.slab` 的布局不同，两者并存、互不替代。

## 1. 路线图

**语言角色例外**：本模块以 **Zig 为实现源**、Python 为绑定层，按用户决定不走仓库默认的
「Python spec → Rust 生产」路线（[CONTRIBUTING.md](../CONTRIBUTING.md) §2.2）。因此 §2 的「已落地」
判据相应放宽为「Zig 实现 + Python 绑定均已落地」，Rust 列不参与判定；`mpr/base/slab` 仍按原路线维护。

**当前位置与下一步**：每线程堆（含归还与复用）、页内自由链、远程释放、空页回收、密集尺寸类、C ABI、
CPython 扩展与 ctypes 两条绑定均已落地，基准见
[`labs/bench/pool/`](../../labs/bench/pool/README.md)（小对象单线程快于或同档于 mimalloc，多线程随核数扩展）；
下一步是按平台出 wheel（见 §5 TODO）。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| 实现源 | Zig（本模块实现） | `mpr/base/slab_mt.zig`（`mpr_slab_mt`） | 已落地 | 池、页协议与 C ABI 的实现源 |
| 绑定 | Python（扩展优先） | `mpr/base/_slab_mt.c` | 已落地 | 引擎静态链入, 不依赖外部动态库; 每线程堆走 `Py_tss_t`; 单次调用比 ctypes 快 10–23 倍 |
| 绑定 | Python（ctypes 退回） | `mpr/base/slab_mt.py` | 已落地 | 参数编组与错误映射；调用期间释放 GIL；扩展未构建时使用 |
| 扩展 | C（C11 实现） | `mpr/base/slab_mt.c` / `.h` | 已落地 | 与 Zig 同构，供 labs 横向基准；同一二进制只能链接一份 |
| — | Rust（仓库默认生产） | — | 未参与 | 本模块按上述例外不以 Rust 实现 |
| 扩展 | C++（存量依赖） | — | 未落地 | 见 §5 TODO |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 见 §5 TODO |

## 2. 功能清单

**统一口径**：

- **单位**：容量、页大小、偏移、统计一律以字节计；偏移按 `u64` 语义穿过 C ABI。
- **尺寸类**：`size <= page_size / 2` 走槽位。槽宽按 `1 << min_shift` 一档排到 64 字节，之后每个
  2 的幂区间再分 4 档（步长为区间的 1/4），相邻档位最大 1.25 倍，最末一档是 `page_size / 2`；
  默认配置（8 字节最小槽、64 KiB 页）共 44 类，覆盖 8 字节到 32 KiB。`size > page_size / 2`
  走 buddy，页数 `ceil(size / page_size)` **向上取整到 2 的幂**。
- **尺寸类选择**：分配路径按 `(size - 1) >> min_shift` 查表（64 KiB 页时 4 KiB），不做区间算术。
- **线程堆**：每个线程首次分配时从池里领一个 `Heap`，上限 `max_heaps`（默认 64）；全部在用且发号到顶
  时返回 `error.NoHeap` / `RuntimeError`。堆句柄用 `slab_mt_heap_destroy` 归还，归还后下次领取会复用
  同一个堆槽，页链与大对象缓存一并复用——线程反复创建不会耗尽堆，也不会每线程绑一页。
- **堆代际**：池对象记一个代际，`reset` 时 +1 并收回所有堆；旧句柄上的 `alloc` / `free` 返回
  `SLAB_MT_STALE_HEAP`（7），由绑定重新领堆后重试。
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
- **Python 绑定选择**：导入 `mpr.base.slab_mt` 时若存在 `mpr/base/_slab_mt.pyd`，`SharedSlabPool`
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
| C ABI | — | — | — | — | `slab_mt_heap_*` / `slab_mt_*` | 已落地 |

> §2 的「已落地」按 §1 的例外判定：Zig 实现与 Python 绑定均有实现与用例；`rust` 列不参与本模块判定。
> C11 实现不在模板的五语言列内，单独列在 §1，接口与 Zig 的 C ABI 同名，用作 labs 的横向对照。

## 3. 依赖

**出向依赖（本模块依赖的东西）**：

| 依赖项 | 版本 / 来源 | 用途 | 适用语言 | 约束与备注 |
| --- | --- | --- | --- | --- |
| libc | 系统 | Zig 侧用 `std.heap.c_allocator` 分配 arena 与元数据 | Zig | 动态库构建带 `link_libc`；Windows 为 msvcrt / ucrt |
| `ctypes` | Python 标准库 | 加载动态库、编组参数 | Python | 扩展不可用时的绑定；调用期间自动释放 GIL |
| CPython 头文件 | 3.13 的 `Python.h` ＋ `python313.lib` | 构建扩展 | C | 按解释器版本构建；从 sdist 安装时现场编译 |
| C11 引擎 | `mpr/base/slab_mt.c` / `.h` | 扩展把引擎直接编进来 | C | MSVC 需要 `/std:c11` ＋ `/experimental:c11atomics` |

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `mpr.base` 的按需加载表 | 导出 `SharedSlabPool`（`_api.py`） | 只做再导出 |
| `build.zig` | `mpr_slab_mt` 模块、`mpr_slab_mt` 离线用例、`slab-mt-lib`、`slab-mt-bench` | 动态库与基准产物在 `zig-out/` |
| `labs/bench/pool` | 与 mimalloc 的同负载对比 | 各用原生工具链，不做跨语言绑定 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（绑定） | `mpr/base/slab_mt_test.py` | 17 | `python -m mpr.base.slab_mt_test`（有扩展时走扩展；退回 `ctypes` 时先 `zig build slab-mt-lib`） |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | `mpr/base/slab_mt_test.zig` | 13 | `zig build test`，或 `zig test mpr/base/slab_mt_test.zig -lc` |
| C（C11） | `mpr/base/slab_mt_test.c` | 8 组（63 条断言） | `ctest --test-dir build/labs-bench-pool-slab-c -C Release` |

Zig 侧覆盖参数校验、默认页、尺寸类与对齐、密集分档的碎片上限（64 字节以上每档不超过 1.25 倍、
44 个类逐一落位）、堆槽归还与复用、`reset` 收回堆、页内槽复用、空页回收、非法偏移、buddy 拆分与
栈顶合并、跨线程释放收编、`reset`、4 线程偏移唯一性、8 线程 × 3000 次随机分配释放。Python 侧覆盖同名单线程
语义、跨线程释放、跨线程释放压力（互相释放对方的块并触发空页回收）、线程堆上限、4 线程唯一性与压力；
另有一组对拍用例：扩展（`slab_mt.c`）与 ctypes（`slab_mt.zig`）跑同一序列，偏移与统计必须逐值相同。动态库未构建时 Python 用例整体跳过，并输出构建命令。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛 | `python -m coverage run --source=mpr.base.slab_mt -m mpr.base.slab_mt_test && python -m coverage report` |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 本仓未接入 |

### 4.3 重复度

本模块不涉及：本仓尚未引入 jscpd 门禁；Zig 实现与 Python 绑定职责不同，不属于重复实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/base/slab_mt*.py` ＋ `python -m pyright mpr/base/slab_mt*.py` | 规则集见根 `pyproject.toml` |
| C（扩展） | MSVC `/W4` ＋ `Development.Module` | 开发用 `cmake -S labs/ext/slab_mt -B build/labs-ext-slab-mt -G "Visual Studio 17 2022" -A x64` 后 `cmake --build build/labs-ext-slab-mt --config Release` | 无告警；产物落在 `mpr/base/_slab_mt.pyd` |
| 打包 | setuptools ＋ `setup.py` 的 `ext_modules` | `python -m build --sdist --wheel` | wheel 带 `_slab_mt.cp313-win_amd64.pyd`；sdist 带 C 源码，安装时现场编译 |
| Rust | — | — | 未参与 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | `zig fmt --check` | `zig fmt --check build.zig mpr/base/slab_mt.zig mpr/base/slab_mt_test.zig` | |
| C（C11） | MSVC `/O2 /GL /LTCG` ＋ `/W4` | `cmake --build build/labs-bench-pool-slab-c --config Release` | 无告警；C11 原子需 `/experimental:c11atomics` |

### 4.5 基准测试

基准在 [`labs/bench/pool/`](../../labs/bench/pool/README.md)：Zig 版、C11 版与 mimalloc 1.9.5 各用原生工具链
构建、跑同一组负载。Zig 版 churn 5.4–5.7 ns，在 256 B / 1 KiB / 8 KiB 上快于 mimalloc（7.2 / 7.8 /
12.2 ns），16 / 64 B 与 batch 与之同档；C11 版 churn 7.0–7.1 ns，与 mimalloc 同档。三者多线程都随核数伸缩。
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

两套绑定（扩展与 ctypes）必须给出同一组值：`mpr/base/slab_mt_test.py` 的 `BindingParityTest`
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

- wheel：`mpr/base/_slab_mt.cp313-win_amd64.pyd`，引擎已静态链入。装完即用，不需要 zig，
  也不需要额外放 `slab_mt.dll`。
- sdist：`setup.py` ＋ `mpr/base/_slab_mt.c`、`slab_mt.c`、`slab_mt.h`；从 sdist 安装时现场编译。

wheel 的标签带平台与解释器（`cp313-win_amd64`），一个 wheel 只覆盖构建机那一档；其他平台 /
解释器由 pip 退回 sdist 编译。要让 mac / Linux / 3.12 也免编译，需要按平台出 wheel，见 §5。

**发完怎么验**

```bash
python -m pip install --no-deps --target <临时目录> dist/panshi-*cp313*.whl
cd <临时目录> && python -c "import mpr.base.slab_mt as s; print(s.binding())"
```

输出应为 `extension`。若输出 `ctypes`，说明 wheel 里没有扩展，检查 `python -m build` 是否报过编译错误。

版本号来自 git tag（setuptools_scm 生成 `panshi/_version.py`），不要在提交里手改版本号或手工打 tag。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 发行物只覆盖构建机平台 | wheel 的标签是 `cp313-win_amd64` 这类，其他平台与解释器只能从 sdist 编译 | 要免编译安装就得按平台出 wheel（CI 矩阵），目前没做 | §1 / §4.1 | #155 | 中 |
| 动态库随发行物 | `ctypes` 退回路径仍需要 `zig build slab-mt-lib` 的产物，发行物里没有 | 扩展覆盖了主路径，退回路径只在源码树里用 | §1 / §4.1 | #154 | 低 |
| C++ / Go 对等实现 | 两种语言均无实现 | 无技术阻塞，待排期 | §1 / §2 | #154 | 低 |
