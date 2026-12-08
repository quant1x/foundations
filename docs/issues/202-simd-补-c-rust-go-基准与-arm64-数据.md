# #202 特性[bench]:simd 补 C++ / Rust / Go 基准与 arm64 数据

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T08:23:22+01:00 |
| 关闭 | 2026-12-08T08:59:56+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/202 |

## 正文
## 背景（为什么要有它）

`labs/bench/simd` 只有 Zig 一份 harness（`simd_bench.zig`），C++ / Rust / Go 的 simd 实现没有基准；
`mpr/simd/simd.md` §4.5 也只有 Zig 与 Go 的 x86 数据。四侧原生批次的相对开销、以及 arm64 上的
表现都无法回答。

## 需求（要什么）

- 在 `labs/bench/simd/` 补三份 harness，op 集合统一为 `add` / `mul` / `fma` / `min` / `rsqrt` /
  `reduce` / `exp`，数据 1M 个 f32：
  - C++ `simd_bench.cpp`：xsimd 薄封装，原生宽度（amd64 8 / arm64 4），逐批 `reduce_add`；
  - Rust `simd_bench.rs`：`mpr::simd` 8 lane，逐批 `reduce_add`；
  - Go `simd_bench_test.go`：切片 API，整片写 `dst`。
- 登记构建入口：CMake `mpr_simd_bench`、`labs/Cargo.toml` 的 `[[bench]] simd_bench`。
- 文档：`labs/bench/simd` 按 amd64 / arm64 分册；arm64 写三侧实测，amd64 注明未测；
  `mpr/simd/simd.md` §4.5 补 C++ / Rust 行，并说明 Go 的 1M 切片基准与 1024 元素模块基准的关系。

## 不在本次范围

- 不统一跨语言入口形状（Go 切片 vs 逐批 reduce），不跨语言对绝对值；
- 不改 `mpr/simd` 的实现、API 与参考值；
- 不补 amd64 的 C++ / Rust / Go 数字（本机没有 Windows 环境）。

## 验收（怎么算做完）

- 三侧命令跑通：CMake `mpr_simd_bench`、`cargo bench -p labs --bench simd_bench`、
  `go test -run=NONE -bench=. ./labs/bench/simd/`。
- arm64 的 `ns/元素` 写进 `labs/bench/simd/arm64.md`，`simd.md` §4.5 与新路径一致。
- `clang-format`、`cargo fmt --check`、`cargo clippy`、`gofmt`、`go vet` 干净。

## 评论（1）

### 1. 2026-12-08T08:23:31+01:00 · wangfeng

已落地（工作区）：`labs/bench/simd` 增加 C++ / Rust / Go 三份 harness，统一 op 集合
`add` / `mul` / `fma` / `min` / `rsqrt` / `reduce` / `exp`，数据 1M 个 f32；CMake 增加
`mpr_simd_bench`，`labs/Cargo.toml` 增加 `[[bench]] simd_bench`。

arm64（Apple M5 Pro / macOS 27.2.1）：

- C++（xsimd，4 lane，逐批 reduce）：add 0.2466、mul 0.1788、fma 0.1612、min 0.1512、
  rsqrt 0.1383、reduce 0.1383、exp 0.4788 ns/元素；
- Rust（`mpr::simd`，8 lane，逐批 reduce）：0.1305 / 0.1333 / 0.1333 / 0.1306 / 0.1807 /
  0.1246 / 1.2127；
- Go（切片写 dst）：0.0921 / 0.0923 / 0.0995 / 0.0887 / 0.6786 / 0.0674 / 0.2777。

各语言入口形状不同，只在同语言内比较。`arm64.md` 记录完整表与说明，`amd64.md` 注明未测；
`mpr/simd/simd.md` §4.5 补 C++ / Rust 行。`clang-format`、`cargo fmt/clippy`、`gofmt/go vet` 通过。
