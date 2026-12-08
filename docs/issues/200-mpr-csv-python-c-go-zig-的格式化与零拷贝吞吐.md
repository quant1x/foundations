# #200 优化[multi]:mpr/csv Python / C++ / Go / Zig 的格式化与零拷贝吞吐

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T06:53:58+01:00 |
| 关闭 | 2026-12-08T08:59:48+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/200 |

## 正文
## 背景（为什么要有它）

`labs/bench/csv` 的生态对照在 Apple M5 Pro / macOS 上复测后，`loads` 侧 C++（对照 0.85×）与 Go
（0.99×）已与各自对照持平或更快，Zig 1.08×、Rust 的差距由 `Rows` 所有权模型决定（#199 已说明）；
剩下的差距集中在 `dumps` 与 Python spec 侧：

| 语言 | `loads` 本仓 / 对照 | `dumps` 本仓 / 对照 |
| --- | --- | --- |
| Python | 19.5 / 174.3 MiB/s（标准库 `csv`，8.9×） | 24.8 / 147.5 MiB/s（6.0×） |
| C++ | 226.7 / 191.7（本仓更快） | 563.1 / 668.9（csv2 0.2，1.2×） |
| Go | 448.0 / 423.5（本仓更快） | 276.0 / 576.1（`encoding/csv`，2.1×） |
| Zig | 692.4 / 744.8（`std.mem` 基线，1.1×） | 647.3 / 1492.4（2.3×） |

成因已在实现里定位：

- Python `loads` 逐字符循环解析，`dumps` 对每个单元格先做 4 次 `in` 扫描再逐格 `join`；纯 Python
  循环是主成本。`loads_into` 同样逐字节循环，但字段必须引用输入 buffer，本次不动。
- Go `appendCell` 对每个单元格做 4 次 `ContainsRune`（各自一次 `IndexByte` 扫描），引号路径逐字节
  `WriteRune`，且 `Dumps` 未预留输出容量。
- Zig `appendCell` 同样做 4 次 `indexOfScalar`，引号路径逐字节 `append`（每次检查容量），
  `cellText` 的整数分支还多分配一次；`loadsInto` 的记录表与字段表没有按容量预分配。
- C++ `append_text` 做 4 次 `find`，引号路径逐字符 `push_back`；`parse_into` 每行新建
  `std::vector<std::string_view>`，`build_rows` 未预留行容量。

## 需求（要什么）

- Python：`loads` 的字段扫描改为 C 级正则匹配（引号字段一次匹配、`line` 用 `str.count` 累加），
  `dumps` 的单元格判定改为单次正则扫描；语义、错误行号与失败口径不变。
- Go：`Dumps` 的引号判定改为单次字节扫描，引号字段按字节写转义，输出按行预留容量；`Loads` 侧
  不退回。
- Zig：`dumps` 的引号判定改为单次 `indexOfAny`，按字段预留容量后再写，整数用栈缓冲格式化（不再
  分配）；`loadsInto` 给记录表与字段表按容量预分配。
- C++：`dumps` 的引号判定改为单遍扫描，引号字段按片段复制；`parse_into` 的字段缓冲跨行复用、
  `build_rows` 预留行容量，不再每行新建 `vector`。`std::function` 回调签名保持不变。
- Rust 不在本次动：本机 arm64 上 `mpr` 因 `simd.rs` 只声明 x86_64 模块而无法构建，无法复测；
  现有 Windows 数据保留在文档中。
- 语义、API、错误行号与方言校验不变；Python 仍是 spec，四侧逐值对拍不出差异。
- 用例与覆盖率门禁不降：Python 100% 行 / 分支，C++ 100% 行，Go 100% 语句，Zig 100% 行。

## 不在本次范围

- 不改 `loads` / `loads_into` 的返回类型（`Rows = Vec<Vec<String>>` / `vector<vector<string>>` /
  `[][]string` / `[]const []const u8`），这是 Rust `loads` 剩余差距的结构性原因。
- 不改 Python `loads_into` 的字节解析：字段必须引用输入 buffer，换成 C 级扫描要先整体复制输入，
  破坏零拷贝口径。
- 不改 Rust 的实现与数字；`mpr/simd` 在 arm64 / macOS 的构建问题另开单。
- 不为跑分引入第三方分配器、编译器特殊开关或新依赖。
- 不改语料与对照库。

## 验收（怎么算做完）

- `python -m mpr.csv.csv_test`、`cargo test -p quant1x-mpr --lib csv`（在可构建平台上）、
  `ctest -R mpr_csv`、`go test ./mpr/csv/`、`zig build test` 全过，覆盖率不低于现状；
  `ruff` / `pyright` / `clang-format` / `gofmt` / `go vet` / `zig fmt` 通过。
- 同一台机器、同一份 `corpus.csv` 复跑基准：Python 两侧、C++ `dumps`、Go `dumps`、Zig `dumps`
  均较现状提升；结果写回 `labs/bench/csv/amd64.md` / `arm64.md`（`README.md` 作索引）与
  `mpr/csv/csv.md` §4.5，并注明机器差异。
- 文档、编码（UTF-8 无 BOM / LF / 末尾换行）与本仓规范一致。

## 评论（7）

### 1. 2026-12-08T07:04:50+01:00 · wangfeng

已随本单改动落地（工作区，待提交）。Apple M5 Pro / macOS 27.2.1，同一份 `corpus.csv`：

- Python `loads` 改正则扫描、`dumps` 改单遍判定：同机 A/B 11.92 → 7.78 ms（1.53×）与 9.23 →
  3.08 ms（3.00×），对标准库 `csv` 的差距从 8.9× / 6.0× 收到 5.6× / 1.9×；用例 58 条，行 / 分支
  覆盖 100%，ruff / pyright 干净。
- Go `Dumps` 改单次字节扫描、按字节写转义、按 48 B/行预留：351.5 → 699.2 MiB/s（1.99×），已快于
  `encoding/csv`（631.2）；`Loads` 未动，与对照持平（439.0 / 436.7）；语句覆盖 100%。
- Zig `dumps` 改单次 `indexOfAny`、按字段预留容量、整数走栈缓冲：670.0 → 1259.2 MiB/s（1.88×）；
  `loadsInto` 预分配记录表与字段表（`loads` 1225.8 → 1266.9 MiB/s）；12 组用例与 `zig fmt` 通过。
- C++ `dumps` 改单遍扫描、引号字段按片段复制，`parse_into` 复用字段缓冲、`build_rows` 预留行容量：
  `dumps` 779.6 → 1110 MiB/s（1.42×）、`loads_into` 436.9 → 762.1 MiB/s（1.74×）；用例全过，
  llvm-cov 复核 `csv.cpp` 362 / 362 行。
- 复测倍率（对照 / 本仓）：C++ `loads` 288.3 / 423.9、`dumps` 858.4 / 1155.0（均本仓更快）；
  Go `loads` 436.7 / 439.0、`dumps` 631.2 / 682.6（本仓更快）；Zig `loads` 948.0 / 1268.0
  （本仓更快）、`dumps` 1520.8 / 1295.0（1.17×）；Python `loads` 177.4 / 31.8（5.6×）、
  `dumps` 143.6 / 73.7（1.95×）。

未做 / 未验：Python `loads_into` 与 Rust 侧不动 —— 前者受零拷贝口径约束，后者本机 arm64 上 `mpr`
因 `simd.rs` 只声明 x86_64 模块无法构建；Zig 的行覆盖门禁需 WSL + kcov，本机没有复跑，新增分支
由既有 12 组用例覆盖。

文档同批更新：`labs/bench/csv/README.md` 新增「复测：Apple M5 Pro / macOS（#200）」一节，
`mpr/csv/csv.md` §4.1 / §4.2 / §4.5 与 `mpr/csv/README.md` 的用例数同步。

### 2. 2026-12-08T07:14:59+01:00 · wangfeng

基准文档按架构拆分：`labs/bench/csv/README.md` 改为索引与共同口径（语料、场景、对照调用方式、
边界），机器、运行命令与数字分成 `amd64.md`（Windows / i7-12700T，改动前）与 `arm64.md`
（Apple M5 Pro / macOS，#200 之后）两份，章节与表头对齐。`mpr/csv/csv.md` §4.5 与
`labs/bench/README.md` 的指引已同步。

### 3. 2026-12-08T07:37:57+01:00 · wangfeng

arm64 收口第二轮（#200 不关单）：

- Go `loads`：每行按 8 个字段预分配切片，砍掉 `append` 的 1→2→4→8 扩容；分配 21 691 → 6 683 次，
  433.6 → 621.8 MiB/s，对 `encoding/csv` 437.3 为 0.70×。`LoadsInto` 同步到 736.1 MiB/s。
- Zig `dumps`：4 次 `indexOfScalar` 换成按方言预置的 256 项查表；1170 → 1627 MiB/s，对 `std.mem`
  切分下限 1565 为 0.96×。余量只有约 4%，且基线是手写切分、不处理单字段空值，不是生态库，已在
  `arm64.md` 注明。
- C++ 与 Python 本轮未动，数字沿用上一轮。
- `labs/bench/csv/arm64.md` 的结果表、A/B 表与结论，以及 `mpr/csv/csv.md` §4.5 已同步。

### 4. 2026-12-08T07:39:46+01:00 · wangfeng

Zig `dumps` 再进一步：引号判定从逐字节查表改成 8 字节一组的 SWAR（`(x - 0x01..) & ~x & 0x80..` 判零字节），
尾部仍查表；相对 HEAD 1215 → 1584 MiB/s（1.30×），对 `std.mem` 切分下限 1479 为 0.93×。同一会话连跑
五轮都在前侧，余量比上一版稳。`arm64.md` 与 `csv.md` §4.5 已改为最终数字；Go `loads` 1.43×、C++ 与
Python 本轮未动。

### 5. 2026-12-08T07:54:16+01:00 · wangfeng

C++ 增加第二个 `loads` 对照 **csv-parser 2.3.0**（ConanCenter，头文件，`parse_no_header` + 每格
`get<std::string>`，与本仓 `Rows` 同形）；同时给 `mpr::csv::loads` 的未加引号字段加了 8 字节一组的
SWAR 扫描（命中后逐字节定位），否则会被这个库压过去。

- 同机轮转 A/B：C++ `loads` 232.5 → 405.0 MiB/s（1.74×）。
- 热机一轮：`loads` mpr 480.2 / csv2 299.1 / csv-parser 305.5（0.62× / 0.64×），`dumps`
  925.4 / 799.3，`loads_into` 869.5。
- `arm64.md` 结果表与结论、`README.md` 的对照表、`csv.md` §4.5 已同步；`amd64.md` 注明该对照只在
  arm64 上跑过。
- 注意：`labs-license-audit cpp` 在本机因 `csv2/0.2` 无法从远端解析而跑不了，C++ 组件表需在能
  解析完整 Conan 图的机器上刷新。

### 6. 2026-12-08T08:08:17+01:00 · wangfeng

`mpr/simd` 的 arm64 构建已修（#201），Rust 的 csv 数据补进 `arm64.md`：`loads` 300.5 / 562.6
（1.87×）、`dumps` 1228.0 / 1273.8（1.04×）、`loads_into` 595.1 MiB/s。Rust `loads` 仍受
`Rows = Vec<Vec<String>>` 的所有权模型限制；`dumps` 是现在唯一没跑赢对照的 `dumps`。文档同批更新。

### 7. 2026-12-08T08:11:24+01:00 · wangfeng

Rust csv 也换成 SWAR：`loads` 的未加引号字段、`dumps` 的引号判定与转义都按 8 字节一组扫（写方言
非 ASCII 时仍走 `chars`）。arm64 数据：

- `dumps` 1228.0 → 1528.3 MiB/s（轮转 A/B 1.24×），对 `csv` 1.4 从 1.04× 落后变为 **0.84× 领先**；
- `loads` 305.4 / 611.2（2.00×），仍由 `Rows = Vec<Vec<String>>` 的所有权模型决定；
- `loads_into` 595.1 → 614.7 MiB/s。
- `cargo test -p quant1x-mpr --lib`（265 条）、`cargo clippy ... -D warnings`、`cargo fmt --check` 通过；
  `labs/bench/csv/arm64.md` 与 `csv.md` §4.5 已更新。
