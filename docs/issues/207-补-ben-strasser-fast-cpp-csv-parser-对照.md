# #207 特性[bench]:csv C++ 对照补 Ben Strasser 的 fast-cpp-csv-parser

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T02:54:29+01:00 |
| 关闭 | 2026-12-11T02:57:16+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/207 |

## 正文
## 背景（为什么要有它）

`labs/bench/csv` 的 C++ 对照现在只有 csv2 0.2 与 vincentlaucsb/csv-parser 2.3.0（conan 配方
`vincentlaucsb-csv-parser`）。常说的 "fast-cpp-csv-parser" 一般指 Ben Strasser 那份单头文件
（`io::CSVReader`），它不在 conan / vcpkg 的常规源里，之前没有纳入。

它有一个硬限制：`LineReader::next_line()` 按 `\n` 切行、不跟踪引号状态，**不支持引号内换行**。
本目录主语料 `corpus.csv` 有 1/6 记录跨行，直接喂会解析失败，因此需要一份单行语料变体。

## 需求（要什么）

- vendor Ben Strasser 的 `csv.h` 到 `labs/bench/csv/third_party/fast-cpp-csv-parser/`，附
  上游 LICENSE（BSD-3-Clause）、来源 URL、取用时的 commit 与"为什么 vendor"的说明。
- 新增 `corpus_singleline.csv`：与主语料同构（5000 行 × 6 字段），只把 `note` 的第 4 种从
  引号内换行改成不带换行的 `line break`。
- `mpr_csv_bench` 增加单行语料上的 `loads` 对照：本仓、csv2、csv-parser、fcpp 四份同一输入，
  输出沿用 `scene= lib= rows= fields= bytes= med_ms= mib_per_sec= ns_per_row=`。
- 文档：`README.md` 记两份语料与 fcpp 的限制；`amd64.md` 加单行语料结果表；`csv.md` §4.5 提一句。

## 不在本次范围

- 不改主语料，也不把 fcpp 的结果混进主语料的表（两者负载不同）。
- 不测 fcpp 的写侧（该库没有 writer）。
- 不改 Python / Rust / Go / Zig 的 harness。

## 验收（怎么算做完）

- `cmake --build build/release-dynamic --config Release --target mpr_csv_bench` 通过，运行输出含
  `lib=fcpp` 行，且四份实现在同一份 `corpus_singleline.csv` 上 `rows=5000 fields=6`。
- `amd64.md` 的单行语料表与本机实测一致，说明写在 README 的「负载」节。
- 主语料结果、`ctest -R mpr_csv` 与覆盖率不受影响；新增文件 UTF-8 无 BOM、LF、末尾一个换行。

## 评论（2）

### 1. 2026-12-11T02:57:00+01:00 · wangfeng

已随 d439637 落地：vendor Ben Strasser csv.h（commit 574a9fe，BSD-3-Clause），新增 corpus_singleline.csv（5000 行，242984 字节），mpr_csv_bench 增加 loads_singleline 四份对照。amd64 结果：本仓 39.3、csv2 69.1（1.76×）、csv-parser 52.3（1.33×）、fcpp 146.0 MiB/s（3.71×）。fcpp 是四份里最快的：整份读入内部缓冲、原地按 NUL 切分、列变量复用；它按行切分，才只能用单行语料。注意：该库按 
 切行，不支持引号内换行，主语料仍只跑前三份。

### 2. 2026-12-11T02:57:10+01:00 · wangfeng

更正上条：落地提交是 d439637（不是 d1c8b02）。其余内容不变。
