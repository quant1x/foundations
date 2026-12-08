# csv（arm64）：Apple M5 Pro / macOS

共同口径（语料、场景、对照调用方式、边界）见 [README.md](README.md)。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | Apple M5 Pro，15 逻辑核 |
| 系统 | macOS 27.2.1，arm64 |
| Python | 3.13.18，CPython；对照 `csv`（标准库）与 pandas 3.1.1 |
| Rust | 1.100.1；**未测**：`mpr` 在 arm64 上无法构建（`mpr/simd` 只声明 x86_64 模块），本分册没有 Rust 行 |
| C++ | Apple clang 21.0.0，`-O2`；对照 csv2 0.2（头文件） |
| Go | 1.27.4，`go test -bench`；对照 `encoding/csv`（标准库） |
| Zig | 0.17.1，`-O ReleaseFast`；无兼容对照包，见 [README.md](README.md)「负载」 |

## 运行

```bash
# Python（仓库根）
python -m labs.bench.csv.csv_bench

# Rust：本机无法构建 mpr，未跑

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
37 ns/row 与 `loads_into` 37 ns/row 基本相同；C++ 110 vs 63，差的也是字段复制。

本分册是 #200 之后的数字；改动前后的同机 A/B 见本节末尾。

### 解析 `loads`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 31.8 | 1468 | 标准库 `csv` | 177.4 | 263 | 5.6× |
| Python | `mpr.csv` | 31.8 | 1468 | pandas 3.1.1 | 135.3 | 345 | 4.3× |
| C++ | `mpr::csv` | 423.9 | 110 | csv2 0.2 | 288.3 | 162 | 0.68×（本仓更快） |
| Go | `mpr.csv` | 628.0 | 74 | `encoding/csv` | 437.3 | 107 | 0.70×（本仓更快） |
| Zig | `mpr.csv` | 1168.0 | 40 | `std.mem` 基线 | 886.0 | 53 | 0.76×（本仓更快） |

### 格式化 `dumps`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 73.7 | 634 | 标准库 `csv` | 143.6 | 325 | 1.9× |
| Python | `mpr.csv` | 73.7 | 634 | pandas 3.1.1 | 91.1 | 512 | 1.24× |
| C++ | `mpr::csv` | 1155.0 | 40 | csv2 0.2 | 858.4 | 54 | 0.74×（本仓更快） |
| Go | `mpr.csv` | 675.6 | 69 | `encoding/csv` | 631.0 | 74 | 0.93×（本仓更快） |
| Zig | `mpr.csv` | 1584.0 | 29 | `std.mem` 基线 | 1479.0 | 32 | 0.93×（本仓更快） |

### 零拷贝行构造 `loads_into`

生态里没有等价 API，只记本仓：

| 语言 | 本仓 | MiB/s | ns/row |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 12.6 | 3715 |
| C++ | `mpr::csv` | 739.5 | 63 |
| Go | `mpr.csv` | 736.1 | 63 |
| Zig | `mpr.csv` | 1143.0 | 41 |

### 改动前后（#200，同机 A/B）

| 语言 | 场景 | 改动前 | 改动后 | 提升 |
| --- | --- | --- | --- | --- |
| Python | `loads` | 11.92 ms | 7.78 ms | 1.53× |
| Python | `dumps` | 9.23 ms | 3.08 ms | 3.00× |
| C++ | `dumps` | 779.6 MiB/s | 1110 MiB/s | 1.42× |
| C++ | `loads_into` | 436.9 MiB/s | 762.1 MiB/s | 1.74× |
| Go | `loads` | 433.6 MiB/s | 621.8 MiB/s | 1.43× |
| Go | `dumps` | 351.5 MiB/s | 699.2 MiB/s | 1.99× |
| Zig | `loads` | 1225.8 MiB/s | 1266.9 MiB/s | 1.03× |
| Zig | `dumps` | 1215.0 MiB/s | 1584.0 MiB/s | 1.30× |

每行是各自轮转 A/B 会话的结果，不同行的会话不同，不宜互相换算。本轮收益主要来自分配策略：
Go 每行按 8 个字段预分配切片（21 691 → 6 683 次 alloc），Zig 的 `dumps` 把引号判定改成 8 字节
一组的 SWAR 扫描（尾部查表），C++ 的 `loads_into` 复用字段缓冲后从 107 收到 63 ns/row。Rust 侧本机无法构建，
未做改动与测量。

## 结论

- **Python（spec 侧）**：`loads` 31.8 / 177.4（5.6×）、`dumps` 73.7 / 143.6（1.9×）。正则扫描与
  单遍判定之后，两侧较改动前分别快 1.53× 与 3.00×，但对 C 实现的标准库仍有量级差；Python 数字只作
  语义一致的参考，不作性能基线。
- **Rust**：`mpr` 在 arm64 上无法构建（`mpr/simd` 只声明 x86_64 模块），本分册没有 Rust 数据；
  解析差距是 `Rows` 所有权模型决定的，见 [amd64.md](amd64.md)。
- **C++**：`loads` 423.9 / 288.3、`dumps` 1155.0 / 858.4，均快于 csv2 0.2；`loads_into` 从 107 收到
  63 ns/row。C++ 的 `dumps` 与 `loads_into` 是 #200 的主要收益。
- **Go**：`loads` 628.0 / 437.3（快 1.43×），来自每行按 8 个字段预分配切片、砍掉 `append` 的
  1→2→4→8 扩容；`dumps` 675.6 / 631.0 快于标准库，来自单次字节扫描与按行预留输出。
- **Zig**：`loads` 1168.0 / 886.0（快 1.32×）；`dumps` 1584.0 / 1479.0（快约 7%）。`dumps` 的余量
  比上一轮稳：SWAR 扫描之后同一会话连跑五轮都在前侧；基线仍是手写的切分下限、不处理单字段空值，
  不是生态库。
- 绝对值受本机 CPU 配额波动影响，只在同轮内可比；倍率与判定用同轮数字。
