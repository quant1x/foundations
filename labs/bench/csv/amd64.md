# csv（amd64）：Windows / i7-12700T

共同口径（语料、场景、对照调用方式、边界）见 [README.md](README.md)。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64，NTFS |
| Python | 3.13.17，CPython；对照 `csv`（标准库）与 pandas 3.1.1 |
| Rust | 1.100.1，`cargo bench`（`harness = false`）；对照 `csv` 1.4 |
| C++ | MSVC 14.44.35207，CMake Release（`/O2`）；对照 csv2 0.2 与 csv-parser 2.3.0（都是头文件） |
| Go | 1.27.3，`go test -bench`；对照 `encoding/csv`（标准库） |
| Zig | 0.17.1，`-O ReleaseFast`；无兼容对照包，见 [README.md](README.md)「负载」 |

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

五侧同机轮转测得，只用于同机同日比较。下表每个数字是两轮会话的均值（Go 由 `-bench` 自适应迭代
次数，指标按实际迭代数折算）；`MiB/s` 按语料（或输出文本）字节数折算，`ns/row` 是每条记录的分摊
耗时；**倍率 = 对照 / 本仓**，大于 1 表示对照更快。

`loads` 一列先读 [README.md](README.md)「负载」里的「读数的含义」：Go / Zig 的字段是视图，
Rust / C++ / Python 返回拥有字段的新表；横比零拷贝口径看 `loads_into`。本分册的例子是 Rust
（`loads` 1383 vs `loads_into` 298 ns/row，差的是 3 万次字段复制）和 C++（`loads` 1203 与
`loads_into` 1029 ns/row 同量级，前者多的是每字段一个 `std::string`，后者多的是每行一次回调）。

Python / Rust / Go / Zig 的数字测量于 HEAD `04ad2d9`；#200 改过 Python / Go / Zig 的 `dumps`，这几行
仍是改动前的数字，改动后的同机数字见 [arm64.md](arm64.md)。C++ 三行在 HEAD `5559065` 上复测
（`loads` 含 csv-parser 2.3.0 对照，`dumps` 与 `loads_into` 只测本仓与 csv2），与其它语言的测量
不是同一会话，跨语言的绝对值不要直接横比。

### 解析 `loads`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.4 | 4987 | 标准库 `csv` | 77.9 | 599 | 8.3× |
| Python | `mpr.csv` | 9.4 | 4987 | pandas 3.1.1 | 98.9 | 472 | 10.5× |
| Rust | `mpr::csv` | 33.7 | 1383 | `csv` 1.4 | 199.8 | 234 | 5.9× |
| C++ | `mpr::csv` | 38.9 | 1203 | csv2 0.2 | 57.8 | 808 | 1.5× |
| C++ | `mpr::csv` | 38.9 | 1203 | csv-parser 2.3.0 | 37.1 | 1257 | 0.95×（本仓更快） |
| Go | `mpr.csv` | 177.8 | 262 | `encoding/csv` | 205.5 | 227 | 1.2× |
| Zig | `mpr.csv` | 408.6 | 114 | `std.mem` 基线 | 460.4 | 101 | 1.1× |

### 单行语料 `loads_singleline`

`corpus_singleline.csv`（242 984 字节，无跨行记录）。这一组只用于把 fast-cpp-csv-parser 拉进来比，
四份实现读同一份文本、同样交付 `vector<vector<string>>`；与上面的主语料数字不是同一负载。

| 语言 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- |
| C++ | 39.3 | 1180 | csv2 0.2 | 69.1 | 671 | 1.76× |
| C++ | 39.3 | 1180 | csv-parser 2.3.0 | 52.3 | 886 | 1.33× |
| C++ | 39.3 | 1180 | fast-cpp-csv-parser | 146.0 | 318 | 3.71× |

fast-cpp-csv-parser 是四份里最快的：它把整份输入读进内部缓冲、原地按 `NUL` 切分，`read_row` 直接
填充复用的 `std::string` 列变量，几乎不做额外分配。它按 `
` 切行、不跟踪引号状态，所以才只能在
这份单行语料上跑；本仓还要处理引号内换行、方言校验与错误行号，两者的工作量并不等价。

### 格式化 `dumps`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.7 | 4822 | 标准库 `csv` | 75.3 | 619 | 7.8× |
| Python | `mpr.csv` | 9.7 | 4822 | pandas 3.1.1 | 41.9 | 1115 | 4.3× |
| Rust | `mpr::csv` | 578.6 | 81 | `csv` 1.4 | 543.9 | 86 | 0.9×（本仓更快） |
| C++ | `mpr::csv` | 468.0 | 100 | csv2 0.2 | 237.5 | 197 | 0.51×（本仓更快） |
| Go | `mpr.csv` | 163.2 | 286 | `encoding/csv` | 328.8 | 142 | 2.0× |
| Zig | `mpr.csv` | 290.1 | 161 | `std.mem` 基线 | 608.0 | 77 | 2.1× |

### 零拷贝行构造 `loads_into`

生态里没有等价 API，只记本仓：

| 语言 | 本仓 | MiB/s | ns/row |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 5.2 | 8890 |
| Rust | `mpr::csv` | 156.9 | 298 |
| C++ | `mpr::csv` | 45.4 | 1029 |
| Go | `mpr.csv` | 174.7 | 267 |
| Zig | `mpr.csv` | 381.1 | 122 |

## 结论

- **Python（spec 侧）**：`loads` 9.4 / 77.9（8.3×，pandas 10.5×）、`dumps` 9.7 / 75.3（7.8×，
  pandas 4.3×）。纯 Python 的逐字符解析与逐格格式化是主成本，只作语义一致的参考，不作性能基线。
- **Rust**：`loads` 33.7 / 199.8（5.9×），差距由 `Rows = Vec<Vec<String>>` 的所有权模型决定：
  5000 行 × 6 字段要 30000 次 `String` 分配，而 `csv` 的 `StringRecord` 每条记录只分配一块缓冲；
  实测这 3 万次分配与复制就要 3.4–4 ms，超过整轮解析（6.9 ms）的一半。`dumps` 578.6 / 543.9
  （0.9×，本仓更快），`loads_into` 298 ns/row，再次印证分配是主成本。
- **C++**：`loads` 38.9 / 57.8（对 csv2 1.5×）、对 csv-parser 37.1（0.95×，本仓略快）；
  `dumps` 468.0 / 237.5（本仓快约 2 倍）、`loads_into` 1029 ns/row。
- **Go**：`loads` 177.8 / 205.5（1.2×）、`dumps` 163.2 / 328.8（2.0×）、`loads_into` 267 ns/row；
  `loads_into` 卡在每行构造字段切片。
- **Zig**：`loads` 408.6 / 460.4（1.1×）、`dumps` 290.1 / 608.0（2.1×）、`loads_into` 122 ns/row。
- 本仓实现带方言校验、错误行号与 `""` 还原，对照侧调用方式见 [README.md](README.md)「负载」；这不是
  "同算法比快慢"，而是"在本仓这套语义下，生态常用实现能跑多快"。绝对值受机器状态影响，看同轮倍率。
