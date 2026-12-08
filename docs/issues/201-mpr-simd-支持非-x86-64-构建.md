# #201 修复[rust]:mpr/simd 支持非 x86_64 构建（走通用实现）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T08:08:03+01:00 |
| 关闭 | 2026-12-08T08:59:52+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/201 |

## 正文
## 背景（为什么要有它）

`mpr/simd/simd.rs` 只在 x86_64 上声明 `mod simd_amd64`，但 f32 / f64 的 38 处 AVX2 分支无条件引用
`simd_amd64::*`，`#[cfg(not(target_arch = "x86_64"))]` 的构建因此报 38 个 E0433，`mpr` 整体在 arm64
上编不过；连带 `mpr/csv` 的 Rust 侧无法在 arm64 上跑用例与基准（#200 的 arm64 分册缺 Rust 行）。

## 需求（要什么）

- 38 处 `if N == 4 / 8 && use_avx2()` 用 `#[cfg(target_arch = "x86_64")]` 门控；`use_avx2()` 也只在
  x86_64 上编译。
- 非 x86_64 上这些分支不参与编译，直接走 `simd_generic.rs`；x86_64 的分支、运行期探测与数值语义不变。
- `simd.md` 的选核说明补上非 x86_64 的回退口径（Rust 暂无手写 NEON 核）。

## 不在本次范围

- 不为 Rust 新增 NEON 核（与 Go 的 arm64 汇编核不同）。
- 不改 simd 的 API、参考值、对拍用例与其它语言的实现。

## 验收（怎么算做完）

- arm64：`cargo build -p quant1x-mpr --lib`、`cargo test -p quant1x-mpr --lib`（265 条）、
  `cargo clippy -p quant1x-mpr --lib -- -D warnings`、`cargo fmt --check` 全过。
- arm64 上 `cargo bench -p labs --bench csv_bench` 可跑通，Rust 数据写进 `labs/bench/csv/arm64.md`。
- x86_64 的 AVX2 分支保持原样（cfg 只排除非 x86_64）。

## 评论（1）

### 1. 2026-12-08T08:08:11+01:00 · wangfeng

已落地（工作区）：38 处 `if N == 4 / 8 && use_avx2()` 与 `use_avx2()` 都加了
`#[cfg(target_arch = "x86_64")]`，非 x86_64 上 AVX2 分支不参与编译，直接走 `simd_generic.rs`；
x86_64 的运行期探测与数值语义不变。

- arm64：`cargo build -p quant1x-mpr --lib`、`cargo test -p quant1x-mpr --lib`（265 条通过）、
  `cargo clippy -p quant1x-mpr --lib -- -D warnings`、`cargo fmt --check` 全过。
- `cargo bench -p labs --bench csv_bench` 在 arm64 可跑：Rust `loads` 300.5 / `dumps` 1228.0 /
  `loads_into` 595.1 MiB/s，数据已补进 `labs/bench/csv/arm64.md`。
- `mpr/simd/simd.md` 的选核说明补了非 x86_64 的回退口径（Rust 暂无手写 NEON 核）。
