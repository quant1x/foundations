# csv：五语言 CSV 解析与格式化基准

五份 harness 各用原生工具链构建、各测各的：Python 走 `python -m`，Rust 走 `cargo bench`，
C++ 走根目录 CMake 的 `mpr_csv_bench`，Go 走 `go test -bench`，Zig 走 `zig build csv-bench`；
没有跨语言绑定，也不把 CSV 包进别的语言。

五侧读同一份 `corpus.csv`，跑同一组场景，打印同一组字段
（`scene= rows= fields= bytes= med_ms= mib_per_sec= ns_per_row=`），可直接对表。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64，NTFS |
| Python | 3.13.17，CPython（spec 侧参考，不设基线） |
| Rust | 1.100.1，`cargo bench`（`harness = false`，`opt-level` 取 bench profile） |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`） |
| Go | 1.27.3，`go test -bench` |
| Zig | 0.17.1，`-O ReleaseFast` |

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
| `loads` | 整份文本解析成记录表；每次迭代重新分配整张表，并把结果写进 volatile / `black_box` 防止被优化掉 |
| `dumps` | 已解析的记录表格式化成文本；`bytes` 取输出文本长度 |
| `loads_into` | 零拷贝行构造：工厂只取首字段，其余字段仍要解析 |

计时口径：预热一次后重复 9 次取中位数；下表每个数字是两轮会话的均值（Go 由 `-bench` 自适应迭代
次数，指标按实际迭代数折算）。
所有场景只在内存里跑，不测 `load` / `dump` 的文件 IO —— 那部分由页缓存与磁盘主导，属
[../wal](../wal/) 的口径。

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

一次会话、五侧同机轮转测得，只用于同机同日比较。单位 `MiB/s` 按语料（或输出文本）字节数折算，
`ns/row` 是每条记录的分摊耗时，越低越好。

| 场景 | 指标 | Python | Rust | C++ | Go | Zig |
| --- | --- | --- | --- | --- | --- | --- |
| `loads` | MiB/s | 6.8 | 26.1 | 32.8 | 204.5 | **409.5** |
| `loads` | ns/row | 6907 | 1789 | 1421 | 228 | **114** |
| `dumps` | MiB/s | 8.8 | 91.9 | 94.6 | 151.2 | **291.6** |
| `dumps` | ns/row | 5273 | 508 | 493 | 309 | **160** |
| `loads_into` | MiB/s | 4.5 | 135.9 | 42.4 | 147.2 | **401.6** |
| `loads_into` | ns/row | 10357 | 343 | 1102 | 317 | **116** |

## 口径与边界

- **所有权模型不同，`loads` 不是等价工作量**：Go 与 Zig 的 `loads` 字段是输入文本的子串，不复制；
  Rust 的 `Rows` 每字段独占 `String`；C++ 每字段一个 `std::string`（短字段走 SSO，多数列不落到堆）；
  Python 每字段是切片副本。因此 `loads` 的差距主要反映"分配与复制多少"，不是解析算法快慢。
  `loads_into` 才是五侧语义更接近的零拷贝路径，但 Go 每行仍要构造字段切片，C++ 每行一次回调与
  一段 `string_view` 数组，成本模型也不完全一致。
- 只做同机、同次运行的相对比较；结果受 CPU 频率、后台负载与首次运行预热影响，不设 CI 门槛。
- Python 是 spec 侧，用于确认语义一致的实现大概在什么量级，不作性能基线。
- 五侧只读 `corpus.csv`，不改写；每个场景不落盘，进程退出即释放。
- 数字变化时同步更新本文件与 [../../../mpr/csv/csv.md](../../../mpr/csv/csv.md) §4.5。
