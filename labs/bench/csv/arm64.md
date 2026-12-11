# csv（arm64）：Apple M5 Pro / macOS

共同口径（语料、场景、对照调用方式、边界）见 [README.md](README.md)。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | Apple M5 Pro，15 逻辑核 |
| 系统 | macOS 27.2.1，arm64 |
| Python | 3.13.18，CPython；对照 `csv`（标准库）与 pandas 3.1.1 |
| Rust | 1.100.1，`cargo bench`（`harness = false`）；对照 `csv` 1.4；`mpr/simd` 在 arm64 走通用实现 |
| C++ | Apple clang 21.0.0，`-O2`；对照 csv2 0.2 与 csv-parser 2.3.0（都是头文件） |
| Go | 1.27.4，`go test -bench`；对照 `encoding/csv`（标准库） |
| Zig | 0.17.1，`-O ReleaseFast`；无兼容对照包，见 [README.md](README.md)「负载」 |

## 运行

```bash
# Python（仓库根）
python -m labs.bench.csv.csv_bench

# Rust
cargo bench -p labs --bench csv_bench

# C++：CMakePresets 只有 Visual Studio 生成器，arm64 手工编译；
#   $CSV2_INCLUDE 指向 csv2 0.2 头文件目录
clang++ -O2 -std=c++20 -I. -I"$CSV2_INCLUDE" \
    -DMPR_CSV_CORPUS='"labs/bench/csv/corpus.csv"' \
    labs/bench/csv/csv_bench.cpp mpr/csv/csv.cpp -o build/csv_bench
build/csv_bench   # 在仓库根执行，语料按相对路径读取

# Go
go test -run=NONE -bench=. ./labs/bench/csv/

# Zig
zig build csv-bench -Doptimize=ReleaseFast
```

## 结果

本机是受管环境，连续跑多轮时 CPU 配额会波动，同一进程内的倍率稳定、跨轮绝对值可差数倍；下表的
倍率取自同一轮，绝对值取各侧热机轮，只用于同轮对比。`MiB/s` 按语料（或输出文本）字节数折算，`ns/row` 是每条记录的分摊
耗时；**倍率 = 对照 / 本仓**，大于 1 表示对照更快。

`loads` 一列先读 [README.md](README.md)「负载」里的「读数的含义」：Go / Zig 的字段是视图，
Rust / C++ / Python 返回拥有字段的新表；横比零拷贝口径看 `loads_into`。本分册的 Zig `loads`
37 ns/row 与 `loads_into` 37 ns/row 基本相同；C++ 97 vs 54、Rust 153 vs 76（都是 #208 / #209 之前），
差的也是字段复制。

本分册是 #200 之后的数字；改动前后的同机 A/B 见本节末尾。C++ 的 `loads` / `loads_into` 两行是
#208 之前、Rust 的 `loads` / `loads_into` 两行是 #209 之前（转义字段按剩余输入预留容量）的数字：
手上没有 arm64 机器，未在本机复测，判定时只看同轮倍率、不要与 amd64 分册的新数字横比。

### 解析 `loads`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 31.8 | 1468 | 标准库 `csv` | 177.4 | 263 | 5.6× |
| Python | `mpr.csv` | 31.8 | 1468 | pandas 3.1.1 | 135.3 | 345 | 4.3× |
| Rust | `mpr::csv` | 305.4 | 153 | `csv` 1.4 | 611.2 | 76 | 2.00× |
| C++ | `mpr::csv` | 480.2 | 97 | csv2 0.2 | 299.1 | 156 | 0.62×（本仓更快） |
| C++ | `mpr::csv` | 480.2 | 97 | csv-parser 2.3.0 | 305.5 | 153 | 0.64×（本仓更快） |
| Go | `mpr.csv` | 628.0 | 74 | `encoding/csv` | 437.3 | 107 | 0.70×（本仓更快） |
| Zig | `mpr.csv` | 1168.0 | 40 | `std.mem` 基线 | 886.0 | 53 | 0.76×（本仓更快） |

### 格式化 `dumps`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 73.7 | 634 | 标准库 `csv` | 143.6 | 325 | 1.9× |
| Python | `mpr.csv` | 73.7 | 634 | pandas 3.1.1 | 91.1 | 512 | 1.24× |
| Rust | `mpr::csv` | 1528.3 | 31 | `csv` 1.4 | 1289.3 | 36 | 0.84×（本仓更快） |
| C++ | `mpr::csv` | 925.4 | 50 | csv2 0.2 | 799.3 | 58 | 0.86×（本仓更快） |
| Go | `mpr.csv` | 675.6 | 69 | `encoding/csv` | 631.0 | 74 | 0.93×（本仓更快） |
| Zig | `mpr.csv` | 1584.0 | 29 | `std.mem` 基线 | 1479.0 | 32 | 0.93×（本仓更快） |

### 零拷贝行构造 `loads_into`

生态里没有等价 API，只记本仓：

| 语言 | 本仓 | MiB/s | ns/row |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 12.6 | 3715 |
| Rust | `mpr::csv` | 614.7 | 76 |
| C++ | `mpr::csv` | 869.5 | 54 |
| Go | `mpr.csv` | 736.1 | 63 |
| Zig | `mpr.csv` | 1143.0 | 41 |

### 改动前后（#200，同机 A/B）

| 语言 | 场景 | 改动前 | 改动后 | 提升 |
| --- | --- | --- | --- | --- |
| Python | `loads` | 11.92 ms | 7.78 ms | 1.53× |
| Python | `dumps` | 9.23 ms | 3.08 ms | 3.00× |
| C++ | `loads` | 232.5 MiB/s | 405.0 MiB/s | 1.74× |
| C++ | `dumps` | 779.6 MiB/s | 1110 MiB/s | 1.42× |
| C++ | `loads_into` | 436.9 MiB/s | 762.1 MiB/s | 1.74× |
| Go | `loads` | 433.6 MiB/s | 621.8 MiB/s | 1.43× |
| Go | `dumps` | 351.5 MiB/s | 699.2 MiB/s | 1.99× |
| Zig | `loads` | 1225.8 MiB/s | 1266.9 MiB/s | 1.03× |
| Zig | `dumps` | 1215.0 MiB/s | 1584.0 MiB/s | 1.30× |
| Rust | `dumps` | 1228.0 MiB/s | 1528.3 MiB/s | 1.24× |

每行是各自轮转 A/B 会话的结果，不同行的会话不同，不宜互相换算。本轮收益主要来自分配策略：
Go 每行按 8 个字段预分配切片（21 691 → 6 683 次 alloc），Zig 的 `dumps`、C++ 的 `loads`、Rust 的
`loads` / `dumps` 都改成 8 字节一组的 SWAR 扫描（尾部逐字节/查表），C++ 的 `loads_into` 复用字段
缓冲。Rust 另修了 `mpr/simd` 的 arm64 构建（AVX2 分支按 `#[cfg]` 去掉，走通用实现）。

## 结论

- **Python（spec 侧）**：`loads` 31.8 / 177.4（5.6×）、`dumps` 73.7 / 143.6（1.9×）。正则扫描与
  单遍判定之后，两侧较改动前分别快 1.53× 与 3.00×，但对 C 实现的标准库仍有量级差；Python 数字只作
  语义一致的参考，不作性能基线。
- **Rust**：`loads` 305.4 / 611.2（2.00×），剩下的差距是 `Rows = Vec<Vec<String>>` 的所有权模型
  （每字段一个 `String`，30k 次分配）；`dumps` 1528.3 / 1289.3（0.84×，SWAR 后反超，改动前是 1.04×
  落后）；`loads_into` 595.1 → 614.7。arm64 上 `mpr/simd` 的 AVX2 分支被 `#[cfg]` 去掉，走
  `simd_generic.rs`，没有手写 NEON 核。`loads` / `loads_into` 是 #209 之前的数字，本机未复测。
- **C++**：`loads` 480.2 / 299.1（快 1.6×）、对 csv-parser 2.3.0 305.5（快 1.57×）；`dumps`
  925.4 / 799.3；`loads_into` 869.5。未加引号字段的 SWAR 扫描把 `loads` 拉快 1.74×（A/B），
  是这一轮 C++ 的主要收益。以上 `loads` / `loads_into` 是 #208 之前的数字：那次改的转义字段容量
  预留会再动这两行，本机未复测。
- **Go**：`loads` 628.0 / 437.3（快 1.43×），来自每行按 8 个字段预分配切片、砍掉 `append` 的
  1→2→4→8 扩容；`dumps` 675.6 / 631.0 快于标准库，来自单次字节扫描与按行预留输出。
- **Zig**：`loads` 1168.0 / 886.0（快 1.32×）；`dumps` 1584.0 / 1479.0（快约 7%）。`dumps` 的余量
  比上一轮稳：SWAR 扫描之后同一会话连跑五轮都在前侧；基线仍是手写的切分下限、不处理单字段空值，
  不是生态库。
- 绝对值受本机 CPU 配额波动影响，只在同轮内可比；倍率与判定用同轮数字。
