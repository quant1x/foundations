# #198 特性[bench]:mpr/csv 五语言基准

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T03:43:12+01:00 |
| 关闭 | 2026-12-08T09:05:17+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/198 |

## 正文
## 背景（为什么要有它）

`mpr/csv` 已在 Python / Rust / C++ / Go / Zig 五侧落地，语义与覆盖率都有用例守着，但没有吞吐数据。
调用方（行情表、配置表导入）关心解析与格式化的实际速度，同一份语料上各语言的相对位置也没有基线，
既无法判断一次改动是赢是输，也无从发现某一侧的实现退化。

`labs/bench/` 已是基准的落点（按被测对象分目录、各用原生工具链、目录自带说明），csv 缺自己的目录。

## 需求（要什么）

- 在 `labs/bench/csv/` 建立基准，五侧共用一份 `corpus.csv`：5000 行 × 6 字段，覆盖普通字段、
  含逗号字段、含转义引号字段、引号内换行、空字段与多字节中文。
- 三个场景，五侧同名同口径：`loads`（整份解析成记录表）、`dumps`（记录表格式化成文本）、
  `loads_into`（零拷贝行构造，工厂只取首字段）。
- 五份 harness 各用原生工具链：Python（spec 侧参考）、Rust `cargo bench`、C++ CMake 目标、
  Go `go test -bench`、Zig `zig build csv-bench`；都打印同一组字段
  `scene=... rows=... fields=... bytes=... med_ms=... mib_per_sec=... ns_per_row=...`。
- 补 `labs/bench/csv/README.md`：机器与工具链、语料构成、负载、各语言运行命令、同机结果、口径边界。
- 构建入口登记：根 `CMakeLists.txt` 的 `mpr_csv_bench`、`labs/Cargo.toml` 的 `[[bench]]`、
  `build.zig` 的 `csv-bench` 步骤、`labs/bench/README.md` 的索引。
- `mpr/csv/csv.md` §4.5 填基线并指向 `labs/bench/csv/`。

## 不在本次范围

- 不改 Python / Rust / C++ / Go / Zig 的 csv 实现、语义与 API。
- 不设 CI 门槛，不做跨语言绑定，不把绑定开销算进被测对象。
- 不测文件 IO（`load` / `dump` 的磁盘部分）：结果由页缓存与磁盘主导，属 `labs/bench/wal` 的口径。

## 验收（怎么算做完）

- 五侧命令均可跑通，同一份语料、同一组场景，输出字段一一对应、可直接对表。
- `labs/bench/csv/README.md` 与 `mpr/csv/csv.md` §4.5 记录同机结果与 commit，数字带单位与环境。
- `corpus.csv` 入库，字节数写进 README；五侧报告的 `bytes=` 与之一致。
- 新增与改动文件为 UTF-8 无 BOM、LF、末尾一个换行；`zig build test`、`cargo test`、`go vet` 不受影响。

## 评论（3）

### 1. 2026-12-08T03:52:17+01:00 · wangfeng

已随 a1b25c1 落地：labs/bench/csv 下五份 harness（Python / Rust / C++ / Go / Zig）共读 corpus.csv（5000 行 × 6 字段，244650 字节），测 loads / dumps / loads_into；五侧命令均跑通，结果与口径写入 labs/bench/csv/README.md，mpr/csv/csv.md §4.5 补 loads 基线。cargo fmt/clippy --benches、clang-format、gofmt/go vet、ruff/pyright、zig fmt、zig build test 通过。

### 2. 2026-12-08T04:01:30+01:00 · wangfeng

已随 340b7b4 补各语言生态对照（同一份 corpus.csv，5000 行 × 6 字段）：Python 标准库 csv / pandas 3.1.1，Rust csv 1.4，C++ csv2 0.2，Go encoding/csv，Zig 因生态包停在 0.11/0.12、与 0.17 的 std.Io 不兼容，对照改用 std.mem 切分基线并在文档标明。结果：loads 侧 Go 1.03×、Zig 1.1× 与对照持平；Rust 6.6×、C++ 2.0×、Python 8.0×（pandas 9.6×）慢在字段分配；dumps 五侧 2.1×–8.4× 慢于对照。表格与结论见 labs/bench/csv/README.md 与 csv.md §4.5。Zig 的对照口径待确认，工单暂不关闭。

### 3. 2026-12-08T06:38:08+01:00 · wangfeng

基准数字已随 #199（04ad2d9 / efa3ae0）刷新：Rust dumps 从 4.3× 落后变为快于 csv crate（578.6 vs 543.9 MiB/s），C++ loads 2.0×→1.6×、dumps 3.0×→1.3×；Rust loads 仍 5.9×，由 Rows=Vec<Vec<String>> 的 30000 次 String 分配决定，不改返回类型消不掉。详见 labs/bench/csv/README.md 与 csv.md §4.5。
