# #199 优化[multi]:mpr/csv Rust 与 C++ 的解析 / 格式化吞吐

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T06:30:40+01:00 |
| 关闭 | 2026-12-08T06:37:41+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/199 |

## 正文
## 背景（为什么要有它）

`labs/bench/csv` 的生态对照显示，同一份 5000 行语料上 Rust 与 C++ 明显落后于本语言常用库：

| 语言 | `loads` 本仓 / 对照 | `dumps` 本仓 / 对照 |
| --- | --- | --- |
| Rust | 33.3 / 220.1 MiB/s（`csv` 1.4，6.6×） | 128.8 / 547.7 MiB/s（4.3×） |
| C++ | 45.9 / 91.0 MiB/s（csv2 0.2，2.0×） | 124.8 / 379.7 MiB/s（3.0×） |

成因已在实现里定位：

- Rust `loads` 经由 `loads_into` 的工厂，每行先建 `Vec<Cow>`（从 0 容量增长，3 次再分配）、再由
  `collect::<Row>()` 建第二个 `Vec`，每字段再 `String::from`；`dumps` 的 `append_cell` 对每个单元格
  先 `cell_text` 生成临时 `String`（整数 / 文本各一次分配）。
- C++ `parse_into` 用 `std::function` 每行一次间接调用，并每行新建 `std::vector<std::string_view>`；
  `loads` 再用 `Row` 拷一遍；`dumps` 的 `cell_text` 每格返回 `std::string` 后再扫一遍找引号。

## 需求（要什么）

- Rust：`loads` 直接解析进复用的字段缓冲与按容量预分配的 `Row`，去掉 `Vec<Cow>` 增长与二次 `collect`；
  `dumps` 直接在输出 `String` 上写字面量与整数，不再为每个单元格建临时 `String`。
- C++：`parse_into` 的回调改为模板参数（去掉 `std::function`），字段缓冲跨行复用；`loads` 预留行容量；
  `dumps` 从 `std::variant` 直接写输出（文本用 `string_view`、整数用 `std::to_chars`），去掉每格 `std::string`。
- 语义、API、错误行号与方言校验不变；Python 侧仍是 spec，Rust / C++ 逐值对拍不出差异。
- 用例与覆盖率门禁不降：C++ 保持 OpenCppCoverage 行覆盖 100%，Rust 函数 100%、源码行无未覆盖。

## 不在本次范围

- 不改 `loads` / `loads_into` 的返回类型（`Rows = Vec<Vec<String>>` / `Rows = vector<vector<string>>`）；
  `Rows` 的所有权模型是 Rust 与 csv 的 `StringRecord`（每记录一块缓冲）之间的结构性差异，不在本次动。
- 不改 Python / Go / Zig 的实现，也不改语料与对照库。
- 不为跑分引入第三方分配器或编译器特殊开关。

## 验收（怎么算做完）

- `cargo test -p quant1x-mpr --lib csv`、`cargo llvm-cov`、`ctest -R mpr_csv`、OpenCppCoverage 全过，
  覆盖率不低于现状。
- 同一台机器、同一份 `corpus.csv` 复跑基准：Rust / C++ 的 `loads` 与 `dumps` 均较现状提升，
  结果写回 `labs/bench/csv/README.md` 与 `mpr/csv/csv.md` §4.5，并说明剩余差距的结构性原因。

## 评论（1）

### 1. 2026-12-08T06:37:39+01:00 · wangfeng

已随 04ad2d9 落地：Rust loads 去掉每行 Vec<Cow> 与二次 collect、dumps 直接写输出（578.6 vs csv crate 543.9 MiB/s，已快于对照）；C++ loads 改 parse_rows 直进 Rows，dumps 直接写文本与 to_chars 整数（loads 47.8 vs csv2 76.3，1.6×；dumps 242.1 vs 308.9，1.3×）。剩余：Rust loads 33.7 vs 199.8（5.9×）由 Rows=Vec<Vec<String>> 的 30000 次 String 分配决定，实测分配本身 3.4–4 ms，超过整轮解析 6.9 ms 的一半，不改类型消不掉。覆盖率：Rust 函数 100%、行 761 中 3 行宏计数；C++ OpenCppCoverage 269/269。
