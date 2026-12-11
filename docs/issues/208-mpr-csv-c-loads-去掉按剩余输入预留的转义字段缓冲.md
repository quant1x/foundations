# #208 优化[cpp]:mpr/csv C++ loads 去掉按剩余输入预留的转义字段缓冲

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T03:06:42+01:00 |
| 关闭 | 2026-12-11T03:12:04+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/208 |

## 正文

## 背景（为什么要有它）

#207 把 Ben Strasser 的 fast-cpp-csv-parser（fcpp）拉进 `labs/bench/csv` 做 C++ 对照：同一份
`corpus_singleline.csv` 上 fcpp 146.0 MiB/s、本仓 `mpr::csv` 39.3 MiB/s，差 3.71×。README 把差距
归到 fcpp「几乎不做额外分配」——整份输入读进内部缓冲、原地切分、列变量复用。

照这个口径复查 `parse_field`（`mpr/csv/csv.cpp`），找到一处容量预留按输入长度算：含 `""` 的字段
第一次遇到转义时执行 `owned.reserve(length - start)`，其中 `length` 是**全文长度**、`start` 是该
字段起点，等于每个含转义的字段都按「从该字段到文末」预留。主语料 5000 行里有 833 个这样的字段，
单次解析累计预留 833 × 约 244 KB ≈ 200 MB，随即整份丢弃。`loads` 与 `loads_into` 共用
`parse_field`，两侧同时被拖住：本机实测 `loads` 5.96 ms、`loads_into` 3.77 ms，而纯扫描不该到这个量级。

## 需求（要什么）

- 转义字段的缓冲不再按剩余输入预留：从空串按需增长，短字段落在 SSO 内，长字段按倍增扩容。
- 语义零变化：引号、`""` 还原、引号内换行、LF / CRLF / CR 三种行尾、空行跳过、错误行号与消息，
  仍与 Python spec 逐值一致。
- 同轮复测 C++ `loads` / `loads_into` 与单行语料的四份对照（本仓、csv2 0.2、csv-parser 2.3.0、fcpp），
  更新 `labs/bench/csv/amd64.md`、`labs/bench/csv/README.md`（如口径有变）与 `mpr/csv/csv.md` §4.5。
- arm64 分册的 C++ 行标注为改动前数字：手上没有 arm64 机器，本次不重测。

## 不在本次范围

- 不改 `Rows` 返回类型：每行一次 `std::vector<std::string>` 分配、每字段一个 `std::string` 是契约。
- 不改扫描算法（未加引号字段已是 8 字节一组的 SWAR）；不引入「按行预切分」的新架构。
- 不改 Rust / Go / Zig。Rust 的 `String::with_capacity(length - start)` 是同一形态，另开一单。
- 不改两份语料与 harness 场景。

## 验收（怎么算做完）

- `ctest --test-dir build/release-dynamic -C Release -R mpr_csv` 通过；`clang-format --dry-run -Werror` 通过。
- 覆盖率不变：只删一次容量预留，不新增可执行分支与代码行。
- `amd64.md` 主语料与单行语料的 C++ 行、`csv.md` §4.5 的 C++ 行 / 倍率 / 结论，均为同轮实测。

## 评论（3）

### 1. 2026-12-11T03:11:26+01:00 · wangfeng

已落地（未提交）：主语料上 C++ `loads` 5.96 ms → 1.15 ms、`loads_into` 3.77 ms → 0.45 ms（本机六轮中位数）。单行语料同轮：本仓 201.4 MiB/s、csv2 67.7、csv-parser 44.4、fcpp 140.4；fcpp 的 140.4 与 #207 记的 146.0 对得上，说明对照侧没漂移，本仓从 39.3 提到 201.4，3.71× 的落后变成反超 1.43×。改法：删掉 `owned.reserve(length - start)`，转义字段从空串按需增长。ctest -R mpr_csv 通过，OpenCppCoverage 复核 csv.cpp 280/280、csv.h 22/22，clang-format --dry-run -Werror 通过。Rust 的 csv.rs 里 String::with_capacity(length - start) 是同一形态，另开一单。

### 2. 2026-12-11T03:15:02+01:00 · wangfeng

补正文档口径：fcpp 的读侧是零拷贝——整份输入读进自己的缓冲后按 NUL 原地切列、`""` 原地压实，字段以 `char*` 指回缓冲；此前写成「列变量复用、几乎不做额外分配」把重点说偏了。bench 那一行为交付同样的 `vector<vector<string>>` 才把 6 列各 `assign` 一次，所以它落在 `loads` 列是同口径，不能拿去和 `loads_into`（parse-only）比。amd64.md、csv.md §4.5、README.md 已按此改。

### 3. 2026-12-11T03:19:12+01:00 · wangfeng

已提交：7306d31（perf[cpp]:#208）。本地 0.5.x 领先 origin 6 个提交，未 push。
