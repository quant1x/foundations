# #163 特性[mpr/simd]:新增 SIMD batch 原语, 以 xsimd 14.3.0 为锚点先落地 Zig 实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-03T01:09:51+01:00 |
| 关闭 | 2026-12-04T13:22:32+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/163 |

## 正文

## 背景

`mpr` 已有 `flag` / `argparser` / `base/globmatch` / `base/slab` 等跨语言模块，但数值计算
没有可复用的向量层。C++ 侧 xsimd 14.3.0（BSD-3-Clause）是成熟的跨平台 SIMD 库：逐元素
运算走 ISA 指令，超越函数集中在 `arch/common`，适合作为语义锚点先落地一门对等实现。

本模块按 `slab` 的先例，在模块文档里记明不走仓库默认的「Python spec → Rust 生产」路线，
锚点是 xsimd；Zig 先落地，其余语言按需补齐。

## 需求

- 新增 `mpr/simd/`：`simd.zig` 提供 `batch` 类型、逐元素算术、饱和/平均/高低半乘、FMA 家族、
  取整、类型转换、比较与选择、位运算与移位、谓词、归约、洗牌与内存读写。
- 支持 `f32` / `f64` / `i32` / `i64` / `u32` / `u64`；批次长度为 2 的幂。
- 与 xsimd 14.3.0 在 x86-64 AVX2 + FMA、`-ffp-contract=off` 下逐位对拍：固定 64 个标量/类型
  的样本（边界值 + SplitMix64 补足），参考值落 `mpr/simd/testdata/simd_xsimd_avx2.txt`。
- 参考值生成器 `mpr/simd/simd_xsimd_ref.cpp` 入仓，不接 CMake / Conan，用外部 xsimd 检出。
- 文档按五节骨架写 `mpr/simd/simd.md`，并在 §1 记明语言角色的例外。

## 不在本次范围

- `exp` / `log` / 三角 / `erf` / `pow` / `cbrt` 等超越函数；
- 8 / 16 位标量与对应的 byte/word swizzle；
- `rsqrt` / `reciprocal`（xsimd 用近似指令，结果随 ISA / CPU 变化，口径另定）；
- `frexp` / `ldexp` / `nextafter` / `remainder`、`zip_hi` / `zip_lo` / `transpose` / `slide_*` /
  `compress` / `expand`；
- Rust / Go / C++ 列的实现；
- 把 xsimd 接入 conan / CMake。

## 验收

1. `zig test mpr/simd/simd_test.zig` 全通过；`zig build test` 含 `mpr_simd` 且全通过。
2. 参考值 3668 行与 Zig 输出逐位一致；两侧同为 NaN 时视为相等（NaN 符号/载荷不入契约）。
3. `zig fmt --check mpr/simd/simd.zig mpr/simd/simd_test.zig` 通过。
4. `mpr/simd/simd.md` 的功能表、测试表、TODO 与实际一致；`mpr/README.md` 已登记 `simd/`。

## 评论（1）

### 1. 2026-12-04T00:34:35+01:00 · wangfeng

## 运行时派发恢复为待办

之前以「使用者本来就要按目标机编译」为由关掉，这个前提不成立：`GOAMD64=v3` 与
`-C target-feature=+avx2` 的产物在缺 AVX2 + FMA 的 x86-64 上执行是非法指令（SIGILL），
不是慢一点，也回退不到 `simd_generic`。arm64 只用基线 NEON（ARMv8-A 强制项），不在此列。

按三层路线走：

1. **能力表**：单一来源的静态表，一行是「能力 → 探测方式 → 命中时的内核 → 降级目标」，
   由生成器产出各语言常量。探测方式必须含 OS 侧状态（`XGETBV` 的 YMM 位、`getauxval` 的
   `HWCAP`），只看 CPUID 的话，「CPU 支持但内核没开 XSAVE」的机器照样崩。CPU 架构、NUMA 拓扑、
   GPU / TPU 可见性一并登记，本模块当前只消费 CPU 的 ISA 项。
2. **Python 探测器**：`python -m mpr.simd.probe` 读 `CPUID` / `getauxval` / `sysctl` / `sysfs`，
   输出 JSON 清单。configure 阶段用它决定编进哪些核（与 PGO 的 profile 输入并列，都是构建期
   特化），装机与排障时用它核对产物与主机。运行期判定不经过它 —— Rust / Go / Zig 进程里没有
   解释器。
3. **启动初始化**：各语言首次调用时初始化一次（Rust `OnceLock`、Go `sync.Once`、
   Zig `std.once`），按表核对本机能力，取内核链里最靠前的一项；核对不通过的内核不进映射。

各语言的阻塞：

- **Go**：手写汇编不受 `GOAMD64` 约束（v1 构建实测接受 `VADDPD`），可以保持 v1 构建、把 AVX2
  核编进去再分派；缺的是 `CPUID` + `XGETBV` 检测，标准库的 `internal/cpu` 不导出。
- **Rust**：`-C target-feature=+avx2` 整包生效，等于把 ISA 要求写死；核要改成
  `#[target_feature(enable = "avx2,fma")]` 的函数，配 `is_x86_feature_detected!`。
- **Zig**：没有函数级 target feature，只能按 ISA 编两份目标文件再链接，或写成内联汇编。

文档已同步：`mpr/simd/simd.md` §5 记路线与阻塞，§2.1 脚注改为指向 §5。
