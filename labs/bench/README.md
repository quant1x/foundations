# bench

基准测试按被测对象分目录，每个目录自带 `README.md`：负载、构建命令、同机结果与结论都在那一份里。

| 目录 | 被测对象 | 说明 |
| --- | --- | --- |
| [pool](pool/) | 内存池 | `slab`（Zig / C11 两份实现）与 mimalloc 1.9.5 的同负载对比，另含 Python 绑定的调用开销 |
| [wal](wal/) | WAL 提交与 checkpoint | Rust / C++ / Go / Zig 的提交吞吐、`fsync` 成本、页大小影响与 checkpoint 专项；机器与结果按 [amd64](wal/amd64.md) / [arm64](wal/arm64.md) 分册，目录 `README.md` 是索引与共同口径 |
| [simd](simd/) | 向量批处理 | 四语言 simd 的逐元素吞吐（Zig `generic`/原生核、C++ xsimd、Rust、Go）；机器与结果按 [amd64](simd/amd64.md) / [arm64](simd/arm64.md) 分册，目录 `README.md` 是索引与共同口径 |
| [csv](csv/) | CSV 解析与格式化 | 同一份 5000 行语料上，五侧实现与本语言生态 CSV 库（标准库 `csv` / pandas / `csv` 1.4 / csv2 / csv-parser / `encoding/csv`）的 `loads` / `dumps` 吞吐对比；机器与结果按 [amd64](csv/amd64.md) / [arm64](csv/arm64.md) 分册，目录 `README.md` 是索引与共同口径 |

约定：

- 一个被测对象一个目录，目录内自带构建入口（Zig 的 `build.zig` 步骤或独立的 CMake 工程）；
- 各实现**各用原生工具链、各测各的**，不做跨语言绑定，避免把绑定开销算进被测对象；
- 目录内的 `README.md` 记录测量方法、机器与结果，数字变了要同步更新。
