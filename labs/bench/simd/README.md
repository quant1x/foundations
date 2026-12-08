# simd：通用 `@Vector` 与原生核的吞吐对比

比较四侧 simd 实现的逐元素开销：Zig 对照 `generic` 与原生核（amd64 AVX2 / arm64 NEON）；
C++ 测 xsimd 薄封装，Rust 与 Go 测各自的原生入口。每侧都用本语言的原生 API、指标都是
ns/元素；入口形状不同（逐批 reduce 对整片写切片），不同语言之间不比较绝对值。

机器与结果按架构分册，两份分册的章节与表头对齐：

| 架构 | 机器 | 系统 | 分册 |
| --- | --- | --- | --- |
| amd64 | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 | Windows 11 x86_64 | [amd64.md](amd64.md) |
| arm64 | Apple M5 Pro，15 逻辑核 | macOS 27.2.1 | [arm64.md](arm64.md) |

## 语言与形状

| 语言 | harness | 形状 |
| --- | --- | --- |
| Zig | `simd_bench.zig` | 1M f32，8 lane，`generic` 对 `native`（AVX2 / NEON） |
| C++ | `simd_bench.cpp` | 1M f32，xsimd 原生宽度（NEON 4 / AVX2 8），逐批 `reduce_add` |
| Rust | `simd_bench.rs` | 1M f32，8 lane，逐批 `reduce_add` |
| Go | `simd_bench_test.go` | 1M f32，切片 API（整片写 `dst`） |

op 集合：`add` / `mul` / `fma` / `min` / `rsqrt` / `reduce` / `exp`。各语言入口形状不同（逐批 reduce
对整片写切片），**四语言的横向表只看量级与异常行，不判胜负**；表在 [arm64.md](arm64.md)。
Zig 侧另含 `swizzle` 与业务 kernel，见其分册。

## 负载

同一进程里跑三列：`scalar` 是逐元素标量循环，`generic` 是 `@Vector` 通用实现（`simd.generic`），
`native` 是入口 `simd.*` 的原生核。数据 1M 个 f32，按 8 lane 处理，每个场景重复 5 次取中位数。

覆盖 `rolling_corr`、`series_zscore`、`exp_log`、`rolling_vol`、`rolling_vol_chunks`（4 / 8 / 16 /
32 链）、`rolling_vol_prefix`，以及 `add` / `mul` / `fma` / `min` / `rsqrt` / `swizzle` / `reduce` /
`exp` / `zscore`；`rsqrt` / `reduce` 的 API 名分别是 `rsqrtApprox` / `reduce_add`。

## 运行

```bash
# Zig
zig build simd-bench -Doptimize=ReleaseFast

# C++（xsimd 由 Conan 提供）
cmake --build build/release-dynamic --config Release --target mpr_simd_bench
build/release-dynamic/Release/mpr_simd_bench.exe

# Rust
cargo bench -p labs --bench simd_bench

# Go
go test -run=NONE -bench=. ./labs/bench/simd/
```

## 口径

单位 `ns / 元素`，越低越好；只看同一次运行内的比例，绝对值受频率与运行顺序影响，波动可达
±0.3 ns；两个架构的绝对值不可比。各分册记录各自的机器、完整结果与结论。
