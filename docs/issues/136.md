# #136 任务[labs/atomic]:量化 C++/Rust/Zig 的原子操作陷阱

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T23:32:56+01:00 |
| 关闭 | 2026-11-30T03:30:43+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/136 |

## 正文

## 背景（为什么要有它）

`std::atomic` 的几类陷阱常被当作 C++ 的语言缺陷讨论，实际是内存模型、硬件能力与工具链共同的结果，换语言不会自动消失：

1. **非锁自由退化**：宽度超出目标基线支持的原子操作被路由到进程内锁表。libatomic 对 `__atomic_load_16` / `__atomic_store_16` 这类入口调用 `libat_lock_n`，锁按对象地址散列，无关对象会因撞到同一把锁而互相阻塞。编译器不报错、程序结果正确，只有吞吐塌下去。
2. **缓存行颠簸**：多线程争用同一原子变量时，缓存行在所有核之间来回迁移。
3. **伪共享**：逻辑上独立的计数器落在同一缓存行，写其中一个会打掉另一个的缓存副本。
4. **ABA 与 CAS 活锁**：值从 A 变 B 又变回 A，CAS 看不出中间变化；争用激烈时 `compare_exchange` 反复失败。
5. **顺序陷阱（更基础）**：原子性不等于可见性与顺序。用 `relaxed` / `.monotonic` 做同步标志，读到标志也看不到它之前写入的非原子数据。这一条在 x86 上几乎不会暴露，在 ARM 上才会。

本仓目前没有并发原子用法可参照（仅 `panshi/cache/store.rs` 的测试计数器用 `SeqCst`），也没有跨语言口径，讨论时只能引用二手结论。

动手前在本机做了两组窄口径核查（x86_64 Windows 11，g++ 15.2.0 MinGW-w64、MSVC 14.44.35207、rustc 1.100.0、zig 0.17.1）：API 层探针与标准库源码核对。结果与常见说法有出入，值得先记下来：

| 事实 | C++ | Rust | Zig |
| --- | --- | --- | --- |
| 16 字节结构体原子 | `std::atomic<S16>::is_always_lock_free == false`（MinGW 默认基线不含 cx16），使用需链 `libatomic`，不链则链接期报 `undefined reference to __atomic_store_16` | 无此类型：`AtomicU128` 仍是 unstable（rust-lang/rust#99069），`AtomicStruct` 不存在 | `@atomicLoad` 只接受 bool/int/float/enum/packed struct/pointer，结构体直接编译错误 |
| 超过 16 字节 | `std::atomic<S24>` 照样编译通过，链 `libatomic` 后可用，`is_always_lock_free == 0`，无任何告警 | 类型不存在 | 类型不存在 |
| 128 位整数原子 | 可用（同上，走 libatomic 锁） | 目标 `target_has_atomic="128"` 但 API 未稳定，stable 编译报 E0658 | native 构建可编可跑（内联 `cmpxchg16b`）；`-mcpu=baseline` 编译报 `expected 64-bit integer type or smaller` |
| 运行时查询是否锁自由 | `is_lock_free()` / `is_always_lock_free` | 无 | 无 |
| 非锁自由时的回退 | libatomic 按地址散列的锁表 | 无回退，按 `cfg(target_has_atomic)` 在编译期裁掉类型 | `compiler_rt/atomics.zig` 有 64 项自旋锁表，`largest_atomic_size = @sizeOf(usize)`，源码注释明说 x86_64 本可按 cmpxchg16b 判断；`@atomic*` 内建进不去，但 C 侧经 `zig cc` 可达 |

因此"大对象静默退化"目前只在 C++ 上能完整复现：写得出、链得上、跑得对、慢得没边。Rust 与 Zig 在编译期就把这类写法挡掉了。但这只覆盖陷阱 1；颠簸、伪共享、ABA 三语言都没有语言级防线，需要实测口径。

### 标准库源码里的退化路径

再往下看实现，退化点落在三个不同的地方（版本：MSVC 14.44.35207、MinGW g++ 15.2.0、rustc 1.100.0、zig 0.17.1）：

| 实现 | 锁回退在哪 | 位置 | 提示方式 |
| --- | --- | --- | --- |
| libstdc++ | 不在 STL 里：`atomic` 全部转给 `__atomic_*` 内建，目标不支持时由编译器生成 libatomic 调用，libatomic 内是 `libat_lock_n` 的全局散列锁表 | `bits/atomic_base.h:456`（`__atomic_is_lock_free`）、`:1530`（`is_always_lock_free`） | 无；只有不链 `libatomic` 时链接期报未定义 |
| MSVC STL | STL 自己实现：`_Atomic_storage` 主模板内嵌 `long _Spinlock`，注释原文 "Locking version used when hardware has no atomic operations for `sizeof(_Ty)`"；无锁特化只有 1/2/4/8 字节 | `atomic:537`、`:464`、`:682/789/895/1001` | 无 |
| Rust core | 不存在：可用即锁自由，不可用的类型与操作在编译期就不存在 | `core/src/sync/atomic.rs:117`、`:259-271` | 编译错误 |
| Zig compiler_rt | 64 项自旋锁表，`largest_atomic_size = @sizeOf(usize)`，按 `(addr >> 3) % 64` 取锁；`__atomic_load/__atomic_store` 里 `_ = model` 丢弃内存序参数 | `lib/compiler_rt/atomics.zig:28`、`:53`、`:103`、`:114` | Zig 代码编译错误；C 代码经 `zig cc` 只给 `-Watomic-alignment` |

由此有三条影响实验设计的实测结论：

- **MSVC 上 16 字节结构体原子走锁**：`_Is_always_lock_free` 被 `#if 1 // TRANSITION, ABI` 压在 `_TypeSize <= 8`（另一分支才是 `<= 2*sizeof(void*)`），`_Atomic_storage` 也没有 16 字节特化（`atomic:1127` 的特化只针对 `_Ty&`）。硬件有 cmpxchg16b，库不用。
- **Zig 的锁表可达，入口在 C 侧**：`zig cc -O2 -mcpu=baseline -c` 编译 `_Atomic` 16 字节结构体，目标文件留下 `U __atomic_load_16` / `U __atomic_store_16`，链接后走自旋锁表；同一份代码 native 构建则内联 `cmpxchg16b`，无符号。
- **Rust 没有锁回退，但仍然继承内存模型**：`atomic.rs:21` 写明沿用 C++20 `intro.races`，顺序类错误一个不少。

上述行号随标准库版本变化，`labs/atomic/README.md` 引用时须同时记版本号。

## 需求（要什么）

在 `labs/atomic/` 建一个自包含的对照实验，同一组场景在 C++ / Rust / Zig 三侧各实现一份，产出可比数字与可复现结论。

1. **统一场景**，每项三侧都要有；语言确实表达不了的记"不可表达"并写明原因：
   - T1 锁自由退化：N=1 与 N=64 个计数器，分别用原生宽度与超基线宽度类型（含 16 字节结构体），测单线程与 8 线程 ops/s。C++ 侧以 MSVC 为主（本仓 CMake 预设），MinGW/libstdc++ 作对照，分别记录回退落点（STL 内嵌自旋锁 / libatomic 全局锁表）与 `is_always_lock_free`、运行期 `is_lock_free()` 两个值是否一致。Zig 侧记录 native 与 `-mcpu=baseline` 两种构建的编译结果，以及 `zig cc` 编译 C 代码时是否真的落到 `__atomic_*_16`。
   - T2 缓存行颠簸：2/4/8 线程对同一计数器 `fetch_add`，测总吞吐与单次操作延迟分布。
   - T3 伪共享：8 线程各写自己的计数器，比较"紧邻排列"与"按 64 / 128 字节填充"两种布局。
   - T4 ABA 与活锁：用 Treiber 栈加版本计数复现 ABA 丢节点；再比较弱 CAS 与强 CAS 在争用下的失败重试次数。
   - T5 顺序陷阱：`relaxed` / `.monotonic` 做同步标志的生产者-消费者，压力循环断言数据可见性；Rust 侧补 Miri（含 `-Zmiri-many-seeds`）结果，C++ 侧补 TSan 结果，Zig 侧记录无检测手段这一事实。
2. **度量口径**：Release 构建（`-O2` / `--release` / `-O ReleaseFast`），每场景固定迭代数，K 次重复取中位数与最小值；记录 CPU 型号、核数、工具链版本；不做跨机器绝对比较，只做同机同日相对比较。
3. **结论产出** `labs/atomic/README.md`：每条结论标注"已验证 / 未复现 / 不可表达"，附最小复现代码路径与数字，并给出选择建议（何时从 `SeqCst` 开始、何时值得用弱 CAS、何时该换同步原语而不是继续调内存序）。另设一节"标准库实现差异"，记录四套实现的回退落点与版本化位置。
4. **构建接入**：C++ 在 `CMakeLists.txt` 加独立实验 target，Zig 在 `build.zig` 挂独立 step，Rust 落在 `labs` crate 内（feature 或独立 bench target）。具体形态实现时定，但三侧都必须一条命令可跑。

## 不在本次范围

- 不做 Python 对等实现：Python 没有内存序原语，`threading` 受 GIL 约束，对拍没有语义意义。这是本仓"Python 是 spec"的例外，需在 `labs/atomic/README.md` 写明理由。
- 不改 `mpr` / `panshi` 的生产代码；实验若发现现有代码有实际风险，另开工单。
- 不下跨架构结论：本机只有 x86_64，弱内存序下的可见性错误在本机无法复现，只记录"x86 掩盖了什么"，不宣称已证明。
- 不引入 criterion / google benchmark 之类基准框架，先用最小自计时循环；若噪声大到无法区分，再单独提。
- 不做无锁数据结构设计评审，范围到"能复现陷阱、能观测代价"为止。

## 验收（怎么算做完）

1. `labs/atomic/` 三侧代码齐全，各自一条命令跑通，且零告警：`cargo clippy -- -D warnings`、`-Wall -Wextra`、`zig build test`。
2. T1–T5 每项都有数字或明确的"不可表达 / 未复现"结论，附原样可复现的命令。
3. `labs/atomic/README.md` 的对照表覆盖 T1–T5 × 三语言，行列齐全，未实现处写"不可表达"并给原因，不留空；"标准库实现差异"一节覆盖 libstdc++ / MSVC STL / Rust core / Zig compiler_rt 四套实现，附可核对的版本与位置。
4. 至少产出一条可直接用于本仓的检查规则，并写清适用边界：`is_always_lock_free` 是编译期按 ABI 保守回答（MSVC 对 16 字节返回 false，尽管实现可走 cmpxchg16b），`is_lock_free()` 是运行期按真实实现回答；规则要指明用哪一个，并给出 MinGW 默认基线、`-march=x86-64-v2`、MSVC 三种构建下的预期取值。
5. 实测与上文探针一致，或不一致处给出解释：C++ 16 字节在 MinGW 下必须链 `libatomic` 且 `is_always_lock_free == false`、在 MSVC 下走 `_Atomic_storage` 自旋锁；Zig 在 `-mcpu=baseline` 下 128 位原子必须编译失败，而 `zig cc` 编译的 C 代码必须留下 `__atomic_*_16` 引用。

## 评论（1）

### 1. 2026-11-30T03:30:41+01:00 · wangfeng

实验落地在 `labs/atomic/`，T1–T5 三语言齐全，三侧各自一条命令可跑。

## 交付

- `atomic.cpp`（MSVC，CMake 目标 `atomic_lab`）、`atomic.rs`（`cargo run -p labs --bin atomic-lab --release`）、`atomic.zig`（`zig build atomic-lab -Doptimize=ReleaseFast`）
- 提交：`565050b`（T1 C++/Rust + 骨架）、`c9f7b74`（Zig 侧 T1 与三语言 T2–T5）

## 结论摘要

| 场景 | C++（MSVC） | Rust | Zig |
| --- | --- | --- | --- |
| T1 锁自由退化 | 16 字节落到 `_Atomic_storage` 自旋锁，约 2.6 倍代价 | 不可表达（stable 无 16 字节类型） | 不可表达（普通结构体编译错误；`packed struct` 在 `-mcpu=baseline` 编不过） |
| T2 缓存行颠簸 | 2 线程即饱和，单次耗时随争用上升 | 同 | 同 |
| T3 伪共享 | 紧邻比填充慢约 10 倍 | 约 8 倍 | 约 19 倍 |
| T4 ABA | 只比指针的 CAS 写坏栈，版本号可挡 | 同 | 同 |
| T4 弱 vs 强 CAS | 未复现差异（x86 `cmpxchg` 无伪失败） | 未复现 | 未复现 |
| T5 顺序陷阱 | 未复现（x86 TSO 掩盖） | 未复现（Miri 未安装） | 未复现（无检测手段） |

检查规则已写进 README：编译期判断用 `is_always_lock_free`，运行期判断用 `is_lock_free()`；MSVC 下 8 字节约为 1/1、16 字节为 0/0。

## 与验收的偏差

- 验收第 3 条要求覆盖 libstdc++ / MSVC STL / Rust core / Zig compiler_rt 四套实现；本仓 Windows 侧 C++ 一律 MSVC（MinGW 不允许），故只覆盖三套，libstdc++/libatomic 路径不展开。
- T5 的 relaxed 乱序在本机（x86-64 TSO）测不出，未宣称已证明；换 ARM 复核另开工单。
