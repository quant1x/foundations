# atomic：C++ / Rust / Zig 的原子操作陷阱

同一组场景在 C++、Rust、Zig 三侧各实现一份，用最小自计时循环测出可比数字；结论只做同机同日相对比较，
不跨机器、不下跨架构判断。

**不收什么**：不做 Python 对等实现（Python 没有内存序原语，`threading` 受 GIL 约束，对拍没有语义意义），
不评审无锁数据结构设计，不引基准框架，不改 `mpr` / `panshi` 的生产代码。

**Windows 上的 C++ 一律用 MSVC**：本仓 CMake 预设（v143）就是 MSVC，MinGW / libstdc++ / libatomic 那条
路径不在本目录口径内，也不提供它的命令与数字。

**机器与工具链**（本机实测口径）：

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64 |
| C++ | MSVC 14.44.35207，`/O2 /W4`，`std::atomic` 走 MSVC STL |
| Rust | rustc 1.100.1，`--release` |
| Zig | 0.17.1，`-O ReleaseFast` |

## 场景与状态

| 场景 | 内容 | 状态 |
| --- | --- | --- |
| T1 锁自由退化 | N=1 / 64 个计数器，原生宽度与 16 字节结构体，单线程与 8 线程 | C++ / Rust 已测；Zig 待补 |
| T2 缓存行颠簸 | 2 / 4 / 8 线程抢同一计数器 | 未开始 |
| T3 伪共享 | 8 线程各写自己的计数器，紧邻 vs 64 / 128 字节填充 | 未开始 |
| T4 ABA 与活锁 | Treiber 栈加版本计数；弱 CAS 与强 CAS 的失败重试 | 未开始 |
| T5 顺序陷阱 | `relaxed` / `.monotonic` 做同步标志，压力断言数据可见性；Miri / TSan | 未开始 |

## T1：锁自由退化

迭代 200 万次 / 线程，每配置重复 5 次取中位数与最小值。`slots=1` 是全部线程抢一个计数器，
`slots=64` 是每线程各写一个（8 线程时互不重叠）。表里是同一次运行的六个样本（中位数 / 最小值），
换一次运行中位数会上下浮动 ±20%，只比量级与倍数，不比值本身。

C++（MSVC 14.44，`/O2`）：

| 类型 | slots | 线程 | 中位数 ops/s | 最小值 ops/s |
| --- | --- | --- | --- | --- |
| `atomic<uint64_t>` | 1 | 1 | 137,375,847 | 114,060,851 |
| `atomic<Pair16>` | 1 | 1 | 53,420,373 | 47,490,146 |
| `atomic<uint64_t>` | 1 | 8 | 52,276,323 | 44,665,177 |
| `atomic<Pair16>` | 1 | 8 | 30,130,028 | 29,447,378 |
| `atomic<uint64_t>` | 64 | 1 | 146,989,652 | 122,038,283 |
| `atomic<Pair16>` | 64 | 1 | 59,001,401 | 53,944,852 |
| `atomic<uint64_t>` | 64 | 8 | 75,960,569 | 75,511,128 |
| `atomic<Pair16>` | 64 | 8 | 28,683,237 | 27,315,771 |

C++ 探测值：8 字节 `is_always_lock_free=1`、`is_lock_free()=1`；16 字节两者都是 `0`。

Rust（rustc 1.100.1）：

| 类型 | slots | 线程 | 中位数 ops/s | 最小值 ops/s |
| --- | --- | --- | --- | --- |
| `AtomicU64` | 1 | 1 | 119,391,581 | 110,692,938 |
| `AtomicU64` | 1 | 8 | 49,881,314 | 40,541,924 |
| `AtomicU64` | 64 | 1 | 160,872,573 | 157,391,085 |
| `AtomicU64` | 64 | 8 | 80,601,773 | 79,994,320 |
| 16 字节结构体 | — | — | 不可表达 | — |

**结论（已验证）**

- MSVC 的 16 字节结构体原子走得通，但两个探测值都是 `false`：STL 用 `_Atomic_storage` 内嵌的
  `long _Spinlock` 兜底，硬件虽然有 `cmpxchg16b`，库没有用它。
- 代价是同机同日约 2.6 倍：单线程 53.4M vs 原生 137.4M；8 线程抢同一计数器时 30.1M vs 52.3M。
- 换成 64 个互不重叠的计数器，原生宽度升到 76.0M，16 字节仍停在 28.7M——这一项同时混着两个因素：
  自旋锁本身的固定开销，以及 16 字节步长让 4 个计数器挤在一条 64 字节缓存行里（8 线程会写 2 条行）。
  T3 会把伪共享单独拆出来量。
- Rust 的 16 字节原子在 stable 上不存在，这类写法在编译期被挡掉；但内存序语义与 C++ 同源
  （`core::sync::atomic` 沿用 C++20 的内存模型），T5 的顺序陷阱一样存在。

**待补**：Zig 侧 native 与 `-mcpu=baseline` 两种构建的编译结果，以及 `zig cc` 编译 C 代码时是否留下
`__atomic_*_16` 引用。

## 标准库实现差异

版本随工具链变化，引用时须同时记版本号（本节口径：MSVC 14.44.35207、rustc 1.100.0、zig 0.17.1）。
libstdc++ / libatomic 的路径本目录不展开：Windows 侧 C++ 一律 MSVC。

| 实现 | 锁回退在哪 | 位置 | 提示方式 |
| --- | --- | --- | --- |
| MSVC STL | STL 自己实现：`_Atomic_storage` 主模板内嵌 `long _Spinlock`，注释原文 "Locking version used when hardware has no atomic operations for `sizeof(_Ty)`"；无锁特化只有 1/2/4/8 字节 | `atomic:537`、`:464`、`:682/789/895/1001` | 无 |
| Rust core | 不存在回退：类型与操作按 `cfg(target_has_atomic)` 在编译期裁掉 | `core/src/sync/atomic.rs:117`、`:259-271` | 编译错误 |
| Zig compiler_rt | 64 项自旋锁表，`largest_atomic_size = @sizeOf(usize)`，按 `(addr >> 3) % 64` 取锁 | `lib/compiler_rt/atomics.zig:28`、`:53`、`:103`、`:114` | Zig 代码编译错误；C 代码经 `zig cc` 只给 `-Watomic-alignment` |

## 复现

```sh
# C++（MSVC，本仓 CMake 预设）
cmake --build build/release-dynamic --config Release --target atomic_lab
./build/release-dynamic/Release/atomic_lab.exe

# Rust
cargo build -p labs --bin atomic-lab --release
./target/release/atomic-lab
```

## 选择建议

- 只判断"能不能用硬件原子"看 `is_always_lock_free`（编译期、按 ABI 保守回答）；判断"这台机器上是否
  真的免锁"看 `is_lock_free()`（运行期、按真实实现回答）。MSVC 的 16 字节两者都是 `false`，结论一致，
  也不会随 CPU 型号变化。
- 超过指针宽度的原子对象在 MSVC 上一定走自旋锁，热路径不要用；确有需要就拆成两个 8 字节原子并自己
  处理一致性，或换同步原语。
- 用 `relaxed` / `monotonic` 只做计数，不要做同步标志；同步标志至少 `acquire` / `release`（T5 展开）。
