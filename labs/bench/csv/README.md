# csv：五语言 CSV 解析与格式化的生态对照基准

五份 harness 各用原生工具链构建、各测各的：Python 走 `python -m`，Rust 走 `cargo bench`，
C++ 走根目录 CMake 的 `mpr_csv_bench`，Go 走 `go test -bench`，Zig 走 `zig build csv-bench`；
没有跨语言绑定，也不把 CSV 包进别的语言。

每门语言除本仓实现外，都取该语言生态里的对照实现，读同一份 `corpus.csv`、跑同一组场景，
打印同一组字段（`scene= lib= rows= fields= bytes= med_ms= mib_per_sec= ns_per_row=`），可直接对表。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64，NTFS |
| Python | 3.13.17，CPython；对照 `csv`（标准库）与 pandas 3.1.1 |
| Rust | 1.100.1，`cargo bench`（`harness = false`）；对照 `csv` 1.4 |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`）；对照 csv2 0.2（头文件） |
| Go | 1.27.3，`go test -bench`；对照 `encoding/csv`（标准库） |
| Zig | 0.17.1，`-O ReleaseFast`；无兼容对照包，见下 |

## 语料

`corpus.csv` 是本目录唯一输入，五侧只读、不写：**5000 行 × 6 字段，244 650 字节**，UTF-8
无 BOM、LF 行尾。每条记录 `code,name,price,volume,flag,note`：

| 列 | 内容 |
| --- | --- |
| `code` | `sh600000` 起逐行递增的 6 位代码 |
| `name` | 4 个中文名轮转（各 12 字节，走多字节路径） |
| `price` | 整数，按 `1000 + (i × 37) % 90000` 取值 |
| `volume` | 整数 |
| `flag` | `true` / `false` 交替 |
| `note` | 6 种轮转：普通、含逗号、含转义引号、引号内换行、空字段、中文字段 |

`note` 的第 4 种带换行，因此约 1/6 的记录跨两行 —— 解析器要按引号状态跨行读，而不是按行切分。
改动语料等于换负载，结果与 `csv.md` §4.5 必须同批更新。

## 负载

三个场景，五侧同名同口径：

| 场景 | 做什么 |
| --- | --- |
| `loads` | 整份文本解析成记录表；每次迭代重新分配整张表，结果写进 volatile / `black_box` 防止被优化掉 |
| `dumps` | 已解析的记录表格式化成文本；`bytes` 取输出文本长度 |
| `loads_into` | 零拷贝行构造：工厂只取首字段，其余字段仍要解析；生态里无对应 API，只测本仓 |

对照实现与调用方式：

| 语言 | 本仓 | 对照实现 | 对照侧怎么调用 |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 标准库 `csv`；pandas 3.1.1 | `csv.reader` / `csv.writer`；`read_csv(dtype=str, na_filter=False)` / `to_csv` |
| Rust | `mpr::csv` | `csv` 1.4 | `Reader::records()` 逐条 `StringRecord`；`Writer::write_record` |
| C++ | `mpr::csv` | csv2 0.2 | `Reader::parse_view` + 每格 `read_value` 还原转义；`Writer::write_rows` |
| Go | `mpr.csv` | `encoding/csv` | `Reader.ReadAll`；`Writer.WriteAll` + `Flush` |
| Zig | `mpr.csv` | **无兼容包** | 只用 `std.mem` 的按字节切分（不还原 `""`、不去 BOM），当作"自己写"的成本下限 |

Zig 生态现存的 CSV 包（`DISTREAT/zig-csv`、`beho/zig-csv`、`bensu/csv-zig` 等）都停在 Zig
0.11 / 0.12 的 `std.fs.File.Reader` 与 `std.io` 时代，与 0.17 的 `std.Io` 不兼容，无法直接拉进来跑；
硬要对照只能 vendor 旧包再移植，测到的也不是那个包原样。因此 Zig 这一行是与标准库切分基线比，
并在下面结果里标明它是基线而非第三方库。

计时口径：预热一次后重复 9 次取中位数；下表每个数字是两轮会话的均值（Go 由 `-bench` 自适应迭代
次数，指标按实际迭代数折算）。所有场景只在内存里跑，不测 `load` / `dump` 的文件 IO —— 那部分由
页缓存与磁盘主导，属 [../wal](../wal/) 的口径。

## 运行

```bash
# Python（仓库根）
python -m labs.bench.csv.csv_bench

# Rust
cargo bench -p labs --bench csv_bench

# C++
cmake --build build/release-dynamic --config Release --target mpr_csv_bench
build/release-dynamic/Release/mpr_csv_bench.exe

# Go
go test -run=NONE -bench=. ./labs/bench/csv/

# Zig
zig build csv-bench -Doptimize=ReleaseFast
```

## 结果

五侧同机轮转测得（本次会话），只用于同机同日比较。`MiB/s` 按语料（或输出文本）字节数折算，
`ns/row` 是每条记录的分摊耗时；**倍率 = 对照 / 本仓**，大于 1 表示对照更快。

### 解析 `loads`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.4 | 4987 | 标准库 `csv` | 77.9 | 599 | 8.3× |
| Python | `mpr.csv` | 9.4 | 4987 | pandas 3.1.1 | 98.9 | 472 | 10.5× |
| Rust | `mpr::csv` | 33.7 | 1383 | `csv` 1.4 | 199.8 | 234 | 5.9× |
| C++ | `mpr::csv` | 47.8 | 977 | csv2 0.2 | 76.3 | 612 | 1.6× |
| Go | `mpr.csv` | 177.8 | 262 | `encoding/csv` | 205.5 | 227 | 1.2× |
| Zig | `mpr.csv` | 408.6 | 114 | `std.mem` 基线 | 460.4 | 101 | 1.1× |

### 格式化 `dumps`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.7 | 4822 | 标准库 `csv` | 75.3 | 619 | 7.8× |
| Python | `mpr.csv` | 9.7 | 4822 | pandas 3.1.1 | 41.9 | 1115 | 4.3× |
| Rust | `mpr::csv` | 578.6 | 81 | `csv` 1.4 | 543.9 | 86 | 0.9×（本仓更快） |
| C++ | `mpr::csv` | 242.1 | 193 | csv2 0.2 | 308.9 | 151 | 1.3× |
| Go | `mpr.csv` | 163.2 | 286 | `encoding/csv` | 328.8 | 142 | 2.0× |
| Zig | `mpr.csv` | 290.1 | 161 | `std.mem` 基线 | 608.0 | 77 | 2.1× |

### 零拷贝行构造 `loads_into`

生态里没有等价 API，只记本仓：

| 语言 | MiB/s | ns/row |
| --- | --- | --- |
| Python | 5.2 | 8890 |
| Rust | 156.9 | 298 |
| C++ | 42.9 | 1087 |
| Go | 174.7 | 267 |
| Zig | 381.1 | 122 |

## 结论

- **解析**：Go（1.2×）与 Zig（1.1×）基本追平对照，C++ 1.6×；Rust 仍 5.9×。Rust 的差距是
  `Rows = Vec<Vec<String>>` 的所有权模型决定的：5000 行 × 6 字段要 30000 次 `String` 分配，而 `csv`
  的 `StringRecord` 每条记录只分配一块缓冲。实测 3 万个短 `String` 的分配与复制就要 3.4–4 ms，
  已经超过本仓整轮解析（6.9 ms）的一半；`loads_into`（只解析、不复制字段）只要 298 ns/row，可见
  剩余时间基本都在分配上。不改 `Rows` 的类型，这条差距消不掉。
- **格式化**：Rust 已快于 `csv` crate（81 vs 86 ns/row）。两侧都改成"直接往输出缓冲写、不为每个
  单元格建临时字符串"之后，Rust 甚至超过对照；C++ 1.3×，Go 2.0×，Zig 2.1×。
- **零拷贝**：`loads_into` 只取首字段时，Rust 298 ns/row 比自身 `loads` 快约 4.6 倍，再次印证
  分配是主成本；C++ 1087 ns/row 慢在每行一次 `std::function` 回调与 `string_view` 数组，Go 267 ns/row
  卡在每行构造字段切片。
- 本仓实现带方言校验、错误行号与 `""` 还原，对照侧调用方式见上表；这不是"同算法比快慢"，而是
  "在本仓这套语义下，生态常用实现能跑多快"。

## 口径与边界

- 只做同机、同次运行的相对比较；结果受 CPU 频率、后台负载与预热影响，不设 CI 门槛。
- 对照侧的入参都是"已读入内存的同一份文本/字节"，不含文件 IO；`bytes` 用各自输出文本长度。
- 对照实现只用于基准，不进入任何生产依赖：Rust 的 `csv` 在 `labs` 的 `[dev-dependencies]`，C++ 的
  csv2 只在 `mpr_csv_bench` 目标上链接。
- Python 是 spec 侧，用于确认语义一致的实现大概在什么量级，不作性能基线。
- Zig 的对照是 `std.mem` 基线而非第三方库（原因见「负载」一节）；它不还原 `""`、不去 BOM，与
  `mpr.csv` 的工作量并不等价。
- 数字变化时同步更新本文件与 [../../mpr/csv/csv.md](../../../mpr/csv/csv.md) §4.5。
