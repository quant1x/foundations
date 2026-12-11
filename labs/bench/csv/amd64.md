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
（`loads` 472 vs `loads_into` 184 ns/row，差的是 3 万次字段复制）和 C++（`loads` 230 与
`loads_into` 90 ns/row，差的同样是每字段一个 `std::string`，另加每行一次装字段的 `std::vector`）。

Python / Rust / Go / Zig 的数字测量于 HEAD `04ad2d9`；#200 改过 Python / Go / Zig 的 `dumps`，这几行
仍是改动前的数字，改动后的同机数字见 [arm64.md](arm64.md)。C++ 的三张表在 #208、Rust 的 `loads` /
`loads_into` 在 #209 之后各自复测（都是本机六轮以内、各批之间不是同一会话），`dumps` 未受这两次
改动影响，仍是 `04ad2d9` 的数字。

### 解析 `loads`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.4 | 4987 | 标准库 `csv` | 77.9 | 599 | 8.3× |
| Python | `mpr.csv` | 9.4 | 4987 | pandas 3.1.1 | 98.9 | 472 | 10.5× |
| Rust | `mpr::csv` | 98.8 | 472 | `csv` 1.4 | 187.6 | 249 | 1.9× |
| C++ | `mpr::csv` | 202.5 | 230 | csv2 0.2 | 67.4 | 692 | 0.33×（本仓更快） |
| C++ | `mpr::csv` | 202.5 | 230 | csv-parser 2.3.0 | 44.2 | 1056 | 0.22×（本仓更快） |
| Go | `mpr.csv` | 177.8 | 262 | `encoding/csv` | 205.5 | 227 | 1.2× |
| Zig | `mpr.csv` | 408.6 | 114 | `std.mem` 基线 | 460.4 | 101 | 1.1× |

### 单行语料 `loads_singleline`

`corpus_singleline.csv`（242 984 字节，无跨行记录）。这一组只用于把 fast-cpp-csv-parser 拉进来比，
四份实现读同一份文本、同样交付 `vector<vector<string>>`；与上面的主语料数字不是同一负载。

| 语言 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- |
| C++ | 201.4 | 230 | csv2 0.2 | 67.7 | 685 | 0.34×（本仓更快） |
| C++ | 201.4 | 230 | csv-parser 2.3.0 | 44.4 | 1044 | 0.22×（本仓更快） |
| C++ | 201.4 | 230 | fast-cpp-csv-parser | 140.4 | 330 | 0.70×（本仓更快） |

fast-cpp-csv-parser 在这份语料上 140.4 MiB/s。它的读侧是零拷贝：整份输入先读进自己的缓冲（一次
memcpy），之后按 NUL 原地切列、`""` 也在原地压实，字段以 `char*` 指回那块缓冲，解析过程不再复制。
代价是它按换行符切行、不跟踪引号状态，只能跑这份单行语料。bench 为了交付与其它三份相同的
`vector<vector<string>>`，把 6 列各 `assign` 进复用的 `std::string` 再拷进 `Rows`，所以这一行量的仍是
「零拷贝解析 + 落表」，与本仓 `loads` 同口径；本仓的零拷贝入口 `loads_into` 是 parse-only（工厂只
取首字段），不与这一列互比。

本仓 #208 之后 201.4 MiB/s，反超它 1.43×；这一轮靠的不是换扫描架构，而是修掉了 `loads` /
`loads_into` 共用的一处容量预留（A/B 见本节末尾「改动前后」）。

### 格式化 `dumps`

| 语言 | 本仓 | 本仓 MiB/s | 本仓 ns/row | 对照 | 对照 MiB/s | 对照 ns/row | 倍率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | `mpr.csv` | 9.7 | 4822 | 标准库 `csv` | 75.3 | 619 | 7.8× |
| Python | `mpr.csv` | 9.7 | 4822 | pandas 3.1.1 | 41.9 | 1115 | 4.3× |
| Rust | `mpr::csv` | 578.6 | 81 | `csv` 1.4 | 543.9 | 86 | 0.9×（本仓更快） |
| C++ | `mpr::csv` | 437.3 | 107 | csv2 0.2 | 215.4 | 217 | 0.49×（本仓更快） |
| Go | `mpr.csv` | 163.2 | 286 | `encoding/csv` | 328.8 | 142 | 2.0× |
| Zig | `mpr.csv` | 290.1 | 161 | `std.mem` 基线 | 608.0 | 77 | 2.1× |

### 零拷贝行构造 `loads_into`

生态里没有等价 API，只记本仓：

| 语言 | 本仓 | MiB/s | ns/row |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 5.2 | 8890 |
| Rust | `mpr::csv` | 253.3 | 184 |
| C++ | `mpr::csv` | 516.8 | 90 |
| Go | `mpr.csv` | 174.7 | 267 |
| Zig | `mpr.csv` | 381.1 | 122 |

### 改动前后（#208 / #209，同机 A/B）

| 场景 | 改动前 | 改动后 | 提升 |
| --- | --- | --- | --- |
| C++ `loads`（主语料） | 39.2 MiB/s / 1192 ns/row | 202.5 MiB/s / 230 ns/row | 5.2× |
| C++ `loads_into`（主语料） | 61.9 MiB/s / 754 ns/row | 516.8 MiB/s / 90 ns/row | 8.3× |
| Rust `loads`（主语料） | 41.8 MiB/s / 1116 ns/row | 98.8 MiB/s / 472 ns/row | 2.4× |
| Rust `loads_into`（主语料） | 228.1 MiB/s / 205 ns/row | 253.3 MiB/s / 184 ns/row | 1.1× |

四组都是同机同日、五到六轮取中位数。C++ 的两组是未交错的两批，对照侧 csv2（69.1 → 67.7）、
csv-parser（52.3 → 44.4）、fcpp（146.0 → 140.4）两批落点相差在 2%–15%，本仓 5 倍的位移不是机器状态
造成的。Rust 的两组成对交错跑，对照 `csv` 1.4 两批在 187.6–218.1 MiB/s 之间摆动（约 16%），所以
`loads` 的 2.4× 只按交错的那六轮读；同批 `dumps` 两轮差 20% 上下，而写出路径这轮没改，正好是噪声
的量级。

原因是一处容量预留按输入长度算：`parse_field` 里含 `""` 的字段第一次遇到转义时按 `length - start`
（字段起点到**文末**）预留缓冲。主语料 5000 行里 833 个字段带转义，单次解析累计预留约 200 MB，
随后整份丢弃；`loads` 与 `loads_into` 共用这个函数，两侧一起被拖住。改成从空串按需增长（短字段
落在 SSO 内、长字段按倍增扩容）之后，C++ `loads_into` 的纯扫描只剩 90 ns/row，`loads` 多出来的
140 ns/row 是每字段一次 `std::string` 构造（短字段走 SSO、不额外分配）加每行一次 `std::vector`
分配；Rust 的 `loads` 与 `loads_into` 之间还剩 288 ns/row（472 vs 184），就是 3 万个 `String`
与 5000 个行 `Vec`。

## 结论

- **Python（spec 侧）**：`loads` 9.4 / 77.9（8.3×，pandas 10.5×）、`dumps` 9.7 / 75.3（7.8×，
  pandas 4.3×）。纯 Python 的逐字符解析与逐格格式化是主成本，只作语义一致的参考，不作性能基线。
- **Rust**：`loads` 98.8 / 187.6（1.9×），#209 把转义字段的容量预留换成按需增长之后提高了 2.4×
  （成对交错六轮）；剩下的差距是 `Rows = Vec<Vec<String>>` 的所有权模型——5000 行 × 6 字段要 30000
  次 `String` 与 5000 次行 `Vec`，`loads` 比 parse-only 的 `loads_into` 多 288 ns/row。`dumps`
  578.6 / 543.9（`04ad2d9` 那轮 0.9×，本轮复跑在 1.2× 一侧，两侧基本持平）、`loads_into`
  253.3 MiB/s / 184 ns/row，再次印证字段与行的复制是主成本。
- **C++**：`loads` 202.5，对 csv2 67.4（本仓快 3.0×）、对 csv-parser 44.2（本仓快 4.6×），单行语料
  上对 fcpp 140.4（本仓快 1.43×）；`dumps` 437.3 / 215.4（本仓快 2.0×）、`loads_into` 90 ns/row。
  #208 把 `loads` 提高 5.2×、`loads_into` 提高 8.3×，改的是转义字段的容量预留，扫描算法没动。
- **Go**：`loads` 177.8 / 205.5（1.2×）、`dumps` 163.2 / 328.8（2.0×）、`loads_into` 267 ns/row；
  `loads_into` 卡在每行构造字段切片。
- **Zig**：`loads` 408.6 / 460.4（1.1×）、`dumps` 290.1 / 608.0（2.1×）、`loads_into` 122 ns/row。
- 本仓实现带方言校验、错误行号与 `""` 还原，对照侧调用方式见 [README.md](README.md)「负载」；这不是
  "同算法比快慢"，而是"在本仓这套语义下，生态常用实现能跑多快"。绝对值受机器状态影响，看同轮倍率。
